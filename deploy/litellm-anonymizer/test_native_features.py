import asyncio
import copy
import hashlib
import json
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock
from urllib.parse import quote

import pytest
from litellm import ModelResponse
from litellm.caching.caching import DualCache
from litellm.proxy._types import UserAPIKeyAuth
from litellm.types.utils import ModelResponseStream
from litellm.litellm_core_utils.prompt_templates.factory import (
    _encode_tool_call_id_with_signature, convert_to_gemini_tool_call_invoke)

from anonymizer_context import ContextUnavailable, MARKER, Session
from guardrail import MODEL_HINT, _release, _RequestState
from proxy_fixture import IMAGE_URL, KNOWN_INN, fixture_detector_spans, stamp_fixture_scope
from test_native import (COMPANY, PERSON, FixedDetector, bind_component_context,
                         configured_native_auth, request_owner)


@pytest.mark.parametrize("api", ["chat", "responses"])
@pytest.mark.parametrize("accounting", ["known", "missing_cost", "foreign_response"])
def test_nonstream_malformed_tool_keeps_native_failure_spend(monkeypatch, tmp_path, api, accounting):
    """Original typed response/SDK cost -> Guard denial -> native spend writer.

    Provider HTTP, DB insertion/batch writes and metadata lookups are fixture
    leaves. Actual DB persistence and budget settlement are not exercised.
    """
    from uuid import uuid4
    import importlib
    import httpx
    import litellm
    from litellm.llms.custom_httpx.http_handler import AsyncHTTPHandler
    from litellm.llms.openai.openai import OpenAIChatCompletion
    from litellm.litellm_core_utils.logging_worker import GLOBAL_LOGGING_WORKER
    from litellm.proxy import proxy_server
    from litellm.proxy.common_request_processing import ProxyBaseLLMRequestProcessing
    from litellm.proxy.db.db_spend_update_writer import DBSpendUpdateWriter
    from litellm.proxy.hooks.proxy_track_cost_callback import _ProxyDBLogger
    from litellm.proxy.litellm_pre_call_utils import LiteLLMProxyRequestSetup
    from litellm.proxy.utils import ProxyLogging
    from guardrail import CorporateAnonymizer
    from logging_fixture import contains_fixture_original
    from pathlib import Path
    from litellm.proxy.types_utils.utils import get_instance_fn
    from proxy_fixture import fixture_auth
    from unittest.mock import Mock

    config = str(Path(__file__).resolve().parents[1] / "openwebui-budgets/config.yaml")
    execution_arguments_digest = get_instance_fn("provenance.execution_arguments_digest", config_file_path=config)

    async def run():
        chat = api == "chat"
        model, call_type = ("gpt-4o", "acompletion") if chat else ("gpt-6-luna", "aresponses")
        monkeypatch.setattr(litellm, "model_cost", copy.deepcopy(litellm.model_cost))
        # Same accepted native Luna snapshot and ordinary-tier dimensions as
        # the buffered case; gpt-4o is the established native CC fixture.
        litellm.register_model(model_cost={"gpt-6-luna": {"mode": "responses", "litellm_provider": "openai",
            "input_cost_per_token": 1e-7, "output_cost_per_token": 5e-7,
            "cache_read_input_token_cost": 1e-8, "cache_creation_input_token_cost": 1.25e-7}})
        schema = {"name": "research", "description": "Fixture research", "parameters": {
            "type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}}
        tools = [{"type": "function", "function": schema}] if chat else [{"type": "function", **schema}]
        key_hash = hashlib.sha256(b"synthetic-other-native-mode-key").hexdigest()
        auth = stamp_fixture_scope(UserAPIKeyAuth(api_key=key_hash, user_id="native-test-user",
            request_route="/v1/chat/completions" if chat else "/v1/responses"), tools)
        auth._fixture_anonymizer_scope.update(chat_id="native-test-root", message_id="answer", call_id="dispatch", model=model)
        monkeypatch.setattr(proxy_server, "user_custom_auth", fixture_auth)
        monkeypatch.setattr(CorporateAnonymizer, "detect_many", FixedDetector.detect_many)
        guard = CorporateAnonymizer("http://127.0.0.1:1", server_secret="synthetic-server-secret-at-least-32-bytes",
            detector_token="synthetic-detector-token-at-least-32-bytes", allow_http_loopback=True,
            guardrail_name="corporate-anonymizer", event_hook=["pre_call", "post_call"])
        signer = Mock(side_effect=lambda actor, **fields: fields)
        monkeypatch.setattr(fixture_auth, "anonymizer_receipt_signer", signer, raising=False)
        monkeypatch.setattr(fixture_auth, "anonymizer_arguments_digest", execution_arguments_digest, raising=False)
        data = {"model": model, "stream": False, "tools": tools, "litellm_call_id": str(uuid4())}
        if chat:
            data.update(max_tokens=16384, messages=[{"role": "system", "content": PERSON},
                {"role": "user", "content": PERSON + " " + COMPANY},
                {"role": "assistant", "content": None, "tool_calls": [{"id": "call_prior", "type": "function",
                    "function": {"name": "research", "arguments": json.dumps({"query": COMPANY}, ensure_ascii=False)}}]},
                {"role": "tool", "tool_call_id": "call_prior", "content": PERSON}])
        else:
            data.update(store=False, max_output_tokens=16384, instructions=PERSON, input=[
                {"role": "user", "content": PERSON + " " + COMPANY},
                {"type": "reasoning", "id": "rs_prior", "encrypted_content": "opaque-input", "summary": []},
                {"type": "function_call", "id": "fc_prior", "call_id": "call_prior", "name": "research",
                    "arguments": json.dumps({"query": COMPANY}, ensure_ascii=False)},
                {"type": "function_call_output", "call_id": "call_prior", "output": PERSON}])
        meta_key = "metadata" if chat else "litellm_metadata"
        data[meta_key] = dict(LiteLLMProxyRequestSetup.get_sanitized_user_information_from_key(user_api_key_dict=auth))
        data[meta_key]["user_api_key"] = key_hash
        owner, data = litellm.utils.function_setup(original_function=call_type, rules_obj=litellm.utils.Rules(),
                                                  start_time=datetime.now(), **data)
        data["litellm_logging_obj"] = owner
        owner._defer_async_logging = True  # Existing native nonstream proxy lifecycle.
        await guard.async_pre_call_hook(auth, DualCache(), data, call_type)
        fields = ("messages", "tools") if chat else ("input", "instructions", "tools", "store", "max_output_tokens")
        provider_input = copy.deepcopy({key: data[key] for key in fields})
        expected_wire = copy.deepcopy(provider_input)
        if chat:
            # Exact SDK delta observed in the accepted before-probe: omit the
            # null assistant content when the message carries a tool call.
            assert expected_wire["messages"][2].pop("content") is None
        assert not contains_fixture_original(json.dumps(provider_input, ensure_ascii=False))
        marker = next(token for token, original in owner._corp_anonymizer_request.values.items() if original == PERSON)
        assert MARKER.fullmatch(marker)
        arguments = json.dumps({"query": marker[:-1]})
        if chat:
            raw = {"id": "chatcmpl-nonstream-billing", "object": "chat.completion", "created": 1, "model": model,
                "choices": [{"index": 0, "message": {"role": "assistant", "content": None, "tool_calls": [{
                    "id": "call_bad", "type": "function", "function": {"name": "research", "arguments": arguments}}]},
                    "finish_reason": "tool_calls"}], "usage": {"prompt_tokens": 98022, "completion_tokens": 1414,
                    "total_tokens": 99436, "prompt_tokens_details": {"cached_tokens": 94555}}}
        else:
            raw = {"id": "resp_nonstream_billing", "object": "response", "created_at": 1, "model": model,
                "status": "completed", "error": None, "output": [{"id": "fc_bad", "type": "function_call",
                    "status": "completed", "call_id": "call_bad", "name": "research", "arguments": arguments}],
                "usage": {"input_tokens": 98022, "output_tokens": 1414, "total_tokens": 99436,
                    "input_tokens_details": {"cached_tokens": 94555, "cache_write_tokens": 3464,
                        "cache_write_tokens_details": {"ttl_30m_tokens": 3464, "ttl_12h_tokens": 0}},
                    "output_tokens_details": {"reasoning_tokens": 0}}}
        requests = []
        def provider_reply(request):
            body = json.loads(request.content)
            assert {key: body[key] for key in expected_wire} == expected_wire
            if chat: assert (body.get("max_tokens") or body.get("max_completion_tokens")) == 16384
            requests.append(body["model"])
            return httpx.Response(200, json=raw, request=request)
        async def http_leaf(request): return provider_reply(request)
        client = httpx.AsyncClient(transport=httpx.MockTransport(http_leaf))
        monkeypatch.setattr(OpenAIChatCompletion, "_get_async_http_client", lambda *args, **kwargs: client)
        class Leaf(AsyncHTTPHandler):
            async def post(self, *, url, stream=False, **kwargs):
                assert stream is False
                body = kwargs.get("json") or json.loads(kwargs["data"])
                return provider_reply(httpx.Request("POST", url, json=body))
        leaf = Leaf()
        http_owner = importlib.import_module("litellm.llms.custom_httpx.llm_http_handler")
        monkeypatch.setattr(http_owner, "get_async_httpx_client", lambda *args, **kwargs: leaf)
        router = litellm.Router(model_list=[{"model_name": model, "litellm_params": {"model": "openai/" + model,
            "api_key": "synthetic-provider-key", "api_base": "https://native-nonstream.invalid/v1", "max_retries": 0},
            "model_info": {"id": "native-nonstream-" + api, "mode": "chat" if chat else "responses",
                           **({"supports_native_streaming": False} if not chat else {})}}], num_retries=0)
        monkeypatch.setattr(proxy_server, "llm_router", router)
        writer, rows, queued = DBSpendUpdateWriter(), [], []
        async def insert(*, payload, prisma_client): rows.append(copy.deepcopy(payload))
        monkeypatch.setattr(writer, "_insert_spend_log_to_db", insert)
        batch_write = AsyncMock()
        monkeypatch.setattr(writer, "_batch_database_updates", batch_write)
        monkeypatch.setattr(_ProxyDBLogger, "_enrich_failure_metadata_unless_db_stalled", AsyncMock(side_effect=lambda **v: v["metadata"]))
        db_logger = _ProxyDBLogger(spend_writer=lambda: writer)
        monkeypatch.setattr(litellm, "callbacks", [guard, db_logger])
        monkeypatch.setattr(litellm, "_async_success_callback", [])
        monkeypatch.setattr(litellm, "_async_failure_callback", [])
        monkeypatch.setattr(litellm, "success_callback", [])
        monkeypatch.setattr(litellm, "failure_callback", [])
        monkeypatch.setattr(proxy_server, "general_settings", {"store_prompts_in_spend_logs": False})
        monkeypatch.setattr(proxy_server, "disable_spend_logs", False)
        proxy = ProxyLogging(DualCache())
        monkeypatch.setattr(proxy_server, "proxy_logging_obj", proxy)
        monkeypatch.setattr(GLOBAL_LOGGING_WORKER, "ensure_initialized_and_enqueue", lambda *, async_coroutine: queued.append(async_coroutine))
        failure, served = None, None
        try:
            response = await (router.acompletion(**data) if chat else router.aresponses(**data))
            data["deployment"] = router.get_deployment(model_id="native-nonstream-" + api)
            metadata = response._hidden_params
            assert metadata["litellm_call_id"] == owner.litellm_call_id == data["litellm_call_id"]
            native_cost = metadata["response_cost"]
            assert type(native_cost) in (int, float) and native_cost > 0
            if accounting == "missing_cost": metadata.pop("response_cost")
            elif accounting == "foreign_response": metadata["litellm_call_id"] = str(uuid4())
            original = copy.deepcopy(response.model_dump())
            try:
                served = await proxy.post_call_success_hook(data=data, user_api_key_dict=auth, response=response)
            except Exception as error:
                failure = error
            finally:
                ProxyBaseLLMRequestProcessing._flush_deferred_async_logging(owner, exception_raised=failure is not None)
            if failure is not None:
                await proxy.post_call_failure_hook(request_data=data, original_exception=failure, user_api_key_dict=auth)
            await asyncio.sleep(0)
            assert response.model_dump() == original
        finally:
            await client.aclose()
            await leaf.client.aclose()
            for coroutine in queued: coroutine.close()
        (tmp_path / "native-nonstream-spend.safe.json").write_text(json.dumps({
            "api": api, "case": accounting, "scope": "native-spend-write-payload-not-DB",
            "native_cached_cost": native_cost, "requests": requests, "input_parity": True,
            "raw_response_preserved": response.model_dump() == original,
            "denial": type(failure).__name__ if failure is not None else None,
            "rows": [{key: row.get(key) for key in
                ("call_type", "spend", "prompt_tokens", "completion_tokens", "total_tokens", "user", "api_key")} for row in rows],
            "native_batch_write_calls": batch_write.await_count,
            "state_released": not hasattr(owner, "_corp_anonymizer_request"),
            "signed_terminal": any("response_terminal" in call.kwargs for call in signer.call_args_list),
        }, indent=2), encoding="utf-8")
        assert isinstance(failure, ContextUnavailable) and str(failure) == "Повреждена служебная метка данных. Последний вызов остановлен."
        assert served is None and not hasattr(owner, "_corp_anonymizer_request") and not queued
        assert requests == [model] and len(rows) == 1
        assert all("response_terminal" not in call.kwargs for call in signer.call_args_list)
        assert {key: data[key] for key in provider_input} == provider_input
        assert not contains_fixture_original(json.dumps(rows, ensure_ascii=False, default=str))
        row, = rows
        assert row["call_type"] == call_type and row["api_key"] == key_hash
        batch_write.assert_awaited_once()
        if accounting == "known":
            assert row["spend"] == pytest.approx(native_cost)
            assert (row["prompt_tokens"], row["completion_tokens"], row["total_tokens"]) == (98022, 1414, 99436)
            usage = owner.model_call_details["combined_usage_object"]
            assert usage.prompt_tokens_details.cached_tokens == 94555
            if not chat: assert usage.prompt_tokens_details.cache_write_tokens == 3464
        else:
            assert row["spend"] == 0 and "combined_usage_object" not in owner.model_call_details
        assert batch_write.await_args.kwargs["user_id"] == auth.user_id
        assert batch_write.await_args.kwargs["hashed_token"] == key_hash
        assert batch_write.await_args.kwargs["response_cost"] == row["spend"]

    asyncio.run(run())


@pytest.mark.parametrize("accounting", ["known", "missing_cost", "foreign_call"])
def test_early_malformed_tool_keeps_native_failure_spend(monkeypatch, tmp_path, accounting):
    """Actual buffered adapter -> CorporateAnonymizer -> proxy -> spend-row builder.

    Provider HTTP, DB insertion/batch writes and metadata lookups are substituted.
    This proves the native write payload, not DB persistence or budget settlement.
    """
    from uuid import uuid4
    import httpx
    import importlib
    import litellm
    from litellm.llms.custom_httpx.http_handler import AsyncHTTPHandler
    from litellm.litellm_core_utils.litellm_logging import Logging
    from litellm.litellm_core_utils.logging_worker import GLOBAL_LOGGING_WORKER
    from litellm.proxy import proxy_server
    from litellm.proxy.common_request_processing import ProxyBaseLLMRequestProcessing
    from litellm.proxy.db.db_spend_update_writer import DBSpendUpdateWriter
    from litellm.proxy.hooks.proxy_track_cost_callback import _ProxyDBLogger
    from litellm.proxy.utils import ProxyLogging
    from guardrail import CorporateAnonymizer
    from logging_fixture import contains_fixture_original
    from proxy_fixture import fixture_auth

    async def run():
        model, call_id = "gpt-6-luna", str(uuid4())
        # Relevant ordinary-tier fields from the accepted native Luna catalog
        # snapshot of 2026-12-14; the fixture stays below 272k input tokens.
        monkeypatch.setattr(litellm, "model_cost", copy.deepcopy(litellm.model_cost))
        litellm.register_model(model_cost={model: {"mode": "responses", "litellm_provider": "openai",
            "input_cost_per_token": 1e-7, "output_cost_per_token": 5e-7,
            "cache_read_input_token_cost": 1e-8, "cache_creation_input_token_cost": 1.25e-7}})
        owner = Logging(model=model, messages=[], stream=True, call_type="aresponses",
                        start_time=datetime.now(), litellm_call_id=call_id, function_id=call_id)
        tools = [{"type": "function", "name": "research", "description": "Fixture research",
                  "parameters": {"type": "object", "properties": {"query": {"type": "string"}}}}]
        key_hash = hashlib.sha256(b"synthetic-native-postfailure-key").hexdigest()
        auth = stamp_fixture_scope(UserAPIKeyAuth(api_key=key_hash, user_id="native-test-user",
                                                 request_route="/v1/responses"), tools)
        auth._fixture_anonymizer_scope.update(chat_id="native-test-root", message_id="answer", call_id="dispatch", model=model)
        monkeypatch.setattr(proxy_server, "user_custom_auth", fixture_auth)
        monkeypatch.setattr(CorporateAnonymizer, "detect_many", FixedDetector.detect_many)
        guard = CorporateAnonymizer("http://127.0.0.1:1", server_secret="synthetic-server-secret-at-least-32-bytes",
            detector_token="synthetic-detector-token-at-least-32-bytes", allow_http_loopback=True,
            guardrail_name="corporate-anonymizer", event_hook=["pre_call", "post_call"])
        monkeypatch.setattr(litellm, "callbacks", [guard])
        monkeypatch.setattr(litellm, "_async_success_callback", [])
        monkeypatch.setattr(litellm, "_async_failure_callback", [])
        monkeypatch.setattr(litellm, "success_callback", [])
        monkeypatch.setattr(litellm, "failure_callback", [])
        from unittest.mock import Mock
        signer = Mock(side_effect=lambda actor, **values: values)
        monkeypatch.setattr(fixture_auth, "anonymizer_receipt_signer", signer, raising=False)
        data = {"model": model, "stream": True, "store": False, "litellm_logging_obj": owner,
                "litellm_call_id": call_id, "tools": tools, "instructions": PERSON, "max_output_tokens": 16384,
                "input": [{"role": "user", "content": PERSON + " " + COMPANY},
                          {"type": "reasoning", "id": "rs_prior", "encrypted_content": "opaque-input", "summary": []},
                          {"type": "function_call", "id": "fc_prior", "call_id": "call_prior", "name": "research",
                           "arguments": json.dumps({"query": COMPANY}, ensure_ascii=False)},
                          {"type": "function_call_output", "call_id": "call_prior", "output": PERSON}]}
        await guard.async_pre_call_hook(auth, DualCache(), data, "aresponses")
        provider_input = copy.deepcopy({key: data[key] for key in ("input", "instructions", "tools", "store", "max_output_tokens")})
        assert not contains_fixture_original(json.dumps(provider_input, ensure_ascii=False))
        marker = next(token for token, original in owner._corp_anonymizer_request.values.items() if original == PERSON)
        assert MARKER.fullmatch(marker) and marker in json.dumps(provider_input)
        raw = {"id": "resp_native_billing", "object": "response", "created_at": 1,
               "model": model, "status": "completed", "error": None,
               "output": [{"type": "function_call", "id": "fc_bad", "call_id": "call_bad", "status": "completed",
                           "name": "research", "arguments": json.dumps({"query": marker[:-1]})}],
               "usage": None if accounting == "missing_cost" else {
                   "input_tokens": 98022, "output_tokens": 1414, "total_tokens": 99436,
                   "input_tokens_details": {"cached_tokens": 94555, "cache_write_tokens": 3464,
                       "cache_write_tokens_details": {"ttl_30m_tokens": 3464, "ttl_12h_tokens": 0}},
                   "output_tokens_details": {"reasoning_tokens": 0}}}
        router = litellm.Router(model_list=[{"model_name": model, "litellm_params": {
            "model": "openai/" + model, "api_key": "synthetic-provider-key", "api_base": "http://provider.invalid/v1"},
            "model_info": {"id": "native-postfailure-luna", "mode": "responses", "supports_native_streaming": False}}],
            num_retries=0)
        monkeypatch.setattr(proxy_server, "llm_router", router)
        provider_calls = []

        class Leaf(AsyncHTTPHandler):
            async def post(self, *, url, stream, **kwargs):
                body = kwargs.get("json") or json.loads(kwargs["data"])
                assert stream is False and "stream" not in body
                assert {key: body[key] for key in provider_input} == provider_input
                provider_calls.append(body["model"])
                return httpx.Response(200, json=raw, request=httpx.Request("POST", url))

        leaf = Leaf()
        http_owner = importlib.import_module("litellm.llms.custom_httpx.llm_http_handler")
        monkeypatch.setattr(http_owner, "get_async_httpx_client", lambda *args, **kwargs: leaf)
        source = await router.aresponses(**{key: data[key] for key in
            ("model", "input", "instructions", "tools", "store", "stream", "max_output_tokens", "litellm_call_id", "litellm_logging_obj")})
        data["deployment"] = router.get_deployment(model_id="native-postfailure-luna")
        if accounting == "foreign_call":
            data["litellm_call_id"] = str(uuid4())
        writer = DBSpendUpdateWriter()
        rows = []

        async def insert(*, payload, prisma_client):
            rows.append(copy.deepcopy(payload))

        monkeypatch.setattr(writer, "_insert_spend_log_to_db", insert)
        batch_write = AsyncMock()
        monkeypatch.setattr(writer, "_batch_database_updates", batch_write)
        monkeypatch.setattr(_ProxyDBLogger, "_enrich_failure_metadata_unless_db_stalled",
                            AsyncMock(side_effect=lambda **values: values["metadata"]))
        db_logger = _ProxyDBLogger(spend_writer=lambda: writer)
        monkeypatch.setattr(litellm, "callbacks", [guard, db_logger])
        monkeypatch.setattr(proxy_server, "general_settings", {"store_prompts_in_spend_logs": False})
        monkeypatch.setattr(proxy_server, "disable_spend_logs", False)
        proxy = ProxyLogging(DualCache())
        monkeypatch.setattr(proxy_server, "proxy_logging_obj", proxy)
        queued = []
        monkeypatch.setattr(GLOBAL_LOGGING_WORKER, "ensure_initialized_and_enqueue",
                            lambda *, async_coroutine: queued.append(async_coroutine))
        ProxyBaseLLMRequestProcessing(data)._arm_deferred_stream_dispatch(source, "aresponses", auth, owner)
        try:
            frames = [frame async for frame in proxy_server.async_data_generator(
                response=source, user_api_key_dict=auth, request_data=data)]
            await asyncio.sleep(0)
        finally:
            await source.aclose()
            await leaf.client.aclose()
            for coroutine in queued:
                coroutine.close()
        wire = "".join(frames)
        events = [json.loads(frame[6:].strip()) for frame in frames
                  if frame.startswith("data: ") and frame[6:].strip() != "[DONE]"]
        native_usage = next(event["response"].get("usage") for event in events if event.get("type") == "response.created")
        expected_cost = (native_usage or {}).get("cost")
        (tmp_path / "native-spend.safe.json").write_text(json.dumps({
            "case": accounting, "scope": "native-spend-write-payload-not-DB",
            "native_cost": expected_cost, "owner_call_type": owner.call_type,
            "provider_calls": provider_calls,
            "native_spend_rows": [{key: row.get(key) for key in
                ("request_id", "user", "api_key", "call_type", "spend", "prompt_tokens", "completion_tokens", "total_tokens")}
                                  for row in rows],
            "batch_write_calls": batch_write.await_count,
            "signed_terminal": any("response_terminal" in call.kwargs for call in signer.call_args_list),
            "bad_tool_delivered": '"type":"function_call"' in wire or '"type": "function_call"' in wire,
        }, indent=2), encoding="utf-8")
        assert '"type":"function_call"' not in wire and '"type": "function_call"' not in wire
        assert provider_calls == [model]
        assert "response.completed" not in wire and "response.function_call_arguments.done" not in wire
        assert all("response_terminal" not in call.kwargs for call in signer.call_args_list)
        assert not hasattr(owner, "_corp_anonymizer_request") and not queued
        assert {key: data[key] for key in provider_input} == provider_input
        assert not contains_fixture_original(json.dumps(rows, ensure_ascii=False, default=str))
        assert len(rows) == 1
        row, = rows
        assert row["call_type"] == "aresponses" and row["api_key"] == key_hash
        batch_write.assert_awaited_once()
        charged = accounting == "known"
        if charged:
            assert expected_cost > 0 and row["spend"] == pytest.approx(expected_cost)
            assert (row["prompt_tokens"], row["completion_tokens"], row["total_tokens"]) == (98022, 1414, 99436)
            usage = owner.model_call_details["combined_usage_object"]
            assert usage.prompt_tokens_details.cached_tokens == 94555
            assert usage.prompt_tokens_details.cache_write_tokens == 3464
        else:
            assert row["spend"] == 0 and "combined_usage_object" not in owner.model_call_details
        assert batch_write.await_args.kwargs["user_id"] == auth.user_id
        assert batch_write.await_args.kwargs["hashed_token"] == key_hash
        assert batch_write.await_args.kwargs["response_cost"] == row["spend"]

    asyncio.run(run())


@pytest.mark.parametrize("api", ["chat", "responses", "responses-empty"])
def test_native_advisory_is_injected_after_masking_before_the_actual_input_digest(api, monkeypatch):
    from proxy_fixture import fixture_auth
    monkeypatch.setattr(fixture_auth, "anonymizer_opaque_bindings", lambda value: [], raising=False)

    async def run():
        guardrail = FixedDetector("http://127.0.0.1:1", server_secret="test-server-secret-at-least-32-bytes")
        owner = request_owner()
        auth = stamp_fixture_scope(UserAPIKeyAuth(user_id="native-test-user"))
        scope = auth._fixture_anonymizer_scope
        root = scope["context_id"]
        session = Session(guardrail.server_secret, scope["actor_id"], root)
        session.token("URL", "ORG")  # Legacy false positive remains restorable.
        email = "contact@example.test"
        marker = session.token(email, "EML")
        previous = {"call_id": "previous", "model": "test", "chat_id": root, "message_id": "opening"}
        scope.update(saved_checkpoint=True, call_id="hint-case", model="test", chat_id=root, message_id="answer",
                     continuity="existing", inventory=session.inventory(),
                     checkpoints=[{"receipt": {"producer": previous}, "checkpoint": session.checkpoint(previous)}])
        data = {"model": "test", "litellm_logging_obj": owner}
        if api == "chat":
            data["messages"] = [{"role": "system", "content": "Priority one: " + PERSON},
                                {"role": "user", "content": PERSON + " URL " + email}]
        else:
            data["input"] = [{"role": "user", "content": PERSON + " URL " + email}]
            if api == "responses":
                data["instructions"] = "Priority one: " + PERSON
        try:
            await guardrail.async_pre_call_hook(auth, DualCache(), data,
                "acompletion" if api == "chat" else "aresponses")
            visible = json.dumps({key: value for key, value in data.items()
                                  if key != "litellm_logging_obj"}, ensure_ascii=False)
            assert len(MODEL_HINT) == 1066 and visible.count(MODEL_HINT) == 1
            assert PERSON not in visible
            messages = data["messages" if api == "chat" else "input"]
            user = next(message for message in messages if message.get("role") == "user")
            assert "URL" in str(user["content"])
            assert email not in str(user["content"]) and marker in str(user["content"])
            if api == "responses-empty":
                assert data["instructions"] == MODEL_HINT
            elif api == "responses":
                assert data["instructions"].startswith("Priority one: ")
            else:
                assert messages[0]["role"] == "system" and messages[0]["content"].startswith("Priority one: ")
                hint = next(message for message in messages if MODEL_HINT in str(message.get("content")))
                assert hint["role"] in {"system", "developer"}
            prepared = {key: data[key] for key in ("model", "messages", "input", "instructions",
                "tools", "response_format", "text", "extra_body", "metadata") if key in data}
            expected = hashlib.sha256(json.dumps(prepared, ensure_ascii=False, sort_keys=True,
                separators=(",", ":"), allow_nan=False).encode()).hexdigest()
            assert owner._corp_anonymizer_request.input_sha256 == expected
        finally:
            _release(data)
            await guardrail.detector.client.aclose()
    asyncio.run(run())


@pytest.mark.parametrize("denied", [False, True])
def test_native_cc_guardrail_preserves_spend_metadata(denied, monkeypatch):
    from litellm.litellm_core_utils.core_helpers import get_litellm_metadata_from_kwargs

    async def run():
        guardrail = FixedDetector("http://127.0.0.1:1", server_secret="test-server-secret-at-least-32-bytes")
        auth = stamp_fixture_scope(UserAPIKeyAuth(user_id="native-test-user"))
        spend = {"owui_budget": {"category": "personal", "root_chat_id": "native-test-root"}}
        metadata = {"spend_logs_metadata": spend, "user_api_key_user_id": auth.user_id}
        data = {"model": "test", "litellm_logging_obj": request_owner(), "metadata": metadata,
                "messages": [{"role": "user", "content": PERSON}]}
        try:
            if denied:
                monkeypatch.setattr(guardrail, "detect_many", AsyncMock(side_effect=ContextUnavailable("fixed denial")))
                with pytest.raises(ContextUnavailable):
                    await guardrail.async_pre_call_hook(auth, DualCache(), data, "acompletion")
            else:
                assert await guardrail.async_pre_call_hook(auth, DualCache(), data, "acompletion") is data
                assert PERSON not in data["messages"][-1]["content"]
            assert data["metadata"] is metadata
            assert "litellm_metadata" not in data
            assert get_litellm_metadata_from_kwargs({"litellm_params": data})["spend_logs_metadata"] is spend
        finally:
            _release(data)
            await guardrail.detector.client.aclose()
    asyncio.run(run())


@pytest.mark.parametrize("api", ["chat", "responses"])
def test_checkpoint_input_digest_uses_native_datetime_projection_without_rewriting_input(api):
    guardrail = FixedDetector("http://127.0.0.1:1", server_secret="test-server-secret-at-least-32-bytes")
    raw = '{ "query" : "[[ORG:A:AAAAAAAAAAAAA]]" }'
    data = {"model": "test", "instructions": "Keep roles and raw arguments", "tools": [{
        "type": "function", "function": {"name": "lookup", "parameters": {"type": "object"}}}],
        "metadata": {"cached_model": {"updated_at": "2026-12-04T13:27:58+00:00"}}}
    data["messages" if api == "chat" else "input"] = ([
        {"role": "assistant", "tool_calls": [{"id": "call1", "type": "function", "function": {
            "name": "lookup", "arguments": raw}}]},
        {"role": "tool", "tool_call_id": "call1", "content": "masked result"},
        {"role": "user", "content": "Continue"}] if api == "chat" else [
        {"type": "reasoning", "encrypted_content": "verified-opaque-state"},
        {"type": "function_call", "call_id": "call1", "name": "lookup", "arguments": raw},
        {"type": "function_call_output", "call_id": "call1", "output": "masked result"},
        {"role": "user", "content": "Continue"}])
    state = _RequestState(Session(b"test-server-secret-at-least-32-bytes", "actor", "root"),
        {"category": "personal", "root_chat_id": "root", "chat_id": "root", "message_id": "answer",
         "call_id": "test", "model": "test", "saved_checkpoint": True}, guardrail.contexts, object())
    state.api = api
    original = copy.deepcopy(data)
    guardrail._finish_input(data, state, [])
    expected = hashlib.sha256(json.dumps(data, ensure_ascii=False, sort_keys=True,
        separators=(",", ":"), allow_nan=False).encode()).hexdigest()
    assert state.input_sha256 == expected
    value = datetime(2026, 12, 4, 13, 27, 58, tzinfo=timezone.utc)
    data = copy.deepcopy(original)
    data["metadata"]["cached_model"]["updated_at"] = value
    guardrail._finish_input(data, state, [])
    assert state.input_sha256 == expected
    assert data["metadata"]["cached_model"]["updated_at"] is value
    assert data["instructions"].startswith(original["instructions"])
    data = copy.deepcopy(original)
    data["instructions"] += " changed"
    guardrail._finish_input(data, state, [])
    assert state.input_sha256 != expected


def test_checkpoint_input_digest_still_rejects_nan_and_unsupported_native_value():
    guardrail = FixedDetector("http://127.0.0.1:1", server_secret="test-server-secret-at-least-32-bytes")
    state = SimpleNamespace(api="chat", checkpoint_producer={"call_id": "test"}, input_sha256=None)
    for value in (float("nan"), object()):
        data = {"model": "test", "messages": [{"role": "user", "content": "masked"}],
                "metadata": {"value": value}}
        with pytest.raises(ValueError):
            guardrail._finish_input(data, state, [])
        assert state.input_sha256 is None and data["metadata"]["value"] is value


@pytest.mark.parametrize("stream", [False, True])
def test_verified_ocr_response_preserves_literal_marker_then_main_request_treats_it_as_source(stream):
    async def run():
        page_literal = "[[PER:A:AAAAAAAAAAAAA]]"
        page = PERSON + " " + page_literal
        guardrail = FixedDetector("http://127.0.0.1:1", server_secret="test-server-secret-at-least-32-bytes")
        auth = stamp_fixture_scope(UserAPIKeyAuth(user_id="shared-payer"))
        auth._fixture_anonymizer_scope["service_operation"] = "document_ocr"
        data = {"model": "ocr-test", "litellm_logging_obj": request_owner(stream=stream),
                "messages": [{"role": "user", "content": page}]}
        await guardrail.async_pre_call_hook(auth, DualCache(), data, "acompletion")
        assert data["messages"][0]["content"] == page
        if stream:
            event = ModelResponseStream(id="ocr1", model="test", choices=[{"index": 0, "delta": {
                "content": page, "reasoning_content": page, "refusal": page}, "finish_reason": "stop"}])
            async def source():
                yield event
            output = [row async for row in guardrail.async_post_call_streaming_iterator_hook(auth, source(), data)]
            assert output == [event] and output[0] is event
        else:
            event = ModelResponse(model="test", choices=[{"index": 0, "message": {
                "role": "assistant", "content": page, "reasoning_content": page, "refusal": page}, "finish_reason": "stop"}])
            output = await guardrail.async_post_call_success_hook(data, auth, event)
            assert output is event
            assert output.choices[0].message.reasoning_content == page
        assert not hasattr(data["litellm_logging_obj"], "_corp_anonymizer_request")
        main_auth = stamp_fixture_scope(UserAPIKeyAuth(user_id="shared-payer"))
        main = {"model": "main-test", "litellm_logging_obj": request_owner(), "messages": [{"role": "user", "content": page}]}
        await guardrail.async_pre_call_hook(main_auth, DualCache(), main, "acompletion")
        state = main["litellm_logging_obj"]._corp_anonymizer_request
        assert PERSON not in main["messages"][0]["content"] and page_literal not in main["messages"][0]["content"]
        literal = next(token for token, value in state.values.items() if value == page_literal)
        assert MARKER.fullmatch(literal)["kind"] == "LIT" and state.restore(literal) == page_literal
        _release(main)
    asyncio.run(run())


@pytest.mark.parametrize("api", ["chat", "responses"])
@pytest.mark.parametrize("grant", ["user_original_sha256", "masked_office_sha256", "finalized_office_without_grant"])
def test_native_two_image_shapes_require_exact_verified_source_hash(api, grant):
    async def run():
        guardrail = FixedDetector("http://127.0.0.1:1", server_secret="test-server-secret-at-least-32-bytes")
        auth = stamp_fixture_scope(UserAPIKeyAuth(user_id="shared-payer"))
        auth._fixture_anonymizer_scope["images"] = {
            grant: [hashlib.sha256(IMAGE_URL.encode()).hexdigest()]} if grant != "finalized_office_without_grant" else {}
        parts = ([{"type": "text", "text": PERSON}, {"type": "image_url", "image_url": {"url": IMAGE_URL}}]
                 if api == "chat" else [{"type": "input_text", "text": PERSON}, {"type": "input_image", "image_url": IMAGE_URL}])
        data = {"model": "test", "litellm_logging_obj": request_owner(),
                "messages" if api == "chat" else "input": [{"role": "user", "content": parts}]}
        if grant == "finalized_office_without_grant":
            with pytest.raises(ContextUnavailable, match="Изображение не привязано"):
                await guardrail.async_pre_call_hook(auth, DualCache(), data, "acompletion" if api == "chat" else "aresponses")
            assert not hasattr(data["litellm_logging_obj"], "_corp_anonymizer_request")
        else:
            await guardrail.async_pre_call_hook(auth, DualCache(), data, "acompletion" if api == "chat" else "aresponses")
            assert list(guardrail._images(data)) == [IMAGE_URL]
            assert PERSON not in json.dumps(data["messages" if api == "chat" else "input"], ensure_ascii=False)
            _release(data)
    asyncio.run(run())


@pytest.mark.parametrize("signed", [False, True])
def test_native_gemini_server_side_invocation_visible_fields_and_opaque_state(signed):
    async def run():
        guardrail = FixedDetector("http://127.0.0.1:1", server_secret="test-server-secret-at-least-32-bytes")
        invocation = {"id": "opaque-invocation", "tool_type": "google_search", "args": {"query": PERSON}, "response": {"text": COMPANY}}
        if signed:
            invocation.update(thought_signature="opaque-args-signature", response_thought_signature="opaque-response-signature")
        data = {"model": "test", "litellm_logging_obj": request_owner(), "messages": [
            {"role": "assistant", "content": "", "provider_specific_fields": {"server_side_tool_invocations": [invocation]}}]}
        auth = stamp_fixture_scope(UserAPIKeyAuth(user_id="shared-payer"))
        if signed:
            with pytest.raises(ContextUnavailable, match="Подписанная история"):
                await guardrail.async_pre_call_hook(auth, DualCache(), data, "acompletion")
            assert invocation["args"]["query"] == PERSON
            assert invocation["thought_signature"] == "opaque-args-signature"
        else:
            await guardrail.async_pre_call_hook(auth, DualCache(), data, "acompletion")
            assert PERSON not in json.dumps(invocation, ensure_ascii=False) and "Ромашка" not in json.dumps(invocation, ensure_ascii=False)
            assert invocation["id"] == "opaque-invocation" and invocation["tool_type"] == "google_search"
            _release(data)
    asyncio.run(run())


@pytest.mark.parametrize("api", ["chat", "responses"])
def test_trusted_office_result_is_bound_to_native_source_slot_not_global_text_hash(api):
    async def run():
        guardrail = FixedDetector("http://127.0.0.1:1", server_secret="test-server-secret-at-least-32-bytes")
        first = {"litellm_logging_obj": request_owner()}
        bind_component_context(guardrail, first)
        await guardrail.apply_guardrail(inputs={"texts": [PERSON]}, request_data=first, input_type="request")
        marker = next(token for token, original in first["litellm_logging_obj"]._corp_anonymizer_request.values.items() if original == PERSON)
        _release(first)
        text = json.dumps({"text": marker}, ensure_ascii=False, indent=2)
        auth = stamp_fixture_scope(UserAPIKeyAuth(user_id="shared-payer"))
        auth._fixture_anonymizer_scope["trusted_inputs"] = {"office-call": {
            "kind": "masked_office", "file_id": "file1", "source_sha256": "a" * 64,
            "text_sha256": hashlib.sha256(text.encode()).hexdigest()}}
        if api == "chat":
            messages = [{"role": "tool", "tool_call_id": call, "content": text} for call in ("office-call", "foreign-call")]
        else:
            messages = [{"type": "function_call_output", "call_id": call, "output": text} for call in ("office-call", "foreign-call")]
        data = {"model": "test", "litellm_logging_obj": request_owner(), "messages" if api == "chat" else "input": messages}
        await guardrail.async_pre_call_hook(auth, DualCache(), data, "acompletion" if api == "chat" else "aresponses")
        state = data["litellm_logging_obj"]._corp_anonymizer_request
        field = "content" if api == "chat" else "output"
        assert json.loads(messages[0][field])["text"] == marker
        literal = json.loads(messages[1][field])["text"]
        assert literal != marker and MARKER.fullmatch(literal)["kind"] == "LIT"
        assert state.restore(literal) == marker
        assert state.restore(literal) != PERSON
        _release(data)
        altered = {"model": "test", "litellm_logging_obj": request_owner(), "messages" if api == "chat" else "input": [
            {**messages[0], field: text + " altered"}]}
        with pytest.raises(ContextUnavailable, match="результат чтения файла изменён"):
            await guardrail.async_pre_call_hook(auth, DualCache(), altered, "acompletion" if api == "chat" else "aresponses")
    asyncio.run(run())


@pytest.mark.parametrize("api", ["chat", "responses"])
def test_saved_search_row_keys_are_protocol_only_in_the_exact_native_result(api):
    async def run():
        guard = FixedDetector("http://127.0.0.1:1", server_secret="test-server-secret-at-least-32-bytes")
        auth = stamp_fixture_scope(UserAPIKeyAuth(user_id="shared-payer"))
        scope = auth._fixture_anonymizer_scope
        session, _ = guard.contexts.acquire(scope["actor_id"], scope["context_id"])
        session.token("title", "PER")  # Protected exact value with the spelling of a public row key.
        guard.contexts.release(scope["actor_id"], scope["context_id"], session)
        field = "content" if api == "chat" else "output"
        message = ({"role": "tool", "tool_call_id": "search"} if api == "chat"
                   else {"type": "function_call_output", "call_id": "search"})
        row = {"title": COMPANY, "link": "https://example.test", "snippet": "title"}
        def request(body):
            return {"model": "test", "litellm_logging_obj": request_owner(),
                    "messages" if api == "chat" else "input": [{**message, field: body}]}
        call = "acompletion" if api == "chat" else "aresponses"
        for extra in ({}, {"detail": {"title": "x"}}, {PERSON: "x"}):
            text = json.dumps([{**row, **extra}], ensure_ascii=False)
            scope["trusted_inputs"] = {"search": {"kind": "research_search",
                "text_sha256": hashlib.sha256(text.encode()).hexdigest()}}
            data = request(text)
            if extra:
                with pytest.raises(ContextUnavailable):
                    await guard.async_pre_call_hook(auth, DualCache(), data, call)
                continue
            await guard.async_pre_call_hook(auth, DualCache(), data, call)
            result, = json.loads(data.get("messages", data.get("input"))[0][field])
            assert result.keys() == row.keys()
            assert MARKER.fullmatch(result["title"]) and MARKER.fullmatch(result["snippet"])
            assert result["link"] == row["link"]
            _release(data)
            with pytest.raises(ContextUnavailable):
                await guard.async_pre_call_hook(auth, DualCache(), request(text + " "), call)
            with pytest.raises(ContextUnavailable):
                await guard.async_pre_call_hook(auth, DualCache(), request(text.replace("example", "other")), call)
    asyncio.run(run())


@pytest.mark.parametrize("api", ["chat", "responses"])
@pytest.mark.parametrize("name", ["search_web", "search_knowledge_bases"])
def test_signed_search_argument_keys_only_at_native_root(api, name):
    from proxy_fixture import fixture_auth

    async def run():
        guard = FixedDetector("http://127.0.0.1:1", server_secret="test-server-secret-at-least-32-bytes")
        auth = stamp_fixture_scope(UserAPIKeyAuth(user_id="shared-payer"))
        scope = auth._fixture_anonymizer_scope
        scope["protocol_calls"] = {"search": {"name": name}}
        session, _ = guard.contexts.acquire(scope["actor_id"], scope["context_id"])
        session.token("query", "PER")
        guard.contexts.release(scope["actor_id"], scope["context_id"], session)
        tools = []
        if name == "search_web":  # Historical search with web tools now disabled.
            scope["trusted_inputs"] = {"search": {"kind": "research_search",
                "text_sha256": hashlib.sha256(b"[]").hexdigest()}}
        else:
            spec = {"name": name, "parameters": {"type": "object", "properties": {"query": {"type": "string"}}}}
            tool = {"type": "function", "function": spec} if api == "chat" else {"type": "function", **spec}
            tools.append(tool)
            scope["schema_roles"] = {name: {"name": True, "public_schema": True,
                "schema_digest": fixture_auth.anonymizer_tool_digest(tool)}}
        for case in ("valid", "nested", "extra", "user", "foreign"):
            payload = {"query": COMPANY}
            if case == "nested":
                payload["query"] = dict(payload)
            if case == "extra":
                payload[PERSON] = "x"
            raw = json.dumps(payload, ensure_ascii=False)
            identifier = "other" if case == "foreign" else "search"
            function = {"name": name, "arguments": raw}
            data = {"model": "test", "litellm_logging_obj": request_owner(), "tools": tools}
            if api == "chat":
                messages = data["messages"] = [{"role": "assistant", "tool_calls": [
                    {"type": "function", "id": identifier, "function": function}]},
                    {"role": "tool", "tool_call_id": "search", "content": "[]"}]
            else:
                function.update(type="function_call", call_id=identifier)
                messages = data["input"] = [function, {"type": "function_call_output", "call_id": "search", "output": "[]"}]
            if case == "user":
                messages.append({"role": "user", "content": raw})
            run_hook = guard.async_pre_call_hook(auth, DualCache(), data, "acompletion" if api == "chat" else "aresponses")
            if case != "valid":
                with pytest.raises(ContextUnavailable, match="машинном ключе"):
                    await run_hook
                continue
            await run_hook
            call = messages[0]["tool_calls"][0]["function"] if api == "chat" else messages[0]
            masked = json.loads(call["arguments"])
            assert set(masked) == {"query"} and session.restore(masked["query"]) == COMPANY
            assert MARKER.fullmatch(masked["query"])
            _release(data)
    asyncio.run(run())


def test_signed_gemini_server_side_invocation_replays_known_masked_state_exactly():
    async def run():
        guardrail = FixedDetector("http://127.0.0.1:1", server_secret="test-server-secret-at-least-32-bytes")
        first = {"litellm_logging_obj": request_owner()}
        bind_component_context(guardrail, first)
        await guardrail.apply_guardrail(inputs={"texts": [PERSON, COMPANY]}, request_data=first, input_type="request")
        state = first["litellm_logging_obj"]._corp_anonymizer_request
        person = next(token for token, value in state.values.items() if value == PERSON)
        company = next(token for token, value in state.values.items() if value == COMPANY)
        _release(first)
        invocation = {"id": "opaque", "tool_type": "google_search", "args": {"query": person},
                      "response": {"text": company}, "thought_signature": "sig-a", "response_thought_signature": "sig-b"}
        snapshot = json.dumps(invocation, sort_keys=True)
        data = {"model": "test", "litellm_logging_obj": request_owner(), "messages": [
            {"role": "assistant", "content": "", "provider_specific_fields": {"server_side_tool_invocations": [invocation]}}]}
        auth = stamp_fixture_scope(UserAPIKeyAuth(user_id="shared-payer"))
        await guardrail.async_pre_call_hook(auth, DualCache(), data, "acompletion")
        assert json.dumps(invocation, sort_keys=True) == snapshot
        _release(data)
    asyncio.run(run())


@pytest.mark.parametrize("api", ["chat", "responses"])
@pytest.mark.parametrize("origin", ["bound", "foreign", "user"])
def test_task_result_enum_and_counts_require_the_bound_native_result(monkeypatch, api, origin):
    from proxy_fixture import fixture_auth

    async def run():
        guardrail = FixedDetector("http://127.0.0.1:1", server_secret="test-server-secret-at-least-32-bytes")
        monkeypatch.setattr(fixture_auth, "anonymizer_opaque_bindings", lambda data: [], raising=False)
        auth = stamp_fixture_scope(UserAPIKeyAuth(user_id="shared-payer"))
        scope = auth._fixture_anonymizer_scope
        task = {"type": "object", "properties": {"content": {"type": "string"},
            "status": {"type": "string", "enum": ["pending", "in_progress", "completed"]}}}
        spec = {"name": "create_tasks", "parameters": {"type": "object", "properties": {
            "tasks": {"type": "array", "items": task}}}}
        tool = {"type": "function", "function": spec} if api == "chat" else {"type": "function", **spec}
        scope.update(chat_id=scope["context_id"], message_id="answer", call_id="current", model="test",
            saved_checkpoint=True, protocol_calls={"task-call": {"name": "create_tasks"}},
            schema_roles={"create_tasks": {"name": True, "public_schema": True,
                "schema_digest": fixture_auth.anonymizer_tool_digest(tool)}})
        session, _ = guardrail.contexts.acquire(scope["actor_id"], scope["context_id"])
        private = session.token("pending", "PER")
        previous = {"call_id": "previous", "model": "test", "chat_id": scope["chat_id"], "message_id": "opening"}
        scope.update(continuity="existing", inventory=session.inventory(),
                     checkpoints=[{"receipt": {"producer": previous}, "checkpoint": session.checkpoint(previous)}])
        guardrail.contexts.release(scope["actor_id"], scope["context_id"], session)
        summary = {"total": 1, "pending": 1, "in_progress": 0, "completed": 0}
        result = json.dumps({"tasks": [{"status": "pending", "content": PERSON, "note": "pending"}], "summary": summary})
        call = "foreign" if origin == "foreign" else "task-call"
        message = ({"role": "tool", "tool_call_id": call, "content": result} if api == "chat" else
                   {"type": "function_call_output", "call_id": call, "output": result})
        if origin == "user":
            message = {"role": "user", "tool_call_id": call, "content": result}
        key = "messages" if api == "chat" else "input"
        data = {"model": "test", "litellm_logging_obj": request_owner(), key: [message], "tools": [tool]}
        if origin == "user":
            with pytest.raises(ContextUnavailable, match="машинном ключе"):
                await guardrail.async_pre_call_hook(auth, DualCache(), data, "acompletion" if api == "chat" else "aresponses")
            return
        await guardrail.async_pre_call_hook(auth, DualCache(), data, "acompletion" if api == "chat" else "aresponses")
        final = json.loads(data[key][0]["content" if api == "chat" else "output"])
        expected = summary if origin == "bound" else {private if k == "pending" else k: v for k, v in summary.items()}
        assert final["summary"] == expected
        row, = final["tasks"]
        assert row["status"] == ("pending" if origin == "bound" else private) and row["note"] == private
        assert MARKER.fullmatch(row["content"]) and session.restore(row["content"]) == PERSON
        _release(data)
    asyncio.run(run())


@pytest.mark.parametrize("api", ["chat", "responses"])
@pytest.mark.parametrize("permission", ["none", "masked_office", "protocol_only"])
def test_native_tool_output_json_keys_are_data_without_new_public_authority(api, permission):
    async def run():
        from proxy_fixture import fixture_auth

        guard = FixedDetector("http://127.0.0.1:1", server_secret="test-server-secret-at-least-32-bytes")
        auth = stamp_fixture_scope(UserAPIKeyAuth(user_id="shared-payer"))
        if api == "responses":
            auth.request_route = "/v1/responses"
        scope = auth._fixture_anonymizer_scope
        session, _ = guard.contexts.acquire(scope["actor_id"], scope["context_id"])
        marker = session.token("issues", "PER")
        guard.contexts.release(scope["actor_id"], scope["context_id"], session)
        payload = {"count": 1, "issues": [{"code": "example", "message": COMPANY, PERSON: [{'quoted\\\\key\\n' + COMPANY: "issues"}, 7]}],
                   "last": "ordinary"}
        text = json.dumps(payload, ensure_ascii=True)
        if permission == "masked_office":
            scope["trusted_inputs"] = {"inspect": {"kind": "masked_office", "file_id": "file1",
                "source_sha256": "a" * 64, "text_sha256": hashlib.sha256(text.encode()).hexdigest()}}
        tools = []
        if permission == "protocol_only":
            spec = {"name": "inspect_office_document", "parameters": {"type": "object", "properties": {
                "command": {"enum": ["view"]}, "mode": {"enum": ["issues"]}}}}
            tool = {"type": "function", "function": spec} if api == "chat" else {"type": "function", **spec}
            tools.append(tool)
            scope.update(protocol_calls={"inspect": {"name": spec["name"]}}, schema_roles={spec["name"]: {
                "name": True, "public_schema": True, "schema_digest": fixture_auth.anonymizer_tool_digest(tool)}})
        field = "content" if api == "chat" else "output"
        message = ({"role": "tool", "tool_call_id": "inspect", field: text} if api == "chat" else
                   {"type": "function_call_output", "call_id": "inspect", field: text})
        prior = {"role": "user", "content": "Original question"}
        after = {"role": "user", "content": "Continue"}
        untouched = copy.deepcopy([prior, after])
        data = {"model": "test", "litellm_logging_obj": request_owner(), "tools": tools,
                "messages" if api == "chat" else "input": [prior, message, after]}
        await guard.async_pre_call_hook(auth, DualCache(), data, "acompletion" if api == "chat" else "aresponses")
        masked = json.loads(message[field])
        assert list(masked) == ["count", marker, "last"]
        assert PERSON not in message[field] and COMPANY not in message[field]
        assert masked[marker][0]["message"] != COMPANY and masked[marker][0]["code"] == "example"
        assert [prior, after] == untouched
        if api == "chat":
            response = ModelResponse(model="test", choices=[{"index": 0, "message": {
                "role": "assistant", "content": message[field]}, "finish_reason": "stop"}])
        else:
            response = {"model": "test", "status": "completed", "error": None, "output": [{
                "type": "message", "id": "answer", "role": "assistant",
                "content": [{"type": "output_text", "text": message[field], "annotations": []}]}]}
        raw = response.model_dump() if api == "chat" else copy.deepcopy(response)
        served = await guard.async_post_call_success_hook(data=data, user_api_key_dict=auth, response=response)
        content = served.choices[0].message.content if api == "chat" else served["output"][0]["content"][0]["text"]
        assert json.loads(content, object_pairs_hook=list) == json.loads(text, object_pairs_hook=list)
        assert (response.model_dump() if api == "chat" else response) == raw
        _release(data)
    asyncio.run(run())


@pytest.mark.parametrize("api", ["chat", "responses"])
def test_same_json_key_in_native_function_arguments_stays_immutable(api):
    async def run():
        guard = FixedDetector("http://127.0.0.1:1", server_secret="test-server-secret-at-least-32-bytes")
        auth = stamp_fixture_scope(UserAPIKeyAuth(user_id="shared-payer"))
        scope = auth._fixture_anonymizer_scope
        session, _ = guard.contexts.acquire(scope["actor_id"], scope["context_id"])
        session.token("issues", "PER")
        guard.contexts.release(scope["actor_id"], scope["context_id"], session)
        function = {"name": "inspect_office_document", "arguments": '{"count":1,"issues":[]}'}
        message = ({"role": "assistant", "tool_calls": [{"type": "function", "id": "inspect", "function": function}]}
                   if api == "chat" else {"type": "function_call", "call_id": "inspect", **function})
        data = {"model": "test", "litellm_logging_obj": request_owner(),
                "messages" if api == "chat" else "input": [message]}
        with pytest.raises(ContextUnavailable):
            await guard.async_pre_call_hook(auth, DualCache(), data, "acompletion" if api == "chat" else "aresponses")
    asyncio.run(run())


@pytest.mark.parametrize("api", ["chat", "responses"])
@pytest.mark.parametrize("trusted", [False, True])
def test_old_tool_value_receipt_does_not_admit_marker_keys(api, trusted):
    async def run():
        guard = FixedDetector("http://127.0.0.1:1", server_secret="test-server-secret-at-least-32-bytes")
        auth = stamp_fixture_scope(UserAPIKeyAuth(user_id="shared-payer"))
        scope = auth._fixture_anonymizer_scope
        session, _ = guard.contexts.acquire(scope["actor_id"], scope["context_id"])
        original = session.token(PERSON, "PER")
        guard.contexts.release(scope["actor_id"], scope["context_id"], session)
        text = json.dumps({original: original})
        if trusted:
            scope["trusted_inputs"] = {"inspect": {"kind": "masked_office", "file_id": "file1",
                "source_sha256": "a" * 64, "text_sha256": hashlib.sha256(text.encode()).hexdigest()}}
        field = "content" if api == "chat" else "output"
        message = ({"role": "tool", "tool_call_id": "inspect", field: text} if api == "chat" else
                   {"type": "function_call_output", "call_id": "inspect", field: text})
        data = {"model": "test", "litellm_logging_obj": request_owner(),
                "messages" if api == "chat" else "input": [message]}
        await guard.async_pre_call_hook(auth, DualCache(), data, "acompletion" if api == "chat" else "aresponses")
        key, = json.loads(message[field])
        value = json.loads(message[field])[key]
        assert MARKER.fullmatch(key)["kind"] == "LIT" and session.restore(key) == original
        assert key != original and session.restore(key) != PERSON
        if trusted:
            assert value == original
        else:
            assert session.restore(value) == original
        _release(data)
    asyncio.run(run())


@pytest.mark.parametrize("api", ["chat", "responses"])
@pytest.mark.parametrize("body", ['{"issues":1,"issues":2}', '{"issues":1,"\\u0069ssues":2}'])
def test_native_tool_output_duplicate_decoded_keys_fail_without_writeback(api, body):
    async def run():
        guard = FixedDetector("http://127.0.0.1:1", server_secret="test-server-secret-at-least-32-bytes")
        auth = stamp_fixture_scope(UserAPIKeyAuth(user_id="shared-payer"))
        field = "content" if api == "chat" else "output"
        message = ({"role": "tool", "tool_call_id": "inspect", field: body} if api == "chat" else
                   {"type": "function_call_output", "call_id": "inspect", field: body})
        data = {"model": "test", "litellm_logging_obj": request_owner(),
                "messages" if api == "chat" else "input": [message]}
        with pytest.raises(ContextUnavailable, match="JSON"):
            await guard.async_pre_call_hook(auth, DualCache(), data, "acompletion" if api == "chat" else "aresponses")
        assert message[field] == body
    asyncio.run(run())


@pytest.mark.parametrize("legacy", [False, True])
def test_known_json_tool_result_does_not_depend_on_repeated_ner(legacy):
    async def run():
        guardrail = FixedDetector("http://127.0.0.1:1", server_secret="test-server-secret-at-least-32-bytes")
        first = {"litellm_logging_obj": request_owner()}
        bind_component_context(guardrail, first)
        state = first["litellm_logging_obj"]._corp_anonymizer_request
        office = "ул. Офисная, 17"
        home = "ул. Жилая, 23"
        if legacy:
            from test_context import legacy_checkpoint
            old = Session(guardrail.server_secret, state.session.actor, state.session.context)
            old_markers = [old.token(COMPANY, "ORGANIZATION"), old.token(office, "LOCATION"),
                           old.token(home, "LOCATION"), old.token(PERSON, "ORGANIZATION")]
            producer = {"call_id": "old-dispatch", "model": "test", "chat_id": "old-chat", "message_id": "answer"}
            raw_call = json.dumps({"query": old_markers[0] + ", " + old_markers[1]})
            served_call = json.dumps({"query": COMPANY + ", " + office}, ensure_ascii=False)
            old.record_call(producer, "call1", "research", raw_call, served_call)
            sources = state.session.import_checkpoint(legacy_checkpoint(old, producer), producer)
            assert state.session.replay_arguments("call1", "research", served_call, sources=sources) == raw_call

        async def confirmed(texts, *, ad_hoc_recognizers=(), context=(), source_kind="text"):
            # Model-independent synthetic detector response: with current
            # evidence the old LOC address and ORG person can gain private types.
            recognizers = [*ad_hoc_recognizers,
                           {"supported_entity": "PERSON", "deny_list": [PERSON]},
                           {"supported_entity": "ADDRESS", "deny_list": [home]}]
            return [fixture_detector_spans(text, ad_hoc_recognizers=recognizers,
                                           context=context, base_ner=False) for text in texts]
        guardrail.detect_many = confirmed
        original = f"Компания: {COMPANY}; офис: {office}; адрес проживания: {home}; ФИО: {PERSON}"
        masked = (await guardrail.apply_guardrail(inputs={"texts": [original]}, request_data=first, input_type="request"))["texts"][0]
        assert COMPANY in masked and office in masked and PERSON not in masked and home not in masked
        assert {m["kind"] for m in MARKER.finditer(masked)} == {"ADR", "PER"}
        if legacy:
            restored = await guardrail.apply_guardrail(inputs={"texts": old_markers}, request_data=first, input_type="response")
            assert restored["texts"] == [COMPANY, office, home, PERSON]
        person_marker = next(m.group() for m in MARKER.finditer(masked) if m["kind"] == "PER")
        home_marker = next(m.group() for m in MARKER.finditer(masked) if m["kind"] == "ADR")
        _release(first)
        calls = []
        async def miss(texts, *, ad_hoc_recognizers=(), context=(), source_kind="text"):
            calls.append((list(texts), ad_hoc_recognizers, list(context)))
            return [fixture_detector_spans(text, ad_hoc_recognizers=ad_hoc_recognizers,
                                           context=context, base_ner=False) for text in texts]
        guardrail.detect_many = miss
        owner = request_owner()
        raw = json.dumps({"company": COMPANY, "office": office, "person": PERSON, "home": home}, ensure_ascii=True)
        data = {"model": "test", "litellm_logging_obj": owner,
                "messages": [{"role": "tool", "tool_call_id": "call1", "content": raw}]}
        auth = stamp_fixture_scope(UserAPIKeyAuth(user_id="shared-payer"))
        await guardrail.async_pre_call_hook(auth, DualCache(), data, "acompletion")
        rewritten = json.loads(data["messages"][0]["content"])
        assert rewritten == {"company": COMPANY, "office": office, "person": person_marker, "home": home_marker}
        assert any(PERSON in texts and context == ["person"] and
                   {"supported_entity": "PER", "supported_language": "ru", "deny_list": [PERSON]} in known
                   for texts, known, context in calls)
        assert any(home in texts and context == ["home"] and
                   {"supported_entity": "ADR", "supported_language": "ru", "deny_list": [home]} in known
                   for texts, known, context in calls)
        assert not any(item["supported_entity"] in {"ORG", "LOC"} for _, known, _ in calls for item in known)
        _release(data)
    asyncio.run(run())


@pytest.mark.parametrize("encoded", [True, False])
@pytest.mark.parametrize("private", [True, False])
def test_filename_with_session_value_binds_only_exact_approved_private_url(encoded, private):
    async def run():
        guardrail = FixedDetector("http://127.0.0.1:1", server_secret="test-server-secret-at-least-32-bytes")
        data = {"litellm_logging_obj": request_owner()}
        bind_component_context(guardrail, data)
        state = data["litellm_logging_obj"]._corp_anonymizer_request
        state.token("ПАО «Ветроград»", "ORG")
        if private:
            state.token("Ветроград", "PER")
        url = "https://example.test/files/Условия_Ветроград_ред5.pdf"
        other = "https://example.test/files/Условия_Ветроградский_ред5.pdf"
        if encoded:
            url, other = quote(url, safe=":/"), quote(other, safe=":/")
        state.scope["url_hashes"] = [hashlib.sha256(url.encode()).hexdigest()]
        state.scope["operations"]["fetch_url"] = {"operation": "research_fetch"}
        raw = json.dumps({"url": url}, ensure_ascii=False)
        masked = await guardrail.apply_guardrail(inputs={"texts": [raw, other]}, request_data=data, input_type="request")
        args, unrelated = masked["texts"]
        marker = json.loads(args)["url"]
        assert unrelated == other
        if not private:
            assert marker == url
            assert state.session.urls == {}
            _release(data)
            return
        assert MARKER.fullmatch(marker)["kind"] == "DAT" and state.restore(marker) == url
        assert json.loads(guardrail._arguments(args, state, name="fetch_url")) == {"url": url}
        state.scope["url_hashes"] = [hashlib.sha256(other.encode()).hexdigest()]
        with pytest.raises(ContextUnavailable, match="URL"):
            guardrail._arguments(args, state, name="fetch_url")
        _release(data)
    asyncio.run(run())


@pytest.mark.parametrize("detected", [False, True])
def test_approved_source_url_with_ambiguous_name_binds_only_its_exact_spelling(detected):
    async def run():
        guardrail = FixedDetector("http://127.0.0.1:1", server_secret="test-server-secret-at-least-32-bytes")
        data = {"litellm_logging_obj": request_owner()}
        bind_component_context(guardrail, data)
        state = data["litellm_logging_obj"]._corp_anonymizer_request
        person = state.token("Atlas", "PER")
        address = state.token("Atlas", "ADR")
        if not detected:
            guardrail.detect_many = AsyncMock(return_value=[[]])
        url = "https://example.test/Atlas/policy"
        state.scope["url_hashes"] = [hashlib.sha256(url.encode()).hexdigest()]
        state.scope["operations"]["fetch"] = {"operation": "research_fetch"}
        result = await guardrail.apply_guardrail(inputs={"texts": [url]}, request_data=data, input_type="request")
        masked = result["texts"][0]
        assert masked == url.replace("Atlas", address if detected else state.token("Atlas", "DAT"))
        assert json.loads(guardrail._arguments(json.dumps({"url": masked}), state, name="fetch"))["url"] == url
        with pytest.raises(ContextUnavailable, match="URL"):
            guardrail._arguments(json.dumps({"url": masked + "/other"}), state, name="fetch")
        with pytest.raises(ContextUnavailable, match="URL"):
            guardrail._arguments(json.dumps({"url": url.replace("Atlas", person)}), state, name="fetch")
        _release(data)
    asyncio.run(run())


def test_percent_encoded_source_url_is_masked_as_whole_exact_uri():
    async def run():
        guardrail = FixedDetector("http://127.0.0.1:1", server_secret="test-server-secret-at-least-32-bytes")
        data = {"litellm_logging_obj": request_owner()}
        bind_component_context(guardrail, data)
        state = data["litellm_logging_obj"]._corp_anonymizer_request
        original = "https://example.test/" + quote(PERSON, safe="") + "?mode=exact%2Bvalue"
        state.scope["url_hashes"] = [hashlib.sha256(original.encode()).hexdigest()]
        state.scope["operations"]["fetch"] = {"operation": "research_fetch"}
        result = await guardrail.apply_guardrail(inputs={"texts": ["Источник " + original]}, request_data=data, input_type="request")
        marker = result["texts"][0].removeprefix("Источник ")
        assert MARKER.fullmatch(marker) and state.values[marker] == original
        assert json.loads(guardrail._arguments(json.dumps({"url": marker}), state, name="fetch"))["url"] == original
        _release(data)
    asyncio.run(run())


@pytest.mark.parametrize("api", ["chat", "responses"])
@pytest.mark.parametrize("numeric", [False, True])
def test_known_inn_next_turn_respects_actual_json_key_and_preserves_exact_map(api, numeric):
    async def run():
        guardrail = FixedDetector("http://127.0.0.1:1", server_secret="test-server-secret-at-least-32-bytes")
        auth = stamp_fixture_scope(UserAPIKeyAuth(user_id="shared-payer"))
        first = {"model": "test", "litellm_logging_obj": request_owner(),
                 "messages": [{"role": "user", "content": "ИНН: " + KNOWN_INN}]}
        await guardrail.async_pre_call_hook(auth, DualCache(), first, "acompletion")
        marker = MARKER.search(first["messages"][0]["content"]).group()
        assert marker.startswith("[[INN:")
        _release(first)
        value = int(KNOWN_INN) if numeric else KNOWN_INN
        # Actual decoded keys come from the source JSON, including escaped
        # Unicode and quoted values, rather than any metadata/context flag.
        raw = json.dumps({"Код заказа": value, "order_id": value, "ИНН": value, "company": COMPANY,
                          "nested": {"Код заказа": PERSON}}, ensure_ascii=True)
        if api == "chat":
            data = {"model": "test", "litellm_logging_obj": request_owner(), "messages": [
                {"role": "assistant", "content": None, "tool_calls": [{"id": "call_json", "type": "function",
                    "function": {"name": "lookup", "arguments": "{}"}}]},
                {"role": "tool", "tool_call_id": "call_json", "content": raw}]}
        else:
            data = {"model": "test", "litellm_logging_obj": request_owner(), "input": [
                {"type": "function_call", "id": "fc_json", "call_id": "call_json", "name": "lookup", "arguments": "{}"},
                {"type": "function_call_output", "call_id": "call_json", "output": raw}]}
        await guardrail.async_pre_call_hook(auth, DualCache(), data, "acompletion" if api == "chat" else "aresponses")
        raw_outbound = (next(message["content"] for message in data["messages"] if message.get("role") == "tool")
                        if api == "chat" else next(item["output"] for item in data["input"] if item.get("type") == "function_call_output"))
        outbound = json.loads(raw_outbound)
        assert outbound["Код заказа"] == outbound["order_id"] == outbound["ИНН"]
        assert KNOWN_INN not in raw_outbound
        issued, base = MARKER.fullmatch(outbound["ИНН"]), MARKER.fullmatch(marker)
        assert issued and base
        assert base["json_type"] is None and base["case"] is None
        assert tuple(issued[key] for key in ("kind", "size", "proof")) == tuple(base[key] for key in ("kind", "size", "proof"))
        assert issued["json_type"] == ("jint" if numeric else None) and issued["case"] is None
        if not numeric:
            assert outbound["ИНН"] == marker  # String occurrences reuse the exact issued base.
        assert MARKER.fullmatch(outbound["company"])
        assert MARKER.fullmatch(outbound["nested"]["Код заказа"])  # Numeric label is not a PERSON exemption.
        state = data["litellm_logging_obj"]._corp_anonymizer_request
        assert state.restore(outbound["ИНН"]) == KNOWN_INN
        restored = json.loads(guardrail._restore_text(raw_outbound, state))
        assert restored["ИНН"] == value and type(restored["ИНН"]) is type(value)
        assert restored["Код заказа"] == value and type(restored["Код заказа"]) is type(value)
        assert restored["order_id"] == value and type(restored["order_id"]) is type(value)
        _release(data)
    asyncio.run(run())


def test_known_derived_person_spelling_in_new_source_gets_exact_base_not_previous_identity():
    async def run():
        guardrail = FixedDetector("http://127.0.0.1:1", server_secret="test-server-secret-at-least-32-bytes")
        data = {"litellm_logging_obj": request_owner()}
        bind_component_context(guardrail, data)
        state = data["litellm_logging_obj"]._corp_anonymizer_request
        original = state.session.token("Александр Петров", "PERSON")
        rendered_marker = original[:-2] + "|gent]]"
        rendered = state.restore(rendered_marker)
        assert rendered == "Александра Петрова"
        # This could be a new woman, even when it equals a previous rendered
        # spelling. No role, signature on unrelated bytes, or alias grants identity.
        result = await guardrail.apply_guardrail(inputs={"texts": [rendered]}, request_data=data, input_type="request")
        exact = result["texts"][0]
        assert exact == state.session.token(rendered, "PERSON")
        assert exact != rendered_marker and exact != original and "|gent" not in exact
        assert state.restore(exact) == rendered
        assert state.restore(rendered_marker) == rendered
        _release(data)
    asyncio.run(run())


@pytest.mark.parametrize("value", [KNOWN_INN, int(KNOWN_INN), PERSON, COMPANY])
def test_known_json_scalar_result_has_no_ancestor_or_caller_context_exemption(value):
    async def run():
        guardrail = FixedDetector("http://127.0.0.1:1", server_secret="test-server-secret-at-least-32-bytes")
        first = {"litellm_logging_obj": request_owner()}
        bind_component_context(guardrail, first)
        await guardrail.apply_guardrail(inputs={"texts": ["ИНН: " + KNOWN_INN, PERSON, COMPANY]},
                                        request_data=first, input_type="request")
        _release(first)
        async def miss(texts, *, ad_hoc_recognizers=(), context=(), source_kind="text"):
            assert not context  # No immediate JSON field exists for this scalar.
            return [fixture_detector_spans(text, ad_hoc_recognizers=ad_hoc_recognizers,
                                           base_ner=False) for text in texts]
        guardrail.detect_many = miss
        data = {"model": "test", "litellm_logging_obj": request_owner(), "messages": [
            {"role": "tool", "tool_call_id": "call_scalar", "content": json.dumps(value, ensure_ascii=True)}]}
        auth = stamp_fixture_scope(UserAPIKeyAuth(user_id="shared-payer"))
        await guardrail.async_pre_call_hook(auth, DualCache(), data, "acompletion")
        rewritten = json.loads(data["messages"][0]["content"])
        if value == COMPANY:
            assert rewritten == COMPANY  # Legacy organization mappings do not mask new source text.
        else:
            assert MARKER.fullmatch(rewritten)
        assert data["litellm_logging_obj"]._corp_anonymizer_request.restore(rewritten) == str(value)
        _release(data)
    asyncio.run(run())


def test_gemini_raw_case_tool_output_is_preserved_while_served_copy_is_restored():
    async def run():
        guardrail = FixedDetector("http://127.0.0.1:1", server_secret="test-server-secret-at-least-32-bytes")
        data = {"litellm_logging_obj": request_owner()}
        bind_component_context(guardrail, data)
        await guardrail.apply_guardrail(inputs={"texts": [PERSON]}, request_data=data, input_type="request")
        state = data["litellm_logging_obj"]._corp_anonymizer_request
        marker = next(token for token, value in state.values.items() if value == PERSON)[:-2] + "|datv]]"
        identifier = _encode_tool_call_id_with_signature("call_native", "opaque-base64-signature")
        raw = {"role": "assistant", "content": None, "tool_calls": [{"id": identifier,
            "type": "function", "function": {"name": "research", "arguments": json.dumps({"query": marker})}}]}
        response = ModelResponse(model="test", choices=[{"index": 0, "message": raw, "finish_reason": "tool_calls"}])
        snapshot = response.model_dump()
        native_before = convert_to_gemini_tool_call_invoke(response.choices[0].message.model_dump(), model="gemini-3-flash-preview")
        auth = stamp_fixture_scope(UserAPIKeyAuth(user_id="shared-payer"))
        served = await guardrail.async_post_call_success_hook(data, auth, response)
        served_args = served.choices[0].message.tool_calls[0].function.arguments
        assert json.loads(served_args) == {"query": "Ивану Петрову"}
        # The native raw model object remains reversible. Reconstructing it
        # from unverified served plaintext on the next HTTP turn is a separate,
        # unresolved protocol-source binding, not an authority of role=assistant.
        native_after = convert_to_gemini_tool_call_invoke(response.choices[0].message.model_dump(), model="gemini-3-flash-preview")
        assert native_after == native_before
        assert response.model_dump() == snapshot and served is not response
        assert response.choices[0].message.tool_calls[0].id == identifier
        assert response.choices[0].message.tool_calls[0].function.arguments == json.dumps({"query": marker})
        assert state.restore(marker) == "Ивану Петрову"
        _release(data)
    asyncio.run(run())


@pytest.mark.parametrize("signed", [False, True])
def test_history_thinking_and_reasoning_items_are_scanned_without_rewriting_signed_protocol(signed):
    async def run():
        guardrail = FixedDetector("http://127.0.0.1:1", server_secret="test-server-secret-at-least-32-bytes")
        block = {"type": "thinking", "thinking": PERSON, **({"signature": "opaque"} if signed else {})}
        data = {"model": "test", "litellm_logging_obj": request_owner(), "messages": [
            {"role": "assistant", "content": "", "thinking_blocks": [block], "reasoning_items": [
                {"type": "reasoning", "id": "rs1", "encrypted_content": "cipher", "summary": [{"type": "summary_text", "text": PERSON}]}]}]}
        auth = stamp_fixture_scope(UserAPIKeyAuth(user_id="shared-payer"))
        if signed:
            with pytest.raises(ContextUnavailable, match="Подписанная история"):
                await guardrail.async_pre_call_hook(auth, DualCache(), data, "acompletion")
            assert block == {"type": "thinking", "thinking": PERSON, "signature": "opaque"}
        else:
            await guardrail.async_pre_call_hook(auth, DualCache(), data, "acompletion")
            assert PERSON not in block["thinking"]
            item = next(message for message in data["messages"] if message.get("role") == "assistant")["reasoning_items"][0]
            assert PERSON not in item["summary"][0]["text"]
            assert item["id"] == "rs1" and item["encrypted_content"] == "cipher"
            _release(data)
    asyncio.run(run())


async def _responses_receipt_proxy(monkeypatch, *, stream):
    from unittest.mock import Mock
    from litellm.proxy.hooks.responses_id_security import ResponsesIDSecurity
    from litellm.proxy.utils import ProxyLogging
    from guardrail import CorporateAnonymizer
    from proxy_fixture import fixture_auth

    # LiteLLM discovers the headers hook only on the concrete callback class.
    monkeypatch.setattr(CorporateAnonymizer, "detect_many", FixedDetector.detect_many)
    guardrail = CorporateAnonymizer("http://127.0.0.1:1", server_secret="test-server-secret-at-least-32-bytes",
        detector_token="synthetic-detector-token-at-least-32-bytes", allow_http_loopback=True,
        guardrail_name="masked", default_on=True, event_hook="post_call")
    monkeypatch.setenv("LITELLM_SALT_KEY", "test-signing-key")
    security = ResponsesIDSecurity(general_settings_reader=lambda: {})
    proxy = ProxyLogging(DualCache())
    monkeypatch.setattr("litellm.callbacks", [guardrail, security])
    signer = Mock(side_effect=lambda actor, **fields: fields)
    monkeypatch.setattr(fixture_auth, "anonymizer_receipt_signer", signer, raising=False)
    auth = stamp_fixture_scope(UserAPIKeyAuth(user_id="employee", request_route="/v1/responses"))
    scope = auth._fixture_anonymizer_scope
    scope.update(chat_id=scope["context_id"], message_id="answer", call_id="dispatch", model="test")
    data = {"model": "test", "input": "hello", "stream": stream, "litellm_logging_obj": request_owner(stream=stream)}
    await guardrail.async_pre_call_hook(auth, DualCache(), data, "aresponses")
    return proxy, auth, data, signer


@pytest.mark.parametrize("replace", [False, True])
def test_nonstream_receipt_signs_only_served_responses_id(monkeypatch, replace):
    from litellm.types.llms.openai import ResponsesAPIResponse

    async def run():
        proxy, auth, data, signer = await _responses_receipt_proxy(monkeypatch, stream=False)
        raw = ResponsesAPIResponse(id="resp_test", created_at=1, model="test", status="completed", output=[])
        served = await proxy.post_call_success_hook(data=data, user_api_key_dict=auth, response=raw)
        assert served.id != raw.id
        signer.assert_not_called()
        final = copy.deepcopy(served) if replace else served
        await proxy.post_call_response_headers_hook(data=data, user_api_key_dict=auth, response=final)
        fields = final.model_dump().get("provider_specific_fields") or {}
        if replace:
            signer.assert_not_called()
            assert "corporate_anonymizer_receipt" not in fields
        else:
            signer.assert_called_once()
            assert fields["corporate_anonymizer_receipt"]["response_terminal"]["id"] == final.id
    asyncio.run(run())


@pytest.mark.parametrize("changed_id", [False, True])
def test_stream_receipt_binds_created_and_completed_responses_id(monkeypatch, changed_id):
    from litellm.types.llms.openai import ResponseCompletedEvent, ResponseCreatedEvent, ResponsesAPIResponse

    async def run():
        proxy, auth, data, signer = await _responses_receipt_proxy(monkeypatch, stream=True)

        async def events():
            yield ResponseCreatedEvent(type="response.created", response=ResponsesAPIResponse(
                id="resp_test", created_at=1, model="test", status="in_progress", output=[]))
            yield ResponseCompletedEvent(type="response.completed", response=ResponsesAPIResponse(
                id="resp_other" if changed_id else "resp_test", created_at=1, model="test", status="completed", output=[]))

        frames = proxy.async_post_call_streaming_iterator_hook(response=events(), user_api_key_dict=auth, request_data=data)
        created = await anext(frames)
        assert created.response.id != "resp_test"
        if changed_id:
            with pytest.raises(ContextUnavailable, match="Responses ID changed"):
                await anext(frames)
            assert all("response_terminal" not in call.kwargs for call in signer.call_args_list)
        else:
            completed, = [frame async for frame in frames]
            receipt = completed.model_dump()["provider_specific_fields"]["corporate_anonymizer_receipt"]
            assert receipt["response_terminal"]["id"] == completed.response.id == created.response.id
    asyncio.run(run())


@pytest.mark.parametrize("part_only", [False, True])
def test_buffered_response_parts_restore_visible_fields_and_keep_refusal(monkeypatch, part_only):
    from litellm.responses.streaming_iterator import build_synthetic_response_events
    from litellm.types.llms.openai import ResponsesAPIResponse

    async def run():
        proxy, auth, data, signer = await _responses_receipt_proxy(monkeypatch, stream=True)
        marker = data["litellm_logging_obj"]._corp_anonymizer_request.token(PERSON, "PER")
        response = ResponsesAPIResponse(id="resp_test", created_at=1, model="test", status="completed", output=[
            {"type": "reasoning", "id": "rs_test", "summary": [{"type": "summary_text", "text": marker}]},
            {"type": "message", "id": "msg_test", "role": "assistant", "status": "completed",
             "content": [{"type": "refusal", "refusal": marker}]}])
        frames = build_synthetic_response_events(transformed=response, logging_obj=None, chunk_size=5)
        if part_only:
            # A later incomplete projection cannot undo an observed refusal.
            frames = [frame for frame in frames if frame.type in (
                "response.created", "response.content_part.done", "response.completed")]
            frames[-1].response.output = []
        before = [frame.model_dump() for frame in frames]

        async def events():
            for frame in frames:
                yield frame

        served = [frame async for frame in proxy.async_post_call_streaming_iterator_hook(
            response=events(), user_api_key_dict=auth, request_data=data)]
        parts = {event.type: event.part.model_dump() for event in served if hasattr(event, "part")}
        assert parts["response.content_part.done"]["refusal"] == PERSON
        if not part_only:
            assert parts["response.content_part.added"]["refusal"] == PERSON
            assert parts["response.reasoning_summary_part.done"]["text"] == PERSON
        assert all("response_terminal" not in call.kwargs for call in signer.call_args_list)
        assert [frame.model_dump() for frame in frames] == before
    asyncio.run(run())


@pytest.mark.parametrize("api,output_kind", [("chat", "refusal"), ("responses", "text"), ("responses", "refusal")])
def test_visible_reasoning_refusal_and_opaque_fields(api, output_kind):
    async def run():
        guardrail = FixedDetector("http://127.0.0.1:1", server_secret="test-server-secret-at-least-32-bytes")
        owner = request_owner()
        auth = stamp_fixture_scope(UserAPIKeyAuth(user_id="shared-payer", request_route="/v1/chat/completions" if api == "chat" else "/v1/responses"))
        if api == "chat":
            data = {"model": "test", "litellm_logging_obj": owner, "messages": [
                {"role": "assistant", "content": PERSON, "reasoning_content": PERSON, "refusal": PERSON}]}
        else:
            data = {"model": "test", "litellm_logging_obj": owner, "input": [
                {"type": "reasoning", "id": "rs1", "encrypted_content": "opaque-ciphertext", "summary": [{"type": "summary_text", "text": PERSON}]},
                {"type": "message", "role": "assistant", "content": [{"type": "refusal", "refusal": PERSON}]},
                {"role": "user", "content": PERSON}]}
        await guardrail.async_pre_call_hook(auth, DualCache(), data, "acompletion" if api == "chat" else "aresponses")
        state = owner._corp_anonymizer_request
        marker = next(token for token, original in state.values.items() if original == PERSON)
        if api == "chat":
            assert PERSON not in data["messages"][0]["reasoning_content"]
            assert PERSON not in data["messages"][0]["refusal"]
            response = ModelResponse(model="test", choices=[{"index": 0, "message": {
                "role": "assistant", "content": marker, "reasoning_content": marker, "refusal": marker}, "finish_reason": "stop"}])
        else:
            assert data["input"][0]["encrypted_content"] == "opaque-ciphertext"
            assert PERSON not in data["input"][0]["summary"][0]["text"]
            assert PERSON not in data["input"][1]["content"][0]["refusal"]
            part = ({"type": "refusal", "refusal": marker} if output_kind == "refusal"
                    else {"type": "output_text", "text": marker, "annotations": []})
            response = {"model": "test", "status": "completed", "error": None, "output": [
                {"type": "reasoning", "id": "rs2", "encrypted_content": "opaque-" + marker, "summary": [{"type": "summary_text", "text": marker}]},
                {"type": "message", "id": "msg2", "role": "assistant", "content": [part]}]}
            if output_kind == "refusal":
                from fastapi import HTTPException

                raw_provider = copy.deepcopy(response)
                with pytest.raises(HTTPException) as denied:
                    await guardrail.async_post_call_success_hook(data, auth, response)
                assert denied.value.status_code == 503
                assert denied.value.detail["error"]["code"] == "provider_responses_refusal"
                assert PERSON not in json.dumps(denied.value.detail, ensure_ascii=False)
                assert response == raw_provider
                return
        restored = await guardrail.async_post_call_success_hook(data, auth, response)
        if api == "chat":
            assert restored.choices[0].message.reasoning_content == PERSON
            assert restored.choices[0].message.refusal == PERSON
        else:
            assert restored["output"][0]["summary"][0]["text"] == PERSON
            assert restored["output"][1]["content"][0]["text"] == PERSON
            assert restored["output"][0]["encrypted_content"] == "opaque-" + marker
            assert restored["output"][0]["id"] == "rs2"
    asyncio.run(run())


@pytest.mark.parametrize("api", ["chat", "responses"])
def test_live_visible_reasoning_and_refusal_deltas(api):
    async def run():
        guardrail = FixedDetector("http://127.0.0.1:1", server_secret="test-server-secret-at-least-32-bytes")
        data = {"litellm_logging_obj": request_owner(stream=True)}
        bind_component_context(guardrail, data)
        await guardrail.apply_guardrail(inputs={"texts": [PERSON]}, request_data=data, input_type="request")
        state = data["litellm_logging_obj"]._corp_anonymizer_request
        marker = next(token for token, value in state.values.items() if value == PERSON)
        if api == "chat":
            events = [ModelResponseStream(id="chat1", model="test", choices=[{"index": 0, "delta": {field: char}}])
                      for field in ("reasoning_content", "refusal") for char in "Текст " + marker]
            events.append(ModelResponseStream(id="chat1", model="test", choices=[{"index": 0, "delta": {}, "finish_reason": "stop"}], usage={"prompt_tokens": 5, "completion_tokens": 5, "total_tokens": 10}))
        else:
            events = []
            for kind in ("response.reasoning_summary_text.delta", "response.refusal.delta"):
                events.extend({"type": kind, "item_id": "item1", "output_index": 0, "content_index": 0, "delta": char}
                              for char in "Текст " + marker)
                field = "refusal" if "refusal" in kind else "text"
                events.append({"type": kind.replace(".delta", ".done"), "item_id": "item1", "output_index": 0, "content_index": 0, field: "Текст " + marker})
            events.append({"type": "response.completed", "response": {"output": [], "usage": {"input_tokens": 5, "output_tokens": 5, "total_tokens": 10}}})
        seen = []
        async def source():
            for event in events:
                seen.append(event)
                yield event
        output = []
        async for event in guardrail.async_post_call_streaming_iterator_hook(None, source(), data):
            output.append(event)
            if len(output) == 1:
                assert len(seen) == 1
        if api == "chat":
            for field in ("reasoning_content", "refusal"):
                assert "".join(getattr(event.choices[0].delta, field, None) or "" for event in output) == "Текст " + PERSON
            assert output[-1].usage.total_tokens == 10
        else:
            for kind in ("response.reasoning_summary_text.delta", "response.refusal.delta"):
                assert "".join(event["delta"] for event in output if event["type"] == kind) == "Текст " + PERSON
            assert output[-1]["response"]["usage"]["total_tokens"] == 10
    asyncio.run(run())


def test_tool_policy_blocks_originals_and_only_releases_verified_operation_fields():
    async def run():
        guardrail = FixedDetector("http://127.0.0.1:1", server_secret="test-server-secret-at-least-32-bytes")
        data = {"litellm_logging_obj": request_owner()}
        bind_component_context(guardrail, data)
        await guardrail.apply_guardrail(inputs={"texts": [PERSON, COMPANY]}, request_data=data, input_type="request")
        state = data["litellm_logging_obj"]._corp_anonymizer_request
        person = next(token for token, value in state.values.items() if value == PERSON)
        masked_tool = json.loads(guardrail._arguments(json.dumps({"command": PERSON}), state, name="open_terminal"))
        assert masked_tool == {"command": person}
        with pytest.raises(ContextUnavailable):
            guardrail._arguments(json.dumps({"query": person, "command": person}), state, name="research")
        state.scope["operations"]["delegate"] = {"operation": "delegate"}
        delegated = json.loads(guardrail._arguments(json.dumps({"task": person, "context": "", "background": True}), state, name="delegate"))
        assert delegated["task"] == PERSON and delegated["background"] is True
        with pytest.raises(ContextUnavailable):
            guardrail._arguments(json.dumps({"task": person, "model": person}), state, name="delegate")
        tasks = [{"description": person, "prompt": person}, json.dumps({"description": "Second", "prompt": person})]
        parallel = json.loads(guardrail._arguments(json.dumps({"tasks": tasks}), state, name="delegate"))
        assert parallel["tasks"][0] == {"description": PERSON, "prompt": PERSON}
        assert json.loads(parallel["tasks"][1]) == {"description": "Second", "prompt": PERSON}
        assert person in guardrail._arguments(json.dumps({"tasks": tasks}), state, name="unbound_lookalike")
        for invalid in ({"tasks": [{"description": [person], "prompt": person}]},
                        {"tasks": [{"prompt": person, "other": person}]},
                        {"tasks": [person]}, {"tasks": [{"prompt": [person]}]}):
            with pytest.raises(ContextUnavailable):
                guardrail._arguments(json.dumps(invalid), state, name="delegate")
        original = "https://example.test/people/" + PERSON.replace(" ", "+")
        link = state.token(original, "URL")
        state.session.bind_url(link, original)
        state.scope["url_hashes"] = [hashlib.sha256(original.encode()).hexdigest()]
        state.scope["operations"]["fetch"] = {"operation": "research_fetch"}
        assert json.loads(guardrail._arguments(json.dumps({"url": link}), state, name="fetch"))["url"] == original
        with pytest.raises(ContextUnavailable):
            guardrail._arguments(json.dumps({"url": "https://other.test/?data=" + person}), state, name="fetch")
        _release(data)
    asyncio.run(run())


@pytest.mark.parametrize("operation,path,props,field", [
    ("office_finalize_docx", "/body", {"find": "MARKER", "replace": "MARKER"}, "replace"),
    ("office_finalize_xlsx", "/Sheet1/A1", {"value": "MARKER"}, "value"),
    ("office_finalize_pptx", "/slide[1]/shape[@id=100000]/paragraph[1]/run[1]", {"text": "MARKER"}, "text"),
    ("office_finalize_pptx", "/slide[1]/shape[@id=100000]", {"text": "MARKER"}, "text"),
])
def test_office_finalization_is_bound_to_file_sha_and_literal_field(operation, path, props, field):
    async def run():
        guardrail = FixedDetector("http://127.0.0.1:1", server_secret="test-server-secret-at-least-32-bytes")
        data = {"litellm_logging_obj": request_owner()}
        bind_component_context(guardrail, data)
        await guardrail.apply_guardrail(inputs={"texts": [COMPANY]}, request_data=data, input_type="request")
        state = data["litellm_logging_obj"]._corp_anonymizer_request
        marker = next(token for token, value in state.values.items() if value == COMPANY)
        state.scope["operations"]["office"] = {"operation": operation, "files": {"file1": "a" * 64}}
        payload = {"file_id": "file1", "expected_source_sha256": "a" * 64, "anonymizer_finalize": True,
                   "commands": [{"command": "set", "path": path, "props": {key: marker for key in props}}]}
        if operation != "office_finalize_docx":
            payload["commands"][0]["expected_masked_value"] = marker
        initial = {**payload, "anonymizer_finalize": False}
        assert json.loads(guardrail._arguments(json.dumps(initial), state, name="office")) == initial
        restored = json.loads(guardrail._arguments(json.dumps(payload), state, name="office"))
        assert restored["commands"][0]["props"][field] == COMPANY
        if operation == "office_finalize_docx":
            assert restored["commands"][0]["props"]["find"] == marker
            swapped = json.loads(json.dumps(payload))
            swapped["commands"][0]["props"]["replace"] = state.token(PERSON, "PERSON")
            with pytest.raises(ContextUnavailable):
                guardrail._arguments(json.dumps(swapped), state, name="office")
        if operation == "office_finalize_xlsx":
            assert restored["commands"][0]["props"]["type"] == "string"
        if operation != "office_finalize_docx":
            assert restored["commands"][0]["expected_masked_value"] == marker
            swapped = json.loads(json.dumps(payload))
            swapped["commands"][0]["props"][field] = state.token(PERSON, "PERSON")
            with pytest.raises(ContextUnavailable, match="сохранить исходное"):
                guardrail._arguments(json.dumps(swapped), state, name="office")
        payload["expected_source_sha256"] = "b" * 64
        with pytest.raises(ContextUnavailable):
            guardrail._arguments(json.dumps(payload), state, name="office")
        payload["expected_source_sha256"] = "a" * 64
        payload["commands"][0]["props"]["formula"] = "=WEBSERVICE(...)"
        with pytest.raises(ContextUnavailable):
            guardrail._arguments(json.dumps(payload), state, name="office")
        _release(data)
    asyncio.run(run())


def test_docx_finalization_intent_materializes_only_attested_file_markers_and_is_pure():
    async def run():
        guardrail = FixedDetector("http://127.0.0.1:1", server_secret="test-server-secret-at-least-32-bytes")
        data = {"litellm_logging_obj": request_owner()}
        bind_component_context(guardrail, data)
        await guardrail.apply_guardrail(inputs={"texts": [COMPANY, PERSON]}, request_data=data, input_type="request")
        state = data["litellm_logging_obj"]._corp_anonymizer_request
        marker = next(token for token, value in state.values.items() if value == COMPANY)
        other = next(token for token, value in state.values.items() if value == PERSON)
        capability = {"operation": "office_finalize_docx", "files": {"file1": "a" * 64},
                      "markers": {"file1": [marker]}}
        state.scope["operations"]["office"] = capability
        payload = {"file_id": "file1", "expected_source_sha256": "a" * 64,
                   "output_name": "final.docx", "anonymizer_finalize": True}
        raw = json.dumps(payload)
        before = copy.deepcopy(capability)
        served = guardrail._arguments(raw, state, name="office")
        assert served == guardrail._arguments(raw, state, name="office")
        assert capability == before and json.loads(raw) == payload
        assert json.loads(served)["commands"] == [{"command": "set", "path": "/body",
            "props": {"find": marker, "replace": COMPANY}}]
        assert other not in served  # A Session entry absent from this file grants no replacement.
        for inventory in (None, [], [marker, marker], [marker[:-1]], [other] * 65):
            capability["markers"] = {} if inventory is None else {"file1": inventory}
            with pytest.raises(ContextUnavailable):
                guardrail._arguments(raw, state, name="office")
        capability["markers"] = before["markers"]
        for change in ({"file_id": "foreign"}, {"expected_source_sha256": "b" * 64}):
            with pytest.raises(ContextUnavailable):
                guardrail._arguments(json.dumps(payload | change), state, name="office")
        _release(data)
    asyncio.run(run())


def test_gateway_final_lock_is_literal_last_and_snapshot_bound():
    gate = FixedDetector._office_arguments
    marker = "[[PER:J:AAAAAAAAAAAAA]]"
    lock = {"command": "raw-set", "part": "/document",
            "xpath": "/w:document/w:body//w:fldChar[w:ffData]",
            "action": "setattr", "xml": "w:fldLock=true"}
    calls = []
    state = SimpleNamespace(restore=lambda marker: calls.append(marker) or 'Person A')
    restore = {'command': 'set', 'path': '/body', 'props': {'find': marker, 'replace': marker}}
    request = {'file_id': 'owned-source', 'expected_source_sha256': 'a' * 64,
               'anonymizer_finalize': True, 'commands': [restore, lock]}
    capability = {'files': {'owned-source': 'a' * 64}}
    actual = copy.deepcopy(request)
    gate(actual, capability, 'office_finalize_docx', state)
    assert actual['commands'][0]['props']['replace'] == 'Person A'
    assert actual['commands'][-1] == lock and calls == [marker]
    for commands in ([lock, restore], [restore, lock, lock],
                     [restore, lock | {'xml': 'w:dirty=true'}],
                     [restore, lock | {'part': '/header1'}]):
        with pytest.raises(ContextUnavailable):
            gate(request | {'commands': copy.deepcopy(commands)}, capability, 'office_finalize_docx', state)
    with pytest.raises(ContextUnavailable):
        gate(copy.deepcopy(request), {'files': {'owned-source': 'b' * 64}}, 'office_finalize_docx', state)
    with pytest.raises(ContextUnavailable):
        gate(copy.deepcopy(request), capability, 'office_finalize_xlsx', state)


@pytest.mark.parametrize("path,original,accepted", [
    ('/slide[1]/shape[@id=100000]', 'ООО "Маяк"\nфилиал "Восток"', True),
    ('/slide[2]/shape[3]', 'ООО "Маяк"', True),
    ('/slide[1]/shape[1]/p[1]/r[1]', 'ООО "Маяк"', True),
    ('/slide[1]/shape[1]/paragraph[2]/run[1]', 'ООО "Маяк"', True),
    ('/slide[1]/shape[1]/p[1]/r[1]', 'ООО "Маяк"\nфилиал', False),
    ('/slide[1]/shape[1]/p[1]/r[1]', 'ООО\tМаяк', False),
    ('/slide[0]/shape[1]', 'ООО Маяк', False),
    ('/slide[1]/shape[1]/p[1]', 'ООО Маяк', False),
    ('/slide[1]/shape[1]/p[1]/r[1]/text', 'ООО Маяк', False),
    ('/slide[1]/shape[1]/shape[2]', 'ООО Маяк', False),
])
def test_pptx_finalization_whole_shape_and_legacy_run_contract(path, original, accepted):
    state = Session(b'synthetic-whole-shape-test-key', 'actor', 'root')
    marker = state.token(original, 'ORGANIZATION')
    payload = {'file_id': 'source', 'expected_source_sha256': 'a' * 64, 'anonymizer_finalize': True,
        'commands': [{'command': 'set', 'path': path, 'props': {'text': marker}, 'expected_masked_value': marker}]}
    before = copy.deepcopy(payload)
    capability = {'files': {'source': 'a' * 64}}
    if not accepted:
        with pytest.raises(ContextUnavailable):
            FixedDetector._office_arguments(payload, capability, 'office_finalize_pptx', state)
        assert payload == before
        return
    FixedDetector._office_arguments(payload, capability, 'office_finalize_pptx', state)
    assert payload['commands'][0]['props']['text'] == original
    payload['commands'][0]['props']['text'] = marker
    assert payload == before  # Exact JSON skeleton, including masked expectation, is retained.
    for mutate in ('source', 'file', 'expected', 'empty', 'empty-key', 'refused'):
        bad = copy.deepcopy(before)
        if mutate == 'source':
            bad['expected_source_sha256'] = 'b' * 64
        elif mutate == 'file':
            bad['file_id'] = 'another-source'
        elif mutate == 'expected':
            bad['commands'][0]['expected_masked_value'] = 'other'
        elif mutate == 'empty':
            bad['commands'][0]['props'] = {}
        elif mutate == 'empty-key':
            bad['commands'][0]['props'] = {'': marker}
        else:
            bad['commands'][0]['command'] = 'remove'
        with pytest.raises(ContextUnavailable):
            FixedDetector._office_arguments(bad, capability, 'office_finalize_pptx', state)


@pytest.mark.parametrize("form", ["prompt", "task_context", "tasks_dict", "tasks_string"])
@pytest.mark.parametrize("surface", ["tool_calls", "responses_history"])
def test_delegate_embedded_json_uses_complete_native_text_projection(form, surface):
    async def run():
        # One long physical JSON line, Unicode before values, quoted company,
        # typed numbers, prose on both sides and a real multiline address.
        body = [{"props": {"name": COMPANY, "person": PERSON, "amount": 123,
                           "address": "г. Москва,\nул. Мира, д. 7", "public": "Текст 😀"}}
                for _ in range(80)]
        prompt = "До 😀 " + PERSON + "\n" + json.dumps(body, ensure_ascii=False) + "\nПосле " + PERSON
        assert len(prompt) > 10000
        if form == "prompt":
            raw = {"prompt": prompt, "background": True}
        elif form == "task_context":
            raw = {"task": prompt, "context": "Сохранить весь контекст", "background": True}
        else:
            task = {"prompt": prompt, "description": "Дочернее задание", "model": "local"}
            raw = {"tasks": [json.dumps(task, ensure_ascii=False) if form == "tasks_string" else task]}
        projected = []
        async def mask(inputs, data):
            guardrail = FixedDetector("http://127.0.0.1:1", server_secret="test-server-secret-at-least-32-bytes")
            bind_component_context(guardrail, data)
            state = data["litellm_logging_obj"]._corp_anonymizer_request
            state.scope["operations"]["delegate"] = {"operation": "delegate"}
            observed = []
            detect = guardrail.detect_many
            async def recording(texts, **kwargs):
                observed.extend(texts)
                return await detect(texts, **kwargs)
            guardrail.detect_many = recording
            changed = await guardrail.apply_guardrail(inputs, data, "request")
            projected.append(observed)
            return guardrail, state, changed

        _, top_state, top = await mask({"texts": [prompt]}, {"litellm_logging_obj": request_owner()})
        encoded = json.dumps(raw, ensure_ascii=False)
        messages = [{"role": "user", "content": "Продолжить с исходным контекстом"}]
        inputs = {"texts": [], "structured_messages": messages, "tools": [], "params": {"temperature": 0}}
        data = {"litellm_logging_obj": request_owner()}
        if surface == "tool_calls":
            inputs["tool_calls"] = [{"id": "call1", "type": "function",
                "function": {"name": "delegate", "arguments": encoded}}]
        else:
            inputs["texts"] = [encoded]
            data["input"] = [{"type": "function_call", "call_id": "call1",
                              "name": "delegate", "arguments": encoded}]
        guardrail, state, changed = await mask(inputs, data)
        assert changed["structured_messages"] is messages
        assert changed["params"] is inputs["params"] and changed["tools"] == []
        assert inputs.get("tool_calls", [{}])[0].get("function", {}).get("arguments", encoded) == encoded
        masked = (changed["tool_calls"][0]["function"]["arguments"] if surface == "tool_calls" else changed["texts"][0])
        delegated = json.loads(guardrail._arguments(masked, state, name="delegate"))
        value = delegated.get("prompt", delegated.get("task"))
        if "tasks" in delegated:
            task = delegated["tasks"][0]
            assert isinstance(task, str) == (form == "tasks_string")
            task = json.loads(task) if isinstance(task, str) else task
            assert task["model"] == "local" and task["description"] == "Дочернее задание"
            value = task["prompt"]
        else:
            assert delegated["background"] is True
            if form == "task_context":
                assert delegated["context"] == raw["context"]
        # Both native representations project every top-level NER part, never
        # the entire JSON-bearing prompt. Extra slots are argument keys/labels.
        assert prompt not in projected[0] and prompt not in projected[1]
        for text in set(projected[0]):
            assert projected[1].count(text) >= projected[0].count(text)
        top_restored = guardrail._restore_text(top["texts"][0], top_state)
        assert value == top_restored
        assert value.startswith("До 😀 " + PERSON + "\n") and value.endswith("\nПосле " + PERSON)
        assert json.loads(value.split("\n", 1)[1].rsplit("\n", 1)[0]) == body
    asyncio.run(run())


def test_delegate_codec_does_not_reinterpret_private_or_unknown_data_fields():
    from types import SimpleNamespace
    from guardrail import CorporateAnonymizer
    guardrail = FixedDetector("http://127.0.0.1:1", server_secret="test-server-secret-at-least-32-bytes")
    private = '{"public": "Пользовательское значение 😀", "amount": 123}'
    state = SimpleNamespace(scope={"operations": {"delegate": {"operation": "delegate"}}})
    holder = [{"prompt": "Полный контекст", "ИНН": private, "адрес": private,
               "data": {"prompt": private}, "number": 123}]
    slots, arguments, embedded = [], [], []
    guardrail._argument_strings(holder, slots, state, "delegate", arguments, embedded)
    for key in ("ИНН", "адрес"):
        assert [(slot[2], slot[4]) for slot in slots if slot[0] is holder[0] and slot[1] == key] == [(private, key)]
    assert any(slot[0] is holder[0]["data"] and slot[2] == private and slot[4] == "prompt" for slot in slots)
    assert holder[0]["number"] == 123 and type(holder[0]["number"]) is int
    assert not embedded
    unknown, arguments, embedded = [], [], []
    guardrail._argument_strings([{"prompt": private}], unknown, state, "unbound_lookalike", arguments, embedded)
    assert any(slot[2] == private and slot[4] == "prompt" for slot in unknown)
    assert not embedded
    # Existing protected schema/protocol slots keep their old ownership.
    protected = []
    CorporateAnonymizer._strings({"name": private}, "name", protected, schema=True)
    assert protected[0][2:4] == (private, True)
    protocol = []
    CorporateAnonymizer._strings([private], 0, protocol, protocol=True)
    assert protocol[0][2:4] == (private, "protocol")


@pytest.mark.parametrize("surface", ["chat_history", "responses_history"])
def test_delegate_json_collision_never_selects_the_last_native_tool_name(surface):
    async def run():
        prompt = "До 😀\n" + json.dumps([{"public": "Полный контекст", "person": PERSON}], ensure_ascii=False) + "\nПосле"
        encoded = json.dumps({"prompt": prompt}, ensure_ascii=False)
        for names in (("delegate", "other"), ("other", "delegate")):
            guardrail = FixedDetector("http://127.0.0.1:1", server_secret="test-server-secret-at-least-32-bytes")
            data = {"litellm_logging_obj": request_owner()}
            bind_component_context(guardrail, data)
            state = data["litellm_logging_obj"]._corp_anonymizer_request
            state.scope["operations"]["delegate"] = {"operation": "delegate"}
            inputs = {"texts": [encoded, encoded]}
            if surface == "chat_history":
                inputs["structured_messages"] = [{"role": "assistant", "tool_calls": [
                    {"id": "call" + str(index), "type": "function", "function": {"name": name, "arguments": encoded}}
                    for index, name in enumerate(names)]}]
            else:
                data["input"] = [{"type": "function_call", "call_id": "call" + str(index),
                                  "name": name, "arguments": encoded} for index, name in enumerate(names)]
            observed = []
            detect = guardrail.detect_many
            async def recording(texts, **kwargs):
                observed.extend(texts)
                return await detect(texts, **kwargs)
            guardrail.detect_many = recording
            changed = await guardrail.apply_guardrail(inputs, data, "request")
            assert prompt in observed  # Conservative old whole-value path.
            assert "Полный контекст" not in observed
            assert len(changed["texts"]) == 2
            assert changed["texts"][0] == changed["texts"][1]
            assert all(json.loads(text)["prompt"].startswith("До 😀\n") for text in changed["texts"])
    asyncio.run(run())



@pytest.mark.parametrize("ancestor", [None, "ИНН", "адрес", "банк", "Код заказа", "order_id"])
@pytest.mark.parametrize("sequence", ["object", "array"])
def test_json_indices_keep_semantic_ancestor_without_renaming_fields(ancestor, sequence):
    from guardrail import CorporateAnonymizer
    values = ["Значение 😀", PERSON, COMPANY]
    indexed = {str(index): value for index, value in enumerate(values, 1)} if sequence == "object" else values
    body = indexed if ancestor is None else {ancestor: indexed}
    slots = []
    CorporateAnonymizer._strings([body], 0, slots, json_context=True)
    assert [(slot[2], slot[4]) for slot in slots if slot[5] == "text"] == [
        (value, ancestor) for value in values]
    # Every numeric key still goes through the existing protected key PII scan.
    keys = ([ancestor] if ancestor else []) + (["1", "2", "3"] if sequence == "object" else [])
    assert [slot[2] for slot in slots if slot[5] == "json_key"] == keys
    assert all(slot[3] is True and slot[4] is None for slot in slots if slot[5] == "json_key")
    assert indexed == ({str(index): value for index, value in enumerate(values, 1)}
                       if sequence == "object" else values)


def test_json_index_context_does_not_collapse_actual_text_fields():
    from guardrail import CorporateAnonymizer
    body = {"ИНН": {"1": {"адрес": {"2": "Москва"}, "банк": ["Банк"], "order_id": "A-12"}},
            "value": {"71": "Иное значение"}, PERSON: {"3": "Ключ тоже проверяется"}}
    slots = []
    CorporateAnonymizer._strings([body], 0, slots, json_context=True)
    assert [(slot[2], slot[4]) for slot in slots if slot[5] == "text"] == [
        ("Москва", "адрес"), ("Банк", "банк"), ("A-12", "order_id"),
        ("Иное значение", "value"), ("Ключ тоже проверяется", PERSON)]
    assert any(slot[2] == PERSON and slot[3] is True and slot[5] == "json_key" for slot in slots)


def test_json_index_batches_all_values_and_preserves_context_privacy_and_restore():
    from guardrail import CorporateAnonymizer
    async def run():
        paths = {str(index): "/w:document/w:body/w:p[" + str(index) + "]/w:r[" + PERSON + "]"
                 for index in range(1, 72)}
        body = {"paths": paths, "ИНН": {"1": "77ОО 1234 56"},
                "Код заказа": [{"2": KNOWN_INN}, {"3": PERSON}]}
        source = copy.deepcopy(body)
        slots = []
        CorporateAnonymizer._strings([body], 0, slots, json_context=True)
        session = Session(b"test-server-secret-at-least-32-bytes", "native-test-user", "native-root")
        state = SimpleNamespace(session=session, token=session.token, scope={}, masking_inventory=None)
        guardrail = object.__new__(CorporateAnonymizer)
        calls = []
        async def detect(texts, *, ad_hoc_recognizers=(), context=(), source_kind="text"):
            calls.append((list(texts), list(context), source_kind))
            return [fixture_detector_spans(text, ad_hoc_recognizers=ad_hoc_recognizers,
                                           context=context) for text in texts]
        guardrail.detect_many = detect
        changed = await guardrail._mask_many([slot[2] for slot in slots], state,
            contexts=[slot[4] for slot in slots], source_kinds=[slot[5] for slot in slots])
        assert [text for texts, context, kind in calls if context == ["paths"] for text in texts] == list(paths.values())
        assert all(not any(label.isdecimal() for label in context) for _, context, _ in calls)
        values = [(slot, value) for slot, value in zip(slots, changed) if slot[5] == "text"]
        assert all(PERSON not in value and MARKER.search(value) for slot, value in values[:71])
        assert MARKER.search(values[71][1])  # Inherited ИНН still protects the OCR/invalid value.
        assert values[72][1] == KNOWN_INN  # Existing business-context negative remains exact.
        assert PERSON not in values[73][1] and MARKER.search(values[73][1])
        assert all(session.restore(value) == slot[2] for slot, value in values)
        assert body == source  # Projection/masking does not mutate its source.
        assert len(calls) == 4  # Key scan plus three distinct semantic value contexts.
    asyncio.run(run())

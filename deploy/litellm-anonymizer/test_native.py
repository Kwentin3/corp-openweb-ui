"""Native translators/models; only the external detector is substituted."""

import asyncio
import copy
import json
import hashlib
import importlib.util
from pathlib import Path
from datetime import datetime

import pytest
from litellm import ModelResponse
from litellm.caching.caching import DualCache
from litellm.litellm_core_utils.litellm_logging import Logging
from litellm.types.utils import ModelResponseStream
from litellm.proxy._types import UserAPIKeyAuth

from guardrail import CorporateAnonymizer, _RequestState, _PendingToken
from anonymizer_context import ContextCache, ContextUnavailable, MARKER, Session
from proxy_fixture import (fixture_auth, fixture_detector_spans, stamp_fixture_scope, one_c_payload,
                           one_c_command, ONE_C_COMPANY, ONE_C_SOURCE, ONE_C_HASH, ONE_C_STANDARD)


@pytest.fixture(autouse=True)
def configured_native_auth(monkeypatch):
    from litellm.proxy import proxy_server
    monkeypatch.setattr(proxy_server, "user_custom_auth", fixture_auth)


PERSON = "Иван Петров"
COMPANY = 'ООО "Ромашка"'


class FixedDetector(CorporateAnonymizer):
    def __init__(self, *args, **kwargs):
        kwargs["detector_token"] = "synthetic-detector-token-at-least-32-bytes"
        kwargs["allow_http_loopback"] = True
        super().__init__(*args, **kwargs)

    async def detect_many(self, texts, *, ad_hoc_recognizers=(), context=(), source_kind="text"):
        return [fixture_detector_spans(text, ad_hoc_recognizers=ad_hoc_recognizers, context=context) for text in texts]


def request_owner(stream=False):
    owner = Logging(model="test", messages=[], stream=stream, call_type="acompletion",
                   start_time=datetime.now(), litellm_call_id="test", function_id="test")
    return owner


@pytest.mark.parametrize("static_owner", ["public_skill", "office_instruction"])
@pytest.mark.parametrize("representation", ["chat", "responses", "instructions"])
@pytest.mark.parametrize("failure", [None, "changed_artifact", "changed_body", "user", "duplicate", "system_copy", "user_copy", "tool_copy", "json_copy", "profile_changed", "wrong_offset", "wrong_length"])
def test_public_skill_native_position_and_session_boundary(tmp_path, monkeypatch, representation, failure, static_owner):
    async def run():
        path = Path(__file__).parents[1] / "openwebui-skills/artifact-workflow.md"
        body = path.read_text(encoding="utf-8")
        actual_body = ("changed" + body[7:] if failure == "changed_body" else body + "changed" if failure == "changed_artifact" else body)
        text = PERSON + "\n" + actual_body + "\n" + COMPANY
        if failure == "profile_changed":
            text = "Изменённый профиль " + COMPANY + " / " + text
        if failure == "duplicate":
            text += body
        role = "user" if failure == "user" else "developer"
        messages = [{"role": role, "content": text}]
        if failure in {"system_copy", "user_copy", "tool_copy"}:
            messages.append({"role": failure.removesuffix("_copy"), "content": text})
        if failure == "json_copy":
            messages.append({"role": "user", "content": json.dumps({"decoy": body})})
        owner = request_owner()
        data = {"litellm_logging_obj": owner}
        api = "chat" if representation == "chat" else "responses"
        if representation == "instructions":
            data.update(instructions=text, input=messages[1:])
            if failure == "user":
                data.pop("instructions")
                data["input"] = messages
        else:
            data["messages" if api == "chat" else "input"] = messages
        guardrail = FixedDetector("http://127.0.0.1:1",
            server_secret="test-server-secret-at-least-32-bytes")
        observed = []
        original = guardrail.detect_many
        async def detect(texts, **kwargs):
            observed.extend(texts)
            return await original(texts, **kwargs)
        guardrail.detect_many = detect
        auth = stamp_fixture_scope(UserAPIKeyAuth(user_id="shared-payer"))
        scope = fixture_auth.anonymizer_context(auth)
        scope[static_owner] = {"id": "artifact-workflow",
            "version_id": "3c00e6d8-de84-40b9-9c24-6288c43d44a1",
            "content_sha256": hashlib.sha256((actual_body if failure != "changed_body" else body).encode()).hexdigest(),
            "offset": text.index(actual_body), "length": len(actual_body)}
        if static_owner == "office_instruction":
            scope[static_owner].pop("id")
            scope[static_owner].pop("version_id")
        if failure == "wrong_offset":
            scope[static_owner]["offset"] += 1
        if failure == "wrong_length":
            scope[static_owner]["length"] -= 1
        if static_owner == "office_instruction":
            scope[static_owner] = [scope[static_owner]]
        session, _ = guardrail.contexts.acquire(scope["actor_id"], scope["context_id"])
        state = _RequestState(session, scope, guardrail.contexts, owner, auth_owner=fixture_auth, auth=auth)
        state.api = api
        owner._corp_anonymizer_request = state
        if api == "chat":
            from litellm.llms.openai.chat.guardrail_translation.handler import OpenAIChatCompletionsHandler
            texts, mapping = [], []
            for index, message in enumerate(messages):
                OpenAIChatCompletionsHandler()._extract_inputs(message, index, texts, [], [], mapping, [])
            inputs = {"texts": texts}
        else:
            from guardrail import ResponsesInputHandler
            inputs = ResponsesInputHandler()._extract_guardrail_inputs(data, data["input"], ()).inputs
        output = await guardrail.apply_guardrail(inputs, data, "request")
        assert PERSON not in output["texts"][0] and COMPANY not in output["texts"][0]
        assert session.restore(output["texts"][0]) == text
        if failure in (None, "profile_changed", "changed_artifact"):
            assert actual_body in output["texts"][0]
            assert all(actual_body not in value for value in observed)
            assert len(session.inventory()) == 2
        else:
            assert any(actual_body in value for value in observed)
        guardrail.contexts.release(scope["actor_id"], scope["context_id"], session)
    asyncio.run(run())


@pytest.mark.parametrize("representation", ["chat", "responses", "instructions"])
@pytest.mark.parametrize("changed_final_span", [False, True])
def test_protected_office_headers_and_skill_keep_independent_native_spans(monkeypatch, representation, changed_final_span):
    async def run():
        path = Path(__file__).parents[1] / "openwebui-functions/officecli_auto_attach_filter.py"
        spec = importlib.util.spec_from_file_location("protected_office_header_fixture", path)
        office = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(office)
        headers = [office.Filter().officecli_instruction, office.Filter().anonymizer_office_instruction]
        skill = (Path(__file__).parents[1] / "openwebui-skills/artifact-workflow.md").read_text(encoding="utf-8")
        text = "\\n\\n".join([*headers, skill, "dynamic Skill description: DOCX"])
        messages = [{"role": "developer", "content": text},
                    {"role": "user", "content": PERSON + " / DOCX / source preservation"}]
        data = {"litellm_logging_obj": request_owner()}
        api = "chat" if representation == "chat" else "responses"
        if representation == "instructions":
            data.update(instructions=text, input=messages[1:])
        else:
            data["messages" if api == "chat" else "input"] = messages
        observed = []
        class RecordedDetector(FixedDetector):
            async def detect_many(self, texts, **kwargs):
                observed.extend(texts)
                result = await super().detect_many(texts, **kwargs)
                for value, spans in zip(texts, result):
                    for original in ("DOCX", "source preservation"):
                        start = 0
                        while (start := value.find(original, start)) >= 0:
                            spans.append(dict(start=start, end=start + len(original), entity_type="ORG", score=1.0))
                            start += len(original)
                return result
        guardrail = RecordedDetector("http://127.0.0.1:1", server_secret="test-server-secret-at-least-32-bytes")
        auth = stamp_fixture_scope(UserAPIKeyAuth(user_id="shared-payer"))
        scope = fixture_auth.anonymizer_context(auth)
        def span(value):
            return {"content_sha256": hashlib.sha256(value.encode()).hexdigest(),
                    "offset": text.index(value), "length": len(value)}
        scope["office_instruction"] = [span(value) for value in headers]
        if changed_final_span:
            scope["office_instruction"][1]["offset"] += 1
        scope["public_skill"] = {**span(skill), "id": "artifact-workflow",
            "version_id": "3c00e6d8-de84-40b9-9c24-6288c43d44a1"}
        session, _ = guardrail.contexts.acquire(scope["actor_id"], scope["context_id"])
        owner = data["litellm_logging_obj"]
        state = _RequestState(session, scope, guardrail.contexts, owner, auth_owner=fixture_auth, auth=auth)
        state.api = api
        owner._corp_anonymizer_request = state
        if api == "chat":
            texts, mapping = [], []
            for index, message in enumerate(messages):
                from litellm.llms.openai.chat.guardrail_translation.handler import OpenAIChatCompletionsHandler
                OpenAIChatCompletionsHandler()._extract_inputs(message, index, texts, [], [], mapping, [])
            inputs = {"texts": texts}
        else:
            from guardrail import ResponsesInputHandler
            inputs = ResponsesInputHandler()._extract_guardrail_inputs(data, data["input"], ()).inputs
        output = await guardrail.apply_guardrail(inputs, data, "request")
        assert headers[0] in output["texts"][0] and skill in output["texts"][0]
        assert (headers[1] in output["texts"][0]) is not changed_final_span
        assert any(headers[1] in value for value in observed) is changed_final_span
        assert "dynamic Skill description: DOCX" not in output["texts"][0]
        assert all(value not in output["texts"][-1] for value in (PERSON, "DOCX", "source preservation"))
        assert session.restore(output["texts"][0]) == text
        assert session.restore(output["texts"][-1]) == messages[-1]["content"]
        guardrail.contexts.release(scope["actor_id"], scope["context_id"], session)
    asyncio.run(run())


def bind_component_context(guardrail, request):
    """Context-only tests; complete native auth admission is tested over HTTP."""
    schema = {"type": "function", "function": {"name": "research", "parameters": {"type": "object", "properties": {"query": {"type": "string"}}}}}
    auth = stamp_fixture_scope(UserAPIKeyAuth(user_id="shared-payer"), [schema])
    scope = fixture_auth.anonymizer_context(auth)
    session, _ = guardrail.contexts.acquire(scope["actor_id"], scope["context_id"])
    owner = request["litellm_logging_obj"]
    owner._corp_anonymizer_request = _RequestState(session, scope, guardrail.contexts, owner)


def test_all_marker_splits_and_json_quotes():
    state = Session(b"test-server-secret-at-least-32-bytes", "native-test-user", "native-root")
    marker = state.token(COMPANY)
    for split in range(len(marker) + 1):
        parser = _PendingToken(state)
        assert parser.feed("До " + marker[:split]) + parser.feed(marker[split:] + " после") == f"До {COMPANY} после"
        assert not parser.pending
        parser = _PendingToken(state, json_fragment=True)
        result = parser.feed('{"query":"' + marker[:split]) + parser.feed(marker[split:] + '"}')
        assert json.loads(result) == {"query": COMPANY}


def test_stable_user_scoped_markers_and_unknown_marker():
    first = Session(b"test-server-secret-at-least-32-bytes", "native-user-a", "root")
    next_turn = Session(b"test-server-secret-at-least-32-bytes", "native-user-a", "root")
    other_user = Session(b"test-server-secret-at-least-32-bytes", "native-user-b", "root")
    assert first.token(PERSON, "PERSON") == next_turn.token(PERSON, "PERSON")
    assert first.token(PERSON, "PERSON") != other_user.token(PERSON, "PERSON")
    assert first.token(PERSON, "PERSON") != first.token(PERSON, "ORGANIZATION")
    parser = _PendingToken(next_turn)
    unknown = other_user.token(PERSON, "PERSON")
    visible = ""
    with pytest.raises(ContextUnavailable):
        for character in unknown:
            visible += parser.feed(character)
    assert visible == ""


def test_responses_literal_tail_preserves_native_event_order():
    async def run():
        guardrail = FixedDetector("http://127.0.0.1:1", server_secret="test-server-secret-at-least-32-bytes")
        owner = request_owner(stream=True)
        request = {"litellm_logging_obj": owner}
        bind_component_context(guardrail, request)
        await guardrail.apply_guardrail(inputs={"texts": [PERSON]}, request_data=request, input_type="request")
        events = [
            {"type": "response.output_text.delta", "output_index": 0, "content_index": 0, "delta": "[", "sequence_number": 1},
            {"type": "response.output_text.delta", "output_index": 0, "content_index": 0, "delta": "[", "sequence_number": 2},
            {"type": "response.output_text.done", "output_index": 0, "content_index": 0, "text": "[[", "sequence_number": 3},
            {"type": "response.completed", "response": {"output": []}, "sequence_number": 4},
        ]
        async def source():
            for event in events:
                yield event
        output = [event async for event in guardrail.async_post_call_streaming_iterator_hook(None, source(), request)]
        assert "".join(event["delta"] for event in output if event["type"] == "response.output_text.delta") == "[["
        assert [event["sequence_number"] for event in output] == [1, 2, 3, 4, 5]
    asyncio.run(run())


@pytest.mark.parametrize("api", ["chat", "responses"])
def test_native_request_history_tools_and_nonstream_restore(api):
    async def run():
        guardrail = FixedDetector("http://127.0.0.1:1", server_secret="test-server-secret-at-least-32-bytes", guardrail_name="anonymizer")
        owner = request_owner()
        auth = UserAPIKeyAuth(user_id="native-test-user", request_route="/v1/chat/completions" if api == "chat" else "/v1/responses")
        if api == "chat":
            data = {"model": "service-task", "litellm_logging_obj": owner, "messages": [
                {"role": "system", "content": PERSON},
                {"role": "user", "content": PERSON},
                {"role": "assistant", "content": None, "tool_calls": [{"id": "call1", "type": "function", "function": {"name": "research", "arguments": json.dumps({"query": COMPANY}, ensure_ascii=False)}}]},
                {"role": "tool", "tool_call_id": "call1", "content": PERSON + " найден"},
            ]}
        else:
            data = {"model": "service-task", "litellm_logging_obj": owner,
                    "store": False, "instructions": PERSON, "input": [
                        {"role": "user", "content": PERSON},
                        {"type": "reasoning", "id": "rs_test", "encrypted_content": "opaque-ciphertext-test", "summary": []},
                        {"type": "function_call", "id": "fc1", "call_id": "call1", "name": "research", "arguments": json.dumps({"query": COMPANY}, ensure_ascii=False)},
                        {"type": "function_call_output", "call_id": "call1", "output": PERSON + " найден"},
                    ]}
        data["tools"] = ([{"type": "function", "function": {"name": "research", "description": COMPANY, "parameters": {"type": "object", "properties": {"query": {"type": "string"}}}}}]
                         if api == "chat" else
                         [{"type": "function", "name": "research", "description": COMPANY, "parameters": {"type": "object", "properties": {"query": {"type": "string"}}}}])
        stamp_fixture_scope(auth, data["tools"])
        await guardrail.async_pre_call_hook(user_api_key_dict=auth, cache=DualCache(), data=data,
                                           call_type="acompletion" if api == "chat" else "aresponses")
        visible = json.dumps({key: value for key, value in data.items() if key != "litellm_logging_obj"}, ensure_ascii=False)
        assert PERSON not in visible and COMPANY not in visible
        arguments = (data["messages"][2]["tool_calls"][0]["function"]["arguments"] if api == "chat"
                     else next(item["arguments"] for item in data["input"] if item.get("type") == "function_call"))
        assert json.loads(arguments)["query"] != COMPANY
        assert MARKER.fullmatch(json.loads(arguments)["query"])
        if api == "responses":
            assert next(item for item in data["input"] if item.get("type") == "reasoning") == {
                "type": "reasoning", "id": "rs_test", "encrypted_content": "opaque-ciphertext-test", "summary": []}
            call_item = next(item for item in data["input"] if item.get("type") == "function_call")
            result_item = next(item for item in data["input"] if item.get("type") == "function_call_output")
            assert (call_item["id"], call_item["call_id"], call_item["name"]) == ("fc1", "call1", "research")
            assert result_item["call_id"] == "call1"
            assert PERSON not in result_item["output"]
        state = owner._corp_anonymizer_request
        person_token = next(token for token, original in state.values.items() if original == PERSON)
        company_token = next(token for token, original in state.values.items() if original == COMPANY)
        if api == "chat":
            response = ModelResponse(model="test", choices=[{"index": 0, "message": {"role": "assistant", "content": person_token, "tool_calls": [{"id": "call2", "type": "function", "function": {"name": "research", "arguments": json.dumps({"query": company_token})}}]}, "finish_reason": "tool_calls"}])
        else:
            response = {"model": "test", "status": "completed", "error": None, "output": [
                {"type": "message", "id": "msg1", "role": "assistant", "content": [{"type": "output_text", "text": person_token, "annotations": []}]},
                {"type": "function_call", "id": "fc2", "call_id": "call2", "name": "research", "arguments": json.dumps({"query": company_token})},
            ]}
        raw_provider = response.model_dump() if api == "chat" else copy.deepcopy(response)
        restored = await guardrail.async_post_call_success_hook(data=data, user_api_key_dict=auth, response=response)
        assert (response.model_dump() if api == "chat" else response) == raw_provider
        assert restored is not response
        if api == "chat":
            assert restored.choices[0].message.content == PERSON
            assert json.loads(restored.choices[0].message.tool_calls[0].function.arguments) == {"query": COMPANY}
        else:
            assert restored["output"][0]["content"][0]["text"] == PERSON
            assert json.loads(restored["output"][1]["arguments"]) == {"query": COMPANY}
            assert data["store"] is False
    asyncio.run(run())


@pytest.mark.parametrize("api", ["chat", "responses"])
def test_live_native_events_split_text_and_tool_arguments(api):
    async def run():
        guardrail = FixedDetector("http://127.0.0.1:1", server_secret="test-server-secret-at-least-32-bytes", guardrail_name="anonymizer")
        owner = request_owner(stream=True)
        request = {"litellm_logging_obj": owner}
        bind_component_context(guardrail, request)
        await guardrail.apply_guardrail(inputs={"texts": [PERSON, COMPANY]}, request_data=request, input_type="request", logging_obj=owner)
        state = owner._corp_anonymizer_request
        tokens = {original: token for token, original in state.values.items()}
        ambiguous = "Александра Петрова"
        case_marker = state.token(ambiguous, "PERSON")[:-2] + "|datv]]"
        raw_text = f"Ответ: {tokens[PERSON]}, адресат {case_marker}. Приложение готово."
        expected_text = f"Ответ: {PERSON}, адресат {ambiguous}. Приложение готово."
        raw_arguments = json.dumps({"query": tokens[COMPANY]})
        seen = []
        if api == "chat":
            events = [ModelResponseStream(id="chat1", model="test", choices=[{"index": 0, "delta": {"content": character}}]) for character in raw_text]
            events += [ModelResponseStream(id="chat1", model="test", choices=[{"index": 0, "delta": {"tool_calls": [{"index": 0, "id": "call1", "type": "function", "function": {"name": "research" if index == 0 else None, "arguments": character}}]}}]) for index, character in enumerate(raw_arguments)]
            events += [ModelResponseStream(id="chat1", model="test", choices=[{"index": 0, "delta": {}, "finish_reason": "tool_calls"}])]
        else:
            events = [{"type": "response.output_text.delta", "item_id": "msg1", "output_index": 0, "content_index": 0, "delta": character} for character in raw_text]
            events += [{"type": "response.output_item.added", "output_index": 1, "item": {"type": "function_call", "name": "research", "id": "fc1", "call_id": "call1", "arguments": ""}}]
            events += [{"type": "response.function_call_arguments.delta", "item_id": "fc1", "output_index": 1, "delta": character} for character in raw_arguments]
            events += [{"type": "response.output_text.done", "item_id": "msg1", "output_index": 0, "content_index": 0, "text": raw_text}]
            events += [{"type": "response.function_call_arguments.done", "item_id": "fc1", "output_index": 1, "arguments": raw_arguments}]

        async def source():
            for event in events:
                seen.append(event)
                yield event

        original_wire = [event.model_dump() if api == "chat" else copy.deepcopy(event) for event in events]
        output = []
        async for event in guardrail.async_post_call_streaming_iterator_hook(None, source(), request):
            output.append(event)
            # The first visible text arrives before upstream completion.
            if len(output) == 1:
                assert len(seen) == 1
        assert [event.model_dump() if api == "chat" else event for event in events] == original_wire
        assert not ({id(event) for event in events} & {id(event) for event in output})
        if api == "chat":
            assert "".join(event.choices[0].delta.content or "" for event in output) == expected_text
            arguments = "".join(call.function.arguments or "" for event in output for call in event.choices[0].delta.tool_calls or [])
        else:
            assert "".join(event["delta"] for event in output if event["type"] == "response.output_text.delta") == expected_text
            arguments = "".join(event["delta"] for event in output if event["type"] == "response.function_call_arguments.delta")
            assert next(event["text"] for event in output if event["type"] == "response.output_text.done") == expected_text
        assert case_marker not in state.values
        assert json.loads(arguments) == {"query": COMPANY}
    asyncio.run(run())


def test_detector_failure_and_forged_bypass_do_not_open_request():
    async def run():
        guardrail = FixedDetector("http://127.0.0.1:1", server_secret="test-server-secret-at-least-32-bytes")
        request = {"litellm_logging_obj": request_owner(), "metadata": {"bypass_anonymizer": True, "operation": "research"}}
        bind_component_context(guardrail, request)
        result = await guardrail.apply_guardrail(inputs={"texts": [PERSON]}, request_data=request, input_type="request")
        assert PERSON not in result["texts"][0]
        async def fail(text, **kwargs):
            raise TimeoutError("detector unavailable")
        guardrail.detect_many = fail
        with pytest.raises(ContextUnavailable, match="не отправлены"):
            await guardrail.apply_guardrail(inputs={"texts": [PERSON + " новый контекст"]}, request_data=request, input_type="request")
    asyncio.run(run())


def test_oversized_complete_input_reports_its_size_without_a_service_outage():
    async def run():
        guardrail = CorporateAnonymizer(
            "http://127.0.0.1:1", server_secret="test-server-secret-at-least-32-bytes",
            detector_token="synthetic-detector-token-at-least-32-bytes", allow_http_loopback=True,
        )
        request = {"litellm_logging_obj": request_owner()}
        bind_component_context(guardrail, request)
        source = "x" * 100001
        try:
            with pytest.raises(ContextUnavailable, match="фрагмент слишком велик") as failure:
                await guardrail.apply_guardrail(
                    inputs={"texts": [source]}, request_data=request, input_type="request",
                )
            assert "внешней модели не отправлены" in str(failure.value)
            assert "недоступен" not in str(failure.value)
            assert source not in str(failure.value)
        finally:
            await guardrail.detector.close()
    asyncio.run(run())


def test_native_prehook_stamps_identity_from_auth_object_and_delegates_translator():
    async def run():
        guardrail = FixedDetector("http://127.0.0.1:1", server_secret="test-server-secret-at-least-32-bytes")
        owner = request_owner()
        data = {"model": "test", "messages": [{"role": "user", "content": PERSON}],
                "litellm_logging_obj": owner, "metadata": {"user_api_key_user_id": "forged-caller"}}
        auth = stamp_fixture_scope(UserAPIKeyAuth(user_id="shared-payer"), actor="verified-actor")
        await guardrail.async_pre_call_hook(
            user_api_key_dict=auth,
            cache=DualCache(), data=data, call_type="acompletion")
        assert owner._corp_anonymizer_request.scope["actor_id"] == "verified-actor"
        assert PERSON not in data["messages"][0]["content"]
    asyncio.run(run())


@pytest.mark.parametrize("form", ["answer", "request", "requests"])
@pytest.mark.parametrize("fenced", [False, True])
def test_one_c_native_json_content_contract(form, fenced):
    async def run():
        guardrail = FixedDetector("http://127.0.0.1:1", server_secret="test-server-secret-at-least-32-bytes")
        original = one_c_payload(standards=fenced)
        # OWUI owns chat/message persistence; only its provider fields belong
        # on the native LiteLLM boundary. The stored duplicate is source data.
        assert original["messages"][-1]["content"] == original["user_message"]["content"]
        payload = {key: copy.deepcopy(original[key]) for key in
                   ("model", "messages", "stream", "tools", "tool_choice", "max_completion_tokens") if key in original}
        owner = request_owner()
        payload["litellm_logging_obj"] = owner
        auth = stamp_fixture_scope(UserAPIKeyAuth(user_id="shared-payer"), context=original["chat_id"])
        assert [message["role"] for message in payload["messages"]] == ["system", "user"]
        assert not {"metadata", "params", "session_id", "message_id", "response_format"} & payload.keys()
        await guardrail.async_pre_call_hook(user_api_key_dict=auth, cache=DualCache(), data=payload, call_type="acompletion")
        visible = json.dumps(payload["messages"], ensure_ascii=False)
        assert "Лунный Тест" not in visible and PERSON not in visible
        assert next(message["content"] for message in payload["messages"] if message["role"] == "user") != original["user_message"]["content"]
        raw_command = one_c_command(payload, form)
        content = json.dumps(raw_command, ensure_ascii=False)
        # Legacy plain text substitution actually breaks native JSON parsing
        # for the quoted company containing a backslash and a newline.
        with pytest.raises(ValueError):
            json.loads(owner._corp_anonymizer_request.restore(content))
        if fenced:
            content = "```json\n" + content + "\n```"
        response = ModelResponse(model="test", choices=[{"index": 0, "message": {"role": "assistant", "content": content}, "finish_reason": "stop"}])
        restored = await guardrail.async_post_call_success_hook(data=payload, user_api_key_dict=auth, response=response)
        delivered = restored.choices[0].message.content
        assert response.choices[0].message.content == content
        if fenced:
            assert delivered.startswith("```json\n") and delivered.endswith("\n```")
            delivered = delivered[8:-4]
        assert json.loads(delivered) == one_c_command(original, form)
        assert not restored.choices[0].message.tool_calls
    asyncio.run(run())


def test_one_c_exact_edit_values_and_cycle_isolation():
    # The middleware snapshot does not publish the edit-command schema. This
    # checks value preservation, without claiming schema/write acceptance.
    guardrail = FixedDetector("http://127.0.0.1:1", server_secret="test-server-secret-at-least-32-bytes")
    first, _ = guardrail.contexts.acquire("shared-license-actor", "cycle-one")
    second, _ = guardrail.contexts.acquire("shared-license-actor", "cycle-two")
    company = first.token(ONE_C_COMPANY, "ORGANIZATION")
    person = first.token(PERSON, "PERSON")
    masked_source = company + "\nОтветственный: " + person
    payload = {"id": ONE_C_STANDARD, "source_hash": ONE_C_HASH, "find": masked_source,
               "replace": masked_source + "\nПроверено"}
    restored = json.loads(guardrail._restore_text(json.dumps(payload), first))
    assert restored == {"id": ONE_C_STANDARD, "source_hash": ONE_C_HASH, "find": ONE_C_SOURCE,
                        "replace": ONE_C_SOURCE + "\nПроверено"}
    assert guardrail._restore_text('Проза {"n": 1} ' + company + '\n', first) == 'Проза {"n": 1} ' + ONE_C_COMPANY + '\n'
    assert second.token(ONE_C_COMPANY, "ORGANIZATION") != company
    with pytest.raises(ContextUnavailable):
        guardrail._restore_text(json.dumps(payload), second)
    async def release():
        guardrail.contexts.release("shared-license-actor", "cycle-one", first)
        guardrail.contexts.release("shared-license-actor", "cycle-two", second)
    asyncio.run(release())


def test_one_c_malformed_json_is_still_scanned():
    async def run():
        guardrail = FixedDetector("http://127.0.0.1:1", server_secret="test-server-secret-at-least-32-bytes")
        owner = request_owner()
        payload = {"model": "test", "messages": [{"role": "system", "content": '{broken: ' + ONE_C_COMPANY}],
                   "litellm_logging_obj": owner}
        auth = stamp_fixture_scope(UserAPIKeyAuth(user_id="shared-payer"))
        await guardrail.async_pre_call_hook(user_api_key_dict=auth, cache=DualCache(), data=payload, call_type="acompletion")
        assert "Лунный Тест" not in json.dumps(payload["messages"], ensure_ascii=False)
        assert MARKER.search(payload["messages"][0]["content"])
        await guardrail.async_post_call_failure_hook(payload, RuntimeError("synthetic cleanup"), auth)
    asyncio.run(run())


def test_one_c_duplicate_json_key_fails_closed():
    async def run():
        guardrail = FixedDetector("http://127.0.0.1:1", server_secret="test-server-secret-at-least-32-bytes")
        owner = request_owner()
        content = '{"x":' + json.dumps(ONE_C_COMPANY, ensure_ascii=False) + ',"x":"ordinary"}'
        payload = {"model": "test", "messages": [{"role": "system", "content": "Данные:\n" + content}],
                   "litellm_logging_obj": owner}
        auth = stamp_fixture_scope(UserAPIKeyAuth(user_id="shared-payer"))
        try:
            with pytest.raises(ContextUnavailable, match="Повторяющийся ключ JSON"):
                await guardrail.async_pre_call_hook(user_api_key_dict=auth, cache=DualCache(), data=payload, call_type="acompletion")
        finally:
            await guardrail.async_post_call_failure_hook(payload, RuntimeError("synthetic cleanup"), auth)
    asyncio.run(run())


async def _saved_key_origin_state(monkeypatch, *, public=True, schema=None):
    # Component boundary: the existing configured auth owner supplies a verified
    # public role, never one copied from request metadata. Native issuer source
    # identity is covered by its existing tests and the actual native window.
    guardrail = FixedDetector("http://127.0.0.1:1",
        server_secret="test-server-secret-at-least-32-bytes", guardrail_name="anonymizer")
    schema = copy.deepcopy(schema or {"type": "function", "function": {
        "name": "research", "parameters": {"type": "object",
        "properties": {"query": {"type": "string"}, "meta": {"type": "object"}}}}})
    auth = stamp_fixture_scope(UserAPIKeyAuth(user_id="shared-payer"), [schema])
    scope = auth._fixture_anonymizer_scope
    scope.update(chat_id=scope["context_id"], message_id="answer", call_id="dispatch",
                 model="test", saved_checkpoint=True, checkpoints=[], inventory=[])
    role = {"schema_digest": fixture_auth.anonymizer_tool_digest(schema), "name": True}
    if public:
        scope["schema_roles"] = {"research": role}
    from pathlib import Path
    from litellm.proxy.types_utils.utils import get_instance_fn
    config = str(Path(__file__).resolve().parents[1] / "openwebui-budgets/config.yaml")
    anonymizer_opaque_bindings = get_instance_fn("provenance.anonymizer_opaque_bindings", config_file_path=config)
    execution_arguments_digest = get_instance_fn("provenance.execution_arguments_digest", config_file_path=config)
    monkeypatch.setattr(fixture_auth, "anonymizer_arguments_digest", execution_arguments_digest, raising=False)
    monkeypatch.setattr(fixture_auth, "anonymizer_opaque_bindings", anonymizer_opaque_bindings, raising=False)
    data = {"model": "test", "litellm_logging_obj": request_owner(),
            "messages": [{"role": "user", "content": "safe request"}], "tools": [schema],
            "metadata": {"schema_roles": {"research": role}}}
    await guardrail.async_pre_call_hook(auth, DualCache(), data, "acompletion")
    state = data["litellm_logging_obj"]._corp_anonymizer_request
    state.token("query", "PER")
    marker = state.token("Иванов", "PER")
    return guardrail, state, marker


def test_saved_tool_public_root_key_origin_survives_cold_checkpoint(monkeypatch):
    async def run():
        guardrail, state, marker = await _saved_key_origin_state(monkeypatch)
        raw = json.dumps({"query": marker})
        guardrail._record_protocol(state, "call", "research", raw)
        assert "call" in state.protocol_calls
        producer = state.checkpoint_producer
        # Use the same master-secret contract as this test's context cache.
        cold = Session(b"test-server-secret-at-least-32-bytes", state.session.actor, state.session.context)
        owned = cold.import_checkpoint(state.session.checkpoint(producer), producer)
        served = guardrail._arguments(raw, state, name="research")
        assert cold.replay_arguments("call", "research", served, sources=owned) == raw
    asyncio.run(run())


def test_public_schema_skips_only_bound_fields_and_never_teaches_session_static_text():
    async def run():
        class ObservedDetector(FixedDetector):
            async def detect_many(self, texts, **kwargs):
                self.observed.extend(texts)
                return await super().detect_many(texts, **kwargs)
        guardrail = ObservedDetector("http://127.0.0.1:1",
            server_secret="test-server-secret-at-least-32-bytes")
        guardrail.observed = []
        schema = {"type": "function", "function": {"name": "native_public",
            "description": COMPANY, "parameters": {"type": "object", "properties": {
                "query": {"type": "string", "default": PERSON},
                "command": {"type": "string", "enum": ["Set", "body"]}}}}}
        owner = request_owner()
        auth = stamp_fixture_scope(UserAPIKeyAuth(user_id="shared-payer"))
        scope = fixture_auth.anonymizer_context(auth)
        scope["schema_roles"] = {"native_public": {"name": True, "public_schema": True,
            "schema_digest": fixture_auth.anonymizer_tool_digest(schema)}}
        session, _ = guardrail.contexts.acquire(scope["actor_id"], scope["context_id"])
        owner._corp_anonymizer_request = _RequestState(session, scope, guardrail.contexts, owner,
            auth_owner=fixture_auth, auth=auth)
        data = {"litellm_logging_obj": owner}
        clean = await guardrail.apply_guardrail({"texts": ["ordinary"], "tools": [schema]}, data, "request")
        assert clean["tools"] == [schema]
        assert not session.inventory()
        assert COMPANY not in guardrail.observed and PERSON not in guardrail.observed
        # The same bytes in actual data still pass through NER, including a
        # user JSON object that resembles the public schema envelope.
        decoy = json.dumps({"parameters": {"description": COMPANY, "default": PERSON}}, ensure_ascii=False)
        changed = await guardrail.apply_guardrail({"texts": [decoy], "tools": [schema]}, data, "request")
        assert changed["tools"] == [schema]
        assert COMPANY not in changed["texts"][0] and PERSON not in changed["texts"][0]
        assert len(session.inventory()) == 2
        # A real sensitive value may have the spelling of a public key/enum.
        session.token("query", "PER")
        session.token("Set", "PER")
        homonyms = await guardrail.apply_guardrail({"texts": ["query Set"], "tools": [schema]}, data, "request")
        assert homonyms["tools"] == [schema]
        assert "query" not in homonyms["texts"][0] and "Set" not in homonyms["texts"][0]
        guardrail.contexts.release(scope["actor_id"], scope["context_id"], session)
    asyncio.run(run())


@pytest.mark.parametrize("case", ["outer_extra", "function_extra", "opaque_extra", "changed", "unknown", "caller_flag"])
def test_public_schema_extra_changed_unknown_and_caller_content_remains_ner(case):
    async def run():
        guardrail = FixedDetector("http://127.0.0.1:1",
            server_secret="test-server-secret-at-least-32-bytes")
        schema = {"type": "function", "function": {"name": "native_public",
            "description": "Public documentation", "parameters": {"type": "object", "properties": {}}}}
        owner = request_owner()
        auth = stamp_fixture_scope(UserAPIKeyAuth(user_id="shared-payer"))
        scope = fixture_auth.anonymizer_context(auth)
        scope["schema_roles"] = {"native_public": {"name": True, "public_schema": True,
            "schema_digest": fixture_auth.anonymizer_tool_digest(schema)}}
        session, _ = guardrail.contexts.acquire(scope["actor_id"], scope["context_id"])
        owner._corp_anonymizer_request = _RequestState(session, scope, guardrail.contexts, owner,
            auth_owner=fixture_auth, auth=auth)
        candidate = copy.deepcopy(schema)
        if case == "outer_extra":
            candidate["source"] = COMPANY
        elif case == "function_extra":
            candidate["function"]["source"] = {"description": COMPANY}
        elif case == "opaque_extra":
            candidate["function"]["source"] = {"type": "reasoning", "encrypted_content": COMPANY}
        elif case == "changed":
            candidate["function"]["parameters"]["default"] = COMPANY
        elif case == "unknown":
            candidate["function"].update(name="unknown", description=COMPANY)
        else:
            scope["schema_roles"] = {}
            candidate["function"].update(public_schema=True, description=COMPANY)
        result = await guardrail.apply_guardrail({"texts": [], "tools": [candidate]},
            {"litellm_logging_obj": owner}, "request")
        assert COMPANY not in json.dumps(result["tools"], ensure_ascii=False)
        assert len(session.inventory()) == 1
        guardrail.contexts.release(scope["actor_id"], scope["context_id"], session)
    asyncio.run(run())


@pytest.mark.parametrize("case", ["caller_role", "unknown_name", "nested", "unknown_key", "raw_value", "late_schema"])
def test_saved_tool_key_origin_never_promotes_caller_or_unknown_data(monkeypatch, case):
    async def run():
        schema = None
        if case == "caller_role":
            schema = {"type": "function", "function": {"name": "research", "parameters": {
                "type": "object", "properties": {"query": {"type": "string"}}}}}
        guardrail, state, marker = await _saved_key_origin_state(monkeypatch,
            public=case != "caller_role", schema=schema)
        raw, name = {"query": marker}, "research"
        if case == "unknown_name":
            name = "unresolved"
        elif case == "nested":
            raw = {"meta": {"query": marker}}
        elif case == "unknown_key":
            state.token("ЧастнаяКомпания", "ORG")
            raw = {"ЧастнаяКомпания": marker}
        elif case == "raw_value":
            raw = {"query": "query"}
            raw_text = json.dumps(raw)
            served = guardrail._arguments(raw_text, state, name=name)
            guardrail._record_protocol(state, "unsafe", name, raw_text)
            protected = {"query": state.session.token("query", "PER")}
            assert protected["query"] != "query"
            assert state.scope["operations"][name]["operation"] == "research_search"
            assert json.loads(served) == raw
            assert state.protocol_calls == {"unsafe": {"name": name,
                "arguments_sha256": fixture_auth.anonymizer_arguments_digest(protected)}}
            producer = state.checkpoint_producer
            cold = Session(b"test-server-secret-at-least-32-bytes", state.session.actor, state.session.context)
            owned = cold.import_checkpoint(state.session.checkpoint(producer), producer)
            replayed = cold.replay_arguments("unsafe", name, served, sources=owned)
            assert json.loads(replayed) == protected
            assert cold.values[protected["query"]] == "query"
            assert cold.replay_arguments("unsafe", name, replayed, sources=owned) == replayed
            with pytest.raises(ContextUnavailable):
                cold.replay_arguments("unsafe", name, json.dumps({"query": "changed"}), sources=owned)
            assert cold.replay_arguments("unsafe", name, served, sources=set()) is None
            return
        elif case == "late_schema":
            state.tool_schemas["research"]["function"]["parameters"]["properties"]["query"]["type"] = "object"
        with pytest.raises(ContextUnavailable):
            guardrail._record_protocol(state, "unsafe", name, json.dumps(raw))
        assert state.protocol_calls == {} and state.session.raw_calls == {}
    asyncio.run(run())

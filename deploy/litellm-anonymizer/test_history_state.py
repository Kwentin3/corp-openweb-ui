"""Actual guardrail input boundary with retained snapshots and cold/warm RAM."""

import asyncio
import copy
import hashlib
import json
from urllib.parse import quote

import pytest
from litellm.caching.caching import DualCache
from litellm.proxy._types import UserAPIKeyAuth

from anonymizer_context import ContextUnavailable, Session
from guardrail import MODEL_HINT
from proxy_fixture import fixture_auth, stamp_fixture_scope
from test_native import FixedDetector, request_owner, configured_native_auth


SECRET = "test-server-secret-at-least-32-bytes"


@pytest.mark.parametrize("warm", [False, True])
@pytest.mark.parametrize("failure", [None, "missing", "stale", "tampered", "foreign"])
def test_complete_snapshot_at_guardrail_boundary_preserves_context_or_refuses_before_rewrite(monkeypatch, warm, failure):
    async def run():
        guardrail = FixedDetector("http://127.0.0.1:1", server_secret=SECRET, guardrail_name="anonymizer")
        schema = {"type": "function", "function": {"name": "research", "parameters": {
            "type": "object", "properties": {"query": {"type": "string"}}}}}
        auth = stamp_fixture_scope(UserAPIKeyAuth(user_id="shared-payer"), [schema])
        scope = auth._fixture_anonymizer_scope
        actor, root = scope["actor_id"], scope["context_id"]
        first = {"call_id": "first", "model": "test", "chat_id": root, "message_id": "answer-1"}
        last = {**first, "call_id": "last", "message_id": "answer-2"}
        source = Session(SECRET.encode(), actor, root)
        person = source.token("Иван Петров", "PER")
        raw = '{\n  "query": "' + person + '"\n}'
        served = json.dumps({"query": "Иван Петров"}, ensure_ascii=False)
        source.record_call(first, "old-call", "research", raw, served)
        stale = source.checkpoint(first)
        company = source.token('ООО "Ромашка"', "ORG")
        legal = source.token("ПАО «Северный Ветер»", "ORG")
        checkpoint = source.checkpoint(last)
        scope.update(chat_id=root, message_id="answer-3", call_id="current", model="test",
            saved_checkpoint=True, inventory=source.inventory(), continuity="existing",
            checkpoints=[{"receipt": {"producer": last}, "checkpoint": checkpoint}])
        if warm:
            cached, _ = guardrail.contexts.acquire(actor, root)
            cached.import_checkpoint(checkpoint, last)
            # Same-chat sibling RAM must not enter the active saved snapshot.
            cached.token("Company from another branch", "ORG")
            guardrail.contexts.release(actor, root, cached)
        if failure == "missing":
            scope["checkpoints"] = []
        elif failure == "stale":
            scope["checkpoints"] = [{"receipt": {"producer": first}, "checkpoint": stale}]
        elif failure == "tampered":
            scope["checkpoints"][0]["checkpoint"] = checkpoint[:-8] + "mutated!"
        elif failure == "foreign":
            other = Session(SECRET.encode(), "foreign-actor", root)
            scope["checkpoints"][0]["checkpoint"] = other.checkpoint(last)
        from litellm.proxy.types_utils.utils import get_instance_fn
        from pathlib import Path
        config = str(Path(__file__).resolve().parents[1] / "openwebui-budgets/config.yaml")
        monkeypatch.setattr(fixture_auth, "anonymizer_opaque_bindings",
            get_instance_fn("provenance.anonymizer_opaque_bindings", config_file_path=config), raising=False)
        owner = request_owner()
        data = {"model": "test", "litellm_logging_obj": owner, "messages": [
            {"role": "system", "content": "Keep task priorities. Иван Петров is the supplier."},
            {"role": "user", "content": 'Contract with ООО "Ромашка". Document: ' + "terms " * 200},
            {"role": "assistant", "tool_calls": [{"id": "old-call", "type": "function",
                "function": {"name": "research", "arguments": served}}]},
            {"role": "tool", "tool_call_id": "old-call", "content": json.dumps({
                "company": 'ООО "Ромашка" pays the supplier.', "title": "Северный Ветер — документы"}, ensure_ascii=False)},
            {"role": "user", "content": "Continue from the complete history."}], "tools": [schema]}
        before = copy.deepcopy({key: value for key, value in data.items() if key != "litellm_logging_obj"})
        try:
            if failure:
                with pytest.raises(ContextUnavailable):
                    await guardrail.async_pre_call_hook(auth, DualCache(), data, "acompletion")
                assert data["messages"] == before["messages"] and data["tools"] == before["tools"]
                assert not hasattr(owner, "_corp_anonymizer_request")
                return
            await guardrail.async_pre_call_hook(auth, DualCache(), data, "acompletion")
            state = owner._corp_anonymizer_request
            assert [message["role"] for message in data["messages"][:-1]] == [message["role"] for message in before["messages"]]
            assert data["messages"][-1] == {"role": "system", "content": MODEL_HINT}
            assert state.session.restore(data["messages"][0]["content"]) == before["messages"][0]["content"]
            assert "Иван Петров" not in json.dumps(data["messages"], ensure_ascii=False)
            assert "Ромашка" not in json.dumps(data["messages"], ensure_ascii=False)
            assert data["tools"] == before["tools"]
            assert data["messages"][2]["tool_calls"][0]["function"]["arguments"] == raw
            assert "terms " * 200 in data["messages"][1]["content"]
            result = json.loads(data["messages"][3]["content"])
            assert {key: state.session.restore(value) for key, value in result.items()} == json.loads(before["messages"][3]["content"])
            short = result["title"].removesuffix(" — документы")
            assert short != legal and state.session.values[short] == "Северный Ветер"
            assert {person, company, legal, short}.issubset(state.active_inventory)
            resumed = Session(SECRET.encode(), actor, root)
            complete = state.session.checkpoint(state.checkpoint_producer, inventory=state.active_inventory,
                sources=state.replay_sources)
            sources = resumed.import_checkpoint(complete, state.checkpoint_producer)
            assert resumed.replay_arguments("old-call", "research", served, sources=sources) == raw
            assert "Company from another branch" not in resumed.values.values()
        finally:
            await guardrail.async_post_call_failure_hook(data, RuntimeError("synthetic cleanup"), auth)
    asyncio.run(run())


@pytest.mark.parametrize("warm", [False, True])
@pytest.mark.parametrize("api", ["chat", "responses"])
@pytest.mark.parametrize("raw_kind", ["newly_protected_uri", "public_uri", "masked_uri"])
def test_saved_raw_uri_cannot_override_current_native_url_protection(monkeypatch, warm, api, raw_kind):
    async def run():
        guardrail = FixedDetector("http://127.0.0.1:1", server_secret=SECRET, guardrail_name="anonymizer")
        # The replay decision is independent of tool-name capabilities.
        spec = {"name": "opaque_history", "parameters": {
            "type": "object", "properties": {"url": {"type": "string"}}}}
        schema = {"type": "function", **({"function": spec} if api == "chat" else spec)}
        auth = stamp_fixture_scope(UserAPIKeyAuth(user_id="shared-payer"), [schema])
        scope = auth._fixture_anonymizer_scope
        actor, root = scope["actor_id"], scope["context_id"]
        producer = {"call_id": "first", "model": "test", "chat_id": root, "message_id": "answer-1"}
        source = Session(SECRET.encode(), actor, root)
        private = "Иван Петров" if raw_kind != "public_uri" else "public query"
        uri = "https://example.test/lookup?q=" + quote(private, safe="")
        argument = uri
        if raw_kind == "masked_uri":
            argument = source.token(uri, "URL")
            source.bind_url(argument, uri)
        raw = '{\n  "url": ' + json.dumps(argument) + '\n}'
        served = json.dumps({"url": uri})
        source.record_call(producer, "old-call", spec["name"], raw, served)
        checkpoint = source.checkpoint(producer)
        scope.update(chat_id=root, message_id="answer-2", call_id="current", model="test",
            saved_checkpoint=True, inventory=source.inventory(), continuity="existing",
            checkpoints=[{"receipt": {"producer": producer}, "checkpoint": checkpoint}],
            url_hashes=[hashlib.sha256(uri.encode()).hexdigest()])
        if warm:
            cached, _ = guardrail.contexts.acquire(actor, root)
            cached.import_checkpoint(checkpoint, producer)
            guardrail.contexts.release(actor, root, cached)
        from litellm.proxy.types_utils.utils import get_instance_fn
        from pathlib import Path
        config = str(Path(__file__).resolve().parents[1] / "openwebui-budgets/config.yaml")
        monkeypatch.setattr(fixture_auth, "anonymizer_opaque_bindings",
            get_instance_fn("provenance.anonymizer_opaque_bindings", config_file_path=config), raising=False)
        owner = request_owner()
        call = ({"role": "assistant", "tool_calls": [{"id": "old-call", "type": "function",
            "function": {"name": spec["name"], "arguments": served}}]} if api == "chat" else
            {"type": "function_call", "id": "fc-old", "call_id": "old-call",
             "name": spec["name"], "arguments": served})
        data = {"model": "test", "litellm_logging_obj": owner, "tools": [schema],
            "messages" if api == "chat" else "input": [
                {"role": "user", "content": "Continue from the complete history."}, call]}
        try:
            if raw_kind == "newly_protected_uri":
                with pytest.raises(ContextUnavailable, match="ссылка с защищёнными данными") as error:
                    await guardrail.async_pre_call_hook(auth, DualCache(), data,
                        "acompletion" if api == "chat" else "aresponses")
                assert uri not in str(error.value)
                assert not hasattr(owner, "_corp_anonymizer_request")
                return
            await guardrail.async_pre_call_hook(auth, DualCache(), data,
                "acompletion" if api == "chat" else "aresponses")
            arguments = (data["messages"][1]["tool_calls"][0]["function"]["arguments"] if api == "chat"
                         else data["input"][1]["arguments"])
            assert arguments == raw  # Preserve the exact authenticated model protocol bytes.
        finally:
            await guardrail.async_post_call_failure_hook(data, RuntimeError("synthetic cleanup"), auth)
    asyncio.run(run())

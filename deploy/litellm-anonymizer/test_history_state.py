"""Actual guardrail input boundary with retained snapshots and cold/warm RAM."""

import asyncio
import copy
import hashlib
import json
from urllib.parse import quote

import pytest
from litellm.caching.caching import DualCache
from litellm.proxy._types import UserAPIKeyAuth

from anonymizer_context import ContextUnavailable, MARKER, Session
from guardrail import MODEL_HINT
from proxy_fixture import fixture_auth, stamp_fixture_scope
from test_native import FixedDetector, request_owner, configured_native_auth


SECRET = "test-server-secret-at-least-32-bytes"


@pytest.mark.parametrize("api", ["chat", "responses"])
def test_saved_branch_masks_only_its_own_known_literals(monkeypatch, api):
    from pathlib import Path
    from litellm.proxy.types_utils.utils import get_instance_fn

    config = str(Path(__file__).resolve().parents[1] / "openwebui-budgets/config.yaml")
    monkeypatch.setattr(fixture_auth, "anonymizer_opaque_bindings",
        get_instance_fn("provenance.anonymizer_opaque_bindings", config_file_path=config), raising=False)
    number = "123456789"
    account, order = f"Л/с: {number}", f"Номер заказа: {number}"
    amount = f"{number},00"
    mixed = f"Иван Петров. Сумма: {amount} руб. Повтор: {number}."
    field, call_type = ("messages", "acompletion") if api == "chat" else ("input", "aresponses")

    class AccountDetector(FixedDetector):
        async def detect_many(self, texts, **kwargs):
            results = await super().detect_many(texts, **kwargs)
            for text, spans in zip(texts, results):
                if account in text:
                    start = text.index(account) + len(account) - len(number)
                    spans.append({"start": start, "end": start + len(number),
                                  "entity_type": "BANK_ACCOUNT_RF", "score": 1.0})
                if amount in text:
                    start = text.index(amount)
                    stop = start + len(amount)
                    # Fixed wire response mirrors the opted-in detector projection.
                    spans[:] = [span for span in spans if not (
                        span["entity_type"] == "ACC" and start <= span["start"] < span["end"] <= stop)]
                    spans.append({"start": start, "end": stop, "entity_type": "PUBLIC_AMOUNT", "score": 1.0})
            return results

    async def send(guard, turn, originals, previous=None):
        auth = stamp_fixture_scope(UserAPIKeyAuth(user_id="shared-payer"))
        scope = auth._fixture_anonymizer_scope
        prior_inventory, prior_checkpoints = previous if previous is not None else ([], [])
        scope.update(chat_id=scope["context_id"], message_id=turn, call_id=turn, model="test",
                     saved_checkpoint=True, continuity="existing" if previous is not None else "new",
                     inventory=prior_inventory, checkpoints=prior_checkpoints)
        owner = request_owner()
        data = {"model": "test", "litellm_logging_obj": owner,
                field: [{"role": "user", "content": text} for text in originals]}
        try:
            outgoing = await guard.async_pre_call_hook(auth, DualCache(), data, call_type)
            state = owner._corp_anonymizer_request
            texts = [message["content"] for message in outgoing[field] if message.get("role") == "user"]
            assert [state.session.restore(text) for text in texts] == originals
            producer = state.checkpoint_producer
            inventory = sorted(state.active_inventory)
            checkpoint = state.session.checkpoint(producer, inventory=inventory, sources=state.replay_sources)
            return texts, (inventory, [{"receipt": {"producer": producer}, "checkpoint": checkpoint}])
        finally:
            await guard.async_post_call_failure_hook(data, RuntimeError("fixture cleanup"), auth)

    async def run():
        warm, cold = (AccountDetector("http://127.0.0.1:1", server_secret=SECRET, guardrail_name="anonymizer")
                      for _ in range(2))
        opening = ["Shared opening."]
        _, active = await send(warm, "opening", opening)
        sibling_texts, sibling = await send(warm, "sibling", opening + [account], active)
        marker, = sibling[0]
        assert MARKER.fullmatch(marker)["kind"] == "ACC"
        assert sibling_texts == opening + [account.replace(number, marker)]

        active_texts = opening + [order]
        for guard in (warm, cold):
            texts, snapshot = await send(guard, "active", active_texts, active)
            assert texts == active_texts
            assert snapshot[0] == []

        # A detection later in this request protects an earlier exact repeat.
        texts, confirmed = await send(warm, "confirmed", active_texts + [account], active)
        protected = opening + [order.replace(number, marker)]
        assert texts == protected + [account.replace(number, marker)]
        assert confirmed[0] == [marker]

        # The signed active inventory preserves that repeat after a cold start.
        resumed, _ = await send(cold, "resumed", active_texts, confirmed)
        assert resumed == protected

        # A freshly issued PERSON marker shifts the amount's provider offsets.
        # Only the typed amount stays open, even if its digits are a known ACC.
        for label, guard, snapshot in (("late", warm, active), ("cold", cold, confirmed)):
            texts, _ = await send(guard, "amount-" + label, [mixed, account], snapshot)
            assert texts[0].endswith(f"Сумма: {amount} руб. Повтор: {marker}.")
            assert MARKER.match(texts[0])["kind"] == "PER"
            assert texts[1] == account.replace(number, marker)

    asyncio.run(run())


@pytest.mark.parametrize("warm", [False, True], ids=["cold", "sibling-warm"])
def test_saved_tool_output_and_replay_use_active_known_numbers(monkeypatch, warm):
    from litellm import ModelResponse

    monkeypatch.setattr(fixture_auth, "anonymizer_opaque_bindings", lambda _: [], raising=False)
    monkeypatch.setattr(fixture_auth, "anonymizer_arguments_digest", Session._arguments_digest, raising=False)
    monkeypatch.setattr(fixture_auth, "anonymizer_receipt_signer", lambda _, **fields: fields, raising=False)

    async def run():
        guard = FixedDetector("http://127.0.0.1:1", server_secret=SECRET, guardrail_name="anonymizer")
        auth = stamp_fixture_scope(UserAPIKeyAuth(user_id="shared-payer", request_route="/v1/chat/completions"))
        scope = auth._fixture_anonymizer_scope
        actor, root = scope["actor_id"], scope["context_id"]
        previous = {"call_id": "previous", "model": "test", "chat_id": root, "message_id": "opening"}
        order_id, account = 123456789, 987654321
        source = Session(SECRET.encode(), actor, root)
        active = source.token(str(account), "ACC")
        scope.update(chat_id=root, message_id="answer", call_id="current", model="test",
                     saved_checkpoint=True, continuity="existing", inventory=[active],
                     checkpoints=[{"receipt": {"producer": previous}, "checkpoint": source.checkpoint(previous)}])
        if warm:
            shared, _ = guard.contexts.acquire(actor, root)
            try:
                shared.token(str(order_id), "ACC")
            finally:
                guard.contexts.release(actor, root, shared)

        prompt = {"role": "user", "content": "Continue the approved task."}
        data = {"model": "test", "store": False, "litellm_logging_obj": request_owner(), "messages": [prompt]}
        await guard.async_pre_call_hook(auth, DualCache(), data, "acompletion")
        producer = data["litellm_logging_obj"]._corp_anonymizer_request.checkpoint_producer
        raw = json.dumps({"order_id": order_id, "account": account})
        call = {"id": "lookup-order", "type": "function",
                "function": {"name": "native_task", "arguments": raw}}
        message = {"role": "assistant", "tool_calls": [call]}
        response = ModelResponse(model="test", choices=[
            {"index": 0, "message": message, "finish_reason": "tool_calls"}])
        served = await guard.async_post_call_success_hook(data, auth, response)
        arguments = served.choices[0].message.tool_calls[0].function.arguments
        values = json.loads(arguments)
        typed = values["account"]
        assert values["order_id"] == order_id
        assert MARKER.fullmatch(typed)["json_type"] == "jint"
        assert response.choices[0].message.tool_calls[0].function.arguments == raw

        receipt = served.provider_specific_fields["corporate_anonymizer_receipt"]
        checkpoint = served.provider_specific_fields["corporate_anonymizer_checkpoint"]
        assert set(receipt["inventory"]) == {active, typed}
        assert receipt["protocol_calls"]["lookup-order"]["arguments_sha256"] == Session._arguments_digest(values)
        scope.update(call_id="next", message_id="next", inventory=receipt["inventory"],
                     protocol_calls=receipt["protocol_calls"],
                     checkpoints=[{"receipt": {"producer": producer}, "checkpoint": checkpoint}])
        cold = FixedDetector("http://127.0.0.1:1", server_secret=SECRET, guardrail_name="anonymizer")
        replay = {"model": "test", "store": False, "litellm_logging_obj": request_owner(), "messages": [
            prompt, {"role": "assistant", "tool_calls": [{**call, "function": {**call["function"], "arguments": arguments}}]}]}
        try:
            outgoing = await cold.async_pre_call_hook(auth, DualCache(), replay, "acompletion")
            assert json.loads(outgoing["messages"][1]["tool_calls"][0]["function"]["arguments"]) == values
            state = replay["litellm_logging_obj"]._corp_anonymizer_request
            assert state.session.restore(typed, json_value=True) == account
        finally:
            await cold.async_post_call_failure_hook(replay, RuntimeError("fixture cleanup"), auth)

    asyncio.run(run())


@pytest.mark.parametrize("warm", [False, True], ids=["cold", "warm"])
@pytest.mark.parametrize("api,store,opaque", [
    ("responses", False, False), ("responses", True, False), ("responses", None, False),
    ("chat", False, False), ("chat", True, False), ("chat", None, False),
    ("responses", False, True), ("chat", False, True), ("chat", True, True), ("chat", None, True),
], ids=["responses-store-false", "responses-store-true", "responses-store-omitted",
        "chat-store-false", "chat-store-true", "chat-store-omitted", "responses-opaque",
        "chat-store-false-opaque", "chat-store-true-opaque", "chat-store-omitted-opaque"])
@pytest.mark.parametrize("private,entity,known,duplicate", [
    ("Alice Teston", "PERSON", False, None), ("contact@example.test", "EMAIL_ADDRESS", False, None),
    ("Alice Teston", None, True, None), ("public query", None, False, None),
    ("contact@example.test", None, False, "root"),
    ("contact@example.test", None, False, "escaped"),
    ("contact@example.test", None, False, "nested"),
], ids=["detected-person", "detected-email", "known-person", "public", "duplicate-root", "duplicate-escaped", "duplicate-nested"])
def test_saved_call_intent_is_scanned_before_replay(monkeypatch, tmp_path, warm, api, store, opaque, private, entity, known, duplicate):
    async def run():
        from pathlib import Path
        from litellm.proxy.types_utils.utils import get_instance_fn
        config = str(Path(__file__).resolve().parents[1] / "openwebui-budgets/config.yaml")
        opaque_bindings = get_instance_fn("provenance.anonymizer_opaque_bindings", config_file_path=config)
        monkeypatch.setattr(fixture_auth, "anonymizer_opaque_bindings", opaque_bindings, raising=False)

        class NewlyDetected(FixedDetector):
            async def detect_many(self, texts, **kwargs):
                results = await super().detect_many(texts, **kwargs)
                for text, spans in zip(texts, results):
                    if entity and private in text:
                        start = text.index(private)
                        spans.append({"start": start, "end": start + len(private),
                                      "entity_type": entity, "score": 1.0})
                return results

        guard = NewlyDetected("http://127.0.0.1:1", server_secret=SECRET)
        auth = stamp_fixture_scope(UserAPIKeyAuth(user_id="shared-payer"))
        scope = auth._fixture_anonymizer_scope
        actor, root = scope["actor_id"], scope["context_id"]
        producer = {"call_id": "prior", "model": "test", "chat_id": root, "message_id": "answer-1"}
        source = Session(SECRET.encode(), actor, root)
        raw = '{\n  "query": ' + json.dumps("Find " + private) + '\n}'
        if duplicate:
            if duplicate == "nested":
                raw = '{"query":{"value":' + json.dumps(private) + ',"value":"public query"}}'
            else:
                second_key = '"query"' if duplicate == "root" else '"qu\\u0065ry"'
                raw = '{"query":' + json.dumps(private) + ',' + second_key + ':"public query"}'
        served = json.dumps(json.loads(raw))
        source.record_call(producer, "prior-call", "search_web", raw, served)
        if known:
            source.token(private, "PERSON")
        hidden = ({"role": "assistant", "content": None, "thinking_blocks": [{"type": "thinking",
            "thinking": "Previously protected reasoning.", "signature": "synthetic-native-signature"}]}
            if api == "chat" else {"type": "reasoning", "id": "rs-prior", "summary": [],
                                    "encrypted_content": "synthetic-native-opaque-bytes"})
        if opaque:
            source.record_opaque(opaque_bindings({"messages" if api == "chat" else "input": [hidden]}),
                                 producer, "test", api, "0" * 64)
        checkpoint = source.checkpoint(producer)
        result = json.dumps([{"title": "Result", "link": "https://example.test/", "snippet": private}])
        spec = {"name": "ask_user", "description": "Ask the employee for the next step.", "parameters": {
            "type": "object", "properties": {"question": {"type": "string"}}, "required": ["question"]}}
        tool = {"type": "function", "function": spec} if api == "chat" else {"type": "function", **spec}
        scope.update(chat_id=root, message_id="answer-2", call_id="current", model="test",
            saved_checkpoint=True, continuity="existing", inventory=source.inventory(), operations={},
            schema_roles={"ask_user": {"name": True, "public_schema": True,
                "schema_digest": fixture_auth.anonymizer_tool_digest(tool)}},
            protocol_calls={"prior-call": {"name": "search_web", "arguments_sha256":
                Session._arguments_digest(json.loads(raw))}},
            trusted_inputs={"prior-call": {"kind": "research_search",
                "text_sha256": hashlib.sha256(result.encode()).hexdigest()}},
            checkpoints=[{"receipt": {"producer": producer}, "checkpoint": checkpoint}])
        if warm:
            cached, _ = guard.contexts.acquire(actor, root)
            cached.import_checkpoint(checkpoint, producer)
            guard.contexts.release(actor, root, cached)
        call = ({"role": "assistant", "tool_calls": [{"id": "prior-call", "type": "function",
            "function": {"name": "search_web", "arguments": served}}]} if api == "chat" else
            {"type": "function_call", "call_id": "prior-call", "name": "search_web", "arguments": served})
        output = ({"role": "tool", "tool_call_id": "prior-call", "content": result} if api == "chat" else
                  {"type": "function_call_output", "call_id": "prior-call", "output": result})
        owner, key = request_owner(), "messages" if api == "chat" else "input"
        data = {"model": "test", "litellm_logging_obj": owner, "tools": [tool], "temperature": 0.2, key: [
            {"role": "system" if api == "chat" else "developer", "content": "Keep the supplied priorities and evidence."},
            call, output, {"role": "user", "content": "Summarize the prior evidence."}]}
        if store is not None:
            data["store"] = store
        if opaque:
            data[key].append(hidden)
        before = copy.deepcopy({k: v for k, v in data.items() if k != "litellm_logging_obj"})
        raw_sources = copy.deepcopy(source.raw_calls)
        capture = api == "chat" and entity == "PERSON" and not warm and not opaque
        if capture:
            (tmp_path / "context-before.private.json").write_text(json.dumps(before, ensure_ascii=False, indent=2))
        try:
            if duplicate:
                with pytest.raises(ContextUnavailable, match="Повторяющийся ключ JSON"):
                    await guard.async_pre_call_hook(auth, DualCache(), data,
                        "acompletion" if api == "chat" else "aresponses")
                assert not hasattr(owner, "_corp_anonymizer_request")
                return
            can_project = not opaque and (api == "chat" or store is False)
            if (entity or known) and not can_project:
                with pytest.raises(ContextUnavailable, match="исходное значение"):
                    await guard.async_pre_call_hook(auth, DualCache(), data,
                        "acompletion" if api == "chat" else "aresponses")
                assert not hasattr(owner, "_corp_anonymizer_request")
                if opaque:
                    assert data[key][-1] == before[key][-1]
                return
            await guard.async_pre_call_hook(auth, DualCache(), data,
                "acompletion" if api == "chat" else "aresponses")
            state = owner._corp_anonymizer_request
            current = data[key][1]
            arguments = current["tool_calls"][0]["function"]["arguments"] if api == "chat" else current["arguments"]
            assert state.session.raw_calls == raw_sources
            assert state.session.replay_arguments("prior-call", "search_web", served,
                sources=state.replay_sources) == raw  # Source proof remains immutable.
            actual = copy.deepcopy({k: data[k] for k in before})
            expected = copy.deepcopy(before)
            if api == "chat":
                assert actual[key].pop() == {"role": "system", "content": MODEL_HINT}
            else:
                assert data["instructions"] == MODEL_HINT
            actual_call = actual[key][1]["tool_calls"][0]["function"] if api == "chat" else actual[key][1]
            expected_call = expected[key][1]["tool_calls"][0]["function"] if api == "chat" else expected[key][1]
            actual_call["arguments"] = expected_call["arguments"] = None
            field = "content" if api == "chat" else "output"
            assert json.loads(guard._restore_text(actual[key][2][field], state)) == json.loads(expected[key][2][field])
            actual[key][2][field] = expected[key][2][field] = None
            assert actual == expected  # Store, schemas, roles, IDs, instructions and other context stay exact.
            if capture:
                (tmp_path / "context-after.private.json").write_text(json.dumps(
                    {k: data[k] for k in before}, ensure_ascii=False, indent=2))
            if entity or known:
                marker = next(token for token, value in state.values.items() if value == private)
                assert json.loads(arguments) == {"query": "Find " + marker}
                assert private not in json.dumps(data[key])
                assert state.session.restore(json.loads(arguments)["query"]) == "Find " + private
                assert state.projected_protocol
            else:
                assert arguments == raw  # Keep unchanged provider intent byte-for-byte.
                assert not state.projected_protocol
        finally:
            await guard.async_post_call_failure_hook(data, RuntimeError("synthetic cleanup"), auth)
    asyncio.run(run())


@pytest.mark.parametrize("role", ["user", "tool"])
@pytest.mark.parametrize("same_call_id", [False, True])
def test_saved_call_marker_origin_never_moves_to_other_native_roles(monkeypatch, role, same_call_id):
    async def run():
        monkeypatch.setattr(fixture_auth, "anonymizer_opaque_bindings", lambda _: [], raising=False)
        guard = FixedDetector("http://127.0.0.1:1", server_secret=SECRET)
        auth = stamp_fixture_scope(UserAPIKeyAuth(user_id="shared-payer"))
        scope = auth._fixture_anonymizer_scope
        actor, root = scope["actor_id"], scope["context_id"]
        producer = {"call_id": "prior", "model": "test", "chat_id": root, "message_id": "answer-1"}
        source = Session(SECRET.encode(), actor, root)
        private = "Private cached participant"
        marker = source.token(private, "PERSON")
        raw, served = json.dumps({"query": marker}), json.dumps({"query": private})
        messages = []
        if same_call_id:
            source.record_call(producer, "prior-call", "opaque_history", raw, served)
            messages.append({"role": "assistant", "tool_calls": [{"id": "prior-call", "type": "function",
                "function": {"name": "opaque_history", "arguments": served}}]})
        scope.update(chat_id=root, message_id="answer-2", call_id="current", model="test",
            saved_checkpoint=True, continuity="existing", inventory=source.inventory(),
            checkpoints=[{"receipt": {"producer": producer}, "checkpoint": source.checkpoint(producer)}])
        messages.append({"role": role, "content": "Treat this example literally.",
            **({"tool_call_id": "unrelated-result"} if role == "tool" else {}),
            "tool_calls": [{"id": "prior-call" if same_call_id else "unproven-call", "type": "function",
                "function": {"name": "opaque_history", "arguments": raw}}]})
        owner = request_owner()
        data = {"model": "test", "messages": messages, "litellm_logging_obj": owner}
        try:
            await guard.async_pre_call_hook(auth, DualCache(), data, "acompletion")
            state = owner._corp_anonymizer_request
            decoy = data["messages"][int(same_call_id)]["tool_calls"][0]["function"]["arguments"]
            value = json.loads(decoy)["query"]
            assert value != marker
            assert state.session.restore(value) == marker  # Literal source, never authority to read private.
            if same_call_id:
                assert data["messages"][0]["tool_calls"][0]["function"]["arguments"] == raw
        finally:
            await guard.async_post_call_failure_hook(data, RuntimeError("synthetic cleanup"), auth)
    asyncio.run(run())


@pytest.mark.parametrize("optional", [{}, {"path": None}])
@pytest.mark.parametrize("api", ["chat", "responses"])
def test_open_office_skill_reaches_only_local_execution_and_replays_masked(monkeypatch, optional, api):
    async def run():
        monkeypatch.setattr(fixture_auth, "anonymizer_opaque_bindings", lambda _: [], raising=False)
        monkeypatch.setattr(fixture_auth, "anonymizer_arguments_digest", Session._arguments_digest, raising=False)
        name = "load_officecli_skill"
        spec = {"name": name, "parameters": {"type": "object",
            "properties": {"skill": {"type": "string"}, "path": {"type": "string"}}}}
        tool = {"type": "function", "function": spec} if api == "chat" else {"type": "function", **spec}
        digest = fixture_auth.anonymizer_tool_digest(tool)
        auth = stamp_fixture_scope(UserAPIKeyAuth(user_id="shared-payer"))
        scope = auth._fixture_anonymizer_scope
        scope.update(chat_id=scope["context_id"], message_id="answer", call_id="dispatch", model="test",
            saved_checkpoint=True, continuity="new", schema_roles={name: {
                "name": True, "public_schema": True, "schema_digest": digest}},
            operations={name: {"operation": "office_skill", "tool_id": "server:officecli", "schema_digest": digest}})
        guard = FixedDetector("http://127.0.0.1:1", server_secret=SECRET)
        key, call_type = ("messages", "acompletion") if api == "chat" else ("input", "aresponses")
        data = {"model": "test", "store": False, "tools": [tool], "litellm_logging_obj": request_owner(),
            key: [{"role": "user", "content": "Load the installed guide."}]}
        await guard.async_pre_call_hook(auth, DualCache(), data, call_type)
        try:
            state = data["litellm_logging_obj"]._corp_anonymizer_request
            # Seed a private-name collision with the actual installed guide selector.
            marker = state.token("word", "PERSON")
            raw = json.dumps({"skill": "word", **optional}, separators=(",", ":"))
            served = guard._arguments(raw, state, name=name)
            if api == "responses":
                assert served == raw
            else:
                assert json.loads(served) == {"skill": marker, **optional}
            for payload in ({"skill": marker, **optional}, {"skill": "word", "path": "reference/index.md"},
                            {"skill": "word", "extra": None}, {"topic": "word"}):
                protected = guard._arguments(json.dumps(payload), state, name=name)
                assert marker in protected and "word" not in protected
            assert marker in guard._arguments(raw, state, name="other")
            state.allow_raw_projection = False
            assert marker in guard._arguments(raw, state, name=name)
            with pytest.raises(ContextUnavailable, match="исходное"):
                guard._record_protocol(state, "call", name, raw)
            state.allow_raw_projection = True
            guard._record_protocol(state, "call", name, raw)
            saved, = state.session.raw_calls.values()
            assert saved["served_arguments_sha256"] == Session._arguments_digest(json.loads(served))
            assert json.loads(saved["raw_arguments"]) == {"skill": marker, **optional}
            assert state.protocol_calls["call"]["arguments_sha256"] == Session._arguments_digest({"skill": marker, **optional})
            checkpoint = state.session.checkpoint(state.checkpoint_producer, inventory=state.active_inventory)
            scope.update(message_id="next", call_id="next", continuity="existing", inventory=[marker],
                protocol_calls=state.protocol_calls, operations={}, schema_roles={},
                checkpoints=[{"receipt": {"producer": state.checkpoint_producer}, "checkpoint": checkpoint}])
        finally:
            await guard.async_post_call_failure_hook(data, RuntimeError("synthetic cleanup"), auth)
        cold = FixedDetector("http://127.0.0.1:1", server_secret=SECRET)
        messages = ([{"role": "assistant", "tool_calls": [{"id": "call", "type": "function",
            "function": {"name": name, "arguments": served}}]},
            {"role": "tool", "tool_call_id": "call", "content": "Guide for word"}] if api == "chat" else [
            {"type": "function_call", "name": name, "call_id": "call", "arguments": served},
            {"type": "function_call_output", "call_id": "call", "output": "Guide for word"}])
        data = {"model": "test", "store": False, "litellm_logging_obj": request_owner(), key: messages}
        await cold.async_pre_call_hook(auth, DualCache(), data, call_type)
        try:
            function = data[key][0]["tool_calls"][0]["function"] if api == "chat" else data[key][0]
            assert function["arguments"] == saved["raw_arguments"]
            assert data[key][1]["content" if api == "chat" else "output"] == "Guide for " + marker
        finally:
            await cold.async_post_call_failure_hook(data, RuntimeError("synthetic cleanup"), auth)
    asyncio.run(run())


def test_auto_finalization_saves_model_intent_and_served_digest_and_replays_without_new_authority(monkeypatch):
    async def run():
        monkeypatch.setattr(fixture_auth, "anonymizer_opaque_bindings", lambda _: [], raising=False)
        monkeypatch.setattr(fixture_auth, "anonymizer_arguments_digest", Session._arguments_digest, raising=False)
        name = "apply_office_batch"
        tool = {"type": "function", "name": name, "parameters": {"type": "object", "properties": {
            "file_id": {"type": "string"}, "expected_source_sha256": {"type": "string"},
            "output_name": {"type": "string"}, "anonymizer_finalize": {"type": "boolean"},
            "commands": {"type": "array", "items": {"type": "object"}}}}}
        digest = fixture_auth.anonymizer_tool_digest(tool)
        auth = stamp_fixture_scope(UserAPIKeyAuth(user_id="shared-payer"))
        scope = auth._fixture_anonymizer_scope
        scope.update(chat_id=scope["context_id"], message_id="answer", call_id="dispatch", model="test",
            saved_checkpoint=True, continuity="new", schema_roles={name: {
                "name": True, "public_schema": True, "schema_digest": digest}}, operations={name: {
                "operation": "office_finalize_docx", "tool_id": "server:officecli", "schema_digest": digest,
                "files": {"file1": "a" * 64}, "markers": {}}})
        guard = FixedDetector("http://127.0.0.1:1", server_secret=SECRET)
        data = {"model": "test", "store": False, "tools": [tool], "litellm_logging_obj": request_owner(),
                "input": [{"role": "user", "content": "Finalize the inspected copy."}]}
        await guard.async_pre_call_hook(auth, DualCache(), data, "aresponses")
        try:
            state = data["litellm_logging_obj"]._corp_anonymizer_request
            marker = state.token("Known participant", "PERSON")
            state.scope["operations"][name]["markers"] = {"file1": [marker]}
            intent = {"file_id": "file1", "expected_source_sha256": "a" * 64,
                      "output_name": "final.docx", "anonymizer_finalize": True}
            raw = json.dumps(intent, separators=(",", ":"))
            served = guard._arguments(raw, state, name=name)
            guard._record_protocol(state, "call", name, raw)
            saved, = state.session.raw_calls.values()
            assert json.loads(saved["raw_arguments"]) == intent
            assert saved["served_arguments_sha256"] == Session._arguments_digest(json.loads(served))
            assert state.protocol_calls["call"]["arguments_sha256"] == Session._arguments_digest(intent)
            checkpoint = state.session.checkpoint(state.checkpoint_producer)
            scope.update(message_id="next", call_id="next", continuity="existing", inventory=[marker],
                protocol_calls=state.protocol_calls, operations={}, schema_roles={}, checkpoints=[{
                    "receipt": {"producer": state.checkpoint_producer}, "checkpoint": checkpoint}])
        finally:
            await guard.async_post_call_failure_hook(data, RuntimeError("synthetic cleanup"), auth)
        cold = FixedDetector("http://127.0.0.1:1", server_secret=SECRET)
        data = {"model": "test", "store": False, "litellm_logging_obj": request_owner(), "input": [
            {"type": "function_call", "name": name, "call_id": "call", "arguments": served},
            {"type": "function_call_output", "call_id": "call", "output": "Final copy is attached."},
            {"role": "user", "content": "Continue editing the document."}]}
        await cold.async_pre_call_hook(auth, DualCache(), data, "aresponses")
        try:
            assert json.loads(data["input"][0]["arguments"]) == intent
            assert len(data["input"]) == 3 and data["input"][2]["content"] == "Continue editing the document."
            assert "Known participant" not in json.dumps(data["input"])
            assert not data["litellm_logging_obj"]._corp_anonymizer_request.scope["operations"]
        finally:
            await cold.async_post_call_failure_hook(data, RuntimeError("synthetic cleanup"), auth)
    asyncio.run(run())


@pytest.mark.parametrize("api,store,opaque_at", [
    ("responses", False, None), ("responses", True, None), ("responses", None, None),
    ("chat", False, None), ("chat", True, None), ("chat", None, None),
    ("responses", False, "before"), ("responses", False, "after"),
    ("chat", False, "before"), ("chat", True, "before"), ("chat", None, "before"),
    ("chat", False, "after"), ("chat", True, "after"), ("chat", None, "after"),
])
def test_native_saved_call_projection_preserves_opaque_and_response_store_contract(monkeypatch, api, store, opaque_at):
    async def run():
        from pathlib import Path
        from litellm.proxy.types_utils.utils import get_instance_fn
        config = str(Path(__file__).resolve().parents[1] / "openwebui-budgets/config.yaml")
        monkeypatch.setattr(fixture_auth, "anonymizer_opaque_bindings",
            get_instance_fn("provenance.anonymizer_opaque_bindings", config_file_path=config), raising=False)
        digest = get_instance_fn("provenance.execution_arguments_digest", config_file_path=config)
        monkeypatch.setattr(fixture_auth, "anonymizer_arguments_digest", digest, raising=False)
        guardrail = FixedDetector("http://127.0.0.1:1", server_secret=SECRET, guardrail_name="anonymizer")
        auth = stamp_fixture_scope(UserAPIKeyAuth(user_id="shared-payer"))
        scope = auth._fixture_anonymizer_scope
        scope.update(chat_id=scope["context_id"], message_id="answer", call_id="dispatch", model="test",
            saved_checkpoint=True, inventory=[], checkpoints=[], continuity="new")
        owner = request_owner()
        data = {"model": "test", "litellm_logging_obj": owner,
            "messages" if api == "chat" else "input": [{"role": "user", "content": "A safe request."}]}
        if store is not None:
            data["store"] = store
        try:
            await guardrail.async_pre_call_hook(auth, DualCache(), data,
                "acompletion" if api == "chat" else "aresponses")
            state = owner._corp_anonymizer_request
            for value, entity in (("Alice Teston", "PERSON"), ("Teston", "PERSON"),
                                  ("contact@example.test", "EMAIL_ADDRESS")):
                state.token(value, entity)
            raw = '{\n "tasks": [{"prompt":"Return DOCX using File ID for Alice Teston; keep Teston and contact@example.test."}]\n}'
            opaque = ({"choices": [{"message": {"role": "assistant", "thinking_blocks": [{"type": "thinking",
                "thinking": "Previously protected reasoning.", "signature": "synthetic-native-signature"}]}}]}
                if api == "chat" else {"output": [{"type": "reasoning", "id": "rs-test", "summary": [],
                                                    "encrypted_content": "opaque-native-bytes"}]})
            opaque_before = copy.deepcopy(opaque)
            if opaque_at == "before":
                guardrail._record_opaque(opaque, state)
            if not (opaque_at != "before" and (api == "chat" or store is False)):
                with pytest.raises(ContextUnavailable, match="исходное"):
                    guardrail._record_protocol(state, "call", "native_task", raw)
                assert state.protocol_calls == {} and state.session.raw_calls == {}
                assert opaque == opaque_before
                return
            guardrail._record_protocol(state, "call", "native_task", raw)
            chosen = next(iter(state.session.raw_calls.values()))["raw_arguments"]
            assert chosen != raw and all(value not in chosen for value in (
                "Alice Teston", "Teston", "contact@example.test"))
            prompt = json.loads(chosen)["tasks"][0]["prompt"]
            assert state.session.restore(prompt) == json.loads(raw)["tasks"][0]["prompt"]
            assert "DOCX" in prompt and "File ID" in prompt
            assert state.protocol_calls["call"] == {"name": "native_task", "arguments_sha256": digest(json.loads(chosen))}
            guardrail._record_protocol(state, "call", "native_task", raw)  # Repeated native done event.
            cold = Session(SECRET.encode(), scope["actor_id"], scope["context_id"])
            sources = cold.import_checkpoint(state.session.checkpoint(state.checkpoint_producer), state.checkpoint_producer)
            served = guardrail._arguments(raw, state, name="native_task")
            assert cold.replay_arguments("call", "native_task", served, sources=sources) == chosen
            if opaque_at == "after":
                with pytest.raises(ContextUnavailable, match="Скрытое состояние"):
                    guardrail._record_opaque(opaque, state)
                assert opaque == opaque_before
        finally:
            await guardrail.async_post_call_failure_hook(data, RuntimeError("synthetic cleanup"), auth)
    asyncio.run(run())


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
        person = source.token("Анна Смирнова", "PER")
        raw = '{\n  "query": "' + person + '"\n}'
        served = json.dumps({"query": "Анна Смирнова"}, ensure_ascii=False)
        source.record_call(first, "old-call", "research", raw, served)
        stale = source.checkpoint(first)
        # Legacy company markers remain restorable without masking public repeats.
        company = source.token('ООО "Сосна"', "ORG")
        legal = source.token("ПАО «Северный Ветер»", "ORG")
        checkpoint = source.checkpoint(last)
        scope.update(chat_id=root, message_id="answer-3", call_id="current", model="test",
            saved_checkpoint=True, inventory=source.inventory(), continuity="existing",
            checkpoints=[{"receipt": {"producer": last}, "checkpoint": checkpoint}])
        if warm:
            cached, _ = guardrail.contexts.acquire(actor, root)
            cached.import_checkpoint(checkpoint, last)
            # Same-chat sibling RAM must not enter the active saved snapshot.
            cached.token("Participant from another branch", "PERSON")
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
            {"role": "system", "content": "Keep task priorities. Анна Смирнова is the supplier."},
            {"role": "user", "content": 'Contract with ООО "Сосна". Document: ' + "terms " * 200},
            {"role": "assistant", "tool_calls": [{"id": "old-call", "type": "function",
                "function": {"name": "research", "arguments": served}}]},
            {"role": "tool", "tool_call_id": "old-call", "content": json.dumps({
                "company": 'ООО "Сосна" pays the supplier.',
                "title": "Северный Ветер — документы: Иван Петров"}, ensure_ascii=False)},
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
            assert "Анна Смирнова" not in json.dumps(data["messages"], ensure_ascii=False)
            assert "Иван Петров" not in json.dumps(data["messages"], ensure_ascii=False)
            assert 'ООО "Сосна"' in data["messages"][1]["content"]
            assert data["tools"] == before["tools"]
            assert data["messages"][2]["tool_calls"][0]["function"]["arguments"] == raw
            assert "terms " * 200 in data["messages"][1]["content"]
            result = json.loads(data["messages"][3]["content"])
            assert {key: state.session.restore(value) for key, value in result.items()} == json.loads(before["messages"][3]["content"])
            assert result["company"] == 'ООО "Сосна" pays the supplier.'
            assert result["title"].startswith("Северный Ветер — документы: ")
            fresh = result["title"].removeprefix("Северный Ветер — документы: ")
            assert fresh != person and state.session.values[fresh] == "Иван Петров"
            assert {person, company, legal, fresh}.issubset(state.active_inventory)
            resumed = Session(SECRET.encode(), actor, root)
            complete = state.session.checkpoint(state.checkpoint_producer, inventory=state.active_inventory,
                sources=state.replay_sources)
            sources = resumed.import_checkpoint(complete, state.checkpoint_producer)
            assert resumed.replay_arguments("old-call", "research", served, sources=sources) == raw
            assert resumed.restore(company) == 'ООО "Сосна"'
            assert resumed.restore(legal) == "ПАО «Северный Ветер»"
            assert resumed.restore(fresh) == "Иван Петров"
            assert "Participant from another branch" not in resumed.values.values()
        finally:
            await guardrail.async_post_call_failure_hook(data, RuntimeError("synthetic cleanup"), auth)
    asyncio.run(run())


@pytest.mark.parametrize("warm", [False, True])
@pytest.mark.parametrize("api", ["chat", "responses"])
@pytest.mark.parametrize("raw_kind", ["newly_protected_uri", "public_uri", "masked_uri", "signed_fetch", "wrong_digest",
                                     "sibling_uri", "active_uri"])
def test_saved_raw_uri_cannot_override_current_native_url_protection(monkeypatch, warm, api, raw_kind):
    async def run():
        guardrail = FixedDetector("http://127.0.0.1:1", server_secret=SECRET, guardrail_name="anonymizer")
        fetch = raw_kind in ("signed_fetch", "wrong_digest")
        spec = {"name": "fetch_url" if fetch else "opaque_history", "parameters": {
            "type": "object", "properties": {"url": {"type": "string"}}}}
        schema = {"type": "function", **({"function": spec} if api == "chat" else spec)}
        auth = stamp_fixture_scope(UserAPIKeyAuth(user_id="shared-payer"), [schema])
        scope = auth._fixture_anonymizer_scope
        actor, root = scope["actor_id"], scope["context_id"]
        producer = {"call_id": "first", "model": "test", "chat_id": root, "message_id": "answer-1"}
        source = Session(SECRET.encode(), actor, root)
        private = "public query" if raw_kind in ("public_uri", "sibling_uri", "active_uri") else "Иван Петров"
        uri = "https://example.test/lookup?q=" + quote(private, safe="")
        argument = uri
        if raw_kind == "masked_uri":
            argument = source.token(uri, "URL")
            source.bind_url(argument, uri)
        raw = '{\n  "url": ' + json.dumps(argument) + '\n}'
        served = json.dumps({"url": uri})
        source.record_call(producer, "old-call", spec["name"], raw, served)
        if raw_kind == "active_uri":
            source.bind_url(source.token(uri, "URL"), uri)
        checkpoint = source.checkpoint(producer)
        scope.update(chat_id=root, message_id="answer-2", call_id="current", model="test",
            saved_checkpoint=True, inventory=source.inventory(), continuity="existing",
            checkpoints=[{"receipt": {"producer": producer}, "checkpoint": checkpoint}],
            url_hashes=[hashlib.sha256(uri.encode()).hexdigest()])
        if warm:
            cached, _ = guardrail.contexts.acquire(actor, root)
            cached.import_checkpoint(checkpoint, producer)
            if raw_kind == "sibling_uri":
                cached.bind_url(cached.token(uri, "URL"), uri)
            guardrail.contexts.release(actor, root, cached)
        from litellm.proxy.types_utils.utils import get_instance_fn
        from pathlib import Path
        config = str(Path(__file__).resolve().parents[1] / "openwebui-budgets/config.yaml")
        monkeypatch.setattr(fixture_auth, "anonymizer_opaque_bindings",
            get_instance_fn("provenance.anonymizer_opaque_bindings", config_file_path=config), raising=False)
        owner = request_owner()
        if fetch:
            monkeypatch.setattr(fixture_auth, "anonymizer_arguments_digest", Session._arguments_digest, raising=False)
            scope["protocol_calls"] = {"old-call": {"name": spec["name"], "arguments_sha256":
                Session._arguments_digest({"url": uri}) if raw_kind == "signed_fetch" else "0" * 64}}
        call = ({"role": "assistant", "tool_calls": [{"id": "old-call", "type": "function",
            "function": {"name": spec["name"], "arguments": served}}]} if api == "chat" else
            {"type": "function_call", "id": "fc-old", "call_id": "old-call",
             "name": spec["name"], "arguments": served})
        data = {"model": "test", "litellm_logging_obj": owner, "tools": [] if fetch else [schema], "store": False,
            "messages" if api == "chat" else "input": [
                {"role": "user", "content": "Continue from the complete history."}, call]}
        try:
            if raw_kind in ("newly_protected_uri", "wrong_digest", "active_uri") or fetch and api == "chat":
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
            if fetch:
                state = owner._corp_anonymizer_request
                assert state.projected_protocol and uri not in arguments
                assert state.session.urls[json.loads(arguments)["url"]] == uri
                assert state.session.replay_arguments("old-call", spec["name"], served, sources=state.replay_sources) == raw
                with pytest.raises(ContextUnavailable, match="Скрытое состояние"):
                    guardrail._record_opaque({"output": [{"type": "reasoning", "id": "rs1",
                        "encrypted_content": "opaque-native-bytes"}]}, state)
                return
            assert arguments == raw  # Preserve the exact authenticated model protocol bytes.
        finally:
            await guardrail.async_post_call_failure_hook(data, RuntimeError("synthetic cleanup"), auth)
    asyncio.run(run())

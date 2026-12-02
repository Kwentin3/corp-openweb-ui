"""Native translators/models; only the external detector is substituted."""

import asyncio
import copy
import json
from datetime import datetime

import pytest
from litellm import ModelResponse
from litellm.caching.caching import DualCache
from litellm.litellm_core_utils.litellm_logging import Logging
from litellm.types.utils import ModelResponseStream
from litellm.proxy._types import UserAPIKeyAuth

from guardrail import CorporateAnonymizer, _RequestState, _PendingToken
from anonymizer_context import ContextCache, ContextUnavailable, MARKER, Session
from proxy_fixture import fixture_auth, stamp_fixture_scope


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

    async def detect_many(self, texts):
        result = []
        for text in texts:
            spans = []
            for entity, value in (("PERSON", PERSON), ("ORGANIZATION", COMPANY)):
                start = 0
                while (start := text.find(value, start)) >= 0:
                    spans.append(dict(start=start, end=start + len(value), entity_type=entity, score=1.0))
                    start += len(value)
            result.append(spans)
        return result


def request_owner(stream=False):
    owner = Logging(model="test", messages=[], stream=stream, call_type="acompletion",
                   start_time=datetime.now(), litellm_call_id="test", function_id="test")
    return owner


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
            response = {"model": "test", "output": [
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
        raw_text = "Ответ: " + tokens[PERSON]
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
            assert "".join(event.choices[0].delta.content or "" for event in output) == "Ответ: " + PERSON
            arguments = "".join(call.function.arguments or "" for event in output for call in event.choices[0].delta.tool_calls or [])
        else:
            assert "".join(event["delta"] for event in output if event["type"] == "response.output_text.delta") == "Ответ: " + PERSON
            arguments = "".join(event["delta"] for event in output if event["type"] == "response.function_call_arguments.delta")
            assert next(event["text"] for event in output if event["type"] == "response.output_text.done") == "Ответ: " + PERSON
        assert json.loads(arguments) == {"query": COMPANY}
    asyncio.run(run())


def test_detector_failure_and_forged_bypass_do_not_open_request():
    async def run():
        guardrail = FixedDetector("http://127.0.0.1:1", server_secret="test-server-secret-at-least-32-bytes")
        request = {"litellm_logging_obj": request_owner(), "metadata": {"bypass_anonymizer": True, "operation": "research"}}
        bind_component_context(guardrail, request)
        result = await guardrail.apply_guardrail(inputs={"texts": [PERSON]}, request_data=request, input_type="request")
        assert PERSON not in result["texts"][0]
        async def fail(text):
            raise TimeoutError("detector unavailable")
        guardrail.detect_many = fail
        with pytest.raises(ContextUnavailable, match="не отправлены"):
            await guardrail.apply_guardrail(inputs={"texts": [PERSON + " новый контекст"]}, request_data=request, input_type="request")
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

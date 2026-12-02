"""Stage-1 prototype. Native LiteLLM 1.105.1 hooks; never an HTTP/SSE owner.

The caller must provide the full stateless history. Request state lives only on
the native request Logging object, never in metadata, a cache or a database.
There is deliberately no bypass until a server-owned operation binding exists.
"""

import copy
import hashlib
import hmac
import json
import re

import httpx
from litellm.integrations.custom_guardrail import CustomGuardrail
from litellm.llms.openai.responses.guardrail_translation.handler import OpenAIResponsesHandler


class ResponsesInputHandler(OpenAIResponsesHandler):
    """Pinned native extraction gap: tool arguments/results use other fields.

    Project only those fields to native content extraction/writeback. All
    original envelope fields, opaque items and native mappings stay in place.
    """

    _content_fields = {"function_call": "arguments", "function_call_output": "output"}

    def _extract_input_text_and_images(self, message, msg_idx, texts_to_check, images_to_check, task_mappings):
        field = self._content_fields.get(message.get("type"))
        projected = {**message, "content": message.get(field)} if field else message
        return super()._extract_input_text_and_images(
            projected, msg_idx, texts_to_check, images_to_check, task_mappings
        )

    async def _apply_guardrail_responses_to_input(self, messages, responses, task_mappings):
        for rewritten, (index, content_index) in zip(responses, task_mappings):
            field = self._content_fields.get(messages[index].get("type"))
            if field:
                projected = [{"content": messages[index].get(field)}]
                await super()._apply_guardrail_responses_to_input(projected, [rewritten], [(0, content_index)])
                messages[index][field] = projected[0]["content"]
            else:
                await super()._apply_guardrail_responses_to_input(messages, [rewritten], [(index, content_index)])


class _RequestState:
    def __init__(self, secret, principal):
        self.key = hmac.digest(secret, principal.encode("utf-8"), "sha256")
        self.values = {}

    def __repr__(self):
        return "<anonymizer request state>"

    def token(self, value, entity_type="TEXT"):
        source = json.dumps([entity_type, value], ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        token = "__ANON_" + hmac.new(self.key, source, hashlib.sha256).hexdigest() + "__"
        if token in self.values and self.values[token] != value:
            raise ValueError("Anonymizer marker collision")
        self.values[token] = value
        return token

    def restore(self, text, *, json_fragment=False):
        unknown = set(re.findall(r"__ANON_[0-9a-f]{64}__", text)) - self.values.keys()
        if unknown:
            raise ValueError("Unknown anonymizer marker; complete history is required")
        for token, value in self.values.items():
            replacement = json.dumps(value, ensure_ascii=False)[1:-1] if json_fragment else value
            text = text.replace(token, replacement)
        return text


class _PendingToken:
    """Only withhold the longest suffix that can begin a known marker."""

    def __init__(self, state, *, json_fragment=False):
        self.state = state
        self.json_fragment = json_fragment
        self.pending = ""

    def feed(self, text, *, final=False):
        text = self.state.restore(self.pending + text, json_fragment=self.json_fragment)
        keep = 0
        if not final:
            prefix = "__ANON_"
            for length in range(1, min(73, len(text)) + 1):
                suffix = text[-length:]
                if prefix.startswith(suffix) or (
                    suffix.startswith(prefix)
                    and re.fullmatch(r"(?:[0-9a-f]{0,64}|[0-9a-f]{64}_)\Z", suffix[len(prefix):])
                ):
                    keep = length
        self.pending = text[-keep:] if keep else ""
        emitted = text[:-keep] if keep else text
        return emitted


def _get(value, key, default=None):
    return value.get(key, default) if isinstance(value, dict) else getattr(value, key, default)


def _set(value, key, content):
    if isinstance(value, dict):
        value[key] = content
    else:
        setattr(value, key, content)


def _state(request_data, logging_obj=None, *, create=False, secret=None):
    owner = logging_obj or request_data.get("litellm_logging_obj")
    if owner is None:
        raise RuntimeError("Anonymizer needs the native request Logging owner")
    state = getattr(owner, "_corp_anonymizer_request", None)
    if state is None and create:
        principal = getattr(owner, "_corp_anonymizer_principal", None)
        if not isinstance(principal, str) or not principal or secret is None:
            raise RuntimeError("Verified native anonymizer principal unavailable")
        state = _RequestState(secret, principal)
        state.owner_id = id(owner)
        setattr(owner, "_corp_anonymizer_request", state)
    if not isinstance(state, _RequestState):
        raise RuntimeError("Anonymizer request state unavailable")
    if state.owner_id != id(owner):
        raise RuntimeError("Native anonymizer Logging owner changed within the request")
    return state


def _release(request_data):
    owner = request_data.get("litellm_logging_obj")
    state = getattr(owner, "_corp_anonymizer_request", None)
    if isinstance(state, _RequestState):
        state.values.clear()
        state.key = b""
        delattr(owner, "_corp_anonymizer_request")


class CorporateAnonymizer(CustomGuardrail):
    use_native_lifecycle_hooks = True

    def __init__(self, detector_url, server_secret, detector_token, **kwargs):
        if not isinstance(server_secret, str) or len(server_secret.encode("utf-8")) < 32:
            raise ValueError("Anonymizer requires a server secret of at least 32 bytes")
        self.server_secret = server_secret.encode("utf-8")
        if not isinstance(detector_token, str) or len(detector_token) < 32:
            raise ValueError("Anonymizer requires the detector transport bearer")
        self.detector_token = detector_token
        kwargs.update(default_on=True, mask_request_content=True, mask_response_content=True)
        kwargs.setdefault("event_hook", ["pre_call", "post_call"])
        super().__init__(**kwargs)
        self.detector_url = detector_url.rstrip("/")

    async def async_pre_call_hook(self, user_api_key_dict, cache, data, call_type):
        from litellm.proxy.utils import unified_guardrail

        owner = data.get("litellm_logging_obj")
        principal = user_api_key_dict.user_id
        if owner is None or not isinstance(principal, str) or not principal:
            raise RuntimeError("Verified native anonymizer principal unavailable")
        owner._corp_anonymizer_principal = principal
        if call_type in ("responses", "aresponses"):
            try:
                return await ResponsesInputHandler().process_input_messages(
                    data=data, guardrail_to_apply=self, litellm_logging_obj=owner
                )
            except BaseException:
                _release(data)
                raise
        data["guardrail_to_apply"] = self
        try:
            return await unified_guardrail.async_pre_call_hook(
                user_api_key_dict=user_api_key_dict, cache=cache, data=data, call_type=call_type
            )
        except BaseException:
            _release(data)
            raise

    async def async_post_call_success_hook(self, data, user_api_key_dict, response):
        from litellm.proxy.utils import unified_guardrail

        data["guardrail_to_apply"] = self
        try:
            return await unified_guardrail.async_post_call_success_hook(
                data=data, user_api_key_dict=user_api_key_dict, response=response
            )
        finally:
            _release(data)

    async def detect(self, text):
        # Native-compatible Presidio analyze contract. Timeout/error blocks.
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(
                self.detector_url + "/analyze", json={"text": text, "language": "ru"},
                headers={"Authorization": "Bearer " + self.detector_token},
            )
            response.raise_for_status()
            return response.json()

    async def _mask(self, text, state):
        spans = await self.detect(text)
        if not isinstance(spans, list):
            raise ValueError("Invalid detector response")
        accepted = []
        for span in spans:
            start, end = span.get("start"), span.get("end")
            if type(start) is not int or type(end) is not int or not 0 <= start < end <= len(text):
                raise ValueError("Invalid detector span")
            if not isinstance(span.get("entity_type"), str):
                raise ValueError("Invalid detector entity")
            accepted.append((start, end, span["entity_type"]))
        # Select enclosing spans once. Crossing overlaps are ambiguous: block.
        selected = []
        for start, end, entity_type in sorted(set(accepted), key=lambda pair: (pair[0], -pair[1], pair[2])):
            if selected and start < selected[-1][1]:
                if end <= selected[-1][1]:
                    continue
                raise ValueError("Crossing detector spans")
            selected.append((start, end, entity_type))
        for start, end, entity_type in reversed(selected):
            text = text[:start] + state.token(text[start:end], entity_type) + text[end:]
        return text

    async def _arguments(self, raw, state, *, masking):
        # JSON values, never function/argument names. This keeps quotes and
        # backslashes valid when a company name returns through a tool call.
        parsed = json.loads(raw)

        async def visit(value):
            if isinstance(value, str):
                return await self._mask(value, state) if masking else state.restore(value)
            if isinstance(value, list):
                return [await visit(item) for item in value]
            if isinstance(value, dict):
                return {key: await visit(item) for key, item in value.items()}
            return value

        return json.dumps(await visit(parsed), ensure_ascii=False, separators=(",", ":"))

    async def _schema(self, value, state, key=None):
        if isinstance(value, str):
            masked = await self._mask(value, state)
            if masked != value and key in ("name", "type", "$ref", "format"):
                raise ValueError("PII in tool schema identity cannot be rewritten")
            return masked
        if isinstance(value, list):
            return [await self._schema(item, state, key) for item in value]
        if isinstance(value, dict):
            result = {}
            for field, item in value.items():
                if await self._mask(field, state) != field:
                    raise ValueError("PII in tool schema key cannot be rewritten")
                result[field] = await self._schema(item, state, field)
            return result
        return value

    async def apply_guardrail(self, inputs, request_data, input_type, logging_obj=None):
        masking = input_type == "request"
        state = _state(request_data, logging_obj, create=masking, secret=self.server_secret)
        # Native translators treat a different structured_messages object as an
        # explicit replacement, which takes precedence over their texts rewrite.
        # Keep every untouched view by identity; copy only the fields we modify.
        result = dict(inputs)
        argument_texts = {
            _get(_get(call, "function"), "arguments")
            for message in inputs.get("structured_messages", [])
            for call in _get(message, "tool_calls", []) or []
            if isinstance(_get(_get(call, "function"), "arguments"), str)
        }
        result["texts"] = [
            (await self._arguments(text, state, masking=True) if text in argument_texts
             else await self._mask(text, state)) if masking else state.restore(text)
            for text in inputs.get("texts", [])
        ]
        if masking and "tools" in result:
            result["tools"] = await self._schema(result["tools"], state)
        if "tool_calls" in inputs:
            result["tool_calls"] = copy.deepcopy(inputs["tool_calls"])
        for call in result.get("tool_calls", []):
            function = _get(call, "function")
            arguments = _get(function, "arguments")
            if not isinstance(arguments, str):
                raise ValueError("Unsupported tool arguments")
            _set(function, "arguments", await self._arguments(arguments, state, masking=masking))
        return result

    async def async_post_call_streaming_iterator_hook(self, user_api_key_dict, response, request_data):
        """Rewrite native delta objects; LiteLLM still owns stream serialization.

        Each text/arguments channel holds at most one unfinished known marker.
        Snapshot events are independently restored, avoiding duplicate deltas.
        """
        state = _state(request_data)
        channels = {}
        last_deltas = {}
        sequence_offset = 0

        def delta(key, text, *, json_fragment=False, final=False):
            pending = channels.setdefault(key, _PendingToken(state, json_fragment=json_fragment))
            return pending.feed(text, final=final)

        try:
            async for event in response:
                kind = _get(event, "type")
                if kind is not None and _get(event, "sequence_number") is not None:
                    _set(event, "sequence_number", _get(event, "sequence_number") + sequence_offset)
                if kind in ("response.output_text.done", "response.function_call_arguments.done", "response.completed", "response.incomplete", "response.failed"):
                    finishing = list(channels) if kind in ("response.completed", "response.incomplete", "response.failed") else [
                        ("responses", _get(event, "output_index"), _get(event, "content_index"), kind == "response.function_call_arguments.done")
                    ]
                    for key in finishing:
                        pending = channels.get(key)
                        if pending is None or not pending.pending:
                            continue
                        if pending.pending.startswith("__ANON_"):
                            raise ValueError("Incomplete anonymizer marker at stream end")
                        tail = pending.feed("", final=True)
                        flushed = copy.deepcopy(last_deltas[key])
                        _set(flushed, "delta", tail)
                        if _get(event, "sequence_number") is not None:
                            _set(flushed, "sequence_number", _get(event, "sequence_number"))
                            _set(event, "sequence_number", _get(event, "sequence_number") + 1)
                            sequence_offset += 1
                        yield flushed
                if kind is None and _get(event, "choices") is not None:
                    for choice in event.choices:
                        choice_delta = choice.delta
                        text = choice_delta.content
                        key = ("chat", choice.index, "text")
                        if isinstance(text, str):
                            choice_delta.content = delta(key, text)
                        for call in choice_delta.tool_calls or []:
                            function = call.function
                            arguments = _get(function, "arguments")
                            if isinstance(arguments, str):
                                function.arguments = delta(("chat", choice.index, call.index), arguments, json_fragment=True)
                        if choice.finish_reason is not None:
                            for channel, pending in channels.items():
                                if channel[:2] != ("chat", choice.index) or not pending.pending:
                                    continue
                                if pending.pending.startswith("__ANON_") or channel[-1] != "text":
                                    raise ValueError("Incomplete anonymizer marker at stream end")
                                choice_delta.content = (choice_delta.content or "") + pending.feed("", final=True)
                elif kind in ("response.output_text.delta", "response.function_call_arguments.delta"):
                    is_arguments = kind == "response.function_call_arguments.delta"
                    key = ("responses", _get(event, "output_index"), _get(event, "content_index"), is_arguments)
                    last_deltas[key] = event
                    _set(event, "delta", delta(key, _get(event, "delta", ""), json_fragment=is_arguments))
                elif kind == "response.output_text.done":
                    _set(event, "text", state.restore(_get(event, "text", "")))
                elif kind == "response.function_call_arguments.done":
                    _set(event, "arguments", await self._arguments(_get(event, "arguments"), state, masking=False))
                elif kind in ("response.content_part.added", "response.content_part.done"):
                    part = _get(event, "part")
                    if _get(part, "type") == "output_text":
                        _set(part, "text", state.restore(_get(part, "text", "")))
                elif kind in ("response.output_item.added", "response.output_item.done"):
                    await self._restore_item(_get(event, "item"), state)
                elif kind in ("response.created", "response.in_progress", "response.completed", "response.incomplete", "response.failed"):
                    envelope = _get(event, "response")
                    for item in _get(envelope, "output", []) or []:
                        await self._restore_item(item, state)
                    if kind in ("response.completed", "response.incomplete", "response.failed") and any(p.pending for p in channels.values()):
                        raise ValueError("Incomplete anonymizer marker at stream end")
                yield event
            if any(p.pending for p in channels.values()):
                raise ValueError("Incomplete anonymizer marker at stream end")
        finally:
            _release(request_data)

    async def _restore_item(self, item, state):
        if _get(item, "type") == "function_call":
            arguments = _get(item, "arguments", "")
            if arguments:
                _set(item, "arguments", await self._arguments(arguments, state, masking=False))
        for part in _get(item, "content", []) or []:
            if _get(part, "type") == "output_text":
                _set(part, "text", state.restore(_get(part, "text", "")))

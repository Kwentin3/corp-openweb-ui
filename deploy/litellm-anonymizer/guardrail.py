"""Native LiteLLM 1.105.1 hooks; no HTTP/SSE ownership or provider core patch.

The native Logging request holds a lease on bounded actor/context RAM. Only
server-authenticated operation descriptors permit original tool arguments.
"""

import copy
import hashlib
from itertools import chain
import json
import logging
import math
import os
from pathlib import Path
import re
from urllib.parse import unquote, urlsplit

import httpx
from fastapi.encoders import jsonable_encoder
from litellm._logging import verbose_logger, verbose_proxy_logger, verbose_router_logger
from litellm.integrations.custom_guardrail import CustomGuardrail
from litellm.llms.openai.chat.guardrail_translation.handler import OpenAIChatCompletionsHandler
from litellm.llms.openai.responses.guardrail_translation.handler import OpenAIResponsesHandler
from anonymizer_context import ContextCache, ContextUnavailable, KINDS, MARKER, MARKER_LIKE, Session
from anonymizer_detector import DetectorClient, DetectorInputLimitError


_URL = re.compile(r"https?://[^\s<>\"']+")
_PUBLIC_OCCURRENCES = {"PUBLIC_AMOUNT": "ACC"}

_DOCX_FORMTEXT_LOCK_COMMAND = {
    "command": "raw-set", "part": "/document",
    "xpath": "/w:document/w:body//w:fldChar[w:ffData]",
    "action": "setattr", "xml": "w:fldLock=true",
}

MODEL_HINT = (
    "Чувствительные значения представлены служебными метками в двойных квадратных скобках. "
    "Копируйте метку целиком вместе с обеими парами скобок, в том числе в аргументах инструментов. "
    "В поисковый запрос включайте нужные метки целиком. Перед отправкой запроса во внешний поиск инструмент заменит все включённые метки исходными значениями. "
    "Не используйте отдельно идентификатор из метки и не угадывайте исходное значение. "
    "Совпадение метки само по себе не объединяет людей или компании: различайте их по ролям и остальным реквизитам. "
    "Разные метки могут представлять разные записи одного контакта и сами по себе не доказывают расхождение. "
    "В связном русском тексте ответа у каждой метки ФИО (PER) указывайте нужный падеж, включая именительный. "
    "Перед закрывающими скобками добавьте или замените один суффикс: "
    "кто? |nomn, нет кого? |gent, кому? |datv, вижу кого? |accs, с кем? |ablt, о ком? |loct. "
    "В дословных цитатах и аргументах инструментов копируйте метку без изменений. "
    "Для остальных типов меток падеж недопустим. "
    "Суффиксы |jint и |jfloat сохраняйте точно: они обозначают тип конкретного JSON-значения; "
    "метки с одинаковой частью до суффикса относятся к одному точному исходному значению. "
    "В ссылках выбирайте выданный адрес целиком, не добавляйте в URL другие скрытые значения."
)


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
    def __init__(self, session, scope, cache, owner, *, auth_owner=None, auth=None):
        self.session, self.scope, self.cache = session, scope, cache
        self.owner_id = id(owner)
        self.api = None
        self.auth_owner, self.auth = auth_owner, auth
        self.saved_receipt = (scope.get("category") == "personal" and all(
            scope.get(key) for key in ("root_chat_id", "chat_id", "message_id", "call_id", "model"))
            or scope.get("category") == "service" and bool(scope.get("service_task"))
            and scope.get("continuity") in ("new", "existing")
            and all(scope.get(key) for key in ("root_chat_id", "chat_id", "call_id", "model"))
            or scope.get("category") == "api" and scope.get("continuity") in ("new", "existing")
            and scope.get("operation_id") == scope.get("context_id")
            and all(scope.get(key) for key in ("operation_id", "call_id", "model"))
            and all(scope.get(key) is None for key in ("root_chat_id", "chat_id", "message_id", "root_message_id")))
        self.protocol_calls = {}
        self.tool_schemas = {}
        self.receipt_snapshot = None
        self.refusal_seen = False
        self.native_end_seen = False
        self.round_rejected = False
        self.replay_sources = set()
        self.saved_url_keys = set() if scope.get("saved_checkpoint") is True else None
        self.input_sha256 = None
        self.active_inventory = set(scope.get("inventory") or [])
        self.allow_raw_projection = False
        self.projected_protocol = False
        self.native_results = ()
        self.native_preloads = {}
        self.raw_destination = None
        self.raw_http = None
        self.raw_client = None
        self.raw_sent = False

    @property
    def checkpoint_producer(self):
        if self.raw_destination is None and self.saved_receipt and self.scope.get("category") == "personal" and self.scope.get("saved_checkpoint") is True:
            return {"call_id": self.scope["call_id"], "model": self.scope["model"],
                    "chat_id": self.scope["chat_id"], "message_id": self.scope["message_id"]}
        return None

    @property
    def masking_inventory(self):
        # The signed active history and this request's detections own literal
        # matches. The root-chat Session still owns allocation and restoration.
        return self.active_inventory if self.scope.get("saved_checkpoint") is True else None

    @property
    def values(self):
        return self.session.values

    def __repr__(self):
        return "<anonymizer request state>"

    def token(self, value, entity_type="TEXT", *, json_type=None):
        marker = self.session.token(value, entity_type, json_type=json_type)
        self.active_inventory.add(marker)
        return marker

    def restore(self, text, *, json_fragment=False, json_value=False, fallback_person_case=False):
        if self.raw_destination is not None:
            return text
        restored = self.session.restore(text, json_fragment=json_fragment, json_value=json_value,
                                        fallback_person_case=fallback_person_case)
        self.remember_markers(text)
        return restored

    def remember_markers(self, text):
        for match in MARKER.finditer(text):
            if match.group() in self.session.values:
                self.active_inventory.add(match.group())
            if match["case"]:
                self.active_inventory.add("[[" + match["kind"] + ":" + match["size"] + ":" + match["proof"] + "]]")


class _PendingToken:
    """Only withhold the longest suffix that can begin a known marker."""

    def __init__(self, state, *, json_fragment=False):
        self.state = state
        self.json_fragment = json_fragment
        self.pending = ""

    def feed(self, text, *, final=False):
        text = self.pending + text
        keep = 0
        if not final:
            starts = list(re.finditer(r"(?i)(?:\[\[?|\b)(?:" + "|".join(KINDS) + r")\s*[:_\-]", text))
            if starts and "]]" not in text[starts[-1].start():]:
                keep = len(text) - starts[-1].start()
                if keep > 96:
                    raise ContextUnavailable("Модель изменила служебную метку; ответ остановлен.")
            if not keep:
                prefixes = [opening + kind + separator for kind in KINDS for opening in ("[[", "[", "") for separator in (":", "_", "-")]
                for length in range(1, min(16, len(text)) + 1):
                    if any(prefix.lower().startswith(text[-length:].lower()) for prefix in prefixes):
                        keep = length
        self.pending = text[-keep:] if keep else ""
        emitted = text[:-keep] if keep else text
        return self.state.restore(emitted, json_fragment=self.json_fragment,
                                  fallback_person_case=not self.json_fragment)

    def incomplete_marker(self):
        return bool(re.search(r"(?i)(?:" + "|".join(KINDS) + r")\s*[:_\-]", self.pending))


def _get(value, key, default=None):
    return value.get(key, default) if isinstance(value, dict) else getattr(value, key, default)


def _json_schema_roles(schema, *, public_data=None):
    """Let JSON Schema own controls; qualify native property references."""
    from jsonschema.validators import validator_for
    from jsonschema_specifications import REGISTRY
    from referencing import Resource
    from referencing.jsonschema import DRAFT202012

    # The signed native diff supplies only positions. A changed subtree/new
    # property cannot establish a public name just by declaring that name.
    dynamic_fields = {(id(parent), key) for parent, key, _, _ in public_data or ()}
    dynamic_nodes, values = set(), [parent[key] for parent, key, _, _ in public_data or ()]
    while values:
        value = values.pop()
        if isinstance(value, (dict, list)) and id(value) not in dynamic_nodes:
            dynamic_nodes.add(id(value))
            values.extend(value.values() if isinstance(value, dict) else value)
    roles, dialects = {}, {}
    pending = [(Resource.from_contents(schema, default_specification=DRAFT202012), validator_for(schema))]
    while pending:
        resource, inherited_validator = pending.pop()
        node = resource.contents
        if not isinstance(node, dict) or id(node) in roles:
            continue
        validator = validator_for(node, default=inherited_validator)
        if validator not in dialects:
            meta = validator.META_SCHEMA
            resolver = REGISTRY.resolver(meta.get("$id", meta.get("id", "")))
            metas = [meta, *(resolver.lookup(part["$ref"]).contents
                            for part in meta.get("allOf", []) if "$ref" in part)]
            keywords = frozenset(key for item in metas for key in item.get("properties", {}))
            parent = next(item for item in metas if "type" in item.get("properties", {}))
            type_validator = validator(parent, registry=REGISTRY).evolve(schema=parent["properties"]["type"])
            parent = next((item for item in metas if "required" in item.get("properties", {})), None)
            required_validator = (validator(parent, registry=REGISTRY).evolve(schema=parent["properties"]["required"])
                                  if parent else None)
            dialects[validator] = keywords, type_validator, required_validator
        keywords, type_validator, required_validator = dialects[validator]
        roles[id(node)] = {"keys": keywords, "values": frozenset(
            {"type"} if "type" in node and type_validator.is_valid(node["type"]) else ()),
            "annotations": frozenset({"description"} & keywords),
            # Literal values/annotations remain data, including lookalike JSON
            # inside defaults. Other scalar schema controls cannot be rewritten.
            "machine_values": frozenset(key for key in node.keys() & keywords
                if key not in {"enum", "const", "default", "examples", "title", "description", "$comment"}
                and (isinstance(node[key], str) or type(node[key]) in (int, float)))}
        required, properties = node.get("required"), node.get("properties")
        if "required" in keywords and isinstance(required, list):
            public_names = (set(properties) - {key for key in properties if (id(properties), key) in dynamic_fields}
                            if public_data is not None and isinstance(properties, dict)
                            and id(properties) not in dynamic_nodes else set())
            trusted = (frozenset(index for index, name in enumerate(required) if name in public_names)
                       if required_validator is not None and required_validator.is_valid(required) else frozenset())
            roles[id(required)] = {"values": trusted, "machine": True}
        # Native subresources exclude defaults/examples/property-name maps.
        pending.extend((child, validator) for child in resource.subresources())
    return roles


def _set(value, key, content):
    if isinstance(value, dict):
        value[key] = content
    else:
        setattr(value, key, content)


def _native_schema_data_fields(function, descriptor):
    """Expand signed source positions only inside the digest-bound schema."""
    try:
        for piece in descriptor.get("schema_data", []):
            parent = function
            for key in piece["path"][:-1]:
                parent = parent[key]
            key = piece["path"][-1]
            value = parent[key]
            if "static_keys" in piece:
                for field in value.keys() - set(piece["static_keys"]):
                    yield value, field, 0, True
            else:
                prefix = piece.get("prefix_length", 0)
                if prefix and (not isinstance(value, str) or prefix > len(value)):
                    raise ValueError("native schema prefix")
                yield parent, key, prefix, False
    except (KeyError, TypeError, AttributeError, ValueError) as error:
        raise ContextUnavailable("Динамические поля штатной схемы изменились; отправка остановлена.") from error


def _json_text_parts(text):
    """Decode JSON containers embedded in native text with the stdlib decoder.

    System prompts can contain serialized history/evidence; assistant content
    can itself be JSON (also inside a Markdown fence). Keep surrounding text
    literal and let json own escaping of the decoded value slots.
    """
    def unique_object(pairs):
        value = {}
        for key, item in pairs:
            if key in value:
                raise ContextUnavailable("Повторяющийся ключ JSON; исходные данные не отправлены.")
            value[key] = item
        return value
    decoder = json.JSONDecoder(object_pairs_hook=unique_object)
    parts, encoded, start = [], {}, 0
    for match in re.finditer(r"[\[{]", text):
        if match.start() < start:
            continue
        try:
            value, end = decoder.raw_decode(text, match.start())
        except ContextUnavailable:
            raise
        except ValueError:
            continue
        parts.append(text[start:match.start()])
        encoded[len(parts)] = text[match.start():end]
        parts.append(value)
        start = end
    parts.append(text[start:])
    return parts, encoded


def _state(request_data, logging_obj=None, *, create=False, secret=None):
    owner = logging_obj or request_data.get("litellm_logging_obj")
    if owner is None:
        raise RuntimeError("Anonymizer needs the native request Logging owner")
    state = getattr(owner, "_corp_anonymizer_request", None)
    if not isinstance(state, _RequestState):
        raise RuntimeError("Anonymizer request state unavailable")
    if state.owner_id != id(owner):
        raise RuntimeError("Native anonymizer Logging owner changed within the request")
    return state


def _release(request_data):
    owner = request_data.get("litellm_logging_obj")
    state = getattr(owner, "_corp_anonymizer_request", None)
    if isinstance(state, _RequestState):
        state.cache.release(state.scope["actor_id"], state.scope["context_id"], state.session)
        delattr(owner, "_corp_anonymizer_request")


async def _release_after_response(request_data):
    owner = request_data.get("litellm_logging_obj")
    state = getattr(owner, "_corp_anonymizer_request", None)
    _release(request_data)
    if isinstance(state, _RequestState) and state.raw_http is not None:
        await state.raw_http.aclose()


class CorporateAnonymizer(CustomGuardrail):
    use_native_lifecycle_hooks = True

    def __init__(self, detector_url=None, server_secret=None, detector_token=None, detector_ca_file=None,
                 allow_http_loopback=False, context_ttl=1800, context_max_bytes=33554432,
                 context_max_items=128, **kwargs):
        detector_url = detector_url or os.environ.get("ANONYMIZER_API_URL")
        server_secret = server_secret or os.environ.get("ANONYMIZER_MAPPING_SECRET")
        detector_token = detector_token or os.environ.get("ANONYMIZER_API_TOKEN")
        detector_ca_file = detector_ca_file or os.environ.get("ANONYMIZER_CA_FILE")
        if not isinstance(server_secret, str) or len(server_secret.encode("utf-8")) < 32:
            raise ValueError("Anonymizer requires a server secret of at least 32 bytes")
        self.server_secret = server_secret.encode("utf-8")
        if not isinstance(detector_token, str) or len(detector_token) < 32:
            raise ValueError("Anonymizer requires the detector transport bearer")
        self.detector_token = detector_token
        self.detector = DetectorClient(detector_url, detector_token, detector_ca_file,
                                       allow_http_loopback=allow_http_loopback)
        self.contexts = ContextCache(self.server_secret, ttl=context_ttl,
                                     max_contexts=context_max_items, max_bytes=context_max_bytes)
        kwargs.update(default_on=True, mask_request_content=True, mask_response_content=True)
        kwargs.setdefault("event_hook", ["pre_call", "post_call"])
        super().__init__(**kwargs)
        self.detector_url = detector_url.rstrip("/")

    async def async_pre_call_hook(self, user_api_key_dict, cache, data, call_type):
        from litellm.proxy.utils import unified_guardrail

        owner = data.get("litellm_logging_obj")
        from litellm.proxy import proxy_server
        configured_auth = getattr(proxy_server, "user_custom_auth", None)
        accessor = getattr(configured_auth, "anonymizer_context", None)
        scope = accessor(user_api_key_dict) if callable(accessor) else None
        if (owner is None or not getattr(user_api_key_dict, "authenticated_by_custom_auth", False)
                or not isinstance(scope, dict) or scope.get("schema") != 1
                or not isinstance(scope.get("actor_id"), str) or not scope["actor_id"]
                or not isinstance(scope.get("context_id"), str) or not scope["context_id"]):
            raise ContextUnavailable("Нет проверенной личности и контекста чата для обезличивания.")
        scope = copy.deepcopy(scope)
        if data.get("previous_response_id"):
            raise ContextUnavailable("Для текущего stateless-профиля передайте полную историю; непроверенное состояние previous_response_id не используется.")
        schemas = {}
        for tool in data.get("tools") or []:
            if isinstance(tool, dict) and tool.get("type") == "function":
                spec = tool.get("function", tool)
                schemas[spec.get("name")] = tool
        digest = getattr(configured_auth, "anonymizer_tool_digest", None)
        for name, operation in [*scope.get("operations", {}).items(),
                                *scope.get("schema_roles", {}).items()]:
            if (name not in schemas or not callable(digest)
                    or digest(schemas[name]) != operation.get("schema_digest")):
                raise ContextUnavailable("Схема проверенного инструмента изменилась; раскрытие запрещено.")
        session, _ = self.contexts.acquire(scope["actor_id"], scope["context_id"])
        owner._corp_anonymizer_request = _RequestState(
            session, scope, self.contexts, owner, auth_owner=configured_auth, auth=user_api_key_dict)
        owner._corp_anonymizer_request.api = "responses" if call_type in ("responses", "aresponses") else "chat"
        state = owner._corp_anonymizer_request
        # Native CC replays the supplied messages; store controls retention,
        # not an implicit history chain or the bytes of visible arguments.
        state.allow_raw_projection = (
            call_type in ("completion", "acompletion") and isinstance(data.get("messages"), list)
            or state.api == "responses" and data.get("store") is False)
        # Keep the already owner/digest-verified native public contract in this
        # request only. Caller schemas and header-only roles grant no key origin.
        state.tool_schemas = {name: copy.deepcopy(schemas[name])
            for name, role in scope.get("schema_roles", {}).items() if role.get("name") is True}
        try:
            restored_inventory = set()
            for item in (scope.get("checkpoints") or []) if scope.get("saved_checkpoint") is True else []:
                state.replay_sources.update(session.import_checkpoint(item["checkpoint"], item["receipt"]["producer"],
                    inventory=restored_inventory, url_keys=state.saved_url_keys))
            if scope.get("saved_checkpoint") is True and set(scope.get("inventory") or []) - restored_inventory:
                raise ContextUnavailable("Нет сохранённого checkpoint для прежних меток; исходные данные не отправлены.")
            if scope.get("saved_checkpoint") is True:
                opaque = self._opaque_bindings(data, state)
                session.admit_opaque(opaque, scope["model"], state.api, state.replay_sources)
                state.allow_raw_projection &= not opaque
        except BaseException:
            _release(data)
            raise
        if scope.get("service_operation") == "document_ocr":
            return data
        allowed_images = set(scope.get("images", {}).get("user_original_sha256", [])) | set(scope.get("images", {}).get("masked_office_sha256", []))
        try:
            for url in self._images(data):
                if hashlib.sha256(url.encode("utf-8")).hexdigest() not in allowed_images:
                    raise ContextUnavailable("Изображение не привязано к разрешённой передаче; исходные данные не отправлены.")
        except BaseException:
            _release(data)
            raise
        try:
            replay = self._saved_call_slots(data, state)
            destination = scope.get("raw_destination")
            if (destination and data.get("model") == scope.get("model") and not replay
                    and self._original_text_input(data, state, call_type)):
                self._require_original_logging()
                checker = getattr(configured_auth, "anonymizer_raw_destination", None)
                if not callable(checker) or checker(scope["model"]) != destination:
                    raise ContextUnavailable("Original text destination changed before routing")
                if state.api == "responses":
                    data["store"] = False
                state.raw_destination = destination
                return data
        except BaseException:
            _release(data)
            raise
        if call_type in ("responses", "aresponses"):
            try:
                result = await ResponsesInputHandler().process_input_messages(
                    data=data, guardrail_to_apply=self, litellm_logging_obj=owner
                )
                self._finish_input(result, state, replay)
                return result
            except BaseException:
                _release(data)
                raise
        data["guardrail_to_apply"] = self
        try:
            metadata = data.get("metadata")
            temporary_cc_alias = (call_type in ("completion", "acompletion")
                and isinstance(metadata, dict) and "litellm_metadata" not in data)
            if temporary_cc_alias:
                # The native unified hook otherwise creates a second, identity-only
                # bucket that takes precedence over CC's existing spend metadata.
                from litellm.llms.base_llm.guardrail_translation.base_translation import BaseTranslation
                BaseTranslation.merge_user_api_key_metadata_into_request(data, user_api_key_dict)
                data["litellm_metadata"] = metadata
            try:
                result = await unified_guardrail.async_pre_call_hook(
                    user_api_key_dict=user_api_key_dict, cache=cache, data=data, call_type=call_type
                )
            finally:
                if temporary_cc_alias and data.get("litellm_metadata") is metadata:
                    data.pop("litellm_metadata")
            self._finish_input(result, state, replay)
            return result
        except BaseException:
            _release(data)
            raise

    @staticmethod
    def _original_text_input(data, state, call_type):
        if call_type not in ("acompletion", "aresponses"):
            return False
        if any(state.scope.get(key) for key in ("protected_content", "operations", "trusted_inputs",
                                                "public_skill", "native_preloads", "office_instruction")):
            return False
        if any(data.get(key) for key in ("tools", "functions", "function_call", "extra_body", "include",
                                         "file_ids", "files", "attachments", "audio", "modalities",
                                         "extra_headers", "extra_query", "additional_headers")):
            return False
        if call_type == "aresponses":
            if (data.get("store") not in (None, False) or data.get("prompt") is not None
                    or data.get("background") not in (None, False)
                    or not isinstance(data.get("instructions"), (str, type(None)))):
                return False
            messages = data.get("input")
            if isinstance(messages, str):
                return True
        else:
            messages = data.get("messages")
        if not isinstance(messages, list) or not messages or CorporateAnonymizer._opaque_bindings(data, state):
            return False
        for message in messages:
            if (not isinstance(message, dict) or message.get("role") not in {"system", "developer", "user", "assistant"}
                    or message.get("type", "message") != "message"
                    or any(message.get(key) for key in ("tool_calls", "function_call", "tool_call_id"))):
                return False
            content = message.get("content")
            if isinstance(content, str):
                continue
            if not isinstance(content, list) or not all(
                isinstance(part, dict) and part.get("type") in {"text", "input_text", "output_text"}
                and isinstance(part.get("text"), str) for part in content
            ):
                return False
        return True

    @staticmethod
    def _require_original_logging():
        import litellm

        if (litellm.turn_off_message_logging is not True or litellm.set_verbose
                or any(logger.isEnabledFor(logging.DEBUG)
                       for logger in (verbose_logger, verbose_proxy_logger, verbose_router_logger))):
            raise ContextUnavailable("Original text requires native message log redaction")

    @staticmethod
    def _log_dispatch(state, mode, deployment_id):
        if isinstance(deployment_id, str) and state.scope.get("call_id"):
            verbose_proxy_logger.info("anonymizer_dispatch call_id=%r text_mode=%s deployment_id=%r",
                                      state.scope["call_id"], mode, deployment_id)

    async def async_pre_call_deployment_hook(self, kwargs, call_type):
        from litellm.router_utils.fallback_event_handlers import fallbacks_disabled_for_request

        owner = kwargs.get("litellm_logging_obj")
        state = getattr(owner, "_corp_anonymizer_request", None)
        model_info = kwargs.get("model_info")
        deployment_id = model_info.get("id") if isinstance(model_info, dict) else None
        if not isinstance(state, _RequestState) or state.raw_destination is None:
            if isinstance(state, _RequestState) and state.scope.get("service_operation") != "document_ocr":
                self._log_dispatch(state, "protected", deployment_id)
            return await super().async_pre_call_deployment_hook(kwargs, call_type)

        destination = state.raw_destination
        checker = state.auth_owner.anonymizer_raw_destination
        if (checker(state.scope["model"]) != destination
                or deployment_id != destination["model_id"] or kwargs.get("api_base") != destination["api_base"]
                or kwargs.get("model") != destination["provider_model"]
                or kwargs.get("custom_llm_provider") not in (None, "openai")
                or kwargs.get("litellm_credential_name")
                or state.api == "responses" and kwargs.get("store") is not False
                or not fallbacks_disabled_for_request(kwargs)
                or not self._original_text_input(kwargs, state, call_type)):
            raise ContextUnavailable("Original text destination or native request changed before dispatch")
        self._require_original_logging()
        if state.raw_http is None:
            self._bind_original_transport(kwargs, state)
        kwargs["client"] = state.raw_client
        kwargs["max_retries"] = 0
        kwargs["caching"] = False
        return kwargs

    def _bind_original_transport(self, kwargs, state):
        from litellm.llms.custom_httpx.http_handler import AsyncHTTPHandler, get_ssl_configuration

        destination = state.raw_destination
        base = destination["api_base"]
        path = "/responses" if state.api == "responses" else "/chat/completions"
        expected = httpx.URL(base.rstrip("/") + path)

        async def verify_request(request):
            if request.method != "POST" or request.url != expected or request.headers.get("host") != expected.netloc.decode():
                raise ContextUnavailable("Original text request is outside its approved HTTPS destination")
            if not state.raw_sent:
                state.raw_sent = True
                self._log_dispatch(state, "original", destination["model_id"])

        transport = httpx.AsyncHTTPTransport(verify=get_ssl_configuration(True), trust_env=False)
        event_hooks = {"request": [verify_request]}
        if state.api == "responses":
            state.raw_client = AsyncHTTPHandler(transport=transport, event_hooks=event_hooks, follow_redirects=False)
            state.raw_http = state.raw_client.client
        else:
            from litellm.llms.openai.common_utils import get_openai_credentials
            from openai import AsyncOpenAI

            credentials = get_openai_credentials(api_base=base, api_key=kwargs.get("api_key"),
                                                 organization=kwargs.get("organization"))
            state.raw_http = httpx.AsyncClient(transport=transport, trust_env=False,
                                              event_hooks=event_hooks, follow_redirects=False)
            state.raw_client = AsyncOpenAI(api_key=credentials.api_key, organization=credentials.organization,
                                           base_url=base, http_client=state.raw_http, max_retries=0)

    @staticmethod
    def _native_input_pairs(data, state):
        expected = state.scope.get("native_preloads") or []
        historical = {key: value for key, value in state.scope.get("protocol_calls", {}).items()
                      if value.get("origin") in {"native_preload", "office_history", "off_history"}}
        if not expected and not historical:
            return {}
        digest = getattr(state.auth_owner, "anonymizer_arguments_digest", None)
        if not callable(digest):
            raise ContextUnavailable("Нет проверенного источника штатного вызова.")
        calls, results = {}, {}
        for field in ("input", "messages"):
            for item in data.get(field, []):
                if not isinstance(item, dict):
                    continue
                kind, identifier = item.get("type"), item.get("call_id")
                if kind == "function_call":
                    calls.setdefault(identifier, []).append(item)
                elif kind == "function_call_output":
                    results.setdefault(identifier, []).append(item)
                elif item.get("role") == "assistant":
                    for call in item.get("tool_calls") or []:
                        calls.setdefault(call.get("id"), []).append(call.get("function") or {})
                elif item.get("role") == "tool":
                    results.setdefault(item.get("tool_call_id"), []).append({"output": item.get("content")})
        qualified, used = {}, set()
        for identifier, entries in calls.items():
            if len(entries) != 1 or len(results.get(identifier, [])) != 1:
                if identifier in historical:
                    raise ContextUnavailable("Штатный вызов потерял точную пару.")
                continue
            call, result = entries[0], results[identifier][0]
            try:
                arguments = json.loads(call["arguments"])
                content = result["output"]
                arguments_sha = digest(arguments)
                result_sha = hashlib.sha256(content.encode("utf-8")).hexdigest()
            except (KeyError, TypeError, ValueError, AttributeError):
                continue
            # A current native read must never rename/replace any older call.
            # Saved native reads require their own exact signed descriptor.
            if identifier not in historical and (identifier in state.scope.get("protocol_calls", {})
                    or any(item.get("call_id") == identifier for item in state.session.raw_calls.values())):
                continue
            candidates = [historical[identifier]] if identifier in historical else expected
            matches = [piece for piece in candidates if piece.get("origin") in {"native_preload", "office_history", "off_history"}
                       and piece.get("name") == call.get("name")
                       and piece.get("arguments_sha256") == arguments_sha
                       and piece.get("result_sha256") == result_sha]
            if len(matches) != 1:
                if identifier in historical:
                    raise ContextUnavailable("Сохранённая пара вызова и результата изменилась.")
                continue
            piece = matches[0]
            key = (piece["name"], arguments_sha, result_sha)
            if identifier not in historical and key in used:
                raise ContextUnavailable("Неоднозначная штатная загрузка Skill.")
            used.add(key)
            qualified[identifier] = dict(piece)
        if set(historical) - set(qualified):
            raise ContextUnavailable("Не найдена сохранённая пара вызова и результата.")
        return qualified

    @staticmethod
    def _saved_call_slots(data, state):
        slots = []
        verified = CorporateAnonymizer._native_input_pairs(data, state)
        state.native_preloads = {key: value for key, value in verified.items() if value["origin"] == "native_preload"}
        for field in ("messages", "input"):
            messages = data.get(field)
            for index, message in enumerate(messages if isinstance(messages, list) else []):
                if not isinstance(message, dict):
                    continue
                if message.get("type") == "function_call" and message.get("role") in (None, "assistant"):
                    calls = [(None, message, message.get("call_id"))]
                elif message.get("role") == "assistant":
                    calls = [(offset, call.get("function") or {}, call.get("id"))
                        for offset, call in enumerate(message.get("tool_calls") or []) if isinstance(call, dict)]
                else:
                    calls = []
                for offset, function, call_id in calls:
                    raw = state.session.replay_arguments(call_id, function.get("name"), function.get("arguments"),
                                                         sources=state.replay_sources, projected_ids=state.api == "responses")
                    if verified.get(call_id, {}).get("origin") in {"office_history", "off_history"}:
                        if raw is not None:
                            raise ContextUnavailable("Источники сохранённого вызова не совпадают.")
                        _json_text_parts(function["arguments"])
                        continue  # Scan as data. Never restore original OFF arguments as raw model output.
                    native = state.native_preloads.get(call_id)
                    if native is not None:
                        # This source was read by the authenticated native owner,
                        # not generated by a model. Preserve that origin in the
                        # existing receipt and existing Session raw lineage.
                        raw = function["arguments"] if raw is None else raw
                        if state.checkpoint_producer is not None:
                            state.session.record_call(state.checkpoint_producer, call_id,
                                function["name"], raw, raw, allow_projection=False, inventory=state.masking_inventory)
                        state.protocol_calls[call_id] = dict(native)
                    if raw is not None:
                        # Legacy source proofs do not establish unique keys.
                        _json_text_parts(raw)
                        slots.append((field, index, offset, call_id, function.get("name"), raw))
                    elif state.scope.get("saved_checkpoint") is True:
                        raise ContextUnavailable("Нет проверенного raw источника прежнего вызова; история сохранена, запрос модели не отправлен.")
        # Scan the authenticated model intent in the existing native batch,
        # rather than scanning executor-expanded arguments and replacing them
        # with an unscanned older source after protection has finished.
        for field, index, offset, call_id, name, raw in slots:
            message = data[field][index]
            function = message if offset is None else message["tool_calls"][offset]["function"]
            function["arguments"] = raw
        return slots

    @staticmethod
    def _opaque_bindings(value, state):
        accessor = getattr(state.auth_owner, "anonymizer_opaque_bindings", None)
        if not callable(accessor):
            raise ContextUnavailable("Проверка источника скрытого состояния недоступна.")
        return accessor(value.model_dump() if hasattr(value, "model_dump") else value)

    def _finish_input(self, data, state, replay):
        if replay:
            self._apply_saved_calls(data, replay, state)
        if state.api == "responses" and not data.get("instructions"):
            data["instructions"] = MODEL_HINT
        elif not self.inject_advisory_message(data, MODEL_HINT):
            _release(data)
            raise ContextUnavailable("Невозможно передать модели правила сохранения служебных меток.")
        if state.checkpoint_producer is not None:
            prepared = {key: data[key] for key in ("model", "messages", "input", "instructions", "tools",
                        "response_format", "text", "extra_body", "metadata") if key in data}
            # Native proxy metadata can contain datetimes. Use FastAPI's JSON
            # projection only for non-JSON values; do not rewrite the input or
            # relax canonical ordering/strict finite-number checks.
            serialized = json.dumps(prepared, ensure_ascii=False, sort_keys=True,
                separators=(",", ":"), allow_nan=False, default=jsonable_encoder)
            state.remember_markers(serialized)
            state.input_sha256 = hashlib.sha256(serialized.encode()).hexdigest()

    def _record_opaque(self, response, state):
        if state.raw_destination is not None:
            envelope = _get(response, "response") or response
            items = list(_get(envelope, "output") or [])
            items.append(_get(response, "item"))
            choices = _get(response, "choices") or []
            kind = str(_get(response, "type", ""))
            if (self._opaque_bindings(response, state) or kind.startswith("response.function_call")
                    or any(item is not None and _get(item, "type") not in {"message", "reasoning"} for item in items)
                    or any(_get(choice, "finish_reason") == "tool_calls"
                           or any(_get(part, key) for part in (_get(choice, "message"), _get(choice, "delta"))
                                  for key in ("tool_calls", "function_call")) for choice in choices)):
                raise ContextUnavailable("Original text response contains unadmitted provider state or tool calls")
        if state.checkpoint_producer is not None:
            bindings = self._opaque_bindings(response, state)
            if bindings:
                if getattr(state, "projected_protocol", False):
                    raise ContextUnavailable("Скрытое состояние требует точных аргументов; изменённый повтор остановлен.")
                state.allow_raw_projection = False
            state.session.record_opaque(bindings, state.checkpoint_producer,
                                        state.scope["model"], state.api, state.input_sha256)

    @staticmethod
    def _apply_saved_calls(data, slots, state):
        urls = state.session.urls
        if state.saved_url_keys is not None:
            urls = {key: urls[key] for key in state.saved_url_keys}
        protected_uris = set(urls.values())
        for field, index, offset, call_id, name, raw in slots:
            raw_strings = []
            try:
                message = data[field][index]
                if offset is None:
                    valid = message.get("type") == "function_call" and message.get("role") in (None, "assistant") and message.get("call_id") == call_id
                    function = message
                else:
                    call = message["tool_calls"][offset]
                    valid = message.get("role") == "assistant" and call.get("id") == call_id
                    function = call["function"]
                if not valid or function.get("name") != name:
                    raise ValueError()
                changed = json.loads(function["arguments"]) != json.loads(raw)
                if protected_uris:
                    saved = json.loads(raw)
                    CorporateAnonymizer._strings([saved], 0, raw_strings)
                    # A later fetch can make a previously public URL sensitive.
                    # Keep the current reversible projection, never change the signed source.
                    if (state.api == "responses" and state.allow_raw_projection and name == "fetch_url" and set(saved) == {"url"}
                            and isinstance(saved["url"], str) and saved["url"] in protected_uris
                            and state.scope.get("protocol_calls", {}).get(call_id) == {
                                "name": name, "arguments_sha256": state.auth_owner.anonymizer_arguments_digest(saved)}
                            and CorporateAnonymizer._native_url_allowed(saved["url"], state)):
                        current = json.loads(function["arguments"])
                        if (set(current) == {"url"} and isinstance(current["url"], str)
                                and MARKER.search(current["url"])
                                and urls.get(current["url"]) == saved["url"]):
                            state.projected_protocol = True
                            continue
            except (KeyError, TypeError, IndexError, AttributeError, ValueError):
                raise ContextUnavailable("Штатное поле прежнего вызова изменилось; raw повтор остановлен.") from None
            # Only the native signed-source URI binding grants this decision;
            # generic DAT tokens and morphological protocol forms do not.
            if any(text in protected_uris for _, _, text, *_ in raw_strings):
                raise ContextUnavailable("В истории инструмента есть ссылка с защищёнными данными. Повторите поиск с сообщения до этой ссылки.")
            if changed:
                if not state.allow_raw_projection:
                    raise ContextUnavailable("Прежние аргументы содержат исходное значение; точный повтор запрещён, запрос модели не отправлен.")
                state.projected_protocol = True
                continue
            function["arguments"] = raw

    @staticmethod
    def _images(data):
        """Read only the two native API image shapes at their owning slots.

        Inspect originals before translator normalization: Responses uses
        input_image.image_url (string), CC image_url.url. No binary traversal.
        """
        messages = [message for field in ("messages", "input")
                    for message in (data[field] if isinstance(data.get(field), list) else [])]
        for message in messages if isinstance(messages, list) else []:
            content = _get(message, "output") if _get(message, "type") == "function_call_output" else _get(message, "content")
            parts = list(content) if isinstance(content, list) else []
            images = _get(message, "images")
            if isinstance(images, list):
                parts.extend(images)
            for part in parts:
                kind = _get(part, "type")
                if kind not in ("image_url", "input_image"):
                    continue
                image = _get(part, "image_url")
                url = image if isinstance(image, str) else _get(image, "url") if kind == "image_url" else None
                if not isinstance(url, str) or not url:
                    raise ContextUnavailable("Неизвестная форма изображения; передача не разрешена.")
                yield url

    async def async_post_call_success_hook(self, data, user_api_key_dict, response):
        from litellm.proxy.utils import unified_guardrail

        # Preserve the raw masked provider object for native accounting/logging.
        # Only the served native copy receives employee-facing originals.
        data.setdefault("response", response)
        if _state(data).scope.get("service_operation") == "document_ocr":
            _release(data)
            return response
        native_response = response
        response = copy.deepcopy(response)
        data["guardrail_to_apply"] = self
        try:
            # Nonstream Responses terminals arrive here as native typed fields.
            # Stop before restoration/signing: the downstream CC converter loses
            # status/error/refusal and cannot own this admission decision.
            if _state(data).api == "responses":
                from fastapi import HTTPException

                if _get(response, "status") != "completed":
                    raise HTTPException(status_code=503, detail={"error": {
                        "code": "provider_responses_not_completed",
                        "message": "Модель не завершила ответ; частичный текст и вызовы инструментов не приняты."}})
                if _get(response, "error") is not None:
                    raise HTTPException(status_code=503, detail={"error": {
                        "code": "provider_responses_error",
                        "message": "Модель вернула ошибку; текст и вызовы инструментов не приняты."}})
                if any(_get(part, "type") == "refusal" for item in _get(response, "output", []) or []
                       for part in _get(item, "content", []) or []):
                    raise HTTPException(status_code=503, detail={"error": {
                        "code": "provider_responses_refusal",
                        "message": "Модель отказалась отвечать; текст и вызовы инструментов не приняты."}})
            self._record_opaque(response, _state(data))
            result = await unified_guardrail.async_post_call_success_hook(
                data=data, user_api_key_dict=user_api_key_dict, response=response
            )
            state = _state(data)
            self._visible_response(result, state)
            return self._attach_receipt(result, state, response_terminal=self._response_terminal(result, state),
                                        final_owner=data["litellm_logging_obj"] if state.api == "responses" else None)
        except ContextUnavailable:
            self._record_rejected_response_usage(data, _get(native_response, "usage"), native_response=native_response)
            raise
        finally:
            await _release_after_response(data)

    async def async_post_call_response_headers_hook(self, data, user_api_key_dict, response, **kwargs):
        # LiteLLM rewrites Responses IDs after guardrails. This final native
        # hook sees the ID WebUI will receive. Never sign a replacement object.
        owner = data.get("litellm_logging_obj")
        pending = getattr(owner, "_corp_response_receipt", None)
        if pending is not None:
            del owner._corp_response_receipt
            served, attach = pending
            if served is response:
                attach()
        return {}

    async def async_post_call_failure_hook(self, request_data, original_exception, user_api_key_dict, traceback_str=None):
        await _release_after_response(request_data)

    @staticmethod
    def _record_rejected_response_usage(data, usage, *, native_response=None):
        from litellm.litellm_core_utils.litellm_logging import Logging
        from litellm.responses.utils import ResponseAPILoggingUtils
        from litellm.types.llms.openai import ResponseAPIUsage, ResponsesAPIResponse
        from litellm.types.utils import ModelResponse, Usage

        owner = data.get("litellm_logging_obj")
        if not isinstance(owner, Logging) or owner.litellm_call_id != data.get("litellm_call_id"):
            return
        cost = _get(usage, "cost")
        fields = ("input_tokens", "output_tokens", "total_tokens")
        usage_type, call_type = ResponseAPIUsage, "aresponses"
        if native_response is not None:
            # The SDK attaches its already calculated cost and native call ID
            # before returning this raw typed response to proxy guardrails.
            metadata = _get(native_response, "_hidden_params")
            if (data.get("stream", False) is not False
                    or _get(metadata, "litellm_call_id") != owner.litellm_call_id):
                return
            cost = _get(metadata, "response_cost")
            if isinstance(native_response, ModelResponse):
                fields = ("prompt_tokens", "completion_tokens", "total_tokens")
                usage_type, call_type = Usage, "acompletion"
            elif not isinstance(native_response, ResponsesAPIResponse):
                return
        counts = tuple(_get(usage, key) for key in fields)
        if (owner.call_type != call_type or not isinstance(usage, usage_type)
                or type(cost) not in (int, float) or not math.isfinite(cost) or cost < 0
                or any(type(value) is not int or value < 0 for value in counts)
                or counts[2] != counts[0] + counts[1]):
            return
        try:
            if isinstance(native_response, ModelResponse):
                owner.record_assembled_response_for_failure(native_response)
            else:
                owner.record_partial_usage_for_failure(
                    ResponseAPILoggingUtils._transform_response_api_usage_to_chat_usage(usage), cost)
        except (TypeError, ValueError):
            # Accounting cannot replace the original fail-closed denial.
            return

    def _visible_response(self, response, state):
        for choice in _get(response, "choices", []) or []:
            message = _get(choice, "message")
            for field in ("reasoning_content", "refusal"):
                value = _get(message, field)
                if isinstance(value, str):
                    _set(message, field, state.restore(value, fallback_person_case=True))
        for item in _get(response, "output", []) or []:
            for part in _get(item, "summary", []) or []:
                if _get(part, "type") == "summary_text":
                    _set(part, "text", state.restore(_get(part, "text", ""), fallback_person_case=True))
            for part in _get(item, "content", []) or []:
                if _get(part, "type") == "refusal":
                    _set(part, "refusal", state.restore(_get(part, "refusal", ""), fallback_person_case=True))

    def _record_protocol(self, state, call_id, name, raw_arguments):
        """Bind the finalized raw masked call at its existing transform owner."""
        if not state.saved_receipt:
            return
        digest = getattr(state.auth_owner, "anonymizer_arguments_digest", None)
        if not callable(digest) or not isinstance(call_id, str) or not call_id or not isinstance(name, str) or not name:
            raise ContextUnavailable("Нет проверенной привязки завершённого вызова инструмента.")
        try:
            raw = json.loads(raw_arguments)
        except (TypeError, ValueError):
            raise ContextUnavailable("Невозможно подтвердить завершённые аргументы инструмента.") from None
        if call_id not in state.protocol_calls and len(state.protocol_calls) >= 64:
            raise ContextUnavailable("Превышен лимит привязок инструментов.")
        if state.checkpoint_producer is not None:
            keys = frozenset()
            literals = self._public_command_values(raw, state, name)
            schema = state.tool_schemas.get(name)
            role = state.scope.get("schema_roles", {}).get(name, {})
            if schema is not None and role.get("name") is True:
                schema_digest = getattr(state.auth_owner, "anonymizer_tool_digest", None)
                if not callable(schema_digest) or schema_digest(schema) != role.get("schema_digest"):
                    raise ContextUnavailable("Схема проверенного инструмента изменилась; раскрытие запрещено.")
                parameters = _get(_get(schema, "function", schema), "parameters")
                # Only declared root parameters are this public dispatch's
                # machine keys. Nested/additional maps retain their old checks.
                properties = parameters.get("properties") if isinstance(parameters, dict) else None
                if isinstance(raw, dict) and isinstance(properties, dict):
                    keys = frozenset((key,) for key in raw if key in properties)
            served = self._arguments(raw_arguments, state, name=name)
            chosen = state.session.record_call(state.checkpoint_producer, call_id, name, raw_arguments, served,
                key_positions=keys | frozenset(literals), literal_values=literals,
                allow_projection=getattr(state, "allow_raw_projection", False),
                inventory=getattr(state, "masking_inventory", None))
            if chosen != raw_arguments:
                state.remember_markers(chosen)
                state.projected_protocol = True
                raw = json.loads(chosen)
        descriptor = {"name": name, "arguments_sha256": digest(raw)}
        previous = state.protocol_calls.get(call_id)
        if previous is not None and previous != descriptor:
            raise ContextUnavailable("Завершённый вызов инструмента изменён; ответ остановлен.")
        # A rejected raw source must never acquire a published protocol binding.
        state.protocol_calls[call_id] = descriptor

    @staticmethod
    def _attach_receipt(event, state, *, response_terminal=None, final_owner=None):
        if not state.saved_receipt or event is None:
            return event
        fields = _get(event, "provider_specific_fields")
        if (fields is not None and not isinstance(fields, dict)) or (
                isinstance(fields, dict) and {"corporate_anonymizer_receipt", "corporate_anonymizer_checkpoint"}.intersection(fields)):
            raise ContextUnavailable("Недоверенный источник квитанции обезличивания.")
        if state.raw_destination is not None:
            if not state.raw_sent:
                raise ContextUnavailable("Original text dispatch did not pass the approved HTTPS transport")
            inventory = []
        else:
            inventory = sorted(state.active_inventory) if state.checkpoint_producer is not None else state.session.inventory()
        snapshot = (tuple(inventory), tuple(sorted((key, json.dumps(item, sort_keys=True))
                    for key, item in state.protocol_calls.items())), state.session.revision)
        if snapshot == state.receipt_snapshot and response_terminal is None:
            return event
        signer = getattr(state.auth_owner, "anonymizer_receipt_signer", None)
        if not callable(signer):
            raise ContextUnavailable("Подпись квитанции обезличивания недоступна.")
        checkpoint = state.session.checkpoint(state.checkpoint_producer, inventory=inventory,
            sources=state.replay_sources, url_keys=state.saved_url_keys) if state.checkpoint_producer is not None else None
        options = {"checkpoint_sha256": hashlib.sha256(checkpoint.encode("ascii")).hexdigest()} if checkpoint is not None else {}
        if state.raw_destination is not None:
            options["text_mode"] = "original"
        if response_terminal is not None:
            options["response_terminal"] = response_terminal
        if checkpoint is not None:
            if state.input_sha256 is None:
                raise ContextUnavailable("Нет подтверждения обезличенного входа для checkpoint.")
            options.update(request_sha256=state.input_sha256, native_api="aresponses" if state.api == "responses" else "acompletion",
                opaque_protocol=sorted({proof["binding"] for proof in state.session.opaque_protocol.values()
                    if proof["producer"] == state.checkpoint_producer
                    and (proof["model"], proof["api"]) == (state.scope["model"], state.api)}))
        served = copy.deepcopy(event)
        auth, calls = state.auth, dict(state.protocol_calls)

        def attach():
            if final_owner is not None and response_terminal is not None:
                options["response_terminal"] = {**response_terminal, "id": _get(served, "id")}
            receipt = signer(auth, inventory=inventory, protocol_calls=calls, **options)
            if not isinstance(receipt, dict):
                raise ContextUnavailable("Квитанция сохранённого чата не подтверждена.")
            _set(served, "provider_specific_fields", {**(fields or {}), "corporate_anonymizer_receipt": receipt,
                **({"corporate_anonymizer_checkpoint": checkpoint} if checkpoint is not None else {})})

        if final_owner is None:
            attach()
        else:
            final_owner._corp_response_receipt = (served, attach)
        state.receipt_snapshot = snapshot
        return served

    @staticmethod
    def _usage_only_tail(event):
        """Qualify the native SDK footer before its normal SSE serialization.

        Keep None fields so unknown annotations/keys cannot disappear in a dump.
        Cost validates the same finite contract on the served JSON representation.
        """
        if not isinstance(event, dict):
            dump = getattr(event, "model_dump", None)
            if not callable(dump):
                return False
            try:
                event = dump(mode="json", exclude_none=False)
            except (TypeError, ValueError):
                return False
        if not isinstance(event, dict):
            return False
        usage = event.get("usage")
        if (set(event) - {"id", "object", "created", "model", "system_fingerprint", "service_tier",
                          "choices", "usage", "provider_specific_fields"}
                or event.get("object") != "chat.completion.chunk"
                or event.get("provider_specific_fields") not in (None, {}) or not isinstance(usage, dict)
                or set(usage) - {"prompt_tokens", "completion_tokens", "total_tokens", "prompt_tokens_details", "completion_tokens_details", "server_tool_use", "cost"}
                or not any(key in usage for key in ("prompt_tokens", "completion_tokens", "total_tokens"))
                or any(type(usage[key]) is not int or usage[key] < 0
                       for key in ("prompt_tokens", "completion_tokens", "total_tokens") if key in usage)):
            return False
        choices = event.get("choices")
        if choices != []:
            if not isinstance(choices, list) or len(choices) != 1 or not isinstance(choices[0], dict):
                return False
            choice = choices[0]
            delta = choice.get("delta")
            if (set(choice) - {"index", "delta", "finish_reason", "logprobs"}
                    or type(choice.get("index")) is not int or choice["index"] != 0
                    or choice.get("finish_reason") is not None or choice.get("logprobs") is not None
                    or not isinstance(delta, dict)
                    or set(delta) - {"provider_specific_fields", "content", "role", "function_call", "tool_calls", "audio"}
                    or any(value is not None for value in delta.values())):
                return False
        if usage.get("cost") is not None:
            cost = usage["cost"]
            if type(cost) not in (int, float) or cost < 0 or (type(cost) is float and not math.isfinite(cost)):
                return False
        # Pinned LiteLLM1.105.1 Usage fields, not arbitrary SDK **params.
        # Unknown fields remain visible and denied even when their value is None.
        prompt = usage.get("prompt_tokens_details")
        prompt_ints = {"cached_tokens", "audio_tokens", "text_tokens", "image_tokens", "video_tokens",
                       "web_search_requests", "google_maps_grounding_requests", "tool_use_tokens",
                       "character_count", "image_count", "query_count", "cache_write_tokens", "cache_creation_tokens"}
        prompt_seconds = {"video_length_seconds", "audio_length_seconds"}
        if prompt is not None:
            if (not isinstance(prompt, dict)
                    or set(prompt) - (prompt_ints | prompt_seconds | {"cache_creation_token_details", "cached_tokens_details"})
                    or any(value is not None and (type(value) is not int or value < 0)
                           for key, value in prompt.items() if key in prompt_ints)):
                return False
            for key in prompt_seconds:
                value = prompt.get(key)
                if value is not None and (type(value) not in (int, float) or value < 0
                                          or (type(value) is float and not math.isfinite(value))):
                    return False
        for details, allowed in (
            (usage.get("completion_tokens_details"), {"reasoning_tokens", "audio_tokens", "accepted_prediction_tokens",
                 "rejected_prediction_tokens", "text_tokens", "image_tokens", "video_tokens"}),
            (usage.get("server_tool_use"), {"web_search_requests", "tool_search_requests", "browser_open_requests"}),
            ((prompt or {}).get("cache_creation_token_details"), {"ephemeral_5m_input_tokens", "ephemeral_1h_input_tokens"}),
            ((prompt or {}).get("cached_tokens_details"), {"text_tokens", "audio_tokens", "image_tokens"}),
        ):
            if details is not None and (not isinstance(details, dict) or set(details) - allowed
                                        or any(value is not None and (type(value) is not int or value < 0)
                                               for value in details.values())):
                return False
        return (all(event.get(key) is None or isinstance(event[key], str)
                    for key in ("id", "model", "system_fingerprint", "service_tier"))
                and (event.get("created") is None or type(event["created"]) is int))

    @staticmethod
    def _response_terminal(event, state):
        """Project only successful native terminals after the existing admission."""
        if state.refusal_seen or state.round_rejected:
            return None
        if state.api == "responses":
            kind = _get(event, "type")
            if kind not in (None, "response.completed"):
                return None
            response = _get(event, "response") if kind is not None else event
            if (_get(response, "status") != "completed" or _get(response, "error") is not None
                    or any(_get(part, "type") == "refusal"
                           for item in _get(response, "output", []) or []
                           for part in _get(item, "content", []) or [])):
                return None
            return {"native_api": "aresponses", "id": _get(response, "id"), "status": "completed"}
        if state.api == "chat":
            choices = _get(event, "choices", []) or []
            state.refusal_seen |= any(bool(_get(_get(row, "message"), "refusal")) for row in choices)
            if state.refusal_seen or len(choices) != 1 or _get(choices[0], "index") != 0:
                return None
            reason = _get(choices[0], "finish_reason")
            if ((reason == "stop" and not state.protocol_calls)
                    or (reason == "tool_calls" and state.protocol_calls)):
                return {"native_api": "acompletion", "id": _get(event, "id"),
                        "index": 0, "finish_reason": reason}
        return None

    async def detect_many(self, texts, *, ad_hoc_recognizers=(), context=(), source_kind="text"):
        return await self.detector.analyze(texts, ad_hoc_recognizers=ad_hoc_recognizers, context=context,
                                           source_kind=source_kind, public_occurrences=source_kind == "text")

    def _mask_spans(self, text, spans, state, *, json_type=None, public_occurrences=None):
        if not isinstance(spans, list):
            raise ValueError("Invalid detector response")
        accepted, declared_public = [], []
        for span in spans:
            start, end = span.get("start"), span.get("end")
            if type(start) is not int or type(end) is not int or not 0 <= start < end <= len(text):
                raise ValueError("Invalid detector span")
            entity = span.get("entity_type")
            if not isinstance(entity, str):
                raise ValueError("Invalid detector entity")
            score = span.get("score")
            if type(score) not in (int, float) or not math.isfinite(score) or not 0 <= score <= 1:
                raise ValueError("Invalid detector score")
            if entity in _PUBLIC_OCCURRENCES:
                if public_occurrences is not None:
                    declared_public.append((start, end, _PUBLIC_OCCURRENCES[entity]))
                continue
            accepted.append((start, end, entity, score))
        if json_type is not None and accepted:
            # A JSON number is one typed scalar. Any actual sensitive interval
            # protects its whole canonical value, without issuing orphaned
            # partial markers or leaving source digits around the carrier.
            owner = min(accepted, key=lambda span: (-(span[1] - span[0]), -span[3], span[0], span[2]))
            return state.token(text, owner[2], json_type=json_type)
        # A crossing overlap is split at observed boundaries, never fused into
        # one participant. Detected name data stays covered; isolated separators stay visible.
        # Longest span
        # owns a nested region; exact original fragments remain reversible.
        boundaries = sorted({offset for start, end, _, _ in accepted for offset in (start, end)})
        selected = []
        for start, end in zip(boundaries, boundaries[1:]):
            owners = [span for span in accepted if span[0] <= start and span[1] >= end]
            if not owners:
                continue
            owner = min(owners, key=lambda span: (-(span[1] - span[0]), -span[3], span[0], span[2]))
            if selected and selected[-1][1] == start and selected[-1][3] == owner:
                selected[-1] = (selected[-1][0], end, owner[2], owner)
            else:
                selected.append((start, end, owner[2], owner))
        edits = []
        for start, end, entity_type, _ in reversed(selected):
            value = text[start:end]
            # Overlap boundaries can isolate punctuation or spacing from a
            # PERSON span. Only a meaningful fragment may become a known name.
            if entity_type in {"PERSON", "PER"} and not any(c.isalnum() for c in value):
                continue
            marker = state.token(value, entity_type)
            text = text[:start] + marker + text[end:]
            if declared_public:
                edits.append((start, end, len(marker) - (end - start)))
        if declared_public:
            # Project exact source occurrences into the resulting text. A
            # private edit always wins any overlap with a public occurrence.
            # Neither span identity nor ownership is stored in Session.
            remaining = iter(reversed(edits))
            current = next(remaining, None)
            shift = 0
            for start, end, kind in sorted(declared_public):
                while current is not None and current[1] <= start:
                    shift += current[2]
                    current = next(remaining, None)
                if current is None or current[0] >= end:
                    public_occurrences.setdefault((start + shift, end + shift), set()).add(kind)
        return text

    async def _mask_many(self, texts, state, *, protocol=(), contexts=None, source_kinds=None,
                         numeric_types=None, public_occurrences=None):
        protocol = set(protocol)
        contexts = list(contexts) if contexts is not None else [None] * len(texts)
        if len(contexts) != len(texts):
            raise ValueError("Invalid native field context count")
        source_kinds = list(source_kinds) if source_kinds is not None else ["text"] * len(texts)
        if len(source_kinds) != len(texts) or any(kind not in ("text", "json_key") for kind in source_kinds):
            raise ValueError("Invalid native source origin")
        numeric_types = list(numeric_types) if numeric_types is not None else [None] * len(texts)
        if len(numeric_types) != len(texts) or any(kind not in (None, "jint", "jfloat") for kind in numeric_types):
            raise ValueError("Invalid native JSON number type")
        prepared = []
        for index, text in enumerate(texts):
            if index in protocol:
                state.session.validate_markers(text)
                prepared.append(text)
            else:
                prepared.append(state.session.prepare(text))
        unique = list(dict.fromkeys(zip(prepared, contexts, source_kinds)))
        # Existing markers are concealed from NER while keeping offsets exact.
        # This exact module-owned constant has no user/source data. Concealing
        # it from NER changes no offsets and grants no trust to mutable schemas.
        scan = [MARKER.sub(lambda match: " " * len(match.group()), text.replace(MODEL_HINT, " " * len(MODEL_HINT))) for text, context, kind in unique]
        actionable = [index for index, text in enumerate(scan) if text.strip()]
        encoded_urls = {}
        url_occurrences = []
        for index, (text, context, kind) in enumerate(unique):
            for found in _URL.finditer(text):
                url = found.group().rstrip(".,;)")
                try:
                    decoded = unquote(url, errors="strict")
                except UnicodeDecodeError:
                    raise ContextUnavailable("URL содержит неподдерживаемую кодировку; исходный адрес не отправлен.") from None
                if decoded != url or "_" in url:
                    key = (url, context, kind)
                    if decoded != url:
                        encoded_urls[key] = decoded
                    url_occurrences.append((index, found.start(), found.start() + len(url), key))
        decoded_urls = list(encoded_urls)
        decoded_scan = {url: MARKER.sub(lambda match: " " * len(match.group()), encoded_urls[url]) for url in decoded_urls}
        batches = {}
        for index in actionable:
            batches.setdefault(unique[index][1:], []).append((("text", index), scan[index]))
        for url in decoded_urls:
            batches.setdefault(url[1:], []).append((("url", url), decoded_scan[url]))
        results = {}
        try:
            for (context, kind), tasks in batches.items():
                batch = [text for key, text in tasks]
                # PatternRecognizer deny lists guarantee exact known matches;
                # the detector's existing field owner decides which are private.
                known = state.session.known_recognizers(batch, inventory=state.masking_inventory)
                detected = await self.detect_many(batch, ad_hoc_recognizers=known,
                                                  context=[context] if context is not None else [], source_kind=kind)
                if not isinstance(detected, list) or len(detected) != len(tasks):
                    raise ValueError("Detector returned an incomplete batch")
                results.update((key, spans) for (key, text), spans in zip(tasks, detected))
        except DetectorInputLimitError:
            raise ContextUnavailable(
                "Один фрагмент слишком велик для защищённой обработки. "
                "Уменьшите объём документа или результата инструмента и повторите запрос; "
                "исходные значения внешней модели не отправлены."
            ) from None
        except Exception as error:
            status = getattr(error.response, "status_code", None) if isinstance(error, httpx.HTTPStatusError) else None
            if type(status) is int:
                verbose_proxy_logger.error("Anonymizer detection failed (%s, HTTP %d)", type(error).__name__, status)
            else:
                verbose_proxy_logger.error("Anonymizer detection failed (%s)", type(error).__name__)
            raise ContextUnavailable("Сервис защиты данных недоступен; исходные значения внешней модели не отправлены.") from None
        result = [[] for _ in unique]
        for index in actionable:
            result[index] = results[("text", index)]
        protected_urls = set()
        for url in decoded_urls:
            spans = results[("url", url)]
            # Validate the actual detector contract even though replacement owns
            # the entire original URI, rather than a decoded substring/offset.
            self._mask_spans(decoded_scan[url], spans, state)
            if any(span["entity_type"] not in _PUBLIC_OCCURRENCES for span in spans):
                protected_urls.add(url)
        for index, start, end, url in url_occurrences:
            # Filename delimiters apply to both raw and percent-encoded URLs.
            decoded = decoded_scan.get(url, scan[index][start:end])
            if url in protected_urls or ("_" in decoded and state.session.known_recognizers(
                    decoded.split("_"), inventory=state.masking_inventory)):
                result[index] = [*result[index], {"start": start, "end": end, "entity_type": "URL", "score": 1.0}]
        spans_by_input = dict(zip(unique, result))
        mask_keys = list(zip(zip(prepared, contexts, source_kinds), numeric_types))
        masked, preserved = {}, {}
        for item, number in dict.fromkeys(mask_keys):
            occurrences = {} if public_occurrences is not None and item[2] == "text" else None
            masked[item, number] = self._mask_spans(
                item[0], spans_by_input[item], state, json_type=number, public_occurrences=occurrences)
            if occurrences:
                preserved[item, number] = occurrences
        # Reuse the decoded-URI owner after every batch has issued its tokens.
        # Dynamic string closure below then masks the complete original URI.
        for url in decoded_urls:
            decoded = encoded_urls[url]
            if state.session.mask_known(decoded, inventory=state.masking_inventory) != decoded:
                state.token(url[0], "URL")
        if public_occurrences is not None:
            public_occurrences.extend(preserved.get(key) for key in mask_keys)
        return [masked[key] for key in mask_keys]

    @staticmethod
    def _strings(container, key, slots, *, schema=False, trusted=False, protocol=False, json_context=False, context=None, schema_roles=None, machine_value=False, text_fields=None, content_json=None, annotation_objects=None, data_keys=False):
        value = _get(container, key) if not isinstance(container, list) else container[key]
        annotation = annotation_objects is not None and key in (schema_roles or {}).get(id(container), {}).get("annotations", ())
        if isinstance(value, str) and (annotation or key in (text_fields or {}).get(id(container), ())):
            # Annotation strings contain data, including decoded JSON keys.
            # Other text carriers retain their existing strict key semantics.
            parts, encoded = _json_text_parts(value)
            if encoded:
                content_json.append((container, key, parts, encoded))
                for index in range(len(parts)):
                    CorporateAnonymizer._strings(parts, index, slots, trusted=trusted,
                                                 json_context=index in encoded, annotation_objects=annotation_objects,
                                                 data_keys=data_keys or annotation)
                return
        if isinstance(value, str) or type(value) in (int, float):
            machine = (machine_value or key in (schema_roles or {}).get(id(container), {}).get("machine_values", ())
                       or schema and key in ("name", "type", "$ref", "format", "model", "role", "id", "call_id", "tool_call_id", "item_id", "previous_response_id"))
            slots.append((container, key, str(value), True if machine else "protocol" if protocol else "replay" if trusted == "replay" else "trusted" if trusted else False, context, "text"))
        elif isinstance(value, list):
            role = (schema_roles or {}).get(id(value), {})
            for index in range(len(value)):
                if index in role.get("values", ()):
                    continue
                CorporateAnonymizer._strings(value, index, slots, schema=schema, trusted=trusted, protocol=protocol,
                                             json_context=json_context, context=context, schema_roles=schema_roles,
                                             machine_value=machine_value or role.get("machine", False) or schema and key == "type",
                                             text_fields=text_fields, content_json=content_json,
                                             annotation_objects=annotation_objects, data_keys=data_keys)
        elif isinstance(value, dict):
            role = (schema_roles or {}).get(id(value), {})
            keys = []
            for field in value:
                # Origin comes only from this structural owner, never a user
                # field named source_kind. Actual machine keys stay immutable.
                if data_keys:
                    holder = [field]
                    keys.append((field, holder))
                    if field not in role.get("keys", ()):
                        slots.append((holder, 0, field, False, None, "json_key"))
                elif field not in role.get("keys", ()):
                    slots.append(([field], 0, field, True, None, "json_key"))
                if field in role.get("values", ()):
                    continue
                # A schema/extra object spelling a provider protocol type is
                # still data. Native opaque items have their own exact owner
                # surfaces/bindings outside this generic schema traversal.
                # Numeric object indices, like array positions, do not name
                # fields. Keep the nearest actual field context for their values.
                field_context = context if isinstance(field, str) and field.isdecimal() else field
                CorporateAnonymizer._strings(value, field, slots, schema=schema, trusted=trusted, protocol=protocol,
                                             json_context=json_context, context=field_context if json_context and field else None,
                                             schema_roles=schema_roles, text_fields=text_fields, content_json=content_json,
                                             annotation_objects=annotation_objects, data_keys=data_keys)
            if data_keys:
                annotation_objects.append((value, keys))

    @staticmethod
    def _native_text_mapping(inputs, data, state):
        """Representation-only reuse of the native input extractor."""
        raw = data.get("input")
        if state.api == "responses":
            extracted = ResponsesInputHandler()._extract_guardrail_inputs(data, raw, ())
            texts = extracted.inputs.get("texts", [])
            mappings = extracted.task_mappings
            offset = 1 if extracted.instructions is not None else 0
            messages = raw if isinstance(raw, list) else []
        else:
            messages = data.get("messages") or []
            texts, mappings = [], []
            handler = OpenAIChatCompletionsHandler()
            for index, message in enumerate(messages):
                handler._extract_inputs(message, index, texts, [], [], mappings, [])
            offset = 0
        if texts != inputs.get("texts", []):
            raise ContextUnavailable("Штатное соответствие входных полей изменилось; доверенные результаты не отправлены.")
        return messages, mappings, offset

    @staticmethod
    def _native_result_text_permissions(inputs, data, state):
        """Bind arguments and results to native slots, never a global text hash."""
        state.native_results = ()
        permissions = state.scope.get("trusted_inputs") or {}
        calls = state.scope.get("protocol_calls") or {}
        preloads = getattr(state, "native_preloads", {})
        if not permissions and not calls and not preloads and state.api is None:
            return {}, set()
        messages, mappings, offset = CorporateAnonymizer._native_text_mapping(inputs, data, state)
        trusted, used, result_texts = {}, set(), set()
        native_results = []
        for index, (message_index, content_index) in enumerate(mappings, offset):
            message = messages[message_index]
            # The native carrier owns DATA semantics independently of any receipt.
            if (state.api == "responses" and _get(message, "type") == "function_call_output"
                    or state.api == "chat" and _get(message, "role") == "tool"):
                result_texts.add(index)
            if (state.api == "responses" and _get(message, "type") == "function_call"
                    and _get(message, "role") in (None, "assistant") and content_index is None):
                identifier, name = _get(message, "call_id"), _get(message, "name")
                if name and (calls.get(identifier, {}).get("name") == name
                             or preloads.get(identifier, {}).get("name") == name
                             or state.scope.get("saved_checkpoint") is True):
                    # _saved_call_slots admitted every saved native call before
                    # extraction, even when its old tool is no longer advertised.
                    trusted[index] = {"kind": "arguments", "name": name, "call_id": identifier}
                continue
            identifier = _get(message, "call_id") if _get(message, "type") == "function_call_output" else _get(message, "tool_call_id")
            preload = preloads.get(identifier)
            if preload is not None:
                trusted[index] = {"kind": "native_preload", "name": preload["name"],
                                  **({"public_skill": preload["public_skill"]} if "public_skill" in preload else {})}
                continue
            permission = permissions.get(identifier)
            if permission is None:
                name = calls.get(identifier, {}).get("name")
                if (name and calls[identifier].get("origin") != "off_history"
                        and content_index is None and (_get(message, "role") == "tool"
                        or _get(message, "type") == "function_call_output")
                        and state.scope.get("schema_roles", {}).get(name, {}).get("public_schema")):
                    trusted[index] = {"kind": "public_command", "name": name}
                continue
            field = "output" if _get(message, "type") == "function_call_output" else "content"
            content = _get(message, field)
            if ((_get(message, "role") != "tool" and _get(message, "type") != "function_call_output")
                    or content_index is not None or not isinstance(content, str)
                    or permission.get("kind") not in {"masked_office", "office_response", "research_search", "research_fetch"}
                    or hashlib.sha256(content.encode("utf-8")).hexdigest() != permission.get("text_sha256")):
                raise ContextUnavailable("Проверенный результат чтения файла изменён; передача остановлена.")
            if permission["kind"] == "masked_office":
                state.session.validate_markers(content)
            elif permission["kind"] in {"research_search", "research_fetch"}:
                try:
                    native_results.append((permission["kind"], json.loads(content)))
                except ValueError as error:
                    raise ContextUnavailable("Подтверждённый результат Research изменил формат; передача остановлена.") from error
            trusted[index] = permission
            used.add(identifier)
        if used != set(permissions):
            raise ContextUnavailable("Не найдено точное поле проверенного результата файла.")
        # Request-local parsed native results, never another URL receipt/list.
        # Keep their source values separate from the ordinary masking writeback.
        state.native_results = tuple(native_results)
        return trusted, result_texts

    @staticmethod
    def _native_url_allowed(url, state):
        """Qualify one URL from the exact native result's structured positions."""
        try:
            parsed = urlsplit(url)
        except (ValueError, TypeError):
            return False
        if (parsed.scheme not in {"http", "https"} or not parsed.netloc
                or parsed.username or parsed.password or len(url) > 8192):
            return False
        if hashlib.sha256(url.encode("utf-8")).hexdigest() in state.scope.get("url_hashes", []):
            return True  # Existing receipts remain readable, without migration.
        for kind, result in getattr(state, "native_results", ()):
            if kind == "research_fetch" and isinstance(result, dict):
                if url == result.get("final_source") or isinstance(result.get("links"), list) and url in result["links"]:
                    return True
            elif kind == "research_search" and isinstance(result, list):
                if any(isinstance(row, dict) and url == row.get("link") for row in result):
                    return True
        return False

    def _instruction_parts(self, inputs, data, state, texts, slots):
        """Split qualified native instruction spans for NER; preserve input.

        The issuer binds the existing administrative Skill/Filter values.
        No user/tool/history copy, JSON decoy or duplicate can inherit them.
        """
        skill = state.scope.get("public_skill")
        pieces = [skill] if isinstance(skill, dict) else []
        office = state.scope.get("office_instruction")
        if isinstance(office, list):
            pieces.extend(piece for piece in office if isinstance(piece, dict))
        if not pieces:
            return []
        try:
            messages, mappings, offset = self._native_text_mapping(inputs, data, state)
        except ContextUnavailable:
            return []
        eligible = ([0] if offset else [])
        eligible.extend(index for index, (message_index, _) in enumerate(mappings, offset)
            if _get(messages[message_index], "role") in {"system", "developer"})
        qualified = {}
        for piece in pieces:
            offset, length = piece.get("offset"), piece.get("length")
            if type(offset) is not int or type(length) is not int or offset < 0 or length <= 0:
                continue
            matches = []
            for index in eligible:
                candidate = texts[index][offset:offset + length]
                if len(candidate) == length and hashlib.sha256(candidate.encode("utf-8")).hexdigest() == piece.get("content_sha256"):
                    matches.append((index, candidate))
            if len(matches) != 1:
                continue
            index, body = matches[0]
            if sum(text.count(body) for text in texts) != 1:
                continue
            # Count the existing JSON extractor's decoded copies too. Split
            # only an intact native instruction, never an extracted data slot.
            matching = [n for n, slot in enumerate(slots)
                        if slot[0] is texts and slot[1] == index and slot[2] == texts[index]]
            if len(matching) != 1 or sum(slot[2].count(body) for slot in slots) != 1:
                continue
            qualified.setdefault(matching[0], []).append((offset, offset + length, body))
        result = []
        for position, spans in sorted(qualified.items(), reverse=True):
            spans.sort()
            if any(left[1] > right[0] for left, right in zip(spans, spans[1:])):
                continue
            original = slots[position]
            parts, cursor = [], 0
            for start, end, body in spans:
                parts.extend((original[2][cursor:start], body))
                cursor = end
            parts.append(original[2][cursor:])
            slots[position:position + 1] = [(parts, n, parts[n], *original[3:])
                                            for n in range(0, len(parts), 2)]
            result.append((original[1], parts))
        return result

    @staticmethod
    def _response_key_roles(value, descriptor):
        """Expand a signed schema projection only after exact result-byte proof."""
        def merge(target, source):
            for identifier, keys in source.items():
                target[identifier] = target.get(identifier, frozenset()) | keys
        def visit(schema, node):
            roles = {}
            if isinstance(node, dict) and "properties" in schema:
                properties = schema["properties"]
                roles[id(node)] = frozenset(key for key in node if key in properties)
                for key in node.keys() & properties.keys():
                    merge(roles, visit(properties[key], node[key]))
            if isinstance(node, list) and "items" in schema:
                for child in node:
                    merge(roles, visit(schema["items"], child))
            for branch in schema.get("allOf", []):
                merge(roles, visit(branch, node))
            for keyword in ("anyOf", "oneOf"):
                branches = [visit(branch, node) for branch in schema.get(keyword, [])]
                if branches:
                    common = set.intersection(*(set(branch) for branch in branches))
                    # No type/discriminator guesses: differing object branches
                    # can grant only the positions common to every branch.
                    merge(roles, {identifier: frozenset.intersection(*(branch[identifier] for branch in branches))
                                  for identifier in common})
            return roles
        return {identifier: {"keys": keys} for identifier, keys in visit(descriptor["projection"], value).items()}

    def _extra_strings(self, request_data, slots):
        # These are actual outbound provider-data surfaces, not LiteLLM's
        # internal litellm_metadata/proxy snapshots or credential headers.
        if "input" in request_data and isinstance(request_data.get("metadata"), dict):
            self._strings(request_data, "metadata", slots)
        for field in ("response_format", "text", "extra_body"):
            if isinstance(request_data.get(field), dict):
                self._strings(request_data, field, slots, schema=True)
        for message in request_data.get("messages") or []:
            for field in ("reasoning_content", "refusal"):
                if isinstance(_get(message, field), str):
                    self._strings(message, field, slots)
            for item in _get(message, "reasoning_items", []) or []:
                for part in _get(item, "summary", []) or []:
                    if _get(part, "type") == "summary_text":
                        self._strings(part, "text", slots)
            for block in _get(message, "thinking_blocks", []) or []:
                if _get(block, "type") != "thinking" or not isinstance(_get(block, "thinking"), str):
                    continue
                if _get(block, "signature"):
                    # Signed provider protocol must replay byte-for-byte. Scan
                    # it, but reject rather than rewrite if protection changes
                    # its content. Its signature and redacted data stay opaque.
                    slots.append((block, "thinking", _get(block, "thinking"), "protocol", None, "text"))
                else:
                    self._strings(block, "thinking", slots)
            provider = _get(message, "provider_specific_fields")
            invocations = _get(provider, "server_side_tool_invocations", [])
            for invocation in invocations if isinstance(invocations, list) else []:
                # Exact pinned Gemini reinjection fields. IDs, tool_type and
                # signatures remain opaque; signed args/results are immutable.
                for field, signature in (("args", "thought_signature"), ("response", "response_thought_signature")):
                    if isinstance(invocation, dict) and field in invocation:
                        self._strings(invocation, field, slots, protocol=bool(invocation.get(signature)), json_context=True)
        for item in request_data.get("input") or [] if isinstance(request_data.get("input"), list) else []:
            for part in _get(item, "summary", []) or []:
                if _get(part, "type") == "summary_text":
                    self._strings(part, "text", slots)
            for part in _get(item, "content", []) or []:
                if _get(part, "type") == "refusal":
                    self._strings(part, "refusal", slots)

    @staticmethod
    def _restore_text(text, state, *, fallback_person_case=False):
        if getattr(state, "raw_destination", None) is not None:
            return text
        parts, encoded = _json_text_parts(text)
        def restored(value):
            if isinstance(value, str):
                return state.restore(value, json_value=True, fallback_person_case=fallback_person_case)
            if isinstance(value, list):
                return [restored(item) for item in value]
            if isinstance(value, dict):
                pairs = [(state.restore(key), restored(item)) for key, item in value.items()]
                if len({key for key, _ in pairs}) != len(pairs):
                    raise ContextUnavailable("Восстановленные ключи JSON совпали; ответ не возвращён.")
                return dict(pairs)
            return value
        output = []
        for index, part in enumerate(parts):
            if index not in encoded:
                output.append(state.restore(part, fallback_person_case=fallback_person_case))
                continue
            changed = restored(part)
            output.append(encoded[index] if changed == part else
                          json.dumps(changed, ensure_ascii=False, separators=(",", ":")))
        return "".join(output)

    @staticmethod
    def _delegate_text_fields(parsed):
        """The existing delegate contract, shared by projection and restore."""
        fields = ("tasks",) if "tasks" in parsed else ("prompt",) if "prompt" in parsed else ("task", "context")
        carriers, encoded_tasks = [], []
        if fields == ("tasks",):
            if not isinstance(parsed["tasks"], list):
                raise ContextUnavailable("Проверенным дочерним заданиям нужен список tasks.")
            for index, task in enumerate(parsed["tasks"]):
                try:
                    item = json.loads(task) if isinstance(task, str) else task
                except (ValueError, TypeError):
                    raise ContextUnavailable("Неизвестный формат дочернего задания.") from None
                if not isinstance(item, dict) or not isinstance(item.get("prompt"), str):
                    raise ContextUnavailable("Проверенному дочернему заданию нужен prompt.")
                if "description" in item and not isinstance(item["description"], str):
                    raise ContextUnavailable("Неизвестный формат метки дочернего задания.")
                other = {key: value for key, value in item.items() if key not in {"prompt", "description"}}
                if MARKER_LIKE.search(json.dumps(other, ensure_ascii=False)):
                    raise ContextUnavailable("Раскрытие метки вне текста дочернего задания не разрешено.")
                if isinstance(task, str):
                    parsed["tasks"][index] = item
                    encoded_tasks.append((parsed["tasks"], index, [item]))
                carriers.extend((item, key) for key in ("prompt", "description") if key in item)
        else:
            if not any(isinstance(parsed.get(key), str) for key in fields):
                raise ContextUnavailable("Проверенному дочернему заданию нужен task/context или prompt.")
            for key in fields:
                if key in parsed:
                    if not isinstance(parsed[key], str):
                        raise ContextUnavailable("Неизвестный формат контекста дочернего задания.")
                    carriers.append((parsed, key))
        return fields, carriers, encoded_tasks

    @staticmethod
    def _public_command_values(value, state, name):
        """Project public control values from the actual signed native schema."""
        role = state.scope.get("schema_roles", {}).get(name, {})
        if (role.get("public_schema") is not True or role.get("name") is not True
                or getattr(state, "checkpoint_producer", None) is None):
            return {}
        schema = state.tool_schemas.get(name)
        digest = getattr(state.auth_owner, "anonymizer_tool_digest", None)
        if schema is None or not callable(digest) or digest(schema) != role.get("schema_digest"):
            raise ContextUnavailable("Схема проверенного инструмента изменилась; раскрытие запрещено.")
        # Runtime enum/const inserts are data, including a model ID. They must
        # use the same Session marker/argument restoration as any other value.
        function = copy.deepcopy(_get(schema, "function", schema))
        for parent, key, _, _ in _native_schema_data_fields(function, role):
            parent.pop(key)
        literals = {}
        def finite(node):
            if not isinstance(node, dict):
                return set()
            values = {item for item in node.get("enum", []) if isinstance(item, str)}
            if isinstance(node.get("const"), str):
                values.add(node["const"])
            for keyword in ("allOf", "anyOf", "oneOf"):
                for branch in node.get(keyword, []):
                    values.update(finite(branch))
            return values
        def visit(node, current, path):
            if not isinstance(node, dict):
                return
            if isinstance(current, dict):
                properties = node.get("properties", {})
                if (name == "apply_office_batch"
                        and state.scope.get("operations", {}).get(name, {}).get("operation") == "office_finalize_docx"
                        and path[:1] == ("commands",) and len(path) == 2
                        and node.get("title") in {"WordFormFieldTextCommand", "WordFormFieldValueRefCommand"}
                        and properties.get("path", {}).get("pattern")):
                    from jsonschema import Draft202012Validator
                    if Draft202012Validator(node).is_valid(current):
                        for field in ("path", "value_ref"):
                            if field in current and properties.get(field, {}).get("pattern"):
                                literals[path + (field,)] = current[field]
                # enum/const values belong to the trusted native protocol schema.
                # Ordinary strings, additional maps and source text stay dynamic.
                for field in current.keys() & properties.keys():
                    actual = current[field]
                    values = finite(properties[field])
                    if isinstance(actual, str) and actual.lower() in {value.lower() for value in values}:
                        literals[path + (field,)] = actual
                for field in current.keys() & properties.keys():
                    visit(properties[field], current[field], path + (field,))
            elif isinstance(current, list):
                for index, item in enumerate(current):
                    visit(node.get("items"), item, path + (index,))
            for keyword in ("allOf", "anyOf", "oneOf"):
                for branch in node.get(keyword, []):
                    visit(branch, current, path)
        visit(function.get("parameters"), value, ())
        return literals

    def _argument_strings(self, holder, slots, state, name, arguments, content_json, *, call_id=None, trusted=False, result=False, data_keys=False, annotation_objects=None, replay=False):
        text_fields = {}
        roles = {}
        if call_id and state.scope.get("protocol_calls", {}).get(call_id, {}).get("origin") == "off_history":
            call_id, replay = None, False  # Data only; no public schema or prior marker authority.
        if call_id and isinstance(holder[0], dict) and state.scope.get("protocol_calls", {}).get(call_id, {}).get("name") == name:
            schema = state.tool_schemas.get(name)
            if schema and state.scope.get("schema_roles", {}).get(name, {}).get("public_schema"):
                parameters = _get(_get(schema, "function", schema), "parameters")
                if isinstance(parameters, dict) and isinstance(parameters.get("properties"), dict):
                    roles[id(holder[0])] = {"keys": set(parameters["properties"]), "values": set()}
            elif name == "search_web" and state.scope.get("trusted_inputs", {}).get(call_id, {}).get("kind") == "research_search":
                # The exact signed search execution survives a later turn without web tools.
                roles[id(holder[0])] = {"keys": {"query"}, "values": set()}
        literals = self._public_command_values(holder[0], state, name) if result or call_id else {}
        for path in literals:
            container = holder[0]
            for step in path[:-1]:
                container = container[step]
            role = roles.setdefault(id(container), {"keys": set(), "values": set()})
            role["keys"].add(path[-1])
            role["values"].add(path[-1])
        if result and literals and isinstance(holder[0], dict):
            # Native summaries count the same public enum values by name.
            for counts in holder[0].values():
                if isinstance(counts, dict) and all(type(n) is int for n in counts.values()):
                    roles[id(counts)] = {"keys": counts.keys() & set(literals.values())}
        if (not result and state.scope.get("operations", {}).get(name, {}).get("operation") == "delegate"
                and isinstance(holder[0], dict)):
            _, carriers, encoded_tasks = self._delegate_text_fields(holder[0])
            for container, key in carriers:
                text_fields.setdefault(id(container), set()).add(key)
            arguments.extend(encoded_tasks)
        # Authenticated raw intent already contains issued markers. Preserve
        # that origin while its unmarked values receive normal DATA protection.
        self._strings(holder, 0, slots, trusted="replay" if replay else trusted, json_context=True,
                      text_fields=text_fields, content_json=content_json, schema_roles=roles,
                      data_keys=data_keys, annotation_objects=annotation_objects)

    @staticmethod
    def _catalog_arguments(parsed, state, name):
        """Restore only exact choices from this request's signed native catalog."""
        role = state.scope.get("schema_roles", {}).get(name, {})
        if (role.get("public_schema") is not True or role.get("name") is not True
                or not role.get("schema_data")):
            return parsed
        schema = state.tool_schemas.get(name)
        digest = getattr(state.auth_owner, "anonymizer_tool_digest", None)
        if schema is None or not callable(digest) or digest(schema) != role.get("schema_digest"):
            raise ContextUnavailable("Схема проверенного инструмента изменилась; раскрытие запрещено.")
        function = _get(schema, "function", schema)
        parameters = _get(function, "parameters")
        dynamic, pending = set(), [parent[key] for parent, key, _, _ in _native_schema_data_fields(function, role)]
        while pending:
            value = pending.pop()
            if isinstance(value, dict):
                pending.extend(value.values())
            elif isinstance(value, list):
                dynamic.add(id(value))
                pending.extend(value)
        changed = False
        def select(node, value):
            nonlocal changed
            if not isinstance(node, dict) or "$ref" in node or "$dynamicRef" in node:
                return value
            choices = node.get("enum")
            if (isinstance(value, str) and isinstance(choices, list)
                    and id(choices) in dynamic and MARKER_LIKE.search(value)):
                selected = state.restore(value, json_value=True)
                if (not isinstance(selected, str) or not all(isinstance(item, str) for item in choices)
                        or selected not in choices or MARKER_LIKE.search(selected)):
                    raise ContextUnavailable("Выбор отсутствует в текущем проверенном native-каталоге.")
                changed = True
                return selected
            if isinstance(value, dict):
                properties = node.get("properties", {})
                if not isinstance(properties, dict):
                    return value
                return {key: select(properties[key], item) if key in properties else item for key, item in value.items()}
            if isinstance(value, list) and isinstance(node.get("items"), dict) and "prefixItems" not in node:
                return [select(node["items"], item) for item in value]
            return value
        candidate = select(parameters, parsed)
        if changed:
            from jsonschema.validators import validator_for
            from jsonschema_specifications import REGISTRY
            try:
                validator = validator_for(parameters)
                validator.check_schema(parameters)
                if not validator(parameters, registry=REGISTRY).is_valid(candidate):
                    raise ValueError("native catalog argument schema")
            except Exception:
                raise ContextUnavailable("Выбор не соответствует полной схеме текущего native-инструмента.") from None
        return candidate

    def _arguments(self, raw, state, *, name):
        inventory = getattr(state, "masking_inventory", None)
        try:
            parsed = json.loads(raw)
        except (TypeError, ValueError):
            if MARKER_LIKE.search(raw) or state.session.mask_known(raw, inventory=inventory) != raw:
                raise ContextUnavailable("Неполные JSON-аргументы содержат защищённые значения; выполнение остановлено.") from None
            return raw
        capability = state.scope.get("operations", {}).get(name, {})
        operation = capability.get("operation")
        docx_finalization = (operation == "office_finalize_docx" and isinstance(parsed, dict)
                             and parsed.get("anonymizer_finalize") is True)
        if docx_finalization and parsed.get("commands") is None:
            identifier = parsed.get("file_id")
            inventories = capability.get("markers")
            file_inventory = inventories.get(identifier) if isinstance(inventories, dict) and isinstance(identifier, str) else None
            if (not isinstance(file_inventory, list) or len(file_inventory) > 64
                    or any(not isinstance(marker, str) or MARKER.fullmatch(marker) is None for marker in file_inventory)
                    or len(set(file_inventory)) != len(file_inventory)):
                raise ContextUnavailable("Финализации нужен проверенный список фактических меток этой копии: до 64.")
            # Pure materialization: protocol recording and dispatch call this
            # function independently. Preserve the model's original intent.
            if file_inventory:
                parsed["commands"] = [{"command": "set", "path": "/body", "props": {"find": marker, "replace": marker}}
                                      for marker in file_inventory]
            else:
                parsed.pop("commands", None)
        # Only the already visible selector can reach this local guide endpoint.
        # record_call still masks the saved replay independently of this dispatch.
        if (operation == "office_skill" and state.api == "responses" and state.checkpoint_producer is not None and state.allow_raw_projection
                and isinstance(parsed, dict) and set(parsed) <= {"skill", "path"} and parsed.get("path") is None
                and isinstance(parsed.get("skill"), str) and parsed["skill"].strip()
                and not MARKER_LIKE.search(parsed["skill"])):
            return json.dumps(parsed, ensure_ascii=False, separators=(",", ":"))
        literals = self._public_command_values(parsed, state, name)
        def known(value, path=()):
            if path in literals and value == literals[path]:
                return value
            if isinstance(value, str):
                return state.session.mask_known(value, inventory=inventory)
            if type(value) in (int, float):
                candidate = str(value)
                masked = state.session.mask_known(candidate, json_type="jint" if type(value) is int else "jfloat",
                                                  inventory=inventory)
                return masked if masked != candidate else value
            if isinstance(value, list):
                return [known(item, path + (index,)) for index, item in enumerate(value)]
            if isinstance(value, dict):
                return {key: known(item, path + (key,)) for key, item in value.items()}
            return value
        parsed = known(parsed)
        encoded = json.dumps(parsed, ensure_ascii=False, separators=(",", ":"))
        if not MARKER_LIKE.search(encoded) and not docx_finalization:
            return raw
        state.session.validate_markers(encoded)
        if not isinstance(parsed, dict):
            raise ContextUnavailable("Неизвестный формат аргументов проверенной операции.")
        native_get = name == "inspect_office_document" and not capability
        native_apply = name == "apply_office_batch" and operation == "office_finalize_docx"
        if native_get or native_apply:
            def public_body(value, prefix):
                if not isinstance(value, str) or not value.startswith(prefix):
                    return value
                marker, slash, suffix = value[len(prefix):].partition("/")
                if (MARKER.fullmatch(marker) is not None and state.session.values.get(marker) == "body"
                        and not MARKER_LIKE.search(suffix)):
                    return prefix + "body" + slash + suffix
                return value
            schema = getattr(state, "tool_schemas", {}).get(name)
            properties = _get(_get(_get(schema, "function", schema), "parameters"), "properties", {})
            if isinstance(properties, dict) and set(parsed) <= properties.keys():
                if native_get:
                    payload = parsed.get("command_payload")
                    fields = _get(properties.get("command_payload"), "properties", {})
                    if (isinstance(payload, dict) and isinstance(fields, dict) and "path" in fields
                            and set(payload) <= fields.keys()
                            and literals.get(("command_payload", "command")) == "get"
                            and isinstance(payload.get("path"), str)):
                        # Word's public root only; native CLI owns child navigation.
                        payload["path"] = public_body(payload["path"], "/")
                        return json.dumps(parsed, ensure_ascii=False, separators=(",", ":"))
                else:
                    commands = parsed.get("commands")
                    if isinstance(commands, list):
                        prefix = _DOCX_FORMTEXT_LOCK_COMMAND["xpath"].split("body", 1)[0]
                        for index, command in enumerate(commands):
                            if (not isinstance(command, dict) or set(command) != set(_DOCX_FORMTEXT_LOCK_COMMAND)
                                    or not all(literals.get(("commands", index, key)) == value
                                               for key, value in (("command", "raw-set"), ("part", "/document")))):
                                continue
                            xpath = command.get("xpath")
                            if (not isinstance(xpath, str) or not xpath.startswith(prefix)
                                    or "/" not in xpath[len(prefix):]):
                                continue
                            candidate = {**command, "xpath": public_body(xpath, prefix)}
                            replacement = (command.get("action") == "replace" and isinstance(command.get("xml"), str)
                                           and literals.get(("commands", index, "action")) == "replace")
                            lock = (parsed.get("anonymizer_finalize") is True and index == len(commands) - 1
                                    and candidate == _DOCX_FORMTEXT_LOCK_COMMAND)
                            if replacement or lock:
                                command["xpath"] = candidate["xpath"]
        if operation == "research_search":
            field = "query"
            if not isinstance(parsed.get(field), str):
                raise ContextUnavailable("Проверенному поиску нужен текст query.")
            parsed[field] = state.restore(parsed[field])
        elif operation == "research_fetch":
            field = "url"
            masked = parsed.get(field)
            original = state.session.urls.get(masked)
            if original is None or not self._native_url_allowed(original, state):
                raise ContextUnavailable("Нельзя раскрыть данные в изменённом или непроверенном URL.")
            parsed[field] = original
        elif operation == "delegate":
            fields, carriers, encoded_tasks = self._delegate_text_fields(parsed)
            for container, key in carriers:
                container[key] = self._restore_text(container[key], state)
            for container, key, holder in encoded_tasks:
                container[key] = json.dumps(holder[0], ensure_ascii=False, separators=(",", ":"))
            parsed = self._catalog_arguments(parsed, state, name)
            field = None
        elif operation == "client_return":
            if state.scope.get("category") != "api" or state.scope.get("root_chat_id") is not None:
                raise ContextUnavailable("Возврат аргументов разрешён только тому же проверенному API-клиенту без серверного исполнителя.")
            def returned(value):
                if isinstance(value, str):
                    return state.restore(value, json_value=True)
                if isinstance(value, list):
                    return [returned(item) for item in value]
                if isinstance(value, dict):
                    if any(MARKER_LIKE.search(key) for key in value):
                        raise ContextUnavailable("Модель изменила машинный ключ JSON; аргументы не возвращены.")
                    return {key: returned(item) for key, item in value.items()}
                return value
            parsed = returned(parsed)
            field = None
        elif operation in ("office_finalize_docx", "office_finalize_xlsx", "office_finalize_pptx"):
            if parsed.get("anonymizer_finalize") is not True:
                return json.dumps(parsed, ensure_ascii=False, separators=(",", ":"))
            self._office_arguments(parsed, capability, operation, state)
            field = None
        else:
            # Other fields retain masked local processing. The signed catalog
            # grants only its exact selected values, never ordinary text.
            return json.dumps(self._catalog_arguments(parsed, state, name), ensure_ascii=False, separators=(",", ":"))
        # A capability covers its actual operation field, not arbitrary extra
        # arguments, commands, metadata or another tool with the same name.
        excluded = set(fields) if operation == "delegate" else {field}
        if operation == "client_return" or (operation and operation.startswith("office_finalize_")):
            # The operation-specific validator consumed only approved value
            # slots; its unconsumed marker check is performed there.
            excluded = set(parsed)
        other = {key: value for key, value in parsed.items() if key not in excluded}
        if MARKER_LIKE.search(json.dumps(other, ensure_ascii=False)):
            raise ContextUnavailable("Раскрытие метки в этом поле операции не разрешено.")
        return json.dumps(parsed, ensure_ascii=False, separators=(",", ":"))

    @staticmethod
    def _office_arguments(parsed, capability, operation, state):
        identifier, digest = parsed.get("file_id"), parsed.get("expected_source_sha256")
        if (parsed.get("anonymizer_finalize") is not True or not isinstance(identifier, str)
                or not isinstance(digest, str) or re.fullmatch(r"[0-9a-f]{64}", digest) is None
                or identifier not in capability.get("files", {})
                or capability["files"][identifier] != digest):
            raise ContextUnavailable("Окончательная подстановка не привязана к проверенному файлу и его SHA.")
        commands = parsed.get("commands")
        inventories = capability.get("markers")
        if (operation == "office_finalize_docx" and "commands" not in parsed
                and isinstance(inventories, dict) and inventories.get(identifier) == []):
            commands = []
        elif not isinstance(commands, list) or not commands:
            raise ContextUnavailable("Нет команд окончательной подстановки.")
        if operation == "office_finalize_docx" and len(commands) > 64:
            raise ContextUnavailable("DOCX финализация превышает существующий лимит 64 команд.")
        for index, command in enumerate(commands):
            if (operation == "office_finalize_docx" and index == len(commands) - 1
                    and command == _DOCX_FORMTEXT_LOCK_COMMAND):
                continue  # Literal metadata only: never restore text inside this operation.
            keys = {"command", "path", "props"}
            if operation != "office_finalize_docx":
                keys.add("expected_masked_value")
            if not isinstance(command, dict) or set(command) != keys or command.get("command") != "set":
                raise ContextUnavailable("Окончательная подстановка допускает только штатные команды set.")
            path, props = command.get("path"), command.get("props")
            if not isinstance(path, str) or not isinstance(props, dict):
                raise ContextUnavailable("Неизвестный формат команды окончательной подстановки.")
            if operation == "office_finalize_docx":
                marker = props.get("find")
                if set(props) != {"find", "replace"} or path != "/body" or not isinstance(marker, str) or not MARKER.fullmatch(marker) or props.get("replace") != marker:
                    raise ContextUnavailable("DOCX подстановка требует точную метку в find/replace на /body.")
                props["replace"] = state.restore(marker)
                checked = {**props, "find": "", "replace": ""}
            elif operation == "office_finalize_xlsx":
                if not set(props) <= {"value", "type"} or not re.fullmatch(r"/[^/]+/[A-Z]{1,3}[1-9][0-9]*", path) or not isinstance(props.get("value"), str):
                    raise ContextUnavailable("XLSX подстановка требует точную текстовую ячейку.")
                if props["value"] != command["expected_masked_value"]:
                    raise ContextUnavailable("Подстановка должна сохранить исходное обезличенное значение ячейки.")
                props["value"] = state.restore(props["value"])
                props["type"] = "string"
                checked = {**props, "value": ""}
            else:
                if set(props) != {"text"} or not re.fullmatch(r"/slide\[[1-9][0-9]*\]/shape\[(?:[1-9][0-9]*|@id=[0-9]+)\](?:/(?:p|paragraph)\[[1-9][0-9]*\]/(?:r|run)\[[1-9][0-9]*\])?", path) or not isinstance(props.get("text"), str):
                    raise ContextUnavailable("PPTX подстановка требует точный shape или текстовый run.")
                if props["text"] != command["expected_masked_value"]:
                    raise ContextUnavailable("Подстановка должна сохранить исходное обезличенное значение target.")
                restored = state.restore(props["text"])
                # OfficeCLI 1.0.152 rebuilds the whole shape for LF/TAB even
                # when a run was selected, dropping its other paragraphs.
                if path.count("/") > 2 and any(char in restored for char in "\r\n\t"):
                    raise ContextUnavailable("Многострочная PPTX подстановка требует полный shape.")
                props["text"] = restored
                checked = {**props, "text": ""}
            checked_command = {**command, "props": checked}
            if "expected_masked_value" in checked_command:
                checked_command["expected_masked_value"] = ""
            if MARKER_LIKE.search(json.dumps(checked_command, ensure_ascii=False)):
                raise ContextUnavailable("Подстановка в другое поле Office-команды не разрешена.")
        if MARKER_LIKE.search(json.dumps({key: value for key, value in parsed.items() if key != "commands"}, ensure_ascii=False)):
            raise ContextUnavailable("Подстановка вне проверенных команд Office не разрешена.")

    async def apply_guardrail(self, inputs, request_data, input_type, logging_obj=None):
        masking = input_type == "request"
        state = _state(request_data, logging_obj, create=masking, secret=self.server_secret)
        # Native translators treat a different structured_messages object as an
        # explicit replacement, which takes precedence over their texts rewrite.
        # Keep every untouched view by identity; copy only the fields we modify.
        result = dict(inputs)
        if state.scope.get("service_operation") == "document_ocr" or state.raw_destination is not None:
            return result
        argument_names = {}
        for message in inputs.get("structured_messages", []):
            for call in _get(message, "tool_calls", []) or []:
                function = _get(call, "function")
                raw = _get(function, "arguments")
                if isinstance(raw, str):
                    argument_names.setdefault(raw, set()).add(_get(function, "name"))
        for item in request_data.get("input", []) if isinstance(request_data.get("input"), list) else []:
            if _get(item, "type") == "function_call" and isinstance(_get(item, "arguments"), str):
                argument_names.setdefault(_get(item, "arguments"), set()).add(_get(item, "name"))
        argument_texts = set(argument_names)
        # Native tool results can be JSON strings. Decode that representation
        # before exact-known matching, so escaped quotes/unicode do not cause
        # a previously detected company to depend on a second NER success.
        for message in inputs.get("structured_messages", []):
            content = _get(message, "content")
            if _get(message, "role") == "tool" and isinstance(content, str):
                try:
                    decoded = json.loads(content)
                except (ValueError, TypeError):
                    continue
                if isinstance(decoded, (dict, list, str)) or type(decoded) in (int, float):
                    argument_texts.add(content)
        result["texts"] = list(inputs.get("texts", []))
        if not masking:
            result["texts"] = [self._restore_text(text, state, fallback_person_case=True) for text in result["texts"]]
        replay_calls = set()
        if masking and state.api == "chat" and state.scope.get("saved_checkpoint") is True:
            # The pinned native extractor appends the original call objects.
            # Its generic tool_calls list also includes calls in user/tool
            # messages; only the admitted assistant positions carry raw origin.
            replay_calls = {id(call) for message in inputs.get("structured_messages", [])
                            if _get(message, "role") == "assistant"
                            for call in _get(message, "tool_calls", []) or []}
        if "tool_calls" in inputs:
            result["tool_calls"] = copy.deepcopy(inputs["tool_calls"])
        slots, arguments, content_json, annotation_objects = [], [], [], []
        if masking:
            result_permissions, result_texts = self._native_result_text_permissions(inputs, request_data, state)
            trusted_texts = {index for index, permission in result_permissions.items() if permission["kind"] == "masked_office"}
            for index, text in enumerate(result["texts"]):
                permission = result_permissions.get(index, {})
                response_roles = permission.get("response_roles")
                if permission.get("kind") == "native_preload" and permission.get("name") == "view_skill":
                    response_roles = {"projection": {"properties": {
                        "id": {}, "name": {}, "content": {}, "next_offset": {},
                        "files": {"items": {"properties": {"path": {}, "size": {},
                            "encoding": {}, "mime_type": {}}}}, "notice": {}}}}
                elif permission.get("kind") == "research_search":
                    # Builtin search_web constructs these row keys. The signed
                    # result binds their position, never the source values.
                    response_roles = {"projection": {"items": {"properties": {
                        "title": {}, "link": {}, "snippet": {}}}}}
                elif permission.get("kind") == "research_fetch":
                    response_roles = {"projection": {"properties": {
                        "content": {}, "links": {"items": {}}, "final_source": {},
                        "sources": {"items": {"properties": {"source": {}, "file_id": {}}}}}}}
                if response_roles:
                    try:
                        holder = [json.loads(text)]
                    except ValueError as error:
                        raise ContextUnavailable("Подтверждённый JSON результата не прочитан; отправка остановлена.") from error
                    arguments.append((result["texts"], index, holder))
                    start = len(slots)
                    self._strings(holder, 0, slots, trusted=index in trusted_texts, json_context=True,
                                  schema_roles=self._response_key_roles(holder[0], response_roles))
                    piece = permission.get("public_skill")
                    if permission.get("kind") == "native_preload" and isinstance(piece, dict):
                        content = holder[0].get("content") if isinstance(holder[0], dict) else None
                        if (not isinstance(content, str) or len(content) != piece["length"]
                                or hashlib.sha256(content.encode("utf-8")).hexdigest() != piece["content_sha256"]):
                            raise ContextUnavailable("Административный источник Skill изменился.")
                        positions = [n for n in range(start, len(slots))
                                     if slots[n][0] is holder[0] and slots[n][1] == "content"
                                     and slots[n][2] == content]
                        if len(positions) != 1:
                            raise ContextUnavailable("Штатное поле административного Skill изменилось.")
                        slots.pop(positions[0])
                elif text in argument_texts and permission.get("kind") != "public_command":
                    parsed = json.loads(text)
                    if index in result_texts and isinstance(parsed, (dict, list)):
                        # Reuse the DATA codec's duplicate-key refusal too.
                        parts, encoded = _json_text_parts(text)
                        parsed = parts[1]
                    holder = [parsed]
                    arguments.append((result["texts"], index, holder))
                    # An equal text may select a codec, never a protocol grant.
                    names = argument_names.get(text, ())
                    name = permission.get("name") or (next(iter(names)) if len(names) == 1 and index not in result_texts else None)
                    self._argument_strings(holder, slots, state, name, arguments,
                                           content_json, call_id=permission.get("call_id"), trusted=index in trusted_texts,
                                           data_keys=index in result_texts, annotation_objects=annotation_objects,
                                           replay=permission.get("kind") == "arguments" and state.scope.get("saved_checkpoint") is True)
                else:
                    parts, encoded = _json_text_parts(text)
                    if encoded:
                        content_json.append((result["texts"], index, parts, encoded))
                        for part in range(len(parts)):
                            command = permission.get("name")
                            if command and part in encoded and len(parts) == 3 and not (parts[0] + parts[2]).strip():
                                self._argument_strings([parts[part]], slots, state, command, arguments, content_json,
                                                       result=True, data_keys=index in result_texts, annotation_objects=annotation_objects)
                                continue
                            self._strings(parts, part, slots, trusted=index in trusted_texts,
                                          json_context=part in encoded, data_keys=index in result_texts,
                                          annotation_objects=annotation_objects)
                    else:
                        self._strings(result["texts"], index, slots, trusted=index in trusted_texts)
            if "tools" in result:
                result["tools"] = copy.deepcopy(result["tools"])
                schema_roles = {}
                for tool in result["tools"]:
                    function = _get(tool, "function", tool)
                    parameters = _get(function, "parameters")
                    if isinstance(function, dict) and _get(tool, "type") == "function":
                        schema_roles[id(function)] = {"annotations": frozenset({"description"})}
                    if isinstance(parameters, (dict, bool)):
                        schema_roles.update(_json_schema_roles(parameters))
                    descriptor = state.scope.get("schema_roles", {}).get(_get(function, "name"))
                    if descriptor:
                        digest = getattr(state.auth_owner, "anonymizer_tool_digest", None)
                        if (descriptor.get("public_schema") is True and isinstance(function, dict)
                                and callable(digest) and digest(tool) == descriptor["schema_digest"]):
                            # The signed digest binds exactly these four fields
                            # in both native API representations. Extra fields
                            # in the wrapper/function remain protected data.
                            covered = frozenset({"name", "description", "parameters", "strict"})
                            schema_roles.setdefault(id(function), {}).update(keys=covered, values=covered)
                            data_fields = list(_native_schema_data_fields(function, descriptor))
                            native_roles = (_json_schema_roles(parameters, public_data=data_fields)
                                            if data_fields and isinstance(parameters, (dict, bool)) else {})
                            schema_roles.update(native_roles)
                            for parent, key, prefix, added in data_fields:
                                if key in native_roles.get(id(parent), {}).get("values", ()):
                                    continue
                                if added and key not in schema_roles.get(id(parent), {}).get("keys", ()):
                                    slots.append(([key], 0, key, True, None, "json_key"))
                                parts = [parent[key][:prefix], parent[key][prefix:]] if prefix else None
                                container, field = (parts, 1) if parts is not None else (parent, key)
                                if parts is not None and key in schema_roles.get(id(parent), {}).get("annotations", ()):
                                    schema_roles[id(parts)] = {"annotations": frozenset({field})}
                                self._strings(container, field, slots, json_context=True,
                                    schema_roles=schema_roles, text_fields={id(container): {field}}, content_json=content_json,
                                    annotation_objects=annotation_objects)
                                if parts is not None:
                                    content_json.append((parent, key, parts, {}))
                        elif descriptor.get("name") is True and isinstance(function, dict):
                            schema_roles.setdefault(id(function), {}).update(values=frozenset({"name"}))
                        if isinstance(parameters, dict) and descriptor.get("properties"):
                            properties = parameters.get("properties")
                            if isinstance(properties, dict):
                                schema_roles[id(properties)] = {"keys": frozenset(descriptor["properties"])}
                self._strings(result, "tools", slots, schema=True, schema_roles=schema_roles,
                              content_json=content_json, annotation_objects=annotation_objects)
        for position, call in enumerate(result.get("tool_calls", [])):
            function = _get(call, "function")
            raw = _get(function, "arguments")
            if not isinstance(raw, str):
                raise ValueError("Unsupported tool arguments")
            if masking:
                holder = [json.loads(raw)]
                arguments.append((function, "arguments", holder))
                self._argument_strings(holder, slots, state, _get(function, "name"), arguments, content_json,
                                       call_id=_get(call, "id"), replay=id(inputs["tool_calls"][position]) in replay_calls)
            else:
                self._record_protocol(state, _get(call, "id"), _get(function, "name"), raw)
                _set(function, "arguments", self._arguments(raw, state, name=_get(function, "name")))
        if masking:
            self._extra_strings(request_data, slots)
            instruction_parts = self._instruction_parts(inputs, request_data, state, result["texts"], slots)
            originals = [slot[2] for slot in slots]
            numeric_types = []
            for container, key, *_ in slots:
                value = container[key] if isinstance(container, list) else _get(container, key)
                numeric_types.append("jint" if type(value) is int else "jfloat" if type(value) is float else None)
            public_occurrences = []
            masked = await self._mask_many(originals, state, protocol=[
                index for index, slot in enumerate(slots) if slot[3] in ("protocol", "trusted", "replay")],
                contexts=[slot[4] for slot in slots], source_kinds=[slot[5] for slot in slots],
                numeric_types=numeric_types, public_occurrences=public_occurrences)
            numeric_repeat_kinds = {"ACC", "TEL"}
            for index, ((container, key, original, protected, context, kind), changed) in enumerate(zip(slots, masked)):
                if protected in (True, "protocol") and original != changed:
                    if protected == "protocol":
                        raise ContextUnavailable("Подписанная история провайдера содержит исходные данные; требуется точное защищённое состояние, отправка остановлена.")
                    raise ContextUnavailable("Чувствительные данные в машинном ключе/идентификаторе схемы; отправка остановлена.")
                current = container[key] if isinstance(container, list) else _get(container, key)
                number_type = numeric_types[index]
                occurrences = public_occurrences[index] if public_occurrences else None
                if protected in (False, "replay") and kind == "text" and number_type is not None and changed == original:
                    # Keep native numeric typing and its detector decision.
                    # Close exact account and phone repeats discovered in
                    # another text slot of this request.
                    changed = state.session.mask_known(
                        changed, json_type=number_type, inventory=state.masking_inventory,
                        public_occurrences=occurrences, kinds=None if occurrences else numeric_repeat_kinds)
                if protected in (False, "replay") and kind in ("text", "json_key") and isinstance(current, str):
                    # All detector batches have now issued their request-local markers.
                    field_number = False
                    if context is not None:
                        for numeric_string_type in ("jint", "jfloat"):
                            try:
                                state.session._json_number(original, numeric_string_type)
                            except ContextUnavailable:
                                continue
                            field_number = True
                            break
                    if field_number and changed == original:
                        changed = state.session.mask_known(
                            changed, inventory=state.masking_inventory,
                            public_occurrences=occurrences, kinds=None if occurrences else numeric_repeat_kinds)
                    if not field_number:
                        # _mask_many prepared source lookalikes before issuing
                        # these local markers; only this fresh text slot opts in.
                        changed = state.session.mask_known(
                            changed, local_markers=True, inventory=state.masking_inventory,
                            public_occurrences=occurrences)
                        # Bind only the emitted URL (or whole-URL token) that
                        # restores to a signed original in this source slot.
                        if (state.scope.get("url_hashes") or getattr(state, "native_results", ())) and "http" in original:
                            urls = {m.group().rstrip(".,;)") for m in _URL.finditer(original)}
                            for found in chain(_URL.finditer(changed), MARKER.finditer(changed)):
                                masked_url = found.group().rstrip(".,;)")
                                if MARKER.search(masked_url):
                                    url = state.session.restore(masked_url)
                                    if url in urls and self._native_url_allowed(url, state):
                                        state.session.bind_url(masked_url, url)
                                        if state.saved_url_keys is not None:
                                            state.saved_url_keys.add(masked_url)
                if type(current) in (int, float) and changed == original:
                    continue
                if isinstance(container, list):
                    container[key] = changed
                else:
                    _set(container, key, changed)
            for index, parts in instruction_parts:
                result["texts"][index] = "".join(parts)
            rebuilt = []
            for container, keys in annotation_objects:
                pairs = [(holder[0], container[field]) for field, holder in keys]
                if len({field for field, _ in pairs}) != len(pairs):
                    raise ContextUnavailable("Маскированные ключи JSON совпали; исходные данные не отправлены.")
                rebuilt.append((container, dict(pairs)))
            for container, value in rebuilt:
                container.clear()
                container.update(value)
            for container, key, parts, encoded in content_json:
                container[key] = "".join((encoded[index] if part == json.loads(encoded[index]) else
                                          json.dumps(part, ensure_ascii=False, separators=(",", ":")))
                                         if index in encoded else part
                                         for index, part in enumerate(parts))
            for container, key, holder in reversed(arguments):
                changed = json.dumps(holder[0], ensure_ascii=False, separators=(",", ":"))
                if isinstance(container, list):
                    container[key] = changed
                else:
                    _set(container, key, changed)
        return result

    async def async_post_call_streaming_iterator_hook(self, user_api_key_dict, response, request_data):
        """Rewrite native delta objects; LiteLLM still owns stream serialization.

        Each text/arguments channel holds at most one unfinished known marker.
        Snapshot events are independently restored, avoiding duplicate deltas.
        """
        state = _state(request_data)
        channels = {}
        last_deltas = {}
        tool_buffers, tool_names, tool_events, tool_ids = {}, {}, {}, {}
        sequence_offset = 0
        created_id = advertised_id = None
        native_usage = None
        kind = None

        def delta(key, text, *, json_fragment=False, final=False):
            if state.raw_destination is not None:
                return text
            if key not in channels and len(channels) >= 256:
                raise ContextUnavailable("Превышен лимит каналов ответа; поток остановлен.")
            pending = channels.setdefault(key, _PendingToken(state, json_fragment=json_fragment))
            return pending.feed(text, final=final)

        def buffer_arguments(key, text):
            tool_buffers[key] = tool_buffers.get(key, "") + text
            if len(tool_buffers) > 32 or sum(len(value.encode("utf-8")) for value in tool_buffers.values()) > 512 * 1024:
                raise ContextUnavailable("Аргументы инструментов превышают безопасный общий лимит.")

        try:
            if state.scope.get("service_operation") == "document_ocr":
                async for event in response:
                    yield event
                return
            async for event in response:
                self._record_opaque(event, state)
                event = copy.deepcopy(event)
                kind = _get(event, "type")
                envelope = _get(event, "response")
                if kind == "response.created":
                    # The buffered native iterator already has provider Usage
                    # and its own stamped cost before it emits tool items.
                    native_usage = _get(envelope, "usage")
                native_error = _get(envelope, "error") if kind == "response.failed" else _get(event, "error")
                output_free_error = (native_error is not None
                    and not _get(envelope, "output") and not _get(event, "choices"))
                if output_free_error:
                    state.round_rejected = True
                if state.native_end_seen and not output_free_error:
                    # The SDK emits a numeric usage footer with [] or one
                    # index0/null-delta choice; no content/unknown fields pass.
                    if not self._usage_only_tail(event):
                        state.round_rejected = True
                        raise ContextUnavailable("Provider data after native response end")
                if kind is not None and _get(event, "sequence_number") is not None:
                    _set(event, "sequence_number", _get(event, "sequence_number") + sequence_offset)
                if kind in ("response.output_text.done", "response.reasoning_summary_text.done", "response.reasoning_text.done", "response.refusal.done", "response.completed", "response.incomplete", "response.failed"):
                    finishing = list(channels) if kind in ("response.completed", "response.incomplete", "response.failed") else [
                        ("responses", _get(event, "output_index"), _get(event, "content_index", _get(event, "summary_index")), kind.replace(".done", ".delta"))
                    ]
                    for key in finishing:
                        pending = channels.get(key)
                        if pending is None or not pending.pending:
                            continue
                        if pending.incomplete_marker():
                            raise ValueError("Incomplete anonymizer marker at stream end")
                        tail = pending.feed("", final=True)
                        flushed = copy.deepcopy(last_deltas[key])
                        _set(flushed, "delta", tail)
                        if _get(event, "sequence_number") is not None:
                            _set(flushed, "sequence_number", _get(event, "sequence_number"))
                            _set(event, "sequence_number", _get(event, "sequence_number") + 1)
                            sequence_offset += 1
                        yield self._attach_receipt(flushed, state)
                if kind is None and _get(event, "choices") is not None:
                    for choice in event.choices:
                        choice_delta = choice.delta
                        state.refusal_seen |= bool(_get(choice_delta, "refusal"))
                        text = choice_delta.content
                        key = ("chat", choice.index, "text")
                        if isinstance(text, str):
                            choice_delta.content = delta(key, text)
                        for field in ("reasoning_content", "refusal"):
                            value = _get(choice_delta, field)
                            if isinstance(value, str):
                                _set(choice_delta, field, delta(("chat", choice.index, field), value))
                        for call in choice_delta.tool_calls or []:
                            function = call.function
                            tool_key = ("chat", choice.index, call.index)
                            if _get(call, "id"):
                                if state.saved_receipt and tool_key in tool_ids and tool_ids[tool_key] != call.id:
                                    raise ContextUnavailable("Идентификатор вызова инструмента изменён.")
                                tool_ids[tool_key] = call.id
                            if _get(function, "name"):
                                tool_names[tool_key] = tool_names.get(tool_key, "") + function.name
                            arguments = _get(function, "arguments")
                            if isinstance(arguments, str):
                                buffer_arguments(tool_key, arguments)
                                tool_events[tool_key] = event
                                function.arguments = ""
                        if choice.finish_reason is not None:
                            for tool_key in list(tool_buffers):
                                if tool_key[:2] != ("chat", choice.index):
                                    continue
                                raw = tool_buffers.pop(tool_key)
                                self._record_protocol(state, tool_ids.get(tool_key), tool_names.get(tool_key), raw)
                                restored = self._arguments(raw, state, name=tool_names.get(tool_key))
                                flushed = copy.deepcopy(tool_events.pop(tool_key))
                                flushed.choices = [row for row in flushed.choices if row.index == choice.index]
                                row = flushed.choices[0]
                                row.finish_reason = None
                                row.delta.content = None
                                row.delta.tool_calls = [call for call in row.delta.tool_calls or [] if call.index == tool_key[-1]]
                                row.delta.tool_calls[0].function.arguments = restored
                                row.delta.tool_calls[0].function.name = None
                                row.delta.tool_calls[0].id = None
                                yield self._attach_receipt(flushed, state)
                            for channel, pending in channels.items():
                                if channel[:2] != ("chat", choice.index) or not pending.pending:
                                    continue
                                if pending.incomplete_marker():
                                    raise ValueError("Incomplete anonymizer marker at stream end")
                                field = "content" if channel[-1] == "text" else channel[-1]
                                _set(choice_delta, field, (_get(choice_delta, field) or "") + pending.feed("", final=True))
                elif kind == "response.function_call_arguments.delta":
                    key = ("responses", _get(event, "output_index"))
                    buffer_arguments(key, _get(event, "delta", ""))
                    tool_events[key] = event
                    _set(event, "delta", "")
                elif kind in ("response.output_text.delta", "response.reasoning_summary_text.delta", "response.reasoning_text.delta", "response.refusal.delta"):
                    state.refusal_seen |= kind == "response.refusal.delta"
                    is_arguments = kind == "response.function_call_arguments.delta"
                    key = ("responses", _get(event, "output_index"), _get(event, "content_index", _get(event, "summary_index")), kind)
                    last_deltas[key] = event
                    _set(event, "delta", delta(key, _get(event, "delta", ""), json_fragment=is_arguments))
                elif kind in ("response.output_text.done", "response.reasoning_summary_text.done", "response.reasoning_text.done", "response.refusal.done"):
                    state.refusal_seen |= kind == "response.refusal.done"
                    field = "refusal" if kind == "response.refusal.done" else "text"
                    text = _get(event, field, "")
                    restored = (self._restore_text(text, state, fallback_person_case=True)
                                if kind == "response.output_text.done" else state.restore(text, fallback_person_case=True))
                    _set(event, field, restored)
                elif kind == "response.function_call_arguments.done":
                    key = ("responses", _get(event, "output_index"))
                    name = _get(event, "name") or tool_names.get(key)
                    raw = _get(event, "arguments")
                    if key in tool_buffers:
                        self._record_protocol(state, tool_ids.get(key), name, tool_buffers[key])
                    self._record_protocol(state, tool_ids.get(key), name, raw)
                    restored = self._arguments(raw, state, name=name)
                    if key in tool_buffers:
                        flushed = copy.deepcopy(tool_events.pop(key))
                        _set(flushed, "delta", restored)
                        if _get(event, "sequence_number") is not None:
                            _set(flushed, "sequence_number", _get(event, "sequence_number"))
                            _set(event, "sequence_number", _get(event, "sequence_number") + 1)
                            sequence_offset += 1
                        yield self._attach_receipt(flushed, state)
                        tool_buffers.pop(key)
                    _set(event, "arguments", restored)
                elif kind in ("response.content_part.added", "response.content_part.done",
                              "response.reasoning_summary_part.added", "response.reasoning_summary_part.done"):
                    # Buffered Responses repeats the same visible part outside its item.
                    field = "summary" if kind.startswith("response.reasoning_summary_part.") else "content"
                    await self._restore_item({field: [_get(event, "part")]}, state)
                elif kind in ("response.output_item.added", "response.output_item.done"):
                    item = _get(event, "item")
                    if _get(item, "type") == "function_call":
                        key = ("responses", _get(event, "output_index"))
                        if (state.saved_receipt and key in tool_ids
                                and tool_ids[key] != _get(item, "call_id")):
                            raise ContextUnavailable("Идентификатор вызова инструмента изменён.")
                        tool_names[key] = _get(item, "name")
                        tool_ids[key] = _get(item, "call_id")
                        if kind == "response.output_item.done":
                            self._record_protocol(state, _get(item, "call_id"), _get(item, "name"), _get(item, "arguments"))
                    await self._restore_item(item, state)
                elif kind in ("response.created", "response.in_progress", "response.completed", "response.incomplete", "response.failed"):
                    envelope = _get(event, "response")
                    for item in _get(envelope, "output", []) or []:
                        if kind in ("response.completed", "response.incomplete") and _get(item, "type") == "function_call":
                            self._record_protocol(state, _get(item, "call_id"), _get(item, "name"), _get(item, "arguments"))
                        await self._restore_item(item, state)
                    if kind in ("response.completed", "response.incomplete", "response.failed") and any(p.pending for p in channels.values()):
                        raise ValueError("Incomplete anonymizer marker at stream end")
                if (output_free_error or kind in ("response.completed", "response.incomplete", "response.failed")
                        or kind is None and any(_get(choice, "finish_reason") is not None
                                                for choice in _get(event, "choices", []) or [])):
                    state.native_end_seen = True
                # An OPEN slot may have no argument buffer at all. Only the
                # existing raw-call admission can close every observed slot.
                calls_admitted = not tool_buffers and all(
                    tool_ids.get(key) and tool_ids[key] in state.protocol_calls
                    for key in tool_names.keys() | tool_ids.keys()
                )
                terminal = self._response_terminal(event, state) if calls_admitted else None
                if terminal and kind == "response.completed" and created_id is not None:
                    if terminal["id"] != created_id:
                        raise ContextUnavailable("Responses ID changed within the stream")
                    terminal["id"] = advertised_id
                if kind == "response.created":
                    created_id = _get(envelope, "id")
                served = self._attach_receipt(event, state, response_terminal=terminal)
                yield served
                if kind == "response.created":
                    # ResponsesIDSecurity rewrites the served frame in place
                    # and reuses that ID for the rest of this stream.
                    advertised_id = _get(_get(served, "response"), "id")
            if any(p.pending for p in channels.values()):
                raise ValueError("Incomplete anonymizer marker at stream end")
            if tool_buffers:
                raise ContextUnavailable("Поток аргументов инструмента не завершён; выполнение остановлено.")
        except ContextUnavailable:
            # A native terminal already owns completion logging. Recover only
            # an early tool rejection, before this guard has admitted one.
            if not state.native_end_seen and kind in ("response.output_item.added", "response.output_item.done",
                                                     "response.function_call_arguments.done"):
                self._record_rejected_response_usage(request_data, native_usage)
            raise
        finally:
            await _release_after_response(request_data)

    async def _restore_item(self, item, state):
        if _get(item, "type") == "function_call":
            arguments = _get(item, "arguments", "")
            if arguments:
                _set(item, "arguments", self._arguments(arguments, state, name=_get(item, "name")))
        for part in _get(item, "content", []) or []:
            if _get(part, "type") == "output_text":
                _set(part, "text", self._restore_text(_get(part, "text", ""), state, fallback_person_case=True))
            elif _get(part, "type") == "refusal":
                state.refusal_seen = True
                _set(part, "refusal", state.restore(_get(part, "refusal", ""), fallback_person_case=True))
        for part in _get(item, "summary", []) or []:
            if _get(part, "type") == "summary_text":
                _set(part, "text", state.restore(_get(part, "text", ""), fallback_person_case=True))

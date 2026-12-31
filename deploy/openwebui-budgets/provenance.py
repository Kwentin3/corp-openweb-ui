"""Shared representation contract; native WebUI owns IDs, LiteLLM owns money.

Mount the same file as employee_budget_provenance.py in WebUI and beside the
LiteLLM config as provenance.py. No framework imports, environment reads or
mutable state. Tokens authenticate supplied scope; callers must obtain that
scope from the existing server owners. They are not replay/payment receipts.
"""

from __future__ import annotations

import time
import hashlib
import hmac
import json
import re
from uuid import UUID, uuid4

import jwt


ISSUER = "corp-openwebui-budget-v1"
CALL_AUDIENCE = "litellm-budget-call-v1"
API_AUDIENCE = "litellm-budget-api-call-v1"
SERVICE_AUDIENCE = "litellm-budget-service-call-v1"
ROOT_AUDIENCE = "openwebui-budget-root-v1"
CALL_TTL = 300
ROOT_TTL = 86400
_COMMON = {"schema", "iss", "aud", "sub", "jti", "iat", "exp"}
_ROOT_IDS = {"root_chat_id", "root_answer_id"}
_CALL_IDS = {"chat_id", "answer_id", *_ROOT_IDS}
_SERVICE_IDS = {"payer_id", "chat_id"}
SERVICE_TASKS = frozenset({"title_generation", "tags_generation", "follow_up_generation", "query_generation"})
ANONYMIZER_OPERATIONS = frozenset({"research_search", "research_fetch", "office_finalize_docx",
    "office_finalize_xlsx", "office_finalize_pptx", "office_skill", "delegate", "client_return"})
ANONYMIZER_MAX_URL_HASHES = 512
MAX_PROVENANCE_TOKEN_BYTES = 65536
# Full native call permissions have their own bounded JWT envelope.
MAX_CALL_PROVENANCE_TOKEN_BYTES = 512 * 1024
ANONYMIZER_RECEIPT_MAX_MARKERS = 4096
ANONYMIZER_CHECKPOINT_MAX_BYTES = 6 * 1024 * 1024
# The runtime still caps plaintext at 4 MiB. Allow its Fernet envelope and
# its v2 prefix, independently of the existing 6 MiB aggregate limit.
ANONYMIZER_CHECKPOINT_TOKEN_MAX_BYTES = 3 + 4 * ((4 * 1024 * 1024 + 258) // 3)
ANONYMIZER_CHECKPOINT_FIELD = "corporate_anonymizer_checkpoint"
ANONYMIZER_CHECKPOINT_INPUT = "owui_anonymizer_checkpoints"

# The deployed administrative Skill is resolved and ACL/version checked by OpenWebUI.
PUBLIC_SKILL_ID = "artifact-workflow"


def anonymizer_checkpoint_digest(checkpoint: str) -> str:
    """Bind an opaque native Fernet token without giving the portal its key."""
    _check(isinstance(checkpoint, str) and 3 < len(checkpoint) <= ANONYMIZER_CHECKPOINT_TOKEN_MAX_BYTES
           and checkpoint.startswith("v2:") and checkpoint.isascii())
    return hashlib.sha256(checkpoint.encode("ascii")).hexdigest()


def anonymizer_checkpoint_bundle_digest(bundle: list) -> str:
    """One bounded internal bulk field; JWT/receipt still carry only digests."""
    _check(isinstance(bundle, list))
    total = 2
    for item in bundle:
        _check(isinstance(item, dict) and set(item) == {"receipt", "checkpoint"}
               and isinstance(item["receipt"], dict))
        _check(anonymizer_checkpoint_digest(item["checkpoint"]) == item["receipt"].get("checkpoint_sha256"))
        receipt_bytes = len(json.dumps(item["receipt"], ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode())
        _check(receipt_bytes <= MAX_PROVENANCE_TOKEN_BYTES)
        total += len(item["checkpoint"]) + receipt_bytes
        _check(total <= ANONYMIZER_CHECKPOINT_MAX_BYTES)
    raw = json.dumps(bundle, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    _check(len(raw) <= ANONYMIZER_CHECKPOINT_MAX_BYTES)
    return hashlib.sha256(raw).hexdigest()


def anonymizer_opaque_bindings(value: dict) -> list[str]:
    """Hash only native opaque/signature slots, never ordinary JSON keys.

    Responses summaries stay visible text; the encrypted item ID/content is its
    opaque handle. Signed thinking binds its actual text as well as signature.
    These are source proofs, not evidence that arbitrary ciphertext is safe.
    """
    found = set()
    def bind(item):
        if not isinstance(item, dict):
            return
        proof = None
        if item.get("type") == "reasoning" and item.get("encrypted_content"):
            proof = {key: item.get(key) for key in ("type", "id", "encrypted_content")}
        elif item.get("type") == "redacted_thinking" and item.get("data"):
            proof = {"type": "redacted_thinking", "data": item["data"]}
        elif item.get("signature") and (item.get("type") == "thinking" or item.get("format") == "anthropic-claude-v1"):
            proof = {"type": "signed_thinking", "signature": item["signature"],
                     "text": item.get("thinking", item.get("text", ""))}
        if proof is not None:
            found.add(hashlib.sha256(json.dumps(proof, ensure_ascii=False, sort_keys=True,
                separators=(",", ":"), allow_nan=False).encode()).hexdigest())
        for key in ("output", "reasoning_items", "thinking_blocks", "reasoning_details"):
            for child in item.get(key) or []:
                bind(child)
        provider = item.get("provider_specific_fields") or {}
        for invocation in provider.get("server_side_tool_invocations") or []:
            if not isinstance(invocation, dict):
                continue
            for signature, field in (("thought_signature", "args"), ("response_thought_signature", "response")):
                if invocation.get(signature):
                    proof = {"type": signature, "signature": invocation[signature], "value": invocation.get(field)}
                    found.add(hashlib.sha256(json.dumps(proof, ensure_ascii=False, sort_keys=True,
                        separators=(",", ":"), allow_nan=False).encode()).hexdigest())
    bind(value)
    bind(value.get("item"))
    bind(value.get("response"))
    for key in ("messages", "input"):
        for item in value.get(key) or []:
            bind(item)
    for choice in value.get("choices") or []:
        bind(choice.get("message") or choice.get("delta") or {})
    return sorted(found)


def execution_arguments_digest(arguments: dict) -> str:
    """Bind the actual parsed executor arguments without storing originals."""
    _check(isinstance(arguments, dict))
    return hashlib.sha256(json.dumps(arguments, ensure_ascii=False, sort_keys=True,
        separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def _anonymizer_response_roles(value):
    """Bound a data-free standard schema projection, independent of row count."""
    _check(isinstance(value, dict) and set(value) == {"schema_id", "schema_sha256", "projection"})
    identifier = value["schema_id"]
    _check(isinstance(identifier, str) and 0 < len(identifier) <= 256 and all(ord(c) >= 32 for c in identifier))
    _sha256(value["schema_sha256"])
    count = 0
    def projection(node, depth=0):
        nonlocal count
        count += 1
        _check(count <= 256 and depth <= 16 and isinstance(node, dict)
               and set(node) <= {"properties", "items", "anyOf", "oneOf", "allOf"})
        result = {}
        if "properties" in node:
            properties = node["properties"]
            _check(isinstance(properties, dict) and len(properties) <= 256 - count
                   and all(isinstance(key, str) and 0 < len(key) <= 128 for key in properties))
            result["properties"] = {key: projection(child, depth + 1) for key, child in properties.items()}
        if "items" in node:
            result["items"] = projection(node["items"], depth + 1)
        for keyword in ("anyOf", "oneOf", "allOf"):
            if keyword in node:
                branches = node[keyword]
                _check(isinstance(branches, list) and 0 < len(branches) <= 16)
                result[keyword] = [projection(child, depth + 1) for child in branches]
        return result
    normalized = projection(value["projection"])
    _check(normalized)
    return {"schema_id": identifier, "schema_sha256": value["schema_sha256"], "projection": normalized}


def _encode_anonymizer_receipt(value: dict) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def anonymizer_receipt_fits(value: dict) -> bool:
    return len(_encode_anonymizer_receipt({**value, "signature": "0" * 64})) <= MAX_PROVENANCE_TOKEN_BYTES


def _anonymizer_receipt_payload(value: dict) -> dict:
    """One bounded representation for model inventory and native source proofs."""
    required = {"schema", "actor_id", "root_chat_id", "context_id", "producer", "inventory",
                "url_hashes", "protocol_calls", "executions"}
    _check(isinstance(value, dict) and required <= set(value)
           and set(value) <= required | {"request_sha256", "native_api", "checkpoint_sha256", "checkpoint_inputs",
                                        "opaque_protocol", "response_terminal", "text_mode"})
    if "text_mode" in value:
        _check(value["text_mode"] == "original"
               and not any(key in value for key in ("request_sha256", "native_api", "checkpoint_sha256",
                                                    "checkpoint_inputs", "opaque_protocol"))
               and all(value[key] == empty for key, empty in (
                   ("inventory", []), ("protocol_calls", {}), ("executions", {}))))
    if "response_terminal" in value:
        terminal = value["response_terminal"]
        _check(isinstance(terminal, dict))
        api = terminal.get("native_api")
        _check(api in ("acompletion", "aresponses"))
        _check(isinstance(terminal.get("id"), str) and 0 < len(terminal["id"]) <= 1024
               and not any(char.isspace() or ord(char) < 32 for char in terminal["id"]))
        if api == "aresponses":
            _check(set(terminal) == {"native_api", "id", "status"} and terminal["status"] == "completed")
        else:
            _check(set(terminal) == {"native_api", "id", "index", "finish_reason"}
                   and type(terminal["index"]) is int and terminal["index"] == 0
                   and terminal["finish_reason"] in ("stop", "tool_calls"))
            if value.get("text_mode") == "original":
                _check(terminal["finish_reason"] == "stop")
        _check("native_api" not in value or value["native_api"] == api)
    if "checkpoint_sha256" in value:
        _sha256(value["checkpoint_sha256"])
    if "checkpoint_inputs" in value:
        inputs = value["checkpoint_inputs"]
        _check("checkpoint_sha256" in value and "request_sha256" in value and isinstance(inputs, list))
        for digest in inputs:
            _sha256(digest)
        _check(inputs == sorted(set(inputs)) and value["checkpoint_sha256"] not in inputs)
    if "opaque_protocol" in value:
        _check(isinstance(value["opaque_protocol"], list) and "checkpoint_sha256" in value
               and "request_sha256" in value and all(isinstance(item, str) for item in value["opaque_protocol"]))
        _check(len(set(value["opaque_protocol"])) == len(value["opaque_protocol"]))
        for digest in value["opaque_protocol"]:
            _sha256(digest)
    _check(("request_sha256" in value) == ("native_api" in value))
    if "request_sha256" in value:
        _sha256(value["request_sha256"])
        _check(value["native_api"] in ("acompletion", "aresponses"))
    _check(type(value["schema"]) is int and value["schema"] == 1)
    for name in ("actor_id", "context_id"):
        _uuid(value[name])
    producer = value["producer"]
    _check(isinstance(producer, dict) and set(producer) in (
        {"call_id", "model", "operation_id"},
        {"call_id", "model", "chat_id", "message_id"},
        {"call_id", "model", "chat_id", "message_id", "service_task"}))
    if "checkpoint_sha256" in value or "text_mode" in value:
        _check("operation_id" not in producer and "service_task" not in producer)
    _uuid(producer["call_id"])
    if "operation_id" in producer:
        _uuid(producer["operation_id"])
        _check(value["root_chat_id"] is None and value["context_id"] == producer["operation_id"]
               and value["executions"] == {})
    else:
        _uuid(value["root_chat_id"])
        _uuid(producer["chat_id"])
    if "service_task" in producer:
        _check(producer["service_task"] in SERVICE_TASKS and producer["message_id"] is None
               and value["root_chat_id"] == value["context_id"] == producer["chat_id"]
               and value["protocol_calls"] == {} and value["executions"] == {})
    elif "operation_id" not in producer:
        _uuid(producer["message_id"])
    _model(producer["model"])
    _anonymizer_inventory(value["inventory"])
    validate_anonymizer_context({"operations": {}, "url_hashes": value["url_hashes"]})
    _anonymizer_protocol_calls(value["protocol_calls"])
    executions = value["executions"]
    _check(isinstance(executions, dict) and len(executions) <= 64)
    for execution_id, descriptor in executions.items():
        _uuid(execution_id)
        _check(isinstance(descriptor, dict))
        kind = descriptor.get("kind")
        _check(isinstance(kind, str) and kind in {"masked_office", "office_response", "research_search", "research_fetch"})
        fields = {"name", "arguments_sha256", "text_sha256", "kind"}
        fields |= {"file_id", "source_sha256"} if kind in {"masked_office", "office_response"} else {"url_hashes"}
        if "response_roles" in descriptor:
            _check(kind in {"masked_office", "office_response"})
            fields.add("response_roles")
            _anonymizer_response_roles(descriptor["response_roles"])
        if "origin" in descriptor:
            _check(descriptor["origin"] == "office_history" and kind == "office_response" and "response_roles" in descriptor)
            fields.add("origin")
        if "image_sha256" in descriptor:
            _check(kind == "office_response")
            fields.add("image_sha256")
            _sha256(descriptor["image_sha256"])
        _check(kind != "office_response" or "response_roles" in descriptor or "image_sha256" in descriptor)
        _check(set(descriptor) == fields)
        _model(descriptor["name"])
        for key in ("arguments_sha256", "text_sha256"):
            _sha256(descriptor[key])
        if kind in {"masked_office", "office_response"}:
            _uuid(descriptor["file_id"])
            _sha256(descriptor["source_sha256"])
        else:
            validate_anonymizer_context({"operations": {}, "url_hashes": descriptor["url_hashes"]})
            _check(set(descriptor["url_hashes"]) <= set(value["url_hashes"]))
    encoded = _encode_anonymizer_receipt(value)
    _check(len(encoded) + len(',"signature":"') + 65 <= MAX_PROVENANCE_TOKEN_BYTES)
    return json.loads(encoded)


def _anonymizer_inventory(inventory) -> None:
    _check(isinstance(inventory, list) and len(inventory) <= ANONYMIZER_RECEIPT_MAX_MARKERS
           and all(isinstance(item, str) and 0 < len(item) <= 256 for item in inventory)
           and len(set(inventory)) == len(inventory))
    if inventory:
        from anonymizer_context import MARKER
        _check(all(MARKER.fullmatch(item) for item in inventory))


def _anonymizer_protocol_calls(calls) -> None:
    _check(isinstance(calls, dict) and len(calls) <= 64)
    for call_id, descriptor in calls.items():
        _check(isinstance(call_id, str) and 0 < len(call_id) <= MAX_PROVENANCE_TOKEN_BYTES
               and all(ord(char) >= 32 for char in call_id))
        if isinstance(descriptor, dict) and descriptor.get("origin") == "native_preload":
            _native_preload_descriptor(descriptor)
        elif isinstance(descriptor, dict) and descriptor.get("origin") in {"office_history", "off_history"}:
            fields = {"origin", "name", "arguments_sha256", "result_sha256"}
            if descriptor["origin"] == "off_history" and "preview_sha256" in descriptor:
                _sha256(descriptor["preview_sha256"])
                fields.add("preview_sha256")
            _check(set(descriptor) == fields)
            _model(descriptor["name"])
            _sha256(descriptor["arguments_sha256"])
            _sha256(descriptor["result_sha256"])
        else:
            _check(isinstance(descriptor, dict) and set(descriptor) == {"name", "arguments_sha256"})
            _model(descriptor["name"])
            _sha256(descriptor["arguments_sha256"])


def _native_preload_descriptor(value):
    # Same signed scope/receipt owner; native read-only input, never model output.
    _check(isinstance(value, dict) and {"origin", "name", "arguments_sha256", "result_sha256"} <= set(value)
           and set(value) <= {"origin", "name", "arguments_sha256", "result_sha256", "public_skill"}
           and value["origin"] == "native_preload"
           and value["name"] in {"list_available_skills", "view_skill"})
    _sha256(value["arguments_sha256"])
    _sha256(value["result_sha256"])
    if "public_skill" in value:
        piece = value["public_skill"]
        _check(value["name"] == "view_skill" and isinstance(piece, dict)
               and set(piece) == {"id", "version_id", "content_sha256", "offset", "length"}
               and piece["id"] == PUBLIC_SKILL_ID and piece["offset"] == 0
               and type(piece["length"]) is int and 0 < piece["length"] <= 65536)
        _uuid(piece["version_id"])
        _sha256(piece["content_sha256"])


def _sha256(value) -> None:
    _check(isinstance(value, str) and len(value) == 64 and all(char in "0123456789abcdef" for char in value))


def sign_anonymizer_receipt(secret: str, value: dict) -> dict:
    """Content-bound history evidence, without originals or an access-token TTL."""
    _secret(secret)
    payload = _anonymizer_receipt_payload(value)
    encoded = b"anonymizer-receipt-v1\x00" + json.dumps(payload, ensure_ascii=False, sort_keys=True,
        separators=(",", ":")).encode()
    return {**payload, "signature": hmac.new(secret.encode(), encoded, hashlib.sha256).hexdigest()}


def verify_anonymizer_receipt(secret: str, value: dict, *, actor_id: str, root_chat_id: str | None) -> dict:
    _check(isinstance(value, dict) and "signature" in value)
    signature = value["signature"]
    _sha256(signature)
    expected = sign_anonymizer_receipt(secret, {key: item for key, item in value.items() if key != "signature"})
    _check(hmac.compare_digest(expected["signature"], signature)
           and expected["actor_id"] == actor_id and expected["root_chat_id"] == root_chat_id)
    return expected


def merge_anonymizer_receipts(secret: str, left: dict, right: dict) -> dict:
    """Merge the same verified producer; conflicting immutable source IDs fail."""
    actor, root = right.get("actor_id"), right.get("root_chat_id")
    first = verify_anonymizer_receipt(secret, left, actor_id=actor, root_chat_id=root)
    second = verify_anonymizer_receipt(secret, right, actor_id=actor, root_chat_id=root)
    _check(first["producer"] == second["producer"] and first["context_id"] == second["context_id"]
           and first.get("text_mode") == second.get("text_mode"))
    result = {key: item for key, item in second.items() if key != "signature"}
    if "response_terminal" in first:
        _check("response_terminal" not in second or first["response_terminal"] == second["response_terminal"])
        result["response_terminal"] = first["response_terminal"]
    if "request_sha256" in first:
        _check("request_sha256" not in second or (first["request_sha256"], first["native_api"])
               == (second["request_sha256"], second["native_api"]))
        result.update(request_sha256=first["request_sha256"], native_api=first["native_api"])
    if "checkpoint_sha256" not in second and "checkpoint_sha256" in first:
        result["checkpoint_sha256"] = first["checkpoint_sha256"]
    if "checkpoint_inputs" in first and result.get("checkpoint_sha256") == first["checkpoint_sha256"]:
        _check("checkpoint_inputs" not in second or first["checkpoint_inputs"] == second["checkpoint_inputs"])
        result["checkpoint_inputs"] = first["checkpoint_inputs"]
    if "opaque_protocol" in first or "opaque_protocol" in second:
        result["opaque_protocol"] = sorted(set(first.get("opaque_protocol", [])) | set(second.get("opaque_protocol", [])))
    for field in ("inventory", "url_hashes"):
        result[field] = sorted(set(first[field]) | set(second[field]))
    for field in ("protocol_calls", "executions"):
        _check(all(key not in second[field] or second[field][key] == item for key, item in first[field].items()))
        result[field] = {**first[field], **second[field]}
    if "checkpoint_inputs" in result and not anonymizer_receipt_fits(result):
        del result["checkpoint_inputs"]
    return sign_anonymizer_receipt(secret, result)


def office_artifact_binding(secret: str, *, actor_id: str, root_chat_id: str, file_id: str,
                            sha256: str, format: str, stage: str, baseline: dict | None = None) -> dict:
    """Sign classification in the existing native File.meta, not a second registry.

    This is a content-bound classification, not an access token: it has no
    lifetime independent of its file bytes. The consumer still checks native
    ownership and the actual file digest on every use. No original text is stored.
    """
    _secret(secret)
    for value in (actor_id, root_chat_id, file_id):
        _uuid(value)
    _check(isinstance(sha256, str) and len(sha256) == 64 and all(c in "0123456789abcdef" for c in sha256))
    _check(isinstance(format, str) and format in {"docx", "xlsx", "pptx"}
           and isinstance(stage, str) and stage in {"masked", "final"})
    value = {"schema": 1, "actor_id": actor_id, "root_chat_id": root_chat_id, "file_id": file_id,
             "sha256": sha256, "format": format, "stage": stage}
    if baseline is not None:
        _check(isinstance(baseline, dict) and set(baseline) == {"file_id", "sha256"})
        _uuid(baseline["file_id"])
        _sha256(baseline["sha256"])
        value["baseline"] = dict(baseline)
    payload = b"office-anonymizer-artifact-v1\x00" + json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    return {**value, "signature": hmac.new(secret.encode(), payload, hashlib.sha256).hexdigest()}


def verify_office_artifact(secret: str, value: dict, *, actor_id: str, root_chat_id: str,
                           file_id: str, sha256: str) -> dict:
    required = {"schema", "actor_id", "root_chat_id", "file_id", "sha256", "format", "stage", "signature"}
    _check(isinstance(value, dict) and required <= set(value) and set(value) <= required | {"baseline"})
    _check(type(value["schema"]) is int and value["schema"] == 1)
    expected = office_artifact_binding(secret, actor_id=actor_id, root_chat_id=root_chat_id,
        file_id=file_id, sha256=sha256, format=value["format"], stage=value["stage"], baseline=value.get("baseline"))
    _check(isinstance(value["signature"], str) and hmac.compare_digest(expected["signature"], value["signature"]))
    _check(value == expected)
    return expected


def office_approved_baseline_binding(secret: str, *, file_id: str, sha256: str, media_sha256: dict) -> dict:
    """Classify explicitly approved static bytes; native File ACL remains owner.

    This contains no user/root access grant and is not inferred from a template
    name. Every use checks the exact approved file bytes and ordinary native ACL.
    """
    _secret(secret)
    _uuid(file_id)
    _sha256(sha256)
    _check(isinstance(media_sha256, dict) and len(media_sha256) <= 32)
    for part, digest in media_sha256.items():
        _check(isinstance(part, str) and part.startswith("word/media/") and ".." not in part and len(part) <= 256)
        _sha256(digest)
    value = {"schema": 1, "file_id": file_id, "sha256": sha256, "format": "docx", "stage": "approved_baseline",
             "static_text_approved": True, "media_sha256": dict(media_sha256)}
    encoded = b"office-approved-baseline-v1\x00" + json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    return {**value, "signature": hmac.new(secret.encode(), encoded, hashlib.sha256).hexdigest()}


def verify_office_approved_baseline(secret: str, value: dict, *, file_id: str, sha256: str) -> dict:
    _check(isinstance(value, dict) and set(value) == {"schema", "file_id", "sha256", "format", "stage",
        "static_text_approved", "media_sha256", "signature"})
    _check(type(value["schema"]) is int and value["schema"] == 1 and value["static_text_approved"] is True)
    expected = office_approved_baseline_binding(secret, file_id=file_id, sha256=sha256, media_sha256=value["media_sha256"])
    _check(isinstance(value["signature"], str) and hmac.compare_digest(expected["signature"], value["signature"]))
    _check(value == expected)
    return expected


def tool_schema_digest(schema: dict) -> str:
    """One representation for the native CC and Responses function schemas."""
    _check(isinstance(schema, dict))
    spec = schema.get("function", schema)
    _check(isinstance(spec, dict) and isinstance(spec.get("name"), str))
    normalized = {"name": spec["name"], "description": spec.get("description", ""),
                  "parameters": spec.get("parameters", {}), "strict": spec.get("strict", False)}
    return hashlib.sha256(json.dumps(normalized, ensure_ascii=False, sort_keys=True,
                                    separators=(",", ":")).encode("utf-8")).hexdigest()


def validate_anonymizer_context(value: dict) -> dict:
    """Bound signed operation permissions; this does not establish their origin."""
    _check(isinstance(value, dict) and {"operations", "url_hashes"} <= set(value)
           and set(value) <= {"operations", "url_hashes", "images", "trusted_inputs", "inventory", "protocol_calls", "continuity", "checkpoint_sha256", "saved_checkpoint", "schema_roles", "public_skill", "office_instruction", "native_preloads", "protected_content"})
    operations, urls = value["operations"], value["url_hashes"]
    _check(isinstance(operations, dict) and len(operations) <= 32)
    for name, descriptor in operations.items():
        _model(name)
        _check(isinstance(descriptor, dict)
               and {"operation", "tool_id", "schema_digest"} <= set(descriptor)
               and set(descriptor) <= {"operation", "tool_id", "schema_digest", "files", "markers"})
        _check(isinstance(descriptor["operation"], str) and descriptor["operation"] in ANONYMIZER_OPERATIONS)
        _model(descriptor["tool_id"])
        if descriptor["operation"] == "office_skill":
            _check(name == "load_officecli_skill" and descriptor["tool_id"] == "server:officecli")
        digest = descriptor["schema_digest"]
        _check(isinstance(digest, str) and len(digest) == 64 and all(c in "0123456789abcdef" for c in digest))
        if "files" in descriptor:
            _check(descriptor["operation"].startswith("office_finalize_") and isinstance(descriptor["files"], dict)
                   and len(descriptor["files"]) <= 32)
            for file_id, file_hash in descriptor["files"].items():
                _uuid(file_id)
                _check(isinstance(file_hash, str) and len(file_hash) == 64 and all(c in "0123456789abcdef" for c in file_hash))
        if "markers" in descriptor:
            _check(descriptor["operation"] == "office_finalize_docx" and isinstance(descriptor["markers"], dict)
                   and set(descriptor["markers"]) <= descriptor.get("files", {}).keys())
            for inventory in descriptor["markers"].values():
                _anonymizer_inventory(inventory)
    _check(isinstance(urls, list) and len(urls) <= ANONYMIZER_MAX_URL_HASHES)
    _check(all(isinstance(url, str) and len(url) == 64 and all(c in "0123456789abcdef" for c in url) for url in urls))
    _check(len(set(urls)) == len(urls))
    result = {"operations": {name: {**item, **({"files": item["files"].copy()} if "files" in item else {}),
                                   **({"markers": {key: list(markers) for key, markers in item["markers"].items()}}
                                      if "markers" in item else {})}
                             for name, item in operations.items()}, "url_hashes": list(urls)}
    if "native_preloads" in value:
        preloads = value["native_preloads"]
        _check(isinstance(preloads, list) and len(preloads) <= 64)
        for descriptor in preloads:
            _native_preload_descriptor(descriptor)
        _check(len({json.dumps(item, sort_keys=True) for item in preloads}) == len(preloads))
        result["native_preloads"] = [dict(item) for item in preloads]
    if "public_skill" in value:
        piece = value["public_skill"]
        _check(isinstance(piece, dict) and set(piece) == {
            "id", "version_id", "content_sha256", "offset", "length"})
        _model(piece["id"])
        _uuid(piece["version_id"])
        _sha256(piece["content_sha256"])
        _check(type(piece["offset"]) is int and piece["offset"] >= 0
               and type(piece["length"]) is int and 0 < piece["length"] <= 65536)
        result["public_skill"] = dict(piece)
    if "office_instruction" in value:
        pieces = value["office_instruction"]
        _check(isinstance(pieces, list) and 0 < len(pieces) <= 2)
        for piece in pieces:
            _check(isinstance(piece, dict) and set(piece) == {"content_sha256", "offset", "length"})
            _sha256(piece["content_sha256"])
            _check(type(piece["offset"]) is int and piece["offset"] >= 0
                   and type(piece["length"]) is int and 0 < piece["length"] <= 65536)
        result["office_instruction"] = [dict(piece) for piece in pieces]
    if "schema_roles" in value:
        roles = value["schema_roles"]
        _check(isinstance(roles, dict))
        for name, descriptor in roles.items():
            _model(name)
            _check(isinstance(descriptor, dict) and "schema_digest" in descriptor
                   and set(descriptor) <= {"schema_digest", "properties", "name", "public_schema", "schema_data"})
            _sha256(descriptor["schema_digest"])
            _check("name" not in descriptor or descriptor["name"] is True)
            # Disclosure permission is separate from public dispatch identity.
            # The issuer obtains it from the qualified immutable source owner.
            _check("public_schema" not in descriptor or
                   descriptor["public_schema"] is True and descriptor.get("name") is True)
            if "schema_data" in descriptor:
                pieces = descriptor["schema_data"]
                _check(descriptor.get("public_schema") is True and isinstance(pieces, list)
                       and 0 < len(pieces) <= 512)
                for piece in pieces:
                    _check(isinstance(piece, dict) and "path" in piece
                           and set(piece) <= {"path", "static_keys", "prefix_length"})
                    path = piece["path"]
                    _check(isinstance(path, list) and 0 < len(path) <= 32
                           and all(isinstance(key, str) and 0 < len(key) <= 256 for key in path)
                           and path[0] in {"name", "description", "parameters", "strict"})
                    _check(not {"static_keys", "prefix_length"} <= set(piece))
                    if "static_keys" in piece:
                        keys = piece["static_keys"]
                        _check(isinstance(keys, list) and len(keys) <= 512
                               and all(isinstance(key, str) and 0 < len(key) <= 256 for key in keys)
                               and len(set(keys)) == len(keys))
                    if "prefix_length" in piece:
                        _check(type(piece["prefix_length"]) is int and 0 < piece["prefix_length"] <= 65536)
            properties = descriptor.get("properties", [])
            _check(isinstance(properties, list) and len(properties) <= 2
                   and all(isinstance(key, str) for key in properties)
                   and len(set(properties)) == len(properties))
            _check(all(0 < len(key) <= 128
                       and re.fullmatch(r"[!#$%&'*+.^_\x60|~0-9A-Za-z-]+", key)
                       for key in properties))
            _check(properties or descriptor.get("name") is True)
        result["schema_roles"] = {name: {**item, **({"properties": list(item["properties"])}
            if "properties" in item else {}), **({"schema_data": [
                {**piece, "path": list(piece["path"]), **({"static_keys": list(piece["static_keys"])}
                    if "static_keys" in piece else {})} for piece in item["schema_data"]]}
                if "schema_data" in item else {})} for name, item in roles.items()}
    if "images" in value:
        images = value["images"]
        _check(isinstance(images, dict) and set(images) == {"user_original_sha256", "masked_office_sha256"})
        for hashes in images.values():
            _check(isinstance(hashes, list) and len(hashes) <= 32)
            _check(all(isinstance(item, str) and len(item) == 64 and all(c in "0123456789abcdef" for c in item)
                       for item in hashes))
            _check(len(hashes) == len(set(hashes)))
        result["images"] = {key: list(hashes) for key, hashes in images.items()}
    if "trusted_inputs" in value:
        inputs = value["trusted_inputs"]
        _check(isinstance(inputs, dict) and len(inputs) <= 64)
        for call_id, descriptor in inputs.items():
            # Opaque provider IDs may carry a thought signature. The existing
            # signed-token total bound applies; never truncate their bytes.
            _check(isinstance(call_id, str) and 0 < len(call_id) <= MAX_PROVENANCE_TOKEN_BYTES and all(ord(c) >= 32 for c in call_id))
            _check(isinstance(descriptor, dict))
            if descriptor.get("kind") in {"research_search", "research_fetch"}:
                _check(set(descriptor) == {"kind", "text_sha256"})
                _sha256(descriptor["text_sha256"])
                continue
            _check({"text_sha256", "kind", "file_id", "source_sha256"} <= set(descriptor)
                   and set(descriptor) <= {"text_sha256", "kind", "file_id", "source_sha256", "response_roles"}
                   and descriptor["kind"] in {"masked_office", "office_response"})
            _check(descriptor["kind"] != "office_response" or "response_roles" in descriptor)
            if "response_roles" in descriptor:
                _anonymizer_response_roles(descriptor["response_roles"])
            _uuid(descriptor["file_id"])
            _sha256(descriptor["text_sha256"])
            _sha256(descriptor["source_sha256"])
        result["trusted_inputs"] = {call_id: {**descriptor, **({"response_roles": _anonymizer_response_roles(descriptor["response_roles"])}
            if "response_roles" in descriptor else {})} for call_id, descriptor in inputs.items()}
    if "inventory" in value:
        _anonymizer_inventory(value["inventory"])
        result["inventory"] = list(value["inventory"])
    if "protocol_calls" in value:
        _anonymizer_protocol_calls(value["protocol_calls"])
        result["protocol_calls"] = {call_id: dict(item) for call_id, item in value["protocol_calls"].items()}
    if "continuity" in value:
        _check(value["continuity"] in ("new", "existing"))
        result["continuity"] = value["continuity"]
    if "checkpoint_sha256" in value:
        _sha256(value["checkpoint_sha256"])
        result["checkpoint_sha256"] = value["checkpoint_sha256"]
    for key in ("saved_checkpoint", "protected_content"):
        if key in value:
            _check(value[key] is True)
            result[key] = True
    return result


class ProtocolError(ValueError):
    """Safe protocol failure; never includes a token, secret or supplied claim."""


def _check(condition: bool) -> None:
    if not condition:
        raise ProtocolError("Invalid budget provenance")


def _uuid(value: object) -> None:
    _check(isinstance(value, str))
    try:
        _check(str(UUID(value)) == value)
    except (ValueError, TypeError, AttributeError):
        raise ProtocolError("Invalid budget provenance") from None


def _secret(secret: str) -> None:
    _check(isinstance(secret, str) and bool(secret))


def _model(model: object) -> None:
    _check(isinstance(model, str) and 0 < len(model) <= 256
           and model == model.strip() and all(ord(char) >= 32 for char in model))


def _validate(claims: dict, audience: str, limit: int) -> None:
    if audience == SERVICE_AUDIENCE:
        ids = {"payer_id", "file_id"} if claims.get("task") == "document_ocr" else _SERVICE_IDS
        fields = {"model", "task"}
    elif audience == API_AUDIENCE:
        ids, fields = {"operation_id"}, {"model"}
    else:
        _check(audience in (CALL_AUDIENCE, ROOT_AUDIENCE))
        ids = _CALL_IDS if audience == CALL_AUDIENCE else _ROOT_IDS
        fields = {"model"} if audience == CALL_AUDIENCE else set()
    expected = _COMMON | ids | fields
    if "anonymizer" in claims:
        _check(audience in (CALL_AUDIENCE, API_AUDIENCE, SERVICE_AUDIENCE))
        validate_anonymizer_context(claims["anonymizer"])
        expected.add("anonymizer")
    if "one_c" in claims:
        _check(audience == CALL_AUDIENCE and claims["one_c"] is True and "anonymizer" not in claims
               and claims["chat_id"] == claims["root_chat_id"] and claims["answer_id"] == claims["root_answer_id"])
        expected.add("one_c")
    _check(set(claims) == expected)
    _check(type(claims["schema"]) is int and claims["schema"] == 1)
    _check(claims["iss"] == ISSUER and claims["aud"] == audience)
    for field in {"sub", "jti", *ids}:
        _uuid(claims[field])
    _check(type(claims["iat"]) is int and type(claims["exp"]) is int)
    _check(0 <= claims["iat"] < claims["exp"] <= claims["iat"] + limit)
    if audience in (CALL_AUDIENCE, API_AUDIENCE, SERVICE_AUDIENCE):
        _model(claims["model"])
    if audience == SERVICE_AUDIENCE:
        _check(type(claims["task"]) is str
               and (claims["task"] == "document_ocr" or claims["task"] in SERVICE_TASKS)
               and claims["sub"] != claims["payer_id"])


def validate_persisted_scope(scope: object) -> dict:
    """Validate the log-only representation; this does not authenticate its origin."""
    ids = {"user_id", "chat_id", "answer_id", "root_chat_id", "root_answer_id", "call_id"}
    _check(isinstance(scope, dict) and set(scope) == ids | {"schema", "model", "category"})
    _check(type(scope["schema"]) is int and scope["schema"] == 1 and scope["category"] == "personal")
    for name in ids:
        _uuid(scope[name])
    _model(scope["model"])
    return scope.copy()


def validate_persisted_service_scope(scope: object) -> dict:
    """Separate service event representation; never invent an answer/root ID."""
    resource = "file_id" if isinstance(scope, dict) and scope.get("task") == "document_ocr" else "chat_id"
    ids = {"user_id", "actor_id", resource, "call_id"}
    _check(isinstance(scope, dict) and set(scope) == ids | {"schema", "model", "category", "task"})
    _check(type(scope["schema"]) is int and scope["schema"] == 1 and scope["category"] == "service"
           and type(scope["task"]) is str
           and (scope["task"] == "document_ocr" or scope["task"] in SERVICE_TASKS))
    for name in ids:
        _uuid(scope[name])
    _check(scope["user_id"] != scope["actor_id"])
    _model(scope["model"])
    return scope.copy()


def validate_persisted_api_scope(scope: object) -> dict:
    """API operations belong to the authenticated account, without a saved chat."""
    ids = {"user_id", "operation_id", "call_id"}
    _check(isinstance(scope, dict) and set(scope) == ids | {"schema", "model", "category"})
    _check(type(scope["schema"]) is int and scope["schema"] == 1 and scope["category"] == "api")
    for name in ids:
        _uuid(scope[name])
    _model(scope["model"])
    return scope.copy()


def validate_persisted_rag_scope(scope: object) -> dict:
    """Validate only the key-owned log tag; native row identity proves origin.

    RAG has no Chat or claimed actor. Consumers must bind the actual native
    payer, canonical key hash and model from the persisted row separately.
    """
    _check(isinstance(scope, dict) and set(scope) == {"schema", "category", "operation"})
    _check(type(scope["schema"]) is int and scope["schema"] == 1
           and type(scope["category"]) is str and scope["category"] == "service"
           and type(scope["operation"]) is str and scope["operation"] == "rag_embedding")
    return scope.copy()


def _encode(secret: str, *, audience: str, limit: int, user_id: str,
            scope: dict, ttl_seconds: int, now: int | None) -> str:
    _secret(secret)
    _check(type(ttl_seconds) is int and 1 <= ttl_seconds <= limit)
    issued = int(time.time()) if now is None else now
    _check(type(issued) is int)
    claims = {"schema": 1, "iss": ISSUER, "aud": audience, "sub": user_id,
              "jti": str(uuid4()), "iat": issued, "exp": issued + ttl_seconds, **scope}
    _validate(claims, audience, limit)
    token = jwt.encode(claims, secret, algorithm="HS256")
    max_bytes = MAX_CALL_PROVENANCE_TOKEN_BYTES if audience == CALL_AUDIENCE else MAX_PROVENANCE_TOKEN_BYTES
    _check(isinstance(token, str) and 0 < len(token) <= max_bytes)
    return token


def _decode(token: str, secret: str, audience: str, limit: int) -> dict:
    _secret(secret)
    max_bytes = MAX_CALL_PROVENANCE_TOKEN_BYTES if audience == CALL_AUDIENCE else MAX_PROVENANCE_TOKEN_BYTES
    _check(isinstance(token, str) and 0 < len(token) <= max_bytes)
    try:
        claims = jwt.decode(token, secret, algorithms=["HS256"], issuer=ISSUER,
                            audience=audience, options={"require": sorted(_COMMON),
                                                       "strict_aud": True})
        _validate(claims, audience, limit)
        return claims
    except (jwt.PyJWTError, ValueError, TypeError, KeyError):
        raise ProtocolError("Invalid budget provenance") from None


def encode_call(secret: str, *, user_id: str, chat_id: str, answer_id: str,
                root_chat_id: str, root_answer_id: str, model: str,
                anonymizer: dict | None = None, one_c: bool = False,
                now: int | None = None, ttl_seconds: int = CALL_TTL) -> str:
    _check(type(one_c) is bool)
    return _encode(secret, audience=CALL_AUDIENCE, limit=CALL_TTL, user_id=user_id,
                   scope={"chat_id": chat_id, "answer_id": answer_id,
                          "root_chat_id": root_chat_id, "root_answer_id": root_answer_id,
                          "model": model, **({"anonymizer": anonymizer} if anonymizer is not None else {}),
                          **({"one_c": True} if one_c else {})},
                   ttl_seconds=ttl_seconds, now=now)


def decode_call(token: str, secret: str, *, user_id: str, model: str) -> dict:
    claims = _decode(token, secret, CALL_AUDIENCE, CALL_TTL)
    _check(claims["sub"] == user_id and claims["model"] == model)
    return claims


def encode_api_call(secret: str, *, user_id: str, operation_id: str, model: str,
                    anonymizer: dict | None = None,
                    now: int | None = None, ttl_seconds: int = CALL_TTL) -> str:
    return _encode(secret, audience=API_AUDIENCE, limit=CALL_TTL, user_id=user_id,
                   scope={"operation_id": operation_id, "model": model,
                          **({"anonymizer": anonymizer} if anonymizer is not None else {})},
                   ttl_seconds=ttl_seconds, now=now)


def decode_api_call(token: str, secret: str, *, user_id: str, model: str) -> dict:
    claims = _decode(token, secret, API_AUDIENCE, CALL_TTL)
    _check(claims["sub"] == user_id and claims["model"] == model)
    return claims


def decode_inference_call(token: str, secret: str, *, user_id: str, model: str) -> dict:
    """Select only through full signature/audience/scope validation, never a peek."""
    try:
        return decode_call(token, secret, user_id=user_id, model=model)
    except ProtocolError:
        return decode_api_call(token, secret, user_id=user_id, model=model)


def encode_service_call(secret: str, *, user_id: str, payer_id: str, chat_id: str,
                        model: str, task: str, anonymizer: dict | None = None, now: int | None = None,
                        ttl_seconds: int = CALL_TTL) -> str:
    return _encode(secret, audience=SERVICE_AUDIENCE, limit=CALL_TTL, user_id=user_id,
                   scope={"payer_id": payer_id, "chat_id": chat_id, "model": model, "task": task,
                          **({"anonymizer": anonymizer} if anonymizer is not None else {})},
                   ttl_seconds=ttl_seconds, now=now)


def decode_service_call(token: str, secret: str, *, user_id: str, model: str, task: str) -> dict:
    claims = _decode(token, secret, SERVICE_AUDIENCE, CALL_TTL)
    _check("chat_id" in claims and claims["sub"] == user_id
           and claims["model"] == model and claims["task"] == task)
    return claims



def encode_service_operation(secret: str, *, user_id: str, payer_id: str, file_id: str,
                             model: str, task: str = "document_ocr", now: int | None = None,
                             ttl_seconds: int = CALL_TTL) -> str:
    """Sign the existing platform service payer against a real non-chat file."""
    return _encode(secret, audience=SERVICE_AUDIENCE, limit=CALL_TTL, user_id=user_id,
                   scope={"payer_id": payer_id, "file_id": file_id, "model": model, "task": task},
                   ttl_seconds=ttl_seconds, now=now)


def decode_service_operation(token: str, secret: str, *, user_id: str, model: str) -> dict:
    claims = _decode(token, secret, SERVICE_AUDIENCE, CALL_TTL)
    _check(claims["task"] == "document_ocr" and "file_id" in claims
           and claims["sub"] == user_id and claims["model"] == model)
    return claims


def encode_root(secret: str, *, user_id: str, root_chat_id: str,
                root_answer_id: str, now: int | None = None,
                ttl_seconds: int = ROOT_TTL) -> str:
    return _encode(secret, audience=ROOT_AUDIENCE, limit=ROOT_TTL, user_id=user_id,
                   scope={"root_chat_id": root_chat_id, "root_answer_id": root_answer_id},
                   ttl_seconds=ttl_seconds, now=now)


def decode_root(token: str, secret: str) -> dict:
    return _decode(token, secret, ROOT_AUDIENCE, ROOT_TTL)

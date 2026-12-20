"""Actual schema projection/traversal/writeback with Session-known homonyms.

Only the external masking batch is replaced by the existing Session matcher.
The actual SDK/native image builder is covered by the separate offline unit.
"""
import asyncio
import copy
import importlib.util
from pathlib import Path
from types import SimpleNamespace

import pytest

from anonymizer_context import ContextUnavailable, Session
from test_public_commands import owners


def projected(source, current):
    path = Path(__file__).parents[1] / "openwebui-budgets/anonymizer_native.py"
    spec = importlib.util.spec_from_file_location("native_schema_issuer", path)
    issuer = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(issuer)
    return [piece for field in source
        for piece in issuer._native_schema_data(source[field], current[field], [field])]


async def replay(source, current):
    guard, protocol = owners(extra_functions={"_json_schema_roles", "_state"},
        extra_methods={"apply_guardrail", "_native_result_text_permissions", "_extra_strings", "_instruction_parts"},
        extra_classes={"_RequestState"})
    guard.server_secret = "synthetic-native-structure-secret-at-least32"
    session = Session(guard.server_secret.encode(), "actor", "root")
    for value in ("prompt", "image_urls", "private-added-name"):
        session.token(value, "ORG")
    async def mask(texts, state, **kwargs):
        return [state.session.mask_known(text) for text in texts]
    guard._mask_many = mask
    role = {"name": True, "public_schema": True, "schema_digest": protocol.tool_schema_digest(current),
        "schema_data": projected(source, current)}
    owner = SimpleNamespace()
    state_type = guard.apply_guardrail.__globals__["_RequestState"]
    owner._corp_anonymizer_request = state_type(session, {"schema_roles": {current["name"]: role}},
        None, owner, auth_owner=SimpleNamespace(anonymizer_tool_digest=protocol.tool_schema_digest))
    result = await guard.apply_guardrail({"texts": ["prompt"], "tools": [{"type": "function", "function": current}]},
        {"litellm_logging_obj": owner}, "request")
    return result["tools"][0]["function"], result["texts"][0], session


def native_image_schema():
    return {"name": "native_image", "description": "Fixed native description", "parameters": {
        "type": "object", "properties": {"prompt": {"type": "string"},
            "image_urls": {"type": "array", "items": {"type": "string"}},
            "selection": {"type": "string"}}, "required": ["prompt"]}}


def test_native_required_references_survive_homonyms_while_runtime_values_stay_private():
    source = native_image_schema()
    current = copy.deepcopy(source)
    current["parameters"]["required"].append("image_urls")
    current["description"] += " runtime prompt"
    current["parameters"]["properties"]["selection"].update(enum=["prompt"], const="prompt",
        default={"required": ["prompt"], "$ref": "prompt"})
    result, text, session = asyncio.run(replay(source, current))
    assert result["parameters"]["required"] == ["prompt", "image_urls"]
    assert set(result["parameters"]["properties"]) == set(source["parameters"]["properties"])
    assert result["description"] == source["description"] + " runtime " + session.mask_known("prompt")
    selection = result["parameters"]["properties"]["selection"]
    assert selection["enum"] == [session.mask_known("prompt")]
    assert selection["const"] == session.mask_known("prompt")
    assert selection["default"] == {"required": [session.mask_known("prompt")], "$ref": session.mask_known("prompt")}
    assert text == session.mask_known("prompt")


@pytest.mark.parametrize("declare", [False, True])
def test_unproven_sensitive_required_name_fails_closed(declare):
    source = native_image_schema()
    current = copy.deepcopy(source)
    current["parameters"]["required"].append("private-added-name")
    if declare:
        current["parameters"]["properties"]["private-added-name"] = {"type": "string"}
    with pytest.raises(ContextUnavailable, match="машинном ключе"):
        asyncio.run(replay(source, current))


@pytest.mark.parametrize("keyword,value", [("$ref", "#/$defs/private-added-name"), ("format", "private-added-name")])
def test_unproven_sensitive_schema_control_cannot_be_rewritten(keyword, value):
    source = native_image_schema()
    current = copy.deepcopy(source)
    current["parameters"]["properties"]["selection"][keyword] = value
    with pytest.raises(ContextUnavailable, match="машинном ключе"):
        asyncio.run(replay(source, current))

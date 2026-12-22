"""Actual schema projection/traversal/writeback with Session-known homonyms.

Only the external masking batch is replaced by the existing Session matcher.
The actual SDK/native image builder is covered by the separate offline unit.
"""
import asyncio
import copy
import importlib.util
import json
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


async def replay(source, current, *, api="chat", known=None, mask_batch=None, guard_source=None):
    guard, protocol = owners(extra_functions={"_json_schema_roles", "_state"},
        extra_methods={"apply_guardrail", "_native_result_text_permissions", "_extra_strings", "_instruction_parts"},
        extra_classes={"_RequestState"}, source_path=guard_source)
    guard.server_secret = "synthetic-native-structure-secret-at-least32"
    session = Session(guard.server_secret.encode(), "actor", "root")
    # Exercise a confirmed private literal colliding with schema vocabulary.
    known = {value: "PER" for value in ("prompt", "image_urls", "private-added-name")} if known is None else known
    for value, entity in known.items():
        session.token(value, entity)
    async def mask(texts, state, **kwargs):
        if mask_batch is not None:
            return await mask_batch(texts, state, **kwargs)
        return [state.session.mask_known(text) for text in texts]
    guard._mask_many = mask
    role = {"name": True, "public_schema": True, "schema_digest": protocol.tool_schema_digest(current),
        "schema_data": projected(source, current)}
    owner = SimpleNamespace()
    state_type = guard.apply_guardrail.__globals__["_RequestState"]
    owner._corp_anonymizer_request = state_type(session, {"schema_roles": {current["name"]: role}},
        None, owner, auth_owner=SimpleNamespace(anonymizer_tool_digest=protocol.tool_schema_digest))
    tool = ({"type": "function", "function": current} if api == "chat" else
            {"type": "function", "strict": current.get("strict", False), **current})
    result = await guard.apply_guardrail({"texts": ["prompt"], "tools": [tool]},
        {"litellm_logging_obj": owner}, "request")
    tool = result["tools"][0]
    return tool.get("function", tool), result["texts"][0], session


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


@pytest.mark.parametrize("api", ["chat", "responses"])
def test_description_embedded_keys_are_data_with_full_ordered_content(api):
    source = native_image_schema()
    current = copy.deepcopy(source)
    person, company = "Иван Петров", 'ООО "Северный Ветер"'
    payload = [{"name": person, person: {company: ["ordinary", {"name": company}], "count": 7}},
               {"name": "safe-wave", "description": company}]
    prefix = source["description"] + " Available details: "
    current["description"] = prefix + json.dumps(payload, ensure_ascii=True)
    untouched = copy.deepcopy(current)
    result, _, session = asyncio.run(replay(source, current, api=api,
        known={"name": "PER", person: "PER", company: "ORG"}))
    assert result["description"].startswith(prefix)
    encoded = result["description"][len(prefix):]
    name_marker, person_marker = session.mask_known("name"), session.mask_known(person)
    assert name_marker != "name" and person_marker != person
    assert json.loads(encoded) == [
        {name_marker: person_marker, person_marker: {company: ["ordinary", {name_marker: company}], "count": 7}},
        {name_marker: "safe-wave", "description": company}]
    def restore(value):
        if isinstance(value, str):
            return session.restore(value, json_value=True)
        if isinstance(value, (list, tuple)):
            return type(value)(restore(item) for item in value)
        return value
    assert restore(json.loads(encoded, object_pairs_hook=list)) == json.loads(json.dumps(payload), object_pairs_hook=list)
    expected = copy.deepcopy(current)
    if api == "responses":
        expected = {"type": "function", "strict": False, **expected}
    expected["description"] = result["description"]
    assert result == expected
    assert current == untouched


def test_description_data_keys_close_known_matches_after_all_batches():
    source = native_image_schema()
    current = copy.deepcopy(source)
    person = "Иван Петров"
    prefix = source["description"] + " Details: "
    current["description"] = prefix + json.dumps({person: {"contact": person}})
    async def later_value_batch(texts, state, **kwargs):
        assert "json_key" in kwargs["source_kinds"]
        masked = [state.session.mask_known(text) for text in texts]
        state.session.token(person, "PER")
        return masked
    result, _, session = asyncio.run(replay(source, current, known={}, mask_batch=later_value_batch))
    marker = session.mask_known(person)
    assert json.loads(result["description"][len(prefix):]) == {marker: {"contact": marker}}


@pytest.mark.parametrize("catalog", ['{"name":1,"name":2}', '{"name":1,"\\u006eame":2}'])
def test_description_duplicate_decoded_keys_fail_without_partial_result(catalog):
    source = native_image_schema()
    current = copy.deepcopy(source)
    current["description"] += " Details: " + catalog
    untouched = copy.deepcopy(current)
    with pytest.raises(ContextUnavailable, match="Повторяющийся ключ"):
        asyncio.run(replay(source, current))
    assert current == untouched


def test_description_masked_key_collision_fails_without_partial_result():
    source = native_image_schema()
    current = copy.deepcopy(source)
    current["description"] += ' Details: {"first":{"left":1,"right":2},"last":"ordinary"}'
    untouched = copy.deepcopy(current)
    async def aliases(texts, state, **kwargs):
        marker = state.session.token("left", "PER")
        return [marker if kind == "json_key" and text in {"left", "right"} else state.session.mask_known(text)
                for text, kind in zip(texts, kwargs["source_kinds"])]
    with pytest.raises(ContextUnavailable, match="ключи JSON совпали"):
        asyncio.run(replay(source, current, known={}, mask_batch=aliases))
    assert current == untouched


def test_description_lookalike_inside_default_does_not_rename_machine_keys():
    source = native_image_schema()
    current = copy.deepcopy(source)
    current["parameters"]["properties"]["selection"]["default"] = {"description": {"private-added-name": "ordinary"}}
    with pytest.raises(ContextUnavailable, match="машинном ключе"):
        asyncio.run(replay(source, current))


def test_description_key_marker_lookalike_keeps_source_literal_rules():
    foreign = Session(b"foreign-synthetic-source-secret", "other-actor", "other-root")
    marker = foreign.token("foreign private value", "PER")
    source = native_image_schema()
    current = copy.deepcopy(source)
    prefix = source["description"] + " Details: "
    current["description"] = prefix + json.dumps({marker: marker})
    async def prepare_source(texts, state, **kwargs):
        prepared = [text if index in kwargs["protocol"] else state.session.prepare(text)
                    for index, text in enumerate(texts)]
        return [state.session.mask_known(text) for text in prepared]
    result, _, session = asyncio.run(replay(source, current, known={}, mask_batch=prepare_source))
    payload = json.loads(result["description"][len(prefix):])
    key, value = next(iter(payload.items()))
    assert key == value and key != marker
    assert session.restore(key) == marker


def test_data_key_response_restore_preserves_escaping_order_and_source_literals():
    guard, _ = owners()
    session = Session(b"synthetic-data-key-response-secret", "actor", "root")
    original = 'quoted\\key\n' + '\u0418\u0432\u0430\u043d \u041f\u0435\u0442\u0440\u043e\u0432'
    marker = session.token(original, "PER")
    literal = session.prepare(marker)
    state = SimpleNamespace(restore=session.restore)
    payload = {"first": [{marker: {literal: marker}}, 7], "last": "ordinary"}
    result = json.loads(guard._restore_text(json.dumps(payload, ensure_ascii=True), state), object_pairs_hook=list)
    expected = {"first": [{original: {marker: original}}, 7], "last": "ordinary"}
    assert result == json.loads(json.dumps(expected), object_pairs_hook=list)


@pytest.mark.parametrize("case", ["foreign", "collision"])
def test_data_key_response_restore_refuses_foreign_markers_and_key_collisions(case):
    guard, _ = owners()
    session = Session(b"synthetic-data-key-response-secret", "actor", "root")
    original = "private key"
    marker = session.token(original, "ORG")
    if case == "foreign":
        foreign = Session(b"foreign-data-key-response-secret", "other", "elsewhere")
        payload = {foreign.token(original, "ORG"): "ordinary"}
    else:
        payload = {original: 1, marker: 2}
    with pytest.raises(ContextUnavailable):
        guard._restore_text(json.dumps(payload), SimpleNamespace(restore=session.restore))

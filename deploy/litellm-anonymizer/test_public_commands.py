"""Actual schema consumer/Session boundary without loading an HTTP/model client."""
import ast
import copy
import hashlib
import json
from pathlib import Path
import re
from types import SimpleNamespace

import pytest

from anonymizer_context import ContextUnavailable, MARKER, MARKER_LIKE, Session


def owners():
    source = Path(__file__).with_name("guardrail.py")
    tree = ast.parse(source.read_text(encoding="utf-8"))
    functions = {"_get", "_set", "_json_text_parts"}
    methods = {"_public_command_values", "_argument_strings", "_strings", "_arguments", "_record_protocol", "_office_arguments"}
    nodes = []
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name in functions:
            nodes.append(node)
        elif isinstance(node, ast.ClassDef) and node.name == "CorporateAnonymizer":
            node.body = [item for item in node.body if getattr(item, "name", None) in methods]
            nodes.append(node)
    namespace = dict(globals(), CustomGuardrail=object)
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(source), "exec"), namespace)
    path = source.parent.parent / "openwebui-budgets/provenance.py"
    nodes = [node for node in ast.parse(path.read_text(encoding="utf-8")).body
             if isinstance(node, ast.FunctionDef) and node.name in {
                 "tool_schema_digest", "execution_arguments_digest", "_check"}
             or isinstance(node, ast.ClassDef) and node.name == "ProtocolError"]
    contract = {"hashlib": hashlib, "json": json}
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), "exec"), contract)
    protocol = SimpleNamespace(**contract)
    return namespace["CorporateAnonymizer"](), protocol


def bound_state(protocol):
    verb = {"type": "string", "enum": ["raw-set", "set"]}
    item = {"$id": "urn:officecli:1.0.152:batch:item", "type": "object",
            "properties": {"command": copy.deepcopy(verb), "op": copy.deepcopy(verb)}}
    schema = {"name": "apply_office_batch", "parameters": {"type": "object", "properties": {
        "commands": {"type": "array", "items": item}}}}
    producer = {"call_id": "producer", "model": "test", "chat_id": "root", "message_id": "answer"}
    session = Session(b"synthetic-public-command-secret-at-least32", "actor", "root")
    session.token("raw-set", "ORG")
    session.token("RAW-SET", "PER")
    session.token("/body", "ORG")
    session.token("Иванов", "PER")
    state = SimpleNamespace(session=session, saved_receipt=True, checkpoint_producer=producer,
        protocol_calls={}, tool_schemas={"apply_office_batch": schema}, scope={
            "schema_roles": {"apply_office_batch": {"name": True, "public_schema": True,
                "schema_digest": protocol.tool_schema_digest(schema)}},
            "operations": {"apply_office_batch": {"operation": "office_finalize_docx"}}},
        auth_owner=SimpleNamespace(anonymizer_tool_digest=protocol.tool_schema_digest,
            anonymizer_arguments_digest=protocol.execution_arguments_digest))
    return state


@pytest.mark.parametrize("field,value", [("command", "raw-set"), ("op", "RAW-SET")])
def test_only_bound_native_command_positions_survive_restore_record_and_request_projection(field, value):
    guard, protocol = owners()
    state = bound_state(protocol)
    person = state.session.token("Иванов", "PER")
    arguments = {"commands": [{field: value, "xml": person}]}
    raw = json.dumps(arguments, ensure_ascii=False)
    assert json.loads(guard._arguments(raw, state, name="apply_office_batch")) == arguments
    guard._record_protocol(state, "call", "apply_office_batch", raw)
    assert state.session.replay_arguments("call", "apply_office_batch", raw) == raw
    slots = []
    guard._argument_strings([arguments], slots, state, "apply_office_batch", [], [])
    assert not any(slot[0] is arguments["commands"][0] and slot[1] == field for slot in slots)
    assert any(slot[1] == "xml" and slot[2] == person for slot in slots)


@pytest.mark.parametrize("dynamic", ["xml", "text", "path"])
def test_public_verb_never_grants_other_values(dynamic):
    guard, protocol = owners()
    state = bound_state(protocol)
    raw = json.dumps({"commands": [{"command": "raw-set", dynamic: "Иванов"}]})
    with pytest.raises(ContextUnavailable, match="исходное"):
        guard._record_protocol(state, "call", "apply_office_batch", raw)
    assert not state.session.raw_calls and not state.protocol_calls
    value = {"commands": [{"command": "raw-set", dynamic: "Иванов"}]}
    slots = []
    guard._argument_strings([value], slots, state, "apply_office_batch", [], [])
    assert any(slot[1] == dynamic and slot[2] == "Иванов" for slot in slots)


def test_untrusted_schema_or_missing_producer_grants_nothing_and_drift_fails_closed():
    guard, protocol = owners()
    for field in ("public_schema", "name", "producer"):
        state = bound_state(protocol)
        if field == "producer":
            state.checkpoint_producer = None
        else:
            state.scope["schema_roles"]["apply_office_batch"][field] = False
        assert guard._public_command_values({"commands": [{"command": "raw-set"}]}, state, "apply_office_batch") == {}
        assert guard._public_command_values({"commands": [{"command": "raw-set"}]}, state, "foreign_tool") == {}
    state = bound_state(protocol)
    state.tool_schemas["apply_office_batch"]["parameters"]["properties"]["commands"]["items"]["properties"]["command"]["enum"].append("Иванов")
    with pytest.raises(ContextUnavailable, match="Схема"):
        guard._public_command_values({"commands": [{"command": "Иванов"}]}, state, "apply_office_batch")


@pytest.mark.parametrize("verb", ["unknown", "Иванов", "[[ORG:7:AAAAAAAAAAAAA]]", 13])
def test_unknown_or_masked_command_cannot_acquire_a_protocol_binding(verb):
    guard, protocol = owners()
    state = bound_state(protocol)
    with pytest.raises(ContextUnavailable, match="Команда"):
        guard._record_protocol(state, "call", "apply_office_batch",
                               json.dumps({"commands": [{"command": verb}]}))
    assert not state.session.raw_calls and not state.protocol_calls


def test_schema_path_constants_and_same_word_in_source_json_stay_dynamic():
    guard, protocol = owners()
    state = bound_state(protocol)
    item = state.tool_schemas["apply_office_batch"]["parameters"]["properties"]["commands"]["items"]
    item["properties"]["path"] = {"type": "string", "const": "/body"}
    state.scope["schema_roles"]["apply_office_batch"]["schema_digest"] = protocol.tool_schema_digest(state.tool_schemas["apply_office_batch"])
    raw = json.dumps({"commands": [{"command": "raw-set", "path": "/body"}]})
    with pytest.raises(ContextUnavailable, match="исходное"):
        guard._record_protocol(state, "call", "apply_office_batch", raw)
    slots = []
    value = {"commands": [{"command": "raw-set"}]}
    guard._strings([value], 0, slots, json_context=True)
    assert any(slot[1] == "command" and slot[2] == "raw-set" for slot in slots)


def test_existing_typed_word_find_replace_survives_union_without_granting_its_text_values():
    guard, protocol = owners()
    state = bound_state(protocol)
    state.session = Session(b"synthetic-typed-word-secret-at-least32", "actor", "root")
    state.session.token("set", "ORG")
    person = state.session.token("Иванов", "PER")
    parameters = state.tool_schemas["apply_office_batch"]["parameters"]
    batch = parameters["properties"]["commands"]["items"]
    word = {"$id": "urn:officecli:1.0.152:word:set:body:find-replace",
            "type": "object", "properties": {
                "command": {"type": "string", "const": "set", "enum": ["set"]},
                "path": {"type": "string", "const": "/body", "enum": ["/body"]},
                "props": {"type": "object", "properties": {
                    "find": {"type": "string"}, "replace": {"type": "string"}},
                    "required": ["find", "replace"], "additionalProperties": True}},
            "required": ["command", "path", "props"], "additionalProperties": True}
    parameters["properties"]["commands"]["items"] = {"anyOf": [word, batch]}
    state.scope["schema_roles"]["apply_office_batch"]["schema_digest"] = protocol.tool_schema_digest(
        state.tool_schemas["apply_office_batch"])
    arguments = {"commands": [{"command": "set", "path": "/body",
                              "props": {"find": person, "replace": person}}]}
    raw = json.dumps(arguments, ensure_ascii=False)
    served = guard._arguments(raw, state, name="apply_office_batch")
    assert json.loads(served) == arguments
    guard._record_protocol(state, "typed", "apply_office_batch", raw)
    assert state.session.replay_arguments("typed", "apply_office_batch", served) == raw
    state.restore = state.session.restore
    state.scope["operations"]["apply_office_batch"]["files"] = {"masked-file": "a" * 64}
    final = {**arguments, "file_id": "masked-file", "expected_source_sha256": "a" * 64,
             "anonymizer_finalize": True, "output_name": "final.docx"}
    final_raw = json.dumps(final, ensure_ascii=False)
    final_served = guard._arguments(final_raw, state, name="apply_office_batch")
    restored = json.loads(final_served)["commands"][0]
    assert restored == {"command": "set", "path": "/body",
                        "props": {"find": person, "replace": "Иванов"}}
    guard._record_protocol(state, "typed-final", "apply_office_batch", final_raw)
    assert state.session.replay_arguments("typed-final", "apply_office_batch", final_served) == final_raw
    # The same formal Word shape grants no authority to source find/replace data.
    for field in ("find", "replace"):
        private = copy.deepcopy(arguments)
        private["commands"][0]["props"][field] = "Иванов"
        with pytest.raises(ContextUnavailable, match="исходное"):
            guard._record_protocol(state, "private", "apply_office_batch", json.dumps(private))
    assert set(state.protocol_calls) == {"typed", "typed-final"}

"""Actual schema consumer/Session boundary without loading an HTTP/model client."""
import ast
import copy
import hashlib
import json
from pathlib import Path
import re
from urllib.parse import urlsplit
from types import SimpleNamespace

import pytest

from anonymizer_context import ContextUnavailable, MARKER, MARKER_LIKE, Session


def owners(*, extra_functions=(), extra_methods=(), extra_classes=(), source_path=None):
    source = Path(source_path) if source_path is not None else Path(__file__).with_name("guardrail.py")
    tree = ast.parse(source.read_text(encoding="utf-8"))
    functions = {"_get", "_set", "_json_text_parts", "_native_schema_data_fields"} | set(extra_functions)
    methods = {"_public_command_values", "_argument_strings", "_strings", "_arguments", "_catalog_arguments", "_record_protocol", "_office_arguments", "_native_url_allowed", "_delegate_text_fields", "_restore_text"} | set(extra_methods)
    nodes = []
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name in functions:
            nodes.append(node)
        elif isinstance(node, ast.Assign) and any(getattr(target, "id", None) == "_DOCX_FORMTEXT_LOCK_COMMAND"
                                                for target in node.targets):
            nodes.append(node)
        elif isinstance(node, ast.ClassDef) and node.name == "CorporateAnonymizer":
            node.body = [item for item in node.body if getattr(item, "name", None) in methods]
            nodes.append(node)
        elif isinstance(node, ast.ClassDef) and node.name in extra_classes:
            nodes.append(node)
    namespace = dict(globals(), CustomGuardrail=object)
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(source), "exec"), namespace)
    path = Path(__file__).parents[1] / "openwebui-budgets/provenance.py"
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
    item = {"type": "object",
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


def catalog_state(*, api="chat", source=None, current=None):
    from test_schema_data_references import projected
    guard, protocol = owners(extra_classes={"_RequestState"})
    source = source or {"name": "native_pick", "description": "Native selection", "parameters": {
        "type": "object", "properties": {"choice": {"type": "string"}, "note": {"type": "string"}},
        "required": ["choice"], "additionalProperties": False}}
    if current is None:
        current = copy.deepcopy(source)
        current["parameters"]["properties"]["choice"]["enum"] = ["safe", "Иван Петров"]
    tool = ({"type": "function", "function": current} if api == "chat" else
            {"type": "function", "strict": current.get("strict", False), **current})
    role = {"name": True, "public_schema": True, "schema_digest": protocol.tool_schema_digest(tool),
        "schema_data": projected(source, current)}
    session = Session(b"synthetic-current-catalog-secret-at-least32", "actor", "root")
    scope = {"category": "personal", "root_chat_id": "root", "chat_id": "root", "message_id": "answer",
        "call_id": "producer", "model": "test", "saved_checkpoint": True,
        "schema_roles": {current["name"]: role}, "operations": {}}
    state_type = guard._arguments.__globals__["_RequestState"]
    state = state_type(session, scope, None, SimpleNamespace(), auth_owner=SimpleNamespace(
        anonymizer_tool_digest=protocol.tool_schema_digest, anonymizer_arguments_digest=protocol.execution_arguments_digest))
    state.tool_schemas[current["name"]] = tool
    return guard, protocol, state, current


@pytest.mark.parametrize("api", ["chat", "responses"])
def test_current_catalog_restores_only_selection_and_keeps_saved_replay_masked(api):
    guard, _, state, current = catalog_state(api=api)
    marker = state.token("Иван Петров", "PER")
    raw = json.dumps({"choice": marker, "note": marker}, ensure_ascii=False)
    assert guard._public_command_values({"choice": "Иван Петров"}, state, current["name"]) == {}
    guard._record_protocol(state, "selected", current["name"], raw)
    served = json.loads(guard._arguments(raw, state, name=current["name"]))
    assert served == {"choice": "Иван Петров", "note": marker}
    assert state.session.replay_arguments("selected", current["name"], raw) == raw
    state.scope["protocol_calls"] = state.protocol_calls
    slots = []
    guard._argument_strings([served], slots, state, current["name"], [], [], call_id="selected")
    for container, key, text, protected, _, _ in slots:
        if not protected:
            container[key] = state.session.mask_known(text)
    assert served == {"choice": marker, "note": marker}


@pytest.mark.parametrize("schema_type,allowed", [(None, True), (["string", "null"], True), ("number", False)],
    ids=["enum-without-type", "nullable-string", "contradictory-number"])
def test_catalog_string_selection_uses_complete_schema_type_constraints(schema_type, allowed):
    source = {"name": "native_pick", "description": "Native selection", "parameters": {"type": "object",
        "properties": {"choice": {}}, "required": ["choice"], "additionalProperties": False}}
    if schema_type is not None:
        source["parameters"]["properties"]["choice"]["type"] = schema_type
    current = copy.deepcopy(source)
    current["parameters"]["properties"]["choice"]["enum"] = ["Иван Петров"]
    guard, _, state, _ = catalog_state(source=source, current=current)
    marker = state.token("Иван Петров", "PER")
    raw = json.dumps({"choice": marker})
    if allowed:
        assert json.loads(guard._arguments(raw, state, name=current["name"])) == {"choice": "Иван Петров"}
    else:
        with pytest.raises(ContextUnavailable, match="полной схеме"):
            guard._arguments(raw, state, name=current["name"])


@pytest.mark.parametrize("case", ["obsolete", "composed", "foreign", "neighbor", "partial", "changed_schema", "wrong_type"])
def test_catalog_selector_rejects_unproven_choices_and_context(case):
    guard, _, state, current = catalog_state()
    marker = state.token("Иван Петров", "PER")
    if case == "obsolete":
        marker = state.token("Мария Сидорова", "PER")
    elif case == "composed":
        marker = "extra " + marker
    elif case in {"foreign", "neighbor"}:
        secret = b"foreign-synthetic-secret" if case == "foreign" else b"synthetic-current-catalog-secret-at-least32"
        marker = Session(secret, "actor", "other-root").token("Иван Петров", "PER")
    elif case == "partial":
        marker = marker[:-1]
    elif case == "changed_schema":
        current["parameters"]["properties"]["choice"]["enum"] = ["other"]
    elif case == "wrong_type":
        current["parameters"]["properties"]["choice"]["type"] = "integer"
        state.scope["schema_roles"][current["name"]]["schema_digest"] = state.auth_owner.anonymizer_tool_digest(
            state.tool_schemas[current["name"]])
    with pytest.raises(ContextUnavailable):
        guard._arguments(json.dumps({"choice": marker}), state, name=current["name"])


def test_catalog_restore_preserves_full_path_and_complete_schema_constraints():
    source = {"name": "nested_native", "description": "Nested selection", "parameters": {"type": "object",
        "properties": {"selected": {"type": "object", "properties": {"id": {"type": "string"}}, "required": ["id"]},
            "other": {"type": "object"}}, "required": ["selected"], "additionalProperties": False}}
    current = copy.deepcopy(source)
    current["parameters"]["properties"]["selected"]["properties"]["id"]["enum"] = ["Иван Петров"]
    guard, _, state, _ = catalog_state(source=source, current=current)
    marker = state.token("Иван Петров", "PER")
    args = {"selected": {"id": marker}, "other": {"id": marker}}
    assert json.loads(guard._arguments(json.dumps(args), state, name=current["name"])) == {
        "selected": {"id": "Иван Петров"}, "other": {"id": marker}}
    with pytest.raises(ContextUnavailable, match="полной схеме"):
        guard._arguments(json.dumps({**args, "undeclared": "ordinary"}), state, name=current["name"])


def test_catalog_does_not_union_choices_from_inapplicable_schema_branches():
    source = {"name": "conditional_native", "description": "Conditional selection", "parameters": {
        "type": "object", "properties": {"choice": {"type": "string"}, "kind": {"type": "string"}},
        "required": ["choice", "kind"], "additionalProperties": False}}
    current = copy.deepcopy(source)
    current["parameters"]["oneOf"] = [
        {"properties": {"kind": {"const": "first"}, "choice": {"type": "string", "enum": ["Иван Петров"]}}},
        {"properties": {"kind": {"const": "second"}, "choice": {"type": "string", "enum": ["other"]}}}]
    guard, _, state, _ = catalog_state(source=source, current=current)
    marker = state.token("Иван Петров", "PER")
    # Branch-local enum alone supplies no general disclosure authority.
    assert json.loads(guard._arguments(json.dumps({"choice": marker, "kind": "second"}), state,
        name=current["name"]))["choice"] == marker
    # A direct enum still has to satisfy every applicable root constraint.
    current["parameters"]["properties"]["choice"]["enum"] = ["Иван Петров"]
    guard, _, state, _ = catalog_state(source=source, current=current)
    marker = state.token("Иван Петров", "PER")
    with pytest.raises(ContextUnavailable, match="полной схеме"):
        guard._arguments(json.dumps({"choice": marker, "kind": "second"}), state, name=current["name"])


def test_catalog_restore_keeps_delegate_text_and_research_url_semantics():
    source = {"name": "delegate_task", "description": "Native delegate", "parameters": {"type": "object",
        "properties": {"task": {"type": "string"}, "context": {"type": "string"}, "model_id": {"type": "string"}},
        "required": ["task"], "additionalProperties": False}}
    current = copy.deepcopy(source)
    current["parameters"]["properties"]["model_id"]["enum"] = ["Иван Петров"]
    guard, _, state, _ = catalog_state(source=source, current=current)
    state.scope["operations"][current["name"]] = {"operation": "delegate", "tool_id": "builtin:delegate_task"}
    marker = state.token("Иван Петров", "PER")
    args = {"task": "inspect " + marker, "context": "complete context " + marker, "model_id": marker}
    assert json.loads(guard._arguments(json.dumps(args), state, name=current["name"])) == {
        "task": "inspect Иван Петров", "context": "complete context Иван Петров", "model_id": "Иван Петров"}
    state.scope["operations"][current["name"]] = {"operation": "research_fetch"}
    with pytest.raises(ContextUnavailable, match="URL"):
        guard._arguments(json.dumps({"url": marker}), state, name=current["name"])


def test_catalog_selector_requires_current_signed_native_scope():
    guard, _, state, current = catalog_state()
    marker = state.token("Иван Петров", "PER")
    state.scope["schema_roles"].clear()
    assert json.loads(guard._arguments(json.dumps({"choice": marker}), state, name=current["name"])) == {"choice": marker}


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
    state.scope["protocol_calls"] = state.protocol_calls
    guard._argument_strings([arguments], slots, state, "apply_office_batch", [], [], call_id="call")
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


def test_schema_literals_keep_their_native_position_and_unknown_values_stay_dynamic():
    guard, protocol = owners()
    state = bound_state(protocol)
    item = state.tool_schemas["apply_office_batch"]["parameters"]["properties"]["commands"]["items"]
    item["properties"]["path"] = {"type": "string", "const": "/body"}
    state.scope["schema_roles"]["apply_office_batch"]["schema_digest"] = protocol.tool_schema_digest(state.tool_schemas["apply_office_batch"])
    value = {"commands": [{"command": "raw-set", "path": "/body", "text": "Ivanov"}]}
    literals = guard._public_command_values(value, state, "apply_office_batch")
    assert literals == {("commands", 0, "command"): "raw-set", ("commands", 0, "path"): "/body"}
    unknown = {"commands": [{"command": "unknown", "path": "dynamic path"}]}
    assert guard._public_command_values(unknown, state, "apply_office_batch") == {}
    slots = []
    guard._argument_strings([unknown], slots, state, "apply_office_batch", [], [])
    assert any(slot[1] == "command" and slot[2] == "unknown" for slot in slots)
    slots = []
    guard._strings([value], 0, slots, json_context=True)
    assert any(slot[1] == "command" and slot[2] == "raw-set" for slot in slots)


def test_runtime_enum_never_grants_public_literal_or_bypasses_argument_restore():
    guard, protocol = owners()
    state = bound_state(protocol)
    schema = state.tool_schemas.pop("apply_office_batch")
    schema["name"] = "delegate_task"
    state.tool_schemas["delegate_task"] = schema
    state.scope["schema_roles"]["delegate_task"] = state.scope["schema_roles"].pop("apply_office_batch")
    state.scope["operations"] = {"delegate_task": {"operation": "delegate", "tool_id": "builtin:delegate_task"}}
    state.restore = state.session.restore
    # The native resolver inserted this runtime value into a formerly static
    # parameter. Its source position, not a PII spelling, removes public trust.
    schema["parameters"]["properties"]["model_id"] = {"type": "string", "enum": ["Иванов"]}
    role = state.scope["schema_roles"]["delegate_task"]
    role.update(schema_digest=protocol.tool_schema_digest(schema), schema_data=[{
        "path": ["parameters", "properties"], "static_keys": ["commands"]}])
    assert guard._public_command_values({"model_id": "Иванов"}, state, "delegate_task") == {}
    marker = state.session.token("Иванов", "PER")
    raw = json.dumps({"task": "ordinary", "model_id": marker}, ensure_ascii=False)
    restored = {"task": "ordinary", "model_id": "Иванов"}
    assert json.loads(guard._arguments(raw, state, name="delegate_task")) == restored
    guard._record_protocol(state, "dynamic-model", "delegate_task", raw)
    assert state.session.replay_arguments("dynamic-model", "delegate_task", json.dumps(restored, ensure_ascii=False)) == raw
    unknown = state.session.token("foreign-model", "ORG")
    with pytest.raises(ContextUnavailable, match="каталоге"):
        guard._arguments(json.dumps({"task": "ordinary", "model_id": unknown}), state, name="delegate_task")


def test_existing_typed_word_find_replace_survives_union_without_granting_its_text_values():
    guard, protocol = owners()
    state = bound_state(protocol)
    state.session = Session(b"synthetic-typed-word-secret-at-least32", "actor", "root")
    state.session.token("set", "ORG")
    person = state.session.token("Иванов", "PER")
    parameters = state.tool_schemas["apply_office_batch"]["parameters"]
    batch = {"type": "object", "additionalProperties": True}
    word = {"type": "object", "properties": {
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



@pytest.mark.parametrize("command_model", ["WordFormFieldTextCommand", "WordFormFieldValueRefCommand"])
def test_native_formfield_selector_is_control_only_in_the_valid_signed_http_command(command_model):
    from typing import Literal
    from pydantic import BaseModel, ConfigDict, Field, StrictStr

    # Consume the HTTP owner's actual DTO, not a second selector definition.
    source = Path(__file__).parents[2] / "services/officecli-openapi-proof/officecli_openapi_proof/app.py"
    nodes = [node for node in ast.parse(source.read_text(encoding="utf-8")).body
             if isinstance(node, ast.ClassDef) and node.name in {
                 "WordFormFieldTextProps", "WordFormFieldTextCommand", "WordFormFieldValueRefCommand"}]
    namespace = dict(BaseModel=BaseModel, ConfigDict=ConfigDict, Field=Field, StrictStr=StrictStr, Literal=Literal)
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(source), "exec"), namespace)
    schema = namespace[command_model].model_json_schema()
    guard, protocol = owners()
    state = bound_state(protocol)
    native = state.tool_schemas["apply_office_batch"]
    native["parameters"]["properties"]["commands"]["items"] = {"anyOf": [schema, {"type": "object"}]}
    role = state.scope["schema_roles"]["apply_office_batch"]
    role["schema_digest"] = protocol.tool_schema_digest(native)
    person = state.session.token("Иванов", "PER")
    reference = command_model == "WordFormFieldValueRefCommand"
    value = {"commands": [{"command": "set", "path": path,
                          **({"value_ref": source} if reference else {"props": {"text": person}})}
                          for path, source in (("/formfield[38]", "/formfield[11]"),
                                               ("/formfield[71]", "/formfield[36]"))]}
    # Reproduce the actual old checkpoint: NER captured selector prefixes
    # without their closing bracket and also an unrelated numeric value.
    for path in ("/formfield[38]", "/formfield[11]", "/formfield[36]"):
        state.session.token(path[:-1], "ORG")
    state.session.token("71", "CREDIT_CARD")
    encoded = json.dumps(value)
    assert json.loads(guard._arguments(encoded, state, name="apply_office_batch")) == value
    guard._record_protocol(state, "field-call", "apply_office_batch", encoded)
    assert state.session.replay_arguments("field-call", "apply_office_batch", encoded) == encoded
    slots = []
    state.scope["protocol_calls"] = state.protocol_calls
    guard._argument_strings([value], slots, state, "apply_office_batch", [], [], call_id="field-call")
    assert not any(slot[1] == "path" for slot in slots)
    if reference:
        assert not any(slot[1] == "value_ref" for slot in slots)
    else:
        assert any(slot[1] == "text" and slot[2] == person for slot in slots)
    checkpoint = state.session.checkpoint(state.checkpoint_producer)
    cold = Session(b"synthetic-public-command-secret-at-least32", "actor", "root")
    sources = cold.import_checkpoint(checkpoint, state.checkpoint_producer)
    replay = json.loads(cold.replay_arguments("field-call", "apply_office_batch", encoded, sources=sources))
    cold_state = copy.copy(state)
    cold_state.session = cold
    slots = []
    guard._argument_strings([replay], slots, cold_state, "apply_office_batch", [], [], call_id="field-call")
    for container, key, text, _, _, kind in slots:
        if kind == "text":
            container[key] = cold.mask_known(text)
    assert replay == value
    ordinary_text = {"commands": [{"command": "set", "path": "/formfield[38]",
                                    "props": {"text": "/formfield[11]"}}]}
    masked = json.loads(guard._arguments(json.dumps(ordinary_text), state, name="apply_office_batch"))
    assert masked["commands"][0]["props"]["text"] == "/formfield[11]"
    # A confirmed private literal at the same boundary still requires masking.
    state.session.token("/formfield[11", "PERSON")
    masked = json.loads(guard._arguments(json.dumps(ordinary_text), state, name="apply_office_batch"))
    assert masked["commands"][0]["props"]["text"] != "/formfield[11]"
    assert json.loads(guard._arguments(encoded, state, name="apply_office_batch")) == value
    for path in ("/body/p[1]", "/formfield[0]", "/formfield[01]", "/formfield[11]/Иванов"):
        state.session.token(path, "ORG")
        changed = copy.deepcopy(value); changed["commands"][0]["path"] = path
        assert ("commands", 0, "path") not in guard._public_command_values(changed, state, "apply_office_batch")
    for field in ("public_schema", "name"):
        role[field] = False
        assert guard._public_command_values(value, state, "apply_office_batch") == {}
        role[field] = True
    if reference:
        private = copy.deepcopy(value); private["commands"][0]["value_ref"] = person
        assert ("commands", 0, "value_ref") not in guard._public_command_values(private, state, "apply_office_batch")
    else:
        private = copy.deepcopy(value); private["commands"][0]["props"]["text"] = "Иванов"
        with pytest.raises(ContextUnavailable, match="исходное"):
            guard._record_protocol(state, "private-field", "apply_office_batch", json.dumps(private))
    changed = copy.deepcopy(value)
    if reference:
        changed["commands"][0]["props"] = {"text": person}
    else:
        changed["commands"][0]["props"]["extra"] = person
    assert ("commands", 0, "path") not in guard._public_command_values(changed, state, "apply_office_batch")
    state.checkpoint_producer = None
    assert guard._public_command_values(value, state, "apply_office_batch") == {}

def test_typed_docx_body_qname_only_preserves_data_and_saved_replay():
    guard, protocol = owners()
    state = bound_state(protocol)
    parameters = state.tool_schemas["apply_office_batch"]["parameters"]
    parameters["properties"].update({name: {} for name in (
        "file_id", "output_name", "expected_source_sha256", "anonymizer_finalize")})
    parameters["properties"]["commands"]["items"]["properties"].update({
        "part": {"enum": ["/document"]}, "action": {"enum": ["replace"]}, "xpath": {}, "xml": {}})
    role = state.scope["schema_roles"]["apply_office_batch"]
    role["schema_digest"] = protocol.tool_schema_digest(state.tool_schemas["apply_office_batch"])
    body = state.session.token("body", "ORG")
    person = state.session.token("Иванов", "PER")
    xml = '<w:t xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xml:space="preserve">' + person + body + '</w:t>'
    command = {"command": "raw-set", "part": "/document", "action": "replace",
               "xpath": "/w:document/w:" + body + "/w:p[1]/w:r[7]/w:t", "xml": xml}
    arguments = {"commands": [command]}
    raw = json.dumps(arguments, ensure_ascii=False)
    served = guard._arguments(raw, state, name="apply_office_batch")
    expected = copy.deepcopy(arguments)
    expected["commands"][0]["xpath"] = "/w:document/w:body/w:p[1]/w:r[7]/w:t"
    assert json.loads(served) == expected
    assert json.loads(served)["commands"][0]["xml"] == xml
    guard._record_protocol(state, "body-call", "apply_office_batch", raw)
    assert state.session.replay_arguments("body-call", "apply_office_batch", served) == raw
    cold = Session(b"synthetic-public-command-secret-at-least32", "actor", "root")
    sources = cold.import_checkpoint(state.session.checkpoint(state.checkpoint_producer), state.checkpoint_producer)
    assert cold.replay_arguments("body-call", "apply_office_batch", served, sources=sources) == raw
    changed = copy.deepcopy(expected); changed["commands"][0]["xpath"] = changed["commands"][0]["xpath"].replace("p[1]", "p[2]")
    with pytest.raises(ContextUnavailable, match="изменены"):
        state.session.replay_arguments("body-call", "apply_office_batch", json.dumps(changed))
    # Public structural spelling is allowed; the actual private person is not.
    assert json.loads(guard._arguments(json.dumps(expected), state, name="apply_office_batch")) == expected
    private = copy.deepcopy(expected)
    private["commands"][0]["xml"] = xml.replace(person, "Иванов")
    with pytest.raises(ContextUnavailable, match="исходное"):
        guard._record_protocol(state, "unqualified-raw", "apply_office_batch", json.dumps(private))
    for label in ("extra-command", "extra-root", "other-qname", "other-position", "marked-index"):
        bad = copy.deepcopy(arguments); item = bad["commands"][0]
        if label == "extra-command": item["extra"] = body
        elif label == "extra-root": bad["extra"] = body
        elif label == "other-qname": item["xpath"] = item["xpath"].replace(body, person)
        elif label == "other-position": item["xpath"] = "/w:" + body + "/w:body/w:p[1]/w:r[7]/w:t"
        else: item["xpath"] = item["xpath"].replace("p[1]", "p[" + body + "]")
        masked = json.loads(guard._arguments(json.dumps(bad), state, name="apply_office_batch"))
        assert body in json.dumps(masked), label
        assert masked["commands"][0]["xpath"] != expected["commands"][0]["xpath"], label
    role["public_schema"] = False
    assert body in json.loads(guard._arguments(raw, state, name="apply_office_batch"))["commands"][0]["xpath"]
    role["public_schema"] = True
    producer = state.checkpoint_producer; state.checkpoint_producer = None
    assert body in json.loads(guard._arguments(raw, state, name="apply_office_batch"))["commands"][0]["xpath"]
    state.checkpoint_producer = producer
    # The actual failing Word get has the same public root, not a raw XPath.
    read_name = "inspect_office_document"
    read_schema = {"name": read_name, "parameters": {"properties": {"file_id": {},
        "command_payload": {"properties": {"command": {"enum": ["get", "query"]}, "path": {}, "depth": {}}}}}}
    state.tool_schemas[read_name] = read_schema
    read_role = {"name": True, "public_schema": True, "schema_digest": protocol.tool_schema_digest(read_schema)}
    state.scope["schema_roles"][read_name] = read_role
    assert read_name not in state.scope["operations"]
    read = {"file_id": "masked-file", "command_payload": {"command": "get", "path": "/" + body + "/tbl[1]", "depth": 2}}
    expected_read = copy.deepcopy(read); expected_read["command_payload"]["path"] = "/body/tbl[1]"
    served_read = guard._arguments(json.dumps(read), state, name=read_name)
    assert json.loads(served_read) == expected_read
    guard._record_protocol(state, "read-call", read_name, json.dumps(read))
    assert state.session.replay_arguments("read-call", read_name, served_read) == json.dumps(read)
    for path in ("/" + body, "/" + body + "/p[3]/r[2]"):
        value = copy.deepcopy(read); value["command_payload"]["path"] = path
        assert json.loads(guard._arguments(json.dumps(value), state, name=read_name))["command_payload"]["path"] == path.replace(body, "body", 1)
    for path in ("/" + person + "/tbl[1]", "/" + body + "/tbl[" + person + "]", "/tbl[1]/" + body):
        value = copy.deepcopy(read); value["command_payload"]["path"] = path
        assert json.loads(guard._arguments(json.dumps(value), state, name=read_name)) == value
    for extra in ("root", "payload"):
        value = copy.deepcopy(read)
        (value if extra == "root" else value["command_payload"])["extra"] = body
        assert json.loads(guard._arguments(json.dumps(value), state, name=read_name)) == value
    for field in ("name", "public_schema"):
        read_role[field] = False
        assert json.loads(guard._arguments(json.dumps(read), state, name=read_name)) == read
        read_role[field] = True
    state.checkpoint_producer = None
    assert json.loads(guard._arguments(json.dumps(read), state, name=read_name)) == read
    state.checkpoint_producer = producer
    state.scope["operations"][read_name] = {"operation": "office_finalize_docx"}
    assert json.loads(guard._arguments(json.dumps(read), state, name=read_name)) == read
    del state.scope["operations"][read_name]
    path_field = read_schema["parameters"]["properties"]["command_payload"]["properties"].pop("path")
    read_role["schema_digest"] = protocol.tool_schema_digest(read_schema)
    assert json.loads(guard._arguments(json.dumps(read), state, name=read_name)) == read
    read_schema["parameters"]["properties"]["command_payload"]["properties"]["path"] = path_field
    read_role["schema_digest"] = protocol.tool_schema_digest(read_schema)
    bare = SimpleNamespace(scope={}, session=state.session)
    assert json.loads(guard._arguments(json.dumps({"text": person}), bare, name="other_tool")) == {"text": person}
    state.tool_schemas["other_tool"] = read_schema
    state.scope["schema_roles"]["other_tool"] = read_role
    assert json.loads(guard._arguments(json.dumps(read), state, name="other_tool")) == read
    lock = copy.deepcopy(guard._office_arguments.__globals__["_DOCX_FORMTEXT_LOCK_COMMAND"])
    masked_lock = {**lock, "xpath": lock["xpath"].replace("w:body/", "w:" + body + "/", 1)}
    state.scope["operations"]["apply_office_batch"]["files"] = {"masked-file": "a" * 64}
    final = {"file_id": "masked-file", "expected_source_sha256": "a" * 64,
             "anonymizer_finalize": True, "output_name": "final.docx", "commands": [masked_lock]}
    assert json.loads(guard._arguments(json.dumps(final), state, name="apply_office_batch"))["commands"] == [lock]
    for commands in ([masked_lock, command], [{**masked_lock, "xml": person}]):
        with pytest.raises(ContextUnavailable):
            guard._arguments(json.dumps({**final, "commands": commands}), state, name="apply_office_batch")

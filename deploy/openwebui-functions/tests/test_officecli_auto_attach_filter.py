from __future__ import annotations

import asyncio
import copy
import json
import importlib.util
import pytest
from pathlib import Path


SOURCE = Path(__file__).parents[1] / "officecli_auto_attach_filter.py"
SPEC = importlib.util.spec_from_file_location("officecli_auto_attach_filter", SOURCE)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def run_inlet(filter_instance, body, metadata):
    return asyncio.run(filter_instance.inlet(body, __metadata__=metadata))


def publication_body():
    url = "/api/v1/files/12345678-1234-1234-1234-123456789abc/content"
    text = f"[Download](sandbox:{url})"
    return {
        "id": "answer", "model": "gpt-6-sol",
        "messages": [{"id": "answer", "role": "assistant", "content": text, "output": [
            {"type": "function_call", "call_id": "publish", "name": "create_office_document", "status": "completed"},
            {"type": "function_call_output", "call_id": "publish", "status": "completed", "output": [
                {"type": "input_text", "text": json.dumps({
                    "result_file_id": "12345678-1234-1234-1234-123456789abc",
                    "result_file": {"id": "12345678-1234-1234-1234-123456789abc"},
                    "download_url": url,
                })},
            ]},
            {"type": "message", "role": "assistant", "content": [{"type": "output_text", "text": text}]},
        ]}],
    }


@pytest.mark.parametrize("tool_name", ["create_office_document", "publish_terminal_file"])
def test_outlet_repairs_proven_download_in_content_and_output_without_touching_receipt(tool_name):
    body = publication_body()
    output = body["messages"][0]["output"]
    output[0]["name"] = tool_name
    if tool_name == "publish_terminal_file":
        receipt = json.loads(output[1]["output"][0]["text"])
        receipt["status"] = "published"
        output[1]["output"][0]["text"] = json.dumps(receipt)
    evidence = copy.deepcopy(body["messages"][0]["output"][:2])
    instance = configured_filter()
    for _ in range(2):
        assert asyncio.run(instance.outlet(body)) is body
    message = body["messages"][0]
    expected = "[Download](/api/v1/files/12345678-1234-1234-1234-123456789abc/content)"
    assert message["content"] == expected
    assert message["output"][2]["content"][0]["text"] == expected
    assert message["output"][:2] == evidence


def test_outlet_does_not_treat_incomplete_terminal_publication_as_success():
    body = publication_body()
    body["messages"][0]["output"][0]["name"] = "publish_terminal_file"
    before = copy.deepcopy(body)
    asyncio.run(configured_filter().outlet(body))
    assert body == before


@pytest.mark.parametrize("mutation", ["unknown_tool", "failed", "foreign_call", "missing_call", "foreign_file", "foreign_url", "invalid_json", "wrong_turn", "user", "unlisted", "no_receipt"])
def test_outlet_does_not_invent_or_repair_unproven_downloads(mutation):
    body = publication_body()
    message = body["messages"][0]
    call, result, _ = message["output"]
    receipt = json.loads(result["output"][0]["text"])
    if mutation == "unknown_tool":
        call["name"] = "web_search"
    elif mutation == "failed":
        result["status"] = "failed"
    elif mutation == "foreign_call":
        result["call_id"] = "elsewhere"
    elif mutation == "missing_call":
        call.pop("call_id")
        result.pop("call_id")
    elif mutation == "foreign_file":
        receipt["result_file"]["id"] = "other"
    elif mutation == "foreign_url":
        receipt["download_url"] = "https://elsewhere.example/download"
    elif mutation == "wrong_turn":
        body["id"] = "other"
    elif mutation == "user":
        message["role"] = "user"
    elif mutation == "unlisted":
        body["model"] = "specialized-pipe"
    elif mutation == "no_receipt":
        result["output"] = []
    if result["output"]:
        result["output"][0]["text"] = "not JSON" if mutation == "invalid_json" else json.dumps(receipt)
    before = copy.deepcopy(body)
    asyncio.run(configured_filter().outlet(body))
    assert body == before


def test_outlet_scopes_to_current_message_and_preserves_unknown_links_and_auxiliary_tasks():
    body = publication_body()
    prior = copy.deepcopy(body["messages"][0])
    prior["id"] = "prior"
    body["messages"].insert(0, prior)
    unknown = " [Other](sandbox:/api/v1/files/unknown/content) [Web](https://example.com)"
    body["messages"][-1]["content"] += unknown
    before = copy.deepcopy(body)
    asyncio.run(configured_filter().outlet(body, __metadata__={"task": "title_generation"}))
    assert body == before
    asyncio.run(configured_filter().outlet(body))
    assert body["messages"][0] == before["messages"][0]
    assert body["messages"][-1]["content"].endswith(unknown)


def configured_filter():
    instance = MODULE.Filter()
    instance.valves = instance.Valves(
        target_model_ids=MODULE.DEFAULT_TARGET_MODEL_IDS,
    )
    return instance


@pytest.mark.parametrize("case", [
    "stopped", "running", "mismatched_report", "changed_source", "wrong_proof", "not_office", "final",
    "parent_failed", "parent_final", "parent_draft", "masked", "bound_file", "changed_draft",
    "parent_ordinary", "child_ordinary", "child_ordinary_unverified", "child_ordinary_with_draft",
])
def test_outlet_reports_verified_word_on_native_terminal_report(monkeypatch, case):
    import sys
    from types import SimpleNamespace

    body = publication_body()
    body.update(model="gpt-6-luna", chat_id="root")
    answer = body["messages"][0]
    card = {"type": "function_call", "call_id": "ask", "name": "ask_user", "status": "completed"}
    answer["output"] = [card, answer["output"][-1]]
    if case in {"parent_failed", "parent_final", "parent_draft", "parent_ordinary"}:
        call, output = publication_body()["messages"][0]["output"][:2]
        block = output["output"][0]
        publication = json.loads(block["text"])
        publication["result_file"]["filename"] = "parent.docx"
        if case == "parent_ordinary":
            call["name"] = "apply_office_batch"
            publication["ordinary_docx_ready"] = True
            answer["content"] = f'[Готовый Word]({publication["download_url"]})'
            answer["output"][-1]["content"][0]["text"] = answer["content"]
        elif case != "parent_draft":
            publication["anonymizer_stage"] = "final"
        if case == "parent_failed":
            output["status"] = "failed"
        block["text"] = json.dumps(publication)
        answer["output"][1:1] = [call, output]
    before = copy.deepcopy(body)
    metadata = {"chat_id": "root", "message_id": "answer", "tool_ids": ["server:officecli"]}
    source, draft = "original-file", "draft-file"
    arguments = {"file_id": source, "expected_source_sha256": "source-sha"}
    effect = {"source_file_id": source, "source_sha256": "source-sha",
              "result_file_id": draft, "result_sha256": "draft-sha",
              "result_file": {"id": draft, "filename": "draft.docx" if case != "not_office" else "draft.xlsx"}}
    if case in {"final", "masked"}:
        effect["anonymizer_stage"] = case
    if case in {"child_ordinary", "child_ordinary_unverified", "child_ordinary_with_draft"}:
        arguments["complete_ordinary_docx"] = True
        effect["result_file"]["filename"] = "ready.docx"
        effect.update(ordinary_docx_ready=True, download_url=f"/api/v1/files/{draft}/content")
    result = json.dumps(effect)
    child_branch = [
        {"id": "worker-turn", "role": "assistant", "output": [
            {"type": "function_call", "status": "completed", "call_id": "apply",
             "name": "apply_office_batch", "arguments": json.dumps(arguments)},
            {"type": "function_call_output", "status": "completed", "call_id": "apply",
             "output": [{"type": "input_text", "text": result}]},
        ]},
        {"id": "worker-terminal", "role": "assistant", "done": case != "running",
         "error": {"content": "Native tool continuation was stopped."}},
    ]
    if case == "child_ordinary_with_draft":
        previous = copy.deepcopy(child_branch[0])
        previous["id"] = "previous-turn"
        call, output = previous["output"]
        call["call_id"] = output["call_id"] = "previous-apply"
        call["arguments"] = json.dumps({"file_id": source, "expected_source_sha256": "source-sha"})
        previous_effect = {
            "source_file_id": source, "source_sha256": "source-sha",
            "result_file_id": "previous-file", "result_sha256": "previous-sha",
            "result_file": {"id": "previous-file", "filename": "previous.docx"},
        }
        output["output"][0]["text"] = json.dumps(previous_effect)
        child_branch.insert(0, previous)
    child_meta = {"internal": True, "type": "subagent", "mode": "background", "parent_chat_id": "root",
                  "parent_message_id": "delegated", "delegation_id": "delegation"}
    root_branch = [
        {"id": "delegated"},
        {"id": "short"},
        {"id": "report", "role": "user", "meta": {
            "internal": True, "type": "subagent", "subagent_chat_id": "child",
            "delegation_id": "different" if case == "mismatched_report" else "delegation",
        }},
        {"id": "answer", "done": True, "output": answer["output"]},
    ]
    actor = SimpleNamespace(id="employee")
    claim = {"root_chat_id": "root", "producer": {"chat_id": "root", "message_id": "answer"}}
    scope = {"user": actor, "secret": "test", "saved_checkpoint_required": True, "receipt": claim}
    request = SimpleNamespace(state=SimpleNamespace(_corp_anonymizer_native_producers={id(metadata): scope}))

    async def get_owned_chat(chat_id, user_id):
        assert user_id == actor.id
        if chat_id == "root":
            return SimpleNamespace(current_message_id="answer")
        assert chat_id == "child"
        return SimpleNamespace(current_message_id="worker-terminal", meta=child_meta)

    async def get_messages(chat_id):
        return root_branch if chat_id == "root" else child_branch

    def native_branch(messages, message_id):
        assert message_id == messages[-1]["id"]
        return messages

    async def read_history(pair, request_arg, user, chat_id, secret, *, checkpoints_enabled, metadata):
        assert (request_arg, user, chat_id, secret, checkpoints_enabled) == (request, actor, "root", "test", False)
        assert metadata["message_id"] == "answer"
        call = pair["messages"][0]["tool_calls"][0]
        assert call["id"] == pair["messages"][1]["tool_call_id"]
        if call["id"] == "previous-apply":
            assert case == "child_ordinary_with_draft"
            assert json.loads(pair["messages"][1]["content"]) == previous_effect
            return {"trusted_inputs": {"previous-apply": {
                "kind": "office_response", "file_id": "previous-file", "source_sha256": "previous-sha",
            }}}
        assert call["id"] == "apply"
        assert json.loads(call["function"]["arguments"]) == arguments and pair["messages"][1]["content"] == result
        proof = {"kind": "office_response", "file_id": draft, "source_sha256": "draft-sha"}
        if case in {"wrong_proof", "child_ordinary_unverified", "child_ordinary_with_draft"}:
            return {"trusted_inputs": {}}
        return {"trusted_inputs": {"apply": proof}}

    async def office_file(file_id, user, chat_id, secret, *, require_classified):
        assert (user, chat_id, secret, require_classified) == (actor, "root", "test", False)
        if file_id == source:
            return None, "changed-sha" if case == "changed_source" else "source-sha", None
        if file_id == "previous-file":
            assert case == "child_ordinary_with_draft"
            return None, "previous-sha", None
        assert file_id == draft
        binding = {"stage": "masked"} if case == "bound_file" else None
        return None, "changed-sha" if case == "changed_draft" else "draft-sha", binding

    for name, exports in {
        "open_webui.env": {"VERSION": "0.15.0"},
        "open_webui.models.chats": {"Chats": SimpleNamespace(get_chat_by_id_and_user_id=get_owned_chat,
                                                             get_messages_map_by_chat_id=get_messages)},
        "open_webui.utils.misc": {"get_message_list": native_branch},
        "employee_budget_anonymizer_native": {"native_history_context": read_history, "_office_file": office_file},
    }.items():
        monkeypatch.setitem(sys.modules, name, SimpleNamespace(**exports))

    instance = configured_filter()
    instance.valves.target_model_ids = ""
    asyncio.run(instance.outlet(body, __metadata__=metadata, __request__=request))
    if case in {"stopped", "parent_failed", "parent_draft"}:
        assert "остановилась с ошибкой" in answer["content"]
        assert "Итоговый документ не выпущен" in answer["content"]
        assert f"[сохранённую рабочую копию](/api/v1/files/{draft}/content)" in answer["content"]
        assert answer["output"][:-1] == before["messages"][0]["output"][:-1]
        assert answer["output"][-1]["content"][0]["text"] == answer["content"]
        assert child_branch[0]["output"][1]["output"][0]["text"] == result
    elif case == "child_ordinary":
        assert f"[Скачать готовый Word](/api/v1/files/{draft}/content)" in answer["content"]
        assert "Итоговый документ не выпущен" not in answer["content"]
        assert answer["output"][-1]["content"][0]["text"] == answer["content"]
    elif case == "child_ordinary_with_draft":
        assert "Готовую версию подтвердить не удалось" in answer["content"]
        assert "[сохранённую рабочую копию](/api/v1/files/previous-file/content)" in answer["content"]
        assert f"/api/v1/files/{draft}/content" not in answer["content"]
    elif case == "child_ordinary_unverified":
        assert "Готовую версию подтвердить не удалось" in answer["content"]
        assert "/api/v1/files/" not in answer["content"]
    elif case in {"wrong_proof", "changed_source", "masked", "bound_file", "changed_draft"}:
        assert "Итоговый документ не выпущен" in answer["content"]
        assert "/api/v1/files/" not in answer["content"]
    else:
        assert body == before


def native_metadata(task=None):
    metadata = {"params": {"function_calling": "native"}}
    if task is not None:
        metadata["task"] = task
    return metadata


def eligible_body():
    return {
        "model": "claude-opus-5",
        "tool_ids": ["server:other"],
        "messages": [
            {"role": "system", "content": "Keep this existing instruction."},
            {"role": "user", "content": "Update the attached proposal."},
        ],
    }


def test_eligible_native_model_adds_only_existing_tool_and_preserves_system_prompt():
    body = eligible_body()

    result = run_inlet(configured_filter(), body, native_metadata())

    assert result is body
    assert body["tool_ids"] == ["server:other", "server:officecli", *MODULE.CORPORATE_TOOL_IDS]
    assert body["messages"][0]["content"].startswith("Keep this existing instruction.")
    instruction = body["messages"][0]["content"]
    assert MODULE.OFFICECLI_INSTRUCTION_MARKER in instruction
    assert "load_officecli_skill" in instruction
    assert "get_officecli_help" in instruction
    assert body["messages"][-1] == eligible_body()["messages"][-1]



def test_office_instruction_follows_pinned_mode_instead_of_stale_valve(monkeypatch):
    import sys
    from types import SimpleNamespace

    instance = configured_filter()
    monkeypatch.setitem(sys.modules, "employee_budget_webui_model_binding",
                        SimpleNamespace(staff_anonymizer_mode=lambda: MODULE.os.environ["OWUI_ANONYMIZER_MODE"]))
    for mode in ("off", "on", "off", "on"):
        monkeypatch.setenv("OWUI_ANONYMIZER_MODE", mode)
        instance.valves.anonymizer_workflow = mode == "off"
        body = run_inlet(instance, eligible_body(), native_metadata())
        assert (MODULE.ANONYMIZER_OFFICE_MARKER in body["messages"][0]["content"]) == (mode == "on")


def test_repeated_inlet_is_idempotent():
    body = eligible_body()
    filter_instance = configured_filter()

    run_inlet(filter_instance, body, native_metadata())
    run_inlet(filter_instance, body, native_metadata())

    assert body["tool_ids"].count("server:officecli") == 1
    assert body["messages"][0]["content"].count(MODULE.OFFICECLI_INSTRUCTION_MARKER) == 1


def test_unlisted_models_are_unchanged():
    filter_instance = configured_filter()
    for body, metadata in (({**eligible_body(), "model": "office-documents"}, native_metadata()),):
        before = copy.deepcopy(body)

        run_inlet(filter_instance, body, metadata)

        assert body == before


def test_default_direct_model_catalog_includes_gemini_but_not_specialized_models():
    filter_instance = MODULE.Filter()

    gemini_body = {**eligible_body(), "model": "models/gemini-3.5-flash"}
    run_inlet(filter_instance, gemini_body, native_metadata())
    assert gemini_body["tool_ids"] == ["server:other", "server:officecli", *MODULE.CORPORATE_TOOL_IDS]
    assert MODULE.OFFICECLI_INSTRUCTION_MARKER in gemini_body["messages"][0]["content"]

    specialized_body = {**eligible_body(), "model": "office-documents"}
    before = copy.deepcopy(specialized_body)
    run_inlet(filter_instance, specialized_body, native_metadata())
    assert specialized_body == before


def test_default_catalog_covers_exactly_the_eleven_qualified_direct_models():
    expected = {
        "claude-opus-5",
        "claude-sonnet-4-6",
        "gpt-5.4-mini",
        "gpt-5.6-luna",
        "models/gemini-3.5-flash",
        "models/gemini-3.6-flash",
        "models/gemini-3.1-flash-lite",
        "models/gemini-3.5-flash-lite",
        "gpt-6-luna",
        "gpt-6-sol",
        "claude-opus-5-5",
    }

    assert MODULE._comma_separated_values(MODULE.DEFAULT_TARGET_MODEL_IDS) == expected


def test_ordinary_chat_without_function_calling_metadata_receives_officecli():
    body = eligible_body()

    run_inlet(configured_filter(), body, {"params": {}})

    assert body["tool_ids"] == ["server:other", "server:officecli", *MODULE.CORPORATE_TOOL_IDS]
    assert MODULE.OFFICECLI_INSTRUCTION_MARKER in body["messages"][0]["content"]


@pytest.mark.parametrize("prompt", ["Create a new document", "Continue from the last result_file_id"])
def test_workflow_activates_without_current_attachments_and_preserves_user_text(prompt):
    body = eligible_body()
    body["messages"][-1]["content"] = prompt
    user_before = copy.deepcopy(body["messages"][-1])
    metadata = native_metadata()

    run_inlet(configured_filter(), body, metadata)

    assert metadata["chat_context"]["mentioned_skill_ids"] == ["artifact-workflow"]
    assert body["messages"][-1] == user_before
    assert "skill_ids" not in body
    assert "terminal_id" not in body
    assert "terminal_file_transfer" not in body["tool_ids"]


def test_workflow_activation_preserves_native_context_and_is_idempotent():
    body = eligible_body()
    instance = configured_filter()
    instance.valves.artifact_workflow_skill_id = "configured-workflow"
    context = {"mentioned_skill_ids": ["another-skill"],
               "skill_versions": {"another-skill": "version-a", "configured-workflow": "version-b"},
               "messages": [{"role": "system", "content": "Existing context"}]}
    metadata = {"params": {}, "chat_context": context}
    versions = copy.deepcopy(context["skill_versions"])
    messages = copy.deepcopy(context["messages"])

    run_inlet(instance, body, metadata)
    run_inlet(instance, body, metadata)

    assert metadata["chat_context"] is context
    assert context["mentioned_skill_ids"] == ["another-skill", "configured-workflow"]
    assert context["skill_versions"] == versions
    assert context["messages"] == messages


@pytest.mark.parametrize("files", [[], [{"type": "file", "id": "word", "name": "form.docx"}]])
def test_empty_workflow_valve_preserves_context_without_activation(files):
    instance = configured_filter()
    instance.valves.artifact_workflow_skill_id = " "
    body = {**eligible_body(), "files": files}
    metadata = {"params": {}, "chat_context": {"mentioned_skill_ids": ["another-skill"],
                "skill_versions": {"another-skill": "version-a"}}}
    context_before = copy.deepcopy(metadata["chat_context"])

    run_inlet(instance, body, metadata)

    assert metadata["chat_context"] == context_before
    assert "skill_ids" not in body
    assert "server:officecli" in body["tool_ids"]


def test_task_and_caller_supplied_tools_are_unchanged():
    filter_instance = configured_filter()
    task_body = eligible_body()
    supplied_tools_body = {**eligible_body(), "tools": []}

    for body, metadata in (
        (task_body, native_metadata(task="title_generation")),
        (supplied_tools_body, native_metadata()),
    ):
        before = copy.deepcopy(body)
        metadata_before = copy.deepcopy(metadata)

        run_inlet(filter_instance, body, metadata)

        assert body == before
        assert metadata == metadata_before


def test_empty_valve_is_still_disabled():
    body = eligible_body()
    before = copy.deepcopy(body)

    filter_instance = MODULE.Filter()
    filter_instance.valves = filter_instance.Valves(target_model_ids="")
    run_inlet(filter_instance, body, native_metadata())

    assert body == before


def xlsx_files():
    return [
        {"type": "file", "id": "jan-id", "url": "jan-id", "name": "January.xlsx"},
        {"type": "file", "id": "feb-id", "url": "feb-id", "name": "February.xlsx"},
    ]


def test_multiple_xlsx_select_native_owner_before_tool_resolution():
    body = {**eligible_body(), "files": xlsx_files()}
    metadata = {"chat_id": "chat", "params": {"temperature": 0.2}}
    files_before = copy.deepcopy(body["files"])
    instance = configured_filter()
    run_inlet(instance, body, metadata)
    run_inlet(instance, body, metadata)
    assert metadata["params"] == {"temperature": 0.2, "function_calling": "native"}
    assert body["files"] == files_before
    assert body["tool_ids"].count("server:officecli") == 1
    assert body["tool_ids"].count("terminal_file_transfer") == 1
    assert body["skill_ids"] == ["artifact-workflow"]
    assert body["terminal_id"] == "office-linux"
    assert metadata["terminal_id"] == "office-linux"
    instruction = body["messages"][0]["content"]
    assert instruction.count(MODULE.OFFICECLI_INSTRUCTION_MARKER) == 1
    assert instruction == run_inlet(configured_filter(), eligible_body(), native_metadata())["messages"][0]["content"]


def test_single_duplicate_or_non_xlsx_references_use_native_without_multi_xlsx_guidance():
    for files in ([xlsx_files()[0]], [xlsx_files()[0]] * 2,
                  [xlsx_files()[0], {"type": "file", "id": "word", "name": "a.docx"}],
                  [{"type": "folder", "id": "a", "name": "a.xlsx"}, xlsx_files()[0]]):
        body = {**eligible_body(), "files": files}
        metadata = {"params": {}}
        run_inlet(configured_filter(), body, metadata)
        assert metadata["params"] == {"function_calling": "native"}
        assert MODULE.OFFICECLI_INSTRUCTION_MARKER in body["messages"][0]["content"]


def test_multiple_xlsx_do_not_override_task_explicit_tools_or_unqualified_model():
    for model, task, tools in (("claude-opus-5", "title_generation", None),
                                ("office-documents", None, None),
                                ("claude-opus-5", None, [])):
        body = {**eligible_body(), "model": model, "files": xlsx_files()}
        if tools is not None:
            body["tools"] = tools
        metadata = {"params": {}}
        if task:
            metadata["task"] = task
        before = copy.deepcopy(body)
        metadata_before = copy.deepcopy(metadata)
        run_inlet(configured_filter(), body, metadata)
        assert body == before
        assert metadata == metadata_before


def test_followup_with_files_retains_native_route_without_new_upload():
    body = {**eligible_body(), "files": xlsx_files()}
    body["messages"][-1]["content"] = "Recalculate the output using the same inputs."
    metadata = {"params": {}}
    run_inlet(configured_filter(), body, metadata)
    assert metadata["params"]["function_calling"] == "native"
    assert body["terminal_id"] == "office-linux"


def test_office_handoff_is_generic_and_preserves_explicit_terminal_and_selections():
    for name in ("book.XLSX", "letter.docx", "deck.pptx", "macros.xlsm"):
        body = {**eligible_body(), "files": [{"type": "file", "id": "source", "name": name}],
                "tool_ids": ["terminal_file_transfer"], "skill_ids": ["artifact-workflow"],
                "terminal_id": "user-selected"}
        metadata = {"params": {}}
        run_inlet(configured_filter(), body, metadata)
        assert body["tool_ids"] == ["terminal_file_transfer", "server:officecli", *MODULE.CORPORATE_TOOL_IDS]
        assert body["skill_ids"] == ["artifact-workflow"]
        assert body["terminal_id"] == "user-selected"
        assert "terminal_id" not in metadata


def test_non_office_chat_does_not_receive_terminal_capability():
    for files in ([], [{"type": "file", "id": "pdf", "name": "report.pdf"}],
                  [{"type": "folder", "id": "folder", "name": "book.xlsx"}]):
        body = {**eligible_body(), "files": files}
        metadata = {"params": {}}
        run_inlet(configured_filter(), body, metadata)
        assert body["tool_ids"] == ["server:other", "server:officecli", *MODULE.CORPORATE_TOOL_IDS]
        assert "skill_ids" not in body
        assert "terminal_id" not in body
        assert "terminal_id" not in metadata


def test_handoff_can_be_disabled_without_disabling_officecli():
    instance = configured_filter()
    instance.valves.terminal_transfer_tool_id = ""
    instance.valves.artifact_workflow_skill_id = ""
    instance.valves.default_terminal_id = ""
    body = {**eligible_body(), "files": xlsx_files()}
    run_inlet(instance, body, {"params": {}})
    assert body["tool_ids"] == ["server:other", "server:officecli", *MODULE.CORPORATE_TOOL_IDS]
    assert "skill_ids" not in body
    assert "terminal_id" not in body


def test_invalid_skill_contract_stops_before_any_mutation():
    body = {**eligible_body(), "files": xlsx_files(), "skill_ids": "not-a-list"}
    metadata = {"params": {}}
    before = copy.deepcopy(body)
    run_inlet(configured_filter(), body, metadata)
    assert body == before
    assert metadata == {"params": {}}


@pytest.mark.parametrize("model", ["gpt-5.6-luna", "gpt-6-luna", "gpt-6-sol"])
def test_provider_compatibility_is_explicit_and_does_not_silently_lower_requested_reasoning(model):
    instance = configured_filter()
    body = {**eligible_body(), "model": model, "files": xlsx_files()}
    run_inlet(instance, body, {"params": {}})
    assert body["reasoning_effort"] == "none"
    requested = {**eligible_body(), "model": model, "files": xlsx_files(), "reasoning_effort": "high"}
    with pytest.raises(ValueError, match="cannot combine reasoning"):
        run_inlet(instance, requested, {"params": {"reasoning_effort": "high"}})
    assert requested["reasoning_effort"] == "high"
    single = {**eligible_body(), "model": model, "files": [xlsx_files()[0]]}
    run_inlet(instance, single, {"params": {}})
    assert single["reasoning_effort"] == "none"


@pytest.mark.parametrize("model", MODULE.DEFAULT_TARGET_MODEL_IDS.split(","))
@pytest.mark.parametrize("files", [[], [{"type": "file", "id": "word", "name": "form.docx"}],
    [{"type": "file", "id": "deck", "name": "deck.pptx"}],
    [{"type": "file", "id": "word", "name": "form.docx"}, {"type": "file", "id": "deck", "name": "deck.pptx"}]])
def test_native_office_route_is_independent_of_format_and_attachment_count(model, files):
    instance = configured_filter()
    body = {**eligible_body(), "model": model, "files": copy.deepcopy(files)}
    metadata = {"params": {"temperature": 0.2, "function_calling": "default"}, "chat_id": "chat"}
    run_inlet(instance, body, metadata)
    assert metadata["params"] == {"temperature": 0.2, "function_calling": "native"}
    assert metadata["chat_id"] == "chat"
    assert metadata["chat_context"]["mentioned_skill_ids"] == ["artifact-workflow"]
    assert body["files"] == files
    if files:
        assert metadata["terminal_id"] == "office-linux"
        assert body["terminal_id"] == "office-linux"
        assert body["tool_ids"] == ["server:other", "server:officecli", *MODULE.CORPORATE_TOOL_IDS, "terminal_file_transfer"]
        assert body["skill_ids"] == ["artifact-workflow"]
    else:
        assert "terminal_id" not in metadata
        assert "terminal_id" not in body
        assert body["tool_ids"] == ["server:other", "server:officecli", *MODULE.CORPORATE_TOOL_IDS]
        assert "skill_ids" not in body


@pytest.mark.parametrize("files", [[], [{"type": "file", "id": "word", "name": "form.docx"}],
    [{"type": "file", "id": "deck", "name": "deck.pptx"}]])
@pytest.mark.parametrize("model", ["gpt-5.6-luna", "gpt-6-luna", "gpt-6-sol"])
def test_reasoning_rejection_precedes_mutation_for_every_office_format(model, files):
    body = {**eligible_body(), "model": model, "files": files, "reasoning_effort": "high"}
    metadata = {"params": {"function_calling": "default"}}
    before = copy.deepcopy(body)
    with pytest.raises(ValueError, match="cannot combine reasoning with Office tools"):
        run_inlet(configured_filter(), body, metadata)
    assert body == before
    assert metadata == {"params": {"function_calling": "default"}}


@pytest.mark.parametrize("prompt", ["List the sheets without edits", "Analyze the uploaded report", "Create a document", "Edit slide 2"])
def test_file_count_and_task_do_not_select_a_business_recipe(prompt):
    results = []
    for files in ([], xlsx_files()[:1], xlsx_files()):
        body = {**eligible_body(), "files": files}
        body["messages"][-1]["content"] = prompt
        run_inlet(configured_filter(), body, native_metadata())
        assert body["messages"][-1]["content"] == prompt
        results.append(body["messages"][0]["content"])
    assert len(set(results)) == 1
    assert len(MODULE.OFFICECLI_INSTRUCTION) < 1700


def test_bootstrap_defers_workflow_to_native_skill_and_retains_api_boundaries():
    body = eligible_body()
    metadata = native_metadata()
    original_user = copy.deepcopy(body["messages"][-1])
    run_inlet(configured_filter(), body, metadata)
    instruction = body["messages"][0]["content"]
    assert "artifact-workflow Skill owns" in instruction
    assert "OfficeCLI API tools" in instruction and "Terminal is a separate environment" in instruction
    assert "Reads do not publish" in instruction and "create/apply save copies" in instruction
    assert "source_note_id" in instruction and "attached_files/list_chat_files IDs" in instruction
    assert "grid" not in instruction and "Terminal only" not in instruction
    assert "PPTX template" not in instruction and "Before claiming readability" not in instruction
    assert metadata["chat_context"]["mentioned_skill_ids"] == ["artifact-workflow"]
    assert body["messages"][-1] == original_user


@pytest.mark.parametrize("name", sorted(MODULE.PLAN_REQUIRED_TOOLS))
def test_native_plan_policy_requires_plan_for_construction_and_corporate_lifecycle(name):
    assert MODULE._requires_native_plan(name, {})


@pytest.mark.parametrize("commands,required", [
    ([{"command": "set", "path": "/body/p[1]", "props": {"text": "New"}}], False),
    ([{"command": "set", "path": "/"}], True),
    ([{"command": "add", "path": "/body"}], True),
    ([{"command": "set", "path": "/body/p[1]"}] * 2, True),
    ([], True),
])
def test_native_plan_policy_only_exempts_single_addressed_set(commands, required):
    for name in MODULE.APPLY_TOOLS:
        assert MODULE._requires_native_plan(name, {"commands": commands}) is required
    assert not MODULE._requires_native_plan("export_answer_to_word", {})
    assert not MODULE._requires_native_plan("run_command", {})


@pytest.mark.parametrize("model", ["corporate-documents", "corporate-template-author"])
def test_optional_presets_get_shared_root_without_direct_tools(model):
    body = {**eligible_body(), "model": model}
    before = copy.deepcopy(body)
    metadata = native_metadata()
    run_inlet(configured_filter(), body, metadata)
    assert body == before
    assert metadata["chat_context"]["mentioned_skill_ids"] == ["artifact-workflow"]
    assert metadata[MODULE.WORKFLOW_REQUEST_MARKER] is True


def test_bounded_worker_is_excluded():
    body = {**eligible_body(), "model": "corporate-office-worker"}
    before, metadata = copy.deepcopy(body), native_metadata()
    metadata_before = copy.deepcopy(metadata)
    run_inlet(configured_filter(), body, metadata)
    assert body == before and metadata == metadata_before


@pytest.fixture
def native_guard_context(monkeypatch):
    import inspect
    import sys
    import types
    state = {"tasks": [], "reads": [], "writes": []}

    class Chats:
        @staticmethod
        async def get_chat_by_id_and_user_id(chat_id, user_id):
            state["reads"].append((chat_id, user_id))
            return types.SimpleNamespace(**{state.get("plan_field", "tasks"): state["tasks"]}, chat=state.get("chat", {}))

    async def bind(function, extra_params):
        from functools import update_wrapper
        signature = inspect.signature(function)
        bound = {k: v for k, v in extra_params.items() if k in signature.parameters}
        async def invoke(**kwargs):
            return await function(**{**bound, **kwargs})
        # Native binding exposes these fields and unwraps them on execution.
        update_wrapper(invoke, function)
        invoke.__function__, invoke.__extra_params__ = function, bound
        invoke.__signature__ = signature
        invoke._office_tasks_guard = getattr(function, "_office_tasks_guard", False)
        return invoke

    def ancestors(history, message_id):
        chain, visited = [], set()
        while message_id and message_id not in visited and message_id in history:
            visited.add(message_id)
            chain.append(history[message_id])
            message_id = history[message_id].get("parentId")
        return list(reversed(chain))

    for module_name, attrs in {
        "open_webui.utils.misc": {"get_message_list": ancestors},
        "open_webui.models.chats": {"Chats": Chats},
        "open_webui.utils.chat_id": {"is_saved_chat_id": lambda value: value == "saved-chat"},
        "open_webui.utils.tools": {"get_async_tool_function_and_apply_extra_params": bind},
    }.items():
        module = types.ModuleType(module_name)
        module.__dict__.update(attrs)
        monkeypatch.setitem(sys.modules, module_name, module)
    state["bind"] = bind
    return state


@pytest.mark.parametrize("native_plan_field", ["tasks", "todos"])
def test_request_guard_reads_current_native_tasks_and_preserves_fresh_binding(native_guard_context, native_plan_field):
    state = native_guard_context
    state["plan_field"] = native_plan_field

    async def write(commands=None, __messages__=None, __files__=None, __user__=None):
        state["writes"].append((commands, __messages__, __files__, __user__))
        return "written"

    async def scenario():
        tool = {"spec": {"name": "apply_office_batch", "parameters": {"properties": {"commands": {}}}},
                "callable": await state["bind"](write, {"__messages__": ["old"], "__files__": [],
                                                       "__user__": {"id": "user"}})}
        schema = copy.deepcopy(tool["spec"])
        metadata = {MODULE.WORKFLOW_REQUEST_MARKER: True, "session_id": "ui", "chat_id": "saved-chat",
                    "tools": {"apply_office_batch": tool}}
        instance = configured_filter()
        await instance.request({"model": "gpt-6-luna"}, __metadata__=metadata, __user__={"id": "user"})
        guarded = tool["callable"]
        await instance.request({"model": "gpt-6-luna"}, __metadata__=metadata, __user__={"id": "user"})
        assert tool["callable"] is guarded and tool["spec"] == schema
        # Reproduce execute_tool_call's native __function__/__extra_params__ rebind.
        fresh = await state["bind"](guarded.__function__, {**guarded.__extra_params__,
                                  "__messages__": ["fresh"], "__files__": ["file"]})
        batch = [{"command": "set", "path": "/body/p[1]"}] * 2
        for tasks in ([], [{"content": "old", "status": "completed"}],
                      [{"content": "cancelled", "status": "cancelled"}],
                      [{"content": " ", "status": "in_progress"}]):
            state["tasks"] = tasks
            with pytest.raises(ValueError, match="create_tasks"):
                await fresh(commands=batch)
        assert not state["writes"]
        state["tasks"] = [{"content": "Prepare and verify result", "status": "in_progress"}]
        assert await fresh(commands=batch) == "written"
        assert state["writes"][-1][1:] == (["fresh"], ["file"], {"id": "user"})
        state["tasks"] = []
        assert await fresh(commands=batch[:1]) == "written"
        assert state["reads"] == [("saved-chat", "user")] * 5

    asyncio.run(scenario())


def test_native_openapi_kwargs_closure_keeps_atomic_edit_exemption(native_guard_context):
    state = native_guard_context
    async def remote(**kwargs):
        state["writes"].append(kwargs)
        return "written"
    async def scenario():
        tool = {"callable": await state["bind"](remote, {}), "type": "external"}
        metadata = {MODULE.WORKFLOW_REQUEST_MARKER: True, "session_id": "ui", "chat_id": "saved-chat",
                    "tools": {"apply_office_batch": tool}}
        await configured_filter().request({"model": "gpt-6-luna"}, __metadata__=metadata, __user__={"id": "user"})
        atomic = [{"command": "set", "path": "/body/p[1]"}]
        assert await tool["callable"](commands=atomic) == "written"
        with pytest.raises(ValueError, match="create_tasks"):
            await tool["callable"](commands=atomic * 2)
        assert state["writes"] == [{"commands": atomic}]
    asyncio.run(scenario())


@pytest.mark.parametrize("name,params,files,required", [
    ("stage_chat_file", {"file_id": "word"}, [{"id": "word", "filename": "form.DOCX"}], True),
    ("stage_chat_file", {"file_id": "word"}, [{"type": "file", "file": {"id": "word", "filename": "form.xlsx"}}], True),
    ("stage_chat_file", {"file_id": "word"}, [{"url": "word", "name": "form.pptx"}], True),
    ("stage_chat_file", {"file_id": "image"}, [{"id": "image", "name": "image.png"}], False),
    ("stage_chat_file", {"file_id": "unknown"}, [{"id": "word", "name": "form.docx"}], False),
    ("stage_chat_file", {"file_id": "word"}, [{"type": "folder", "id": "word", "name": "form.docx"}], False),
    ("publish_terminal_file", {"path": "/result/report.DOCX"}, [], True),
    ("publish_terminal_file", {"path": "/result/image.png"}, [], False),
    ("publish_terminal_file", {"path": "/result/report.csv"}, [], False),
    ("publish_terminal_file", {"path": "/result/report.pdf"}, [], False),
])
def test_terminal_boundary_uses_known_office_file_metadata_or_publication_extension(name, params, files, required):
    assert MODULE._requires_native_plan(name, params, files) is required


def test_stage_guard_uses_fresh_native_files_without_forwarding_hidden_argument(native_guard_context):
    state = native_guard_context
    async def stage(file_id, __metadata__=None):
        state["writes"].append((file_id, __metadata__))
        return "staged"
    async def scenario():
        metadata = {MODULE.WORKFLOW_REQUEST_MARKER: True, "session_id": "ui", "chat_id": "saved-chat",
                    "files": [{"id": "source", "name": "snapshot.png"}], "tools": {}}
        tool = {"callable": await state["bind"](stage, {"__metadata__": metadata})}
        metadata["tools"]["stage_chat_file"] = tool
        await configured_filter().request({"model": "gpt-6-luna"}, __metadata__=metadata, __user__={"id": "user"})
        guarded = tool["callable"]
        fresh = await state["bind"](guarded.__function__, {**guarded.__extra_params__,
                                   "__files__": [{"id": "source", "file": {"filename": "actual.docx"}}]})
        with pytest.raises(ValueError, match="create_tasks"):
            await fresh(file_id="source")
        assert not state["writes"]
        state["tasks"] = [{"content": "Fill and verify template", "status": "pending"}]
        assert await fresh(file_id="source") == "staged"
        assert state["writes"][-1] == ("source", metadata)
        state["tasks"] = []
        assert await fresh(file_id="unknown") == "staged"
        # Without fresh __files__, the native metadata snapshot is the fallback.
        assert await guarded(file_id="source") == "staged"
        assert state["reads"] == [("saved-chat", "user")] * 2
    asyncio.run(scenario())


def test_terminal_publication_guard_blocks_office_but_preserves_image_publication(native_guard_context):
    state = native_guard_context
    async def publish(path):
        state["writes"].append(path)
        return "published"
    async def scenario():
        tool = {"callable": await state["bind"](publish, {})}
        metadata = {MODULE.WORKFLOW_REQUEST_MARKER: True, "session_id": "ui", "chat_id": "saved-chat",
                    "tools": {"publish_terminal_file": tool}}
        await configured_filter().request({"model": "gpt-6-luna"}, __metadata__=metadata, __user__={"id": "user"})
        with pytest.raises(ValueError, match="create_tasks"):
            await tool["callable"](path="/result/protocol.docx")
        assert not state["writes"]
        assert await tool["callable"](path="/result/image.png") == "published"
        state["tasks"] = [{"content": "Prepare artifact", "status": "pending"}]
        assert await tool["callable"](path="/result/protocol.docx") == "published"
    asyncio.run(scenario())


@pytest.mark.parametrize("change", ["unmarked", "auxiliary", "no_session", "unsaved", "no_user"])
def test_request_guard_preserves_excluded_execution_routes(native_guard_context, change):
    async def write():
        return "written"
    metadata = {MODULE.WORKFLOW_REQUEST_MARKER: True, "session_id": "ui", "chat_id": "saved-chat",
                "tools": {"create_office_document": {"callable": write}}}
    user = {"id": "user"}
    if change == "unmarked": metadata.pop(MODULE.WORKFLOW_REQUEST_MARKER)
    elif change == "auxiliary": metadata["task"] = "title_generation"
    elif change == "no_session": metadata.pop("session_id")
    elif change == "unsaved": metadata["chat_id"] = "local-chat"
    else: user = {}
    asyncio.run(configured_filter().request({"model": "gpt-6-luna"}, __metadata__=metadata, __user__=user))
    assert metadata["tools"]["create_office_document"]["callable"] is write
    assert not native_guard_context["reads"]


@pytest.mark.parametrize("model", ["corporate-office-worker", "unrelated-model"])
def test_request_rechecks_model_scope_with_inherited_parent_marker(native_guard_context, model):
    async def write():
        return "written"
    parallel = {"name": "run_parallel_sub_agents"}
    tools = {"create_office_document": {"callable": write},
             "run_parallel_sub_agents": {"tool_id": "corporate_document_delegation", "spec": parallel}}
    metadata = {MODULE.WORKFLOW_REQUEST_MARKER: True, "session_id": "inherited-ui", "chat_id": "saved-chat",
                "tools": tools}
    body = {"model": model, "tools": [{"type": "function", "function": parallel}]}
    body_before = copy.deepcopy(body)
    asyncio.run(configured_filter().request(body, __metadata__=metadata, __user__={"id": "user"}))
    assert body == body_before
    assert tools["create_office_document"]["callable"] is write
    assert tools["run_parallel_sub_agents"]["spec"] is parallel
    assert not native_guard_context["reads"]


@pytest.mark.parametrize("flat_schema", [False, True])
def test_request_removes_only_owned_parallel_variant_from_schemas_and_execution(native_guard_context, flat_schema):
    async def delegate(task):
        return "delegated"
    async def scenario():
        parallel = {"name": "run_parallel_sub_agents"}
        single = {"name": "run_sub_agent"}
        other = {"name": "other_tool"}
        tools = {
            "run_parallel_sub_agents": {"tool_id": "corporate_document_delegation", "spec": parallel},
            "run_sub_agent": {"tool_id": "corporate_document_delegation", "spec": single,
                              "callable": await native_guard_context["bind"](delegate, {})},
            "other_tool": {"tool_id": "other", "spec": other},
        }
        schemas = [dict(type="function", **spec) if flat_schema
                   else {"type": "function", "function": spec} for spec in (parallel, single, other)]
        body = {"model": "gpt-6-luna", "tools": schemas}
        metadata = {MODULE.WORKFLOW_REQUEST_MARKER: True, "session_id": "ui", "chat_id": "saved-chat", "tools": tools}
        instance = configured_filter()
        await instance.request(body, __metadata__=metadata, __user__={"id": "user"})
        guarded_single = tools["run_sub_agent"]["callable"]
        await instance.request(body, __metadata__=metadata, __user__={"id": "user"})
        assert set(tools) == {"run_sub_agent", "other_tool"}
        assert {spec.get("function", spec)["name"] for spec in body["tools"]} == set(tools)
        assert tools["run_sub_agent"]["callable"] is guarded_single
    asyncio.run(scenario())


def test_parallel_pruning_preserves_same_named_function_from_other_owner(native_guard_context):
    blocked = {"name": "run_parallel_sub_agents", "description": "Corporate parallel"}
    retained = {"name": "run_parallel_sub_agents", "description": "Other owner"}
    tools = {"corporate_parallel": {"tool_id": "corporate_document_delegation", "spec": blocked},
             "other_parallel": {"tool_id": "other", "spec": retained}}
    body = {"model": "gpt-6-luna", "tools": [{"type": "function", "function": spec}
                                               for spec in (blocked, retained)]}
    metadata = {MODULE.WORKFLOW_REQUEST_MARKER: True, "session_id": "ui", "chat_id": "saved-chat", "tools": tools}
    asyncio.run(configured_filter().request(body, __metadata__=metadata, __user__={"id": "user"}))
    assert list(tools) == ["other_parallel"]
    assert len(body["tools"]) == 1 and body["tools"][0]["function"] is retained


@pytest.mark.parametrize("excluded", ["explicit_caller", "auxiliary"])
def test_parallel_pruning_preserves_explicit_and_auxiliary_routes(native_guard_context, excluded):
    spec = {"name": "run_parallel_sub_agents"}
    tool = {"tool_id": "corporate_document_delegation", "spec": spec}
    metadata = {"session_id": "ui", "chat_id": "saved-chat", "tools": {spec["name"]: tool}}
    if excluded == "auxiliary":
        metadata.update({MODULE.WORKFLOW_REQUEST_MARKER: True, "task": "title_generation"})
    body = {"model": "gpt-6-luna", "tools": [{"type": "function", "function": spec}]}
    before = copy.deepcopy(body)
    asyncio.run(configured_filter().request(body, __metadata__=metadata, __user__={"id": "user"}))
    assert body == before and metadata["tools"][spec["name"]] is tool


def preview_pair(call_id, name, arguments, receipt, image=False, status="completed"):
    return [{"type": "function_call", "call_id": call_id, "name": name, "arguments": json.dumps(arguments), "status": status},
            {"type": "function_call_output", "call_id": call_id, "status": status,
             "output": [{"type": "input_text", "text": json.dumps(receipt) if isinstance(receipt, dict) else receipt},
                        *([{"type": "input_image", "image_url": "data:image/png;base64,iVBORw0KGgo="}] if image else [])]}]


def preview_output():
    return (preview_pair("write", "apply_office_batch", {"file_id": "source", "commands": []},
                         {"result_file_id": "result-A", "result_file": {"id": "result-A", "filename": "copy.docx"}, "result_sha256": "result-hash"})
            + preview_pair("render", "render_office_file", {"file_id": "result-A", "format": "docx"}, "Image file read successfully", image=True))


def preview_stage_and_read(file_id="result-A", image=True, status="completed", sha="result-hash"):
    return (preview_pair("stage", "stage_chat_file", {"file_id": file_id},
                         {"source_file_id": file_id, "path": "/native-copy/input.docx", "sha256": sha, "source_modified": False})
            + preview_pair("read", "read_file", {"path": "/native-output/page-1.png"}, "Image file read successfully", image=image, status=status))


def preview_messages(output, canonical=False):
    if not canonical:
        return [{"role": "assistant", "output": output}]
    messages = []
    for item in output:
        if item["type"] == "function_call":
            messages.append({"role": "assistant", "tool_calls": [{"id": item["call_id"], "type": "function", "function": {"name": item["name"], "arguments": item["arguments"]}}]})
        else:
            messages.append({"role": "tool", "tool_call_id": item["call_id"], "content": item["output"]})
    return messages


@pytest.mark.parametrize("canonical", [False, True])
def test_seen_layout_checkpoint_requires_model_visible_native_stage_and_png(canonical):
    output = preview_output()
    seen = MODULE._seen_tool_pairs(preview_messages(output, canonical))
    assert MODULE._seen_docx_layout_needs_preview("result-A", seen)
    complete = output + preview_stage_and_read()
    # Same-response unseen stage/read cannot unlock a decision already made.
    assert MODULE._seen_docx_layout_needs_preview("result-A", seen)
    assert not MODULE._seen_docx_layout_needs_preview("result-A", MODULE._seen_tool_pairs(preview_messages(complete, canonical)))


@pytest.mark.parametrize("variant", ["wrong_file", "wrong_hash", "failed_read", "text_only", "before_render", "before_stage"])
def test_seen_layout_checkpoint_does_not_unlock_wrong_failed_or_out_of_order_evidence(variant):
    output = preview_output()
    checkpoint = preview_stage_and_read()
    if variant == "wrong_file": checkpoint = preview_stage_and_read(file_id="other-file")
    elif variant == "wrong_hash": checkpoint = preview_stage_and_read(sha="different-bytes")
    elif variant == "failed_read": checkpoint = preview_stage_and_read(image=False, status="failed")
    elif variant == "text_only": checkpoint = preview_stage_and_read(image=False)
    elif variant == "before_render": output, checkpoint = checkpoint + output, []
    elif variant == "before_stage": checkpoint = checkpoint[2:] + checkpoint[:2]
    output += checkpoint
    assert MODULE._seen_docx_layout_needs_preview("result-A", MODULE._seen_tool_pairs(preview_messages(output)))


@pytest.mark.parametrize("commands,expected", [
    ([{"command": "set", "props": {"size": "9pt"}}], True),
    ([{"command": "set", "props": {"pageBreakBefore": True, "keepNext": False}}], True),
    ([{"command": "set", "props": {"padding": "50"}}], True),
    ([{"command": "set", "path": "/body/tbl[2]/tr[1]", "props": {"header": "true"}}], True),
    ([{"command": "set", "path": "/body/tbl[2]/tr[1]", "props": {"header": False}}], True),
    ([{"command": "set", "path": "/", "props": {"header": "Organization"}}], False),
    ([{"command": "set", "path": "/body/tbl[2]/tr[1]", "props": {"header": "Business heading"}}], False),
    ([{"command": "set", "path": "/body/tbl[2]/tr[1]", "props": {"header": 1}}], False),
    ([{"command": "set", "props": {"text": "Content"}}], False),
    ([{"command": "set", "props": {"size": "9pt", "text": "Content"}}], False),
    ([{"command": "add", "props": {"size": "9pt"}}], False),
    ([{"command": "set", "props": {"unknown": True}}], False),
    ([], False),
])
def test_layout_predicate_only_covers_known_all_set_formatting(commands, expected):
    assert MODULE._known_layout_set_batch({"commands": commands}) is expected


def test_unpaired_or_duplicate_model_context_is_explicitly_out_of_scope():
    assert MODULE._seen_tool_pairs(preview_messages(preview_output()[:-1])) is None
    assert MODULE._seen_tool_pairs(preview_messages(preview_output() + preview_output())) is None


@pytest.mark.parametrize("url,expected", [
    ("data:image/png;base64,iVBORw0KGgo=", True),
    ({"url": "data:image/png;base64,iVBORw0KGgo="}, True),
    ("data:image/png;base64,not-a-PNG", False),
    ("data:image/jpeg;base64,iVBORw0KGgo=", False),
    ("/api/v1/files/image-id/content", False),
    ("https://example.invalid/image.png", False),
    ({"detail": "high"}, False),
])
def test_model_seen_media_requires_png_data_header_not_truthy_image_field(url, expected):
    assert MODULE._tool_text_and_image([{"type": "input_image", "image_url": url}])[1] is expected


def test_flattened_unpaired_image_context_is_a_qualification_gap_not_a_claimed_checkpoint():
    output = preview_output()
    messages = preview_messages(output, canonical=True)
    messages[-1]["content"] = [part for part in messages[-1]["content"] if part["type"] != "input_image"]
    messages.append({"role": "user", "content": [
        {"type": "text", "text": "Here are the images from the tool results above. Please analyze them."},
        {"type": "image_url", "image_url": {"url": "data:image/png;base64,iVBORw0KGgo="}}]})
    assert not MODULE._seen_docx_layout_needs_preview("result-A", MODULE._seen_tool_pairs(messages))


@pytest.mark.parametrize("change", ["failed_render", "other_format", "other_result"])
def test_no_new_layout_gate_without_successful_same_docx_write_and_render(change):
    output = preview_output()
    if change == "failed_render": output[-1]["status"] = "failed"
    else:
        receipt = json.loads(output[1]["output"][0]["text"])
        if change == "other_format": receipt["result_file"]["filename"] = "copy.xlsx"
        else: receipt["result_file_id"] = receipt["result_file"]["id"] = "other-result"
        output[1]["output"][0]["text"] = json.dumps(receipt)
    assert not MODULE._seen_docx_layout_needs_preview("result-A", MODULE._seen_tool_pairs(preview_messages(output)))


def test_owned_layout_guard_refreshes_model_request_ref_without_chaining_or_touching_other_scope(native_guard_context):
    state = native_guard_context
    state["tasks"] = [{"content": "Fill and verify", "status": "in_progress"}]
    output = preview_output()
    state["chat"] = {"history": {"messages": {"current-user": {"role": "user"}, "answer": {"role": "assistant", "parentId": "current-user", "output": [], "done": False}}}}
    async def write(**kwargs): state["writes"].append(kwargs); return "written"
    async def scenario():
        original = await state["bind"](write, {})
        tool = {"tool_id": MODULE.OFFICECLI_TOOL_ID, "spec": {"name": "apply_office_batch"}, "callable": original}
        metadata = {MODULE.WORKFLOW_REQUEST_MARKER: True, "session_id": "ui", "chat_id": "saved-chat", "message_id": "answer", "user_message_id": "current-user", "tools": {"apply_office_batch": tool}}
        instance = configured_filter()
        await instance.request({"model": "gpt-6-luna", "messages": []}, __metadata__=metadata, __user__={"id": "user"})
        assert await tool["callable"](file_id="result-A", commands=[{"command": "set", "path": "/body/p[1]", "props": {"size": "9pt"}}]) == "written"
        first_guard = tool["callable"]
        body = {"model": "gpt-6-luna", "messages": preview_messages(output, canonical=True)}
        before = copy.deepcopy(body)
        await instance.request(body, __metadata__=metadata, __user__={"id": "user"})
        assert tool["callable"] is not first_guard and tool["callable"]._office_guard_original is write
        rebound = await state["bind"](tool["callable"].__function__, {"__messages__": []})
        with pytest.raises(ValueError, match="Before another DOCX layout-only repair"):
            await rebound(file_id="result-A", commands=[{"command": "set", "path": "/body/p[1]", "props": {"size": "9pt"}}])
        assert len(state["writes"]) == 1 and body == before
        state["tasks"] = []
        with pytest.raises(ValueError, match="create_tasks"):
            await tool["callable"](file_id="result-A", commands=[{"command": "set", "path": "/body/p[1]", "props": {"size": "9pt"}}] * 2)
        # Existing native approval/resume behavior is preserved, only new gate skipped.
        metadata["tool_approval_resume"] = "tools"
        assert await tool["callable"](file_id="result-A", commands=[{"command": "set", "path": "/body/p[1]", "props": {"size": "9pt"}}]) == "written"
        metadata.pop("tool_approval_resume")
        metadata["user_message_id"] = "new-user"
        assert await tool["callable"](file_id="result-A", commands=[{"command": "set", "path": "/body/p[1]", "props": {"size": "9pt"}}]) == "written"
        assert len(state["writes"]) == 3
    asyncio.run(scenario())


@pytest.mark.parametrize("ancestor_form", ["native", "canonical"])
def test_layout_scope_uses_native_ancestry_not_streaming_output_or_user_position(native_guard_context, ancestor_form):
    state = native_guard_context
    current = preview_output()
    old = preview_stage_and_read()
    old_message = ({"role": "assistant", "output": old} if ancestor_form == "native"
                   else {"role": "assistant", "tool_calls": [
                       {"id": "stage"}, {"id": "read"}]})
    old_message["parentId"] = "previous-user"
    history = {"previous-user": {"role": "user"}, "previous-answer": old_message,
               "current-user": {"role": "user", "parentId": "previous-answer"},
               "answer": {"role": "assistant", "parentId": "current-user", "output": [], "done": False}}
    state["chat"] = {"history": {"messages": history}}
    metadata = {"chat_id": "saved-chat", "message_id": "answer", "user_message_id": "current-user"}
    params = {"file_id": "result-A", "commands": [{"command": "set", "props": {"padding": "0"}}]}
    async def scenario():
        # Compaction may put the true User before retained earlier Tools. Their
        # IDs still belong to native ancestry and cannot unlock this turn.
        body = {"messages": [{"role": "user", "content": "Current request"}]
                + preview_messages(current + old, canonical=True)}
        before = copy.deepcopy(body)
        with pytest.raises(ValueError, match="Before another DOCX layout-only repair"):
            await MODULE._require_seen_docx_preview(params, body, metadata, "user")
        assert body == before and history["answer"]["output"] == []
        # Continue keeps the same native assistant anchor; absence of streaming
        # output does not change the seen-input predicate.
        history["answer"]["done"] = True
        with pytest.raises(ValueError, match="Before another DOCX layout-only repair"):
            await MODULE._require_seen_docx_preview(params, body, metadata, "user")
        # A new genuine User makes every preceding receipt ancestral, including
        # reordered old Tools still retained in this model input.
        history["answer"]["output"] = current
        history["next-user"] = {"role": "user", "parentId": "answer"}
        history["next-answer"] = {"role": "assistant", "parentId": "next-user", "output": []}
        metadata.update(message_id="next-answer", user_message_id="next-user")
        await MODULE._require_seen_docx_preview(params, body, metadata, "user")
    asyncio.run(scenario())


def test_layout_stateful_partial_input_is_explicitly_out_of_scope(native_guard_context):
    state = native_guard_context
    state["chat"] = {"history": {"messages": {"u": {"role": "user"}, "a": {"role": "assistant", "parentId": "u"}}}}
    body = {"previous_response_id": "native-stateful", "messages": preview_messages(preview_output())}
    asyncio.run(MODULE._require_seen_docx_preview(
        {"file_id": "result-A", "commands": [{"command": "set", "props": {"size": "9pt"}}]},
        body, {"chat_id": "saved-chat", "message_id": "a"}, "user"))
    assert not state["reads"]


def generic_delegation_spec():
    # Actual community Tool advertises a general 3+ steps mandatory delegate.
    return {"name": "run_sub_agent", "description": "Delegate a task to a sub-agent for autonomous completion. MANDATORY: 3+ steps MUST delegate.",
            "parameters": {"type": "object", "required": ["description", "prompt"], "properties": {
                "description": {"type": "string", "description": "Brief task summary shown to the user"},
                "prompt": {"type": "string", "description": "Detailed instructions for the sub-agent; this can be written in any language that best suits the task."}}}}


@pytest.mark.parametrize("flat", [False, True])
@pytest.mark.parametrize("provider_copy", [False, True])
def test_corporate_schema_scopes_generic_delegate_without_mutating_factory(flat, provider_copy):
    spec = generic_delegation_spec()
    provider_spec = copy.deepcopy(spec) if provider_copy else spec
    schema = {"type": "function", **provider_spec} if flat else {"type": "function", "function": provider_spec}
    original = copy.deepcopy(spec)
    original_schema = copy.deepcopy(schema)
    async def delegate(description, prompt): pass
    source_tool = {"tool_id": "corporate_document_delegation", "spec": spec, "callable": delegate}
    tools = {"run_sub_agent": source_tool}
    body = {"tools": [schema]}
    MODULE._scope_corporate_delegation_schema(body, tools)
    adapted = tools["run_sub_agent"]["spec"]
    assert adapted["description"] == MODULE.CORPORATE_DELEGATION_DESCRIPTION
    assert adapted["parameters"]["properties"]["prompt"]["description"] == MODULE.CORPORATE_DELEGATION_PROMPT_DESCRIPTION
    restored = copy.deepcopy(adapted)
    restored["description"] = original["description"]
    restored["parameters"]["properties"]["prompt"]["description"] = original["parameters"]["properties"]["prompt"]["description"]
    assert restored == original  # Same name, argument types, required list and fields.
    assert body["tools"][0].get("function", body["tools"][0])["description"] == adapted["description"]
    assert spec == original and schema == original_schema
    assert source_tool["spec"] is spec and source_tool["callable"] is delegate
    assert tools["run_sub_agent"]["callable"] is delegate
    before = copy.deepcopy(body)
    MODULE._scope_corporate_delegation_schema(body, tools)
    assert body == before


def test_corporate_schema_preserves_same_named_foreign_tool_and_shared_schema():
    owned, foreign = generic_delegation_spec(), generic_delegation_spec()
    other_tool = {"tool_id": "other", "spec": foreign}
    tools = {"owned": {"tool_id": "corporate_document_delegation", "spec": owned}, "foreign": other_tool}
    schemas = [{"type": "function", "function": s} for s in (owned, foreign)]
    original = copy.deepcopy(schemas)
    body = {"tools": schemas}
    MODULE._scope_corporate_delegation_schema(body, tools)
    assert body["tools"][0]["function"]["description"] == MODULE.CORPORATE_DELEGATION_DESCRIPTION
    assert body["tools"][1] is schemas[1] and tools["foreign"] is other_tool
    assert schemas == original and foreign == original[1]["function"]


@pytest.mark.parametrize("excluded", ["worker", "other_model", "explicit_caller", "auxiliary", "unsaved"])
def test_corporate_schema_request_preserves_excluded_routes(native_guard_context, excluded):
    spec = generic_delegation_spec()
    tool = {"tool_id": "corporate_document_delegation", "spec": spec}
    metadata = {MODULE.WORKFLOW_REQUEST_MARKER: True, "session_id": "ui", "chat_id": "saved-chat", "tools": {"run_sub_agent": tool}}
    body = {"model": "gpt-6-luna", "tools": [{"type": "function", "function": spec}]}
    if excluded == "worker": body["model"] = "corporate-office-worker"
    elif excluded == "other_model": body["model"] = "other-model"
    elif excluded == "explicit_caller": metadata.pop(MODULE.WORKFLOW_REQUEST_MARKER)
    elif excluded == "auxiliary": metadata["task"] = "title_generation"
    elif excluded == "unsaved": metadata["chat_id"] = "local-chat"
    before = copy.deepcopy(body)
    asyncio.run(configured_filter().request(body, __metadata__=metadata, __user__={"id": "user"}))
    assert body == before and metadata["tools"]["run_sub_agent"] is tool


def test_corporate_schema_request_retains_native_callable_guard_and_idempotence(native_guard_context):
    async def delegate(description, prompt, __messages__=None): return "unused"
    async def scenario():
        function = await native_guard_context["bind"](delegate, {"__messages__": ["original"]})
        source_tool = {"tool_id": "corporate_document_delegation", "spec": generic_delegation_spec(), "callable": function}
        original_spec = copy.deepcopy(source_tool["spec"])
        metadata = {MODULE.WORKFLOW_REQUEST_MARKER: True, "session_id": "ui", "chat_id": "saved-chat", "tools": {"run_sub_agent": source_tool}}
        body = {"model": "gpt-6-luna", "tools": [{"type": "function", "function": source_tool["spec"]}]}
        instance = configured_filter()
        await instance.request(body, __metadata__=metadata, __user__={"id": "user"})
        guarded = metadata["tools"]["run_sub_agent"]["callable"]
        assert guarded._office_tasks_guard and guarded.__signature__ == function.__signature__
        assert source_tool["callable"] is function and source_tool["spec"] == original_spec
        await instance.request(body, __metadata__=metadata, __user__={"id": "user"})
        assert metadata["tools"]["run_sub_agent"]["callable"] is guarded
        assert native_guard_context["reads"] == [] and native_guard_context["writes"] == []
    asyncio.run(scenario())


@pytest.fixture
def native_template_context(native_guard_context, monkeypatch):
    import sys
    import types
    from fastapi import HTTPException
    state = native_guard_context
    state.update(skill_reads=[], snapshot_reads=[], denied=set(), inactive=set(), snapshots={}, native_errors={})
    state["native_http_error"] = HTTPException

    def published(skill_id):
        content = (f"# Fill {skill_id}\nRepeat every mapped field. Preserve the note and footer.\n"
                   f"\n## Original template\n\nOriginal native File ID: `source-{skill_id}`.\n"
                   "Template Knowledge ID: `library`.\n"
                   f"[Download original DOCX](/api/v1/files/source-{skill_id}/content).\n"
                   "Retrieve this original with the existing OfficeCLI file workflow, make a new copy, "
                   "and fill that copy. Preserve the original document and its formatting.\n")
        return {"name": f'Pinned "{skill_id}"', "content": content,
                "data": {"files": [{"path": "SKILL.md", "content": content}]}}

    state["published"] = published
    state["snapshots"][("artifact-workflow", "root-v")] = {"content": "Shared root"}
    state["snapshots"][("template-a", "read-v")] = published("template-a")
    state["metadata"] = {"chat_context": {"skill_versions": {"artifact-workflow": "root-v", "template-a": "read-v"}}}

    async def authorized(skill_id, user):
        state["skill_reads"].append((skill_id, user.id))
        if skill_id in state["native_errors"]:
            raise state["native_errors"][skill_id]
        if skill_id in state["denied"]:
            raise HTTPException(403, "Native read ACL denied")
        return types.SimpleNamespace(id=skill_id, name="Changed current name", version_id="current-v",
                                     is_active=skill_id not in state["inactive"])

    async def snapshot(skill, version):
        state["snapshot_reads"].append((skill.id, version))
        if (skill.id, version) not in state["snapshots"]:
            raise HTTPException(404, "Native pinned snapshot not found")
        return copy.deepcopy(state["snapshots"][(skill.id, version)])

    def overview(content, files, tools_enabled=True):
        assert tools_enabled is False and files == []
        return {"content": content[:100000], "next_offset": 100000 if len(content) > 100000 else None}

    for module_name, attrs in {
        "open_webui.routers.skills": {"authorized_skill": authorized},
        "open_webui.models.skills": {"get_skill_snapshot": snapshot},
        "open_webui.utils.skill_files": {"skill_overview": overview,
                                         "format_skill_content": lambda page, sid, enabled: page["content"]},
    }.items():
        module = types.ModuleType(module_name)
        module.__dict__.update(attrs)
        monkeypatch.setitem(sys.modules, module_name, module)
    return state


def handoff(state, prompt="Fill using agreed facts", messages=None):
    return asyncio.run(MODULE._template_handoff_messages(
        prompt, messages if messages is not None else [{"role": "system", "content": "Parent root"}],
        state["metadata"], {"id": "user"},
    ))


@pytest.fixture
def native_office_context(native_template_context, monkeypatch):
    import sys
    import types
    state = native_template_context
    state["metadata"].update(user_id="user", chat_id="parent-chat", message_id="parent-answer",
                             files=[{"id": "attachment", "name": "facts.docx"}],
                             tool_ids=["parent-only-tool"], features={"parent-only": True})
    state["metadata"]["chat_context"].update(owui_budget_root="signed-parent",
        messages=[{"role": "system", "content": "LEAD-ONLY instructions"}],
        params={"system": "LEAD-ONLY override", "max_tokens": 12000},
        mentioned_skill_ids=["artifact-workflow", "template-a"])
    state["profile"] = types.SimpleNamespace(is_active=True, base_model_id="terra",
        meta={"toolIds": ["server:officecli"], "filterIds": ["employee_budget_cost"],
              "defaultFeatureIds": ["web_search"], "skillIds": []})
    state["models"] = {"corporate-office-worker": {"id": "corporate-office-worker"}, "terra": {"id": "terra"}}
    state["request"] = types.SimpleNamespace(
        state=types.SimpleNamespace(metadata=state["metadata"], _owui_budget_root="signed-parent"),
        app=types.SimpleNamespace(state=types.SimpleNamespace(MODELS=state["models"])))
    state.update(access=[], delegates=[])

    class CommunityOwner:
        valves = types.SimpleNamespace(DEFAULT_MODEL="corporate-office-worker")
        async def run_sub_agent(self, description, prompt, __request__=None, __metadata__=None,
                                __user__=None, __messages__=None):
            raise AssertionError("Community loop must not start in the native branch")
    state["owner"] = CommunityOwner()

    async def model_by_id(model_id):
        assert model_id == "corporate-office-worker"
        return state["profile"]

    async def access(user, model, model_info=None):
        state["access"].append((user.id, model["id"], model_info))
        if state.get("deny_model"):
            raise PermissionError("Native model ACL denied")

    async def delegate(*, background, **kwargs):
        state["delegates"].append({**kwargs, "background": background})
        return "Native child completed; history owned by Chats"

    for name, attrs in {
        "open_webui.env": {"VERSION": "0.12.2"},
        "open_webui.models.models": {"Models": types.SimpleNamespace(get_model_by_id=model_by_id)},
        "open_webui.models.users": {"UserModel": lambda **kwargs: types.SimpleNamespace(**kwargs)},
        "open_webui.utils.models": {"check_model_access": access},
        "open_webui.utils.subagents": {"delegate": delegate},
    }.items():
        module = types.ModuleType(name)
        module.__dict__.update(attrs)
        monkeypatch.setitem(sys.modules, name, module)
    state["params"] = {"prompt": "Fill template-a with confirmed facts", "description": "Fill template",
                       "__request__": state["request"]}
    return state


def native_handoff(state, **kwargs):
    return asyncio.run(MODULE._native_corporate_delegate(
        state["owner"].run_sub_agent, state["params"], state["metadata"], {"id": "user"}, **kwargs))


@pytest.fixture
def native_014_delegate(native_office_context, monkeypatch):
    import sys
    state = native_office_context
    sys.modules["open_webui.env"].VERSION = "0.14.0"
    skill_files = sys.modules["open_webui.utils.skill_files"]
    sync_overview = skill_files.skill_overview

    async def overview(content, files, tools_enabled=True):
        return sync_overview(content, files, tools_enabled=tools_enabled)

    monkeypatch.setattr(skill_files, "skill_overview", overview)

    async def delegate(task, context, *, title="", file_ids=None, model_id=None,
                       request, user_data, metadata, parent_chat_id, parent_message_id):
        state["delegates"].append(dict(task=task, context=context, file_ids=file_ids,
            model_id=model_id, metadata=metadata, parent_chat_id=parent_chat_id,
            parent_message_id=parent_message_id))
        return json.dumps({"status": "dispatched", "mode": "background", "subagent_chat_id": "native-child"})

    monkeypatch.setattr(sys.modules["open_webui.utils.subagents"], "delegate", delegate)
    return state


@pytest.mark.parametrize("internal,subagent", [(True, True), (True, False), (False, True)])
def test_native_child_uses_lead_plan_only_for_native_internal_subagent(native_guard_context, internal, subagent):
    state = native_guard_context

    async def write(commands=None):
        state["writes"].append(commands)
        return "written"

    async def scenario():
        tool = {"spec": {"name": "apply_office_batch"}, "callable": await state["bind"](write, {})}
        metadata = {MODULE.WORKFLOW_REQUEST_MARKER: True, "session_id": "ui", "chat_id": "saved-chat",
                    "internal": internal, "subagent": subagent, "tools": {"apply_office_batch": tool}}
        instance = configured_filter()
        await instance.request({"model": "gpt-6-luna"}, __metadata__=metadata, __user__={"id": "user"})
        batch = [{"command": "add", "path": "/body"}]
        if internal and subagent:
            assert await tool["callable"](commands=batch) == "written"
            assert state["reads"] == []
        else:
            with pytest.raises(ValueError, match="checklist"):
                await tool["callable"](commands=batch)
            assert state["writes"] == []

    asyncio.run(scenario())


@pytest.mark.parametrize("cold_cache", [False, True])
def test_native_014_worker_tools_use_profile_without_changing_parent_run(native_generic_context, native_014_delegate, monkeypatch, cold_cache):
    import sys
    import types
    from unittest.mock import AsyncMock
    state = native_generic_context
    saved_valves = AsyncMock(return_value={"DEFAULT_MODEL": "corporate-office-worker"})
    if cold_cache:
        monkeypatch.setattr(sys.modules["open_webui.utils.plugin"], "get_tools_cache", lambda request: {})
        tools = types.ModuleType("open_webui.models.tools")
        tools.Tools = types.SimpleNamespace(get_tool_valves_by_id=saved_valves)
        monkeypatch.setitem(sys.modules, tools.__name__, tools)
    before = copy.deepcopy(state["metadata"])
    child = {**copy.deepcopy(before), "internal": True, "subagent": True}
    body = {"model": "corporate-office-worker", "tool_ids": list(before["tool_ids"])}
    instance = configured_filter()
    instance.valves.native_corporate_delegation = True
    asyncio.run(instance.inlet(body, __metadata__=child, __request__=state["request"]))
    assert body["tool_ids"] == child["tool_ids"] == ["server:officecli"]
    assert state["metadata"] == before
    if cold_cache:
        saved_valves.assert_awaited_once_with("corporate_document_delegation")


def test_native_014_cold_worker_without_saved_binding_fails_before_inference(native_generic_context, native_014_delegate, monkeypatch):
    import sys
    import types
    from unittest.mock import AsyncMock
    state = native_generic_context
    monkeypatch.setattr(sys.modules["open_webui.utils.plugin"], "get_tools_cache", lambda request: {})
    tools = types.ModuleType("open_webui.models.tools")
    tools.Tools = types.SimpleNamespace(get_tool_valves_by_id=AsyncMock(return_value=None))
    monkeypatch.setitem(sys.modules, tools.__name__, tools)
    child = {**copy.deepcopy(state["metadata"]), "internal": True, "subagent": True}
    body = {"model": "corporate-office-worker", "tool_ids": ["lead-only"]}
    instance = configured_filter()
    instance.valves.native_corporate_delegation = True
    with pytest.raises(ValueError, match="worker binding is unavailable"):
        asyncio.run(instance.inlet(body, __metadata__=child, __request__=state["request"]))
    assert body["tool_ids"] == ["lead-only"] and state["delegates"] == []


@pytest.mark.parametrize("internal,subagent", [(True, True), (True, False), (False, True)])
def test_native_014_child_hides_only_lead_delegation_tool(native_generic_context, native_014_delegate, internal, subagent):
    state = native_generic_context

    async def scenario():
        bound = await state["bind"](state["owner"].run_sub_agent, {
            "__request__": state["request"], "__metadata__": state["metadata"], "__user__": {"id": "user"}})
        metadata = {**state["metadata"], "internal": internal, "subagent": subagent,
                    "tools": {
                        "lead": {"tool_id": "corporate_document_delegation", "spec": {"name": "run_sub_agent"}, "callable": bound},
                        "safe": {"tool_id": "unrelated", "spec": {"name": "safe_fetch"}},
                    }}
        body = {"model": "manual-generic-model", "tools": [
            {"type": "function", "function": tool["spec"]} for tool in metadata["tools"].values()]}
        instance = configured_filter()
        instance.valves.native_corporate_delegation = True
        await instance.request(body, __metadata__=metadata, __user__={"id": "user"})
        assert ("lead" not in metadata["tools"]) is (internal and subagent)
        assert "safe" in metadata["tools"]
        assert {schema["function"]["name"] for schema in body["tools"]} == (
            {"safe_fetch"} if internal and subagent else {"safe_fetch", "run_sub_agent"})

    asyncio.run(scenario())


@pytest.mark.parametrize("version", ["0.14.0", "0.15.0"])
def test_native_office_preserves_parent_context_with_same_delegate_api(native_014_delegate, monkeypatch, version):
    import sys

    monkeypatch.setattr(sys.modules["open_webui.env"], "VERSION", version)
    state = native_014_delegate
    state["metadata"]["model_id"] = "lead-model"
    before = copy.deepcopy(state["metadata"])
    assert json.loads(native_handoff(state, anonymizer_workflow=True))["status"] == "dispatched"
    call = state["delegates"][0]
    assert call["metadata"] == before and call["metadata"] is not state["metadata"]
    assert call["model_id"] == "corporate-office-worker" and call["context"] == ""
    assert call["task"] == state["params"]["prompt"]
    assert (call["parent_chat_id"], call["parent_message_id"]) == ("parent-chat", "parent-answer")
    assert state["metadata"] == before


def test_native_office_adapter_uses_profile_and_bounded_pin_without_parent_prompt(native_office_context):
    state = native_office_context
    before = copy.deepcopy(state["metadata"])
    assert native_handoff(state, anonymizer_workflow=True).startswith("Native child completed")
    call = state["delegates"][0]
    child = call["metadata"]
    assert call["background"] is False and call["context"] == ""
    assert call["task"] == state["params"]["prompt"]
    assert (call["parent_chat_id"], call["parent_message_id"]) == ("parent-chat", "parent-answer")
    assert call["file_ids"] == ["attachment"] and child["files"] == before["files"]
    assert child["model_id"] == "corporate-office-worker"
    assert child["tool_ids"] == ["server:officecli"]
    assert child["filter_ids"] == ["employee_budget_cost"]
    assert child["features"] == {"web_search": True}
    assert child["skill_ids"] == ["template-a"]
    assert child["chat_context"]["skill_versions"] == {"template-a": "read-v"}
    assert child["chat_context"]["mentioned_skill_ids"] == ["template-a"]
    assert child["chat_context"]["owui_budget_root"] == "signed-parent"
    assert child["chat_context"]["messages"] == [{"role": "system", "content": MODULE.ANONYMIZER_OFFICE_INSTRUCTION}]
    assert "LEAD-ONLY" not in json.dumps(child)
    assert "params" not in child["chat_context"] and "tool_servers" not in child
    assert state["access"] == [("user", "corporate-office-worker", state["profile"])]
    assert state["metadata"] == before


@pytest.mark.parametrize("mutation", ["foreign_actor", "no_capsule", "wrong_capsule", "auxiliary",
                                      "direct", "no_worker", "inactive_worker", "missing_base", "denied", "duplicate_skill"])
def test_native_office_adapter_refuses_before_child_dispatch(native_office_context, mutation):
    state = native_office_context
    if mutation == "foreign_actor": state["metadata"]["user_id"] = "foreign"
    elif mutation == "no_capsule": state["metadata"]["chat_context"].pop("owui_budget_root")
    elif mutation == "wrong_capsule": state["request"].state._owui_budget_root = "wrong"
    elif mutation == "auxiliary": state["metadata"]["task"] = "sub_agent"
    elif mutation == "direct": state["metadata"]["direct"] = True
    elif mutation == "no_worker": state["owner"].valves = type(state["owner"].valves)(DEFAULT_MODEL="")
    elif mutation == "inactive_worker": state["profile"].is_active = False
    elif mutation == "missing_base": state["models"].pop("terra")
    elif mutation == "denied": state["deny_model"] = True
    elif mutation == "duplicate_skill": state["params"]["prompt"] += state["published"]("template-a")["content"]
    with pytest.raises((ValueError, PermissionError)):
        native_handoff(state)
    assert state["delegates"] == []


def test_native_office_candidate_defaults_off_and_keeps_native_policy_optional(native_office_context):
    assert MODULE.Filter().valves.native_corporate_delegation is False
    native_handoff(native_office_context)
    assert native_office_context["delegates"][0]["metadata"]["chat_context"]["messages"] == []


def test_native_office_adapter_returns_native_error_without_success_rewrite(native_office_context, monkeypatch):
    import sys
    async def failed(*, background, **kwargs):
        return "Error: worker did not complete"
    monkeypatch.setattr(sys.modules["open_webui.utils.subagents"], "delegate", failed)
    assert native_handoff(native_office_context) == "Error: worker did not complete"


def test_native_office_accepts_stock_session_per_model_metadata_copy(native_office_context):
    state = native_office_context
    state["request"].state.metadata = dict(state["metadata"])
    assert native_handoff(state).startswith("Native child completed")


@pytest.fixture
def native_generic_context(native_office_context, monkeypatch):
    import sys
    import types
    state = native_office_context

    class CommunityOwner:
        valves = types.SimpleNamespace(DEFAULT_MODEL="corporate-office-worker", AVAILABLE_TOOL_IDS="",
            EXCLUDED_TOOL_IDS="excluded", MAX_PARALLEL_AGENTS=2)
        UserValves = types.SimpleNamespace
        async def run_sub_agent(self, description, prompt, __request__=None, __metadata__=None,
                                __user__=None, __messages__=None, __model__=None):
            raise AssertionError("The community RAM loop must not execute")
        async def run_parallel_sub_agents(self, tasks, __request__=None, __metadata__=None,
                                         __user__=None, __messages__=None, __model__=None):
            raise AssertionError("The community RAM loop must not execute")
    state["owner"] = CommunityOwner()
    metadata = state["metadata"]
    metadata.update(chat_id="saved-chat", session_id="ui", model={"id": "lead-model"},
        tool_ids=["selected", "excluded", "corporate_document_delegation"], skill_ids=["selected-skill"],
        terminal_id="selected-terminal", tool_servers=[{"url": "https://selected.invalid"}])
    state["params"].update(__messages__=[{"role": "system", "content": "Selected pinned skill"},
        {"role": "user", "content": "LEAD-ONLY history"}], prompt="Generic analysis without a corporate template")
    state["metadata_before"] = copy.deepcopy(metadata)
    state["normalizations"] = []

    def normalize(tasks):
        state["normalizations"].append(tasks)
        return (None, state["normalizer_error"]) if "normalizer_error" in state else (copy.deepcopy(tasks), None)
    # These are the installed community Tool helper seams. Their own parsing is
    # not reimplemented here; test the adapter's exact use and error pass-through.
    scope = CommunityOwner.run_sub_agent.__globals__
    monkeypatch.setitem(scope, "coerce_user_valves", lambda raw, cls: types.SimpleNamespace(SYSTEM_PROMPT="Generic UserValves instructions"))
    monkeypatch.setitem(scope, "extract_skill_ids", lambda messages: ["selected-skill"])
    monkeypatch.setitem(scope, "normalize_parallel_sub_agent_tasks", normalize)
    plugin = types.ModuleType("open_webui.utils.plugin")
    plugin.get_tools_cache = lambda request: {"corporate_document_delegation": state["owner"]}
    monkeypatch.setitem(sys.modules, "open_webui.utils.plugin", plugin)
    return state


def test_native_generic_keeps_worker_context_access_sources_and_fresh_task_semantics(native_generic_context):
    state = native_generic_context
    before = copy.deepcopy(state["metadata"])
    result = asyncio.run(MODULE._native_generic_delegate(state["owner"].run_sub_agent,
        state["params"], state["metadata"], {"id": "user"}))
    assert json.loads(result)["result"].startswith("Native child completed")
    call = state["delegates"][0]
    child = call["metadata"]
    assert call["task"] == state["params"]["prompt"] and call["context"] == "" and call["background"] is False
    assert child["model_id"] == "corporate-office-worker" and child["tool_ids"] == ["selected"]
    assert child["skill_ids"] == ["selected-skill"] and child["files"] == before["files"]
    assert child["terminal_id"] == "selected-terminal" and child["tool_servers"] == before["tool_servers"]
    assert child["features"] == before["features"] and child["chat_context"]["skill_versions"] == before["chat_context"]["skill_versions"]
    assert child["chat_context"]["owui_budget_root"] == "signed-parent"
    assert child["chat_context"]["messages"] == [{"role": "system", "content": "Generic UserValves instructions"}]
    assert "LEAD-ONLY" not in json.dumps(child) and "params" not in child["chat_context"]
    assert (call["parent_chat_id"], call["parent_message_id"]) == ("saved-chat", "parent-answer")
    assert state["metadata"] == before and state["access"][0][:2] == ("user", "corporate-office-worker")


def test_native_014_generic_preserves_parent_model_tools_rules_and_params(native_generic_context, native_014_delegate):
    state = native_generic_context
    state["metadata"]["model_id"] = "lead-model"
    before = copy.deepcopy(state["metadata"])
    result = asyncio.run(MODULE._native_generic_delegate(state["owner"].run_sub_agent,
        state["params"], state["metadata"], {"id": "user"}))
    assert json.loads(json.loads(result)["result"])["status"] == "dispatched"
    call = state["delegates"][0]
    assert call["metadata"] == before and call["metadata"] is not state["metadata"]
    assert call["model_id"] == "corporate-office-worker" and call["context"] == ""
    assert call["metadata"]["chat_context"]["params"] == before["chat_context"]["params"]
    assert call["metadata"]["chat_context"]["messages"] == before["chat_context"]["messages"]
    assert state["metadata"] == before


@pytest.mark.parametrize("fixed_worker", [False, True])
@pytest.mark.parametrize("cold_cache", [False, True])
def test_native_014_effective_child_tools_follow_compatible_profile_without_parent_mutation(
    native_generic_context, native_014_delegate, monkeypatch, fixed_worker, cold_cache,
):
    import sys
    import types
    from unittest.mock import AsyncMock
    state = native_generic_context
    state["owner"].valves.DEFAULT_MODEL = "corporate-office-worker" if fixed_worker else ""
    state["owner"].valves.AVAILABLE_TOOL_IDS = "server:officecli,excluded" if fixed_worker else ""
    state["metadata"]["model"] = {"id": "lead-model" if fixed_worker else "corporate-office-worker"}
    state["metadata"]["tool_ids"] = (["server:officecli", "excluded", "corporate_document_delegation"]
                                       if fixed_worker else ["server:officecli"])
    before = copy.deepcopy(state["metadata"])
    if cold_cache:
        monkeypatch.setattr(sys.modules["open_webui.utils.plugin"], "get_tools_cache", lambda request: {})
        tools = types.ModuleType("open_webui.models.tools")
        tools.Tools = types.SimpleNamespace(get_tool_valves_by_id=AsyncMock(return_value=vars(state["owner"].valves)))
        monkeypatch.setitem(sys.modules, tools.__name__, tools)

    async def scenario():
        await MODULE._native_generic_delegate(state["owner"].run_sub_agent, state["params"], state["metadata"], {"id": "user"})
        call = state["delegates"][0]
        # Stock 0.14 delegate inherits these IDs, then main invokes the child
        # inlet before resolving them. Assert that resulting request's scope.
        child = {**copy.deepcopy(call["metadata"]), "internal": True, "subagent": True}
        body = {"model": call["model_id"] or child["model"]["id"], "tool_ids": list(child["tool_ids"])}
        instance = configured_filter()
        instance.valves.native_corporate_delegation = True
        await instance.inlet(body, __metadata__=child, __request__=state["request"])
        assert body["tool_ids"] == child["tool_ids"] == ["server:officecli"]
        assert call["metadata"] == before and call["metadata"] is not state["metadata"]
        assert state["metadata"] == before

    asyncio.run(scenario())


@pytest.mark.parametrize("incompatible", ["excluded", "available", "inherited_excluded"])
def test_native_014_incompatible_tool_controls_fail_before_dispatch(
    native_generic_context, native_014_delegate, monkeypatch, incompatible,
):
    import sys
    from unittest.mock import AsyncMock
    state = native_generic_context
    if incompatible == "excluded":
        state["profile"].meta["toolIds"].append("excluded")
    elif incompatible == "available":
        state["owner"].valves.AVAILABLE_TOOL_IDS = "required-tool"
    else:
        state["owner"].valves.DEFAULT_MODEL = ""
        state["models"]["lead-model"] = {"id": "lead-model"}
        monkeypatch.setattr(sys.modules["open_webui.models.models"].Models, "get_model_by_id", AsyncMock(return_value=None))
    before = copy.deepcopy(state["metadata"])
    with pytest.raises(ValueError, match="native worker profile.*tool|tool.*native worker profile"):
        asyncio.run(MODULE._native_generic_delegate(state["owner"].run_sub_agent, state["params"], state["metadata"], {"id": "user"}))
    assert state["delegates"] == [] and state["metadata"] == before


@pytest.mark.parametrize("restricted", [False, True])
def test_native_014_direct_model_keeps_compatible_native_inheritance(
    native_generic_context, native_014_delegate, monkeypatch, restricted,
):
    import sys
    from unittest.mock import AsyncMock
    state = native_generic_context
    state["owner"].valves.DEFAULT_MODEL = state["owner"].valves.EXCLUDED_TOOL_IDS = ""
    if restricted:
        state["owner"].valves.AVAILABLE_TOOL_IDS = "selected"
        state["owner"].valves.EXCLUDED_TOOL_IDS = "excluded"
        state["metadata"]["tool_ids"] = ["selected"]
    state["models"]["lead-model"] = {"id": "lead-model"}
    monkeypatch.setattr(sys.modules["open_webui.models.models"].Models, "get_model_by_id", AsyncMock(return_value=None))
    before = copy.deepcopy(state["metadata"])

    async def scenario():
        await MODULE._native_generic_delegate(state["owner"].run_sub_agent, state["params"], state["metadata"], {"id": "user"})
        child = {**copy.deepcopy(state["delegates"][0]["metadata"]), "internal": True, "subagent": True}
        body = {"model": "lead-model", "tool_ids": list(child["tool_ids"])}
        instance = configured_filter()
        instance.valves.native_corporate_delegation = True
        await instance.inlet(body, __metadata__=child, __request__=state["request"])
        assert body["tool_ids"] == child["tool_ids"] == before["tool_ids"]
        assert state["metadata"] == before

    asyncio.run(scenario())


def test_native_014_unbound_community_controls_do_not_change_builtin_delegate_child(
    native_generic_context, native_014_delegate, monkeypatch,
):
    import sys
    from unittest.mock import AsyncMock
    state = native_generic_context
    state["owner"].valves.DEFAULT_MODEL = ""
    state["owner"].valves.AVAILABLE_TOOL_IDS = "unrelated-community-tool"
    lookup = AsyncMock(side_effect=AssertionError("An unrelated native child must keep its own tool selection"))
    monkeypatch.setattr(sys.modules["open_webui.models.models"].Models, "get_model_by_id", lookup)
    child = {**copy.deepcopy(state["metadata"]), "internal": True, "subagent": True, "tool_ids": ["calendar"]}
    before = copy.deepcopy(child)
    body = {"model": "calendar-worker", "tool_ids": ["calendar"]}
    instance = configured_filter()
    instance.valves.native_corporate_delegation = True
    asyncio.run(instance.inlet(body, __metadata__=child, __request__=state["request"]))
    assert child == before and body["tool_ids"] == ["calendar"]
    lookup.assert_not_awaited()


@pytest.mark.parametrize("scoped_profile", [False, True])
def test_native_014_custom_user_system_needs_existing_scoped_profile(native_generic_context, native_014_delegate, monkeypatch, scoped_profile):
    import types
    state = native_generic_context
    custom = "Private worker instructions owned by this caller"
    source = state["owner"].run_sub_agent.__func__.__globals__
    monkeypatch.setitem(source, "coerce_user_valves", lambda raw, cls: types.SimpleNamespace(
        SYSTEM_PROMPT=custom if raw.get("custom_system") else "Canonical default worker instructions"))
    state["profile"].params = {"system": custom if scoped_profile else "Existing native profile instructions"}
    call = MODULE._native_generic_delegate(state["owner"].run_sub_agent, state["params"], state["metadata"],
        {"id": "user", "valves": {"custom_system": True}})
    if scoped_profile:
        asyncio.run(call)
        assert len(state["delegates"]) == 1
    else:
        with pytest.raises(ValueError, match="scoped native worker profile"):
            asyncio.run(call)
        assert state["delegates"] == []


@pytest.mark.parametrize("selector", ["valve", "metadata", "injected"])
def test_native_generic_preserves_existing_worker_selector_priority(native_generic_context, selector):
    state = native_generic_context
    if selector != "valve": state["owner"].valves.DEFAULT_MODEL = ""
    state["metadata"]["model"] = {"id": "corporate-office-worker" if selector == "metadata" else "unused-lead"}
    if selector == "injected": state["metadata"].pop("model")
    params = {**state["params"], "__model__": {"id": "corporate-office-worker" if selector == "injected" else "unused-injected"}}
    state["owner"].valves.AVAILABLE_TOOL_IDS = "replacement,excluded,corporate_document_delegation"
    asyncio.run(MODULE._native_generic_delegate(state["owner"].run_sub_agent, params, state["metadata"], {"id": "user"}))
    assert state["delegates"][0]["metadata"]["model_id"] == "corporate-office-worker"
    assert state["delegates"][0]["metadata"]["tool_ids"] == ["replacement"]


def test_native_generic_preserves_native_foreground_truncation_notice(native_generic_context, monkeypatch):
    import sys
    state = native_generic_context
    native = "bounded\n\n[output truncated]"
    async def truncated(*, background, **kwargs):
        return native
    monkeypatch.setattr(sys.modules["open_webui.utils.subagents"], "delegate", truncated)
    result = asyncio.run(MODULE._native_generic_delegate(state["owner"].run_sub_agent,
        state["params"], state["metadata"], {"id": "user"}))
    assert json.loads(result)["result"] == native


@pytest.mark.parametrize("mutation", ["foreign_actor", "foreign_root", "auxiliary", "direct", "denied", "unsaved", "missing_answer"])
def test_native_generic_rejects_wrong_parent_authority_before_child(native_generic_context, mutation):
    state = native_generic_context
    if mutation == "foreign_actor": state["metadata"]["user_id"] = "foreign"
    elif mutation == "foreign_root": state["metadata"]["chat_context"]["owui_budget_root"] = "foreign-root"
    elif mutation == "auxiliary": state["metadata"]["task"] = "sub_agent"
    elif mutation == "direct": state["metadata"]["direct"] = True
    elif mutation == "denied": state["deny_model"] = True
    elif mutation == "unsaved": state["metadata"]["chat_id"] = "local:unsaved"
    elif mutation == "missing_answer": state["metadata"].pop("message_id")
    with pytest.raises((ValueError, PermissionError)):
        asyncio.run(MODULE._native_generic_delegate(state["owner"].run_sub_agent,
            state["params"], state["metadata"], {"id": "user"}))
    assert state["delegates"] == []


def test_native_generic_parallel_keeps_input_order_native_results_errors_and_metadata_isolation(native_generic_context, monkeypatch):
    import sys
    state = native_generic_context
    async def scenario():
        second = asyncio.Event()
        async def delegate(*, background, **kwargs):
            state["delegates"].append({**kwargs, "background": background})
            if kwargs["task"] == "First task":
                await second.wait()
                return "First complete native foreground summary"
            second.set()
            raise RuntimeError("Second worker failed")
        monkeypatch.setattr(sys.modules["open_webui.utils.subagents"], "delegate", delegate)
        tasks = [{"description": "Иван Петров", "prompt": "First task"}, {"description": "Second", "prompt": "Second task"}]
        result = json.loads(await MODULE._native_generic_delegate(state["owner"].run_parallel_sub_agents,
            {**state["params"], "tasks": tasks}, state["metadata"], {"id": "user"}))
        assert [item["description"] for item in result["results"]] == ["Иван Петров", "Second"]
        assert result["results"][0]["result"] == "First complete native foreground summary"
        assert result["results"][1] == {"description": "Second", "error": "Second worker failed"}
        assert state["normalizations"] == [tasks]
        assert state["delegates"][0]["metadata"] == state["delegates"][1]["metadata"]
        assert state["delegates"][0]["metadata"] is not state["delegates"][1]["metadata"]
        assert state["metadata"] == state["metadata_before"]
    asyncio.run(scenario())


def test_native_generic_parallel_reuses_installed_validation_and_batch_limit(native_generic_context):
    state = native_generic_context
    async def invoke(tasks):
        return await MODULE._native_generic_delegate(state["owner"].run_parallel_sub_agents,
            {**state["params"], "tasks": tasks}, state["metadata"], {"id": "user"})
    assert json.loads(asyncio.run(invoke([{}] * 3)))["max_parallel_agents"] == 2
    assert state["normalizations"] == []
    state["normalizer_error"] = '{"error":"actual installed validator error"}'
    assert asyncio.run(invoke([{}])) == state["normalizer_error"]
    del state["normalizer_error"]
    assert json.loads(asyncio.run(invoke([]))) == {"error": "tasks array is empty"}
    assert state["delegates"] == [] and state["access"] == []


@pytest.mark.parametrize("enabled,lookalike", [(False, False), (True, True), (True, False)])
def test_native_generic_filter_only_wraps_exact_cached_owner_and_keeps_schema(native_generic_context, enabled, lookalike):
    state = native_generic_context
    async def scenario():
        actual = state["owner"]
        owner = type(actual)() if lookalike else actual
        tools = {}
        for name in ("run_sub_agent", "run_parallel_sub_agents"):
            function = await state["bind"](getattr(owner, name), {"__request__": state["request"],
                "__metadata__": state["metadata"], "__user__": {"id": "user"}, "__messages__": []})
            tools[name] = {"tool_id": "corporate_document_delegation", "spec": {"name": name}, "callable": function}
        state["metadata"]["tools"] = tools
        original = {key: tool["callable"] for key, tool in tools.items()}
        instance = configured_filter()
        instance.valves.native_corporate_delegation = enabled
        body = {"model": "manual-generic-model", "tools": [{"type": "function", "function": tool["spec"]} for tool in tools.values()]}
        before = copy.deepcopy(body)
        await instance.request(body, __metadata__=state["metadata"], __user__={"id": "user"})
        assert body == before
        for name, tool in tools.items():
            assert (tool["callable"] is not original[name]) is (enabled and not lookalike)
        if enabled and not lookalike:
            guarded = tools["run_sub_agent"]["callable"]
            await instance.request(body, __metadata__=state["metadata"], __user__={"id": "user"})
            assert tools["run_sub_agent"]["callable"] is guarded
            result = await guarded(description="Generic task", prompt="Unrelated ordinary analysis")
            assert json.loads(result)["result"].startswith("Native child completed")
    asyncio.run(scenario())


@pytest.mark.parametrize("route", ["saved_no_sid", "unsaved", "direct", "task"])
def test_native_generic_no_sid_uses_saved_context_and_unsupported_routes_never_fall_into_ram_loop(native_generic_context, route):
    state = native_generic_context
    metadata = state["metadata"]
    metadata.pop("session_id")
    if route == "unsaved": metadata["chat_id"] = "local:unsaved"
    elif route == "direct": metadata["direct"] = True
    elif route == "task": metadata["task"] = "sub_agent"
    async def scenario():
        function = await state["bind"](state["owner"].run_sub_agent, {"__request__": state["request"],
            "__metadata__": metadata, "__user__": {"id": "user"}, "__messages__": []})
        tool = {"tool_id": "corporate_document_delegation", "spec": {"name": "run_sub_agent"}, "callable": function}
        metadata["tools"] = {"run_sub_agent": tool}
        instance = configured_filter()
        instance.valves.native_corporate_delegation = True
        await instance.request({"model": "manual-generic-model"}, __metadata__=metadata, __user__={"id": "user"})
        assert tool["callable"] is not function
        if route == "saved_no_sid":
            result = await tool["callable"](description="Generic task", prompt="Saved API continuation")
            assert json.loads(result)["result"].startswith("Native child completed")
            assert "session_id" not in state["delegates"][0]["metadata"]
        else:
            with pytest.raises(ValueError, match="signed parent turn"):
                await tool["callable"](description="Generic task", prompt="Unsupported turn")
            assert state["delegates"] == []
    asyncio.run(scenario())


@pytest.mark.parametrize("session", [True, False])
def test_existing_office_guard_selects_native_branch_after_real_tasks_guard(native_office_context, session):
    state = native_office_context
    metadata = state["metadata"]
    metadata.update(chat_id="saved-chat", session_id="ui", **{MODULE.WORKFLOW_REQUEST_MARKER: True})
    if not session: metadata.pop("session_id")
    async def scenario():
        bound = await state["bind"](state["owner"].run_sub_agent, {
            "__request__": state["request"], "__metadata__": metadata,
            "__user__": {"id": "user"}, "__messages__": [],
        })
        metadata["tools"] = {"run_sub_agent": {"tool_id": "corporate_document_delegation",
            "spec": generic_delegation_spec(), "callable": bound}}
        instance = configured_filter()
        instance.valves.native_corporate_delegation = True
        await instance.request({"model": "gpt-6-luna"}, __metadata__=metadata, __user__={"id": "user"})
        function = metadata["tools"]["run_sub_agent"]["callable"]
        with pytest.raises(ValueError, match="create_tasks"):
            await function(description="Fill template", prompt=state["params"]["prompt"])
        assert state["delegates"] == []
        state["tasks"] = [{"content": "Fill and verify", "status": "in_progress"}]
        assert (await function(description="Fill template", prompt=state["params"]["prompt"])).startswith("Native child completed")
        assert state["delegates"][0]["parent_chat_id"] == "saved-chat"
    asyncio.run(scenario())


def test_template_handoff_uses_authorized_pinned_complete_snapshot_without_parent_mutation(native_template_context):
    state = native_template_context
    root = state["snapshots"][("template-a", "read-v")]["content"]
    messages = [{"role": "system", "content": "Parent root"},
                {"role": "tool", "content": root}]  # view_skill results are not transferable system tags.
    before, metadata_before = copy.deepcopy(messages), copy.deepcopy(state["metadata"])
    result = handoff(state, messages=messages)
    assert messages == before and state["metadata"] == metadata_before
    assert result[-1]["role"] == "system" and result[-1]["content"].count(root) == 1
    assert 'name="Pinned &quot;template-a&quot;"' in result[-1]["content"]
    assert "Preserve the note and footer." in result[-1]["content"]
    assert ("template-a", "read-v") in state["snapshot_reads"]
    assert all(user == "user" for sid, user in state["skill_reads"])
    result[0]["content"] = "Child change"
    assert messages == before


@pytest.mark.parametrize("where", ["prompt", "system"])
def test_template_handoff_does_not_duplicate_already_complete_transfer(native_template_context, where):
    state = native_template_context
    root = state["snapshots"][("template-a", "read-v")]["content"]
    tag = f'<skill id="template-a" name="Pinned">\n{root}\n</skill>'
    messages = [{"role": "system", "content": tag if where == "system" else "Parent root"}]
    prompt = root if where == "prompt" else "Fill agreed facts"
    result = handoff(state, prompt, messages)
    assert result == messages and result is not messages
    assert prompt.count(root) + sum(message["content"].count(root) for message in result) == 1


def test_template_selection_requires_explicit_exact_id_when_multiple_read(native_template_context):
    state = native_template_context
    state["snapshots"][("template-b", "b-v")] = state["published"]("template-b")
    state["metadata"]["chat_context"]["skill_versions"]["template-b"] = "b-v"
    for prompt in ("Fill the last template", "template-a-extra", "template-a and template-b"):
        with pytest.raises(ValueError, match="exactly one Skill ID"):
            handoff(state, prompt)
    result = handoff(state, "Use Skill `template-a` with these agreed facts")
    assert state["snapshots"][("template-a", "read-v")]["content"] in result[-1]["content"]
    assert state["snapshots"][("template-b", "b-v")]["content"] not in result[-1]["content"]


@pytest.mark.parametrize("failure", ["no_template", "denied", "inactive", "missing_pin", "mismatched_file",
                                      "supporting_file", "encoded", "too_large", "invalid_binding"])
def test_template_handoff_fails_before_delegation_on_incomplete_or_unauthorized_source(native_template_context, failure):
    state = native_template_context
    template = state["snapshots"][("template-a", "read-v")]
    if failure == "no_template": state["metadata"]["chat_context"]["skill_versions"].pop("template-a")
    elif failure == "denied": state["denied"].add("template-a")
    elif failure == "inactive": state["inactive"].add("template-a")
    elif failure == "missing_pin": state["snapshots"].pop(("template-a", "read-v"))
    elif failure == "mismatched_file": template["data"]["files"][0]["content"] = "Different"
    elif failure == "supporting_file": template["data"]["files"].append({"path": "map.md", "content": "Additional rules"})
    elif failure == "encoded": template["data"]["files"][0]["encoding"] = "base64"
    elif failure == "too_large":
        template["content"] = "x" * 100001 + template["content"]
        template["data"]["files"][0]["content"] = template["content"]
    elif failure == "invalid_binding": template["content"] = template["content"].replace("/source-template-a/content", "/foreign/content")
    with pytest.raises((ValueError, state["native_http_error"])):
        handoff(state)
    assert not state["writes"]


@pytest.mark.parametrize("kind", ["duplicate_prompt", "duplicate_system", "prompt_and_system", "partial_tag", "untagged_system", "foreign_tag", "body_id"])
def test_template_handoff_rejects_conflicting_transfer_context(native_template_context, kind):
    state = native_template_context
    root = state["snapshots"][("template-a", "read-v")]["content"]
    tag = f'<skill id="template-a" name="Pinned">\n{root}\n</skill>'
    prompt, content = "Agreed facts", "Parent root"
    if kind == "duplicate_prompt": prompt = root * 2
    elif kind == "duplicate_system": content = tag * 2
    elif kind == "prompt_and_system": prompt, content = root, tag
    elif kind == "partial_tag": content = '<skill id="template-a" name="Pinned">\nShort excerpt\n</skill>'
    elif kind == "foreign_tag": content = f'<skill id="other-skill" name="Other">\n{root}\n</skill>'
    elif kind == "body_id": content = f'<skill id="other-skill" name="Other">\nid="template-a"\n{root}\n</skill>'
    else: content = root
    with pytest.raises(ValueError):
        handoff(state, prompt, [{"role": "system", "content": content}])


def test_corporate_guard_transfers_only_temporary_fresh_messages_and_keeps_public_prompt(native_template_context):
    state = native_template_context
    state["tasks"] = [{"content": "Fill and verify", "status": "in_progress"}]
    parent = [{"role": "system", "content": "Fresh parent root"}]
    async def delegate(description, prompt, __messages__=None, __metadata__=None, __user__=None):
        state["writes"].append((description, prompt, copy.deepcopy(__messages__)))
        __messages__[0]["content"] = "Child-only modification"
        return "delegated"
    async def scenario():
        metadata = {**state["metadata"], MODULE.WORKFLOW_REQUEST_MARKER: True,
                    "session_id": "ui", "chat_id": "saved-chat", "tools": {}}
        tool = {"tool_id": "corporate_document_delegation", "spec": {"name": "run_sub_agent"},
                "callable": await state["bind"](delegate, {"__messages__": [{"role": "system", "content": "Stale"}],
                                                         "__metadata__": metadata, "__user__": {"id": "user"}})}
        metadata["tools"]["run_sub_agent"] = tool
        factory_callable = tool["callable"]
        instance = configured_filter()
        await instance.request({"model": "gpt-6-luna"}, __metadata__=metadata, __user__={"id": "user"})
        guarded = metadata["tools"]["run_sub_agent"]["callable"]
        await instance.request({"model": "gpt-6-luna"}, __metadata__=metadata, __user__={"id": "user"})
        assert metadata["tools"]["run_sub_agent"]["callable"] is guarded
        assert tool["callable"] is factory_callable
        fresh = await state["bind"](guarded.__function__, {**guarded.__extra_params__, "__messages__": parent})
        for _ in range(2):
            assert await fresh(description="Fill", prompt="Exact agreed facts") == "delegated"
        assert parent == [{"role": "system", "content": "Fresh parent root"}]
        root = state["snapshots"][("template-a", "read-v")]["content"]
        for description, prompt, messages in state["writes"]:
            assert (description, prompt) == ("Fill", "Exact agreed facts")
            assert messages[0] == parent[0]
            assert messages[-1]["content"].count(root) == 1
    asyncio.run(scenario())


def test_unrelated_delegation_owner_does_not_receive_corporate_skill_handoff(native_template_context):
    state = native_template_context
    state["tasks"] = [{"content": "Other task", "status": "pending"}]
    async def delegate(prompt, __messages__=None):
        state["writes"].append(__messages__)
        return "delegated"
    async def scenario():
        parent = [{"role": "system", "content": "Other context"}]
        tool = {"tool_id": "other", "spec": {"name": "run_sub_agent"},
                "callable": await state["bind"](delegate, {"__messages__": parent})}
        metadata = {MODULE.WORKFLOW_REQUEST_MARKER: True, "session_id": "ui", "chat_id": "saved-chat",
                    "tools": {"run_sub_agent": tool}}
        await configured_filter().request({"model": "gpt-6-luna"}, __metadata__=metadata, __user__={"id": "user"})
        assert await tool["callable"](prompt="Other task") == "delegated"
        assert state["writes"] == [parent] and not state["skill_reads"]
    asyncio.run(scenario())


def test_ordinary_office_delegation_without_template_is_blocked_before_original_call(native_template_context):
    state = native_template_context
    state["tasks"] = [{"content": "Create ordinary presentation", "status": "pending"}]
    state["metadata"]["chat_context"]["skill_versions"].pop("template-a")
    async def delegate(description, prompt, __messages__=None, __metadata__=None):
        state["writes"].append(prompt)
        return "must not run"
    async def scenario():
        metadata = {**state["metadata"], MODULE.WORKFLOW_REQUEST_MARKER: True,
                    "session_id": "ui", "chat_id": "saved-chat", "tools": {}}
        tool = {"tool_id": "corporate_document_delegation", "spec": {"name": "run_sub_agent"},
                "callable": await state["bind"](delegate, {"__messages__": [], "__metadata__": metadata})}
        metadata["tools"]["run_sub_agent"] = tool
        await configured_filter().request({"model": "gpt-6-sol"}, __metadata__=metadata, __user__={"id": "user"})
        with pytest.raises(ValueError, match="Use OfficeCLI tools directly for ordinary Office files"):
            await metadata["tools"]["run_sub_agent"]["callable"](description="Create slides", prompt="Make an ordinary PPTX")
        assert not state["writes"]
    asyncio.run(scenario())


def test_published_original_direct_write_is_blocked_after_tasks_before_side_effect(native_template_context):
    state = native_template_context
    async def remote(**kwargs):
        state["writes"].append(kwargs)
        return "written"
    async def scenario():
        metadata = {**state["metadata"], MODULE.WORKFLOW_REQUEST_MARKER: True,
                    "session_id": "ui", "chat_id": "saved-chat", "tools": {}}
        tool = {"tool_id": MODULE.OFFICECLI_TOOL_ID, "spec": {"name": "apply_office_batch"},
                "callable": await state["bind"](remote, {})}
        metadata["tools"]["apply_office_batch"] = tool
        instance = configured_filter()
        await instance.request({"model": "gpt-6-luna"}, __metadata__=metadata, __user__={"id": "user"})
        guarded = tool["callable"]
        await instance.request({"model": "gpt-6-luna"}, __metadata__=metadata, __user__={"id": "user"})
        assert tool["callable"] is not guarded and tool["callable"]._office_guard_original is remote
        guarded = tool["callable"]
        fresh = await state["bind"](guarded.__function__, guarded.__extra_params__)
        commands = [{"command": "set", "path": "/body/p[1]"}] * 2
        with pytest.raises(ValueError, match="create_tasks"):
            await fresh(file_id="source-template-a", commands=commands)
        assert not state["writes"] and not state["snapshot_reads"]
        state["tasks"] = [{"content": "Fill agreed template", "status": "pending"}]
        before = copy.deepcopy(metadata["chat_context"])
        with pytest.raises(ValueError, match="Use run_sub_agent.*template-a"):
            await fresh(file_id="source-template-a", commands=commands)
        assert not state["writes"]
        assert ("template-a", "read-v") in state["snapshot_reads"]
        assert metadata["chat_context"] == before
        # A completed copy has its own ID and stays on the ordinary edit route.
        assert await fresh(file_id="filled-copy-id", commands=commands) == "written"
        state["tasks"] = []
        assert await fresh(file_id="ordinary-file-id", commands=commands[:1]) == "written"
        assert [write["file_id"] for write in state["writes"]] == ["filled-copy-id", "ordinary-file-id"]
        with pytest.raises(ValueError, match="Use run_sub_agent"):
            await fresh(file_id="source-template-a", commands=commands[:1])
        # Reading the authorized native authoring owner enables revisions without
        # granting a role/profile blanket bypass or skipping the Tasks policy.
        metadata["chat_context"]["skill_versions"]["corporate-template-authoring"] = "author-v"
        state["snapshots"][("corporate-template-authoring", "author-v")] = {"content": "Native authoring workflow"}
        assert await fresh(file_id="source-template-a", commands=commands[:1]) == "written"
        with pytest.raises(ValueError, match="create_tasks"):
            await fresh(file_id="source-template-a", commands=commands)
    asyncio.run(scenario())


def test_direct_template_check_does_not_guess_unread_binding_or_missing_file_id(native_template_context):
    state = native_template_context
    state["metadata"]["chat_context"]["skill_versions"].pop("template-a")
    # The template exists in native storage fixtures, but was not read/pinned.
    asyncio.run(MODULE._require_corporate_template_route("source-template-a", state["metadata"], {"id": "user"}))
    before = list(state["skill_reads"])
    asyncio.run(MODULE._require_corporate_template_route(None, state["metadata"], {"id": "user"}))
    assert state["skill_reads"] == before


def test_same_named_other_owner_direct_edit_keeps_original_route(native_template_context):
    state = native_template_context
    async def write(file_id, commands):
        state["writes"].append(file_id)
        return "written"
    async def scenario():
        tool = {"tool_id": "other", "spec": {"name": "apply_office_batch"},
                "callable": await state["bind"](write, {})}
        metadata = {**state["metadata"], MODULE.WORKFLOW_REQUEST_MARKER: True,
                    "session_id": "ui", "chat_id": "saved-chat", "tools": {"apply_office_batch": tool}}
        await configured_filter().request({"model": "gpt-6-luna"}, __metadata__=metadata, __user__={"id": "user"})
        assert await tool["callable"](file_id="source-template-a", commands=[{"command": "set", "path": "/body/p[1]"}]) == "written"
        assert state["writes"] == ["source-template-a"] and not state["skill_reads"]
    asyncio.run(scenario())


@pytest.mark.parametrize("condition", ["inactive", "denied", "missing_snapshot"])
def test_unrelated_native_pins_do_not_block_ordinary_or_filled_copy_edits(native_template_context, condition):
    state = native_template_context
    state["metadata"]["chat_context"]["skill_versions"]["unrelated"] = "old-v"
    state["snapshots"][("unrelated", "old-v")] = {"content": "Unrelated read-only instructions"}
    if condition == "inactive": state["inactive"].add("unrelated")
    elif condition == "denied": state["denied"].add("unrelated")
    else: state["snapshots"].pop(("unrelated", "old-v"))
    for file_id in ("ordinary-file", "filled-copy-id"):
        asyncio.run(MODULE._require_corporate_template_route(file_id, state["metadata"], {"id": "user"}))
    # An authorized original still has an exact binding despite unrelated pins.
    with pytest.raises(ValueError, match="Use run_sub_agent"):
        asyncio.run(MODULE._require_corporate_template_route("source-template-a", state["metadata"], {"id": "user"}))


@pytest.mark.parametrize("condition", ["valid", "not_read", "denied", "inactive", "missing_snapshot", "empty_snapshot"])
def test_only_authorized_active_pinned_authoring_owner_exempts_original_route(native_template_context, condition):
    state = native_template_context
    pins = state["metadata"]["chat_context"]["skill_versions"]
    if condition != "not_read":
        pins["corporate-template-authoring"] = "author-read-v"
    state["snapshots"][("corporate-template-authoring", "author-read-v")] = {"content": "Prepare, agree and publish corporate templates"}
    if condition == "denied": state["denied"].add("corporate-template-authoring")
    elif condition == "inactive": state["inactive"].add("corporate-template-authoring")
    elif condition == "missing_snapshot": state["snapshots"].pop(("corporate-template-authoring", "author-read-v"))
    elif condition == "empty_snapshot": state["snapshots"][("corporate-template-authoring", "author-read-v")]["content"] = " "
    if condition == "valid":
        asyncio.run(MODULE._require_corporate_template_route("source-template-a", state["metadata"], {"id": "user"}))
        assert ("corporate-template-authoring", "author-read-v") in state["snapshot_reads"]
    else:
        # Admin status does not turn consumer filling into an authoring workflow.
        with pytest.raises(ValueError, match="Use run_sub_agent"):
            asyncio.run(MODULE._require_corporate_template_route("source-template-a", state["metadata"], {"id": "user", "role": "admin"}))


def test_inactive_known_original_stays_gated_but_unexpected_native_errors_are_not_hidden(native_template_context):
    state = native_template_context
    state["inactive"].add("template-a")
    with pytest.raises(ValueError, match="Use run_sub_agent"):
        asyncio.run(MODULE._require_corporate_template_route("source-template-a", state["metadata"], {"id": "user"}))
    state["metadata"]["chat_context"]["skill_versions"]["unrelated"] = "old-v"
    state["native_errors"]["unrelated"] = state["native_http_error"](500, "Native storage unavailable")
    with pytest.raises(state["native_http_error"]) as failure:
        asyncio.run(MODULE._require_corporate_template_route("ordinary-file", state["metadata"], {"id": "user"}))
    assert failure.value.status_code == 500

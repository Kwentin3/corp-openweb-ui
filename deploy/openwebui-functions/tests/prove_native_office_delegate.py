"""Run inside pinned isolated WebUI; provider and Office IO are fixed leaves.

Exercises the actual Office Filter, native tool resolver, delegate, main,
model params, Skills, auth/root signer, tool loop and Chats/SQLite. No gateway,
receipt, real Office bytes, browser or paid-provider acceptance is claimed.
"""
from __future__ import annotations

import argparse
import asyncio
import copy
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import tempfile
from unittest.mock import patch
from uuid import uuid4

SECRET = "synthetic-native-office-proof-only-at-least32"
PARENT = "synthetic-office-lead"
SKILL = "synthetic-published-template"
TOOL = "corporate_document_delegation"
FIXED_RESULT = "Fixed accepted native Office tool result 623."
READ = [{"principal_type": "user", "principal_id": "*", "permission": "read"}]
TOOL_SOURCE = '''
from pydantic import BaseModel
class Tools:
    class Valves(BaseModel):
        DEFAULT_MODEL: str = "corporate-office-worker"
    def __init__(self):
        self.valves = self.Valves()
    async def run_sub_agent(self, description: str, prompt: str, __request__=None,
                            __metadata__=None, __user__=None, __messages__=None):
        """Fill the selected published corporate DOCX template."""
        raise AssertionError("Community loop was unexpectedly called")
'''


class Proof:
    def __init__(self, args):
        self.args = args
        self.report = {"scope": __doc__, "checks": [], "provider_payloads": [], "child_inputs": []}
        self.rounds = {}
        self.responses = []

    def check(self, name, condition):
        if not condition:
            raise AssertionError(name)
        self.report["checks"].append(name)
        print("PASS: " + name, flush=True)

    async def prepare(self):
        import open_webui.main as main
        from open_webui.models.auths import Auths
        from open_webui.models.models import Models, ModelForm
        from open_webui.models.skills import Skills, SkillForm
        from open_webui.models.functions import Functions, FunctionForm, FunctionMeta
        from open_webui.models.tools import Tools, ToolForm, ToolMeta
        from open_webui.models.chats import Chats, ChatForm
        from open_webui.models.config import Config
        from open_webui.utils import tools, session_pool
        from open_webui.utils.access_control import has_connection_access
        from open_webui.routers import openai
        from starlette.requests import Request
        self.main, self.Chats, self.ChatForm, self.Request = main, Chats, ChatForm, Request
        self.tools, self.openai, self.session_pool = tools, openai, session_pool
        self.user = await Auths.insert_new_auth("native-office@example.invalid", "unused-password-hash",
                                                 "Synthetic Office employee", role="user")
        self.check("actual native employee and Auth inserted", self.user is not None)
        profile = next(record for record in json.loads(self.args.profile.read_text())["models"]
                       if record["id"] == "corporate-office-worker")
        self.profile = profile
        native_direct = {}
        for model_id in (PARENT, profile["base_model_id"]):
            native_direct[model_id] = await Models.insert_new_model(ModelForm(id=model_id, name=model_id,
                params={}, meta={"capabilities": {"builtin_tools": False, "file_context": False}}, access_grants=READ), self.user.id)
        worker = await Models.insert_new_model(ModelForm(id=profile["id"], name="Synthetic copy of Office profile",
            base_model_id=profile["base_model_id"], params=profile["params"], meta=profile["meta"], access_grants=READ), self.user.id)
        self.check("native worker record retains actual profile params", worker.params.model_dump()["system"] == profile["params"]["system"])
        self.template = ("# Fixed synthetic template\nPRESERVE_TEMPLATE_INSTRUCTIONS_623\n"
            "\n## Original template\n\nOriginal native File ID: `synthetic-original`.\n"
            "Template Knowledge ID: `synthetic-library`.\n"
            "[Download original DOCX](/api/v1/files/synthetic-original/content).\n"
            "Retrieve this original with the existing OfficeCLI file workflow, make a new copy, "
            "and fill that copy. Preserve the original document and its formatting.\n")
        self.skill = await Skills.insert_new_skill(self.user.id, SkillForm(id=SKILL, name=SKILL,
            content=self.template, access_grants=READ))
        for fid, filename, valves in (
            ("officecli_auto_attach_filter", "officecli_auto_attach_filter.py", {
                "native_corporate_delegation": True, "anonymizer_workflow": True,
                "target_model_ids": "", "workflow_profile_ids": PARENT, "artifact_workflow_skill_id": ""}),
            ("employee_budget_cost", "cost_filter.py", {"ledger_base_url": "http://synthetic.invalid", "read_wait_seconds": 0}),
        ):
            source = (self.args.source / filename).read_text(encoding="utf-8")
            await Functions.insert_new_function(self.user.id, "filter", FunctionForm(id=fid, name=fid,
                content=source, meta=FunctionMeta()))
            await Functions.update_function_by_id(fid, {"is_active": True, "is_global": True, "valves": valves})
        spec = {"name": "run_sub_agent", "description": "Fill the selected published corporate DOCX template.",
            "parameters": {"type": "object", "required": ["description", "prompt"],
                           "properties": {"description": {"type": "string"}, "prompt": {"type": "string"}}}}
        await Tools.insert_new_tool(self.user.id, ToolForm(id=TOOL, name=TOOL, content=TOOL_SOURCE,
            meta=ToolMeta(), access_grants=READ), specs=[spec])
        # Use the supported inline OpenAPI connection. With no Redis native
        # get_tool_servers refreshes its cache, so assigning TOOL_SERVERS alone
        # does not bind a server and would attempt unavailable external IO.
        office_spec = {"openapi": "3.1.0", "info": {"title": "Fixed Office", "version": "1"},
            "paths": {"/inspect": {"post": {"operationId": "inspect_office_document",
                "description": "Fixed local Office read.",
                "requestBody": {"content": {"application/json": {"schema": {
                    "type": "object", "properties": {}, "required": []}}}},
                "responses": {"200": {"description": "Fixed Office result"}}}}}}
        await Config.upsert({"openai.enable": True, "openai.api_base_urls": ["http://synthetic.invalid/v1"],
            "openai.api_keys": [SECRET], "openai.api_configs": {
                "0": {"api_type": "responses", "enable": True, "prefix_id": ""}},
            "tool_server.connections": [{"url": "http://synthetic-office.invalid", "info": {"id": "officecli"},
                "auth_type": "none", "config": {"enable": True, "access_grants": READ},
                "spec_type": "json", "spec": json.dumps(office_spec)}],
            "subagents.max_iterations": 3, "subagents.max_concurrent": 1})
        connection = (await Config.get("tool_server.connections"))[0]
        self.check("native connection ACL admits the actual ordinary employee before main",
            self.user.role == "user" and await has_connection_access(self.user, connection))
        base = profile["base_model_id"]
        self.main.app.state.MODELS = {
            PARENT: {"id": PARENT, "owned_by": "openai", "info": native_direct[PARENT].model_dump()},
            base: {"id": base, "owned_by": "openai", "info": native_direct[base].model_dump()},
            worker.id: {"id": worker.id, "owned_by": "openai", "info": worker.model_dump()},
        }
        self.main.app.state.OPENAI_MODELS = {name: {"id": name, "urlIdx": 0} for name in (PARENT, base)}
        self.main.app.state.redis = None
        self.effects = []

    async def office_leaf(self, **kwargs):
        self.effects.append(copy.deepcopy(kwargs["params"]))
        return FIXED_RESULT

    async def session(self):
        return self

    async def request(self, method, url, data, **kwargs):
        payload = json.loads(data)
        self.check("fixed provider receives native Responses stream request", url.endswith("/responses")
            and payload.get("stream") is True and "input" in payload and "messages" not in payload)
        self.report["provider_payloads"].append(copy.deepcopy(payload))
        model = payload["model"]
        count = self.rounds.get(model, 0)
        self.rounds[model] = count + 1
        if model != PARENT and self.fail_worker:
            response = FixedResponse(json.dumps({"error": {"message": "Fixed worker provider failure 623"}}).encode(),
                                     status=503, content_type="application/json")
            self.responses.append(response)
            return response
        if model == PARENT and count == 0:
            function = {"name": "run_sub_agent", "arguments": json.dumps({"description": "Fill fixed template",
                "prompt": SKILL + " Fill the confirmed synthetic-original using agreed facts."})}
        elif model != PARENT and count == 0:
            function = {"name": "inspect_office_document", "arguments": "{}"}
        else:
            function = None
            if model != PARENT:
                tool_output = payload["input"][-1].get("output")
                self.check("fixed worker continuation receives actual Office tool result",
                    payload["input"][-1].get("type") == "function_call_output"
                    and tool_output in (FIXED_RESULT, [{"type": "input_text", "text": FIXED_RESULT}]))
        # Fixed external Responses SSE, following the already qualified native
        # saved-chat fixture's event order. Native WebUI owns every conversion.
        suffix = ("parent" if model == PARENT else "worker") + str(count)
        text = ("" if function else "Fixed worker completed " + FIXED_RESULT
                if model != PARENT else "Parent received fixed worker result.")
        message = {"type": "message", "id": "msg_" + suffix, "role": "assistant", "status": "completed",
            "content": [{"type": "output_text", "text": text, "annotations": []}]}
        output = [message]
        if function:
            output.append({"type": "function_call", "id": "fc_" + suffix, "call_id": "call_" + suffix,
                "name": function["name"], "arguments": function["arguments"], "status": "completed"})
        result = {"id": "resp_" + suffix, "object": "response", "created_at": 1, "model": model,
            "status": "completed", "output": output, "parallel_tool_calls": False,
            "tool_choice": "auto", "tools": payload.get("tools", []),
            "usage": {"input_tokens": 10, "output_tokens": 5, "total_tokens": 15}}
        events = [{"type": "response.created", "response": {**result, "status": "in_progress", "output": []}},
            {"type": "response.output_item.added", "output_index": 0,
                "item": {**message, "status": "in_progress", "content": []}},
            {"type": "response.content_part.added", "item_id": message["id"], "output_index": 0, "content_index": 0,
                "part": {"type": "output_text", "text": "", "annotations": []}},
            {"type": "response.output_text.delta", "item_id": message["id"], "output_index": 0, "content_index": 0, "delta": text},
            {"type": "response.output_text.done", "item_id": message["id"], "output_index": 0, "content_index": 0, "text": text},
            {"type": "response.content_part.done", "item_id": message["id"], "output_index": 0, "content_index": 0,
                "part": message["content"][0]},
            {"type": "response.output_item.done", "output_index": 0, "item": message}]
        if function:
            call = output[1]
            events += [{"type": "response.output_item.added", "output_index": 1,
                "item": {**call, "status": "in_progress", "arguments": ""}},
                {"type": "response.function_call_arguments.delta", "output_index": 1, "item_id": call["id"], "delta": call["arguments"]},
                {"type": "response.function_call_arguments.done", "output_index": 1, "item_id": call["id"], "arguments": call["arguments"]},
                {"type": "response.output_item.done", "output_index": 1, "item": call}]
        events.append({"type": "response.completed", "response": result})
        for number, event in enumerate(events):
            event["sequence_number"] = number
        raw = "".join("data: " + json.dumps(event) + "\n\n" for event in events).encode()
        response = FixedResponse(raw)
        self.responses.append(response)
        return response

    async def run(self, *, fail_worker=False):
        from employee_budget_provenance import decode_call
        self.fail_worker, self.rounds = fail_worker, {}
        child_start = len(self.report["child_inputs"])
        payload_start = len(self.report["provider_payloads"])
        effects_start = len(self.effects)
        self.chat, self.user_message, self.answer = (str(uuid4()) for _ in range(3))
        prompt = "Fill fixed published template."
        messages = {self.user_message: {"id": self.user_message, "role": "user", "content": prompt,
            "parentId": None, "childrenIds": [self.answer]}, self.answer: {"id": self.answer,
            "role": "assistant", "content": "", "model": PARENT, "parentId": self.user_message,
            "childrenIds": [], "done": False}}
        await self.Chats.insert_new_chat(self.chat, self.user.id, self.ChatForm(chat={"title": "Native Office proof",
            "history": {"messages": messages, "currentId": self.answer}}))
        await self.Chats.update_chat_tasks_by_id(self.chat, [{"id": "task", "content": "Fill and verify fixed copy", "status": "in_progress"}])
        request = self.Request({"type": "http", "method": "POST", "path": "/api/chat/completions", "headers": [],
            "query_string": b"", "server": ("127.0.0.1", 0), "client": ("127.0.0.1", 1), "scheme": "http", "app": self.main.app})
        request.state.user = self.user
        request.state.chat_context = {"skill_versions": {SKILL: self.skill.version_id}}
        body = {"model": PARENT, "stream": True, "chat_id": self.chat, "id": self.answer,
            "user_message": {"id": self.user_message, "role": "user", "parentId": None, "content": prompt},
            "messages": [{"role": "system", "content": "LEAD_ONLY_INSTRUCTION"},
                         {"role": "user", "content": prompt}], "session_id": "fixed-native-office",
            "params": {"system": "LEAD_ONLY_INSTRUCTION", "function_calling": "native", "max_tokens": 12000},
            "tool_ids": [TOOL], "files": [{"id": "fixed-attachment", "type": "file", "name": "facts.docx"}], "background_tasks": {}}
        genuine_main = self.main.chat_completion
        async def child_main(child_request, child_body, user):
            observation = {"body": copy.deepcopy(child_body),
                "native_max_iterations": child_request.state.max_tool_call_iterations}
            self.report["child_inputs"].append(observation)
            value = await genuine_main(child_request, child_body, user)
            observation["metadata"] = copy.deepcopy(child_request.state.metadata)
            return value
        self.main.app.state.CHAT_COMPLETION_HANDLER = child_main
        with patch.object(self.openai, "get_session", self.session), patch.object(self.tools, "execute_tool_server", self.office_leaf):
            accepted = await genuine_main(request, body, self.user)
            self.report["parent_acceptance"] = accepted
            # The native browser/session route schedules its parent task. The
            # child internal route awaits completion. Wait for the real stored
            # parent terminal signal before inspecting either history.
            deadline = asyncio.get_running_loop().time() + 30
            while True:
                parent = await self.Chats.get_message_by_id_and_message_id(self.chat, self.answer)
                if parent.get("done") is True:
                    break
                if asyncio.get_running_loop().time() >= deadline:
                    raise TimeoutError("Native parent did not reach a stored terminal state")
                await asyncio.sleep(0.05)
            self.report["saved_error_parent" if fail_worker else "saved_parent"] = parent
            self.check("native parent completed without error", not parent.get("error"))
        self.check("foreground native child completed and rejoined parent", len(self.report["child_inputs"]) == child_start + 1)
        child = self.report["child_inputs"][child_start]
        # Native main fans out per-model metadata; request.state.metadata is
        # the common envelope. delegate's actual form owns both child IDs.
        child_id, answer_id = child["body"]["chat_id"], child["body"]["id"]
        self.check("real child IDs differ from parent IDs", child_id != self.chat and answer_id != self.answer)
        child_chat = await self.Chats.get_chat_by_id(child_id)
        self.check("native child Chat retains owner and foreground parent link", child_chat.user_id == self.user.id
            and child_chat.meta["parent_chat_id"] == self.chat and child_chat.meta["parent_message_id"] == self.answer
            and child_chat.meta["type"] == "subagent" and child_chat.meta["mode"] == "foreground")
        self.check("native child uses isolated Config iteration limit", child["native_max_iterations"] == 3)
        saved = await self.Chats.get_message_by_id_and_message_id(child_id, answer_id)
        self.report["saved_error_child" if fail_worker else "saved_child"] = saved
        if fail_worker:
            self.check("native failed child stores terminal error", saved.get("done") is True
                and "Fixed worker provider failure 623" in json.dumps(saved.get("error")))
            returned = [part.get("text") for item in parent.get("output", [])
                if item.get("type") == "function_call_output" for part in item.get("output", [])]
            self.check("foreground error returned unchanged to parent history",
                returned == [f"Error: {saved['error']}"])
            with sqlite3.connect(Path(os.environ["DATA_DIR"]) / "webui.db") as sql:
                stored = sql.execute("SELECT chat FROM chat WHERE id=?", (child_id,)).fetchone()
            self.check("separate SQLite reader sees native child error", stored is not None
                and "Fixed worker provider failure 623" in stored[0])
            self.check("failed worker executes no Office effect", len(self.effects) == effects_start)
            self.check("fixed provider error responses closed", all(response.closed for response in self.responses))
            return
        self.check("native child finished successfully", saved.get("done") is True and not saved.get("error"))
        self.check("accepted child tool history persisted in native Chat", FIXED_RESULT in json.dumps(saved) and any(
            item.get("type") == "function_call_output" for item in saved.get("output", [])))
        with sqlite3.connect(Path(os.environ["DATA_DIR"]) / "webui.db") as sql:
            stored = sql.execute("SELECT chat FROM chat WHERE id=?", (child_id,)).fetchone()
        self.check("separate SQLite reader sees complete child history", stored is not None and FIXED_RESULT in stored[0])
        wire = [value for value in self.report["provider_payloads"][payload_start:] if value["model"] == self.profile["base_model_id"]]
        first = wire[0]
        text = json.dumps(first, ensure_ascii=False)
        instructions = "\n".join([first.get("instructions", ""), *(
            part.get("text", "") for item in first.get("input", [])
            if item.get("type") == "message" and item.get("role") in {"system", "developer"}
            for part in item.get("content", []) if part.get("type") == "input_text")])
        self.check("worker actual wire input retains profile instructions once", instructions.count(self.profile["params"]["system"].strip()) == 1)
        self.check("worker full pinned template loaded once by native Skills", text.count("PRESERVE_TEMPLATE_INSTRUCTIONS_623") == 1)
        self.check("lead instructions and params do not override worker", "LEAD_ONLY_INSTRUCTION" not in text
            and first.get("max_output_tokens") == 6000)
        names = [tool.get("function", tool).get("name") for tool in first.get("tools", [])]
        self.check("worker receives only resolved profile Office Tool", names == ["inspect_office_document"])
        self.check("existing masked Office policy reaches worker", "[officecli-anonymizer-final-copy-v1]" in text)
        self.check("explicit attachments reach native child storage and input",
            child["body"]["files"] == body["files"] and child_chat.chat["files"] == body["files"])
        self.check("child preserves exact native template version pin",
            child["metadata"]["chat_context"]["skill_versions"] == {SKILL: self.skill.version_id})
        claims = decode_call(first["litellm_metadata"]["owui_budget_provenance"], SECRET,
                             user_id=self.user.id, model=self.profile["base_model_id"])
        self.check("real cost signer binds child to same actor and parent root", claims["root_chat_id"] == self.chat
            and claims["root_answer_id"] == self.answer and claims["chat_id"] == child_id and claims["answer_id"] == answer_id)
        parent = await self.Chats.get_message_by_id_and_message_id(self.chat, self.answer)
        self.check("parent stores returned foreground result", "Fixed worker completed" in json.dumps(parent))
        self.check("only one fixed Office effect executed", self.effects == [{}])
        self.check("fixed provider streams closed", all(response.closed for response in self.responses))
        self.report["owners"] = {"main": hashlib.sha256(Path(self.main.__file__).read_bytes()).hexdigest(),
            "filter": hashlib.sha256((self.args.source / "officecli_auto_attach_filter.py").read_bytes()).hexdigest()}


class FixedResponse:
    def __init__(self, raw, status=200, content_type="text/event-stream"):
        self.raw, self.content, self.closed = raw, self, False
        self.status, self.headers = status, {"Content-Type": content_type}
    async def read(self):
        return self.raw
    async def json(self, **kwargs):
        return json.loads(self.raw)
    async def text(self):
        return self.raw.decode()
    async def iter_any(self):
        yield self.raw
    def __aiter__(self):
        return self.iter_any()
    async def iter_chunks(self):
        yield self.raw, True
    def close(self):
        self.closed = True
    def release(self):
        self.closed = True
    async def wait_for_close(self):
        self.closed = True


async def execute(args):
    proof = Proof(args)
    try:
        await proof.prepare()
        await proof.run()
        await proof.run(fail_worker=True)
        proof.report["success"] = True
    except BaseException as exc:
        proof.report["success"] = False
        proof.report["failure"] = {"type": type(exc).__name__, "message": str(exc)}
        raise
    finally:
        (args.output / "native-office.safe.json").write_text(json.dumps(proof.report, ensure_ascii=False,
            indent=2, default=str) + "\n", encoding="utf-8")
        if hasattr(proof, "session_pool"):
            await proof.session_pool.close_session()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--profile", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="native-office-proof-") as data:
        os.environ.update(DATA_DIR=data, STATIC_DIR=data + "/static", DATABASE_URL="sqlite:///" + data + "/webui.db",
            WEBUI_SECRET_KEY="isolated-native-office", OFFLINE_MODE="true", ENABLE_PIP_INSTALL_FRONTMATTER_REQUIREMENTS="false",
            SCARF_NO_ANALYTICS="true", DO_NOT_TRACK="true")
        asyncio.run(execute(args))

"""Run inside pinned isolated WebUI; provider and Office IO are fixed leaves.

Exercises the actual Office Filter, native tool resolver, delegate, main,
model params, Skills, auth/root signer, tool loop and Chats/SQLite. No gateway,
receipt, real Office bytes, browser or paid-provider acceptance is claimed by
the default mode. --gateway adds the existing native gateway/receipt owners
and four affected corporate/generic/parallel/saved-HTTP cases; Office IO stays
an explicit fixed leaf.
"""
from __future__ import annotations

import argparse
import asyncio
import copy
import hashlib
import json
import os
import re
from pathlib import Path
import sqlite3
import tempfile
from unittest.mock import patch
from uuid import uuid4

SECRET = "synthetic-native-office-proof-only-at-least32"
PARENT = "synthetic-office-lead"
GENERIC_PARENT = "synthetic-generic-lead"
SKILL = "synthetic-published-template"
GENERIC_SKILL = "synthetic-generic-source-guide"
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
        global SECRET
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
        if getattr(self.args, "gateway", None):
            from types import SimpleNamespace
            from uuid import UUID
            from open_webui.models import auths
            from saved_chat_receipt_fixture import SECRET as GATEWAY_SECRET, USER
            SECRET = GATEWAY_SECRET
            # Fix only fixture data allocation. Native Auths still creates the
            # real active row/session stamp and owns every auth decision.
            native_uuid = auths.uuid
            first = iter([UUID(USER)])
            with patch.object(auths, "uuid", SimpleNamespace(uuid4=lambda: next(first, None) or native_uuid.uuid4())):
                self.user = await Auths.insert_new_auth("native-office@example.invalid", "unused-password-hash",
                    "Synthetic Office employee", role="user")
            self.report["scope"] = "actual native children + gateway/auth/guardrail/codec/consumer/Chats; fixed provider/detector/financial/Office IO leaves"
        else:
            self.user = await Auths.insert_new_auth("native-office@example.invalid", "unused-password-hash",
                                                     "Synthetic Office employee", role="user")
        self.check("actual native employee and Auth inserted", self.user is not None)
        profile = next(record for record in json.loads(self.args.profile.read_text())["models"]
                       if record["id"] == "corporate-office-worker")
        self.profile = profile
        native_direct = {}
        parents = (PARENT, GENERIC_PARENT) if getattr(self.args, "gateway", None) else (PARENT,)
        for model_id in (*parents, profile["base_model_id"]):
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
        if getattr(self.args, "gateway", None):
            self.generic_skill = await Skills.insert_new_skill(self.user.id, SkillForm(id=GENERIC_SKILL, name=GENERIC_SKILL,
                content="# Fixed generic source\nGENERIC_GUIDE_COMPLETE_623: retain every supplied fact and report the complete result.", access_grants=READ))
        for fid, filename, valves in (
            ("officecli_auto_attach_filter", "officecli_auto_attach_filter.py", {
                "native_corporate_delegation": True, "anonymizer_workflow": True,
                "target_model_ids": "", "workflow_profile_ids": PARENT, "artifact_workflow_skill_id": ""}),
            ("employee_budget_cost", "cost_filter.py", {
                "ledger_base_url": getattr(self.args, "gateway", None) or "http://synthetic.invalid", "read_wait_seconds": 0,
                **({"anonymizer_response_barrier": True, "anonymizer_operations": True}
                    if getattr(self.args, "gateway", None) else {})}),
        ):
            source = (self.args.source / filename).read_text(encoding="utf-8")
            await Functions.insert_new_function(self.user.id, "filter", FunctionForm(id=fid, name=fid,
                content=source, meta=FunctionMeta()))
            await Functions.update_function_by_id(fid, {"is_active": True, "is_global": True, "valves": valves})
        spec = {"name": "run_sub_agent", "description": "Fill the selected published corporate DOCX template.",
            "parameters": {"type": "object", "required": ["description", "prompt"],
                           "properties": {"description": {"type": "string"}, "prompt": {"type": "string"}}}}
        community = getattr(self.args, "community_source", None)
        tool_source = community.read_text(encoding="utf-8") if community else TOOL_SOURCE
        specs = [spec]
        if community:
            from open_webui.utils.plugin import load_tool_module_by_id
            instance, _, _ = await load_tool_module_by_id(TOOL, content=tool_source)
            specs = tools.get_tool_specs(instance)
            self.check("native loader retains both installed community schemas", {item["name"] for item in specs} == {"run_sub_agent", "run_parallel_sub_agents"})
        await Tools.insert_new_tool(self.user.id, ToolForm(id=TOOL, name=TOOL, content=tool_source,
            meta=ToolMeta(), access_grants=READ), specs=specs)
        if community:
            await Tools.update_tool_valves_by_id(TOOL, {"DEFAULT_MODEL": "corporate-office-worker", "MAX_ITERATIONS": 12,
                "MAX_PARALLEL_AGENTS": 5, "APPLY_INLET_FILTERS": True, "ENABLE_CONTEXT_COMPACTION": False,
                "LARGE_TOOL_RESULT_MODE": "raw"})
            self.report["community_source_sha256"] = hashlib.sha256(community.read_bytes()).hexdigest()
            self.generic_system_prompt = instance.UserValves().SYSTEM_PROMPT
        # Use the supported inline OpenAPI connection. With no Redis native
        # get_tool_servers refreshes its cache, so assigning TOOL_SERVERS alone
        # does not bind a server and would attempt unavailable external IO.
        office_spec = {"openapi": "3.1.0", "info": {"title": "Fixed Office", "version": "1"},
            "paths": {"/inspect": {"post": {"operationId": "inspect_office_document",
                "description": "Fixed local Office read.",
                "requestBody": {"content": {"application/json": {"schema": {
                    "type": "object", "properties": {}, "required": []}}}},
                "responses": {"200": {"description": "Fixed Office result"}}}}}}
        await Config.upsert({"openai.enable": True, "openai.api_base_urls": [(self.args.gateway + "/v1") if getattr(self.args, "gateway", None) else "http://synthetic.invalid/v1"],
            "openai.api_keys": [SECRET], "openai.api_configs": {
                "0": {"api_type": "responses", "enable": True, "prefix_id": "",
                    **({"headers": {"X-OpenWebUI-User-Id": "{{USER_ID}}", "X-OpenWebUI-Task": "{{TASK}}"}}
                       if getattr(self.args, "gateway", None) else {})}},
            "tool_server.connections": [{"url": "http://synthetic-office.invalid", "info": {"id": "officecli"},
                "auth_type": "none", "config": {"enable": True, "access_grants": READ},
                "spec_type": "json", "spec": json.dumps(office_spec)}],
            "subagents.max_iterations": 12 if getattr(self.args, "gateway", None) else 3,
            "subagents.max_output": 30000, "subagents.max_concurrent": 2 if getattr(self.args, "gateway", None) else 1})
        if getattr(self.args, "gateway", None):
            from open_webui.routers.retrieval import get_ef, get_embedding_function, get_reranking_function
            await Config.upsert({"rag.embedding_engine": "", "rag.embedding_model": "",
                "rag.enable_hybrid_search": False, "rag.reranking_engine": "", "rag.reranking_model": ""})
            # Use the same declared native startup owners as the accepted
            # Research fixture. Empty model IDs load no NN, including the later
            # real HTTP lifespan; an unexpected embedding invocation fails.
            self.main.app.state.ef = get_ef("", "")
            self.main.app.state.rf = None
            self.main.app.state.EMBEDDING_FUNCTION = get_embedding_function("", "", self.main.app.state.ef,
                url="", key="", embedding_batch_size=1)
            self.main.app.state.RERANKING_FUNCTION = get_reranking_function("", "", self.main.app.state.rf)
            self.check("native no-model retrieval factories initialized", self.main.app.state.ef is None
                and self.main.app.state.RERANKING_FUNCTION is None)
        connection = (await Config.get("tool_server.connections"))[0]
        self.check("native connection ACL admits the actual ordinary employee before main",
            self.user.role == "user" and await has_connection_access(self.user, connection))
        base = profile["base_model_id"]
        self.main.app.state.MODELS = {
            **{name: {"id": name, "owned_by": "openai", "info": native_direct[name].model_dump()} for name in parents},
            base: {"id": base, "owned_by": "openai", "info": native_direct[base].model_dump()},
            worker.id: {"id": worker.id, "owned_by": "openai", "info": worker.model_dump()},
        }
        self.main.app.state.OPENAI_MODELS = {name: {"id": name, "urlIdx": 0} for name in (*parents, base)}
        self.main.app.state.redis = None
        self.effects = []

    async def office_leaf(self, **kwargs):
        self.effects.append(copy.deepcopy(kwargs["params"]))
        if getattr(self.args, "gateway", None):
            from saved_chat_receipt_fixture import PERSON, COMPANY
            from employee_budget_provenance import execution_arguments_digest
            receipts = self.root_sql("before native Office Tool effect")
            self.check("exact native Office protocol committed before Tool execution", any(
                value.get("name") == "inspect_office_document" and value.get("arguments_sha256") == execution_arguments_digest({})
                for item in receipts for value in item.get("protocol_calls", {}).values()))
            return FIXED_RESULT + " " + PERSON + " " + COMPANY
        return FIXED_RESULT

    async def session(self):
        return self

    async def request(self, method, url, data, **kwargs):
        payload = json.loads(data)
        self.check("fixed provider receives native Responses stream request", url.endswith("/responses")
            and payload.get("stream") is True and "input" in payload and "messages" not in payload)
        self.report["provider_payloads"].append(copy.deepcopy(payload))
        model = payload["model"]
        native_child = getattr(self.args, "native_child", False)
        raw = json.dumps(payload, ensure_ascii=False)
        case = next((label for label in ("CORPORATE", "SINGLE", "PARALLEL_ERROR", "PARALLEL")
                     if "NATIVE_CHILD_" + label in raw), "") if native_child else ""
        is_parent = model in ("gpt-4.1-mini", "gpt-4o-mini") if native_child else model == PARENT
        child_label = "second" if "NATIVE_CHILD_SECOND" in raw else "first"
        key = (case, model, "parent" if is_parent else child_label) if native_child else model
        count = self.rounds.get(key, 0)
        self.rounds[key] = count + 1
        if (native_child and case == "PARALLEL_ERROR" and not is_parent and child_label == "second"
                or not native_child and model != PARENT and self.fail_worker):
            response = FixedResponse(json.dumps({"error": {"message": "Fixed worker provider failure 623"}}).encode(),
                                     status=503, content_type="application/json")
            self.responses.append(response)
            return response
        if native_child:
            self.check("fixed native child case belongs to declared payload", bool(case))
            markers = list(dict.fromkeys(re.findall(r"\[\[[^\[\]\n]+\]\]", raw)))
            facts = " ".join(markers)
            function = None
            if is_parent and count == 0:
                task = "NATIVE_CHILD_" + case + " NATIVE_CHILD_FIRST " + facts
                if case == "CORPORATE":
                    task = SKILL + " Fill confirmed synthetic-original. " + task
                if case.startswith("PARALLEL"):
                    self.check("fixed parallel leaf receives both issued human label kinds", any("PER:" in item for item in markers)
                               and any("ORG:" in item for item in markers))
                    tasks = [{"description": next(item for item in markers if "PER:" in item), "prompt": task},
                             {"description": next(item for item in markers if "ORG:" in item),
                              "prompt": "NATIVE_CHILD_" + case + " NATIVE_CHILD_SECOND " + facts}]
                    function = {"name": "run_parallel_sub_agents", "arguments": json.dumps({"tasks": tasks}, ensure_ascii=False)}
                else:
                    function = {"name": "run_sub_agent", "arguments": json.dumps({"description": "Fixed delegated task", "prompt": task}, ensure_ascii=False)}
            elif not is_parent and case == "CORPORATE" and count == 0:
                function = {"name": "inspect_office_document", "arguments": "{}"}
            native_text = ("" if function else ("Parent native result " if is_parent else "Worker native result ")
                           + "NATIVE_CHILD_" + case + " " + ("" if is_parent else "NATIVE_CHILD_" + child_label.upper() + " ") + facts)
        elif model == PARENT and count == 0:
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
        suffix = (("parent" if is_parent else "worker" + child_label) if native_child
                  else "parent" if model == PARENT else "worker") + str(count)
        text = native_text if native_child else ("" if function else "Fixed worker completed " + FIXED_RESULT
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

    def root_sql(self, boundary, producer_chat=None):
        """Independent SQL reader at the actual consumer/effect release seam."""
        with sqlite3.connect(Path(os.environ["DATA_DIR"]) / "webui.db") as sql:
            row = sql.execute("SELECT user_id, chat FROM chat WHERE id=?", (self.chat,)).fetchone()
        self.check("independent root SQL retains native actor", row is not None and row[0] == self.user.id)
        meta = json.loads(row[1])["history"]["messages"][self.answer].get("meta") or {}
        receipts = meta.get("owui_anonymizer") or []
        if producer_chat:
            receipts = [item for item in receipts if item["producer"]["chat_id"] == producer_chat]
        checkpoints = meta.get("owui_anonymizer_checkpoints") or {}
        self.check("checkpoint and receipt committed before release", bool(receipts) and all(
            item["actor_id"] == self.user.id and item["root_chat_id"] == self.chat
            and hashlib.sha256(checkpoints[item["producer"]["call_id"]].encode("ascii")).hexdigest() == item["checkpoint_sha256"]
            for item in receipts))
        self.report.setdefault("emission_sql", []).append({"boundary": boundary, "producer_chat": producer_chat,
            "root": self.chat, "answer": self.answer, "producers": [item["producer"] for item in receipts]})
        return receipts

    async def native_observation(self):
        import aiohttp
        async with aiohttp.ClientSession(trust_env=False, timeout=aiohttp.ClientTimeout(total=5)) as session:
            async with session.get(self.args.gateway.replace(":4000", ":4001") + "/observation") as response:
                self.check("actual gateway observation available", response.status == 200)
                return await response.json()

    async def saved_api_http(self, body):
        """The existing native frontdoor fixture pattern, for one saved no-SID call."""
        import aiohttp
        import socket
        import uvicorn
        from open_webui.models.config import Config
        from open_webui.models.users import Users
        from open_webui.utils import auth
        permissions = copy.deepcopy(await Config.get("user.permissions") or {})
        permissions.setdefault("features", {})["api_keys"] = True
        await Config.upsert({"user.permissions": permissions, "auth.enable_api_keys": True, "auth.api_key.endpoint_restrictions": True,
            "auth.api_key.allowed_endpoints": "/api/chat/completions", "models.base_models_cache": False,
            "chat.tool_search.enable": False})
        key = auth.create_api_key()
        self.check("native API key allocated for real ordinary user", self.user.role == "user"
                   and await Users.update_user_api_key_by_id(self.user.id, key))
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        listener.bind(("127.0.0.1", 0))
        listener.listen(32)
        listener.setblocking(False)
        port = listener.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(self.main.app, host="127.0.0.1", port=port,
            lifespan="on", access_log=False, log_level="warning", timeout_graceful_shutdown=10))
        models, aliases = self.main.app.state.MODELS, self.main.app.state.OPENAI_MODELS
        handler = self.main.app.state.CHAT_COMPLETION_HANDLER
        task = asyncio.create_task(server.serve(sockets=[listener]))
        try:
            deadline = asyncio.get_running_loop().time() + 60
            while not server.started:
                if task.done():
                    await task
                    raise RuntimeError("Native API listener ended before startup")
                if asyncio.get_running_loop().time() >= deadline:
                    raise TimeoutError("Native API startup exceeded the fixture budget")
                await asyncio.sleep(.05)
            self.main.app.state.MODELS, self.main.app.state.OPENAI_MODELS = models, aliases
            self.main.app.state.CHAT_COMPLETION_HANDLER = handler
            self.check("saved no-SID request enters genuine native HTTP auth", "session_id" not in body
                       and not self.main.app.dependency_overrides)
            async with aiohttp.ClientSession(trust_env=False, timeout=aiohttp.ClientTimeout(total=90)) as session:
                async with session.post(f"http://127.0.0.1:{port}/api/chat/completions",
                    headers={"Authorization": "Bearer " + key}, json=body) as response:
                    result = {"status": response.status, "body": await response.text()}
            self.report["http_response"] = copy.deepcopy(result)
            self.check("saved no-SID native API response completes", result["status"] == 200)
            self.check("provider receipt and checkpoint carriers removed before API client", all(
                field not in result["body"] for field in ("corporate_anonymizer_receipt", "corporate_anonymizer_checkpoint")))
            return result
        finally:
            server.should_exit = True
            try:
                await asyncio.wait_for(task, 20)
            finally:
                listener.close()
                await Users.delete_user_api_key_by_id(self.user.id)
                with sqlite3.connect(Path(os.environ["DATA_DIR"]) / "webui.db") as sql:
                    deleted = sql.execute("SELECT count(*) FROM api_key WHERE user_id=?", (self.user.id,)).fetchone()[0] == 0
                probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                try:
                    probe.settimeout(1)
                    closed = probe.connect_ex(("127.0.0.1", port)) != 0
                finally:
                    probe.close()
                self.report["http_cleanup"] = {"task_done": task.done(), "listener_closed": listener.fileno() == -1,
                    "port_closed": closed, "native_key_deleted": deleted}
                self.check("owned API listener/task/key closed", all(self.report["http_cleanup"].values()))

    async def run_native_child(self, case):
        from open_webui.utils import filter as native_filter
        from saved_chat_receipt_fixture import PERSON, COMPANY, contains_native_fixture_original
        parent_model = PARENT if case == "CORPORATE" else GENERIC_PARENT
        self.chat, self.user_message, self.answer = (str(uuid4()) for _ in range(3))
        prompt = "NATIVE_CHILD_" + case + " " + PERSON + " " + COMPANY
        messages = {self.user_message: {"id": self.user_message, "role": "user", "content": prompt,
            "parentId": None, "childrenIds": [self.answer]}, self.answer: {"id": self.answer,
            "role": "assistant", "content": "", "model": parent_model, "parentId": self.user_message,
            "childrenIds": [], "done": False}}
        await self.Chats.insert_new_chat(self.chat, self.user.id, self.ChatForm(chat={"title": "Native child gateway proof",
            "history": {"messages": messages, "currentId": self.answer}}))
        await self.Chats.update_chat_tasks_by_id(self.chat, [{"id": "task", "content": "Delegate and inspect fixed result", "status": "in_progress"}])
        request = self.Request({"type": "http", "method": "POST", "path": "/api/chat/completions", "headers": [],
            "query_string": b"", "server": ("127.0.0.1", 0), "client": ("127.0.0.1", 1), "scheme": "http", "app": self.main.app})
        request.state.user = self.user
        request.state.chat_context = {"skill_versions": {SKILL: self.skill.version_id}} if case == "CORPORATE" else {
            "skill_versions": {GENERIC_SKILL: self.generic_skill.version_id}}
        body = {"model": parent_model, "stream": True, "chat_id": self.chat, "id": self.answer,
            "user_message": {"id": self.user_message, "role": "user", "parentId": None, "content": prompt},
            "messages": [{"role": "system", "content": "LEAD_ONLY_INSTRUCTION"}, {"role": "user", "content": prompt}],
            "params": {"system": "LEAD_ONLY_INSTRUCTION", "function_calling": "native", "max_tokens": 12000},
            "tool_ids": [TOOL, "server:officecli"], "files": [{"id": "fixed-attachment", "type": "file", "name": "facts.docx"}],
            **({"skill_ids": [GENERIC_SKILL]} if case != "CORPORATE" else {}),
            "background_tasks": {}}
        if case != "SINGLE":
            body["session_id"] = "fixed-native-office"
        before = await self.native_observation()
        children = []
        record = {"case": case, "request": body, "children": children, "root_chat": self.chat, "root_answer": self.answer}
        self.report.setdefault("native_cases", []).append(record)
        native_main = self.main.chat_completion
        async def child_main(child_request, child_body, user):
            observation = {"body": copy.deepcopy(child_body), "iterations": child_request.state.max_tool_call_iterations}
            children.append(observation)
            self.report["child_inputs"].append(observation)
            try:
                return await native_main(child_request, child_body, user)
            finally:
                observation["metadata"] = copy.deepcopy(getattr(child_request.state, "metadata", {}))
        self.main.app.state.CHAT_COMPLETION_HANDLER = child_main
        installed = await native_filter.get_function_module(request, "employee_budget_cost")
        original = installed.provider_response
        async def consumer(body: dict, __body__: dict = None, __metadata__: dict = None, __request__=None) -> dict:
            result = await original(body, __body__, __metadata__, __request__)
            if contains_native_fixture_original(result):
                self.root_sql("actual provider consumer before restored output", __metadata__["chat_id"])
            return result
        installed.provider_response = consumer
        try:
            with patch.object(self.tools, "execute_tool_server", self.office_leaf):
                returned = await self.saved_api_http(body) if case == "SINGLE" else await native_main(request, body, self.user)
                deadline = asyncio.get_running_loop().time() + 90
                while True:
                    parent = await self.Chats.get_message_by_id_and_message_id(self.chat, self.answer)
                    if parent.get("done") is True:
                        break
                    if asyncio.get_running_loop().time() >= deadline:
                        raise TimeoutError("Native saved parent task did not reach terminal")
                    await asyncio.sleep(.05)
            record.update(returned=returned, parent=parent)
            after = await self.native_observation()
            calls = after["requests"][len(before["requests"]):]
            record.update(provider_requests=calls, protection=after["contexts"][len(before["contexts"]):],
                          gateway_resource_peaks=after["resource_peaks"])
            self.check("native parent task completes", not parent.get("error"))
            self.check("native own child count", len(children) == (2 if case.startswith("PARALLEL") else 1))
            self.check("each parallel child owns a distinct native Chat", len({item["body"]["chat_id"] for item in children}) == len(children))
            for child in children:
                own_chat, own_answer = child["body"]["chat_id"], child["body"]["id"]
                saved_chat = await self.Chats.get_chat_by_id(own_chat)
                saved = await self.Chats.get_message_by_id_and_message_id(own_chat, own_answer)
                child["saved"], child["chat_meta"] = saved, saved_chat.meta
                self.check("child IDs actor parent link and native limit preserved", own_chat != self.chat
                    and own_answer != self.answer and saved_chat.user_id == self.user.id
                    and saved_chat.meta["parent_chat_id"] == self.chat and saved_chat.meta["parent_message_id"] == self.answer
                    and child["iterations"] == 12 and saved.get("done") is True)
            expected = 4 if case in {"CORPORATE", "PARALLEL", "PARALLEL_ERROR"} else 3
            self.check("declared native fixed provider count", len(calls) == expected)
            self.check("all actual provider requests remain protected", not contains_native_fixture_original(calls))
            worker_calls = [item["body"] for item in calls if item["body"]["model"] == "gpt-4.1"]
            for payload in worker_calls:
                text = json.dumps(payload, ensure_ascii=False)
                instructions = "\n".join([payload.get("instructions") or "", *(
                    part.get("text", "") for item in payload.get("input", [])
                    if item.get("role") in {"system", "developer"} for part in item.get("content", [])
                    if isinstance(part, dict) and part.get("type") == "input_text")])
                self.check("worker native profile source and own params survive", instructions.count(self.profile["params"]["system"].strip()) == 1
                    and "LEAD_ONLY_INSTRUCTION" not in text and payload.get("max_output_tokens") == 6000)
                names = [item.get("function", item).get("name") for item in payload.get("tools", [])]
                self.check("worker actual schema retains only selected native Office access", names == ["inspect_office_document"])
                expected_source = "PRESERVE_TEMPLATE_INSTRUCTIONS_623" if case == "CORPORATE" else "GENERIC_GUIDE_COMPLETE_623"
                self.check("complete native Skill source loaded once", text.count(expected_source) == 1)
            self.check("parent continuation includes native child results", len([item for item in calls[-1]["body"]["input"]
                       if item.get("type") == "function_call_output"]) >= 1)
            continuation = json.dumps(calls[-1]["body"], ensure_ascii=False)
            self.check("parent continuation retains complete successful child text", "Worker native result" in continuation
                       and "NATIVE_CHILD_FIRST" in continuation)
            if case == "PARALLEL":
                self.check("both successful parallel summaries rejoin parent", "NATIVE_CHILD_SECOND" in continuation)
            if case == "PARALLEL_ERROR":
                self.check("parallel child error remains visible to parent", "Fixed worker provider failure 623" in continuation)
            self.check("native payer actor and root are bound across every copy", bool(record["protection"]) and all(
                item["actor"] == self.user.id and item["payer"] == self.user.id and item["context"] == self.chat
                and item["scope"]["root_message_id"] == self.answer for item in record["protection"]))
            self.check("parent retains complete result and roles", PERSON in json.dumps(parent, ensure_ascii=False)
                       and any(item.get("type") == "function_call_output" for item in parent.get("output", [])))
            if case != "CORPORATE":
                returned_tool = json.loads(next(part["text"] for item in parent["output"]
                    if item.get("type") == "function_call_output" for part in item["output"]))
                if case.startswith("PARALLEL"):
                    rows = returned_tool["results"]
                    self.check("native parallel keeps restored human labels and order", [item["description"] for item in rows] == [PERSON, COMPANY])
                    for index, label in enumerate(("FIRST", "SECOND")):
                        child = next(item for item in children if "NATIVE_CHILD_" + label in json.dumps(item["body"]["messages"]))
                        expected_summary = "Error: " + str(child["saved"]["error"]) if child["saved"].get("error") else child["saved"]["content"]
                        self.check("parent retains complete stock foreground summary or error", rows[index]["result"] == expected_summary)
                else:
                    self.check("saved no-SID API retains complete foreground result", returned_tool["result"] == children[0]["saved"]["content"])
                for payload in worker_calls:
                    instruction_text = "\n".join([payload.get("instructions") or "", *(
                        part.get("text", "") for item in payload.get("input", [])
                        if item.get("role") in {"system", "developer"} for part in item.get("content", [])
                        if isinstance(part, dict) and part.get("type") == "input_text")])
                    self.check("generic UserValves instructions preserved once", instruction_text.count(self.generic_system_prompt.strip()) == 1)
        finally:
            installed.provider_response = original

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
        if args.gateway:
            for case in ((args.case,) if args.case else ("CORPORATE", "PARALLEL", "PARALLEL_ERROR", "SINGLE")):
                await proof.run_native_child(case)
        else:
            await proof.run()
            await proof.run(fail_worker=True)
        proof.report["success"] = True
    except BaseException as exc:
        proof.report["success"] = False
        proof.report["failure"] = {"type": type(exc).__name__, "message": str(exc)}
        raise
    finally:
        proof.report["resource_peaks"] = {name: (Path("/sys/fs/cgroup") / name).read_text().strip()
            for name in ("memory.peak", "pids.peak") if (Path("/sys/fs/cgroup") / name).exists()}
        (args.output / "native-office.safe.json").write_text(json.dumps(proof.report, ensure_ascii=False,
            indent=2, default=str) + "\n", encoding="utf-8")
        if hasattr(proof, "session_pool"):
            await proof.session_pool.close_session()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--profile", type=Path, required=True)
    parser.add_argument("--gateway")
    parser.add_argument("--community-source", type=Path)
    parser.add_argument("--case", choices=("CORPORATE", "PARALLEL", "PARALLEL_ERROR", "SINGLE"))
    args = parser.parse_args()
    if args.gateway and not args.community_source:
        parser.error("--gateway requires the exact installed --community-source")
    args.output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="native-office-proof-") as data:
        os.environ.update(DATA_DIR=data, STATIC_DIR=data + "/static", DATABASE_URL="sqlite:///" + data + "/webui.db",
            WEBUI_SECRET_KEY="isolated-native-office", OFFLINE_MODE="true", ENABLE_PIP_INSTALL_FRONTMATTER_REQUIREMENTS="false",
            SCARF_NO_ANALYTICS="true", DO_NOT_TRACK="true")
        if args.gateway:
            os.environ["ENABLE_FORWARD_USER_INFO_HEADERS"] = "true"
        asyncio.run(execute(args))

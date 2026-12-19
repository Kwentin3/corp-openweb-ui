"""Run inside pinned isolated WebUI; provider and Office IO are fixed leaves.

Exercises the actual Office Filter, native tool resolver, delegate, main,
model params, Skills, auth/root signer, tool loop and Chats/SQLite. No gateway,
receipt, real Office bytes, browser or paid-provider acceptance is claimed by
the default mode. --gateway adds the existing native gateway/receipt owners
and four affected corporate/generic/parallel/saved-HTTP cases; Office IO stays
an explicit fixed leaf. --office-url replaces that leaf with the retained real
Office service, genuine HTTP human session, stock child token and native Files.
Only the approved template version is admitted; final restored images stay local.
--office-formats instead uses the actual ordinary-visible base profile and two
stock foreground Tasks to create synthetic XLSX/PPTX through the real Office API.
Its explicit component Skill/feature flags do not qualify production enablement,
real model utility, catalog Skill ACL or desktop Excel/PowerPoint rendering.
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
FORMAT_FACTS = (
    ("seller", "PERSON", "Иван Сергеевич Петров"),
    ("buyer", "PERSON", "Анна Олеговна Сидорова"),
    ("company", "ORGANIZATION", 'ООО "Маяк"'),
    ("inn", "RU_INN", "7700000010"),
    ("bik", "RU_BIK", "040000001"),
    ("account", "RU_BANK_ACCOUNT", "40702810000000000001"),
    ("address", "ADDRESS", 'г. Примерск, ул. Тестовая, д. 7\nофис "2-Б"'),
)
FORMAT_GUIDE_SHA256 = "c3abf17750e03a943e1b98c6ae0efd24e0d8b297e5b3b1bb6953181723c6a14d"
TOOL = "corporate_document_delegation"
FIXED_RESULT = "Fixed accepted native Office tool result 623."
TEMPLATE_SHA256 = "48b20456e8a8a4d25798d0c40372fd6ce33fff36da69f93d8aa9bbd50771814e"
FINAL_ARTIFACT_SHA256 = "a5f9f50c0b8600658253169b5b0c1700f3d1f984a1a0e7f3e14c01fa19519308"
TEMPLATE_MEDIA = {"word/media/image1.png": "857845d84f7ef1ee2b899f15274346079023417ecce292dbb319468496e4504a",
                  "word/media/image2.png": "2a8c539d19f810b65985b5a5d44fb232b5772d2a98b614db6bff08e366924318"}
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
        if getattr(self.args, "office_formats", False):
            return await self.prepare_formats()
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
                **({"anonymizer_response_barrier": True, "anonymizer_operations": True,
                    **({"anonymizer_office_workflow": True} if getattr(self.args, "office_url", None) else {})}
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
        if getattr(self.args, "office_url", None):
            import aiohttp
            async with aiohttp.ClientSession(trust_env=False, timeout=aiohttp.ClientTimeout(total=60)) as session:
                async with session.get(self.args.office_url + "/openapi.json") as response:
                    self.check("real Office publishes its installed OpenAPI", response.status == 200)
                    office_spec = await response.json()
            self.office_names = {operation["operationId"] for methods in office_spec["paths"].values()
                for operation in methods.values() if isinstance(operation, dict) and "operationId" in operation}
            self.check("real Office schema retains the required native operations", {
                "load_officecli_skill", "inspect_office_document", "apply_office_batch", "render_office_file"} <= self.office_names)
            self.report["scope"] = "actual native child/gateway/consumer/Files/OfficeCLI; fixed LLM/detector/financial row leaves"
        await Config.upsert({"openai.enable": True, "openai.api_base_urls": [(self.args.gateway + "/v1") if getattr(self.args, "gateway", None) else "http://synthetic.invalid/v1"],
            "openai.api_keys": [SECRET], "openai.api_configs": {
                "0": {"api_type": "responses", "enable": True, "prefix_id": "",
                    **({"headers": {"X-OpenWebUI-User-Id": "{{USER_ID}}", "X-OpenWebUI-Task": "{{TASK}}"}}
                       if getattr(self.args, "gateway", None) else {})}},
            "tool_server.connections": [{"url": getattr(self.args, "office_url", None) or "http://synthetic-office.invalid", "info": {"id": "officecli"},
                "auth_type": "session" if getattr(self.args, "office_url", None) else "none", "config": {"enable": True, "access_grants": READ},
                "spec_type": "url" if getattr(self.args, "office_url", None) else "json",
                **({} if getattr(self.args, "office_url", None) else {"spec": json.dumps(office_spec)})}],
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

    async def prepare_formats(self):
        """Native catalog rows/resolver; only fixed external destinations differ."""
        global SECRET
        import aiohttp
        import importlib
        main = importlib.import_module("open_webui.main")
        from open_webui.models.models import Models, ModelForm
        from open_webui.models.skills import Skills, SkillForm
        from open_webui.models.chats import Chats, ChatForm
        from open_webui.models.config import Config
        from open_webui.utils import tools, session_pool
        from open_webui.routers import openai
        from starlette.requests import Request
        from saved_chat_receipt_fixture import SECRET as GATEWAY_SECRET, USER, CATALOG_ADMIN
        from test_saved_chat_receipt import create_catalog_actor, seed_native_catalog
        SECRET = GATEWAY_SECRET
        self.main, self.Chats, self.ChatForm, self.Request = main, Chats, ChatForm, Request
        self.tools, self.openai, self.session_pool = tools, openai, session_pool
        catalog = json.loads(self.args.catalog_fixture.read_text(encoding="utf-8"))
        self.catalog = catalog
        self.profile = next(row for row in catalog["models"] if row["id"] == "gpt-6.1-terra")
        self.check("selected real base model is ordinary-visible without changing its ACL",
            any(row["id"] == self.profile["id"] for row in catalog["catalog"]["employee"])
            and self.profile["base_model_id"] is None
            and {"principal_type": "user", "principal_id": "*", "permission": "read"} in self.profile["access_grants"])
        self.actors = {label: await create_catalog_actor(actor_id=actor_id, email=label + "@formats.invalid",
            password="Synthetic-Office-only-623!", name="Synthetic Office " + label, role=role)
            for label, actor_id, role in (("employee", USER, "user"), ("admin", CATALOG_ADMIN, "admin"))}
        self.user = self.actors["employee"]
        self.check("formats actor remains an ordinary native employee", self.user.id == USER and self.user.role == "user")
        guide = self.args.artifact_skill.read_text(encoding="utf-8")
        async with aiohttp.ClientSession(trust_env=False, timeout=aiohttp.ClientTimeout(total=30)) as session:
            async with session.get(self.args.office_url + "/openapi.json") as response:
                self.check("formats use the actual mounted Office schema", response.status == 200)
                office_spec = await response.json()
        self.office_names = {operation["operationId"] for methods in office_spec["paths"].values()
            for operation in methods.values() if isinstance(operation, dict) and "operationId" in operation}
        self.check("actual Office exposes both format workflows", {"load_officecli_skill", "create_office_spreadsheet",
            "inspect_office_spreadsheet", "apply_office_spreadsheet_batch", "create_office_presentation",
            "inspect_office_presentation", "apply_office_presentation_batch", "render_office_file"} <= self.office_names)
        connection = next(copy.deepcopy(row) for row in catalog["config"]["tool_server.connections"] if row.get("info", {}).get("id") == "officecli")
        connection.update(url=self.args.office_url, auth_type="session", spec_type="url")
        connection.pop("spec", None)
        config = await seed_native_catalog(fixture=catalog, actors=self.actors, budget_source=self.args.source,
            gateway=self.args.gateway, tool_server_connections=[connection], function_sources={
                "officecli_auto_attach_filter": self.args.source / "officecli_auto_attach_filter.py"},
            function_valves={"employee_budget_cost": {"anonymizer_response_barrier": True, "anonymizer_operations": True,
                "anonymizer_office_workflow": True}, "officecli_auto_attach_filter": {
                "anonymizer_workflow": True, "artifact_workflow_skill_id": "artifact-workflow"}})
        self.generic_skill = await Skills.get_skill_by_id("artifact-workflow")
        self.check("complete actual selected Skill content/ACL is seeded by its native owner",
            self.generic_skill is not None and self.generic_skill.content == guide
            and hashlib.sha256(guide.encode()).hexdigest() == catalog["office_source_skill"]["content_sha256"]
            and self.generic_skill.meta.model_dump() == catalog["office_source_skill"]["meta"]
            and next(row["access_grants"] for row in catalog["skills"] if row["id"] == "artifact-workflow")
                == [{"principal_type": "user", "principal_id": "*", "permission": "read"}])
        row = self.profile
        seeded = await Models.get_model_by_id(row["id"])
        expected = ModelForm(**{key: row[key] for key in ("id", "base_model_id", "name", "params", "meta", "is_active", "access_grants")})
        self.check("complete base profile params/meta retained through native catalog seed",
            seeded.params.model_dump() == expected.params.model_dump() and seeded.meta.model_dump() == expected.meta.model_dump())
        config.update({
            "models.base_models_cache": False, "chat.tool_search.enable": False,
            "subagents.enable": True, "subagents.background_enabled": False,
            "subagents.max_iterations": 12, "subagents.max_output": 30000, "subagents.max_concurrent": 1,
            "rag.embedding_engine": "", "rag.embedding_model": "", "rag.enable_hybrid_search": False, "rag.reranking_engine": "", "rag.reranking_model": ""})
        await Config.upsert(config)
        self.check("source ordinary API-key policy remains disabled", config["user.permissions"]["features"]["api_keys"] is False)
        from open_webui.routers.retrieval import get_ef, get_embedding_function, get_reranking_function
        main.app.state.redis = None
        main.app.state.ef, main.app.state.rf = get_ef("", ""), None
        main.app.state.EMBEDDING_FUNCTION = get_embedding_function("", "", None, url="", key="", embedding_batch_size=1)
        main.app.state.RERANKING_FUNCTION = get_reranking_function("", "", None)
        self.effects = []
        self.report["formats"] = {"scope": "ordinary native base/Task/Office component with actual selected Skill content and source ACL; not production enablement/catalog/browser acceptance",
            "catalog_sha256": hashlib.sha256(self.args.catalog_fixture.read_bytes()).hexdigest(),
            "profile": copy.deepcopy(self.profile), "skill_sha256": hashlib.sha256(guide.encode()).hexdigest(),
            "skill_version": self.generic_skill.version_id, "artifacts": {},
            "source_skill": copy.deepcopy(catalog["office_source_skill"]),
            "engineering_scope": "isolated anonymizer and native foreground-subagents feature flags ON; production enablement remains unqualified",
            "source_subagents_enable": catalog["config"].get("subagents.enable", "UNKNOWN_NOT_CAPTURED")}

    @staticmethod
    def office_protocol_committed(receipts, bindings, actor, root, name, served_sha256, current):
        return any(
            receipt.get("actor_id") == actor and receipt.get("root_chat_id") == root
            and receipt.get("context_id") == root and row.get("actor_id") == actor
            and current.get("actor_id") == actor and current.get("root_chat_id") == root
            and row.get("root_chat_id") == root
            and row.get("producer") == receipt.get("producer") == current.get("producer")
            and row.get("call_id") == call_id == current.get("call_id")
            and row.get("name") == descriptor.get("name") == name == current.get("name")
            and row.get("raw_arguments_sha256") == descriptor.get("arguments_sha256")
            and row.get("served_arguments_sha256") == served_sha256 == current.get("arguments_sha256")
            for receipt in receipts for call_id, descriptor in receipt.get("protocol_calls", {}).items()
            for row in bindings)

    async def real_office_effect(self, **kwargs):
        """Observe the genuine native executor; no File/HTTP/CLI replacement."""
        from employee_budget_provenance import execution_arguments_digest, verify_anonymizer_receipt
        attempt = {"name": kwargs["name"], "served_arguments": copy.deepcopy(kwargs["params"])}
        self.report.setdefault("office_attempts", []).append(attempt)
        try:
            receipts = self.root_sql("before actual OfficeCLI effect")
            attempt["signed_receipts"] = copy.deepcopy(receipts)
            receipts = [verify_anonymizer_receipt(SECRET, item, actor_id=self.user.id, root_chat_id=self.chat)
                for item in receipts]
            current = self.report["office_served_calls"][-1]
            children = self.report["child_inputs"]
            matched = [row["body"] for row in children if row["body"]["chat_id"] == current["producer"]["chat_id"]
                and row["body"]["id"] == current["producer"]["message_id"]]
            self.check("Office effect belongs to exactly its observed native child", len(matched) == 1
                and (1 <= len(children) <= 2 if getattr(self.args, "office_formats", False) else len(children) == 1))
            child = matched[0]
            attempt["current_served_call"] = copy.deepcopy(current)
            self.check("current served command belongs to the actual native child",
                current["producer"]["chat_id"] == child["chat_id"] and current["producer"]["message_id"] == child["id"])
            bindings = (await self.native_observation())["office_protocol_bindings"]
            attempt["gateway_digest_bindings"] = bindings
            self.check("actual Office protocol committed before effect", self.office_protocol_committed(
                receipts, bindings, self.user.id, self.chat, kwargs["name"], execution_arguments_digest(kwargs["params"]), current))
        finally:
            (self.args.output / "office-emission-boundaries.safe.json").write_text(json.dumps({
                "attempts": self.report["office_attempts"], "sql": self.report.get("office_sql_snapshots", [])},
                ensure_ascii=False, indent=2), encoding="utf-8")
        authorization = kwargs["headers"].get("Authorization")
        self.check("native Tool server forwards its stock child credential", isinstance(authorization, str) and authorization.startswith("Bearer "))
        self.check("forwarded credential is the actual stock child request token", any(
            item.get("native_token_sha256") == hashlib.sha256(authorization[7:].encode()).hexdigest()
            for item in self.report["child_inputs"]))
        self.child_authorization = authorization  # Request-local only; never serialized.
        result = await self.native_office_executor(**kwargs)
        self.check("actual native Office executor completes without an HTTP error",
            isinstance(result, tuple) and len(result) == 2 and result[1] is not None
            and not (isinstance(result[0], dict) and result[0].get("error")))
        self.effects.append({"name": kwargs["name"], "params": copy.deepcopy(kwargs["params"]),
                             "data": copy.deepcopy(result[0]), "source_sha256": result[1].get("X-OfficeCLI-Source-SHA256")})
        # Retain actual bytes before temporary native Files disappear on failure.
        artifacts = self.args.output / "artifacts"
        artifacts.mkdir(exist_ok=True)
        formats = getattr(self.args, "office_formats", False)
        if kwargs["name"] == "render_office_file":
            import base64
            raw = base64.b64decode(result[0].split(",", 1)[1], validate=True)
            name, file_id = ("masked-preview." + kwargs["params"]["format"] + ".png" if formats else "masked-preview.png"), kwargs["params"]["file_id"]
        elif kwargs["name"] in {"apply_office_batch", "create_office_spreadsheet", "apply_office_spreadsheet_batch",
                                "create_office_presentation", "apply_office_presentation_batch"}:
            import aiohttp
            file_id = result[0]["result_file_id"]
            extension = "xlsx" if "spreadsheet" in kwargs["name"] else "pptx" if "presentation" in kwargs["name"] else "docx"
            name = ("final-native." if kwargs["params"].get("anonymizer_finalize") else "masked-native.") + extension
            async with aiohttp.ClientSession(trust_env=False, timeout=aiohttp.ClientTimeout(total=30)) as session:
                async with session.get(self.webui_base_url + "/api/v1/files/" + file_id + "/content",
                    headers={"Authorization": self.human_authorization}) as response:
                    self.check("human retains the actual native Office File before cleanup", response.status == 200)
                    raw = await response.read()
            self.check("retained native Office File matches the actual result SHA256",
                hashlib.sha256(raw).hexdigest() == result[0]["result_sha256"])
        else:
            return result
        (artifacts / name).write_bytes(raw)
        self.report["formats" if formats else "real_office"]["artifacts"][name] = {"sha256": hashlib.sha256(raw).hexdigest(),
            "bytes": len(raw), "file_id": file_id, "source": "actual native Office effect before cleanup"}
        return result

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

    @staticmethod
    def formats_original_in(value):
        """Check structured provider strings, including nested tool JSON."""
        if isinstance(value, str):
            if any(original in value for _, _, original in FORMAT_FACTS):
                return True
            try:
                decoded = json.loads(value)
            except (ValueError, TypeError):
                return False
            return decoded != value and Proof.formats_original_in(decoded)
        if isinstance(value, dict):
            return any(Proof.formats_original_in(key) or Proof.formats_original_in(item) for key, item in value.items())
        if isinstance(value, list):
            return any(Proof.formats_original_in(item) for item in value)
        return False

    def formats_guide_count(self, payload):
        path = getattr(self.args, "artifact_skill", None) or Path(__file__).parent.parent / "budget/artifact-workflow.md"
        guide = path.read_text(encoding="utf-8")
        self.check("format source guide is the accepted complete native Skill", hashlib.sha256(guide.encode()).hexdigest() == FORMAT_GUIDE_SHA256)
        texts = [payload.get("instructions") or ""]
        for item in payload["input"]:
            if item.get("role") in ("system", "developer"):
                content = item.get("content", [])
                texts.extend([content] if isinstance(content, str) else [part.get("text", "") for part in content if isinstance(part, dict)])
        return sum(text.count(guide) for text in texts)

    def formats_tool_step(self, payload, count):
        """Fixed provider leaf: native tool outputs own every File ID/SHA/path."""
        outputs, inspections, plans, facts, extension = [], [], [], {}, None
        call_names = {item.get("call_id"): item.get("name") for item in payload["input"]
            if item.get("type") == "function_call" and item.get("call_id")}
        for item in payload["input"]:
            if item.get("role") == "user":
                content = item.get("content", [])
                text = content if isinstance(content, str) else "\n".join(
                    part.get("text", "") for part in content if isinstance(part, dict))
                match = re.search(r"NATIVE_FORMAT=(xlsx|pptx)", text)
                if match: extension = match.group(1)
                for key, _, _ in FORMAT_FACTS:
                    match = re.search(r"^FIELD_" + key + r"=(\[\[[^\[\]\n]+\]\])$", text, re.M)
                    if match: facts[key] = match.group(1)
            if item.get("type") != "function_call_output": continue
            text = item.get("output")
            if isinstance(text, list): text = "".join(part.get("text", "") for part in text if isinstance(part, dict))
            try: value = json.loads(text)
            except (TypeError, ValueError): continue
            name = call_names.get(item.get("call_id"))
            if isinstance(value, dict) and name in ("create_office_spreadsheet", "create_office_presentation",
                    "apply_office_spreadsheet_batch", "apply_office_presentation_batch") and "result_file_id" in value:
                self.check("native Office result binds its actual operation File ID and digest",
                    bool(re.fullmatch(r"[0-9a-f-]{36}", str(value["result_file_id"])))
                    and bool(re.fullmatch(r"[0-9a-f]{64}", str(value.get("result_sha256"))))
                    and value.get("result_file", {}).get("id") == value["result_file_id"]
                    and value.get("download_url") == "/api/v1/files/" + value["result_file_id"] + "/content")
                outputs.append(value)
            if isinstance(value, dict) and name in ("inspect_office_spreadsheet", "inspect_office_presentation") and "officecli_result" in value:
                inspections.append(value)
            if isinstance(value, dict) and name in ("create_tasks", "update_task") and isinstance(value.get("tasks"), list):
                plans.append(value["tasks"])
        self.check("format leaf receives its selected format and all seven protected fields",
            extension in ("xlsx", "pptx") and set(facts) == {key for key, _, _ in FORMAT_FACTS})
        if count == 0:
            return "create_tasks", {"tasks": [{"content": "Create an independent " + extension.upper()
                + " from all seven provided fields (" + ", ".join(key for key, _, _ in FORMAT_FACTS)
                + "); preserve quotes/LF, literal digits and inside/outside controls; inspect/render the masked copy, "
                "finalize and deliver its verified native File link", "status": "in_progress"}]}
        self.check("format child receives its real native Tasks result", bool(plans) and len(plans[0]) == 1
            and isinstance(plans[0][0].get("id"), str) and bool(plans[0][0]["id"]))
        if count == 7:
            self.check("bounded format child completes its native plan after five Office operations", len(outputs) == 2
                and len(plans) == 2 and len(plans[-1]) == 1 and plans[-1][0]["id"] == plans[0][0]["id"]
                and plans[-1][0]["status"] == "completed")
            return None, "Worker native result NATIVE_CHILD_OFFICE_FORMATS NATIVE_CHILD_" + ("FIRST" if extension == "xlsx" else "SECOND") + " " + outputs[1]["download_url"]
        self.check("native child plan remains active before delivery", plans[-1][0]["status"] in ("pending", "in_progress"))
        if count == 1: return "load_officecli_skill", {"skill": "excel" if extension == "xlsx" else "pptx"}
        shape_text = "\n".join(key + ": " + facts[key] for key, _, _ in FORMAT_FACTS) + "\nInside-Control-17"
        if count == 2:
            if extension == "xlsx":
                commands = [{"command": "set", "path": "/Sheet1/A1", "props": {"value": "FIELD", "type": "string"}},
                    *[{"command": "set", "path": "/Sheet1/col[" + column + "]", "props": {"width": width}}
                        for column, width in (("A", "18"), ("B", "72"), ("C", "30"))],
                    *[{"command": "set", "path": f"/Sheet1/row[{index}]", "props": {"height": "40"}}
                        for index in range(2, 9)],
                    *[command for index, (key, _, _) in enumerate(FORMAT_FACTS, 2) for command in (
                        {"command": "set", "path": f"/Sheet1/A{index}", "props": {"value": key, "type": "string"}},
                        {"command": "set", "path": f"/Sheet1/B{index}", "props": {"value": facts[key], "type": "string", "wrap": "true", "valign": "top"}})],
                    {"command": "set", "path": "/Sheet1/C10", "props": {"value": "Outside-Control-42", "type": "string"}}]
            else:
                commands = [{"command": "add", "parent": "/", "type": "slide"},
                    {"command": "add", "parent": "/slide[1]", "type": "shape", "props": {"text": shape_text,
                        "x": "1cm", "y": "1cm", "width": "23cm", "height": "14cm", "size": "18"}},
                    {"command": "add", "parent": "/slide[1]", "type": "shape", "props": {"text": "Outside-Control-42",
                        "x": "1cm", "y": "16cm", "width": "23cm", "height": "2cm", "size": "18"}}]
            return ("create_office_spreadsheet" if extension == "xlsx" else "create_office_presentation"), {
                "output_name": "goal623-masked." + extension, "commands": commands}
        if count == 6:
            self.check("native plan completion follows actual final File delivery", len(outputs) == 2
                and isinstance(outputs[1].get("download_url"), str) and bool(outputs[1]["download_url"]))
            return "update_task", {"id": plans[0][0]["id"], "status": "completed"}
        self.check("format continuation carries its native masked File result", len(outputs) == 1)
        masked = outputs[0]
        if count == 3:
            return ("inspect_office_spreadsheet" if extension == "xlsx" else "inspect_office_presentation"), {
                "file_id": masked["result_file_id"], "command_payload":
                {"command": "view", "mode": "text", "range": "Sheet1!A1:C10"} if extension == "xlsx" else
                {"command": "query", "selector": "shape", "limit": 50}}
        if count == 4:
            return "render_office_file", {"file_id": masked["result_file_id"], "format": extension, **({"grid": 1} if extension == "pptx" else {})}
        if count != 5: raise AssertionError("Fixed format provider step exceeded five Office operations and native plan lifecycle")
        inspected = [row for row in inspections if row["source_sha256"] == masked["result_sha256"]]
        self.check("format finalization follows its actual native masked inspection", len(inspected) == 1)
        if extension == "xlsx":
            self.check("complete native XLSX inspection retains every masked field", all(
                value in json.dumps(inspected[0]["officecli_result"], ensure_ascii=False) for value in facts.values()))
            commands = [{"command": "set", "path": f"/Sheet1/B{index}", "expected_masked_value": facts[key],
                "props": {"value": facts[key], "type": "string"}} for index, (key, _, _) in enumerate(FORMAT_FACTS, 2)]
        else:
            targets = [row for row in inspected[0]["officecli_result"]["data"]["results"] if row.get("text") == shape_text]
            self.check("PPTX wholeShape comes from one exact native masked query result", len(targets) == 1)
            commands = [{"command": "set", "path": targets[0]["path"], "expected_masked_value": shape_text, "props": {"text": shape_text}}]
        return ("apply_office_spreadsheet_batch" if extension == "xlsx" else "apply_office_presentation_batch"), {
            "file_id": masked["result_file_id"], "expected_source_sha256": masked["result_sha256"],
            "output_name": "goal623-final." + extension, "anonymizer_finalize": True, "commands": commands}

    async def request(self, method, url, data, **kwargs):
        payload = json.loads(data)
        self.check("fixed provider receives native Responses stream request", url.endswith("/responses")
            and payload.get("stream") is True and "input" in payload and "messages" not in payload)
        self.report["provider_payloads"].append(copy.deepcopy(payload))
        model = payload["model"]
        native_child = getattr(self.args, "native_child", False)
        raw = json.dumps(payload, ensure_ascii=False)
        case = next((label for label in ("OFFICE_FORMATS", "OFFICE_REAL", "CORPORATE", "SINGLE", "PARALLEL_ERROR", "PARALLEL")
                     if "NATIVE_CHILD_" + label in raw), "") if native_child else ""
        is_parent = model in ("gpt-4.1-mini", "gpt-4o-mini") if native_child else model == PARENT
        if case == "OFFICE_FORMATS":
            is_parent = "FORMATS_PARENT_ONLY_623" in raw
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
            if case == "OFFICE_FORMATS":
                self.check("all actual format provider string values exclude all original synthetic facts",
                    not self.formats_original_in(payload))
                self.check("complete selected native Skill reaches each actual format request exactly once",
                    self.formats_guide_count(payload) == 1)
                if is_parent and count in (0, 1):
                    fields = "\n".join("FIELD_" + key + "=" + re.search(
                        r"FIELD_" + key + r"=(\[\[[^\[\]\n]+\]\])", raw.replace("\\n", "\n")).group(1)
                        for key, _, _ in FORMAT_FACTS)
                    extension, label = ("xlsx", "FIRST") if count == 0 else ("pptx", "SECOND")
                    function = {"name": "delegate_task", "arguments": json.dumps({"task":
                        "NATIVE_CHILD_OFFICE_FORMATS NATIVE_CHILD_" + label + " NATIVE_FORMAT=" + extension + "\nCreate only this requested independent format file. "
                        "Use the complete selected artifact-workflow and installed format guides. Preserve every field, "
                        "inside/outside control, quotes and line breaks. Inspect/render only the masked versions, then finalize "
                        "locally and return its exact native File link. Do not render/read final images for the model.\n" + fields,
                        "context": "", "file_ids": [], "background": False}, ensure_ascii=False)}
                    native_text = ""
                elif not is_parent:
                    name, arguments = self.formats_tool_step(payload, count)
                    function = {"name": name, "arguments": json.dumps(arguments, ensure_ascii=False)} if name else None
                    native_text = "" if function else arguments
                else:
                    self.check("formats parent stops after two sequential native delegations", count == 2)
                    native_text = "Parent native result NATIVE_CHILD_OFFICE_FORMATS " + " ".join(
                        re.findall(r"/api/v1/files/[0-9a-f-]+/content", raw))
            elif case == "OFFICE_REAL":
                source_id = re.search(r"NATIVE_SOURCE_FILE_ID=([0-9a-f-]{36})", raw).group(1)
                outputs = []
                inspections = []
                last_output_text = ""
                for item in payload["input"]:
                    if item.get("type") != "function_call_output":
                        continue
                    text_output = item.get("output")
                    if isinstance(text_output, list):
                        text_output = "".join(part.get("text", "") for part in text_output if isinstance(part, dict))
                    last_output_text = text_output if isinstance(text_output, str) else ""
                    try:
                        data_output = json.loads(text_output)
                    except (TypeError, ValueError):
                        continue
                    if isinstance(data_output, dict) and "result_file_id" in data_output:
                        outputs.append(data_output)
                    if isinstance(data_output, dict) and "officecli_result" in data_output:
                        inspections.append(data_output)
                person = next(item for item in markers if "PER:" in item)
                company = next(item for item in markers if "ORG:" in item)
                inflected = person[:-2] + "|gent]]"
                if is_parent and count == 0:
                    function = {"name": "run_sub_agent", "arguments": json.dumps({"description": "Fill approved native DOCX",
                        "prompt": SKILL + " Fill only the two declared placeholders, inspect the masked layout, finalize locally. NATIVE_CHILD_OFFICE_REAL NATIVE_CHILD_FIRST NATIVE_SOURCE_FILE_ID=" + source_id + " " + facts})}
                elif not is_parent:
                    if count == 2:
                        self.check("fixed edit follows actual approved File inspection", any(
                            item["source_sha256"] == TEMPLATE_SHA256 and all(
                                text in json.dumps(item["officecli_result"], ensure_ascii=False)
                                for text in ("Физическое лицо (родительный)", "Юридическое наименование"))
                            for item in inspections))
                    calls = [
                        ("load_officecli_skill", {"skill": "word"}),
                        ("inspect_office_document", {"file_id": source_id, "command_payload": {"command": "view", "mode": "text"}}),
                        ("apply_office_batch", {"file_id": source_id, "expected_source_sha256": TEMPLATE_SHA256,
                            "output_name": "goal623-masked.docx", "commands": [
                            {"command": "set", "path": "/body", "props": {"find": "Физическое лицо (родительный)", "replace": inflected}},
                            {"command": "set", "path": "/body", "props": {"find": "Юридическое наименование", "replace": company}}]}),
                    ]
                    if count < len(calls):
                        name, arguments = calls[count]
                    elif count < 6:
                        self.check("real Office continuation carries an actual masked File result", bool(outputs))
                        masked = outputs[0]
                        name, arguments = (
                            ("inspect_office_document", {"file_id": masked["result_file_id"], "command_payload": {"command": "view", "mode": "text"}}) if count == 3 else
                            ("render_office_file", {"file_id": masked["result_file_id"], "format": "docx", "grid": 2}) if count == 4 else
                            ("apply_office_batch", {"file_id": masked["result_file_id"], "output_name": "goal623-final.docx",
                                "expected_source_sha256": masked["result_sha256"], "anonymizer_finalize": True,
                                "commands": [{"command": "set", "path": "/body", "props": {"find": marker, "replace": marker}}
                                             for marker in (inflected, company)]}))
                    else:
                        name, arguments = None, None
                    if name:
                        function = {"name": name, "arguments": json.dumps(arguments, ensure_ascii=False)}
                native_text = "" if function else ("Parent native result NATIVE_CHILD_OFFICE_REAL " + last_output_text if is_parent else
                    "Worker native result NATIVE_CHILD_OFFICE_REAL NATIVE_CHILD_FIRST " + outputs[-1]["download_url"])
            else:
                native_text = None
            if case not in ("OFFICE_REAL", "OFFICE_FORMATS") and is_parent and count == 0:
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
            if native_text is None:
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
            if case == "OFFICE_FORMATS":
                from jsonschema import validate
                advertised = [tool.get("function", tool) for tool in payload.get("tools", [])
                    if tool.get("function", tool).get("name") == function["name"]]
                self.check("fixed format call is present once in the actual advertised native schema", len(advertised) == 1)
                validate(json.loads(function["arguments"]), advertised[0]["parameters"])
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
        meta = (json.loads(row[1])["history"]["messages"][self.answer].get("meta") or {}) if row else {}
        if getattr(self.args, "office_url", None):
            self.report.setdefault("office_sql_snapshots", []).append({"boundary": boundary,
                "actor_id": row[0] if row else None, "root_chat_id": self.chat, "root_answer_id": self.answer,
                "meta": {key: copy.deepcopy(meta.get(key)) for key in ("owui_anonymizer", "owui_anonymizer_checkpoints")}})
        self.check("independent root SQL retains native actor", row is not None and row[0] == self.user.id)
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

    async def prepare_real_office(self, base_url, body):
        import aiohttp
        from open_webui.models.auths import Auths
        from open_webui.models.skills import Skills
        from open_webui.utils.auth import get_password_hash
        from employee_budget_anonymizer_native import approve_native_office_baseline
        password = "Synthetic-Office-only-623!"
        password_hash = await get_password_hash(password)
        self.check("native password owner prepares the ordinary human session", await Auths.update_user_password_by_id(
            self.user.id, password_hash))
        foreign = await Auths.insert_new_auth("foreign-office@example.invalid", password_hash, "Foreign File owner", role="user")
        operator = await Auths.insert_new_auth("operator-office@example.invalid", password_hash, "Approved baseline operator", role="admin")
        self.check("real native approval and foreign actors exist", foreign.role == "user" and operator.role == "admin")
        async with aiohttp.ClientSession(trust_env=False, timeout=aiohttp.ClientTimeout(total=60)) as session:
            async def login(user):
                async with session.post(base_url + "/api/v1/auths/signin", json={"email": user.email, "password": password}) as response:
                    value = await response.json()
                    self.check("native password HTTP creates a genuine human session", response.status == 200 and value.get("token"))
                    return "Bearer " + value["token"]
            self.human_authorization = await login(self.user)
            foreign_authorization = await login(foreign)
            raw = self.args.template.read_bytes()
            self.check("approved input bytes retain the exact source version", hashlib.sha256(raw).hexdigest() == TEMPLATE_SHA256)
            async def upload(authorization, name):
                data = aiohttp.FormData()
                data.add_field("file", raw, filename=name, content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document")
                async with session.post(base_url + "/api/v1/files/?process=false", headers={"Authorization": authorization}, data=data) as response:
                    value = await response.json()
                    self.check("native HTTP uploads a real File without retrieval/model processing", response.status == 200 and value.get("id"))
                    return value
            self.source_file = await upload(self.human_authorization, "approved-template.docx")
            self.foreign_file = await upload(foreign_authorization, "foreign-template.docx")
        binding = await approve_native_office_baseline(self.source_file["id"], TEMPLATE_SHA256,
            TEMPLATE_MEDIA, operator, SECRET)
        self.report["real_office"] = {"source_file_id": self.source_file["id"], "source_sha256": TEMPLATE_SHA256,
            "media_sha256": TEMPLATE_MEDIA, "baseline": binding, "auth": [], "artifacts": {},
            "human_session_sha256": hashlib.sha256(self.human_authorization[7:].encode()).hexdigest()}
        self.template = self.template.replace("synthetic-original", self.source_file["id"])
        self.skill = await Skills.update_skill_by_id(SKILL, {"content": self.template,
            "expected_version_id": self.skill.version_id}, user_id=self.user.id)
        self.check("native Skill history pins the actual approved File", self.source_file["id"] in self.skill.content and bool(self.skill.version_id))
        files = [{"id": self.source_file["id"], "type": "file", "name": "approved-template.docx"}]
        body["files"] = body["user_message"]["files"] = files
        prompt = body["user_message"]["content"] + " NATIVE_SOURCE_FILE_ID=" + self.source_file["id"]
        body["user_message"]["content"] = prompt
        body["messages"][-1]["content"] = prompt
        await self.Chats.upsert_message_to_chat_by_id_and_message_id(self.chat, self.user_message,
            {**body["user_message"], "childrenIds": [self.answer]})

    async def finish_real_office(self, base_url):
        import aiohttp
        import base64
        import io
        from zipfile import ZipFile
        from xml.etree import ElementTree as ET
        from open_webui.models.auths import Auths
        from open_webui.internal.db import get_async_db_context
        report = self.report["real_office"]
        self.check("native child completes the declared Office workflow in order", [item["name"] for item in self.effects]
            == ["load_officecli_skill", "inspect_office_document", "apply_office_batch",
                "inspect_office_document", "render_office_file", "apply_office_batch"])
        applied = [item["data"] for item in self.effects if item["name"] == "apply_office_batch"]
        self.check("real native Office creates separate masked and final File copies", len(applied) == 2
            and len({applied[0]["result_file_id"], applied[1]["result_file_id"], self.source_file["id"]}) == 3
            and all(item["source_bytes_preserved"] and item["bounded_processes_completed"]
                    and item["source"] == "officecli v1.0.152" for item in applied))
        final = applied[-1]
        report["result"] = final
        artifacts = self.args.output / "artifacts"
        artifacts.mkdir(exist_ok=True)
        before = await self.native_observation()
        async with aiohttp.ClientSession(trust_env=False, timeout=aiohttp.ClientTimeout(total=90)) as session:
            async def office(path, authorization, payload, expected=200, subject="human"):
                async with session.post(self.args.office_url + path, headers={"Authorization": authorization,
                    "X-OpenWebUI-Chat-Id": self.chat, "X-OpenWebUI-Message-Id": self.answer}, json=payload) as response:
                    data = await response.read()
                    report["auth"].append({"route": path, "subject": subject, "status": response.status, "expected": expected})
                    self.check("actual Office/public native auth returns the expected status", response.status == expected)
                    if path == "/v1/officecli/render" and response.status == 200:
                        self.check("local final PNG is bound to the exact final File version",
                            response.headers.get("X-OfficeCLI-Source-SHA256") == final["result_sha256"])
                    return data
            for subject, authorization in (("human", self.human_authorization), ("stock_subagent", self.child_authorization)):
                await office("/v1/officecli/skills/load", authorization, {"skill": "word"}, subject=subject)
            await office("/v1/officecli/skills/load", "Bearer invalid-synthetic", {"skill": "word"}, 401, "invalid")
            async with session.get(base_url + "/api/v1/files/" + self.foreign_file["id"] + "/content",
                    headers={"Authorization": self.child_authorization}) as denied:
                self.check("native File ACL rejects the stock child foreign File", denied.status == 404)
            denial = await office("/v1/officecli/documents/inspect", self.child_authorization,
                {"file_id": self.foreign_file["id"], "command_payload": {"command": "view", "mode": "text"}}, 502, "stock_subagent_foreign_file")
            self.check("legacy foreign-File translation contains only the native download failure",
                json.loads(denial) == {"detail": "OpenWebUI public API GET /api/v1/files/"
                    + self.foreign_file["id"] + "/content failed"})
            for name, file_id in (("source.docx", self.source_file["id"]), ("masked.docx", applied[0]["result_file_id"]),
                                  ("goal623-final.docx", final["result_file_id"])):
                async with session.get(base_url + "/api/v1/files/" + file_id + "/content",
                    headers={"Authorization": self.human_authorization}) as response:
                    self.check("actual human downloads the owned native File", response.status == 200)
                    raw = await response.read()
                (artifacts / name).write_bytes(raw)
                report["artifacts"][name] = {"sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw), "file_id": file_id}
            self.check("approved original File bytes remain unchanged", report["artifacts"]["source.docx"]["sha256"] == TEMPLATE_SHA256)
            self.check("human downloads the exact masked and final versions returned by native Office",
                report["artifacts"]["masked.docx"]["sha256"] == applied[0]["result_sha256"]
                and report["artifacts"]["goal623-final.docx"]["sha256"] == final["result_sha256"])
            raw = (artifacts / "goal623-final.docx").read_bytes()
            with ZipFile(io.BytesIO(raw)) as package:
                media = {name: hashlib.sha256(package.read(name)).hexdigest() for name in package.namelist() if name.startswith("word/media/")}
                texts = " ".join(ET.fromstring(package.read("word/document.xml")).itertext())
            from saved_chat_receipt_fixture import COMPANY
            self.check("final local DOCX retains approved images and restored inflection/company without markers",
                media == TEMPLATE_MEDIA and "Ивана Петрова" in texts and COMPANY in texts and "[[" not in texts)
            word = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
            def paragraph_texts(package, name):
                return ["".join(node.text or "" for node in paragraph.iter(word + "t"))
                    for paragraph in ET.fromstring(package.read(name)).iter(word + "p")]
            with ZipFile(artifacts / "source.docx") as original, ZipFile(io.BytesIO(raw)) as result:
                source_parts = {name for name in original.namelist() if name.startswith("word/") and name.endswith(".xml")}
                for name in sorted(source_parts):
                    expected = [value.replace("Физическое лицо (родительный)", "Ивана Петрова")
                        .replace("Юридическое наименование", COMPANY) if name == "word/document.xml" else value
                        for value in paragraph_texts(original, name)]
                    self.check("complete original paragraph text survives the declared edits: " + name,
                        name in result.namelist() and paragraph_texts(result, name) == expected)
                source_xml = ET.fromstring(original.read("word/document.xml"))
                result_xml = ET.fromstring(result.read("word/document.xml"))
                structure = {tag: {"source": len(list(source_xml.iter(word + tag))),
                    "final": len(list(result_xml.iter(word + tag)))} for tag in ("p", "tbl", "sectPr")}
                self.check("native final copy preserves paragraphs tables and sections",
                    all(item["source"] == item["final"] for item in structure.values()))
                report["preserved_structure"] = structure
            final_read = await office("/v1/officecli/documents/inspect", self.human_authorization,
                {"file_id": final["result_file_id"], "command_payload": {"command": "view", "mode": "text"}})
            self.check("local human inspection belongs to the exact final File version",
                json.loads(final_read)["source_sha256"] == final["result_sha256"])
            (artifacts / "final-local-read.json").write_bytes(final_read)
            final_png = await office("/v1/officecli/render", self.human_authorization,
                {"file_id": final["result_file_id"], "format": "docx", "grid": 2})
            self.check("actual final render is retained locally only", final_png.startswith(b"\x89PNG\r\n\x1a\n"))
            (artifacts / "final-local-only.png").write_bytes(final_png)
            report["artifacts"]["final-local-only.png"] = {"sha256": hashlib.sha256(final_png).hexdigest(), "bytes": len(final_png), "model_input": False}
            masked_render = next(item for item in self.effects if item["name"] == "render_office_file")
            self.check("only the bound masked copy was rendered during the child workflow",
                masked_render["params"]["file_id"] == applied[0]["result_file_id"] and isinstance(masked_render["data"], str)
                and masked_render["source_sha256"] == applied[0]["result_sha256"]
                and masked_render["data"].startswith("data:image/png;base64,"))
            masked_png = base64.b64decode(masked_render["data"].split(",", 1)[1])
            image_hashes = set()
            for call in before["requests"]:
                for item in call["body"].get("input", []):
                    for field in ("content", "output"):
                        for part in item.get(field, []) if isinstance(item.get(field), list) else []:
                            if isinstance(part, dict) and part.get("type") == "input_image":
                                uri = part.get("image_url", "")
                                if uri.startswith("data:image/png;base64,"):
                                    image_hashes.add(hashlib.sha256(base64.b64decode(uri.split(",", 1)[1])).hexdigest())
            self.check("actual provider receives only the verified masked preview bytes",
                image_hashes == {hashlib.sha256(masked_png).hexdigest()}
                and hashlib.sha256(final_png).hexdigest() not in image_hashes)
            report["provider_image_sha256"] = sorted(image_hashes)
            (artifacts / "masked-preview.png").write_bytes(masked_png)
            report["artifacts"]["masked-preview.png"] = {"sha256": hashlib.sha256(masked_png).hexdigest(), "bytes": len(masked_png), "model_input": True}
            async with get_async_db_context() as db:
                self.check("native Auth owner revokes the actual sessions", await Auths.revoke_sessions_by_user_id(self.user.id, db=db))
                await db.commit()
            for subject, authorization in (("revoked_human", self.human_authorization), ("revoked_stock_subagent", self.child_authorization)):
                await office("/v1/officecli/skills/load", authorization, {"skill": "word"}, 401, subject)
        after = await self.native_observation()
        self.check("local final reads/renders and auth negatives make no model call", len(before["requests"]) == len(after["requests"]))
        self.report["office_effects"] = copy.deepcopy(self.effects)

    async def prepare_formats_http(self, base_url):
        import aiohttp
        import importlib
        import socketio
        from open_webui.utils.models import get_all_models
        from open_webui.utils.access_control import has_connection_access
        from open_webui.models.config import Config
        from test_saved_chat_receipt import create_catalog_actor
        self.foreign_actor = await create_catalog_actor(actor_id=str(uuid4()), email="foreign@formats.invalid",
            password="Synthetic-Office-only-623!", name="Foreign File owner", role="user")
        async with aiohttp.ClientSession(trust_env=False, timeout=aiohttp.ClientTimeout(total=30)) as session:
            for actor, attribute in ((self.user, "human_authorization"), (self.foreign_actor, "foreign_authorization")):
                async with session.post(base_url + "/api/v1/auths/signin", json={"email": actor.email,
                        "password": "Synthetic-Office-only-623!"}) as response:
                    signed = await response.json()
                    self.check("formats use genuine native ordinary human signin", response.status == 200 and bool(signed.get("token")))
                    setattr(self, attribute, "Bearer " + signed["token"])
        # The lifespan has completed. This supported resolver, rather than a
        # manual cache projection, owns the effective model and provider map.
        await get_all_models(self.native_parent_request, refresh=True, user=self.user)
        self.check("ordinary base model resolves through the real catalog owner",
            self.profile["id"] in self.main.app.state.MODELS)
        connection = (await Config.get("tool_server.connections"))[0]
        self.check("unchanged native Office connection ACL admits the ordinary actor",
            self.user.role == "user" and await has_connection_access(self.user, connection))
        self.report["formats"]["resolved_parent"] = copy.deepcopy(self.main.app.state.MODELS[self.profile["id"]])
        # Use the installed Socket.IO client against the already owned server;
        # the native connect/auth handler remains the only session owner.
        self.socket_http = aiohttp.ClientSession(trust_env=False, timeout=aiohttp.ClientTimeout(total=None, sock_connect=10))
        self.native_socket = socketio.AsyncClient(http_session=self.socket_http, reconnection=False,
            logger=False, engineio_logger=False, request_timeout=10, handle_sigint=False)
        await self.native_socket.connect(base_url, socketio_path="ws/socket.io", transports=["websocket"],
            auth={"token": self.human_authorization.removeprefix("Bearer ")}, wait_timeout=15)
        sid = self.native_socket.get_sid("/")
        socket_owner = importlib.import_module("open_webui.socket.main")
        # always_connect acknowledges the namespace before native async auth.
        # The auth lookup disconnects an unready SID, so wait for its owner first.
        auth_deadline = asyncio.get_running_loop().time() + 15
        while sid not in socket_owner.LOCAL_AUTHENTICATED_SIDS:
            if not self.native_socket.connected or asyncio.get_running_loop().time() >= auth_deadline:
                raise TimeoutError("Native Socket.IO authenticated namespace readiness")
            await asyncio.sleep(.05)
        actor = await socket_owner.get_socket_session_user(sid, wait_for_disconnect=False)
        self.check("real native Socket.IO namespace authenticates this ordinary human", self.native_socket.connected
            and isinstance(sid, str) and bool(sid) and actor is not None and actor["id"] == self.user.id and actor["role"] == "user")
        self.report["formats"]["socket"] = {"source": "installed AsyncClient/native Socket.IO connect and session auth owner",
            "namespace_sid_sha256": hashlib.sha256(sid.encode()).hexdigest(), "transport": self.native_socket.transport(),
            "ordinary_actor": actor["id"], "browser_UX_qualified": False}

    async def finish_formats(self, base_url):
        """Read actual Files/OOXML and render locally after the model loop."""
        import aiohttp
        import base64
        from zipfile import ZipFile
        from xml.etree import ElementTree as ET
        expected_order = ["load_officecli_skill", "create_office_spreadsheet", "inspect_office_spreadsheet",
            "render_office_file", "apply_office_spreadsheet_batch", "load_officecli_skill", "create_office_presentation",
            "inspect_office_presentation", "render_office_file", "apply_office_presentation_batch"]
        self.check("two sequential real children perform exactly the ten declared format operations", [row["name"] for row in self.effects] == expected_order)
        report, artifacts = self.report["formats"], self.args.output / "artifacts"
        report["results"], report["auth"] = {}, []
        before = await self.native_observation()
        async with aiohttp.ClientSession(trust_env=False, timeout=aiohttp.ClientTimeout(total=90)) as session:
            for extension, created_at, applied_at in (("xlsx", 1, 4), ("pptx", 6, 9)):
                masked, final = self.effects[created_at]["data"], self.effects[applied_at]["data"]
                report["results"][extension] = final
                self.check("native final format File is a distinct preserved-source copy", final["source_bytes_preserved"]
                    and final["bounded_processes_completed"] and masked["result_file_id"] != final["result_file_id"])
                for label, credential, expected_status in (("human", self.human_authorization, 200),
                        ("stock_child", self.child_authorization, 200), ("foreign", self.foreign_authorization, 404)):
                    async with session.get(base_url + "/api/v1/files/" + final["result_file_id"] + "/content",
                            headers={"Authorization": credential}) as response:
                        raw = await response.read()
                        self.check("actual format File has the declared native owner ACL", response.status == expected_status)
                        report["auth"].append({"format": extension, "subject": label, "native_status": response.status})
                        if expected_status == 200:
                            self.check("human and child read the exact model-issued final File bytes",
                                hashlib.sha256(raw).hexdigest() == final["result_sha256"])
                path = artifacts / ("final-native." + extension)
                self.check("retained final artifact is the native File version", hashlib.sha256(path.read_bytes()).hexdigest() == final["result_sha256"])
                # Positive foreign owner read prevents a nonexistent File from
                # making the negative ACL assertion pass accidentally.
                form = aiohttp.FormData()
                form.add_field("file", path.read_bytes(), filename="foreign." + extension,
                    content_type="application/vnd.openxmlformats-officedocument." + ("spreadsheetml.sheet" if extension == "xlsx" else "presentationml.presentation"))
                async with session.post(base_url + "/api/v1/files/?process=false", headers={"Authorization": self.foreign_authorization}, data=form) as response:
                    foreign = await response.json()
                    self.check("foreign format fixture is a genuine separate native File", response.status == 200 and foreign.get("id"))
                async with session.get(base_url + "/api/v1/files/" + foreign["id"] + "/content", headers={"Authorization": self.foreign_authorization}) as response:
                    self.check("foreign owner can read its existing format File", response.status == 200
                        and hashlib.sha256(await response.read()).hexdigest() == final["result_sha256"])
                async with session.get(base_url + "/api/v1/files/" + foreign["id"] + "/content", headers={"Authorization": self.child_authorization}) as response:
                    self.check("stock child cannot read the existing foreign-owned format File", response.status == 404)
                    await response.read()
                endpoint = "/v1/officecli/" + ("spreadsheets" if extension == "xlsx" else "presentations") + "/inspect"
                command = {"command": "view", "mode": "text", "range": "Sheet1!A1:C10"} if extension == "xlsx" else {"command": "query", "selector": "shape", "limit": 50}
                headers = {"Authorization": self.human_authorization, "X-OpenWebUI-Chat-Id": self.chat, "X-OpenWebUI-Message-Id": self.answer}
                async with session.post(self.args.office_url + endpoint, headers={**headers, "Authorization": self.child_authorization},
                        json={"file_id": foreign["id"], "command_payload": command}) as response:
                    denied = await response.json()
                    self.check("legacy Office 502 contains only the native foreign File ACL failure", response.status == 502
                        and denied == {"detail": "OpenWebUI public API GET /api/v1/files/" + foreign["id"] + "/content failed"})
                async with session.post(self.args.office_url + endpoint, headers=headers,
                        json={"file_id": final["result_file_id"], "command_payload": command}) as response:
                    native_read = await response.json()
                    self.check("human native format inspection opens the exact final version", response.status == 200
                        and native_read["source_sha256"] == final["result_sha256"])
                    (artifacts / ("final-local-read." + extension + ".json")).write_text(json.dumps(native_read, ensure_ascii=False), encoding="utf-8")
                async with session.post(self.args.office_url + "/v1/officecli/render", headers=headers,
                        json={"file_id": final["result_file_id"], "format": extension, **({"grid": 1} if extension == "pptx" else {})}) as response:
                    png = await response.read()
                    self.check("local final format render is bound to the native model-issued File", response.status == 200
                        and response.headers.get("X-OfficeCLI-Source-SHA256") == final["result_sha256"] and png.startswith(b"\x89PNG\r\n\x1a\n"))
                    name = "final-local-only." + extension + ".png"
                    (artifacts / name).write_bytes(png)
                    report["artifacts"][name] = {"sha256": hashlib.sha256(png).hexdigest(), "bytes": len(png), "model_input": False}
                self.check_formats_xml(artifacts / ("masked-native." + extension), path, extension)
        after = await self.native_observation()
        self.check("post-loop human native Files inspection/render/ACL make no provider call", len(before["requests"]) == len(after["requests"]))
        masked_hashes = {hashlib.sha256(base64.b64decode(row["data"].split(",", 1)[1])).hexdigest()
            for row in self.effects if row["name"] == "render_office_file"}
        provider_hashes = set()
        def images(value, found):
            if isinstance(value, dict):
                for child in value.values(): images(child, found)
            elif isinstance(value, list):
                for child in value: images(child, found)
            elif isinstance(value, str) and value.startswith("data:image/png;base64,"):
                found.add(hashlib.sha256(base64.b64decode(value.split(",", 1)[1])).hexdigest())
        for row in before["requests"]:
            found = set()
            images(row["body"], found)
            self.check("each actual format provider request stays within one masked image policy", len(found) <= 1
                and not (found and "FORMATS_PARENT_ONLY_623" in json.dumps(row["body"])))
            provider_hashes.update(found)
        self.check("provider saw exactly both actual masked previews and no final PNG", provider_hashes == masked_hashes
            and all(row["sha256"] not in provider_hashes for name, row in report["artifacts"].items() if name.startswith("final-local-only.")))
        report["provider_image_sha256"] = sorted(provider_hashes)
        await self.Chats.update_chat_tasks_by_id(self.chat, [{**row, "status": "completed"} for row in self.format_tasks])
        report["task_fixture_scope"] = "Pre-existing parent Tasks seeded through native Chats for this component case; completed after actual Files/props/ACL/render checks, not model-planning acceptance"
        report["saved_task_plans"] = {"parent": await self.Chats.get_chat_tasks_by_id(self.chat), "children": []}
        self.check("parent native plan is completed after actual artifact acceptance", bool(report["saved_task_plans"]["parent"])
            and all(task.get("status") == "completed" for task in report["saved_task_plans"]["parent"]))
        for child in self.report["native_cases"][-1]["children"]:
            chat_id = child["body"]["chat_id"]
            own_chat = await self.Chats.get_chat_by_id_and_user_id(chat_id, self.user.id)
            tasks = own_chat.tasks if own_chat else []
            report["saved_task_plans"]["children"].append({"chat_id": chat_id, "tasks": tasks})
            self.check("each real child owns its completed native Tool-created plan", len(tasks or []) == 1
                and tasks[0].get("status") == "completed" and bool(tasks[0].get("id")))

    def check_formats_xml(self, masked, final, extension):
        """Read-only artifact semantics/props; OfficeCLI remains the writer."""
        from zipfile import ZipFile
        from xml.etree import ElementTree as ET
        def canonical(node): return ET.canonicalize(ET.tostring(node, encoding="unicode"))
        with ZipFile(masked) as source, ZipFile(final) as result:
            if extension == "xlsx":
                ns = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
                def cells(archive):
                    root = ET.fromstring(archive.read("xl/worksheets/sheet1.xml"))
                    strings = []
                    if "xl/sharedStrings.xml" in archive.namelist():
                        strings = ["".join(row.itertext()) for row in ET.fromstring(archive.read("xl/sharedStrings.xml"))]
                    found = {}
                    for cell in root.iter(ns + "c"):
                        value = cell.find(ns + "v")
                        text = strings[int(value.text)] if cell.get("t") == "s" else "".join(cell.itertext())
                        found[cell.get("r")] = (text, cell)
                    return found
                old, new = cells(source), cells(result)
                targets = {f"B{index}" for index, _ in enumerate(FORMAT_FACTS, 2)}
                self.check("XLSX retains every cell and all literal participant/requisite values", set(old) == set(new)
                    and all(new[f"B{index}"][0] == original and new[f"B{index}"][1].get("t") in {"s", "inlineStr", "str"}
                        for index, (_, _, original) in enumerate(FORMAT_FACTS, 2)))
                self.check("XLSX preserves every unrelated cell and complete style part",
                    all(canonical(old[key][1]) == canonical(new[key][1]) for key in old if key not in targets)
                    and source.read("xl/styles.xml") == result.read("xl/styles.xml"))
                source_sheet = ET.fromstring(source.read("xl/worksheets/sheet1.xml"))
                final_sheet = ET.fromstring(result.read("xl/worksheets/sheet1.xml"))
                self.check("XLSX preserves column widths row heights and target cell styles",
                    canonical(source_sheet.find(ns + "cols")) == canonical(final_sheet.find(ns + "cols"))
                    and [row.attrib for row in source_sheet.iter(ns + "row")] == [row.attrib for row in final_sheet.iter(ns + "row")]
                    and all(old[key][1].get("s") == new[key][1].get("s") for key in targets))
            else:
                p, a = "{http://schemas.openxmlformats.org/presentationml/2006/main}", "{http://schemas.openxmlformats.org/drawingml/2006/main}"
                def shapes(archive):
                    return {row.find(p + "nvSpPr/" + p + "cNvPr").get("id"): row
                        for row in ET.fromstring(archive.read("ppt/slides/slide1.xml")).iter(p + "sp")}
                old, new = shapes(source), shapes(result)
                target = next(key for key, row in old.items() if "Inside-Control-17" in "".join(row.itertext()))
                text = "\n".join("".join(row.itertext()) for row in new[target].iter(a + "p"))
                expected = "\n".join(key + ": " + original for key, _, original in FORMAT_FACTS) + "\nInside-Control-17"
                self.check("PPTX preserves full native paragraph text including quotes and LF", text == expected)
                self.check("PPTX preserves all outside shapes plus target identity and geometry", set(old) == set(new)
                    and all(canonical(old[key]) == canonical(new[key]) for key in old if key != target)
                    and all(canonical(old[target].find(p + tag)) == canonical(new[target].find(p + tag)) for tag in ("spPr", "nvSpPr")))
                source_styles = {canonical(row) for row in old[target].iter(a + "rPr")}
                final_styles = {canonical(row) for row in new[target].iter(a + "rPr")}
                self.check("PPTX retains the declared uniform text-run styling scope", len(source_styles) == 1 and final_styles == source_styles)

    async def auth_only(self, base_url):
        """Reupload the retained real result; no model turn or previous File identity is claimed."""
        import aiohttp
        from open_webui.models.auths import Auths
        from open_webui.internal.db import get_async_db_context
        from open_webui.utils.auth import get_password_hash
        from open_webui.utils.subagents import _build_request
        raw = self.args.final_artifact.read_bytes()
        self.check("auth-only input is the retained actual model-issued final artifact",
            hashlib.sha256(raw).hexdigest() == FINAL_ARTIFACT_SHA256)
        report = self.report["auth_only"] = {"scope": "New isolated human File reupload of actual final bytes; not the old cleared File ID or another model workflow",
            "artifact_sha256": FINAL_ARTIFACT_SHA256, "auth": [], "provider_calls": None, "detector_calls": None,
            "child_issuer": "Pinned upstream utils.subagents._build_request test-only seam; credential only, no child/model task",
            "native_issuer_module_sha256": hashlib.sha256(Path(_build_request.__code__.co_filename).read_bytes()).hexdigest(),
            "office_cli_denial_evidence": "Unchanged inspect source downloads before OfficeCLI; native404 raises before CLI admission. No runtime subprocess counter is claimed."}
        before = await self.native_observation()
        self.check("auth-only starts without provider or detector work", not before["requests"] and not before["detector_batches"])
        password = "Synthetic-Office-auth-only-623!"
        password_hash = await get_password_hash(password)
        self.check("native Auth owner sets the isolated ordinary human password",
            await Auths.update_user_password_by_id(self.user.id, password_hash))
        foreign = await Auths.insert_new_auth("foreign-auth-only@example.invalid", password_hash,
            "Foreign auth-only File owner", role="user")
        self.check("foreign positive-control actor is ordinary", foreign is not None and foreign.role == "user")
        async with aiohttp.ClientSession(trust_env=False, timeout=aiohttp.ClientTimeout(total=90)) as session:
            async def login(user):
                async with session.post(base_url + "/api/v1/auths/signin", json={"email": user.email, "password": password}) as response:
                    value = await response.json()
                    self.check("auth-only uses genuine native human signin", response.status == 200 and value.get("token"))
                    return "Bearer " + value["token"]
            human = await login(self.user)
            other = await login(foreign)
            source = self.Request({"type": "http", "method": "POST", "path": "/", "headers": [], "app": self.main.app})
            child_request = await _build_request(source, self.user.id, internal=False)
            child = "Bearer " + child_request.state.token.credentials
            report["credential_sha256"] = {label: hashlib.sha256(value.encode()).hexdigest()
                for label, value in (("human", human), ("stock_child", child), ("foreign_owner", other))}
            async def upload(authorization, name):
                data = aiohttp.FormData()
                data.add_field("file", raw, filename=name, content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document")
                async with session.post(base_url + "/api/v1/files/?process=false", headers={"Authorization": authorization}, data=data) as response:
                    value = await response.json()
                    self.check("auth-only reupload is a native File without retrieval processing", response.status == 200 and value.get("id"))
                    return value["id"]
            own = await upload(human, "actual-final-reupload.docx")
            foreign_file = await upload(other, "foreign-final-positive.docx")
            report.update(human_file_id=own, foreign_file_id=foreign_file)
            self.check("auth-only Files have distinct fresh identities", own != foreign_file)
            contexts = {}
            for actor in (self.user, foreign):
                aid = str(uuid4())
                created = await self.Chats.insert_new_chat(str(uuid4()), actor.id, self.ChatForm(chat={"title": "Auth-only File context",
                    "history": {"messages": {aid: {"id": aid, "role": "assistant", "content": "", "done": True}}, "currentId": aid}}))
                contexts[actor.id] = {"X-OpenWebUI-Chat-Id": created.id, "X-OpenWebUI-Message-Id": aid}
            async def native_file(subject, authorization, file_id, expected):
                async with session.get(base_url + "/api/v1/files/" + file_id + "/content", headers={"Authorization": authorization}) as response:
                    data = await response.read()
                    report["auth"].append({"route": "native File content", "subject": subject, "file_id": file_id, "status": response.status, "expected": expected})
                    self.check("native File ACL matches own/foreign authority", response.status == expected)
                    self.check("native File reply is exact artifact or a content-free denial",
                        hashlib.sha256(data).hexdigest() == FINAL_ARTIFACT_SHA256 if expected == 200
                        else set(json.loads(data)) == {"detail"} and isinstance(json.loads(data)["detail"], str))
            for subject, authorization, fid in (("human_own", human, own), ("stock_child_own", child, own),
                    ("foreign_owner_positive", other, foreign_file)):
                await native_file(subject, authorization, fid, 200)
            await native_file("stock_child_foreign", child, foreign_file, 404)
            async def office(subject, authorization, path, payload, expected=200, actor=None):
                headers = {"Authorization": authorization, **contexts[(actor or self.user).id]}
                async with session.post(self.args.office_url + path, headers=headers, json=payload) as response:
                    data = await response.read()
                    entry = {"route": path, "subject": subject, "status": response.status, "expected": expected}
                    report["auth"].append(entry)
                    self.check("auth-only actual Office status matches the native contract", response.status == expected)
                    if path.endswith("/render") and response.status == 200:
                        self.check("human render is bound to the exact reuploaded actual final bytes",
                            response.headers.get("X-OfficeCLI-Source-SHA256") == FINAL_ARTIFACT_SHA256 and data.startswith(b"\x89PNG\r\n\x1a\n"))
                    return data
            for subject, authorization in (("human", human), ("stock_child", child)):
                await office(subject, authorization, "/v1/officecli/skills/load", {"skill": "word"})
            payload = lambda fid: {"file_id": fid, "command_payload": {"command": "view", "mode": "text"}}
            for subject, authorization, fid, actor in (("stock_child_own", child, own, self.user),
                    ("foreign_owner_positive", other, foreign_file, foreign)):
                read = json.loads(await office(subject, authorization, "/v1/officecli/documents/inspect", payload(fid), actor=actor))
                self.check("positive Office read belongs to the exact authorized File", read["file_id"] == fid and read["source_sha256"] == FINAL_ARTIFACT_SHA256)
            denied = await office("stock_child_foreign", child, "/v1/officecli/documents/inspect", payload(foreign_file), 502)
            self.check("foreign Office denial exposes no document/CLI output", json.loads(denied)
                == {"detail": "OpenWebUI public API GET /api/v1/files/" + foreign_file + "/content failed"})
            await office("invalid", "Bearer invalid-synthetic", "/v1/officecli/skills/load", {"skill": "word"}, 401)
            png = await office("human_final_reupload_render", human, "/v1/officecli/render", {"file_id": own, "format": "docx", "grid": 2})
            artifacts = self.args.output / "artifacts"
            artifacts.mkdir(exist_ok=True)
            (artifacts / "final-reupload-human-only.png").write_bytes(png)
            report["human_only_png"] = {"sha256": hashlib.sha256(png).hexdigest(), "bytes": len(png), "model_input": False}
            async with get_async_db_context() as db:
                self.check("native Auth owner revokes the real human and child sessions", await Auths.revoke_sessions_by_user_id(self.user.id, db=db))
                await db.commit()
            for subject, authorization in (("revoked_human", human), ("revoked_stock_child", child)):
                async with session.get(base_url + "/api/v1/users/permissions", headers={"Authorization": authorization}) as response:
                    report["auth"].append({"route": "native permissions", "subject": subject, "status": response.status, "expected": 401})
                    self.check("native permissions rejects the revoked credential", response.status == 401)
                await office(subject, authorization, "/v1/officecli/skills/load", {"skill": "word"}, 401)
        after = await self.native_observation()
        report.update(provider_calls=len(after["requests"]), detector_calls=len(after["detector_batches"]))
        self.check("focused auth/render makes zero provider and detector calls", not after["requests"] and not after["detector_batches"])

    async def saved_api_http(self, body):
        """The existing native frontdoor fixture pattern, for one saved no-SID call."""
        import aiohttp
        import socket
        import uvicorn
        from open_webui.models.config import Config
        from open_webui.models.users import Users
        from open_webui.utils import auth
        real_office = bool(getattr(self.args, "office_url", None))
        policy = {"models.base_models_cache": False, "chat.tool_search.enable": False}
        if not real_office:
            permissions = copy.deepcopy(await Config.get("user.permissions") or {})
            permissions.setdefault("features", {})["api_keys"] = True
            policy.update({"user.permissions": permissions, "auth.enable_api_keys": True,
                "auth.api_key.endpoint_restrictions": True, "auth.api_key.allowed_endpoints": "/api/chat/completions"})
        await Config.upsert(policy)
        key = None
        if not real_office:
            key = auth.create_api_key()
            self.check("native API key allocated for real ordinary user", self.user.role == "user"
                       and await Users.update_user_api_key_by_id(self.user.id, key))
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        listener.bind(("0.0.0.0", 8081) if real_office else ("127.0.0.1", 0))
        listener.listen(32)
        listener.setblocking(False)
        port = listener.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(self.main.app, host="0.0.0.0" if real_office else "127.0.0.1", port=port,
            lifespan="on", access_log=False, log_level="warning", timeout_graceful_shutdown=10))
        formats = getattr(self.args, "office_formats", False)
        models, aliases = self.main.app.state.MODELS, self.main.app.state.OPENAI_MODELS
        handler = None if self.args.auth_only else self.main.app.state.CHAT_COMPLETION_HANDLER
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
            if not formats:
                self.main.app.state.MODELS, self.main.app.state.OPENAI_MODELS = models, aliases
            if not self.args.auth_only:
                self.main.app.state.CHAT_COMPLETION_HANDLER = handler
            base_url = f"http://127.0.0.1:{port}"
            if self.args.auth_only:
                return await self.auth_only(base_url)
            if real_office:
                self.webui_base_url = base_url
                if formats:
                    await self.prepare_formats_http(base_url)
                    body["session_id"] = self.native_socket.get_sid("/")
                else:
                    await self.prepare_real_office(base_url, body)
            self.check("saved request enters genuine native HTTP auth", (real_office or "session_id" not in body)
                       and not self.main.app.dependency_overrides)
            async with aiohttp.ClientSession(trust_env=False, timeout=aiohttp.ClientTimeout(total=300 if formats else 90)) as session:
                async with session.post(f"http://127.0.0.1:{port}/api/chat/completions",
                    headers={"Authorization": self.human_authorization if real_office else "Bearer " + key}, json=body) as response:
                    result = {"status": response.status, "body": await response.text()}
            self.report["http_response"] = copy.deepcopy(result)
            self.check("saved human Office API response completes" if real_office else "saved no-SID native API response completes", result["status"] == 200)
            self.check("provider receipt and checkpoint carriers removed before API client", all(
                field not in result["body"] for field in ("corporate_anonymizer_receipt", "corporate_anonymizer_checkpoint")))
            if real_office:
                deadline = asyncio.get_running_loop().time() + 220
                while not (await self.Chats.get_message_by_id_and_message_id(self.chat, self.answer)).get("done"):
                    if asyncio.get_running_loop().time() >= deadline:
                        raise TimeoutError("Native Office parent task did not finish before the bounded deadline")
                    await asyncio.sleep(.05)
                if formats:
                    parent = await self.Chats.get_message_by_id_and_message_id(self.chat, self.answer)
                    self.report["native_cases"][-1]["parent"] = copy.deepcopy(parent)
                    self.check("native format parent reaches a successful terminal before final artifact checks", not parent.get("error"))
                    await self.finish_formats(base_url)
                else:
                    await self.finish_real_office(base_url)
            return result
        finally:
            try:
                if formats:
                    try:
                        if getattr(self, "native_socket", None) is not None:
                            await asyncio.wait_for(self.native_socket.disconnect(), 10)
                    finally:
                        if getattr(self, "socket_http", None) is not None:
                            await self.socket_http.close()
                        self.report["formats"]["socket_cleanup"] = {
                            "client_disconnected": not getattr(getattr(self, "native_socket", None), "connected", False),
                            "owned_http_closed": getattr(getattr(self, "socket_http", None), "closed", True)}
            finally:
                server.should_exit = True
                try:
                    await asyncio.wait_for(task, 20)
                finally:
                    listener.close()
                    if key is not None:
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
                    if formats:
                        self.check("owned native Socket.IO client and its HTTP session closed", all(
                            self.report["formats"]["socket_cleanup"].values()))

    async def run_native_child(self, case):
        from open_webui.utils import filter as native_filter
        from saved_chat_receipt_fixture import PERSON, COMPANY, contains_native_fixture_original
        formats = case == "OFFICE_FORMATS"
        corporate = case in ("CORPORATE", "OFFICE_REAL")
        parent_model = self.profile["id"] if formats else PARENT if corporate else GENERIC_PARENT
        self.chat, self.user_message, self.answer = (str(uuid4()) for _ in range(3))
        prompt = "NATIVE_CHILD_" + case + " " + PERSON + " " + COMPANY
        if formats:
            prompt = ("FORMATS_PARENT_ONLY_623 NATIVE_CHILD_OFFICE_FORMATS\nCreate two NEW independent XLSX and PPTX files "
                "with every participant/requisite field below; preserve quotes, line breaks, inside/outside controls and literal digits. "
                "Delegate each format package once through two sequential stock native Tasks. Render only masked previews for "
                "the model, then finalize and return both actual File links; final images are checked locally by the employee.\n"
                + "\n".join("FIELD_" + key + "=" + original for key, _, original in FORMAT_FACTS))
        messages = {self.user_message: {"id": self.user_message, "role": "user", "content": prompt,
            "parentId": None, "childrenIds": [self.answer]}, self.answer: {"id": self.answer,
            "role": "assistant", "content": "", "model": parent_model, "parentId": self.user_message,
            "childrenIds": [], "done": False}}
        await self.Chats.insert_new_chat(self.chat, self.user.id, self.ChatForm(chat={"title": "Native child gateway proof",
            "history": {"messages": messages, "currentId": self.answer}}))
        self.format_tasks = [{"id": extension, "content": "Native " + extension.upper()
            + ": preserve all seven participant/requisite fields, literal digits, quotes/LF and controls; inspect/render masked copy, finalize, deliver native File and check locally",
            "status": "in_progress"} for extension in ("xlsx", "pptx")] if formats else None
        await self.Chats.update_chat_tasks_by_id(self.chat, self.format_tasks or [
            {"id": "task", "content": "Delegate and inspect fixed result", "status": "in_progress"}])
        request = self.Request({"type": "http", "method": "POST", "path": "/api/chat/completions", "headers": [],
            "query_string": b"", "server": ("127.0.0.1", 0), "client": ("127.0.0.1", 1), "scheme": "http", "app": self.main.app})
        request.state.user = self.user
        if formats:
            self.native_parent_request = request
        request.state.chat_context = {"skill_versions": {SKILL: self.skill.version_id}} if corporate else {
            "skill_versions": {GENERIC_SKILL: self.generic_skill.version_id}}
        body = {"model": parent_model, "stream": True, "chat_id": self.chat, "id": self.answer,
            "user_message": {"id": self.user_message, "role": "user", "parentId": None, "content": prompt},
            "messages": [{"role": "system", "content": "LEAD_ONLY_INSTRUCTION"}, {"role": "user", "content": prompt}],
            "params": {"system": "LEAD_ONLY_INSTRUCTION", "function_calling": "native", "max_tokens": 12000},
            "tool_ids": [TOOL, "server:officecli"], "files": [{"id": "fixed-attachment", "type": "file", "name": "facts.docx"}],
            **({"skill_ids": [SKILL]} if case == "OFFICE_REAL" else {"skill_ids": [GENERIC_SKILL]} if not corporate else {}),
            "background_tasks": {}}
        if formats:
            request.state.chat_context = {"skill_versions": {"artifact-workflow": self.generic_skill.version_id}}
            body.update(messages=[{"role": "user", "content": prompt}], params={"function_calling": "native", "max_tokens": 12000},
                tool_ids=["server:officecli"], files=[], skill_ids=["artifact-workflow"])
        if case not in ("SINGLE", "OFFICE_REAL", "OFFICE_FORMATS"):
            body["session_id"] = "fixed-native-office"
        before = await self.native_observation()
        children = []
        record = {"case": case, "request": body, "children": children, "root_chat": self.chat, "root_answer": self.answer}
        self.report.setdefault("native_cases", []).append(record)
        native_main = self.main.chat_completion
        async def child_main(child_request, child_body, user):
            observation = {"body": copy.deepcopy(child_body), "iterations": child_request.state.max_tool_call_iterations}
            if case in ("OFFICE_REAL", "OFFICE_FORMATS"):
                observation["native_token_sha256"] = hashlib.sha256(child_request.state.token.credentials.encode()).hexdigest()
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
            if formats:
                from test_saved_chat_receipt import catalog_wire_schemas
                schemas = [{"type": "function", "function": value["spec"]}
                    for value in (__metadata__.get("tools") or {}).values() if isinstance(value, dict) and value.get("spec")]
                self.report["formats"].setdefault("resolved_contexts", {})[__metadata__["chat_id"]] = {
                    "tools": catalog_wire_schemas({"tools": schemas}, "openai_responses"),
                    "selected_tools": copy.deepcopy(__metadata__.get("tool_ids")),
                    "skill_versions": copy.deepcopy((__metadata__.get("chat_context") or {}).get("skill_versions"))}
            result = await original(body, __body__, __metadata__, __request__)
            item = result.get("item") if isinstance(result, dict) else None
            if (case in ("OFFICE_REAL", "OFFICE_FORMATS") and isinstance(item, dict)
                    and result.get("type") == "response.output_item.done" and item.get("type") == "function_call"):
                from employee_budget_provenance import execution_arguments_digest
                context = __request__.state._corp_anonymizer_native_producers[id(__metadata__)]
                self.report.setdefault("office_served_calls", []).append({"actor_id": context["user"].id,
                    "root_chat_id": context["receipt"]["root_chat_id"], "producer": copy.deepcopy(context["receipt"]["producer"]),
                    "call_id": item.get("call_id") or item.get("id"), "name": item["name"],
                    "arguments_sha256": execution_arguments_digest(json.loads(item["arguments"])),
                    "arguments": item["arguments"]})
            if contains_native_fixture_original(result) or formats and self.formats_original_in(result):
                self.root_sql("actual provider consumer before restored output", __metadata__["chat_id"])
            return result
        installed.provider_response = consumer
        try:
            self.native_office_executor = self.tools.execute_tool_server
            with patch.object(self.tools, "execute_tool_server", self.real_office_effect if case in ("OFFICE_REAL", "OFFICE_FORMATS") else self.office_leaf):
                returned = await self.saved_api_http(body) if case in ("SINGLE", "OFFICE_REAL", "OFFICE_FORMATS") else await native_main(request, body, self.user)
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
            self.check("native own child count", len(children) == (2 if formats or case.startswith("PARALLEL") else 1))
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
            expected = 19 if formats else 9 if case == "OFFICE_REAL" else 4 if case in {"CORPORATE", "PARALLEL", "PARALLEL_ERROR"} else 3
            self.check("declared native fixed provider count", len(calls) == expected)
            self.check("all actual provider requests remain protected", not contains_native_fixture_original(calls))
            if formats:
                self.check("all format provider requests exclude every declared original", not self.formats_original_in(calls))
                self.check("ordinary parent and child keep the same genuinely selected base", all(
                    row["body"]["model"] == "gpt-4.1" for row in calls))
            worker_calls = [item["body"] for item in calls if item["body"]["model"] == "gpt-4.1"]
            for payload in worker_calls:
                text = json.dumps(payload, ensure_ascii=False)
                if formats:
                    from test_saved_chat_receipt import catalog_wire_schemas
                    chat_id = self.chat if "FORMATS_PARENT_ONLY_623" in text else next(
                        child["body"]["chat_id"] for child in children
                        if ("NATIVE_FORMAT=pptx" if "NATIVE_FORMAT=pptx" in text else "NATIVE_FORMAT=xlsx")
                        in json.dumps(child["body"]["messages"]))
                    expected_tools = self.report["formats"]["resolved_contexts"][chat_id]["tools"]
                    self.check("complete resolved native tool schemas survive the actual provider boundary",
                        catalog_wire_schemas(payload, "openai_responses") == expected_tools)
                instructions = "\n".join([payload.get("instructions") or "", *(
                    part.get("text", "") for item in payload.get("input", [])
                    if item.get("role") in {"system", "developer"} for part in item.get("content", [])
                    if isinstance(part, dict) and part.get("type") == "input_text")])
                self.check("worker native profile source and own params survive", instructions.count(self.profile["params"]["system"].strip()) == 1
                    and "LEAD_ONLY_INSTRUCTION" not in text and (formats or payload.get("max_output_tokens") == 6000))
                names = [item.get("function", item).get("name") for item in payload.get("tools", [])]
                self.check("worker actual schema retains its selected native Office access",
                    self.office_names <= set(names) if formats else set(names) == self.office_names if case == "OFFICE_REAL" else names == ["inspect_office_document"])
                expected_source = "PRESERVE_TEMPLATE_INSTRUCTIONS_623" if corporate else "GENERIC_GUIDE_COMPLETE_623"
                if formats:
                    self.check("selected complete component Skill is preserved once in the actual native context",
                        self.formats_guide_count(payload) == 1)
                else:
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
            self.check("parent retains complete result and roles", (case in ("OFFICE_REAL", "OFFICE_FORMATS") or PERSON in json.dumps(parent, ensure_ascii=False))
                       and any(item.get("type") == "function_call_output" for item in parent.get("output", [])))
            if case not in ("CORPORATE", "OFFICE_REAL", "OFFICE_FORMATS"):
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
            if case == "OFFICE_REAL":
                self.check("parent returns the actual final native File link", self.report["real_office"]["result"]["download_url"] in parent["content"])
                self.check("real child retains actual File and pinned Skill provenance", children[0]["body"]["files"] == body["files"]
                    and children[0]["metadata"]["chat_context"]["skill_versions"][SKILL] == self.skill.version_id)
            if formats:
                self.check("parent returns both exact final native File links", all(
                    value["download_url"] in parent["content"] for value in self.report["formats"]["results"].values()))
                self.check("stock native Tasks inherit model tools selected Skill and source version", all(
                    child["body"]["model"] == parent_model
                    and child["body"]["tool_ids"] == self.report["formats"]["resolved_contexts"][self.chat]["selected_tools"]
                    and "artifact-workflow" in child["body"]["skill_ids"]
                    and child["metadata"]["chat_context"]["skill_versions"]["artifact-workflow"] == self.generic_skill.version_id
                    for child in children))
                self.check("parent continuation retains both complete native foreground summaries",
                    "NATIVE_CHILD_FIRST" in continuation and "NATIVE_CHILD_SECOND" in continuation)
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
        if args.office_formats:
            await proof.run_native_child("OFFICE_FORMATS")
        elif args.auth_only:
            await proof.saved_api_http({})
        elif args.office_url:
            await proof.run_native_child("OFFICE_REAL")
        elif args.gateway:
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
        if args.office_url:
            proof.report["office_effects"] = copy.deepcopy(getattr(proof, "effects", []))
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
    parser.add_argument("--profile", type=Path)
    parser.add_argument("--gateway")
    parser.add_argument("--community-source", type=Path)
    parser.add_argument("--case", choices=("CORPORATE", "PARALLEL", "PARALLEL_ERROR", "SINGLE"))
    parser.add_argument("--office-url")
    parser.add_argument("--template", type=Path)
    parser.add_argument("--auth-only", action="store_true")
    parser.add_argument("--office-formats", action="store_true")
    parser.add_argument("--catalog-fixture", type=Path)
    parser.add_argument("--artifact-skill", type=Path)
    parser.add_argument("--final-artifact", type=Path)
    args = parser.parse_args()
    if not args.office_formats and not args.profile:
        parser.error("the existing Office modes require --profile")
    if args.gateway and not args.community_source and not args.office_formats:
        parser.error("--gateway requires the exact installed --community-source")
    if args.office_url and (not args.gateway or not args.office_formats and (not args.template
            or hashlib.sha256(args.template.read_bytes()).hexdigest() != TEMPLATE_SHA256)):
        parser.error("--office-url requires gateway and the exact explicitly approved --template")
    if args.auth_only and (not args.office_url or not args.final_artifact
            or hashlib.sha256(args.final_artifact.read_bytes()).hexdigest() != FINAL_ARTIFACT_SHA256):
        parser.error("--auth-only requires real Office and the exact retained actual --final-artifact")
    if args.office_formats and (not args.office_url or not args.catalog_fixture or not args.artifact_skill or args.auth_only):
        parser.error("--office-formats requires real Office, the pinned native catalog and complete selected Skill; cannot combine with auth-only")
    args.output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="native-office-proof-") as data:
        os.environ.update(DATA_DIR=data, STATIC_DIR=data + "/static", DATABASE_URL="sqlite:///" + data + "/webui.db",
            WEBUI_SECRET_KEY="isolated-native-office", OFFLINE_MODE="true", ENABLE_PIP_INSTALL_FRONTMATTER_REQUIREMENTS="false",
            SCARF_NO_ANALYTICS="true", DO_NOT_TRACK="true")
        if args.gateway:
            os.environ["ENABLE_FORWARD_USER_INFO_HEADERS"] = "true"
        asyncio.run(execute(args))

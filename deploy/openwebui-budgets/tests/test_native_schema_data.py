"""Stock native builder/catalog/delegate -> signed roles -> provider input.

The Gateway uses the native LangChain converter or schemas emitted by that
exact producer. Config, ACL/SQL IO and external detection are fixture leaves.
No app, DB, provider or network starts here.
"""
import ast
import copy
from datetime import datetime
from functools import cache, partial, update_wrapper
import importlib.util
import inspect
import json
import os
from pathlib import Path
import re
import sys
import time
from types import ModuleType, SimpleNamespace
from typing import Any, Optional, get_args, get_type_hints
import unittest
from unittest.mock import AsyncMock, patch
from uuid import uuid4
from fastapi import Request
from pydantic import BaseModel, Field, create_model

HERE = Path(__file__).parents[1]
sys.path.insert(0, str(HERE.parent / "litellm-anonymizer"))


def source_functions(path, names, namespace):
    nodes = [node for node in ast.parse(path.read_bytes()).body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in names]
    if len(nodes) != len(names):
        raise AssertionError("Native source owner shape changed: " + str(path))
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), "exec",
        flags=__import__("__future__").annotations.compiler_flag, dont_inherit=True), namespace)


def load_source(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def native_owners(model_id, person, *, image_edit=False):
    root = Path(os.environ.get("GOAL623_NATIVE014_ROOT", ""))
    if not (root / "utils/tools.py").is_file():
        raise unittest.SkipTest("Exact native 0.14 source fixture required")
    tools, subagents = ModuleType("open_webui.utils.tools"), ModuleType("open_webui.utils.subagents")
    builtin = ModuleType("open_webui.tools.builtin")
    config = SimpleNamespace(get_many=AsyncMock(return_value={"subagents.enable": not image_edit,
        "images.edit.enable": image_edit, "image_generation.enable": False}),
        get=AsyncMock(return_value=None))
    shared = dict({name: value for name, value in globals().items() if not name.startswith("__")},
        JSONCodec=json, Config=config, UserModel=SimpleNamespace)
    chat_ids = {"NON_SAVED_CHAT_ID_PREFIXES": ("temporary:", "local:", "channel:", "folder:"),
        "TEMPORARY_CHAT_ID_PREFIXES": ("temporary:", "local:")}
    source_functions(root / "utils/chat_id.py", {"is_saved_chat_id", "is_temporary_chat_id"}, chat_ids)
    builtin.__dict__.update(shared)
    builtin_names = {"delegate_task", "timer"} | ({"generate_image"} if image_edit else set())
    source_functions(root / "tools/builtin.py", builtin_names, builtin.__dict__)
    tools.__dict__.update(shared, **chat_ids)
    tools.__dict__.update(delegate_task=builtin.delegate_task, timer=builtin.timer,
        ENABLE_TOOLS=True,
        get_permissions=AsyncMock(return_value={"features": {"subagents": True, "image_generation": True}}),
        get_attached_knowledge=AsyncMock(return_value=[]))
    if image_edit:
        tools.generate_image = builtin.generate_image
    names = {"get_builtin_tools", "get_builtin_tool_spec", "get_async_tool_function_and_apply_extra_params",
        "get_builtin_function_introspection", "build_builtin_tool_spec_json", "parse_description",
        "parse_docstring", "convert_function_to_pydantic_model", "clean_properties", "clean_openai_tool_schema"}
    source_functions(root / "utils/tools.py", names, tools.__dict__)
    try:
        from langchain_core.utils.function_calling import convert_to_openai_function
        tools.convert_pydantic_model_to_openai_function_spec = convert_to_openai_function
    except ImportError:
        artifact = Path(os.environ.get("GOAL623_NATIVE_BUILTIN_SCHEMAS", ""))
        if not artifact.is_file():
            raise AssertionError("Native LangChain converter or exact producer schemas required")
        schemas = json.loads(artifact.read_text(encoding="utf-8"))
        image_artifact = os.environ.get("GOAL623_NATIVE_IMAGE_SCHEMA")
        if image_artifact:
            schemas.update(json.loads(Path(image_artifact).read_text(encoding="utf-8")))
        tools.build_builtin_tool_spec_json = lambda func: json.dumps(schemas[func.__name__])

    class CapturedNativeInsert(BaseException):
        pass
    subagents.__dict__.update(shared, **chat_ids)
    subagents.__dict__.update(copy=copy, uuid4=uuid4, time=time, _foreground_semaphore=None,
        DEFAULT_SUBAGENT_SYSTEM_PROMPT=ast.literal_eval(next(node.value
            for node in ast.parse((root / "utils/subagents.py").read_bytes()).body
            if isinstance(node, ast.Assign) and any(getattr(target, "id", None) == "DEFAULT_SUBAGENT_SYSTEM_PROMPT"
                for target in node.targets))),
        get_filtered_models=AsyncMock(side_effect=lambda models, user: [m for m in models if m["id"] != "denied"]),
        Chats=SimpleNamespace(get_chat_folder_id=AsyncMock(return_value=None),
            insert_new_chat=AsyncMock(side_effect=CapturedNativeInsert)),
        ChatForm=SimpleNamespace, machine_id_of=lambda run: None,
        get_content_from_message=lambda message: message.get("content"),
        add_or_update_system_message=lambda text, messages, append: [{"role": "system", "content": text}])
    source_functions(root / "utils/subagents.py", {"get_subagent_models", "delegate"}, subagents.__dict__)
    user = SimpleNamespace(id="synthetic-user", role="user")
    request = SimpleNamespace(state=SimpleNamespace(), app=SimpleNamespace(state=SimpleNamespace(MODELS={
        model_id: {"id": model_id, "name": person, "info": {"meta": {"description": "Контакт " + person}}},
        "denied": {"id": "denied", "name": "must stay ACL-private"}})))
    categories = {node.args[0].value for node in ast.walk(ast.parse((root / "utils/tools.py").read_bytes()))
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
        and node.func.id == "is_builtin_tool_enabled" and node.args and isinstance(node.args[0], ast.Constant)}
    model = {"id": "parent", "info": {"meta": {"builtinTools": dict.fromkeys(categories, False),
        "subagents": {"model_ids": [model_id, "denied"]}}}}
    model["info"]["meta"]["builtinTools"]["image_generation" if image_edit else "subagents"] = True
    metadata = {"chat_id": "channel:synthetic", "model_id": "parent", "model": model}
    extras = {"__user__": vars(user), "__metadata__": metadata,
        "__chat_id__": metadata["chat_id"], "__message_id__": "answer"}
    base, utils = ModuleType("open_webui"), ModuleType("open_webui.utils")
    base.utils, utils.tools = utils, tools
    modules = {"open_webui": base, "open_webui.utils": utils, tools.__name__: tools,
        subagents.__name__: subagents, builtin.__name__: builtin}
    return SimpleNamespace(**locals())


class NativeSchemaDataTests(unittest.IsolatedAsyncioTestCase):
    async def qualify(self, person, *, known, sensitive_id):
        from litellm.caching.caching import DualCache
        from litellm.litellm_core_utils.litellm_logging import Logging
        from litellm.proxy import proxy_server
        from litellm.proxy._types import UserAPIKeyAuth
        from guardrail import CorporateAnonymizer, _release
        from proxy_fixture import fixture_auth, fixture_detector_spans, stamp_fixture_scope
        from anonymizer_context import MARKER
        issuer = load_source("schema_data_native", HERE / "anonymizer_native.py")
        provenance = load_source("employee_budget_provenance", HERE / "provenance.py")

        class Detector(CorporateAnonymizer):
            async def detect_many(self, texts, **kwargs):
                self.observed.extend(texts)
                return [fixture_detector_spans(text, **{k: v for k, v in kwargs.items()
                    if k in {"ad_hoc_recognizers", "context"}}) for text in texts]

        for api in ("chat", "responses"):
            native = native_owners(person if sensitive_id else "worker", person)
            native.modules["employee_budget_provenance"] = provenance
            with (patch.dict(sys.modules, native.modules),
                  patch.object(proxy_server, "user_custom_auth", fixture_auth),
                  patch.object(fixture_auth, "anonymizer_tool_digest", provenance.tool_schema_digest),
                  patch.object(fixture_auth, "anonymizer_opaque_bindings", provenance.anonymizer_opaque_bindings, create=True),
                  patch.object(fixture_auth, "anonymizer_arguments_digest", provenance.execution_arguments_digest, create=True)):
                registry = await native.tools.get_builtin_tools(native.request, native.extras, model=native.model)
                native.metadata["tools"] = registry
                raw = {"type": "function", "function": copy.deepcopy(registry["delegate_task"]["spec"])}
                role = issuer._native_schema_roles(registry, {"delegate_task": raw}, native.request,
                    native.user, native.metadata)["delegate_task"]
                provenance.validate_anonymizer_context({"operations": {}, "url_hashes": [],
                    "schema_roles": {"delegate_task": role}})
                self.assertNotIn(person, json.dumps(role, ensure_ascii=False))
                static = native.tools.get_builtin_tool_spec(native.builtin.delegate_task)
                observed = {}
                for legacy in (True, False):
                    guard = Detector("http://127.0.0.1:1", server_secret="test-server-secret-at-least-32-bytes",
                        detector_token="synthetic-detector-token-at-least-32-bytes", allow_http_loopback=True)
                    guard.observed = []
                    auth = stamp_fixture_scope(UserAPIKeyAuth(user_id="synthetic-payer"))
                    scope = auth._fixture_anonymizer_scope
                    permission = copy.deepcopy(role)
                    if legacy:
                        permission.pop("schema_data", None)
                    scope.update(chat_id="root", message_id="answer", call_id="producer", model="test",
                        saved_checkpoint=True, continuity="new", checkpoints=[], inventory=[],
                        schema_roles={"delegate_task": permission}, operations={"delegate_task": {
                            "operation": "delegate", "tool_id": "builtin:delegate_task", "schema_digest": role["schema_digest"]}})
                    session, _ = guard.contexts.acquire(scope["actor_id"], scope["context_id"])
                    if known:
                        session.token(person, "PER")
                    guard.contexts.release(scope["actor_id"], scope["context_id"], session)
                    owner = Logging(model="test", messages=[], stream=False, call_type="acompletion",
                        start_time=datetime.now(), litellm_call_id="test", function_id="test")
                    tool = copy.deepcopy(raw if api == "chat" else {"type": "function", **raw["function"]})
                    data = {"model": "test", "tools": [tool], "litellm_logging_obj": owner,
                        "messages" if api == "chat" else "input": [{"role": "user", "content": "ordinary"}]}
                    await guard.async_pre_call_hook(auth, DualCache(), data, "acompletion" if api == "chat" else "aresponses")
                    provider = data["tools"][0].get("function", data["tools"][0])
                    catalog = json.loads(provider["description"].split(" Available models: ", 1)[1])
                    observed["before" if legacy else "after"] = {"description": provider["description"],
                        "enum": provider["parameters"]["properties"]["model_id"]["enum"], "catalog": catalog}
                    if legacy:
                        self.assertEqual(catalog[0]["name"], person)
                        self.assertIn(person, catalog[0]["description"])
                        _release(data)
                        continue
                    self.assertNotIn(person, json.dumps(provider, ensure_ascii=False))
                    self.assertTrue(provider["description"].startswith(static["description"]))
                    self.assertNotIn(static["description"], guard.observed)
                    self.assertEqual(set(catalog[0]), {"id", "name", "description"})
                    self.assertEqual(len(catalog), 1)
                    self.assertEqual(session.restore(catalog[0]["name"]), person)
                    self.assertEqual(session.restore(catalog[0]["description"]), "Контакт " + person)
                    self.assertIsNotNone(MARKER.fullmatch(catalog[0]["name"]))
                    self.assertNotIn(person, json.dumps(catalog, ensure_ascii=False))
                    self.assertEqual(len(session.inventory()), 1)
                    if not known:
                        self.assertIn(person, guard.observed)
                    parameters = copy.deepcopy(provider["parameters"])
                    original = copy.deepcopy(raw["function"]["parameters"])
                    parameters["properties"]["model_id"].pop("enum")
                    original["properties"]["model_id"].pop("enum")
                    self.assertEqual(parameters, original)
                    selected = provider["parameters"]["properties"]["model_id"]["enum"][0]
                    self.assertEqual(session.restore(selected), native.model_id)
                    if sensitive_id:
                        self.assertIsNotNone(MARKER.fullmatch(selected))
                    else:
                        self.assertEqual(selected, "worker")
                    state = owner._corp_anonymizer_request
                    marker = session.mask_known(person)
                    arguments = json.dumps({"task": "inspect " + marker, "context": "complete context", "model_id": selected}, ensure_ascii=False)
                    guard._record_protocol(state, "call", "delegate_task", arguments)
                    restored = json.loads(guard._arguments(arguments, state, name="delegate_task"))
                    with self.assertRaises(native.CapturedNativeInsert):
                        await registry["delegate_task"]["callable"](**restored)
                    inserted = native.subagents.Chats.insert_new_chat.await_args.args[2].chat
                    self.assertEqual(inserted["models"], [native.model_id])
                    self.assertEqual(inserted["messages"][0]["content"], "inspect " + person + "\n\n## Context\ncomplete context")
                    denied = await registry["delegate_task"]["callable"](task="ordinary", model_id="denied")
                    self.assertIn("not available for sub-agents", denied)
                    self.assertEqual(native.subagents.Chats.insert_new_chat.await_count, 1)
                    _release(data)
                print(json.dumps({"case": self._testMethodName, "api": api, "provider_input": observed}, ensure_ascii=False))

    async def test_known_runtime_person_uses_existing_marker(self):
        await self.qualify("Иванов Пётр Сергеевич", known=True, sensitive_id=False)

    async def test_new_runtime_person_is_detector_input(self):
        await self.qualify("Иван Петров", known=False, sensitive_id=False)

    async def test_sensitive_runtime_model_id_restores_for_exact_native_acl(self):
        await self.qualify("Иванов Пётр Сергеевич", known=True, sensitive_id=True)

    async def test_native_image_edit_required_references_survive_private_homonyms(self):
        from litellm.caching.caching import DualCache
        from litellm.litellm_core_utils.litellm_logging import Logging
        from litellm.proxy import proxy_server
        from litellm.proxy._types import UserAPIKeyAuth
        from guardrail import CorporateAnonymizer, _release
        from proxy_fixture import fixture_auth, fixture_detector_spans, stamp_fixture_scope
        baseline = Path(os.environ.get("GOAL623_REQUIRED_BASELINE_GUARD", ""))
        if not baseline.is_file():
            raise unittest.SkipTest("Exact pre-correction guard source required for before/after")
        previous = load_source("pre_required_correction_guard", baseline)
        issuer = load_source("required_native_issuer", HERE / "anonymizer_native.py")
        provenance = load_source("employee_budget_provenance", HERE / "provenance.py")
        for api in ("chat", "responses"):
            native = native_owners("worker", "synthetic", image_edit=True)
            native.modules["employee_budget_provenance"] = provenance
            with (patch.dict(sys.modules, native.modules),
                  patch.object(proxy_server, "user_custom_auth", fixture_auth),
                  patch.object(fixture_auth, "anonymizer_tool_digest", provenance.tool_schema_digest),
                  patch.object(fixture_auth, "anonymizer_opaque_bindings", provenance.anonymizer_opaque_bindings, create=True),
                  patch.object(fixture_auth, "anonymizer_arguments_digest", provenance.execution_arguments_digest, create=True)):
                registry = await native.tools.get_builtin_tools(native.request, native.extras,
                    features={"image_generation": True}, model=native.model)
                self.assertEqual(set(registry), {"generate_image"})
                native.metadata["tools"] = registry
                raw = {"type": "function", "function": copy.deepcopy(registry["generate_image"]["spec"])}
                parameters = raw["function"]["parameters"]
                self.assertEqual(parameters["required"], ["prompt", "image_urls"])
                static = native.tools.get_builtin_tool_spec(native.builtin.generate_image)
                self.assertEqual(static["parameters"]["required"], ["prompt"])
                role = issuer._native_schema_roles(registry, {"generate_image": raw}, native.request,
                    native.user, native.metadata)["generate_image"]
                observed = {}
                for legacy, guard_type in ((True, previous.CorporateAnonymizer), (False, CorporateAnonymizer)):
                    class Detector(guard_type):
                        async def detect_many(self, texts, **kwargs):
                            return [fixture_detector_spans(text, **{k: v for k, v in kwargs.items()
                                if k in {"ad_hoc_recognizers", "context"}}) for text in texts]
                    guard = Detector("http://127.0.0.1:1", server_secret="test-server-secret-at-least-32-bytes",
                        detector_token="synthetic-detector-token-at-least-32-bytes", allow_http_loopback=True)
                    auth = stamp_fixture_scope(UserAPIKeyAuth(user_id="synthetic-payer"))
                    scope = auth._fixture_anonymizer_scope
                    scope.update(chat_id="root", message_id="answer", call_id="image-producer", model="test",
                        saved_checkpoint=True, continuity="new", checkpoints=[], inventory=[],
                        schema_roles={"generate_image": role}, operations={})
                    session, _ = guard.contexts.acquire(scope["actor_id"], scope["context_id"])
                    session.token("prompt", "ORG")
                    session.token("image_urls", "ORG")
                    guard.contexts.release(scope["actor_id"], scope["context_id"], session)
                    owner = Logging(model="test", messages=[], stream=False, call_type="acompletion",
                        start_time=datetime.now(), litellm_call_id="test", function_id="test")
                    tool = copy.deepcopy(raw if api == "chat" else {"type": "function", **raw["function"]})
                    data = {"model": "test", "tools": [tool], "litellm_logging_obj": owner,
                        "messages" if api == "chat" else "input": [{"role": "user", "content": "prompt"}]}
                    await guard.async_pre_call_hook(auth, DualCache(), data, "acompletion" if api == "chat" else "aresponses")
                    provider = data["tools"][0].get("function", data["tools"][0])
                    observed["before" if legacy else "after"] = {key: copy.deepcopy(data[key])
                        for key in ("model", "messages", "input", "instructions", "tools") if key in data}
                    self.assertEqual(set(provider["parameters"]["properties"]), set(parameters["properties"]))
                    if legacy:
                        self.assertEqual(provider["parameters"]["required"],
                            [session.mask_known("prompt"), session.mask_known("image_urls")])
                    else:
                        self.assertEqual(provider, raw["function"] if api == "chat"
                            else {"type": "function", **raw["function"]})
                    user_message = next(item for item in data.get("messages", data.get("input")) if item.get("role") == "user")
                    self.assertEqual(user_message["content"], session.mask_known("prompt"))
                    if legacy:
                        previous._release(data)
                    else:
                        _release(data)
                print(json.dumps({"case": "native image edit required", "api": api, "provider_inputs": observed}, ensure_ascii=False))

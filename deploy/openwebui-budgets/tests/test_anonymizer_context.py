"""Behavior at the native executor -> signed context -> gateway boundary."""

import ast
import copy
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import AsyncMock, patch

sys.path.insert(0, str(Path(__file__).parents[2] / "litellm-anonymizer"))

from test_provenance import protocol, auth, SECRET, USER, OTHER, CHAT, ANSWER, ROOT_CHAT, ROOT_ANSWER, MODEL


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


issuer = load("employee_budget_anonymizer_native", Path(__file__).parents[1] / "anonymizer_native.py")


def native_builtin_modules(tools, static_specs, *, provenance=protocol):
    native = ModuleType("open_webui.utils.tools")
    native.get_builtin_tool_spec = lambda original: copy.deepcopy(static_specs[original])
    base, utils = ModuleType("open_webui"), ModuleType("open_webui.utils")
    base.tools, base.utils, utils.tools = tools, utils, native
    return {"employee_budget_provenance": provenance, "open_webui": base,
        "open_webui.tools": tools, "open_webui.utils": utils, "open_webui.utils.tools": native}


class NativeSchemaRoleTests(unittest.TestCase):
    def setUp(self):
        self.request, self.user = SimpleNamespace(), SimpleNamespace(id=USER)
        self.metadata = {"chat_id": CHAT, "message_id": ANSWER}
        self.native = ModuleType("open_webui.utils.tools")
        self.native.ENABLE_FORWARD_USER_INFO_HEADERS = True
        self.native.FORWARD_SESSION_INFO_HEADER_CHAT_ID = "X-Native-Chat"
        self.native.FORWARD_SESSION_INFO_HEADER_MESSAGE_ID = "X-Native-Message"
        self.native.OPENAPI_HTTP_METHODS = {"post"}

        # The tool framework is the external owner boundary. These closure
        # objects exercise the actual issuer's code-identity and source binding.
        def get_tools(request, user, metadata, tool_server_data, function_name, server_id, connection=None):
            async def tool_function(**kwargs):
                return request, user, metadata, tool_server_data, function_name, server_id, connection, kwargs
            return tool_function
        self.native.get_tools = get_tools
        headers = ["X-Native-Chat", "X-Native-Message", "X-Custom-Header"]
        self.openapi = {"paths": {"/run": {"post": {"operationId": "native_tool",
            "parameters": [{"name": name, "in": "header", "schema": {"type": "string"}}
                           for name in headers]}}}}
        self.spec = {"name": "native_tool", "parameters": {"type": "object",
            "properties": {name: {"type": "string", "description": ""} for name in headers}}}
        self.native.convert_openapi_to_tool_payload = lambda source: [copy.deepcopy(self.spec)]
        self.native.clean_openai_tool_schema = copy.deepcopy
        self.native.resolve_schema = lambda schema, components: schema
        self.server = {"id": "officecli", "openapi": self.openapi}
        self.connection = {"spec_type": "json", "spec": json.dumps(self.openapi, ensure_ascii=False)}
        self.function = get_tools(self.request, self.user, self.metadata, self.server, "native_tool", "officecli",
                                  self.connection)
        self.tool = {"type": "external", "tool_id": "server:officecli", "spec": copy.deepcopy(self.spec),
                     "callable": self.function}
        self.metadata["tools"] = {"native_tool": self.tool}
        self.request.app = SimpleNamespace(state=SimpleNamespace(TOOL_SERVERS=[self.server]))
        self.advertised = {"native_tool": {"type": "function", "function": copy.deepcopy(self.spec)}}
        base, utils = ModuleType("open_webui"), ModuleType("open_webui.utils")
        base.utils, utils.tools = utils, self.native
        self.modules = {"open_webui": base, "open_webui.utils": utils,
                        "open_webui.utils.tools": self.native, "employee_budget_provenance": protocol}

    def roles(self, tool=None, advertised=None, request=None, user=None):
        with patch.dict(sys.modules, self.modules):
            return issuer._native_schema_roles({"native_tool": tool or self.tool},
                advertised or self.advertised, request or self.request, user or self.user, self.metadata)

    def test_office_skill_requires_unique_native_dispatch_and_signed_schema(self):
        import asyncio
        name, path = "load_officecli_skill", "/v1/officecli/skills/load"
        self.spec.update(name=name, parameters={"type": "object", "properties": {"skill": {"type": "string"}}})
        self.tool.update(spec=self.spec, callable=self.native.get_tools(
            self.request, self.user, self.metadata, self.server, name, "officecli"))
        self.metadata["tools"] = {name: self.tool}
        operation = {"operationId": name}
        self.openapi["paths"] = {path: {"post": operation}}
        advertised = {name: {"type": "function", "function": copy.deepcopy(self.spec)}}

        def permissions():
            with patch.dict(sys.modules, self.modules):
                return asyncio.run(issuer._office_permissions({}, self.metadata, self.request,
                    self.user, ROOT_CHAT, SECRET, advertised))

        token = protocol.encode_call(SECRET, user_id=USER, chat_id=CHAT, answer_id=ANSWER,
            root_chat_id=ROOT_CHAT, root_answer_id=ROOT_ANSWER, model=MODEL,
            anonymizer={"operations": permissions(), "url_hashes": []})
        claims = protocol.decode_call(token, SECRET, user_id=USER, model=MODEL)
        context = auth._anonymizer_context(claims, {"tools": list(advertised.values())},
            validate=protocol.validate_anonymizer_context, digest=protocol.tool_schema_digest)
        self.assertEqual(context["operations"], {name: {"operation": "office_skill",
            "tool_id": "server:officecli", "schema_digest": protocol.tool_schema_digest(self.spec)}})
        with patch.object(self.request.app.state, "TOOL_SERVERS", [self.server, self.server]):
            self.assertEqual(permissions(), {})
        for target, changed in (
            (self.tool, {"tool_id": "server:foreign"}), (self.tool, {"direct": True}),
            (self.server, {"id": "other"}), (operation, {"operationId": "get_officecli_help"}),
            (self.openapi, {"paths": {"/other": {"post": operation}}}),
            (self.openapi["paths"], {"/other": {"post": operation}}),
            (self.openapi, {"paths": {path: {"get": operation}}}),
            (advertised[name]["function"], {"description": "changed"}),
        ):
            with self.subTest(changed=changed), patch.dict(target, changed):
                self.assertEqual(permissions(), {})

    def test_native_resolved_schema_is_static_without_source_or_release_pins(self):
        expected = {"native_tool": {"schema_digest": protocol.tool_schema_digest(self.spec),
                                    "name": True, "public_schema": True}}
        self.assertEqual(self.roles(), expected)
        self.tool["spec"]["description"] = "Administrative schema update"
        self.advertised["native_tool"]["function"] = copy.deepcopy(self.tool["spec"])
        self.assertTrue(self.roles()["native_tool"]["public_schema"])
        # An ordinary provider field cannot invent a native registration.
        changed = copy.deepcopy(self.advertised)
        changed["native_tool"]["function"]["description"] = "Caller schema"
        self.assertEqual(self.roles(advertised=changed), {})
        self.assertEqual(self.roles(tool=self.tool | {"spec": self.spec}), {})
        self.tool["direct"] = True
        self.assertEqual(self.roles(), {})

    def test_actual_native_registry_and_callable_own_admission(self):
        self.tool["callable"] = None
        self.assertEqual(self.roles(), {})
        self.tool["callable"] = self.function
        self.tool["tool_id"] = "client:officecli"
        self.assertEqual(self.roles(), {})
        self.tool["tool_id"] = "server:officecli"
        self.tool["type"] = "workspace"
        self.assertEqual(self.roles(), {})

    def test_builtin_specs_come_from_the_same_acl_resolver(self):
        self.tool.update(type="builtin", tool_id="builtin:native_tool")
        self.native.get_builtin_tool_spec = lambda original: copy.deepcopy(self.spec)
        self.assertTrue(self.roles()["native_tool"]["public_schema"])
        self.tool["spec"]["name"] = "other"
        self.assertEqual(self.roles(), {})

    def test_builtin_runtime_schema_values_are_data_without_raw_values_or_keys_in_grant(self):
        self.tool.update(type="builtin", tool_id="builtin:native_tool")
        static = copy.deepcopy(self.spec)
        static["description"] = "Native static description"
        self.native.get_builtin_tool_spec = lambda original: copy.deepcopy(static)
        self.tool["spec"] = copy.deepcopy(static)
        self.tool["spec"]["description"] += " Runtime contact Иванов Пётр Сергеевич"
        self.tool["spec"]["parameters"]["properties"]["Иванов Пётр Сергеевич"] = {"enum": ["new private ID"]}
        self.advertised["native_tool"]["function"] = copy.deepcopy(self.tool["spec"])
        role = self.roles()["native_tool"]
        self.assertEqual(role["schema_data"], [
            {"path": ["description"], "prefix_length": len(static["description"])},
            {"path": ["parameters", "properties"], "static_keys": sorted(static["parameters"]["properties"])}])
        self.assertNotIn("Иванов", json.dumps(role, ensure_ascii=False))
        self.assertNotIn("new private ID", json.dumps(role))
        value = protocol.validate_anonymizer_context({"operations": {}, "url_hashes": [],
            "schema_roles": {"native_tool": role}})
        self.assertEqual(value["schema_roles"]["native_tool"], role)
        token = protocol.encode_call(SECRET, user_id=USER, chat_id=CHAT, answer_id=ANSWER,
            root_chat_id=ROOT_CHAT, root_answer_id=ROOT_ANSWER, model=MODEL, anonymizer=value)
        claims = protocol.decode_call(token, SECRET, user_id=USER, model=MODEL)
        context = auth._anonymizer_context(claims, {"tools": [self.advertised["native_tool"]]},
            validate=protocol.validate_anonymizer_context, digest=protocol.tool_schema_digest)
        self.assertEqual(context["schema_roles"]["native_tool"], role)
        self.native.get_builtin_tool_spec = None
        self.assertNotIn("public_schema", self.roles()["native_tool"])

    def test_signed_schema_data_rejects_ambiguous_positions(self):
        for piece in ({"path": []}, {"path": ["foreign"]},
                      {"path": ["description"], "prefix_length": True},
                      {"path": ["parameters"], "static_keys": ["x", "x"]},
                      {"path": ["description"], "prefix_length": 1, "static_keys": []}):
            with self.subTest(piece=piece), self.assertRaises(protocol.ProtocolError):
                protocol.validate_anonymizer_context({"operations": {}, "url_hashes": [],
                    "schema_roles": {"native_tool": {"schema_digest": protocol.tool_schema_digest(self.spec),
                        "name": True, "public_schema": True, "schema_data": [piece]}}})

    def test_local_server_tool_schema_uses_native_cached_owner_not_client_metadata(self):
        class Owner:
            async def native_tool(self):
                return "native result"
        owner, other = Owner(), Owner()
        async def native_wrapper(**kwargs):
            return await owner.native_tool(**kwargs)
        native_wrapper.__function__ = owner.native_tool
        self.tool.pop("type")
        self.tool.update(tool_id="native-local-tool", callable=native_wrapper)
        plugin = ModuleType("open_webui.utils.plugin")
        plugin.get_tools_cache = lambda request: {"native-local-tool": owner}
        self.modules["open_webui.utils.plugin"] = plugin
        self.assertTrue(self.roles()["native_tool"]["public_schema"])
        native_wrapper.__function__ = other.native_tool
        self.assertEqual(self.roles(), {})
        native_wrapper.__function__ = owner.native_tool
        changed = copy.deepcopy(self.advertised)
        changed["native_tool"]["function"]["description"] = "Caller schema"
        self.assertEqual(self.roles(advertised=changed), {})
        self.tool["direct"] = True
        self.assertEqual(self.roles(), {})

    def test_concurrent_reload_preserves_only_the_native_delegate_bound_to_this_request(self):
        tool_id, name = "corporate_document_delegation", "run_sub_agent"
        source = "class Tools:\n    async def run_sub_agent(self):\n        return 'native'\n"

        def load_owner(module_name, content=source):
            module = ModuleType(module_name)
            exec(content, module.__dict__)
            return module.Tools()

        first_module = f"tool_{tool_id}_{'a' * 32}"
        latest_module = f"tool_{tool_id}_{'b' * 32}"
        owner = load_owner(first_module)
        cached = load_owner(latest_module)

        async def office_guard():
            return await owner.run_sub_agent()

        async def native_wrapper():
            return await office_guard()

        office_guard._office_guard_original = owner.run_sub_agent
        native_wrapper.__function__ = office_guard
        native_wrapper.__extra_params__ = {"__request__": self.request}
        spec = {**self.spec, "name": name}
        tool = {"tool_id": tool_id, "spec": spec, "callable": native_wrapper}
        metadata = {"tools": {name: tool}}
        plugin = ModuleType("open_webui.utils.plugin")
        plugin.get_tools_cache = lambda request: {tool_id: cached}
        self.modules["open_webui.utils.plugin"] = plugin

        with patch.dict(sys.modules, self.modules):
            def owner_for(request=self.request):
                return issuer._community_delegate_executor(request, tool["callable"], name)

            def roles():
                return issuer._native_schema_roles(metadata["tools"], {name: spec},
                                                   self.request, self.user, metadata)

            self.assertIs(owner_for(), owner)
            self.assertTrue(roles()[name]["public_schema"])
            self.assertIsNone(owner_for(SimpleNamespace()))
            with patch.dict(tool, callable=owner.run_sub_agent):
                self.assertIsNone(owner_for())
                self.assertEqual(roles(), {})
            with patch.dict(tool, direct=True):
                self.assertEqual(roles(), {})
            injected = owner.run_sub_agent.__func__.__get__(cached)
            with patch.object(cached, name, injected):
                self.assertIsNone(owner_for())
                with patch.dict(tool, callable=injected):
                    self.assertIsNone(owner_for())
                    self.assertEqual(roles(), {})
            for other in (load_owner("foreign_tool"), load_owner(first_module, source.replace("'native'", "'edited'"))):
                with self.subTest(module=type(other).__module__), \
                        patch.object(office_guard, "_office_guard_original", other.run_sub_agent):
                    self.assertIsNone(owner_for())
                    self.assertEqual(roles(), {})

    def test_signed_roles_bind_full_schema_and_tampered_roles_fail_signature(self):
        import base64
        permission = {"operations": {}, "url_hashes": [], "schema_roles": self.roles()}
        token = protocol.encode_call(SECRET, user_id=USER, chat_id=CHAT, answer_id=ANSWER,
            root_chat_id=ROOT_CHAT, root_answer_id=ROOT_ANSWER, model=MODEL, anonymizer=permission)
        claims = protocol.decode_call(token, SECRET, user_id=USER, model=MODEL)
        data = {"tools": list(self.advertised.values())}
        context = auth._anonymizer_context(claims, data,
            validate=protocol.validate_anonymizer_context, digest=protocol.tool_schema_digest)
        self.assertEqual(context["schema_roles"], permission["schema_roles"])
        changed = copy.deepcopy(data)
        changed["tools"][0]["function"]["parameters"]["properties"]["X-Native-Chat"]["default"] = "foreign"
        with self.assertRaises(Exception):
            auth._anonymizer_context(claims, changed,
                validate=protocol.validate_anonymizer_context, digest=protocol.tool_schema_digest)
        parts = token.split(".")
        payload = json.loads(base64.urlsafe_b64decode(parts[1] + "=" * (-len(parts[1]) % 4)))
        payload["anonymizer"]["schema_roles"]["native_tool"]["properties"] = ["X-Custom-Header"]
        parts[1] = base64.urlsafe_b64encode(json.dumps(payload).encode()).rstrip(b"=").decode()
        with self.assertRaises(protocol.ProtocolError):
            protocol.decode_call(".".join(parts), SECRET, user_id=USER, model=MODEL)
        for properties in (["X-Native-Chat"] * 2, ["Яндекс"], ["X-One", "X-Two", "X-Three"]):
            invalid = copy.deepcopy(permission)
            invalid["schema_roles"]["native_tool"]["properties"] = properties
            with self.subTest(properties=properties), self.assertRaises(protocol.ProtocolError):
                protocol.validate_anonymizer_context(invalid)

    def test_public_schema_is_a_separate_signed_permission_not_dispatch_identity(self):
        permission = {"operations": {}, "url_hashes": [], "schema_roles": self.roles()}
        permission["schema_roles"]["native_tool"]["public_schema"] = True
        token = protocol.encode_call(SECRET, user_id=USER, chat_id=CHAT, answer_id=ANSWER,
            root_chat_id=ROOT_CHAT, root_answer_id=ROOT_ANSWER, model=MODEL, anonymizer=permission)
        claims = protocol.decode_call(token, SECRET, user_id=USER, model=MODEL)
        context = auth._anonymizer_context(claims, {"tools": list(self.advertised.values())},
            validate=protocol.validate_anonymizer_context, digest=protocol.tool_schema_digest)
        self.assertEqual(context["schema_roles"], permission["schema_roles"])
        for value in (False, "true", 1):
            invalid = copy.deepcopy(permission)
            invalid["schema_roles"]["native_tool"]["public_schema"] = value
            with self.subTest(value=value), self.assertRaises(protocol.ProtocolError):
                protocol.validate_anonymizer_context(invalid)
        del permission["schema_roles"]["native_tool"]["name"]
        with self.assertRaises(protocol.ProtocolError):
            protocol.validate_anonymizer_context(permission)


class RawDestinationTests(unittest.TestCase):
    def setUp(self):
        self.model = "synthetic-internal"
        self.endpoint = "https://internal.example/v1"
        self.destination = {
            "model_id": "synthetic-deployment", "api_base": self.endpoint,
            "provider_model": "openai/synthetic-model",
        }
        self.row = {
            "model_name": self.model,
            "model_info": {"id": self.destination["model_id"], "allow_original_text_to": self.endpoint},
            "litellm_params": {"model": self.destination["provider_model"], "api_base": self.endpoint},
        }
        self.static = [self.row]
        self.live = [self.row]
        self.router = SimpleNamespace(
            model_group_alias={}, default_litellm_params={}, has_model_id=lambda model: False,
            model_list=self.live,
            get_candidate_model_ids_for_route=lambda model: {self.destination["model_id"]},
            get_model_list=lambda **kwargs: self.live,
            config_deployments=lambda: self.static,
        )

    def test_only_the_unique_static_native_destination_is_eligible(self):
        self.assertEqual(auth._static_raw_destination(self.router, self.model), self.destination)
        for change in ({}, {"allow_original_text_to": True},
                       {"allow_original_text_to": "https://other.example/v1"},
                       {"allow_original_text_to": self.endpoint, "team_id": "synthetic-team"}):
            with self.subTest(change=change):
                self.row["model_info"] = {"id": self.destination["model_id"], **change}
                self.assertIsNone(auth._static_raw_destination(self.router, self.model))
        self.row["model_info"] = {"id": self.destination["model_id"], "allow_original_text_to": self.endpoint}
        for key, value in (("silent_model", "synthetic-external"), ("litellm_credential_name", "synthetic"),
                           ("base_url", "https://other.example/v1"), ("ssl_verify", False),
                           ("custom_llm_provider", "azure"), ("model", "openai/chat_completions/synthetic")):
            with self.subTest(key=key), patch.dict(self.row["litellm_params"], {key: value}):
                self.assertIsNone(auth._static_raw_destination(self.router, self.model))
        self.router.default_litellm_params["api_base"] = "https://other.example/v1"
        self.assertIsNone(auth._static_raw_destination(self.router, self.model))
        self.router.default_litellm_params.clear()
        self.live.append(copy.deepcopy(self.row))
        self.assertIsNone(auth._static_raw_destination(self.router, self.model))
        self.live.pop()
        self.static.append(copy.deepcopy(self.row) | {"model_name": "synthetic-external"})
        self.assertIsNone(auth._static_raw_destination(self.router, self.model))
        self.static.clear()
        self.assertIsNone(auth._static_raw_destination(self.router, self.model))
        self.static.append(self.row)
        self.router.model_group_alias[self.model] = "synthetic-external"
        self.assertIsNone(auth._static_raw_destination(self.router, self.model))

    def test_https_destination_must_be_literal_and_unambiguous(self):
        self.assertTrue(auth._static_https_base(self.endpoint))
        for value in (
            "http://internal.example/v1", "os.environ/DESTINATION", "https://user@internal.example/v1",
            "https://internal.example/v1?", "https://internal.example/v1#",
            "https://internal.example/v1/../other", "https://internal.example/v1/%2E",
            "https://internal.example:0/v1", "https://internal.example:65536/v1",
            "https://internal.example/v1\\other", "https:///v1", "https://internal.example: /v1",
        ):
            with self.subTest(value=value):
                self.assertFalse(auth._static_https_base(value))

    def test_live_profile_requires_both_config_owned_native_model_gates(self):
        general = {"store_model_in_db": False, "supported_db_objects": ["model_cost_map"]}
        settings = SimpleNamespace(config_value=general.get, owned_by_config=general.__contains__)
        class StickyHook:
            pass

        default_sticky_hook = StickyHook()
        server = SimpleNamespace(
            llm_router=self.router, proxy_config=SimpleNamespace(settings=settings),
            store_model_in_db=False, general_settings=general, user_model=None, user_api_base=None,
            should_load_db_object=lambda kind: kind in general.get("supported_db_objects", ["models"]),
            proxy_logging_obj=SimpleNamespace(get_proxy_hook=lambda name: default_sticky_hook),
        )
        lite = ModuleType("litellm")
        lite.model_alias_map = {}
        lite.model_fallbacks = None
        proxy = ModuleType("litellm.proxy")
        proxy.proxy_server = server

        class NativeGuardrail:
            def __init__(self, reroute):
                self.reroute = reroute

            def should_route_on_sensitive_data(self):
                return self.reroute

        lite.callbacks = [default_sticky_hook, NativeGuardrail(False)]
        with patch.dict(sys.modules, {
            "litellm": lite, "litellm.proxy": proxy,
            "litellm.integrations.custom_guardrail": SimpleNamespace(CustomGuardrail=NativeGuardrail),
            "litellm.proxy.hooks.sensitive_data_routing": SimpleNamespace(_PROXY_SensitiveDataRoutingHandler=StickyHook),
        }):
            self.assertEqual(auth.gateway_auth.anonymizer_raw_destination(self.model), self.destination)
            for callback in (NativeGuardrail(True), StickyHook()):
                with self.subTest(callback=type(callback).__name__), patch.object(
                    lite, "callbacks", [default_sticky_hook, callback]
                ):
                    self.assertIsNone(auth.gateway_auth.anonymizer_raw_destination(self.model))
            shadow = {"model_name": "synthetic-other",
                      "litellm_params": {"silent_model": "synthetic-mirror"}, "model_info": {}}
            with patch.object(self.router, "model_list", [self.row, shadow]):
                self.assertIsNone(auth.gateway_auth.anonymizer_raw_destination(self.model))
            with patch.object(server, "store_model_in_db", True):
                self.assertIsNone(auth.gateway_auth.anonymizer_raw_destination(self.model))
            with patch.object(lite, "model_fallbacks", ["synthetic-external"]):
                self.assertIsNone(auth.gateway_auth.anonymizer_raw_destination(self.model))
            with patch.dict(general, {"supported_db_objects": ["model_cost_map", "models"]}):
                self.assertIsNone(auth.gateway_auth.anonymizer_raw_destination(self.model))
            del general["supported_db_objects"]
            self.assertIsNone(auth.gateway_auth.anonymizer_raw_destination(self.model))

    def test_only_verified_personal_request_gets_native_no_fallback_flag(self):
        request = SimpleNamespace(method="POST")
        principal = SimpleNamespace(team_id=None, metadata={})
        context = {"category": "personal", "model": self.model}
        with patch.object(auth, "anonymizer_raw_destination", return_value=self.destination):
            for route in ("/chat/completions", "/v1/responses"):
                body = {"model": self.model}
                self.assertEqual(auth._admit_raw_destination(
                    request, body, principal, route, context, self.router), self.destination)
                self.assertIs(body["disable_fallbacks"], True)
            for key, value in (("api_base", "https://other.example/v1"), ("router_settings_override", {}),
                               ("fallbacks", []), ("disable_fallbacks", False), ("silent_model", None),
                               ("model_info", {"id": "synthetic-deployment"}), ("allow_original_text_to", self.endpoint)):
                for slot in (None, "metadata", "litellm_metadata"):
                    with self.subTest(key=key, slot=slot):
                        body = {"model": self.model, **({slot: {key: value}} if slot else {key: value})}
                        with self.assertRaises(auth.HTTPException) as denied:
                            auth._admit_raw_destination(request, body, principal, "/v1/responses", context, self.router)
                        self.assertEqual(denied.exception.status_code, 403)
            with self.assertRaises(auth.HTTPException):
                auth._admit_raw_destination(request, {"model": self.model, "extra_body": {"model": "foreign"}},
                                            principal, "/v1/responses", context, self.router)
            for route, category, metadata in (("/v1/embeddings", "personal", {}),
                                              ("/v1/responses", "service", {}),
                                              ("/v1/responses", "personal", {"disable_fallbacks": False})):
                with self.subTest(route=route, category=category, metadata=metadata):
                    body = {"model": self.model}
                    principal.metadata = metadata
                    self.assertIsNone(auth._admit_raw_destination(
                        request, body, principal, route, context | {"category": category}, self.router))
                    self.assertEqual(body, {"model": self.model})
            principal.metadata = {}
            for interval in (7.0, None):
                processing = SimpleNamespace(ttft_keepalive_interval=lambda data, router: interval)
                with patch.dict(sys.modules, {"litellm.proxy.common_request_processing": processing}):
                    body = {"model": self.model, "stream": True}
                    expected = self.destination if interval is None else None
                    self.assertEqual(auth._admit_raw_destination(
                        request, body, principal, "/v1/responses", context, self.router), expected)
                    self.assertEqual(body.get("disable_fallbacks"), True if expected is not None else None)


class SignedExecutorTests(unittest.TestCase):
    def test_plain_office_wrap_is_only_a_boolean_cell_style(self):
        command = {"command": "set", "path": "/Sheet1/B2",
            "props": {"value": "[[PER:B:AAAAAAAAAAAAA]]", "type": "string", "wrap": "true"}}
        for value in (True, False, "true", "false"):
            with self.subTest(wrap=value):
                candidate = copy.deepcopy(command)
                candidate["props"]["wrap"] = value
                self.assertTrue(issuer._plain_office_creation({"commands": [candidate]}))
        for value in (None, 0, 1, [], {}, "TRUE", "=IMPORTDATA()", "original content", "https://example.org/image.png"):
            with self.subTest(unsafe_wrap=value):
                candidate = copy.deepcopy(command)
                candidate["props"]["wrap"] = value
                self.assertFalse(issuer._plain_office_creation({"commands": [candidate]}))
        for change in ({"command": "import"}, {"command": "raw-set"}, {"type": "picture"},
                {"props": {"wrap": True, "src": "https://example.org/image.png"}},
                {"props": {"wrap": True, "type": "formula", "value": "=1+1"}}):
            with self.subTest(unsafe_command=change):
                self.assertFalse(issuer._plain_office_creation({"commands": [command | change]}))

    def test_research_url_bound_uses_body_proof_with_call_decoder_limit(self):
        permission = {"operations": {}, "url_hashes": [hashlib.sha256(str(n).encode()).hexdigest() for n in range(512)]}
        token = protocol.encode_call(SECRET, user_id=USER, chat_id=CHAT, answer_id=ANSWER,
            root_chat_id=ROOT_CHAT, root_answer_id=ROOT_ANSWER, model=MODEL, anonymizer=permission)
        self.assertGreater(len(token), 32768)
        self.assertLessEqual(len(token), 65536)
        claims = protocol.decode_call(token, SECRET, user_id=USER, model=MODEL)
        self.assertEqual(len(claims["anonymizer"]["url_hashes"]), 512)
        permission["url_hashes"].append("f" * 64)
        with self.assertRaises(protocol.ProtocolError):
            protocol.validate_anonymizer_context(permission)
        with self.assertRaises(protocol.ProtocolError):
            protocol.decode_call("x" * (protocol.MAX_CALL_PROVENANCE_TOKEN_BYTES + 1), SECRET, user_id=USER, model=MODEL)

    def test_native_admin_optouts_cannot_disable_a_managed_guardrail(self):
        for key in ("guardrails", "disable_global_guardrails", "disable_global_guardrail", "opted_out_global_guardrails"):
            for carrier in (None, "metadata", "litellm_metadata"):
                data = {key: True} if carrier is None else {carrier: {key: True}}
                with self.assertRaises(Exception):
                    auth._require_managed_guardrails(data, SimpleNamespace(metadata={}, team_metadata={}))
                if carrier is not None:
                    with self.assertRaises(Exception):
                        auth._require_managed_guardrails({carrier: json.dumps({key: True})},
                            SimpleNamespace(metadata={}, team_metadata={}))
        for key in ("disable_global_guardrails", "opted_out_global_guardrails"):
            for slot in ("metadata", "team_metadata"):
                value = SimpleNamespace(metadata={}, team_metadata={})
                setattr(value, slot, {key: True})
                with self.assertRaises(Exception):
                    auth._require_managed_guardrails({}, value)
        auth._require_managed_guardrails({}, SimpleNamespace(metadata={"can_modify_guardrails": True}, team_metadata={}))

    def test_late_provider_extra_body_cannot_replace_protected_input(self):
        principal = SimpleNamespace(metadata={}, team_metadata={})
        for field in ("messages", "input", "prompt", "contents", "instructions", "system",
                      "system_instruction", "systemInstruction", "tools", "cached_content", "cachedContent"):
            with self.assertRaises(Exception):
                auth._require_managed_guardrails({"extra_body": {field: []}}, principal)
        legitimate = {"store": False, "reasoning": {"effort": "high"}, "verbosity": "low",
                      "generationConfig": {"thinkingConfig": {"thinkingBudget": 256}}, "safetySettings": []}
        auth._require_managed_guardrails({"extra_body": legitimate, "messages": [], "input": [], "tools": []}, principal)

    def test_native_file_classification_is_bound_to_actor_chat_bytes_and_stage(self):
        value = protocol.office_artifact_binding(SECRET, actor_id=USER, root_chat_id=ROOT_CHAT,
            file_id=CHAT, sha256="a" * 64, format="docx", stage="masked")
        arguments = dict(actor_id=USER, root_chat_id=ROOT_CHAT, file_id=CHAT, sha256="a" * 64)
        self.assertEqual(protocol.verify_office_artifact(SECRET, value, **arguments)["stage"], "masked")
        for changes in ({"actor_id": OTHER}, {"root_chat_id": CHAT}, {"file_id": ANSWER}, {"sha256": "b" * 64}):
            with self.assertRaises(protocol.ProtocolError):
                protocol.verify_office_artifact(SECRET, value, **(arguments | changes))
        with self.assertRaises(protocol.ProtocolError):
            protocol.verify_office_artifact(SECRET, value | {"stage": "final"}, **arguments)
        with self.assertRaises(protocol.ProtocolError):
            protocol.verify_office_artifact(SECRET, value | {"schema": True}, **arguments)
        inherited = protocol.office_artifact_binding(SECRET, actor_id=USER, root_chat_id=ROOT_CHAT,
            file_id=CHAT, sha256="a" * 64, format="docx", stage="masked",
            baseline={"file_id": ANSWER, "sha256": "b" * 64})
        self.assertEqual(protocol.verify_office_artifact(SECRET, inherited, **arguments)["baseline"]["file_id"], ANSWER)
        with self.assertRaises(protocol.ProtocolError):
            protocol.verify_office_artifact(SECRET, inherited | {"baseline": {"file_id": ANSWER, "sha256": "c" * 64}}, **arguments)

    def test_native_auth_receipt_stays_out_of_dump_and_is_callback_instance_bound(self):
        try:
            from litellm.proxy._types import UserAPIKeyAuth
        except ImportError:
            self.skipTest("Actual LiteLLM SDK required for native auth serialization")
        native = UserAPIKeyAuth()
        object.__setattr__(native, "_corp_anonymizer_verified", (auth._ANONYMIZER_MARKER,
            {"actor_id": USER, "operations": {}}))
        self.assertIsNone(auth.verified_anonymizer_context(native))
        # Exact native custom-auth handoff in 1.105.1: model_validate the return,
        # then stamp the server-only field. Constructor input is stripped.
        validated = UserAPIKeyAuth.model_validate(native)
        validated.authenticated_by_custom_auth = True
        self.assertEqual(auth.verified_anonymizer_context(validated)["actor_id"], USER)
        self.assertNotIn("_corp_anonymizer_verified", validated.model_dump())

    def test_signed_schema_binds_actual_arguments_and_both_api_representations(self):
        function = {"name": "search_web", "parameters": {"type": "object", "properties": {"query": {"type": "string"}}}}
        schema = {"type": "function", "function": function}
        descriptor = {"operation": "research_search", "tool_id": "builtin:search_web",
                      "schema_digest": protocol.tool_schema_digest(schema)}
        permission = {"operations": {"search_web": descriptor}, "url_hashes": []}
        token = protocol.encode_call(SECRET, user_id=USER, chat_id=CHAT, answer_id=ANSWER,
            root_chat_id=ROOT_CHAT, root_answer_id=ROOT_ANSWER, model=MODEL, anonymizer=permission)
        claims = protocol.decode_call(token, SECRET, user_id=USER, model=MODEL)
        for actual in (schema, {"type": "function", **function, "strict": False}):
            value = auth._anonymizer_context(claims, {"tools": [actual]},
                validate=protocol.validate_anonymizer_context, digest=protocol.tool_schema_digest)
            self.assertEqual((value["actor_id"], value["root_chat_id"]), (USER, ROOT_CHAT))
            self.assertEqual(value["operations"], permission["operations"])
        altered = copy.deepcopy(schema)
        altered["function"]["parameters"]["properties"]["query"]["type"] = "array"
        for tools in ([altered], [], [schema, schema]):
            with self.assertRaises(Exception):
                auth._anonymizer_context(claims, {"tools": tools},
                    validate=protocol.validate_anonymizer_context, digest=protocol.tool_schema_digest)

    def test_service_actor_is_not_payer_and_only_ocr_has_operation_bypass(self):
        for task in ("title_generation", "query_generation", "document_ocr"):
            args = dict(user_id=USER, payer_id=OTHER, model=MODEL)
            token = (protocol.encode_service_operation(SECRET, file_id=CHAT, **args) if task == "document_ocr"
                     else protocol.encode_service_call(SECRET, chat_id=CHAT, task=task, **args))
            claims = (protocol.decode_service_operation(token, SECRET, user_id=USER, model=MODEL)
                      if task == "document_ocr" else protocol.decode_service_call(token, SECRET,
                          user_id=USER, model=MODEL, task=task))
            value = auth._anonymizer_context(claims, {}, validate=protocol.validate_anonymizer_context,
                                            digest=protocol.tool_schema_digest)
            self.assertEqual(value["actor_id"], USER)
            self.assertNotEqual(value["actor_id"], OTHER)
            self.assertEqual(value["service_operation"], "document_ocr" if task == "document_ocr" else None)
            self.assertEqual(value["root_chat_id"], None if task == "document_ocr" else CHAT)
            self.assertEqual(value["operations"], {})

    def test_getter_rejects_serialized_metadata_and_does_not_expose_mutable_receipt(self):
        forged = SimpleNamespace(authenticated_by_custom_auth=True, metadata={"_corp_anonymizer_verified": {"actor_id": USER}})
        self.assertIsNone(auth.verified_anonymizer_context(forged))
        forged._corp_anonymizer_verified = (object(), {"actor_id": USER})
        self.assertIsNone(auth.verified_anonymizer_context(forged))
        forged._corp_anonymizer_verified = (auth._ANONYMIZER_MARKER, {"actor_id": USER, "operations": {}})
        returned = auth.verified_anonymizer_context(forged)
        returned["operations"]["forged"] = {}
        self.assertEqual(auth.verified_anonymizer_context(forged)["operations"], {})


class NativeRegistryTests(unittest.IsolatedAsyncioTestCase):
    async def test_full_native_results_preserve_context_without_url_grant_batches(self):
        async def fetch_url(url):
            return "native"
        rows = [{"title": "Report " + str(n), "link": "https://example.net/new/" + str(n), "snippet": "Full snippet"} for n in range(5)]
        async def search_web(query):
            return json.dumps(rows)
        tools = ModuleType("open_webui.tools")
        tools.builtin = SimpleNamespace(search_web=search_web, fetch_url=fetch_url)
        specs = [{"name": name, "parameters": {"type": "object"}} for name in ("search_web", "fetch_url")]
        metadata = {"tools": {spec["name"]: {"tool_id": "builtin:" + spec["name"], "type": "builtin",
            "callable": getattr(tools.builtin, spec["name"]), "spec": spec} for spec in specs}}
        request = SimpleNamespace(state=SimpleNamespace(metadata=metadata))
        body = {"messages": [{"role": "system", "content": "Keep full instructions"},
                             {"role": "user", "content": "Keep all history and document text"}],
                "tools": [{"type": "function", "function": spec} for spec in specs]}
        unchanged = copy.deepcopy(body)
        content = {"content": "FULL native page text", "links": ["https://example.org/" + str(n) for n in range(513)],
                   "final_source": "https://example.org/final", "links_truncated": True,
                   "sources": [{"source": "https://example.org/a.pdf", "file_id": CHAT}]}
        recorded = AsyncMock()
        with patch.dict(sys.modules, native_builtin_modules(tools,
                {getattr(tools.builtin, spec["name"]): spec for spec in specs})), \
                patch.object(issuer, "native_fetch_with_links", AsyncMock(side_effect=lambda *a: copy.deepcopy(content))), \
                patch.object(issuer, "_record_native_execution", recorded):
            await issuer.native_anonymizer_permissions(body, metadata, request, None, CHAT)
            text = await metadata["tools"]["fetch_url"]["callable"](url="https://example.org/")
            result = json.loads(text)
            self.assertEqual(result["content"], content["content"])
            self.assertEqual(result["sources"], content["sources"])
            self.assertEqual(result["final_source"], content["final_source"])
            self.assertTrue(result["links_truncated"])
            self.assertEqual(result["links"], content["links"])
            self.assertNotIn("link_discovery_note", result)
            self.assertEqual(request.state._corp_anonymizer_urls, set())
            first_scope = set(request.state._corp_anonymizer_urls)
            await issuer.native_anonymizer_permissions(body, metadata, request, None, CHAT)
            searched = json.loads(await metadata["tools"]["search_web"]["callable"](query="model-chosen full query"))
            self.assertEqual([{key: row[key] for key in ("title", "link", "snippet")} for row in searched], rows)
            self.assertTrue(all("fetch_allowed" not in row for row in searched))
            self.assertNotIn("urls", recorded.await_args.kwargs)
            again = json.loads(await metadata["tools"]["fetch_url"]["callable"](url="https://example.org/"))
            self.assertEqual(again["content"], content["content"])
            await issuer.native_anonymizer_permissions(body, metadata, request, None, CHAT)
            self.assertEqual(request.state._corp_anonymizer_urls, first_scope)
            self.assertEqual(body, unchanged)

    async def test_fetch_keeps_new_links_and_existing_legacy_hash_scope_unchanged(self):
        async def fetch_url(url):
            return "native"
        tools = ModuleType("open_webui.tools")
        tools.builtin = SimpleNamespace(search_web=lambda: None, fetch_url=fetch_url)
        spec = {"name": "fetch_url", "parameters": {"type": "object"}}
        metadata = {"tools": {"fetch_url": {"tool_id": "builtin:fetch_url", "type": "builtin", "callable": fetch_url, "spec": spec}}}
        known_pdf = "https://example.org/report.pdf"
        original = {issuer._url_hash(known_pdf)} | {hashlib.sha256(str(n).encode()).hexdigest() for n in range(511)}
        request = SimpleNamespace(state=SimpleNamespace(metadata=metadata, _corp_anonymizer_urls=set(original)))
        body = {"messages": [], "tools": [{"type": "function", "function": spec}]}
        content = {"content": "FULL page content", "links": [known_pdf, "https://example.org/ungranted.pdf"],
                   "final_source": "https://example.org/redirected"}
        with patch.dict(sys.modules, native_builtin_modules(tools, {fetch_url: spec})), \
                patch.object(issuer, "native_fetch_with_links", AsyncMock(return_value=content)):
            await issuer.native_anonymizer_permissions(body, metadata, request, None, CHAT)
            result = json.loads(await metadata["tools"]["fetch_url"]["callable"](url=known_pdf))
            self.assertEqual(result["links"], content["links"])
            self.assertEqual(result["content"], "FULL page content")
            self.assertEqual(result["final_source"], "https://example.org/redirected")
            self.assertNotIn("final_source_fetch_allowed", result)
            self.assertNotIn("links_truncated", result)
            context = await issuer.native_anonymizer_permissions(body, metadata, request, None, CHAT)
            self.assertEqual(set(context["url_hashes"]), original)


    async def test_direct_docx_rebind_keeps_one_observer_current_guard_and_native_context(self):
        import inspect
        from functools import update_wrapper
        office = load("direct_docx_rebind_filter", Path(__file__).parents[2] /
            "openwebui-functions/officecli_auto_attach_filter.py")
        actor, context, attachments = {"id": USER}, object(), [{"id": OTHER}]
        extra = {"__user__": actor, "__request__": context, "__files__": attachments}
        calls, frames = [], []
        async def authorization_barrier(file_id, commands, expected_source_sha256=None,
                                        __user__=None, __request__=None, __files__=None):
            self.assertIs(__user__, actor)
            self.assertIs(__request__, context)
            self.assertIs(__files__, attachments)
            calls.append(file_id)
            return {"result_file_id": ANSWER, "result_sha256": "b" * 64,
                    "source_sha256": "a" * 64, "cached_text_only": True}
        async def bind(function, params):
            bound = {k: v for k, v in params.items() if k in inspect.signature(function).parameters}
            async def invoke(**kwargs):
                return await function(**{**bound, **kwargs})
            update_wrapper(invoke, function)
            invoke.__function__, invoke.__extra_params__ = function, bound
            invoke.__signature__ = inspect.signature(function)
            return invoke
        tools, chat_id = ModuleType("open_webui.utils.tools"), ModuleType("open_webui.utils.chat_id")
        tools.get_async_tool_function_and_apply_extra_params = bind
        chat_id.is_saved_chat_id = lambda value: value == CHAT
        spec = {"name": "apply_office_batch", "parameters": {"type": "object"}}
        tool = {"tool_id": "server:officecli", "type": "external", "spec": spec,
                "callable": await bind(authorization_barrier, extra)}
        metadata = {office.WORKFLOW_REQUEST_MARKER: True, "session_id": "ui",
                    "chat_id": CHAT, "tools": {"apply_office_batch": tool}}
        source = AsyncMock(return_value=(None, "a" * 64,
            {"file_id": CHAT, "stage": "masked", "format": "docx", "sha256": "a" * 64}))
        recorded, classified, tasks, template, seen = (AsyncMock() for _ in range(5))
        instance = office.Filter()
        instance.valves.target_model_ids = "gpt-6-luna"
        with patch.dict(sys.modules, {"employee_budget_provenance": protocol, tools.__name__: tools, chat_id.__name__: chat_id}), \
                patch.object(office, "_require_active_native_tasks", tasks), \
                patch.object(office, "_require_corporate_template_route", template), \
                patch.object(office, "_require_seen_docx_preview", seen), \
                patch.object(issuer, "_office_file", source), \
                patch.object(issuer, "_classify_office_file", classified), \
                patch.object(issuer, "_record_native_execution", recorded), \
                patch.object(issuer, "_office_response_contract", return_value={"type": "object"}), \
                patch.object(issuer, "_office_response_roles", return_value={"schema_id": "unchanged-fixture"}):
            for index in range(8):
                frame = {"model": "gpt-6-luna", "messages": [{"role": "user", "content": str(index)}]}
                frames.append(frame)
                await instance.request(frame, __metadata__=metadata, __user__=actor)
                await issuer._office_permissions({}, metadata, SimpleNamespace(state=SimpleNamespace()),
                    SimpleNamespace(id=USER), ROOT_CHAT, SECRET, {"apply_office_batch": spec})
            result = await tool["callable"](file_id=CHAT, expected_source_sha256="a" * 64,
                commands=[{"command": "set", "path": "/body", "props": {"text": "new"}}] * 2)
            self.assertEqual(result["result_file_id"], ANSWER)
            self.assertEqual(calls, [CHAT])
            self.assertEqual(recorded.await_count, 1)
            self.assertEqual(classified.await_count, 1)
            tasks.assert_awaited_once_with(CHAT, USER)
            template.assert_awaited_once()
            self.assertEqual(seen.await_count, 1)
            self.assertIs(seen.await_args.args[1], frames[-1])
            self.assertEqual(recorded.await_args.kwargs["file_id"], ANSWER)
            self.assertEqual(recorded.await_args.kwargs["source_sha256"], "b" * 64)

    async def test_raw_apply_cannot_inherit_masked_preview_classification(self):
        spec = {"name": "apply_office_batch", "parameters": {"type": "object"}}
        async def native_apply(**kwargs):
            return {"result_file_id": ANSWER, "result_sha256": "b" * 64}, {}
        native_apply.__module__ = "open_webui.utils.tools"
        metadata = {"tools": {"apply_office_batch": {"tool_id": "server:officecli", "type": "external",
            "callable": native_apply, "spec": spec}}}
        request = SimpleNamespace(state=SimpleNamespace())
        chats = ModuleType("open_webui.models.chats")
        chats.Chats = SimpleNamespace(get_chat_by_id_and_user_id=AsyncMock(
            return_value=SimpleNamespace(chat={"history": {"messages": {}}})))
        source = AsyncMock(return_value=(None, "a" * 64, {"stage": "masked", "format": "docx", "sha256": "a" * 64}))
        classification = AsyncMock()
        with patch.dict(sys.modules, {"employee_budget_provenance": protocol, "open_webui.models.chats": chats}), \
                patch.object(issuer, "_office_file", source), patch.object(issuer, "_classify_office_file", classification):
            await issuer._office_permissions({}, metadata, request, SimpleNamespace(id=USER), ROOT_CHAT,
                SECRET, {"apply_office_batch": spec})
            execute = metadata["tools"]["apply_office_batch"]["callable"]
            raw = await execute(file_id=CHAT, commands=[{"command": "raw-set", "path": "/document", "props": {"xml": "raw"}}])
            self.assertNotIn("anonymizer_stage", raw[0])
            classification.assert_not_awaited()
            text = await execute(file_id=CHAT, commands=[{"command": "set", "path": "/body", "props": {"find": "A", "replace": "B"}}])
            self.assertEqual(text[0]["anonymizer_stage"], "masked")
            classification.assert_awaited_once()
            source.return_value = (None, "a" * 64, {"stage": "approved_baseline", "format": "docx", "file_id": CHAT, "sha256": "a" * 64})
            classification.reset_mock()
            inherited = await execute(file_id=CHAT, commands=[{"command": "set", "path": "/body", "props": {"text": "masked entry"}}])
            self.assertEqual(inherited[0]["anonymizer_stage"], "masked_with_approved_baseline")
            self.assertEqual(classification.await_args.kwargs["baseline"], {"file_id": CHAT, "sha256": "a" * 64})
            with self.assertRaises(ValueError):
                await execute(file_id=CHAT, anonymizer_finalize=True, expected_source_sha256="a" * 64,
                    commands=[{"command": "set", "path": "/body", "props": {"find": "A", "replace": "A"}}])

    async def test_ordinary_completion_requires_a_current_signed_unclassified_source(self):
        name = "apply_office_batch"
        spec = {"name": name, "parameters": {"type": "object"}}
        params = {"file_id": CHAT, "expected_source_sha256": "a" * 64, "complete_ordinary_docx": True,
                  "commands": [{"command": "set", "path": "/formfield[12]", "props": {"text": "7"}}]}
        previous = issuer._native_tool_text({"result_file_id": CHAT, "result_sha256": "a" * 64})
        result = {"type": "function_call_output", "call_id": "prior", "output": previous}
        body = {"input": [{"type": "function_call", "call_id": "prior", "name": name}, result]}
        proof = {"kind": "office_response", "file_id": CHAT, "source_sha256": "a" * 64,
                 "text_sha256": hashlib.sha256(previous.encode()).hexdigest()}
        history = {"trusted_inputs": {"prior": proof}}
        ready = {"ordinary_docx_ready": True, "source_file_id": CHAT, "source_sha256": "a" * 64,
                 "result_file_id": ANSWER, "result_sha256": "b" * 64, "result_file": {"id": ANSWER}}
        apply = AsyncMock(return_value=(ready.copy(), {}))
        async def native_apply(**kwargs):
            return await apply(**kwargs)
        metadata = {"tools": {name: {"tool_id": "server:officecli", "type": "external",
                                     "callable": native_apply, "spec": spec}}}
        request = SimpleNamespace(state=SimpleNamespace())
        contract = {"schema_id": "officecli:" + name, "schema_sha256": "c" * 64,
                    "schema": {"type": "object", "properties": {"ordinary_docx_ready": {"readOnly": True}}}}
        file = AsyncMock(side_effect=[ValueError("unclassified"), (None, "a" * 64, {"stage": "masked"}),
                                      (None, "a" * 64, None), (None, "b" * 64, None)])
        with patch.dict(sys.modules, {"employee_budget_provenance": protocol}), \
                patch.object(issuer, "_native_schema_roles", return_value={name: {"name": name}}), \
                patch.object(issuer, "_office_response_contract", return_value=contract), \
                patch.object(issuer, "_office_file", file), \
                patch.object(issuer, "_record_native_execution", AsyncMock()) as record:
            await issuer._office_permissions(body, metadata, request, SimpleNamespace(id=USER),
                                             ROOT_CHAT, SECRET, {name: spec}, history=history)
            execute = metadata["tools"][name]["callable"]
            result["output"] = previous + " "
            with self.assertRaisesRegex(ValueError, "anonymizer_office_ordinary_source"):
                await execute(**params)
            result["output"] = previous
            body["input"].extend([
                {"type": "function_call", "call_id": "newer", "name": name},
                {"type": "function_call_output", "call_id": "newer", "output": issuer._native_tool_text(ready)},
            ])
            with self.assertRaisesRegex(ValueError, "anonymizer_office_ordinary_source"):
                await execute(**params)
            del body["input"][-2:]
            with self.assertRaisesRegex(ValueError, "anonymizer_office_ordinary_source"):
                await execute(**params)
            masked = {**params["commands"][0], "props": {"text": "[[PER:B:AAAAAAAAAAAAA]]"}}
            with self.assertRaisesRegex(ValueError, "anonymizer_office_ordinary_literal"):
                await execute(**{**params, "commands": [masked]})
            apply.assert_not_awaited()
            data, _ = await execute(**params)
            self.assertEqual(data, ready)
            self.assertNotIn("anonymizer_stage", data)
            self.assertEqual(record.await_args.kwargs["file_id"], ANSWER)
            self.assertEqual(record.await_args.kwargs["source_sha256"], "b" * 64)

    async def test_off_ready_word_preview_keeps_native_acl_without_masked_image_authority(self):
        name = "render_office_file"
        spec = {"name": name, "parameters": {"type": "object"}}
        image = "data:image/png;base64,bmF0aXZl"
        async def render(**kwargs):
            self.assertEqual(kwargs, {"file_id": CHAT, "format": "docx"})
            return image, {"X-OfficeCLI-Source-SHA256": "a" * 64}
        tool = {"tool_id": "server:officecli", "type": "external", "callable": render, "spec": spec}
        request = SimpleNamespace(state=SimpleNamespace())
        with patch.dict(sys.modules, {"employee_budget_provenance": protocol}), \
                patch.object(issuer, "_office_file", AsyncMock(side_effect=ValueError("unclassified"))):
            await issuer._office_permissions({}, {"tools": {name: tool}}, request, SimpleNamespace(id=USER),
                                             ROOT_CHAT, SECRET, {name: spec}, ordinary=True)
            self.assertEqual((await tool["callable"](file_id=CHAT, format="docx"))[0], image)
            self.assertIs(tool["callable"], render)
            self.assertFalse(getattr(request.state, "_corp_anonymizer_masked_office_images", None))

    async def test_off_edits_only_the_exact_issued_word_not_its_masked_source(self):
        name = "apply_office_batch"
        spec = {"name": name, "parameters": {"type": "object"}}
        issued = {"result_file_id": CHAT, "result_sha256": "a" * 64, "anonymizer_stage": "final",
                  "source_file_id": ROOT_ANSWER, "source_sha256": "c" * 64}
        text = issuer._native_tool_text(issued)
        body = {"input": [{"type": "function_call", "call_id": "issue", "name": name},
                          {"type": "function_call_output", "call_id": "issue", "output": text}]}
        proof = {"kind": "office_response", "file_id": ROOT_ANSWER, "source_sha256": "c" * 64,
                 "text_sha256": hashlib.sha256(text.encode()).hexdigest()}
        ready = {"ordinary_docx_ready": True, "source_file_id": CHAT, "source_sha256": "a" * 64,
                 "result_file_id": ANSWER, "result_sha256": "b" * 64, "result_file": {"id": ANSWER}}
        apply = AsyncMock(return_value=(ready, {}))
        async def native_apply(**kwargs):
            return await apply(**kwargs)
        metadata = {"tools": {name: {"tool_id": "server:officecli", "type": "external",
                                     "callable": native_apply, "spec": spec}}}
        contract = {"schema_id": "officecli:" + name, "schema_sha256": "c" * 64,
                    "schema": {"properties": {"ordinary_docx_ready": {"readOnly": True}}}}
        params = {"file_id": CHAT, "expected_source_sha256": "a" * 64, "complete_ordinary_docx": True,
                  "commands": [{"command": "set", "path": "/formfield[12]", "props": {"text": "7"}}]}
        file = AsyncMock(side_effect=[(None, "a" * 64, {"stage": stage}) for stage in ("masked", "final")]
                         + [(None, "b" * 64, None)])
        with patch.dict(sys.modules, {"employee_budget_provenance": protocol}), \
                patch.object(issuer, "_native_schema_roles", return_value={name: {"name": name}}), \
                patch.object(issuer, "_office_response_contract", return_value=contract), \
                patch.object(issuer, "_office_file", file), \
                patch.object(issuer, "_record_native_execution", AsyncMock()) as record:
            await issuer._office_permissions(body, metadata, SimpleNamespace(state=SimpleNamespace()),
                SimpleNamespace(id=USER), ROOT_CHAT, SECRET, {name: spec}, ordinary=True,
                history={"trusted_inputs": {"issue": proof}})
            execute = metadata["tools"][name]["callable"]
            with self.assertRaisesRegex(ValueError, "ordinary_source"):
                await execute(**{**params, "file_id": ROOT_ANSWER, "expected_source_sha256": "c" * 64})
            with self.assertRaisesRegex(ValueError, "ordinary_source"):
                await execute(**params)
            apply.assert_not_awaited()
            self.assertEqual((await execute(**params))[0], ready)
            apply.assert_awaited_once_with(**params)
            self.assertTrue(record.await_args.kwargs["ordinary"])

    async def test_cached_stage_comes_from_native_result_and_matching_source_not_caller_flags(self):
        spec = {"name": "apply_office_batch", "parameters": {"type": "object"}}
        data = {"result_file_id": ANSWER, "result_sha256": "b" * 64,
                "source_sha256": "a" * 64, "cached_text_only": False}
        async def native_apply(**kwargs):
            return data.copy(), {}
        metadata = {"tools": {"apply_office_batch": {"tool_id": "server:officecli", "type": "external",
            "callable": native_apply, "spec": spec}}}
        request = SimpleNamespace(state=SimpleNamespace())
        source = AsyncMock(return_value=(None, "a" * 64, {
            "stage": "approved_baseline", "format": "docx", "file_id": CHAT, "sha256": "a" * 64}))
        classification = AsyncMock()
        params = {"file_id": CHAT, "expected_source_sha256": "a" * 64,
            "commands": [{"command": "raw-set", "part": "/document", "action": "replace", "xpath": "/body", "xml": "data"}]}
        with patch.dict(sys.modules, {"employee_budget_provenance": protocol}), \
                patch.object(issuer, "_office_file", source), patch.object(issuer, "_classify_office_file", classification):
            await issuer._office_permissions({}, metadata, request, SimpleNamespace(id=USER), ROOT_CHAT,
                SECRET, {"apply_office_batch": spec})
            execute = metadata["tools"]["apply_office_batch"]["callable"]
            rejected = await execute(**params, cached_text_only=True)
            self.assertNotIn("anonymizer_stage", rejected[0])
            classification.assert_not_awaited()
            data["cached_text_only"] = True
            for changed in ({"expected_source_sha256": None}, {"expected_source_sha256": "c" * 64}):
                rejected = await execute(**{**params, **changed})
                self.assertNotIn("anonymizer_stage", rejected[0])
                classification.assert_not_awaited()
            data["source_sha256"] = "c" * 64
            self.assertNotIn("anonymizer_stage", (await execute(**params))[0])
            classification.assert_not_awaited()
            data["source_sha256"] = "a" * 64
            allowed = await execute(**params)
            self.assertEqual(allowed[0]["anonymizer_stage"], "masked_with_approved_baseline")
            self.assertEqual(classification.await_args.kwargs["baseline"], {"file_id": CHAT, "sha256": "a" * 64})
            classification.reset_mock()
            source.return_value = (None, "a" * 64, {"stage": "final", "format": "docx", "sha256": "a" * 64})
            self.assertNotIn("anonymizer_stage", (await execute(**params))[0])
            classification.assert_not_awaited()

    async def test_actual_masked_office_read_passes_snapshot_to_one_receipt_owner(self):
        spec = {"name": "inspect_office_document", "parameters": {"type": "object"}}
        data = {"file_id": CHAT, "source_sha256": "a" * 64, "officecli_result": {"text": "[[PER:B:AAAAAAAAAAAAA]]"}}
        async def native_read(**kwargs):
            return data, {}
        native_read.__module__ = "open_webui.utils.tools"
        metadata = {"tools": {"inspect_office_document": {"tool_id": "server:officecli", "type": "external",
            "callable": native_read, "spec": spec}}}
        request = SimpleNamespace(state=SimpleNamespace())
        chats = ModuleType("open_webui.models.chats")
        chats.Chats = SimpleNamespace(get_chat_by_id_and_user_id=AsyncMock(
            return_value=SimpleNamespace(chat={"history": {"messages": {}}})))
        classified = AsyncMock(return_value=(None, "a" * 64, {"stage": "masked", "format": "docx", "sha256": "a" * 64}))
        params = {"file_id": CHAT, "command_payload": {"command": "get", "path": "/body"}}
        with patch.dict(sys.modules, {"employee_budget_provenance": protocol, "open_webui.models.chats": chats}), \
                patch.object(issuer, "_office_file", classified), \
                patch.object(issuer, "_record_native_execution", AsyncMock()) as checkpoint:
            await issuer._office_permissions({}, metadata, request, SimpleNamespace(id=USER), ROOT_CHAT,
                SECRET, {"inspect_office_document": spec})
            returned = await metadata["tools"]["inspect_office_document"]["callable"](**params)
            checkpoint.assert_awaited_once_with(request, metadata, "inspect_office_document", params, returned,
                "masked_office", file_id=CHAT, source_sha256="a" * 64)

    async def test_user_shaped_tool_text_cannot_authorize_an_original_url(self):
        address = "https://example.org/user-selected"
        hidden = "https://example.org/hidden-personal-data"
        records = {"user": {"role": "user", "content": address},
                   "tool": {"role": "assistant", "content": hidden},
                   "native_report": {"role": "user", "content": hidden,
                                     "meta": {"internal": True, "type": "subagent"}}}
        chats = ModuleType("open_webui.models.chats")
        chats.Chats = SimpleNamespace(get_chat_by_id_and_user_id=AsyncMock(
            return_value=SimpleNamespace(chat={"history": {"messages": records}})))
        body = {"messages": [{"role": "user", "content": address}, {"role": "user", "content": hidden}]}
        with patch.dict(sys.modules, {"open_webui.models.chats": chats}):
            actual = await issuer.native_user_url_hashes(body, SimpleNamespace(id=USER), ROOT_CHAT)
        self.assertEqual(actual, {hashlib.sha256(address.encode()).hexdigest()})

    async def test_client_return_requires_native_identity_no_chat_and_exact_signed_schema(self):
        metadata = {}
        user = SimpleNamespace(id=USER)
        request = SimpleNamespace(state=SimpleNamespace(metadata=metadata, auth_type="api_key", user=user))
        schema = {"type": "function", "function": {"name": "client_operation", "parameters": {"type": "object"}}}
        config = ModuleType("open_webui.models.config")
        config.Config = SimpleNamespace(get=AsyncMock(return_value=False))
        with patch.dict(sys.modules, {"employee_budget_provenance": protocol, "open_webui.models.config": config}):
            permissions = []
            for auth_type in ("api_key", "jwt"):
                request.state.auth_type = auth_type
                permissions.append(await issuer.native_api_return_permissions({"tools": [schema]}, metadata, request, user))
            self.assertEqual(permissions[0], permissions[1])
            permissions = permissions[0]
            token = protocol.encode_api_call(SECRET, user_id=USER, operation_id=CHAT, model=MODEL, anonymizer=permissions)
            claims = protocol.decode_api_call(token, SECRET, user_id=USER, model=MODEL)
            scope = auth._anonymizer_context(claims, {"tools": [schema]}, validate=protocol.validate_anonymizer_context,
                digest=protocol.tool_schema_digest)
            self.assertEqual((scope["category"], scope["actor_id"], scope["root_chat_id"]), ("api", USER, None))
            for field in ("chat_id", "message_id", "session_id"):
                metadata[field] = CHAT
                with self.assertRaises(ValueError):
                    await issuer.native_api_return_permissions({"tools": [schema]}, metadata, request, user)
                del metadata[field]
            callback = AsyncMock()
            self.assertEqual(await issuer.native_api_return_permissions({"tools": [schema]}, metadata, request, user, callback), permissions)
            callback.assert_not_called()
            config.Config.get.return_value = True
            with self.assertRaisesRegex(ValueError, "deferred_dispatch"):
                await issuer.native_api_return_permissions({"tools": [schema]}, metadata, request, user)
            config.Config.get.return_value = False
            request.state.auth_type = "bearer"
            with self.assertRaises(ValueError):
                await issuer.native_api_return_permissions({"tools": [schema]}, metadata, request, user)
            request.state.auth_type = "jwt"
            request.state.user = SimpleNamespace(id=OTHER)
            with self.assertRaises(ValueError):
                await issuer.native_api_return_permissions({"tools": [schema]}, metadata, request, user)
        claims = {**claims, "root_chat_id": ROOT_CHAT}
        with self.assertRaises(Exception):
            auth._anonymizer_context(claims, {"tools": [schema]}, validate=protocol.validate_anonymizer_context,
                digest=protocol.tool_schema_digest)

    async def test_current_result_file_is_independent_of_more_than_32_attachments(self):
        spec = {"name": "apply_office_batch", "parameters": {"type": "object"}}
        async def native_external(**kwargs):
            return {}
        tool = {"tool_id": "server:officecli", "type": "external", "callable": native_external, "spec": spec}
        metadata = {"tools": {"apply_office_batch": tool},
            "files": [{"id": f"ffffffff-ffff-4fff-8fff-{index:012d}"} for index in range(80)]}
        request = SimpleNamespace(state=SimpleNamespace())
        digest = "a" * 64
        binding = protocol.office_artifact_binding(SECRET, actor_id=USER, root_chat_id=ROOT_CHAT,
            file_id=CHAT, sha256=digest, format="docx", stage="masked")
        classified = AsyncMock(return_value=(None, digest, binding))
        body = {"messages": [
            {"role": "assistant", "tool_calls": [{"id": "child", "function": {
                "name": "apply_office_batch", "arguments": "{}"}}]},
            {"role": "tool", "tool_call_id": "child",
             "content": json.dumps({"result_file_id": CHAT, "result_sha256": digest})}]}
        marker = "[[PER:J:AAAAAAAAAAAAA]]"
        with patch.dict(sys.modules, {"employee_budget_provenance": protocol}), \
                patch.object(issuer, "_office_file", classified), \
                patch.object(issuer, "_office_marker_inventory", return_value=[marker]) as inventory:
            result = await issuer._office_permissions(body, metadata, request, SimpleNamespace(id=USER), ROOT_CHAT,
                SECRET, {"apply_office_batch": spec})
        self.assertEqual(result["apply_office_batch"]["files"], {CHAT: digest})
        self.assertEqual(result["apply_office_batch"]["markers"], {CHAT: [marker]})
        self.assertEqual(protocol.validate_anonymizer_context({"operations": result, "url_hashes": []})["operations"], result)
        inventory.assert_called_once_with(None, digest)
        classified.assert_awaited_once_with(CHAT, SimpleNamespace(id=USER), ROOT_CHAT, SECRET)

    async def test_inspection_keeps_only_the_inspected_final_files_issued_source(self):
        apply, inspect = "apply_office_batch", "inspect_office_document"
        specs = {name: {"name": name, "parameters": {"type": "object"}} for name in (apply, inspect)}

        async def native_tool(**kwargs):
            return {}

        def exchange(api, name, call_id, data):
            if api == "chat":
                return [
                    {"role": "assistant", "tool_calls": [{"id": call_id,
                     "function": {"name": name, "arguments": "{}"}}]},
                    {"role": "tool", "tool_call_id": call_id, "content": json.dumps(data)},
                ]
            return [
                {"type": "function_call", "call_id": call_id, "name": name, "arguments": "{}"},
                {"type": "function_call_output", "call_id": call_id,
                 "output": [{"type": "output_text", "text": json.dumps(data)}]},
            ]

        final_sha, masked_sha, older_sha = "a" * 64, "b" * 64, "c" * 64
        issued = {"result_file_id": CHAT, "result_sha256": final_sha,
                  "source_file_id": ANSWER, "source_sha256": masked_sha}
        older = {"result_file_id": OTHER, "result_sha256": older_sha}
        history = {"trusted_inputs": {
            "issued": {"kind": "office_response", "file_id": ANSWER, "source_sha256": masked_sha,
                       "text_sha256": hashlib.sha256(json.dumps(issued).encode()).hexdigest()},
            "older": {"kind": "office_response", "file_id": OTHER, "source_sha256": older_sha,
                      "text_sha256": hashlib.sha256(json.dumps(older).encode()).hexdigest()},
        }}
        files = {CHAT: (final_sha, "final"), ANSWER: (masked_sha, "masked"), OTHER: (older_sha, "masked")}

        async def classified(file_id, *args):
            digest, stage = files[file_id]
            return None, digest, {"file_id": file_id, "sha256": digest, "format": "docx", "stage": stage}

        for api in ("chat", "responses"):
            for scenario in ("issued", "missing", "interposed"):
                with self.subTest(api=api, scenario=scenario):
                    metadata = {"tools": {name: {"tool_id": "server:officecli", "type": "external",
                                                 "callable": native_tool, "spec": spec}
                                          for name, spec in specs.items()}}
                    outputs = exchange(api, apply, "older", older)
                    if scenario != "missing":
                        outputs += exchange(api, apply, "issued", issued)
                    if scenario == "interposed":
                        outputs += exchange(api, apply, "newer", older)
                    outputs += exchange(api, inspect, "inspection", {"file_id": CHAT, "source_sha256": final_sha})
                    body = {"messages" if api == "chat" else "input": outputs}
                    with patch.dict(sys.modules, {"employee_budget_provenance": protocol}), \
                            patch.object(issuer, "_office_file", AsyncMock(side_effect=classified)), \
                            patch.object(issuer, "_office_marker_inventory", return_value=[]):
                        permissions = await issuer._office_permissions(
                            body, metadata, SimpleNamespace(state=SimpleNamespace()),
                            SimpleNamespace(id=USER), ROOT_CHAT, SECRET, specs, history=history)
                    self.assertEqual(permissions[apply]["files"], {ANSWER: masked_sha} if scenario == "issued" else {})

    async def test_value_refs_require_owned_masked_actor_chat_source_and_current_sha_before_execution(self):
        spec = {"name": "apply_office_batch", "parameters": {"type": "object"}}
        called = AsyncMock(return_value={})
        async def native_apply(**kwargs):
            return await called(**kwargs)
        files, storage = ModuleType("open_webui.models.files"), ModuleType("open_webui.storage.provider")
        with TemporaryDirectory() as temporary:
            path = Path(temporary) / "source.docx"
            path.write_bytes(b"classified masked Office bytes")
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            binding = protocol.office_artifact_binding(SECRET, actor_id=USER, root_chat_id=ROOT_CHAT,
                file_id=CHAT, sha256=digest, format="docx", stage="masked")
            file = SimpleNamespace(path=str(path), user_id=USER, meta={"owui_anonymizer_office": binding})
            files.Files = SimpleNamespace(get_file_by_id=AsyncMock(return_value=file))
            storage.Storage = SimpleNamespace(get_file=lambda value: value)
            metadata = {"tools": {"apply_office_batch": {"tool_id": "server:officecli", "type": "external",
                "callable": native_apply, "spec": spec}}}
            params = {"file_id": CHAT, "expected_source_sha256": digest, "commands": [{
                "command": "set", "path": "/formfield[2]", "value_ref": "/formfield[1]"}]}
            with patch.dict(sys.modules, {files.__name__: files, storage.__name__: storage,
                    "employee_budget_provenance": protocol}):
                await issuer._office_permissions({}, metadata, SimpleNamespace(state=SimpleNamespace()),
                    SimpleNamespace(id=USER), ROOT_CHAT, SECRET, {"apply_office_batch": spec})
                execute = metadata["tools"]["apply_office_batch"]["callable"]
                before = copy.deepcopy(params)
                await execute(**params)
                called.assert_awaited_once_with(**before)
                self.assertEqual(params, before)
                called.reset_mock()
                for changed in (
                        params | {"expected_source_sha256": "f" * 64},
                        params | {"file_id": OTHER},
                        params | {"expected_source_sha256": None},
                        params | {"commands": [params["commands"][0] | {"value_ref": {"file_id": OTHER,
                            "path": "/formfield[1]"}}]},
                        params | {"commands": [params["commands"][0] | {"path": "/formfield[0]"}]}):
                    with self.assertRaisesRegex(ValueError, "value_source"):
                        await execute(**changed)
                for actor, chat, stage in ((OTHER, ROOT_CHAT, "masked"), (USER, OTHER, "masked"), (USER, ROOT_CHAT, "final")):
                    file.user_id = actor
                    file.meta["owui_anonymizer_office"] = protocol.office_artifact_binding(SECRET,
                        actor_id=actor, root_chat_id=chat, file_id=CHAT, sha256=digest, format="docx", stage=stage)
                    with self.assertRaisesRegex(ValueError, "value_source"):
                        await execute(**params)
                called.assert_not_awaited()

    async def test_office_marker_inventory_reads_exact_docx_bytes_and_checks_snapshot(self):
        from io import BytesIO
        from zipfile import ZipFile
        storage = ModuleType("open_webui.storage.provider")
        storage.Storage = SimpleNamespace(get_file=lambda value: value)
        marker = "[[PER:J:AAAAAAAAAAAAA]]"
        with TemporaryDirectory() as temporary:
            path = Path(temporary) / "source.docx"
            with ZipFile(path, "w") as package:
                package.writestr("word/document.xml", "<document><t>" + marker + "</t><t>" + marker + "</t></document>")
                package.writestr("word/header1.xml", "<header><t>[[LOC:A:BBBBBBBBBBBBB]]</t></header>")
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            with patch.dict(sys.modules, {storage.__name__: storage}):
                self.assertEqual(issuer._office_marker_inventory(SimpleNamespace(path=str(path)), digest),
                                 ["[[LOC:A:BBBBBBBBBBBBB]]", marker])
                with self.assertRaisesRegex(ValueError, "inventory_snapshot"):
                    issuer._office_marker_inventory(SimpleNamespace(path=str(path)), "f" * 64)

    async def test_current_file_id_is_native_operation_data_not_user_metadata(self):
        body = {"messages": [{"role": "user", "content": json.dumps({"result_file_id": OTHER}),
            "files": [{"id": OTHER, "meta": {"owui_anonymizer_office": {"stage": "masked"}}}]},
            {"role": "assistant", "tool_calls": [{"id": "current", "function": {"name": "apply_office_batch",
                "arguments": json.dumps({"file_id": CHAT})}}]}]}
        self.assertEqual(list(issuer._office_current_file_ids(body, {"apply_office_batch"})), [])
        body["messages"].append({"role": "tool", "tool_call_id": "current", "content": [{"type": "text",
            "text": json.dumps({"result_file_id": ANSWER})}]})
        self.assertEqual([(item[0], item[1]) for item in issuer._office_current_file_ids(body, {"apply_office_batch"})],
                         [(ANSWER, True), (CHAT, True)])
        responses = {"input": [
            {"type": "function_call", "call_id": "current", "name": "apply_office_batch", "arguments": json.dumps({"file_id": CHAT})},
            {"type": "function_call_output", "call_id": "current", "output": json.dumps({"result_file_id": ANSWER})}]}
        self.assertEqual([(item[0], item[1]) for item in issuer._office_current_file_ids(responses, {"apply_office_batch"})],
                         [(ANSWER, True), (CHAT, True)])

    async def test_foreign_same_named_tool_cannot_select_an_office_mutation_source(self):
        # Native function-name filters can expose Office spreadsheet operations
        # alongside a different server's canonical apply_office_batch. All
        # registry keys/spec names match; no unadvertised alias is assumed.
        own_name, other_name = "apply_office_spreadsheet_batch", "apply_office_batch"
        spec = {"name": own_name, "parameters": {"type": "object"}}
        other_spec = {**spec, "name": other_name}
        inspect_spec = {**spec, "name": "inspect_office_spreadsheet"}
        async def execute(**kwargs):
            return {}
        async def classified(identifier, *args):
            if identifier == CHAT:
                return None, "a" * 64, {"stage": "approved_baseline", "format": "docx", "file_id": CHAT, "sha256": "a" * 64}
            if identifier == ANSWER:
                return None, "b" * 64, {"stage": "masked", "format": "xlsx", "file_id": ANSWER, "sha256": "b" * 64}
            raise AssertionError("Caller JSON must not become a current native ID")
        for api in ("chat", "responses"):
            with self.subTest(api=api):
                metadata = {"tools": {
                    own_name: {"tool_id": "server:officecli", "type": "external", "callable": execute, "spec": spec},
                    "inspect_office_spreadsheet": {"tool_id": "server:officecli", "type": "external", "callable": execute, "spec": inspect_spec},
                    other_name: {"tool_id": "server:other", "type": "external", "callable": execute, "spec": other_spec}}}
                if api == "chat":
                    body = {"messages": [
                        {"role": "assistant", "tool_calls": [{"id": "read-draft", "type": "function", "function": {
                            "name": "inspect_office_spreadsheet", "arguments": json.dumps({"file_id": ANSWER})}}]},
                        {"role": "tool", "tool_call_id": "read-draft", "content": json.dumps({"file_id": ANSWER})},
                        {"role": "assistant", "tool_calls": [{"id": "other-call", "type": "function", "function": {
                            "name": other_name, "arguments": json.dumps({"file_id": CHAT})}}]},
                        {"role": "tool", "tool_call_id": "other-call", "content": json.dumps({"ok": True})},
                        {"role": "user", "content": json.dumps({"file_id": OTHER})}],
                        "tools": [{"type": "function", "function": item} for item in (spec, other_spec)]}
                else:
                    body = {"input": [
                        {"type": "function_call", "call_id": "read-draft", "name": "inspect_office_spreadsheet",
                         "arguments": json.dumps({"file_id": ANSWER})},
                        {"type": "function_call_output", "call_id": "read-draft", "output": json.dumps({"file_id": ANSWER})},
                        {"type": "function_call", "call_id": "other-call", "name": other_name, "arguments": json.dumps({"file_id": CHAT})},
                        {"type": "function_call_output", "call_id": "other-call", "output": json.dumps({"ok": True})},
                        {"role": "user", "content": json.dumps({"file_id": OTHER})}],
                        "tools": [{"type": "function", **item} for item in (spec, other_spec)]}
                unchanged = copy.deepcopy(body)
                source = AsyncMock(side_effect=classified)
                with patch.dict(sys.modules, {"employee_budget_provenance": protocol}), patch.object(issuer, "_office_file", source):
                    result = await issuer._office_permissions(body, metadata, SimpleNamespace(state=SimpleNamespace()),
                        SimpleNamespace(id=USER), ROOT_CHAT, SECRET,
                        {own_name: spec, other_name: other_spec, "inspect_office_spreadsheet": inspect_spec})
                self.assertEqual(body, unchanged)
                self.assertEqual(result[own_name]["files"], {ANSWER: "b" * 64})
                self.assertNotIn(other_name, result)
                self.assertEqual([call.args[0] for call in source.await_args_list], [ANSWER])

    async def test_corporate_delegation_is_the_actual_cached_bound_method(self):
        class ToolOwner:
            async def run_sub_agent(self, prompt):
                return "worker"
            async def run_parallel_sub_agents(self, tasks):
                return "workers"
        owner, other = ToolOwner(), ToolOwner()
        tools = ModuleType("open_webui.tools")
        tools.builtin = SimpleNamespace(search_web=lambda: None, fetch_url=lambda: None)
        plugin = ModuleType("open_webui.utils.plugin")
        plugin.get_tools_cache = lambda request: {"corporate_document_delegation": owner}
        with patch.dict(sys.modules, {"employee_budget_provenance": protocol, "open_webui.tools": tools,
                                      "open_webui.utils.plugin": plugin}):
            for name in ("run_sub_agent", "run_parallel_sub_agents"):
                spec = {"name": name, "parameters": {"type": "object", "properties": {"prompt": {"type": "string"}}}}
                tool = {"tool_id": "corporate_document_delegation", "callable": getattr(other, name), "spec": spec}
                metadata = {"tools": {name: tool}}
                request = SimpleNamespace(state=SimpleNamespace(metadata=metadata))
                body = {"messages": [], "tools": [{"type": "function", "function": spec}]}
                rejected = await issuer.native_anonymizer_permissions(body, metadata, request, None, CHAT)
                self.assertEqual(rejected["operations"], {})
                async def native_guard():
                    return "guarded"
                native_guard._office_guard_original = getattr(owner, name)
                tool["callable"] = native_guard
                accepted = await issuer.native_anonymizer_permissions(body, metadata, request, None, CHAT)
                self.assertEqual(accepted["operations"][name]["operation"], "delegate")

    async def test_office_classification_checks_actual_file_bytes_and_native_owner(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "masked.docx"
            path.write_bytes(b"actual masked source bytes")
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            binding = protocol.office_artifact_binding(SECRET, actor_id=USER, root_chat_id=ROOT_CHAT,
                file_id=CHAT, sha256=digest, format="docx", stage="masked")
            record = SimpleNamespace(user_id=USER, path=str(path), meta={"owui_anonymizer_office": binding})
            files = ModuleType("open_webui.models.files")
            files.Files = SimpleNamespace(get_file_by_id=AsyncMock(return_value=record))
            storage = ModuleType("open_webui.storage.provider")
            storage.Storage = SimpleNamespace(get_file=lambda source: source)
            with patch.dict(sys.modules, {"employee_budget_provenance": protocol,
                    "open_webui.models.files": files, "open_webui.storage.provider": storage}):
                _, actual, classified = await issuer._office_file(CHAT, SimpleNamespace(id=USER), ROOT_CHAT, SECRET)
                self.assertEqual((actual, classified["stage"]), (digest, "masked"))
                for principal, root in ((SimpleNamespace(id=OTHER), ROOT_CHAT), (SimpleNamespace(id=USER), ANSWER)):
                    with self.subTest(actor=principal.id, root=root), self.assertRaises(ValueError):
                        await issuer._office_file(CHAT, principal, root, SECRET)
                for field, value in (("stage", "masked"), ("stage", "approved_baseline"), ("sha256", digest)):
                    record.meta["owui_anonymizer_office"] = {"stage": "masked", "file_id": CHAT, field: value}
                    with self.subTest(forged_field=field, forged_value=value), self.assertRaises(ValueError):
                        await issuer._office_file(CHAT, SimpleNamespace(id=USER), ROOT_CHAT, SECRET)
                record.meta["owui_anonymizer_office"] = binding
                path.write_bytes(b"changed actual source bytes")
                with self.assertRaises(protocol.ProtocolError):
                    await issuer._office_file(CHAT, SimpleNamespace(id=USER), ROOT_CHAT, SECRET)
                record.meta["owui_anonymizer_office"] = {**binding, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
                with self.assertRaises(protocol.ProtocolError):
                    await issuer._office_file(CHAT, SimpleNamespace(id=USER), ROOT_CHAT, SECRET)

    async def test_shadowed_name_is_not_builtin_and_only_structured_search_urls_are_admitted(self):
        address = "https://example.org/company/Иванов?source=search"
        async def search_web(query, count=None):
            return json.dumps([{"link": address, "snippet": "https://untrusted.example/model-url"}])
        async def fetch_url(url):
            return "page"
        async def shadow(query):
            return "custom tool"
        builtin = SimpleNamespace(search_web=search_web, fetch_url=fetch_url)
        parent = ModuleType("open_webui.tools")
        parent.builtin = builtin
        metadata = {"tools": {}}
        request = SimpleNamespace(state=SimpleNamespace(metadata=metadata))
        schema = {"name": "search_web", "parameters": {"type": "object", "properties": {"query": {"type": "string"}}}}
        body = {"messages": [{"role": "user", "content": "Find a company"}],
                "tools": [{"type": "function", "function": schema}]}
        tool = {"tool_id": "builtin:search_web", "type": "builtin", "callable": search_web, "spec": schema}
        metadata["tools"]["search_web"] = tool
        with patch.dict(sys.modules, native_builtin_modules(parent,
                {search_web: schema, shadow: {**schema, "name": "shadow"}})):
            admitted = await issuer.native_anonymizer_permissions(body, metadata, request, None, CHAT)
            self.assertEqual(admitted["operations"]["search_web"]["operation"], "research_search")
            self.assertEqual(admitted["url_hashes"], [])
            await tool["callable"](query="person")
            next_round = await issuer.native_anonymizer_permissions(body, metadata, request, None, CHAT)
            self.assertEqual(next_round["url_hashes"], [])  # Whole native result is signed, not another URL list.
            tool["callable"] = shadow
            rejected = await issuer.native_anonymizer_permissions(body, metadata, request, None, CHAT)
            self.assertEqual(rejected["operations"], {})

    async def test_unresolved_saved_file_url_has_no_original_image_hash_or_notice(self):
        address = "/api/v1/files/" + OTHER + "/content"
        records = {"user": {"role": "user", "content": "Inspect", "files": [{"type": "image", "url": address}]}}
        chats = ModuleType("open_webui.models.chats")
        chats.Chats = SimpleNamespace(get_chat_by_id_and_user_id=AsyncMock(
            return_value=SimpleNamespace(chat={"history": {"messages": records}})))
        tools = ModuleType("open_webui.tools")
        tools.builtin = SimpleNamespace()
        for returned_none in (True, False):
            with self.subTest(native_failure_returns_none=returned_none):
                middleware = ModuleType("open_webui.utils.middleware")
                middleware.convert_url_images_to_base64 = AsyncMock(
                    side_effect=lambda body, **_: None if returned_none else body)
                metadata = {"tools": {}}
                request = SimpleNamespace(state=SimpleNamespace(metadata=metadata))
                body = {"messages": [{"role": "user", "content": [{"type": "image_url", "image_url": {"url": address}}]}]}
                notice = AsyncMock()
                with patch.dict(sys.modules, {"employee_budget_provenance": protocol, "open_webui.tools": tools,
                        "open_webui.models.chats": chats, "open_webui.utils.middleware": middleware}):
                    context = await issuer.native_anonymizer_permissions(body, metadata, request,
                        SimpleNamespace(id=USER, role="user"), CHAT, event_emitter=notice)
                self.assertEqual(context["images"]["user_original_sha256"], [])
                self.assertEqual(request.state._corp_anonymizer_user_images, set())
                self.assertEqual(body["messages"][0]["content"][0]["image_url"]["url"], address)
                notice.assert_not_awaited()
                self.assertFalse(getattr(request.state, "_corp_anonymizer_image_notice", False))

    async def test_resolved_owned_image_keeps_exact_uri_hash_cache_and_single_notice(self):
        address = "/api/v1/files/" + ANSWER + "/content"
        # Opaque native-loader output: the issuer neither decodes nor processes pixels.
        original = "data:image/png;base64,bmF0aXZl"
        records = {"user": {"role": "user", "content": "Inspect", "files": [{"type": "image", "url": address}]}}
        chats = ModuleType("open_webui.models.chats")
        chats.Chats = SimpleNamespace(get_chat_by_id_and_user_id=AsyncMock(
            return_value=SimpleNamespace(chat={"history": {"messages": records}})))
        middleware, tools = ModuleType("open_webui.utils.middleware"), ModuleType("open_webui.tools")
        tools.builtin = SimpleNamespace()
        async def loaded(body, *, user):
            self.assertEqual(user.id, USER)
            self.assertEqual(body["messages"][0]["content"][0]["image_url"]["url"], address)
            body["messages"][0]["content"][0]["image_url"]["url"] = original
            return body
        middleware.convert_url_images_to_base64 = AsyncMock(side_effect=loaded)
        metadata = {"tools": {}}
        request = SimpleNamespace(state=SimpleNamespace(metadata=metadata))
        body = {"messages": [{"role": "user", "content": [{"type": "image_url", "image_url": {"url": original}}]}]}
        notice = AsyncMock()
        with patch.dict(sys.modules, {"employee_budget_provenance": protocol, "open_webui.tools": tools,
                "open_webui.models.chats": chats, "open_webui.utils.middleware": middleware}):
            context = await issuer.native_anonymizer_permissions(body, metadata, request,
                SimpleNamespace(id=USER, role="user"), CHAT, event_emitter=notice)
            repeated = await issuer.native_anonymizer_permissions(body, metadata, request,
                SimpleNamespace(id=USER, role="user"), CHAT, event_emitter=notice)
        expected = hashlib.sha256(original.encode("utf-8")).hexdigest()
        self.assertEqual(context["images"]["user_original_sha256"], [expected])
        self.assertEqual(repeated["images"]["user_original_sha256"], [expected])
        middleware.convert_url_images_to_base64.assert_awaited_once()
        notice.assert_awaited_once()
        self.assertEqual(notice.await_args.args[0]["data"]["action"], "anonymizer_image_disclosure")
        self.assertIs(notice.await_args.args[0]["data"]["hidden"], False)
        self.assertEqual(body["messages"][0]["content"][0]["image_url"]["url"], original)

    async def test_prepared_user_role_does_not_turn_tool_preview_into_original_image(self):
        original = "data:image/png;base64,USER"
        office = "data:image/png;base64,OFFICE"
        records = {"user": {"role": "user", "content": "Inspect", "files": [{"type": "image", "url": original}]},
                   "tool": {"role": "assistant", "files": [{"type": "image", "url": office}]},
                   "native_report": {"role": "user", "files": [{"type": "image", "url": office}],
                                     "meta": {"internal": True, "type": "subagent"}}}
        chats = ModuleType("open_webui.models.chats")
        chats.Chats = SimpleNamespace(get_chat_by_id_and_user_id=AsyncMock(
            return_value=SimpleNamespace(chat={"history": {"messages": records}})))
        middleware = ModuleType("open_webui.utils.middleware")
        middleware.convert_url_images_to_base64 = AsyncMock(side_effect=lambda body, **_: body)
        request = SimpleNamespace(state=SimpleNamespace())
        body = {"messages": [{"role": "user", "content": [{"type": "image_url", "image_url": {"url": original}},
                    {"type": "image_url", "image_url": {"url": office}}]}]}
        with patch.dict(sys.modules, {"open_webui.models.chats": chats, "open_webui.utils.middleware": middleware}):
            actual = await issuer.native_user_image_hashes(body, request, SimpleNamespace(id=USER), CHAT)
        self.assertEqual(actual, [hashlib.sha256(original.encode()).hexdigest()])


if __name__ == "__main__":
    unittest.main()

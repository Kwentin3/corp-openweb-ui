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

from test_provenance import protocol, auth, SECRET, USER, OTHER, CHAT, ANSWER, ROOT_CHAT, ROOT_ANSWER, MODEL


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


issuer = load("employee_budget_anonymizer_native", Path(__file__).parents[1] / "anonymizer_native.py")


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
        self.advertised = {"native_tool": {"type": "function", "function": copy.deepcopy(self.spec)}}
        base, utils = ModuleType("open_webui"), ModuleType("open_webui.utils")
        base.utils, utils.tools = utils, self.native
        self.modules = {"open_webui": base, "open_webui.utils": utils,
                        "open_webui.utils.tools": self.native, "employee_budget_provenance": protocol}

    def roles(self, tool=None, advertised=None, request=None, user=None):
        with patch.dict(sys.modules, self.modules):
            return issuer._native_schema_roles({"native_tool": tool or self.tool},
                advertised or self.advertised, request or self.request, user or self.user, self.metadata)

    def test_native_forwarded_aliases_only_and_no_mutable_role_schema_executor_bypass(self):
        expected = {"native_tool": {"schema_digest": protocol.tool_schema_digest(self.spec),
                                   "properties": ["X-Native-Chat", "X-Native-Message"], "name": True}}
        name_only = {"native_tool": {key: value for key, value in expected["native_tool"].items() if key != "properties"}}
        self.assertEqual(self.roles(), expected)
        self.assertEqual(self.roles(user=SimpleNamespace(id=USER)), expected)
        self.assertEqual(self.roles(user=SimpleNamespace(id=OTHER)), {})
        self.native.ENABLE_FORWARD_USER_INFO_HEADERS = False
        self.assertEqual(self.roles(), name_only)
        self.native.ENABLE_FORWARD_USER_INFO_HEADERS = True
        self.assertEqual(self.roles(request=SimpleNamespace()), {})
        async def fake(**kwargs):
            return kwargs
        fake.__module__ = self.function.__module__
        fake.__qualname__ = self.function.__qualname__
        self.assertEqual(self.roles(tool=self.tool | {"callable": fake}), {})
        self.assertEqual(self.roles(tool=self.tool | {"direct": True}), {})
        changed = copy.deepcopy(self.advertised)
        changed["native_tool"]["function"]["parameters"]["properties"]["X-Native-Chat"]["description"] = "changed"
        self.assertEqual(self.roles(advertised=changed), {})
        # The flattened schema is unchanged, so digest equality alone cannot
        # establish header origin. Actual OpenAPI location still controls it.
        for item in self.openapi["paths"]["/run"]["post"]["parameters"]:
            if item["name"].startswith("X-Native-"):
                item["in"] = "query"
        self.assertEqual(self.roles(), name_only)

    def office_request_copy(self):
        from starlette.requests import Request
        from starlette.datastructures import State
        self.request = Request({"type": "http", "method": "POST",
            "path": "/api/chat/completions", "headers": [(b"authorization", b"Bearer synthetic")],
            "app": object(), "state": {"metadata": self.metadata}})
        self.function = self.native.get_tools(self.request, self.user, copy.deepcopy(self.metadata),
            self.server, "native_tool", "officecli", self.connection)
        self.tool["callable"] = self.function
        # The stock isolate_request_state algorithm: independent per-call state
        # over the original ASGI scope/transport, not a second HTTP request.
        isolated = copy.copy(self.request)
        state = dict(self.request.scope["state"])
        state["metadata"] = copy.deepcopy(self.metadata)
        isolated.scope = {**self.request.scope, "state": state}
        isolated._state = State(state)
        return isolated

    def test_stock_request_state_copy_keeps_exact_native_office_claim(self):
        isolated = self.office_request_copy()
        digest = hashlib.sha256(json.dumps(self.openapi, ensure_ascii=False, sort_keys=True,
            separators=(",", ":"), allow_nan=False).encode()).hexdigest()
        with patch.object(issuer, "PUBLIC_OFFICE_OPENAPI_SHA256", digest):
            original = self.roles()
            self.assertTrue(original["native_tool"]["public_schema"])
            self.assertIsNot(isolated, self.request)
            self.assertIsNot(isolated.scope["state"], self.request.scope["state"])
            self.assertEqual(self.roles(request=isolated), original)

    def test_request_copy_never_grants_foreign_asgi_scope_or_transport(self):
        isolated = self.office_request_copy()
        # Equal IDs/app/header contents do not prove the same ASGI request.
        for field, value in (("headers", list(self.request.scope["headers"])),
                             ("app", object()), ("path", "/foreign")):
            foreign = copy.copy(isolated)
            foreign.scope = {**isolated.scope, field: value}
            with self.subTest(field=field):
                self.assertEqual(self.roles(request=foreign), {})
        foreign = copy.copy(isolated)
        foreign._receive = lambda: None
        self.assertEqual(self.roles(request=foreign), {})
        foreign = copy.copy(isolated)
        foreign.scope = {**isolated.scope, "foreign": True}
        self.assertEqual(self.roles(request=foreign), {})

    def test_request_copy_keeps_actor_chat_code_and_schema_denials(self):
        isolated = self.office_request_copy()
        self.assertTrue(self.roles(request=isolated))
        self.assertEqual(self.roles(request=isolated, user=SimpleNamespace(id=OTHER)), {})
        self.metadata["chat_id"] = "foreign-chat"
        self.assertEqual(self.roles(request=isolated), {})
        self.metadata["chat_id"] = CHAT
        self.metadata["message_id"] = "foreign-message"
        self.assertEqual(self.roles(request=isolated), {})
        self.metadata["message_id"] = ANSWER
        changed = copy.deepcopy(self.advertised)
        changed["native_tool"]["function"]["description"] = "changed"
        changed_tool = self.tool | {"spec": copy.deepcopy(changed["native_tool"]["function"])}
        self.assertEqual(self.roles(request=isolated, tool=changed_tool, advertised=changed), {})
        async def fake(**kwargs):
            return kwargs
        fake.__module__, fake.__qualname__ = self.function.__module__, self.function.__qualname__
        self.assertEqual(self.roles(request=isolated, tool=self.tool | {"callable": fake}), {})

    def test_dispatch_name_requires_native_owner_and_original_canonical_schema(self):
        expected = {"native_tool": {"schema_digest": protocol.tool_schema_digest(self.spec),
                                   "properties": ["X-Native-Chat", "X-Native-Message"], "name": True}}
        self.assertEqual(self.roles(), expected)
        # Both mutable schema copies and their recomputed digest can agree,
        # while the actual native OpenAPI operation still owns another name.
        foreign = copy.deepcopy(self.advertised["native_tool"])
        foreign["function"]["name"] = "Private Company"
        tool = {**self.tool, "spec": copy.deepcopy(foreign["function"])}
        with patch.dict(sys.modules, self.modules):
            self.assertEqual(issuer._native_schema_roles({"Private Company": tool},
                {"Private Company": foreign}, self.request, self.user, self.metadata), {})

    def test_foreign_external_with_correct_native_closure_and_hash_has_no_public_name(self):
        server = {"id": "foreign", "openapi": copy.deepcopy(self.openapi)}
        function = self.native.get_tools(self.request, self.user, self.metadata,
            server, "native_tool", "foreign")
        tool = self.tool | {"tool_id": "server:foreign", "callable": function}
        roles = self.roles(tool=tool)
        self.assertEqual(roles["native_tool"]["schema_digest"], protocol.tool_schema_digest(self.spec))
        self.assertNotIn("name", roles["native_tool"])
        # Its two native forwarded headers still have their separate protocol
        # role; that does not make the foreign dispatch name public.
        self.assertEqual(roles["native_tool"]["properties"], ["X-Native-Chat", "X-Native-Message"])
        self.native.ENABLE_FORWARD_USER_INFO_HEADERS = False
        self.assertEqual(self.roles(tool=tool), {})

    def test_builtin_dispatch_name_is_bound_to_real_function_object_and_native_spec(self):
        builtin = ModuleType("open_webui.tools.builtin")
        def native_tool(**kwargs):
            return kwargs
        builtin.native_tool = native_tool
        self.modules["open_webui.tools.builtin"] = builtin
        self.native.get_builtin_tool_spec = lambda function: copy.deepcopy(self.spec)
        tool = {"type": "builtin", "tool_id": "builtin:native_tool",
                "spec": copy.deepcopy(self.spec), "callable": native_tool}
        expected = {"native_tool": {"schema_digest": protocol.tool_schema_digest(self.spec), "name": True}}
        self.assertEqual(self.roles(tool=tool), expected)
        def foreign(**kwargs):
            return kwargs
        foreign.__name__, foreign.__module__ = native_tool.__name__, builtin.__name__
        self.assertEqual(self.roles(tool=tool | {"callable": foreign}), {})
        changed = copy.deepcopy(self.advertised)
        changed["native_tool"]["function"]["description"] = "changed"
        self.assertEqual(self.roles(tool=tool, advertised=changed), {})

    def test_builtin_public_documentation_requires_qualified_source_and_exact_native_spec(self):
        builtin = ModuleType("open_webui.tools.builtin")
        def native_tool(**kwargs):
            return kwargs
        builtin.native_tool = native_tool
        self.modules["open_webui.tools.builtin"] = builtin
        self.native.get_builtin_tool_spec = lambda function: copy.deepcopy(self.spec)
        tool = {"type": "builtin", "tool_id": "builtin:native_tool",
                "spec": copy.deepcopy(self.spec), "callable": native_tool}
        with TemporaryDirectory() as directory:
            source = Path(directory) / "builtin.py"
            source.write_bytes(b"qualified public source")
            builtin.__file__ = str(source)
            with patch.object(issuer, "PUBLIC_BUILTIN_SOURCE_SHA256", hashlib.sha256(source.read_bytes()).hexdigest()):
                self.assertTrue(self.roles(tool=tool)["native_tool"]["public_schema"])
                changed = copy.deepcopy(self.advertised)
                changed["native_tool"]["function"]["description"] = "Private Company"
                changed_tool = tool | {"spec": copy.deepcopy(changed["native_tool"]["function"])}
                # Real artifact and caller digest may agree; the native owner
                # still has the original spec, so no permission is issued.
                protocol.tool_schema_digest(changed["native_tool"])
                self.assertEqual(self.roles(tool=changed_tool, advertised=changed), {})
                source.write_bytes(b"changed source with Private Company")
                self.assertNotIn("public_schema", self.roles(tool=tool)["native_tool"])
            self.assertNotIn("public_schema", self.roles(tool=tool)["native_tool"])

    def test_office_public_documentation_requires_accepted_owner_release_even_after_caller_rehash(self):
        def canonical(source):
            return hashlib.sha256(json.dumps(source, ensure_ascii=False, sort_keys=True,
                separators=(",", ":"), allow_nan=False).encode("utf-8")).hexdigest()
        self.native.convert_openapi_to_tool_payload = lambda source: [copy.deepcopy(self.spec) | {
            "description": source["paths"]["/run"]["post"].get("description", "")}]
        with patch.object(issuer, "PUBLIC_OFFICE_OPENAPI_SHA256", canonical(self.openapi)):
            self.assertTrue(self.roles()["native_tool"]["public_schema"])
            server = {"id": "foreign", "openapi": copy.deepcopy(self.openapi)}
            function = self.native.get_tools(self.request, self.user, self.metadata,
                server, "native_tool", "foreign")
            foreign = self.tool | {"tool_id": "server:foreign", "callable": function}
            self.assertNotIn("public_schema", self.roles(tool=foreign)["native_tool"])
            # Change the owner's real artifact and both caller copies. A new
            # self-consistent digest does not approve a new release's content.
            self.openapi["paths"]["/run"]["post"]["description"] = "Private Company"
            changed = copy.deepcopy(self.advertised)
            changed["native_tool"]["function"]["description"] = "Private Company"
            changed_tool = self.tool | {"spec": copy.deepcopy(changed["native_tool"]["function"])}
            self.assertEqual(protocol.tool_schema_digest(changed["native_tool"]),
                             protocol.tool_schema_digest(changed_tool["spec"]))
            role = self.roles(tool=changed_tool, advertised=changed)["native_tool"]
            self.assertTrue(role["name"])
            self.assertNotIn("public_schema", role)

    def test_office_native_display_info_edit_does_not_change_approved_operation(self):
        digest = hashlib.sha256(json.dumps(self.openapi, ensure_ascii=False, sort_keys=True,
            separators=(",", ":"), allow_nan=False).encode("utf-8")).hexdigest()
        # Actual get_tool_servers_data changes only this loaded display info;
        # Config connection.spec still owns the accepted immutable raw release.
        self.openapi["info"] = {"title": "Configured display name", "description": "Private display metadata"}
        with patch.object(issuer, "PUBLIC_OFFICE_OPENAPI_SHA256", digest):
            self.assertTrue(self.roles()["native_tool"]["public_schema"])
            for raw in ("{broken", json.dumps(self.openapi, ensure_ascii=False)):
                self.connection["spec"] = raw
                self.assertNotIn("public_schema", self.roles()["native_tool"])

    def test_office_url_schema_uses_native_loaded_operation(self):
        self.connection.clear()
        self.connection.update({"spec_type": "url", "url": "http://officecli:8080"})
        role = self.roles()["native_tool"]
        self.assertTrue(role["public_schema"])
        self.assertTrue(role["name"])
        foreign = self.tool | {"tool_id": "server:foreign"}
        self.assertNotIn("public_schema", self.roles(tool=foreign)["native_tool"])

    def test_office_changed_raw_release_never_qualifies_an_unchanged_loaded_operation(self):
        digest = hashlib.sha256(json.dumps(self.openapi, ensure_ascii=False, sort_keys=True,
            separators=(",", ":"), allow_nan=False).encode("utf-8")).hexdigest()
        changed = copy.deepcopy(self.openapi)
        changed["paths"]["/run"]["post"]["description"] = "Private Company"
        self.connection["spec"] = json.dumps(changed, ensure_ascii=False)
        with patch.object(issuer, "PUBLIC_OFFICE_OPENAPI_SHA256", digest):
            self.assertNotIn("public_schema", self.roles()["native_tool"])

    def native_office_scope(self, variant=None):
        source = Path(os.environ.get("GOAL623_NATIVE_TOOLS_SOURCE", ""))
        document = Path(os.environ.get("GOAL623_OFFICE_OPENAPI_SOURCE", ""))
        before = Path(os.environ.get("GOAL623_SCHEMA_ROLE_BASELINE", ""))
        if not all(path.is_file() for path in (source, document, before)):
            self.skipTest("Pinned native converter, actual Office OpenAPI and prior issuer sources required")
        self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(),
            "7f1ab18422adbd1443bbb47bcc9f25433503cd0e91d7f0ee7d212bf1e4022f1b")
        self.assertEqual(hashlib.sha256(before.read_bytes()).hexdigest(),
            "d46ecf587ce0678fdae795ea4b552901c3354ec700a535288c21109bbbc4e935")
        tree = ast.parse(source.read_bytes())
        names = {"clean_properties", "clean_openai_tool_schema", "resolve_schema", "convert_openapi_to_tool_payload"}
        nodes = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in names]
        nodes += [node for node in tree.body if isinstance(node, ast.Assign)
                  and any(isinstance(target, ast.Name) and target.id == "OPENAPI_HTTP_METHODS" for target in node.targets)]
        namespace = {"copy": copy}
        exec(compile(ast.Module(body=nodes, type_ignores=[]), str(source), "exec"), namespace)
        for name in (*names, "OPENAPI_HTTP_METHODS"):
            setattr(self.native, name, namespace[name])
        raw = document.read_text(encoding="utf-8")
        original = json.loads(raw)
        self.assertEqual(hashlib.sha256(json.dumps(original, ensure_ascii=False, sort_keys=True,
            separators=(",", ":"), allow_nan=False).encode()).hexdigest(), issuer.PUBLIC_OFFICE_OPENAPI_SHA256)
        server = {"id": "officecli", "openapi": copy.deepcopy(original)}
        connection = {"spec_type": "json", "spec": raw}
        specs = namespace["convert_openapi_to_tool_payload"](server["openapi"])
        specs = [namespace["clean_openai_tool_schema"](spec) for spec in specs]
        self.assertEqual(len(specs), 14)
        self.native.FORWARD_SESSION_INFO_HEADER_CHAT_ID = "X-OpenWebUI-Chat-Id"
        self.native.FORWARD_SESSION_INFO_HEADER_MESSAGE_ID = "X-OpenWebUI-Message-Id"
        resolved, advertised = {}, {}
        for index, spec in enumerate(specs):
            owner, config = server, connection
            if variant == "distinct_owners":
                owner, config = copy.deepcopy(server), copy.deepcopy(connection)
            elif variant == "two_owners" and index >= 7:
                if index == 7:
                    other_server, other_connection = copy.deepcopy(server), copy.deepcopy(connection)
                owner, config = other_server, other_connection
            name = spec["name"]
            resolved[name] = {"type": "external", "tool_id": "server:officecli", "spec": copy.deepcopy(spec),
                "callable": self.native.get_tools(self.request, self.user, self.metadata, owner, name, "officecli", config)}
            advertised[name] = {"type": "function", "function": copy.deepcopy(spec)}
        if variant == "unsupported_raw":
            connection["spec"] = None
        if variant == "unsupported_snapshot":
            class UnsupportedSnapshot:
                def __deepcopy__(self, memo):
                    raise TypeError("Not a reusable JSON snapshot")
            server["openapi"]["info"] = UnsupportedSnapshot()
        if variant in ("loaded_mutation", "raw_mutation", "advertised_mutation"):
            second = specs[1]["name"]
            class ChangedSources(dict):
                def items(inner):
                    for index, item in enumerate(super(ChangedSources, inner).items()):
                        if index == 1:
                            if variant == "raw_mutation":
                                connection["spec"] = "{broken"
                            elif variant == "advertised_mutation":
                                advertised[second]["function"]["description"] = "Changed caller schema"
                            else:
                                for path in server["openapi"]["paths"].values():
                                    for operation in path.values():
                                        if isinstance(operation, dict) and operation.get("operationId") == second:
                                            operation["description"] = "Changed actual loaded source"
                        yield item
            resolved = ChangedSources(resolved)
        return resolved, advertised, namespace["convert_openapi_to_tool_payload"], load("prior_schema_issuer", before)

    def test_actual_office_scope_reuses_native_conversion_with_identical_roles(self):
        counts, results = [], []
        for prior in (True, False):
            resolved, advertised, convert, baseline = self.native_office_scope()
            calls = []
            def observed(source):
                calls.append(id(source))
                return convert(source)
            self.native.convert_openapi_to_tool_payload = observed
            with patch.dict(sys.modules, self.modules):
                results.append((baseline if prior else issuer)._native_schema_roles(
                    resolved, advertised, self.request, self.user, self.metadata))
            counts.append(len(calls))
        self.assertEqual(results[0], results[1])
        self.assertEqual(len(results[1]), 14)
        self.assertTrue(all(role.get("public_schema") is True for role in results[1].values()))
        self.assertEqual(counts, [28, 2])

    def test_actual_office_scope_preserves_source_mutations_and_uncached_fallback(self):
        for variant, expected in (("two_owners", 4), ("distinct_owners", 28),
                                  ("loaded_mutation", 3), ("raw_mutation", 3),
                                  ("advertised_mutation", 2), ("unsupported_raw", 14),
                                  ("unsupported_snapshot", 15)):
            with self.subTest(variant=variant):
                results, counts = [], []
                for prior in (True, False):
                    resolved, advertised, convert, baseline = self.native_office_scope(variant)
                    calls = []
                    def observed(source):
                        calls.append(id(source))
                        return convert(source)
                    self.native.convert_openapi_to_tool_payload = observed
                    with patch.dict(sys.modules, self.modules):
                        results.append((baseline if prior else issuer)._native_schema_roles(
                            resolved, advertised, self.request, self.user, self.metadata))
                    counts.append(len(calls))
                self.assertEqual(results[0], results[1])
                self.assertEqual(counts[1], expected)
                if variant in ("loaded_mutation", "advertised_mutation"):
                    self.assertEqual(len(results[1]), 13)
                else:
                    self.assertEqual(len(results[1]), 14)
                if variant in ("unsupported_raw", "raw_mutation"):
                    self.assertEqual(sum(bool(role.get("public_schema")) for role in results[1].values()),
                                     1 if variant == "raw_mutation" else 0)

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

    def test_research_url_bound_uses_body_proof_with_existing_64k_decoder_limit(self):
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
            protocol.decode_call("x" * 65537, SECRET, user_id=USER, model=MODEL)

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
    async def test_overflow_keeps_native_fetch_content_then_stops_model_continuation(self):
        async def fetch_url(url):
            return "native"
        tools = ModuleType("open_webui.tools")
        tools.builtin = SimpleNamespace(search_web=lambda: None, fetch_url=fetch_url)
        spec = {"name": "fetch_url", "parameters": {"type": "object"}}
        metadata = {"tools": {"fetch_url": {"tool_id": "builtin:fetch_url", "type": "builtin", "callable": fetch_url, "spec": spec}}}
        request = SimpleNamespace(state=SimpleNamespace(metadata=metadata))
        body = {"messages": [], "tools": [{"type": "function", "function": spec}]}
        content = {"content": "FULL native page text", "links": ["https://example.org/" + str(n) for n in range(513)],
                   "link_discovery_error": "too many links"}
        with patch.dict(sys.modules, {"employee_budget_provenance": protocol, "open_webui.tools": tools}), \
                patch.object(issuer, "native_fetch_with_links", AsyncMock(return_value=content)):
            await issuer.native_anonymizer_permissions(body, metadata, request, None, CHAT)
            result = await metadata["tools"]["fetch_url"]["callable"](url="https://example.org/")
            self.assertEqual(json.loads(result)["content"], "FULL native page text")
            with self.assertRaisesRegex(ValueError, "native tool content is retained"):
                await issuer.native_anonymizer_permissions(body, metadata, request, None, CHAT)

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

    def test_cached_omission_shape_does_not_reuse_the_old_office_contract(self):
        command = {"command": "raw-set", "part": "/document",
            "xpath": "/w:document/w:body/w:tbl[1]/w:tr/w:tc[2]/w:p/w:r[5]/w:t",
            "action": "replace", "xml": '<w:t xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xml:space="preserve">masked text</w:t>'}
        self.assertTrue(issuer._cached_word_replacements({"commands": [command]}))
        self.assertNotEqual(issuer.PUBLIC_OFFICE_OPENAPI_SHA256,
            "9eaa3e7b4df0ce91da2a146ba38d5d93a85ded8c38312dfecddb29badb28956d")
        for change in ({"part": "/header1"}, {"xpath": "//w:t"},
                       {"xml": '<w:t xmlns:w="urn:foreign" xml:space="preserve">masked text</w:t>'}):
            self.assertFalse(issuer._cached_word_replacements({"commands": [command | change]}))

    async def test_cached_raw_apply_requires_qualified_contract_and_exact_source_snapshot(self):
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
        source = AsyncMock(return_value=(None, "a" * 64, {
            "stage": "approved_baseline", "format": "docx", "file_id": CHAT, "sha256": "a" * 64}))
        classification = AsyncMock()
        command = {"command": "raw-set", "part": "/document",
            "xpath": "/w:document/w:body/w:p[1]/w:r[4]/w:t", "action": "replace",
            "xml": '<w:t xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xml:space="preserve">[[PER:B:AAAAAAAAAAAAA]]</w:t>'}
        params = {"file_id": CHAT, "expected_source_sha256": "a" * 64, "commands": [command]}
        role = {"apply_office_batch": {"public_schema": False}}
        with patch.dict(sys.modules, {"employee_budget_provenance": protocol, "open_webui.models.chats": chats}), \
                patch.object(issuer, "_office_file", source), patch.object(issuer, "_classify_office_file", classification), \
                patch.object(issuer, "_native_schema_roles", return_value=role):
            await issuer._office_permissions({}, metadata, request, SimpleNamespace(id=USER), ROOT_CHAT,
                SECRET, {"apply_office_batch": spec})
            execute = metadata["tools"]["apply_office_batch"]["callable"]
            # Caller pictures cannot replace a qualified native producer.
            unqualified = await execute(**params, public_schema=True)
            self.assertNotIn("anonymizer_stage", unqualified[0])
            classification.assert_not_awaited()
            role["apply_office_batch"]["public_schema"] = True
            for digest in (None, "c" * 64):
                kwargs = {key: value for key, value in params.items() if key != "expected_source_sha256"}
                if digest is not None:
                    kwargs["expected_source_sha256"] = digest
                wrong = await execute(**kwargs)
                self.assertNotIn("anonymizer_stage", wrong[0])
                classification.assert_not_awaited()
            allowed = await execute(**params)
            self.assertEqual(allowed[0]["anonymizer_stage"], "masked_with_approved_baseline")
            self.assertEqual(classification.await_args.kwargs["baseline"], {"file_id": CHAT, "sha256": "a" * 64})
            classification.reset_mock()
            for change in ({"part": "/header1"}, {"xpath": "//w:t"},
                           {"xml": '<w:t xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xml:space="preserve"><w:r/></w:t>'}):
                wrong = await execute(**{**params, "commands": [{**command, **change}]})
                self.assertNotIn("anonymizer_stage", wrong[0])
                classification.assert_not_awaited()
            source.return_value = (None, "a" * 64, {"stage": "final", "format": "docx", "sha256": "a" * 64})
            wrong = await execute(**params)
            self.assertNotIn("anonymizer_stage", wrong[0])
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
                   "tool": {"role": "assistant", "content": hidden}}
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

    async def test_child_attachment_is_discovered_in_the_next_parent_round(self):
        records = {}
        chats = ModuleType("open_webui.models.chats")
        chats.Chats = SimpleNamespace(get_chat_by_id_and_user_id=AsyncMock(
            side_effect=lambda *args: SimpleNamespace(chat={"history": {"messages": records}})))
        spec = {"name": "apply_office_batch", "parameters": {"type": "object"}}
        async def native_external(**kwargs):
            return {}
        native_external.__module__ = "open_webui.utils.tools"
        tool = {"tool_id": "server:officecli", "type": "external", "callable": native_external, "spec": spec}
        metadata = {"tools": {"apply_office_batch": tool}}
        request = SimpleNamespace(state=SimpleNamespace())
        digest = "a" * 64
        classified = AsyncMock(return_value=(None, digest, {"stage": "masked", "format": "docx", "sha256": digest}))
        with patch.dict(sys.modules, {"employee_budget_provenance": protocol, "open_webui.models.chats": chats}), \
                patch.object(issuer, "_office_file", classified):
            first = await issuer._office_permissions({}, metadata, request, SimpleNamespace(id=USER), ROOT_CHAT,
                SECRET, {"apply_office_batch": spec})
            self.assertEqual(first["apply_office_batch"]["files"], {})
            records["child"] = {"role": "assistant", "files": [{"id": CHAT}]}
            second = await issuer._office_permissions({}, metadata, request, SimpleNamespace(id=USER), ROOT_CHAT,
                SECRET, {"apply_office_batch": spec})
            self.assertEqual(second["apply_office_batch"]["files"], {CHAT: digest})
            classified.assert_awaited_once_with(CHAT, SimpleNamespace(id=USER), ROOT_CHAT, SECRET)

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
        with patch.dict(sys.modules, {"employee_budget_provenance": protocol, "open_webui.tools": parent}):
            admitted = await issuer.native_anonymizer_permissions(body, metadata, request, None, CHAT)
            self.assertEqual(admitted["operations"]["search_web"]["operation"], "research_search")
            self.assertEqual(admitted["url_hashes"], [])
            await tool["callable"](query="person")
            next_round = await issuer.native_anonymizer_permissions(body, metadata, request, None, CHAT)
            self.assertEqual(next_round["url_hashes"], [hashlib.sha256(address.encode()).hexdigest()])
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
                   "tool": {"role": "assistant", "files": [{"type": "image", "url": office}]}}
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

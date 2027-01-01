"""Release callback contracts at the CustomLogger boundary, without a LiteLLM runtime."""

import asyncio
from copy import deepcopy
from enum import Enum
import importlib.util
import os
from pathlib import Path
import sys
from types import ModuleType
import unittest
from unittest.mock import patch


class CallTypes(Enum):
    aresponses = "aresponses"
    responses = "responses"
    acompletion = "acompletion"


class BadRequestError(Exception):
    def __init__(self, *, message, model, llm_provider):
        super().__init__(message)
        self.model = model
        self.llm_provider = llm_provider


TARGET = "https://api.openai.com/v1"
DEPLOYMENT = "openai/fixture"
FLAG = "owui_responses_call_ids_v1"
SOURCE_ID = "fixture-deployment"
FIRST = "call_ob11bin_A__thought__" + "A" * 141
SECOND = "call_ob11bin_B__thought__" + "B" * 141
NATIVE = "call_native_result"


def pair(call_id):
    return [
        {"type": "function_call", "id": "fc_keep", "call_id": call_id, "name": "render", "arguments": "{}"},
        {"type": "function_call_output", "call_id": call_id,
         "output": [{"type": "input_text", "text": "keep"}, {"type": "input_image", "image_url": "data:image/png;base64,AA=="}]},
    ]


def request(items):
    descriptor = {"id": SOURCE_ID, "mode": "responses", FLAG: True}
    return {
        "model": DEPLOYMENT, "api_base": TARGET, "model_info": descriptor, "input": items,
        "metadata": {"provider": "unchanged"},
        "litellm_metadata": {
            "model_info": descriptor, "deployment": DEPLOYMENT, "api_base": TARGET,
            "spend_logs_metadata": {"owui_budget": {"category": "personal"}},
        },
    }


class ResponsesCallIdsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        external = {}
        for name, values in {
            "litellm": {"BadRequestError": BadRequestError},
            "litellm.integrations.custom_logger": {"CustomLogger": type("CustomLogger", (), {})},
            "litellm.litellm_core_utils.prompt_templates.factory": {"THOUGHT_SIGNATURE_SEPARATOR": "__thought__"},
            "litellm.types.utils": {"CallTypes": CallTypes},
        }.items():
            module = ModuleType(name)
            module.__dict__.update(values)
            external[name] = module
        path = Path(__file__).resolve().parents[1] / "responses_call_ids_v1.py"
        spec = importlib.util.spec_from_file_location("responses_call_ids_v1_under_test", path)
        cls.adapter = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, external):
            spec.loader.exec_module(cls.adapter)

    def run_hook(self, data, call_type=CallTypes.aresponses, mode="off", release="1.105.1"):
        with patch.dict(os.environ, {}, clear=True), patch.object(self.adapter, "version", return_value=release):
            if mode is not None:
                os.environ["OWUI_ANONYMIZER_MODE"] = mode
            return asyncio.run(self.adapter.handler.async_pre_call_deployment_hook(data, call_type))

    def test_two_pairs_remain_distinct_across_history_and_next_tool_round(self):
        picture = {"type": "message", "role": "user",
                   "content": [{"type": "input_image", "image_url": "data:image/png;base64,CURRENT"}]}
        original = [*pair(FIRST), picture, *pair(SECOND)]
        for suffix in ([], pair(NATIVE)):
            with self.subTest(tool_followup=bool(suffix)):
                data = request(original + suffix)
                before = deepcopy(data)
                outgoing = self.run_hook(data)
                expected = deepcopy(data["input"])
                for offset in (0, 1, 3, 4):
                    expected[offset]["call_id"] = expected[offset]["call_id"].split("__thought__", 1)[0]
                self.assertEqual({**data, "input": expected}, outgoing)
                self.assertEqual(data, before)
                self.assertEqual([len(item["call_id"]) for item in outgoing["input"][:2]], [14, 14])
                self.assertNotEqual(outgoing["input"][0]["call_id"], outgoing["input"][3]["call_id"])
                outgoing["input"][1]["output"][0]["text"] = "consumer mutation"
                self.assertEqual(data, before)
                self.assertIsNone(self.run_hook(outgoing))

    def test_unsigned_and_short_ids_keep_native_behavior(self):
        self.assertIsNone(self.run_hook(request([*pair("x" * 166), *pair("call_x__thought__short")])))
        self.assertIsNone(self.run_hook(request("plain user input")))

    def test_contradictory_or_unsupported_routes_do_not_change_input(self):
        def with_metadata(data, key, value):
            data["litellm_metadata"][key] = value

        cases = {
            "unmarked deployment": lambda data: data["model_info"].pop(FLAG),
            "nonboolean opt-in": lambda data: data["model_info"].update({FLAG: "true"}),
            "different descriptor": lambda data: data.update(model_info={"id": "wrong"}),
            "client credential deployment": lambda data: data["model_info"].update(original_model_id="original"),
            "different native mode": lambda data: data["model_info"].update(mode="chat"),
            "compatible endpoint override": lambda data: data.update(api_base="https://other.invalid/v1"),
            "implicit endpoint": lambda data: with_metadata(data, "api_base", None),
            "Gemini deployment": lambda data: with_metadata(data, "deployment", "gemini/fixture"),
            "LiteLLM Proxy provider": lambda data: data.update(custom_llm_provider="litellm_proxy"),
            "API operation": lambda data: with_metadata(data, "spend_logs_metadata", {"owui_budget": {"category": "api"}}),
            "service operation": lambda data: with_metadata(data, "spend_logs_metadata", {"owui_budget": {"category": "service"}}),
            "untrusted body metadata": lambda data: (
                data["metadata"].update(spend_logs_metadata={"owui_budget": {"category": "personal"}}),
                data["litellm_metadata"].pop("spend_logs_metadata"),
            ),
        }
        for title, change in cases.items():
            with self.subTest(title=title):
                data = request(pair(FIRST))
                change(data)
                before = deepcopy(data)
                self.assertIsNone(self.run_hook(data))
                self.assertEqual(data, before)

        for mode in ("on", None):
            self.assertIsNone(self.run_hook(request(pair(FIRST)), mode=mode, release="1.116.0"))
        for kind in (CallTypes.acompletion, CallTypes.responses, None):
            self.assertIsNone(self.run_hook(request(pair(FIRST)), call_type=kind))

    def test_target_rejects_ambiguous_or_unpaired_ids_without_editing_history(self):
        cases = {
            "same short prefix in separate past turns": [*pair(FIRST), *pair(FIRST[:-1] + "Z")],
            "existing native call": [*pair(FIRST), *pair("call_ob11bin_A")],
            "missing output": pair(FIRST)[:1],
            "missing call": pair(FIRST)[1:],
            "repeated original pair": [*pair(FIRST), *pair(FIRST)],
            "invalid prefix": pair(FIRST.replace("call_ob11bin_A", "bad prefix")),
            "empty suffix": pair("A" * 65 + "__thought__"),
        }
        for reason, items in cases.items():
            with self.subTest(reason=reason):
                data = request(items)
                before = deepcopy(data)
                with self.assertRaises(BadRequestError) as error:
                    self.run_hook(data)
                self.assertNotIn("__thought__", str(error.exception))
                self.assertEqual(data, before)

    def test_previous_response_and_wrong_version_are_rejected_only_for_the_enabled_route(self):
        data = request(pair(FIRST))
        data["previous_response_id"] = "resp_existing"
        with self.assertRaisesRegex(BadRequestError, "stateless replay"):
            self.run_hook(data)
        data["input"] = pair(NATIVE)
        self.assertIsNone(self.run_hook(data))
        with self.assertRaisesRegex(RuntimeError, "exact LiteLLM 1.105.1"):
            self.run_hook(request(pair(FIRST)), release="1.116.0")


if __name__ == "__main__":
    unittest.main()

"""Project complete Gemini-signed call ID pairs for opted-in native Responses deployments."""

from collections import Counter
from copy import deepcopy
from importlib.metadata import version
import os
import re

from litellm import BadRequestError
from litellm.integrations.custom_logger import CustomLogger
from litellm.litellm_core_utils.prompt_templates.factory import THOUGHT_SIGNATURE_SEPARATOR
from litellm.types.utils import CallTypes


REQUIRED_VERSION = "1.105.1"
DEPLOYMENT_FLAG = "owui_responses_call_ids_v1"
PAIR_TYPES = ("function_call", "function_call_output")
SHORT_ID = re.compile(r"[A-Za-z0-9_-]{1,64}")


def _object(value):
    return value if isinstance(value, dict) else {}


def _project_input(items, previous_response_id, model):
    if not isinstance(items, list):
        return None

    ids = [(item.get("type"), item["call_id"]) for item in items
           if isinstance(item, dict) and isinstance(item.get("call_id"), str)]
    pair_counts = Counter((kind, call_id) for kind, call_id in ids if kind in PAIR_TYPES)
    signed_ids = {call_id for _, call_id in pair_counts
                  if len(call_id) > 64 and THOUGHT_SIGNATURE_SEPARATOR in call_id}
    if not signed_ids:
        return None

    def reject(reason):
        raise BadRequestError(
            message=f"Cannot continue this chat on Responses: {reason}.",
            model=model,
            llm_provider="openai",
        )

    if previous_response_id:
        reject("Gemini tool history requires stateless replay")
    if any(pair_counts[kind, call_id] != 1 for kind in PAIR_TYPES for call_id in signed_ids):
        reject("a signed tool call and result are missing or repeated")

    projected = {}
    for call_id in signed_ids:
        prefix, _, signature = call_id.partition(THOUGHT_SIGNATURE_SEPARATOR)
        if not SHORT_ID.fullmatch(prefix) or not signature:
            reject("a signed tool call ID is malformed")
        projected[call_id] = prefix

    unchanged_ids = {call_id for kind, call_id in ids if kind not in PAIR_TYPES or call_id not in projected}
    short_ids = set(projected.values())
    if len(short_ids) != len(projected) or short_ids & unchanged_ids:
        reject("tool call IDs would collide")

    outgoing = deepcopy(items)
    for item in outgoing:
        call_id = item.get("call_id") if isinstance(item, dict) else None
        if isinstance(call_id, str) and call_id in projected and item.get("type") in PAIR_TYPES:
            item["call_id"] = projected[call_id]
    return outgoing


class ResponsesCallIdsV1(CustomLogger):
    async def async_pre_call_deployment_hook(self, kwargs, call_type):
        if call_type != CallTypes.aresponses or os.environ.get("OWUI_ANONYMIZER_MODE") != "off":
            return None

        # The pinned Router stamps this actual deployment after selecting it.
        metadata = _object(kwargs.get("litellm_metadata"))
        info = _object(metadata.get("model_info"))
        if info.get(DEPLOYMENT_FLAG) is not True or info.get("mode") != "responses":
            return None
        deployment_id = info.get("id")
        if (not isinstance(deployment_id, str) or not deployment_id or info.get("original_model_id")
                or deployment_id != _object(kwargs.get("model_info")).get("id")):
            return None

        # Only custom auth's signed personal-chat classification qualifies.
        scope = _object(_object(metadata.get("spend_logs_metadata")).get("owui_budget"))
        if scope.get("category") != "personal":
            return None

        deployment = metadata.get("deployment")
        model = kwargs.get("model")
        api_base = metadata.get("api_base")
        if (not isinstance(deployment, str) or not deployment.startswith("openai/")
                or model not in (deployment, deployment.removeprefix("openai/"))
                or kwargs.get("custom_llm_provider") not in (None, "openai")
                or not isinstance(api_base, str) or not api_base
                or kwargs.get("api_base") != api_base):
            return None

        if version("litellm") != REQUIRED_VERSION:
            raise RuntimeError("Responses call ID projection requires exact LiteLLM 1.105.1")
        outgoing = _project_input(kwargs.get("input"), kwargs.get("previous_response_id"), model)
        return {**kwargs, "input": outgoing} if outgoing is not None else None


handler = ResponsesCallIdsV1()

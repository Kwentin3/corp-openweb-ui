"""Test-only native logging sink; no proxy/provider/Logging implementation."""
import json
import os
from pathlib import Path

from litellm.integrations.custom_logger import CustomLogger


class NativeSerializedCapture(CustomLogger):
    message_logging = True

    async def async_log_success_event(self, kwargs, response_obj, start_time, end_time):
        # The native Logging owner builds and redacts this ordinary callback
        # payload. This fixture only replaces the external persistence boundary.
        payload = kwargs.get("standard_logging_object")
        if not isinstance(payload, dict):
            raise RuntimeError("Native standard logging payload unavailable")
        with Path(os.environ["GOAL623_NATIVE_LOG_CAPTURE"]).open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(payload, ensure_ascii=False, default=str) + "\n")

    async_log_failure_event = async_log_success_event


capture = NativeSerializedCapture()
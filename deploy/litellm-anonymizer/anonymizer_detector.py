"""One pooled, CA-verified private detector connection owner."""

from asyncio import Lock, timeout as async_timeout
import ipaddress
import json
import ssl
from time import monotonic
from urllib.parse import urlsplit

import httpx


PROBE_TIMEOUT_SECONDS = 0.5
OUTAGE_RECHECK_SECONDS = 2.0
PROBE_INPUT = {"text": ["health check"], "language": "ru"}


class DetectorInputLimitError(ValueError):
    """A complete input item cannot fit; carries counts, never source values."""

    def __init__(self, reason, actual, maximum):
        self.reason = reason
        self.actual = actual
        self.maximum = maximum
        super().__init__(f"Detector input limit exceeded ({reason}: {actual} > {maximum})")


class DetectorUnavailableError(RuntimeError):
    """The detector could not process an independent short control input."""


def batch_result(response, count):
    result = response.json()
    if not isinstance(result, list) or len(result) != count or any(not isinstance(row, list) for row in result):
        raise ValueError("Detector returned an incomplete batch")
    return result


class DetectorClient:
    def __init__(self, url, token, ca_file, *, allow_http_loopback=False, timeout=30.0):
        parsed = urlsplit(url)
        loopback = parsed.hostname == "localhost"
        try:
            loopback = loopback or ipaddress.ip_address(parsed.hostname).is_loopback
        except ValueError:
            pass
        if parsed.scheme == "https":
            if not ca_file:
                raise ValueError("ANONYMIZER_CA_FILE is required for the private detector")
            verify = ssl.create_default_context(cafile=ca_file)
        elif parsed.scheme == "http" and allow_http_loopback and loopback:
            verify = True  # Synthetic HTTP fixtures only; never a remote fallback.
        else:
            raise ValueError("Detector requires HTTPS with an explicit trusted CA")
        if parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise ValueError("Invalid private detector URL")
        self.url = url.rstrip("/") + "/analyze"
        self._unavailable_until = 0.0
        self._successful_batches = 0
        self._active_batches = 0
        self._recovery_lock = Lock()
        transport = httpx.AsyncHTTPTransport(
            verify=verify,
            trust_env=False,
            limits=httpx.Limits(max_connections=4, max_keepalive_connections=4),
            retries=1,
        )
        self.client = httpx.AsyncClient(
            transport=transport,
            trust_env=False,
            timeout=httpx.Timeout(timeout, connect=5.0),
            headers={"Authorization": "Bearer " + token},
        )

    async def _probe(self, *, after_request_timeout=False):
        """Check the Analyze path itself without employee data or a payload retry."""
        timeout = httpx.Timeout(PROBE_TIMEOUT_SECONDS, pool=0.1)
        try:
            async with async_timeout(PROBE_TIMEOUT_SECONDS):
                response = await self.client.post(self.url, json=PROBE_INPUT, timeout=timeout)
                response.raise_for_status()
                batch_result(response, 1)
        except httpx.PoolTimeout:
            return None
        except (httpx.ReadTimeout, TimeoutError):
            # A quick probe may queue behind healthy synchronous workers.
            # Silence only corroborates a prior full timeout while other work is idle.
            return False if after_request_timeout and not self._active_batches else None
        except (httpx.HTTPError, ValueError):
            return False
        return True

    async def _require_available(self):
        if not self._unavailable_until:
            return
        if monotonic() >= self._unavailable_until:
            async with self._recovery_lock:
                if not self._unavailable_until:
                    return
                if monotonic() >= self._unavailable_until:
                    available = await self._probe()
                    if available is True or not self._unavailable_until:
                        self._unavailable_until = 0.0
                        return
                    # Share both a failed and an inconclusive recovery probe.
                    self._unavailable_until = monotonic() + OUTAGE_RECHECK_SECONDS
        raise DetectorUnavailableError("Private detector is temporarily unavailable")

    async def analyze(self, texts, *, ad_hoc_recognizers=(), context=(), source_kind="text", public_occurrences=False):
        """Native batch; origin belongs to the caller's structural projection."""
        output = []
        batch = []
        known_batch = set()
        known = {(entry["supported_entity"], value) for entry in ad_hoc_recognizers for value in entry["deny_list"]}
        context = list(context)
        if source_kind not in ("text", "json_key"):
            raise ValueError("Invalid native source origin")

        def payload(items, candidates):
            data = {"text": items, "language": "ru"}
            if candidates:
                entities = sorted({kind for kind, value in candidates})
                data["ad_hoc_recognizers"] = [{"supported_entity": kind, "supported_language": "ru",
                    "deny_list": sorted(value for entity, value in candidates if entity == kind)} for kind in entities]
            if context:
                data["context"] = context
            if source_kind != "text":
                data["source_kind"] = source_kind
            elif public_occurrences:
                data["public_occurrences"] = True
            return data

        def limit_violation(items, candidates):
            for reason, actual, maximum in (
                ("text_items", len(items), 256),
                ("known_values", len(candidates), 256),
                ("combined_chars", sum(map(len, items)) + sum(len(value) for kind, value in candidates) + sum(map(len, context)), 100000),
            ):
                if actual > maximum:
                    return reason, actual, maximum
            size = len(json.dumps(payload(items, candidates), ensure_ascii=False).encode("utf-8"))
            if size > 512 * 1024:
                return "json_bytes", size, 512 * 1024
            return None

        async def send():
            raw = json.dumps(payload(batch, known_batch), ensure_ascii=False).encode("utf-8")
            violation = limit_violation(batch, known_batch)
            if violation is not None:
                raise DetectorInputLimitError(*violation)
            await self._require_available()
            try:
                self._active_batches += 1
                try:
                    response = await self.client.post(self.url, content=raw, headers={"Content-Type": "application/json"})
                finally:
                    self._active_batches -= 1
                response.raise_for_status()
            except httpx.HTTPError as error:
                transport_failed = isinstance(error, httpx.TransportError) and not isinstance(error, httpx.PoolTimeout)
                server_failed = isinstance(error, httpx.HTTPStatusError) and error.response.is_server_error
                if (transport_failed or server_failed) and not self._unavailable_until:
                    successful_batches = self._successful_batches
                    timed_out_while_idle = (not self._active_batches
                                            and isinstance(error, (httpx.ReadTimeout, httpx.ConnectTimeout)))
                    available = await self._probe(after_request_timeout=timed_out_while_idle)
                    if available is False and self._successful_batches == successful_batches:
                        self._unavailable_until = monotonic() + OUTAGE_RECHECK_SECONDS
                raise
            output.extend(batch_result(response, len(batch)))
            self._successful_batches += 1
            self._unavailable_until = 0.0

        for text in texts:
            if not isinstance(text, str):
                raise ValueError("Detector text must be a string")
            if len(text) > 100000:
                raise DetectorInputLimitError("text_chars", len(text), 100000)
            # Split between complete texts, never truncate a semantic value.
            candidate = batch + [text]
            matches = {(kind, value) for kind, value in known if value in text}
            # The native worker processes items serially. Keep multi-item
            # batches below half its 100k input cap, preserving whole fields.
            if batch and (sum(map(len, candidate)) > 50_000 or limit_violation(candidate, known_batch | matches) is not None):
                await send()
                batch = []
                known_batch = set()
            batch.append(text)
            known_batch.update(matches)
        if batch:
            await send()
        return output

    async def close(self):
        await self.client.aclose()

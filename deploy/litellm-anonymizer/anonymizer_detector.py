"""One pooled, CA-verified private detector connection owner."""

import ipaddress
import json
import ssl
from urllib.parse import urlsplit

import httpx


class DetectorClient:
    def __init__(self, url, token, ca_file, *, allow_http_loopback=False, timeout=20.0):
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
        self.client = httpx.AsyncClient(
            verify=verify, trust_env=False, timeout=httpx.Timeout(timeout, connect=5.0),
            limits=httpx.Limits(max_connections=4, max_keepalive_connections=4),
            headers={"Authorization": "Bearer " + token},
        )

    async def analyze(self, texts, *, ad_hoc_recognizers=(), context=(), source_kind="text"):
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
            return data

        def exceeds(items, candidates):
            return (len(items) > 256 or len(candidates) > 256
                    or sum(map(len, items)) + sum(len(value) for kind, value in candidates) + sum(map(len, context)) > 100000
                    or len(json.dumps(payload(items, candidates), ensure_ascii=False).encode("utf-8")) > 512 * 1024)

        async def send():
            raw = json.dumps(payload(batch, known_batch), ensure_ascii=False).encode("utf-8")
            if exceeds(batch, known_batch):
                raise ValueError("Detector batch exceeds the complete JSON limit")
            response = await self.client.post(self.url, content=raw, headers={"Content-Type": "application/json"})
            response.raise_for_status()
            result = response.json()
            if not isinstance(result, list) or len(result) != len(batch) or any(not isinstance(row, list) for row in result):
                raise ValueError("Detector returned an incomplete batch")
            output.extend(result)

        for text in texts:
            if not isinstance(text, str) or len(text) > 100000:
                raise ValueError("Detector text exceeds the complete input limit")
            # Split between complete texts, never truncate a semantic value.
            candidate = batch + [text]
            matches = {(kind, value) for kind, value in known if value in text}
            if batch and exceeds(candidate, known_batch | matches):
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

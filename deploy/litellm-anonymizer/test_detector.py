"""Private detector wire contract; only the external HTTP boundary is replaced."""

import asyncio
import json

import httpx
import pytest

from anonymizer_detector import DetectorClient


def test_native_known_values_and_immediate_key_survive_json_wire_exactly():
    async def run():
        requests = []
        value = 'ООО "Ключ\\Склад"'
        async def respond(request):
            body = json.loads(request.content)
            requests.append(body)
            return httpx.Response(200, json=[[{"start": 0, "end": len(value), "entity_type": "ORG", "score": 1}]])
        detector = DetectorClient("http://127.0.0.1:1", "synthetic", None, allow_http_loopback=True)
        await detector.close()
        detector.client = httpx.AsyncClient(transport=httpx.MockTransport(respond), trust_env=False)
        try:
            result = await detector.analyze([value], ad_hoc_recognizers=[{
                "supported_entity": "ORG", "supported_language": "ru", "deny_list": [value, "absent"]}],
                context=['Название "контрагента"'])
            assert requests == [{"text": [value], "language": "ru", "ad_hoc_recognizers": [{
                "supported_entity": "ORG", "supported_language": "ru", "deny_list": [value]}],
                "context": ['Название "контрагента"']}]
            assert result[0][0]["end"] == len(value)
        finally:
            await detector.close()
    asyncio.run(run())


@pytest.mark.parametrize("violation", ["short_response", "known_count", "combined_size"])
def test_native_detector_contract_rejects_incomplete_or_oversized_input(violation):
    async def run():
        calls = []
        async def respond(request):
            calls.append(request)
            return httpx.Response(200, json=[])
        detector = DetectorClient("http://127.0.0.1:1", "synthetic", None, allow_http_loopback=True)
        await detector.close()
        detector.client = httpx.AsyncClient(transport=httpx.MockTransport(respond), trust_env=False)
        known, texts, context = [], ["source"], []
        if violation == "known_count":
            values = [f"known_{index:03}" for index in range(257)]
            texts = [" ".join(values)]
            known = [{"supported_entity": "INN", "deny_list": values}]
        if violation == "combined_size":
            texts, context = ["a" * 50000], ["key"]
            known = [{"supported_entity": "PER", "deny_list": texts}]
        try:
            with pytest.raises(ValueError, match="incomplete|limit"):
                await detector.analyze(texts, ad_hoc_recognizers=known, context=context)
            assert len(calls) == (1 if violation == "short_response" else 0)
        finally:
            await detector.close()
    asyncio.run(run())

"""Private detector wire contract; only the external HTTP boundary is replaced."""

import asyncio
import json

import httpx
import pytest

from anonymizer_detector import DetectorClient, DetectorInputLimitError, DetectorUnavailableError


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

            await detector.analyze(["Сумма: 60000"], public_occurrences=True)
            await detector.analyze(["Сумма: 60000"], source_kind="json_key", public_occurrences=True)
            assert requests[1:] == [
                {"text": ["Сумма: 60000"], "language": "ru", "public_occurrences": True},
                {"text": ["Сумма: 60000"], "language": "ru", "source_kind": "json_key"},
            ]
        finally:
            await detector.close()
    asyncio.run(run())


@pytest.mark.parametrize("first_failure", [httpx.ConnectError, httpx.ReadTimeout, httpx.HTTPStatusError])
def test_recent_detector_failure_refuses_without_another_call_and_recovers(monkeypatch, first_failure):
    async def run():
        calls = []
        now = 1.0
        monkeypatch.setattr("anonymizer_detector.monotonic", lambda: now)

        async def respond(request):
            calls.append(request)
            if len(calls) == 1:
                if first_failure is httpx.HTTPStatusError:
                    return httpx.Response(503)
                raise first_failure("synthetic failure")
            return httpx.Response(200, json=[[]])

        detector = DetectorClient("http://127.0.0.1:1", "synthetic", None, allow_http_loopback=True)
        await detector.close()
        detector.client = httpx.AsyncClient(transport=httpx.MockTransport(respond))
        try:
            with pytest.raises(first_failure):
                await detector.analyze(["source"])
            with pytest.raises(DetectorUnavailableError):
                await detector.analyze(["next source"])
            assert len(calls) == 1

            now += 31
            assert await detector.analyze(["source after recovery"]) == [[]]
            assert len(calls) == 2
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
            with pytest.raises(ValueError, match="incomplete|limit") as error:
                await detector.analyze(texts, ad_hoc_recognizers=known, context=context)
            assert len(calls) == (1 if violation == "short_response" else 0)
            if violation == "short_response":
                assert not isinstance(error.value, DetectorInputLimitError)
            else:
                assert isinstance(error.value, DetectorInputLimitError)
                expected = {"known_count": ("known_values", 257, 256),
                            "combined_size": ("combined_chars", 100003, 100000)}[violation]
                assert (error.value.reason, error.value.actual, error.value.maximum) == expected
        finally:
            await detector.close()
    asyncio.run(run())


@pytest.mark.parametrize("reason", ["text_chars", "json_bytes"])
def test_indivisible_text_or_wire_limit_is_content_free_and_never_sent(reason):
    async def run():
        requests = []
        async def respond(request):
            requests.append(request)
            return httpx.Response(200, json=[[]])
        detector = DetectorClient("http://127.0.0.1:1", "synthetic", None, allow_http_loopback=True)
        await detector.close()
        detector.client = httpx.AsyncClient(transport=httpx.MockTransport(respond), trust_env=False)
        text = "private-source-sentinel" + "a" * (100001 - len("private-source-sentinel")) if reason == "text_chars" else "\x00" * 90000
        try:
            with pytest.raises(DetectorInputLimitError) as error:
                await detector.analyze([text])
            assert error.value.reason == reason
            assert error.value.actual > error.value.maximum
            assert error.value.maximum == (100000 if reason == "text_chars" else 512 * 1024)
            assert "private-source-sentinel" not in str(error.value)
            assert text not in str(error.value)
            assert requests == []
        finally:
            await detector.close()
    asyncio.run(run())


@pytest.mark.parametrize("split", ["text_items", "known_values", "ocr_and_guide"])
def test_multiple_complete_items_may_exceed_one_batch_limits_without_rejection(split):
    async def run():
        requests = []
        async def respond(request):
            body = json.loads(request.content)
            requests.append(body)
            return httpx.Response(200, json=[[] for _ in body["text"]])
        values = [f"known_{index:03}" for index in range(257)]
        texts = values if split == "text_items" else [" ".join(values[:200]), " ".join(values[200:])]
        known = [{"supported_entity": "ORG", "deny_list": values}] if split == "known_values" else []
        if split == "ocr_and_guide":
            texts = ["a" * 52590, "b" * 42289]
        detector = DetectorClient("http://127.0.0.1:1", "synthetic", None, allow_http_loopback=True)
        await detector.close()
        detector.client = httpx.AsyncClient(transport=httpx.MockTransport(respond), trust_env=False)
        try:
            assert await detector.analyze(texts, ad_hoc_recognizers=known) == [[] for _ in texts]
            assert [text for body in requests for text in body["text"]] == texts
            assert [len(body["text"]) for body in requests] == ([256, 1] if split == "text_items" else [1, 1])
            if split == "known_values":
                assert requests[0]["ad_hoc_recognizers"][0]["deny_list"] == values[:200]
                assert requests[1]["ad_hoc_recognizers"][0]["deny_list"] == values[200:]
        finally:
            await detector.close()
    asyncio.run(run())


@pytest.mark.parametrize("boundary", ["text_chars", "known_values"])
def test_exact_native_limit_preserves_the_complete_input(boundary):
    async def run():
        requests = []
        async def respond(request):
            body = json.loads(request.content)
            requests.append(body)
            return httpx.Response(200, json=[[]])
        values = [f"known_{index:03}" for index in range(256)]
        text = "a" * 100000 if boundary == "text_chars" else " ".join(values)
        known = [] if boundary == "text_chars" else [{"supported_entity": "ORG", "deny_list": values}]
        detector = DetectorClient("http://127.0.0.1:1", "synthetic", None, allow_http_loopback=True)
        await detector.close()
        detector.client = httpx.AsyncClient(transport=httpx.MockTransport(respond), trust_env=False)
        try:
            assert await detector.analyze([text], ad_hoc_recognizers=known) == [[]]
            assert requests[0]["text"] == [text]
            if boundary == "known_values":
                assert requests[0]["ad_hoc_recognizers"][0]["deny_list"] == values
        finally:
            await detector.close()
    asyncio.run(run())

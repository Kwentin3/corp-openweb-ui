"""Direct, synthetic HTTP acceptance sample. Prints every miss and extra span."""

import argparse
from collections import defaultdict
import json
import os
from pathlib import Path
import statistics
import time
import urllib.request


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:3000")
    parser.add_argument("--fixtures", type=Path, default=Path(__file__).with_name("fixtures.json"))
    args = parser.parse_args()
    fixtures = json.loads(args.fixtures.read_text(encoding="utf-8"))
    durations = []
    hits = missed = extra = 0
    sensitive_chars = missed_chars = extra_chars = 0
    by_type = defaultdict(lambda: {"values": 0, "fully_covered": 0, "partial": 0, "uncovered": 0})
    exposed_documents = 0
    extra_alnum = 0
    for case in fixtures:
        text = case["text"]
        expected = set()
        for item in case["expected"]:
            start = -1
            for _ in range(item.get("occurrence", 1)):
                start = text.index(item["text"], start + 1)
            expected.add((start, start + len(item["text"]), item["entity_type"]))
        req = urllib.request.Request(
            args.url.rstrip("/") + "/analyze",
            data=json.dumps({"text": text, "language": "ru"}).encode(),
            headers={"Authorization": "Bearer " + os.environ["ANONYMIZER_API_TOKEN"], "Content-Type": "application/json"},
        )
        began = time.perf_counter()
        with urllib.request.urlopen(req, timeout=40) as response:
            results = json.load(response)
        durations.append(time.perf_counter() - began)
        actual = set()
        for item in results:
            assert 0 <= item["start"] < item["end"] <= len(text), item
            assert 0 <= item["score"] <= 1, item
            actual.add((item["start"], item["end"], item["entity_type"]))
        hits += len(expected & actual)
        missed += len(expected - actual)
        extra += len(actual - expected)
        expected_chars = {index for start, end, _ in expected for index in range(start, end)}
        detected_chars = {index for start, end, _ in actual for index in range(start, end)}
        sensitive_chars += len(expected_chars)
        missed_chars += len(expected_chars - detected_chars)
        extra_chars += len(detected_chars - expected_chars)
        exposed = []
        for start, end, kind in sorted(expected):
            meaningful = {index for index in range(start, end) if text[index].isalnum()}
            remaining = meaningful - detected_chars
            stats = by_type[kind]
            stats["values"] += 1
            stats["fully_covered" if not remaining else "uncovered" if remaining == meaningful else "partial"] += 1
            if remaining:
                exposed.append({"entity_type": kind, "text": text[start:end], "uncovered_alnum": "".join(text[index] for index in sorted(remaining))})
        exposed_documents += bool(exposed)
        case_extra_alnum = sum(text[index].isalnum() for index in detected_chars - expected_chars)
        extra_alnum += case_extra_alnum
        def describe(spans):
            return [{"start": start, "end": end, "entity_type": kind, "text": text[start:end]} for start, end, kind in sorted(spans)]
        print(json.dumps({"case": case["id"], "seconds": durations[-1], "expected": describe(expected), "detected": results, "missed": describe(expected - actual), "extra": describe(actual - expected), "missed_sensitive_characters": len(expected_chars - detected_chars), "extra_mask_characters": len(detected_chars - expected_chars), "exposed_values": exposed, "extra_non_pii_alnum": case_extra_alnum}, ensure_ascii=False))
    print(json.dumps({"summary": {"cases": len(fixtures), "exact_hits": hits, "missed": missed, "extra": extra, "exact_recall": hits / (hits + missed) if hits + missed else 1, "exact_precision": hits / (hits + extra) if hits + extra else 1, "sensitive_characters": sensitive_chars, "missed_sensitive_characters": missed_chars, "extra_mask_characters": extra_chars, "sensitive_character_coverage": 1 - missed_chars / sensitive_chars if sensitive_chars else 1, "latency_median_s": statistics.median(durations), "latency_max_s": max(durations), "by_type": dict(by_type), "documents_with_exposed_values": exposed_documents, "extra_non_pii_alnum": extra_alnum}}))
    # The fixture is a quality report, not a promise that a news NER is perfect.
    return 2 if missed or extra else 0


if __name__ == "__main__":
    raise SystemExit(main())

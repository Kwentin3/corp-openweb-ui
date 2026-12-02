"""HTTP boundary tests with the actual upstream models and recognizers loaded."""

import unittest

from app import create_app


class AnalyzerApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import os
        cls.client = create_app().test_client()
        cls.headers = {"Authorization": "Bearer " + os.environ["ANONYMIZER_API_TOKEN"]}

    def test_health_and_authentication(self):
        self.assertEqual(self.client.get("/health").status_code, 200)
        self.assertEqual(self.client.post("/analyze", json={"text": "", "language": "ru"}).status_code, 401)
        self.assertEqual(self.client.post("/analyze", headers={"Authorization": "Bearer wrong"}, json={"text": "", "language": "ru"}).status_code, 401)

    def test_original_unicode_offsets_and_requisites(self):
        text = "🙂 Почта user@example.org. ИНН 7707083893. БИК: 044525225; КПП 770701001; Паспорт 45 05 678901; карта Мир 2200 0000 0000 0004."
        response = self.client.post("/analyze", headers=self.headers, json={"text": text, "language": "ru"})
        self.assertEqual(response.status_code, 200)
        results = response.get_json()
        detected = {(item["entity_type"], text[item["start"]:item["end"]]) for item in results}
        for entity in (("EMAIL_ADDRESS", "user@example.org"), ("INN_RU", "7707083893"), ("BIK_RU", "044525225"), ("KPP_RU", "770701001"), ("PASSPORT_RF", "45 05 678901"), ("CREDIT_CARD", "2200 0000 0000 0004")):
            self.assertIn(entity, detected)
        for item in results:
            self.assertEqual(set(item), {"start", "end", "entity_type", "score"})

    def test_empty_input_and_input_limits(self):
        response = self.client.post("/analyze", headers=self.headers, json={"text": "", "language": "ru"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), [])
        self.assertEqual(self.client.post("/analyze", headers=self.headers, json={"text": "x" * 100001, "language": "ru"}).status_code, 413)
        self.assertEqual(self.client.post("/analyze", headers=self.headers, data=b"x" * (512 * 1024 + 1), content_type="application/json").status_code, 413)

    def test_invalid_schema_is_rejected(self):
        for body in ([], {"text": "test", "language": "en"}, {"text": 42, "language": "ru"}, {"text": "test", "language": "ru", "entities": []}):
            self.assertEqual(self.client.post("/analyze", headers=self.headers, json=body).status_code, 400)

    def test_native_batch_keeps_order_offsets_and_empty_items(self):
        texts = ["🙂 ИНН 7707083892", "", "Почта user@example.org"]
        response = self.client.post("/analyze", headers=self.headers, json={"text": texts, "language": "ru"})
        self.assertEqual(response.status_code, 200)
        output = response.get_json()
        self.assertEqual(len(output), len(texts))
        self.assertEqual(output[1], [])
        self.assertIn(("INN_RU", "7707083892"), {(x["entity_type"], texts[0][x["start"]:x["end"]]) for x in output[0]})
        self.assertIn(("EMAIL_ADDRESS", "user@example.org"), {(x["entity_type"], texts[2][x["start"]:x["end"]]) for x in output[2]})

    def test_invalid_and_oversized_batches_fail_as_a_whole(self):
        for texts, status in ((["valid", 42], 400), ([""] * 257, 413), (["x" * 60000, "y" * 50000], 413)):
            self.assertEqual(self.client.post("/analyze", headers=self.headers, json={"text": texts, "language": "ru"}).status_code, status)

    def test_native_known_literals_share_context_and_original_json_offsets(self):
        value = 'code-"alpha"\\beta'
        texts = [f"Код заказа: {value}", f"🙂 Проверить {value}", value]
        body = {"text": texts, "language": "ru", "ad_hoc_recognizers": [{"supported_entity": "INN", "supported_language": "ru", "deny_list": [value]}]}
        response = self.client.post("/analyze", headers=self.headers, json=body)
        self.assertEqual(response.status_code, 200)
        results = response.get_json()
        self.assertFalse(any(r["entity_type"] == "INN" for r in results[0]))
        for index in (1, 2):
            self.assertIn(value, [texts[index][r["start"]:r["end"]] for r in results[index] if r["entity_type"] == "INN"])

    def test_native_ad_hoc_subset_cannot_supply_patterns_or_lower_scores(self):
        item = {"supported_entity": "INN", "deny_list": ["test-value"]}
        for change in ({"patterns": []}, {"deny_list_score": 0}, {"global_regex_flags": 2}, {"supported_language": "en"}, {"deny_list": [""]}):
            with self.subTest(change=change):
                response = self.client.post("/analyze", headers=self.headers, json={"text": "test-value", "language": "ru", "ad_hoc_recognizers": [{**item, **change}]})
                self.assertEqual(response.status_code, 400)
        response = self.client.post("/analyze", headers=self.headers, json={"text": "x", "language": "ru", "ad_hoc_recognizers": [{"supported_entity": "INN", "deny_list": ["x"] * 257}]})
        self.assertEqual(response.status_code, 413)


if __name__ == "__main__":
    unittest.main()

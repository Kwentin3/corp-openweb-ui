"""HTTP boundary tests with the actual upstream models and recognizers loaded."""

import os
import unittest

from app import create_app


class AnalyzerApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = create_app().test_client()
        cls.headers = {"Authorization": "Bearer " + os.environ["ANONYMIZER_API_TOKEN"]}

    def test_health_and_authentication(self):
        self.assertEqual(self.client.get("/health").status_code, 200)
        self.assertEqual(self.client.post("/analyze", json={"text": "", "language": "ru"}).status_code, 401)
        self.assertEqual(self.client.post("/analyze", headers={"Authorization": "Bearer wrong"}, json={"text": "", "language": "ru"}).status_code, 401)

    def test_original_unicode_offsets_and_requisites(self):
        text = "🙂 Почта user@example.org. ИНН 7701234560. БИК: 044000123; КПП 770101001; Паспорт 45 05 678901; карта Мир 2200 0000 0000 0004."
        response = self.client.post("/analyze", headers=self.headers, json={"text": text, "language": "ru"})
        self.assertEqual(response.status_code, 200)
        results = response.get_json()
        # Only these three values are private. No span may cover the valid
        # corporate INN, BIK or KPP, even under a different entity type.
        private = (("EMAIL_ADDRESS", "user@example.org"), ("PASSPORT_RF", "45 05 678901"),
                   ("CREDIT_CARD", "2200 0000 0000 0004"))
        self.assertEqual({(item["entity_type"], item["start"], item["end"]) for item in results},
                         {(entity, text.index(value), text.index(value) + len(value)) for entity, value in private})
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
        for index in (0, 1, 2):
            self.assertIn(value, [texts[index][r["start"]:r["end"]] for r in results[index] if r["entity_type"] == "INN"])

    def test_native_ad_hoc_subset_cannot_supply_patterns_or_lower_scores(self):
        item = {"supported_entity": "INN", "deny_list": ["test-value"]}
        for change in ({"patterns": []}, {"deny_list_score": 0}, {"global_regex_flags": 2}, {"supported_language": "en"}, {"deny_list": [""]}):
            with self.subTest(change=change):
                response = self.client.post("/analyze", headers=self.headers, json={"text": "test-value", "language": "ru", "ad_hoc_recognizers": [{**item, **change}]})
                self.assertEqual(response.status_code, 400)
        response = self.client.post("/analyze", headers=self.headers, json={"text": "x", "language": "ru", "ad_hoc_recognizers": [{"supported_entity": "INN", "deny_list": ["x"] * 257}]})
        self.assertEqual(response.status_code, 413)

    def test_native_json_key_context_preserves_exact_known_values(self):
        value = "3405073817"
        known = [{"supported_entity": "INN", "deny_list": [value]}]
        for key in ("Код заказа", "ИНН", "Счёт"):
            with self.subTest(key=key):
                response = self.client.post("/analyze", headers=self.headers, json={"text": [value], "language": "ru", "context": [key], "ad_hoc_recognizers": known})
                self.assertEqual(response.status_code, 200)
                self.assertTrue(any(r["entity_type"] == "INN" for r in response.get_json()[0]))
        for entity, text in (("PERSON", "Серов Виктор Семёнович"), ("ORGANIZATION", "Пробная мастерская"), ("INN", f"ИНН: {value}")):
            body = {"text": text, "language": "ru", "context": ["Код заказа"], "ad_hoc_recognizers": [{"supported_entity": entity, "deny_list": [text if entity != "INN" else value]}]}
            response = self.client.post("/analyze", headers=self.headers, json=body)
            self.assertEqual(response.status_code, 200)
            self.assertTrue(any(r["entity_type"] == entity for r in response.get_json()))

    def test_native_context_shape_and_shared_codepoint_budget(self):
        for context in ("Код заказа", ["Код", "заказа"], [42], {}):
            response = self.client.post("/analyze", headers=self.headers, json={"text": "123", "language": "ru", "context": context})
            self.assertEqual(response.status_code, 400)
        response = self.client.post("/analyze", headers=self.headers, json={"text": "123", "language": "ru", "context": ["x" * 100000]})
        self.assertEqual(response.status_code, 413)

    def test_native_sensitive_json_key_closes_first_unknown_ocr_and_invalid_value(self):
        for value in ("77ОО 1234 56", "7707083892"):
            with self.subTest(value=value):
                response = self.client.post("/analyze", headers=self.headers,
                    json={"text": [value], "language": "ru", "context": ["ИНН"]})
                self.assertEqual(response.status_code, 200)
                self.assertIn(("INN_RU", 0, len(value)), {(r["entity_type"], r["start"], r["end"])
                                                         for r in response.get_json()[0]})
        response = self.client.post("/analyze", headers=self.headers,
            json={"text": ["56AО  AB  12", "770101001"], "language": "ru", "context": ["КПП организации"]})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), [[], []])
        response = self.client.post("/analyze", headers=self.headers, json={"text": ["77ОО 1234 56"], "language": "ru", "context": ["Код заказа"]})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(any(r["entity_type"] == "INN_RU" for r in response.get_json()[0]))

    def test_native_dict_key_origin_preserves_batch_auth_and_text_defaults(self):
        texts = ["schema_entries", "", "record_kind"]
        body = {"text": texts, "language": "ru", "source_kind": "json_key"}
        self.assertEqual(self.client.post("/analyze", json=body).status_code, 401)
        response = self.client.post("/analyze", headers=self.headers, json=body)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), [[], [], []])
        for value in (None, 42, [], "user_flag"):
            self.assertEqual(self.client.post("/analyze", headers=self.headers,
                json={**body, "source_kind": value}).status_code, 400)
        self.assertEqual(self.client.post("/analyze", headers=self.headers,
            json={**body, "text": [""] * 257}).status_code, 413)
        for text in ("schema_entries", "ООО «Лазурный Вектор»"):
            default = self.client.post("/analyze", headers=self.headers, json={"text": text, "language": "ru"})
            explicit = self.client.post("/analyze", headers=self.headers,
                json={"text": text, "language": "ru", "source_kind": "text"})
            self.assertEqual(default.status_code, 200)
            self.assertEqual(default.get_json(), explicit.get_json())

    def test_native_private_dict_keys_retain_real_recognizers_and_known_literals(self):
        values = ["Соколов Андрей Павлович", "ООО «Лазурный Вектор»",
                  "safety.contact@example.invalid", "+7 999 111 22 33", "ИНН: 7707083892"]
        response = self.client.post("/analyze", headers=self.headers,
            json={"text": values, "language": "ru", "source_kind": "json_key"})
        self.assertEqual(response.status_code, 200)
        results = response.get_json()
        self.assertEqual(len(results), len(values))
        self.assertEqual(results[1], [], "The company name is public even as a JSON key")
        for index, entity, start in ((0, "PERSON", 0), (2, "EMAIL_ADDRESS", 0),
                                     (3, "PHONE_RF", 0), (4, "INN_RU", len("ИНН: "))):
            with self.subTest(entity=entity):
                self.assertIn((entity, start, len(values[index])),
                              {(r["entity_type"], r["start"], r["end"]) for r in results[index]})
        literal = "opaque-private-entity-42"
        response = self.client.post("/analyze", headers=self.headers, json={
            "text": [literal], "language": "ru", "source_kind": "json_key",
            "ad_hoc_recognizers": [{"supported_entity": "ORGANIZATION", "deny_list": [literal]}]})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(any(r["entity_type"] == "ORGANIZATION" and r["start"] == 0
                            and r["end"] == len(literal) and r["score"] == 1 for r in response.get_json()[0]))
        english = "Cedar Components Ltd"
        default = self.client.post("/analyze", headers=self.headers,
            json={"text": english, "language": "ru"})
        key = self.client.post("/analyze", headers=self.headers,
            json={"text": english, "language": "ru", "source_kind": "json_key"})
        self.assertEqual(default.status_code, 200)
        self.assertEqual(key.status_code, 200)
        self.assertEqual(default.get_json(), [])
        self.assertEqual(key.get_json(), [])

    @unittest.skipUnless(os.getenv("ANONYMIZER_NER_BACKEND") == "spacy", "requires the pinned ruBERT profile")
    def test_native_rubert_splits_two_signatures_and_keeps_one_tabbed_name(self):
        texts = ["Котова А.Б. Лебедев В.Г.", "Мороз\tИван Петрович"]
        expected = [[(0, 11), (12, 24)], [(0, 19)]]
        for source_kind in ("text", "json_key"):
            with self.subTest(source_kind=source_kind):
                response = self.client.post("/analyze", headers=self.headers, json={
                    "text": texts, "language": "ru", "source_kind": source_kind,
                })
                self.assertEqual(response.status_code, 200)
                self.assertEqual(
                    [[(item["start"], item["end"]) for item in result if item["entity_type"] == "PERSON"]
                     for result in response.get_json()],
                    expected,
                )


if __name__ == "__main__":
    unittest.main()

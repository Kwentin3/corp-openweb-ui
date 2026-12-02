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


if __name__ == "__main__":
    unittest.main()

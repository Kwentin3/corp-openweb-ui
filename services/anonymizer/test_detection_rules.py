"""Real native recognizer regressions, without loading any NER model."""

import unittest

from presidio_analyzer import AnalyzerEngine
from presidio_analyzer.nlp_engine import NoOpNlpEngine
from presidio_ru_recognizers import inn10

from detector import create_registry
from field_context import SourceFieldContextEnhancer


class DetectionRuleTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.analyzer = AnalyzerEngine(
            registry=create_registry(),
            nlp_engine=NoOpNlpEngine(models=[{"lang_code": "ru", "model_name": ""}]),
            supported_languages=["ru"],
            context_aware_enhancer=SourceFieldContextEnhancer(),
        )

    def spans(self, text):
        return {(r.entity_type, text[r.start:r.end]) for r in self.analyzer.analyze(text, "ru")}

    def test_labelled_bad_checksum_and_ocr_are_sensitive(self):
        text = "🙂 ИНН с ошибкой: 7707083892; ИНН: 77О7О83893; Паспорт 45O5 6789O1; СНИЛС 112-233-445 94"
        found = self.spans(text)
        for item in (("INN_RU", "7707083892"), ("INN_RU", "77О7О83893"), ("PASSPORT_RF", "45O5 6789O1"), ("SNILS", "112-233-445 94")):
            self.assertIn(item, found)

    def test_business_numbers_do_not_become_passports(self):
        text = "Заказ 2026120201; код партии 1234567890; количество 150000; версия 1.2.3."
        self.assertEqual(self.spans(text), set())

    def test_name_after_ip_is_covered_without_identity_inference(self):
        self.assertIn(("PERSON", "Кузнецов Алексей Павлович"), self.spans("ИП Кузнецов Алексей Павлович\nОГРНИП 304500116000157"))
        self.assertIn(("PERSON", "Иванова Анна Павловна"), self.spans("Поставщик ИП Иванова Анна Павловна; договор"))

    def test_labelled_address_stops_at_field_boundary(self):
        text = "Адрес: г. Москва, ул. Лесная, д. 7, кв. 12.\nСумма: 50000 рублей"
        end = text.index(".\n")
        covered = {i for r in self.analyzer.analyze(text, "ru") if r.entity_type == "LOCATION" for i in range(r.start, r.end)}
        self.assertTrue(all(i in covered for i in range(text.index("г."), end) if text[i].isalnum()))
        self.assertFalse(any("50000" in value for _, value in self.spans(text)))

    def test_ocr_confusables_are_not_repaired_globally(self):
        self.assertEqual(self.spans("Партия 77О7О83893; модификация 45O5 6789O1"), set())

    def test_checksum_valid_value_has_local_field_scope(self):
        value = next(f"730104275{digit}" for digit in range(10) if inn10(f"730104275{digit}"))
        for label in ("Заказ №", "Номер заказа:", "Код партии", "Партия:"):
            text = f"{label} {value}; ИНН {value}."
            with self.subTest(label=label):
                results = [item for item in self.analyzer.analyze(text, "ru") if item.entity_type == "INN_RU"]
                start = text.rindex(value)
                self.assertEqual([(item.start, item.end) for item in results], [(start, start + len(value))])

    def test_bare_json_leaf_and_customer_word_stay_conservative(self):
        value = next(f"610304826{digit}" for digit in range(10) if inn10(f"610304826{digit}"))
        self.assertIn(("INN_RU", value), self.spans(value))
        self.assertIn(("INN_RU", value), self.spans(f"Реквизиты заказчика {value}"))


if __name__ == "__main__":
    unittest.main()

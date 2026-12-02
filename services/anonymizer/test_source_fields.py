"""Native rule/context regressions on values outside either historical holdout."""

import unittest

from presidio_analyzer import AnalyzerEngine, RecognizerResult
from presidio_analyzer.nlp_engine import NoOpNlpEngine
from presidio_ru_recognizers import inn10

from detector import create_registry
from field_context import SourceFieldContextEnhancer, source_fields


class SourceFieldTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.analyzer = AnalyzerEngine(
            registry=create_registry(), supported_languages=["ru"],
            nlp_engine=NoOpNlpEngine(models=[{"lang_code": "ru", "model_name": ""}]),
            context_aware_enhancer=SourceFieldContextEnhancer(),
        )

    def analyze(self, text):
        return self.analyzer.analyze(text, "ru")

    def assert_span(self, text, entity, value):
        self.assertTrue(any(r.entity_type == entity and text[r.start:r.end] == value for r in self.analyze(text)), (entity, value))

    def test_email_syntax_does_not_depend_on_public_suffix(self):
        for email in ("regression+qa@unit.example.invalid", "robot@private.test", "support@sample.org"):
            with self.subTest(email=email):
                self.assert_span(f"Почта: {email}.", "EMAIL_ADDRESS", email)

    def test_signed_grouped_and_wrapped_ocr_keep_unicode_offsets(self):
        values = (("ИНН", "INN_RU", "8724 651 093"), ("КПП", "KPP_RU", "5623 01 842"), ("Паспорт", "PASSPORT_RF", "37 82\n938271"))
        for label, entity, value in values:
            with self.subTest(entity=entity):
                text = f"🙂 {label}:\n{value}; Сумма: 2500"
                self.assert_span(text, entity, value)
                self.assertFalse(any("2500" in text[r.start:r.end] for r in self.analyze(text)))

    def test_source_local_policy_applies_to_ready_card_and_bank_rules(self):
        for value, entity, sensitive in (("4532015112830366", "CREDIT_CARD", "Номер карты"), ("40702810912345678901", "BANK_ACCOUNT_RF", "Р/с")):
            text = f"Код комплекта: {value}; {sensitive}: {value}"
            with self.subTest(entity=entity):
                first = text.index(value)
                self.assertFalse(any(r.start < first + len(value) and first < r.end for r in self.analyze(text)))
                self.assert_span(text, entity, value)

    def test_full_sensitive_account_header_wins_over_inner_document_word(self):
        value = "40817810212345678904"
        self.assert_span(f"Лицевой счёт: {value}", "BANK_ACCOUNT_RF", value)
        self.assert_span(f"Корреспондентский счёт: {value}", "BANK_ACCOUNT_RF", value)
        self.assert_span(f"Расчётный счёт: {value}", "BANK_ACCOUNT_RF", value)

    def test_company_field_stops_before_a_separately_signed_director(self):
        text = "Поставщик: ООО «Пробный узел», директор Серов Виктор Семёнович."
        self.assert_span(text, "ORGANIZATION", "ООО «Пробный узел»")
        self.assertFalse(any("директор" in text[r.start:r.end] for r in self.analyze(text)))

    def test_checksum_valid_inn_same_value_different_field_and_bare_leaf(self):
        value = next(f"340507381{d}" for d in range(10) if inn10(f"340507381{d}"))
        text = f"Код каталога: {value}; ИНН: {value}"
        spans = [r for r in self.analyze(text) if r.entity_type == "INN_RU"]
        self.assertEqual([(r.start, r.end) for r in spans], [(text.rindex(value), len(text))])
        self.assert_span(value, "INN_RU", value)
        self.assert_span(f"Реквизиты заказчика {value}", "INN_RU", value)

    def test_label_own_line_and_multiline_address_with_boundary(self):
        company = "Северная испытательная компания"
        address = "654321, Новая область,\nг. Испытательный, ул. Пробная,\nд. 42, корпус 7"
        text = f"Организация:\n{company}\nАдрес доставки:\n{address}.\nИНН: 8724651093\nСумма: 1800"
        self.assert_span(text, "ORGANIZATION", company)
        self.assert_span(text, "LOCATION", address)
        self.assertFalse(any("1800" in text[r.start:r.end] for r in self.analyze(text)))

    def test_pipe_and_tsv_columns_keep_empty_cells_and_repeated_offsets(self):
        for separator in ("|", "\t"):
            lines = [separator.join(("Компания", "Представитель", "Роль", "Сумма")), separator.join(("Тестовая мастерская", "Зотов Пётр Ильич", "исполнитель", "3405073817")), separator.join(("Тестовая мастерская", "", "заказчик", "3405073817"))]
            text = "\n".join(lines)
            with self.subTest(separator=separator):
                results = self.analyze(text)
                organizations = [r for r in results if r.entity_type == "ORGANIZATION"]
                self.assertEqual(len(organizations), 2)
                self.assertNotEqual(organizations[0].start, organizations[1].start)
                self.assert_span(text, "PERSON", "Зотов Пётр Ильич")
                self.assertFalse(any(text[r.start:r.end] in {"заказчик", "исполнитель", "3405073817"} for r in results))

    def test_no_field_context_is_invented_for_prose_or_json_scalar(self):
        self.assertEqual(source_fields("Рассмотрели Тестовую мастерскую и пригласили представителя."), [])
        self.assertEqual(source_fields("8724651093"), [])

    def test_signed_company_references_use_exact_literals_in_same_text(self):
        name = "Пробная лаборатория Север"
        text = f"Организация: {name}.\n{name} направляет отчёт.\nПРОБНАЯ ЛАБОРАТОРИЯ СЕВЕР в другом регистре."
        results = [r for r in self.analyze(text) if r.entity_type == "ORGANIZATION"]
        self.assertEqual(sorted((r.start, r.end) for r in results), [(text.index(name), text.index(name) + len(name)), (text.index(name, text.index(name) + 1), text.index(name, text.index(name) + 1) + len(name))])

    def test_native_context_trims_labels_for_location_and_person_spans(self):
        text = "Адрес покупателя: г. Пробный, ул. Учебная, д. 3.\nЗаявитель: Зотов\nПётр Ильич\nПаспорт: 37 82 938271"
        fields = source_fields(text)
        address = next(f for f in fields if f.kind == "LOCATION")
        person = next(f for f in fields if f.kind == "PERSON")
        passport = next(f for f in fields if f.kind == "SENSITIVE")
        raw = [RecognizerResult("LOCATION", text.index("покупателя"), address.end, 0.85), RecognizerResult("PERSON", person.start, passport.start - 2, 0.85)]
        results = SourceFieldContextEnhancer().enhance_using_context(text, raw, None, [])
        self.assertEqual(results[0].start, address.start)
        self.assertEqual(text[results[1].start:results[1].end], "Зотов\nПётр Ильич")


if __name__ == "__main__":
    unittest.main()

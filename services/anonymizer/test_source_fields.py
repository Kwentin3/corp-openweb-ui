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

    def assert_covered(self, text, entity, value):
        start = text.index(value)
        covered = {i for r in self.analyze(text) if r.entity_type == entity for i in range(r.start, r.end)}
        self.assertTrue(all(i in covered for i in range(start, start + len(value)) if text[i].isalnum()), (entity, value))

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

    def test_unvalidated_bank_pattern_requires_its_own_account_context(self):
        value = "40817810654321098765"
        for ordinary in (value, f"Код группы сборки {value}", f"Испытательный прибор № {value}", f"Код изделия | План\n{value} | 80"):
            text = f"Р/с: {value}\n\n{ordinary}"
            with self.subTest(ordinary=ordinary):
                hits = [r for r in self.analyze(text) if r.entity_type == "BANK_ACCOUNT_RF"]
                self.assertEqual([(r.start, r.end) for r in hits], [(text.index(value), text.index(value) + len(value))])
        self.assertFalse(any(r.entity_type == "BANK_ACCOUNT_RF" for r in self.analyze(value)))

    def test_generic_account_context_retains_only_ready_bank_format(self):
        value = "30101810987654321098"
        for heading in ("Счёт:", "Счет №", "Счёт", "Счёт:\n", "Банк:", "Банк:\n", "Счёт —", "Банк –"):
            with self.subTest(heading=heading):
                self.assert_span(f"{heading} {value}", "BANK_ACCOUNT_RF", value)
        for value in ("12345", "12  34О  567", "40817 810 65432 1098765"):
            for heading in ("Счёт:", "Счёт —", "Банк –"):
                with self.subTest(value=value, heading=heading):
                    self.assertFalse(any(r.entity_type == "BANK_ACCOUNT_RF" for r in self.analyze(f"{heading} {value}")))

    def test_bank_context_json_key_and_business_precedence_are_source_local(self):
        value = "40702810654321098765"
        for key in ("Счёт", "Банк", "Р/с", "Банковский счёт владельца"):
            with self.subTest(key=key):
                hits = self.analyzer.analyze(value, "ru", context=[key])
                self.assertTrue(any(r.entity_type == "BANK_ACCOUNT_RF" and r.start == 0 and r.end == len(value) for r in hits))
        for key in ("Счёт на оплату", "Код изделия"):
            with self.subTest(key=key):
                self.assertFalse(any(r.entity_type == "BANK_ACCOUNT_RF" for r in self.analyzer.analyze(value, "ru", context=[key])))
        self.assertFalse(any(r.entity_type == "BANK_ACCOUNT_RF" for r in self.analyzer.analyze("12345", "ru", context=["Счёт"])))
        text = f"Счёт на оплату № {value}; Счёт: {value}, другой номер {value}"
        hits = [r for r in self.analyze(text) if r.entity_type == "BANK_ACCOUNT_RF"]
        start = text.index(value, text.index(value) + 1)
        self.assertEqual([(r.start, r.end) for r in hits], [(start, start + len(value))])
        text = f"Банк: {value}, другой номер {value}"
        hits = [r for r in self.analyze(text) if r.entity_type == "BANK_ACCOUNT_RF"]
        self.assertEqual([(r.start, r.end) for r in hits], [(text.index(value), text.index(value) + len(value))])
        self.assert_span("Банк: АО «Тестовый стенд»", "ORGANIZATION", "АО «Тестовый стенд»")
        self.assert_span(f"Банк | Сумма\n{value} | 100", "BANK_ACCOUNT_RF", value)

    def test_known_bank_value_does_not_require_a_new_source_label(self):
        from field_context import known_value_recognizer

        value = "40702810654321098765"
        hits = self.analyzer.analyze(value, "ru", ad_hoc_recognizers=[known_value_recognizer("BANK_ACCOUNT_RF", [value])])
        self.assertTrue(any(r.entity_type == "BANK_ACCOUNT_RF" and r.start == 0 and r.end == len(value) for r in hits))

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
        self.assert_covered(text, "LOCATION", address)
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

    def test_address_parts_stop_before_people_prices_and_second_address(self):
        first = "645321, г. Киров, ул. Учебная, д. 32, кв. 8"
        second = "654321, г. Казань, ул. Лесная, д. 14, офис 6"
        text = f"Адрес доставки: {first}. Получит Серов Виктор; цена 42000. Другой адрес: {second}."
        self.assert_covered(text, "LOCATION", first)
        self.assert_covered(text, "LOCATION", second)
        ranges = [r for r in self.analyze(text) if r.entity_type == "LOCATION"]
        self.assertFalse(any("Серов" in text[r.start:r.end] or "42000" in text[r.start:r.end] for r in ranges))
        self.assertFalse(any(r.start < text.index(second) and r.end > text.index(second) for r in ranges))

    def test_email_address_word_suffix_and_isolated_amount_are_not_postal(self):
        for text in ("Его адрес для схем: scheme@unit.example.invalid. Заказать 125000 деталей.", "Адрес для схем: scheme@unit.example.invalid. Заказать 125000 деталей.", "Имен, адресов и персональных реквизитов здесь нет.", "Адрес пока неизвестен, резерв 125000 рублей."):
            with self.subTest(text=text):
                self.assertFalse(any(r.entity_type == "LOCATION" for r in self.analyze(text)))

    def test_company_stops_at_sentence_without_a_catalogue_of_next_roles(self):
        text = "Плательщик: ООО «Проверочный стенд». Финансовый координатор: Серов Виктор Семёнович."
        self.assert_span(text, "ORGANIZATION", "ООО «Проверочный стенд»")
        self.assertFalse(any("координатор" in text[r.start:r.end] for r in self.analyze(text)))

    def test_account_without_colon_and_unambiguous_invoice_keep_local_meaning(self):
        value = "40817810212345678904"
        for label in ("Расчётный счёт", "Корреспондентский счёт", "Лицевой счёт", "Расчётный счёт №"):
            with self.subTest(label=label):
                text = f"Счёт на оплату № {value}; {label} {value}"
                hits = [r for r in self.analyze(text) if r.entity_type == "BANK_ACCOUNT_RF"]
                self.assertEqual([(r.start, r.end) for r in hits], [(text.rindex(value), len(text))])
        self.assert_span(f"Счёт: {value}", "BANK_ACCOUNT_RF", value)

    def test_plain_csv_unknown_columns_and_repeated_cells_keep_source_offsets(self):
        company = "Пробная мастерская Север"
        text = f"Получатель;Организация;Примечание;Сумма\n{company};{company};обычное замечание;5000\n{company};;второе замечание;6000"
        hits = [r for r in self.analyze(text) if r.entity_type == "ORGANIZATION"]
        starts = [i for i in range(len(text)) if text.startswith(company, i)]
        self.assertEqual(sorted((r.start, r.end) for r in hits), [(i, i + len(company)) for i in starts])
        self.assertFalse(any("замечание" in text[r.start:r.end] for r in self.analyze(text)))

    def test_quoted_csv_rows_do_not_claim_decoded_source_positions(self):
        for row in ('"Пробная; мастерская";Серов Виктор;5000', '"Пробная мастерская;Серов Виктор;5000'):
            text = "Компания;Представитель;Сумма\n" + row
            with self.subTest(row=row):
                self.assertFalse(any(r.entity_type in {"PERSON", "ORGANIZATION"} for r in self.analyze(text)))

    def test_same_category_csv_headers_preserve_columns_and_empty_values(self):
        for header, row, kind, values in (("Компания;Поставщик;Примечание", "Пробная мастерская;Северный стенд;обычное", "ORGANIZATION", ("Пробная мастерская", "Северный стенд")), ("ИНН;КПП;Примечание", "3405073817;563201842;обычное", "SENSITIVE", ("3405073817", "563201842"))):
            text = header + "\n" + row + "\n;" + values[1] + ";вторая строка"
            with self.subTest(header=header):
                fields = [f for f in source_fields(text) if f.kind == kind]
                expected = [(text.index(values[0]), text.index(values[0]) + len(values[0])), (text.index(values[1]), text.index(values[1]) + len(values[1])), (text.rindex(values[1]), text.rindex(values[1]) + len(values[1]))]
                self.assertEqual([(f.start, f.end) for f in fields], expected)

    def test_explicit_prose_address_slot_keeps_unknown_tail_and_sentence_boundary(self):
        address = "654321, г. Киров, ул. Учебная, д. 33, павильон Л"
        text = f"Нужен объект по адресу {address}. Приглашения отправить завтра, купить 47 тетрадей по 390 рублей."
        self.assert_covered(text, "LOCATION", address)
        self.assertFalse(any("Приглашения" in text[r.start:r.end] or "390" in text[r.start:r.end] for r in self.analyze(text)))

    def test_declared_sensitive_values_do_not_require_counts_checksums_or_grouping(self):
        cases = (("ИНН физического лица", "INN_RU", "12  34\t5О 678"), ("Банковский счёт сотрудника", "BANK_ACCOUNT_RF", "1234   5678 9О12 3456 789"), ("Карта подотчётного сотрудника", "CREDIT_CARD", "1234  567  8901 23"), ("КПП организации", "KPP_RU", "56AО  AB  12"))
        for label, entity, value in cases:
            text = f"🙂 {label}: {value}; Сумма: 150000 рублей; дата 03.12.2026."
            with self.subTest(entity=entity):
                self.assert_span(text, entity, value)
                self.assertFalse(any("150000" in text[r.start:r.end] or "03.12.2026" in text[r.start:r.end] for r in self.analyze(text)))

    def test_sensitive_numeric_prose_and_multiline_field_stop_at_real_boundaries(self):
        passport = "12  34  567890"
        text = f"В заявке указан паспорт сопровождающего {passport}. Оплатить 150000 рублей до 03.12.2026."
        self.assert_span(text, "PASSPORT_RF", passport)
        self.assertFalse(any("150000" in text[r.start:r.end] for r in self.analyze(text)))
        value = "1234  5678\n9012  3456  7890"
        text = f"Банковский счёт владельца:\n{value}\nСумма: 150000 рублей"
        self.assert_span(text, "BANK_ACCOUNT_RF", value)
        self.assertFalse(any("150000" in text[r.start:r.end] for r in self.analyze(text)))
        text = "ИНН владельца: 12  34567  Начисление: 150000  Дата: 03.12.2026"
        self.assert_span(text, "INN_RU", "12  34567")
        self.assertFalse(any("150000" in text[r.start:r.end] or "03.12.2026" in text[r.start:r.end] for r in self.analyze(text)))

    def test_customer_field_is_a_company_value_without_a_legal_form(self):
        from field_context import known_value_recognizer

        company = "Учебная мастерская Восток"
        for separator in (":", "—", "–"):
            text = f"Заказчик {separator} {company}. ИНН: 12О  345."
            with self.subTest(separator=separator):
                self.assert_span(text, "ORGANIZATION", company)
                self.assert_span(text, "INN_RU", "12О  345")
        person = "Серов Виктор Семёнович"
        text = f"Заказчик — {person}."
        # Supply an existing person fact at the native registry seam; this
        # exercises field precedence without loading or mocking a NER model.
        results = self.analyzer.analyze(text, "ru", ad_hoc_recognizers=[known_value_recognizer("PERSON", [person])])
        self.assertTrue(any(r.entity_type == "PERSON" and text[r.start:r.end] == person for r in results))
        self.assertFalse(any(r.entity_type == "ORGANIZATION" for r in results))

    def test_unloading_fields_keep_the_whole_address_and_next_sentence(self):
        address = "654321, г. Киров, ул. Учебная, д. 42, корпус 8, помещение 17"
        for label in ("Место разгрузки", "Адрес разгрузки"):
            for separator in (":", "—", "–"):
                text = f"{label} {separator} {address}. Доставить завтра 470 изделий."
                with self.subTest(label=label, separator=separator):
                    self.assert_covered(text, "LOCATION", address)
                    self.assertFalse(any("Доставить" in text[r.start:r.end] or "470" in text[r.start:r.end] for r in self.analyze(text)))

    def test_dash_declares_complete_ocr_values_and_wrapped_numeric_continuation(self):
        for separator in ("—", "–"):
            for label, entity, value in (("ИНН", "INN_RU", "12О  AB  345"), ("Банковский счёт", "BANK_ACCOUNT_RF", "1234   5678\n90О1  234")):
                text = f"{label} {separator}\n{value}\nСумма: 7400"
                with self.subTest(separator=separator, entity=entity):
                    self.assert_span(text, entity, value)
                    self.assertFalse(any("7400" in text[r.start:r.end] for r in self.analyze(text)))
        self.assert_span("ИНН — Заказ — 12345", "INN_RU", "Заказ — 12345")

    def test_unloading_address_letter_does_not_consume_the_next_sentence(self):
        address = "654321, г. Киров, ул. Учебная, д. 42, павильон 8, сектор Г"
        text = f"🙂\nМесто разгрузки: {address}. Эскиз подготовить завтра."
        self.assert_covered(text, "LOCATION", address)
        self.assertFalse(any("Эскиз" in text[r.start:r.end] for r in self.analyze(text)))

    def test_dash_inside_a_company_is_not_a_new_field_or_business_exemption(self):
        company = "АО «Заказчик — Север 42»"
        for text in (company, f"Компания: {company}", 'АО «Заказ —\nсборка 42»'):
            with self.subTest(text=text):
                raw = RecognizerResult("ORGANIZATION", 0, len(text), 0.85)
                output = SourceFieldContextEnhancer().enhance_using_context(text, [raw], None, [])
                start = text.index("АО")
                self.assertEqual([(r.start, r.end) for r in output], [(start, len(text))])
                self.assertFalse(any(f.kind == "BUSINESS" for f in source_fields(text)))

    def test_dash_in_prose_does_not_declare_a_company_or_address(self):
        for text in ("Обсудили заказчик — учебная мастерская.", "Проверили адрес — место ещё неизвестно."):
            with self.subTest(text=text):
                self.assertEqual(source_fields(text), [])


if __name__ == "__main__":
    unittest.main()

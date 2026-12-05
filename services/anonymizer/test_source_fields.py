"""Native rule/context regressions on values outside either historical holdout."""

import unittest

from presidio_analyzer import AnalyzerEngine, RecognizerResult
from presidio_analyzer.nlp_engine import NoOpNlpEngine
from presidio_ru_recognizers import inn10
from presidio_ru_recognizers.checksums import ogrn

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

    def document_repeats(self, text, anchors, subjects=(), other=(), enhancer=None):
        import spacy
        from presidio_analyzer.nlp_engine import NlpArtifacts

        # Native annotations at the existing model boundary, without NER weights.
        doc = spacy.blank("ru").make_doc(text)
        for value, pos, dep, head_pos in subjects:
            token = next(token for token in doc if token.idx == text.rindex(value))
            token.pos_, token.dep_ = pos, dep
            token.head = doc[token.i + 1]
            token.head.pos_ = head_pos
        artifacts = NlpArtifacts([], doc, [token.idx for token in doc], [], None, "ru")
        raw = [RecognizerResult("ORGANIZATION", text.index(value), text.index(value) + len(value), .85,
               recognition_metadata={RecognizerResult.RECOGNIZER_NAME_KEY: "SpacyRecognizer"}) for value in anchors]
        raw.extend(other)
        output = (enhancer or SourceFieldContextEnhancer()).enhance_using_context(text, raw, artifacts, [])
        return output

    def test_document_exact_quoted_core_completes_partial_ner_without_changing_it(self):
        company, core = 'ООО «Учебный Атлас»', 'Учебный Атлас'
        text = f'{company} согласовало заявку. {core} передал материалы.'
        start = text.rindex(core)
        person = RecognizerResult("PERSON", text.rindex("Атлас"), text.rindex("Атлас") + 5, .73)
        output = self.document_repeats(text, [company], other=[person])
        self.assertTrue(any(r.entity_type == "ORGANIZATION" and (r.start, r.end) == (start, start + len(core)) for r in output))
        self.assertIn(person, output)
        self.assertEqual((person.entity_type, person.score), ("PERSON", .73))

    def test_document_potential_short_names_do_not_infer_meaning_from_pos_or_role(self):
        company = 'АО «Ручей Сервис»'
        for alias in ("Ручей", "Сервис"):
            for pos, dep, head in (("PROPN", "nsubj", "VERB"),
                                   ("NOUN", "nsubj", "VERB"),
                                   ("PROPN", "obj", "VERB"),
                                   ("PROPN", "nsubj", "NOUN")):
                with self.subTest(alias=alias, pos=pos, dep=dep, head=head):
                    text = f'{company} приняло заказ. {alias} передаёт материалы.'
                    output = self.document_repeats(text, [company], [(alias, pos, dep, head)])
                    self.assertTrue(any(r.start == text.rindex(alias) and r.entity_type == "ORGANIZATION" for r in output))

    def test_document_potential_names_preserve_lowercase_boundaries_but_count_uppercase_extra(self):
        for company, ordinary, potential in (('ООО «Учебная Практика»', 'обычная практика полезна. Практика показывает результат.', "Практика"),
                                             ('АО «Медный Контур»', 'контур детали изменился. Контур ограничивает площадь.', "Контур"),
                                             ('ПАО «Новый Проём»', 'Проёмы надо измерить; новый проём готов.', None),
                                             ('ООО «Ручей Сервис»', 'Ручейки текут рядом.', None)):
            with self.subTest(company=company):
                text = f'{company} упомянуто в письме. {ordinary}'
                output = self.document_repeats(text, [company])
                added = [r for r in output if r.start >= len(company)]
                self.assertEqual([text[r.start:r.end] for r in added], [potential] if potential else [])
                # These fixture uses are ordinary, not established companies.
                # Their masked characters are an explicit policy cost, not TP.
                self.assertEqual(sum(sum(c.isalnum() for c in text[r.start:r.end]) for r in added),
                                 len(potential) if potential else 0)

    def test_document_repeats_require_a_complete_real_org_legal_quote_anchor(self):
        for first, entity, end in (('ПЛАН «Учебный Атлас»', "ORGANIZATION", None),
                                   ('ООО «Учебный Атлас»', "PERSON", None),
                                   ('ООО «Учебный Атлас»', "ORGANIZATION", 12),
                                   ('ООО «Учебный Атлас"', "ORGANIZATION", None)):
            with self.subTest(first=first, entity=entity, end=end):
                text = first + '. Учебный Атлас передал материалы.'
                raw = RecognizerResult(entity, 0, end or len(first), .85,
                    recognition_metadata={RecognizerResult.RECOGNIZER_NAME_KEY: "SpacyRecognizer"})
                output = self.document_repeats(text, [], other=[raw])
                self.assertFalse(any(r.start >= len(first) for r in output))

    def test_document_short_forms_do_not_choose_between_shared_company_components(self):
        for companies, alias in ((['ООО «Ручей Сервис»', 'АО «Ручей Мост»'], "Ручей"),
                                 (['ООО «Сигнал»', 'АО «Сигнал»'], "Сигнал")):
            with self.subTest(companies=companies):
                text = '. '.join(companies) + f'. {alias} передаёт материалы.'
                output = self.document_repeats(text, companies, [(alias, "PROPN", "nsubj", "VERB")])
                self.assertFalse(any(r.start == text.rindex(alias) for r in output))
                self.assertEqual({text[r.start:r.end] for r in output if r.entity_type == "ORGANIZATION"}, set(companies))

    def test_document_repeats_do_not_retype_a_separate_person(self):
        company, person = 'ООО «Учебный Атлас»', 'Атлас Игорь Петрович'
        text = f'{company}. {person} передаёт материалы.'
        start = text.index(person)
        raw = RecognizerResult("PERSON", start, start + len(person), .85)
        output = self.document_repeats(text, [company], [("Атлас", "PROPN", "nsubj", "VERB")], other=[raw])
        self.assertIn(raw, output)
        self.assertFalse(any(r.entity_type == "ORGANIZATION" and r.start >= start for r in output))

    def test_document_candidates_do_not_reach_an_earlier_occurrence_or_next_document(self):
        company, core = 'ООО «Лунный Атлас»', 'Лунный Атлас'
        enhancer = SourceFieldContextEnhancer()
        first = f'{core} передал материалы. {company} подтвердило заявку. {core} получило ответ.'
        output = self.document_repeats(first, [company], enhancer=enhancer)
        self.assertFalse(any(r.start == 0 for r in output))
        self.assertTrue(any(r.start == first.rindex(core) for r in output))
        second = f'{core} передал материалы.'
        self.assertEqual(self.document_repeats(second, [], enhancer=enhancer), [])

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

    def test_inline_child_heading_does_not_borrow_the_next_line_for_its_parent(self):
        phone, email, account = "+7 (999) 246-80-12", "boundary@example.org", "40702810654321098765"
        text = (f"Контакт получателя: телефон {phone}, e-mail {email}. "
                f"Расчётный счёт исполнителя: {account}.\nОсмотр завершён завтра.")
        self.assertFalse(any(f.kind == "PERSON" for f in source_fields(text)))
        self.assert_covered(text, "PHONE_RF", phone)
        self.assert_covered(text, "EMAIL_ADDRESS", email)
        self.assert_covered(text, "BANK_ACCOUNT_RF", account)
        # A physically standalone heading still owns its next source line.
        person = "Виктор Леонидович Громов"
        standalone = f"Контактное лицо:\n{person}\nСумма: 2500"
        self.assert_span(standalone, "PERSON", person)
        self.assertFalse(any("2500" in standalone[r.start:r.end] for r in self.analyze(standalone)))

    def test_complete_quoted_company_bounds_prose_without_a_later_person(self):
        company, recipient = 'ООО «Учебная форма»', 'АО «Пробный получатель»'
        for heading in ("Плательщик", "Поставщик:"):
            text = f"{heading} {company} просит получателя {recipient} вернуть 2750 руб. по заказу AB-150."
            with self.subTest(heading=heading):
                field = next(f for f in source_fields(text) if f.kind == "ORGANIZATION")
                self.assertEqual(text[field.start:field.end], company)
                self.assert_span(text, "ORGANIZATION", company)
                # Retain representative raw DTOs at the native context seam:
                # one crossing ORG and a distinct second company, no PERSON.
                start, other_start = text.index(company), text.index(recipient)
                raw = RecognizerResult("ORGANIZATION", start, len(text) - 1, .85)
                other = RecognizerResult("ORGANIZATION", other_start, other_start + len(recipient), .73)
                output = SourceFieldContextEnhancer().enhance_using_context(text, [raw, other], None, [])
                self.assertEqual([(r.start, r.end) for r in output],
                                 [(start, start + len(company)), (other_start, other_start + len(recipient))])
                self.assertEqual((raw.entity_type, raw.score, other.entity_type, other.score),
                                 ("ORGANIZATION", .85, "ORGANIZATION", .73))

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

    def test_document_number_exclusion_follows_clipping_of_observed_overgrown_org(self):
        company = "АО «Испытательный прибор»"
        person = "Зотов Пётр Ильич"
        text = f"АВАНСОВЫЙ ОТЧЁТ № 01872\nОрганизация {company}\nСотрудник {person}\nИНН: 12О AB 345"
        # Retain the observed native DTO shape: ORG starts at the report title,
        # includes its ordinary ID and stops inside the actual company's quote.
        # This checks field boundaries, not neural recognition quality.
        raw = RecognizerResult("ORGANIZATION", 0, text.index(company) + len(company) - 1, 0.85)
        known_person = RecognizerResult("PERSON", text.index(person), text.index(person) + len(person), 0.85)
        field_owner = next(r for r in self.analyzer.registry.recognizers if r.name == "SignedFieldRecognizer")
        declared = field_owner.analyze(text, field_owner.supported_entities)
        output = SourceFieldContextEnhancer().enhance_using_context(text, [raw, known_person, *declared], None, [])
        self.assertTrue(any(r.entity_type == "ORGANIZATION" and text[r.start:r.end] == company for r in output))
        self.assertTrue(any(r.entity_type == "PERSON" and text[r.start:r.end] == person for r in output))
        self.assertTrue(any(r.entity_type == "INN_RU" and text[r.start:r.end] == "12О AB 345" for r in output))
        start = text.index("01872")
        self.assertFalse(any(r.start < start + 5 and start < r.end for r in output))

    def test_request_id_is_ordinary_but_untyped_names_are_not_document_ids(self):
        value = "DOC-78142"
        text = f"Запрос {value} от 12.05.2028. Нужен только просмотр."
        raw = RecognizerResult("ORGANIZATION", text.index(value), text.index(value) + len(value), 0.85)
        self.assertEqual(SourceFieldContextEnhancer().enhance_using_context(text, [raw], None, []), [])
        name = "Красная мастерская"
        text = f"Запрос {name}."
        raw = RecognizerResult("ORGANIZATION", text.index(name), text.index(name) + len(name), 0.85)
        output = SourceFieldContextEnhancer().enhance_using_context(text, [raw], None, [])
        self.assertEqual([(r.start, r.end) for r in output], [(text.index(name), text.index(name) + len(name))])

    def test_document_words_and_digits_inside_real_company_are_not_subtracted(self):
        for company in ('АО «Запрос 12345»', 'АО «Авансовый отчёт № 12345»', 'АО «Северный\nЗапрос 12345»', 'АО «Северный\nАвансовый отчёт № 12345»'):
            with self.subTest(company=company):
                raw = RecognizerResult("ORGANIZATION", 0, len(company), 0.85)
                output = SourceFieldContextEnhancer().enhance_using_context(company, [raw], None, [])
                self.assertEqual([(r.start, r.end) for r in output], [(0, len(company))])

    def test_typed_multiline_values_dominate_nested_document_id_candidates(self):
        value = "Запрос 12345"
        for heading, entity in (("Компания", "ORGANIZATION"), ("ИНН", "INN_RU"), ("Банковский счёт", "BANK_ACCOUNT_RF")):
            text = f"{heading}:\n{value}"
            with self.subTest(heading=heading):
                self.assert_span(text, entity, value)
                self.assertFalse(any(f.kind == "BUSINESS" for f in source_fields(text)))

    def test_bare_company_slot_requires_typed_line_and_quoted_abbreviation(self):
        company = "АБВ «Учебный стенд»"
        self.assert_span(f"Организация {company}", "ORGANIZATION", company)
        for text in ("Организация подготовила отчёт без номера.", f"Для организации {company} готово письмо.", "Организация абв «Учебный стенд»"):
            with self.subTest(text=text):
                self.assertFalse(any(f.kind == "ORGANIZATION" for f in source_fields(text)))

    def test_crossing_person_is_bounded_before_company_context_and_keeps_table_columns(self):
        for separator in ("|", "\t"):
            person = "Серов Виктор Семёнович"
            company = "Учебная мастерская Восток"
            text = separator.join(("Слушатель", "Организация", "Роль")) + "\n" + separator.join((person, company, "наблюдатель"))
            # Observed spaCy DTO shape: PERSON continues through the company
            # cell. Its pre-clipping coverage is not a fact about that company.
            raw = RecognizerResult("PERSON", text.index(person), text.index(company) + len(company), 0.85)
            field_owner = next(r for r in self.analyzer.registry.recognizers if r.name == "SignedFieldRecognizer")
            declared = field_owner.analyze(text, field_owner.supported_entities)
            for result in declared:
                result.recognition_metadata = {RecognizerResult.RECOGNIZER_NAME_KEY: field_owner.name}
            with self.subTest(separator=separator):
                output = SourceFieldContextEnhancer().enhance_using_context(text, [raw, *declared], None, [])
                self.assertTrue(any(r.entity_type == "PERSON" and text[r.start:r.end] == person for r in output))
                self.assertTrue(any(r.entity_type == "ORGANIZATION" and text[r.start:r.end] == company for r in output))
                self.assertFalse(any(separator in text[r.start:r.end] or "наблюдатель" in text[r.start:r.end] for r in output))

    def test_partial_person_in_table_stops_at_its_cell_before_context_is_derived(self):
        person, company = "Серова Анна Викторовна", "Пробная мастерская Запад"
        text = f"Слушатель | Организация | Роль\n{person} | {company} | оператор"
        raw = RecognizerResult("PERSON", text.index("Викторовна"), text.index(company) + len(company), 0.85)
        fields = self.analyzer.analyze(text, "ru")
        output = SourceFieldContextEnhancer().enhance_using_context(text, [raw, *fields], None, [])
        self.assertTrue(any(r.entity_type == "ORGANIZATION" and text[r.start:r.end] == company for r in output))
        self.assertFalse(any("|" in text[r.start:r.end] or "оператор" in text[r.start:r.end] for r in output))

    def test_declared_company_cannot_engulf_its_separate_representative(self):
        company, person = 'АО «Учебный стенд»', 'Серов Виктор Семёнович'
        text = f'Поставщик: {company} в лице уполномоченного {person}, действующего по поручению № Р-12.'
        org_start, person_start = text.index(company), text.index(person)
        field_owner = next(r for r in self.analyzer.registry.recognizers if r.name == "SignedFieldRecognizer")
        declared = field_owner.analyze(text, field_owner.supported_entities)
        for result in declared:
            result.recognition_metadata = {RecognizerResult.RECOGNIZER_NAME_KEY: field_owner.name}
        native_org = RecognizerResult("ORGANIZATION", org_start, org_start + len(company), 0.85,
            recognition_metadata={RecognizerResult.RECOGNIZER_NAME_KEY: "SpacyRecognizer"})
        native_person = RecognizerResult("PERSON", person_start, person_start + len(person), 0.85,
            recognition_metadata={RecognizerResult.RECOGNIZER_NAME_KEY: "SlovnetRecognizer"})
        overgrown_org = RecognizerResult("ORGANIZATION", org_start, len(text) - 1, 0.85,
            recognition_metadata={RecognizerResult.RECOGNIZER_NAME_KEY: "SlovnetRecognizer"})
        output = SourceFieldContextEnhancer().enhance_using_context(text, [native_org, native_person, overgrown_org, *declared], None, [])
        self.assertTrue(any(r.entity_type == "ORGANIZATION" and text[r.start:r.end] == company for r in output))
        self.assertTrue(any(r.entity_type == "PERSON" and text[r.start:r.end] == person for r in output))
        self.assertFalse(any("уполномоченного" in text[r.start:r.end] or "Р-12" in text[r.start:r.end] for r in output))
        self.assertFalse(any(r.entity_type == "ORGANIZATION" and r.start < person_start + len(person) and person_start < r.end for r in output))

    def test_person_inside_company_quote_does_not_create_a_company_end(self):
        company, person = 'АО «Серов Виктор Семёнович»', 'Серов Виктор Семёнович'
        text = f'Компания: {company}.'
        start = text.index(company)
        native_org = RecognizerResult("ORGANIZATION", start, start + len(company), 0.85,
            recognition_metadata={RecognizerResult.RECOGNIZER_NAME_KEY: "SpacyRecognizer"})
        native_person = RecognizerResult("PERSON", text.index(person), text.index(person) + len(person), 0.85,
            recognition_metadata={RecognizerResult.RECOGNIZER_NAME_KEY: "SlovnetRecognizer"})
        output = SourceFieldContextEnhancer().enhance_using_context(text, [native_org, native_person], None, [])
        self.assertTrue(any(r.entity_type == "ORGANIZATION" and text[r.start:r.end] == company for r in output))


    def test_decoded_canonical_requisite_keys_declare_only_their_own_leaf(self):
        for key, entity, value in (("inn", "INN_RU", "8724 O51 093"), ("kpp", "KPP_RU", "5623O1842"),
                                   ("ogrn", "OGRN", "12799O0000421"), ("bik", "BIK_RU", "04990O157"),
                                   ("account", "BANK_ACCOUNT_RF", "40702 810 3 9999 OOO0421"),
                                   ("correspondent_account", "BANK_ACCOUNT_RF", "301O181O19999OOO0157")):
            with self.subTest(key=key):
                output = self.analyzer.analyze(value, "ru", context=[key])
                self.assertTrue(any(r.entity_type == entity and r.start == 0 and r.end == len(value) for r in output))
        for key in ("card_ref", "order_ref", "product_ref", "planned_units"):
            with self.subTest(key=key):
                self.assertFalse(any(r.entity_type == "BANK_ACCOUNT_RF" for r in self.analyzer.analyze("40702810654321098765", "ru", context=[key])))
        for key, entity, value in (("legal_name", "ORGANIZATION", "АО «Учебный стенд»"),
                                   ("short_name", "ORGANIZATION", "Стенд"),
                                   ("registered_address", "LOCATION", "654321, г. Киров, ул. Учебная, д. 42, блок 8")):
            with self.subTest(key=key):
                self.assertTrue(any(r.entity_type == entity and r.start == 0 and r.end == len(value)
                                    for r in self.analyzer.analyze(value, "ru", context=[key])))

    def test_transfer_account_declares_signed_ocr_without_opening_invoice_numbers(self):
        value = "40817 810 4 9999 000O482"
        self.assert_span(f"Счёт для перечисления: {value}; Код проекта: 2080", "BANK_ACCOUNT_RF", value)
        self.assertFalse(any(r.entity_type == "BANK_ACCOUNT_RF" for r in self.analyze(f"Счёт на оплату № {value}")))
        self.assertFalse(any(r.entity_type == "BANK_ACCOUNT_RF" for r in self.analyze(value)))

    def test_printed_rf_headings_preserve_values_and_original_offsets(self):
        cases = (("И H H", "INN_RU", "12О  48 73"),
                 ("К П П", "KPP_RU", "56AО  AB  21"),
                 ("Б И K", "BIK_RU", "04О 77 125"),
                 ("О Г Р H", "OGRN", "12777О0000317"),
                 ("О Г Р H И П", "OGRNIP", "32777О000000317"),
                 ("С H И Л C", "SNILS", "123-ООО-49 0"),
                 ("ПАCП0РT", "PASSPORT_RF", "46 О2 731845"),
                 ("p / c", "BANK_ACCOUNT_RF", "40817 810 2 ОООО 00421"))
        for label, entity, value in cases:
            with self.subTest(label=label):
                text = f"🙂\n{label}: {value}; Код детали: Z-928"
                self.assert_span(text, entity, value)
                self.assertTrue(any(f.entity == entity and (f.start, f.end) ==
                                    (text.index(value), text.index(value) + len(value))
                                    for f in source_fields(text)))
                # The same owner interprets immediate keys and typed columns.
                output = self.analyzer.analyze(value, "ru", context=[label])
                self.assertTrue(any(r.entity_type == entity and (r.start, r.end) == (0, len(value)) for r in output))
                table = f"{label}\tСумма\n{value}\t7300"
                self.assert_span(table, entity, value)
                self.assertFalse(any("7300" in table[r.start:r.end] for r in self.analyze(table)))

    def test_rf_heading_equivalence_does_not_change_bare_validators_or_business_ids(self):
        value = next(f"127991234567{d}" for d in range(10) if not ogrn(f"127991234567{d}"))
        self.assertFalse(any(r.entity_type == "OGRN" for r in self.analyze(value)))
        self.assert_span(f"О Г Р H: {value}", "OGRN", value)
        ordinary = "40702810654321098765"
        for text in (ordinary, f"Код заказа: {ordinary}", f"Счёт на оплату № {ordinary}",
                     "Код детали: ПАСП0РТ-Г17"):
            with self.subTest(text=text):
                self.assertFalse(any(r.entity_type in {"BANK_ACCOUNT_RF", "PASSPORT_RF"} for r in self.analyze(text)))

    def test_inline_sensitive_dash_keeps_account_scope_local(self):
        ordinary, private = "40702810654321098765", "40817 810 2 ОООО 00421"
        for label in ("расчётный счёт получателя", "р / c"):
            text = f"Код заказа: {ordinary}; исходный {label} — {private}."
            with self.subTest(label=label):
                self.assert_span(text, "BANK_ACCOUNT_RF", private)
                start = text.index(ordinary)
                self.assertFalse(any(r.entity_type == "BANK_ACCOUNT_RF" and r.start < start + len(ordinary)
                                     and start < r.end for r in self.analyze(text)))
        self.assertFalse(any(r.entity_type == "BANK_ACCOUNT_RF" for r in
                             self.analyze(f"В письме счёт — {ordinary}.")))

    def test_explicit_city_values_keep_plaintext_json_and_table_bounds(self):
        city, person, ordinary = "Учебноград", "Виктор Леонидович Громов", "40702810654321098765"
        self.assert_span(f"Город:\n{city}\nСумма: 7300", "LOCATION", city)
        for key in ("city", "город"):
            output = self.analyzer.analyze(city, "ru", context=[key])
            self.assertTrue(any(r.entity_type == "LOCATION" and (r.start, r.end) == (0, len(city)) for r in output))
        for key in ("city_id", "city_ref", "код города"):
            self.assertFalse(any(r.entity_type == "LOCATION" for r in self.analyzer.analyze(city, "ru", context=[key])))
        text = f"Контактное лицо\tГород\tКод заказа\n{person}\t{city}\t{ordinary}"
        self.assert_span(text, "LOCATION", city)
        raw = RecognizerResult("PERSON", text.index(person), text.index(city) + len(city), .73)
        declared = self.analyze(text)
        output = SourceFieldContextEnhancer().enhance_using_context(text, [raw, *declared], None, [])
        self.assertEqual((raw.start, raw.end, raw.entity_type, raw.score),
                         (text.index(person), text.index(person) + len(person), "PERSON", .73))
        self.assertTrue(any(r.entity_type == "LOCATION" and text[r.start:r.end] == city for r in output))
        self.assertFalse(any(ordinary in text[r.start:r.end] for r in output))

    def test_address_introducer_colon_keeps_the_full_declared_value(self):
        address = "654321, г. Учебный, ул. Лабораторная, д. 9, секция 12"
        text = f"Объект расположен по адресу: {address}. Передать 28 чертежей."
        self.assert_span(text, "LOCATION", address)
        self.assertFalse(any("Передать" in text[r.start:r.end] or "28" in text[r.start:r.end] for r in self.analyze(text)))

    def test_numeric_continuation_cannot_take_the_prefix_of_an_ordinary_word(self):
        value = "1234 5678\n90О1 234"
        for ordinary in ("Обработка завершена завтра.", "Invoice prepared tomorrow.", "O_ordinary stays public."):
            text = f"Банковский счёт:\n{value}\n{ordinary}"
            with self.subTest(ordinary=ordinary):
                self.assert_span(text, "BANK_ACCOUNT_RF", value)
                start = text.index(ordinary)
                self.assertFalse(any(r.start < len(text) and start < r.end for r in self.analyze(text)))

    def test_bare_numeric_address_slot_keeps_wrapped_tail_and_next_sentence(self):
        address = "654321, г. Киров, ул. Учебная,\nд. 42, блок Г, техническое помещение 8"
        text = f"Объект АО «Учебный стенд», адрес {address}. Передать 47 тетрадей."
        self.assert_covered(text, "LOCATION", address)
        self.assertFalse(any("Передать" in text[r.start:r.end] for r in self.analyze(text)))
        self.assertFalse(any(f.kind == "LOCATION" for f in source_fields("Новый адрес выбирает заказчик завтра.")))

    def test_untyped_plain_table_bounds_native_spans_and_structured_address_tail(self):
        text = "Кто сегодня | Точка встречи | Наша отметка\nСеров Виктор Семёнович, Учебный стенд | 654321, г. Киров, ул. Учебная, д. 42, блок 8 | 470"
        cells = [f for f in source_fields(text) if f.kind == "BOUNDARY"]
        self.assertEqual(len(cells), 3)
        address = cells[1]
        owner = {RecognizerResult.RECOGNIZER_NAME_KEY: "NatashaAddressRecognizer"}
        parts = [RecognizerResult("LOCATION", address.start, address.start + 6, .8, recognition_metadata=owner),
                 RecognizerResult("LOCATION", text.index("г. Киров"), text.index("г. Киров") + len("г. Киров"), .8, recognition_metadata=owner),
                 RecognizerResult("LOCATION", text.index("д. 42"), text.index("д. 42") + 5, .8, recognition_metadata=owner)]
        person = RecognizerResult("PERSON", cells[0].start, len(text), .85)
        output = SourceFieldContextEnhancer().enhance_using_context(text, [person, *parts], None, [])
        self.assertEqual(person.end, cells[0].end)
        self.assertEqual(max(r.end for r in output if r.entity_type == "LOCATION"), address.end)
        self.assertFalse(any(text[r.start:r.end].endswith("470") for r in output))

    def test_untyped_table_does_not_extend_address_over_a_separate_person(self):
        text = "Где встречаемся | Наша отметка\n654321, г. Киров, Серов Виктор Семёнович | 470"
        address = next(f for f in source_fields(text) if f.kind == "BOUNDARY")
        owner = {RecognizerResult.RECOGNIZER_NAME_KEY: "NatashaAddressRecognizer"}
        parts = [RecognizerResult("LOCATION", address.start, address.start + 6, .8, recognition_metadata=owner),
                 RecognizerResult("LOCATION", text.index("г. Киров"), text.index("г. Киров") + len("г. Киров"), .8, recognition_metadata=owner)]
        person = RecognizerResult("PERSON", text.index("Серов"), address.end, .85)
        SourceFieldContextEnhancer().enhance_using_context(text, [*parts, person], None, [])
        self.assertEqual(parts[-1].end, text.index("г. Киров") + len("г. Киров"))


if __name__ == "__main__":
    unittest.main()

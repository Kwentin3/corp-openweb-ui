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

    def test_native_phone_parser_keeps_landline_grouping_mobile_and_source_offsets(self):
        for value in ("+7(8442)61-23-45", "8 (8442) 61-23-45",
                      "+7 (495) 123-45-67", "+7 926 123-45-67"):
            with self.subTest(value=value):
                text = f"🙂 Связаться по {value}. Осмотр завершён."
                results = [r for r in self.analyzer.analyze(text, "ru") if r.entity_type == "PHONE_RF"]
                self.assertEqual([(r.start, r.end) for r in results],
                                 [(text.index(value), text.index(value) + len(value))])
                self.assertEqual(results[0].recognition_metadata["recognizer_name"], "PhoneRecognizer")

    def test_native_phone_validation_does_not_replace_explicit_ocr_or_business_scope(self):
        for text in ("Без подписи 12345678901.", "Связаться по +7 (0000) 00-00-00.",
                     "Сумма 250000; дата 12.03.2028; версия 1.2.3.",
                     "Код заказа: 84951234567; артикул 40702810987654321098"):
            with self.subTest(text=text):
                self.assertFalse(any(entity == "PHONE_RF" for entity, _ in self.spans(text)))
        value = "+7 (О00) 12-О3-45"
        self.assertIn(("PHONE_RF", value), self.spans(f"Телефон: {value}; Сумма: 2500"))




class NativeAddressRoomPartsTest(unittest.TestCase):
    """Native part contracts; no model/factory or whole-field fallback."""

    @classmethod
    def setUpClass(cls):
        from address_recognizer import NatashaAddressRecognizer

        cls.recognizer = NatashaAddressRecognizer()

    def located(self, text):
        from presidio_analyzer import RecognizerResult

        city = "Казань"
        start = text.index(city)
        # Exact native context seam; a city seed is not permission to widen
        # the interval. The existing grammar cluster still owns every part.
        results = self.recognizer.enhance_using_context(
            text, [], [RecognizerResult("LOCATION", start, start + len(city), 0.85)], None
        )
        return {text[r.start:r.end] for r in results}

    def parts(self, text):
        return {text[r.start:r.end] for r in self.recognizer.analyze(text, ["LOCATION"])}

    def test_existing_office_address_parts_are_retained(self):
        text = "Адрес: 420000, г. Казань, ул. Лесная, д. 7, офис 3."
        self.assertTrue({"420000", "г. Казань", "ул. Лесная", "д. 7", "офис 3"} <= self.parts(text))

    def test_existing_apartment_address_parts_are_retained(self):
        text = "Адрес: г. Казань, ул. Лесная, д. 7, кв. 12."
        self.assertIn("кв. 12", self.parts(text))

    def test_premise_fact_has_native_shape_and_exact_unicode_offsets(self):
        text = "🙂 Место встречи: г. Казань, ул. Лесная, д. 7, помещение 17."
        matches = [p for p in self.recognizer.extractor(text) if p.fact.type == "помещение"]
        self.assertEqual(len(matches), 1)
        part = matches[0]
        self.assertEqual((part.start, part.stop), (text.index("помещение"), text.index("17") + 2))
        self.assertEqual((part.fact.type, part.fact.value), ("помещение", "17"))
        self.assertIn("помещение 17", self.located(text))

    def test_warehouse_part_follows_existing_structured_address(self):
        text = "Пункт встречи: г. Казань, ул. Лесная, д. 7, склад № 4."
        self.assertIn("склад № 4", self.located(text))

    def test_section_part_reuses_native_address_number(self):
        text = "Пункт встречи: г. Казань, пер. Садовый, д. 7, секция 4/2."
        self.assertIn("секция 4/2", self.located(text))

    def test_isolated_added_unit_is_not_an_address(self):
        self.assertEqual(self.parts("Адрес обращения: склад 2."), set())

    def test_two_added_units_cannot_establish_an_address(self):
        self.assertEqual(self.parts("Адрес обращения: помещение 2, секция 3."), set())

    def test_amount_or_index_plus_added_unit_cannot_establish_address(self):
        self.assertEqual(self.parts("Адрес согласования: бюджет 250000, склад 2."), set())

    def test_order_section_and_amount_remain_ordinary(self):
        self.assertEqual(self.parts("Адрес заявки: секция заказа 2, сумма 45000."), set())

    def test_city_plus_added_unit_is_not_a_structured_address(self):
        text = "Пункт встречи: г. Казань, склад 4."
        self.assertEqual(self.located(text), set())

    def test_separate_field_is_not_joined_to_address(self):
        text = "Адрес: г. Казань, ул. Лесная, д. 7; Заказ: склад 4."
        found = self.parts(text)
        self.assertIn("д. 7", found)
        self.assertNotIn("склад 4", found)

    def test_prose_prevents_added_tail_from_joining_address(self):
        text = "Пункт встречи: г. Казань, ул. Лесная, д. 7, после приёмки склад 4."
        found = self.located(text)
        self.assertIn("д. 7", found)
        self.assertNotIn("склад 4", found)

    def test_structural_unit_facts_keep_native_numbers_letters_and_exact_bounds(self):
        for value, kind in (("ворота 6", "ворота"), ("ангар Г", "ангар"),
                            ("аудитория 19", "аудитория"), ("кабинет 24", "кабинет"),
                            ("зал Б", "зал"), ("павильон 4/2", "павильон"),
                            ("блок 9А", "блок")):
            with self.subTest(value=value):
                text = f"🙂 Место встречи: г. Казань, ул. Лесная, д. 7, {value}."
                parts = [p for p in self.recognizer.extractor(text) if p.fact.type == kind]
                self.assertEqual([(p.start, p.stop) for p in parts],
                                 [(text.index(value), text.index(value) + len(value))])
                self.assertIsNotNone(parts[0].fact.value)
                self.assertIn(value, self.located(text))

    def test_meeting_room_is_a_native_numbered_room_only_inside_a_structured_address(self):
        for value in ("переговорная 8", "переговорной 12"):
            with self.subTest(value=value):
                text = f"🙂 Место встречи: г. Казань, ул. Лесная, д. 7, {value}."
                parts = [p for p in self.recognizer.extractor(text) if p.fact.type == "переговорная"]
                self.assertEqual([(p.start, p.stop) for p in parts],
                                 [(text.index(value), text.index(value) + len(value))])
                self.assertIsNotNone(parts[0].fact.value)
                self.assertIn(value, self.located(text))
        for text in ("Адрес обращения: переговорная 8.",
                     "Адрес согласования: 250000, переговорная 8.",
                     "Место встречи: г. Казань, переговорная 8."):
            with self.subTest(text=text):
                self.assertNotIn("переговорная 8", self.parts(text))
        for separator in (", после приёмки ", "; ", ". Серов Виктор Семёнович посетил "):
            text = f"Место встречи: г. Казань, ул. Лесная, д. 7{separator}переговорная 8."
            with self.subTest(separator=separator):
                found = self.located(text)
                self.assertIn("д. 7", found)
                self.assertNotIn("переговорная 8", found)

    def test_qualified_unnumbered_building_has_native_fact_without_invented_number(self):
        for value in ("лабораторный корпус", "технический корпус", "лабораторного корпуса"):
            with self.subTest(value=value):
                text = f"Место встречи: г. Казань, ул. Лесная, д. 7, {value}."
                parts = [p for p in self.recognizer.extractor(text) if p.fact.type == "корпус"]
                self.assertEqual([(p.start, p.stop, p.fact.value) for p in parts],
                                 [(text.index(value), text.index(value) + len(value), None)])
                self.assertIn(value, self.located(text))

    def test_qualified_building_does_not_lose_its_following_native_number(self):
        for value in ("технический корпус 12", "лабораторный корпус Б"):
            with self.subTest(value=value):
                text = f"Место встречи: г. Казань, ул. Лесная, д. 7, {value}."
                parts = [p for p in self.recognizer.extractor(text) if p.fact.type == "корпус"]
                self.assertEqual([(p.start, p.stop) for p in parts],
                                 [(text.index(value), text.index(value) + len(value))])
                self.assertIsNotNone(parts[0].fact.value)
                self.assertIn(value, self.located(text))

    def test_qualified_building_requires_agreement_and_does_not_consume_person(self):
        for value in ("лабораторная корпус", "технические корпус", "Иванов корпус"):
            with self.subTest(value=value):
                text = f"Место встречи: г. Казань, ул. Лесная, д. 7, {value}."
                self.assertFalse(any(p.fact.type == "корпус" for p in self.recognizer.extractor(text)))
                self.assertNotIn(value, self.located(text))

    def test_new_units_and_unnumbered_buildings_cannot_establish_address(self):
        for value in ("ангар Б, аудитория 19", "250000, ворота 6",
                      "лабораторный корпус, зал Б", "250000, технический корпус"):
            with self.subTest(value=value):
                self.assertEqual(self.parts(f"Адрес обращения: {value}."), set())
        for value in ("ангар Б, кабинет 24", "лабораторный корпус", "технический корпус, зал Б"):
            with self.subTest(value=value):
                self.assertEqual(self.located(f"Место встречи: г. Казань, {value}."), set())

    def test_new_units_do_not_join_across_prose_semicolon_or_blank_paragraph(self):
        for separator in (", после разгрузки ", "; ", ",\n\n"):
            with self.subTest(separator=separator):
                text = f"Место встречи: г. Казань, ул. Лесная, д. 7{separator}ангар Б."
                found = self.located(text)
                self.assertIn("д. 7", found)
                self.assertNotIn("ангар Б", found)

    def test_new_address_parts_stop_before_next_sentence_and_unrelated_person(self):
        text = ("Место встречи: г. Казань, ул. Лесная, д. 7, кабинет 24. "
                "Получит Громов Виктор Павлович, аудитория 19.")
        found = self.located(text)
        self.assertIn("кабинет 24", found)
        self.assertFalse(any("Громов" in value or "аудитория" in value for value in found))



class NativeCityDatelineRepeatTest(unittest.TestCase):
    """Exact source CITY facts may recover place/date lines, not captions."""

    @classmethod
    def setUpClass(cls):
        from address_recognizer import NatashaAddressRecognizer
        from presidio_analyzer import RecognizerRegistry

        cls.recognizer = NatashaAddressRecognizer()
        registry = RecognizerRegistry(supported_languages=["ru"])
        registry.add_recognizer(cls.recognizer)
        cls.analyzer = AnalyzerEngine(
            registry=registry,
            nlp_engine=NoOpNlpEngine(models=[{"lang_code": "ru", "model_name": ""}]),
            supported_languages=["ru"],
            context_aware_enhancer=SourceFieldContextEnhancer(),
        )

    def starts_at(self, text, start):
        return [r for r in self.analyzer.analyze(text, "ru") if r.start == start]

    def test_dateline_before_native_city_keeps_registered_owner(self):
        text = "Казань, 21.02.2027\nАдрес: г. Казань, ул. Лесная, д. 7."
        found = self.starts_at(text, 0)
        self.assertEqual([(r.start, r.end, r.entity_type) for r in found], [(0, 6, "LOCATION")])
        self.assertEqual(found[0].recognition_metadata["recognizer_identifier"], self.recognizer.id)

    def test_dateline_after_native_city_is_recovered(self):
        text = "Адрес: г. Казань, ул. Лесная, д. 7.\nКазань, 21.02.2027"
        start = text.rindex("Казань")
        self.assertEqual([(r.start, r.end) for r in self.starts_at(text, start)], [(start, start + 6)])

    def test_unicode_source_offsets_are_preserved(self):
        text = "🙂\nКазань, 21.02.2027\nАдрес: г. Казань, ул. Лесная, д. 7."
        self.assertEqual([(r.start, r.end) for r in self.starts_at(text, 2)], [(2, 8)])

    def test_complete_multiword_native_city_is_reused(self):
        text = "Нижний Новгород, 21.02.2027\nАдрес: г. Нижний Новгород, ул. Лесная, д. 7."
        self.assertEqual([(r.start, r.end) for r in self.starts_at(text, 0)], [(0, 15)])

    def test_unknown_caption_does_not_authorize_city_repeat(self):
        text = "Пункт оформления: Казань\nАдрес: г. Казань, ул. Лесная, д. 7."
        self.assertEqual(self.starts_at(text, text.index("Казань")), [])

    def test_ordinary_product_field_keeps_city_homograph(self):
        text = "Товар: Орёл.\nАдрес: г. Орёл, ул. Лесная, д. 7."
        self.assertEqual(self.starts_at(text, text.index("Орёл")), [])

    def test_ordinary_prose_keeps_city_homograph(self):
        text = "Орёл сидел на ветке.\nАдрес: г. Орёл, ул. Лесная, д. 7."
        self.assertEqual(self.starts_at(text, 0), [])

    def test_dateline_without_qualified_city_anchor_is_not_inferred(self):
        text = "Казань, 21.02.2027\nАдрес обращения: склад 2."
        self.assertEqual(self.starts_at(text, 0), [])

    def test_partial_native_city_is_not_a_literal_alias(self):
        text = "Новгород, 21.02.2027\nАдрес: г. Нижний Новгород, ул. Лесная, д. 7."
        self.assertEqual(self.starts_at(text, 0), [])

    def test_city_spelling_is_not_normalized_into_source(self):
        text = "Орел, 21.02.2027\nАдрес: г. Орёл, ул. Лесная, д. 7."
        self.assertEqual(self.starts_at(text, 0), [])

    def test_typed_person_value_is_not_relabelled_as_city(self):
        text = "Представитель:\nКазань, 21.02.2027\nАдрес: г. Казань, ул. Лесная, д. 7."
        self.assertEqual(self.starts_at(text, text.index("Казань")), [])

if __name__ == "__main__":
    unittest.main()

"""Targeted controls for the narrowed personal-data scope, without NER weights."""

import unittest

from presidio_analyzer import AnalyzerEngine, RecognizerResult
from presidio_analyzer.nlp_engine import NoOpNlpEngine

from detector import create_registry
from field_context import PUBLIC_OCCURRENCE_TYPES, SourceFieldContextEnhancer, known_value_recognizer


class PersonalFieldScopeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.analyzer = AnalyzerEngine(
            registry=create_registry(), supported_languages=["ru"],
            nlp_engine=NoOpNlpEngine(models=[{"lang_code": "ru", "model_name": ""}]),
            context_aware_enhancer=SourceFieldContextEnhancer(),
        )

    def analyze(self, text, **kwargs):
        return self.analyzer.analyze(text, "ru", **kwargs)

    def spans(self, text, **kwargs):
        return {(result.entity_type, text[result.start:result.end])
                for result in self.analyze(text, **kwargs) if result.entity_type not in PUBLIC_OCCURRENCE_TYPES}

    def test_signed_account_lists_and_correspondent_account(self):
        first, second = "123456789", "987654321"
        for heading, separator in (("«Пример»Л/сч  \n", ","), ("Л/с: ", ", "), ("л/сч. ", ",")):
            with self.subTest(heading=heading):
                text = f"{heading}{first}{separator}{second})\nСумма: 7300"
                self.assertEqual(self.spans(text), {("BANK_ACCOUNT_RF", first), ("BANK_ACCOUNT_RF", second)})
        text = f"Лицевой счёт {first}, 7300 рублей к оплате."
        self.assertEqual(self.spans(text), {("BANK_ACCOUNT_RF", first)})
        for separator, value, tail in ((", ", "987 654 321", ""), (", ", second, " — основной"),
                                       (", ", "АБ-987654", ""), (",\n  ", "987О54321", "")):
            with self.subTest(value=value):
                text = f"Л/с: {first}{separator}{value}{tail}"
                self.assertEqual(self.spans(text), {("BANK_ACCOUNT_RF", first), ("BANK_ACCOUNT_RF", value)})
        text = f"Л/с: {first}, 01.02.2026, сумма 300 рублей"
        self.assertEqual(self.spans(text), {("BANK_ACCOUNT_RF", first)})
        account = "30101810000001234567"
        for label in ("р/с", "к/с", "Кор/с", "Кор.сч.", "Кор / сч"):
            with self.subTest(label=label):
                self.assertEqual(self.spans(f"{label} {account} \nСрок: 3 дня"), {("BANK_ACCOUNT_RF", account)})
        for label in ("К.С.", "Код_Кор/с", "Корпус"):
            with self.subTest(label=label):
                self.assertFalse(self.spans(f"{label} {account}"))

    def test_quoted_bank_is_not_an_ocr_number_continuation(self):
        value = "40702810654321098765"
        for label in ("Р/С ", "Р/С: "):
            self.assertEqual(self.spans(f'{label}{value} ООО «Банк»'), {("BANK_ACCOUNT_RF", value)})

    def test_inline_and_wrapped_bank_captions(self):
        number = "40702810654321098765"
        for caption in ("В заметке л/с ", "Получатель, р/с \n  ", "ЕКС ", "Номер казначейского счета\n"):
            with self.subTest(caption=caption):
                text = f"{caption}{number} в банке"
                self.assertEqual(self.spans(text), {("BANK_ACCOUNT_RF", number)})
        value = "12345Х67890"
        text = f"(получатель л/с {value})\nУкажите договор и л/с {value}."
        self.assertEqual(sorted((r.start, r.end) for r in self.analyze(text) if r.entity_type == "BANK_ACCOUNT_RF"),
                         [(start, start + len(value)) for start in (text.index(value), text.rindex(value))])
        self.assertFalse(self.spans("Мощность 150 л/с при 6000 об/мин"))

    def test_account_between_number_and_prose(self):
        for caption, number, tail in (
            ("Договор № 42 Л/сч ", "40702810654321098765", ""),
            ("Квартира 23 л/сч\n", "123456789", ""),
            ("ЕКС ", "40102810045370000002", " открыт в банке"),
            ("Л/сч ", "123456789", " от 10.02.2026"),
            ("Квартира 23 л/с ", "123 ОО 456", " оформлен"),
            ("Л/с получателя ", "123456789", " открыт"),
            ("Лицевой счёт ", "704 АБ981-22", " в отделении банка"),
            ("Л/с ", "12\t034QW56", " действует с 01.02.2026"),
            ("Л/с ", "123 456 АБ981-22", " в банке"),
            ("Л/с ", "123 АБ981 456", " от 10.02.2026"),
            ("Л/сч ", "712 ОО 34К56 78", " открыт"),
        ):
            with self.subTest(caption=caption):
                self.assertEqual(self.spans(caption + number + tail), {("BANK_ACCOUNT_RF", number)})

    def test_account_repeat_keeps_type_without_overriding_signed_phone(self):
        value = "9123456789"
        text = f"Лицевой счёт № {value}\nПовтор: {value}\nТелефон: {value}"
        results = self.analyze(text)
        self.assertEqual(sorted(r.start for r in results if r.entity_type == "BANK_ACCOUNT_RF"),
                         [text.index(value), text.index(value, text.index("\n"))])
        repeat = [r for r in results if r.start == text.index(value, text.index("\n"))]
        self.assertEqual(max(repeat, key=lambda r: r.score).entity_type, "BANK_ACCOUNT_RF")
        self.assertTrue(any(r.start == text.rindex(value) and r.entity_type == "PHONE_RF" for r in results))

    def test_bank_abbreviations_need_local_context(self):
        for label, value in (("ЛС", "12345678901"), ("КС", "30101810000001234567"), ("РС", "40702810654321098765")):
            with self.subTest(label=label):
                field = f"{label} {value}"
                self.assertEqual(self.spans(f"{field},\nБИК 044525225"), {("BANK_ACCOUNT_RF", value)})
                self.assertFalse(self.spans(f"БИК 044525225. Код проекта: {field}"))
                self.assertFalse(self.spans(field))
        text = "Банковские реквизиты: ЛС 12345678901, РС 40702810654321098765"
        self.assertEqual(self.spans(text), {("BANK_ACCOUNT_RF", "12345678901"),
                                            ("BANK_ACCOUNT_RF", "40702810654321098765")})
        self.assertEqual(self.spans("БИК 044525225, КС\n30101810000001234567"),
                         {("BANK_ACCOUNT_RF", "30101810000001234567")})
        self.assertEqual(self.spans("Банковские реквизиты:\nЛС:\n1234567890\nБИК 044525225"),
                         {("BANK_ACCOUNT_RF", "1234567890")})
        self.assertFalse(self.spans("КС\n30101810000001234567"))

    def test_empty_fields_do_not_bind_a_preposition_or_another_caption(self):
        for label in ("р/с", "Телефон:", "ИНН", "ОГРНИП", "Паспорт", "Адрес проживания"):
            with self.subTest(label=label):
                self.assertFalse(self.spans(f"{label}\nв\nк/с\nБИК"))

    def test_residence_parentheses_never_release_private_values(self):
        address = 'г. Омск, ул. Ленина, д. 3'
        for value in ('(тел. +7 999 123-45-67): ' + address, '(' + address + ')'):
            self.assertIn(('ADDRESS', value), self.spans('Адрес проживания ' + value))

    def test_residence_without_colon_and_following_terms(self):
        address = "654321, г. Киров, ул. Учебная, д. 42, кв. 7"
        for qualifier in ("до", "после"):
            with self.subTest(qualifier=qualifier):
                text = f"ИП Иванов Иван Иванович проживает по адресу {address}. Оплатить {qualifier} подписания."
                expected = (text.index(address), text.index(address) + len(address))
                results = self.analyze(text)
                self.assertEqual([(r.start, r.end) for r in results if r.entity_type == "ADDRESS"], [expected])
                self.assertTrue(any(r.entity_type == "PERSON" and text[r.start:r.end] == "Иванов Иван Иванович"
                                    for r in results))
                self.assertFalse(any(r.end > expected[1] for r in results))

    def test_explicit_personal_registration_and_bare_registration(self):
        address = "Тихая, 7, кв. 2"
        for heading in ("адрес регистрации физлица:", "адрес регистрации ИП:", "проживает по адресу"):
            with self.subTest(heading=heading):
                text = f"ИП Иванов Иван Иванович, {heading} {address}; Оплата после подписания."
                expected = (text.index(address), text.index(address) + len(address))
                results = self.analyze(text)
                self.assertEqual([(r.start, r.end) for r in results if r.entity_type == "ADDRESS"], [expected])
                self.assertTrue(any(r.entity_type == "PERSON" and text[r.start:r.end] == "Иванов Иван Иванович"
                                    for r in results))
                self.assertFalse(any(r.end > expected[1] for r in results))
        for heading in ("адрес регистрации:", "зарегистрирован по адресу"):
            for party in ("ИП Иванов Иван Иванович", "ООО «Учебная мастерская»"):
                for separator in (", ", "\n"):
                    with self.subTest(heading=heading, party=party, separator=separator):
                        text = f"{party}{separator}{heading} {address}; Оплата после подписания."
                        spans = self.spans(text)
                        self.assertFalse(any(entity in {"ADDRESS", "LOCATION"} for entity, _ in spans))
                        if party.startswith("ИП"):
                            self.assertIn(("PERSON", "Иванов Иван Иванович"), spans)

    def test_residence_caption_qualifiers(self):
        address = "г. Киров, ул. Речная, д. 22, кв. 4"
        for heading in ("Адрес места жительства (если отличается)",
                        "Адрес места жительства (регистрации) или места пребывания",
                        "Адрес проживания, почтовый индекс", "Адрес фактического места жительства"):
            with self.subTest(heading=heading):
                text = f"Адрес регистрации: ул. Полевая, 5\n{heading}: {address}\nСрок: 3 дня"
                self.assertEqual(self.spans(text), {("ADDRESS", address)})

    def test_explicit_address_and_exact_repetition(self):
        address = "Садовая, 12, кв. 3"
        text = f"Адрес проживания: {address}. Повтор адреса: {address}."
        results = self.analyze(text)
        expected = [(text.index(address), text.index(address) + len(address)),
                    (text.rindex(address), text.rindex(address) + len(address))]
        self.assertEqual(sorted((r.start, r.end) for r in results if r.entity_type == "ADDRESS"), expected)
        literal = known_value_recognizer("ADR", [address], name="KnownSession0")
        self.assertIn(("ADR", address), self.spans(f"Доставка: {address}", ad_hoc_recognizers=[literal]))

    def test_explicit_json_key_and_generic_company_fields(self):
        address = "Садовая, 12, кв. 3"
        self.assertIn(("ADDRESS", address), self.spans(address, context=["адрес проживания"]))
        self.assertIn(("ADDRESS", address), self.spans(address, context=["residential_address"]))
        self.assertIn(("ADDRESS", address), self.spans(f"Адрес проживания физического лица: {address}"))
        compound = f"| № | Сведения |\n| 1 | Адрес проживания: {address} |"
        self.assertIn(("ADDRESS", address), self.spans(compound))
        self.assertFalse(any(entity in {"ADDRESS", "LOCATION"} for entity, _
                             in self.spans(address, context=["registered_address"])))
        text = "Организация: ООО «Учебная мастерская»; Адрес офиса: Складская, 4; Адрес поставки: Новая, 5."
        self.assertFalse(any(entity in {"ORGANIZATION", "LOCATION", "ADDRESS"} for entity, _ in self.spans(text)))

    def test_signed_valid_inn_overrides_only_the_local_phone_guess(self):
        value = "9123456784"
        text = f"ИНН {value} КПП 770701001\nТелефон: {value}"
        self.assertEqual([(r.entity_type, r.start, r.end) for r in self.analyze(text)],
                         [("PHONE_RF", text.rindex(value), len(text))])
        self.assertEqual(self.spans(value), {("PHONE_RF", value)})
        self.assertEqual(self.spans(f"ИНН ИП: {value}"), {("INN_RU", value)})
        self.assertIn(("INN_RU", "9123456785"), self.spans("ИНН: 9123456785"))

    def test_corporate_intrinsic_ids_and_personal_ocr_remain_distinct(self):
        text = "ИНН: 7707083893; КПП: 770701001; БИК: 044525225; ОГРН: 1027700132195"
        self.assertFalse(any(entity in {"INN_RU", "KPP_RU", "BIK_RU", "OGRN"}
                             for entity, _ in self.spans(text)))
        for label, entity, value in (
            ("ИНН физлица", "INN_RU", "7707083893"),
            ("ИНН ИП", "INN_RU", "7707083893"),
            ("ИНН", "INN_RU", "7707083892"),
            ("ОГРН", "OGRN", "1027700132194"),
            ("ОГРНИП", "OGRNIP", "1027700132195"),
            ("ИНН", "INN_RU", "12О AB 345"),
            ("ИНН", "INN_RU", "770708389301"),
            ("ОГРН", "OGRN", "12777О0000317"),
            ("ОГРНИП", "OGRNIP", "32777О000000317"),
            ("Паспорт", "PASSPORT_RF", "45 О5 6789О1"),
            ("Паспортные данные", "PASSPORT_RF", "12 34 567890"),
            ("Телефон", "PHONE_RF", "+7 925 234-56-78"),
            ("Почта", "EMAIL_ADDRESS", "person@example.org"),
        ):
            with self.subTest(label=label, value=value):
                self.assertIn((entity, value), self.spans(f"{label}: {value}"))
        self.assertIn(("INN_RU", "7707083893"), self.spans("7707083893", context=["ИНН физлица"]))
        self.assertIn(("INN_RU", "7707083893"), self.spans("ИП Иванов Иван Иванович, ИНН: 7707083893"))

    def test_empty_passport_component_captions_are_not_values(self):
        for caption in ("Серия:", "Номер:"):
            self.assertFalse(self.spans(f"Паспорт РФ\n{caption}\nАдрес регистрации:"))
        self.assertEqual(self.spans("Паспорт РФ\nСерия: 12О4, Номер: 987654"),
                         {("PASSPORT_RF", "12О4"), ("PASSPORT_RF", "987654")})

    def test_partial_neural_guess_in_dotted_address_component(self):
        import spacy
        from presidio_analyzer.nlp_engine import NlpArtifacts

        text = "Фактический адрес: г. Омск,\nЗападный пр., С.З., 42\nПодпись: Орлов А.Б."
        doc = spacy.blank("ru").make_doc(text)
        artifacts = NlpArtifacts([], doc, [t.idx for t in doc], [], None, "ru")
        results = [RecognizerResult("PERSON", text.index(v), text.index(v) + len(v), .85,
                   recognition_metadata={RecognizerResult.RECOGNIZER_NAME_KEY: "SlovnetRecognizer"})
                   for v in (".З.", "Орлов А.Б.")]
        output = SourceFieldContextEnhancer().enhance_using_context(
            text, results, artifacts, self.analyzer.registry.recognizers)
        self.assertEqual([text[r.start:r.end] for r in output], ["Орлов А.Б."])

    def test_ordinary_entity_does_not_suppress_independent_person(self):
        text = "ООО «Учебная мастерская», Иванов Иван Иванович"
        name = "Иванов Иван Иванович"
        start = text.index(name)
        person = RecognizerResult("PERSON", start, start + len(name), .85,
            recognition_metadata={RecognizerResult.RECOGNIZER_NAME_KEY: "SpacyRecognizer"})
        company = RecognizerResult("ORGANIZATION", 0, len(text), .85,
            recognition_metadata={RecognizerResult.RECOGNIZER_NAME_KEY: "SlovnetRecognizer"})
        output = SourceFieldContextEnhancer().enhance_using_context(text, [company, person], None, [])
        self.assertEqual([(r.entity_type, r.start, r.end) for r in output],
                         [("PERSON", start, start + len(name))])

    def test_same_sentence_business_clause_boundary(self):
        address = "Тихая, 7, кв. 2"
        for heading in ("проживает по адресу", "адрес регистрации ИП:"):
            with self.subTest(heading=heading):
                text = f"ИП Иванов Иван Иванович {heading} {address}, обязуется оплатить до подписания."
                expected = (text.index(address), text.index(address) + len(address))
                results = self.analyze(text)
                self.assertEqual([(r.start, r.end) for r in results if r.entity_type == "ADDRESS"], [expected])
                self.assertFalse(any(r.end > expected[1] for r in results))


if __name__ == "__main__":
    unittest.main()

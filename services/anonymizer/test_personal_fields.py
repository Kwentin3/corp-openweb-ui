"""Targeted controls for the narrowed personal-data scope, without NER weights."""

import unittest

from presidio_analyzer import AnalyzerEngine, RecognizerResult
from presidio_analyzer.nlp_engine import NoOpNlpEngine

from detector import create_registry
from field_context import SourceFieldContextEnhancer, known_value_recognizer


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
                for result in self.analyze(text, **kwargs)}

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
            ("Телефон", "PHONE_RF", "+7 925 234-56-78"),
            ("Почта", "EMAIL_ADDRESS", "person@example.org"),
        ):
            with self.subTest(label=label, value=value):
                self.assertIn((entity, value), self.spans(f"{label}: {value}"))
        self.assertIn(("INN_RU", "7707083893"), self.spans("7707083893", context=["ИНН физлица"]))
        self.assertIn(("INN_RU", "7707083893"), self.spans("ИП Иванов Иван Иванович, ИНН: 7707083893"))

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

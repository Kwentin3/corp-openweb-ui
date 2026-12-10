"""Native field-boundary contract and actual Slovnet integration regressions."""

import os
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from presidio_analyzer import RecognizerResult

from address_recognizer import NatashaAddressRecognizer
from detector import SlovnetRecognizer, create_analyzer


class NerFieldBoundaryTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.analyzer = create_analyzer(Path(os.environ["ANONYMIZER_MODEL_DIR"]))
        cls.ner = next(item for item in cls.analyzer.registry.recognizers if isinstance(item, SlovnetRecognizer))
        cls.address = next(item for item in cls.analyzer.registry.recognizers if isinstance(item, NatashaAddressRecognizer))

    def enhance_org(self, text, raw, locations):
        output = self.analyzer.context_aware_enhancer.enhance_using_context(text, [raw, *locations], None, self.analyzer.registry.recognizers)
        return [r for r in output if r.entity_type == "ORGANIZATION"]

    def test_overgrown_org_stops_only_at_confirmed_new_field(self):
        company = 'АО «Лесной\nкомбинат»'
        text = company + '\nАдрес: г. Киров, ул. Ленина, д. 9.'
        # A native provider DTO represents the observed overgrown-ORG defect.
        # The correction and the confirming address detector both execute for
        # real; no NER/model method is mocked to claim recognition quality.
        raw = RecognizerResult("ORGANIZATION", 0, text.index("Киров"), 0.85)
        fields = self.address.analyze(text, ["LOCATION"])
        self.assertTrue(fields)
        output = self.enhance_org(text, raw, fields)
        self.assertEqual(text[output[0].start:output[0].end], company)
        self.assertIn("\n", text[output[0].start:output[0].end])

    def test_multiline_company_without_address_field_is_unchanged(self):
        text = 'АО «Транспортный\nузел»'
        raw = RecognizerResult("ORGANIZATION", 0, len(text), 0.85)
        output = self.enhance_org(text, raw, [])
        self.assertEqual((output[0].start, output[0].end), (0, len(text)))

    def test_unlabelled_location_cannot_authorize_org_clipping(self):
        text = 'АО «Транспортный\nузел»\nг. Омск'
        raw = RecognizerResult("ORGANIZATION", 0, len(text), 0.85)
        location = RecognizerResult("LOCATION", text.index("Омск"), len(text), 0.85)
        output = self.enhance_org(text, raw, [location])
        self.assertEqual((output[0].start, output[0].end), (0, len(text)))

    def test_actual_model_keeps_a_wrapped_company_and_its_field_boundary(self):
        company = 'ПАО «Газпром\nнефть»'
        for suffix in (' подписало договор.', '\nАдрес: г. Казань, ул. Баумана, д. 10.'):
            text = company + suffix
            with self.subTest(address=bool(suffix.startswith('\n'))):
                raw = self.ner.analyze(text, ["ORGANIZATION"])
                self.assertTrue(any('\n' in text[item.start:item.end] for item in raw))
                output = [item for item in self.analyzer.analyze(text, "ru") if item.entity_type == "ORGANIZATION"]
                covered = {index for item in output for index in range(item.start, item.end)}
                self.assertTrue(all(index in covered for index, char in enumerate(company) if char.isalnum()))
                if suffix.startswith('\n'):
                    self.assertFalse(any('Адрес' in text[item.start:item.end] for item in output))
                else:
                    self.assertEqual([(item.start, item.end) for item in output], [(item.start, item.end) for item in raw])

    def test_ready_name_grammar_completes_partial_span_without_new_subject(self):
        name = "Сидоров Пётр Николаевич"
        other = "Волков Олег Сергеевич"
        text = f"🙂 Для {name} подготовлено письмо; {other} получит копию."
        start = text.index("Пётр")
        raw = RecognizerResult("PERSON", start, start + len("Пётр Николаевич"), 0.85)
        completed = self.ner.complete_person_names(text, [raw])
        self.assertEqual([text[r.start:r.end] for r in completed], [name])
        self.assertEqual(self.ner.complete_person_names(text, []), [])

    def test_rule_completion_keeps_two_adjacent_subjects_separate(self):
        first, second = "Иванов Максим Андреевич", "Петров Денис Олегович"
        text = f"{first}; {second}"
        raw = [RecognizerResult("PERSON", text.index(value), text.index(value) + len(value), 0.85) for value in ("Максим Андреевич", "Денис Олегович")]
        completed = self.ner.complete_person_names(text, raw)
        self.assertEqual([text[r.start:r.end] for r in completed], [first, second])

    def test_party_role_can_be_person_but_ip_keeps_nested_company_and_name(self):
        name = "Иванов Максим Андреевич"
        text = f"Покупатель: {name}.\nПоставщик: ИП Петров Денис Олегович."
        results = self.analyzer.analyze(text, "ru")
        self.assertFalse(any(r.entity_type == "ORGANIZATION" and text[r.start:r.end] == name for r in results))
        self.assertTrue(any(r.entity_type == "PERSON" and name in text[r.start:r.end] for r in results))
        self.assertTrue(any(r.entity_type == "ORGANIZATION" and "ИП Петров Денис Олегович" == text[r.start:r.end] for r in results))
        self.assertTrue(any(r.entity_type == "PERSON" and "Петров Денис Олегович" == text[r.start:r.end] for r in results))

    def test_complete_native_name_fact_is_detected_in_a_table(self):
        name = "Кузнецова Снежана Анатольевна"
        text = f"| Фамилия и имя | Команда |\n| {name} | Группа 4 |"
        facts = list(self.ner.full_names(text))
        self.assertIn(name, [text[m.start:m.stop] for m in facts])
        output = self.analyzer.analyze(text, "ru", entities=["PERSON"])
        self.assertTrue(any(text[r.start:r.end] == name for r in output))

    def test_ready_full_name_grammar_keeps_wrapped_source_offsets(self):
        name = "Сидорова\nЛариса Петровна"
        text = f"Сотрудник {name}\nПолучил письмо."
        self.assertIn(name, [text[m.start:m.stop] for m in self.ner.full_names(text)])
        output = self.analyzer.analyze(text, "ru", entities=["PERSON"])
        covered = {i for r in output for i in range(r.start, r.end)}
        start = text.index(name)
        self.assertTrue(all(i in covered for i in range(start, start + len(name)) if text[i].isalnum()))

    def test_full_name_rule_does_not_add_a_join_across_separate_paragraphs(self):
        text = "Иванов\n\nИван Иванович"
        native = {(r.start, r.stop) for r in self.ner.ner(text).spans if r.type == "PER"}
        output = self.ner.analyze(text, ["PERSON"])
        self.assertFalse(any("\n\n" in text[r.start:r.end] for r in output if (r.start, r.end) not in native))

    def test_ner_location_supplies_context_for_native_address_parts(self):
        address = "680000, г. Хабаровск, ул. Лесная, д. 8, офис 5"
        text = f"Доставить на {address}. Затем позвонить курьеру."
        output = self.analyzer.analyze(text, "ru")
        covered = {i for r in output if r.entity_type == "LOCATION" for i in range(r.start, r.end)}
        start = text.index(address)
        self.assertTrue(all(i in covered for i in range(start, start + len(address)) if text[i].isalnum()))
        self.assertFalse(any(text[r.start:r.end].find("Затем") >= 0 for r in output))

    def test_location_context_does_not_expand_a_city_or_an_isolated_index(self):
        for text in ("В Омске обсудили план работ.", "В Омске обсудили заказ 123456 и срок поставки."):
            with self.subTest(text=text):
                native = self.ner.analyze(text, ["LOCATION"])
                self.assertTrue(native)
                self.assertEqual(self.address.enhance_using_context(text, [], native, None), [])

    def test_actual_ner_processes_person_at_end_of_5k_and_25k(self):
        name = "Иванов Иван Иванович"
        suffix = f" Подписал {name}."
        for length in (5000, 25000):
            text = ("План работ согласован. " * 2000)[:length - len(suffix)] + suffix
            with self.subTest(length=length):
                # Call the real NER owner directly: an email/rule hit at the
                # tail would not prove that the neural recognizer saw it.
                results = self.ner.analyze(text, ["PERSON"])
                covered = {i for r in results for i in range(r.start, r.end)}
                start = text.rindex(name)
                self.assertTrue(all(i in covered for i in range(start, start + len(name)) if text[i].isalnum()))


class SupplementalEntityScopeTest(unittest.TestCase):
    """Recognizer contract with fixed external NN output; not NER quality."""

    def recognizer(self, primary_entities=()):
        # Model loading is the external boundary. Execute the actual constructor
        # and analyze/filter contract with fixed decoded source-coordinate spans.
        with patch.object(SlovnetRecognizer, "load"):
            recognizer = SlovnetRecognizer(Path("unused-models"), primary_entities=primary_entities)
        recognizer.ner = lambda text: SimpleNamespace(spans=[
            SimpleNamespace(type="PER", start=0, stop=5),
            SimpleNamespace(type="ORG", start=6, stop=10),
            SimpleNamespace(type="LOC", start=11, stop=15),
        ])
        recognizer.full_names = lambda text: []
        recognizer.names = lambda text: []
        return recognizer

    def test_default_legacy_scope_retains_each_supported_type_and_source_bounds(self):
        recognizer = self.recognizer()
        output = recognizer.analyze("Антон Роща Омск", ["PERSON", "ORGANIZATION", "LOCATION"])
        self.assertEqual([(r.entity_type, r.start, r.end, r.score) for r in output],
                         [("PERSON", 0, 5, .85), ("ORGANIZATION", 6, 10, .85), ("LOCATION", 11, 15, .85)])

    def test_supplemental_scope_excludes_only_unowned_type_without_relabeling(self):
        recognizer = self.recognizer(["ORGANIZATION"])
        output = recognizer.analyze("Антон Роща Омск", ["PERSON", "ORGANIZATION", "LOCATION"],
                                    SimpleNamespace(tokens=["primary-NLP-token"]))
        self.assertEqual([(r.entity_type, r.start, r.end, r.score) for r in output],
                         [("PERSON", 0, 5, .85), ("LOCATION", 11, 15, .85)])

    def test_disjoint_request_does_not_invoke_a_model_outside_its_declared_scope(self):
        recognizer = self.recognizer(["ORGANIZATION"])
        def outside_scope(text):
            raise AssertionError("An excluded type must not invoke this model")
        recognizer.ner = outside_scope
        self.assertEqual(recognizer.analyze("Учебное название", ["ORGANIZATION"],
                                           SimpleNamespace(tokens=["primary-NLP-token"])), [])

    def test_native_noop_key_artifacts_keep_organization_detection(self):
        from presidio_analyzer.nlp_engine import NoOpNlpEngine

        recognizer = self.recognizer(["ORGANIZATION"])
        engine = NoOpNlpEngine(models=[{"lang_code": "ru", "model_name": ""}])
        engine.load()
        artifacts = engine.process_text("Антон Роща Омск", "ru")
        output = recognizer.analyze("Антон Роща Омск", ["ORGANIZATION"], artifacts)
        self.assertEqual([(r.entity_type, r.start, r.end, r.score) for r in output],
                         [("ORGANIZATION", 6, 10, .85)])


if __name__ == "__main__":
    unittest.main()

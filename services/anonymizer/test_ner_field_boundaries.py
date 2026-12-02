"""Native field-boundary contract and actual Slovnet integration regressions."""

import os
from pathlib import Path
import unittest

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


if __name__ == "__main__":
    unittest.main()

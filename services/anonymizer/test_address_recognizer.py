"""Native address gate: preserve complete clusters, avoid impossible work."""

import unittest
from unittest.mock import patch

from presidio_analyzer import RecognizerResult

from address_recognizer import NatashaAddressRecognizer, _ADDITIONAL_ROOM_TYPES
from field_context import Field


class NativeAddressGateTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.recognizer = NatashaAddressRecognizer()

    def spans(self, results):
        return {(result.start, result.end) for result in results}

    def test_every_ready_anchor_branch_still_reaches_full_extraction(self):
        # All ADDR_PART branches, plus the two local anchor extensions.
        # Each example is paired with a separate native city anchor.
        examples = (
            "420000", "000001", "РФ", "федеральный округ Центральный",
            "Республика Татарстан", "Пермский край", "Московская область",
            "Чукотский автономный округ", "Ленинский район", "Москва",
            "деревня Лесная", "село Лесное", "посёлок Лесной",
            "ул. Лесная", "проезд Лесной", "проспект Лесной",
            "переулок Лесной", "площадь Лесная", "шоссе Лесное",
            "набережная Лесная", "бульвар Лесной",
            "д. 7", "корпус 2", "строение 3", "офис 4", "кв. 5",
            "лабораторный корпус Г",
        )
        for example in examples:
            text = example + ", г. Казань"
            with self.subTest(example=example):
                native = list(self.recognizer.extractor(text))
                self.assertGreaterEqual(len(native), 2)
                self.assertTrue(self.recognizer._has_two_possible_anchors(text))
                results = self.recognizer._analyze_ranges(text, {(0, len(text))}, [])
                self.assertTrue(results)
                for part in native:
                    self.assertIn((part.start, part.stop), self.spans(results))

    def test_street_name_before_type_and_digit_free_address(self):
        for text in ("г. Казань, Лесная улица", "РФ, Москва"):
            with self.subTest(text=text):
                self.assertTrue(self.recognizer._has_two_possible_anchors(text))
                with patch.object(self.recognizer, "_has_two_possible_anchors", return_value=True):
                    baseline = self.recognizer._analyze_ranges(text, {(0, len(text))}, [])
                actual = self.recognizer._analyze_ranges(text, {(0, len(text))}, [])
                self.assertEqual(self.spans(baseline), self.spans(actual))
                self.assertTrue(actual)

    def test_single_bare_city_and_multiple_native_markers(self):
        self.assertFalse(self.recognizer._has_two_possible_anchors("Москва"))
        # A type word and bare name may permit a range with only one full part.
        # This safe false positive must not become a returned address.
        text = "г. Москва"
        self.assertTrue(self.recognizer._has_two_possible_anchors(text))
        self.assertEqual([], self.recognizer._analyze_ranges(text, {(0, len(text))}, []))
        self.assertTrue(self.recognizer._has_two_possible_anchors("г. Москва, ул. Лесная"))

    def test_abstract_network_and_country_context_avoid_full_extraction(self):
        texts = (
            "Электронный адрес: inbox@example.test; IP-адрес: 192.0.2.18.",
            "Соблюдаем законодательство Российской Федерации.",
            "Сведения: адрес регистрации; адрес электронной почты; гражданство.",
        )
        for text in texts:
            with self.subTest(text=text), patch.object(
                    self.recognizer, "extractor", side_effect=AssertionError("unnecessary full grammar")):
                # The owner receives the range even if another NER mistakes
                # some source text for a LOCATION.
                self.assertEqual([], self.recognizer._analyze_ranges(text, {(0, len(text))}, []))

    def test_mixed_network_country_and_physical_address_keep_source_spans(self):
        text = ("Электронный адрес inbox@example.test; IP-адрес 192.0.2.18; "
                "РФ, г. Казань, ул. Лесная, д. 7, помещение 17.")
        required = ("РФ", "г. Казань", "ул. Лесная", "д. 7", "помещение 17")
        results = self.recognizer.analyze(text, ["LOCATION"])
        # Razdel may separate the network and physical-address sentences.
        # The normal second phase receives the latter's native LOCATION.
        begin = text.index("РФ")
        trigger = RecognizerResult("LOCATION", begin, begin + 2, .85)
        results = self.recognizer.enhance_using_context(text, results, [trigger], None)
        covered = {index for result in results for index in range(result.start, result.end)}
        for value in required:
            begin = text.index(value)
            self.assertTrue(all(index in covered for index in range(begin, begin + len(value))
                                if text[index].isalnum()), value)
        self.assertTrue(all(text[result.start:result.end] not in
                            {"inbox@example.test", "192.0.2.18"} for result in results))

    def test_added_units_extend_a_cluster_but_cannot_supply_anchors(self):
        for kind in _ADDITIONAL_ROOM_TYPES:
            with self.subTest(kind=kind):
                isolated = "000001, " + kind + " 3"
                self.assertEqual([], self.recognizer._analyze_ranges(
                    isolated, {(0, len(isolated))}, []))
                text = "г. Казань, ул. Лесная, " + kind + " 3"
                results = self.recognizer._analyze_ranges(text, {(0, len(text))}, [])
                self.assertTrue(any(text[result.start:result.end] == kind + " 3"
                                    for result in results))

    def test_country_trigger_keeps_nearby_unlabelled_physical_address(self):
        text = "В РФ встречаемся: г. Казань, ул. Лесная, д. 7, склад 4."
        start = text.index("РФ")
        trigger = RecognizerResult("LOCATION", start, start + 2, .85)
        results = self.recognizer.enhance_using_context(text, [], [trigger], None)
        covered = {index for result in results for index in range(result.start, result.end)}
        for value in ("г. Казань", "ул. Лесная", "д. 7", "склад 4"):
            begin = text.index(value)
            self.assertTrue(all(index in covered for index in range(begin, begin + len(value))
                                if text[index].isalnum()), value)

    def test_repeated_fragment_reruns_city_protection_and_global_offsets(self):
        fragment = "г. Казань, ул. Лесная, д. 7"
        text = "Казань, 15.12.2026\n" + fragment
        start = len(text) - len(fragment)
        ranges = {(start, len(text))}
        public = self.recognizer._analyze_ranges(text, ranges, [])
        dateline = (0, len("Казань"))
        self.assertIn(dateline, self.spans(public))

        # The same native parts cannot authorize city propagation when the
        # current source fields protect that city as a private company value.
        city = text.index("Казань", start)
        protected = [Field("ORGANIZATION", city, city + len("Казань"), city)]
        private = self.recognizer._analyze_ranges(text, ranges, protected)
        self.assertNotIn(dateline, self.spans(private))
        self.assertEqual(self.spans(public) - {dateline}, self.spans(private))

        # Reusing relative facts must also preserve offsets in another source.
        prefix = "Справка.\n"
        shifted = self.recognizer._analyze_ranges(
            prefix + text, {(start + len(prefix), len(prefix + text))}, [])
        self.assertEqual({(a + len(prefix), b + len(prefix))
                          for a, b in self.spans(public)}, self.spans(shifted))


if __name__ == "__main__":
    unittest.main()

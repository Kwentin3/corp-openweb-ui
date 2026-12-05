"""Native Natasha address parts; never join first-to-last across source text."""

import re

from presidio_analyzer import EntityRecognizer, RecognizerResult
from razdel import sentenize

from field_context import source_fields


_ADDITIONAL_ROOM_TYPES = ("помещение", "склад", "секция")


class NatashaAddressRecognizer(EntityRecognizer):
    """Adapt ready ADDR_PART spans in address-context sentences/fields only."""

    def __init__(self, morph=None):
        self.morph = morph
        super().__init__(supported_entities=["LOCATION"], supported_language="ru")

    def load(self):
        from natasha.extractors import Extractor
        from natasha.grammars.addr import ADDR_PART, ADDR_VALUE, AddrPart, Room
        from pymorphy3 import MorphAnalyzer
        from yargy import or_, rule
        from yargy.predicates import normalized

        self.morph = self.morph or MorphAnalyzer()
        # Native Room/AddrPart facts and number grammar preserve the same
        # extractor result shape and untouched source coordinates.
        unit = rule(
            or_(*(rule(normalized(kind)).interpretation(Room.type.const(kind))
                  for kind in _ADDITIONAL_ROOM_TYPES)),
            ADDR_VALUE.interpretation(Room.number),
        ).interpretation(Room).interpretation(AddrPart.value)
        self.extractor = Extractor(
            or_(ADDR_PART, unit).interpretation(AddrPart), self.morph
        )

    def analyze(self, text, entities, nlp_artifacts=None):
        if "LOCATION" not in entities:
            return []
        # This stem only selects work; it never declares a word or paragraph an
        # address. The ready grammar owns all returned source spans. Unlabelled
        # locations continue to rely on the existing NER.
        ranges = {(s.start, s.stop) for s in sentenize(text) if re.search(r"\bадрес\w*\b", s.text, re.I)}
        ranges.update((f.start, f.end) for f in source_fields(text) if f.kind == "LOCATION")
        return self._analyze_ranges(text, ranges)

    def enhance_using_context(self, text, raw_recognizer_results, other_raw_recognizer_results, nlp_artifacts, context=None):
        # Native NER locations also supply address context. Parse only their
        # sentences, and return only grammar parts in the existing structured
        # clusters: a city mention alone cannot authorize a wider address span.
        locations = [r for r in other_raw_recognizer_results if r.entity_type == "LOCATION"]
        ranges = {(s.start, s.stop) for s in sentenize(text)
                  if any(r.start < s.stop and s.start < r.end for r in locations)
                  and not re.search(r"\bадрес\w*\b", s.text, re.I)}
        additions = self._analyze_ranges(text, ranges)
        for result in additions:
            result.recognition_metadata = {
                RecognizerResult.RECOGNIZER_IDENTIFIER_KEY: self.id,
                RecognizerResult.RECOGNIZER_NAME_KEY: self.name,
            }
        return [*raw_recognizer_results, *additions]

    def _analyze_ranges(self, text, ranges):
        accepted = set()
        for start, end in sorted(ranges):
            parts = list(self.extractor(text[start:end]))
            groups = []
            for part in parts:
                gap = "" if not groups else text[start + groups[-1][-1].stop:start + part.start]
                if not groups or not re.fullmatch(r"[\s,]*", gap) or re.search(r"\n[ \t]*\n", gap):
                    groups.append([])
                groups[-1].append(part)
            for group in groups:
                # Any six-digit integer can be a native Index. An isolated
                # amount/ID is not an address: require a structured cluster or
                # an index immediately preceding another native address part.
                # Added unit meanings extend an established native address;
                # they cannot make an amount/index or two units an address.
                anchors = [p for p in group if p.fact.type not in _ADDITIONAL_ROOM_TYPES]
                non_index = [p for p in anchors if p.fact.type != "индекс"]
                if len(non_index) < 2 and not (len(anchors) >= 2 and anchors[0].fact.type == "индекс" and non_index):
                    continue
                accepted.update((start + p.start, start + p.stop) for p in group)
        return [RecognizerResult("LOCATION", start, end, 0.8) for start, end in sorted(accepted)]

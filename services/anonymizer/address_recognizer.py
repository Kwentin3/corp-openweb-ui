"""Native Natasha address parts; never join first-to-last across source text."""

import re
from functools import lru_cache

from presidio_analyzer import EntityRecognizer, RecognizerResult
from razdel import sentenize

from field_context import known_value_recognizer, source_fields


_ADDITIONAL_ROOM_TYPES = (
    "помещение", "склад", "секция", "ворота", "ангар", "аудитория",
    "кабинет", "зал", "павильон", "блок", "переговорная",
)


class NatashaAddressRecognizer(EntityRecognizer):
    """Adapt ready ADDR_PART spans in address-context sentences/fields only."""

    def __init__(self, morph=None):
        self.morph = morph
        super().__init__(supported_entities=["LOCATION"], supported_language="ru")

    def load(self):
        from natasha.extractors import Extractor
        from natasha.grammars.addr import (
            ADDR_PART, ADDR_VALUE, INT, LETTER, AddrPart, Building, Index, Room,
            AUTO_OKRUG, BULVAR_WORDS, COUNTRY, DEREVNYA_WORDS, DOM_WORDS,
            FED_OKRUG_WORDS, GOROD_NAME, GOROD_WORDS, KORPUS_WORDS, KRAI_WORDS,
            KVARTIRA_WORDS, NABEREG_WORDS, OBLAST_WORDS, OFIS_WORDS,
            PEREULOK_WORDS, PLOSHAD_WORDS, POSELOK_WORDS, PROEZD_WORDS,
            PROSPEKT_WORDS, RAION_WORDS, RESPUBLIKA_ABBR, RESPUBLIKA_WORDS,
            SELO_WORDS, SHOSSE_WORDS, STREET_WORDS, STROENIE_WORDS,
        )
        from pymorphy3 import MorphAnalyzer
        from yargy import Parser, and_, not_, or_, rule
        from yargy.predicates import gram, length_eq, normalized
        from yargy.relations import gnc_relation

        self.morph = self.morph or MorphAnalyzer()
        # Native Room/AddrPart facts and number grammar preserve the same
        # extractor result shape and untouched source coordinates.
        # Natasha bounds Index numerically to 100000..999999. Retain the
        # printed six-digit value, including leading zeros, in its native fact;
        # the structured-address gate below still rejects isolated IDs/amounts.
        index = rule(and_(INT, length_eq(6))).interpretation(Index.value)
        index = index.interpretation(Index).interpretation(AddrPart.value)
        unit_value = or_(ADDR_VALUE, LETTER)
        unit = rule(
            or_(*(rule(normalized(kind)).interpretation(Room.type.const(kind))
                  for kind in _ADDITIONAL_ROOM_TYPES)),
            unit_value.interpretation(Room.number),
        ).interpretation(Room).interpretation(AddrPart.value)
        # A qualified building is a native adjective/noun fact with agreement,
        # not an arbitrary address tail. No missing building number is invented.
        # Keep a following native number inside the same fact when present.
        agreement = gnc_relation()
        adjective = rule(and_(
            gram("ADJF"), not_(or_(gram("Name"), gram("Surn"), gram("Patr")))
        )).match(agreement)
        building = rule(
            adjective,
            rule(and_(normalized("корпус"), gram("NOUN"))).match(agreement)
                .interpretation(Building.type.const("корпус")),
            unit_value.interpretation(Building.number).optional(),
        ).interpretation(Building).interpretation(AddrPart.value)
        self.extractor = Extractor(
            or_(ADDR_PART, index, unit, building).interpretation(AddrPart), self.morph
        )
        # Every accepted cluster needs two disjoint native anchors. Each has a
        # mandatory native type word, or a ready bare-place/index rule. This
        # deliberately permits extra candidates: only the unchanged full
        # extractor below can declare an address and return source spans.
        self.anchor_parser = Parser(or_(
            index, COUNTRY, FED_OKRUG_WORDS, RESPUBLIKA_WORDS, RESPUBLIKA_ABBR,
            KRAI_WORDS, OBLAST_WORDS, AUTO_OKRUG, RAION_WORDS,
            GOROD_WORDS, GOROD_NAME, DEREVNYA_WORDS, SELO_WORDS, POSELOK_WORDS,
            STREET_WORDS, PROEZD_WORDS, PROSPEKT_WORDS, PEREULOK_WORDS,
            PLOSHAD_WORDS, SHOSSE_WORDS, NABEREG_WORDS, BULVAR_WORDS,
            DOM_WORDS, KORPUS_WORDS, STROENIE_WORDS, OFIS_WORDS, KVARTIRA_WORDS,
        ), tokenizer=self.extractor.parser.tokenizer)

    def _has_two_possible_anchors(self, text):
        # extract() retains overlapping alternatives; findall() would select
        # one alternative and could hide a second, disjoint possible anchor.
        spans = sorted((m.span.stop, m.span.start)
                       for m in self.anchor_parser.extract(text))
        return bool(spans) and any(start >= spans[0][0]
                                   for _, start in spans[1:])

    @lru_cache(maxsize=256)
    def _extract_parts(self, fragment):
        # Only native relative parts are reusable; source protection is rerun.
        if not self._has_two_possible_anchors(fragment):
            return ()
        return tuple(self.extractor(fragment))

    def analyze(self, text, entities, nlp_artifacts=None):
        if "LOCATION" not in entities:
            return []
        # This stem only selects work; it never declares a word or paragraph an
        # address. The ready grammar owns all returned source spans. Unlabelled
        # locations continue to rely on the existing NER.
        ranges = {(s.start, s.stop) for s in sentenize(text) if re.search(r"\bадрес\w*\b", s.text, re.I)}
        fields = source_fields(text, nlp_artifacts=nlp_artifacts)
        ranges.update((f.start, f.end) for f in fields if f.kind == "LOCATION")
        return self._analyze_ranges(text, ranges, fields)

    def enhance_using_context(self, text, raw_recognizer_results, other_raw_recognizer_results, nlp_artifacts, context=None):
        # Native NER locations also supply address context. Parse only their
        # sentences, and return only grammar parts in the existing structured
        # clusters: a city mention alone cannot authorize a wider address span.
        locations = [r for r in other_raw_recognizer_results if r.entity_type == "LOCATION"]
        ranges = {(s.start, s.stop) for s in sentenize(text)
                  if any(r.start < s.stop and s.start < r.end for r in locations)
                  and not re.search(r"\bадрес\w*\b", s.text, re.I)}
        additions = self._analyze_ranges(text, ranges, nlp_artifacts=nlp_artifacts)
        for result in additions:
            result.recognition_metadata = {
                RecognizerResult.RECOGNIZER_IDENTIFIER_KEY: self.id,
                RecognizerResult.RECOGNIZER_NAME_KEY: self.name,
            }
        return [*raw_recognizer_results, *additions]

    def _analyze_ranges(self, text, ranges, fields=None, *, nlp_artifacts=None):
        fields = source_fields(text, nlp_artifacts=nlp_artifacts) if fields is None else fields
        protected = [(f.start, f.end) for f in fields
                     if f.kind in {"PERSON", "ORGANIZATION", "SENSITIVE"}]
        accepted = set()
        cities = set()
        for start, end in sorted(ranges):
            fragment = text[start:end]
            parts = self._extract_parts(fragment)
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
                # An unnumbered building cannot supply an anchor either.
                anchors = [p for p in group if p.fact.type not in _ADDITIONAL_ROOM_TYPES
                           and p.fact.value is not None]
                non_index = [p for p in anchors if p.fact.type != "индекс"]
                if len(non_index) < 2 and not (len(anchors) >= 2 and anchors[0].fact.type == "индекс" and non_index):
                    continue
                accepted.update((start + p.start, start + p.stop) for p in group)
                for part in group:
                    # Only an accepted native CITY fact supplies a city literal.
                    # Normalized or absent values cannot become source candidates.
                    begin, stop = start + part.start, start + part.stop
                    value = part.fact.value
                    if (part.fact.type == "город" and isinstance(value, str) and value
                            and 0 <= begin < stop <= len(text) and value in text[begin:stop]
                            and not any(a < stop and begin < b for a, b in protected)):
                        cities.add(value)
        if cities:
            repeated = known_value_recognizer(
                "LOCATION", sorted(cities, key=len, reverse=True)
            ).analyze(text, ["LOCATION"])
            for result in repeated:
                if ((result.start, result.end) in accepted
                        or any(a < result.end and result.start < b for a, b in protected)):
                    continue
                line_start = text.rfind("\n", 0, result.start) + 1
                line_end = text.find("\n", result.end)
                if line_end < 0:
                    line_end = len(text)
                # The native city may be declared after the dateline. Require
                # its full exact literal and the place/date line structure;
                # an unknown caption or ordinary prose supplies no authority.
                if not text[line_start:result.start].strip() and re.fullmatch(
                        r"[ \t]*,[ \t]*[0-9]{2}\.[0-9]{2}\.[0-9]{4}[ \t\r.]*",
                        text[result.end:line_end]):
                    accepted.add((result.start, result.end))
        return [RecognizerResult("LOCATION", start, end, 0.8) for start, end in sorted(accepted)]

"""Stateless Russian detection using upstream recognizers and local NER."""

from importlib.metadata import version
from pathlib import Path
import re

from navec import Navec
from presidio_analyzer import AnalyzerEngine, EntityRecognizer, Pattern, PatternRecognizer
from presidio_analyzer import RecognizerRegistry, RecognizerResult
from presidio_analyzer.nlp_engine import NoOpNlpEngine, SpacyNlpEngine
from presidio_analyzer.predefined_recognizers import CreditCardRecognizer, EmailRecognizer, PhoneRecognizer, SpacyRecognizer
from presidio_ru_recognizers import register_all_ru_recognizers
from slovnet import NER

from rubert_person import RubertPersonProvider

from field_context import (
    SignedFieldRecognizer, SourceFieldContextEnhancer, configure_public_business_spans,
)


class SlovnetRecognizer(EntityRecognizer):
    """Adapt native spans and respect a confirmed following address field."""

    LABELS = {"PER": "PERSON", "ORG": "ORGANIZATION", "LOC": "LOCATION"}
    WORD_BREAK = re.compile(r"(?<=[А-Яа-яЁё])-[ \t]*\r?\n[ \t]*([а-яё]+)\b")

    def __init__(self, model_dir: Path, morph=None, rubert_provider=None):
        self.model_dir = model_dir
        self.morph = morph
        self.rubert_provider = rubert_provider
        super().__init__(
            supported_entities=list(self.LABELS.values()), supported_language="ru"
        )

    def load(self):
        from natasha import NamesExtractor
        from natasha.extractors import Extractor
        from natasha.grammars.name import (
            FIRST, LAST, FIRST_ABBR, MIDDLE_ABBR, FIRST_MIDDLE_LAST, LAST_FIRST_MIDDLE, Name,
        )
        from pymorphy3 import MorphAnalyzer
        from yargy import or_, rule

        # Ready rule grammar, not another neural model. Use the public supplied
        # morphology seam; Yargy owns Python compatibility, no monkeypatch here.
        self.morph = self.morph or MorphAnalyzer()
        self.names = NamesExtractor(self.morph)
        # Select the ready full-name branches before native greedy findall:
        # a shorter two-part parse must not consume the beginning of a FIO.
        self.full_names = Extractor(
            or_(FIRST_MIDDLE_LAST, LAST_FIRST_MIDDLE).interpretation(Name), self.morph
        )
        # Public tokenizer configuration preserves untouched source coordinates
        # while allowing a wrapped full name. Blank paragraphs remain separate.
        self.full_names.parser.tokenizer.remove_types("EOL")
        if self.rubert_provider is not None:
            # Natasha's generic FIRST_LAST uses MAYBE_LAST (capitalized word).
            # Use its actual first-name and surname predicates in both cases.
            self.pair_names = Extractor(
                or_(rule(FIRST, LAST), rule(LAST, FIRST)).interpretation(Name), self.morph
            )
            # Native LAST/initial predicates, with just the final OCR dot absent.
            # Used only to complete a model span already confirmed by NamesExtractor.
            self.undotted_initial_names = Extractor(
                rule(LAST, FIRST_ABBR, ".", MIDDLE_ABBR).interpretation(Name), self.morph
            )
        else:
            self.ner = NER.load(self.model_dir / "slovnet_ner_news_v1.tar", batch_size=1)
            self.ner.navec(
                Navec.load(self.model_dir / "navec_news_v1_1B_250K_300d_100q.tar")
            )

    def analyze(self, text, entities, nlp_artifacts=None):
        # No normalization: source Unicode offsets remain valid for the gateway.
        entities = set(entities) & set(self.supported_entities)
        if not entities or not text.strip():
            return []
        if self.rubert_provider is not None:
            spans = self.rubert_provider(text)
        else:
            # The legacy decoded-span API exposes no span probability.
            spans = ((span.type, span.start, span.stop, 0.85) for span in self.ner(text).spans)
        results = [
            RecognizerResult(self.LABELS[kind], start, end, score)
            for kind, start, end, score in spans
            if self.LABELS.get(kind) in entities
        ]
        if "PERSON" not in entities:
            return results
        people = [r for r in results if r.entity_type == "PERSON"]
        # The same native spans cover isolated JSON keys through NoOp. Only
        # the contextual name corrections require spaCy tokens and POS.
        contextual_names = (
            self.rubert_provider is not None and nlp_artifacts is not None and bool(nlp_artifacts.tokens)
        )
        if contextual_names:
            starts = {token.idx: token for token in nlp_artifacts.tokens}
            ends = {token.idx + len(token): token for token in nlp_artifacts.tokens}
            pairs = []
            for match in self.pair_names(text):
                first = starts.get(match.start)
                last = ends.get(match.stop)
                # Two native name predicates can still parse common words.
                # Require independently observed proper-noun boundaries.
                if (match.fact.first and match.fact.last and first is not None and last is not None
                        and first.pos_ == last.pos_ == "PROPN"):
                    pairs.append((match.start, match.stop))
            for person in people:
                # An exact two-part fact plus a native finite verb establishes
                # the leading boundary. Preserve any other NER coverage.
                for left, right in pairs:
                    if right != person.end or not person.start < left:
                        continue
                    prefix = starts.get(person.start)
                    if (prefix is not None and prefix.pos_ == "VERB"
                            and prefix.morph.get("VerbForm") == ["Fin"]
                            and person.start + len(prefix) < left
                            and text[person.start + len(prefix):left].isspace()):
                        person.start = left
                        break
            results.extend(
                RecognizerResult("PERSON", start, end, 0.85, recognition_metadata={"name_pair": True})
                for start, end in pairs
            )
        # Only complete native name facts may add new coverage on their own.
        full_name_initials = set()
        for match in self.full_names(text):
            name = match.fact
            if (name.first and name.last and name.middle
                    and not re.search(r"\n[ \t\r]*\n", text[match.start:match.stop])):
                results.append(RecognizerResult("PERSON", match.start, match.stop, 0.85))
                full_name_initials.add((name.last, name.first[0], name.middle[0]))
        if full_name_initials:
            # The complete name corroborates a standalone printed signature.
            # Keep the abbreviated occurrence's own source coordinates.
            for line in re.finditer(r"(?m)^[ \t_\u00a0]*([^\r\n]+)", text):
                value = line[1].rstrip(" \t_\u00a0")
                if value.count(".") != 2:
                    continue
                match = self.names.find(value)
                if not match or match.start != 0 or match.stop != len(value):
                    continue
                name = match.fact
                if (name.last, name.first, name.middle) in full_name_initials:
                    start = line.start(1)
                    results.append(RecognizerResult("PERSON", start, start + match.stop, 0.85))
        results.extend(self.complete_person_names(text, people, complete_undotted=contextual_names))
        return results

    def complete_person_names(self, text, people, *, complete_undotted=False):
        """Ready grammar completion of supplied native PERSON spans only."""
        completions = set()
        for person in people:
            # Bounded local context, not a second whole-document pass.
            left = max(text.rfind("\n", 0, person.start) + 1, person.start - 100)
            right = limit = min(len(text), person.end + 100)
            newline = text.find("\n", person.end, right)
            if newline >= 0:
                right = newline
            while left < person.start and left and not text[left - 1].isspace():
                left += 1
            while right > person.end and right < len(text) and not text[right].isspace():
                right -= 1
            # Native findall selects non-overlapping parses. Try the PERSON
            # start and at most two preceding token boundaries as well, so a
            # preposition parsed as a name cannot consume the real surname.
            starts = [m.start() + left for m in re.finditer(r"\S+", text[left:person.start])][-2:]
            # Join only the word split at this prediction's edge, in the
            # existing grammar window. A complete name must validate it.
            wrap = self.WORD_BREAK.match(text, person.end)
            if wrap and wrap.end() > limit:
                wrap = None
            for window_start in set(starts + [person.start]):
                window = text[window_start:person.end] + wrap[1] if wrap else text[window_start:right]
                matches = list(self.names(window))
                # Only the window starting at this prediction can extend its
                # exact, independently confirmed surname + initial prefix.
                if complete_undotted and window_start == person.start and matches:
                    prefix = matches[0]
                    if (prefix.start == 0 and prefix.stop == person.end - person.start
                            and prefix.fact.first and prefix.fact.last and not prefix.fact.middle):
                        matches.extend(
                            m for m in self.undotted_initial_names(window)
                            if m.start == 0 and m.stop > prefix.stop
                            and m.fact.first == prefix.fact.first and m.fact.last == prefix.fact.last
                        )
                for match in matches:
                    start, end = window_start + match.start, window_start + match.stop
                    # Only a complete three-part fact may extend a span. The
                    # ready grammar can interpret a patronymic as a surname in
                    # two-part ambiguous parses; those are left to the NER.
                    if not (match.fact.first and match.fact.last and match.fact.middle):
                        continue
                    if wrap and match.stop == len(window):
                        end = wrap.end()
                    overlapping = [r for r in people if r.start < end and start < r.end]
                    if overlapping and all(start <= r.start and r.end <= end for r in overlapping):
                        completions.add((start, end))
        return [RecognizerResult("PERSON", start, end, 0.85) for start, end in sorted(completions)]

def create_registry(morph=None) -> RecognizerRegistry:
    """One owner for the RF and global recognizer composition, shared by NER candidates."""
    registry = RecognizerRegistry(supported_languages=["ru"])
    register_all_ru_recognizers(registry)
    # The package regex fixes digit grouping to 3-3-2-2 and misses landlines
    # with four/five-digit area codes. Use the already installed native parser.
    phone_context = next(r.context for r in registry.recognizers if r.name == "PhoneRfRecognizer")
    registry.remove_recognizer("PhoneRfRecognizer")
    registry.add_recognizer(PhoneRecognizer(
        supported_language="ru", supported_entity="PHONE_RF", supported_regions=["RU"],
        context=phone_context,
    ))
    # Ready numeric recognizers retain their validators. Source-local ordinary
    # business fields are handled uniformly at the native context seam below.
    # The ready passport regex accepts arbitrary ten-digit business IDs. A
    # passport has no checksum: require an explicit source label for every NER
    # candidate, instead of comparing different passport policies as NER quality.
    registry.remove_recognizer("PassportRfRecognizer")
    # Complete declared values and OCR grouping belong to the single source
    # field recognizer, without per-entity digit counts or text normalization.
    # Confirmed omissions on explicit business form fields. These rules only
    # recognize source field values; they do not infer person identity or repair
    # OCR text. Address scope is one bounded field line, never a whole document.
    registry.add_recognizer(PatternRecognizer(
        name="EntrepreneurPerson", supported_entity="PERSON", supported_language="ru",
        patterns=[Pattern("IP name field", r"(?<=\bИП[ \t]{1,6})[А-ЯЁ][а-яё]+(?:-[А-ЯЁ]?[а-яё]+)?(?:[ \t]+[А-ЯЁ][а-яё]+(?:-[А-ЯЁ]?[а-яё]+)?){1,2}\b", 0.8)],
        global_regex_flags=0,
    ))
    # Native card rules omit the Russian Mir IIN range; keep their Luhn validator.
    registry.add_recognizer(
        CreditCardRecognizer(
            supported_language="ru",
            patterns=CreditCardRecognizer.PATTERNS
            + [Pattern("Mir", r"\b220[0-4](?:[ -]?\d{4}){3}\b", 0.3)],
        )
    )
    # Syntax is sensitive even on reserved/private domains. The native email
    # patterns are sufficient; PSL/deliverability is not a privacy prerequisite.
    registry.add_recognizer(PatternRecognizer(
        name="EmailRecognizer", supported_entity="EMAIL_ADDRESS",
        supported_language="ru", patterns=EmailRecognizer.PATTERNS,
    ))
    if morph is None:
        from pymorphy3 import MorphAnalyzer

        morph = MorphAnalyzer()
    registry.add_recognizer(SignedFieldRecognizer(morph))
    return registry


def create_analyzer(model_dir: Path) -> AnalyzerEngine:
    from pymorphy3 import MorphAnalyzer

    morph = MorphAnalyzer()
    registry = create_registry(morph)
    registry.add_recognizer(SlovnetRecognizer(model_dir, morph))
    return AnalyzerEngine(
        registry=registry,
        nlp_engine=NoOpNlpEngine(models=[{"lang_code": "ru", "model_name": ""}]),
        supported_languages=["ru"],
        log_decision_process=False,
        context_aware_enhancer=SourceFieldContextEnhancer(),
    )


def create_spacy_analyzer(model_dir: Path, pinned_model: str = "ru_core_news_sm") -> AnalyzerEngine:
    """One ruBERT pass with native Russian NLP, grammar and the RF registry."""
    # Fail before native engine creation if the pinned model is missing. Native
    # SpacyNlpEngine otherwise attempts an automatic model download.
    if pinned_model not in {"ru_core_news_sm"}:
        raise ValueError("Unsupported spaCy candidate model")
    if version(pinned_model) != "3.8.0":
        raise ValueError(f"The spaCy candidate requires {pinned_model}==3.8.0")
    from pymorphy3 import MorphAnalyzer

    morph = MorphAnalyzer()
    registry = create_registry(morph)
    # Keep the registered name used by the source field enhancer.
    registry.add_recognizer(SlovnetRecognizer(
        model_dir, morph, rubert_provider=RubertPersonProvider(model_dir)
    ))
    analyzer = AnalyzerEngine(
        registry=registry,
        nlp_engine=SpacyNlpEngine(
            models=[{"lang_code": "ru", "model_name": pinned_model}]
        ),
        supported_languages=["ru"],
        log_decision_process=False,
        context_aware_enhancer=SourceFieldContextEnhancer(),
    )
    nlp = analyzer.nlp_engine.get_nlp("ru")
    # Keep native tokenization, lemmas, POS and morphology. ruBERT owns NER.
    nlp.disable_pipe("parser")
    nlp.disable_pipe("ner")
    configure_public_business_spans(nlp)
    return analyzer


def create_pii_guard_analyzer(model_dir: Path) -> AnalyzerEngine:
    """Use the upstream raw-text recognizer, without pii-guard normalization."""
    from pii_guard.ner.recognizer import TransformerNERConfig, TransformerNERRecognizer
    if version("ru_core_news_sm") != "3.8.0":
        raise ValueError("The organization recognizer requires ru_core_news_sm==3.8.0")
    model_path = model_dir / "rubert-base-pii-ner"
    if not (model_path / "model.safetensors").is_file():
        raise ValueError("Install the pinned local rubert-base-pii-ner checkpoint first")
    registry = create_registry()
    # ruBERT has no organization head. The existing native spaCy recognizer is
    # used solely for ORGANIZATION; it does not compete for PERSON/LOCATION.
    registry.add_recognizer(SpacyRecognizer(supported_language="ru", supported_entities=["ORGANIZATION"]))
    mapping = {
        "FIRST_NAME": "PERSON", "LAST_NAME": "PERSON", "MIDDLE_NAME": "PERSON",
        "COUNTRY": "LOCATION", "REGION": "LOCATION", "DISTRICT": "LOCATION",
        "CITY": "LOCATION", "STREET": "LOCATION", "HOUSE": "LOCATION",
        "EMAIL": "EMAIL_ADDRESS", "PHONE": "PHONE_RF", "PASSPORT": "PASSPORT_RF",
        "INN": "INN_RU", "SNILS": "SNILS", "CREDIT_CARD": "CREDIT_CARD",
    }
    registry.add_recognizer(TransformerNERRecognizer(
        config=TransformerNERConfig(model_name=str(model_path), device="cpu"),
        entity_mapping=mapping,
    ))
    return AnalyzerEngine(
        registry=registry,
        nlp_engine=SpacyNlpEngine(models=[{"lang_code": "ru", "model_name": "ru_core_news_sm"}]),
        supported_languages=["ru"], log_decision_process=False,
        context_aware_enhancer=SourceFieldContextEnhancer(),
    )

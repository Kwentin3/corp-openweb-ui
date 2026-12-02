"""Stateless Russian detection using upstream recognizers and Slovnet NER."""

from importlib.metadata import version
from pathlib import Path
import re

from navec import Navec
from presidio_analyzer import AnalyzerEngine, EntityRecognizer, Pattern, PatternRecognizer
from presidio_analyzer import RecognizerRegistry, RecognizerResult
from presidio_analyzer.nlp_engine import NoOpNlpEngine, SpacyNlpEngine
from presidio_analyzer.predefined_recognizers import CreditCardRecognizer, EmailRecognizer, SpacyRecognizer
from presidio_ru_recognizers import register_all_ru_recognizers
from slovnet import NER

from field_context import SignedFieldRecognizer, SourceFieldContextEnhancer


LABELLED_ADDRESS_NAME = "LabelledAddress"
_ADDRESS_FIELD_HEADER = re.compile(r"[ \t]*(?:(?:почтовый|юридический|фактический)[ \t]+)?адрес(?:[ \t]+(?:погрузки|разгрузки|доставки|регистрации))?[ \t]*:[ \t]*", re.IGNORECASE)


class SlovnetRecognizer(EntityRecognizer):
    """Adapt native spans and respect a confirmed following address field."""

    LABELS = {"PER": "PERSON", "ORG": "ORGANIZATION", "LOC": "LOCATION"}

    def __init__(self, model_dir: Path):
        self.model_dir = model_dir
        super().__init__(
            supported_entities=list(self.LABELS.values()), supported_language="ru"
        )

    def load(self):
        from natasha import NamesExtractor
        from pymorphy3 import MorphAnalyzer

        # Ready rule grammar, not another neural model. Use the public supplied
        # morphology seam; Yargy owns Python compatibility, no monkeypatch here.
        self.names = NamesExtractor(MorphAnalyzer())
        self.ner = NER.load(self.model_dir / "slovnet_ner_news_v1.tar", batch_size=1)
        self.ner.navec(
            Navec.load(self.model_dir / "navec_news_v1_1B_250K_300d_100q.tar")
        )

    def analyze(self, text, entities, nlp_artifacts=None):
        # No normalization: source Unicode offsets remain valid for the gateway.
        if not text.strip():
            return []
        results = [
            RecognizerResult(
                entity_type=self.LABELS[span.type],
                start=span.start,
                end=span.stop,
                # The upstream decoded-span API exposes no span probability.
                score=0.85,
            )
            for span in self.ner(text).spans
            if self.LABELS.get(span.type) in entities
        ]
        # Complete a partially recognized name only when the ready name grammar
        # overlaps an existing PERSON. Never infer a person from a stand-alone
        # rule match or join names/identities across fields or people.
        if "PERSON" in entities:
            people = [r for r in results if r.entity_type == "PERSON"]
            results.extend(self.complete_person_names(text, people))
        return results

    def complete_person_names(self, text, people):
        """Ready grammar completion of supplied native PERSON spans only."""
        completions = set()
        for person in people:
            # Bounded local context, not a second whole-document pass.
            left = max(text.rfind("\n", 0, person.start) + 1, person.start - 100)
            right = min(len(text), person.end + 100)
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
            for window_start in set(starts + [person.start]):
                for match in self.names(text[window_start:right]):
                    start, end = window_start + match.start, window_start + match.stop
                    # Only a complete three-part fact may extend a span. The
                    # ready grammar can interpret a patronymic as a surname in
                    # two-part ambiguous parses; those are left to the NER.
                    if not (match.fact.first and match.fact.last and match.fact.middle):
                        continue
                    overlapping = [r for r in people if r.start < end and start < r.end]
                    if overlapping and all(start <= r.start and r.end <= end for r in overlapping):
                        completions.add((start, end))
        return [RecognizerResult("PERSON", start, end, 0.85) for start, end in sorted(completions)]

    def enhance_using_context(
        self, text, raw_recognizer_results, other_raw_recognizer_results,
        nlp_artifacts, context=None,
    ):
        # The existing labelled-address owner supplies the value span. Confirm
        # its new-line header in the original source, rather than splitting all
        # multiline company names or re-running/copying the address detector.
        boundaries = []
        for field in other_raw_recognizer_results:
            metadata = field.recognition_metadata or {}
            if field.entity_type != "LOCATION" or metadata.get(
                RecognizerResult.RECOGNIZER_NAME_KEY
            ) != LABELLED_ADDRESS_NAME:
                continue
            boundary = text.rfind("\n", 0, field.start)
            if boundary >= 0 and _ADDRESS_FIELD_HEADER.fullmatch(
                text[boundary + 1:field.start]
            ):
                boundaries.append(boundary)
        for result in raw_recognizer_results:
            if result.entity_type != "ORGANIZATION":
                continue
            for boundary in sorted(boundaries):
                if result.start < boundary < result.end:
                    end = boundary
                    while end > result.start and text[end - 1] in " \t\r":
                        end -= 1
                    result.end = end
                    break
        return raw_recognizer_results


def create_registry() -> RecognizerRegistry:
    """One owner for the RF and global recognizer composition, shared by NER candidates."""
    registry = RecognizerRegistry(supported_languages=["ru"])
    register_all_ru_recognizers(registry)
    # Ready numeric recognizers retain their validators. Source-local ordinary
    # business fields are handled uniformly at the native context seam below.
    # The ready passport regex accepts arbitrary ten-digit business IDs. A
    # passport has no checksum: require an explicit source label for every NER
    # candidate, instead of comparing different passport policies as NER quality.
    registry.remove_recognizer("PassportRfRecognizer")
    # OCR confusables are accepted ONLY inside explicitly labelled values. No
    # input normalization is performed: returned offsets and text stay original.
    digit = r"[0-9ОоOoІіIlLЗз]"
    sep = r"[ \t\r\n-]?"
    def digits(count):
        return rf"{digit}(?:{sep}{digit}){{{count - 1}}}"
    for entity, label, value in (
        ("INN_RU", r"ИНН(?:[ \t]+с[ \t]+(?:ошибкой|опечаткой))?", rf"(?:{digits(12)}|{digits(10)})"),
        ("SNILS", r"СНИЛС", rf"{digit}{{3}}[ \t-]?{digit}{{3}}[ \t-]?{digit}{{3}}[ \t-]?{digit}{{2}}"),
        ("OGRNIP", r"ОГРНИП", digits(15)),
        ("OGRN", r"ОГРН", digits(13)),
        ("PASSPORT_RF", r"(?:паспорт(?:а|у|ом|е)?(?:[ \t]+РФ)?|серия)", digits(10)),
        ("CREDIT_CARD", r"(?:карта(?:[ \t]+(?:Мир|Visa|Mastercard))?|номер[ \t]+карты)", rf"{digit}(?:[ -]?{digit}){{11,18}}"),
    ):
        registry.add_recognizer(PatternRecognizer(
            name=f"Labelled{entity}", supported_entity=entity, supported_language="ru",
            patterns=[Pattern(entity, rf"(?<=\b{label}[ \t\r\n:№]{{0,6}}){value}(?![\w])", 0.75)],
        ))
    # Confirmed omissions on explicit business form fields. These rules only
    # recognize source field values; they do not infer person identity or repair
    # OCR text. Address scope is one bounded field line, never a whole document.
    registry.add_recognizer(PatternRecognizer(
        name="EntrepreneurPerson", supported_entity="PERSON", supported_language="ru",
        patterns=[Pattern("IP name field", r"(?<=\bИП[ \t]{1,6})[А-ЯЁ][а-яё]+(?:-[А-ЯЁ]?[а-яё]+)?(?:[ \t]+[А-ЯЁ][а-яё]+(?:-[А-ЯЁ]?[а-яё]+)?){1,2}\b", 0.8)],
        global_regex_flags=0,
    ))
    registry.add_recognizer(PatternRecognizer(
        name=LABELLED_ADDRESS_NAME, supported_entity="LOCATION", supported_language="ru",
        patterns=[Pattern("Address field line", r"(?<=\bадрес[ \t:]{0,6})[^\s:][^\r\n;]{2,179}?(?=[.]?(?:\r?\n|$)|;)", 0.75)],
    ))
    # Native card rules omit the Russian Mir IIN range; keep their Luhn validator.
    registry.add_recognizer(
        CreditCardRecognizer(
            supported_language="ru",
            patterns=CreditCardRecognizer.PATTERNS
            + [Pattern("Mir", r"\b220[0-4](?:[ -]?\d{4}){3}\b", 0.3)],
        )
    )
    # Neither ready package provides KPP/BIK. Require a nearby explicit label;
    # these are format detections, not a claim of registration/bank validity.
    for entity, label, value in (
        ("KPP_RU", "КПП", rf"{digits(4)}{sep}[0-9A-ZОоOoІіIlLЗз]{sep}[0-9A-ZОоOoІіIlLЗз]{sep}{digits(3)}"),
        ("BIK_RU", "БИК", digits(9)),
    ):
        registry.add_recognizer(
            PatternRecognizer(
                supported_entity=entity,
                supported_language="ru",
                patterns=[
                    Pattern(entity, rf"(?<=\b{label}[ \t\r\n:№]{{0,6}}){value}\b", 0.65)
                ],
            )
        )
    # Syntax is sensitive even on reserved/private domains. The native email
    # patterns are sufficient; PSL/deliverability is not a privacy prerequisite.
    registry.add_recognizer(PatternRecognizer(
        name="EmailRecognizer", supported_entity="EMAIL_ADDRESS",
        supported_language="ru", patterns=EmailRecognizer.PATTERNS,
    ))
    registry.add_recognizer(SignedFieldRecognizer())
    return registry


def create_analyzer(model_dir: Path) -> AnalyzerEngine:
    registry = create_registry()
    registry.add_recognizer(SlovnetRecognizer(model_dir))
    return AnalyzerEngine(
        registry=registry,
        nlp_engine=NoOpNlpEngine(models=[{"lang_code": "ru", "model_name": ""}]),
        supported_languages=["ru"],
        log_decision_process=False,
        context_aware_enhancer=SourceFieldContextEnhancer(),
    )


def create_spacy_analyzer() -> AnalyzerEngine:
    """Separate native small-model candidate; does not alter the Slovnet baseline."""
    # Fail before native engine creation if the pinned model is missing. Native
    # SpacyNlpEngine otherwise attempts an automatic model download.
    if version("ru_core_news_sm") != "3.8.0":
        raise ValueError("The spaCy candidate requires ru_core_news_sm==3.8.0")
    registry = create_registry()
    registry.add_recognizer(
        SpacyRecognizer(
            supported_language="ru",
            supported_entities=["PERSON", "ORGANIZATION", "LOCATION"],
        )
    )
    return AnalyzerEngine(
        registry=registry,
        nlp_engine=SpacyNlpEngine(
            models=[{"lang_code": "ru", "model_name": "ru_core_news_sm"}]
        ),
        supported_languages=["ru"],
        log_decision_process=False,
        context_aware_enhancer=SourceFieldContextEnhancer(),
    )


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

"""Stateless Russian detection using upstream recognizers and Slovnet NER."""

from importlib.metadata import version
from pathlib import Path

import tldextract
from navec import Navec
from presidio_analyzer import AnalyzerEngine, EntityRecognizer, Pattern, PatternRecognizer
from presidio_analyzer import RecognizerRegistry, RecognizerResult
from presidio_analyzer.nlp_engine import NoOpNlpEngine, SpacyNlpEngine
from presidio_analyzer.predefined_recognizers import CreditCardRecognizer, EmailRecognizer, SpacyRecognizer
from presidio_ru_recognizers import PassportRfRecognizer, register_all_ru_recognizers
from slovnet import NER


class SlovnetRecognizer(EntityRecognizer):
    """Representation adapter: native PER/ORG/LOC spans to Presidio spans."""

    LABELS = {"PER": "PERSON", "ORG": "ORGANIZATION", "LOC": "LOCATION"}

    def __init__(self, model_dir: Path):
        self.model_dir = model_dir
        super().__init__(
            supported_entities=list(self.LABELS.values()), supported_language="ru"
        )

    def load(self):
        self.ner = NER.load(self.model_dir / "slovnet_ner_news_v1.tar", batch_size=1)
        self.ner.navec(
            Navec.load(self.model_dir / "navec_news_v1_1B_250K_300d_100q.tar")
        )

    def analyze(self, text, entities, nlp_artifacts=None):
        # No normalization: source Unicode offsets remain valid for the gateway.
        if not text.strip():
            return []
        return [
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


class OfflineEmailRecognizer(EmailRecognizer):
    """Keep upstream email detection and PSL validation without runtime egress."""

    def __init__(self):
        # Native tldextract configuration: use its packaged PSL, no network/cache.
        self.extractor = tldextract.TLDExtract(suffix_list_urls=(), cache_dir=None)
        super().__init__(supported_language="ru")

    def validate_result(self, pattern_text):
        return self.extractor(pattern_text).fqdn != ""


def create_registry() -> RecognizerRegistry:
    """One owner for the RF and global recognizer composition, shared by NER candidates."""
    registry = RecognizerRegistry(supported_languages=["ru"])
    register_all_ru_recognizers(registry)
    # Confirmed upstream gap: common split passport series, e.g. 45 05 678901.
    registry.remove_recognizer("PassportRfRecognizer")
    registry.add_recognizer(
        PassportRfRecognizer(
            patterns=PassportRfRecognizer.PATTERNS
            + [Pattern("Split passport series", r"\b\d{2}[ \t]\d{2}[ \t]\d{6}\b", 0.4)]
        )
    )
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
        ("KPP_RU", "КПП", r"\d{4}[\dA-Z]{2}\d{3}"),
        ("BIK_RU", "БИК", r"\d{9}"),
    ):
        registry.add_recognizer(
            PatternRecognizer(
                supported_entity=entity,
                supported_language="ru",
                patterns=[
                    Pattern(entity, rf"(?<=\b{label}[ \t:№]{{0,6}}){value}\b", 0.65)
                ],
            )
        )
    registry.add_recognizer(OfflineEmailRecognizer())
    return registry


def create_analyzer(model_dir: Path) -> AnalyzerEngine:
    registry = create_registry()
    registry.add_recognizer(SlovnetRecognizer(model_dir))
    return AnalyzerEngine(
        registry=registry,
        nlp_engine=NoOpNlpEngine(models=[{"lang_code": "ru", "model_name": ""}]),
        supported_languages=["ru"],
        log_decision_process=False,
    )


def create_spacy_analyzer() -> AnalyzerEngine:
    """Separate native small-model candidate; does not alter the Slovnet baseline."""
    # Fail before native engine creation if the pinned model is missing. Native
    # SpacyNlpEngine otherwise attempts an automatic model download.
    if version("ru_core_news_sm") != "3.8.0":
        raise ValueError("The spaCy candidate requires ru_core_news_sm==3.8.0")
    registry = create_registry()
    for recognizer in registry.get_recognizers(language="ru", entities=["PASSPORT_RF"]):
        # Native lemma context raises the 0.4 pattern score to 0.75. A bare
        # ten-digit business ID stays below this entity-specific threshold.
        recognizer.score_thresholds = {"PASSPORT_RF": 0.7}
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
    )

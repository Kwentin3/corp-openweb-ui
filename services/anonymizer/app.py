"""Small authenticated HTTP seam; detection and offsets belong to Presidio."""

import hmac
import os
from pathlib import Path
import re

from flask import Flask, jsonify, request
from presidio_analyzer import BatchAnalyzerEngine
from presidio_analyzer.nlp_engine import NoOpNlpEngine
from werkzeug.exceptions import HTTPException

from detector import create_analyzer, create_spacy_analyzer, create_pii_guard_analyzer
from field_context import PUBLIC_OCCURRENCE_TYPES, known_value_recognizer


def _visible_spans(items, public_occurrences):
    public = [span for span in items if span.entity_type in PUBLIC_OCCURRENCE_TYPES]
    for span in items:
        if span.entity_type in PUBLIC_OCCURRENCE_TYPES:
            if public_occurrences:
                yield span
        elif not public_occurrences or not any(
            match.start <= span.start < span.end <= match.end
            and span.entity_type in PUBLIC_OCCURRENCE_TYPES[match.entity_type]
            for match in public
        ):
            yield span


def create_app():
    token = os.environ["ANONYMIZER_API_TOKEN"]
    if len(token) < 32 or not token.isascii() or not token.isprintable():
        raise ValueError("ANONYMIZER_API_TOKEN must contain at least 32 printable ASCII characters")
    max_chars = int(os.getenv("ANONYMIZER_MAX_TEXT_CHARS", "100000"))
    if not 1 <= max_chars <= 100000:
        raise ValueError("ANONYMIZER_MAX_TEXT_CHARS must be between 1 and 100000")
    backend = os.getenv("ANONYMIZER_NER_BACKEND", "slovnet")
    if backend == "slovnet":
        analyzer = create_analyzer(Path(os.getenv("ANONYMIZER_MODEL_DIR", "/opt/anonymizer/models")))
    elif backend == "spacy":
        analyzer = create_spacy_analyzer(
            Path(os.getenv("ANONYMIZER_MODEL_DIR", "/opt/anonymizer/models")),
            os.getenv("ANONYMIZER_SPACY_MODEL", "ru_core_news_sm"),
        )
    elif backend == "pii-guard":
        analyzer = create_pii_guard_analyzer(Path(os.getenv("ANONYMIZER_MODEL_DIR", "/opt/anonymizer/models")))
    else:
        raise ValueError("ANONYMIZER_NER_BACKEND must be slovnet, spacy or pii-guard")
    app = Flask(__name__)
    batch_analyzer = BatchAnalyzerEngine(analyzer)
    # A stateless native artifact provider, not a second loaded NLP model.
    key_artifacts = NoOpNlpEngine(models=[{"lang_code": "ru", "model_name": ""}])
    key_artifacts.load()
    app.config["MAX_CONTENT_LENGTH"] = 512 * 1024

    @app.before_request
    def authenticate():
        if request.path == "/health":
            return None
        supplied = request.headers.get("Authorization", "")
        if not hmac.compare_digest(supplied.encode(), ("Bearer " + token).encode()):
            return jsonify(error="unauthorized"), 401

    @app.get("/health")
    def health():
        # Factory loads weights before the worker can serve this route.
        return jsonify(status="ok")

    @app.post("/analyze")
    def analyze():
        body = request.get_json()
        if not isinstance(body, dict) or not {"text", "language"} <= set(body) or set(body) - {"text", "language", "ad_hoc_recognizers", "context", "source_kind", "public_occurrences"}:
            return jsonify(error="expected text and language"), 400
        text = body["text"]
        source_kind = body.get("source_kind", "text")
        if source_kind not in ("text", "json_key"):
            return jsonify(error="expected text or json_key source_kind"), 400
        public_occurrences = body.get("public_occurrences", False)
        if type(public_occurrences) is not bool or (public_occurrences and source_kind != "text"):
            return jsonify(error="expected a boolean public_occurrences for text"), 400
        batch = isinstance(text, list)
        texts = text if batch else [text]
        if body["language"] != "ru" or not all(isinstance(item, str) for item in texts):
            return jsonify(error="expected text string or string list and language ru"), 400
        if len(texts) > 256 or sum(map(len, texts)) > max_chars:
            return jsonify(error="text too large"), 413
        context = body.get("context", [])
        if not isinstance(context, list) or len(context) > 1 or not all(isinstance(key, str) for key in context):
            return jsonify(error="expected context with at most one decoded JSON key"), 400
        source_chars = sum(map(len, texts)) + sum(map(len, context))
        if source_chars > max_chars:
            return jsonify(error="text and context too large"), 413
        ad_hoc = body.get("ad_hoc_recognizers", [])
        if not isinstance(ad_hoc, list) or len(ad_hoc) > 256:
            return jsonify(error="invalid ad_hoc_recognizers"), 400
        known = []
        known_count = known_chars = 0
        for index, item in enumerate(ad_hoc):
            if not isinstance(item, dict) or not {"supported_entity", "deny_list"} <= set(item) or set(item) - {"supported_entity", "supported_language", "deny_list", "name"}:
                return jsonify(error="expected native literal deny_list recognizer"), 400
            entity, values = item["supported_entity"], item["deny_list"]
            if (not isinstance(entity, str) or not re.fullmatch(r"[A-Z][A-Z_0-9]{0,63}", entity)
                    or entity in PUBLIC_OCCURRENCE_TYPES or item.get("supported_language", "ru") != "ru"
                    or not isinstance(values, list) or not values
                    or not all(isinstance(v, str) and v and not v.isspace() for v in values)):
                return jsonify(error="invalid native literal recognizer"), 400
            known_count += len(values)
            known_chars += sum(map(len, values))
            if known_count > 256 or known_chars + source_chars > max_chars:
                return jsonify(error="known values too large"), 413
            known.append(known_value_recognizer(entity, values, name=f"KnownSession{index}"))
        # Native batch iteration, fully materialized before HTTP 200. Never
        # stream partial detections; order and count stay bound to input items.
        if source_kind == "json_key" and backend == "spacy":
            # The same registry still runs entity, field and literal checks.
            # Isolated keys do not carry the text pipeline or a value exemption.
            results = [analyzer.analyze(text=item, language="ru", ad_hoc_recognizers=known,
                       context=context, nlp_artifacts=key_artifacts.process_text(item, "ru"))
                       for item in texts]
        else:
            results = list(batch_analyzer.analyze_iterator(texts=texts, language="ru", batch_size=1, n_process=1, ad_hoc_recognizers=known, context=context)) if texts else []
        if len(results) != len(texts):
            raise RuntimeError("incomplete batch analysis")
        output = [[
            {"start": item.start, "end": item.end, "entity_type": item.entity_type, "score": item.score}
            for item in sorted(_visible_spans(items, public_occurrences), key=lambda item: (item.start, item.end, item.entity_type))
        ] for items in results]
        return jsonify(output if batch else output[0])

    @app.errorhandler(Exception)
    def failure(error):
        if isinstance(error, HTTPException):
            return jsonify(error=error.name), error.code
        # Exception values/tracebacks can contain source text: do not log them.
        app.logger.error("analyzer request failed (%s)", type(error).__name__)
        return jsonify(error="analyzer unavailable"), 500

    return app

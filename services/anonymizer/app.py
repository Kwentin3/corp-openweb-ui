"""Small authenticated HTTP seam; detection and offsets belong to Presidio."""

import hmac
import os
from pathlib import Path

from flask import Flask, jsonify, request
from werkzeug.exceptions import HTTPException

from detector import create_analyzer, create_spacy_analyzer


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
        analyzer = create_spacy_analyzer()
    else:
        raise ValueError("ANONYMIZER_NER_BACKEND must be slovnet or spacy")
    app = Flask(__name__)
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
        if not isinstance(body, dict) or set(body) != {"text", "language"}:
            return jsonify(error="expected text and language"), 400
        text = body["text"]
        if not isinstance(text, str) or body["language"] != "ru":
            return jsonify(error="expected text string and language ru"), 400
        if len(text) > max_chars:
            return jsonify(error="text too large"), 413
        results = analyzer.analyze(text=text, language="ru")
        return jsonify([
            {"start": item.start, "end": item.end, "entity_type": item.entity_type, "score": item.score}
            for item in sorted(results, key=lambda item: (item.start, item.end, item.entity_type))
        ])

    @app.errorhandler(Exception)
    def failure(error):
        if isinstance(error, HTTPException):
            return jsonify(error=error.name), error.code
        # Exception values/tracebacks can contain source text: do not log them.
        app.logger.error("analyzer request failed (%s)", type(error).__name__)
        return jsonify(error="analyzer unavailable"), 500

    return app

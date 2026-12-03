"""Bounded per-actor/root-chat RAM and exact reversible typed markers.

No payer keys, persistence, lemmatization or inferred participant identity.
An active lease cannot be evicted. Idle TTL starts after the last release.
"""

import asyncio
import base64
from collections import OrderedDict
import hashlib
import hmac
import json
import re
import threading
import time


KINDS = ("PER", "ORG", "ADR", "LOC", "TEL", "EML", "INN", "KPP", "BIC", "ACC", "PAS", "CRD", "OGR", "SNI", "DAT", "LIT")
MARKER = re.compile(r"\[\[(?P<kind>" + "|".join(KINDS) + r"):(?P<size>[0-9A-Z]{1,4}):(?P<proof>[A-Z2-7]{13})(?:\|(?P<case>nomn|gent|datv|accs|ablt|loct))?\]\]")
MARKER_LIKE = re.compile(r"(?i)(?:\[\[?(?:" + "|".join(KINDS)
                         + r")\s*[:_\-]\s*[^\s\]]{3,}(?:\]\]?)?|\b(?:"
                         + "|".join(KINDS) + r")[:_\-][0-9A-Z]{1,4}[:_\-][A-Z2-7]{10,}(?:\|[a-z]+)?)")


class ContextUnavailable(ValueError):
    pass


def kind_for(entity):
    if entity in KINDS:
        return entity
    return {"PERSON": "PER", "ORGANIZATION": "ORG", "LOCATION": "LOC", "ADDRESS": "ADR",
            "PHONE_NUMBER": "TEL", "PHONE_RF": "TEL", "EMAIL_ADDRESS": "EML", "URL": "DAT", "RU_INN": "INN",
            "RU_KPP": "KPP", "RU_BIK": "BIC", "RU_BANK_ACCOUNT": "ACC", "RU_PASSPORT": "PAS",
            "INN_RU": "INN", "KPP_RU": "KPP", "BIK_RU": "BIC", "PASSPORT_RF": "PAS",
            "BANK_ACCOUNT": "ACC", "BANK_ACCOUNT_RF": "ACC", "OGRN": "OGR", "OGRNIP": "OGR", "SNILS": "SNI",
            "CREDIT_CARD": "CRD", "LITERAL": "LIT"}.get(entity, "DAT")


class Session:
    def __init__(self, secret, actor, context, reserve=None):
        self.key = hmac.digest(secret, json.dumps([actor, context], ensure_ascii=False).encode("utf-8"), "sha256")
        self.values = {}
        self.kinds = {}
        self.urls = {}
        self.users = 0
        self.size = 1024
        self.touched = time.monotonic()
        self.expiry = None
        self.closed = False
        self._reserve = reserve or (lambda amount: None)
        self._pattern = None
        self._lock = threading.RLock()

    def __repr__(self):
        return "<anonymizer protected context>"

    def inventory(self):
        """Snapshot this owner's finalized markers, without original values."""
        with self._lock:
            if self.closed:
                raise ContextUnavailable("Контекст обезличивания утрачен.")
            return sorted(self.values)

    def token(self, value, entity="TEXT"):
        kind = kind_for(entity)
        digest = hmac.digest(self.key, json.dumps([kind, value], ensure_ascii=False).encode("utf-8"), "sha256")
        length, count = "", len(value)
        if not 0 < count <= 100000:
            raise ContextUnavailable("Значение выходит за поддерживаемый размер служебной метки.")
        while count:
            count, digit = divmod(count, 36)
            length = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"[digit] + length
        marker = "[[" + kind + ":" + length + ":" + base64.b32encode(digest[:8]).decode().rstrip("=") + "]]"
        with self._lock:
            if self.closed:
                raise ContextUnavailable("Контекст обезличивания утрачен; требуется восстановление из исходного контекста портала.")
            if marker in self.values and self.values[marker] != value:
                raise ContextUnavailable("Обнаружена коллизия служебных меток; отправка остановлена.")
            if marker not in self.values:
                amount = len(value.encode("utf-8")) * 4 + len(marker) * 2 + 512
                self._reserve(amount)
                self.size += amount
                self.values[marker] = value
                self.kinds[marker] = kind
                self._pattern = None
            return marker

    def prepare(self, text):
        # Source-controlled marker lookalikes are literal source data, never
        # authority to read another value, even if they equal a live marker.
        return MARKER_LIKE.sub(lambda match: self.token(match.group(), "LITERAL"), text)

    def known_recognizers(self, texts):
        """Select exact candidates; the detector owns their field context.

        Returning deny lists does not invert a rendered case into an identity.
        A new raw spelling is tokenized from its exact source if accepted.
        """
        with self._lock:
            kinds = {}
            for marker, value in self.values.items():
                if self.kinds[marker] != "LIT":
                    kinds.setdefault(value, set()).add(self.kinds[marker])
            if not kinds:
                return []
            pattern = re.compile("|".join(
                (r"(?<!\w)" if value[0].isalnum() else "") + re.escape(value)
                + (r"(?!\w)" if value[-1].isalnum() else "")
                for value in sorted(kinds, key=len, reverse=True)
            ))
            grouped = {}
            for text in texts:
                for match in pattern.finditer(text):
                    for kind in kinds[match.group()]:
                        grouped.setdefault(kind, set()).add(match.group())
            return [{"supported_entity": kind, "supported_language": "ru", "deny_list": sorted(values)}
                    for kind, values in sorted(grouped.items())]

    def mask_known(self, text):
        """Close exact known values without treating output markers as source literals."""
        with self._lock:
            candidates = {}
            for marker, value in self.values.items():
                if self.kinds[marker] != "LIT":
                    candidates.setdefault(value, set()).add(marker)
            if not candidates:
                return text
            if self._pattern is None:
                self._pattern = re.compile("|".join(
                    (r"(?<!\w)" if value[0].isalnum() else "") + re.escape(value)
                    + (r"(?!\w)" if value[-1].isalnum() else "")
                    for value in sorted(candidates, key=len, reverse=True) if value
                ))
            def replace(match):
                markers = candidates[match.group()]
                if len(markers) != 1:
                    raise ContextUnavailable("Исходная форма соответствует нескольким меткам; точное состояние вызова должно быть восстановлено из источника.")
                return next(iter(markers))
            # A short known value can occur inside a marker's kind/hash. Raw
            # protocol markers are atomic and must never be remasked internally.
            result, start = [], 0
            for marker in MARKER.finditer(text):
                result.extend((self._pattern.sub(replace, text[start:marker.start()]), marker.group()))
                start = marker.end()
            result.append(self._pattern.sub(replace, text[start:]))
            return "".join(result)

    def validate_markers(self, text):
        for match in MARKER_LIKE.finditer(text):
            parsed = MARKER.fullmatch(match.group())
            base = ("[[" + parsed["kind"] + ":" + parsed["size"] + ":" + parsed["proof"] + "]]") if parsed else None
            if parsed is None or base not in self.values:
                raise ContextUnavailable("Метка изменена или её контекст утрачен; требуется восстановление исходного контекста портала.")
            if parsed["case"] and parsed["kind"] != "PER":
                raise ContextUnavailable("Падеж допустим только для метки ФИО; реквизиты восстанавливаются точно.")

    def restore(self, text, *, json_fragment=False):
        self.validate_markers(text)
        def replace(match):
            base = "[[" + match["kind"] + ":" + match["size"] + ":" + match["proof"] + "]]"
            value = self.values[base]
            target_case = match["case"]
            if target_case:
                if match["kind"] != "PER":
                    raise ContextUnavailable("Падеж допустим только для метки ФИО; реквизиты восстанавливаются точно.")
                if match.group() not in self.values:
                    from anonymizer_morph import inflect_person
                    rendered = inflect_person(value, target_case)
                    with self._lock:
                        if match.group() not in self.values:
                            amount = len(rendered.encode("utf-8")) * 4 + len(match.group()) * 2 + 512
                            self._reserve(amount)
                            self.size += amount
                            self.values[match.group()] = rendered
                            self.kinds[match.group()] = "PER"
                            self._pattern = None
                value = self.values[match.group()]
            return json.dumps(value, ensure_ascii=False)[1:-1] if json_fragment else value
        return MARKER.sub(replace, text)

    def bind_url(self, masked, original):
        with self._lock:
            previous = self.urls.get(masked)
            if previous is not None and previous != original:
                raise ContextUnavailable("URL имеет неоднозначное исходное значение.")
            if previous is None:
                amount = (len(masked.encode("utf-8")) + len(original.encode("utf-8"))) * 4 + 256
                self._reserve(amount)
                self.size += amount
                self.urls[masked] = original

    def clear(self):
        self.closed = True
        self.values.clear()
        self.kinds.clear()
        self.urls.clear()
        self.key = b""
        self._pattern = None


class ContextCache:
    def __init__(self, secret, *, ttl=1800, max_contexts=128, max_bytes=32 * 1024 * 1024,
                 max_context_bytes=4 * 1024 * 1024, clock=time.monotonic):
        if min(ttl, max_contexts, max_bytes, max_context_bytes) <= 0:
            raise ValueError("Protected context limits must be positive")
        self.secret = secret
        self.ttl = ttl
        self.max_contexts = max_contexts
        self.max_bytes = max_bytes
        self.max_context_bytes = max_context_bytes
        self.clock = clock
        self.entries = OrderedDict()
        self.bytes = 0
        self.lock = threading.RLock()

    def _remove(self, key):
        session = self.entries.pop(key)
        self.bytes -= session.size
        if session.expiry:
            session.expiry.cancel()
        session.clear()

    def _room(self, amount, *, exclude=None):
        for key, session in list(self.entries.items()):
            if not session.users and (self.clock() - session.touched >= self.ttl):
                self._remove(key)
        while self.bytes + amount > self.max_bytes or (exclude is None and len(self.entries) >= self.max_contexts):
            victim = next((key for key, session in self.entries.items() if not session.users and key != exclude), None)
            if victim is None:
                raise ContextUnavailable("Лимит защищённого контекста занят активными запросами; отправка остановлена.")
            self._remove(victim)

    def acquire(self, actor, context):
        if not actor or not context:
            raise ContextUnavailable("Нет проверенной личности и контекста чата.")
        key = (actor, context)
        with self.lock:
            self._room(0, exclude=key)
            session = self.entries.get(key)
            fresh = session is None
            if fresh:
                self._room(1024)
                def reserve(amount):
                    with self.lock:
                        if session.size + amount > self.max_context_bytes:
                            raise ContextUnavailable("Превышен лимит защищённого контекста чата; отправка остановлена.")
                        self._room(amount, exclude=key)
                        self.bytes += amount
                session = Session(self.secret, actor, context, reserve)
                session.touched = self.clock()
                self.entries[key] = session
                self.bytes += session.size
            if session.expiry:
                session.expiry.cancel()
                session.expiry = None
            session.users += 1
            self.entries.move_to_end(key)
            return session, fresh

    def release(self, actor, context, session):
        key = (actor, context)
        with self.lock:
            if self.entries.get(key) is not session or session.users <= 0:
                raise ContextUnavailable("Нарушена принадлежность защищённого контекста.")
            session.users -= 1
            session.touched = self.clock()
            if not session.users:
                def expire():
                    with self.lock:
                        if self.entries.get(key) is session and not session.users:
                            self._remove(key)
                session.expiry = asyncio.get_running_loop().call_later(self.ttl, expire)

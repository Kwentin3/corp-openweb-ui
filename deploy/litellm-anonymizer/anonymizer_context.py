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
import math
import re
import threading
import time


KINDS = ("PER", "ORG", "ADR", "LOC", "TEL", "EML", "INN", "KPP", "BIC", "ACC", "PAS", "CRD", "OGR", "SNI", "DAT", "LIT")
MARKER = re.compile(r"\[\[(?P<kind>" + "|".join(KINDS) + r"):(?P<size>[0-9A-Z]{1,4}):(?P<proof>[A-Z2-7]{13})(?:\|(?:(?P<case>nomn|gent|datv|accs|ablt|loct)|(?P<json_type>jint|jfloat)))?\]\]")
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


def _known_literal_pattern(values):
    """Match exact source values, longest first, at their word boundaries."""
    return re.compile("|".join(
        (r"(?<!\w)" if value[0].isalnum() else "") + re.escape(value)
        + (r"(?!\w)" if value[-1].isalnum() else "")
        for value in sorted(values, key=len, reverse=True) if value
    ))


def _private_repeat(kind):
    # Only previously confirmed private values authorize a new literal mask.
    # Historic company/location markers remain readable; their raw values
    # need current detector evidence. INN/OGR retain their mixed legacy types.
    return kind not in {"LIT", "ORG", "LOC", "KPP", "BIC"}


class Session:
    def __init__(self, secret, actor, context, reserve=None):
        self.actor, self.context = actor, context
        self.key = hmac.digest(secret, json.dumps([actor, context], ensure_ascii=False).encode("utf-8"), "sha256")
        self.values = {}
        self.kinds = {}
        self.urls = {}
        self.raw_calls = {}
        self.opaque_protocol = {}
        self.revision = 0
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

    def _marker(self, value, kind):
        digest = hmac.digest(self.key, json.dumps([kind, value], ensure_ascii=False).encode("utf-8"), "sha256")
        length, count = "", len(value)
        if not 0 < count <= 100000:
            raise ContextUnavailable("Значение выходит за поддерживаемый размер служебной метки.")
        while count:
            count, digit = divmod(count, 36)
            length = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"[digit] + length
        marker = "[[" + kind + ":" + length + ":" + base64.b32encode(digest[:8]).decode().rstrip("=") + "]]"
        return marker

    @staticmethod
    def _json_number(value, json_type):
        try:
            number = json.loads(value)
            expected = {"jint": int, "jfloat": float}[json_type]
            if type(number) is not expected or expected is float and not math.isfinite(number):
                raise ValueError()
            return number
        except (ValueError, TypeError, KeyError):
            raise ContextUnavailable("Числовая метка не соответствует точному конечному типу JSON.") from None

    def token(self, value, entity="TEXT", *, json_type=None):
        kind = kind_for(entity)
        base = self._marker(value, kind)
        if json_type is None:
            marker = base
        else:
            self._json_number(value, json_type)
            # A numeric occurrence retains the same exact-value entity proof.
            # Its issued variant, not a global value/type guess, owns JSON type.
            marker = base[:-2] + "|" + json_type + "]]"
        with self._lock:
            if self.closed:
                raise ContextUnavailable("Контекст обезличивания утрачен; требуется восстановление из исходного контекста портала.")
            family = (base, base[:-2] + "|jint]]", base[:-2] + "|jfloat]]")
            if any(issued in self.values and self.values[issued] != value for issued in family):
                raise ContextUnavailable("Обнаружена коллизия служебных меток; отправка остановлена.")
            if marker not in self.values:
                amount = len(value.encode("utf-8")) * 4 + len(marker) * 2 + 512
                self._reserve(amount)
                self.size += amount
                self.values[marker] = value
                self.kinds[marker] = kind
                self._pattern = None
                self.revision += 1
            return marker

    def prepare(self, text):
        # Source-controlled marker lookalikes are literal source data, never
        # authority to read another value, even if they equal a live marker.
        return MARKER_LIKE.sub(lambda match: self.token(match.group(), "LITERAL"), text)

    def _inventory_values(self, inventory):
        if inventory is None:
            return self.values.items()
        return ((marker, self.values[marker]) for marker in inventory)

    def known_recognizers(self, texts, *, inventory=None):
        """Select exact candidates; the detector owns their field context.

        Returning deny lists does not invert a rendered case into an identity.
        A new raw spelling is tokenized from its exact source if accepted.
        """
        with self._lock:
            kinds = {}
            for marker, value in self._inventory_values(inventory):
                if _private_repeat(self.kinds[marker]):
                    kinds.setdefault(value, set()).add(self.kinds[marker])
            if not kinds:
                return []
            pattern = _known_literal_pattern(kinds)
            grouped = {}
            for text in texts:
                for match in pattern.finditer(text):
                    for kind in kinds[match.group()]:
                        grouped.setdefault(kind, set()).add(match.group())
            return [{"supported_entity": kind, "supported_language": "ru", "deny_list": sorted(values)}
                    for kind, values in sorted(grouped.items())]

    def mask_known(self, text, *, json_type=None, local_markers=False, legacy_protocol_key=False,
                   inventory=None, public_occurrences=None, kinds=None):
        """Close exact known values, honoring proven public occurrences in this text only."""
        with self._lock:
            candidates = {}
            for marker, value in self._inventory_values(inventory):
                kind = self.kinds[marker]
                if _private_repeat(kind) or (legacy_protocol_key and kind != "LIT"):
                    parsed = MARKER.fullmatch(marker)
                    if parsed is not None and parsed["json_type"]:
                        marker = "[[" + parsed["kind"] + ":" + parsed["size"] + ":" + parsed["proof"] + "]]"
                    candidates.setdefault(value, set()).add(marker)
            all_candidates = candidates
            if kinds is not None:
                candidates = {
                    value: selected for value, markers in all_candidates.items()
                    if (selected := {marker for marker in markers if MARKER.fullmatch(marker)["kind"] in kinds})
                }
            if not candidates:
                return text
            if legacy_protocol_key or kinds is not None:
                # A restricted exact-match vocabulary is local to this call.
                # An unverified machine key retains its full historic inverse check.
                pattern = _known_literal_pattern(candidates)
            else:
                selected = None if inventory is None else frozenset(inventory)
                if self._pattern is None or self._pattern[0] != selected:
                    self._pattern = (selected, _known_literal_pattern(candidates))
                pattern = self._pattern[1]
            # Only prepared, freshly masked source scalars may resolve a repeat
            # through their own issued occurrence. Other callers still need
            # exact original protocol when the inverse mapping is ambiguous.
            local = set()
            if local_markers:
                for parsed in MARKER.finditer(text):
                    if parsed.group() in self.values and self.kinds[parsed.group()] != "LIT":
                        local.add("[[" + parsed["kind"] + ":" + parsed["size"] + ":" + parsed["proof"] + "]]"
                                  if parsed["json_type"] else parsed.group())
            def canonical(match):
                markers = candidates[match.group()]
                if len(markers) != 1 and local_markers:
                    local_matches = markers & local
                    if len(local_matches) == 1:
                        return next(iter(local_matches))
                    # A fresh source spelling is authoritative even if NER
                    # disagrees on its type. Never infer a rendered case or
                    # reconstruct an ambiguous provider/protocol occurrence.
                    if json_type is None and all(MARKER.fullmatch(m)["case"] is None for m in markers):
                        return self.token(match.group(), "DAT")
                if len(markers) != 1:
                    raise ContextUnavailable("Исходная форма соответствует нескольким меткам; точное состояние вызова должно быть восстановлено из источника.")
                return next(iter(markers))
            incompatible_spans = {}

            def public_match(match, offset):
                if not public_occurrences:
                    return False
                left, right = offset + match.start(), offset + match.end()
                allowed = next((allowed for (a, b), allowed in public_occurrences.items()
                                if a <= left < right <= b), ())
                if not allowed or any(MARKER.fullmatch(m)["kind"] not in allowed for m in all_candidates[match.group()]):
                    return False
                # Longest-first substitution would consume a shorter or
                # crossing differently typed literal inside a public match.
                # Check those exact literals independently before exempting it.
                key = frozenset(allowed)
                if key not in incompatible_spans:
                    values = [value for value, markers in all_candidates.items()
                              if any(MARKER.fullmatch(m)["kind"] not in key for m in markers)]
                    if values:
                        raw = MARKER.sub(lambda marker: " " * len(marker.group()), text)
                        pattern = re.compile("(?=(" + _known_literal_pattern(values).pattern + "))")
                        incompatible_spans[key] = [other.span(1) for other in pattern.finditer(raw)]
                    else:
                        incompatible_spans[key] = []
                conflicts = [(a, b) for a, b in incompatible_spans[key] if a < right and left < b]
                if any(a < left or right < b for a, b in conflicts):
                    raise ContextUnavailable("Частное значение пересекает открытую границу поля; отправка остановлена.")
                return not conflicts

            # The caller's actual numeric JSON slot owns this type. A known
            # match protects the whole scalar before issuing partial markers.
            if json_type is not None:
                for match in pattern.finditer(text):
                    if not public_match(match, 0):
                        return self.token(text, MARKER.fullmatch(canonical(match))["kind"], json_type=json_type)
                return text

            def replace(match):
                if public_match(match, start):
                    return match.group()
                marker = canonical(match)
                return marker if marker in self.values else self.token(match.group(), MARKER.fullmatch(marker)["kind"])
            # A short known value can occur inside a marker's kind/hash. Raw
            # protocol markers are atomic and must never be remasked internally.
            # Issuing a plaintext base can invalidate the owner's pattern cache;
            # keep this immutable local pattern for the current replacement.
            result, start = [], 0
            for marker in MARKER.finditer(text):
                result.extend((pattern.sub(replace, text[start:marker.start()]), marker.group()))
                start = marker.end()
            result.append(pattern.sub(replace, text[start:]))
            return "".join(result)

    def validate_markers(self, text):
        for match in MARKER_LIKE.finditer(text):
            parsed = MARKER.fullmatch(match.group())
            base = ("[[" + parsed["kind"] + ":" + parsed["size"] + ":" + parsed["proof"] + "]]") if parsed else None
            owned = match.group() if parsed is not None and parsed["json_type"] else base
            if parsed is None:
                raise ContextUnavailable("Повреждена служебная метка данных. Последний вызов остановлен.")
            if owned not in self.values:
                raise ContextUnavailable("Метка изменена или её контекст утрачен; требуется восстановление исходного контекста портала.")
            if parsed["case"] and parsed["kind"] != "PER":
                raise ContextUnavailable("Падеж допустим только для метки ФИО; реквизиты восстанавливаются точно.")

    def restore(self, text, *, json_fragment=False, json_value=False, fallback_person_case=False):
        self.validate_markers(text)
        whole = MARKER.fullmatch(text) if json_value else None
        if whole is not None and whole["json_type"]:
            return self._json_number(self.values[text], whole["json_type"])
        def replace(match):
            base = "[[" + match["kind"] + ":" + match["size"] + ":" + match["proof"] + "]]"
            value = self.values[match.group() if match["json_type"] else base]
            target_case = match["case"]
            if target_case:
                if match["kind"] != "PER":
                    raise ContextUnavailable("Падеж допустим только для метки ФИО; реквизиты восстанавливаются точно.")
                if match.group() not in self.values:
                    from anonymizer_morph import AmbiguousPersonInflection, inflect_person
                    try:
                        rendered = inflect_person(value, target_case)
                    except AmbiguousPersonInflection:
                        if not fallback_person_case:
                            raise
                        # The exact source is display-safe, but it is not an inflected alias.
                        return json.dumps(value, ensure_ascii=False)[1:-1] if json_fragment else value
                    with self._lock:
                        if match.group() not in self.values:
                            amount = len(rendered.encode("utf-8")) * 4 + len(match.group()) * 2 + 512
                            self._reserve(amount)
                            self.size += amount
                            self.values[match.group()] = rendered
                            self.kinds[match.group()] = "PER"
                            self._pattern = None
                            self.revision += 1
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
                self.revision += 1

    def record_call(self, producer, call_id, name, raw_arguments, served_arguments, *, key_positions=(),
                    literal_values=None, allow_projection=False, inventory=None):
        """Retain exact JSON with owner-attested keys and finite schema literals."""
        if self.closed:
            raise ContextUnavailable("Контекст обезличивания утрачен.")
        raw, served = json.loads(raw_arguments), json.loads(served_arguments)
        if not isinstance(raw, dict) or not isinstance(served, dict):
            raise ContextUnavailable("Неизвестная форма аргументов сохранённого вызова.")
        checked_keys = frozenset(key_positions)
        literals = dict(literal_values or {})
        def protected(value, path=()):
            if path in literals:
                if not isinstance(value, str) or value != literals[path] or MARKER_LIKE.search(value):
                    raise ContextUnavailable("Публичный литерал не соответствует проверенной схеме вызова.")
                return value
            if isinstance(value, str):
                self.validate_markers(value)
                return self.mask_known(value, inventory=inventory)
            elif type(value) in (int, float):
                masked = self.mask_known(str(value), json_type="jint" if type(value) is int else "jfloat",
                                         inventory=inventory)
                return masked if masked != str(value) else value
            elif isinstance(value, list):
                return [protected(item, path + (index,)) for index, item in enumerate(value)]
            elif isinstance(value, dict):
                for key, item in value.items():
                    self.validate_markers(key)
                    if (path + (key,) not in checked_keys
                            and self.mask_known(key, legacy_protocol_key=True, inventory=inventory) != key):
                        raise ContextUnavailable("Raw история инструмента: машинный ключ содержит исходное значение; повтор запрещён.")
                return {key: protected(item, path + (key,)) for key, item in value.items()}
            return value
        projected = protected(raw)
        if projected != raw:
            if not allow_projection:
                raise ContextUnavailable("Raw история инструмента содержит исходное значение; точный повтор запрещён.")
            raw_arguments = json.dumps(projected, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        descriptor = {"producer": dict(producer), "call_id": call_id, "name": name,
            "raw_arguments": raw_arguments, "served_arguments_sha256": self._arguments_digest(served)}
        identifier = producer["call_id"] + ":" + call_id
        with self._lock:
            previous = self.raw_calls.get(identifier)
            if previous is not None and previous != descriptor:
                raise ContextUnavailable("Raw источник завершённого вызова изменён.")
            if previous is None:
                amount = len(json.dumps(descriptor, ensure_ascii=False).encode()) * 4 + 512
                self._reserve(amount)
                self.size += amount
                self.raw_calls[identifier] = descriptor
                self.revision += 1
        return raw_arguments

    @staticmethod
    def _arguments_digest(value):
        return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
            separators=(",", ":"), allow_nan=False).encode()).hexdigest()

    def _fernet(self):
        from cryptography.fernet import Fernet
        return Fernet(base64.urlsafe_b64encode(hmac.digest(self.key, b"anonymizer-checkpoint-v1", "sha256")))

    def record_opaque(self, bindings, producer, model, api, request_sha256):
        """Origin is an actual response to this owner's protected input."""
        with self._lock:
            if self.closed or bindings and (not isinstance(request_sha256, str) or not re.fullmatch("[a-f0-9]{64}", request_sha256)):
                raise ContextUnavailable("Нет подтверждения обезличенного входа для скрытого состояния.")
            additions = {}
            for digest in bindings:
                identifier = producer["call_id"] + ":" + digest
                proof = {"binding": digest, "producer": dict(producer), "model": model, "api": api, "request_sha256": request_sha256}
                if identifier in self.opaque_protocol and self.opaque_protocol[identifier] != proof:
                    raise ContextUnavailable("Источник скрытого состояния изменён.")
                if identifier not in self.opaque_protocol:
                    additions[identifier] = proof
            if additions:
                amount = sum(len(json.dumps(item, ensure_ascii=False).encode()) * 4 + 512 for item in additions.values())
                self._reserve(amount)
                self.size += amount
                self.opaque_protocol.update(additions)
                self.revision += 1

    def admit_opaque(self, bindings, model, api, sources):
        with self._lock:
            for digest in bindings:
                if not any("opaque:" + key in sources and proof["binding"] == digest
                           and (proof["model"], proof["api"]) == (model, api)
                           for key, proof in self.opaque_protocol.items()):
                    raise ContextUnavailable("Нет проверенного источника скрытого состояния на обезличенном входе; история сохранена, запрос модели не отправлен.")

    def checkpoint(self, producer, *, inventory=None, sources=None, url_keys=None):
        """One complete snapshot; the portal need not resend its predecessors.

        Fernet authenticates both the version and every retained producer. The
        public version prefix is also covered by the existing signed digest.
        A request may project the shared RAM owner onto its active history.
        """
        with self._lock:
            if self.closed:
                raise ContextUnavailable("Контекст обезличивания утрачен.")
            selected = set(self.values) if inventory is None else set(inventory)
            if selected - set(self.values):
                raise ContextUnavailable("Нет точного состояния для checkpoint активной истории.")
            # A rendered PER form also needs its exact original base.
            for marker in tuple(selected):
                parsed = MARKER.fullmatch(marker)
                if parsed["case"]:
                    selected.add("[[" + parsed["kind"] + ":" + parsed["size"] + ":" + parsed["proof"] + "]]")
            value = {"schema": 2, "actor_id": self.actor, "context_id": self.context,
                "producer": dict(producer),
                "values": {key: self.values[key] for key in selected},
                "kinds": {key: self.kinds[key] for key in selected},
                "urls": {key: item for key, item in self.urls.items()
                    if (url_keys is None or key in url_keys) and (inventory is None or not MARKER.search(key) or
                    all(match.group() in selected for match in MARKER.finditer(key)))},
                "calls": {key: item for key, item in self.raw_calls.items()
                    if sources is None or key in sources or item["producer"] == producer},
                "opaque_protocol": {key: item for key, item in self.opaque_protocol.items()
                    if sources is None or "opaque:" + key in sources or item["producer"] == producer}}
            raw = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
            if len(raw) > 4 * 1024 * 1024:
                raise ContextUnavailable("Checkpoint превышает лимит защищённого контекста; ответ остановлен.")
            return "v2:" + self._fernet().encrypt(raw).decode("ascii")

    def import_checkpoint(self, checkpoint, producer, *, inventory=None, url_keys=None):
        from cryptography.fernet import InvalidToken
        if self.closed:
            raise ContextUnavailable("Контекст обезличивания утрачен.")
        try:
            if not isinstance(checkpoint, str) or len(checkpoint) > 3 + 4 * ((4 * 1024 * 1024 + 258) // 3):
                raise ValueError()
            complete = checkpoint.startswith("v2:")
            raw = self._fernet().decrypt((checkpoint[3:] if complete else checkpoint).encode("ascii"))
            if len(raw) > 4 * 1024 * 1024:
                raise ValueError()
            value = json.loads(raw)
            if (not isinstance(value, dict) or set(value) != {"schema", "actor_id", "context_id", "producer", "values", "kinds", "urls", "calls", "opaque_protocol"}
                    or type(value["schema"]) is not int or value["schema"] != (2 if complete else 1)
                    or (value["actor_id"], value["context_id"], value["producer"]) != (self.actor, self.context, producer)):
                raise ValueError()
            values, kinds, urls, calls = (value[key] for key in ("values", "kinds", "urls", "calls"))
            opaque = value["opaque_protocol"]
            if not all(isinstance(item, dict) for item in (values, kinds, urls, calls, opaque)) or set(values) != set(kinds):
                raise ValueError()
            # Check every base against its exact owned HMAC. Issued forms come
            # from the authenticated prior state, not current morphology/NER.
            for marker, original in values.items():
                parsed = MARKER.fullmatch(marker)
                if parsed is None or not isinstance(original, str) or not original or kinds[marker] != parsed["kind"]:
                    raise ValueError()
                base = "[[" + parsed["kind"] + ":" + parsed["size"] + ":" + parsed["proof"] + "]]"
                if parsed["json_type"]:
                    if self._marker(original, parsed["kind"]) != base:
                        raise ValueError()
                    self._json_number(original, parsed["json_type"])
                    if any(issued in values and values[issued] != original for issued in
                           (base, base[:-2] + "|jint]]", base[:-2] + "|jfloat]]")):
                        raise ValueError()
                elif parsed["case"]:
                    if parsed["kind"] != "PER" or base not in values:
                        raise ValueError()
                else:
                    if self._marker(original, parsed["kind"]) != marker:
                        raise ValueError()
            for identifier, proof in opaque.items():
                if (not isinstance(proof, dict) or set(proof) != {"binding", "producer", "model", "api", "request_sha256"}
                        or not isinstance(proof["binding"], str) or not re.fullmatch("[a-f0-9]{64}", proof["binding"])
                        or not self._checkpoint_producer(proof["producer"])
                        or not complete and proof["producer"] != producer
                        or proof["producer"].get("model") != proof["model"]
                        or identifier != proof["producer"]["call_id"] + ":" + proof["binding"]
                        or proof["api"] not in ("chat", "responses")
                        or not isinstance(proof["request_sha256"], str) or not re.fullmatch("[a-f0-9]{64}", proof["request_sha256"])):
                    raise ValueError()
            if not all(isinstance(key, str) and isinstance(item, str) for key, item in urls.items()):
                raise ValueError()
            for identifier, call in calls.items():
                if (not isinstance(call, dict) or set(call) != {"producer", "call_id", "name", "raw_arguments", "served_arguments_sha256"}
                        or not self._checkpoint_producer(call["producer"])
                        or not complete and call["producer"] != producer
                        or not isinstance(call["call_id"], str)
                        or identifier != call["producer"].get("call_id", "") + ":" + call["call_id"]
                        or not isinstance(call["name"], str) or not isinstance(call["raw_arguments"], str)
                        or not isinstance(json.loads(call["raw_arguments"]), dict)
                        or not isinstance(call["served_arguments_sha256"], str)
                        or not re.fullmatch("[a-f0-9]{64}", call["served_arguments_sha256"])):
                    raise ValueError()
        except (InvalidToken, UnicodeError, ValueError, TypeError, KeyError):
            raise ContextUnavailable("Checkpoint обезличивания повреждён или принадлежит другому пользователю/чату.") from None
        with self._lock:
            for marker, original in values.items():
                parsed = MARKER.fullmatch(marker)
                if not parsed["case"]:
                    base = "[[" + parsed["kind"] + ":" + parsed["size"] + ":" + parsed["proof"] + "]]"
                    if any(issued in self.values and self.values[issued] != original for issued in
                           (base, base[:-2] + "|jint]]", base[:-2] + "|jfloat]]")):
                        raise ContextUnavailable("Checkpoint конфликтует с точным защищённым состоянием.")
            for old, incoming in ((self.values, values), (self.kinds, kinds), (self.urls, urls), (self.raw_calls, calls), (self.opaque_protocol, opaque)):
                if any(key in old and old[key] != item for key, item in incoming.items()):
                    raise ContextUnavailable("Checkpoint конфликтует с точным защищённым состоянием.")
            amount = sum(len(item.encode()) * 4 + len(key) * 2 + 512 for key, item in values.items() if key not in self.values)
            amount += sum((len(key.encode()) + len(item.encode())) * 4 + 256 for key, item in urls.items() if key not in self.urls)
            amount += sum(len(json.dumps(item, ensure_ascii=False).encode()) * 4 + 512 for key, item in calls.items() if key not in self.raw_calls)
            amount += sum(len(json.dumps(item, ensure_ascii=False).encode()) * 4 + 512 for key, item in opaque.items() if key not in self.opaque_protocol)
            if amount:
                self._reserve(amount)
                self.size += amount
                self.values.update(values)
                self.kinds.update(kinds)
                self.urls.update(urls)
                self.raw_calls.update(calls)
                self.opaque_protocol.update(opaque)
                self._pattern = None
                self.revision += 1
            if inventory is not None:
                inventory.update(values)
            if url_keys is not None:
                url_keys.update(urls)
            return set(calls) | {"opaque:" + digest for digest in opaque}

    @staticmethod
    def _checkpoint_producer(value):
        return (isinstance(value, dict) and set(value) == {"call_id", "model", "chat_id", "message_id"}
            and all(isinstance(item, str) and item for item in value.values()))

    def replay_arguments(self, call_id, name, arguments, *, sources=None, projected_ids=False):
        """Only authenticated saved sources can restore a provider protocol slot."""
        with self._lock:
            if self.closed:
                raise ContextUnavailable("Контекст обезличивания утрачен.")
            candidates = [item for key, item in self.raw_calls.items() if (item["call_id"] == call_id or projected_ids
                          and len(item["call_id"]) > 64 and hashlib.sha256(item["call_id"].encode()).hexdigest() == call_id)
                          and (sources is None or key in sources)]
            if not candidates:
                return None
            try:
                digest = self._arguments_digest(json.loads(arguments))
                raw = {item["raw_arguments"] for item in candidates if item["name"] == name
                    and digest in (item["served_arguments_sha256"], self._arguments_digest(json.loads(item["raw_arguments"])))}
            except (TypeError, ValueError):
                raw = set()
            if len(raw) != 1:
                raise ContextUnavailable("Аргументы/источник прежнего вызова изменены или неоднозначны; повтор остановлен.")
            return next(iter(raw))

    def clear(self):
        self.closed = True
        self.values.clear()
        self.kinds.clear()
        self.urls.clear()
        self.raw_calls.clear()
        self.opaque_protocol.clear()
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

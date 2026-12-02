"""Explicit form fields and simple pipe/TSV columns, in source coordinates.

This is deliberately not a document parser: no quoting, merged cells, HTML,
layout recovery, or inference from unlabelled prose. A bare JSON leaf has no
field context. The same value in another field is evaluated independently.
"""

from dataclasses import dataclass
import re

from presidio_analyzer import EntityRecognizer, PatternRecognizer, RecognizerResult
from presidio_analyzer.context_aware_enhancers import ContextAwareEnhancer


ORG = r"(?:организация|компания|поставщик|покупатель|банк|клиент|подрядчик|исполнитель|продавец|плательщик|отправитель|получатель|перевозчик)(?:[ \t]+(?:покупателя|поставщика|получателя|отправителя))?"
PERSON = r"(?:представитель|заявитель|менеджер|секретарь|контакт(?:ное лицо)?)(?:[ \t]+(?:покупателя|продавца|поставщика|получателя))?"
ADDRESS = r"(?:(?:почтовый|юридический|фактический)\s+)?адрес(?:[ \t]+[а-яё]+){0,2}"
BUSINESS = r"(?:(?:номер|код)\s+(?:заказа|партии|детали|комплекта|каталога|проекта|ошибки|операции)|маршрутная\s+карта|заказ|партия|протокол|задача|заявка|маршрут|спецификация|артикул|сч[её]т)"
SENSITIVE = r"(?:ИНН|КПП|БИК|ОГРН(?:ИП)?|СНИЛС|паспорт|телефон|тел\.|(?:эл\.?\s*)?почта|e-mail|р/с|к/с|(?:лицевой|расч[её]тный|корреспондентский)\s+сч[её]т|номер\s+карты)"
HEADER = re.compile(rf"(?i)(?<!\w)(?P<label>{ADDRESS}|{ORG}|{PERSON}|{BUSINESS}|{SENSITIVE})(?!\w)[ \t]*(?P<sep>:|№)[ \t]*")
BUSINESS_HEADER = re.compile(rf"(?i)(?<!\w)(?P<label>{BUSINESS})(?!\w)[ \t]+(?:[:№][ \t]*)?")
STANDALONE = re.compile(rf"(?i)^[ \t]*(?P<label>{ADDRESS}|{ORG}|{PERSON}|{SENSITIVE})[ \t]*:?[ \t]*$")


@dataclass(frozen=True)
class Field:
    kind: str
    start: int
    end: int
    header: int


def _kind(label):
    for expression, kind in ((ADDRESS, "LOCATION"), (ORG, "ORGANIZATION"), (PERSON, "PERSON"), (BUSINESS, "BUSINESS"), (SENSITIVE, "SENSITIVE")):
        if re.fullmatch(expression, label, re.I):
            return kind
    return None


def source_fields(text):
    """Only explicitly signed values; offsets always refer to untouched input."""
    lines = list(re.finditer(r"[^\n]*(?:\n|$)", text))
    fields = []
    for index, line in enumerate(lines):
        body = line.group().rstrip("\r\n")
        if not body.strip() or "|" in body or "\t" in body.strip():
            continue
        headers = list(HEADER.finditer(body))
        for business in BUSINESS_HEADER.finditer(body):
            if not any(h.start() <= business.start() < h.end() for h in headers):
                headers.append(business)
        headers.sort(key=lambda h: h.start())
        standalone = STANDALONE.fullmatch(body)
        if standalone and not headers:
            headers = [standalone]
        for pos, header in enumerate(headers):
            label = header.group("label")
            kind = _kind(label)
            start = line.start() + header.end()
            end = line.start() + (headers[pos + 1].start() if pos + 1 < len(headers) else len(body))
            # A header alone binds the next nonempty line, never an entire page.
            if not text[start:end].strip() and index + 1 < len(lines):
                following = lines[index + 1]
                if not following.group().strip() or HEADER.search(following.group()):
                    continue
                start, end = following.start(), following.end()
            # Addresses may continue while the previous line ends in a comma.
            # This explicit continuation does not consume a following body line
            # or a newly signed field. No address-part catalogue is introduced.
            if kind == "LOCATION":
                next_index = index + (2 if start >= line.end() else 1)
                while text[start:end].rstrip().endswith(",") and next_index < len(lines):
                    following = lines[next_index]
                    if not following.group().strip() or HEADER.search(following.group()) or STANDALONE.fullmatch(following.group().strip()):
                        break
                    if following.end() - start > 600:
                        break
                    end = following.end()
                    next_index += 1
            # Inline fields end at a semicolon. Ordinary business IDs are one
            # lexical value, so narrative after them cannot become an exemption.
            end = min(end, text.find(";", start, end) if ";" in text[start:end] else end)
            if kind == "ORGANIZATION":
                role = re.search(r",[ \t]*(?:(?:генеральный[ \t]+)?директор|представитель)[ \t]+", text[start:end], re.I)
                if role:
                    # A separately signed person role ends this company field;
                    # it can also stop an overgrown native ORG span, without
                    # cutting multiline company names in the general case.
                    boundary = start + role.start()
                    fields.append(Field("BOUNDARY", start + role.end(), start + role.end(), boundary))
                    end = start + role.start()
            while start < end and text[start].isspace():
                start += 1
            while end > start and (text[end - 1].isspace() or text[end - 1] in ".,"):
                end -= 1
            if kind == "BUSINESS":
                token = re.match(r"[^\s;:,]+", text[start:end])
                end = start + len(token.group()) if token else start
            if start < end:
                fields.append(Field(kind, start, end, line.start() + header.start()))

    # Plain pipe/TSV tables only. A recognized header establishes column meaning
    # until a blank/non-table line; separator rows contain no values. Empty cells
    # retain their index and repeated values never use str.find for positioning.
    columns = None
    separator = None
    ordinary = {"артикул", "кол-во", "количество", "цена", "цена, руб.", "сумма", "сумма, руб.", "роль"}
    for line in lines:
        body = line.group().rstrip("\r\n")
        sep = "|" if "|" in body else "\t" if "\t" in body else None
        if sep is None or not body.strip():
            columns = separator = None
            continue
        cells = list(re.finditer(r"[^" + re.escape(sep) + r"]+|(?<=" + re.escape(sep) + r")(?=" + re.escape(sep) + r")", body))
        if sep == "|":
            cells = [c for c in cells if c.group().strip() or (c.start() > 0 and c.end() < len(body))]
        kinds = [_kind(c.group().strip()) or ("BUSINESS" if c.group().strip().casefold() in ordinary else None) for c in cells]
        if any(k in {"ORGANIZATION", "PERSON", "SENSITIVE", "LOCATION"} for k in kinds) and all(k is not None or not c.group().strip() for c, k in zip(cells, kinds)):
            columns, separator = kinds, sep
            continue
        if columns is None or sep != separator or len(cells) != len(columns):
            columns = separator = None
            continue
        for cell, kind in zip(cells, columns):
            raw = cell.group()
            if not kind or not raw.strip() or re.fullmatch(r"[\s:\-]+", raw):
                continue
            start = line.start() + cell.start() + len(raw) - len(raw.lstrip())
            end = line.start() + cell.end() - len(raw) + len(raw.rstrip())
            fields.append(Field(kind, start, end, start))
    return fields


def known_value_recognizer(entity, values, name="KnownSourceValues"):
    """Native escaped literal matching, shared by signed fields and session input."""
    return PatternRecognizer(
        name=name, supported_entity=entity, supported_language="ru",
        deny_list=list(dict.fromkeys(values)), deny_list_score=1.0,
        global_regex_flags=0,
    )


class SignedFieldRecognizer(EntityRecognizer):
    """Complete explicitly typed company/name/address values, without identity inference."""

    def __init__(self):
        super().__init__(supported_entities=["PERSON", "ORGANIZATION", "LOCATION"], supported_language="ru")

    def analyze(self, text, entities, nlp_artifacts=None):
        results = []
        companies = []
        for field in source_fields(text):
            value = text[field.start:field.end]
            if field.kind not in entities or not any(c.isalpha() for c in value):
                continue
            # Labels such as "Контакт" can also contain phone/email only.
            if field.kind == "PERSON" and not re.fullmatch(r"[А-ЯЁа-яё][А-ЯЁа-яё .\-]+", value):
                continue
            results.append(RecognizerResult(field.kind, field.start, field.end, 0.8))
            if field.kind == "ORGANIZATION":
                companies.append(value)
        # Exact same-text references only, using Presidio's ready literal-list
        # recognizer. No lemmas, cross-request state, or entity resolution.
        if companies:
            repeated = known_value_recognizer("ORGANIZATION", companies).analyze(text, ["ORGANIZATION"], nlp_artifacts)
            for result in repeated:
                # This registry recognizer owns the composed result. Otherwise
                # Presidio's native per-recognizer context phase cannot find an
                # unregistered temporary helper and drops its detections.
                result.recognition_metadata = None
            results.extend(repeated)
        return results


class SourceFieldContextEnhancer(ContextAwareEnhancer):
    """One source-local policy for ordinary signed IDs and crossed field headers."""

    def __init__(self):
        super().__init__(0, 0, 0, 0)

    def enhance_using_context(self, text, raw_results, nlp_artifacts, recognizers, context=None):
        fields = source_fields(text)
        results = []
        people = {i for r in raw_results if r.entity_type == "PERSON" for i in range(r.start, r.end)}
        for result in raw_results:
            owner = (result.recognition_metadata or {}).get(RecognizerResult.RECOGNIZER_NAME_KEY)
            # A party-role label (e.g. Покупатель) can name an individual. The
            # field/literal fallback must not relabel a fully covered native
            # PERSON as a company. ИП + ФИО remains a valid nested company/name:
            # its ИП prefix is outside the PERSON span and prevents this case.
            if result.entity_type == "ORGANIZATION" and owner in {"SignedFieldRecognizer", "KnownSourceValues"}:
                meaningful = {i for i in range(result.start, result.end) if text[i].isalnum()}
                if meaningful and meaningful <= people:
                    continue
            if any(f.kind == "BUSINESS" and f.start <= result.start and result.end <= f.end for f in fields):
                continue
            for field in fields:
                if field.header <= result.start < field.start:
                    if result.end <= field.start:
                        result.end = result.start  # a header alone is not PII
                    else:
                        result.start = field.start
                if result.start < field.header < result.end:
                    result.end = len(text[:field.header].rstrip())
                    break
            if result.end > result.start:
                results.append(result)
        return results

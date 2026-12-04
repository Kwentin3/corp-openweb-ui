"""Explicit form fields and simple pipe/TSV columns, in source coordinates.

This is deliberately not a document parser: no quoting, merged cells, HTML,
layout recovery, or inference from unlabelled prose. A bare JSON leaf has no
field context. The same value in another field is evaluated independently.
"""

from dataclasses import dataclass
import csv
import re

from razdel import sentenize

from presidio_analyzer import EntityRecognizer, PatternRecognizer, RecognizerResult
from presidio_analyzer.context_aware_enhancers import ContextAwareEnhancer


ORG = r"(?:организация|компания|поставщик|покупатель|заказчик|банк|клиент|подрядчик|исполнитель|продавец|плательщик|отправитель|получатель|перевозчик)(?:[ \t]+(?:покупателя|поставщика|получателя|отправителя))?"
PERSON = r"(?:представитель|заявитель|менеджер|секретарь|контакт(?:ное лицо)?)(?:[ \t]+(?:покупателя|продавца|поставщика|получателя))?"
ADDRESS = r"(?:(?:(?:почтовый|юридический|фактический|новый|старый)\s+)?адрес(?:[ \t]+[а-яё]+){0,6}|место[ \t]+разгрузки)"
BUSINESS = r"(?:(?:номер|код)\s+(?:заказа|партии|детали|комплекта|каталога|проекта|ошибки|операции)|маршрутная\s+карта|заказ|партия|протокол|задача|заявка|маршрут|спецификация|артикул|сч[её]т[ \t]+на[ \t]+оплату)"
# An ambiguous account/invoice heading supplies context only: it must never
# declare an arbitrary short or OCR value to be a bank account by itself.
BANK_CONTEXT = r"сч[её]т"
SENSITIVE_TYPES = (
    ("INN_RU", r"ИНН"), ("KPP_RU", r"КПП"), ("BIK_RU", r"БИК"),
    ("OGRNIP", r"ОГРНИП"), ("OGRN", r"ОГРН"), ("SNILS", r"СНИЛС"),
    ("PASSPORT_RF", r"(?:паспорт(?:а|у|ом|е)?|серия[ \t]+паспорта)"),
    ("BANK_ACCOUNT_RF", r"(?:[рк]/с|(?:лицевой|расч[её]тный|корреспондентский|банковский)[ \t]+сч[её]т)"),
    ("CREDIT_CARD", r"(?:карта|номер[ \t]+карты)"),
    ("PHONE_RF", r"(?:телефон|тел\.)"),
    ("EMAIL_ADDRESS", r"(?:(?:эл\.?[ \t]*)?почта|e-mail)"),
)
SENSITIVE = r"(?:" + "|".join(head for _, head in SENSITIVE_TYPES) + r")(?:[ \t]+[а-яёa-z]+){0,4}"
ADDRESS_INTRODUCER = r"по[ \t]+адресу"
ADDRESS_SLOT = re.compile(rf"(?i)(?<!\w)(?P<label>{ADDRESS_INTRODUCER})[ \t]+")
SENSITIVE_NUMBER = re.compile(rf"(?i)(?<!\w)(?P<label>{SENSITIVE}|{BANK_CONTEXT})[ \t]+(?=[+0-9ОоOoІіIlLЗз])")
RAW_NUMBER = re.compile(r"[+0-9ОоOoІіIlLЗз]+(?:[ \t\r\n()/.-]+[0-9ОоOoІіIlLЗз]+)*")
NEXT_VALUE_HEADER = re.compile(r"[^\W\d_]+(?:[ \t]+[^\W\d_]+){0,4}[ \t]*:")
SEPARATOR = r"[:№—–]"
HEADER = re.compile(rf"(?i)(?<!\w)(?P<label>{ADDRESS}|{ORG}|{PERSON}|{BUSINESS}|{SENSITIVE}|{BANK_CONTEXT})(?!\w)[ \t]*(?P<sep>{SEPARATOR})[ \t]*")
BUSINESS_HEADER = re.compile(rf"(?i)(?<!\w)(?P<label>{BUSINESS})(?!\w)[ \t]+(?:{SEPARATOR}[ \t]*)?")
STANDALONE = re.compile(rf"(?i)^[ \t]*(?P<label>{ADDRESS}|{ORG}|{PERSON}|{SENSITIVE}|{BANK_CONTEXT})[ \t]*{SEPARATOR}?[ \t]*$")


@dataclass(frozen=True)
class Field:
    kind: str
    start: int
    end: int
    header: int
    entity: str | None = None
    declared: bool = False


def _kind(label):
    for expression, kind in ((rf"(?:{ADDRESS}|{ADDRESS_INTRODUCER})", "LOCATION"), (ORG, "ORGANIZATION"), (PERSON, "PERSON"), (BUSINESS, "BUSINESS"), (SENSITIVE, "SENSITIVE"), (BANK_CONTEXT, "BANK_CONTEXT")):
        if re.fullmatch(expression, label, re.I):
            return kind
    return None


def _field_entity(label):
    entity = next((entity for entity, head in SENSITIVE_TYPES if re.match(rf"(?:{head})(?!\w)", label, re.I)), None)
    # These ambiguous headings supply context for the ready 20-digit rule;
    # only kind SENSITIVE declares a complete arbitrary numeric value.
    return entity or ("BANK_ACCOUNT_RF" if re.fullmatch(rf"(?:{BANK_CONTEXT}|банк)", label, re.I) else None)


_ORDINARY_COLUMNS = {"артикул", "кол-во", "количество", "цена", "цена, руб.", "сумма", "сумма, руб.", "роль"}


def _column_kind(label):
    exact = _kind(label) or ("BUSINESS" if label.casefold() in _ORDINARY_COLUMNS else None)
    if exact:
        return exact
    # A qualifier does not invalidate an otherwise explicit column heading.
    # Unknown columns remain unknown; no role/title catalogue is inferred.
    kinds = {_kind(word) for word in label.split()} - {None}
    if label.split() and label.split()[0].casefold() in _ORDINARY_COLUMNS:
        kinds.add("BUSINESS")
    return next(iter(kinds)) if len(kinds) == 1 else None


def _plain_cells(body, separator):
    """Native CSV decoding plus exact coordinates for unquoted physical rows.

    Quoted CSV cells are deliberately unsupported here. Do not guess decoded
    offsets or use str.find on repeated values; leave those rows to NER.
    """
    try:
        decoded = next(csv.reader([body], delimiter=separator, skipinitialspace=True, strict=True))
    except (csv.Error, StopIteration):
        return None
    raw = body.split(separator)
    if len(raw) != len(decoded) or any(value.lstrip().startswith('"') or value.lstrip(" ") != parsed for value, parsed in zip(raw, decoded)):
        return None
    cells = []
    offset = 0
    for value in raw:
        cells.append((value.strip(), offset + len(value) - len(value.lstrip()), offset + len(value.rstrip())))
        offset += len(value) + 1
    return cells


def _table_fields(lines):
    fields, rows = [], set()
    columns = separator = None
    for line in lines:
        body = line.group().rstrip("\r\n")
        header = None
        for delimiter in ("|", "\t", ";"):
            if delimiter not in body:
                continue
            cells = _plain_cells(body, delimiter)
            if cells is None:
                continue
            labels = [value for value, _, _ in cells if value]
            exact = [kind for label in labels if (kind := _kind(label) or ("BUSINESS" if label.casefold() in _ORDINARY_COLUMNS else None))]
            if len(exact) >= 2 and labels and all(not any(c.isdigit() or c in ":№@" for c in label) for label in labels):
                header = (delimiter, [(_column_kind(value), _field_entity(value)) for value, _, _ in cells])
                break
        if header:
            separator, columns = header
            rows.add(line.start())
            fields.append(Field("HEADER", line.start(), line.start() + len(body), line.start()))
            continue
        cells = _plain_cells(body, separator) if separator and separator in body else None
        if cells is None or len(cells) != len(columns):
            columns = separator = None
            continue
        rows.add(line.start())
        for (value, start, end), (kind, entity) in zip(cells, columns):
            if kind and value and not re.fullmatch(r"[\s:\-]+", value):
                fields.append(Field(kind, line.start() + start, line.start() + end, line.start() + start, entity))
    return fields, rows


def _starts_field(text, header, sentences):
    start = text.rfind("\n", 0, header) + 1
    if not text[start:header].strip(" \t-*#"):
        return True
    sentence = next((s for s in sentences if s.start <= header < s.stop), None)
    return sentence is not None and not text[sentence.start:header].strip(" \t-*#")


def source_fields(text):
    """Only explicitly signed values; offsets always refer to untouched input."""
    lines = list(re.finditer(r"[^\n]*(?:\n|$)", text))
    fields, table_rows = _table_fields(lines)
    sentences = list(sentenize(text))
    for index, line in enumerate(lines):
        body = line.group().rstrip("\r\n")
        if not body.strip() or line.start() in table_rows or "|" in body:
            continue
        headers = list(HEADER.finditer(body))
        for extra in [*ADDRESS_SLOT.finditer(body), *SENSITIVE_NUMBER.finditer(body)]:
            if not any(h.start() <= extra.start() < h.end() for h in headers):
                headers.append(extra)
        for business in BUSINESS_HEADER.finditer(body):
            if not any(h.start() <= business.start() < h.end() for h in headers):
                headers.append(business)
        # A dash inside a name or narrative is not a field delimiter. Reuse
        # the existing explicit-address boundary: line/sentence start only.
        headers = [h for h in headers if not re.search(r"[—–]", h.group())
                   or _starts_field(text, line.start() + h.start(), sentences)]
        headers.sort(key=lambda h: h.start())
        standalone = STANDALONE.fullmatch(body)
        if standalone and not headers:
            headers = [standalone]
        for pos, header in enumerate(headers):
            label = header.group("label")
            kind = _kind(label)
            entity = _field_entity(label)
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
            # A signed value is not the rest of its paragraph. Razdel owns
            # sentence boundaries, including abbreviations and quoted names.
            if kind != "BUSINESS":
                sentence = next((s for s in sentences if s.start <= start < s.stop), None)
                if sentence is not None:
                    end = min(end, sentence.stop)
            if entity == "BANK_ACCOUNT_RF" and kind != "SENSITIVE":
                value_start = start
                while value_start < end and text[value_start].isspace():
                    value_start += 1
                number = RAW_NUMBER.match(text, value_start, end)
                if number is not None:
                    end = number.end()
                elif kind == "BANK_CONTEXT":
                    continue
            if kind == "SENSITIVE" and entity:
                # Explicitly separated fields are complete declared values; a
                # bare prose introducer owns only its following numeric run.
                # Grouping is unbounded by digit counts and is never repaired.
                if not re.search(SEPARATOR, header.group()):
                    number = RAW_NUMBER.match(text, start, end)
                    if number is not None:
                        end = number.end()
                else:
                    next_index = index + (2 if start >= line.end() else 1)
                    while next_index < len(lines):
                        following = lines[next_index]
                        raw = following.group().rstrip("\r\n")
                        padding = len(raw) - len(raw.lstrip())
                        number = RAW_NUMBER.match(raw, padding)
                        if number is None:
                            break
                        end = following.start() + number.end()
                        next_index += 1
                        if raw[number.end():].strip():
                            break
                comma = text.find(",", start, end)
                if comma >= 0:
                    end = comma
                # Any explicit following colon field is a boundary, including
                # an ordinary field unknown to the PII classifier. This does
                # not turn that unknown heading into a new entity/category.
                following = next((m for m in NEXT_VALUE_HEADER.finditer(text, start, end) if m.start() > start and text[m.start() - 1].isspace()), None)
                if following is not None:
                    end = following.start()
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
                fields.append(Field(kind, start, end, line.start() + header.start(), entity, bool(re.fullmatch(ADDRESS_INTRODUCER, label, re.I))))

    return fields


def known_value_recognizer(entity, values, name="KnownSourceValues"):
    """Native escaped literal matching, shared by signed fields and session input."""
    return PatternRecognizer(
        name=name, supported_entity=entity, supported_language="ru",
        deny_list=list(dict.fromkeys(values)), deny_list_score=1.0,
        global_regex_flags=0,
    )


def _declared_location(text, field):
    if field.declared:
        return True
    if field.header == field.start:  # an explicitly typed plain table cell
        return True
    return _starts_field(text, field.header, sentenize(text))


class SignedFieldRecognizer(EntityRecognizer):
    """Complete explicitly typed company/name values, without identity inference."""

    def __init__(self):
        super().__init__(supported_entities=["PERSON", "ORGANIZATION", "LOCATION", *[entity for entity, _ in SENSITIVE_TYPES]], supported_language="ru")

    def analyze(self, text, entities, nlp_artifacts=None):
        results = []
        companies = []
        for field in source_fields(text):
            value = text[field.start:field.end]
            entity = field.entity if field.kind == "SENSITIVE" else field.kind
            if entity not in self.supported_entities or entity not in entities or not value:
                continue
            if field.kind != "SENSITIVE" and not any(c.isalpha() for c in value):
                continue
            # A complete typed address value is different from an occurrence
            # of the word адрес inside prose. Its limits are the native sentence,
            # explicit multiline field or exact table cell established above.
            if field.kind == "LOCATION" and not _declared_location(text, field):
                continue
            # Labels such as "Контакт" can also contain phone/email only.
            if field.kind == "PERSON" and not re.fullmatch(r"[А-ЯЁа-яё][А-ЯЁа-яё .\-]+", value):
                continue
            results.append(RecognizerResult(entity, field.start, field.end, 0.8))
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

    def enhance_using_context(self, text, raw_recognizer_results, other_raw_recognizer_results, nlp_artifacts, context=None):
        # A decoded immediate JSON key declares the same bounded value as a
        # plaintext/table heading. Native per-recognizer context runs even when
        # analyze() found nothing: new OCR/invalid values need no prior mapping.
        if context and len(context) == 1 and _kind(context[0].strip()) == "SENSITIVE" and text.strip():
            entity = _field_entity(context[0].strip())
            if entity:
                return [*raw_recognizer_results, RecognizerResult(
                    entity, 0, len(text), 0.8,
                    recognition_metadata={
                        RecognizerResult.RECOGNIZER_IDENTIFIER_KEY: self.id,
                        RecognizerResult.RECOGNIZER_NAME_KEY: self.name,
                    },
                )]
        return raw_recognizer_results


class SourceFieldContextEnhancer(ContextAwareEnhancer):
    """One source-local policy for ordinary signed IDs and crossed field headers."""

    def __init__(self):
        super().__init__(0, 0, 0, 0)

    def enhance_using_context(self, text, raw_results, nlp_artifacts, recognizers, context=None):
        fields = source_fields(text)
        results = []
        people = {i for r in raw_results if r.entity_type == "PERSON" for i in range(r.start, r.end)}
        emails = {i for r in raw_results if r.entity_type == "EMAIL_ADDRESS" for i in range(r.start, r.end)}
        address_parts = [r for r in raw_results if (r.recognition_metadata or {}).get(RecognizerResult.RECOGNIZER_NAME_KEY) == "NatashaAddressRecognizer"]
        for result in raw_results:
            if any(f.kind == "HEADER" and f.start <= result.start and result.end <= f.end for f in fields):
                continue
            owner = (result.recognition_metadata or {}).get(RecognizerResult.RECOGNIZER_NAME_KEY)
            if result.entity_type == "LOCATION" and owner == "SignedFieldRecognizer":
                meaningful = {i for i in range(result.start, result.end) if text[i].isalnum()}
                if meaningful and meaningful <= emails:
                    continue
                # Razdel may treat a terminal building letter as a person's
                # initial and retain the next sentence. Resolve only that
                # address-field ambiguity, using native part spans to preserve
                # street initials and a directly following address component.
                for stop in re.finditer(r"\b[А-ЯЁA-Z]\.[ \t]+(?=[А-ЯЁA-Z][а-яёa-z]{2,})", text[result.start:result.end]):
                    boundary = result.start + stop.start() + 2
                    next_word = result.start + stop.end()
                    if not any(p.start < boundary < p.end or p.start == next_word for p in address_parts):
                        result.end = boundary
                        break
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
            # The ready RF bank rule is any 20 digits at score 0.3, without a
            # validator. A source-local account field is required; unrelated
            # numbers elsewhere in the document cannot inherit its context.
            # Qualified bank fields still declare full OCR/invalid values via
            # SignedFieldRecognizer, while known session values keep their owner.
            if result.entity_type == "BANK_ACCOUNT_RF" and owner == "BankAccountRfRecognizer":
                bank_field = any(
                    f.entity == "BANK_ACCOUNT_RF"
                    and f.start <= result.start and result.end <= f.end
                    for f in fields
                )
                bank_key = context and len(context) == 1 and (
                    _field_entity(context[0].strip()) == "BANK_ACCOUNT_RF"
                )
                if not bank_field and not bank_key:
                    continue
            # The decoded immediate JSON key is classifier input for a numeric
            # scalar, never permission to suppress people/companies/addresses.
            if context and len(context) == 1 and _kind(context[0].strip()) == "BUSINESS" and result.entity_type not in {"PERSON", "ORGANIZATION", "LOCATION", "ADDRESS", "PER", "ORG", "LOC", "ADR", "LITERAL", "LIT"} and text.strip() and all(c.isdecimal() or c in " \t\r\n-./" for c in text) and any(c.isdecimal() for c in text):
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

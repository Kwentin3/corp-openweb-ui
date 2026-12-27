"""Explicit fields and confirmed personal literals, source coordinates.

This is deliberately not a document parser: no quoting, merged cells, HTML,
layout recovery or participant identity inference. A decoded JSON leaf has only
its own field context; document-derived candidates never cross source items.
"""

from copy import copy
from dataclasses import dataclass
from datetime import datetime
import csv
import math
import re
import unicodedata
import regex

from razdel import sentenize, tokenize
from spacy.lang.lex_attrs import like_url

from presidio_analyzer import EntityRecognizer, Pattern, PatternRecognizer, RecognizerResult
from presidio_analyzer.context_aware_enhancers import ContextAwareEnhancer
from presidio_analyzer.predefined_recognizers import EmailRecognizer, PhoneRecognizer, UrlRecognizer
from presidio_ru_recognizers import InnRecognizer, OgrnRecognizer, OgrnipRecognizer, inn10, inn12
from presidio_ru_recognizers.checksums import ogrn, ogrnip

from rubert_person import split_signatures


ORG = r"(?:организация|компания|поставщик|покупатель|заказчик|банк|клиент|подрядчик|исполнитель|продавец|плательщик|отправитель|получатель|перевозчик)(?:[ \t]+(?:покупателя|поставщика|получателя|отправителя))?"
FULL_NAME_LABEL = r"(?:фио|ф\.[ \t]*и\.[ \t]*о\.)"
PERSON = rf"(?:{FULL_NAME_LABEL}|представитель|заявитель|менеджер|секретарь|контакт(?:ное лицо)?)(?:[ \t]+(?:покупателя|продавца|поставщика|получателя))?"
PERSONAL_ADDRESS_OWNER = r"(?:физлица|физического[ \t]+лица|ИП)"
RESIDENCE_LABEL = (
    r"(?:(?:адрес[ \t]+проживания|(?:адрес[ \t]+)?(?:фактического[ \t]+)?мест[оа][ \t]+жительства)"
    rf"(?:[ \t]+{PERSONAL_ADDRESS_OWNER})?(?:[ \t]*\((?:регистрации|при[ \t]+несовпадении|если[ \t]+отличается)\))?"
    r"(?:[ \t]+или[ \t]+места[ \t]+пребывания)?"
    rf"|адрес[ \t]+регистрации[ \t]+(?:{PERSONAL_ADDRESS_OWNER}|по[ \t]+месту[ \t]+жительства))"
    r"(?:[ \t]+(?:на[ \t]+территории|за[ \t]+пределами[ \t]+территории)[ \t]+Российской[ \t]+Федерации)?"
    r"(?:[ \t]*,[ \t]*(?:почтовый[ \t]+)?индекс)?"
)
RESIDENCE_SLOT = rf"(?:проживает[ \t]+по[ \t]+адресу|{RESIDENCE_LABEL}(?=[ \t]+\())"
RESIDENCE_FORM_LABEL = r"адрес[ \t]+места[ \t]+жительства"
RESIDENCE_FORM_INLINE = re.compile(
    rf"(?i)^[ \t]*(?P<label>{RESIDENCE_FORM_LABEL})[ \t]+(?=[^:\r\n;,]+,)")
RESIDENCE_FORM_REGION = re.compile(
    rf"(?i)^[ \t]*{RESIDENCE_FORM_LABEL}[ \t]+на[ \t]+территории"
    r"(?:[ \t]+[а-яё-]+){1,4}[ \t]*$")
RESIDENCE_FORM_NOTE = re.compile(r"(?i)^[ \t]*\([ \t]*указывается\b[^()\r\n]*\)[ \t]*$")
REGISTRATION_LABEL = r"адрес[ \t]+регистрации"
REGISTRATION_SLOT = r"зарегистрирован(?:а)?[ \t]+по[ \t]+адресу"
ADDRESS = rf"(?:{RESIDENCE_LABEL}|(?:(?:почтовый|юридический|фактический|новый|старый)\s+)?адрес(?:[ \t]+[а-яё]+){{0,6}}|место[ \t]+разгрузки)"
DOCUMENT = r"(?:запрос|авансовый[ \t]+отч[её]т)"
BUSINESS = rf"(?:(?:номер|код)\s+(?:заказа|партии|детали|комплекта|каталога|проекта|ошибки|операции)|маршрутная\s+карта|заказ|партия|протокол|задача|заявка|маршрут|спецификация|артикул|сч[её]т[ \t]+на[ \t]+оплату|{DOCUMENT})"
# An ambiguous account/invoice heading supplies context only: it must never
# declare an arbitrary short or OCR value to be a bank account by itself.
BANK_CONTEXT = r"сч[её]т"
AMOUNT = r"(?:сумма(?:[ \t]+к[ \t]+оплате)?|итого[ \t]+к[ \t]+оплате)(?:,[ \t]*руб\.?)?"
AMOUNT_VALUE = re.compile(r"\d+(?:[ \t\u00a0\u202f]+\d{3})*(?:[.,]\d{1,2})?(?![\w]|[.,]\d)")
DECODED_AMOUNT_VALUE = re.compile(r"[+-]?[0-9]+(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?")
PUBLIC_OCCURRENCE_TYPES = {
    "PUBLIC_AMOUNT": frozenset({"ACC"}),
    "PUBLIC_BANK_ACCOUNT_RF": frozenset({"BANK_ACCOUNT_RF", "ACC"}),
    "PUBLIC_PHONE_RF": frozenset({"PHONE_RF", "TEL"}),
    "PUBLIC_EMAIL_ADDRESS": frozenset({"EMAIL_ADDRESS", "EML"}),
}


def _rf_label(token):
    """Equivalent printed RF heading, never a transformation of source values."""
    equivalents = {"А": "АA", "К": "КK", "Н": "НH", "О": "ОO0",
                   "Р": "РP", "С": "СC", "Т": "ТT"}
    return r"[ \t]*".join("[" + equivalents[letter] + "]" if letter in equivalents
                         else re.escape(letter) for letter in token.upper())


BANK_ACCOUNT_SHORT_TAIL = rf"[ \t]*{_rf_label('с')}(?:[ \t]*ч(?:[её]т)?)?\.?"
CORRESPONDENT_ACCOUNT_SHORT = (
    rf"(?:{_rf_label('к')}[ \t]*[/\\]"
    rf"|{_rf_label('кор')}(?:[ \t]*[/\\.]|[ \t]+(?={_rf_label('сч')}))){BANK_ACCOUNT_SHORT_TAIL}"
)
BANK_ACCOUNT_SHORT = (
    rf"(?:{_rf_label('р')}[ \t]*[/\\]{BANK_ACCOUNT_SHORT_TAIL}|{CORRESPONDENT_ACCOUNT_SHORT})"
)
PERSONAL_ACCOUNT_SHORT = rf"{_rf_label('л/с')}(?:[ \t]*ч)?\.?"
PERSONAL_ACCOUNT_HEADING = rf"(?:{PERSONAL_ACCOUNT_SHORT}|лицевой[ \t]+сч[её]т)"
BANK_ACCOUNT_HEADING = (
    rf"(?:{BANK_ACCOUNT_SHORT}|{PERSONAL_ACCOUNT_HEADING}|(?:номер[ \t]+)?{_rf_label('ЕКС')}"
    r"|(?:номер[ \t]+)?казначейского[ \t]+сч[её]та"
    r"|(?:расч[её]тный|корреспондентский|банковский|казначейский)[ \t]+сч[её]т"
    r"|сч[её]т[ \t]+для[ \t]+перечисления)"
)
BANK_FIELD = rf"(?:{_rf_label('БИК')}|{BANK_ACCOUNT_HEADING})"
BANK_FIELD_END = re.compile(rf"(?i)(?<!\w)(?P<label>{BANK_FIELD})[ \t]*$")
BANK_SEMICOLON = re.compile(rf"(?i)(?<!\w)(?P<label>{BANK_ACCOUNT_HEADING})[ \t]*;[ \t]*(?=\d)")
BANK_ABBREVIATION = re.compile(r"(?i)(?<!\w)(?P<label>[клр]с)(?:[ \t]+|[ \t]*[:№][ \t]*|$)(?=\d|$)")
# Payment-order form 0401060 prints the account alongside the party's INN and KPP.
PERSONAL_PAYMENT_ORDER_ACCOUNT = re.compile(
    rf"[ \t]*{_rf_label('ИНН')}[ \t]+(?P<inn>[0-9]{{12}})[ \t]+{_rf_label('КПП')}[ \t]+"
    r"(?P<caption>сч\.[ \t]*№)[ \t]+(?P<value>[0-9]{20})[ \t]*", re.I)
BANK_DETAILS = re.compile(
    rf"(?i)(?<!\w)(?:банковские[ \t]+реквизиты\b|{BANK_FIELD}"
    r"(?!\w)\s*[:№]?\s*\d)"
)
PERSONAL_ID_CAPTION = re.compile(
    r"\b(?:физлица|физического[ \t]+лица|ИП|индивидуального[ \t]+предпринимателя|"
    r"гражданина|гражданки|представителя|сотрудника|сотрудницы|"
    r"(?:личн|персональн)(?:ый|ая|ое|ые|ого|ой|ых|ому|ым|ую|ою|ыми|ом))\b", re.I)


# The undotted abbreviation is also a common noun. Require a colon, an
# international prefix or the end of an isolated caption.
PHONE_LABEL = r"(?:(?:телефон|тел\.)(?:(?:[ \t]*/)?[ \t]*(?:факс|ф\.))?|факс|тел(?=[ \t]*:|[ \t]+\+\d|$))"
SENSITIVE_TYPES = (
    ("INN_RU", _rf_label("ИНН")), ("KPP_RU", _rf_label("КПП")), ("BIK_RU", _rf_label("БИК")),
    ("OGRNIP", _rf_label("ОГРНИП")), ("OGRN", _rf_label("ОГРН")),
    ("SNILS", rf"(?:{_rf_label('СНИЛС')}|страховой[ \t]+номер[ \t]+индивидуального[ \t]+лицевого[ \t]+сч[её]та)"),
    ("PASSPORT_RF", rf"(?:{_rf_label('паспорт')}(?:а|у|ом|е|ные[ \t]+данные)?|серия[ \t]+паспорта)"),
    ("BANK_ACCOUNT_RF", BANK_ACCOUNT_HEADING),
    ("CREDIT_CARD", r"(?:карта|номер[ \t]+(?:банковской[ \t]+)?карты)"),
    ("PHONE_RF", PHONE_LABEL),
    ("EMAIL_ADDRESS", r"(?:(?:эл\.?[ \t]*)?почта|e-?mail)"),
)
SENSITIVE = r"(?:" + "|".join(head for _, head in SENSITIVE_TYPES) + r")(?:[ \t]+[а-яёa-z]+){0,4}"
ADDRESS_INTRODUCER = rf"(?:{RESIDENCE_SLOT}|{REGISTRATION_SLOT}|по[ \t]+адресу|адрес(?=[ \t]+[0-9]))"
CITY = r"(?:город|city)"
# A typed line can omit the colon before an abbreviated, quoted company.
# The source heading supplies its meaning; no legal-form/name catalogue is used.
COMPANY_SLOT = re.compile(rf'^[ \t]*(?P<label>(?i:{ORG}))[ \t]+(?=[А-ЯЁA-Z]{{2,}}[ \t]*[«"])')
FULL_NAME_SLOT = re.compile(rf"(?<![^\s(])(?P<label>(?i:{FULL_NAME_LABEL}))[ \t]+(?=[А-ЯЁа-яё])")
# A legal form plus paired source quotes is a declaration, unlike a bare NER
# proper name. This lists legal forms, never company names or participant roles.
LEGAL_FORM = r"(?:ООО|АО|ПАО|ОАО|ЗАО)"
QUOTED_COMPANY = re.compile(rf'(?<!\w){LEGAL_FORM}[ \t]+(?:«(?P<guillemet>[^«»\n]+)»|"(?P<quoted>[^"\n]+)")')
SENSITIVE_NUMBER = re.compile(
    rf"(?i)(?<!\w)(?P<label>(?:{SENSITIVE}|{BANK_CONTEXT})(?=[ \t])|{PHONE_LABEL}(?<=\.))[ \t]*(?=[+0-9ОоOoІіIlLЗз])")
# Compact printed fields have a line-start caption and a digit-start value.
# Do not treat underscores in inline identifiers as general field separators.
SIGNED_COMPACT_HEADER = re.compile(
    rf"(?i)^[ \t]*(?P<label>{SENSITIVE})"
    r"(?:[ \t]*_+[ \t]*|[ \t]*\([^\W\d_]+(?:[ \t]+[^\W\d_]+)*\)[ \t]+)(?=[0-9])"
)
# A qualified account caption supplies only the existing native bank context,
# not permission to declare arbitrary numeric/OCR values as a bank account.
# The caption is bounded by its physical line/colon and native sentence below;
# its words never declare a private value or replace an observed person/company.
BANK_SLOT = re.compile(rf"(?i)(?<!\w)(?P<label>{BANK_CONTEXT})(?!\w)[ \t]+[^:\r\n;!?]+:[ \t]*")
# A printed number sign is internal grouping only when followed by another
# numeric/OCR group; it never consumes a word or repairs source characters.
NUMBER_SEPARATOR = r"[ \t\r\n()/№.-]+"
OCR_DIGITS = r"0-9ОоOoІіIlLЗз"
RAW_NUMBER = re.compile(rf"[+{OCR_DIGITS}]+(?:{NUMBER_SEPARATOR}[{OCR_DIGITS}]+(?!\w))*")
PASSPORT_PART = re.compile(r"(?i)(?:серия|номер)(?!\w)[ \t]*(?:[:№][ \t]*)?")
NEXT_VALUE_HEADER = re.compile(r"[^\W\d_]+(?:[ \t]+[^\W\d_]+){0,4}[ \t]*:")
PASSPORT_TABLE_ROW = re.compile(r"(?i)^[ \t]*серия(?:,[ \t]*|[ \t]+и[ \t]+)номер[ \t]*\t")
POST_ACCOUNT_VALUE = re.compile(r"(?i)^[ \t]*на[ \t]+сч[её]т[ \t:№]+(?P<value>[0-9]+(?:[ \t]+[0-9]+)*)[ \t]*$")
POST_ACCOUNT_CAPTION = re.compile(
    r"(?i)^[ \t]*\([ \t]*(?:указывается|указать)[ \t]+номер[ \t]+сч[её]та"
    r"(?:[ \t]+[^\W\d_]+){0,3}[ \t]*\)[ \t]*$")
SEPARATOR = r"[:№—–]"
HEADER = re.compile(rf"(?i)(?<!\w)(?P<label>{ADDRESS}|{CITY}|{ORG}|{PERSON}|{BUSINESS}|{SENSITIVE}|{BANK_CONTEXT}|{AMOUNT})(?!\w)[ \t]*(?P<sep>{SEPARATOR})[ \t]*")
BUSINESS_HEADER = re.compile(rf"(?i)(?<!\w)(?P<label>{BUSINESS})(?!\w)[ \t]+(?:{SEPARATOR}[ \t]*)?")
PAYMENT_OPERATION_CODE = re.compile(r"(?i)(?<!\w)вид[ \t]+оп\.[ \t]+(?P<value>[0-9]{2})(?=[ \t]|$)")
AMOUNT_SLOT = re.compile(rf"(?i)(?<!\w)(?P<label>{AMOUNT})(?!\w)[ \t]+(?:{SEPARATOR}[ \t]*)?(?=\d)")
STANDALONE = re.compile(rf"(?i)^[ \t]*(?P<label>{ADDRESS}|{CITY}|{ORG}|{PERSON}|{SENSITIVE}|{BANK_CONTEXT}|{AMOUNT})[ \t]*{SEPARATOR}?[ \t]*$")
RESIDENCE_CAPTION = regex.compile(
    rf"(?P<label>{RESIDENCE_LABEL})(?!\w)[ \t]*(?:{SEPARATOR}|,)?[ \t]*", regex.I)

# These are grammatical forms of existing field concepts, not names/IDs from a
# document. A public declaration always needs its following local structure.
ORDER = r"заказ(?:а|у|ом|е)?(?:[-–]наряд(?:а|у|ом|е)?)?"
ORDER_SLOT = re.compile(rf"(?i)(?<!\w){ORDER}(?!\w)[ \t]+(?:№[ \t]*)?")
PARTY_ROLES = tuple(rf"{stem}(?:а|у|ом|е)?" for stem in
                    ("поставщик", "заказчик", "подрядчик", "клиент", "плательщик", "перевозчик")) + tuple(
    rf"{stem}(?:ь|я|ю|ем|е)" for stem in ("покупател", "исполнител", "отправител", "получател")) + (
    r"продав(?:ец|ца|цу|цом|це)", r"обществ(?:о|а|у|ом|е)")
PARTY_ROLE = r"(?:" + "|".join(PARTY_ROLES) + r")"
# Reuse the existing field-role semantics for a colon-qualified address head.
# An unknown owner, quoted name or lowercase place stays part of the value.
ADDRESS_SLOT = re.compile(rf"(?i)(?<!\w)(?P<label>{ADDRESS_INTRODUCER})(?:[ \t]+{PARTY_ROLE}[ \t]*:[ \t]*|[ \t]*:[ \t]*|[ \t]+)")
PARTY_ALIAS = re.compile(rf"(?i){QUOTED_COMPANY.pattern}[ \t]*\([ \t]*(?:далее[ \t]*[—–-][ \t]*)?(?P<role>{PARTY_ROLE})[ \t]*\)")
PARTY_NAMED = re.compile(rf"(?i){QUOTED_COMPANY.pattern}(?:[ \t]*\([^()\r\n]*\))?[ \t]*,[ \t]*(?:именуем(?:ый|ая|ое|ые)[ \t]+(?:(?:далее|в[ \t]+дальнейшем)[ \t]+)?|(?:далее|в[ \t]+дальнейшем)[ \t]+)(?P<role>{PARTY_ROLE})(?=[ \t]*(?:[,.;)]|$))")
REQUISITES = re.compile(rf"(?i)(?<!\w)реквизиты[ \t]+{PARTY_ROLE}[ \t]*:")
IDENTIFIER = r"[^\W_]+(?:[-/.][^\W_]+)*"
# Each subsequent group must contain a digit or consist of OCR digits.
ACCOUNT_IDENTIFIER = re.compile(
    rf"\+*{IDENTIFIER}(?:{NUMBER_SEPARATOR}(?:(?=[^\W\d_]*\d){IDENTIFIER}|[{OCR_DIGITS}]+)(?!\w))*"
)
DOCUMENT_LINE = re.compile(rf"^[ \t]*(?!{LEGAL_FORM}(?!\w))[А-ЯЁA-Z][А-ЯЁA-Z \t-]{{1,79}}[ \t]+№[ \t]*(?P<id>{IDENTIFIER})(?!\w)")
# A complete typed party form is public without inferring any arbitrary title.
PARTY_DOCUMENT_LINE = re.compile(rf"(?i)^[ \t]*(?:{DOCUMENT}|анкета)[ \t]+{PARTY_ROLE}[ \t]+№[ \t]*(?P<id>{IDENTIFIER})[ \t]*$")
DOCUMENT_DATE = r"[0-9]{2}\.[0-9]{2}\.[0-9]{4}(?!\w)"
CALENDAR_DAY = re.compile(r"(?:0?[1-9]|[12][0-9]|3[01])-го[ \t]+числа\b", re.I)
DEADLINE_DURATION = re.compile(
    r"\d+(?:[ \t]+\([^\W\d_]+(?:[ \t]+[^\W\d_]+)*\))?[ \t]+"
    r"(?:(?:рабочи[йх]|рабочего|календарны[йх]|календарного)[ \t]+)?(?:день|дня|дней)\b", re.I)
REGISTRATION_DATE = re.compile(
    r"(?i)[ \t]+от[ \t]+[0-9]{1,2}(?:[./-][0-9]{1,2}|[0-9A-Za-zА-Яа-яЁё][0-9])[./-][0-9]{4}(?:[ \t]*г\.?)?")
ACCOUNT_SEPARATOR = re.compile(r"[ \t]*,[ \t]*(?:\r?\n[ \t]*)?")
NUMBERED_PARAGRAPH = re.compile(r"\d+(?:\.\d+)*[.)][ \t]+[^\W\d_]")
ACCOUNT_BOUNDARY = re.compile(r"[ \t]*(?:[,;()—–]|[.!?](?=\s|$)|\r?\n|$)")
ACCOUNT_ANNOTATION = re.compile(r"[ \t]*(?:\([^()\d\r\n]*\))?[ \t]*")
FRACTION_UNIT = regex.compile(r",\d+[ \t]*(?:[%‰\p{Sc}]|(?:руб(?:ль|ля|лей)?|RUB)\b)", regex.I)
METADATA_KINDS = {"METADATA", "DOCUMENT_HEADER", "BUSINESS_ID", "ROLE_CONTEXT"}


def _account_item(text, start, end, *, morph=None, series=None):
    """A list item needs numeric/code syntax, not just a word before digits."""
    # Reuse the existing explicit-caption boundaries in every source geometry.
    head = re.compile(r"(\w+)/").match(text, start, end)
    if (SENSITIVE_NUMBER.match(text, start, end) or ORDER_SLOT.match(text, start, end)
            or (head and _field_entity(head[1]) and SENSITIVE_NUMBER.match(text, head.end(), end))
            or BANK_ABBREVIATION.match(text, start, end)):
        return None
    item = ACCOUNT_IDENTIFIER.match(text, start, end)
    if (item is None or not any(c.isdecimal() for c in item.group())
            or _is_calendar_date(item.group()) or not ACCOUNT_BOUNDARY.match(text, item.end(), end)):
        return None
    # A decimal followed by a unit is one quantity, even when its integer
    # part would fit the syntax of a short account.
    if (FRACTION_UNIT.match(text, item.end(), end)
            and all(c.isdecimal() or c.isspace() for c in item.group())):
        return None
    first, *following = item.group().split()
    if first.isalpha() and not re.fullmatch(rf"[{OCR_DIGITS}]+", first):
        # Grouped continuations can use the series already declared at the
        # opening of this list. A new uppercase word alone is ambiguous.
        if not first.isupper() or len(following) != 1 and first.casefold() != series:
            return None
    if first.isalpha() and (first.casefold() in _ORDINARY_COLUMNS
            or _word_role(first, morph)[0] in {"BUSINESS", "DOCUMENT", "IDENTIFIER"}):
        return None
    return item


def _bank_value_fields(text, field, morph, *, tail_end=None):
    """Read a bank value list once within its caption or cell."""
    if field.kind != "SENSITIVE" or field.entity != "BANK_ACCOUNT_RF":
        return [field]
    inline = tail_end is not None
    offset = 0 if inline else field.start
    if not inline:
        text = TABLE_BREAK.sub(lambda match: " " * len(match.group()), text[field.start:field.end])
    start, cursor = field.start - offset, field.end - offset
    limit = max(cursor, tail_end) if inline else len(text)
    if not inline:
        # A typed table cell may repeat its account caption before the value.
        caption = HEADER.match(text, start, cursor)
        if caption and _field_entity(caption["label"]) == field.entity:
            start = caption.end()
    first = ACCOUNT_IDENTIFIER.match(text, start, cursor)
    values = [field]
    series = None
    if (first and any(c.isdecimal() for c in first.group())
            and (first.end() == cursor or not (text[first.end()].isalnum() or text[first.end()] == "_"))):
        cursor = first.end()
        values[0] = Field(field.kind, offset + start, offset + cursor, field.header, field.entity)
        prefix, *groups = first.group().split()
        if prefix.isalpha() and prefix.isupper() and groups:
            series = prefix.casefold()
    while cursor < limit:
        cursor = ACCOUNT_ANNOTATION.match(text, cursor, limit).end()
        if cursor < limit and unicodedata.category(text[cursor]) == "Sc":
            cursor += 1
        separator = ACCOUNT_SEPARATOR.match(text, cursor, limit)
        if separator is None:
            break
        if inline and separator.end() == limit and text.startswith(("\n", "\r\n"), limit):
            separator = ACCOUNT_SEPARATOR.match(text, cursor)
            if NUMBERED_PARAGRAPH.match(text, separator.end()):
                break
            line_end = text.find("\n", separator.end())
            limit = len(text) if line_end < 0 else line_end
        item = _account_item(text, separator.end(), limit, morph=morph, series=series)
        if item is None:
            break
        values.append(Field(field.kind, offset + item.start(), offset + item.end(),
                            offset + separator.start(), field.entity))
        cursor = item.end()
    return values


def configure_public_business_spans(nlp):
    """Native, non-destructive business conventions on the already loaded Doc.

    These are document types, internal departments and relational party roles,
    never participant names. SpanRuler leaves doc.ents intact: the existing
    source-field owner applies the same private-value protections below.
    """
    ruler = nlp.add_pipe("span_ruler", name="public_business", config={
        "spans_key": "public_business", "annotate_ents": False, "validate": True,
    })
    if "morphologizer" in nlp.pipe_names:
        ruler.add_patterns([{"label": "CLAUSE_MODIFIER", "pattern": [
            {"LIKE_NUM": True}, {"ORTH": "."}, {"POS": "ADJ", "IS_TITLE": True, "ENT_TYPE": ""},
            {"POS": "NOUN", "IS_LOWER": True, "MORPH": {"IS_SUPERSET": ["Animacy=Inan"]}},
            {"LEMMA": {"IN": [w for w, (kind, _) in _CONCEPTS.items() if kind == "DOCUMENT"]}},
        ]}])
    space = {"IS_SPACE": True, "OP": "*"}
    role = {"LOWER": {"REGEX": rf"^{PARTY_ROLE}$"}}
    patterns = [
        [{"LOWER": {"REGEX": r"^индивидуальн(?:ый|ого|ому|ым|ом)$"}}, space,
         {"LOWER": {"REGEX": r"^предпринимател(?:ь|я|ю|ем|е)$"}}],
        [{"LOWER": "в"}, space, {"LOWER": "лице"}, space, {"LOWER": "генерального"}, space, {"LOWER": "директора"}],
        # The stock tokenizer normalizes the lowercase abbreviation and splits its title case.
        [{"NORM": "исполняющий обязанности", "SPACY": True}, {"ORTH": "директора"}],
        [{"ORTH": "И.о", "SPACY": False}, {"ORTH": ".", "SPACY": True}, {"ORTH": "директора"}],
        [{"LOWER": {"IN": ["со", "с", "на"]}}, {"LOWER": {"IN": ["стороны", "стороне"]}}, role],
        [{"LOWER": {"REGEX": r"^представител(?:ь|я|ю|ем|е|и|ей|ям|ями|ях)$"}}, role],
        [{"LOWER": {"IN": ["на", "со", "с"]}}, {"LOWER": {"IN": ["складе", "склада"]}}, role],
    ]
    ruler.add_patterns([{"label": "ROLE_CONTEXT", "pattern": pattern} for pattern in patterns])
    # These clauses declare only their party tokens as public. The intervening
    # goods, names and places keep their own private bounds and native results.
    ruler.add_patterns([
        {"label": "PARTY_PREDICATE", "pattern": [role, {"LOWER": {"IN": ["обязан", "обязана", "обязано", "обязаны", "должен", "должна", "должно", "должны", "вправе"]}}]},
        {"label": "PARTY_TRANSFER", "pattern": [role, {"LOWER": {"REGEX": r"^(?:переда|направля|предоставля|поставля|возвраща)[а-яё]+$"}}, {"IS_ALPHA": True, "OP": "+"}, role]},
        {"label": "PARTY_DEFINITION", "pattern": [{"LOWER": {"IN": ["роль", "роли"]}}, {"LOWER": {"IN": ["называется", "называются", "обозначается", "обозначаются", "именуется", "именуются"]}}, role]},
    ])
    # A quoted contractual role after an explicit alias introducer is a
    # declaration even when the party's name occupies earlier physical lines.
    ruler.add_patterns([
        {"label": "PARTY_DEFINITION", "pattern": prefix + [
            space, {"ORTH": {"IN": ["—", "–", "-"]}, "OP": "?"}, space,
            {"ORTH": opening}, space, role, space, {"ORTH": closing},
        ]}
        for prefix in ([{"LOWER": "далее"}], [{"LOWER": "в"}, space, {"LOWER": "дальнейшем"}])
        for opening, closing in (("«", "»"), ('"', '"'))
    ])
    ruler.add_patterns([{"label": "NAME_CAPTION", "pattern": [
        {"LOWER": "фамилия"}, {"ORTH": ",", "OP": "?"}, {"LOWER": "имя"},
        {"ORTH": ",", "OP": "?"}, {"LOWER": "отчество"}]}])
    # A type/purpose alone is ambiguous. A title additionally needs its printed
    # document number, date or reporting period and the first source position.
    document = [
        {"LOWER": {"REGEX": r"^(?:дополнительн|служебн|докладн|объяснительн|пояснительн|сопроводительн|гарантийн|авансов|товарн|транспортн|коммерческ)[а-яё]+$"}, "OP": "?"},
        {"LOWER": {"IN": ["акт", "договор", "соглашение", "протокол", "накладная", "заявка", "письмо", "записка", "отчет", "отчёт", "счет", "счёт", "уведомление", "доверенность", "спецификация", "распоряжение", "приказ"]}},
    ]
    purposes = {"LOWER": {"IN": ["сверки", "приемки", "приёмки", "передачи", "приема", "приёма", "сдачи", "оказания", "выполнения", "проверки", "работ", "услуг"]}, "OP": "+"}
    department = [
        {"LOWER": {"IN": ["в", "для", "на"]}},
        {"LOWER": {"REGEX": r"^(?:финансов|юридическ|техническ|кадров|коммерческ|планов|производственн|административн|информационн)[а-яё]+$"}, "OP": "?"},
        {"LOWER": {"IN": ["службу", "службы", "отдел", "отдела", "управление", "управления", "департамент", "департамента", "бухгалтерию", "бухгалтерии", "дирекцию", "дирекции", "комиссию", "комиссии"]}},
    ]
    suffixes = [
        [{"ORTH": "№"}, {"TEXT": {"REGEX": r"[0-9]"}}],
        [{"LOWER": "от"}, {"TEXT": {"REGEX": r"^[0-9]{1,2}[./-][0-9]{1,2}[./-][0-9]{2,4}$"}}],
        [{"LOWER": "за"}, {"LOWER": {"IN": ["период", "квартал", "месяц", "год"]}}, {"LOWER": "с", "OP": "?"}, {"TEXT": {"REGEX": r"^[0-9]"}}],
    ]
    ruler.add_patterns([{"label": "DOCUMENT_HEADER", "pattern": prefix + suffix}
                        for prefix in (document, document + [purposes], document + department)
                        for suffix in suffixes])
    # A sentence can refer to preparing/signing a typed document without an ID.
    # Only its type/purpose is public; the predicate is not part of that field.
    ruler.add_patterns([{"label": "DOCUMENT_REFERENCE", "pattern": document + [purposes,
        {"LOWER": {"REGEX": r"^(?:оформля|составля|подписыва)(?:ется|ются)$"}}]}])


# Positive ownership is local to a declared requisite. A role name, domain,
# neighbouring amount, or an account's digits cannot establish ownership.
CORPORATE_OWNER = r"(?:корпоративн\w*|юридическ\w*[ \t]+лиц\w*)"
PERSONAL_OWNER = (
    rf"(?:{PERSONAL_ID_CAPTION.pattern}|(?:частн\w*|физическ\w*)[ \t]+лиц\w*"
    r"|контактн\w+[ \t]+лиц\w+|директор\w*|подписант\w*|менеджер\w*)"
)
OWNER_NEGATION = re.compile(
    rf"\b(?:(?P<ownership>не[ \t]+{CORPORATE_OWNER}|некорпоративн\w*)|не)\b", re.I)
CORPORATE_CAPTION = re.compile(rf"\b{CORPORATE_OWNER}\b", re.I)
PERSONAL_CAPTION = re.compile(rf"\b{PERSONAL_OWNER}\b", re.I)
LEGAL_PARTY = re.compile(
    rf"^[ \t]*(?P<caption>(?:{PARTY_ROLE}|организация)[ \t]*:[ \t]*)?"
    rf"(?:{QUOTED_COMPANY.pattern}|(?:общество[ \t]+с[ \t]+ограниченной[ \t]+ответственностью"
    r"|акционерное[ \t]+общество|(?:[а-яё-]+[ \t]+)?(?:государственное|муниципальное|бюджетное)[ \t]+"
    r"(?:[а-яё-]+[ \t]+){0,3}учреждение|ФГБОУ|ФГБУ|ГБУЗ|МБУ|ГБУ)[ \t]+"
    r"(?:«[^«»\r\n]+»|\"[^\"\r\n]+\"))", re.I)
PERSONAL_PARTY = re.compile(
    rf"^[ \t]*(?:(?:{PARTY_ROLE})[ \t]*:[ \t]*)?"
    r"(?:ИП|индивидуальн\w*[ \t]+предпринимател\w*|физическ\w*[ \t]+лиц\w*|граждан(?:ин|ка))\b", re.I)
OWNER_BLOCK = re.compile(rf"^[ \t]*реквизиты[ \t]+(?P<owner>{CORPORATE_OWNER}|{PERSONAL_OWNER})[ \t]*:?[ \t]*$", re.I)
CORRESPONDENT_HEAD = (
    rf"(?:{CORRESPONDENT_ACCOUNT_SHORT}"
    r"|корр(?:еспондентский|\.)?[ \t]*(?:сч[её]т|сч\.?|с))"
)
CORRESPONDENT_CAPTION = re.compile(CORRESPONDENT_HEAD, re.I)
# The installed native RF pattern identifies only an exact 20-digit shape.
# A 301-class guard can veto a contradictory value; it cannot name its owner.
CORRESPONDENT_VALUE = re.compile(r"301[0-9]{17}")
BIK_CAPTION = re.compile(_rf_label("БИК"), re.I)
BANK_FIELD_GAP = re.compile(r"[ \t,;]*(?:\r?\n[ \t,;]*)?")
BANK_PARTY = re.compile(
    rf"^[ \t]*(?P<caption>банк(?:[ \t]+(?:получателя|плательщика))?[ \t]*:[ \t]*)?"
    rf"(?:филиал[ \t]+|отделение[ \t]+)?{QUOTED_COMPANY.pattern}[ \t:;,.]*$", re.I)
PUBLIC_FIELD_CAPTIONS = {
    entity: re.compile(
        rf"(?P<explicit>{CORPORATE_OWNER}[ \t]+)?(?:{head})(?:[ \t]+(?P<owner>{CORPORATE_OWNER}))?", re.I)
    for entity, head in SENSITIVE_TYPES if f"PUBLIC_{entity}" in PUBLIC_OCCURRENCE_TYPES
}


@dataclass(frozen=True)
class Field:
    kind: str
    start: int
    end: int
    header: int
    entity: str | None = None
    # A source address slot or complete legal/quoted company owns full bounds.
    declared: bool = False
    legal_column: tuple[int, int] | None = None
    phone_list_predecessor: tuple[int, int] | None = None


# A paired title owns only its printed bounds. A bare ORG prediction can
# run into a signer, so it cannot establish these boundaries.
TITLE = re.compile(
    rf'(?<!\w)(?P<form>(?i:учреждение)|{LEGAL_FORM}|[А-ЯЁ]{{2,}})\s+'
    r'(?:«[^«»",;:]+»|"[^«»",;:]+")'
)
SHORT_TITLE = re.compile(
    r"([А-ЯЁ][А-ЯЁ№0-9\s-]+)\((?i:сокращ[её]нное\s+наименование)\s*[-–—:]\s*"
    r"([А-ЯЁ№0-9\s-]+)\)"
)
BRANCH = re.compile(rf'(?i)\b[а-яё-]+[ \t]+филиал(?=[ \t]+{LEGAL_FORM}\b)')


def _public_titles(text, fields, morph):
    titles = list(TITLE.finditer(text))
    # An acronym alone is ambiguous. Reuse only the same quoted title from
    # a typed organization field, allowing PDF spacing changes.
    declared = {"".join(t.group().split()) for t in titles
                if any(f.kind == "ORGANIZATION" and f.header < f.start <= t.start()
                       and t.end() <= f.end and re.fullmatch(r"(?:[А-ЯЁ]{2,}[ \t]+)*", text[f.start:t.start()]) for f in fields)}
    for title in titles:
        if re.search(r"\n[ \t\r]*\n", title.group()):
            continue
        form = title["form"]
        if (form.lower() == "учреждение" or re.fullmatch(LEGAL_FORM, form)
                or "".join(title.group().split()) in declared):
            yield title.span()
    if morph is not None:
        # A declared short name bounds an unquoted full name even across
        # PDF lines. Only repeat the complete title, never isolated words.
        for field in fields:
            if field.kind != "ORGANIZATION" or field.header == field.start:
                continue
            pair = SHORT_TITLE.match(text, field.start)
            if pair and _public_phrase(pair[1], morph):
                # Initials plus the unchanged remainder must reproduce
                # the printed abbreviation before it can be reused.
                full, short = pair[1].split(), pair[2].split()
                forms = [full]
                prefix = 0
                for index, word in enumerate(short, 1):
                    prefix += len(word)
                    if prefix > len(full) or not word.isalpha():
                        break
                    if (short[index:] == full[prefix:]
                            and "".join(short[:index]) == "".join(w[0] for w in full[:prefix])):
                        forms.append(short)
                        break
                for form in forms:
                    literal = r"\s+".join(map(re.escape, form))
                    yield from (m.span() for m in re.finditer(r"(?<!\w)" + literal + r"(?!\w)", text))
        # Only complete, comma-delimited administrative components of
        # a business address. Never exempt the address or its tail wholesale.
        for field in fields:
            if field.kind != "LOCATION" or not re.search(r"(?i)\b(?:юр\.|юридический|фактический)\s+адрес\s*:\s*$", text[:field.start]):
                continue
            for part in re.finditer(
                    r"(?<=,)[ \t]*((?:[А-ЯЁ]+\.){2,}[ \t]+[А-ЯЁ ]+|(?:[А-ЯЁ]\.){2,}(?=,\s*\d))(?=,)",
                    text[field.start:field.end]):
                if part[1].endswith(".") or _public_phrase(part[1].split(".")[-1], morph):
                    yield field.start + part.start(1), field.start + part.end(1)
        for branch in BRANCH.finditer(text):
            if morph.parse(branch.group().split()[0])[0].tag.POS == "ADJF":
                yield branch.span()


def _declared_titles(text, morph):
    aliases = set()
    # A quoted product and its explicit contract alias must agree. A
    # declaration alone cannot turn a person's name into a public alias.
    if morph is not None:
        declared = set()
        for m in re.finditer(r"\((?i:далее)\s*[-–—]\s*([^()]+)\)", text):
            declared.add(tuple(m[1].split()))
            if all(_CONCEPTS.get(term.strip().lower(), (None,))[0] == "DOCUMENT" for term in m[1].split(",")):
                yield Field("ROLE_CONTEXT", m.start(1), m.end(1), m.start(1))
        for title in re.finditer(r'\b(\w+)\s+«([\w -]+)»', text):
            words = tuple(title[2].split())
            if len(words) < 2 or words not in declared:
                continue
            if morph.parse(title[1])[0].normal_form not in {"сервис", "продукт", "товар", "изделие"}:
                continue
            parses = [morph.parse(word) for word in words]
            if not any(group[0].tag.animacy == "anim" or any(
                    p.tag.grammemes & {"Name", "Patr"} or (p.is_known and "Surn" in p.tag)
                    for p in group) for group in parses):
                aliases.add(words)

    # A paired full and short title establish the same eponym. A name
    # by itself (including «от имени ...») never becomes a public alias.
    for pair in re.finditer(
            r'«[^«»",;:\n]+ имени (?P<name>[^«»",;:\n]+)»\s*'
            r'\((?:[А-ЯЁ]+[ \t]+)+«(?P<short>[А-ЯЁ]+ им\. (?P=name))»\)', text):
        yield Field("ROLE_CONTEXT", pair.start("name"), pair.end("name"), pair.start("name"))
        aliases.add(tuple(pair["short"].split()))
    for words in aliases:
        alias = r"\s+".join(map(re.escape, words))
        for match in re.finditer(r"(?<![\w-])" + alias + r"(?![\w-])", text):
            yield Field("ROLE_CONTEXT", match.start(), match.end(), match.start())


def _public_business_fields(text, nlp_artifacts, private_bounds=(), morph=None):
    doc = getattr(nlp_artifacts, "tokens", None)
    if not hasattr(doc, "spans"):
        return []
    fields = []
    declared = []
    # An explicit www address can be split at PDF line breaks. Only the
    # matching host token is public, never a path, query or mailbox.
    hosts = set()
    for match in re.finditer(r"(?i)\bwww\s*\.\s*([a-z0-9-]+)\s*\.\s*([a-z]{2,})\b", text):
        host = (match[1] + "." + match[2]).lower()
        if like_url(host):
            hosts.add(host)
            fields.append(Field("METADATA", match.start(), match.end(), match.start()))
    if hosts:
        for token in doc:
            if token.lower_ in hosts:
                fields.append(Field("METADATA", token.idx, token.idx + len(token), token.idx))
    for span in doc.spans.get("public_business", ()):
        if span.label_ == "CLAUSE_MODIFIER" and morph is not None:
            adj, noun = span[2], span[3]
            if (all(adj.morph.get(k) == noun.morph.get(k) for k in ("Case", "Gender", "Number"))
                    and all(p.is_known and p.tag.POS == "ADJF" and not p.tag.grammemes & {"Name", "Surn", "Patr"}
                            for p in morph.parse(adj.text))):
                fields.append(Field("METADATA", adj.idx, adj.idx + len(adj), adj.idx))
        if span.label_ == "NAME_CAPTION":
            fields.append(Field("METADATA", span.start_char, span.end_char, span.start_char))
        if span.label_ == "ROLE_CONTEXT" or (span.label_ == "DOCUMENT_HEADER"
                and not text[:span.start_char].strip() and "\n" not in span.text):
            fields.append(Field(span.label_, span.start_char, span.end_char, span.start_char))
        if (span.label_ == "DOCUMENT_REFERENCE" and "\n" not in span.text
                and _starts_field(text, span.start_char, sentenize(text), line_start=False)):
            fields.append(Field("DOCUMENT_HEADER", span.start_char,
                                span[-2].idx + len(span[-2]), span.start_char))
        if span.label_ == "PARTY_DEFINITION":
            tokens = [token for token in span if re.fullmatch(PARTY_ROLE, token.text, re.I)]
        else:
            tokens = [span[index] for index in {"PARTY_PREDICATE": (0,), "PARTY_TRANSFER": (0, -1)}.get(span.label_, ())]
        for token in tokens:
            end = token.idx + len(token)
            if span.label_ == "PARTY_DEFINITION":
                if not any(a < end and token.idx < b for a, b in private_bounds):
                    fields.append(Field("METADATA", token.idx, end, token.idx))
                    declared.append((token.text, end))
            else:
                fields.append(Field("ROLE_CONTEXT", token.idx, end, token.idx))
    fields.extend(_declared_role_uses(text, declared))
    return fields


# Immediate decoded keys use the same field owner as signed source values.
# These are explicit field semantics, not raw JSON matching or value inference.
_CONTEXT_FIELDS = {
    **{label.casefold(): ('SENSITIVE', entity)
       for entity, _ in SENSITIVE_TYPES
       for label in (entity, entity.removesuffix('_RF').removesuffix('_RU'))},
    "account": ("SENSITIVE", "BANK_ACCOUNT_RF"),
    "correspondent_account": ("SENSITIVE", "BANK_ACCOUNT_RF"),
    "legal_name": ("ORGANIZATION", None),
    "short_name": ("ORGANIZATION", None),
    "registered_address": ("LOCATION", None),
    "residential_address": ("LOCATION", "ADDRESS"),
    "home_address": ("LOCATION", "ADDRESS"),
    "personal_registered_address": ("LOCATION", "ADDRESS"),
    "city": ("LOCATION", None),
    "город": ("LOCATION", None),
}


# Field concepts, never full document captions, participant names or values.
_CONCEPTS = {
    **{key: role for key, role in _CONTEXT_FIELDS.items() if "_" not in key},
    "account": ("BANK_CONTEXT", "BANK_ACCOUNT_RF"),
    **{word: ("IDENTIFIER", None) for word in ("код", "номер", "марка", "маркировка", "серия", "артикул", "code", "number")},
    **{word: ("PRODUCT", None) for word in ("товарный", "инвентарный", "каталожный", "товар", "изделие", "product")},
    **{word: ("DOCUMENT", None) for word in ("форма", "документ", "акт", "оферта", "договор", "накладная", "запрос", "отчёт", "приложение")},
    **{word: ("DOCUMENT_ACTION", None) for word in ("допуск", "регистрация", "приёмка")},
}


def _field_role(label):
    if label.casefold() in _CONTEXT_FIELDS:
        return _CONTEXT_FIELDS[label.casefold()]
    if re.fullmatch(AMOUNT, label, re.I):
        return "AMOUNT", None
    if re.fullmatch(rf"(?:{RESIDENCE_LABEL}|{RESIDENCE_SLOT})", label, re.I):
        return "LOCATION", "ADDRESS"
    entity = next((entity for entity, head in SENSITIVE_TYPES
                   if re.match(rf"(?:{head})(?!\w)", label, re.I)), None)
    entity = entity or ("BANK_ACCOUNT_RF" if re.fullmatch(rf"(?:{BANK_CONTEXT}|банк)", label, re.I) else None)
    for expression, kind in ((rf"(?:{ADDRESS}|{ADDRESS_INTRODUCER}|{CITY})", "LOCATION"),
                             (ORG, "ORGANIZATION"), (PERSON, "PERSON"), (BUSINESS, "BUSINESS"),
                             (SENSITIVE, "SENSITIVE"), (BANK_CONTEXT, "BANK_CONTEXT")):
        if re.fullmatch(expression, label, re.I):
            return kind, entity
    # Qualified keys/captions share a head concept. A status/suffix does not
    # inherit sensitivity from a word elsewhere in its identifier.
    words = re.findall(r"[^\W\d_]+", label.casefold())
    if len(words) > 1:
        head = _CONCEPTS.get(words[-1]) or _field_role(words[-1])
        if head[0] in {"SENSITIVE", "BANK_CONTEXT"}:
            return head
        if head[0] == "IDENTIFIER" and any(_CONCEPTS.get(word, (None,))[0] == "PRODUCT" for word in words[:-1]):
            return "BUSINESS", None
    return None, entity


def _kind(label):
    return _field_role(label)[0]


def _field_entity(label):
    return _field_role(label)[1]


def _word_role(word, morph=None):
    lemma = morph.parse(word)[0].normal_form if morph is not None else word.casefold()
    return _CONCEPTS.get(lemma) or _field_role(lemma)


def _nominal_attachment(word, morph):
    # This establishes grammar/bounds only. The adjacent mark/series concept
    # supplies the identifier role; an arbitrary noun never creates that role.
    return (_word_role(word, morph)[0] not in {
                "PERSON", "ORGANIZATION", "LOCATION", "SENSITIVE", "BANK_CONTEXT", "DOCUMENT"}
            and any(parsed.tag.POS == "NOUN" and parsed.tag.animacy == "inan"
                    and not parsed.tag.grammemes & {"Name", "Surn", "Patr", "Geox", "Orgn"}
                    for parsed in morph.parse(word)))


def _public_phrase(value, morph):
    # Require a complete phrase, not just capitals or a noun
    # somewhere inside a neural guess. Ambiguous personal names win.
    words = re.findall(r"[А-ЯЁ]+", value)
    if morph is None or len(words) < 2:
        return False
    noun = False
    for word in words:
        parses = morph.parse(word)
        if not parses[0].is_known or any(p.tag.grammemes & {"Name", "Surn", "Patr"} and "Init" not in p.tag for p in parses):
            return False
        tag = parses[0].tag
        if tag.POS == "NOUN" and tag.animacy == "inan":
            noun = True
        elif tag.POS not in {"ADJF", "CONJ", "PREP", "PRCL", "PRTS"}:
            return False
    return noun


def _typed_document_heading(title, morph):
    if morph is None:
        return False
    words = re.findall(r"[^\W\d_]+", title)
    # This is a small declared document/action vocabulary, not inference that
    # arbitrary uppercase words or common nouns cannot name an organization.
    return (len(words) == 2 and _word_role(words[0], morph)[0] == "DOCUMENT"
            and any(parsed.tag.POS == "NOUN" and parsed.tag.case == "gent"
                    and _CONCEPTS.get(parsed.normal_form, (None,))[0] == "DOCUMENT_ACTION"
                    for parsed in morph.parse(words[1])))


# A definition binds the printed term, never the prose after the dash.
DEFINITION = re.compile(
    r'(?m)^[ \t]*(?:(?:•|\d+(?:\.\d+)*\.)[ \t]+)?(?:«([^«»\r\n]+)»|([А-ЯЁа-яё]+(?:[ \t]+[А-ЯЁа-яё]+)*))[ \t]+[—–][ \t]+'
)


def _defined_terms(text, morph, fields):
    forms = set()
    for heading in DEFINITION.finditer(text):
        if any(f.start < heading.end() and heading.start() < f.end for f in fields):
            continue
        for word in (heading[1] or heading[2]).split():
            parses = morph.parse(word)
            if (parses[0].is_known and all(p.tag.POS == "NOUN" and p.tag.animacy == "inan"
                    and not p.tag.grammemes & {"Name", "Surn", "Patr", "Geox", "Orgn"} for p in parses)
                    or re.fullmatch(PARTY_ROLE, word, re.I)):
                forms.update(p.word for p in parses[0].lexeme)
    # Declared common roles can be inflected just like a defined term.
    # An unquoted alias needs both the naming clause and a closing comma.
    intro = r"(?:далее|в\s+дальнейшем)"
    for role in re.finditer(
            rf'(?i)\b(?:{intro}\s+«([а-яё]+)»|({PARTY_ROLE})/([а-яё]+)\b'
            rf'|именуем(?:ый|ая|ое|ые)\s+{intro}\s*[-–—]\s*([а-яё]+)(?=[ \t]*,))', text):
        word = role[1] or role[3] or role[4]
        parses = morph.parse(word)
        if not any(p.tag.animacy == "anim" for p in parses) or not all(
                p.is_known and p.tag.POS == "NOUN" and not p.tag.grammemes &
                {"Name", "Surn", "Patr", "Geox", "Orgn"} for p in parses):
            continue
        if role[2] and not any(a.tag.case == b.tag.case for a in morph.parse(role[2]) for b in parses):
            continue
        forms.update(p.word for p in parses[0].lexeme)
    return forms


def _identifier_fields(text, lines, fields, morph):
    """Bounded source declarations in the existing morphological walk."""
    if morph is None:
        return []
    output = []
    terms = _defined_terms(text, morph, fields)
    document_forms = set()
    companies = [(match.start(), match.end()) for match in QUOTED_COMPANY.finditer(text)]
    for line in lines:
        body = line.group().rstrip("\r\n")
        words = list(re.finditer(r"[^\W\d_]+", body))
        for index, word in enumerate(words):
            role = _word_role(word.group(), morph)[0]
            # A document noun used as a common word in this same source
            # can recur capitalized as a contract term.
            if role in {"DOCUMENT", "BANK_CONTEXT"} and word.group().islower():
                noun = morph.parse(word.group())[0]
                if noun.tag.animacy == "inan" and (role == "DOCUMENT" or noun.normal_form == "счёт"):
                    document_forms.update(p.word for p in noun.lexeme)
            if word.group().lower() in terms or (word.group().istitle() and word.group().lower() in document_forms):
                start = line.start() + word.start()
                output.append(Field("METADATA", start, line.start() + word.end(), start))
            if role == "ORGANIZATION" and re.fullmatch(PARTY_ROLE, word.group(), re.I):
                # An inflected party caption immediately before a complete
                # quoted company declares that value, like COMPANY_SLOT.
                # Words inside another private value are never new captions.
                space = re.match(r"[ \t]+", body[word.end():])
                company = QUOTED_COMPANY.match(body, word.end() + space.end()) if space else None
                start = line.start() + word.start()
                if (company is not None and not any(a <= start < b for a, b in companies)
                        and not any(f.kind in {"PERSON", "ORGANIZATION", "LOCATION", "SENSITIVE"}
                                    and f.start <= start < f.end for f in fields)):
                    output.append(Field("ORGANIZATION", line.start() + company.start(),
                        line.start() + company.end(), start, declared=True))
                continue
            if role == "DOCUMENT":
                # Reuse this existing morphological walk. A document owns only
                # one immediately following complete lexical ID, not prose.
                reference = re.match(r"[ \t]+(?:№[ \t]*)?(?P<id>[^\s;:,!?]+)", body[word.end():])
                value = reference.group("id").rstrip(".") if reference else ""
                if value and re.fullmatch(IDENTIFIER, value) and any(c.isdecimal() for c in value):
                    start = line.start() + word.end() + reference.start("id")
                    stop = start + len(value)
                    if (not any(a <= start < stop <= b for a, b in companies)
                            and not any(f.start == start and f.end == stop for f in fields)):
                        output.append(Field("BUSINESS_ID", start, stop, start))
                        # The same printed ID proves a document reference, not
                        # a private person/place named like its inflected type.
                        header = line.start() + word.start()
                        output.append(Field("METADATA", header, line.start() + word.end(), header))
                continue
            if role != "IDENTIFIER":
                continue
            lemma = morph.parse(word.group())[0].normal_form
            previous = words[index - 1] if index else None
            following = words[index + 1] if index + 1 < len(words) else None
            end = word.end()
            explicit_product = (previous is not None and not body[previous.end():word.start()].strip()
                                and _word_role(previous.group(), morph)[0] == "PRODUCT")
            nominal_mark = (lemma in {"марка", "маркировка", "серия"} and previous is not None
                            and not body[previous.end():word.start()].strip()
                            and _nominal_attachment(previous.group(), morph))
            qualified_id = (lemma in {"код", "номер"} and following is not None
                            and not body[word.end():following.start()].strip()
                            and _word_role(following.group(), morph)[0] == "PRODUCT"
                            and any(p.tag.POS == "NOUN" and p.tag.case == "gent"
                                    for p in morph.parse(following.group())))
            # "Code of <caption>" declares a bounded identifier, not a
            # product. It can contradict only the weak native phone guess.
            code_id = (lemma == "код" and following is not None
                       and following.group()[0].islower()
                       and not body[word.end():following.start()].strip()
                       and _word_role(following.group(), morph)[0] not in {"SENSITIVE", "BANK_CONTEXT"}
                       and any(p.tag.POS == "NOUN" and p.tag.case == "gent"
                               and not p.tag.grammemes & {"Name", "Surn", "Patr", "Geox", "Orgn"}
                               for p in morph.parse(following.group())))
            if qualified_id or code_id:
                end = following.end()
            if not (explicit_product or nominal_mark or qualified_id or code_id):
                continue
            tail = re.match(r"[ \t]*(?:[:№][ \t]*)?", body[end:])
            start = end + tail.end()
            number = re.match(IDENTIFIER, body[start:])
            if number is None or not any(c.isdecimal() for c in number.group()):
                continue
            stop = start + number.end()
            # A lexical value ends before prose/punctuation; never claim an
            # adjacent caption or a remainder of the sentence as ordinary.
            if stop < len(body) and (body[stop].isalnum() or body[stop] == "_"):
                continue
            start, stop = line.start() + start, line.start() + stop
            if any(company_start <= start < stop <= company_end for company_start, company_end in companies):
                continue
            if any(f.start == start and f.end == stop for f in fields):
                continue
            kind = "BUSINESS" if explicit_product or nominal_mark or qualified_id else "PHONE_ID"
            output.append(Field(kind, start, stop, start))
    # The complete legal/quoted syntax already declares a company. Reuse its
    # collected bounds without replacing a surrounding signed private value
    # or a more specific party caption found by this same walk.
    for start, stop in companies:
        if not any(f.kind in {"PERSON", "ORGANIZATION", "LOCATION", "SENSITIVE"}
                   and f.start < stop and start < f.end for f in [*fields, *output]):
            output.append(Field("ORGANIZATION", start, stop, start, declared=True))
    return output


_ORDINARY_COLUMNS = {'№', "артикул", "кол-во", "количество", "цена", "цена, руб.", "сумма", "сумма, руб.", "роль"}
TABLE_BREAK = re.compile(r"<br[ \t]*/?[ \t]*>", re.I)


def _column_kind(label):
    if label.casefold() in {"примечание", "примечания"}:
        return "BOUNDARY"  # May still contain independently signed values.
    exact = _kind(label) or ("BUSINESS" if label.casefold() in _ORDINARY_COLUMNS else None)
    if exact:
        return "BUSINESS" if exact == "AMOUNT" else exact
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
    paired_columns = False
    legal_columns = {}
    for index, line in enumerate(lines):
        body = line.group().rstrip("\r\n")
        markdown_row = body.lstrip().startswith("|") and body.rstrip().endswith("|")
        if not markdown_row:
            legal_columns.clear()
        if index and PASSPORT_TABLE_ROW.match(body):
            # In a native field/value form the immediately preceding document
            # type establishes the ownership of the next series/number cell.
            type_cells = _plain_cells(lines[index - 1].group().rstrip("\r\n"), "\t")
            value_cells = _plain_cells(body, "\t")
            if (type_cells and len(type_cells) == 2 and value_cells
                    and len(value_cells) >= 2
                    and re.match(r"(?i)наименование[ \t]+документа\b", type_cells[0][0])
                    and re.fullmatch(r"(?i)паспорт(?:[ \t]+гражданина[ \t]+(?:РФ|Российской[ \t]+Федерации))?",
                                     type_cells[1][0])
                    and RAW_NUMBER.fullmatch(value_cells[1][0]) and any(c.isdecimal() for c in value_cells[1][0])):
                value, start, end = value_cells[1]
                fields.append(Field("SENSITIVE", line.start() + start, line.start() + end, line.start(), "PASSPORT_RF"))
                rows.add(line.start())
                columns = separator = None
                continue
        header = row_role = None
        for delimiter in ("|", "\t", ";"):
            if delimiter not in body:
                continue
            cells = _plain_cells(body, delimiter)
            if cells is None:
                continue
            following = _plain_cells(lines[index + 1].group().rstrip("\r\n"), delimiter) if index + 1 < len(lines) else None
            markdown_header = (delimiter == "|" and following and len(following) > 2
                               and not following[0][0] and not following[-1][0]
                               and all(re.fullmatch(r":?-{3,}:?", value) for value, _, _ in following[1:-1]))
            if markdown_header:
                legal_columns.clear()
            labels = [value for value, _, _ in cells if value]
            pair = list(cells)
            while pair and not pair[0][0]:
                pair.pop(0)
            while pair and not pair[-1][0]:
                pair.pop()
            if delimiter == separator and len(cells) == len(columns):
                first = int(delimiter == "|" and body.lstrip().startswith("|"))
                caption = STANDALONE.fullmatch(cells[first][0])
                if columns[first][0] is None and caption:
                    role = _field_role(caption["label"])
                    # A second explicit pair limits the first caption to its
                    # own value. Otherwise this can still be a row of parties.
                    another_pair = any(
                        value[0] and (_kind(label[0]) or label[0].casefold() in _ORDINARY_COLUMNS)
                        for label, value in zip(pair[2::2], pair[3::2])
                    )
                    if role == ("SENSITIVE", "BANK_ACCOUNT_RF") and not (paired_columns or another_pair):
                        row_role = role
                        break
            exact = [kind for label in labels if (kind := _kind(label) or ("BUSINESS" if label.casefold() in _ORDINARY_COLUMNS else None))]
            # Unknown pipe/TSV headings still establish physical cell bounds
            # when the next row has the same native unquoted structure. They
            # declare no entity type. Semicolon prose keeps the typed rule.
            structural = ((columns is None or markdown_header) and delimiter in {"|", "\t"}
                          and len(labels) >= 2 and following is not None and len(following) == len(cells))
            if (len(exact) >= 2 or structural) and labels and all(
                    (label == '№' or not any(c in ':№@' for c in label))
                    and (not any(c.isdigit() for c in label) or _kind(label) is not None)
                    for label in labels):
                titles = [title.casefold() for title, _, _ in pair]
                paired = (len(titles) >= 4 and len(titles) % 2 == 0
                          and titles[0] != titles[1] and titles == titles[:2] * (len(titles) // 2))
                # A new accepted header always ends the previous owners' scope.
                legal_columns.clear()
                declared_columns = {
                    column: (line.start(), column) for column, (value, _, _) in enumerate(cells)
                    if LEGAL_PARTY.fullmatch(value)
                } if (markdown_row and markdown_header and len(cells) == len(following)) else {}
                header = (delimiter, [(_column_kind(value), "AMOUNT" if _kind(value) == "AMOUNT"
                                       else _field_entity(value)) for value, _, _ in cells], paired, declared_columns)
                # Wide column headings precede local associations. A two-cell
                # scalar keeps its established key/value priority below.
                if len(pair) > 2:
                    break
            # A lone semicolon also separates ordinary prose. Its CSV path
            # below still requires a real multi-column header/data structure.
            cell_roles = ({start: role for (_, start, _), role in zip(cells, columns)}
                          if delimiter == separator and len(cells) == len(columns) else {})
            if delimiter in {"|", "\t"}:
                bindings = {}
                for position, (caption, scalar) in enumerate(zip(pair, pair[1:])):
                    label = caption[0]
                    value = scalar[0]
                    declared = STANDALONE.fullmatch(label)
                    kind, entity = _field_role(declared["label"] if declared else label)
                    caption_kind = cell_roles.get(caption[1], (None, None))[0]
                    value_role = cell_roles.get(scalar[1], (None, None))
                    if (value and kind is not None and _column_kind(value) is None
                            and (declared or not any(c in ":№@" or c.isdigit() for c in label))
                            and (len(pair) == 2 or ((kind, entity) == ("SENSITIVE", "BANK_ACCOUNT_RF")
                                 and caption_kind in {None, "BOUNDARY"}
                                 and (value_role[0] in {None, "BOUNDARY"} or value_role == (kind, entity))))):
                        bindings[position] = ("HEADER", None)
                        bindings[position + 1] = ("BUSINESS", "AMOUNT") if kind == "AMOUNT" else (kind, entity)
                if bindings:
                    for position, (value, start, end) in enumerate(pair):
                        if value:
                            column_kind, column_entity = cell_roles.get(start, (None, None))
                            kind, entity = bindings.get(position, (column_kind or "BOUNDARY", column_entity))
                            fields.append(Field(kind, line.start() + start, line.start() + end, line.start() + start, entity))
                    rows.add(line.start())
                    # Preserve existing column roles, never inherit a binding.
                    if len(pair) == 2 or not cell_roles:
                        columns = separator = None
                    break
            if header:
                break
        if line.start() in rows:
            continue
        if header:
            separator, columns, paired_columns, legal_columns = header
            rows.add(line.start())
            fields.append(Field("HEADER", line.start(), line.start() + len(body), line.start()))
            continue
        cells = _plain_cells(body, separator) if separator and separator in body else None
        if cells is None or len(cells) != len(columns):
            columns = separator = None
            legal_columns.clear()
            continue
        rows.add(line.start())
        for column, ((value, start, end), (kind, entity)) in enumerate(zip(cells, columns)):
            if value and not re.fullmatch(r"[\s:\-]+", value):
                if row_role and start == cells[first][1]:
                    kind = "HEADER"
                elif row_role and kind in {None, "ORGANIZATION"} and entity is None:
                    # A party can have any title. Inline fields retain their own captions.
                    scalar = TABLE_BREAK.sub(" ", value)
                    number = ACCOUNT_IDENTIFIER.match(scalar)
                    if (number and any(c.isdecimal() for c in number.group())
                            and not BUSINESS_HEADER.match(scalar) and not SENSITIVE_NUMBER.match(scalar)):
                        kind, entity = row_role
                    else:
                        kind = "BOUNDARY"
                # Keep existing coordinates even for an unclassified column.
                # This is only a boundary; it declares no person/entity type.
                fields.append(Field(kind or "BOUNDARY", line.start() + start, line.start() + end,
                                    line.start() + start, entity, legal_column=legal_columns.get(column)))
    return fields, rows


def _starts_field(text, header, sentences, *, line_start=True):
    start = text.rfind("\n", 0, header) + 1
    if line_start and not text[start:header].strip(" \t-*#"):
        return True
    sentence = next((s for s in sentences if s.start <= header < s.stop), None)
    return sentence is not None and not text[sentence.start:header].strip(" \t-*#")


def _instrumental_role_declarations(text, morph):
    """Native instrumental/copula role grammar; no participant identity mapping."""
    if morph is None:
        return []
    declared = []
    for sentence in sentenize(text):
        tokens = list(tokenize(sentence.text))
        organization_reference = False
        for index, token in enumerate(tokens[:-2]):
            if not re.fullmatch(PARTY_ROLE, token.text, re.I):
                continue
            relation_index = index + 1
            # A prepositional document qualifier does not change the role's
            # instrumental/copula grammar. Arbitrary intervening prose cannot.
            if (index + 4 < len(tokens)
                    and any(p.tag.POS == "PREP" for p in morph.parse(tokens[index + 1].text))
                    and _word_role(tokens[index + 2].text, morph)[0] == "DOCUMENT"):
                relation_index += 2
            relation = tokens[relation_index].text
            if relation not in {"—", "–", "-"} and not any(
                    p.normal_form in {"быть", "являться"} for p in morph.parse(relation)):
                continue
            if not any(p.tag.case == "ablt" and re.fullmatch(PARTY_ROLE, p.normal_form, re.I)
                       for p in morph.parse(token.text)):
                continue
            target = tokens[relation_index + 1]
            company = QUOTED_COMPANY.match(sentence.text, target.start)
            ordinal = any("Anum" in p.tag for p in morph.parse(target.text))
            noun = tokens[relation_index + 2] if relation_index + 2 < len(tokens) else None
            explicit = company is not None or (ordinal and noun is not None
                and _word_role(noun.text, morph)[0] == "ORGANIZATION")
            # An omitted coordinated noun retains the same sentence's explicit
            # organization reference, without resolving first/second identities.
            if explicit or ordinal and organization_reference:
                start = sentence.start + token.start
                declared.append((start, sentence.start + token.stop))
                organization_reference = True
    return declared


def _declared_role_uses(text, declared_roles):
    fields = []
    for expression in PARTY_ROLES:
        starts = [end for role, end in declared_roles if re.fullmatch(expression, role, re.I)]
        if starts:
            for use in re.finditer(rf"(?<![\w-]){expression}(?![\w-])", text, re.I):
                if use.start() >= min(starts):
                    fields.append(Field("METADATA", use.start(), use.end(), use.start()))
    return fields


def _metadata_fields(text, lines, fields, table_rows, morph, sentences):
    """Exact local public syntax; never a whole-line/value allow-list."""
    output = []
    declared_roles = []
    typed = [f for f in fields if f.kind in {"PERSON", "ORGANIZATION", "LOCATION", "SENSITIVE"}]
    quoted = list(QUOTED_COMPANY.finditer(text))
    first = next((line.start() for line in lines if line.group().strip()), None)
    # Uppercase branch names printed between bank fields can span
    # multiple lines. Only complete, non-person phrases are public.
    for left, right in zip(typed, typed[1:]):
        if left.entity == "BANK_ACCOUNT_RF" and right.entity in {"BANK_ACCOUNT_RF", "BIK_RU"}:
            for part in re.finditer(r"\b[А-ЯЁ]+(?:[ \t]+[А-ЯЁ]+)+\b", text[left.end:right.header]):
                if _public_phrase(part.group(), morph):
                    output.append(Field("METADATA", left.end + part.start(), left.end + part.end(), left.end))
    # A PDF line break need not coincide with the emphasized sentence.
    for sentence in sentences:
        if (re.fullmatch(r"[А-ЯЁ\s–—\-]+[.!?]", sentence.text)
                and _public_phrase(sentence.text, morph)):
            output.append(Field("METADATA", sentence.start, sentence.stop, sentence.start))
    for index, line in enumerate(lines):
        body = line.group().rstrip("\r\n")
        if line.start() in table_rows or "|" in body:
            continue
        heading = re.fullmatch(r"[ \t]*(?:(?:\d+|[ОЗІ])\.[ \t]+)?([А-ЯЁ][А-ЯЁ –—\-]*)(?:[ \t]+«[^«»]+»)?\.?[ \t]*", body)
        # Check a column caption hyphenated across two lines as a whole noun.
        cell = re.fullmatch(r"[ \t]*([А-ЯЁ][а-яё]+)-[ \t]*", body)
        if cell and morph is not None and index + 1 < len(lines):
            tail = lines[index + 1].group().strip()
            if tail.isalpha() and tail.islower() and all(
                    p.is_known and p.tag.animacy == "inan" for p in morph.parse(cell[1] + tail)):
                output.append(Field("METADATA", line.start(), line.start() + cell.end(1), line.start()))
        empty = re.fullmatch(rf"(?i)[ \t]*({PHONE_LABEL})[ \t]*\([^()\d]*\)[ \t]*:[ \t]*_+", body)
        if empty:
            output.append(Field("METADATA", line.start(), line.start() + empty.end(1), line.start()))
        if heading and _public_phrase(heading[1], morph):
            output.append(Field("METADATA", line.start(), line.start() + heading.end(1), line.start()))
        if line.start() == first:
            document = DOCUMENT_LINE.match(body)
            dated = document is not None and (
                re.match(rf"[ \t]+от[ \t]+{DOCUMENT_DATE}", body[document.end():])
                or (not body[document.end():].strip() and index + 1 < len(lines)
                    and re.match(rf"(?i)[ \t]*(?:дата[ \t]*:[ \t]*)?{DOCUMENT_DATE}(?=[ \t]*(?:,|\.(?=[ \t]|$)|$))", lines[index + 1].group().rstrip("\r\n"))))
            declared = PARTY_DOCUMENT_LINE.fullmatch(body)
            if declared is not None:
                document = declared
            title = body[:document.start("id")] if document is not None else ""
            typed_heading = (_typed_document_heading(title, morph)
                             and not re.search(rf"(?<!\w){LEGAL_FORM}(?!\w)", title))
            if (dated or declared is not None or typed_heading) and document is not None and any(c.isdecimal() for c in document.group("id")):
                output.append(Field("DOCUMENT_HEADER", line.start(), line.start() + document.end("id"), line.start()))
        for alias in [*PARTY_ALIAS.finditer(body), *PARTY_NAMED.finditer(body)]:
            start, end = line.start() + alias.start("role"), line.start() + alias.end("role")
            output.append(Field("METADATA", start, end, start))
            if (not any(owner.start < end and start < owner.end for owner in typed)
                    and not any(owner.start() < end and start < owner.end() for owner in quoted)):
                declared_roles.append((text[start:end], end))
        for left, right in _instrumental_role_declarations(body, morph):
            start, end = line.start() + left, line.start() + right
            output.append(Field("METADATA", start, end, start))
            if (not any(owner.start < end and start < owner.end for owner in typed)
                    and not any(owner.start() < end and start < owner.end() for owner in quoted)):
                declared_roles.append((text[start:end], end))
        for header in REQUISITES.finditer(body):
            end = line.start() + header.end()
            # Requisite wording alone is insufficient: the next signed RF
            # field proves the heading, and remains outside its public bounds.
            if any(f.kind == "SENSITIVE" and end <= f.header and not text[end:f.header].strip()
                   for f in fields):
                output.append(Field("METADATA", line.start() + header.start(), end, line.start() + header.start()))
        for order in ORDER_SLOT.finditer(body):
            token = re.match(r"[^\s;:,!?]+", body[order.end():])
            value = token.group().rstrip(".") if token else ""
            if value and re.fullmatch(IDENTIFIER, value) and any(c.isdecimal() for c in value):
                start = line.start() + order.end()
                output.append(Field("BUSINESS_ID", start, start + len(value), start))
    # A printed role belongs to business grammar only after this document has
    # declared it beside an actual company. This establishes no subject identity.
    for field in fields:
        if (field.kind == "ORGANIZATION" and field.declared
                and QUOTED_COMPANY.fullmatch(text[field.start:field.end])
                and not any(owner.start <= field.header < owner.end for owner in typed)):
            label = text[field.header:field.start].strip(" \t:№—–")
            if re.fullmatch(PARTY_ROLE, label, re.I):
                declared_roles.append((label, field.end))
    output.extend(_declared_role_uses(text, declared_roles))
    return [f for f in output if not any(owner.start < f.end and f.start < owner.end for owner in typed)
            and not any(owner.start() < f.end and f.start < owner.end() for owner in quoted)]


def _is_calendar_date(value):
    if value.count(".") != 2:
        return False
    try:
        datetime.strptime(value, "%d.%m.%y" if len(value.rsplit(".", 1)[1]) == 2 else "%d.%m.%Y")
    except ValueError:
        return False
    return True


def _softwrap_captions(text, lines, table_rows):
    """Complete one strict residence caption; only its line break gets a view."""
    view, headers, consumed = list(text), {}, -1
    for index, line in enumerate(lines[:-1]):
        if index == consumed or line.start() in table_rows:
            continue
        body = line.group().rstrip("\r\n")
        if not body.strip():
            continue
        prefix = RESIDENCE_CAPTION.fullmatch(body.strip(" \t"), partial=True)
        if prefix is None or not prefix.partial:
            continue
        following = lines[index + 1]
        suffix = following.group().rstrip("\r\n")
        if not suffix.strip() or following.start() in table_rows or "|" in suffix:
            continue
        gap = " " * (line.end() - line.start() - len(body))
        joined = body + gap + suffix
        header = RESIDENCE_CAPTION.match(joined, len(body) - len(body.lstrip(" \t")))
        if header is None or header.end() <= len(body) or not joined[header.end():].strip():
            continue
        headers[line.start()] = header
        view[line.start() + len(body):line.end()] = gap
        consumed = index + 1
    return "".join(view), headers


def source_fields(text, morph=None, *, nlp_artifacts=None):
    """Only explicitly signed values; offsets always refer to untouched input."""
    doc = getattr(nlp_artifacts, "tokens", None)
    cache = getattr(doc, "user_data", None)
    if not isinstance(cache, dict) or getattr(doc, "text", None) != text:
        cache = None
    key = ("corp_anonymizer", "source_fields", id(morph))
    if cache is not None:
        saved = cache.get(key)
        if saved is not None and saved[0] == text and saved[1] is morph:
            return list(saved[2])
    # Only immutable basefields belong to this native Doc. Context/known/public
    # decisions run in their existing owners, on each caller's separate list.
    lines = list(re.finditer(r"[^\n]*(?:\n|$)", text))
    fields, table_rows = _table_fields(lines)
    nested = []
    for index, cell in enumerate(tuple(fields)):
        if cell.kind == "HEADER":
            continue
        value = text[cell.start:cell.end]
        # An explicit Markdown cell break supplies a logical line boundary.
        # A local view preserves every coordinate, including next-line values.
        view = TABLE_BREAK.sub(lambda match: " " * (len(match.group()) - 1) + "\n", value)
        children = []
        if view != value:
            children = [f for f in source_fields(view, morph)
                        if f.kind in {"PERSON", "ORGANIZATION", "LOCATION", "SENSITIVE", "BANK_CONTEXT"}
                        and (f.header < f.start or f.declared)
                        and (f.kind != "LOCATION" or _declared_location(view, f))]
            # A wrapped scalar keeps its column type. Independently signed
            # different types or disjoint values establish a compound cell.
            first_break = view.index("\n")
            first_caption = min((f.header for f in children), default=0)
            opening_end = len(view[:first_caption].rstrip())
            later_caption = first_caption > first_break and opening_end
            if children and (any(f.kind != cell.kind or
                    (f.kind in {"SENSITIVE", "BANK_CONTEXT", "LOCATION"} and f.entity != cell.entity)
                    for f in children) or min(f.end for f in children) <= max(f.start for f in children)
                    or cell.entity == "BANK_ACCOUNT_RF" and later_caption):
                fields[index] = Field("BOUNDARY", cell.start, cell.end, cell.start,
                                      legal_column=cell.legal_column)
                # The column can still declare its opening scalar when the
                # independent captions begin on later logical lines.
                if cell.kind != "BOUNDARY" and later_caption:
                    fields.append(Field(cell.kind, cell.start, cell.start + opening_end,
                                        cell.start, cell.entity, cell.declared))
            else:
                children = []
        if cell.kind == "BOUNDARY" and not children:
            # Reuse the existing numeric grammar for ordinary untyped cells.
            children = [f for f in source_fields(value, morph) if f.kind == "SENSITIVE" or f.entity == "ADDRESS"]
        for f in children:
            nested.append(Field(f.kind, cell.start + f.start, cell.start + f.end,
                                cell.start + f.header, f.entity, f.declared or f.kind == "LOCATION"))
    fields = [value for field in fields for value in _bank_value_fields(text, field, morph)]
    fields.extend(nested)
    view, soft_headers = _softwrap_captions(text, lines, table_rows)
    lines = list(re.finditer(r"[^\n]*(?:\n|$)", view))
    sentences = list(sentenize(text))
    for index, line in enumerate(lines):
        body = line.group().rstrip("\r\n")
        if not body.strip() or line.start() in table_rows or "|" in body:
            continue
        if RESIDENCE_FORM_REGION.fullmatch(body) and index + 3 < len(lines):
            # Two filled address rows in an explicitly headed form end at its
            # own printed note, even when no comma joins the physical lines.
            first, second, note = lines[index + 1:index + 4]
            if RESIDENCE_FORM_NOTE.fullmatch(note.group().rstrip("\r\n")) and all(
                    row.group().count(",") >= 2 and any(c.isdecimal() for c in row.group())
                    and not HEADER.search(row.group()) and not re.search(r"[|;\t]", row.group())
                    for row in (first, second)):
                for row in (first, second):
                    value = row.group()
                    start = row.start() + len(value) - len(value.lstrip())
                    end = row.start() + len(value.rstrip())
                    fields.append(Field("LOCATION", start, end, start, "ADDRESS", True))
                continue
        if (post_value := POST_ACCOUNT_VALUE.fullmatch(body)) and index + 1 < len(lines):
            caption = lines[index + 1].group().rstrip("\r\n")
            if POST_ACCOUNT_CAPTION.fullmatch(caption):
                fields.append(Field("SENSITIVE", line.start() + post_value.start("value"),
                                    line.start() + post_value.end("value"), line.start(), "BANK_ACCOUNT_RF"))
                continue
        if (payment := PERSONAL_PAYMENT_ORDER_ACCOUNT.fullmatch(body)) and inn12(payment["inn"]):
            fields.append(Field("SENSITIVE", line.start() + payment.start("value"),
                                line.start() + payment.end("value"), line.start() + payment.start("caption"),
                                "BANK_ACCOUNT_RF"))
        headers = list(HEADER.finditer(body))
        if wrapped := soft_headers.get(line.start()):
            headers = [wrapped] + [h for h in headers if h.start() >= wrapped.end()]
        compact = SIGNED_COMPACT_HEADER.match(body)
        if compact:
            headers.append(compact)
        next_number = index + 1 < len(lines) and re.match(r"[ \t]*\d", lines[index + 1].group())
        # Without a slash these abbreviations have non-banking meanings.
        for item in BANK_ABBREVIATION.finditer(body):
            if item.end() == len(body) and not next_number:
                continue
            offset = line.start() + item.start()
            if any(s.start <= offset < s.stop and BANK_DETAILS.search(s.text) for s in sentences):
                headers.append(item)
        # A printed caption can follow the account holder on the same line.
        if next_number:
            if bank_field := BANK_FIELD_END.search(body):
                headers.append(bank_field)
        bank_slots = [match for sentence in sentences
                      if sentence.start < line.start() + len(body) and line.start() < sentence.stop
                      for match in BANK_SLOT.finditer(body, max(0, sentence.start - line.start()),
                                                     min(len(body), sentence.stop - line.start()))]
        for extra in [*RESIDENCE_FORM_INLINE.finditer(body), *ADDRESS_SLOT.finditer(body),
                      *bank_slots, *BANK_SEMICOLON.finditer(body),
                      *SENSITIVE_NUMBER.finditer(body), *COMPANY_SLOT.finditer(body), *FULL_NAME_SLOT.finditer(body)]:
            if extra.re is BANK_SLOT:
                if (any(company.start() < extra.start() < company.end() for company in QUOTED_COMPANY.finditer(body))
                        or any(business.start() == extra.start() for business in BUSINESS_HEADER.finditer(body))):
                    continue
            if not any(h.start() <= extra.start() < h.end() for h in headers):
                headers.append(extra)
        for business in [*BUSINESS_HEADER.finditer(body), *AMOUNT_SLOT.finditer(body)]:
            if not any(h.start() <= business.start() < h.end() for h in headers):
                headers.append(business)
        # An immediately following complete legal/quoted company also proves
        # an inline company field. A dash inside that private name does not.
        quoted_companies = list(QUOTED_COMPANY.finditer(body))
        for operation in PAYMENT_OPERATION_CODE.finditer(body):
            if not any(company.start() <= operation.start() < company.end() for company in quoted_companies):
                fields.append(Field("BUSINESS", line.start() + operation.start("value"),
                                    line.start() + operation.end("value"), line.start() + operation.start()))
        headers = [h for h in headers if not re.search(r"[—–]", h.group()) or _kind(h.group("label")) in {"SENSITIVE", "AMOUNT"}
                   or _starts_field(text, line.start() + h.start(), sentences)
                   or (_kind(h.group("label")) == "ORGANIZATION" and QUOTED_COMPANY.match(body, h.end())
                       and not any(company.start() < h.start() < company.end() for company in quoted_companies))]
        # A document ID introducer must start a native sentence. A wrapped
        # company name is not a new document merely because its next line
        # starts with the same word.
        headers = [h for h in headers if not re.fullmatch(DOCUMENT, h.group("label"), re.I)
                   or _starts_field(text, line.start() + h.start(), sentences, line_start=False)]
        # Unknown parenthetical content belongs to the private address.
        # A phone caption inside it must not terminate the address field.
        for address in headers:
            if _field_entity(address.group("label")) == "ADDRESS" and body.startswith("(", address.end()):
                closing = body.find(")", address.end())
                headers = [h for h in headers if not address.end() < h.start() < closing]
        headers.sort(key=lambda h: h.start())
        standalone = STANDALONE.fullmatch(body)
        if standalone and not headers:
            headers = [standalone]
        for pos, header in enumerate(headers):
            label = header.group("label")
            if header.re is BANK_ABBREVIATION:
                label = label[0] + "/" + label[1]
            # A quantity followed by a unit and a preposition does not
            # label the next number. A direct account value still wins.
            if (header.re is SENSITIVE_NUMBER and morph is not None
                    and re.search(r"\d[ \t]*$", body[:header.start()])
                    and (unit := re.match(rf"{_rf_label('л/с')}\.?[ \t]+(\w+)", label, re.I))
                    and morph.parse(unit[1])[0].tag.POS == "PREP"):
                continue
            kind = _kind(label)
            entity = _field_entity(label)
            start = line.start() + header.end()
            end = line.start() + (headers[pos + 1].start() if pos + 1 < len(headers) else len(body))
            declared = (header.re is ADDRESS_SLOT or entity == "ADDRESS"
                        or re.fullmatch(rf"(?:{REGISTRATION_LABEL}|{CITY})", label, re.I) is not None)
            # A header alone binds the next nonempty line, never an entire page.
            if not text[start:end].strip() and index + 1 < len(lines):
                # An inline child heading owns the value here. The outer
                # empty heading must not turn that child into its header.
                if pos + 1 < len(headers):
                    continue
                following = lines[index + 1]
                value = following.group().strip()
                if (not value or any(h.start() == 0 or _kind(h["label"]) != "AMOUNT" for h in HEADER.finditer(value))
                        or STANDALONE.fullmatch(value) or SIGNED_COMPACT_HEADER.match(value)
                        or re.match(rf"(?i){BANK_FIELD}[ \t]*_+(?=[ \t]*(?:[,;]|$))", value)
                        or (morph is not None and value.isalpha() and morph.parse(value)[0].tag.POS == "PREP")):
                    continue
                start, end = following.start(), following.end()
            # The caption may precede several signers or a role. Leave their
            # individual spans to the existing native name recognizers.
            if kind == "PERSON" and re.fullmatch(FULL_NAME_LABEL, label, re.I):
                fields.append(Field("BOUNDARY", start, start, line.start() + header.start()))
                continue
            # Addresses may continue while the previous line ends in a comma.
            # This explicit continuation does not consume a following body line
            # or a newly signed field. No address-part catalogue is introduced.
            if kind == "LOCATION":
                # A website address ends at the host, before the next clause.
                host = re.match(r"[^\s,]+", text[start:end])
                if not entity and host and like_url(host.group()):
                    end = start + host.end()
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
                # A leading OCR lookalike in a bank name is not a number.
                if number is not None and any(c.isdecimal() for c in number.group()):
                    end = number.end()
                elif kind == "BANK_CONTEXT":
                    continue
            account = kind == "SENSITIVE" and entity == "BANK_ACCOUNT_RF"
            account_end = end
            if kind == "SENSITIVE" and entity:
                # A passport parent can declare comma-separated components.
                # Their captions stay public. Like other signed RF fields, each
                # complete original value is private, including arbitrary OCR.
                if entity == "PASSPORT_RF":
                    cursor = start
                    components = []
                    while cursor < end and text[cursor].isspace():
                        cursor += 1
                    while part := PASSPORT_PART.match(text, cursor, end):
                        value_start = part.end()
                        delimiter = re.search(r"[,;]", text[value_start:end])
                        value_end = value_start + delimiter.start() if delimiter else end
                        following = next((m for m in NEXT_VALUE_HEADER.finditer(text, value_start, value_end)
                            if m.start() > value_start and text[m.start() - 1].isspace()), None)
                        if following is not None:
                            value_end = following.start()
                        while value_start < value_end and text[value_start].isspace():
                            value_start += 1
                        while value_end > value_start and (text[value_end - 1].isspace() or text[value_end - 1] in ".,"):
                            value_end -= 1
                        if value_start == value_end:
                            start = part.end()
                            break
                        components.append(Field(kind, value_start, value_end,
                            line.start() + header.start() if not components else part.start(), entity))
                        comma = re.match(r"[ \t]*,[ \t]*", text[value_end:end])
                        if comma is None:
                            break
                        cursor = value_end + comma.end()
                    if components:
                        fields.extend(components)
                        continue
                # Explicitly separated fields are complete declared values; a
                # bare prose introducer owns only its following numeric run.
                # Grouping is unbounded by digit counts and is never repaired.
                if entity == "BANK_ACCOUNT_RF":
                    while start < end and text[start].isspace():
                        start += 1
                    # A quoted bank follows the value; its legal form may
                    # also consist entirely of OCR lookalikes for zero.
                    company = QUOTED_COMPANY.search(text, start, end)
                    if company and any(c.isdecimal() for c in text[start:company.start()]):
                        end = account_end = company.start()
                if header.re is BANK_ABBREVIATION or not re.search(SEPARATOR, header.group()):
                    if (account and header.re is SENSITIVE_NUMBER
                            and not re.fullmatch(BANK_ACCOUNT_HEADING, label, re.I)
                            and ((CALENDAR_DAY.match(text, start, end)
                                  and not _starts_field(text, line.start() + header.start(), sentences))
                                 or (re.search(r"\bне[ \t]+позднее$", label, re.I)
                                     and DEADLINE_DURATION.match(text, start, end)
                                     and not _starts_field(text, line.start() + header.start(), sentences, line_start=False)))):
                        # In prose, a deadline can follow a reference to a
                        # qualified account without supplying its value.
                        continue
                    # A prose introducer can be followed by an OCR-looking
                    # ordinary word. Only personal accounts own code prefixes;
                    # other unsigned bank runs keep the numeric token guard.
                    number = (ACCOUNT_IDENTIFIER if account and re.fullmatch(PERSONAL_ACCOUNT_HEADING, label, re.I)
                              else RAW_NUMBER).match(text, start, end)
                    if header is compact:
                        identifier = re.compile(IDENTIFIER)
                        if number is not None:
                            # A compact caption must not mask only the numeric
                            # prefix of a connected identifier on this line.
                            tail = identifier.match(text, number.end() - 1, line.start() + len(body))
                            if tail is not None and tail.end() > number.end():
                                continue
                    if number is not None:
                        # Confusable OCR letters at the start of an ordinary
                        # word are not a complete numeric value token.
                        if number.end() < end and (text[number.end()].isalnum() or text[number.end()] == "_"):
                            continue
                        end = number.end()
                elif entity != "EMAIL_ADDRESS":
                    next_index = index + (2 if start >= line.end() else 1)
                    while next_index < len(lines):
                        following = lines[next_index]
                        raw = following.group().rstrip("\r\n")
                        padding = len(raw) - len(raw.lstrip())
                        # A complete RF bank number ends here. Personal accounts
                        # have no fixed length, even when split over lines.
                        if (entity == "BANK_ACCOUNT_RF" and not re.match(PERSONAL_ACCOUNT_HEADING, label, re.I)
                                and re.fullmatch(rf"(?:[{OCR_DIGITS}](?:{NUMBER_SEPARATOR})?){{20}}", text[start:end])):
                            break
                        # A numbered paragraph starts a new field boundary, even after a short account.
                        if entity == "BANK_ACCOUNT_RF" and NUMBERED_PARAGRAPH.match(raw, padding):
                            break
                        # A separately declared company is not an OCR-number
                        # continuation merely because its legal form uses О.
                        if QUOTED_COMPANY.match(raw, padding):
                            break
                        number = RAW_NUMBER.match(raw, padding)
                        if number is None or (number.end() < len(raw) and
                                              (raw[number.end()].isalnum() or raw[number.end()] == "_")):
                            break
                        end = following.start() + number.end()
                        if account:
                            account_end = following.start() + len(raw)
                        next_index += 1
                        if raw[number.end():].strip():
                            break
                # Resolve numeric continuations before deciding whether the
                # line after an empty caption contains a value at all.
                if entity == "PHONE_RF" and start >= line.end():
                    value = text[start:end].strip()
                    if (len(value) == 1 and value.isdecimal()) or not re.search(
                            rf"[0-9+]|(?<!\w)[{OCR_DIGITS}]+(?!\w)", value):
                        continue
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
                value_start = start + len(text[start:end]) - len(text[start:end].lstrip())
                quoted = QUOTED_COMPANY.match(text, value_start, end)
                if quoted:
                    # The complete legal/quoted value owns its source bounds;
                    # following prose or a second company is not its value.
                    end = quoted.end()
                    declared = True
                role = None if quoted else re.search(r",[ \t]*(?:(?:генеральный[ \t]+)?директор|представитель)[ \t]+", text[start:end], re.I)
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
            if kind == "AMOUNT":
                amount = AMOUNT_VALUE.match(text, start, end)
                if amount is None:
                    continue
                end = amount.end()
            if kind == "BUSINESS":
                token = re.match(r"[^\s;:,]+", text[start:end])
                end = start + len(token.group()) if token else start
                # The heading alone cannot make a city/name an ordinary ID.
                # Retain numeric/mixed IDs and visibly structured uppercase
                # codes; an unstructured alphabetic word remains ambiguous.
                value = text[start:end]
                if not re.fullmatch(IDENTIFIER, value):
                    continue
                if not any(c.isdecimal() for c in value) and (
                        re.fullmatch(DOCUMENT, label, re.I)
                        or not re.fullmatch(r"[A-ZА-ЯЁ]{2,}(?:[-/.][A-ZА-ЯЁ]{2,})+", value)):
                    continue
            if start < end:
                field_header = line.start() + header.start()
                # In paired captions the ordinary matcher owns the last label.
                # Split only when both the labels and values share a separator.
                if entity in {"INN_RU", "OGRNIP"} and "/" in text[start:end]:
                    first = re.search(r"\b(\w+)[ \t]*/[ \t]*$", body[:header.start()])
                    other = _field_entity(first[1]) if first else None
                    if {other, entity} == {"INN_RU", "OGRNIP"}:
                        left, _, right = text[start:end].partition("/")
                        if left.strip() and right.strip() and "/" not in REGISTRATION_DATE.sub("", right):
                            fields.append(Field(kind, start, start + len(left.rstrip()),
                                                line.start() + first.start(), other))
                            field_header = start + len(left)
                            start = end - len(right.lstrip())
                # An explicitly declared empty address parent still owns the
                # value of its immediately following bare address introducer.
                if kind == "LOCATION" and header.re is ADDRESS_SLOT and ":" not in header.group() and pos:
                    parent = headers[pos - 1]
                    if (parent.re is HEADER and _kind(parent.group("label")) == "LOCATION"
                            and not body[parent.end():header.start()].strip()
                            and (_starts_field(text, line.start() + parent.start(), sentences)
                                 or re.fullmatch(CITY, parent.group("label"), re.I))):
                        field_header = line.start() + parent.start()
                field = Field(kind, start, end, field_header, entity, declared)
                if account:
                    fields.extend(_bank_value_fields(text, field, morph, tail_end=account_end))
                else:
                    fields.append(field)
                if entity == "PHONE_RF":
                    previous_phone = (start, end)
                    while separator := ACCOUNT_SEPARATOR.match(text, end):
                        limit = text.find("\n", separator.end())
                        limit = len(text) if limit < 0 else limit
                        item = RAW_NUMBER.match(text, separator.end(), limit)
                        if not item or (not any(c.isdecimal() for c in item.group())
                                or _is_calendar_date(item.group())
                                or not ACCOUNT_BOUNDARY.match(text, item.end())):
                            break
                        predecessor = None if "\n" in separator.group() else previous_phone
                        fields.append(Field(kind, item.start(), item.end(), separator.start(), entity,
                                            phone_list_predecessor=predecessor))
                        previous_phone = (item.start(), item.end())
                        end = item.end()

    # A label-looking fragment inside an explicitly typed value cannot make
    # that value public. Keep one field owner, including multiline declarations.
    fields.extend(_identifier_fields(text, lines, fields, morph))
    fields.extend(_metadata_fields(text, lines, fields, table_rows, morph, sentences))
    typed = [f for f in fields if f.kind in {"PERSON", "ORGANIZATION", "LOCATION", "SENSITIVE"}]
    fields = [f for f in fields if f.kind not in {"BUSINESS", "BUSINESS_ID", "PHONE_ID"} or not any(
        owner.header < f.header and owner.start <= f.header and f.end <= owner.end
        for owner in typed
    )]
    if cache is not None:
        cache[key] = (text, morph, tuple(fields))
    return fields


PRIVATE_COLUMN_IDENTIFIERS = frozenset({"PERSON", "PER", "PASSPORT_RF", "SNILS", "OGRNIP"})


def _public_occurrences(text, fields, context=None, *, private_party_spans=()):
    """Use only exact field/value bounds and an explicit owner in the same block."""
    by_line = {}
    for field in fields:
        offset = text.rfind("\n", 0, field.header) + 1
        by_line.setdefault(offset, []).append(field)
    owner = None
    bank = False
    offset = 0
    public = []
    private_columns = set()
    legal_cells = [field for field in fields if field.legal_column is not None]
    if legal_cells:
        private_party_spans = [*private_party_spans, *((field.start, field.end) for field in fields
            if field.kind == "PERSON" or field.entity in PRIVATE_COLUMN_IDENTIFIERS or field.entity == "ADDRESS")]
        # A later private declaration also makes earlier values in this column ambiguous.
        for cell in legal_cells:
            if cell.legal_column in private_columns:
                continue
            value = text[cell.start:cell.end]
            if (PERSONAL_PARTY.match(value) or PERSONAL_CAPTION.search(value) or OWNER_NEGATION.search(value)
                    or any(_kind(match["label"]) == "PERSON" for match in HEADER.finditer(value))
                    or any(start < cell.end and cell.start < end for start, end in private_party_spans)):
                private_columns.add(cell.legal_column)
    private = [field for field in fields if field.kind == "SENSITIVE"]
    bank_codes = [f for f in private if f.entity == "BIK_RU"
                  and re.fullmatch(r"[0-9]{9}", text[f.start:f.end])
                  and BIK_CAPTION.fullmatch(text[f.header:f.start].strip(" \t\r\n:№—–;,|"))]
    if context and len(context) == 1 and re.fullmatch(AMOUNT, context[0].strip(), re.I):
        # Only an immediate decoded value can use its signed key as a caption.
        start, end = len(text) - len(text.lstrip()), len(text.rstrip())
        value = text[start:end]
        if (AMOUNT_VALUE.fullmatch(value)
                or DECODED_AMOUNT_VALUE.fullmatch(value) and math.isfinite(float(value))):
            if not any(f.start < end and start < f.end for f in private):
                public.append(("PUBLIC_AMOUNT", start, end))
    for line in text.splitlines(keepends=True):
        body = line.rstrip("\r\n")
        line_start = offset
        row = sorted(by_line.get(offset, ()), key=lambda f: (f.header, f.start))
        legal_cells = [field for field in row
                       if field.legal_column is not None and field.legal_column not in private_columns]
        offset += len(line)
        explicit_bank = BANK_PARTY.fullmatch(body)
        if explicit_bank and not explicit_bank["caption"]:
            name = explicit_bank["guillemet"] or explicit_bank["quoted"]
            explicit_bank = bool(re.search(r"\bбанк\w*\b", name, re.I))
        company = LEGAL_PARTY.match(body)
        if company:
            company_end = line_start + company.end()
            following = next((f for f in row if f.header >= company_end and f.kind != "ORGANIZATION"), None)
            # A bare legal title or a signed party heading is positive evidence.
            # A quoted company beginning a prose sentence is not an owner block.
            company = (not body[company.end():].strip(" \t:;,.")
                       or (company["caption"] and following is not None and following.kind == "SENSITIVE"
                           and not text[company_end:following.header].strip(" \t:;,.")))
        if block := OWNER_BLOCK.fullmatch(body):
            owner = "corporate" if CORPORATE_CAPTION.search(block["owner"]) else None
            bank = False
        elif PERSONAL_PARTY.match(body) or (row and row[0].kind == "PERSON"):
            owner = None
            bank = False
        elif explicit_bank:
            bank = True
        elif company:
            owner = "corporate"
            bank = False
        else:
            # Unknown prose, owners and unrelated cells end the previous block.
            first = next((f for f in row if f.kind in {"SENSITIVE", "LOCATION"}), None)
            prefix = text[line_start:first.header] if first else body
            if first is None or (prefix.strip()
                    and not re.fullmatch(rf"[ \t]*(?:{CORPORATE_OWNER})[ \t]+", prefix, re.I)):
                owner = None
                bank = False
            elif not any(f.entity in {"BANK_ACCOUNT_RF", "BIK_RU"} for f in row):
                bank = False
        end_of_previous = line_start
        for position, field in enumerate(row):
            caption = text[max(end_of_previous, line_start):field.start].strip(" \t\r\n:№—–;,|")
            if owner == "corporate" and line_start < end_of_previous <= field.header:
                caption = re.sub(r"^\.[ \t]+", "", caption, count=1)
            end_of_previous = max(end_of_previous, field.end)
            if field.kind == "PERSON" or field.entity in {"PASSPORT_RF", "SNILS", "OGRNIP", "ADDRESS"}:
                owner = None
                bank = False
            if field.kind == "AMOUNT" or field.entity == "AMOUNT":
                value = AMOUNT_VALUE.match(text, field.start, field.end)
                if value and not any(f.start < value.end() and value.start() < f.end for f in private):
                    public.append(("PUBLIC_AMOUNT", value.start(), value.end()))
            directive = f"PUBLIC_{field.entity}"
            value = text[field.start:field.end]
            if field.kind != "SENSITIVE" or field.entity not in PUBLIC_FIELD_CAPTIONS:
                continue
            next_header = row[position + 1].header if position + 1 < len(row) else line_start + len(body)
            cell = next((item for item in legal_cells if item.start <= field.header <= field.start < field.end <= item.end), None)
            if cell:
                last_value = max((other.end for other in row[:position] if other.kind == "SENSITIVE"
                                  and cell.start <= other.start < other.end <= field.header), default=cell.start)
                cell_caption = text[last_value:field.start].strip(" \t\r\n:№—–;,|")
                if CORRESPONDENT_CAPTION.fullmatch(cell_caption):
                    cell = None
                else:
                    caption = cell_caption
                    next_header = min(next_header, cell.end)
            suffix = text[field.end:next_header]
            if (PERSONAL_CAPTION.search(caption) or PERSONAL_CAPTION.search(suffix) or OWNER_NEGATION.search(caption)
                    or any(match["ownership"] for match in OWNER_NEGATION.finditer(suffix))):
                # A personal or negated field cannot inherit corporate authority.
                owner = None
                bank = False
                continue
            # A typed table scalar does not get the owner of unrelated cells.
            if field.header == field.start and any(delimiter in body for delimiter in ("|", "\t", ";")):
                continue
            if field.entity == "PHONE_RF" and not RAW_NUMBER.fullmatch(value):
                continue
            if field.entity == "EMAIL_ADDRESS" and not any(
                    re.fullmatch(pattern.regex, value) for pattern in EmailRecognizer.PATTERNS):
                continue
            if field.entity == "BANK_ACCOUNT_RF":
                correspondent = bool(CORRESPONDENT_CAPTION.fullmatch(caption))
                if correspondent or CORRESPONDENT_CAPTION.fullmatch(
                        text[field.header:field.start].strip(" \t\r\n:№—–;,|")):
                    if not CORRESPONDENT_VALUE.fullmatch(value):
                        continue
                    paired_code = any(
                        text[code.end - 3:code.end] == value[-3:]
                        and (code.end <= field.header
                             and BANK_FIELD_GAP.fullmatch(text[code.end:field.header])
                             # A signed BIK can occupy the start of this value line.
                             and (correspondent or (code.header < line_start <= code.start
                                  and not text[line_start:code.start].strip()))
                             or correspondent and field.end <= code.header
                             and BANK_FIELD_GAP.fullmatch(text[field.end:code.header]))
                        for code in bank_codes
                    )
                    if (correspondent and bank) or paired_code:
                        public.append((directive, field.start, field.end))
                    continue
                if re.fullmatch(PERSONAL_ACCOUNT_HEADING, caption, re.I):
                    continue
            if field.phone_list_predecessor is not None:
                # The signed field parser already identified this list member.
                if not caption and public and public[-1] == (directive, *field.phone_list_predecessor):
                    public.append((directive, field.start, field.end))
                continue
            match = PUBLIC_FIELD_CAPTIONS[field.entity].fullmatch(caption)
            if match and (match["explicit"] or match["owner"] or owner == "corporate" or cell):
                public.append((directive, field.start, field.end))
    return public


def known_value_recognizer(entity, values, name="KnownSourceValues"):
    """Native escaped literal matching, shared by signed fields and session input."""
    return PatternRecognizer(
        name=name, supported_entity=entity, supported_language="ru",
        deny_list=list(dict.fromkeys(values)), deny_list_score=1.0,
        global_regex_flags=0,
    )


def address_groups(fragment, parts, extra_units=()):
    """Contiguous Natasha facts with two anchors; an index cannot stand alone."""
    groups = []
    for part in parts:
        gap = fragment[groups[-1][-1].stop:part.start] if groups else ""
        if not groups or not re.fullmatch(r"[\s,]*", gap) or re.search(r"\n[ \t]*\n", gap):
            groups.append([])
        groups[-1].append(part)
    for group in groups:
        anchors = [p for p in group if p.fact.type not in extra_units and p.fact.value is not None]
        non_index = [p for p in anchors if p.fact.type != "индекс"]
        if len(non_index) >= 2 or (len(anchors) >= 2 and anchors[0].fact.type == "индекс" and non_index):
            yield group


def _corporate_inn_address_boundary(text, result, number_end, fields, signed):
    """An adjacent legal declaration and a native address both own their values."""
    if signed is None or not signed.addresses or number_end - result.start != 10:
        return False
    continuation = re.fullmatch(r"[ \t]*\r?\n[ \t]*([0-9]+)", text[number_end:result.end])
    if not continuation:
        return False
    field = next((f for f in fields if f.entity == "INN_RU"
                  and f.header < f.start == result.start and f.end == result.end), None)
    if field is None:
        return False
    heading = HEADER.fullmatch(text[field.header:field.start])
    if heading is None or not re.fullmatch(_rf_label("ИНН"), heading["label"], re.I):
        return False
    line_start = text.rfind("\n", 0, field.header) + 1
    prefix = text[line_start:field.header]
    party = LEGAL_PARTY.match(prefix)
    if (not party or not party["caption"] or not re.fullmatch(r"[ \t]*[,;][ \t]*", prefix[party.end():])
            or not any(f.kind == "ORGANIZATION" and f.declared
                       and line_start <= f.header < f.end == line_start + party.end() for f in fields)):
        return False
    index_start = number_end + continuation.start(1)
    address_line = text[index_start:index_start + 601].partition("\n")[0]
    if len(address_line) > 600:
        return False
    return any(group[0].start == 0 and group[0].stop == result.end - index_start
               and group[0].fact.type == "индекс"
               for group in address_groups(address_line, signed.addresses(address_line)))


def _address_part(text, result, fields, sentences, signed, windows):
    """Resolve a neural guess against one local view of the printed address."""
    start, end = result.start, result.end
    line = text.rfind("\n", 0, start) + 1
    stop = text.find("\n", end)
    stop = len(text) if stop < 0 else stop
    value = text[start:end].rstrip(",")
    end = start + len(value)
    boundary = re.match(r"(?i)\s*(?:(д(?:ом\b|\.)|\d)|[,.]|$)", text[end:stop])
    prefix = text[line:start].rstrip()
    public_address = any(f.kind == "LOCATION" and not f.entity and f.start <= start and end <= f.end
                         for f in fields)
    location = any(f.kind == "LOCATION" and f.start <= start < f.end for f in fields)
    bank = stop < len(text) and not text[end:stop].strip() and any(
        f.kind == "ORGANIZATION" and f.entity == "BANK_ACCOUNT_RF" and line <= f.start <= start < f.end
        for f in fields)
    if bank:
        line, stop = start, stop + 1 + len(text[stop + 1:].partition("\n")[0])
    elif not prefix and line and any(f.kind == "LOCATION" and not f.entity and f.end <= line
                                    and re.fullmatch(r"\.?[ \t\r]*\n", text[f.end:line]) for f in fields):
        line = text.rfind("\n", 0, line - 1) + 1
        location = True
    elif not location and not (boundary and boundary[1]) and not re.search(
            r"(?i)\b(?:улица|ул\.|проспект|проезд|литера|лит\.)$", prefix
    ):
        city = value.rpartition(".")[-1].strip()
        if not city.isalpha() or not any("Geox" in p.tag for p in signed.morph.parse(city)):
            return False

    # A postposed street type or house can wrap onto the next physical line.
    if public_address and not bank and stop < len(text):
        following = text[stop + 1:line + 600].partition("\n")[0]
        if following.strip() and not HEADER.match(following.lstrip()):
            stop += 1 + len(following)
    if (line, stop) not in windows:
        view = text[line:stop].replace("\n", " ")
        if location and len(view.title()) == len(view):
            view = view.title()
        parts = list(signed.addresses(view))
        windows[line, stop] = view, parts, list(address_groups(view, parts))
    view, parts, groups = windows[line, stop]
    if bank:
        group = next(iter(groups), ())
        return (group and group[0].start == 0 and group[0].fact.type in {"край", "область", "республика"}
                and group[1].fact.type == "город" and group[1].start < len(value)
                and text[end:line + group[1].stop].strip() == group[1].fact.value
                and all("Geox" in p.tag for p in signed.morph.parse(group[1].fact.value)))
    if re.fullmatch(r"[А-ЯЁ]\.?", value) and not re.match(r"\w", text[end:stop]):
        return any(p.fact.type == "дом" and re.fullmatch(
            r"(?i)\s*,?\s*лит(?:\.|ера)\s*", text[line + p.stop:start]) for p in parts)
    if public_address and any(
            street.fact.type == "улица" and house.fact.type == "дом"
            and street.fact.value and view.startswith(street.fact.value, street.start)
            and line + street.start <= start < result.end <= line + street.start + len(street.fact.value) < line + street.stop
            for group in groups for street, house in zip(group, group[1:])):
        return True
    part = next((p for p in parts if line + p.start <= start and line + p.stop == end), None)
    if not part:
        return False
    group = next((g for g in groups if part in g), ())
    if part.fact.type in {"город", "посёлок"} and part.fact.value:
        city = part.fact.value
        parses = signed.morph.parse(city)
        # A declared address can identify a city missing the dictionary's Geox tag.
        if (group and boundary and part.fact.type == "город" and value == city
                and all(p.is_known and not p.tag.grammemes & {"Name", "Patr", "Surn"} for p in parses)
                and any(f.kind == "LOCATION" and not f.entity and f.start <= line + group[0].start
                        and line + group[-1].stop <= f.end and _declared_location(text, f) for f in fields)):
            return True
        if start == line + part.start or value.lstrip(". \t").casefold() == city.casefold():
            return all("Geox" in p.tag for p in parses) or (
                text[line + part.start:end] == "г." + city and any("Geox" in p.tag for p in parses)
                and not any("Surn" in p.tag for p in parses)
                and any(f.kind == "SENSITIVE" and f.entity == "BANK_ACCOUNT_RF"
                        and line <= f.start < f.end <= start
                        and any(s.start <= f.start and end <= s.stop for s in sentences) for f in fields))
    if not group or not boundary:
        return False
    if part.fact.type in {"улица", "проезд", "проспект"}:
        return any(p.fact.type == "дом" for p in group) or (
            part is group[-1] and part.fact.value == value
            and all(any("gent" in p.tag for p in signed.morph.parse(w)) for w in value.split()))
    parses = signed.morph.parse(value) if location and value.isalpha() else ()
    return location and (part.fact.type == value.lower() or (
        any("Geox" in p.tag for p in parses)
        and not any(p.tag.grammemes & {"Name", "Patr", "Surn"} for p in parses)))


def _declared_location(text, field):
    if field.declared:
        return True
    if field.header == field.start:  # an explicitly typed plain table cell
        return True
    return _starts_field(text, field.header, sentenize(text))


def _known_result(result):
    name = (result.recognition_metadata or {}).get(RecognizerResult.RECOGNIZER_NAME_KEY) or ""
    # app.py rebuilds Session.known_recognizers with these server-owned names;
    # its native entities are the short PER/ORG/ACC/... marker kinds.
    return result.entity_type in {"LITERAL", "LIT"} or name == "KnownSourceValues" or re.fullmatch(r"KnownSession[0-9]+", name) is not None


def _complete_name_spans(text, recognizers, ranges):
    # Reuse the loaded production grammar. Raw PERSON tuples do not identify
    # its branch; a shorter model interval is not proof of a complete name.
    grammar = next((r.full_names for r in recognizers
                    if r.name == "SlovnetRecognizer" and hasattr(r, "full_names")), None)
    if grammar is None:
        return []
    windows = []
    for start, end in sorted(ranges):
        # Complete physical lines around only affected candidates. Local facts
        # can conservatively protect metadata; clipping additionally requires
        # the same exact PERSON interval already present in the raw results.
        left = text.rfind("\n", 0, start) + 1
        left = text.rfind("\n", 0, max(0, left - 1)) + 1
        right = text.find("\n", end)
        right = len(text) if right < 0 else text.find("\n", right + 1)
        right = len(text) if right < 0 else right
        if windows and left <= windows[-1][1]:
            windows[-1] = (windows[-1][0], max(right, windows[-1][1]))
        else:
            windows.append((left, right))
    return [(start + m.start, start + m.stop) for start, end in windows for m in grammar(text[start:end])
            if m.fact.first and m.fact.last and m.fact.middle
            and not re.search(r"\n[ \t\r]*\n", text[start + m.start:start + m.stop])]


def _person_sentence_end(text, result, names, observed_people, sentences, nlp_artifacts):
    """A complete current fact plus native sentence/clause, or no change."""
    if nlp_artifacts is None:
        return result.end
    ends = [end for start, end in names if start == result.start and end < result.end and (start, end) in observed_people]
    for end in sorted(ends, reverse=True):
        if "\n" in text[result.start:end]:
            continue
        newline = text.find("\n", end, result.end)
        if newline < 0 or not re.fullmatch(r"[ \t\r]*[.!?]?[ \t\r]*", text[end:newline]):
            continue
        if any(start == result.start and end < stop for start, stop in names):
            continue
        following = newline + 1
        while following < len(text) and text[following] in " \t\r":
            following += 1
        sentence = next((s for s in sentences if s.start == following), None)
        if sentence is not None:
            tokens = [t for t in nlp_artifacts.tokens if following <= t.idx < sentence.stop and t.is_alpha]
            # A grammar can misread a greeting as surname. A next-line real
            # surname is not an independent verbal sentence, even if capitalized.
            if len(tokens) >= 2 and tokens[0].idx == following and tokens[0].pos_ == "VERB" and tokens[0].morph.get("VerbForm") == ["Fin"]:
                return end
        # Formal headings may share one coarse Razdel sentence with the body.
        # A leading finite->infinitive clause can prove this physical boundary
        # independently. Read the first actual tokens, not the first two verbs.
        line_end = text.find("\n", following)
        line_end = len(text) if line_end < 0 else line_end
        tokens = [t for t in nlp_artifacts.tokens if following <= t.idx < line_end and not t.is_space]
        if len(tokens) >= 2:
            finite, infinitive = tokens[:2]
            if (finite.idx == following and finite.pos_ == "VERB" and finite.morph.get("VerbForm") == ["Fin"]
                    and infinitive.pos_ == "VERB" and infinitive.morph.get("VerbForm") == ["Inf"]
                    and infinitive.idx + len(infinitive) <= line_end
                    and re.fullmatch(r"[ \t]+", text[finite.idx + len(finite):infinitive.idx])):
                return end
    return result.end


def _preserve_declared_people(results, names, observed_people, cells, text, morph):
    """Preserve an explicit full name and the residual native PERSON coverage."""
    complete = set(names) & observed_people
    declared = sorted({(r.start, r.end) for r in results if r.entity_type == "PERSON"
                       and not _known_result(r) and (r.start, r.end) in complete
                       and (r.recognition_metadata or {}).get(RecognizerResult.RECOGNIZER_NAME_KEY)
                       in {"EntrepreneurPerson", "SignedFieldRecognizer"}})
    if any(end > start for (_, end), (start, _) in zip(declared, declared[1:])):
        declared = []

    # Only subtract names that survived all earlier field and context checks.
    lists = {}
    if cells:
        confirmed = {(r.start, r.end) for r in results if
                     (r.entity_type == "PER" and _known_result(r)) or
                     (r.entity_type == "PERSON" and ((r.start, r.end) in complete
                         or (r.recognition_metadata or {}).get("name_pair")))}
        ordered = sorted(confirmed, key=lambda span: (span[0], -span[1]))
        for left, right in cells:
            parts = []
            for a, b in ordered:
                if not left <= a < b <= right or (parts and b <= parts[-1][1]):
                    continue  # A pair inside a full name is not a second person.
                if parts and a <= parts[-1][1]:
                    break
                parts.append((a, b))
            else:
                if len(parts) >= 2:
                    lists[left, right] = parts
    # A signed wrapper can still cover two native signatures. Reuse the
    # decoder's split grammar and require that every part survived exactly.
    native = {(r.start, r.end) for r in results if r.entity_type == "PERSON"
              and (r.recognition_metadata or {}).get(RecognizerResult.RECOGNIZER_NAME_KEY) == "SlovnetRecognizer"}
    if len(native) >= 2:
        for result in results:
            owner = (result.recognition_metadata or {}).get(RecognizerResult.RECOGNIZER_NAME_KEY)
            if result.entity_type != "PERSON" or owner != "SignedFieldRecognizer":
                continue
            # Signed field bounds may trim only the final initial's dot.
            limit = result.end + (text[result.end:result.end + 1] == ".")
            covered = [(a, b) for a, b in native if result.start <= a and b <= limit]
            if len(covered) < 2:
                continue
            start = min(a for a, _ in covered)
            end = max(b for _, b in covered)
            parts = [(a, b) for _, a, b, _ in split_signatures(("PER", start, end, result.score), text)]
            if len(parts) >= 2 and all(part in native for part in parts):
                lists[result.start, result.end] = parts
    if not declared and not lists:
        return results

    separated = []
    for result in results:
        owner = (result.recognition_metadata or {}).get(RecognizerResult.RECOGNIZER_NAME_KEY)
        cell = next((parts for (left, right), parts in lists.items()
                     if left <= result.start and result.end <= right), None)
        anchors = cell or declared
        if (not anchors or result.entity_type != "PERSON" or (result.start, result.end) in anchors
                or _known_result(result) or (owner not in {"SpacyRecognizer", "SlovnetRecognizer"}
                                             and not (cell and owner == "SignedFieldRecognizer"))):
            separated.append(result)
            continue
        start = result.start
        for left, right in [*anchors, (result.end, result.end)]:
            if right <= start:
                continue
            end = min(left, result.end)
            if start < end:
                if cell:
                    # Keep separators outside the private residual. An unknown
                    # name or initial must still be covered in its own right.
                    between = cell[0][1] <= start and end <= cell[-1][0]
                    rest = [t for t in tokenize(text[start:end]) if any(c.isalnum() for c in t.text)
                            and not (between and morph is not None and t.text.isalpha() and t.text.islower()
                                     and morph.parse(t.text)[0].tag.POS == "CONJ")]
                    if rest:
                        end = start + rest[-1].stop
                        start += rest[0].start
                    else:
                        start = end
                if start < end:
                    fragment = copy(result)
                    fragment.start, fragment.end = start, end
                    separated.append(fragment)
            if right >= result.end:
                break
            start = right
    return separated


class SignedFieldRecognizer(EntityRecognizer):
    """Complete explicitly typed source values, without identity inference."""

    def __init__(self, morph=None):
        self.morph = morph
        super().__init__(supported_entities=["PERSON", "ORGANIZATION", "ADDRESS", *[entity for entity, _ in SENSITIVE_TYPES]], supported_language="ru")

    def load(self):
        from natasha import AddrExtractor

        self.addresses = AddrExtractor(self.morph) if self.morph is not None else None

    def analyze(self, text, entities, nlp_artifacts=None):
        results = []
        # PDF extraction can split the separators across lines. Validate the
        # joined token with the registry's syntax and retain the original span.
        if "EMAIL_ADDRESS" in entities and "@" in text:
            for token in re.finditer(r"(?<!\S)[^\s@]+\s*@\s*[\w-]+(?:\s*\.\s*[\w-]+)+", text):
                value = token.group()
                compact = "".join(value.split())
                if len(compact) == len(value):
                    continue
                # A sentence or section number may follow a complete domain.
                # Keep a wrapped extension when the native host grammar confirms it.
                first_dot = value.index(".", value.index("@"))
                for stop in reversed(list(re.finditer(r"\.\s+", value))):
                    if stop.start() <= first_dot:
                        break
                    domain = compact.rsplit("@", 1)[1]
                    if any(re.fullmatch(p.regex, domain) for p in UrlRecognizer.PATTERNS):
                        break
                    value = value[:stop.start()].rstrip()
                    compact = "".join(value.split())
                for pattern in EmailRecognizer.PATTERNS:
                    if match := re.search(pattern.regex, compact):
                        end = token.start() + len(value) - (len(compact) - match.end())
                        results.append(RecognizerResult("EMAIL_ADDRESS", token.start() + match.start(), end, 0.8))
        for field in source_fields(text, self.morph, nlp_artifacts=nlp_artifacts):
            value = text[field.start:field.end]
            # Ordinary location fields still establish source boundaries.
            # Only an explicit personal address supplies an ADDRESS entity.
            entity = field.entity if field.kind in {"SENSITIVE", "LOCATION"} else field.kind
            if entity not in self.supported_entities or entity not in entities or not any(c.isalnum() for c in value):
                continue
            if field.kind not in {"SENSITIVE", "LOCATION"} and not any(c.isalpha() for c in value):
                continue
            # Labels such as "Контакт" can also contain phone/email only.
            if field.kind == "PERSON":
                # Keep the signed fallback for a punctuated list in a table cell.
                names = re.sub(r"[,;!?]", " ", value) if field.header == field.start else value
                if not re.fullmatch(r"[А-ЯЁа-яё][А-ЯЁа-яё .\-]+", names):
                    continue
            results.append(RecognizerResult(entity, field.start, field.end, 0.8))
        return results

    def enhance_using_context(self, text, raw_recognizer_results, other_raw_recognizer_results, nlp_artifacts, context=None):
        # A decoded immediate JSON key declares the same bounded value as a
        # plaintext/table heading. Native per-recognizer context runs even when
        # analyze() found nothing: new OCR/invalid values need no prior mapping.
        if context and len(context) == 1 and any(c.isalnum() for c in text):
            kind = _kind(context[0].strip())
            declared_entity = _field_entity(context[0].strip())
            entity = declared_entity if kind in {"SENSITIVE", "LOCATION"} else kind
            if kind != "SENSITIVE" and entity != "ADDRESS" and context[0].strip().casefold() not in _CONTEXT_FIELDS:
                return raw_recognizer_results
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
    """One source-local owner for fields, NER boundaries and exact repeats."""

    def __init__(self):
        super().__init__(0, 0, 0, 0)

    def enhance_using_context(self, text, raw_results, nlp_artifacts, recognizers, context=None):
        signed = next((r for r in recognizers if r.name == "SignedFieldRecognizer"), None)
        morph = signed.morph if signed is not None else None
        fields = source_fields(text, morph, nlp_artifacts=nlp_artifacts)
        neural = {"SpacyRecognizer", "SlovnetRecognizer"}
        private_bounds = [(f.start, f.end) for f in fields if f.kind in {"PERSON", "ORGANIZATION", "LOCATION", "SENSITIVE"}]
        private_bounds.extend((m.start(), m.end()) for m in QUOTED_COMPANY.finditer(text))
        private_bounds.extend((r.start, r.end) for r in raw_results if _known_result(r) or
            (r.recognition_metadata or {}).get(RecognizerResult.RECOGNIZER_NAME_KEY) not in neural)
        titles = list(_public_titles(text, fields, morph)) if getattr(nlp_artifacts, "tokens", None) else []
        public = _public_business_fields(text, nlp_artifacts, private_bounds, morph)
        if getattr(nlp_artifacts, "tokens", None):
            public.extend(_declared_titles(text, morph))
        known = {id(r) for r in raw_results if _known_result(r)}
        fields.extend(public)
        metadata = [f for f in fields if f.kind in METADATA_KINDS]

        def role_field(field):
            return field.kind == "ROLE_CONTEXT" or (field.kind == "METADATA" and
                re.fullmatch(PARTY_ROLE, text[field.start:field.end], re.I))

        def public_span(result):
            eligible = [f for f in metadata
                        if not (f.kind == "DOCUMENT_HEADER" and result.entity_type == "PERSON")
                        and not (f.kind == "ROLE_CONTEXT" and result.entity_type == "ORGANIZATION")]
            # Neural spans may fuse adjacent declared roles. Suppress only a
            # whole span whose non-whitespace characters are already public.
            return bool(eligible) and all(c.isspace() or any(f.start <= index < f.end for f in eligible)
                for index, c in enumerate(text[result.start:result.end], result.start))

        affected = [(r.start, r.end) for r in raw_results if id(r) not in known
                    and (r.recognition_metadata or {}).get(RecognizerResult.RECOGNIZER_NAME_KEY) in {"SpacyRecognizer", "SlovnetRecognizer"}
                    and ((r.entity_type == "PERSON" and "\n" in text[r.start:r.end])
                         or any(f.start <= r.start and r.end <= f.end for f in metadata)
                         or public_span(r)
                         or (r.entity_type in {"PERSON", "LOCATION"} and any(
                             role_field(f) and f.start <= r.start < f.end < r.end for f in metadata)))]
        observed_people = {(r.start, r.end) for r in raw_results if r.entity_type == "PERSON" and id(r) not in known
                           and (r.recognition_metadata or {}).get(RecognizerResult.RECOGNIZER_NAME_KEY) in {"SpacyRecognizer", "SlovnetRecognizer"}}
        cells = [(f.start, f.end) for f in fields if f.kind == "PERSON" and f.header == f.start]
        affected.extend(cells)
        names = _complete_name_spans(text, recognizers, affected) if affected else []
        protected = [*private_bounds, *names]
        sentences = list(sentenize(text))
        bounded = []
        accounts = set()
        address_windows = {}
        for result in raw_results:
            owner = (result.recognition_metadata or {}).get(RecognizerResult.RECOGNIZER_NAME_KEY)
            # Resolve nested guesses before clipping. A title never cancels
            # known values, signed people or a span crossing into a signer.
            if (result.entity_type == "PERSON" and owner in neural and id(result) not in known
                    and any(a <= result.start and result.end <= b for a, b in titles)
                    and not any(f.kind == "PERSON" and f.start < result.end and result.start < f.end
                                for f in fields)):
                continue
            for field in fields:
                if (field.kind in METADATA_KINDS or field.kind in {"PHONE_ID", "AMOUNT"}
                        or field.entity == "AMOUNT" or id(result) in known):
                    continue
                # A lowercase owner can itself be a native person/company.
                # Account context must not turn that supplied private span
                # into public caption text. Crossing spans keep normal bounds.
                if (field.kind == "BANK_CONTEXT" and result.entity_type in {"PERSON", "ORGANIZATION"}
                        and field.header < result.start < result.end <= field.start):
                    continue
                # A typed plain-table cell owns its value, not the following
                # delimiter or column. Use these existing source coordinates.
                if field.kind != "HEADER" and field.header == field.start and field.start <= result.start < field.end:
                    result.end = min(result.end, field.end)
                if field.kind == "ORGANIZATION" and field.declared and field.start <= result.start < field.end:
                    result.end = min(result.end, field.end)
                if field.header <= result.start < field.start:
                    if result.end <= field.start:
                        result.end = result.start
                    else:
                        result.start = field.start
                if result.start < field.header < result.end:
                    result.end = len(text[:field.header].rstrip())
                    break
            if result.end > result.start:
                if result.entity_type in {"PERSON", "LOCATION"} and id(result) not in known and owner in {"SpacyRecognizer", "SlovnetRecognizer"}:
                    for field in metadata:
                        if not (role_field(field) and field.start <= result.start < field.end < result.end):
                            continue
                        # The role can be fused with the following surname.
                        # Clip only to an independently observed complete native
                        # name which covers the entire remaining private span.
                        starts = [start for start, end in names if (start, end) in observed_people
                                  and field.end <= start < result.end <= end
                                  and not text[field.end:start].strip()]
                        if starts and not any(a < field.end and result.start < b for a, b in protected):
                            result.start = min(starts)
                            break
                # Let Natasha read the address after clipping the next label.
                # Never reinterpret a signed person or private address.
                if (result.entity_type == "PERSON" and owner in neural and id(result) not in known
                        and signed is not None and signed.addresses
                        and not any((f.kind == "PERSON" or f.entity == "ADDRESS")
                                    and f.start < result.end and result.start < f.end for f in fields)):
                    if _address_part(text, result, fields, sentences, signed, address_windows):
                        continue
                if (result.entity_type == "PERSON" and id(result) not in known
                        and owner in {"SpacyRecognizer", "SlovnetRecognizer"}
                        and "\n" in text[result.start:result.end]):
                    result.end = _person_sentence_end(text, result, names, observed_people, sentences, nlp_artifacts)
                if result.entity_type == "BANK_ACCOUNT_RF" and owner == "SignedFieldRecognizer":
                    accounts.add(text[result.start:result.end])
                bounded.append(result)
        raw_results = bounded
        results = []
        # An adjacent NER name can be a signatory of a company. Only an
        # explicit declaration supplies personal context for a corporate ID.
        people = [r for r in raw_results if r.entity_type == "PERSON" and
                  (r.recognition_metadata or {}).get(RecognizerResult.RECOGNIZER_NAME_KEY)
                  in {"EntrepreneurPerson", "SignedFieldRecognizer"}]
        emails = {i for r in raw_results if r.entity_type == "EMAIL_ADDRESS" for i in range(r.start, r.end)}
        for result in raw_results:
            # Known values are exact accepted source literals. All field bounds,
            # header/business policy and decoded numeric context are inapplicable
            # to them, including short ACC/PER/ORG results from the actual API.
            if _known_result(result):
                results.append(result)
                continue
            owner = (result.recognition_metadata or {}).get(RecognizerResult.RECOGNIZER_NAME_KEY)
            if any(f.kind == "HEADER" and f.start <= result.start and result.end <= f.end for f in fields):
                continue
            if result.entity_type == "PERSON" and owner in {"SpacyRecognizer", "SlovnetRecognizer"} and public_span(result) and not any(start < result.end and result.start < end for start, end in protected):
                continue
            if result.entity_type in {"ORGANIZATION", "LOCATION"}:
                continue
            if result.entity_type == "ADDRESS" and owner == "SignedFieldRecognizer":
                meaningful = {i for i in range(result.start, result.end) if text[i].isalnum()}
                if meaningful and meaningful <= emails:
                    continue
                # Razdel can interpret a terminal building letter as an
                # initial. The existing native morphology can confirm a new
                # verbal sentence without rebuilding address-part recognition.
                if morph is not None:
                    value = text[result.start:result.end]
                    # Parse only the already confirmed inline personal address.
                    # A ready address part followed by a verbal clause supplies
                    # an endpoint; unrecognized address tails keep their bounds.
                    if "," in value and any(
                            f.kind == "LOCATION" and f.header < f.start == result.start and result.end <= f.end
                            for f in fields):
                        part_end = max((part.stop for part in signed.addresses(value)), default=0)
                        clause = re.match(r"[ \t]*,[ \t]*(?P<next>[^\W\d_]+)\b", value[part_end:]) if part_end else None
                        if clause and morph.parse(clause.group("next"))[0].tag.POS in {"VERB", "INFN"}:
                            result.end = result.start + part_end
                    for stop in re.finditer(r"\b[А-ЯЁA-Z]\.[ \t]+(?P<next>[А-ЯЁA-Z][а-яёa-z]{2,})", text[result.start:result.end]):
                        if morph.parse(stop.group("next"))[0].tag.POS in {"VERB", "INFN"}:
                            result.end = result.start + stop.start() + 2
                            break
            if result.entity_type in {"KPP_RU", "BIK_RU"}:
                continue
            # A complete native value ends before a separate numeric line
            # or a printed field separator. Keep unvalidated OCR tails intact.
            if owner == "SignedFieldRecognizer" and result.entity_type in {"PHONE_RF", "INN_RU", "EMAIL_ADDRESS"}:
                for candidate in raw_results:
                    if (candidate.entity_type != result.entity_type or candidate.start != result.start
                            or candidate.end >= result.end):
                        continue
                    native = (candidate.recognition_metadata or {}).get(RecognizerResult.RECOGNIZER_NAME_KEY)
                    tail = text[candidate.end:result.end]
                    if ((native == PhoneRecognizer.__name__ and re.fullmatch(r"\s*\n\s*\d+\s*", tail))
                            or (native == EmailRecognizer.__name__ and re.fullmatch(r"\s+\W+", tail))
                            or (native == InnRecognizer.__name__ and
                                (re.fullmatch(r"\W+", tail) or REGISTRATION_DATE.fullmatch(tail)
                                 or _corporate_inn_address_boundary(text, result, candidate.end, fields, signed)))):
                        result.end = candidate.end
                        break
            # A checksum-validated registration number ends before its separate
            # dated annotation. Require a single date-like token after "от".
            if owner == "SignedFieldRecognizer" and result.entity_type in {"OGRN", "OGRNIP"}:
                for candidate in raw_results:
                    if candidate.start != result.start or candidate.end >= result.end:
                        continue
                    tail = text[candidate.end:result.end]
                    if tail != ")" and not REGISTRATION_DATE.fullmatch(tail):
                        continue
                    native_owner = (candidate.recognition_metadata or {}).get(RecognizerResult.RECOGNIZER_NAME_KEY)
                    number = text[candidate.start:candidate.end]
                    if ((native_owner == OgrnRecognizer.__name__ and candidate.entity_type == "OGRN"
                         and re.fullmatch(r"[0-9]{13}", number) and ogrn(number))
                            or (native_owner == OgrnipRecognizer.__name__ and candidate.entity_type == "OGRNIP"
                                and re.fullmatch(r"[0-9]{15}", number) and ogrnip(number))):
                        result.end = candidate.end
                        break
            # Native checksum validators establish the intrinsic corporate
            # type for clean IDs. A personal declaration still owns its
            # printed value, even when a truncated/OCR value passes a checksum.
            value = text[result.start:result.end]
            baseline_phone = (result.entity_type == "PHONE_RF" and owner == PhoneRecognizer.__name__
                              and result.score == PhoneRecognizer.SCORE)
            valid_inn = ((result.entity_type == "INN_RU" or baseline_phone)
                         and re.fullmatch(r"[0-9]{10}", value) and inn10(value))
            # The signed INN owns this exact span, including personal declarations.
            if baseline_phone and valid_inn and any(
                    f.entity == "INN_RU" and f.start == result.start and f.end == result.end for f in fields):
                continue
            corporate_id = ((result.entity_type == "INN_RU" and valid_inn)
                            or (result.entity_type == "OGRN" and re.fullmatch(r"[0-9]{13}", value) and ogrn(value)))
            if corporate_id and not (
                    (context and len(context) == 1 and PERSONAL_ID_CAPTION.search(context[0]))
                    or any(f.entity == result.entity_type and f.start <= result.start and result.end <= f.end
                           and (f.header == f.start
                                or PERSONAL_ID_CAPTION.search(text[f.header:f.start])
                                or re.search(r"\b(?:личный|персональный)[ \t]+$", text[:f.header], re.I)
                                or any(p.end <= f.header and re.fullmatch(r"[ \t]*,?[ \t]*", text[p.end:f.header])
                                       for p in people))
                           for f in fields)):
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
            if context and len(context) == 1 and _kind(context[0].strip()) == "BUSINESS" and result.entity_type not in {"PERSON", "ORGANIZATION", "LOCATION", "ADDRESS", "PER", "ORG", "LOC", "ADR", "LITERAL", "LIT"} and text.strip() and re.fullmatch(IDENTIFIER, text.strip()) and any(c.isdecimal() for c in text):
                continue
            # This weaker identifier role changes only the native parser's
            # baseline phone candidate. It never clips or excludes RF/NER,
            # signed contact results or previously issued known literals.
            if baseline_phone:
                if any(f.kind == "PHONE_ID" and f.start <= result.start and result.end <= f.end for f in fields):
                    continue
                # Session owns plain repeats. A baseline guess must not give
                # an exact signed account a second type on its way to Session.
                if (text[result.start:result.end] in accounts
                        and not any(f.kind == "SENSITIVE" and f.start <= result.start and result.end <= f.end for f in fields)
                        and not any(id(r) in known and r.start <= result.start and result.end <= r.end for r in raw_results)):
                    result.entity_type = "BANK_ACCOUNT_RF"
            # Apply the existing whole-value exclusion to the final bounded
            # result. Never subtract arbitrary business fragments from a name.
            if any(f.kind == "BUSINESS" and f.entity != "AMOUNT"
                   and f.start <= result.start and result.end <= f.end for f in fields):
                continue
            if result.end > result.start:
                results.append(result)
        results = _preserve_declared_people(results, names, observed_people, cells, text, morph)
        # When two validators tie on the very same number, use the
        # printed field type. Never drop a known value or a partial overlap.
        signed_types = {(f.start, f.end): f.entity for f in fields if f.kind == "SENSITIVE"}
        declared = {(r.start, r.end, r.score) for r in results
                    if signed_types.get((r.start, r.end)) == r.entity_type}
        results = [r for r in results if id(r) in known or (r.start, r.end, r.score) not in declared
                   or signed_types[r.start, r.end] == r.entity_type]
        # Retain exact occurrences of newly confirmed personal addresses
        # with the same existing literal recognizer used by Session.
        occupied = {(r.start, r.end, r.entity_type) for r in results}
        addresses = [text[r.start:r.end] for r in results if r.entity_type == "ADDRESS"]
        if addresses:
            repeated = known_value_recognizer("ADDRESS", addresses).analyze(text, ["ADDRESS"], nlp_artifacts)
            for result in repeated:
                if (result.start, result.end, result.entity_type) not in occupied:
                    result.recognition_metadata = {RecognizerResult.RECOGNIZER_NAME_KEY: "KnownSourceValues"}
                    results.append(result)
        # Expand confirmed personal role forms as before; corporate names and
        # their aliases no longer seed the replacement vocabulary.
        confirmed_roles = [r for r in results if r.entity_type in {"PERSON", "PER"}
                           and (id(r) in known or (r.recognition_metadata or {}).get(
                               RecognizerResult.RECOGNIZER_NAME_KEY) == "SignedFieldRecognizer")]
        for expression in PARTY_ROLES:
            for entity in {"PERSON", "PER"}:
                source_values = [text[r.start:r.end].strip() for r in confirmed_roles
                                 if r.entity_type == entity and re.fullmatch(expression, text[r.start:r.end].strip(), re.I)]
                forms = {expression.upper() if value.isupper() else
                         expression[0].upper() + expression[1:] if value[0].isupper() else expression
                         for value in source_values}
                if not forms:
                    continue
                repeated = PatternRecognizer(name="KnownSourceValues", supported_entity=entity, supported_language="ru",
                    patterns=[Pattern("private source party forms", rf"(?<![\w-]){form}(?![\w-])", 1.0) for form in sorted(forms)],
                    global_regex_flags=0).analyze(text, [entity], nlp_artifacts)
                for result in repeated:
                    if (result.start, result.end, entity) not in occupied:
                        result.recognition_metadata = {RecognizerResult.RECOGNIZER_NAME_KEY: "KnownSourceValues"}
                        results.append(result)
        private_parties = (
            (r.start, r.end) for r in results if r.entity_type in PRIVATE_COLUMN_IDENTIFIERS
            or (r.entity_type == "INN_RU" and re.fullmatch(r"[0-9]{12}", text[r.start:r.end])
                and inn12(text[r.start:r.end]))
        )
        phone_predecessors = {(f.start, f.end): f.phone_list_predecessor for f in fields
                              if f.phone_list_predecessor is not None}
        public_phones = set()
        for directive, start, end in dict.fromkeys(
                _public_occurrences(text, fields, context, private_party_spans=private_parties)):
            if directive == "PUBLIC_PHONE_RF":
                predecessor = phone_predecessors.get((start, end))
                if predecessor is not None and predecessor not in public_phones:
                    continue
            compatible = PUBLIC_OCCURRENCE_TYPES[directive]
            # Keep ordinary private results for callers that have not opted
            # into occurrence directives. The HTTP boundary owns projection.
            if any(r.start < end and start < r.end and not (
                    start <= r.start and r.end <= end and r.entity_type in compatible
                    and (directive != "PUBLIC_AMOUNT" or _known_result(r))) for r in results):
                continue
            results.append(RecognizerResult(directive, start, end, 1.0))
            if directive == "PUBLIC_PHONE_RF":
                public_phones.add((start, end))
        return results

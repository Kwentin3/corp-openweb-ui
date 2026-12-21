"""Explicit fields and source-anchored organization repeats, source coordinates.

This is deliberately not a document parser: no quoting, merged cells, HTML,
layout recovery or participant identity inference. A decoded JSON leaf has only
its own field context; document-derived candidates never cross source items.
"""

from dataclasses import dataclass
import csv
import re

from razdel import sentenize, tokenize

from presidio_analyzer import EntityRecognizer, Pattern, PatternRecognizer, RecognizerResult
from presidio_analyzer.context_aware_enhancers import ContextAwareEnhancer
from presidio_analyzer.predefined_recognizers import PhoneRecognizer


ORG = r"(?:организация|компания|поставщик|покупатель|заказчик|банк|клиент|подрядчик|исполнитель|продавец|плательщик|отправитель|получатель|перевозчик)(?:[ \t]+(?:покупателя|поставщика|получателя|отправителя))?"
PERSON = r"(?:представитель|заявитель|менеджер|секретарь|контакт(?:ное лицо)?)(?:[ \t]+(?:покупателя|продавца|поставщика|получателя))?"
ADDRESS = r"(?:(?:(?:почтовый|юридический|фактический|новый|старый)\s+)?адрес(?:[ \t]+[а-яё]+){0,6}|место[ \t]+разгрузки)"
DOCUMENT = r"(?:запрос|авансовый[ \t]+отч[её]т)"
BUSINESS = rf"(?:(?:номер|код)\s+(?:заказа|партии|детали|комплекта|каталога|проекта|ошибки|операции)|маршрутная\s+карта|заказ|партия|протокол|задача|заявка|маршрут|спецификация|артикул|сч[её]т[ \t]+на[ \t]+оплату|{DOCUMENT})"
# An ambiguous account/invoice heading supplies context only: it must never
# declare an arbitrary short or OCR value to be a bank account by itself.
BANK_CONTEXT = r"сч[её]т"


def _rf_label(token):
    """Equivalent printed RF heading, never a transformation of source values."""
    equivalents = {"А": "АA", "К": "КK", "Н": "НH", "О": "ОO0",
                   "Р": "РP", "С": "СC", "Т": "ТT"}
    return r"[ \t]*".join("[" + equivalents[letter] + "]" if letter in equivalents
                         else re.escape(letter) for letter in token.upper())


PERSONAL_ACCOUNT_SHORT = _rf_label("л/с")
PERSONAL_ACCOUNT_HEADING = rf"(?:{PERSONAL_ACCOUNT_SHORT}|лицевой[ \t]+сч[её]т)"


SENSITIVE_TYPES = (
    ("INN_RU", _rf_label("ИНН")), ("KPP_RU", _rf_label("КПП")), ("BIK_RU", _rf_label("БИК")),
    ("OGRNIP", _rf_label("ОГРНИП")), ("OGRN", _rf_label("ОГРН")), ("SNILS", _rf_label("СНИЛС")),
    ("PASSPORT_RF", rf"(?:{_rf_label('паспорт')}(?:а|у|ом|е)?|серия[ \t]+паспорта)"),
    ("BANK_ACCOUNT_RF", rf"(?:{_rf_label('р/с')}|{_rf_label('к/с')}|{PERSONAL_ACCOUNT_HEADING}|(?:расч[её]тный|корреспондентский|банковский)[ \t]+сч[её]т|сч[её]т[ \t]+для[ \t]+перечисления)"),
    ("CREDIT_CARD", r"(?:карта|номер[ \t]+(?:банковской[ \t]+)?карты)"),
    ("PHONE_RF", r"(?:телефон|тел\.)"),
    ("EMAIL_ADDRESS", r"(?:(?:эл\.?[ \t]*)?почта|e-?mail)"),
)
SENSITIVE = r"(?:" + "|".join(head for _, head in SENSITIVE_TYPES) + r")(?:[ \t]+[а-яёa-z]+){0,4}"
# A caption extension uses exactly the existing email head, not its optional
# free-form qualifiers. Its next source coordinate is a ready native email.
EMAIL_CAPTION = re.compile(r"(?:" + next(head for entity, head in SENSITIVE_TYPES
    if entity == "EMAIL_ADDRESS") + r")(?:[ \t]*:[ \t]*|[ \t]+)", re.I)
ADDRESS_INTRODUCER = r"(?:по[ \t]+адресу|адрес(?=[ \t]+[0-9]))"
CITY = r"(?:город|city)"
# A typed line can omit the colon before an abbreviated, quoted company.
# The source heading supplies its meaning; no legal-form/name catalogue is used.
COMPANY_SLOT = re.compile(rf'^[ \t]*(?P<label>(?i:{ORG}))[ \t]+(?=[А-ЯЁA-Z]{{2,}}[ \t]*[«"])')
# A legal form plus paired source quotes is a declaration, unlike a bare NER
# proper name. This lists legal forms, never company names or participant roles.
LEGAL_FORM = r"(?:ООО|АО|ПАО|ОАО|ЗАО)"
QUOTED_COMPANY = re.compile(rf'(?<!\w){LEGAL_FORM}[ \t]+(?:«(?P<guillemet>[^«»\n]+)»|"(?P<quoted>[^"\n]+)")')
SENSITIVE_NUMBER = re.compile(rf"(?i)(?<!\w)(?!(?:{PERSONAL_ACCOUNT_SHORT})(?!\w))(?P<label>{SENSITIVE}|{BANK_CONTEXT})[ \t]+(?=[+0-9ОоOoІіIlLЗз])")
# Compact printed fields have a line-start caption and a digit-start value.
# Do not treat underscores in inline identifiers as general field separators.
SIGNED_COMPACT_HEADER = re.compile(
    rf"(?i)^[ \t]*(?P<label>{SENSITIVE})"
    r"(?P<sep>[ \t]*_[ \t]*|[ \t]*\([^\W\d_]+(?:[ \t]+[^\W\d_]+)*\)[ \t]+|[ \t]+)(?=[0-9])"
)
# A qualified account caption supplies only the existing native bank context,
# not permission to declare arbitrary numeric/OCR values as a bank account.
# The caption is bounded by its physical line/colon and native sentence below;
# its words never declare a private value or replace an observed person/company.
BANK_SLOT = re.compile(rf"(?i)(?<!\w)(?P<label>{BANK_CONTEXT})(?!\w)[ \t]+[^:\r\n;!?]+:[ \t]*")
# A printed number sign is internal grouping only when followed by another
# numeric/OCR group; it never consumes a word or repairs source characters.
RAW_NUMBER = re.compile(r"[+0-9ОоOoІіIlLЗз]+(?:[ \t\r\n()/№.-]+[0-9ОоOoІіIlLЗз]+)*")
PASSPORT_PART = re.compile(r"(?i)(?:серия|номер)(?!\w)[ \t]*(?:[:№][ \t]*)?")
NEXT_VALUE_HEADER = re.compile(r"[^\W\d_]+(?:[ \t]+[^\W\d_]+){0,4}[ \t]*:")
SEPARATOR = r"[:№—–]"
HEADER = re.compile(rf"(?i)(?<!\w)(?P<label>{ADDRESS}|{CITY}|{ORG}|{PERSON}|{BUSINESS}|{SENSITIVE}|{BANK_CONTEXT})(?!\w)[ \t]*(?P<sep>{SEPARATOR})[ \t]*")
BUSINESS_HEADER = re.compile(rf"(?i)(?<!\w)(?P<label>{BUSINESS})(?!\w)[ \t]+(?:{SEPARATOR}[ \t]*)?")
STANDALONE = re.compile(rf"(?i)^[ \t]*(?P<label>{ADDRESS}|{CITY}|{ORG}|{PERSON}|{SENSITIVE}|{BANK_CONTEXT})[ \t]*{SEPARATOR}?[ \t]*$")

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
DOCUMENT_LINE = re.compile(rf"^[ \t]*(?!{LEGAL_FORM}(?!\w))[А-ЯЁA-Z][А-ЯЁA-Z \t-]{{1,79}}[ \t]+№[ \t]*(?P<id>{IDENTIFIER})(?!\w)")
# A complete typed party form is public without inferring any arbitrary title.
PARTY_DOCUMENT_LINE = re.compile(rf"(?i)^[ \t]*(?:{DOCUMENT}|анкета)[ \t]+{PARTY_ROLE}[ \t]+№[ \t]*(?P<id>{IDENTIFIER})[ \t]*$")
DOCUMENT_DATE = r"[0-9]{2}\.[0-9]{2}\.[0-9]{4}(?!\w)"
METADATA_KINDS = {"METADATA", "DOCUMENT_HEADER", "BUSINESS_ID", "ROLE_CONTEXT"}
ORG_ALIAS_CLAUSE = re.compile(r'[ \t]+(?:использует[ \t]+сокращение|[—–-][ \t]+сокращение|обозначается[ \t]+как)[ \t]+(?:«(?P<guillemet>[^«»\n]+)»|"(?P<quoted>[^"\n]+)"|(?P<plain>[^\W\d_]+(?:-[^\W\d_]+)*))(?=[ \t]*(?:[,;!?)]|\.(?!\w)|$))', re.I)


def configure_public_business_spans(nlp):
    """Native, non-destructive business conventions on the already loaded Doc.

    These are document types, internal departments and relational party roles,
    never participant names. SpanRuler leaves doc.ents intact: the existing
    source-field owner applies the same private-value protections below.
    """
    ruler = nlp.add_pipe("span_ruler", name="public_business", config={
        "spans_key": "public_business", "annotate_ents": False, "validate": True,
    })
    role = {"LOWER": {"REGEX": rf"^{PARTY_ROLE}$"}}
    patterns = [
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


@dataclass(frozen=True)
class Field:
    kind: str
    start: int
    end: int
    header: int
    entity: str | None = None
    # A source address slot or complete legal/quoted company owns full bounds.
    declared: bool = False


def _public_business_fields(text, nlp_artifacts, private_bounds=()):
    doc = getattr(nlp_artifacts, "tokens", None)
    if not hasattr(doc, "spans"):
        return []
    fields = []
    declared = []
    for span in doc.spans.get("public_business", ()):
        if span.label_ == "ROLE_CONTEXT" or (span.label_ == "DOCUMENT_HEADER"
                and not text[:span.start_char].strip() and "\n" not in span.text):
            fields.append(Field(span.label_, span.start_char, span.end_char, span.start_char))
        if (span.label_ == "DOCUMENT_REFERENCE" and "\n" not in span.text
                and _starts_field(text, span.start_char, sentenize(text), line_start=False)):
            fields.append(Field("DOCUMENT_HEADER", span.start_char,
                                span[-2].idx + len(span[-2]), span.start_char))
        for index in {"PARTY_PREDICATE": (0,), "PARTY_TRANSFER": (0, -1), "PARTY_DEFINITION": (-1,)}.get(span.label_, ()):
            token = span[index]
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
    "city": ("LOCATION", None),
    "город": ("LOCATION", None),
}


# Field concepts, never full document captions, participant names or values.
_CONCEPTS = {
    **{key: role for key, role in _CONTEXT_FIELDS.items() if "_" not in key},
    "account": ("BANK_CONTEXT", "BANK_ACCOUNT_RF"),
    **{word: ("IDENTIFIER", None) for word in ("код", "номер", "марка", "маркировка", "серия", "артикул", "code", "number")},
    **{word: ("PRODUCT", None) for word in ("товарный", "инвентарный", "каталожный", "товар", "изделие", "product")},
    **{word: ("DOCUMENT", None) for word in ("форма", "документ", "акт", "договор", "накладная", "запрос", "отчёт", "приложение")},
    **{word: ("DOCUMENT_ACTION", None) for word in ("допуск", "регистрация", "приёмка")},
}


def _field_role(label):
    if label.casefold() in _CONTEXT_FIELDS:
        return _CONTEXT_FIELDS[label.casefold()]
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


def _identifier_fields(text, lines, fields, morph):
    """Bounded source declarations in the existing morphological walk."""
    if morph is None:
        return []
    output = []
    companies = [(match.start(), match.end()) for match in QUOTED_COMPANY.finditer(text)]
    for line in lines:
        body = line.group().rstrip("\r\n")
        words = list(re.finditer(r"[^\W\d_]+", body))
        for index, word in enumerate(words):
            role = _word_role(word.group(), morph)[0]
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
    for index, line in enumerate(lines):
        body = line.group().rstrip("\r\n")
        header = None
        for delimiter in ("|", "\t", ";"):
            if delimiter not in body:
                continue
            cells = _plain_cells(body, delimiter)
            if cells is None:
                continue
            labels = [value for value, _, _ in cells if value]
            pair = list(cells)
            while pair and not pair[0][0]:
                pair.pop(0)
            while pair and not pair[-1][0]:
                pair.pop()
            # A lone semicolon also separates ordinary prose. Its CSV path
            # below still requires a real multi-column header/data structure.
            if delimiter in {"|", "\t"} and len(pair) == 2:
                label, caption_start, caption_end = pair[0]
                value, value_start, value_end = pair[1]
                kind, entity = _field_role(label)
                if (kind is not None and _column_kind(value) is None
                        and not any(c in ":№@" for c in label)):
                    fields.extend((Field("HEADER", line.start() + caption_start, line.start() + caption_end, line.start() + caption_start),
                                   Field(kind, line.start() + value_start, line.start() + value_end, line.start() + value_start, entity)))
                    rows.add(line.start())
                    columns = separator = None
                    break
            exact = [kind for label in labels if (kind := _kind(label) or ("BUSINESS" if label.casefold() in _ORDINARY_COLUMNS else None))]
            # Unknown pipe/TSV headings still establish physical cell bounds
            # when the next row has the same native unquoted structure. They
            # declare no entity type. Semicolon prose keeps the typed rule.
            following = _plain_cells(lines[index + 1].group().rstrip("\r\n"), delimiter) if index + 1 < len(lines) else None
            structural = columns is None and delimiter in {"|", "\t"} and len(labels) >= 2 and following is not None and len(following) == len(cells)
            if (len(exact) >= 2 or structural) and labels and all(
                    (label == '№' or not any(c in ':№@' for c in label))
                    and (not any(c.isdigit() for c in label) or _kind(label) is not None)
                    for label in labels):
                header = (delimiter, [(_column_kind(value), _field_entity(value)) for value, _, _ in cells])
                break
        if line.start() in rows:
            continue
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
            if value and not re.fullmatch(r"[\s:\-]+", value):
                # Keep existing coordinates even for an unclassified column.
                # This is only a boundary; it declares no person/entity type.
                fields.append(Field(kind or "BOUNDARY", line.start() + start, line.start() + end, line.start() + start, entity))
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


def _metadata_fields(text, lines, fields, table_rows, morph=None):
    """Exact local public syntax; never a whole-line/value allow-list."""
    output = []
    declared_roles = []
    typed = [f for f in fields if f.kind in {"PERSON", "ORGANIZATION", "LOCATION", "SENSITIVE"}]
    quoted = list(QUOTED_COMPANY.finditer(text))
    first = next((line.start() for line in lines if line.group().strip()), None)
    for index, line in enumerate(lines):
        body = line.group().rstrip("\r\n")
        if line.start() in table_rows or "|" in body:
            continue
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
            if children and (any(f.kind != cell.kind or
                    (f.kind in {"SENSITIVE", "BANK_CONTEXT"} and f.entity != cell.entity)
                    for f in children) or min(f.end for f in children) <= max(f.start for f in children)):
                fields[index] = Field("BOUNDARY", cell.start, cell.end, cell.start)
                # The column can still declare its opening scalar when the
                # independent captions begin on later logical lines.
                first_break = view.index("\n")
                opening_end = len(view[:first_break].rstrip())
                if cell.kind != "BOUNDARY" and opening_end and all(f.header > first_break for f in children):
                    fields.append(Field(cell.kind, cell.start, cell.start + opening_end,
                                        cell.start, cell.entity, cell.declared))
            else:
                children = []
        if cell.kind == "BOUNDARY" and not children:
            # Reuse the existing numeric grammar for ordinary untyped cells.
            children = [f for f in source_fields(value, morph) if f.kind == "SENSITIVE"]
        for f in children:
            fields.append(Field(f.kind, cell.start + f.start, cell.start + f.end,
                                cell.start + f.header, f.entity, f.declared or f.kind == "LOCATION"))
    sentences = list(sentenize(text))
    for index, line in enumerate(lines):
        body = line.group().rstrip("\r\n")
        if not body.strip() or line.start() in table_rows or "|" in body:
            continue
        headers = list(HEADER.finditer(body))
        compact = SIGNED_COMPACT_HEADER.match(body)
        personal_account = compact is not None and re.fullmatch(PERSONAL_ACCOUNT_HEADING, compact.group("label"), re.I)
        if compact and (compact.group("sep").strip() or personal_account):
            headers.append(compact)
        bank_slots = [match for sentence in sentences
                      if sentence.start < line.start() + len(body) and line.start() < sentence.stop
                      for match in BANK_SLOT.finditer(body, max(0, sentence.start - line.start()),
                                                     min(len(body), sentence.stop - line.start()))]
        for extra in [*ADDRESS_SLOT.finditer(body), *bank_slots,
                      *SENSITIVE_NUMBER.finditer(body), *COMPANY_SLOT.finditer(body)]:
            if extra.re is BANK_SLOT:
                if (any(company.start() < extra.start() < company.end() for company in QUOTED_COMPANY.finditer(body))
                        or any(business.start() == extra.start() for business in BUSINESS_HEADER.finditer(body))):
                    continue
            if not any(h.start() <= extra.start() < h.end() for h in headers):
                headers.append(extra)
        for business in BUSINESS_HEADER.finditer(body):
            if not any(h.start() <= business.start() < h.end() for h in headers):
                headers.append(business)
        # An immediately following complete legal/quoted company also proves
        # an inline company field. A dash inside that private name does not.
        quoted_companies = list(QUOTED_COMPANY.finditer(body))
        headers = [h for h in headers if not re.search(r"[—–]", h.group()) or _kind(h.group("label")) == "SENSITIVE"
                   or _starts_field(text, line.start() + h.start(), sentences)
                   or (_kind(h.group("label")) == "ORGANIZATION" and QUOTED_COMPANY.match(body, h.end())
                       and not any(company.start() < h.start() < company.end() for company in quoted_companies))]
        # A document ID introducer must start a native sentence. A wrapped
        # company name is not a new document merely because its next line
        # starts with the same word.
        headers = [h for h in headers if not re.fullmatch(DOCUMENT, h.group("label"), re.I)
                   or _starts_field(text, line.start() + h.start(), sentences, line_start=False)]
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
            declared = header.re is ADDRESS_SLOT or re.fullmatch(CITY, label, re.I) is not None
            # A header alone binds the next nonempty line, never an entire page.
            if not text[start:end].strip() and index + 1 < len(lines):
                # An inline child heading owns the value here. The outer
                # empty heading must not turn that child into its header.
                if pos + 1 < len(headers):
                    continue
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
                    # A bare account cue supplies context, not an OCR value
                    # declaration: a word starting with О/о is not a number.
                    if kind == "BANK_CONTEXT" and not any(c.isdecimal() for c in number.group()):
                        continue
                    end = number.end()
                elif kind == "BANK_CONTEXT":
                    continue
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
                if not re.search(SEPARATOR, header.group()):
                    number = RAW_NUMBER.match(text, start, end)
                    if header is compact:
                        identifier = re.compile(IDENTIFIER)
                        if personal_account:
                            # A signed personal account may be a mixed
                            # alphanumeric identifier, including connectors.
                            token = identifier.match(text, start, end)
                            if token is not None and (number is None or token.end() > number.end()):
                                number = token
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
                else:
                    next_index = index + (2 if start >= line.end() else 1)
                    while next_index < len(lines):
                        following = lines[next_index]
                        raw = following.group().rstrip("\r\n")
                        padding = len(raw) - len(raw.lstrip())
                        # A separately declared company is not an OCR-number
                        # continuation merely because its legal form uses О.
                        if QUOTED_COMPANY.match(raw, padding):
                            break
                        number = RAW_NUMBER.match(raw, padding)
                        if number is None or (number.end() < len(raw) and
                                              (raw[number.end()].isalnum() or raw[number.end()] == "_")):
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
                # An explicitly declared empty address parent still owns the
                # value of its immediately following bare address introducer.
                if kind == "LOCATION" and header.re is ADDRESS_SLOT and ":" not in header.group() and pos:
                    parent = headers[pos - 1]
                    if (parent.re is HEADER and _kind(parent.group("label")) == "LOCATION"
                            and not body[parent.end():header.start()].strip()
                            and (_starts_field(text, line.start() + parent.start(), sentences)
                                 or re.fullmatch(CITY, parent.group("label"), re.I))):
                        field_header = line.start() + parent.start()
                fields.append(Field(kind, start, end, field_header, entity, declared))

    # A label-looking fragment inside an explicitly typed value cannot make
    # that value public. Keep one field owner, including multiline declarations.
    fields.extend(_identifier_fields(text, lines, fields, morph))
    fields.extend(_metadata_fields(text, lines, fields, table_rows, morph))
    typed = [f for f in fields if f.kind in {"PERSON", "ORGANIZATION", "LOCATION", "SENSITIVE"}]
    fields = [f for f in fields if f.kind not in {"BUSINESS", "BUSINESS_ID", "PHONE_ID"} or not any(
        owner.header < f.header and owner.start <= f.header and f.end <= owner.end
        for owner in typed
    )]
    if cache is not None:
        cache[key] = (text, morph, tuple(fields))
    return fields


def known_value_recognizer(entity, values, name="KnownSourceValues"):
    """Native escaped literal matching, shared by signed fields and session input."""
    return PatternRecognizer(
        name=name, supported_entity=entity, supported_language="ru",
        deny_list=list(dict.fromkeys(values)), deny_list_score=1.0,
        global_regex_flags=0,
    )


def _document_org_repeats(text, native_orgs, raw_results, nlp_artifacts, fields, *, include_covered=False):
    """Mask source-local literal mentions, without resolving their identity."""
    candidates = {}
    full_cores = set()
    declared = {}

    def declare_at(end):
        line_end = text.find("\n", end)
        clause = ORG_ALIAS_CLAUSE.match(text, end, len(text) if line_end < 0 else line_end)
        if clause:
            group = next(name for name in ("guillemet", "quoted", "plain") if clause.group(name) is not None)
            literal = clause.group(group)
            if any(c.isalpha() for c in literal):
                declared.setdefault(literal, set()).add(clause.span(group))

    for match in QUOTED_COMPANY.finditer(text):
        core = (match.group("guillemet") or match.group("quoted")).strip()
        if not core or not any(r.start == match.start() and
                all(not text[i].isalnum() or i < r.end for i in range(match.start(), match.end()))
                for r in native_orgs):
            continue
        declare_at(match.end())
        words = list(re.finditer(r"(?<!\w)[^\W\d_]+(?:-[^\W\d_]+)*(?!\w)", core))
        full_cores.add(core)
        values = {core, *(word.group() for word in words[:1] + words[-1:])}
        for value in values:
            if value and value[0].isupper():
                candidates.setdefault(value, []).append((match.end(), match.group(), value != core or len(words) == 1))
    if not candidates and not declared:
        return [], declared
    repeated = known_value_recognizer("ORGANIZATION", sorted(candidates, key=len, reverse=True)).analyze(
        text, ["ORGANIZATION"], nlp_artifacts) if candidates else []
    output = []
    for result in repeated:
        value = text[result.start:result.end]
        sources = [source for source in candidates[value] if source[0] <= result.start]
        if not sources:
            continue
        if all(short for _, _, short in sources):
            # Potential-name masking, not a POS/role/identity decision. A native
            # NOUN can be a company mention; exact uppercase ordinary uses may
            # also be masked and must count toward the ordinary-text budget.
            # A new strict compound-name fragment is not an independent name
            # for an already declared whole party-role use. Full company cores
            # and supplied known literals retain their existing authority.
            if (value not in full_cores and re.fullmatch(PARTY_ROLE, value, re.I)
                    and any(f.kind == "METADATA" and f.start <= result.start and result.end <= f.end
                            for f in fields)):
                continue
            if len({anchor for _, anchor, _ in sources}) != 1 and not any(
                    f.kind == "METADATA" and f.start <= result.start and result.end <= f.end for f in fields):
                continue
        # An explicit declaration can follow a bare full core already known
        # from the actual quoted/native ORG earlier in this same source. It
        # needs neither a new local NER result nor another legal-form prefix.
        # Short components and ambiguous cores cannot declare an abbreviation.
        if value in full_cores and len({anchor for _, anchor, _ in sources}) == 1:
            declare_at(result.end)
        if not include_covered and any(r.start <= result.start and result.end <= r.end for r in raw_results):
            continue
        result.recognition_metadata = {RecognizerResult.RECOGNIZER_NAME_KEY: "KnownSourceValues"}
        output.append(result)
    if declared:
        aliases = known_value_recognizer("ORGANIZATION", list(declared)).analyze(text, ["ORGANIZATION"], nlp_artifacts)
        for result in aliases:
            declarations = declared[text[result.start:result.end]]
            if not any(start <= result.start for start, _ in declarations):
                continue
            # Source policy for NEW candidates only: a proper fragment of an
            # explicitly ordinary whole ID is not a company occurrence. This
            # does not alter native known-literal matching in future rounds.
            if (result.start, result.end) not in declarations and any(
                    f.kind in {"BUSINESS", "BUSINESS_ID"} and f.start <= result.start and result.end <= f.end
                    and (f.start, f.end) != (result.start, result.end)
                    and re.fullmatch(IDENTIFIER, text[f.start:f.end])
                    and any(c.isdecimal() for c in text[f.start:f.end]) for f in fields):
                continue
            if not include_covered and any(r.start <= result.start and result.end <= r.end for r in raw_results):
                continue
            result.recognition_metadata = {RecognizerResult.RECOGNIZER_NAME_KEY: "KnownSourceValues"}
            output.append(result)
    return output, declared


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


class SignedFieldRecognizer(EntityRecognizer):
    """Complete explicitly typed company/name values, without identity inference."""

    def __init__(self, morph=None):
        self.morph = morph
        super().__init__(supported_entities=["PERSON", "ORGANIZATION", "LOCATION", *[entity for entity, _ in SENSITIVE_TYPES]], supported_language="ru")

    def analyze(self, text, entities, nlp_artifacts=None):
        results = []
        companies = []
        for field in source_fields(text, self.morph, nlp_artifacts=nlp_artifacts):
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
        if context and len(context) == 1 and text.strip():
            kind = _kind(context[0].strip())
            entity = _field_entity(context[0].strip()) if kind == "SENSITIVE" else kind
            if kind != "SENSITIVE" and context[0].strip().casefold() not in _CONTEXT_FIELDS:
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
    """One source-local owner for fields, NER boundaries and anchored repeats."""

    def __init__(self):
        super().__init__(0, 0, 0, 0)

    def enhance_using_context(self, text, raw_results, nlp_artifacts, recognizers, context=None):
        morph = next((r.morph for r in recognizers if r.name == "NatashaAddressRecognizer"), None)
        fields = source_fields(text, morph, nlp_artifacts=nlp_artifacts)
        neural = {"SpacyRecognizer", "SlovnetRecognizer"}
        private_bounds = [(f.start, f.end) for f in fields if f.kind in {"PERSON", "ORGANIZATION", "LOCATION", "SENSITIVE"}]
        private_bounds.extend((m.start(), m.end()) for m in QUOTED_COMPANY.finditer(text))
        private_bounds.extend((r.start, r.end) for r in raw_results if _known_result(r) or
            (r.recognition_metadata or {}).get(RecognizerResult.RECOGNIZER_NAME_KEY) not in neural)
        public = _public_business_fields(text, nlp_artifacts, private_bounds)
        known = {id(r) for r in raw_results if _known_result(r)}
        strong_company_bounds = [(f.start, f.end) for f in fields if f.kind == "ORGANIZATION"]
        strong_company_bounds.extend((m.start(), m.end()) for m in QUOTED_COMPANY.finditer(text))
        strong_company_bounds.extend((r.start, r.end) for r in raw_results
            if r.entity_type in {"ORGANIZATION", "ORG"} and (
                id(r) in known
                or (r.recognition_metadata or {}).get(RecognizerResult.RECOGNIZER_NAME_KEY) == "SignedFieldRecognizer"))

        def complete_name(start, end):
            value = text[start:end].strip()
            quoted = QUOTED_COMPANY.fullmatch(value)
            if quoted:
                return (quoted.group("guillemet") or quoted.group("quoted")).strip()
            value = re.sub(rf"^{LEGAL_FORM}[ \t]+", "", value, count=1)
            if (value[:1], value[-1:]) in {("«", "»"), ('"', '"')}:
                return value[1:-1].strip()
            return value

        company_names = [complete_name(*bound) for bound in strong_company_bounds]
        # Only an explicit company core can establish a private party word.
        # A neural guess or component of a compound name has its own span.
        private_roles = {expression: "ORGANIZATION" for expression in PARTY_ROLES if any(
            re.fullmatch(expression, value, re.I) for value in company_names)}
        fields.extend(f for f in public if f.kind != "ROLE_CONTEXT" or not any(
            re.search(rf"(?<![\w-]){expression}(?![\w-])", text[f.start:f.end], re.I) for expression in private_roles))
        metadata = [f for f in fields if f.kind in METADATA_KINDS]

        def role_field(field):
            return field.kind == "ROLE_CONTEXT" or (field.kind == "METADATA" and
                re.fullmatch(PARTY_ROLE, text[field.start:field.end], re.I) and not any(
                    re.fullmatch(expression, text[field.start:field.end], re.I)
                    for expression in private_roles))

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
        names = _complete_name_spans(text, recognizers, affected) if affected else []
        observed_people = {(r.start, r.end) for r in raw_results if r.entity_type == "PERSON" and id(r) not in known
                           and (r.recognition_metadata or {}).get(RecognizerResult.RECOGNIZER_NAME_KEY) in {"SpacyRecognizer", "SlovnetRecognizer"}}
        protected = [(f.start, f.end) for f in fields if f.kind in {"PERSON", "ORGANIZATION", "LOCATION", "SENSITIVE"}]
        protected.extend((m.start(), m.end()) for m in QUOTED_COMPANY.finditer(text))
        protected.extend(names)
        protected.extend((r.start, r.end) for r in raw_results if id(r) in known
                         or (r.recognition_metadata or {}).get(RecognizerResult.RECOGNIZER_NAME_KEY) not in {"SpacyRecognizer", "SlovnetRecognizer"})
        sentences = list(sentenize(text))
        bounded = []
        for result in raw_results:
            owner = (result.recognition_metadata or {}).get(RecognizerResult.RECOGNIZER_NAME_KEY)
            for field in fields:
                if field.kind in METADATA_KINDS or field.kind == "PHONE_ID" or id(result) in known:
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
                if (result.entity_type == "PERSON" and id(result) not in known
                        and owner in {"SpacyRecognizer", "SlovnetRecognizer"}
                        and "\n" in text[result.start:result.end]):
                    result.end = _person_sentence_end(text, result, names, observed_people, sentences, nlp_artifacts)
                bounded.append(result)
        # Derive semantic context only from results with their source-field
        # boundaries applied. A crossing PERSON must not suppress the next
        # company's declared value and then lose that value during clipping.
        # A slash-separated pair already witnessed as two separate native
        # persons must not become one longer PERSON literal. Require exact
        # endpoints and independent complete coverage; never split a lone
        # candidate, partial names, known literals or ordinary prose by '/'.
        separate_people = sorted((r for r in bounded if r.entity_type == "PERSON"
            and id(r) not in known and (r.recognition_metadata or {}).get(
                RecognizerResult.RECOGNIZER_NAME_KEY) == "SpacyRecognizer"), key=lambda r: (r.start, r.end))
        raw_results = []
        for result in bounded:
            if result.entity_type == "PERSON" and id(result) not in known and (
                    result.recognition_metadata or {}).get(RecognizerResult.RECOGNIZER_NAME_KEY) == "SlovnetRecognizer":
                parts = [r for r in separate_people if result.start <= r.start < r.end <= result.end]
                if (len(parts) == 2 and parts[0].start == result.start and parts[1].end == result.end
                        and parts[0].end < parts[1].start
                        and re.fullmatch(r"[ \t]*/[ \t]*", text[parts[0].end:parts[1].start])):
                    continue
            raw_results.append(result)
        # A complete native quoted-company prefix followed by a separate person
        # is a boundary inside an overgrown declared company field. Reuse the
        # supplied NER coordinates; do not catalogue representative-role words
        # or merge the representative into the company's literal value.
        native_orgs = [r for r in raw_results if r.entity_type == "ORGANIZATION"
                       and (r.recognition_metadata or {}).get(RecognizerResult.RECOGNIZER_NAME_KEY)
                       in {"SlovnetRecognizer", "SpacyRecognizer"}]
        native_people = [r for r in raw_results if r.entity_type == "PERSON"]
        company_ends = {}
        for declared in raw_results:
            if declared.entity_type != "ORGANIZATION" or (declared.recognition_metadata or {}).get(RecognizerResult.RECOGNIZER_NAME_KEY) != "SignedFieldRecognizer":
                continue
            ends = [r.end for r in native_orgs if r.start == declared.start and r.end < declared.end
                    and text[r.end - 1:r.end] in {"»", '"'}
                    and any(r.end <= person.start and person.end <= declared.end for person in native_people)]
            if ends:
                company_ends[declared.start] = max(ends)
        declared_org_context = context and len(context) == 1 and _kind(context[0].strip()) == 'ORGANIZATION'
        for result in raw_results:
            if not _known_result(result) and result.entity_type == 'ORGANIZATION':
                result.end = min(result.end, company_ends.get(result.start, result.end))
                # A complete legal/quoted company alone on a physical line is
                # already bounded. Only crossing native NER uses this limit;
                # typed/known values and independent following witnesses remain.
                if not declared_org_context and any(result is native for native in native_orgs):
                    quoted = QUOTED_COMPANY.match(text, result.start, result.end)
                    if quoted and quoted.end() < result.end:
                        line_start = text.rfind('\n', 0, result.start) + 1
                        line_end = text.find('\n', quoted.end(), result.end)
                        if (line_end >= 0 and not text[line_start:result.start].strip()
                                and not text[quoted.end():line_end].strip()):
                            result.end = quoted.end()
        # Generation is source-local. Session receives finalized actual values,
        # preserving normal known-literal recovery, never unseen candidates.
        repeated, declared_aliases = _document_org_repeats(
            text, native_orgs, raw_results, nlp_artifacts, fields, include_covered=bool(metadata))
        protected.extend((r.start, r.end) for r in repeated)
        uncovered = [r for r in repeated if not any(old.start <= r.start and r.end <= old.end for old in raw_results)]
        raw_results.extend(uncovered)
        protected.extend((r.start, r.end) for r in raw_results
                         if (r.recognition_metadata or {}).get(RecognizerResult.RECOGNIZER_NAME_KEY) == "KnownSourceValues")
        results = []
        people = {i for r in raw_results if r.entity_type == "PERSON" for i in range(r.start, r.end)}
        emails = {i for r in raw_results if r.entity_type == "EMAIL_ADDRESS" for i in range(r.start, r.end)}
        private_orgs = [(f.start, f.end) for f in fields if f.kind == "ORGANIZATION"]
        private_orgs.extend((m.start(), m.end()) for m in QUOTED_COMPANY.finditer(text))
        private_orgs.extend((r.start, r.end) for r in raw_results if r.entity_type == "ORGANIZATION"
            and (r.recognition_metadata or {}).get(RecognizerResult.RECOGNIZER_NAME_KEY)
            not in {"SpacyRecognizer", "SlovnetRecognizer"})
        address_parts = [r for r in raw_results if (r.recognition_metadata or {}).get(RecognizerResult.RECOGNIZER_NAME_KEY) == "NatashaAddressRecognizer"]
        # A structured native address prefix can complete its own untyped
        # physical table cell. A separate person/company in the remaining
        # value prevents completion; adjacent columns are never included.
        for field in fields:
            if field.kind != "BOUNDARY" or field.header != field.start:
                continue
            # A logical multiline cell with independent signed values owns
            # more than an address. Its original bounds still clip crossings.
            if TABLE_BREAK.search(text[field.start:field.end]) and any(
                    child.kind in {"PERSON", "ORGANIZATION", "LOCATION", "SENSITIVE", "BANK_CONTEXT"}
                    and field.start <= child.header <= child.start < child.end <= field.end
                    for child in fields):
                continue
            parts = [r for r in address_parts if field.start <= r.start < r.end <= field.end]
            if len(parts) < 2 or min(r.start for r in parts) != field.start:
                continue
            end = max(r.end for r in parts)
            if not any(text[r.start:r.end].strip().isdigit() for r in parts):
                continue
            if any(r.entity_type in {"PERSON", "ORGANIZATION"} and r.start < field.end and end < r.end
                   and field.start <= r.start for r in raw_results):
                continue
            last = max(parts, key=lambda r: r.end)
            last.end = field.end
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
            if result.entity_type in {"PERSON", "ORGANIZATION", "LOCATION"} and owner in {"SpacyRecognizer", "SlovnetRecognizer"} and public_span(result) and not any(start < result.end and result.start < end for start, end in protected):
                continue
            # A ready email owns its exact interval. A containing statistical
            # ORG can additionally consist only of the bounded email caption;
            # explicit/known company values and arbitrary extra words stay private.
            if (result.entity_type == "ORGANIZATION" and owner in {"SpacyRecognizer", "SlovnetRecognizer"}
                    and any(r.entity_type == "EMAIL_ADDRESS" and r.end == result.end
                            and (r.recognition_metadata or {}).get(RecognizerResult.RECOGNIZER_NAME_KEY) == "EmailRecognizer"
                            and (r.start == result.start or (
                                result.start < r.start and not declared_org_context
                                and EMAIL_CAPTION.fullmatch(text[result.start:r.start])
                                and not any(a <= result.start and result.end <= b for a, b in private_orgs)))
                            for r in raw_results)):
                continue
            if result.entity_type == "LOCATION" and owner == "SignedFieldRecognizer":
                meaningful = {i for i in range(result.start, result.end) if text[i].isalnum()}
                if meaningful and meaningful <= emails:
                    continue
                # A bare introducer needs native address evidence before it
                # can extend masking over the complete signed field.
                bare_field = next((f for f in fields if f.kind == "LOCATION" and f.declared
                    and f.start <= result.start < result.end <= f.end
                    and (caption := ADDRESS_SLOT.match(text, f.header, f.start)) is not None
                    and ":" not in caption.group()), None)
                explicit_location_context = context and len(context) == 1 and (
                    _CONTEXT_FIELDS.get(context[0].strip().casefold(), (None, None))[0] == "LOCATION")
                if bare_field is not None and not explicit_location_context and not any(
                        bare_field.start <= p.start < p.end <= bare_field.end for p in address_parts):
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
            if (result.entity_type == "PHONE_RF" and owner == PhoneRecognizer.__name__
                    and result.score == PhoneRecognizer.SCORE
                    and any(f.kind == "PHONE_ID" and f.start <= result.start and result.end <= f.end
                            for f in fields)):
                continue
            # Apply the existing whole-value exclusion to the final bounded
            # result. Never subtract arbitrary business fragments from a name.
            if any(f.kind == "BUSINESS" and f.start <= result.start and result.end <= f.end for f in fields):
                continue
            if result.end > result.start:
                results.append(result)
        # Expand only accepted signed fields and supplied exact known values.
        # Newly generated literal candidates and neural guesses keep their spans
        # without establishing private role forms or another capitalization.
        confirmed_roles = [r for r in results
            if r.entity_type in {"PERSON", "ORGANIZATION", "LOCATION", "PER", "ORG", "LOC"}
            and (id(r) in known or
                (r.recognition_metadata or {}).get(RecognizerResult.RECOGNIZER_NAME_KEY) == "SignedFieldRecognizer")]
        for result in confirmed_roles:
            for expression in PARTY_ROLES:
                if re.fullmatch(expression, text[result.start:result.end].strip(), re.I):
                    private_roles.setdefault(expression, result.entity_type)
        for expression in PARTY_ROLES:
            if any(re.fullmatch(expression, value, re.I) for value in declared_aliases):
                private_roles.setdefault(expression, "ORGANIZATION")
        occupied = {(r.start, r.end, r.entity_type) for r in results}
        for expression, entity in private_roles.items():
            source_values = [value for value in company_names
                             if re.fullmatch(expression, value, re.I)]
            source_values.extend(text[r.start:r.end].strip() for r in confirmed_roles
                                 if re.fullmatch(expression, text[r.start:r.end].strip(), re.I))
            # Keep the literal owner's printed capitalization. A private/name
            # «Клиент» must not seed the generic lowercase word «клиентом».
            # A declared alias is source-local. Its exact occurrences already
            # belong to the alias matcher, and its inflections start there.
            aliases = {value: min(start for start, _ in bounds)
                       for value, bounds in declared_aliases.items()
                       if re.fullmatch(expression, value, re.I)}
            forms = {}
            for value, start in [(value, 0) for value in source_values] + list(aliases.items()):
                form = (expression.upper() if value.isupper() else
                        expression[0].upper() + expression[1:] if value[0].isupper() else expression)
                forms[form] = min(forms.get(form, start), start)
            repeated = PatternRecognizer(name="KnownSourceValues", supported_entity=entity, supported_language="ru",
                patterns=[Pattern("private source party forms", rf"(?<![\w-]){form}(?![\w-])", 1.0) for form in forms],
                global_regex_flags=0).analyze(text, [entity], nlp_artifacts)
            for result in repeated:
                if aliases:
                    value = text[result.start:result.end]
                    start = min(start for form, start in forms.items() if re.fullmatch(form, value))
                    if start and (value in aliases or result.start < start or any(
                            old.start <= result.start and result.end <= old.end for old in results)):
                        continue
                if (result.start, result.end, entity) not in occupied:
                    result.recognition_metadata = {RecognizerResult.RECOGNIZER_NAME_KEY: "KnownSourceValues"}
                    results.append(result)
        return results

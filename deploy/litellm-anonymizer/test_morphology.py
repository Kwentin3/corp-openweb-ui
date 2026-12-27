import pytest

from anonymizer_context import ContextUnavailable, Session


@pytest.mark.parametrize("source,case,expected", [
    ("Иван Петров", "datv", "Ивану Петрову"),
    ("Анна-Мария Петрова-Сидорова", "datv", "Анне-Марии Петровой-Сидоровой"),
    ("И. Петров", "gent", "И. Петрова"),
    ("Всеволод Святославович", "ablt", "Всеволодом Святославовичем"),
    ("ИВАН ПЕТРОВ", "datv", "ИВАНУ ПЕТРОВУ"),
    ("Ивану Петрову", "nomn", "Иван Петров"),
    ("Анна Петрова", "datv", "Анне Петровой"),
    ("Анна Сергеевна Петрова", "gent", "Анны Сергеевны Петровой"),
    ("Петрова Сергеевна", "datv", "Петровой Сергеевне"),
    ("ИП Агапов Леонид Михайлович", "datv", "ИП Агапову Леониду Михайловичу"),
    ("ИП\tАнна Сергеевна Петрова", "gent", "ИП\tАнны Сергеевны Петровой"),
    ("ИП ИВАН ПЕТРОВ", "datv", "ИП ИВАНУ ПЕТРОВУ"),
])
def test_explicit_case_preserves_person_and_protects_generated_form(source, case, expected):
    session = Session(b"synthetic-case-secret-at-least-32bytes", "actor", "root")
    marker = session.token(source, "PERSON")
    rendered_marker = marker[:-2] + "|" + case + "]]"
    assert session.restore(rendered_marker) == expected
    assert session.restore(marker) == source
    # The library's own derived exact value is known before a child's NER call.
    assert session.known_recognizers(["Адресат: " + expected]) == [{
        "supported_entity": "PER", "supported_language": "ru", "deny_list": [expected]}]


def test_case_never_changes_requisites_or_guesses_an_unknown_name():
    session = Session(b"synthetic-case-secret-at-least-32bytes", "actor", "root")
    original = "7701О12345"  # OCR spelling is preserved; no digit repair.
    marker = session.token(original, "INN_RU")
    assert session.restore(marker) == original
    alien = Session(b"synthetic-case-secret-at-least-32bytes", "other", "root")
    unowned = alien.token("Александра Петрова", "PERSON")
    owned_name = session.token("Александра Петрова", "PERSON")
    unsafe_markers = (marker[:-2] + "|datv]]", unowned[:-2] + "|datv]]", owned_name[:-2] + "|bogus]]")
    for unsafe in unsafe_markers:
        with pytest.raises(ContextUnavailable):
            session.restore(unsafe, fallback_person_case=True)
    unknown = session.token("Ксальморенс", "PERSON")
    assert session.restore(unknown) == "Ксальморенс"
    ambiguous = unknown[:-2] + "|datv]]"
    assert session.restore(ambiguous, fallback_person_case=True) == "Ксальморенс"
    assert ambiguous not in session.values
    with pytest.raises(ContextUnavailable):
        session.restore(ambiguous)


@pytest.mark.parametrize("source", ["Петрова", "Александра Петрова", "Иван Анна Петрова",
                                     "ИП Петрова", "ИП Александра Петрова", "ИП Иван Анна Петрова"])
def test_ambiguous_or_conflicting_name_gender_never_guesses_surname(source):
    from anonymizer_morph import inflect_person
    with pytest.raises(ContextUnavailable, match="неоднозначно"):
        inflect_person(source, "datv")


def test_name_gender_is_local_to_the_same_person_value():
    from anonymizer_morph import inflect_person
    assert inflect_person("Анна Петрова", "datv") == "Анне Петровой"
    assert inflect_person("Иван Петров", "datv") == "Ивану Петрову"
    with pytest.raises(ContextUnavailable, match="неоднозначно"):
        inflect_person("Петрова", "datv")


@pytest.mark.parametrize("source", [
    "ип Иван Петров", " ИП Иван Петров",
    "ИП: Иван Петров", "ООО Иван Петров",
    "ИП", "ИП ", "ИП Ксальморенс",
])
def test_legal_prefix_never_discards_unknown_words_or_invents_a_person(source):
    from anonymizer_morph import inflect_person
    with pytest.raises(ContextUnavailable):
        inflect_person(source, "datv")

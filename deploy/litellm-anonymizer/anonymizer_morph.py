"""Explicit Russian case rendering for an already identified PERSON value.

This never links entities, normalizes names in the map or chooses a nearby
person. Ambiguous morphology requires the exact source form instead.
"""

from functools import lru_cache
import re

from anonymizer_context import ContextUnavailable


CASES = frozenset(("nomn", "gent", "datv", "accs", "ablt", "loct"))
_WORD = re.compile(r"[А-ЯЁа-яёA-Za-z]+(?:[-'][А-ЯЁа-яёA-Za-z]+)*\.?")
_PARTICLES = frozenset(("де", "дель", "дю", "фон", "ван", "дер", "аль", "эль", "ибн", "бин"))


class AmbiguousPersonInflection(ContextUnavailable):
    """A known PERSON has no unambiguous form in the requested case."""


@lru_cache(maxsize=1)
def _analyzer():
    import pymorphy3
    return pymorphy3.MorphAnalyzer(lang="ru")


def inflect_person(source, target_case):
    if target_case not in CASES:
        raise ContextUnavailable("Неизвестный падеж служебной метки.")
    # A strictly leading legal abbreviation is literal, not a name to inflect.
    legal_prefix = re.match(r"\AИП[ \t]+", source)
    prefix = legal_prefix.group() if legal_prefix else ""
    source = source[len(prefix):]
    analyzer = _analyzer()
    matches = list(_WORD.finditer(source))
    if not matches:
        raise AmbiguousPersonInflection("В метке ФИО нет однозначно склоняемого имени.")
    analyses = {}

    def parses(original):
        if original not in analyses:
            analyses[original] = [parsed for parsed in analyzer.parse(original)
                if parsed.is_known and parsed.tag.number in (None, "sing")
                and {"Name", "Surn", "Patr"} & parsed.tag.grammemes]
        return analyses[original]

    # A feminine surname ending in -ова is also a masculine genitive form.
    # Resolve that grammatical ambiguity only from dictionary Name/Patr in
    # this same exact PERSON value. Initials/standalone surnames supply no
    # gender evidence; conflicting or ambiguous evidence supplies no choice.
    gender_sets = []
    for match in matches:
        for component in re.findall(r"[А-ЯЁа-яёA-Za-z]+", match.group()):
            if len(component) == 1 or component.lower() in _PARTICLES:
                continue
            genders = {parsed.tag.gender for parsed in parses(component)
                       if {"Name", "Patr"} & parsed.tag.grammemes
                       and parsed.tag.gender in ("masc", "femn")}
            if genders:
                gender_sets.append(genders)
    supported = set.intersection(*gender_sets) if gender_sets else set()
    gender = next(iter(supported)) if len(supported) == 1 else None

    def word(original):
        if len(original.rstrip(".")) == 1 or original.lower() in _PARTICLES:
            return original
        # Compound names preserve every component and separator. A surname
        # component is not attached to another participant or guessed by lemma.
        if "-" in original or "'" in original:
            return re.sub(r"[А-ЯЁа-яёA-Za-z]+", lambda match: word(match.group()), original)
        forms = set()
        for parsed in parses(original):
            if "Surn" in parsed.tag and gender and parsed.tag.gender not in (None, gender):
                continue
            inflected = parsed.inflect({target_case})
            if inflected is not None:
                forms.add(inflected.word)
        if len(forms) != 1:
            raise AmbiguousPersonInflection("Для этого ФИО склонение неоднозначно; используйте точную исходную форму метки.")
        result = forms.pop()
        if original.isupper():
            return result.upper()
        return result.capitalize() if original[0].isupper() else result

    return prefix + _WORD.sub(lambda match: word(match.group()), source)

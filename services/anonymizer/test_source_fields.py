"""Native field/context regressions; saved failures are seen cases, not independent acceptance."""

import re
import unittest

from presidio_analyzer import AnalyzerEngine, RecognizerResult
from presidio_analyzer.nlp_engine import NoOpNlpEngine
from presidio_ru_recognizers import inn10, inn12
from presidio_ru_recognizers.checksums import ogrn

from detector import create_registry
from field_context import (PUBLIC_OCCURRENCE_TYPES, SignedFieldRecognizer, SourceFieldContextEnhancer,
                           known_value_recognizer, source_fields)


class SourceFieldTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.analyzer = AnalyzerEngine(
            registry=create_registry(), supported_languages=["ru"],
            nlp_engine=NoOpNlpEngine(models=[{"lang_code": "ru", "model_name": ""}]),
            context_aware_enhancer=SourceFieldContextEnhancer(),
        )

    def analyze(self, text):
        return [r for r in self.analyzer.analyze(text, "ru") if r.entity_type not in PUBLIC_OCCURRENCE_TYPES]

    def public_occurrences(self, text, *, known=(), context=None):
        return [(r.entity_type, text[r.start:r.end]) for r in self.analyzer.analyze(
            text, "ru", ad_hoc_recognizers=list(known), context=context) if r.entity_type in PUBLIC_OCCURRENCE_TYPES]

    def test_corporate_requisites_emit_exact_directives_and_keep_legacy_private_spans(self):
        phone = "+7 (900) 000-12-34"
        email = "office@example.org"
        account = "40702810000000001184"
        text = (f'ООО «Проверочная мастерская»\nТелефон: {phone}\n'
                f'Эл. почта: {email}\nР/с: {account}')
        self.assertCountEqual(self.public_occurrences(text), [
            ("PUBLIC_PHONE_RF", phone), ("PUBLIC_EMAIL_ADDRESS", email),
            ("PUBLIC_BANK_ACCOUNT_RF", account),
        ])
        for kind, value in (("PHONE_RF", phone), ("EMAIL_ADDRESS", email), ("BANK_ACCOUNT_RF", account)):
            self.assert_span(text, kind, value)

    def test_legal_table_owner_ends_at_the_next_header_or_broken_width(self):
        left, right = "+7 (900) 000-12-34", "+7 (900) 000-56-78"
        phones = f"| Телефон: {left} | Телефон: {right} |\n"
        titles = '| ООО «Учебный стенд» | ООО «Учебная площадка» |\n| --- | --- |\n'
        self.assertCountEqual(self.public_occurrences(titles + phones), [
            ("PUBLIC_PHONE_RF", left), ("PUBLIC_PHONE_RF", right),
        ])
        for next_row in ("| Телефон | Факс |\n", "| --- |\n"):
            with self.subTest(next_row=next_row):
                self.assertEqual(self.public_occurrences(titles + next_row + phones), [])

    def test_private_column_fields_veto_contacts_on_both_sides_of_their_row(self):
        left, right = "+7 (900) 000-12-34", "+7 (900) 000-56-78"
        phones = f"| Телефон: {left} | Телефон: {right} |\n"
        titles = '| ООО «Учебный стенд» | ООО «Учебная площадка» |\n| --- | --- |\n'
        personal_inn = next(f"3100000000{i:02d}" for i in range(100) if inn12(f"3100000000{i:02d}"))
        corporate_inn = next(f"310000000{i}" for i in range(10) if inn10(f"310000000{i}"))
        for caption, personal in (
            ("Паспорт: 00 00 000001<br>Расчётный счёт: 12", True),
            (f"ИНН: {personal_inn}", True),
            ("Адрес проживания: г. Тестов, ул. Учебная, д. 3", True),
            (f"ИНН: {corporate_inn}", False),
            ("Юридический адрес: г. Тестов, ул. Учебная, д. 3", False),
        ):
            row = f"| {caption} | Договор |\n"
            expected = [("PUBLIC_PHONE_RF", right)]
            if not personal:
                expected.append(("PUBLIC_PHONE_RF", left))
            for body in (row + phones, phones + row):
                with self.subTest(caption=caption, private_first=body.startswith(row)):
                    self.assertCountEqual(self.public_occurrences(titles + body), expected)
                    self.assert_covered(titles + body, "PHONE_RF", left)

    def test_declared_company_keeps_same_row_requisites_after_periods(self):
        phone, personal = "+7 (900) 000-12-34", "+7 (900) 000-12-35"
        email, account = "office@example.org", "40702810000000001184"
        text = (f'Поставщик: ООО «Проверочная мастерская». Телефон: {phone}. '
                f'Эл. почта: {email}. Р/с: {account}.\n'
                f'Покупатель: ИП Петров Иван. Телефон частного лица: {personal}')
        self.assertCountEqual(self.public_occurrences(text), [
            ("PUBLIC_PHONE_RF", phone), ("PUBLIC_EMAIL_ADDRESS", email),
            ("PUBLIC_BANK_ACCOUNT_RF", account),
        ])
        self.assert_covered(text, "PHONE_RF", personal)
        free_text = (f'Поставщик: ООО «Проверочная мастерская». Позвоните. Телефон: {personal}')
        self.assertEqual(self.public_occurrences(free_text), [])

    def test_contacts_do_not_inherit_owner_across_personal_and_narrative_fields(self):
        company = 'ООО «Проверочная мастерская»'
        phone = "+7 (900) 000-12-34"
        email = "private@example.org"
        account = "40817810000000002296"
        for intervening in ("Личный телефон: " + phone,
                            "Телефон сотрудника: " + phone,
                            "Новый абзац описывает другие условия."):
            with self.subTest(intervening=intervening):
                text = (f'{company}\n{intervening}\nЭл. почта: {email}\nР/с: {account}')
                self.assertEqual(self.public_occurrences(text), [])
                self.assert_span(text, "EMAIL_ADDRESS", email)
                self.assert_span(text, "BANK_ACCOUNT_RF", account)

    def test_company_name_in_prose_does_not_open_unqualified_requisites(self):
        phone = "+7 (900) 000-12-34"
        for title in ('ООО «Проверочная мастерская» сообщило об изменении.',
                      'ООО «Проверочная мастерская» представляет Иван Иванов.',
                      'ООО «Проверочная мастерская»\nКонтактное лицо: Иван Иванов'):
            with self.subTest(title=title):
                text = f"{title}\nТелефон: {phone}"
                self.assertEqual(self.public_occurrences(text), [])
                self.assert_span(text, "PHONE_RF", phone)

    def test_explicit_corporate_and_personal_phones_keep_individual_ownership_in_same_block(self):
        corporate = "+7 (900) 000-12-34"
        personal = "+7 (900) 000-12-35"
        text = ('Реквизиты юридического лица:\n'
                f'Корпоративный телефон: {corporate}\nЛичный телефон: {personal}')
        self.assertEqual(self.public_occurrences(text), [("PUBLIC_PHONE_RF", corporate)])
        self.assert_span(text, "PHONE_RF", personal)

    def test_signed_corporate_phone_list_keeps_only_its_own_numbers_public(self):
        first, second, personal = "+7 (900) 000-12-34", "+7 (900) 000-12-35", "+7 (900) 000-12-36"
        phones = f"Телефон: {first}, {second}"
        company = 'ООО «Проверочная мастерская»'
        text = f"{company}\n{phones}\nЛичный телефон: {personal}"
        self.assertCountEqual(self.public_occurrences(text), [
            ("PUBLIC_PHONE_RF", first), ("PUBLIC_PHONE_RF", second),
        ])
        self.assert_covered(text, "PHONE_RF", personal)
        self.assertEqual(self.public_occurrences(phones), [])
        split = f"{company}\nТелефон: {first},\n{second}"
        self.assertEqual(self.public_occurrences(split), [("PUBLIC_PHONE_RF", first)])
        self.assert_covered(split, "PHONE_RF", second)
        known = known_value_recognizer("PERSON", [first])
        self.assertEqual(self.public_occurrences(text, known=(known,)), [])
        for qualifier in ("некорпоративный", "не корпоративный", "личная сим-карта", "личный",
                          "номер личной сим-карты", "номер личного телефона", "номер персонального телефона"):
            with self.subTest(qualifier=qualifier):
                qualified = f"{company}\n{phones} ({qualifier})"
                self.assertEqual(self.public_occurrences(qualified), [("PUBLIC_PHONE_RF", first)])
                self.assert_covered(qualified, "PHONE_RF", second)
        public = f"{company}\n{phones} (не звонить вечером)"
        self.assertCountEqual(self.public_occurrences(public), [
            ("PUBLIC_PHONE_RF", first), ("PUBLIC_PHONE_RF", second),
        ])

    def test_correspondent_account_uses_named_bank_without_reassigning_ip_account(self):
        personal = "40817810000000002296"
        bank = "30101810000000001184"
        text = (f'ИП Петров Иван Сергеевич\nБанк: ПАО «Проверочный банк»\n'
                f'БИК: 044525225\nК/с: {bank}\nР/с: {personal}')
        self.assertEqual(self.public_occurrences(text), [("PUBLIC_BANK_ACCOUNT_RF", bank)])
        self.assert_span(text, "BANK_ACCOUNT_RF", personal)

    def test_private_and_negated_qualified_contacts_veto_company_authority(self):
        phone = "+7 (900) 000-12-35"
        company = 'ООО «Проверочная мастерская»'
        for row in (f"Телефон частного лица: {phone}", f"Телефон не корпоративный: {phone}",
                    f"Телефон работника: {phone}", f"Телефон: {phone} (сотрудника)"):
            with self.subTest(row=row):
                text = f"{company}\n{row}"
                self.assertEqual(self.public_occurrences(text), [])
                self.assert_covered(text, "PHONE_RF", phone)

    def test_prose_and_new_parties_cannot_inherit_named_bank_or_company_authority(self):
        number = "30101810000000001184"
        personal = "40817810000000002296"
        named_bank = 'Банк: ПАО «Проверочный банк»'
        company = 'ООО «Проверочная мастерская»'
        for text, phone_or_account in (
                (f'{company}\nООО «Другой оператор» перечислил деньги в банк.\nК/с: {number}', number),
                (f'{named_bank}\nПоставщик: ИП Иванов Иван; К/с: {number}', number),
                (f'{named_bank}\nК/с: {personal}', personal),
                (f'{company}\nК/с: {number}', number),
                (f'{company}\nЛ/с: {personal}', personal)):
            with self.subTest(text=text):
                self.assertEqual(self.public_occurrences(text), [])
                self.assert_span(text, "BANK_ACCOUNT_RF", phone_or_account)

    def test_correspondent_account_requires_exact_adjacent_matching_bank_codes(self):
        account = "30101810000000001225"
        for caption in ("К/с", "Кор/с", "Кор сч.", "Кор. сч."):
            with self.subTest(caption=caption):
                for text in (f"{caption}: {account}; БИК: 044525225", f"БИК: 044525225\n{caption}: {account}"):
                    self.assertEqual(self.public_occurrences(text), [("PUBLIC_BANK_ACCOUNT_RF", account)])
                for text in (f"{caption}: {account}; БИК: 044525224",
                             f"БИК: 044525225\n\n{caption}: {account}",
                             f"{caption}: {account}\nПоставщик: ИП Иванов Иван\nБИК: 044525225",
                             f"{caption}: 40817810000000001225; БИК: 044525225",
                             f"ООО «Проверочная мастерская»\n{caption}: {account}"):
                    self.assertEqual(self.public_occurrences(text), [])
        self.assertEqual(self.public_occurrences(f"Р/с: {account}; БИК: 044525225"), [])

        split = f"БИК\n044525225, К/с {account}"
        self.assertEqual(self.public_occurrences(split), [("PUBLIC_BANK_ACCOUNT_RF", account)])
        for text in (f"БИК\n044525224, К/с {account}",
                     f"БИК\n044525225, ИП Иванов И. И., К/с {account}",
                     f"БИК\n044525225, К/с {account} (сотрудника)"):
            self.assertEqual(self.public_occurrences(text), [])
            self.assert_span(text, "BANK_ACCOUNT_RF", account)

    def test_exact_decoded_amount_accepts_only_signed_russian_field_and_finite_value(self):
        number = "60000"
        known = known_value_recognizer("ACC", [number], name="KnownSession0")
        for caption in ("Сумма", "сумма к оплате"):
            self.assertEqual(self.public_occurrences(number, known=[known], context=[caption]),
                             [("PUBLIC_AMOUNT", number)])
        for caption in ("amount", "Размер платежа", "Л/с"):
            self.assertEqual(self.public_occurrences(number, known=[known], context=[caption]), [])
        for text in ("NaN", "Infinity", "1e9999", "60000 номер"):
            self.assertEqual(self.public_occurrences(text, context=["Сумма"]), [])
        self.assertEqual(self.public_occurrences("-1.5e+3", context=["Сумма"]), [("PUBLIC_AMOUNT", "-1.5e+3")])

    def test_signed_amount_directive_covers_only_the_separate_amount_occurrence(self):
        amount = "60000"
        text = f"Л/с {amount}; Сумма {amount} руб.; повтор {amount}"
        known = known_value_recognizer("ACC", [amount], name="KnownSession0")
        results = self.analyzer.analyze(text, "ru", ad_hoc_recognizers=[known])
        starts = [r.start for r in results if r.entity_type == "PUBLIC_AMOUNT"]
        self.assertEqual(starts, [text.index(amount, text.index("Сумма"))])
        self.assertEqual([r.start for r in sorted(results, key=lambda r: r.start) if r.entity_type == "ACC"],
                         [m.start() for m in re.finditer(amount, text)])

    def test_amount_directive_does_not_win_over_an_independent_private_span(self):
        text = "Сумма 60000 руб."
        start = text.index("60000")
        private = RecognizerResult("PASSPORT_RF", start, start + 5, 0.8)
        result = SourceFieldContextEnhancer().enhance_using_context(text, [private], None, [])
        self.assertEqual(result, [private])

    def test_signed_wrapper_preserves_two_confirmed_signatures_and_private_residual(self):
        first, second = "Котова А.Б.", "Лебедев В.Г."
        for tail in ("", " Неуточнённый"):
            with self.subTest(tail=tail):
                text = f"Представитель: {first} {second}{tail}"
                native = [RecognizerResult(
                    "PERSON", text.index(value), text.index(value) + len(value), 0.9,
                    recognition_metadata={RecognizerResult.RECOGNIZER_NAME_KEY: "SlovnetRecognizer"},
                ) for value in (first, second)]
                signed = SignedFieldRecognizer().analyze(text, ["PERSON"])
                self.assertEqual(len(signed), 1)
                signed[0].recognition_metadata = {
                    RecognizerResult.RECOGNIZER_NAME_KEY: "SignedFieldRecognizer",
                }
                enhancer = SourceFieldContextEnhancer()
                results = enhancer.enhance_using_context(text, [*signed, *native], None, [])
                self.assertCountEqual([text[r.start:r.end] for r in results if r.entity_type == "PERSON"],
                                      [first, second] + ([tail.strip()] if tail else []))
                results = enhancer.enhance_using_context(text, [*signed, native[0]], None, [])
                self.assertIn(f"{first} {second}{tail}".rstrip("."), [text[r.start:r.end] for r in results])

    def test_passport_form_table_binds_series_number_but_not_date_cell(self):
        for number in ("12№1234567", "12 34№123456"):
            with self.subTest(number=number):
                text = ("Наименование документа, удостоверяющего личность\tПаспорт гражданина РФ\n"
                        f"Серия, номер\t{number}\tДата выдачи\t15.01.2020")
                self.assert_span(text, "PASSPORT_RF", number)
                self.assert_visible(text, "15.01.2020")
        ordinary = "Наименование документа\tДоговор\nСерия, номер\t12 34№123456\tДата выдачи\t15.01.2020"
        self.assertFalse(any(f.entity == "PASSPORT_RF" for f in source_fields(ordinary)))

    def test_explicit_residence_form_qualifier_keeps_field_before_delivery(self):
        personal = "г. Тверь, ул. Садовая, д. 10, кв. 7"
        public = "г. Тверь, ул. Промышленная, д. 3"
        text = (f"Адрес места жительства на территории Российской Федерации\n{personal}\n"
                f"Место поставки: {public}")
        self.assert_covered(text, "ADDRESS", personal)
        self.assert_visible(text, public)

    def test_signed_residence_form_binds_only_filled_rows_and_inline_value(self):
        first = "Учебный город, 48, Садовая, 3, подъезд"
        second = "Учебный край, 13, Восточная, 2"
        direct = "Образцовый край, г. Учебный"
        text = ("Адрес места жительства на территории Учебной области\n"
                f"{first}\n{second}\n(указывается на отдельной строке при наличии)\n"
                f"Адрес места жительства {direct}\nМесто поставки: склад")
        for value in (first, second, direct):
            self.assert_covered(text, "ADDRESS", value)
        self.assert_visible(text, "указывается")
        self.assert_visible(text, "склад")
        unrelated = text.replace("адрес", "место").replace("Адрес", "Место")
        self.assertFalse(any(f.entity == "ADDRESS" for f in source_fields(unrelated)))

    def test_full_snils_caption_and_post_value_account_caption_supply_real_fields(self):
        snils = "123-456-789 01"
        declared = f"Страховой номер индивидуального лицевого счета {snils} (при наличии),"
        self.assert_span(declared, "SNILS", snils)
        account = "123450000067890"
        self.assert_span(f"на счет {account}\n(указывается номер счета получателя пенсии)", "BANK_ACCOUNT_RF", account)
        self.assertFalse(any(f.kind == "SENSITIVE" and f.entity == "BANK_ACCOUNT_RF"
                             for f in source_fields(f"на счет {account}")))
        self.assert_visible(f"на счет {account}", account)

    def assert_span(self, text, entity, value):
        self.assertTrue(any(r.entity_type == entity and text[r.start:r.end] == value for r in self.analyze(text)), (entity, value))

    def assert_covered(self, text, entity, value):
        start = text.index(value)
        covered = {i for r in self.analyze(text) if r.entity_type == entity for i in range(r.start, r.end)}
        self.assertTrue(all(i in covered for i in range(start, start + len(value)) if text[i].isalnum()), (entity, value))

    def assert_visible(self, text, value):
        self.assertIn(value, text)
        results = self.analyze(text)
        for match in re.finditer(re.escape(value), text):
            self.assertFalse(any(r.start < match.end() and match.start() < r.end for r in results), value)


    def native_name_grammar(self):
        from types import SimpleNamespace
        from natasha.extractors import Extractor
        from natasha.grammars.name import FIRST_MIDDLE_LAST, LAST_FIRST_MIDDLE, Name
        from yargy import or_

        if not hasattr(type(self), "native_names"):
            morph = next(r.morph for r in self.analyzer.registry.recognizers if r.name == "SignedFieldRecognizer")
            grammar = Extractor(or_(FIRST_MIDDLE_LAST, LAST_FIRST_MIDDLE).interpretation(Name), morph)
            grammar.parser.tokenizer.remove_types("EOL")
            type(self).native_names = SimpleNamespace(name="SlovnetRecognizer", full_names=grammar)
        return self.native_names

    def native_sentence_artifacts(self, text, verb="Прошу", infinitive=None):
        import spacy
        from presidio_analyzer.nlp_engine import NlpArtifacts

        doc = spacy.blank("ru").make_doc(text)
        for token in doc:
            if token.text == verb:
                token.pos_ = "VERB"
                token.set_morph("VerbForm=Fin")
            elif token.text == infinitive:
                token.pos_ = "VERB"
                token.set_morph("VerbForm=Inf")
        return NlpArtifacts([], doc, [token.idx for token in doc], [], None, "ru")

    def native_result(self, text, value, entity="ORGANIZATION", owner="SlovnetRecognizer", score=.73):
        return RecognizerResult(entity, text.index(value), text.index(value) + len(value), score,
            recognition_metadata={RecognizerResult.RECOGNIZER_NAME_KEY: owner})

    def native_name_results(self, text):
        return [RecognizerResult("PERSON", m.start, m.stop, .85,
                    recognition_metadata={RecognizerResult.RECOGNIZER_NAME_KEY: "SlovnetRecognizer"})
                for m in self.native_name_grammar().full_names(text)
                if m.fact.first and m.fact.last and m.fact.middle]

    def actual_session(self):
        import importlib.util
        from pathlib import Path

        source = Path(__file__).resolve().parents[2] / "deploy/litellm-anonymizer/anonymizer_context.py"
        spec = importlib.util.spec_from_file_location("source_fields_actual_session", source)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module.Session(b"source-field-regression-secret-32-bytes", "actor", "context")

    def actual_mask(self, text, results, session=None):
        import ast
        import math
        from pathlib import Path

        source = Path(__file__).resolve().parents[2] / "deploy/litellm-anonymizer/guardrail.py"
        tree = ast.parse(source.read_text(encoding="utf-8"))
        owner = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "CorporateAnonymizer")
        method = next(node for node in owner.body if isinstance(node, ast.FunctionDef) and node.name == "_mask_spans")
        contract = next(node for node in tree.body if isinstance(node, ast.Assign)
                        and any(isinstance(target, ast.Name) and target.id == "_PUBLIC_OCCURRENCES" for target in node.targets))
        namespace = {"math": math}
        exec(compile(ast.Module(body=[contract, method], type_ignores=[]), str(source), "exec"), namespace)
        session = session if session is not None else self.actual_session()
        spans = [dict(start=r.start, end=r.end, entity_type=r.entity_type, score=r.score) for r in results]
        masked = namespace["_mask_spans"](None, text, spans, session)
        self.assertEqual(session.restore(masked), text)
        return masked

    def document_repeats(self, text, anchors, subjects=(), other=(), enhancer=None):
        import spacy
        from presidio_analyzer.nlp_engine import NlpArtifacts

        # Native annotations at the existing model boundary, without NER weights.
        doc = spacy.blank("ru").make_doc(text)
        for value, pos, dep, head_pos in subjects:
            token = next(token for token in doc if token.idx == text.rindex(value))
            token.pos_, token.dep_ = pos, dep
            token.head = doc[token.i + 1]
            token.head.pos_ = head_pos
        artifacts = NlpArtifacts([], doc, [token.idx for token in doc], [], None, "ru")
        raw = [RecognizerResult("ORGANIZATION", text.index(value), text.index(value) + len(value), .85,
               recognition_metadata={RecognizerResult.RECOGNIZER_NAME_KEY: "SpacyRecognizer"}) for value in anchors]
        raw.extend(other)
        output = (enhancer or SourceFieldContextEnhancer()).enhance_using_context(text, raw, artifacts, [])
        return output

    def test_company_core_does_not_override_independent_person(self):
        company, core = 'ООО «Учебный Атлас»', 'Учебный Атлас'
        text = f'{company} согласовало заявку. {core} передал материалы.'
        # The company core is ordinary; the independent person stays protected.
        person = RecognizerResult("PERSON", text.rindex("Атлас"), text.rindex("Атлас") + 5, .73)
        output = self.document_repeats(text, [company], other=[person])
        self.assertFalse(any(r.entity_type == "ORGANIZATION" for r in output))
        self.assertIn(person, output)
        self.assertEqual((person.entity_type, person.score), ("PERSON", .73))

    def test_document_potential_short_names_do_not_infer_meaning_from_pos_or_role(self):
        company = 'АО «Ручей Сервис»'
        for alias in ("Ручей", "Сервис"):
            for pos, dep, head in (("PROPN", "nsubj", "VERB"),
                                   ("NOUN", "nsubj", "VERB"),
                                   ("PROPN", "obj", "VERB"),
                                   ("PROPN", "nsubj", "NOUN")):
                with self.subTest(alias=alias, pos=pos, dep=dep, head=head):
                    text = f'{company} приняло заказ. {alias} передаёт материалы.'
                    output = self.document_repeats(text, [company], [(alias, pos, dep, head)])
                    self.assertEqual(output, [])

    def test_document_company_homographs_remain_visible(self):
        for company, ordinary in (('ООО «Учебная Практика»', 'обычная практика полезна. Практика показывает результат.'),
                                  ('АО «Медный Контур»', 'контур детали изменился. Контур ограничивает площадь.'),
                                  ('ПАО «Новый Проём»', 'Проёмы надо измерить; новый проём готов.'),
                                  ('ООО «Ручей Сервис»', 'Ручейки текут рядом.')):
            with self.subTest(company=company):
                text = f'{company} упомянуто в письме. {ordinary}'
                output = self.document_repeats(text, [company])
                self.assertEqual(output, [])
                self.assertEqual(self.actual_mask(text, output), text)

    def test_document_repeats_require_a_complete_real_org_legal_quote_anchor(self):
        for first, entity, end in (('ПЛАН «Учебный Атлас»', "ORGANIZATION", None),
                                   ('ООО «Учебный Атлас»', "PERSON", None),
                                   ('ООО «Учебный Атлас»', "ORGANIZATION", 12),
                                   ('ООО «Учебный Атлас"', "ORGANIZATION", None)):
            with self.subTest(first=first, entity=entity, end=end):
                text = first + '. Учебный Атлас передал материалы.'
                raw = RecognizerResult(entity, 0, end or len(first), .85,
                    recognition_metadata={RecognizerResult.RECOGNIZER_NAME_KEY: "SpacyRecognizer"})
                output = self.document_repeats(text, [], other=[raw])
                self.assertFalse(any(r.start >= len(first) for r in output))

    def test_document_short_forms_do_not_choose_between_shared_company_components(self):
        for companies, alias in ((['ООО «Ручей Сервис»', 'АО «Ручей Мост»'], "Ручей"),
                                 (['ООО «Сигнал»', 'АО «Сигнал»'], "Сигнал")):
            with self.subTest(companies=companies):
                text = '. '.join(companies) + f'. {alias} передаёт материалы.'
                output = self.document_repeats(text, companies, [(alias, "PROPN", "nsubj", "VERB")])
                self.assertFalse(any(r.start == text.rindex(alias) for r in output))
                self.assertEqual(output, [])

    def test_document_repeats_do_not_retype_a_separate_person(self):
        company, person = 'ООО «Учебный Атлас»', 'Атлас Игорь Петрович'
        text = f'{company}. {person} передаёт материалы.'
        start = text.index(person)
        raw = RecognizerResult("PERSON", start, start + len(person), .85)
        output = self.document_repeats(text, [company], [("Атлас", "PROPN", "nsubj", "VERB")], other=[raw])
        self.assertIn(raw, output)
        self.assertFalse(any(r.entity_type == "ORGANIZATION" and r.start >= start for r in output))

    def test_document_candidates_do_not_reach_an_earlier_occurrence_or_next_document(self):
        company, core = 'ООО «Лунный Атлас»', 'Лунный Атлас'
        enhancer = SourceFieldContextEnhancer()
        first = f'{core} передал материалы. {company} подтвердило заявку. {core} получило ответ.'
        output = self.document_repeats(first, [company], enhancer=enhancer)
        self.assertFalse(any(r.start == 0 for r in output))
        self.assertEqual(output, [])
        second = f'{core} передал материалы.'
        self.assertEqual(self.document_repeats(second, [], enhancer=enhancer), [])

    def test_explicit_org_alias_uses_source_known_bare_full_core_without_local_ner(self):
        company, core = 'АО «Медный Компас»', "Медный Компас"
        for clause, literal in (("использует сокращение мк", "мк"),
                                ("— сокращение ЯР", "ЯР"),
                                ('обозначается как «Команда Восток»', "Команда Восток")):
            for direct in (False, True):
                prefix = company if direct else f"{company} передало материалы. {core}"
                text = f"{prefix} {clause}. {literal} поставило оборудование."
                with self.subTest(clause=clause, direct=direct):
                    raw = self.native_result(text, company, score=.85)
                    before = (raw.start, raw.end, raw.entity_type, raw.score)
                    output = SourceFieldContextEnhancer().enhance_using_context(text, [raw], None, [])
                    self.assertEqual(output, [])
                    self.assertEqual((raw.start, raw.end, raw.entity_type, raw.score), before)
        for covered in (False, True):
            text = (f'Клиент подписал ранее. Обсуждены сроки с Клиентом. {company} использует сокращение «Клиент». '
                    'Документы подписаны Клиентом. Согласовано клиентом отдельно.')
            raw = self.native_result(text, company)
            start = text.index("Клиент", text.index("сокращение"))
            collision = RecognizerResult("PERSON", start, start + len("Клиент"), .71,
                recognition_metadata={RecognizerResult.RECOGNIZER_NAME_KEY: "SpacyRecognizer"})
            output = SourceFieldContextEnhancer().enhance_using_context(
                text, [raw, collision] if covered else [raw], None, [])
            with self.subTest(covered=covered):
                later = text.rindex("Клиентом")
                self.assertFalse(any(r.start == later and r.end == later + len("Клиентом") for r in output))
                for value in ("Клиент", "Клиентом", "клиентом"):
                    earlier = text.index(value)
                    self.assertFalse(any(r.start <= earlier < r.end for r in output))
                if covered:
                    self.assertIn(collision, output)
                    self.assertFalse(any(r.start == start and r.entity_type == "ORGANIZATION" for r in output))
        uppercase = 'ООО «КЛИЕНТ»'
        text = (f'{uppercase} приняло заявку. Подписано КЛИЕНТОМ. Обсудили сроки с Клиентом. '
                f'{company} использует сокращение «Клиент». Документы подписаны Клиентом.')
        output = self.document_repeats(text, [uppercase, company])
        self.assertEqual(output, [])
        earlier = text.index("Клиентом")
        self.assertFalse(any(r.start <= earlier < r.end for r in output))

    def test_explicit_org_alias_requires_full_known_core_and_closed_literal(self):
        company, core = 'АО «Медный Компас»', "Медный Компас"
        cases = ((f"{core} обозначается как ЯР.", []),
                 (f"{core} обозначается как ЯР. {company} передало материалы.", [company]),
                 (f"{company}. Компас обозначается как ЯР.", [company]),
                 (f"{company}. {core} обозначается как Новая организация для писем.", [company]),
                 (f"{company}. {core} использует сокращение ЯР-418.", [company]),
                 (f"{company} (далее — Исполнитель).", [company]))
        for text, anchors in cases:
            with self.subTest(text=text):
                output = self.document_repeats(text, anchors)
                for value in ("ЯР", "Новая", "Исполнитель"):
                    if value in text:
                        start = text.index(value)
                        self.assertFalse(any(r.start <= start and start + len(value) <= r.end for r in output))

    def test_company_alias_and_legacy_marker_do_not_mask_order_ids(self):
        company, core, alias = 'АО «Медный Компас»', "Медный Компас", "ЯР"
        text = (f"{alias} указан ранее. {company}. {core} использует сокращение {alias}. {alias} поставило материалы. "
                f"Код заказа: {alias}-418; без подписи {alias}-519; {alias} — обычное учебное условие.")
        output = self.document_repeats(text, [company])
        self.assertEqual(output, [])
        self.assertEqual(self.actual_mask(text, output), text)
        self.assertEqual(self.document_repeats(f"{core} обозначается как {alias}.", []), [])
        # A restored legacy organization marker must not introduce new organization
        # masks inside a future order ID.
        session = self.actual_session()
        marker = session.token(alias, "ORGANIZATION")
        following = f"Код заказа: {alias}-418"
        payload = session.known_recognizers([following])
        self.assertEqual(payload, [])
        self.assertEqual(self.analyzer.analyze(following, "ru"), [])
        self.assertEqual(session.restore(marker), alias)

    def test_explicit_org_alias_preserves_raw_owner_and_ambiguous_orgs(self):
        first, second = 'АО «Медный Компас»', 'ООО «Льняной Мост»'
        text = f"{first}. {second}. Медный Компас обозначается как ЯР. Льняной Мост — сокращение ЛМ."
        raw = self.native_result(text, "ЯР", "PERSON", "SpacyRecognizer", .71)
        output = self.document_repeats(text, [first, second], other=[raw])
        self.assertIn(raw, output)
        self.assertEqual((raw.start, raw.end, raw.entity_type, raw.score), (text.index("ЯР"), text.index("ЯР") + 2, "PERSON", .71))
        self.assertFalse(any(r.entity_type == "ORGANIZATION" and r.start == raw.start for r in output))
        self.assertFalse(any(r.entity_type == "ORGANIZATION" for r in output))
        companies = ['АО «Учебный Мост»', 'ООО «Учебный Мост»']
        text = f"{companies[0]}. {companies[1]}. Учебный Мост обозначается как УМ."
        self.assertFalse(any(text[r.start:r.end] == "УМ" for r in self.document_repeats(text, companies)))

    def test_email_syntax_does_not_depend_on_public_suffix(self):
        for email in ("regression+qa@unit.example.invalid", "robot@private.test", "support@sample.org"):
            with self.subTest(email=email):
                self.assert_span(f"Почта: {email}.", "EMAIL_ADDRESS", email)

    def test_signed_grouped_and_wrapped_ocr_keep_unicode_offsets(self):
        values = (("ИНН", "INN_RU", "8724 651 093"), ("КПП", "KPP_RU", "5623 01 842"), ("Паспорт", "PASSPORT_RF", "37 82\n938271"))
        for label, entity, value in values:
            with self.subTest(entity=entity):
                text = f"🙂 {label}:\n{value}; Сумма: 2500"
                if entity == "KPP_RU":
                    self.assert_visible(text, value)
                else:
                    self.assert_span(text, entity, value)
                self.assertFalse(any("2500" in text[r.start:r.end] for r in self.analyze(text)))

    def test_source_local_policy_applies_to_ready_card_and_bank_rules(self):
        for value, entity, sensitive in (("4532015112830366", "CREDIT_CARD", "Номер карты"), ("40702810912345678901", "BANK_ACCOUNT_RF", "Р/с")):
            text = f"Код комплекта: {value}; {sensitive}: {value}"
            with self.subTest(entity=entity):
                first = text.index(value)
                self.assertFalse(any(r.start < first + len(value) and first < r.end for r in self.analyze(text)))
                self.assert_span(text, entity, value)

    def test_declared_card_number_bank_qualifier_keeps_invalid_valid_and_ocr_values(self):
        # The invalid PAN is a now-seen regression from the preserved first FAIL.
        values = ('4276 3805 7219 6048', '4532015112830366', '4276 38O5 7219 6048')
        for label in ('Номер карты', 'Номер банковской карты'):
            for value in values:
                with self.subTest(label=label, value=value):
                    text = f'{label}: {value}'
                    self.assert_span(text, 'CREDIT_CARD', value)

    def test_card_number_bank_qualifier_does_not_claim_unsigned_or_business_numbers(self):
        invalid = '4276380572196048'
        valid = '4532015112830366'
        for text in (invalid, f'Номер заказа: {invalid}', f'Код комплекта: {invalid}',
                     f'Номер заказа: {valid}', f'Код комплекта: {valid}',
                     'Номер партии: 84000321098765432109'):
            with self.subTest(text=text):
                self.assertFalse(any(r.entity_type == 'CREDIT_CARD' for r in self.analyze(text)))

    def test_card_number_bank_qualifier_stops_before_next_signed_field(self):
        value, ordinary = '4276 3805 7219 6048', '84000321098765432109'
        for separator in ('; ', '\n'):
            with self.subTest(separator=separator):
                text = f'Номер банковской карты: {value}{separator}Номер заказа: {ordinary}'
                cards = [r for r in self.analyze(text) if r.entity_type == 'CREDIT_CARD']
                self.assertEqual([(r.start, r.end) for r in cards],
                                 [(text.index(value), text.index(value) + len(value))])
                self.assert_span(text, 'CREDIT_CARD', value)

    def test_full_sensitive_account_header_wins_over_inner_document_word(self):
        value = "40817810212345678904"
        self.assert_span(f"Лицевой счёт: {value}", "BANK_ACCOUNT_RF", value)
        self.assert_span(f"Корреспондентский счёт: {value}", "BANK_ACCOUNT_RF", value)
        self.assert_span(f"Расчётный счёт: {value}", "BANK_ACCOUNT_RF", value)

    def test_blank_signed_requisites_remain_visible(self):
        blank, account = "________", "40817 810 2 ОООО 00421"
        for text in (f"Р/с: {blank}\nК/с: {blank}\nБанковский счёт: {account}",
                     f"Р/с\tК/с\tБанковский счёт\n{blank}\t{blank}\t{account}"):
            with self.subTest(text=text):
                results = self.analyze(text)
                self.assertTrue(any(r.entity_type == "BANK_ACCOUNT_RF" and text[r.start:r.end] == account
                                    for r in results))
                masked = self.actual_mask(text, results)
                self.assertEqual(masked.count(blank), 2)
                self.assertEqual(masked.count("[["), 1)
                self.assertIn("[[ACC:", masked)
                self.assertNotIn(account, masked)
        self.assertEqual(self.analyzer.analyze("___ - /", "ru", context=["account"]), [])

    def test_unvalidated_bank_pattern_requires_its_own_account_context(self):
        value = "40817810654321098765"
        for ordinary in (value, f"Код группы сборки {value}", f"Испытательный прибор № {value}", f"Код изделия | План\n{value} | 80"):
            text = f"Р/с: {value}\n\n{ordinary}"
            with self.subTest(ordinary=ordinary):
                hits = [r for r in self.analyze(text) if r.entity_type == "BANK_ACCOUNT_RF"]
                self.assertEqual([(r.start, r.end) for r in hits], [(text.index(value), text.index(value) + len(value))])
        self.assertFalse(any(r.entity_type == "BANK_ACCOUNT_RF" for r in self.analyze(value)))

    def test_individual_payment_order_declares_only_its_same_row_account(self):
        inn, account = "990000000041", "40817810000000000617"
        bank, order = "30101810000000000001", "12000000000000000007"
        row = f"ИНН {inn}    КПП    Сч. № {account}"
        text = (f"БИК 123456789    Сч. № {bank}\nБанк получателя\n{row}\n"
                f"Сумма: {order} руб.\nКод заказа: {order}")
        start = text.index(account)
        for results in (SignedFieldRecognizer().analyze(text, ["BANK_ACCOUNT_RF"]), self.analyze(text)):
            self.assertEqual([(r.start, r.end) for r in results if r.entity_type == "BANK_ACCOUNT_RF"],
                             [(start, start + len(account))])
        self.assertFalse(any(entity == "PUBLIC_BANK_ACCOUNT_RF" for entity, _ in self.public_occurrences(text)))
        for unsigned in (
            f"Сч. № {account}",
            row.replace("КПП    ", "КПП 123456789    "),
            row.replace(inn, "990000000042"),
            row.replace("КПП    ", "КПП\n"),
            row.replace(account, account + "0"),
            row.replace("Сч. №", "Заказ №"),
        ):
            with self.subTest(unsigned=unsigned):
                self.assertFalse(any(r.entity_type == "BANK_ACCOUNT_RF" for r in self.analyze(unsigned)))

    def test_payment_operation_code_bounds_the_previous_name(self):
        prefix = "ИП Иванов Иван Иванович"
        for caption, signed in (("Вид оп. 01", True), ("Вид операции 01", False), ("Вид оп. отсутствует", False)):
            with self.subTest(caption=caption):
                text = prefix + " " * 47 + caption + "   Срок плат."
                header = text.index("Вид")
                broad = RecognizerResult("PERSON", 3, header + len("Вид"), 0.99, recognition_metadata={
                    RecognizerResult.RECOGNIZER_NAME_KEY: "SlovnetRecognizer",
                })
                self.assertEqual([text[f.start:f.end] for f in source_fields(text) if f.kind == "BUSINESS"],
                                 ["01"] if signed else [])
                results = SourceFieldContextEnhancer().enhance_using_context(text, [broad], None, [])
                expected_end = len(prefix) if signed else header + len("Вид")
                self.assertEqual([(r.start, r.end) for r in results if r.entity_type == "PERSON"],
                                 [(3, expected_end)])

    def test_generic_account_context_retains_only_ready_bank_format(self):
        value = "30101810987654321098"
        for heading in ("Счёт:", "Счет №", "Счёт", "Счёт:\n", "Банк:", "Банк:\n", "Счёт —", "Банк –"):
            with self.subTest(heading=heading):
                self.assert_span(f"{heading} {value}", "BANK_ACCOUNT_RF", value)
        for value in ("12345", "12  34О  567", "40817 810 65432 1098765"):
            for heading in ("Счёт:", "Счёт —", "Банк –"):
                with self.subTest(value=value, heading=heading):
                    self.assertFalse(any(r.entity_type == "BANK_ACCOUNT_RF" for r in self.analyze(f"{heading} {value}")))

    def test_inline_bank_reference_does_not_declare_payment_deadline(self):
        for text in (
            "Оплату перечислить на расчётный счёт исполнителя не позднее 15-го числа.",
            "Оплату перечислить на\nрасчётный счёт исполнителя не позднее 1 (одного) рабочего дня.",
        ):
            with self.subTest(text=text):
                self.assertFalse(any(result.entity_type == "BANK_ACCOUNT_RF" for result in self.analyze(text)))

        for text, value in (
            ("Оплату перечислить на расчётный счёт исполнителя 17.", "17"),
            ("Указан расчётный счёт исполнителя 19-А.", "19"),
            ("Выбран способ оплаты; расчётный счёт исполнителя 19-А.", "19"),
            ("Указаны реквизиты (расчётный счёт исполнителя 19-А).", "19"),
            ("1) расчётный счёт исполнителя 19-А", "19"),
            ("Реквизиты — расчётный счёт исполнителя 19-А.", "19"),
            ("Расчётный счёт исполнителя: 18-А", "18-А"),
            ("Перечислить на Л/с 19-А", "19-А"),
            ("В заявлении указан Л/с сотрудника 7 (семь) дней назад.", "7"),
        ):
            with self.subTest(text=text):
                self.assert_span(text, "BANK_ACCOUNT_RF", value)

    def test_qualified_account_context_keeps_only_its_ready_native_value(self):
        value = "40702810987654321098"
        for heading in ("Счёт получателя:", "Счёт отдела расчётов :", "Счёт для возврата:"):
            text = f"Средства перечислить на {heading} {value}; позднее указан другой номер {value}."
            with self.subTest(heading=heading):
                hits = [r for r in self.analyze(text) if r.entity_type == "BANK_ACCOUNT_RF"]
                self.assertEqual([(r.start, r.end, r.score) for r in hits],
                                 [(text.index(value), text.index(value) + len(value), .3)])
                # Ambiguous account wording still supplies context only. The
                # ready bank recognizer owns the result and its native format.
                self.assertEqual(SignedFieldRecognizer().analyze(text, ["BANK_ACCOUNT_RF"]), [])

    def test_qualified_account_context_does_not_declare_short_or_ocr_values(self):
        for value in ("12345", "40702 810 98765 4321098", "407028109876543210О8"):
            with self.subTest(value=value):
                text = f"Счёт отдела расчётов: {value}."
                self.assertFalse(any(r.entity_type == "BANK_ACCOUNT_RF" for r in self.analyze(text)))
        value = "40702810987654321098"
        for heading in ("Счёт на оплату:", "Код заказа:", "Счёт получателя"):
            with self.subTest(heading=heading):
                text = f"{heading} {value}."
                self.assertFalse(any(r.entity_type == "BANK_ACCOUNT_RF" for r in self.analyze(text)))

    def test_bank_context_json_key_and_business_precedence_are_source_local(self):
        value = "40702810654321098765"
        for key in ("Счёт", "Банк", "Р/с", "Банковский счёт владельца"):
            with self.subTest(key=key):
                hits = self.analyzer.analyze(value, "ru", context=[key])
                self.assertTrue(any(r.entity_type == "BANK_ACCOUNT_RF" and r.start == 0 and r.end == len(value) for r in hits))
        for key in ("Счёт на оплату", "Код изделия"):
            with self.subTest(key=key):
                self.assertFalse(any(r.entity_type == "BANK_ACCOUNT_RF" for r in self.analyzer.analyze(value, "ru", context=[key])))
        self.assertFalse(any(r.entity_type == "BANK_ACCOUNT_RF" for r in self.analyzer.analyze("12345", "ru", context=["Счёт"])))
        text = f"Счёт на оплату № {value}; Счёт: {value}, другой номер {value}"
        hits = [r for r in self.analyze(text) if r.entity_type == "BANK_ACCOUNT_RF"]
        start = text.index(value, text.index(value) + 1)
        self.assertEqual([(r.start, r.end) for r in hits], [(start, start + len(value))])
        text = f"Банк: {value}, другой номер {value}"
        hits = [r for r in self.analyze(text) if r.entity_type == "BANK_ACCOUNT_RF"]
        self.assertEqual([(r.start, r.end) for r in hits], [(text.index(value), text.index(value) + len(value))])
        self.assert_visible("Банк: АО «Тестовый стенд»", "АО «Тестовый стенд»")
        self.assert_span(f"Банк | Сумма\n{value} | 100", "BANK_ACCOUNT_RF", value)

    def test_known_bank_value_does_not_require_a_new_source_label(self):
        from field_context import known_value_recognizer

        value = "40702810654321098765"
        hits = self.analyzer.analyze(value, "ru", ad_hoc_recognizers=[known_value_recognizer("BANK_ACCOUNT_RF", [value])])
        self.assertTrue(any(r.entity_type == "BANK_ACCOUNT_RF" and r.start == 0 and r.end == len(value) for r in hits))

    def test_company_field_stops_before_a_separately_signed_director(self):
        text = "Поставщик: ООО «Пробный узел», директор Серов Виктор Семёнович."
        self.assert_visible(text, "ООО «Пробный узел»")
        self.assertFalse(any("директор" in text[r.start:r.end] for r in self.analyze(text)))

    def test_checksum_valid_inn_same_value_different_field_and_bare_leaf(self):
        value = next(f"340507381{d}" for d in range(10) if inn10(f"340507381{d}"))
        text = f"Код каталога: {value}; ИНН: {value}"
        spans = [r for r in self.analyze(text) if r.entity_type == "INN_RU"]
        self.assertEqual(spans, [])
        self.assert_visible(value, value)
        self.assert_visible(f"Реквизиты заказчика {value}", value)
        self.assert_span(f"ИНН физлица: {value}", "INN_RU", value)

    def test_full_name_caption_is_not_part_of_the_signer(self):
        name = "Иванов Иван Иванович"
        for label in ("Ф. И. О. ", "Ф.И.О.: ", "ФИО\n"):
            with self.subTest(label=label):
                text = label + name
                raw = self.native_result(text, text, "PERSON")
                output = SourceFieldContextEnhancer().enhance_using_context(
                    text, [raw], None, self.analyzer.registry.recognizers)
                self.assertEqual([text[r.start:r.end] for r in output], [name])
        signer = "Ф. И. Орлов"
        raw = self.native_result(signer, signer, "PERSON")
        output = SourceFieldContextEnhancer().enhance_using_context(
            signer, [raw], None, self.analyzer.registry.recognizers)
        self.assertEqual([signer[r.start:r.end] for r in output], [signer])
        for heading in ("№п/п  Ф.И.О. кандидата", "(Ф.И.О. представителя)"):
            raw = self.native_result(heading, "Ф.И.", "PERSON")
            self.assertFalse(SourceFieldContextEnhancer().enhance_using_context(
                heading, [raw], None, self.analyzer.registry.recognizers))

    def test_full_name_caption_preserves_native_people_and_role(self):
        first, second = "Иванов Иван Иванович", "Петров Петр Петрович"
        for tail, names in ((" - представитель поставщика", [first]), (" и " + second, [first, second])):
            text = "ФИО " + first + tail
            raw = self.native_name_results(text) + self.analyze(text)
            output = SourceFieldContextEnhancer().enhance_using_context(
                text, raw, None, self.analyzer.registry.recognizers)
            self.assertEqual([text[r.start:r.end] for r in output], names)

    def test_full_name_cell_keeps_separate_native_signers_and_single_name_fallback(self):
        first, second = "Иванов Иван Иванович", "Петров Петр Петрович"
        third = "Серов Виктор Семёнович"
        recognizers = [*self.analyzer.registry.recognizers, self.native_name_grammar()]
        for people, value in (([first, second], f"{first} и {second}"),
                              ([first, second], f"{first}, {second}."),
                              ([first, second, third], f"{first}, {second} и {third}")):
            text = f"| ФИО | Роль |\n|---|---|\n| {value} | Подписанты |"
            raw = self.native_name_results(text) + self.analyze(text)
            raw.append(self.native_result(text, value, "PERSON", "SpacyRecognizer"))
            crossing = value[:value.index(second) + len("Петров")]
            raw.append(self.native_result(text, crossing, "PERSON", "SpacyRecognizer"))
            output = SourceFieldContextEnhancer().enhance_using_context(text, raw, None, recognizers)
            session = self.actual_session()
            masked = self.actual_mask(text, output, session)
            self.assertEqual([text[r.start:r.end] for r in output], people)
            self.assertEqual(masked, session.mask_known(text))
            self.assertEqual(session.mask_known(second), session.token(second, "PERSON"))
        self.assert_span("| ФИО | Роль |\n| Трофимова | Подписант |", "PERSON", "Трофимова")
        for value in (f"{first}, Трофимова, {second} и {third}",
                      f"{first}; {second} и Трофимова и {third}",
                      f"{first} И {second} и {third}", f"{first} и {second} А {third}"):
            text = f"| ФИО | Роль |\n| {value} | Подписанты |"
            raw = [self.native_result(text, name, "PERSON") for name in (first, second, third)]
            output = SourceFieldContextEnhancer().enhance_using_context(
                text, [*raw, *self.analyze(text)], None, recognizers)
            session = self.actual_session()
            masked = self.actual_mask(text, output, session)
            for name in (first, second, third):
                self.assertIn(session.token(name, "PERSON"), masked)
            unknown = "Трофимова" if "Трофимова" in value else ("И" if " И " in value else "А")
            self.assertIn(session.token(unknown, "PERSON"), masked)

    def test_confirmed_name_pairs_and_session_survive_cell_punctuation(self):
        from field_context import known_value_recognizer

        first, second = "Иван Иванов", "Пётр Петров"
        text = f"| ФИО | Роль |\n|---|---|\n| {first}, {second} | Подписанты |"
        raw = [self.native_result(text, person, "PERSON") for person in (first, second)]
        for result in raw:
            result.recognition_metadata["name_pair"] = True
        output = SourceFieldContextEnhancer().enhance_using_context(
            text, [*raw, *self.analyze(text)], None, self.analyzer.registry.recognizers)
        session = self.actual_session()
        masked = self.actual_mask(text, output, session)
        self.assertEqual([text[r.start:r.end] for r in output], [first, second])
        for suffix in (".", "!", "; Трофимова!"):
            following = text.replace(second, second + suffix)
            known = [known_value_recognizer(p["supported_entity"], p["deny_list"], name=f"KnownSession{i}")
                     for i, p in enumerate(session.known_recognizers([following]))]
            raw = self.analyzer.analyze(following, "ru", ad_hoc_recognizers=known)
            broad = self.native_result(following, f"{first}, {second}{suffix}", "PERSON")
            output = SourceFieldContextEnhancer().enhance_using_context(
                following, [*raw, broad], None, self.analyzer.registry.recognizers)
            actual = self.actual_mask(following, output, session)
            if "Трофимова" in suffix:
                suffix = "; " + session.token("Трофимова", "PERSON") + "!"
            self.assertEqual(actual, masked.replace(" | Подписанты", suffix + " | Подписанты"))

        # Crossing known spans do not identify independent people.
        value = f"{first}, {second}"
        crossing = [self.native_result(text, part, "PER", "KnownSession0")
                    for part in (first + ", Пётр", second)]
        output = SourceFieldContextEnhancer().enhance_using_context(
            text, [*crossing, *self.analyze(text)], None, self.analyzer.registry.recognizers)
        self.assertIn(session.token(value, "PERSON"), self.actual_mask(text, output, session))

    def test_label_own_line_and_multiline_address_with_boundary(self):
        company = "Северная испытательная компания"
        address = "654321, Новая область,\nг. Испытательный, ул. Пробная,\nд. 42, корпус 7"
        text = f"Организация:\n{company}\nАдрес доставки:\n{address}.\nИНН: 8724651093\nСумма: 1800"
        self.assert_visible(text, company)
        self.assert_visible(text, address)
        self.assertFalse(any("1800" in text[r.start:r.end] for r in self.analyze(text)))

    def test_inline_child_heading_does_not_borrow_the_next_line_for_its_parent(self):
        phone, email, account = "+7 (999) 246-80-12", "boundary@example.org", "40702810654321098765"
        text = (f"Контакт получателя: телефон {phone}, e-mail {email}. "
                f"Расчётный счёт исполнителя: {account}.\nОсмотр завершён завтра.")
        self.assertFalse(any(f.kind == "PERSON" for f in source_fields(text)))
        self.assert_covered(text, "PHONE_RF", phone)
        self.assert_covered(text, "EMAIL_ADDRESS", email)
        self.assert_covered(text, "BANK_ACCOUNT_RF", account)
        masked = self.actual_mask(text, self.analyze(text))
        for label in ("Контакт получателя: телефон ", ", e-mail ", "Расчётный счёт исполнителя: "):
            self.assertIn(label, masked)
        for value in (phone, email, account):
            self.assertNotIn(value, masked)
        self.assertIn("Осмотр завершён завтра.", masked)
        # A physically standalone heading still owns its next source line.
        person = "Виктор Леонидович Громов"
        standalone = f"Контактное лицо:\n{person}\nСумма: 2500"
        self.assert_span(standalone, "PERSON", person)
        self.assertFalse(any("2500" in standalone[r.start:r.end] for r in self.analyze(standalone)))
        for heading, value, entity in (("Общий телефон организации", phone, "PHONE_RF"),
                                       ("Общая почта организации", email, "EMAIL_ADDRESS"),
                                       ("Расчётный счёт организации", account, "BANK_ACCOUNT_RF")):
            with self.subTest(heading=heading):
                text = f"{heading}: {value}"
                self.assert_covered(text, entity, value)
                masked = self.actual_mask(text, self.analyze(text))
                self.assertIn(f"{heading}: ", masked)
                self.assertNotIn(value, masked)

    def test_complete_quoted_company_bounds_prose_without_a_later_person(self):
        company, recipient = 'ООО «Учебная форма»', 'АО «Пробный получатель»'
        for heading in ("Плательщик", "Поставщик:"):
            text = f"{heading} {company} просит получателя {recipient} вернуть 2750 руб. по заказу AB-150."
            with self.subTest(heading=heading):
                field = next(f for f in source_fields(text) if f.kind == "ORGANIZATION")
                self.assertEqual(text[field.start:field.end], company)
                self.assert_visible(text, company)
                # Retain representative raw DTOs at the native context seam:
                # one crossing ORG and a distinct second company, no PERSON.
                start, other_start = text.index(company), text.index(recipient)
                raw = RecognizerResult("ORGANIZATION", start, len(text) - 1, .85)
                other = RecognizerResult("ORGANIZATION", other_start, other_start + len(recipient), .73)
                output = SourceFieldContextEnhancer().enhance_using_context(text, [raw, other], None, [])
                self.assertEqual(output, [])
                self.assertEqual(self.actual_mask(text, output), text)
                self.assertEqual((raw.entity_type, raw.score, other.entity_type, other.score),
                                 ("ORGANIZATION", .85, "ORGANIZATION", .73))

    def test_standalone_quoted_company_bounds_crossing_native_org_at_its_line(self):
        company = 'АО «Пробная мастерская»'
        text = f'  {company} \t\r\nРЕЕСТР: февраль–апрель; подразделение Ж-728'
        start = text.index(company)
        for owner in ('SpacyRecognizer', 'SlovnetRecognizer'):
            with self.subTest(owner=owner):
                raw = RecognizerResult('ORGANIZATION', start, len(text), .85,
                    recognition_metadata={RecognizerResult.RECOGNIZER_NAME_KEY: owner})
                output = SourceFieldContextEnhancer().enhance_using_context(text, [raw], None, [])
                self.assertEqual(output, [])
                self.assertEqual(self.actual_mask(text, output), text)
                self.assertEqual((raw.entity_type, raw.score), ('ORGANIZATION', .85))

    def test_standalone_company_limit_keeps_following_independent_private_witnesses(self):
        company, second = 'АО «Пробная мастерская»', 'ООО «Учебная пристань»'
        person, account = 'Карпов Артём Викторович', '40702810765432109876'
        text = (f'{company}\nРЕЕСТР: февраль–апрель; подразделение Ж-728\n'
                f'{person}\nР/с: {account}\n{second}')
        raw = self.native_result(text, text, 'ORGANIZATION', 'SpacyRecognizer')
        other = [self.native_result(text, person, 'PERSON', 'SlovnetRecognizer'),
                 self.native_result(text, second, 'ORGANIZATION', 'SpacyRecognizer')]
        signed = SignedFieldRecognizer().analyze(text, ['BANK_ACCOUNT_RF'])
        for result in signed:
            result.recognition_metadata = {RecognizerResult.RECOGNIZER_NAME_KEY: 'SignedFieldRecognizer'}
        output = SourceFieldContextEnhancer().enhance_using_context(text, [raw, *other, *signed], None, [])
        self.assertNotIn(raw, output)
        self.assertIn(other[0], output)
        self.assertNotIn(other[1], output)
        self.assertEqual((other[0].start, other[0].end), (text.index(person), text.index(person) + len(person)))
        self.assertTrue(any(r.entity_type == 'BANK_ACCOUNT_RF' and (r.start, r.end) ==
                            (text.index(account), text.index(account) + len(account)) for r in output))

    def test_standalone_company_limit_retains_known_and_decoded_private_values(self):
        company = 'АО «Пробная мастерская»'
        text = f'{company}\nОтделение Северного узла'
        for owner in ('KnownSourceValues', 'KnownSession0'):
            with self.subTest(owner=owner):
                raw = self.native_result(text, text, 'ORGANIZATION', 'SpacyRecognizer')
                known = self.native_result(text, text, 'ORGANIZATION', owner, 1.0)
                output = SourceFieldContextEnhancer().enhance_using_context(text, [raw, known], None, [])
                self.assertIn(known, output)
                self.assertEqual((known.start, known.end, known.score), (0, len(text), 1.0))
        for key in ('legal_name', 'short_name'):
            with self.subTest(key=key):
                raw = self.native_result(text, text, 'ORGANIZATION', 'SpacyRecognizer')
                declared = SignedFieldRecognizer().enhance_using_context(text, [], [], None, context=[key])
                output = SourceFieldContextEnhancer().enhance_using_context(text, [raw, *declared], None, [], context=[key])
                self.assertEqual(output, [])

    def test_standalone_company_limit_does_not_clip_multiline_or_quoted_prose(self):
        cases = (('АО «Пробная\nмастерская»\nОтделение узла', 0),
                 ('Обсудили АО «Пробная мастерская»\nОтделение узла', len('Обсудили ')),
                 ('АО «Пробная мастерская» направило письмо\nОтделение узла', 0),
                 ('«Пробная мастерская»\nОтделение узла', 0))
        for text, start in cases:
            with self.subTest(text=text):
                raw = RecognizerResult('ORGANIZATION', start, len(text), .85,
                    recognition_metadata={RecognizerResult.RECOGNIZER_NAME_KEY: 'SpacyRecognizer'})
                output = SourceFieldContextEnhancer().enhance_using_context(text, [raw], None, [])
                self.assertEqual(output, [])
                self.assertEqual(self.actual_mask(text, output), text)

    def test_account_row_types_party_cells_only_and_keeps_column_positions(self):
        left, right, other = "40702810654321098765", "40702810654321098766", "40702810654321098767"
        text = ("| Реквизит | Покупатель | Поставщик | Примечание |\n|---|---|---|---|\n"
                f"| Р/с | {left} | {right} | {other} |\n"
                f"| К/с | {right} | | |\n"
                f"| Р/с | | Р/с: {left} | |\n"
                f"| Номер заказа | {other} | | |")
        accounts = sorted((r.start, r.end) for r in self.analyze(text) if r.entity_type == "BANK_ACCOUNT_RF")
        self.assertEqual(accounts, [(m.start(), m.end()) for m in re.finditer(f"{left}|{right}", text)])

        for titles in ("Покупатель | Поставщик", "Арендодатель | Арендатор", "ООО „Альфа“ | ООО „Бета“"):
            with self.subTest(titles=titles):
                text = (f"| Реквизит | {titles} | Примечания | Номер заказа |\n|---|---|---|---|---|\n"
                        f"| Р/с: | {left} | {right} | 42 | {other} |\n"
                        f"| К/с | Заказ № 42 | Р/с: {left} | | |")
                accounts = sorted((r.start, r.end) for r in self.analyze(text) if r.entity_type == "BANK_ACCOUNT_RF")
                self.assertEqual(accounts, [(m.start(), m.end()) for m in re.finditer(f"{left}|{right}", text)])

    def test_pipe_and_tsv_columns_keep_empty_cells_and_repeated_offsets(self):
        for separator in ("|", "\t"):
            lines = [separator.join(("Компания", "Представитель", "Роль", "Сумма")), separator.join(("Тестовая мастерская", "Зотов Пётр Ильич", "исполнитель", "3405073817")), separator.join(("Тестовая мастерская", "", "заказчик", "3405073817"))]
            text = "\n".join(lines)
            with self.subTest(separator=separator):
                results = self.analyze(text)
                organizations = [r for r in results if r.entity_type == "ORGANIZATION"]
                self.assertEqual(organizations, [])
                self.assert_visible(text, "Тестовая мастерская")
                self.assert_span(text, "PERSON", "Зотов Пётр Ильич")
                self.assertFalse(any(text[r.start:r.end] in {"заказчик", "исполнитель", "3405073817"} for r in results))

    def test_wide_adjacent_caption_binds_its_own_value_without_rebuilding_split_heading(self):
        correspondent, other = "30101810987654321098", "40702810654321098765"
        text = ("🙂\n| ПАО «Учебный банк», 2026 | КПП | 123456789 |\n|---|---|---|\n"
                f"| Банк получателя | Кор. счет | {correspondent} (RUB) |\n"
                f"| ИНН 1234567890 КПП 123456789 | Расчетный | {other} |\n"
                "| Получатель | счет | |")
        fields = source_fields(text)
        self.assertEqual([(f.start, f.end) for f in fields if f.entity == "BANK_ACCOUNT_RF"],
                         [(text.index(correspondent), text.index(correspondent) + len(correspondent))])
        first_row = text.index("| ПАО")
        self.assertFalse(any(f.kind == "HEADER" and f.start == first_row and
                             f.end == text.index("\n", first_row) for f in fields))
        masked = self.actual_mask(text, self.analyze(text))
        self.assertNotIn(correspondent, masked)
        for ordinary in ("Кор. счет", "(RUB)", "Расчетный", "счет", other):
            self.assertIn(ordinary, masked)
        wrapped = correspondent[:10] + "<br>" + correspondent[10:]
        text = f"| метка | Кор. счет | {wrapped} (RUB), {other} (руб.) | Сумма | 60 000 руб. |"
        hits = self.analyze(text)
        self.assertEqual([text[r.start:r.end] for r in sorted(hits, key=lambda r: r.start)
                          if r.entity_type == "BANK_ACCOUNT_RF"], [wrapped, other])
        masked = self.actual_mask(text, hits)
        for public in ("(RUB)", "(руб.)", "60 000 руб."):
            self.assertIn(public, masked)

    def test_filled_requisite_cells_do_not_label_the_other_party_column(self):
        treasury = "03214643000000001234"
        correspondent = "30101810987654321098"
        email = "contracts@example.org"
        text = ("| Реквизиты поставщика | Реквизиты покупателя |\n"
                "| --- | --- |\n"
                f"| Казначейский счет {treasury} | Банк: Учебное отделение |\n"
                f"| Корреспондентский счет {correspondent} | Примечание |\n"
                f"| Тел (912) 345-67-89, факс (912) 345-67-90 | Эл. почта: {email} |")
        fields = source_fields(text)
        sensitive = {(f.entity, text[f.start:f.end]) for f in fields if f.kind == "SENSITIVE"}
        self.assertIn(("BANK_ACCOUNT_RF", correspondent), sensitive)
        self.assertIn(("EMAIL_ADDRESS", email), sensitive)
        self.assertFalse(any(f.entity == "PHONE_RF" and f.end > text.index("Эл. почта") for f in fields))

    def test_wide_nonbank_values_keep_native_privacy_and_business_cells(self):
        person, phone, ordinary = "Громов Виктор Леонидович", "+7 912 345-67-89", "40702810654321098765"
        for separator in ("|", "\t"):
            text = separator.join(("метка", "ФИО", person, "Телефон", phone, "Номер заказа", ordinary))
            with self.subTest(separator=separator):
                # Preserve observations from the existing native name grammar
                # and phone recognizer alongside legacy plain-field semantics.
                names = SourceFieldContextEnhancer().enhance_using_context(
                    text, self.native_name_results(text), None, self.analyzer.registry.recognizers)
                self.assertTrue(any(r.entity_type == "PERSON" and text[r.start:r.end] == person for r in names))
                hits = self.analyze(text)
                self.assertTrue(any(r.entity_type == "PHONE_RF" and text[r.start:r.end] == phone for r in hits))
                masked = self.actual_mask(text, [*hits, *names])
                self.assertNotIn(person, masked)
                self.assertNotIn(phone, masked)
                self.assertIn(ordinary, masked)
                self.assertIn("метка", masked)
                self.assertFalse(any(r.entity_type == "BANK_ACCOUNT_RF" for r in hits))
                for caption in ("Счет на оплату", "Номер заказа", "Сумма", "Примечание"):
                    control = separator.join(("метка", caption, ordinary))
                    self.assertFalse(any(r.entity_type == "BANK_ACCOUNT_RF" for r in self.analyze(control)))
                    self.assert_visible(control, ordinary)

    def test_wide_guide_selector_rows_keep_public_syntax(self):
        for heading, inn_path, phone_path in (
                ("XPath", "/w:document/w:body/w:tbl[2]/w:tr[2]/w:tc[1]/w:p[5]/w:r[6]/w:t",
                 "/w:document/w:body/w:tbl[2]/w:tr[2]/w:tc[1]/w:p[7]/w:r[8]/w:t"),
                ("OfficeCLI path", "/formfield[17]", "/formfield[23]")):
            text = (f"| № | Содержание | {heading} |\n|---|---|---|\n"
                    f"| 17 | Исполнитель — ИНН | `{inn_path}` |\n"
                    f"| 23 | Исполнитель — телефон | `{phone_path}` |")
            with self.subTest(heading=heading):
                self.assertFalse(any(f.kind == "SENSITIVE" for f in source_fields(text)))
                self.assertEqual(self.actual_mask(text, self.analyze(text)), text)

    def test_wide_adjacent_pair_preserves_other_typed_columns_and_rejects_type_conflict(self):
        account, ordinary, company = "30101810987654321098", "40702810654321098765", "ООО «Учебный стенд»"
        for separator in ("|", "\t"):
            for extra in ((), ("Получатель",)):
                header = ("Название", "Реквизит", "Значение", "Сумма", *extra)
                row = ("Банк получателя", "Кор. счет", account, "60000", *((company,) if extra else ()))
                text = separator.join(header) + "\n" + separator.join(row)
                text += "\n" + separator.join(("Другая строка", "Свободно", ordinary, "70000", *((company,) if extra else ())))
                with self.subTest(separator=separator, extra=extra):
                    fields = source_fields(text)
                    self.assertEqual([(f.start, f.end) for f in fields if f.entity == "BANK_ACCOUNT_RF"],
                                     [(text.index(account), text.index(account) + len(account))])
                    for value in ("60000", "70000"):
                        self.assertTrue(any(f.kind == "BUSINESS" and text[f.start:f.end] == value for f in fields))
                    if extra:
                        self.assertTrue(any(f.kind == "ORGANIZATION" and text[f.start:f.end] == company for f in fields))
                    masked = self.actual_mask(text, self.analyze(text))
                    self.assertNotIn(account, masked)
                    for public in (ordinary, "60000", "70000"):
                        self.assertIn(public, masked)
            # An existing amount column is not a bank value merely because
            # its preceding untyped cell happens to contain a bank caption.
            text = (separator.join(("Название", "Реквизит", "Сумма", "Получатель")) + "\n" +
                    separator.join(("Банк получателя", "Кор. счет", account, company)))
            self.assertFalse(any(f.entity == "BANK_ACCOUNT_RF" for f in source_fields(text)))
            self.assert_visible(text, account)

    def test_wide_adjacent_account_lists_preserve_conditions_and_session_repeats(self):
        from field_context import known_value_recognizer

        values = ("АБ 987654", "АБ 987655", "ВГ 123О45", "123456")
        ordinary = "40702810654321098765"
        value = ", ".join(values) + ", аванс 60 000, НДС 12 000"
        for separator in ("|", "\t"):
            text = (separator.join(("Банк получателя", "Л/с", value, "Номер заказа", ordinary)) + "\n" +
                    separator.join(("другая строка", ordinary, "Сумма", "60 000 руб.", "без изменений")))
            with self.subTest(separator=separator):
                hits = self.analyze(text)
                self.assertEqual([text[r.start:r.end] for r in sorted(hits, key=lambda r: r.start)
                                  if r.entity_type == "BANK_ACCOUNT_RF"], list(values))
                session = self.actual_session()
                masked = self.actual_mask(text, hits, session)
                for public in ("аванс 60 000, НДС 12 000", ordinary, "60 000 руб.", "без изменений"):
                    self.assertIn(public, masked)
                following = "Согласован аванс 60 000. Повтор 123456"
                known = [known_value_recognizer(item["supported_entity"], item["deny_list"], name=f"KnownSession{i}")
                         for i, item in enumerate(session.known_recognizers([following]))]
                output = self.analyzer.analyze(following, "ru", ad_hoc_recognizers=known)
                actual = self.actual_mask(following, output, session)
                self.assertEqual(actual, "Согласован аванс 60 000. Повтор " + session.token("123456", "BANK_ACCOUNT_RF"))

    def test_repeated_caption_in_account_cell_keeps_exact_value_repeat(self):
        account = "40802 810 0 0000 0001234"
        amount = "60 000 руб."
        text = (f"| Банк получателя | Сч. № | {account} |\n\n"
                f"| Реквизиты | Расчётный счёт | р/с: {account} | Сумма | {amount} |")
        hits = self.analyze(text)
        start = text.rindex(account)
        self.assertEqual([(r.start, r.end) for r in hits if r.entity_type == "BANK_ACCOUNT_RF"],
                         [(start, start + len(account))])
        session = self.actual_session()
        masked = session.mask_known(self.actual_mask(text, hits, session))
        marker = session.token(account, "BANK_ACCOUNT_RF")
        self.assertEqual(masked.count(marker), 2)
        self.assertIn(f"р/с: {marker}", masked)
        self.assertIn(amount, masked)
        self.assertEqual(session.restore(masked), text)

    def test_wide_column_heading_precedes_local_caption_value_association(self):
        account = "40702810987654321098"
        for separator in ("|", "\t"):
            for markdown_separator in ((False, True) if separator == "|" else (False,)):
                joiner = " | " if separator == "|" else separator
                header = joiner.join(("Расчетный счет", "Детали", "Комментарий"))
                row = joiner.join((account, "x", "y"))
                if separator == "|":
                    header, row = "| " + header + " |", "| " + row + " |"
                text = header + "\n" + ("|---|---|---|\n" if markdown_separator else "") + row
                with self.subTest(separator=separator, markdown_separator=markdown_separator):
                    self.assertEqual([(f.start, f.end) for f in source_fields(text) if f.entity == "BANK_ACCOUNT_RF"],
                                     [(text.index(account), text.index(account) + len(account))])
                    masked = self.actual_mask(text, self.analyze(text))
                    self.assertNotIn(account, masked)
                    for public in ("Расчетный счет", "Детали", "Комментарий", "x", "y"):
                        self.assertIn(public, masked)
                    self.assertTrue(masked.endswith(" | x | y |" if separator == "|" else "\tx\ty"))

    def test_no_field_context_is_invented_for_prose_or_json_scalar(self):
        self.assertEqual(source_fields("Рассмотрели Тестовую мастерскую и пригласили представителя."), [])
        self.assertEqual(source_fields("8724651093"), [])

    def test_signed_company_references_use_exact_literals_in_same_text(self):
        name = "Пробная лаборатория Север"
        text = f"Организация: {name}.\n{name} направляет отчёт.\nПРОБНАЯ ЛАБОРАТОРИЯ СЕВЕР в другом регистре."
        results = [r for r in self.analyze(text) if r.entity_type == "ORGANIZATION"]
        self.assertEqual(results, [])
        self.assertEqual(self.actual_mask(text, self.analyze(text)), text)

    def test_spaced_correspondent_caption_and_city_in_bank_details(self):
        account = "30101810000001234567"
        self.assert_span(f"Кор сч. {account}", "BANK_ACCOUNT_RF", account)
        for text, guess, public in (
            ("Банк Г. ТВЕРЬ", ". ТВЕРЬ", True),
            (f"Р/с {account} в банке, г.Владимир.", "Владимир", True),
            (f"Р/с {account} в банке, г.Александров", "Александров", False),
            (f"Р/с {account} в банке, Г. Владимир", "Владимир", False),
            ("Банк: Городской, г.Владимир", "Владимир", False),
            (f"Р/с {account}. Представитель г.Владимир", "Владимир", False),
            ("Представитель Г.Владимир", "Владимир", False),
        ):
            with self.subTest(text=text):
                hit = self.native_result(text, guess, "PERSON")
                output = SourceFieldContextEnhancer().enhance_using_context(
                    text, [hit], None, self.analyzer.registry.recognizers)
                self.assertEqual(output, [] if public else [hit])

    def test_native_address_groups_keep_private_names_and_ambiguous_prose(self):
        for text, guess, public in (
            ("Юр. адрес: 123456 ТУЛА, УЛ. \nЛЕСНАЯ, Д. 8", "ЛЕСНАЯ", True),
            ("Адрес для корреспонденции:\n123456, г. Тула, проспект\nКрылова, 12", "Крылова", True),
            ("Юр. адрес: г. Тула, ул. Ивана Крылова,\n12", "Ивана Крылова,", True),
            ("Почтовый адрес: г. Тула, Ивана Крылова\nул, дом № 7", "Ивана Крылова", True),
            ("Юридический адрес: г. Тула, И.А.Крылова ул, дом №\n7", "И.А.Крылова", True),
            ("Юридический адрес: г. Тула, И.А.Крылова ул, дом №\n7", "А.Крылова", True),
            ("Адрес проживания: г. Тула, Ивана Крылова\nул, дом № 7", "Ивана Крылова", False),
            ("Г. ТУЛА", "Г. ТУЛА", True),
            ("Г.ТУЛА", "Г.ТУЛА", True),
            ("Г. СМИРНОВ", "Г. СМИРНОВ", False),
            ("Г. ВЛАДИМИР", "Г. ВЛАДИМИР", False),
            ("Адрес: 123456, Свердловская обл., г. Полевской, ул. Мира, д. 5", "Полевской", True),
            ("Адрес: 123456, Владимирская обл., г. Владимир, ул. Мира, д. 5", "Владимир,", False),
            ("Адрес проживания: 123456, Свердловская обл., г. Полевской", "Полевской", False),
            ("деревня Лесная, улица Ивана Крылова.", "Ивана Крылова", True),
            ("ул. Ивана Крылова д. 7", "Ивана Крылова", True),
            ("Адрес: 123456, ПЕРМСКИЙ КРАЙ, УЛ И.А.КРЫЛОВА, Д. 9", "УЛ И.А.КРЫЛОВА", True),
            ("Адрес: 123456, ПЕРМСКИЙ КРАЙ, УЛ И.А.КРЫЛОВА, Д. 9", "КРАЙ", True),
            ("Адрес проживания: деревня Лесная, улица Ивана Крылова.", "Ивана Крылова", False),
            ("г. Рязань, ул. Иван Крылов подписал акт", "Иван Крылов", False),
            ("г. Рязань, ул. Иван Крылов", "Иван Крылов", False),
            ("Банк: по Пермскому краю Г. Смирнов", "Пермскому краю Г.", False),
        ):
            with self.subTest(text=text, guess=guess):
                hit = self.native_result(text, guess, "PERSON")
                known = self.native_result(text, guess, "PER", "KnownSession0", 1.0)
                output = SourceFieldContextEnhancer().enhance_using_context(
                    text, [hit, known], None, self.analyzer.registry.recognizers)
                self.assertEqual(output, [known] if public else [hit, known])

    def test_bank_name_starting_with_ocr_lookalike_is_not_a_number(self):
        text = "Банк: Отделение банка"
        bank = next(f for f in source_fields(text) if f.kind == "ORGANIZATION")
        self.assertEqual(text[bank.start:bank.end], "Отделение банка")

    def test_wrapped_bank_region_needs_an_unambiguous_city(self):
        guess = "Тверской области Г."
        for tail, public in (("Тверь", True), ("Смирнов", False), ("Владимир", False), ("Тве", False), ("", False)):
            with self.subTest(tail=tail):
                text = f"Банк: Отделение по {guess}\n{tail}"
                raw = self.native_result(text, guess, "PERSON")
                output = SourceFieldContextEnhancer().enhance_using_context(
                    text, [raw], None, self.analyzer.registry.recognizers)
                self.assertEqual(output, [] if public else [raw])

    def test_native_city_before_wrapped_bik_and_house_letter_keep_the_signer(self):
        for text, guess in (
            ("Банк, г. Тверь   БИК\n044525225", "Тверь   БИК"),
            ("Фактический адрес: ул. Лесная, д. 12а, Лит. Б.", "Б."),
            ("По адресу: ул. Полевая, д. 8 Литера Д. Далее по тексту.", "Д."),
        ):
            with self.subTest(text=text):
                text += "\nДиректор Иванов И.И."
                raw = [self.native_result(text, value, "PERSON") for value in (guess, "Иванов И.И.")]
                result = SourceFieldContextEnhancer().enhance_using_context(
                    text, raw, None, self.analyzer.registry.recognizers)
                self.assertEqual([text[r.start:r.end] for r in result], ["Иванов И.И."])

    def test_native_context_trims_labels_for_location_and_person_spans(self):
        text = "Адрес покупателя: г. Пробный, ул. Учебная, д. 3.\nЗаявитель: Зотов\nПётр Ильич\nПаспорт: 37 82 938271"
        fields = source_fields(text)
        address = "г. Пробный, ул. Учебная, д. 3"
        address_start = text.index(address)
        person = next(f for f in fields if f.kind == "PERSON")
        passport = next(f for f in fields if f.kind == "SENSITIVE")
        raw = [RecognizerResult("LOCATION", text.index("покупателя"), address_start + len(address), 0.85),
               RecognizerResult("PERSON", person.start, passport.start - 2, 0.85)]
        results = SourceFieldContextEnhancer().enhance_using_context(text, raw, None, [])
        self.assertFalse(any(r.entity_type in {"LOCATION", "ADDRESS"} for r in results))
        self.assertEqual([text[r.start:r.end] for r in results if r.entity_type == "PERSON"], ["Зотов\nПётр Ильич"])

    def test_address_parts_stop_before_people_prices_and_second_address(self):
        first = "645321, г. Киров, ул. Учебная, д. 32, кв. 8"
        second = "654321, г. Казань, ул. Лесная, д. 14, офис 6"
        text = f"Адрес доставки: {first}. Получит Серов Виктор; цена 42000. Другой адрес: {second}."
        self.assert_visible(text, first)
        self.assert_visible(text, second)
        self.assert_visible(text, "42000")

    def test_email_address_word_suffix_and_isolated_amount_are_not_postal(self):
        for text in ("Его адрес для схем: scheme@unit.example.invalid. Заказать 125000 деталей.", "Адрес для схем: scheme@unit.example.invalid. Заказать 125000 деталей.", "Имен, адресов и персональных реквизитов здесь нет.", "Адрес пока неизвестен, резерв 125000 рублей."):
            with self.subTest(text=text):
                self.assertFalse(any(r.entity_type == "LOCATION" for r in self.analyze(text)))

    def test_company_stops_at_sentence_without_a_catalogue_of_next_roles(self):
        text = "Плательщик: ООО «Проверочный стенд». Финансовый координатор: Серов Виктор Семёнович."
        self.assert_visible(text, "ООО «Проверочный стенд»")
        self.assertFalse(any("координатор" in text[r.start:r.end] for r in self.analyze(text)))

    def test_account_without_colon_and_unambiguous_invoice_keep_local_meaning(self):
        value = "40817810212345678904"
        for label in ("Расчётный счёт", "Корреспондентский счёт", "Лицевой счёт", "Расчётный счёт №",
                      r"Р\с", "К/сч", "к/сч.", "Номер ЕКС"):
            with self.subTest(label=label):
                text = f"Счёт на оплату № {value}; {label} {value}"
                hits = [r for r in self.analyze(text) if r.entity_type == "BANK_ACCOUNT_RF"]
                self.assertEqual([(r.start, r.end) for r in hits], [(text.rindex(value), len(text))])
        self.assert_span(f"Счёт: {value}", "BANK_ACCOUNT_RF", value)

    def test_plain_csv_unknown_columns_and_repeated_cells_keep_source_offsets(self):
        company = "Пробная мастерская Север"
        text = f"Получатель;Организация;Примечание;Сумма\n{company};{company};обычное замечание;5000\n{company};;второе замечание;6000"
        self.assert_visible(text, company)
        fields = [f for f in source_fields(text) if f.kind == "ORGANIZATION"]
        starts = [i for i in range(len(text)) if text.startswith(company, i)]
        self.assertEqual([(f.start, f.end) for f in fields], [(i, i + len(company)) for i in starts])
        self.assertFalse(any("замечание" in text[r.start:r.end] for r in self.analyze(text)))

    def test_quoted_csv_rows_do_not_claim_decoded_source_positions(self):
        for row in ('"Пробная; мастерская";Серов Виктор;5000', '"Пробная мастерская;Серов Виктор;5000'):
            text = "Компания;Представитель;Сумма\n" + row
            with self.subTest(row=row):
                self.assertFalse(any(r.entity_type in {"PERSON", "ORGANIZATION"} for r in self.analyze(text)))

    def test_same_category_csv_headers_preserve_columns_and_empty_values(self):
        for header, row, kind, values in (("Компания;Поставщик;Примечание", "Пробная мастерская;Северный стенд;обычное", "ORGANIZATION", ("Пробная мастерская", "Северный стенд")), ("ИНН;КПП;Примечание", "3405073817;563201842;обычное", "SENSITIVE", ("3405073817", "563201842"))):
            text = header + "\n" + row + "\n;" + values[1] + ";вторая строка"
            with self.subTest(header=header):
                fields = [f for f in source_fields(text) if f.kind == kind]
                expected = [(text.index(values[0]), text.index(values[0]) + len(values[0])), (text.index(values[1]), text.index(values[1]) + len(values[1])), (text.rindex(values[1]), text.rindex(values[1]) + len(values[1]))]
                self.assertEqual([(f.start, f.end) for f in fields], expected)

    def test_explicit_prose_address_slot_keeps_unknown_tail_and_sentence_boundary(self):
        address = "654321, г. Киров, ул. Учебная, д. 33, павильон Л"
        text = f"Нужен объект по адресу {address}. Приглашения отправить завтра, купить 47 тетрадей по 390 рублей."
        self.assert_visible(text, address)
        self.assertFalse(any("Приглашения" in text[r.start:r.end] or "390" in text[r.start:r.end] for r in self.analyze(text)))

    def test_declared_sensitive_values_do_not_require_counts_checksums_or_grouping(self):
        cases = (("ИНН физического лица", "INN_RU", "12  34\t5О 678"), ("Банковский счёт сотрудника", "BANK_ACCOUNT_RF", "1234   5678 9О12 3456 789"), ("Карта подотчётного сотрудника", "CREDIT_CARD", "1234  567  8901 23"), ("КПП организации", "KPP_RU", "56AО  AB  12"))
        for label, entity, value in cases:
            text = f"🙂 {label}: {value}; Сумма: 150000 рублей; дата 03.12.2026."
            with self.subTest(entity=entity):
                if entity == "KPP_RU":
                    self.assert_visible(text, value)
                else:
                    self.assert_span(text, entity, value)
                self.assertFalse(any("150000" in text[r.start:r.end] or "03.12.2026" in text[r.start:r.end] for r in self.analyze(text)))

    def test_sensitive_numeric_prose_and_multiline_field_stop_at_real_boundaries(self):
        passport = "12  34  567890"
        text = f"В заявке указан паспорт сопровождающего {passport}. Оплатить 150000 рублей до 03.12.2026."
        self.assert_span(text, "PASSPORT_RF", passport)
        self.assertFalse(any("150000" in text[r.start:r.end] for r in self.analyze(text)))
        value = "1234  5678\n9012  3456  7890"
        text = f"Банковский счёт владельца:\n{value}\nСумма: 150000 рублей"
        self.assert_span(text, "BANK_ACCOUNT_RF", value)
        self.assertFalse(any("150000" in text[r.start:r.end] for r in self.analyze(text)))
        text = "ИНН владельца: 12  34567  Начисление: 150000  Дата: 03.12.2026"
        self.assert_span(text, "INN_RU", "12  34567")
        self.assertFalse(any("150000" in text[r.start:r.end] or "03.12.2026" in text[r.start:r.end] for r in self.analyze(text)))

    def test_customer_field_is_a_company_value_without_a_legal_form(self):
        from field_context import known_value_recognizer

        company = "Учебная мастерская Восток"
        for separator in (":", "—", "–"):
            text = f"Заказчик {separator} {company}. ИНН: 12О  345."
            with self.subTest(separator=separator):
                self.assert_visible(text, company)
                self.assert_span(text, "INN_RU", "12О  345")
        person = "Серов Виктор Семёнович"
        text = f"Заказчик — {person}."
        # Supply an existing person fact at the native registry seam; this
        # exercises field precedence without loading or mocking a NER model.
        results = self.analyzer.analyze(text, "ru", ad_hoc_recognizers=[known_value_recognizer("PERSON", [person])])
        self.assertTrue(any(r.entity_type == "PERSON" and text[r.start:r.end] == person for r in results))
        self.assertFalse(any(r.entity_type == "ORGANIZATION" for r in results))

    def test_unloading_fields_keep_the_whole_address_and_next_sentence(self):
        address = "654321, г. Киров, ул. Учебная, д. 42, корпус 8, помещение 17"
        for label in ("Место разгрузки", "Адрес разгрузки"):
            for separator in (":", "—", "–"):
                text = f"{label} {separator} {address}. Доставить завтра 470 изделий."
                with self.subTest(label=label, separator=separator):
                    self.assert_visible(text, address)
                    self.assertFalse(any("Доставить" in text[r.start:r.end] or "470" in text[r.start:r.end] for r in self.analyze(text)))

    def test_dash_declares_complete_ocr_values_and_wrapped_numeric_continuation(self):
        for separator in ("—", "–"):
            for label, entity, value in (("ИНН", "INN_RU", "12О  AB  345"), ("Банковский счёт", "BANK_ACCOUNT_RF", "1234   5678\n90О1  234")):
                text = f"{label} {separator}\n{value}\nСумма: 7400"
                with self.subTest(separator=separator, entity=entity):
                    self.assert_span(text, entity, value)
                    self.assertFalse(any("7400" in text[r.start:r.end] for r in self.analyze(text)))
        self.assert_span("ИНН — Заказ — 12345", "INN_RU", "Заказ — 12345")

    def test_unloading_address_letter_does_not_consume_the_next_sentence(self):
        address = "654321, г. Киров, ул. Учебная, д. 42, павильон 8, сектор Г"
        text = f"🙂\nМесто разгрузки: {address}. Эскиз подготовить завтра."
        self.assert_visible(text, address)
        self.assertFalse(any("Эскиз" in text[r.start:r.end] for r in self.analyze(text)))

    def test_dash_inside_a_company_is_not_a_new_field_or_business_exemption(self):
        company = "АО «Заказчик — Север 42»"
        for text in (company, f"Компания: {company}", 'АО «Заказ —\nсборка 42»'):
            with self.subTest(text=text):
                raw = RecognizerResult("ORGANIZATION", 0, len(text), 0.85)
                output = SourceFieldContextEnhancer().enhance_using_context(text, [raw], None, [])
                self.assertEqual(output, [])
                self.assertEqual(self.actual_mask(text, output), text)
                self.assertFalse(any(f.kind == "BUSINESS" for f in source_fields(text)))

    def test_dash_in_prose_does_not_declare_a_company_or_address(self):
        for text in ("Обсудили заказчик — учебная мастерская.", "Проверили адрес — место ещё неизвестно."):
            with self.subTest(text=text):
                self.assertEqual(source_fields(text), [])

    def test_inline_dash_company_declaration_keeps_value_and_local_role_context(self):
        company = 'ООО «Новый Причал»'
        text = f'Документы сверены, и Покупатель — {company}. Позднее Покупателю передан комплект.'
        field = next(f for f in source_fields(text) if f.kind == "ORGANIZATION")
        self.assertEqual((text[field.start:field.end], field.declared), (company, True))
        organization = self.native_result(text, company, "ORGANIZATION", "SpacyRecognizer", .85)
        label = self.native_result(text, "Покупатель", "LOCATION", "SpacyRecognizer", .85)
        later_role = self.native_result(text, "Покупателю", "PERSON", "SlovnetRecognizer", .85)
        output = SourceFieldContextEnhancer().enhance_using_context(
            text, [organization, label, later_role], None, [])
        self.assertNotIn(organization, output)
        self.assertNotIn(label, output)
        self.assertNotIn(later_role, output)
        known = self.native_result(text, "Покупателю", "PER", "KnownSession0", 1.0)
        self.assertIn(known, SourceFieldContextEnhancer().enhance_using_context(
            text, [organization, known], None, []))

    def test_inline_dash_exception_does_not_trust_unsigned_or_quoted_role_names(self):
        for text in ('Обсудили Покупатель — обычная мастерская.',
                     'Обсудили Покупатель — ООО «Новый Причал.',
                     'АО «Покупатель — ООО "Новый Причал"»'):
            with self.subTest(text=text):
                self.assertEqual(source_fields(text), [])
                private = self.native_result(text, "Покупатель", "PERSON", "SpacyRecognizer", .85)
                self.assertIn(private, SourceFieldContextEnhancer().enhance_using_context(
                    text, [private], None, []))
        company = 'АО «Покупатель»'
        text = f'{company} подтвердило запрос. Покупатель ответил.'
        private = RecognizerResult("ORGANIZATION", text.rindex("Покупатель"),
            text.rindex("Покупатель") + len("Покупатель"), .85,
            recognition_metadata={RecognizerResult.RECOGNIZER_NAME_KEY: "SpacyRecognizer"})
        self.assertNotIn(private, SourceFieldContextEnhancer().enhance_using_context(
            text, [self.native_result(text, company), private], None, []))

    def test_inflected_party_before_quoted_company_keeps_value_and_role_bounds(self):
        company = 'ООО «Новый Причал»'
        recognizers = self.analyzer.registry.recognizers
        morph = next(r.morph for r in recognizers if r.name == "SignedFieldRecognizer")
        for role in ("Покупателю", "Поставщиком", "Перевозчика"):
            text = f'🙂 Передано {role} {company}. Позднее {role} подтвердил получение.'
            with self.subTest(role=role):
                fields = [f for f in source_fields(text, morph) if f.kind == "ORGANIZATION"]
                self.assertEqual([(f.start, f.end, f.header, f.declared) for f in fields],
                    [(text.index(company), text.index(company) + len(company), text.index(role), True)])
                self.assert_visible(text, company)
                organization = self.native_result(text, company, "ORGANIZATION", "SpacyRecognizer", .85)
                labels = [RecognizerResult("PERSON", start, start + len(role), .85,
                    recognition_metadata={RecognizerResult.RECOGNIZER_NAME_KEY: "SlovnetRecognizer"})
                    for start in (text.index(role), text.rindex(role))]
                output = SourceFieldContextEnhancer().enhance_using_context(
                    text, [organization, *labels], None, recognizers)
                self.assertNotIn(organization, output)
                self.assertFalse(any(label in output for label in labels))
                self.assertEqual((organization.start, organization.end, organization.score),
                    (text.index(company), text.index(company) + len(company), .85))
                known = self.native_result(text, role, "PER", "KnownSession0", 1.0)
                self.assertIn(known, SourceFieldContextEnhancer().enhance_using_context(
                    text, [known], None, recognizers))

    def test_inflected_party_inside_private_name_or_without_company_is_not_a_caption(self):
        company = 'АО «Покупателю ООО "Новый Причал"»'
        recognizers = self.analyzer.registry.recognizers
        morph = next(r.morph for r in recognizers if r.name == "SignedFieldRecognizer")
        for text in (company, 'Обсудили Покупателю ООО «Новый Причал.',
                     'Обсудили Покупателю обычную мастерскую.',
                     'Контакт: Покупателю ООО «Новый Причал»'):
            with self.subTest(text=text):
                declared = [f for f in source_fields(text, morph) if f.kind == "ORGANIZATION" and f.declared]
                self.assertEqual([(f.start, f.end, f.header) for f in declared],
                                 [(0, len(company), 0)] if text == company else [])
                value = company if text == company else "Покупателю"
                private = self.native_result(text, value, "ORGANIZATION", "SpacyRecognizer", .85)
                self.assertNotIn(private, SourceFieldContextEnhancer().enhance_using_context(
                    text, [private], None, recognizers))

    def test_complete_quoted_company_declares_exact_value_without_a_field_caption(self):
        recognizers = self.analyzer.registry.recognizers
        morph = next(r.morph for r in recognizers if r.name == "SignedFieldRecognizer")
        for prefix, company in (("от", 'ООО «Ладометр Снабжение»'),
                                ("с", 'АО «Перевал Контур»'),
                                ("к", 'ПАО "Нативный Банк"'),
                                ("для", 'ЗАО «Учебного Поставщика»')):
            text = f"🙂 Документы получены {prefix} {company}. Срок ответа — завтра."
            with self.subTest(company=company, prefix=prefix):
                start = text.index(company)
                fields = [f for f in source_fields(text, morph) if f.kind == "ORGANIZATION"]
                self.assertEqual([(f.start, f.end, f.header, f.declared) for f in fields],
                                 [(start, start + len(company), start, True)])
                self.assert_visible(text, company)
        for value in ('«Нативный Банк»', '"Нативный Банк"',
                      'АО Нативный Банк', 'ООО «Незакрытое название'):
            with self.subTest(unsigned=value):
                self.assertFalse(any(r.entity_type == "ORGANIZATION" for r in self.analyze(value)))

    def test_quoted_company_does_not_replace_nested_signed_or_known_private_values(self):
        recognizers = self.analyzer.registry.recognizers
        morph = next(r.morph for r in recognizers if r.name == "SignedFieldRecognizer")
        company = 'АО «Отдел ООО "Учебный Поставщик"»'
        self.assert_visible(company, company)
        self.assertEqual([(f.start, f.end) for f in source_fields(company, morph)
                          if f.kind == "ORGANIZATION"], [(0, len(company))])
        for heading, entity in (("Контакт", "PERSON"), ("Адрес", "LOCATION"),
                                ("ИНН", "INN_RU"), ("Организация", "ORGANIZATION")):
            text = f"{heading}: {company}"
            with self.subTest(heading=heading):
                fields = [f for f in source_fields(text, morph)
                          if f.kind in {"PERSON", "ORGANIZATION", "LOCATION", "SENSITIVE"}]
                self.assertEqual([(f.start, f.end, f.header) for f in fields],
                                 [(text.index(company), len(text), 0)])
                private = self.native_result(text, company, entity, "SpacyRecognizer", .85)
                known = self.native_result(text, company, "PER", "KnownSession0", 1.0)
                output = SourceFieldContextEnhancer().enhance_using_context(
                    text, [private, known], None, recognizers)
                self.assertEqual(private in output, entity not in {"ORGANIZATION", "LOCATION"})
                self.assertIn(known, output)
                self.assertEqual((private.start, private.end, private.entity_type, private.score),
                                 (text.index(company), len(text), entity, .85))

    def test_document_number_exclusion_follows_clipping_of_observed_overgrown_org(self):
        company = "АО «Испытательный прибор»"
        person = "Зотов Пётр Ильич"
        text = f"АВАНСОВЫЙ ОТЧЁТ № 01872\nОрганизация {company}\nСотрудник {person}\nИНН: 12О AB 345"
        # Retain the observed native DTO shape: ORG starts at the report title,
        # includes its ordinary ID and stops inside the actual company's quote.
        # This checks field boundaries, not neural recognition quality.
        raw = RecognizerResult("ORGANIZATION", 0, text.index(company) + len(company) - 1, 0.85)
        known_person = RecognizerResult("PERSON", text.index(person), text.index(person) + len(person), 0.85)
        field_owner = next(r for r in self.analyzer.registry.recognizers if r.name == "SignedFieldRecognizer")
        declared = field_owner.analyze(text, field_owner.supported_entities)
        output = SourceFieldContextEnhancer().enhance_using_context(text, [raw, known_person, *declared], None, [])
        self.assertFalse(any(r.entity_type == "ORGANIZATION" for r in output))
        self.assertTrue(any(r.entity_type == "PERSON" and text[r.start:r.end] == person for r in output))
        self.assertTrue(any(r.entity_type == "INN_RU" and text[r.start:r.end] == "12О AB 345" for r in output))
        start = text.index("01872")
        self.assertFalse(any(r.start < start + 5 and start < r.end for r in output))

    def test_request_id_is_ordinary_but_untyped_names_are_not_document_ids(self):
        value = "DOC-78142"
        text = f"Запрос {value} от 12.05.2028. Нужен только просмотр."
        raw = RecognizerResult("ORGANIZATION", text.index(value), text.index(value) + len(value), 0.85)
        self.assertEqual(SourceFieldContextEnhancer().enhance_using_context(text, [raw], None, []), [])
        name = "Красная мастерская"
        text = f"Запрос {name}."
        raw = RecognizerResult("ORGANIZATION", text.index(name), text.index(name) + len(name), 0.85)
        output = SourceFieldContextEnhancer().enhance_using_context(text, [raw], None, [])
        self.assertEqual(output, [])

    def test_document_words_and_digits_inside_real_company_are_not_subtracted(self):
        for company in ('АО «Запрос 12345»', 'АО «Авансовый отчёт № 12345»', 'АО «Северный\nЗапрос 12345»', 'АО «Северный\nАвансовый отчёт № 12345»'):
            with self.subTest(company=company):
                raw = RecognizerResult("ORGANIZATION", 0, len(company), 0.85)
                output = SourceFieldContextEnhancer().enhance_using_context(company, [raw], None, [])
                self.assertEqual(output, [])
                self.assertEqual(self.actual_mask(company, output), company)

    def test_numbered_document_reference_keeps_its_type_public_and_adjacent_identities_private(self):
        text = ("Сроки указаны в Приложении 1 к документу. Дополнение к Договору № К-2028. "
                "Громов Виктор Леонидович сообщил из Казани 08.03.2028. ИНН: 7707083893")
        public = [self.native_result(text, word, "LOCATION", "SpacyRecognizer")
                  for word in ("Приложении", "Договору", "Казани")]
        public.append(self.native_result(text, "7707083893", "INN_RU", "InnRecognizer"))
        person = self.native_result(text, "Громов Виктор Леонидович", "PERSON", "SpacyRecognizer")
        before = (person.start, person.end, person.entity_type, person.score)
        output = SourceFieldContextEnhancer().enhance_using_context(
            text, [*public, person], None, self.analyzer.registry.recognizers)
        self.assertEqual(output, [person])
        self.assertEqual((person.start, person.end, person.entity_type, person.score), before)
        self.assertIn("08.03.2028", self.actual_mask(text, output))
        self.assert_visible(text, "08.03.2028")

    def test_document_type_without_number_and_common_word_company_or_known_literal_stay_private(self):
        for text, value in (("В Приложении описаны сроки.", "Приложении"),
                            ('ООО «Приложение 1» подтвердило условия.', "Приложение"),
                            ("Организация: Приложение 1", "Приложение")):
            with self.subTest(text=text):
                raw = self.native_result(text, value, "ORGANIZATION", "SpacyRecognizer")
                self.assertNotIn(raw, SourceFieldContextEnhancer().enhance_using_context(
                    text, [raw], None, self.analyzer.registry.recognizers))
        text = "Сроки указаны в Приложении 1."
        for entity in ("PERSON", "LOCATION", "LITERAL"):
            with self.subTest(known_entity=entity):
                known = self.native_result(text, "Приложении", entity, "KnownSession0")
                output = SourceFieldContextEnhancer().enhance_using_context(
                    text, [known], None, self.analyzer.registry.recognizers)
                self.assertEqual(output, [known])

    def test_role_location_candidate_does_not_hide_company_or_adjacent_person(self):
        original = ('ПАО «Учебный контур» (далее – Общество). '
                    'Общество обязано хранить документы.\n'
                    '3. Принципы обработки персональных данных в Обществе\n'
                    'Громов Виктор Леонидович направил документы в Казань.')
        name = "Громов Виктор Леонидович"
        prefix = "Обществе\nГромов"
        recognizers = [*self.analyzer.registry.recognizers, self.native_name_grammar()]
        enhancer = SourceFieldContextEnhancer()
        for company in ('ПАО «Учебный контур»', 'ПАО «Общество»'):
            text = original.replace('ПАО «Учебный контур»', company)
            # Actual SM output fused this declared role with the surname as a
            # LOCATION; Slovnet independently witnessed the complete PERSON.
            location = self.native_result(text, prefix, "LOCATION", "SpacyRecognizer", .85)
            person = self.native_result(text, name, "PERSON", "SlovnetRecognizer", .85)
            organization = self.native_result(text, company, "ORGANIZATION", "SpacyRecognizer", .85)
            # The location candidate is ordinary even when its interval crosses the person.
            with self.subTest(company=company):
                output = enhancer.enhance_using_context(text, [organization, location, person], None, recognizers)
                self.assertNotIn(location, output)
                self.assertIn(person, output)
                self.assertEqual((person.start, person.end), (text.index(name), text.index(name) + len(name)))
                masked = self.actual_mask(text, output)
                self.assertNotIn(name, masked)
                self.assertIn(company, masked)
                self.assertIn("в Обществе\n", masked)
        # A generic location candidate alone cannot hide a personal name.
        location = self.native_result(original, prefix, "LOCATION", "SpacyRecognizer", .85)
        before = (location.start, location.end)
        self.assertNotIn(location, enhancer.enhance_using_context(original, [location], None, recognizers))
        self.assertEqual((location.start, location.end), before)
        # An accepted literal retains its exact bounds even with the witness.
        known = self.native_result(original, prefix, "LOCATION", "KnownSession0", 1.0)
        person = self.native_result(original, name, "PERSON", "SlovnetRecognizer", .85)
        before = (known.start, known.end)
        self.assertIn(known, enhancer.enhance_using_context(original, [known, person], None, recognizers))
        self.assertEqual((known.start, known.end), before)

    def test_typed_multiline_values_dominate_nested_document_id_candidates(self):
        value = "Запрос 12345"
        for heading, entity in (("Компания", "ORGANIZATION"), ("ИНН", "INN_RU"), ("Банковский счёт", "BANK_ACCOUNT_RF")):
            text = f"{heading}:\n{value}"
            with self.subTest(heading=heading):
                if entity == "ORGANIZATION":
                    self.assert_visible(text, value)
                else:
                    self.assert_span(text, entity, value)
                self.assertFalse(any(f.kind == "BUSINESS" for f in source_fields(text)))

    def test_bare_company_slot_requires_typed_line_and_quoted_abbreviation(self):
        company = "АБВ «Учебный стенд»"
        self.assert_visible(f"Организация {company}", company)
        for text in ("Организация подготовила отчёт без номера.", f"Для организации {company} готово письмо.", "Организация абв «Учебный стенд»"):
            with self.subTest(text=text):
                self.assertFalse(any(f.kind == "ORGANIZATION" for f in source_fields(text)))

    def test_crossing_person_is_bounded_before_company_context_and_keeps_table_columns(self):
        for separator in ("|", "\t"):
            person = "Серов Виктор Семёнович"
            company = "Учебная мастерская Восток"
            text = separator.join(("Слушатель", "Организация", "Роль")) + "\n" + separator.join((person, company, "наблюдатель"))
            # Observed spaCy DTO shape: PERSON continues through the company
            # cell. Its pre-clipping coverage is not a fact about that company.
            raw = RecognizerResult("PERSON", text.index(person), text.index(company) + len(company), 0.85)
            field_owner = next(r for r in self.analyzer.registry.recognizers if r.name == "SignedFieldRecognizer")
            declared = field_owner.analyze(text, field_owner.supported_entities)
            for result in declared:
                result.recognition_metadata = {RecognizerResult.RECOGNIZER_NAME_KEY: field_owner.name}
            with self.subTest(separator=separator):
                output = SourceFieldContextEnhancer().enhance_using_context(text, [raw, *declared], None, [])
                self.assertTrue(any(r.entity_type == "PERSON" and text[r.start:r.end] == person for r in output))
                self.assertFalse(any(r.entity_type == "ORGANIZATION" for r in output))
                self.assertFalse(any(separator in text[r.start:r.end] or "наблюдатель" in text[r.start:r.end] for r in output))

    def test_partial_person_in_table_stops_at_its_cell_before_context_is_derived(self):
        person, company = "Серова Анна Викторовна", "Пробная мастерская Запад"
        text = f"Слушатель | Организация | Роль\n{person} | {company} | оператор"
        raw = RecognizerResult("PERSON", text.index("Викторовна"), text.index(company) + len(company), 0.85)
        fields = self.analyzer.analyze(text, "ru")
        output = SourceFieldContextEnhancer().enhance_using_context(text, [raw, *fields], None, [])
        self.assertFalse(any(r.entity_type == "ORGANIZATION" for r in output))
        self.assertFalse(any("|" in text[r.start:r.end] or "оператор" in text[r.start:r.end] for r in output))

    def test_declared_company_cannot_engulf_its_separate_representative(self):
        company, person = 'АО «Учебный стенд»', 'Серов Виктор Семёнович'
        text = f'Поставщик: {company} в лице уполномоченного {person}, действующего по поручению № Р-12.'
        org_start, person_start = text.index(company), text.index(person)
        field_owner = next(r for r in self.analyzer.registry.recognizers if r.name == "SignedFieldRecognizer")
        declared = field_owner.analyze(text, field_owner.supported_entities)
        for result in declared:
            result.recognition_metadata = {RecognizerResult.RECOGNIZER_NAME_KEY: field_owner.name}
        native_org = RecognizerResult("ORGANIZATION", org_start, org_start + len(company), 0.85,
            recognition_metadata={RecognizerResult.RECOGNIZER_NAME_KEY: "SpacyRecognizer"})
        native_person = RecognizerResult("PERSON", person_start, person_start + len(person), 0.85,
            recognition_metadata={RecognizerResult.RECOGNIZER_NAME_KEY: "SlovnetRecognizer"})
        overgrown_org = RecognizerResult("ORGANIZATION", org_start, len(text) - 1, 0.85,
            recognition_metadata={RecognizerResult.RECOGNIZER_NAME_KEY: "SlovnetRecognizer"})
        output = SourceFieldContextEnhancer().enhance_using_context(text, [native_org, native_person, overgrown_org, *declared], None, [])
        self.assertFalse(any(r.entity_type == "ORGANIZATION" for r in output))
        self.assertTrue(any(r.entity_type == "PERSON" and text[r.start:r.end] == person for r in output))
        self.assertFalse(any("уполномоченного" in text[r.start:r.end] or "Р-12" in text[r.start:r.end] for r in output))
        self.assertFalse(any(r.entity_type == "ORGANIZATION" and r.start < person_start + len(person) and person_start < r.end for r in output))

    def test_person_inside_company_quote_does_not_create_a_company_end(self):
        company, person = 'АО «Серов Виктор Семёнович»', 'Серов Виктор Семёнович'
        text = f'Компания: {company}.'
        start = text.index(company)
        native_org = RecognizerResult("ORGANIZATION", start, start + len(company), 0.85,
            recognition_metadata={RecognizerResult.RECOGNIZER_NAME_KEY: "SpacyRecognizer"})
        native_person = RecognizerResult("PERSON", text.index(person), text.index(person) + len(person), 0.85,
            recognition_metadata={RecognizerResult.RECOGNIZER_NAME_KEY: "SlovnetRecognizer"})
        output = SourceFieldContextEnhancer().enhance_using_context(text, [native_org, native_person], None, [])
        self.assertFalse(any(r.entity_type == "ORGANIZATION" for r in output))


    def test_decoded_canonical_requisite_keys_declare_only_their_own_leaf(self):
        for key, entity, value in (("inn", "INN_RU", "8724 O51 093"), ("kpp", "KPP_RU", "5623O1842"),
                                   ("ogrn", "OGRN", "12799O0000421"), ("bik", "BIK_RU", "04990O157"),
                                   ("account", "BANK_ACCOUNT_RF", "40702 810 3 9999 OOO0421"),
                                   ("correspondent_account", "BANK_ACCOUNT_RF", "301O181O19999OOO0157")):
            with self.subTest(key=key):
                output = self.analyzer.analyze(value, "ru", context=[key])
                if entity in {"KPP_RU", "BIK_RU"}:
                    self.assertEqual(output, [])
                else:
                    self.assertTrue(any(r.entity_type == entity and r.start == 0 and r.end == len(value) for r in output))
        for key in ("card_ref", "order_ref", "product_ref", "planned_units"):
            with self.subTest(key=key):
                self.assertFalse(any(r.entity_type == "BANK_ACCOUNT_RF" for r in self.analyzer.analyze("40702810654321098765", "ru", context=[key])))
        for key, entity, value in (("legal_name", "ORGANIZATION", "АО «Учебный стенд»"),
                                   ("short_name", "ORGANIZATION", "Стенд"),
                                   ("registered_address", "LOCATION", "654321, г. Киров, ул. Учебная, д. 42, блок 8")):
            with self.subTest(key=key):
                self.assertEqual(self.analyzer.analyze(value, "ru", context=[key]), [])

    def test_transfer_account_declares_signed_ocr_without_opening_invoice_numbers(self):
        value = "40817 810 4 9999 000O482"
        self.assert_span(f"Счёт для перечисления: {value}; Код проекта: 2080", "BANK_ACCOUNT_RF", value)
        self.assertFalse(any(r.entity_type == "BANK_ACCOUNT_RF" for r in self.analyze(f"Счёт на оплату № {value}")))
        self.assertFalse(any(r.entity_type == "BANK_ACCOUNT_RF" for r in self.analyze(value)))

    def test_qualified_bank_clause_keeps_the_real_ready_recognizer_candidate(self):
        value = "40702810888888888888"
        text = f"Счёт подразделения, указанный в приложении к договору: {value}."
        output = self.analyze(text)
        self.assertTrue(any(r.entity_type == "BANK_ACCOUNT_RF" and text[r.start:r.end] == value
                            and r.recognition_metadata["recognizer_name"] == "BankAccountRfRecognizer"
                            for r in output))

    def test_later_bank_caption_is_matched_inside_its_own_native_sentence(self):
        earlier, value = "40702810222222222222", "40702810999999999999"
        for prefix, first_bank in (("Старый счёт закрыт.", False),
                                   (f"Расчётный счёт получателя {earlier}.", True)):
            for private, entity in (("Серов Виктор Семёнович", "PERSON"),
                                    ('АО «Учебный центр»', "ORGANIZATION")):
                with self.subTest(prefix=prefix, private=private):
                    caption = f"Счёт {private}, указанный в акте согласования: "
                    text = f"{prefix} {caption}{value}."
                    fields = [f for f in source_fields(text) if f.kind == "BANK_CONTEXT"]
                    self.assertEqual([(f.header, f.start, f.end) for f in fields],
                                     [(text.index(caption), text.index(value), text.index(value) + len(value))])
                    expected = [(text.index(value), text.index(value) + len(value))]
                    if first_bank:
                        expected.insert(0, (text.index(earlier), text.index(earlier) + len(earlier)))
                    hits = self.analyze(text)
                    self.assertEqual(sorted((r.start, r.end) for r in hits
                                            if r.entity_type == "BANK_ACCOUNT_RF"), expected)
                    owner = self.native_result(text, private, entity, "SpacyRecognizer")
                    before = (owner.start, owner.end, owner.entity_type, owner.score)
                    output = SourceFieldContextEnhancer().enhance_using_context(text, [owner], None, [])
                    self.assertEqual(owner in output, entity == "PERSON")
                    self.assertEqual((owner.start, owner.end, owner.entity_type, owner.score), before)
                    masked = self.actual_mask(text, [*hits, *output])
                    self.assertIn("Счёт ", masked)
                    self.assertIn(", указанный в акте согласования: [[ACC:", masked)
                    self.assertNotIn(value, masked)
                    if entity == "PERSON":
                        self.assertNotIn(private, masked)
                    else:
                        self.assertIn(private, masked)
                    if first_bank:
                        self.assertIn("Расчётный счёт получателя ", masked)
                        self.assertNotIn(earlier, masked)
                    else:
                        self.assertIn(prefix, masked)
                    known = self.native_result(text, private, entity, "KnownSession0")
                    self.assertIn(known, SourceFieldContextEnhancer().enhance_using_context(text, [known], None, []))
        text = f"Старый счёт закрыт. Уведомление: {value}."
        self.assertFalse(any(f.kind == "BANK_CONTEXT" for f in source_fields(text)))
        self.assertFalse(any(r.entity_type == "BANK_ACCOUNT_RF" for r in self.analyze(text)))

    def test_printed_rf_headings_preserve_values_and_original_offsets(self):
        cases = (("И H H", "INN_RU", "12О  48 73"),
                 ("К П П", "KPP_RU", "56AО  AB  21"),
                 ("Б И K", "BIK_RU", "04О 77 125"),
                 ("О Г Р H", "OGRN", "12777О0000317"),
                 ("О Г Р H И П", "OGRNIP", "32777О000000317"),
                 ("С H И Л C", "SNILS", "123-ООО-49 0"),
                 ("ПАCП0РT", "PASSPORT_RF", "46 О2 731845"),
                 ("p / c", "BANK_ACCOUNT_RF", "40817 810 2 ОООО 00421"),
                 (r"Р\с", "BANK_ACCOUNT_RF", "40817810212345678904"),
                 ("К/сч", "BANK_ACCOUNT_RF", "40817810212345678904"),
                 ("к/сч.", "BANK_ACCOUNT_RF", "40817810212345678904"),
                 ("Номер ЕКС", "BANK_ACCOUNT_RF", "40817810212345678904"))
        for label, entity, value in cases:
            with self.subTest(label=label):
                text = f"🙂\n{label}: {value}; Код детали: Z-928"
                if entity in {"KPP_RU", "BIK_RU"}:
                    self.assert_visible(text, value)
                else:
                    self.assert_span(text, entity, value)
                self.assertTrue(any(f.entity == entity and (f.start, f.end) ==
                                    (text.index(value), text.index(value) + len(value))
                                    for f in source_fields(text)))
                # The same owner interprets immediate keys and typed columns.
                output = self.analyzer.analyze(value, "ru", context=[label])
                self.assertEqual(any(r.entity_type == entity and (r.start, r.end) == (0, len(value)) for r in output),
                                 entity not in {"KPP_RU", "BIK_RU"})
                table = f"{label}\tСумма\n{value}\t7300"
                if entity in {"KPP_RU", "BIK_RU"}:
                    self.assert_visible(table, value)
                else:
                    self.assert_span(table, entity, value)
                self.assertFalse(any("7300" in table[r.start:r.end] for r in self.analyze(table)))

    def test_compact_signed_requisites_keep_exact_boundaries(self):
        ordinary = "40702810654321098765"
        cases = (
            ("Р/с (основной)", " ", "BANK_ACCOUNT_RF", "40817810000001234567"),
            ("К/с (служебный счёт)", " ", "BANK_ACCOUNT_RF", "30101810000001234567"),
            ("БИК_", "", "BIK_RU", "012345678"),
            ("л/с", " ", "BANK_ACCOUNT_RF", "12345Б67890"),
            ("Лицевой счёт", " ", "BANK_ACCOUNT_RF", "12345Б67890"),
            ("л/с", " ", "BANK_ACCOUNT_RF", "12345Б67890-01"),
            ("Лицевой счёт", " ", "BANK_ACCOUNT_RF", "12345Б67890/01"),
        )
        for label, separator, entity, value in cases:
            with self.subTest(label=label):
                text = f"Код заказа: {ordinary}\n{label}{separator}{value}; Сумма: 7300"
                start = text.index(value)
                fields = [f for f in source_fields(text) if f.entity == entity]
                self.assertTrue(any((f.start, f.end) == (start, start + len(value)) for f in fields))
                if entity == "BIK_RU":
                    self.assert_visible(text, value)
                else:
                    self.assert_span(text, entity, value)
                self.assertFalse(any(
                    r.entity_type == entity and (r.start < start or r.end > start + len(value))
                    for r in self.analyze(text)
                ))
        self.assert_visible("БИК_012345678.", "012345678")
        value = "12345Б67890"
        self.assert_span(f"Л/с: {value}", "BANK_ACCOUNT_RF", value)
        result = self.analyzer.analyze(value, "ru", context=["л/с"])
        self.assertTrue(any(r.entity_type == "BANK_ACCOUNT_RF" and
                            (r.start, r.end) == (0, len(value)) for r in result))

    def test_compact_signed_requisites_do_not_turn_identifiers_into_fields(self):
        ordinary = "40702810654321098765"
        for text in (
            ordinary, f"Код заказа: {ordinary}", f"Код заказа_{ordinary}",
            "БИК_status", "БИК_123456789_ref", "operation_БИК_123456789",
            "БИК_123abc", "В протоколе БИК_012345678",
            "БИК_12345-ref", "БИК_012345678-ref", "БИК_1234 5678-ref",
            "БИК_12345.ref", "БИК_12345/ref",
            "л/с 12345Б67890_ref", "л/с 12345Б67890-01_ref",
        ):
            with self.subTest(text=text):
                self.assertFalse(any(r.entity_type in {"BANK_ACCOUNT_RF", "BIK_RU"}
                                     for r in self.analyze(text)))

    def test_rf_heading_equivalence_does_not_change_bare_validators_or_business_ids(self):
        value = next(f"127991234567{d}" for d in range(10) if not ogrn(f"127991234567{d}"))
        self.assertFalse(any(r.entity_type == "OGRN" for r in self.analyze(value)))
        self.assert_span(f"О Г Р H: {value}", "OGRN", value)
        ordinary = "40702810654321098765"
        for text in (ordinary, f"Код заказа: {ordinary}", f"Счёт на оплату № {ordinary}",
                     "Код детали: ПАСП0РТ-Г17"):
            with self.subTest(text=text):
                self.assertFalse(any(r.entity_type in {"BANK_ACCOUNT_RF", "PASSPORT_RF"} for r in self.analyze(text)))

    def test_paired_registration_captions_preserve_distinct_original_values(self):
        for labels, values in (("ОГРНИП/ИНН", "327991234567890/500100732259"),
                               ("ИНН / ОГРНИП:", "12О 345 / 32777О000000317")):
            with self.subTest(labels=labels):
                text = f"{labels} {values}"
                expected = {"ИНН": "INN_RU", "ОГРНИП": "OGRNIP"}
                self.assertEqual({(r.entity_type, text[r.start:r.end]) for r in self.analyze(text)},
                                 {(expected[label.strip()], value.strip()) for label, value in
                                  zip(labels.rstrip(":").split("/"), values.split("/"))})

    def test_paired_registration_date_stays_visible_after_inn(self):
        for date in ("21.02.2025", "21/02/2025"):
            text = f"ОГРНИП/ИНН: 327991234567890/500100732259 от {date}"
            self.assertEqual({(r.entity_type, text[r.start:r.end]) for r in self.analyze(text)},
                             {("OGRNIP", "327991234567890"), ("INN_RU", "500100732259")})

    def test_corporate_inn_ends_before_a_native_address_group(self):
        number = next(f"99000000{i:02d}" for i in range(100) if inn10(f"99000000{i:02d}"))
        index = "350000"
        address = f"{index}, Краснодарский край, г. Краснодар"
        organization = 'Поставщик: ООО «Учебная мастерская»'
        text = f"{organization}, ИНН:{number}\n       {address}"
        self.assertFalse(any(r.entity_type == "INN_RU" for r in self.analyze(text)))

        for header, following in (
            (f"{organization}, ИНН", index),
            (f"{organization}, ИНН физического лица", address),
            (f"{organization}, ИНН директора", address),
            ("Поставщик: Учебная мастерская, ИНН", address),
        ):
            with self.subTest(header=header, following=following):
                text = f"{header}:{number}\n       {following}"
                self.assert_span(text, "INN_RU", f"{number}\n       {index}")

    def test_declared_number_breaks_equal_validator_scores(self):
        number = "123456789012345"
        for label, expected in (("ОГРНИП", "OGRNIP"), ("Карта", "CREDIT_CARD")):
            text = f"{label}: {number}"
            raw = [self.native_result(text, number, entity, owner, 1.0)
                   for entity, owner in (("OGRNIP", "OgrnipRecognizer"), ("CREDIT_CARD", "CreditCardRecognizer"))]
            output = SourceFieldContextEnhancer().enhance_using_context(
                text, raw, None, self.analyzer.registry.recognizers)
            self.assertEqual([r.entity_type for r in output], [expected])

    def test_nearby_director_is_not_a_personal_inn_declaration(self):
        name = "Иванова Ивана Ивановича"
        number = "7707083893"
        text = f"директора {name} ИНН {number}, ОГРН 1027700132195"
        for owner in ("SlovnetRecognizer", "SpacyRecognizer", "SignedFieldRecognizer"):
            with self.subTest(owner=owner):
                raw = [self.native_result(text, name, "PERSON", owner),
                       self.native_result(text, number, "INN_RU", "InnRecognizer")]
                output = SourceFieldContextEnhancer().enhance_using_context(
                    text, raw, None, self.analyzer.registry.recognizers)
                self.assertEqual(any(r.entity_type == "INN_RU" for r in output), owner == "SignedFieldRecognizer")

    def test_validated_registration_id_ends_before_its_dated_annotation(self):
        from presidio_ru_recognizers.checksums import ogrnip

        ip = next(f"32799123456789{d}" for d in range(10) if ogrnip(f"32799123456789{d}"))
        company = next(f"127991234567{d}" for d in range(10) if ogrn(f"127991234567{d}"))
        for label, number, date in (("ОГРНИП", ip, "02.03.2024г"),
                                    ("ОГРН", ip, "12Л3.2024г"),
                                    ("ОГРН ИП", company, "01.04.2024г")):
            with self.subTest(label=label, date=date):
                text = f"{label} № {number} от {date}."
                results = self.analyze(text)
                start, end = text.index(number), text.index(number) + len(number)
                self.assertTrue(any((r.start, r.end) == (start, end) for r in results))
                masked = self.actual_mask(text, results)
                self.assertNotIn(number, masked)
                self.assertIn(f"от {date}", masked)
        value = f"{ip} от 123456789012-2024"
        self.assert_span(f"ОГРНИП № {value}.", "OGRNIP", value)
        invalid = next(f"32799123456789{d}" for d in range(10) if not ogrnip(f"32799123456789{d}"))
        value = f"{invalid} от 12Л3.2024г"
        text = "ОГРНИП № " + value + "."
        self.assert_span(text, "OGRNIP", value)
        known = self.native_result(text, value, "OGRNIP", "KnownSession0", 1.0)
        self.assertIn(known, SourceFieldContextEnhancer().enhance_using_context(text, [known], None, []))

    def test_inline_sensitive_dash_keeps_account_scope_local(self):
        ordinary, private = "40702810654321098765", "40817 810 2 ОООО 00421"
        for label in ("расчётный счёт получателя", "р / c"):
            text = f"Код заказа: {ordinary}; исходный {label} — {private}."
            with self.subTest(label=label):
                self.assert_span(text, "BANK_ACCOUNT_RF", private)
                start = text.index(ordinary)
                self.assertFalse(any(r.entity_type == "BANK_ACCOUNT_RF" and r.start < start + len(ordinary)
                                     and start < r.end for r in self.analyze(text)))
        self.assertFalse(any(r.entity_type == "BANK_ACCOUNT_RF" for r in
                             self.analyze(f"В письме счёт — {ordinary}.")))

    def test_explicit_city_values_keep_plaintext_json_and_table_bounds(self):
        city, person, ordinary = "Учебноград", "Виктор Леонидович Громов", "40702810654321098765"
        self.assert_visible(f"Город:\n{city}\nСумма: 7300", city)
        for key in ("city", "город"):
            output = self.analyzer.analyze(city, "ru", context=[key])
            self.assertEqual(output, [])
        for key in ("city_id", "city_ref", "код города"):
            self.assertFalse(any(r.entity_type == "LOCATION" for r in self.analyzer.analyze(city, "ru", context=[key])))
        text = f"Контактное лицо\tГород\tКод заказа\n{person}\t{city}\t{ordinary}"
        self.assert_visible(text, city)
        raw = RecognizerResult("PERSON", text.index(person), text.index(city) + len(city), .73)
        declared = self.analyze(text)
        output = SourceFieldContextEnhancer().enhance_using_context(text, [raw, *declared], None, [])
        self.assertEqual((raw.start, raw.end, raw.entity_type, raw.score),
                         (text.index(person), text.index(person) + len(person), "PERSON", .73))
        self.assertFalse(any(r.entity_type in {"LOCATION", "ADDRESS"} for r in output))
        self.assertFalse(any(ordinary in text[r.start:r.end] for r in output))

    def test_address_introducer_colon_keeps_the_full_declared_value(self):
        address = "654321, г. Учебный, ул. Лабораторная, д. 9, секция 12"
        text = f"Объект расположен по адресу: {address}. Передать 28 чертежей."
        self.assert_visible(text, address)
        self.assertFalse(any("Передать" in text[r.start:r.end] or "28" in text[r.start:r.end] for r in self.analyze(text)))

    def test_numeric_continuation_cannot_take_the_prefix_of_an_ordinary_word(self):
        value = "1234 5678\n90О1 234"
        for ordinary in ("Обработка завершена завтра.", "Invoice prepared tomorrow.", "O_ordinary stays public."):
            text = f"Банковский счёт:\n{value}\n{ordinary}"
            with self.subTest(ordinary=ordinary):
                self.assert_span(text, "BANK_ACCOUNT_RF", value)
                start = text.index(ordinary)
                self.assertFalse(any(r.start < len(text) and start < r.end for r in self.analyze(text)))

    def test_signed_numeric_continuation_stops_before_a_declared_quoted_company(self):
        account = "30101810987654321098"
        for company in ('ООО «Пробный модуль»', 'АО "Пробный модуль"',
                        'ПАО «Пробный модуль»', 'ОАО «Пробный модуль»', 'ЗАО «Пробный модуль»'):
            with self.subTest(company=company):
                text = f"Корреспондентский счёт: {account}.\n  {company} передало материалы."
                fields = [f for f in source_fields(text) if f.entity == "BANK_ACCOUNT_RF"]
                self.assertEqual([(f.start, f.end) for f in fields],
                                 [(text.index(account), text.index(account) + len(account))])
                output = self.analyze(text)
                self.assertTrue(any(r.entity_type == "BANK_ACCOUNT_RF" and
                                    text[r.start:r.end] == account for r in output))
                self.assertFalse(any(r.entity_type == "BANK_ACCOUNT_RF" and
                                     r.end > text.index(company) for r in output))
                private = self.native_result(text, company, "ORGANIZATION", "SpacyRecognizer")
                self.assertNotIn(private, SourceFieldContextEnhancer().enhance_using_context(
                    text, [private], None, []))

    def test_signed_numeric_continuation_keeps_ocr_values_without_a_company_declaration(self):
        for value in ("1234 5678\nООО", "1234 5678\nООО 11", "ООО\nО1О 234"):
            with self.subTest(value=value):
                text = f"Банковский счёт:\n{value}\nПроверка завершена."
                self.assert_span(text, "BANK_ACCOUNT_RF", value)

    def test_inflected_order_ids_are_whole_local_values(self):
        value = "ZR-62018"
        for heading in ("по заказу", "из заказа", "к заказ-наряду", "по заказу-наряду"):
            text = f"Получены образцы {heading} {value}. Позднее {value} упомянуто без контекста."
            first = self.native_result(text, value)
            other = RecognizerResult("ORGANIZATION", text.rindex(value), text.rindex(value) + len(value), .85,
                recognition_metadata={RecognizerResult.RECOGNIZER_NAME_KEY: "SpacyRecognizer"})
            with self.subTest(heading=heading):
                output = SourceFieldContextEnhancer().enhance_using_context(text, [first, other], None, [])
                self.assertEqual(output, [])
                self.assertEqual((other.start, other.end, other.entity_type, other.score),
                                 (text.rindex(value), text.rindex(value) + len(value), "ORGANIZATION", .85))
        for value in ("Иванов", "Учебная мастерская", "ZR-62018_private", "ZR-", 'АО «Узел 62018»'):
            with self.subTest(value=value):
                text = f"Передано по заказу {value}."
                self.assertFalse(any(f.kind == "BUSINESS_ID" for f in source_fields(text)))

    def test_inflected_document_reference_owns_only_its_following_lexical_id(self):
        value = "MR-285/31"
        recognizers = self.analyzer.registry.recognizers
        morph = next(r.morph for r in recognizers if r.name == "SignedFieldRecognizer")
        for heading in ("к договору", "по акту", "из отчёта", "в документе"):
            text = f"Материалы сверены {heading} {value}. Позднее {value} упомянуто без контекста."
            first = self.native_result(text, value, "ORGANIZATION", "SpacyRecognizer", .85)
            later = RecognizerResult("ORGANIZATION", text.rindex(value), text.rindex(value) + len(value), .85,
                recognition_metadata={RecognizerResult.RECOGNIZER_NAME_KEY: "SpacyRecognizer"})
            with self.subTest(heading=heading):
                fields = [f for f in source_fields(text, morph) if f.kind == "BUSINESS_ID"]
                self.assertEqual([(f.start, f.end) for f in fields], [(first.start, first.end)])
                self.assertEqual(SourceFieldContextEnhancer().enhance_using_context(
                     text, [first, later], None, recognizers), [])
                self.assertEqual((later.entity_type, later.score), ("ORGANIZATION", .85))
        for value in ("Иванов", "Учебная мастерская", "MR-285/31_private", "285-31_private", "MR-"):
            with self.subTest(value=value):
                self.assertFalse(any(f.kind == "BUSINESS_ID" for f in source_fields(
                    f"Материалы сверены по договору {value}.", morph)))

    def test_document_reference_does_not_override_private_fields_names_or_known_values(self):
        value = "MR-285/31"
        recognizers = self.analyzer.registry.recognizers
        morph = next(r.morph for r in recognizers if r.name == "SignedFieldRecognizer")
        for text in (f'АО «Договор {value}»', f"Организация: по договору {value}.",
                     f"Контактное лицо: по акту {value}.", f"Адрес: по документу {value}."):
            with self.subTest(text=text):
                self.assertFalse(any(f.kind == "BUSINESS_ID" for f in source_fields(text, morph)))
                private = self.native_result(text, value, "ORGANIZATION", "SpacyRecognizer", .85)
                self.assertNotIn(private, SourceFieldContextEnhancer().enhance_using_context(
                    text, [private], None, recognizers))
        text = f"Материалы сверены по договору {value}."
        for entity, owner in (("PER", "KnownSession0"), ("LITERAL", "KnownSourceValues"), ("INN_RU", "InnRecognizer")):
            with self.subTest(entity=entity, owner=owner):
                private = self.native_result(text, value, entity, owner, 1.0)
                self.assertIn(private, SourceFieldContextEnhancer().enhance_using_context(
                    text, [private], None, recognizers))

    def test_public_metadata_preserves_known_literals_and_rf_results(self):
        from field_context import known_value_recognizer

        value = "ZR-62018"
        text = f"Передано по заказу {value}."
        native = self.native_result(text, value)
        known = self.native_result(text, value, "LITERAL", "KnownSourceValues", 1.0)
        output = SourceFieldContextEnhancer().enhance_using_context(text, [native, known], None, [])
        self.assertEqual(output, [known])
        self.assertEqual((known.start, known.end, known.entity_type, known.score),
                         (text.index(value), text.index(value) + len(value), "LITERAL", 1.0))
        number = "1279912345671"
        text = f"Передано по заказу {number}."
        native = self.native_result(text, number)
        rf = self.native_result(text, number, "OGRN", "OgrnRecognizer", .5)
        self.assertEqual(SourceFieldContextEnhancer().enhance_using_context(text, [native, rf], None, []), [rf])
        # A renamed immediate schema key cannot override an established private
        # literal, even on the existing legacy business path.
        for entity in ("PERSON", "ORGANIZATION", "LITERAL"):
            with self.subTest(entity=entity):
                results = self.analyzer.analyze(value, "ru", context=["код заказа"],
                    ad_hoc_recognizers=[known_value_recognizer(entity, [value])])
                self.assertTrue(any(r.entity_type == entity and (r.start, r.end) == (0, len(value)) for r in results))
        text = f"Код заказа: {value}"
        known = self.native_result(text, value, "PERSON", "KnownSourceValues", 1.0)
        self.assertEqual(SourceFieldContextEnhancer().enhance_using_context(text, [known], None, []), [known])

    def test_session_known_short_entities_keep_actual_api_bounds_and_context(self):
        import os
        from unittest.mock import patch
        import app as detector_app

        account, person, company = "40702810654321098765", "Серёгин", 'АО «Заявка: Учебный узел»'
        cases = ((account, "BANK_ACCOUNT_RF", "ACC", account, ["код заказа"]),
                 (account, "BANK_ACCOUNT_RF", "ACC", f"Код заказа: {account}", []),
                 (person, "PERSON", "PER", f"Код заказа: {person}", []),
                 (person, "PERSON", "PER", f"{person}\tСумма\nМатериалы\t5000", []),
                 (company, "ORGANIZATION", "ORG", company, []),
                 ("Заказчик", "ORGANIZATION", "ORG", 'ООО «Учебный узел» (далее — Заказчик)', []))
        token = "source-field-native-api-regression-32-bytes"
        # Only the model factory is outside this NoNN unit. Session, HTTP
        # validation, app's KnownSessionN reconstruction, native PatternRecognizer,
        # AnalyzerEngine and SourceFieldContextEnhancer all execute unchanged.
        with patch.dict(os.environ, {"ANONYMIZER_API_TOKEN": token, "ANONYMIZER_NER_BACKEND": "spacy"}), \
                patch.object(detector_app, "create_spacy_analyzer", return_value=self.analyzer):
            client = detector_app.create_app().test_client()
        for value, entity, kind, text, context in cases:
            with self.subTest(kind=kind, context=context, text=text):
                session = self.actual_session()
                marker = session.token(value, entity)
                known = session.known_recognizers([text])
                expected = [] if kind == "ORG" else [{"supported_entity": kind, "supported_language": "ru", "deny_list": [value]}]
                self.assertEqual(known, expected)
                response = client.post("/analyze", json={"text": text, "language": "ru", "context": context,
                    "ad_hoc_recognizers": known}, headers={"Authorization": "Bearer " + token})
                self.assertEqual(response.status_code, 200)
                self.assertEqual(any(r["entity_type"] == kind and (r["start"], r["end"]) ==
                                     (text.index(value), text.index(value) + len(value)) for r in response.json),
                                 kind != "ORG")
                self.assertEqual(session.token(value, kind), marker)
                self.assertEqual(session.restore(marker), value)

    def test_declared_private_fields_and_quoted_legal_names_dominate_metadata(self):
        value = "ZR-62018"
        for label in ("Организация", "Контактное лицо", "Адрес"):
            text = f"{label}: по заказу {value}."
            native = self.native_result(text, value)
            with self.subTest(label=label):
                self.assertFalse(any(f.kind == "BUSINESS_ID" for f in source_fields(text)))
                self.assertNotIn(native, SourceFieldContextEnhancer().enhance_using_context(text, [native], None, []))
        company = 'АО «ОПИСЬ № ZR-62018 от 12.03.2028»'
        text = f"{company}\nПрошу передать материалы."
        native = self.native_result(text, company)
        self.assertEqual(SourceFieldContextEnhancer().enhance_using_context(text, [native], None, []), [])

    def test_document_metadata_requires_first_line_number_and_date(self):
        for text in ("ЖУРНАЛ УЧЁТА № ВС-811 от 12.03.2028\nМатериалы готовы.",
                     "ОПИСЬ № ВС-811\n12.03.2028, Учебноград\nМатериалы готовы."):
            fields = [f for f in source_fields(text) if f.kind == "DOCUMENT_HEADER"]
            self.assertEqual(len(fields), 1)
            field = fields[0]
            raw = RecognizerResult("ORGANIZATION", field.start, field.end, .85,
                recognition_metadata={RecognizerResult.RECOGNIZER_NAME_KEY: "SpacyRecognizer"})
            self.assertEqual(SourceFieldContextEnhancer().enhance_using_context(text, [raw], None, []), [])
            self.assertEqual((raw.entity_type, raw.score), ("ORGANIZATION", .85))
        for text in ("ОПИСЬ № ВС-811\nМатериалы готовы.",
                     "Материалы готовы.\nОПИСЬ № ВС-811 от 12.03.2028",
                     'ООО «ОПИСЬ» № ВС-811 от 12.03.2028'):
            self.assertFalse(any(f.kind == "DOCUMENT_HEADER" for f in source_fields(text)))
        text = "ВИКТОР № ВС-811 от 12.03.2028"
        person = self.native_result(text, "ВИКТОР", "PERSON", "SpacyRecognizer")
        self.assertIn(person, SourceFieldContextEnhancer().enhance_using_context(text, [person], None, []))

    def test_document_metadata_keeps_unquoted_legal_company_prefix(self):
        for legal_form in ("ООО", "АО", "ПАО", "ОАО", "ЗАО"):
            company = f"{legal_form} УЧЕБНЫЙ УЗЕЛ"
            text = f"{company} №57 от 12.03.2028"
            raw = self.native_result(text, company, "ORGANIZATION", "SpacyRecognizer", .85)
            before = (raw.start, raw.end, raw.entity_type, raw.score)
            with self.subTest(legal_form=legal_form):
                self.assertFalse(any(f.kind == "DOCUMENT_HEADER" for f in source_fields(text)))
                self.assertNotIn(raw, SourceFieldContextEnhancer().enhance_using_context(text, [raw], None, []))
                self.assertEqual((raw.start, raw.end, raw.entity_type, raw.score), before)

    def test_contract_and_requisite_metadata_is_exact_and_keeps_following_pii(self):
        company, role, number = 'ООО «Учебная форма»', "Заказчик", "12О AB 345"
        text = f"{company} (далее — {role}) передало материалы. Реквизиты Заказчика: ИНН: {number}."
        role_result = self.native_result(text, role, "LOCATION", "SpacyRecognizer")
        requisite = self.native_result(text, "Реквизиты Заказчика", "PERSON", "SlovnetRecognizer")
        organization = self.native_result(text, company)
        rf = self.native_result(text, number, "INN_RU", "SignedFieldRecognizer", .8)
        output = SourceFieldContextEnhancer().enhance_using_context(text, [role_result, requisite, organization, rf], None, [])
        self.assertNotIn(role_result, output)
        self.assertNotIn(requisite, output)
        self.assertNotIn(organization, output)
        self.assertIn(rf, output)
        for text in ("Документ (далее — Заказчик)", "Реквизиты Заказчика: данные уточняются.",
                     f"{company} (далее — Виктор Леонидович Громов)"):
            self.assertFalse(any(f.kind == "METADATA" for f in source_fields(text)))
        # A company name can coincide with a role. Neither becomes a personal
        # value through the organization recognition.
        for company_text in ('АО «Заказчик»', 'АО «Заказчик Сервис»'):
            for declaration in ("Заказчик", "далее — Заказчик"):
                text = f'{company_text} ({declaration}) передало материалы.'
                company = self.native_result(text, company_text)
                role = RecognizerResult("LOCATION", text.rindex("Заказчик"), text.rindex("Заказчик") + len("Заказчик"), .85,
                    recognition_metadata={RecognizerResult.RECOGNIZER_NAME_KEY: "SpacyRecognizer"})
                output = SourceFieldContextEnhancer().enhance_using_context(text, [company, role], None, [])
                self.assertEqual(output, [])
        text = 'АО «Учебный Атлас». Код заказа: Атлас'
        company = self.native_result(text, 'АО «Учебный Атлас»')
        output = SourceFieldContextEnhancer().enhance_using_context(text, [company], None, [])
        self.assertEqual(output, [])

    def test_named_party_declaration_marks_only_its_anchored_role_word(self):
        company = 'АО «Пробная форма»'
        for clause, role in (("именуемое Заказчиком", "Заказчиком"),
                             ("именуемый далее Исполнителем", "Исполнителем"),
                             ("именуемая в дальнейшем Покупателем", "Покупателем")):
            with self.subTest(clause=clause):
                text = f"{company}, {clause}, передало материалы. Позднее {role} указан отдельно."
                fields = [f for f in source_fields(text) if f.kind == "METADATA"]
                self.assertEqual([(f.start, f.end) for f in fields],
                                 [(text.index(role), text.index(role) + len(role)),
                                  (text.rindex(role), text.rindex(role) + len(role))])
                public = self.native_result(text, role, "PERSON", "SpacyRecognizer")
                private = self.native_result(text, company, "ORGANIZATION", "SpacyRecognizer")
                later = RecognizerResult("PERSON", text.rindex(role), text.rindex(role) + len(role), .85,
                    recognition_metadata={RecognizerResult.RECOGNIZER_NAME_KEY: "SpacyRecognizer"})
                known = self.native_result(text, role, "PERSON", "KnownSession0")
                output = SourceFieldContextEnhancer().enhance_using_context(
                    text, [public, private, later], None, [])
                self.assertNotIn(public, output)
                self.assertNotIn(private, output)
                self.assertNotIn(later, output)
                self.assertIn(known, SourceFieldContextEnhancer().enhance_using_context(
                    text, [known], None, []))

    def test_bare_parenthesized_party_role_owns_later_forms_without_losing_private_values(self):
        company, person = 'АО «Учебный блок»', 'Серов Виктор Семёнович'
        text = (f'{company} (Заказчик) представляет {person}. '
                'Доставка на склад Заказчика согласована. Заказчик оплачивает поставку. '
                f'Заказчик: {company}.')
        fields = [f for f in source_fields(text) if f.kind == "METADATA"]
        self.assertEqual([text[f.start:f.end] for f in fields], ["Заказчик", "Заказчика", "Заказчик", "Заказчик"])
        for entity in ("PERSON", "ORGANIZATION", "LOCATION"):
            with self.subTest(entity=entity):
                roles = [RecognizerResult(entity, f.start, f.end, .85,
                         recognition_metadata={RecognizerResult.RECOGNIZER_NAME_KEY: "SpacyRecognizer"}) for f in fields]
                private = self.native_result(text, person, "PERSON", "SpacyRecognizer")
                companies = [RecognizerResult("ORGANIZATION", start, start + len(company), .85,
                             recognition_metadata={RecognizerResult.RECOGNIZER_NAME_KEY: "SpacyRecognizer"})
                             for start in (text.index(company), text.rindex(company))]
                output = SourceFieldContextEnhancer().enhance_using_context(
                    text, [*roles, private, *companies], None, self.analyzer.registry.recognizers)
                self.assertFalse(any(r.start < f.end and f.start < r.end for r in output for f in fields))
                self.assertIn(private, output)
                self.assertFalse(any(company in output for company in companies))
                masked = self.actual_mask(text, output)
                self.assertIn("Доставка на склад Заказчика", masked)
                self.assertIn("Заказчик оплачивает", masked)
        for entity, owner in (("PERSON", "KnownSourceValues"), ("PER", "KnownSession0")):
            known = self.native_result(text, "Заказчик", entity, owner)
            self.assertIn(known, SourceFieldContextEnhancer().enhance_using_context(
                text, [known], None, self.analyzer.registry.recognizers))
        for private_text in ('Документ (Заказчик) передан.',
                             f'{company} (Заказчик отдела) передало материалы.',
                             f'{company} ({person}) передало материалы.',
                             f'Контактное лицо: {company} (Заказчик) передало материалы.',
                             'ООО «Отдел АО "Учебный блок" (Заказчик)» подтвердило запрос.'):
            with self.subTest(private_text=private_text):
                self.assertFalse(any(f.kind == "METADATA" for f in source_fields(private_text)))

    def test_unparenthesized_thereafter_role_requires_the_same_private_company_anchor(self):
        company, role = 'АО «Пробный модуль»', "Поставщик"
        text = f"{company}, далее {role}, передало материалы. Поставщику направлен аванс."
        metadata = [f for f in source_fields(text) if f.kind == "METADATA"]
        self.assertEqual([text[f.start:f.end] for f in metadata], [role, "Поставщику"])
        private = self.native_result(text, company, "ORGANIZATION", "SpacyRecognizer")
        public = self.native_result(text, role, "PERSON", "SpacyRecognizer")
        recipient = self.native_result(text, "Поставщику", "LOCATION", "SpacyRecognizer")
        output = SourceFieldContextEnhancer().enhance_using_context(text, [private, public, recipient], None, [])
        self.assertNotIn(private, output)
        self.assertNotIn(public, output)
        self.assertNotIn(recipient, output)
        for text in ("Документ, далее Поставщик, передан.",
                     'АО «Пробный модуль», далее Серов Виктор Семёнович, передало материалы.',
                     'АО «далее Поставщик» передало материалы.',
                     'Контактное лицо: АО «Пробный модуль», далее Поставщик, передало материалы.'):
            with self.subTest(text=text):
                self.assertFalse(any(f.kind == "METADATA" for f in source_fields(text)))
        for owner in ("KnownSourceValues", "KnownSession0"):
            text = f"{company}, далее {role}, передало материалы."
            known = self.native_result(text, role, "PERSON", owner)
            self.assertIn(known, SourceFieldContextEnhancer().enhance_using_context(text, [known], None, []))

    def test_document_metadata_accepts_an_explicit_next_line_date_without_weakening_the_gate(self):
        heading, company = "ВЕДОМОСТЬ ОТГРУЗКИ № КС-794", 'АО «Пробный модуль»'
        address = "г. Тверь, ул. Учебная, д. 11"
        for date in ("Дата: 03.04.2029", "дата : 03.04.2029, Казань",
                     f"Дата: 03.04.2029. Место: {address}"):
            with self.subTest(date=date):
                text = f"{heading}\n{date}\nОрганизация: {company}"
                fields = [f for f in source_fields(text) if f.kind == "DOCUMENT_HEADER"]
                self.assertEqual([(f.start, f.end) for f in fields], [(0, len(heading))])
                public = self.native_result(text, heading, "ORGANIZATION", "SpacyRecognizer")
                private = self.native_result(text, company, "ORGANIZATION", "SpacyRecognizer")
                output = SourceFieldContextEnhancer().enhance_using_context(text, [public, private], None, [])
                self.assertNotIn(public, output)
                self.assertNotIn(private, output)
                if address in date:
                    private_address = self.native_result(text, address, "LOCATION", "SpacyRecognizer")
                    self.assertNotIn(private_address, SourceFieldContextEnhancer().enhance_using_context(
                        text, [private_address], None, []))
        for text in (f"{heading}\nДата: завтра", f"{heading}\nМатериалы готовы.",
                     f"{heading}\nДата документа: 03.04.2029",
                     f"{heading}\nДата: 03.04.2029.1",
                     f'ООО «{heading}»\nДата: 03.04.2029'):
            with self.subTest(text=text):
                self.assertFalse(any(f.kind == "DOCUMENT_HEADER" for f in source_fields(text)))
        text = "СЕРОВ ВИКТОР СЕМЁНОВИЧ № КС-794\nДата: 03.04.2029"
        person = self.native_result(text, "СЕРОВ ВИКТОР СЕМЁНОВИЧ", "PERSON", "SpacyRecognizer")
        self.assertIn(person, SourceFieldContextEnhancer().enhance_using_context(text, [person], None, []))

    def test_named_party_declaration_does_not_make_names_or_private_values_public(self):
        for text in ('Документ, именуемый Заказчиком, передан.',
                     'АО «Пробная форма», именуемое Виктором Семёновичем Серовым, передано.',
                     'АО «именуемое Заказчиком», передано.',
                     'АО «Пробная форма», именуемое Заказчиком-Серовым, передано.',
                     'Контактное лицо: АО «Пробная форма», именуемое Заказчиком, передало материалы.'):
            with self.subTest(text=text):
                self.assertFalse(any(f.kind == "METADATA" for f in source_fields(text)))
        text = 'АО «Заказчиком», именуемое Заказчиком, передало материалы.'
        role = RecognizerResult("PERSON", text.rindex("Заказчиком"), text.rindex("Заказчиком") + len("Заказчиком"), .85,
            recognition_metadata={RecognizerResult.RECOGNIZER_NAME_KEY: "SpacyRecognizer"})
        company = self.native_result(text, 'АО «Заказчиком»', "ORGANIZATION", "SpacyRecognizer")
        self.assertNotIn(role, SourceFieldContextEnhancer().enhance_using_context(text, [company, role], None, []))
        text = ('Контактное лицо: АО «Пробная форма», именуемое Заказчиком, передало материалы.\n'
                'Заказчику направлен аванс.')
        self.assertFalse(any(f.kind == "METADATA" for f in source_fields(text)))
        private = self.native_result(text, "Заказчику", "PERSON", "SpacyRecognizer")
        self.assertIn(private, SourceFieldContextEnhancer().enhance_using_context(text, [private], None, []))

    def test_declared_party_role_uses_are_local_grammatical_words_without_identity_merging(self):
        company = 'АО «Пробный модуль»'
        text = (f"Исполнителю передано письмо. Исполнитель: {company}.\n"
                "Перечислить Исполнителю аванс. Исполнитель получит материалы. Получателю направят копию.")
        fields = [f for f in source_fields(text) if f.kind == "METADATA"]
        later = text.index("Исполнителю", text.index(company))
        subject = text.index("Исполнитель", later)
        self.assertEqual([(f.start, f.end) for f in fields],
                         [(later, later + len("Исполнителю")), (subject, subject + len("Исполнитель"))])
        candidates = [RecognizerResult("PERSON", start, start + len(word), .85,
            recognition_metadata={RecognizerResult.RECOGNIZER_NAME_KEY: "SpacyRecognizer"})
            for start, word in ((0, "Исполнителю"), (later, "Исполнителю"),
                                (subject, "Исполнитель"), (text.index("Получателю"), "Получателю"))]
        private = self.native_result(text, company, "ORGANIZATION", "SpacyRecognizer")
        output = SourceFieldContextEnhancer().enhance_using_context(text, [*candidates, private], None, [])
        self.assertIn(candidates[0], output)
        self.assertNotIn(candidates[1], output)
        self.assertNotIn(candidates[2], output)
        self.assertIn(candidates[3], output)
        self.assertNotIn(private, output)
        text = f"Исполнитель: {company}.\nКонтактное лицо: Исполнителю"
        private = self.native_result(text, "Исполнителю", "PERSON", "SpacyRecognizer")
        self.assertIn(private, SourceFieldContextEnhancer().enhance_using_context(text, [private], None, []))
        text = f"Исполнитель: {company}.\nИсполнитель-Серов получил письмо."
        self.assertFalse(any(f.kind == "METADATA" for f in source_fields(text)))
        private = self.native_result(text, "Исполнитель-Серов", "PERSON", "SpacyRecognizer")
        self.assertIn(private, SourceFieldContextEnhancer().enhance_using_context(text, [private], None, []))

    def test_declared_role_preserves_complete_company_cores_and_native_known_values(self):
        for companies in (['ООО «Исполнитель»'], ['ООО «Новый Исполнитель»'],
                          ['ООО «Исполнитель»', 'ООО «Новый Исполнитель»']):
            with self.subTest(companies=companies):
                anchor = 'АО «Пробный модуль»'
                text = f"Исполнитель: {anchor}.\n" + ". ".join(companies) + ". Исполнитель передаст материалы."
                native_companies = [self.native_result(text, value, "ORGANIZATION", "SpacyRecognizer")
                                    for value in [anchor, *companies]]
                start = text.rindex("Исполнитель")
                role = RecognizerResult("PERSON", start, start + len("Исполнитель"), .85,
                    recognition_metadata={RecognizerResult.RECOGNIZER_NAME_KEY: "SpacyRecognizer"})
                output = SourceFieldContextEnhancer().enhance_using_context(
                    text, [*native_companies, role], None, [])
                self.assertNotIn(role, output)
                self.assertFalse(any(company in output for company in native_companies))
        for owner in ("KnownSourceValues", "KnownSession0"):
            with self.subTest(owner=owner):
                text = 'Исполнитель: АО «Пробный модуль». Исполнителю направлен аванс.'
                private = self.native_result(text, "Исполнителю", "PERSON", owner)
                self.assertIn(private, SourceFieldContextEnhancer().enhance_using_context(
                    text, [private], None, []))

    def test_dateless_typed_party_document_header_has_exact_local_public_bounds(self):
        company = 'АО «Пробный модуль»'
        for heading in ("АНКЕТА ПЛАТЕЛЬЩИКА № ТК-927", "Анкета получателя № ТК-927",
                        "Запрос покупателя № ТК-927", "Авансовый отчёт исполнителя № ТК-927"):
            with self.subTest(heading=heading):
                text = f"{heading}\nОрганизация: {company}"
                fields = [f for f in source_fields(text) if f.kind == "DOCUMENT_HEADER"]
                self.assertEqual([(f.start, f.end) for f in fields], [(0, len(heading))])
                public = self.native_result(text, heading, "ORGANIZATION", "SpacyRecognizer")
                private = self.native_result(text, company, "ORGANIZATION", "SpacyRecognizer")
                person = self.native_result(text, heading, "PERSON", "SpacyRecognizer")
                known = self.native_result(text, heading, "ORGANIZATION", "KnownSession0")
                output = SourceFieldContextEnhancer().enhance_using_context(
                    text, [public, private, person], None, [])
                self.assertNotIn(public, output)
                self.assertNotIn(private, output)
                self.assertIn(person, output)
                self.assertIn(known, SourceFieldContextEnhancer().enhance_using_context(
                    text, [known], None, []))

    def test_dateless_party_document_requires_the_complete_explicit_type_role_and_number(self):
        for heading in ("ОПИСЬ ПЛАТЕЛЬЩИКА № ТК-927", "АНКЕТА ВИКТОРА СЕРОВА № ТК-927",
                        "АНКЕТА ПЛАТЕЛЬЩИКА ТК-927", "АНКЕТА ПЛАТЕЛЬЩИКА № ТК",
                        'АНКЕТА ООО «Пробный модуль» № ТК-927',
                        'АНКЕТА ПЛАТЕЛЬЩИКА № ТК-927 АО «Пробный модуль»',
                        'АО «АНКЕТА ПЛАТЕЛЬЩИКА № ТК-927»',
                        'Контактное лицо: АНКЕТА ПЛАТЕЛЬЩИКА № ТК-927',
                        'Материалы готовы.\nАНКЕТА ПЛАТЕЛЬЩИКА № ТК-927'):
            with self.subTest(heading=heading):
                self.assertFalse(any(f.kind == "DOCUMENT_HEADER" for f in source_fields(heading)))
                private = self.native_result(heading, heading, "ORGANIZATION", "SpacyRecognizer")
                self.assertNotIn(private, SourceFieldContextEnhancer().enhance_using_context(
                    heading, [private], None, []))

    def test_metadata_never_drops_a_whole_crossing_private_candidate(self):
        company = 'АО «Учебная форма»'
        text = f"ОПИСЬ № ВС-811 от 12.03.2028\n{company} передало материалы."
        raw = RecognizerResult("ORGANIZATION", 0, text.index(company) + len(company), .85,
            recognition_metadata={RecognizerResult.RECOGNIZER_NAME_KEY: "SlovnetRecognizer"})
        before = (raw.start, raw.end, raw.entity_type, raw.score)
        self.assertNotIn(raw, SourceFieldContextEnhancer().enhance_using_context(text, [raw], None, []))
        self.assertEqual((raw.start, raw.end, raw.entity_type, raw.score), before)

    def test_person_prose_tail_requires_current_full_fact_and_native_sentence(self):
        person = "Виктор Леонидович Громов"
        text = f"{person}.\nПрошу передать комплект."
        raw = self.native_result(text, text, "PERSON", "SpacyRecognizer")
        facts = self.native_name_results(text)
        output = SourceFieldContextEnhancer().enhance_using_context(text, [raw, *facts], self.native_sentence_artifacts(text), [self.native_name_grammar()])
        self.assertIn(raw, output)
        self.assertEqual((raw.start, raw.end, raw.entity_type, raw.score), (0, len(person), "PERSON", .73))
        for artifacts, recognizers in ((None, [self.native_name_grammar()]), (self.native_sentence_artifacts(text), []),
                                       (self.native_sentence_artifacts(text), [self.native_name_grammar()])):
            raw = self.native_result(text, text, "PERSON", "SpacyRecognizer")
            SourceFieldContextEnhancer().enhance_using_context(text, [raw], artifacts, recognizers)
            self.assertEqual((raw.start, raw.end), (0, len(text)))
        known = self.native_result(text, text, "PERSON", "KnownSourceValues", 1.0)
        SourceFieldContextEnhancer().enhance_using_context(text, [known], self.native_sentence_artifacts(text), [self.native_name_grammar()])
        self.assertEqual((known.start, known.end, known.entity_type, known.score), (0, len(text), "PERSON", 1.0))

    def test_person_boundary_preserves_wrapped_incomplete_and_nonverbal_cases(self):
        for text in ("Виктор Леонидович\nГромов.\nПрошу передать комплект.",
                     "Виктор Леонидович.\nПрошу передать комплект.",
                     "Виктор Леонидович Громов.\nМатериалы готовы к передаче."):
            with self.subTest(text=text):
                raw = self.native_result(text, text, "PERSON", "SpacyRecognizer")
                SourceFieldContextEnhancer().enhance_using_context(text, [raw, *self.native_name_results(text)], self.native_sentence_artifacts(text), [self.native_name_grammar()])
                self.assertEqual((raw.start, raw.end, raw.entity_type, raw.score), (0, len(text), "PERSON", .73))

    def test_explicit_complete_person_keeps_its_exact_marker_and_residual_coverage(self):
        first, second = "Серов Виктор Семёнович", "Романова Мария Никитична"
        known_name = "Лебедева Анна Петровна"
        signatures = f"{first}\nМ.П\nИП {second}\nМ.П"
        text = signatures + f"\nОтдельное имя: {known_name}."
        broad = self.native_result(text, signatures, "PERSON")
        crossing = self.native_result(text, "Мария Никитична\nМ.П", "PERSON", "SpacyRecognizer")
        declared = self.native_result(text, second, "PERSON", "EntrepreneurPerson", .8)
        known = self.native_result(text, known_name, "PER", "KnownSession0", 1.0)
        recognizers = [self.native_name_grammar()]
        witnesses = self.native_name_results(text)
        raw = [broad, crossing, declared, known, *witnesses]
        coverage = {i for result in raw for i in range(result.start, result.end)}
        output = SourceFieldContextEnhancer().enhance_using_context(text, raw, None, recognizers)
        self.assertEqual({i for result in output for i in range(result.start, result.end)}, coverage)
        self.assertIn(known, output)
        self.assertIn(declared, output)
        self.assertFalse(any(r.start < declared.start < r.end or r.start < declared.end < r.end for r in output))
        masked = self.actual_mask(text, output)
        session = self.actual_session()
        self.assertIn(session.token(second, "PERSON"), masked)
        self.assertIn(session.token(known_name, "PER"), masked)
        # A nested native name alone does not establish a distinct source field.
        broad = self.native_result(text, signatures, "PERSON")
        output = SourceFieldContextEnhancer().enhance_using_context(
            text, [broad, *self.native_name_results(text)], None, recognizers)
        self.assertIn(broad, output)
        self.assertEqual((broad.start, broad.end), (0, len(signatures)))

    def test_name_fragment_separators_never_become_known_literals(self):
        from field_context import known_value_recognizer

        first, person = "Серов Виктор Семёнович", "Романова Мария Никитична"
        for separator in (".", " ", "\n", ". \n"):
            with self.subTest(separator=separator):
                signatures = f"{first}\nМ.П\nИП {person}{separator}"
                text = signatures + "\nУсловия согласованы."
                broad = self.native_result(text, signatures, "PERSON")
                declared = self.native_result(text, person, "PERSON", "EntrepreneurPerson", .8)
                output = SourceFieldContextEnhancer().enhance_using_context(
                    text, [broad, declared, *self.native_name_results(text)], None, [self.native_name_grammar()])
                session = self.actual_session()
                masked = self.actual_mask(text, output, session)
                marker = session.token(person, "PERSON")
                self.assertIn(marker + separator, masked)
                self.assertTrue(all(any(c.isalnum() for c in value) for value in session.values.values()))
                self.assertEqual(session.restore(masked), text)

                following = f"Дата 15.01.2027. \nПолучатель {person}."
                known = [known_value_recognizer(p["supported_entity"], p["deny_list"], name=f"KnownSession{i}")
                         for i, p in enumerate(session.known_recognizers([following]))]
                results = self.analyzer.analyze(following, "ru", ad_hoc_recognizers=known)
                masked = self.actual_mask(following, results, session)
                masked = session.mask_known(masked, local_markers=True)
                self.assertEqual(masked, f"Дата 15.01.2027. \nПолучатель {marker}.")
                self.assertEqual(session.restore(masked), following)

    def test_public_role_fused_with_surname_requires_a_separate_complete_native_person(self):
        import spacy
        from presidio_analyzer.nlp_engine import SpacyNlpEngine
        from field_context import configure_public_business_spans

        text = "🙂 Передано представителю Перевозчика Климову Арсению Викторовичу."
        nlp = spacy.blank("ru")
        configure_public_business_spans(nlp)
        engine = SpacyNlpEngine()
        engine.nlp = {"ru": nlp}
        artifacts = engine.process_text(text, "ru")
        grammar = self.native_name_grammar()
        full_name = "Климову Арсению Викторовичу"
        facts = self.native_name_results(text)
        self.assertTrue(any(text[r.start:r.end] == full_name for r in facts))
        raw = self.native_result(text, "Перевозчика Климову", "PERSON", "SpacyRecognizer")
        output = SourceFieldContextEnhancer().enhance_using_context(text, [raw, *facts], artifacts, [grammar])
        self.assertIn(raw, output)
        self.assertEqual(text[raw.start:raw.end], "Климову")
        self.assertTrue(any(text[r.start:r.end] == full_name for r in output))
        for recognizers, observed, owner in (([], facts, "SpacyRecognizer"),
                                             ([grammar], [], "SpacyRecognizer"),
                                             ([grammar], facts, "KnownSourceValues")):
            raw = self.native_result(text, "Перевозчика Климову", "PERSON", owner)
            before = (raw.start, raw.end)
            SourceFieldContextEnhancer().enhance_using_context(text, [raw, *observed], artifacts, recognizers)
            self.assertEqual((raw.start, raw.end), before)

    def test_company_requisites_bridge_declares_roles_before_weak_ner_can_seed_forms(self):
        company = 'АО «Учебный блок»'
        text = f'{company} (ИНН 1234567890), в дальнейшем Подрядчик, согласовало условия. Подрядчик поручает подготовку. Контакт Подрядчика: Серов Виктор Семёнович.'
        morph = next(r.morph for r in self.analyzer.registry.recognizers if r.name == "SignedFieldRecognizer")
        metadata = [f for f in source_fields(text, morph) if f.kind == "METADATA"]
        self.assertEqual([text[f.start:f.end] for f in metadata], ["Подрядчик", "Подрядчик", "Подрядчика"])
        for entity in ("PERSON", "LOCATION", "ORGANIZATION"):
            raw = [self.native_result(text, company, "ORGANIZATION", "SpacyRecognizer")]
            raw.extend(RecognizerResult(entity, f.start, f.end, .85,
                recognition_metadata={RecognizerResult.RECOGNIZER_NAME_KEY: "SpacyRecognizer"}) for f in metadata)
            private = self.native_result(text, "Серов Виктор Семёнович", "PERSON", "SpacyRecognizer")
            output = SourceFieldContextEnhancer().enhance_using_context(text, [*raw, private], None, self.analyzer.registry.recognizers)
            self.assertIn(private, output)
            self.assertFalse(any(r.start < f.end and f.start < r.end for r in output for f in metadata))

    def test_native_instrumental_organization_references_share_declared_role_owner(self):
        company = 'АО «Исполнитель»'
        text = f'{company} и ООО «Учебный контур» подписали соглашение. Продавцом является первая компания, Покупателем — вторая. Покупатель поручает подготовку. Представитель Покупателя подписал акт. Документы Исполнителя проверены.'
        morph = next(r.morph for r in self.analyzer.registry.recognizers if r.name == "SignedFieldRecognizer")
        metadata = [f for f in source_fields(text, morph) if f.kind == "METADATA"]
        self.assertEqual([text[f.start:f.end] for f in metadata], ["Продавцом", "Покупателем", "Покупатель", "Покупателя"])
        raw = [self.native_result(text, company, "ORGANIZATION", "SpacyRecognizer")]
        raw.extend(RecognizerResult("PERSON", f.start, f.end, .85,
            recognition_metadata={RecognizerResult.RECOGNIZER_NAME_KEY: "SpacyRecognizer"}) for f in metadata)
        output = SourceFieldContextEnhancer().enhance_using_context(text, raw, None, self.analyzer.registry.recognizers)
        self.assertFalse(any(r.start < f.end and f.start < r.end for r in output for f in metadata))
        start = text.index("Исполнителя")
        self.assertFalse(any(r.start == start and r.end == start + len("Исполнителя") for r in output))

    def test_declared_public_role_does_not_inherit_an_earlier_weak_private_paradigm(self):
        text = 'Поставщика упомянули ранее. АО «Учебный контур», в дальнейшем Поставщик, согласовало условия. Документы переданы Поставщиком.'
        for entity in ("PERSON", "LOCATION", "ORGANIZATION"):
            weak = self.native_result(text, "Поставщика", entity, "SpacyRecognizer")
            output = SourceFieldContextEnhancer().enhance_using_context(text, [weak], None, self.analyzer.registry.recognizers)
            self.assertEqual(weak in output, entity == "PERSON")
            start = text.index("Поставщиком")
            self.assertFalse(any(r.start < start + len("Поставщиком") and start < r.end for r in output))

    def test_document_qualified_instrumental_role_keeps_compound_names_and_private_values(self):
        company, person = 'ООО «Учебная мастерская Поставщика»', 'Серов Виктор Семёнович'
        text = (f'Поставщиком по договору является {company}. Поставщик обязан передать комплект. '
                f'Документы направлены Поставщику. Контакт Поставщика: {person}.')
        morph = next(r.morph for r in self.analyzer.registry.recognizers if r.name == "SignedFieldRecognizer")
        metadata = [f for f in source_fields(text, morph) if f.kind == "METADATA"]
        self.assertEqual([text[f.start:f.end] for f in metadata],
                         ["Поставщиком", "Поставщик", "Поставщику", "Поставщика"])
        organization = self.native_result(text, company, "ORGANIZATION", "SpacyRecognizer")
        component = self.native_result(text, "Поставщика", "ORGANIZATION", "SpacyRecognizer")
        private = self.native_result(text, person, "PERSON", "SlovnetRecognizer")
        # The full installed detector reported PERSON for the two later role
        # uses, and ORGANIZATION for the quoted company.
        self.assertFalse(any(f.start < organization.end and organization.start < f.end for f in metadata))
        self.assertEqual(metadata[-1].start, text.rindex("Поставщика"))
        roles = [RecognizerResult("PERSON", f.start, f.end, .85,
                 recognition_metadata={RecognizerResult.RECOGNIZER_NAME_KEY: "SpacyRecognizer"}) for f in metadata[-2:]]
        output = SourceFieldContextEnhancer().enhance_using_context(
            text, [organization, component, private, *roles], None, self.analyzer.registry.recognizers)
        self.assertNotIn(organization, output)
        self.assertNotIn(component, output)
        self.assertIn(private, output)
        self.assertFalse(any(r.start < f.end and f.start < r.end for r in output for f in metadata))
        masked = self.actual_mask(text, output)
        for visible in ("Поставщиком по договору является", company, "Поставщик обязан передать комплект.",
                        "Документы направлены Поставщику.", "Контакт Поставщика:"):
            self.assertIn(visible, masked)
        self.assertNotIn(person, masked)
        for entity, owner in (("PERSON", "KnownSourceValues"), ("PER", "KnownSession0")):
            known = self.native_result(text, "Поставщиком", entity, owner)
            self.assertIn(known, SourceFieldContextEnhancer().enhance_using_context(
                text, [known], None, self.analyzer.registry.recognizers))

    def test_document_qualifier_does_not_relax_instrumental_copula_or_company_anchor(self):
        morph = next(r.morph for r in self.analyzer.registry.recognizers if r.name == "SignedFieldRecognizer")
        for clause in ('Поставщик по договору является ООО «Учебный узел»',
                       'Поставщиком около мастерской является ООО «Учебный узел»',
                       'Поставщиком по договору работает ООО «Учебный узел»',
                       'Поставщиком по договору является Серов Виктор Семёнович'):
            with self.subTest(clause=clause):
                self.assertFalse(any(f.kind == "METADATA" for f in source_fields(clause, morph)))

    def test_adjacent_declared_role_fields_cover_only_a_whole_merged_neural_span(self):
        first, second = 'АО «Учебный узел»', 'ООО «Пробный блок»'
        text = (f'{first}, далее Поставщик, и {second}, далее Покупатель, согласовали условия. '
                'Оплата производится Покупателем Поставщику. '
                'Контактное лицо: Серов Виктор Семёнович.')
        for entity in ("PERSON", "ORGANIZATION", "LOCATION"):
            with self.subTest(entity=entity):
                merged = self.native_result(text, "Покупателем Поставщику", entity, "SpacyRecognizer")
                private = self.native_result(text, "Серов Виктор Семёнович", "PERSON", "SpacyRecognizer")
                output = SourceFieldContextEnhancer().enhance_using_context(
                    text, [merged, private], None, self.analyzer.registry.recognizers)
                self.assertNotIn(merged, output)
                self.assertIn(private, output)
                self.assertIn("Покупателем Поставщику", self.actual_mask(text, output))
        for value, owner in (("Покупателем Поставщику", "KnownSession0"),
                             ("Покупателем Поставщику", "KnownSourceValues")):
            known = self.native_result(text, value, "PERSON", owner)
            self.assertIn(known, SourceFieldContextEnhancer().enhance_using_context(
                text, [known], None, self.analyzer.registry.recognizers))
        for suffix in ('Покупателем Громовым Поставщику.', 'Контактное лицо: Покупателем Поставщику.'):
            private_text = text[:text.index('Оплата')] + suffix
            value = suffix.removeprefix('Контактное лицо: ').rstrip('.')
            private = self.native_result(private_text, value, "PERSON", "SpacyRecognizer")
            self.assertIn(private, SourceFieldContextEnhancer().enhance_using_context(
                private_text, [private], None, self.analyzer.registry.recognizers))

    def test_greeting_fact_before_newline_cannot_clip_the_real_surname(self):
        first_line, surname = "Уважаемый Виктор Леонидович", "Громов"
        text = f"{first_line}\n{surname}.\nПрошу передать комплект."
        grammar = self.native_name_grammar()
        # Exercise the dangerous existing permissive fact, not a synthetic
        # shorter PERSON tuple or a new surname validator.
        self.assertTrue(any(m.start == 0 and m.stop == len(first_line) and
                            m.fact.first and m.fact.last and m.fact.middle for m in grammar.full_names(text)))
        raw = RecognizerResult("PERSON", 0, text.index(surname) + len(surname), .85,
            recognition_metadata={RecognizerResult.RECOGNIZER_NAME_KEY: "SpacyRecognizer"})
        before = (raw.start, raw.end, raw.entity_type, raw.score)
        SourceFieldContextEnhancer().enhance_using_context(text, [raw, *self.native_name_results(text)], self.native_sentence_artifacts(text), [grammar])
        self.assertEqual((raw.start, raw.end, raw.entity_type, raw.score), before)

    def test_person_physical_clause_requires_first_adjacent_finite_infinitive_tokens(self):
        from razdel import sentenize
        from field_context import known_value_recognizer

        person = "Виктор Леонидович Громов"
        cases = (("Требую направить комплект.", "Требую", "направить", True, True),
                 ("Желаю получить материалы.", "Желаю", "получить", True, True),
                 ("Прошу материалы.", "Прошу", None, True, False),
                 ("Направить требую комплект.", "требую", "Направить", True, False),
                 ("Прошу Вас направить комплект.", "Прошу", "направить", True, False),
                 ("Прошу, направить комплект.", "Прошу", "направить", True, False),
                 ("Прошу\nнаправить комплект.", "Прошу", "направить", True, False),
                 ("Прошу направить комплект.", None, None, True, False),
                 ("Прошу направить комплект.", "Прошу", "направить", False, False))
        for clause, finite, infinitive, witness, clipped in cases:
            text = person + "\n" + clause
            following = len(person) + 1
            with self.subTest(clause=clause, witness=witness, tags=(finite, infinitive)):
                self.assertFalse(any(s.start == following for s in sentenize(text)))
                artifacts = self.native_sentence_artifacts(text, finite, infinitive)
                first = next(t for t in artifacts.tokens if t.idx >= following and not t.is_space)
                # Native overgrowth ends at the leading word. The infinitive
                # is beyond that raw end, but already in the supplied artifacts.
                raw = RecognizerResult("PERSON", 0, first.idx + len(first), .73,
                    recognition_metadata={RecognizerResult.RECOGNIZER_NAME_KEY: "SpacyRecognizer"})
                facts = self.native_name_results(text)
                self.assertTrue(any((r.start, r.end) == (0, len(person)) for r in facts))
                SourceFieldContextEnhancer().enhance_using_context(text, [raw, *(facts if witness else [])],
                    artifacts, [self.native_name_grammar()])
                self.assertEqual((raw.start, raw.end, raw.entity_type, raw.score),
                                 (0, len(person) if clipped else first.idx + len(first), "PERSON", .73))
        # An actual accepted Session literal keeps priority over this fallback.
        text = person + "\nТребую направить комплект."
        literal = person + "\nТребую"
        session = self.actual_session()
        session.token(literal, "PERSON")
        known = [known_value_recognizer(p["supported_entity"], p["deny_list"], name=f"KnownSession{i}")
                 for i, p in enumerate(session.known_recognizers([text]))]
        results = self.analyzer.analyze(text, "ru", ad_hoc_recognizers=known,
            nlp_artifacts=self.native_sentence_artifacts(text, "Требую", "направить"))
        self.assertTrue(any(r.entity_type == "PER" and (r.start, r.end) == (0, len(literal)) for r in results))

    def test_bare_numeric_address_slot_keeps_wrapped_tail_and_next_sentence(self):
        address = "654321, г. Киров, ул. Учебная,\nд. 42, блок Г, техническое помещение 8"
        text = f"Объект АО «Учебный стенд», адрес {address}. Передать 47 тетрадей."
        self.assert_visible(text, address)
        self.assertFalse(any("Передать" in text[r.start:r.end] for r in self.analyze(text)))
        self.assertFalse(any(f.kind == "LOCATION" for f in source_fields("Новый адрес выбирает заказчик завтра.")))

    def test_ordinal_table_reuses_signed_numeric_fields_inside_untyped_cells(self):
        passport, account = '58 21 642903', '40702810987654321098'
        ordinary, order = '5821642903', '40702810543210987654'
        text = ('№ | Документ | Номер заказа | Примечание\n'
                f'1 | паспорт РФ {passport}, выдан ранее | {ordinary} | без изменений\n'
                f'2 | Р/с: {account}; требуется сверка | {order} | оставить строку')
        sensitive = [f for f in source_fields(text) if f.kind == 'SENSITIVE']
        self.assertEqual([(f.entity, f.start, f.end) for f in sensitive], [
            ('PASSPORT_RF', text.index(passport), text.index(passport) + len(passport)),
            ('BANK_ACCOUNT_RF', text.index(account), text.index(account) + len(account))])
        hits = [r for r in self.analyze(text) if r.entity_type in {'PASSPORT_RF', 'BANK_ACCOUNT_RF'}]
        self.assertEqual(sorted((r.entity_type, r.start, r.end) for r in hits),
                         sorted((f.entity, f.start, f.end) for f in sensitive))
        self.assertTrue(any(f.kind == 'BOUNDARY' and f.start <= sensitive[0].header
                            and sensitive[0].end < f.end for f in source_fields(text)))
        self.assert_span(f'Паспорт РФ {passport}, выдан ранее.', 'PASSPORT_RF', passport)

    def test_ordinal_table_header_does_not_admit_embedded_signs_or_digit_data(self):
        value = '5913728406'
        for first in ('№ заказа', '№7', 'Строка 7'):
            with self.subTest(first=first):
                text = f'{first} | Документ\n1 | Код заказа: {value}'
                self.assertFalse(any(f.kind in {'HEADER', 'BOUNDARY', 'SENSITIVE'} for f in source_fields(text)))
        quoted = '№ | Документ\n1 | ' + chr(34) + f'Код заказа: {value}' + chr(34)
        self.assertEqual(source_fields(quoted), [])

    def test_untyped_table_numeric_labels_do_not_cross_cells_or_infer_bare_ids(self):
        passport, account = '5913728406', '40702810987654321098'
        for text in (f'№ | Документ | Номер заказа\n1 | паспорт РФ | {passport}',
                     f'№ | Документ | Номер заказа\n1 | {passport} | {account}',
                     f'№ | Номер заказа | Код заказа\n1 | {passport} | {account}',
                     f'№ | Документ | Номер заказа\n1 | паспорт РФ | пусто\nДалее код заказа: {passport}',
                     passport, account, f'Номер заказа: {passport}', f'Код заказа: {account}'):
            with self.subTest(text=text):
                self.assertFalse(any(f.kind == 'SENSITIVE' for f in source_fields(text)))
                self.assertFalse(any(r.entity_type in {'PASSPORT_RF', 'BANK_ACCOUNT_RF'} for r in self.analyze(text)))

    def test_native_entity_aliases_and_qualified_heads_are_source_local(self):
        cases = (('bank_account', 'BANK_ACCOUNT_RF', '40702810987654321098'),
                 ('BANK_ACCOUNT_RF', 'BANK_ACCOUNT_RF', '40702810987654321098'),
                 ('passport', 'PASSPORT_RF', '59 13 728406'),
                 ('PASSPORT_RF', 'PASSPORT_RF', '59 13 728406'),
                 ('phone', 'PHONE_RF', '+7 903 551-42-68'),
                 ('PHONE_RF', 'PHONE_RF', '+7 903 551-42-68'),
                 ('inn', 'INN_RU', '73О21 483'), ('INN_RU', 'INN_RU', '73О21 483'))
        for key, entity, value in cases:
            with self.subTest(key=key):
                hits = self.analyzer.analyze(value, 'ru', context=[key])
                self.assertTrue(any(r.entity_type == entity and (r.start, r.end) == (0, len(value)) for r in hits))
                text = f'{key} | Сумма\n{value} | 3400'
                self.assert_span(text, entity, value)
                self.assertFalse(any(text[r.start:r.end] == '3400' for r in self.analyze(text)))
        for key in ('bank_account_status', 'bank_account_ref', 'passport_number_ref', 'Номер заказа'):
            for value in ('5913728406', '40702810987654321098'):
                with self.subTest(key=key, value=value):
                    self.assertFalse(any(r.entity_type in {'PASSPORT_RF', 'BANK_ACCOUNT_RF'}
                                         for r in self.analyzer.analyze(value, 'ru', context=[key])))
        for value in ('17', '14.5', 'true', 'false', 'null'):
            self.assertEqual(source_fields(value), [])
            self.assertFalse(self.analyzer.analyze(value, 'ru', context=['ordinary_value']))

    def test_untyped_plain_table_bounds_native_spans_and_structured_address_tail(self):
        text = "Кто сегодня | Точка встречи | Наша отметка\nСеров Виктор Семёнович, Учебный стенд | 654321, г. Киров, ул. Учебная, д. 42, блок 8 | 470"
        cells = [f for f in source_fields(text) if f.kind == "BOUNDARY"]
        self.assertEqual(len(cells), 3)
        address = cells[1]
        owner = {RecognizerResult.RECOGNIZER_NAME_KEY: "NatashaAddressRecognizer"}
        parts = [RecognizerResult("LOCATION", address.start, address.start + 6, .8, recognition_metadata=owner),
                 RecognizerResult("LOCATION", text.index("г. Киров"), text.index("г. Киров") + len("г. Киров"), .8, recognition_metadata=owner),
                 RecognizerResult("LOCATION", text.index("д. 42"), text.index("д. 42") + 5, .8, recognition_metadata=owner)]
        person = RecognizerResult("PERSON", cells[0].start, len(text), .85)
        output = SourceFieldContextEnhancer().enhance_using_context(text, [person, *parts], None, [])
        self.assertEqual(person.end, cells[0].end)
        self.assertFalse(any(r.entity_type in {"LOCATION", "ADDRESS"} for r in output))
        self.assertIn(person, output)
        self.assertFalse(any(text[r.start:r.end].endswith("470") for r in output))

    def test_untyped_table_does_not_extend_address_over_a_separate_person(self):
        text = "Где встречаемся | Наша отметка\n654321, г. Киров, Серов Виктор Семёнович | 470"
        address = next(f for f in source_fields(text) if f.kind == "BOUNDARY")
        owner = {RecognizerResult.RECOGNIZER_NAME_KEY: "NatashaAddressRecognizer"}
        parts = [RecognizerResult("LOCATION", address.start, address.start + 6, .8, recognition_metadata=owner),
                 RecognizerResult("LOCATION", text.index("г. Киров"), text.index("г. Киров") + len("г. Киров"), .8, recognition_metadata=owner)]
        person = RecognizerResult("PERSON", text.index("Серов"), address.end, .85)
        SourceFieldContextEnhancer().enhance_using_context(text, [*parts, person], None, [])
        self.assertEqual(parts[-1].end, text.index("г. Киров") + len("г. Киров"))

    def test_multiline_table_compound_values_keep_signed_children_and_scalar_columns(self):
        company = "ООО «Учебный Атлас»"
        address = "654321, г. Киров, ул. Учебная, д. 42"
        account = "40702810987654321098"
        compound = f"{company}<br>Юридический адрес: {address}<BR />Р/с:<br />{account}<br>Требуется сверка"
        scalar = "ООО «Учебная мастерская»<br>(филиал)"
        morph = next(r.morph for r in self.analyzer.registry.recognizers if r.name == "SignedFieldRecognizer")
        for text in (f"| Покупатель | {compound} |\n| Продавец | {scalar} |",
                     f"| Покупатель | Продавец |\n| {compound} | {scalar} |"):
            with self.subTest(text=text):
                fields = source_fields(text, morph)
                self.assertTrue(any(f.kind == "BOUNDARY" and text[f.start:f.end] == compound for f in fields))
                self.assertFalse(any(f.kind == "ORGANIZATION" and text[f.start:f.end] == compound for f in fields))
                hits = self.analyze(text)
                self.assertTrue(any(r.entity_type == "BANK_ACCOUNT_RF" and text[r.start:r.end] == account
                                    for r in hits))
                self.assertFalse(any(r.entity_type in {"ORGANIZATION", "LOCATION", "ADDRESS"} for r in hits))
                masked = self.actual_mask(text, hits)
                for ordinary in (company, address, scalar, "Юридический адрес:", "Р/с:", "Требуется сверка"):
                    self.assertIn(ordinary, masked)

        wrapped_address = "654321, г. Киров,<br>ул. Учебная, д. 42"
        self.assert_visible(f"| Адрес | {wrapped_address} |", wrapped_address)

        # An ordinary opening scalar and a later signed account are independent.
        for heading, value in (("Покупатель", "ООО УЧЕБНЫЙ АТЛАС"),
                               ("Адрес", address)):
            text = f"| {heading} | {value}<br>Требуется сверка<br>Р/с: {account} |"
            with self.subTest(heading=heading):
                hits = self.analyze(text)
                self.assertTrue(any(r.entity_type == "BANK_ACCOUNT_RF" and text[r.start:r.end] == account
                                    for r in hits))
                self.assertFalse(any(r.entity_type in {"ORGANIZATION", "LOCATION", "ADDRESS"} for r in hits))
                masked = self.actual_mask(text, hits)
                self.assertIn(value, masked)
                self.assertIn("Требуется сверка", masked)
                self.assertIn("Р/с:", masked)

        # The plain-cell address completion must stop before an independent
        # signed value in a compound cell, even without a native person/company.
        text = f"| Покупатель | {address}<br>Р/с: {account}<br>Требуется сверка |"
        owner = {RecognizerResult.RECOGNIZER_NAME_KEY: "NatashaAddressRecognizer"}
        parts = [RecognizerResult("LOCATION", text.index(value), text.index(value) + len(value), .8,
                                 recognition_metadata=owner)
                 for value in ("654321", "г. Киров", "д. 42")]
        SourceFieldContextEnhancer().enhance_using_context(text, parts, None, [])
        self.assertEqual(parts[-1].end, text.index("д. 42") + len("д. 42"))


    def test_key_value_geometry_uses_shared_qualified_role_and_exact_raw_bounds(self):
        for separator in ("|", "\t"):
            text = f"🙂\nКПП продавца {separator} 56O3 01 842\nКПП получателя {separator} 572301001"
            with self.subTest(separator=separator):
                for value in ("56O3 01 842", "572301001"):
                    self.assertTrue(any(f.entity == "KPP_RU" and text[f.start:f.end] == value
                                        for f in source_fields(text)))
                    self.assert_visible(text, value)
                self.assertFalse(any("продавца" in text[r.start:r.end] for r in self.analyze(text)))
        text = "| Поле | Значение |\n| КПП продавца | 572301001 |"
        self.assert_visible(text, "572301001")
        # Two field concepts still form a column header, not a key/value row.
        text = "КПП|ИНН\n572301001|5723018421"
        self.assert_visible(text, "572301001")
        self.assert_span(text, "INN_RU", "5723018421")

    def test_qualified_json_heads_share_concepts_without_full_key_aliases(self):
        for key in ("bank_bik", "payout_bik", "recipient_kpp"):
            entity = "KPP_RU" if key.endswith("kpp") else "BIK_RU"
            value = "0499O0157"
            with self.subTest(key=key):
                output = self.analyzer.analyze(value, "ru", context=[key])
                self.assertEqual(output, [])
        account = "40702810888888888888"
        for key in ("refund_account", "order_bank_account"):
            output = self.analyzer.analyze(account, "ru", context=[key])
            self.assertTrue(any(r.entity_type == "BANK_ACCOUNT_RF" and r.start == 0 and r.end == len(account)
                                and r.recognition_metadata["recognizer_name"] == "BankAccountRfRecognizer" for r in output))
        for key in ("user_account", "account_status", "settlement_acc"):
            value = "4901" if key == "user_account" else account
            with self.subTest(key=key):
                self.assertFalse(any(r.entity_type == "BANK_ACCOUNT_RF"
                                     for r in self.analyzer.analyze(value, "ru", context=[key])))
        self.assertFalse(any(r.entity_type == "BIK_RU"
                             for r in self.analyzer.analyze("049900157", "ru", context=["bik_status"])))

    def test_bounded_product_identifier_keeps_same_native_phone_private_elsewhere(self):
        number = "8-495-631-22-19"
        prefixes = ("Поставка коробов марки ТК-", "На коробах товарный код ",
                    "Втулка серии ", "Код изделия ", "Инвентарный номер ")
        for prefix in prefixes:
            text = prefix + number + ". Телефон: " + number
            with self.subTest(prefix=prefix):
                phones = [r for r in self.analyze(text) if r.entity_type == "PHONE_RF"]
                self.assertEqual([(r.start, r.end) for r in phones],
                                 [(text.rindex(number), text.rindex(number) + len(number))])
        for prefix in ("Код ", "Номер участника ", "Код Иванова ", "Код телефона ", "Серия паспорта: ", "Телефон: Код изделия "):
            text = prefix + number
            with self.subTest(private_or_unknown=prefix):
                covered = {i for r in self.analyze(text) for i in range(r.start, r.end)}
                self.assertTrue(all(i in covered for i in range(text.index(number), len(text)) if text[i].isalnum()))
        value = next(f"730104275{digit}" for digit in range(10) if inn10(f"730104275{digit}"))
        text = f"Код изделия {value}; ИНН поставщика: {value}"
        spans = [r for r in self.analyze(text) if r.entity_type == "INN_RU"]
        self.assertFalse(spans)
        text = f"Код изделия {value}; ИНН физлица: {value}"
        spans = [r for r in self.analyze(text) if r.entity_type == "INN_RU"]
        self.assertTrue(any(r.start == text.rindex(value) and r.end == len(text) for r in spans))
        self.assertFalse(any(r.start == text.index(value) for r in spans))
        signed = "Код изделия " + number
        self.assert_span("Телефон: " + signed, "PHONE_RF", signed)
        for key in ("product_code", "product_number"):
            with self.subTest(product_key=key):
                self.assertFalse(any(r.entity_type == "PHONE_RF" for r in
                    self.analyzer.analyze("ТК-" + number, "ru", context=[key])))
        self.assertTrue(any(r.entity_type == "PHONE_RF" for r in
            self.analyzer.analyze(number, "ru", context=["customer_code"])))

    def test_typed_document_header_excludes_only_its_bounded_public_part(self):
        number = "8-495-631-22-19"
        title = "ФОРМА РЕГИСТРАЦИИ № МК-217"
        text = title + "; Телефон: " + number
        raw = self.native_result(text, title, owner="SpacyRecognizer")
        output = SourceFieldContextEnhancer().enhance_using_context(
            text, [raw], None, self.analyzer.registry.recognizers)
        self.assertFalse(any(r.entity_type == "ORGANIZATION" for r in output))
        self.assert_span(text, "PHONE_RF", number)
        for title in ("СЕВЕРНЫЙ СТЕНД № МК-217", "ФОРМА ООО УЧЕБНЫЙ СТЕНД № МК-217",
                      "ФОРМА ЯНДЕКС № МК-217", "ОТЧЁТ ГАЗПРОМ № МК-217",
                      "ФОРМА РЕГИСТРАЦИИ ЯНДЕКС № МК-217"):
            with self.subTest(private_title=title):
                raw = self.native_result(title, title, owner="SpacyRecognizer")
                output = SourceFieldContextEnhancer().enhance_using_context(
                    title, [raw], None, self.analyzer.registry.recognizers)
                self.assertEqual(output, [])

    def test_exact_native_email_beats_only_coextensive_statistical_org(self):
        value = "engineer@sample.example"
        email = self.native_result(value, value, entity="EMAIL_ADDRESS", owner="EmailRecognizer", score=.5)
        for owner in ("SpacyRecognizer", "SlovnetRecognizer"):
            raw = self.native_result(value, value, owner=owner, score=.85)
            output = SourceFieldContextEnhancer().enhance_using_context(value, [email, raw], None, [])
            self.assertEqual([(r.entity_type, r.start, r.end) for r in output],
                             [("EMAIL_ADDRESS", 0, len(value))])
        for owner in ("SignedFieldRecognizer", "KnownSourceValues", "KnownSession0"):
            raw = self.native_result(value, value, owner=owner, score=1)
            output = SourceFieldContextEnhancer().enhance_using_context(value, [email, raw], None, [])
            self.assertEqual(raw in output, owner != "SignedFieldRecognizer")
            self.assertIn(email, output)
        text = "Контрагент " + value
        raw = self.native_result(text, text, owner="SpacyRecognizer", score=.85)
        email = self.native_result(text, value, entity="EMAIL_ADDRESS", owner="EmailRecognizer", score=.5)
        output = SourceFieldContextEnhancer().enhance_using_context(text, [email, raw], None, [])
        self.assertEqual(output, [email])
    def test_bounded_code_identifier_changes_only_weak_native_phone_not_rf_or_known(self):
        from presidio_analyzer.predefined_recognizers import PhoneRecognizer

        number = "8-903-284-17-60"
        for caption in ("Код уголка", "Код клиента", "Код контрагента"):
            text = caption + " " + number + "; Телефон: " + number
            with self.subTest(caption=caption):
                phones = [r for r in self.analyze(text) if r.entity_type == "PHONE_RF"]
                self.assertEqual([(r.start, r.end) for r in phones],
                                 [(text.rindex(number), text.rindex(number) + len(number))])
        inn = next(f"730104275{digit}" for digit in range(10) if inn10(f"730104275{digit}"))
        text = "Код контрагента " + inn
        self.assert_visible(text, inn)
        # Higher-confidence, typed, known and non-phone evidence survives even
        # when its entire value occupies the same generic code field.
        text = "Код клиента " + number
        for entity, owner, score in (("PHONE_RF", "SignedFieldRecognizer", .8),
                                     ("PHONE_RF", "PhoneRecognizer", .7),
                                     ("TEL", "KnownSession0", 1),
                                     ("ORGANIZATION", "SpacyRecognizer", .85),
                                     ("LOCATION", "NatashaAddressRecognizer", .8)):
            with self.subTest(entity=entity, owner=owner):
                weak = self.native_result(text, number, entity="PHONE_RF",
                                          owner="PhoneRecognizer", score=PhoneRecognizer.SCORE)
                protected = self.native_result(text, number, entity=entity, owner=owner, score=score)
                output = SourceFieldContextEnhancer().enhance_using_context(
                    text, [weak, protected], None, self.analyzer.registry.recognizers)
                self.assertNotIn(weak, output)
                self.assertEqual(protected in output, entity not in {"ORGANIZATION", "LOCATION"})
        value = "Код клиента " + number
        self.assert_span("Телефон: " + value, "PHONE_RF", value)
        for caption in ("Код клиента", "Код уголка", "Код изделия"):
            text = f'ООО «{caption} {number}»'
            with self.subTest(quoted_company=caption):
                self.assertFalse(any(f.kind in {"PHONE_ID", "BUSINESS"}
                    for f in source_fields(text, next(r.morph for r in self.analyzer.registry.recognizers
                        if r.name == "SignedFieldRecognizer"))))
                self.assertTrue(any(r.entity_type == "PHONE_RF" and text[r.start:r.end] == number
                                    for r in self.analyze(text)))
        for caption in ("Код", "Код Иванова", "Номер участника", "Код телефона"):
            text = caption + " " + number
            with self.subTest(no_identifier_grant=caption):
                self.assertTrue(any(r.entity_type == "PHONE_RF" for r in self.analyze(text)))



    def test_semicolon_prose_does_not_declare_a_two_cell_rf_value(self):
        for text in ("Паспорта сверены оператором; символ O сохранён в исходной записи.",
                     "ИНН ещё уточняется; копия будет направлена позже.",
                     "Паспорт; 56 19 № 371842"):
            with self.subTest(narrative=text):
                self.assertFalse(any(f.kind == "SENSITIVE" for f in source_fields(text)))
                self.assertFalse(any(r.entity_type == "PASSPORT_RF" for r in self.analyze(text)))
        # Existing native semicolon CSV columns are a different geometry.
        text = "КПП;ИНН\n572301001;5723018421"
        self.assert_visible(text, "572301001")
        self.assert_span(text, "INN_RU", "5723018421")
        self.assert_span("Паспорт: 56 19 № 371842; Номер заказа: 872",
                         "PASSPORT_RF", "56 19 № 371842")

    def test_printed_number_sign_groups_only_the_local_signed_numeric_value(self):
        for value in ("56 19 № 371842", "56 1O № 371843", "56 1O№371843"):
            for label in ("паспорт ", "Паспорт: "):
                text = "🙂\nДокумент: " + label + value + "; Номер заказа: 872"
                with self.subTest(value=value, label=label):
                    self.assert_span(text, "PASSPORT_RF", value)
                    self.assertFalse(any(r.entity_type == "PASSPORT_RF" and "872" in text[r.start:r.end]
                                         for r in self.analyze(text)))
        # The grouping rule belongs to explicit RF values, not passport digits
        # from this regression, and never makes bare/ordinary numbers sensitive.
        self.assert_span("СНИЛС 148 № 629 № 537 05, Номер заказа: 872",
                         "SNILS", "148 № 629 № 537 05")
        for text in ("56 19 № 371842", "Номер заказа: 56 19 № 371842"):
            self.assertFalse(any(r.entity_type == "PASSPORT_RF" for r in self.analyze(text)))
        text = "паспорт 56 19 № Документ: копия"
        self.assert_span(text, "PASSPORT_RF", "56 19")
        self.assertFalse(any("Документ" in text[r.start:r.end] for r in self.analyze(text)))

    def test_passport_parent_declares_only_its_component_values(self):
        for body, values in (("серия 9217, номер 638492", ("9217", "638492")),
                             ("серия: 92О7, номер № 63849І", ("92О7", "63849І")),
                             ("серия 9217, номер ООOООО", ("9217", "ООOООО")),
                             ("серия 9217, номер 638B92", ("9217", "638B92")),
                             ("\n   серия 9217, номер 638492", ("9217", "638492")),
                             ("номер 638492, серия 92 17", ("638492", "92 17"))):
            separator = "\n" if body.startswith("\n") else "; "
            text = "🙂\nПаспорт: " + body + separator + "Номер заказа: 784321"
            with self.subTest(body=body):
                expected = {(text.index(value), text.index(value) + len(value)) for value in values}
                fields = [f for f in source_fields(text) if f.entity == "PASSPORT_RF"]
                self.assertEqual({(f.start, f.end) for f in fields}, expected)
                hits = [r for r in self.analyze(text) if r.entity_type == "PASSPORT_RF"]
                self.assertEqual({(r.start, r.end) for r in hits}, expected)
                captions = [self.native_result(text, value) for value in ("серия", "номер")]
                self.assertEqual(SourceFieldContextEnhancer().enhance_using_context(
                    text, captions, None, []), [])
                session = self.actual_session()
                masked = text
                for result in sorted(hits, key=lambda r: r.start, reverse=True):
                    marker = session.token(text[result.start:result.end], result.entity_type)
                    self.assertEqual(session.kinds[marker], "PAS")
                    masked = masked[:result.start] + marker + masked[result.end:]
                self.assertIn("серия", masked)
                self.assertIn("номер", masked)
                self.assertIn("Номер заказа: 784321", masked)
                self.assertEqual(session.restore(masked), text)

    def test_passport_components_do_not_grant_context_to_ordinary_numbers(self):
        for text in ("Номер заказа: 638492", "Серия 9217, номер 638492",
                     "Паспорт: серия 9217, номер заказа: 638492"):
            with self.subTest(text=text):
                hits = [r for r in self.analyze(text) if r.entity_type == "PASSPORT_RF"]
                self.assertFalse(any(r.start <= text.index("638492") < r.end for r in hits))

    def test_wrapped_email_keeps_original_coordinates_with_and_without_caption(self):
        value = "team+qa\n \n @\n  example\n \n . test"
        text = f"Написать на {value}.\nПочта: {value}\nСрок: 10 дней"
        hits = {(r.start, r.end) for r in self.analyze(text) if r.entity_type == "EMAIL_ADDRESS"}
        self.assertEqual(hits, {(m.start(), m.end()) for m in re.finditer(re.escape(value), text)})
        self.assertFalse(any(r.entity_type == "EMAIL_ADDRESS" for r in self.analyze("team\n@\n-bad\n. test")))
        for value in ("team@\nmail.example\n.ru", "office@sub.example.\nru", "help@sub.example.\nRU"):
            self.assert_span(f"Написать на {value}. Срок 5 дней", "EMAIL_ADDRESS", value)

    def test_email_ends_before_section_numbers_and_field_separators(self):
        for caption, value, tail in (
            ("Написать на ", "team@example.ru", ".\n3.2. Срок 5 дней"),
            ("Почта: ", "team@example.ru", ".\n12.4.1. Условия"),
            ("Почта: ", "team@sub.example.\nru", ".\n3.2. Срок"),
            ("Почта: ", "team@example.ru", " · Телефон: 23-45"),
        ):
            with self.subTest(value=value, tail=tail):
                text = caption + value + tail
                self.assertEqual([text[r.start:r.end] for r in self.analyze(text)
                                  if r.entity_type == "EMAIL_ADDRESS"], [value])

    def test_empty_phone_field_does_not_claim_a_single_digit_line(self):
        self.assert_visible("Телефон:\n4", "4")
        self.assert_visible("Тел: \r\n  7  \r\n", "7")
        self.assert_span("Телефон: 4", "PHONE_RF", "4")
        self.assert_span("Телефон:\n8\n123-45-67", "PHONE_RF", "8\n123-45-67")
        self.assert_span("Паспорт: серия\n1234", "PASSPORT_RF", "1234")
        self.assert_span("Телефон:\n42", "PHONE_RF", "42")
        self.assert_span("Тел.:\n(ЗОІ)\n11-33", "PHONE_RF", "(ЗОІ)\n11-33")
        self.assert_visible("Тел.:\nЭл. почта", "Эл. почта")

    def test_declared_local_phones_share_caption_but_not_dates_or_amounts(self):
        for caption, first, second, tail in (
            ("Тел. ф.", "11-22-33", "44-55-66", ""),
            ("Тел: ", "231-45-67", "8-903-551-42-68", ""),
            ("телефон: Тел ", "+7 (4952) 12-34-56", "8-903-551-42-68", ""),
            ("Телефон/факс: ", "231-45-67", "38 42 36", ", 500 рублей"),
            ("Тел.", "23-45", "22-33", ", 21.02.2025"),
            ("Тел. ", "11-22-33", "44-55-66", ". Срок 5 дней."),
            ("Тел. ", "11-22-33", "44-55-66", " (бухгалтерия)"),
            ("Тел. ", "11-22-33", "44.55.66", ", 15.03.25"),
        ):
            with self.subTest(caption=caption):
                text = f"{caption}{first}, {second}{tail}"
                self.assertEqual({(r.entity_type, text[r.start:r.end]) for r in self.analyze(text)},
                                 {("PHONE_RF", first), ("PHONE_RF", second)})
        self.assert_visible("Артикул 11-22-33, 44-55-66", "44-55-66")
        self.assert_visible("В выборке твёрдых тел 47 образцов", "47")
        self.assert_visible("Тел. 11-22-33, 15.03.25", "15.03.25")
        self.assert_span("Тел. 15.03.25", "PHONE_RF", "15.03.25")
        self.assert_span("Л/с: 123456, 654321. Срок 5 дней.", "BANK_ACCOUNT_RF", "654321")

    def test_full_account_caption_keeps_semicolon_local(self):
        value = "40702810654321098765"
        for label in ("Р/счет ;", "К/счёт; ", "Кор/счет: ", "Р/с; "):
            with self.subTest(label=label):
                self.assert_span(f"{label}{value}; сумма 1200", "BANK_ACCOUNT_RF", value)
        self.assert_visible(f"Счёт; {value}", value)
        self.assert_visible(f"Р/счет;Номер заказа\n123456;{value}", value)

    def test_complete_account_stops_before_the_next_section(self):
        for label in ("Р/с:", "Р/с", "К/с —"):
            for value in ("40702810654321098765", "40702 810 6 5432 1098765", "4070281О654321098765"):
                with self.subTest(label=label, value=value):
                    text = f"{label} {value}\n5. Оплата товара\nПовтор {value}"
                    self.assert_span(text, "BANK_ACCOUNT_RF", value)
                    self.assert_visible(text, "5. Оплата товара")
        wrapped = "4070281065\n4321098765"
        for label in ("Р/с:", "К/с:"):
            for value in (wrapped, "40702810654321098765", "40702.810.6.5432.1098765"):
                for section in ("5.1 Условия оплаты", "5. 60 000 ₽ в течение 3 дней"):
                    with self.subTest(label=label, value=value, section=section):
                        text = f"{label} {value}\n{section}\nПовтор {value}"
                        self.assert_span(text, "BANK_ACCOUNT_RF", value)
                        self.assert_visible(text, section)
        self.assert_visible("Л/с: 123456,\n7. Оплата товара", "7. Оплата товара")
        value = "12345678901234567890\n987"
        self.assert_span(f"Л/с: {value}\n2.1) Условия оплаты", "BANK_ACCOUNT_RF", value)

    def test_account_list_keeps_following_business_terms(self):
        for item in ("654321", "АБ-987654", "123 АБ981 456", "ОО 456"):
            for condition in ("сумма 7 500", "заказ № 42", "Заказ-наряд № 42", "договор № 42"):
                with self.subTest(item=item, condition=condition):
                    text = f"Л/с: 123456, {item}, {condition}"
                    self.assert_span(text, "BANK_ACCOUNT_RF", "123456")
                    self.assert_span(text, "BANK_ACCOUNT_RF", item)
                    self.assert_visible(text, condition)

    def test_personal_account_list_allows_different_prefixes(self):
        values = ("АБ 987654", "АБ 987655", "ВГ 123О45", "123456")
        for condition in ("Сумма 7 500", "ЗАКАЗ № 42", "Договор № 42"):
            text = "Л/с: " + ", ".join((*values, condition))
            with self.subTest(condition=condition):
                for value in values:
                    self.assert_span(text, "BANK_ACCOUNT_RF", value)
                self.assert_visible(text, condition)

    def test_account_list_stops_before_paired_fields(self):
        text = "Л/с 123456, АБ/9876, ИНН/КПП 1234567890/123456789"
        self.assertEqual([text[r.start:r.end] for r in sorted(self.analyze(text), key=lambda r: r.start)
                          if r.entity_type == "BANK_ACCOUNT_RF"], ["123456", "АБ/9876"])

    def test_account_list_requires_identifier_syntax_before_payment_prose(self):
        for condition in ("аванс 60 000, НДС 12 000", "Аванс 60 000", "АВАНС 60 000",
                          "НДС 12 000",
                          "пеня 0,5% в день", "Пеня 0,5% в день",
                          "скидка 2%", "комиссия 800 рублей"):
            text = f"Л/с:123456, {condition}"
            with self.subTest(condition=condition):
                self.assertEqual([text[r.start:r.end] for r in self.analyze(text)
                                  if r.entity_type == "BANK_ACCOUNT_RF"], ["123456"])
                masked = self.actual_mask(text, self.analyze(text))
                self.assertIn(condition, masked)

    def test_account_lists_protect_new_series_after_numeric_or_prefixed_opening(self):
        for values in (("АБ 987654", "АБ 987655", "ВГ 123О45", "123456"),
                       ("МК 12345", "АБ 987654321", "ВГ 123О45", "123456"),
                        ("АБ 123456", "АБ 123 457", "321654"),
                       ("123456", "АБ 987654", "ВГ 123О45", "МК 987654321")):
            text = "Л/с: " + ", ".join(values)
            with self.subTest(values=values):
                self.assertEqual([text[r.start:r.end] for r in sorted(self.analyze(text), key=lambda r: r.start)
                                  if r.entity_type == "BANK_ACCOUNT_RF"], list(values))

    def test_account_continuations_share_caption_bounds_in_plain_and_table_fields(self):
        for following in ("ЗАКАЗ № 42", "СУММА 7500", "ИНН 1234567890", "ИНН/КПП 1234567890/123456789"):
            for template in ("Л/с: АБ 987654, {following}",
                             "| Поле | Покупатель |\n| Л/с | АБ 987654, {following} |"):
                text = template.format(following=following)
                with self.subTest(following=following, template=template):
                    self.assertEqual([text[r.start:r.end] for r in self.analyze(text)
                                      if r.entity_type == "BANK_ACCOUNT_RF"], ["АБ 987654"])

    def test_residence_softwrap_does_not_expand_bank_caption_authority(self):
        from field_context import _softwrap_captions

        for text in ("Лицевой счет Плательщика", "Лицевой\nсчет Плательщика",
                     "Расчетный\nсчет Плательщика", "Счет для\nперечисления Плательщика"):
            with self.subTest(text=text):
                self.assertEqual(_softwrap_captions(text, list(re.finditer(r"[^\n]*(?:\n|$)", text)), set()), (text, {}))
                self.assertFalse(any(f.entity == "BANK_ACCOUNT_RF" for f in source_fields(text)))
                self.assert_visible(text, "Плательщика")

    def test_softwrapped_residence_qualifier_keeps_actual_layout_and_original_offsets(self):
        address = "654321, г. Киров, ул. Учебная, д. 42"
        for newline in ("\n", "\r\n"):
            # The frozen PDF's caption shape, with a separate synthetic value,
            # and another clean wrap of the same existing strict grammar.
            for caption in (f"  Адрес регистрации{newline}по месту жительства,", f"Место{newline}жительства:"):
                text = f"{caption}       {address}{newline}индекс"
                with self.subTest(newline=newline, caption=caption):
                    fields = [f for f in source_fields(text) if f.entity == "ADDRESS"]
                    self.assertEqual([(f.start, f.end) for f in fields],
                                     [(text.index(address), text.index(address) + len(address))])
                    self.assert_span(text, "ADDRESS", address)
                    masked = self.actual_mask(text, self.analyze(text))
                    self.assertIn(caption, masked)
                    self.assertTrue(masked.endswith(newline + "индекс"))

    def test_softwrap_rejects_blank_interleaved_unqualified_and_multiple_breaks(self):
        from field_context import _softwrap_captions

        account, address = "40702810654321098765", "г. Киров, ул. Учебная, д. 42"
        for text in (f"Расчетный\n\nсчет: {account}", f"Расчетный {account}\nсчет",
                     f"Расчетный\nООО «Учебный стенд» счет: {account}",
                     f"Адрес\nрегистрации: {address}", f"Адрес регистрации\n{address}",
                     f"Адрес регистрации\nпо месту\nжительства: {address}",
                     f"Оплата на Расчетный\nсчет: {account}", f"Счет на\nоплату: {account}",
                     f"| Расчетный |\n| счет | {account} |",
                     f"\nРасчетный счет: {account}"):
            with self.subTest(text=text):
                lines = list(re.finditer(r"[^\n]*(?:\n|$)", text))
                self.assertEqual(_softwrap_captions(text, lines, set()), (text, {}))
                if not text.startswith("\n"):
                    self.assertFalse(any(f.entity == "ADDRESS" or
                        (f.kind == "SENSITIVE" and f.entity == "BANK_ACCOUNT_RF") for f in source_fields(text)))
        text = "Л/с\n123456, АБ 987654"
        self.assertEqual(_softwrap_captions(text, list(re.finditer(r"[^\n]*(?:\n|$)", text)), set()), (text, {}))
        self.assertEqual([text[f.start:f.end] for f in source_fields(text)
                          if f.kind == "SENSITIVE" and f.entity == "BANK_ACCOUNT_RF"], ["123456", "АБ 987654"])

    def test_empty_softwrapped_residence_does_not_seed_descriptor_in_session(self):
        from field_context import known_value_recognizer

        address = "654321, г. Киров, ул. Учебная, д. 42"
        for descriptor in ("индекс", "пояснение"):
            empty = f"Адрес регистрации\nпо месту жительства,\n{descriptor}"
            text = f"{empty}\n\nАдрес регистрации\nпо месту жительства, {address}\n{descriptor}"
            with self.subTest(descriptor=descriptor):
                self.assertFalse(any(f.entity == "ADDRESS" for f in source_fields(empty)))
                self.assertEqual([(f.start, f.end) for f in source_fields(text) if f.entity == "ADDRESS"],
                                 [(text.index(address), text.index(address) + len(address))])
                session = self.actual_session()
                masked = self.actual_mask(text, self.analyze(text), session)
                self.assertIn(empty, masked)
                self.assertEqual(masked.count(descriptor), 2)
                following = f"Проверить {descriptor}. Повтор {address}"
                known = [known_value_recognizer(item["supported_entity"], item["deny_list"], name=f"KnownSession{i}")
                         for i, item in enumerate(session.known_recognizers([following]))]
                hits = self.analyzer.analyze(following, "ru", ad_hoc_recognizers=known)
                actual = self.actual_mask(following, hits, session)
                self.assertEqual(actual, f"Проверить {descriptor}. Повтор " + session.token(address, "ADDRESS"))

    def test_nonpersonal_bank_prose_rejects_connected_ocr_words(self):
        for heading, word in (("расчетный счет", "Заказчика"),
                              ("счет для перечисления денежных средств", "Заказчиком"),
                              ("расчетный счет", "OZON")):
            text = f"{word} уведомили. Оплата на {heading} {word}. Повтор {word}."
            with self.subTest(heading=heading, word=word):
                self.assertEqual([r for r in self.analyze(text) if r.entity_type == "BANK_ACCOUNT_RF"], [])
                self.assert_visible(text, word)

    def test_nonpersonal_bank_prose_does_not_seed_role_words_in_session(self):
        from field_context import known_value_recognizer

        account = "40702810654321098765"
        for heading, word in (("расчетный счет", "Заказчика"),
                              ("счет для перечисления денежных средств", "Заказчиком"),
                              ("расчетный счет", "OZON")):
            text = f"Р/с: {account}; Оплата на {heading} {word}. Повтор {word}."
            with self.subTest(heading=heading, word=word):
                session = self.actual_session()
                masked = self.actual_mask(text, self.analyze(text), session)
                self.assertIn(f"{heading} {word}", masked)
                following = f"{word} уведомили. Повтор {account}"
                known = [known_value_recognizer(item["supported_entity"], item["deny_list"], name=f"KnownSession{i}")
                         for i, item in enumerate(session.known_recognizers([following]))]
                hits = self.analyzer.analyze(following, "ru", ad_hoc_recognizers=known)
                actual = self.actual_mask(following, hits, session)
                self.assertEqual(actual, f"{word} уведомили. Повтор " + session.token(account, "BANK_ACCOUNT_RF"))

    def test_account_list_payment_prose_does_not_seed_session_literals(self):
        from field_context import known_value_recognizer

        text = "Л/с: 123456, аванс 60 000, НДС 12 000"
        session = self.actual_session()
        self.actual_mask(text, self.analyze(text), session)
        following = "Согласован аванс 60 000. Повтор 123456"
        known = [known_value_recognizer(item["supported_entity"], item["deny_list"], name=f"KnownSession{i}")
                 for i, item in enumerate(session.known_recognizers([following]))]
        hits = self.analyzer.analyze(following, "ru", ad_hoc_recognizers=known)
        masked = self.actual_mask(following, hits, session)
        self.assertEqual(masked, "Согласован аванс 60 000. Повтор " + session.token("123456", "BANK_ACCOUNT_RF"))

    def test_same_contract_keeps_payment_and_account_boundaries_across_layouts(self):
        first, second = "40702810654321098765", "30101810987654321098"
        amount = "60 000,00 руб."
        terms = "Покупатель платит Поставщику за поставку без НДС в течение 3 дней."
        pair_header = "| Реквизит | Значение | Реквизит | Значение |\n|---|---|---|---|\n"
        for details in (
            f"Р/с: {first}, {amount}\nК/с: {second}",
            f"Р/с: {first},\n{amount}\nК/с: {second}",
            pair_header + f"| Р/с | {first} | Сумма | {amount} |\nК/с: {second}",
            pair_header + f"| Р/с: | {first} | Аванс | {amount} |\nК/с: {second}",
            pair_header + f"| СУММА | {amount} | Р/С | {first} |\nК/с: {second}",
            f"| Р/с | Сумма |\n|---|---|\n| {first} (руб.)<br>К/с: {second} | {amount} |",
            f"| Р/с | Сумма |\n|---|---|\n| {first[:10]}<br>{first[10:]}<br>К/с: {second} | {amount} |",
        ):
            source = f"{details}\n{terms}\n\nЛ/с: АБ 123 456, АБ 123 457, 321654"
            with self.subTest(details=details):
                session = self.actual_session()
                protected = self.actual_mask(source, self.analyze(source), session)
                for visible in (amount, terms):
                    self.assertIn(visible, protected)
                opening = first if first in details else first[:10] + "<br>" + first[10:]
                for value in (opening, second, "АБ 123 456", "АБ 123 457", "321654"):
                    self.assertNotIn(value, protected)
                    self.assertIn(session.token(value, "BANK_ACCOUNT_RF"), protected)
                self.assertEqual(session.restore(protected), source)
                repeat = f"Сумма {amount} Повтор {second} и АБ 123 457."
                masked = session.mask_known(repeat)
                self.assertIn(amount, masked)
                self.assertNotIn(second, masked)
                self.assertNotIn("АБ 123 457", masked)
                self.assertEqual(session.restore(masked), repeat)

        for mixed in ("556677А", "987 О65"):
            values = ["123456", "654321", mixed, "444444"]
            compact = f"| Л/с | {','.join(values)} |"
            self.assertEqual([compact[r.start:r.end] for r in sorted(self.analyze(compact), key=lambda r: r.start)
                              if r.entity_type == "BANK_ACCOUNT_RF"], values)
        compact = "| Л/с | 123456,654321,556677 и далее |"
        self.assert_span(compact, "BANK_ACCOUNT_RF", "654321")

    def test_bank_captions_keep_currency_outside_account_values(self):
        first, second = "40702810654321098765", "30101810987654321098"
        wrapped = first[:10] + "<br>" + first[10:]
        for value, expected in ((first + " (руб.)", [first]),
                                (first + " (RUB)", [first]),
                                (first + " ₽", [first]),
                                (first + " (руб.), " + second + " (RUB)", [first, second]),
                                (wrapped + " (руб.)", [wrapped])):
            for template in ("| Р/с | {value} |\n| Сумма | 60 000 руб. |",
                             "| Поле | Покупатель |\n| Р/с | {value} |\n| Сумма | 60 000 руб. |",
                             "| Р/с | Сумма |\n|---|---|\n| {value} | 60 000 руб. |"):
                text = template.format(value=value)
                with self.subTest(value=value, template=template):
                    hits = [r for r in self.analyze(text) if r.entity_type == "BANK_ACCOUNT_RF"]
                    self.assertEqual([text[r.start:r.end] for r in sorted(hits, key=lambda r: r.start)], expected)
                    masked = self.actual_mask(text, hits)
                    self.assertIn("60 000 руб.", masked)
                    for annotation in ("(руб.)", "(RUB)", "₽"):
                        if annotation in value:
                            self.assertIn(annotation, masked)
        for caption in ("Р/с:", "Р/с"):
            for annotation in ("(руб.)", "(RUB)", "₽"):
                text = f"{caption} {first} {annotation}; Сумма: 60 000 руб."
                self.assert_span(text, "BANK_ACCOUNT_RF", first)
                self.assert_visible(text, annotation)
                self.assert_visible(text, "60 000 руб.")
        # Narrow only understood account syntax, never a prefix of a connected
        # source identifier or an arbitrary wholly alphabetic declared value.
        for value in ("40702_810_5432", "AB CDE"):
            self.assert_span("Р/с: " + value, "BANK_ACCOUNT_RF", value)

    def test_bank_annotation_does_not_grant_role_to_ordinary_numbers(self):
        value = "40702810654321098765"
        for text in (value, value + " (руб.)", f"Счёт на оплату № {value} (руб.)",
                     f"Номер заказа: {value} ₽", f"Примечание: {value} (RUB)",
                     f"| Поле | Значение |\n| Сумма | {value} руб. |"):
            with self.subTest(text=text):
                self.assertFalse(any(r.entity_type == "BANK_ACCOUNT_RF" for r in self.analyze(text)))

    def test_complete_repeated_contacts_stop_before_printed_separators(self):
        phone = "8(495)631-22-19"
        inn = "500100732259"
        for entity, caption, value, tail in (
            ("PHONE_RF", "Телефон для связи", phone, "\n7\n"),
            ("INN_RU", "ИНН", inn, " · ОГРНИП: 123456789012345"),
        ):
            with self.subTest(entity=entity):
                text = f"{caption}: {value}\n{caption}: {value}{tail}"
                hits = {(r.start, r.end) for r in self.analyze(text) if r.entity_type == entity}
                self.assertEqual(hits, {(m.start(), m.end()) for m in re.finditer(re.escape(value), text)})
        self.assert_span("Телефон: 8(495)631\n22-19", "PHONE_RF", "8(495)631\n22-19")

    def test_native_email_caption_beats_only_a_proven_statistical_extension(self):
        value = "engineer@sample.example"
        # Exercise the existing registry's native-pattern owner, including its
        # privacy policy for reserved/private domains; no second PSL validator.
        recognizer = next(r for r in self.analyzer.registry.recognizers if r.name == "EmailRecognizer")

        def enhance(text, org, other=()):
            emails = recognizer.analyze(text, ["EMAIL_ADDRESS"])
            self.assertTrue(any(text[r.start:r.end] == value for r in emails))
            return SourceFieldContextEnhancer().enhance_using_context(
                text, [*emails, org, *other], None, self.analyzer.registry.recognizers)

        for caption in ("email ", "E-Mail ", "Почта ", "эл. почта: "):
            text = "Сообщение: " + caption + value
            for owner in ("SpacyRecognizer", "SlovnetRecognizer"):
                raw = self.native_result(text, caption + value, owner=owner, score=.85)
                with self.subTest(caption=caption, owner=owner):
                    output = enhance(text, raw)
                    self.assertNotIn(raw, output)
                    self.assertTrue(any(r.entity_type == "EMAIL_ADDRESS" and text[r.start:r.end] == value
                                        for r in output))
        for text in ("Контрагент " + value, "email Академия " + value, "email " + value + " отдел"):
            raw = self.native_result(text, text, owner="SpacyRecognizer", score=.85)
            self.assertNotIn(raw, enhance(text, raw))
        for text in ('ООО «email ' + value + '»', "Компания: email " + value):
            raw = self.native_result(text, "email " + value, owner="SpacyRecognizer", score=.85)
            self.assertNotIn(raw, enhance(text, raw))
        text = "email " + value
        for owner in ("SignedFieldRecognizer", "KnownSourceValues", "KnownSession0"):
            raw = self.native_result(text, text, owner="SpacyRecognizer", score=.85)
            literal = self.native_result(text, text, owner=owner, score=1)
            with self.subTest(private_owner=owner):
                output = enhance(text, raw, [literal])
                self.assertNotIn(raw, output)
                self.assertEqual(literal in output, owner != "SignedFieldRecognizer")
                self.assertTrue(any(r.entity_type == "EMAIL_ADDRESS" and text[r.start:r.end] == value
                                    for r in output))


class SourceSemanticBoundaryTest(unittest.TestCase):
    """Field/context behavior only: no registry, morphology or neural model."""

    actual_session = SourceFieldTest.actual_session
    actual_mask = SourceFieldTest.actual_mask

    def native(self, text, value, entity="LOCATION", owner="SpacyRecognizer"):
        start = text.index(value)
        return RecognizerResult(entity, start, start + len(value), .73,
            recognition_metadata={RecognizerResult.RECOGNIZER_NAME_KEY: owner})

    def test_qualified_bank_context_preserves_native_people_and_companies_in_caption(self):
        value = "40702810987654321098"
        for person, entity in (("серов виктор семёнович", "PERSON"),
                               ("учебный центр", "ORGANIZATION")):
            with self.subTest(entity=entity):
                text = f"Счёт {person}: {value}."
                raw = self.native(text, person, entity)
                before = (raw.start, raw.end, raw.entity_type, raw.score)
                output = SourceFieldContextEnhancer().enhance_using_context(text, [raw], None, [])
                self.assertEqual(output, [raw] if entity == "PERSON" else [])
                self.assertEqual((raw.start, raw.end, raw.entity_type, raw.score), before)
        for owner, entity in (("Серов Виктор Семёнович", "PERSON"),
                              ('ООО «Учебный центр»', "ORGANIZATION")):
            with self.subTest(owner=owner):
                text = f"Счёт {owner}: {value}."
                # A caption can now contain a named owner; its context binds
                # the following number without making that owner public.
                self.assertEqual([text[f.start:f.end] for f in source_fields(text)
                                  if f.kind == "BANK_CONTEXT"], [value])
                known = self.native(text, owner, entity, "KnownSession0")
                self.assertEqual(SourceFieldContextEnhancer().enhance_using_context(text, [known], None, []), [known])

    def test_bank_context_allows_bounded_qualified_clauses_without_declaring_ocr_values(self):
        value = "40702810888888888888"
        for heading in ("Счёт заказчика, указанный в приложении к договору:",
                        "Счёт подразделения, с которого перечисляется аванс:",
                        "Счёт для согласованного сторонами способа оплаты:"):
            with self.subTest(heading=heading):
                text = f"{heading} {value}; иной номер {value}."
                fields = [f for f in source_fields(text) if f.kind == "BANK_CONTEXT"]
                self.assertEqual([(f.start, f.end) for f in fields],
                                 [(text.index(value), text.index(value) + len(value))])
                ready = self.native(text, value, "BANK_ACCOUNT_RF", "BankAccountRfRecognizer")
                output = SourceFieldContextEnhancer().enhance_using_context(text, [ready], None, [])
                self.assertIn(ready, output)
                self.assertEqual(SignedFieldRecognizer().analyze(text, ["BANK_ACCOUNT_RF"]), [])
        for value in ("12345", "ООО", "О1О 234"):
            text = f"Счёт подразделения, указанный в приложении: {value}."
            self.assertEqual(SignedFieldRecognizer().analyze(text, ["BANK_ACCOUNT_RF"]), [])

    def test_bank_clause_caption_preserves_native_private_owner_and_known_literal(self):
        value = "40702810888888888888"
        for owner, entity in (("Серов Виктор Семёнович", "PERSON"),
                              ('ООО «Учебный центр»', "ORGANIZATION")):
            with self.subTest(owner=owner):
                text = f"Счёт {owner}, указанный в приложении к договору: {value}."
                private = self.native(text, owner, entity)
                ready = self.native(text, value, "BANK_ACCOUNT_RF", "BankAccountRfRecognizer")
                before = (private.start, private.end, private.entity_type, private.score)
                output = SourceFieldContextEnhancer().enhance_using_context(text, [private, ready], None, [])
                self.assertEqual(private in output, entity == "PERSON")
                self.assertIn(ready, output)
                self.assertEqual((private.start, private.end, private.entity_type, private.score), before)
                masked = self.actual_mask(text, output)
                self.assertIn("Счёт ", masked)
                self.assertIn(", указанный в приложении к договору: [[ACC:", masked)
                self.assertNotIn(value, masked)
                if entity == "PERSON":
                    self.assertNotIn(owner, masked)
                else:
                    self.assertIn(owner, masked)
                known = self.native(text, owner, entity, "KnownSession0")
                self.assertIn(known, SourceFieldContextEnhancer().enhance_using_context(text, [known], None, []))

    def test_bank_caption_stops_at_native_sentence_line_and_field_boundaries(self):
        value = "40702810888888888888"
        for text in (f"Счёт отдела. Уведомление: {value}.",
                     f"Счёт отдела; Уведомление: {value}.",
                     f"Счёт отдела\nУведомление: {value}.",
                     f"Счёт отдела! Уведомление: {value}."):
            with self.subTest(text=text):
                self.assertFalse(any(f.kind == "BANK_CONTEXT" for f in source_fields(text)))
                raw = self.native(text, value, "BANK_ACCOUNT_RF", "BankAccountRfRecognizer")
                self.assertEqual(SourceFieldContextEnhancer().enhance_using_context(text, [raw], None, []), [])

    def test_qualified_invoice_and_ordinary_order_do_not_admit_a_ready_bank_number(self):
        value = "40702810888888888888"
        for heading in ("Счёт на оплату:", "Счёт на оплату строительных работ:", "Номер заказа:"):
            with self.subTest(heading=heading):
                text = f"{heading} {value}."
                self.assertFalse(any(f.kind == "BANK_CONTEXT" for f in source_fields(text)))
                raw = self.native(text, value, "BANK_ACCOUNT_RF", "BankAccountRfRecognizer")
                self.assertEqual(SourceFieldContextEnhancer().enhance_using_context(text, [raw], None, []), [])

    def test_qualified_bank_context_preserves_signed_child_and_semicolon_bounds(self):
        value, inn = "40702810987654321098", "7707083893"
        text = f"Счёт получателя: ИНН: {inn}; Счёт отдела: {value}; другой номер {value}."
        fields = source_fields(text)
        self.assertEqual([text[f.start:f.end] for f in fields if f.kind == "SENSITIVE"], [inn])
        self.assertEqual([text[f.start:f.end] for f in fields if f.kind == "BANK_CONTEXT"], [value])

    def test_qualified_bank_caption_inside_quoted_company_is_not_a_new_field(self):
        value = "40702810987654321098"
        company = f'АО «Счёт команды: {value}»'
        text = f"Организация: {company}; Счёт отдела: {value}."
        fields = source_fields(text)
        self.assertEqual([text[f.start:f.end] for f in fields if f.kind == "ORGANIZATION"], [company])
        self.assertEqual([(f.start, f.end) for f in fields if f.kind == "BANK_CONTEXT"],
                         [(text.rindex(value), text.rindex(value) + len(value))])

    def test_bare_address_without_native_parts_drops_only_signed_prose(self):
        value = "ответственного подразделения после согласования графика"
        text = f"Документы направить по адресу {value}."
        broad = self.native(text, value, owner="SignedFieldRecognizer")
        native = self.native(text, "подразделения")
        before = (native.start, native.end, native.entity_type, native.score)
        output = SourceFieldContextEnhancer().enhance_using_context(
            text, [broad, native], None, [])
        self.assertEqual(output, [])
        self.assertEqual((native.start, native.end, native.entity_type, native.score), before)

        broad = self.native(text, value, owner="SignedFieldRecognizer")
        known = self.native(text, value, "LITERAL", "KnownSession0")
        known_before = (known.start, known.end, known.entity_type, known.score)
        output = SourceFieldContextEnhancer().enhance_using_context(
            text, [broad, native, known], None, [])
        self.assertEqual(output, [known])
        self.assertEqual((native.start, native.end, native.entity_type, native.score), before)
        self.assertEqual((known.start, known.end, known.entity_type, known.score), known_before)

        broad = self.native(text, value, owner="SignedFieldRecognizer")
        output = SourceFieldContextEnhancer().enhance_using_context(
            text, [broad, native], None, [], context=["registered_address_ref"])
        self.assertEqual(output, [])

    def test_generic_location_context_keeps_bare_value_visible(self):
        from presidio_analyzer import RecognizerRegistry

        registry = RecognizerRegistry(supported_languages=["ru"])
        registry.add_recognizer(SignedFieldRecognizer())
        analyzer = AnalyzerEngine(registry=registry, supported_languages=["ru"],
            nlp_engine=NoOpNlpEngine(models=[{"lang_code": "ru", "model_name": ""}]),
            context_aware_enhancer=SourceFieldContextEnhancer())
        value = "Тихая поляна"
        for text, context in ((f"по адресу {value}", ["registered_address"]),
                              (f"Адрес: по адресу {value}", [])):
            with self.subTest(text=text, context=context):
                output = analyzer.analyze(text=text, language="ru", context=context)
                self.assertEqual(output, [])
        self.assertEqual(
            [(r.entity_type, value[r.start:r.end])
             for r in analyzer.analyze(value, "ru", context=["residential_address"])],
            [("ADDRESS", value)])

    def test_address_role_qualifier_ends_at_colon_before_the_value(self):
        address = "654321, г. Киров, ул. Учебная, д. 42"
        for heading in ("по адресу заказчика:", "по адресу получателя :",
                        "ПО АДРЕСУ ПОКУПАТЕЛЯ:", "по адресу:", "по адресу"):
            with self.subTest(heading=heading):
                text = f"Объект расположен {heading} {address}; Телефон: +7 925 234-56-78"
                fields = [f for f in source_fields(text) if f.kind == "LOCATION"]
                self.assertEqual([text[f.start:f.end] for f in fields], [address])
                results = SignedFieldRecognizer().analyze(text, ["LOCATION"])
                self.assertEqual(results, [])

    def test_address_colon_does_not_promote_a_place_or_named_owner_to_a_label(self):
        for value in ("деревня малая поляна, улица центральная: участок 7",
                      "деревня тихая: участок 7", 'ООО «Учебный центр»: участок 7',
                      "Серов Виктор Семёнович: участок 7"):
            with self.subTest(value=value):
                text = f"Объект по адресу {value}; Телефон: +7 925 234-56-78"
                fields = [f for f in source_fields(text) if f.kind == "LOCATION"]
                self.assertEqual([text[f.start:f.end] for f in fields], [value])
                known = self.native(text, value, "LITERAL", "KnownSession0")
                output = SourceFieldContextEnhancer().enhance_using_context(text, [known], None, [])
                self.assertEqual(output, [known])
                self.assertEqual((known.start, known.end, known.entity_type, known.score),
                                 (text.index(value), text.index(value) + len(value), "LITERAL", .73))

    def test_address_role_qualifier_preserves_a_signed_child_field(self):
        email, company = "desk@unit.example.invalid", 'АО «Учебный стенд»'
        text = f"По адресу получателя: почта: {email}; Организация: {company}"
        fields = source_fields(text)
        self.assertFalse(any(f.kind == "LOCATION" for f in fields))
        self.assertEqual([(f.entity, text[f.start:f.end]) for f in fields if f.kind == "SENSITIVE"],
                         [("EMAIL_ADDRESS", email)])
        self.assertEqual([text[f.start:f.end] for f in fields if f.kind == "ORGANIZATION"], [company])

    def test_route_heading_keeps_both_native_cities_without_changing_results(self):
        for heading in ("Маршрут:", "Маршрут", "Номер заказа:"):
            with self.subTest(heading=heading):
                text = f"{heading} Казань — Тверь; Телефон: +7 925 234-56-78"
                self.assertFalse(any(f.kind == "BUSINESS" for f in source_fields(text)))
                raw = [self.native(text, city, owner=owner)
                       for city in ("Казань", "Тверь")
                       for owner in ("SpacyRecognizer", "SlovnetRecognizer")]
                before = [(r.start, r.end, r.entity_type, r.score) for r in raw]
                output = SourceFieldContextEnhancer().enhance_using_context(text, raw, None, [])
                self.assertEqual(output, [])
                self.assertEqual([(r.start, r.end, r.entity_type, r.score) for r in raw], before)

    def test_business_ids_keep_local_whole_token_scope_and_known_literal_priority(self):
        for value in ("12345678901234567890", "XR-62018", "МСК-СПБ"):
            with self.subTest(value=value):
                text = f"Маршрут: {value}; Казань получает груз. Позднее {value} указан без заголовка."
                fields = [f for f in source_fields(text) if f.kind == "BUSINESS"]
                self.assertEqual([text[f.start:f.end] for f in fields], [value])
                first = self.native(text, value, "ORGANIZATION")
                city = self.native(text, "Казань")
                known = self.native(text, value, "LITERAL", "KnownSession0")
                repeated_start = text.rindex(value)
                repeated = RecognizerResult("ORGANIZATION", repeated_start, repeated_start + len(value), .73,
                    recognition_metadata={RecognizerResult.RECOGNIZER_NAME_KEY: "SpacyRecognizer"})
                output = SourceFieldContextEnhancer().enhance_using_context(text, [first, city, known, repeated], None, [])
                self.assertEqual(output, [known])
                crossing = self.native(text, f"{value}; Казань", "ORGANIZATION")
                output = SourceFieldContextEnhancer().enhance_using_context(text, [crossing], None, [])
                self.assertEqual(output, [])
                self.assertEqual(text[crossing.start:crossing.end], f"{value}; Казань")



class NativeAddressIndexTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from address_recognizer import NatashaAddressRecognizer

        cls.recognizer = NatashaAddressRecognizer()

    def test_leading_zero_postcodes_keep_native_address_spans(self):
        for address in (
            '000001, г. Учебный, ул. Примерная, д. 1',
            '000002, г. Учебный, ул. Макетная, д. 2',
        ):
            with self.subTest(address=address):
                text = f'Один и тот же адрес для юридического, фактического и почтового: {address}.'
                spans = self.recognizer.analyze(text, ['LOCATION'])
                self.assertTrue(any(text[r.start:r.end] == address[:6] for r in spans))
                covered = {i for r in spans for i in range(r.start, r.end)}
                start = text.index(address)
                self.assertTrue(all(start + i in covered for i, c in enumerate(address) if c.isalnum()))

    def test_ordinary_six_digit_ids_and_amounts_are_not_address_parts(self):
        for text, values in (
            ('Адрес уточняется; номер заказа 000731; сумма 004200 рублей.', ('000731', '004200')),
            ('Адрес: г. Киров, ул. Учебная, д. 42; номер заказа 123456; сумма 654321 рублей.',
             ('123456', '654321')),
            ('Адрес: 000731, г. Киров, ул. Учебная, д. 42; номер заказа 000731; сумма 004200 рублей.',
             ('000731', '004200')),
            ('Адрес: 004200, г. Киров, ул. Учебная, д. 42; номер заказа 000731; сумма 004200 рублей.',
             ('000731', '004200')),
        ):
            with self.subTest(text=text):
                spans = self.recognizer.analyze(text, ['LOCATION'])
                for value in values:
                    start = text.rindex(value)
                    self.assertFalse(any(r.start < start + len(value) and start < r.end for r in spans))

    def test_native_regular_postcode_is_preserved(self):
        text = 'Адрес: 654321, г. Киров, ул. Учебная, д. 42'
        spans = self.recognizer.analyze(text, ['LOCATION'])
        self.assertTrue(any(text[r.start:r.end] == '654321' for r in spans))


class PublicBusinessSpansTest(unittest.TestCase):
    """Native token rules and their privacy boundary, without another NER model."""

    @classmethod
    def setUpClass(cls):
        import spacy
        from presidio_analyzer.nlp_engine import SpacyNlpEngine
        from field_context import configure_public_business_spans

        nlp = spacy.blank("ru")
        configure_public_business_spans(nlp)
        cls.engine = SpacyNlpEngine()
        cls.engine.nlp = {"ru": nlp}

    @staticmethod
    def native(text, value, entity="PERSON", owner="SpacyRecognizer", *, last=False):
        start = text.rindex(value) if last else text.index(value)
        return RecognizerResult(entity, start, start + len(value), .85,
            recognition_metadata={RecognizerResult.RECOGNIZER_NAME_KEY: owner})

    def enhance(self, text, results):
        artifacts = self.engine.process_text(text, "ru")
        self.assertEqual(artifacts.tokens.text, text)
        return SourceFieldContextEnhancer().enhance_using_context(text, results, artifacts, [])

    def test_declared_terms_and_titles_do_not_release_signers_or_known_values(self):
        from pymorphy3 import MorphAnalyzer
        signed = SignedFieldRecognizer(MorphAnalyzer())
        text = ('1.1. Передача Заказа — действие сторон.\n'
                '1.2. Любовь — имя.\n'
                'При передаче Заказа Продавец уведомляет клиента.\n'
                'Организация: АБВ «Клуб имени А. Б. Соколова»\n'
                'АБВ «Клуб имени А.Б. Соколова», директор Петров Иван.\n'
                'Контакт: Любовь\n'
                'Акт (далее —\nДокумент, Акт), в лице Генерального директора Орлова В.В. (далее — Орлов)\n'
                'Ссылка WWW\n. MARKET\n. RU и MARKET.RU')
        public = [self.native(text, s) for s in
                  ('передаче Заказа', 'А. Б. Соколова', 'А.Б. Соколова', '. MARKET', 'MARKET',
                   'Документ, Акт', 'Генерального')]
        private = [self.native(text, 'Петров Иван'), self.native(text, 'Любовь', last=True),
                   self.native(text, 'Орлова В.В.'), self.native(text, 'Орлов', last=True),
                   self.native(text, 'Заказа', 'PER', 'KnownSession0')]
        result = SourceFieldContextEnhancer().enhance_using_context(
            text, public + private, self.engine.process_text(text, 'ru'), [signed])
        self.assertCountEqual(result, private)

    def test_acting_director_caption_preserves_signers_and_known_initials(self):
        for title in ("и.о. директора", "И.о. директора"):
            for signer in ("Иванов И.О.", "И.О. Иванов"):
                with self.subTest(title=title, signer=signer):
                    text = f"{title}  {signer}"
                    caption = self.native(text, title[:2], owner="SlovnetRecognizer")
                    person = self.native(text, signer, owner="SlovnetRecognizer")
                    self.assertEqual(self.enhance(text, [caption, person]), [person])

                    known = self.native(text, title[:2], "PER", "KnownSession0")
                    self.assertCountEqual(self.enhance(text, [known, person]), [known, person])

        for text in ("И.О. директора", "И.о. Директора", "И.о . директора", "И.о.\nдиректора"):
            with self.subTest(text=text):
                initial = self.native(text, text[:2], owner="SlovnetRecognizer")
                self.assertEqual(self.enhance(text, [initial]), [initial])

        text = "И.о. Директора"
        surname = self.native(text, "Директора", owner="SlovnetRecognizer")
        self.assertEqual(self.enhance(text, [surname]), [surname])

    def test_only_the_declared_short_title_can_repeat_an_eponym(self):
        text = ('«Театр имени А. Б. Соколова» (ГАУ «ТК им. А. Б. Соколова»).\n'
                'ТК им. А. Б.\nСоколова\n«Заявление от имени А. Б. Соколова»\n'
                'Представитель действует от имени А. Б. Соколова.')
        title = self.native(text, 'А. Б.\nСоколова')
        signer = self.native(text, 'А. Б. Соколова', last=True)
        self.assertEqual(self.enhance(text, [title, signer]), [signer])

    def test_public_headings_do_not_exempt_signers(self):
        text = ('2. УСЛОВИЯ И СРОКИ ОПЛАТЫ\n'
                'Исполнитель: ФГАОУ ВО «Институт им. П. А. Орлова»\n'
                'Юридический адрес: г. Москва, ВН.ТЕР.Г. ГОРОДСКОЙ ОКРУГ СЕВЕРНЫЙ, дом 3\n'
                'ПЕТРОВ ИВАН\nП. А. Орлова')
        people = [self.native(text, 'ПЕТРОВ ИВАН'), self.native(text, 'П. А. Орлова', last=True)]
        guesses = [self.native(text, part) for part in ('УСЛОВИЯ И', 'П. А. Орлова', 'Г. ГОРОДСКОЙ')]
        from pymorphy3 import MorphAnalyzer
        output = SourceFieldContextEnhancer().enhance_using_context(
            text, guesses + people, self.engine.process_text(text, "ru"), [SignedFieldRecognizer(MorphAnalyzer())])
        self.assertEqual(output, people)

    def test_unambiguous_city_and_emphasis_keep_the_signer(self):
        from pymorphy3 import MorphAnalyzer
        text = ('Банк г.Томск БИК 123456789\nОплата – перевод на счёт. СРОК ОПЛАТЫ\nНЕ УСТАНОВЛЕН.\nГ. Соколов')
        person = self.native(text, 'Соколов')
        guesses = [self.native(text, word) for word in ('Томск БИК', 'Оплата', 'ОПЛАТЫ')]
        output = SourceFieldContextEnhancer().enhance_using_context(
            text, guesses + [person], self.engine.process_text(text, "ru"), [SignedFieldRecognizer(MorphAnalyzer())])
        self.assertEqual(output, [person])

    def test_declared_full_and_short_names_end_before_signer(self):
        from pymorphy3 import MorphAnalyzer
        text = ('Исполнитель: ГОСУДАРСТВЕННОЕ УЧРЕЖДЕНИЕ\nКУЛЬТУРЫ ГОРОДА ТОМСКА '
                '(сокращённое наименование — ГУК ГОРОДА  ТОМСКА), в лице Иванова Ивана\n'
                'ГОСУДАРСТВЕННОЕ УЧРЕЖДЕНИЕ КУЛЬТУРЫ ГОРОДА ТОМСКА')
        person = self.native(text, 'Иванова Ивана')
        guesses = [self.native(text, 'УЧРЕЖДЕНИЕ', last=True), self.native(text, 'ГОРОДА  ТОМСКА'),
                   self.native(text, 'ТОМСКА), в лице Иванова Ивана')]
        output = SourceFieldContextEnhancer().enhance_using_context(
            text, guesses + [person], self.engine.process_text(text, "ru"), [SignedFieldRecognizer(MorphAnalyzer())])
        self.assertNotIn(guesses[0], output)
        self.assertNotIn(guesses[1], output)
        self.assertIn(guesses[2], output)
        self.assertIn(person, output)

    def test_product_alias_requires_typed_quotes_and_preserves_people(self):
        from pymorphy3 import MorphAnalyzer
        text = ('Услуги сервиса «Цифровой Вектор» по адресу https://example.org/ (далее — Цифровой Вектор).\n'
                'Для оплаты Цифровой\nВектор. ИП Громов Иван.\n'
                'Письмо «Орлов Пётр» (далее — Орлов Пётр).\n'
                'Продукт «Серов Иван» (далее — Серов Иван).\n'
                'Сервис «Доктор Смирнов» (далее — Доктор Смирнов). Доктор Смирнов подписал акт.')
        private = [self.native(text, value) for value in ('Громов Иван', 'Орлов Пётр', 'Серов Иван')]
        private.append(self.native(text, 'Смирнов', last=True))
        known = self.native(text, 'Цифровой Вектор', 'PER', 'KnownSession0')
        guesses = [self.native(text, 'Цифровой Вектор', last=True), self.native(text, 'Цифровой\nВектор')]
        output = SourceFieldContextEnhancer().enhance_using_context(
            text, guesses + private + [known], self.engine.process_text(text, "ru"), [SignedFieldRecognizer(MorphAnalyzer())])
        self.assertEqual(output, private + [known])

    def test_declared_common_roles_and_bank_preserve_individuals(self):
        from pymorphy3 import MorphAnalyzer
        text = ('ООО «Сосна», в дальнейшем «Переводчик». У Переводчика есть право.\n'
                'Заказчику/Читателю. Читатель принимает решение. Далее «Иван».\n'
                'именуемый далее – Потребитель, с другой стороны.\n'
                'Заказчик (Потребитель) поручает. Потребитель оплачивает услуги.\n'
                'Петрова Анна Ивановна, именуемая в дальнейшем — Петрова, подписала договор.\n'
                'р/с 40702810654321098765 в ОТДЕЛЕНИЕ\nТОМСК БАНКА РОССИИ//УФК ПО\n'
                'ТОМСКОЙ ОБЛАСТИ г. Томск\nИВАНОВ ПЁТР\nк/с 30101810000001234567')
        public = [self.native(text, value) for value in ('Переводчика', 'Читатель', 'ТОМСК БАНКА', 'ТОМСКОЙ')]
        public.extend(self.native(text, "Потребитель", last=last) for last in (False, True))
        people = [self.native(text, value) for value in ('Иван', 'ИВАНОВ ПЁТР', 'Петрова Анна Ивановна')]
        people.append(self.native(text, "Петрова", last=True))
        output = SourceFieldContextEnhancer().enhance_using_context(
            text, public + people, self.engine.process_text(text, "ru"), [SignedFieldRecognizer(MorphAnalyzer())])
        self.assertEqual(output, people)

    def test_untyped_quotes_and_crossing_person_are_not_public_titles(self):
        text = 'Письмо «Серов Виктор» и АО «Восток» Петров Иван'
        people = [self.native(text, 'Серов Виктор'), self.native(text, 'Восток» Петров Иван')]
        expected = [(r.start, r.end) for r in people]
        self.assertEqual([(r.start, r.end) for r in self.enhance(text, people)], expected)
        text = 'ООО «Север", директор Петров Иван, и АО "Восток»'
        person = self.native(text, 'Петров Иван', owner='SlovnetRecognizer')
        self.assertEqual([text[r.start:r.end] for r in self.enhance(text, [person])], ['Петров Иван'])

    def test_relational_roles_keep_the_adjacent_person_and_source_offsets(self):
        for phrase, role in (("Со стороны Заказчика", "Заказчика"),
                             ("Представителю Подрядчика", "Подрядчика"),
                             ("На складе Получателя", "Получателя"),
                             ("На стороне Исполнителя", "Исполнителя")):
            text = f"🙂 {phrase} — Громов Виктор Леонидович."
            public = self.native(text, role + " ")
            person = self.native(text, "Громов Виктор Леонидович")
            before = (person.start, person.end, person.entity_type, person.score)
            with self.subTest(phrase=phrase):
                output = self.enhance(text, [public, person])
                self.assertNotIn(public, output)
                self.assertIn(person, output)
                self.assertEqual((person.start, person.end, person.entity_type, person.score), before)

    def test_general_document_conventions_require_a_structured_suffix_and_source_position(self):
        for title, value in (("СЛУЖЕБНАЯ ЗАПИСКА № ВН-54", "СЛУЖЕБНАЯ ЗАПИСКА"),
                             ("Акт приемки от 08.03.2028", "Акт приемки"),
                             ("ОТЧЁТ за квартал 2028", "ОТЧЁТ"),
                             ("ЗАПИСКА В ЮРИДИЧЕСКУЮ СЛУЖБУ от 08.03.2028", "ЮРИДИЧЕСКУЮ")):
            with self.subTest(title=title):
                raw = self.native(title, value, "ORGANIZATION")
                self.assertNotIn(raw, self.enhance(title, [raw]))
                text = "Организация: " + title
                private = self.native(text, value, "ORGANIZATION")
                self.assertNotIn(private, self.enhance(text, [private]))
        for text in ("Северный стенд № ВН-54 от 08.03.2028", "СЛУЖЕБНАЯ ЗАПИСКА"):
            private = self.native(text, text, "ORGANIZATION")
            self.assertNotIn(private, self.enhance(text, [private]))

    def test_document_preparation_reference_has_only_local_type_and_purpose_bounds(self):
        for title, predicate in (("АКТ ПРИЁМКИ", "оформляется"),
                                 ("Акт сверки", "составляется"),
                                 ("Договор оказания услуг", "подписывается")):
            with self.subTest(title=title):
                text = f"Условия согласованы. {title} {predicate} после передачи комплекта."
                public = self.native(text, title.split()[-1], "ORGANIZATION")
                outside = self.native(text, predicate, "ORGANIZATION")
                output = self.enhance(text, [public, outside])
                self.assertNotIn(public, output)
                self.assertNotIn(outside, output)
                for entity, owner in (("PERSON", "SpacyRecognizer"),
                                      ("ORGANIZATION", "KnownSourceValues"),
                                      ("ORG", "KnownSession0")):
                    private = self.native(text, title, entity, owner)
                    self.assertIn(private, self.enhance(text, [private]))

    def test_document_preparation_requires_sentence_start_and_keeps_actual_company_values(self):
        for text in ('Обсудили АКТ ПРИЁМКИ оформляется после передачи.',
                     'АКТ ПРИЁМКИ передан после оформления.',
                     'Организация: АКТ ПРИЁМКИ оформляется после передачи.',
                     'ООО «АКТ ПРИЁМКИ оформляется» подтвердило заявку.',
                     'АНО «АКТ ПРИЁМКИ» подтвердило заявку.'):
            with self.subTest(text=text):
                private = self.native(text, "ПРИЁМКИ", "ORGANIZATION")
                self.assertNotIn(private, self.enhance(text, [private]))

    def test_role_named_companies_are_visible_and_known_people_keep_priority(self):
        for company, detected in (('ООО «Поставщик»', 'ООО «Поставщик»'),
                ("Поставщик", "Поставщик"), ("АО Поставщик Север", "АО Поставщик")):
            text = f"{company} подтвердил заявку. Со стороны Поставщика — Громов Виктор Леонидович."
            organization = self.native(text, detected, "ORGANIZATION")
            role = self.native(text, "Поставщика", last=True)
            with self.subTest(company=company):
                output = self.enhance(text, [organization, role])
                self.assertNotIn(organization, output)
                self.assertNotIn(role, output)
        text = "Со стороны Заказчика — Громов Виктор Леонидович."
        for entity, owner in (("ORGANIZATION", "SpacyRecognizer"),
                              ("PERSON", "KnownSourceValues"), ("PER", "KnownSession0")):
            private = self.native(text, "Заказчика", entity, owner)
            with self.subTest(entity=entity, owner=owner):
                self.assertEqual(private in self.enhance(text, [private]), entity != "ORGANIZATION")

    def test_declared_society_role_is_public_in_legal_prose_and_heading(self):
        text = ('ПАО «Учебный контур» (далее – Общество). '
                'Общество обязано хранить документы.\n'
                '3. Принципы обработки персональных данных в Обществе\n'
                'Громов Виктор Леонидович направил документы в Казань.')
        company = self.native(text, 'ПАО «Учебный контур»', "ORGANIZATION")
        role = self.native(text, "Обществе", "LOCATION")
        person = self.native(text, "Громов Виктор Леонидович")
        place = self.native(text, "Казань", "LOCATION")
        before = [(r.start, r.end, r.entity_type, r.score) for r in (company, person, place)]
        output = self.enhance(text, [company, role, person, place])
        self.assertNotIn(role, output)
        self.assertEqual(output, [person])
        self.assertEqual([(r.start, r.end, r.entity_type, r.score) for r in (company, person, place)], before)

    def test_society_role_keeps_common_word_company_and_supplied_known_literal(self):
        text = ('ПАО «Учебный контур» (далее – Общество). '
                'ООО «Общество» подтвердило условия. Общество обязано хранить документы. '
                'Документы находятся в Обществе.')
        company = self.native(text, 'ООО «Общество»', "ORGANIZATION")
        mention = self.native(text, "Обществе", "LOCATION")
        output = self.enhance(text, [company, mention])
        self.assertEqual(output, [])
        text = 'ПАО «Учебный контур» (далее – Общество). Документы находятся в Обществе.'
        for entity, owner in (("LOC", "KnownSession0"), ("PERSON", "KnownSourceValues")):
            with self.subTest(entity=entity, owner=owner):
                known = self.native(text, "Обществе", entity, owner)
                self.assertIn(known, self.enhance(text, [known]))

    def test_role_definition_and_obligation_are_native_public_context(self):
        text = "Договорная роль обозначается Получатель. Получатель обязан принять комплект. Громов Виктор Леонидович подтвердил получение."
        first = self.native(text, "Получатель")
        second = self.native(text, "Получатель", last=True)
        person = self.native(text, "Громов Виктор Леонидович")
        output = self.enhance(text, [first, second, person])
        self.assertNotIn(first, output)
        self.assertNotIn(second, output)
        self.assertIn(person, output)

    def test_quoted_role_alias_across_lines_uses_existing_public_context(self):
        for declaration in ('в дальнейшем\n«Поставщик»', 'далее — "Поставщик"'):
            with self.subTest(declaration=declaration):
                text = f"Сторона, {declaration}, принимает оплату. Документы переданы Поставщику. Громов Виктор Леонидович подтвердил получение."
                role = self.native(text, "Поставщик")
                use = self.native(text, "Поставщику")
                person = self.native(text, "Громов Виктор Леонидович")
                output = self.enhance(text, [role, use, person])
                self.assertNotIn(role, output)
                self.assertNotIn(use, output)
                self.assertIn(person, output)
                known = self.native(text, "Поставщик", owner="KnownSession0")
                self.assertIn(known, self.enhance(text, [known]))
        text = 'Сторона, далее «Поставщик", принимает оплату. Документы переданы Поставщику.'
        use = self.native(text, "Поставщику")
        self.assertIn(use, self.enhance(text, [use]))

    def test_transfer_clause_public_bounds_cover_only_party_tokens(self):
        text = "Поставщик передаёт документы Громову Виктору Леонидовичу Покупателю."
        supplier = self.native(text, "Поставщик")
        buyer = self.native(text, "Покупателю", "LOCATION")
        person = self.native(text, "Громову Виктору Леонидовичу")
        before = (person.start, person.end)
        output = self.enhance(text, [supplier, buyer, person])
        self.assertNotIn(supplier, output)
        self.assertNotIn(buyer, output)
        self.assertIn(person, output)
        self.assertEqual((person.start, person.end), before)

    def test_only_confirmed_private_role_word_expands_forms_without_reclassifying_it(self):
        text = "Оплату принимает Заказчик. Со стороны Заказчика действует Громов Виктор Леонидович. Документы выданы Заказчику."
        for entity, owner in (("PERSON", "SpacyRecognizer"), ("ORGANIZATION", "SlovnetRecognizer")):
            with self.subTest(owner=owner):
                weak = self.native(text, "Заказчик", entity, owner)
                person = self.native(text, "Громов Виктор Леонидович")
                before = (weak.start, weak.end, weak.entity_type, weak.score)
                output = self.enhance(text, [weak, person])
                self.assertEqual(weak in output, entity == "PERSON")
                self.assertIn(person, output)
                self.assertEqual((weak.start, weak.end, weak.entity_type, weak.score), before)
                for value in ("Заказчика", "Заказчику"):
                    start = text.index(value)
                    self.assertFalse(any(r.start < start + len(value) and start < r.end for r in output))
        for owner in ("KnownSession0", "KnownSourceValues"):
            with self.subTest(owner=owner):
                confirmed = self.native(text, "Заказчик", "PERSON", owner)
                output = self.enhance(text, [confirmed])
                for value in ("Заказчик", "Заказчика", "Заказчику"):
                    start = text.index(value)
                    self.assertTrue(any(r.start == start and r.end == start + len(value)
                                        and r.entity_type == "PERSON" for r in output))
        signed_text = "Контактное лицо: Заказчик. Документы выданы Заказчику."
        signed = self.native(signed_text, "Заказчик", "PERSON", "SignedFieldRecognizer")
        output = self.enhance(signed_text, [signed])
        start = signed_text.index("Заказчику")
        self.assertTrue(any(r.start == start and r.end == start + len("Заказчику")
                            and r.entity_type == "PERSON" for r in output))
        text = "Заказчик обязан передать комплект. Документы выданы Заказчику."
        rejected = self.native(text, "Заказчик")
        self.assertEqual(self.enhance(text, [rejected]), [])

    def test_role_named_company_does_not_hide_public_roles(self):
        for company in ('АО «Исполнитель»', 'АО Исполнитель'):
            with self.subTest(company=company):
                text = f"{company} подтвердило запрос. Исполнитель обязан передать комплект. Заказчик обязан принять комплект."
                organization = self.native(text, company, "ORGANIZATION")
                private = self.native(text, "Исполнитель", last=True)
                public = self.native(text, "Заказчик")
                output = self.enhance(text, [organization, private, public])
                self.assertNotIn(organization, output)
                self.assertNotIn(private, output)
                self.assertNotIn(public, output)

    def test_private_forms_keep_source_capitalization_and_do_not_expand_generic_roles(self):
        for private_word, private_form in (("Клиент", "Клиентом"), ("КЛИЕНТ", "КЛИЕНТОМ")):
            text = f"Получатель платежа — {private_word}. Документы подписаны {private_form}. Сведения получены клиентом при использовании услуги."
            private = self.native(text, private_word, owner="KnownSession0")
            output = self.enhance(text, [private])
            start = text.index(private_form)
            self.assertTrue(any(r.start == start and r.end == start + len(private_form) for r in output))
            generic = text.index("клиентом")
            self.assertFalse(any(r.start < generic + len("клиентом") and generic < r.end for r in output))
        text = "Контактное лицо: Клиент. Документы подписаны Клиентом. Отмечен клиентом в журнале. Указан клиентом отдельно."
        confirmed = self.native(text, "Клиент", owner="SignedFieldRecognizer")
        weak = self.native(text, "клиентом", owner="SlovnetRecognizer")
        output = self.enhance(text, [confirmed, weak])
        self.assertIn(confirmed, output)
        self.assertIn(weak, output)
        start = text.index("Клиентом")
        self.assertTrue(any(r.start == start and r.end == start + len("Клиентом") for r in output))
        later = text.rindex("клиентом")
        self.assertFalse(any(r.start < later + len("клиентом") and later < r.end for r in output))

    def test_ruler_leaves_crossing_entities_and_unlabelled_organizations_intact(self):
        text = "Представитель Перевозчика Громов Виктор Леонидович"
        crossing = self.native(text, "Перевозчика Громов Виктор Леонидович")
        self.assertIn(crossing, self.enhance(text, [crossing]))
        for text in ('АНО «Центр независимой экспертизы»', 'ТР', '«Северный контур»',
                     'Заказчик-Петров подтвердил получение.', 'Обсудили Поставщика.'):
            private = self.native(text, text, "ORGANIZATION")
            self.assertNotIn(private, self.enhance(text, [private]))
        from spacy.tokens import Span
        doc = self.engine.nlp["ru"].make_doc("Представитель Перевозчика Громов Виктор Леонидович")
        doc.ents = [Span(doc, 1, len(doc), label="PERSON")]
        before = [(span.start_char, span.end_char, span.label_) for span in doc.ents]
        doc = self.engine.nlp["ru"](doc)
        self.assertTrue(doc.spans["public_business"])
        self.assertEqual([(span.start_char, span.end_char, span.label_) for span in doc.ents], before)


class SourceFieldsDocReuseTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import spacy
        from pymorphy3 import MorphAnalyzer

        cls.nlp = spacy.blank("ru")
        cls.morph = MorphAnalyzer()
        cls.analyzer = AnalyzerEngine(
            registry=create_registry(cls.morph), supported_languages=["ru"],
            nlp_engine=NoOpNlpEngine(models=[{"lang_code": "ru", "model_name": ""}]),
            context_aware_enhancer=SourceFieldContextEnhancer(),
        )

    def artifacts(self, text):
        from presidio_analyzer.nlp_engine import NlpArtifacts

        doc = self.nlp.make_doc(text)
        return NlpArtifacts([], doc, [token.idx for token in doc], [], None, "ru")

    def test_softwrap_view_keeps_original_doc_and_cached_field_coordinates(self):
        import field_context
        from unittest.mock import patch

        value = "г. Киров, ул. Учебная, д. 42"
        text = f"Адрес регистрации\r\nпо месту жительства, {value}"
        artifacts = self.artifacts(text)
        with patch("field_context._table_fields", wraps=field_context._table_fields) as work:
            first = source_fields(text, self.morph, nlp_artifacts=artifacts)
            second = source_fields(text, self.morph, nlp_artifacts=artifacts)
            self.assertEqual(first, second)
            self.assertIsNot(first, second)
            self.assertEqual(work.call_count, 1)
        self.assertEqual(artifacts.tokens.text, text)
        self.assertEqual(artifacts.tokens.user_data[("corp_anonymizer", "source_fields", id(self.morph))][0], text)
        self.assertEqual([(f.start, f.end) for f in first if f.entity == "ADDRESS"],
                         [(text.index(value), text.index(value) + len(value))])

    def test_morph_identity_views_and_mutable_results_are_isolated(self):
        import field_context
        from pymorphy3 import MorphAnalyzer
        from unittest.mock import patch

        text = "ИНН: 77О7О83893"
        artifacts = self.artifacts(text)
        other_morph = MorphAnalyzer()
        views = (None, self.morph, other_morph)
        expected = [source_fields(text, morph) for morph in views]
        with patch("field_context._table_fields", wraps=field_context._table_fields) as work:
            for morph, original in zip(views, expected):
                first = source_fields(text, morph, nlp_artifacts=artifacts)
                self.assertEqual(original, first)
                first.append(field_context.Field("BUSINESS", 0, 1, 0))
                second = source_fields(text, morph, nlp_artifacts=artifacts)
                self.assertEqual(original, second)
                self.assertIsNot(first, second)
            self.assertEqual(3, work.call_count)

    def test_exact_text_and_no_doc_keep_uncached_fallback(self):
        import field_context
        from unittest.mock import patch

        text = "ИНН: 77О7О83893"
        changed = "КПП: 77О7О83893"
        artifacts = self.artifacts(text)
        expected = source_fields(changed, self.morph)
        with patch("field_context._table_fields", wraps=field_context._table_fields) as work:
            original = source_fields(text, self.morph, nlp_artifacts=artifacts)
            for _ in range(2):
                self.assertEqual(expected, source_fields(changed, self.morph, nlp_artifacts=artifacts))
            self.assertEqual(original, source_fields(text, self.morph, nlp_artifacts=artifacts))
            self.assertEqual(3, work.call_count)
        no_doc = self.analyzer.nlp_engine.process_text(changed, "ru")
        with patch("field_context._table_fields", wraps=field_context._table_fields) as work:
            for _ in range(2):
                self.assertEqual(expected, source_fields(changed, self.morph, nlp_artifacts=no_doc))
            self.assertEqual(2, work.call_count)

    def test_empty_basefields_are_reused_only_on_the_same_doc(self):
        import field_context
        from unittest.mock import patch

        text = "Обычный свободный текст."
        artifacts = self.artifacts(text)
        with patch("field_context._table_fields", wraps=field_context._table_fields) as work:
            for _ in range(2):
                self.assertEqual([], source_fields(text, nlp_artifacts=artifacts))
            self.assertEqual([], source_fields(text, nlp_artifacts=self.artifacts(text)))
            self.assertEqual(2, work.call_count)

    def test_context_and_known_decisions_rerun_with_reused_basefields(self):
        import field_context
        from field_context import known_value_recognizer
        from unittest.mock import patch

        text = "1234567890"
        artifacts = self.artifacts(text)
        with patch("field_context._table_fields", wraps=field_context._table_fields) as work, \
                patch("field_context._public_business_fields", wraps=field_context._public_business_fields) as public:
            ordinary = self.analyzer.analyze(text, "ru", context=["номер заказа"], nlp_artifacts=artifacts)
            typed = self.analyzer.analyze(text, "ru", context=["ИНН"], nlp_artifacts=artifacts)
            known = self.analyzer.analyze(
                text, "ru", context=["номер заказа"], nlp_artifacts=artifacts,
                ad_hoc_recognizers=[known_value_recognizer("INN_RU", [text], name="KnownSession0")],
            )
            self.assertEqual([], ordinary)
            for results in (typed, known):
                self.assertTrue(any(r.entity_type == "INN_RU" and r.start == 0 and r.end == len(text) for r in results))
            # Both recognizer and enhancer now use the same registered morphology.
            self.assertEqual(1, work.call_count)
            self.assertEqual(3, public.call_count)


class NativeRubertBoundaryTest(unittest.TestCase):
    def test_native_pair_repairs_case_gap_without_masking_confirmed_verb(self):
        from pathlib import Path
        from types import SimpleNamespace
        from unittest.mock import patch
        from detector import SlovnetRecognizer

        class Token(str):
            def __new__(cls, value, idx, pos):
                token = super().__new__(cls, value)
                token.idx, token.pos_ = idx, pos
                token.morph = {"VerbForm": ["Fin"]} if pos == "VERB" else {}
                return token

        # Use the actual Natasha/Yargy grammar with fixed native model spans.
        def rubert_provider(text):
            if text == "Напиши Ивану Петрову":
                return [("PER", 0, len(text), .99)]
            if text == "Петров":
                return [("PER", 0, 6, .99)]
            return []

        with patch("detector.NER.load") as slovnet, patch("detector.Navec.load") as navec:
            recognizer = SlovnetRecognizer(Path("unused-models"), rubert_provider=rubert_provider)
        slovnet.assert_not_called()
        navec.assert_not_called()
        for text in ("напиши ивану петрову", "Напиши Ивану Петрову"):
            with self.subTest(text=text):
                artifacts = SimpleNamespace(tokens=[Token(text[:6], 0, "VERB"),
                                                    Token(text[7:12], 7, "PROPN"),
                                                    Token(text[13:], 13, "PROPN")])
                spans = recognizer.analyze(text, ["PERSON"], artifacts)
                self.assertEqual({(r.start, r.end) for r in spans}, {(7, len(text))})
        for text in ("Заказчик принимает товар", "сделай отчет по проекту", "МБОУ СОШ № 42 им. А. А. Иванова"):
            with self.subTest(text=text):
                self.assertEqual(recognizer.analyze(text, ["PERSON"], SimpleNamespace(tokens=[Token(text, 0, "NOUN")])), [])
        # Ordinary native grammar collisions from development.
        for text, roles in (
            ('из настоящего', ('ADP', 'ADJ')),
            ('одной из', ('NUM', 'ADP')),
        ):
            first, last = text.split()
            self.assertTrue(list(recognizer.pair_names(text)))
            tokens = [Token(first, 0, roles[0]), Token(last, len(first) + 1, roles[1])]
            self.assertEqual(recognizer.analyze(text, ["PERSON"], SimpleNamespace(tokens=tokens)), [])
        key = recognizer.analyze("Петров", ["PERSON"], SimpleNamespace(tokens=[]))
        self.assertEqual([(r.start, r.end, r.score) for r in key], [(0, 6, .99)])

    def test_native_name_completion_preserves_hyphenated_line_offsets(self):
        from pathlib import Path
        from detector import SlovnetRecognizer

        recognizer = SlovnetRecognizer(Path("unused-models"), rubert_provider=lambda text: [])
        for name in ("Иванов Иван Ивано-\nвич", "Петров Петр Пет-\r\n  рович"):
            text = "Директор " + name + ", подпись"
            prefix = RecognizerResult("PERSON", text.index(name), text.index("-"), .99)
            output = recognizer.complete_person_names(text, [prefix])
            self.assertEqual([text[r.start:r.end] for r in output], [name])
        for text in ("Иванов Иван Иванович-\nподпись", "Иванов Иван Ивано-\n\nвич"):
            prefix = RecognizerResult("PERSON", 0, text.index("-"), .99)
            self.assertFalse(recognizer.complete_person_names(text, [prefix]))

    def test_native_printed_signature_requires_both_initials_of_a_full_name(self):
        from pathlib import Path
        from detector import SlovnetRecognizer

        recognizer = SlovnetRecognizer(Path("unused-models"), rubert_provider=lambda text: [])
        full = "Орлов Алексей Павлович"
        signature, reverse = "Орлов А.П.", "А. П. Орлов"
        text = (
            f"{full}\r\n"
            f"            __________________{signature}\r\n"
            f"            {reverse}\r\n"
            "            __________________Орлов А.Р.\r\n"
            "            __________________Орлов Р.П.\r\n"
            f"Изделие: «{signature}»\r\n"
            "Смета А.П.\r\n"
        )
        self.assertEqual(
            {(result.start, result.end) for result in recognizer.analyze(text, ["PERSON"])},
            {(text.index(value), text.index(value) + len(value)) for value in (full, signature, reverse)},
        )
        self.assertEqual(recognizer.analyze(f"__________________{signature}", ["PERSON"]), [])

    def test_native_initial_completion_requires_a_confirmed_prefix(self):
        from pathlib import Path
        from detector import SlovnetRecognizer

        recognizer = SlovnetRecognizer(Path("unused-models"), rubert_provider=lambda text: [])
        text = "Петров А.Б"
        prefix = RecognizerResult("PERSON", 0, len(text) - 1, .99)
        # This is a stock surname and first initial, plus a second native
        # initial without the final OCR dot.
        completed = recognizer.complete_person_names(text, [prefix], complete_undotted=True)
        self.assertEqual([(r.start, r.end) for r in completed], [(0, len(text))])
        self.assertFalse(recognizer.complete_person_names(text, [prefix]))
        # Independent known prefix is necessary; no extra name inferred from
        # a surname-only NER result or an ordinary following word.
        surname = RecognizerResult("PERSON", 0, len("Петров"), .99)
        self.assertFalse(recognizer.complete_person_names(text, [surname], complete_undotted=True))
        self.assertFalse(recognizer.complete_person_names("Петров А. товар", [prefix], complete_undotted=True))

    def test_missing_or_wrong_model_manifest_fails_before_inference(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from rubert_person import PACK_DIR, RubertPersonProvider

        with TemporaryDirectory() as root:
            model_dir = Path(root)
            with self.assertRaises(FileNotFoundError):
                RubertPersonProvider(model_dir)
            pack = model_dir / PACK_DIR
            pack.mkdir()
            (pack / "pack.json").write_text("{}", encoding="utf8")
            with self.assertRaisesRegex(ValueError, "manifest"):
                RubertPersonProvider(model_dir)



if __name__ == "__main__":
    unittest.main()

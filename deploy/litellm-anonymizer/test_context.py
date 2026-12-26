"""Changed RAM/marker behavior, including an explicit unresolved loss repro."""

import asyncio
import json
import hashlib
import json

import pytest

from anonymizer_context import ContextCache, ContextUnavailable, MARKER, Session, kind_for


SECRET = b"synthetic-context-secret-at-least-32bytes"


@pytest.mark.parametrize("allow", [False, True])
def test_saved_call_known_value_projection_keeps_keys_literals_case_and_numeric_types(allow):
    session = Session(SECRET, "actor", "root")
    producer = {"call_id": "dispatch", "model": "test", "chat_id": "root", "message_id": "answer"}
    words = [session.token(word, "DAT") for word in ("File ID", "DOCX", "ID")]
    person = session.token("Иван Петров", "PER")[:-2] + "|datv]]"
    session.token("pending", "DAT")
    session.token("1234567890", "INN")
    raw = json.dumps({"tasks": [{"prompt": "File ID DOCX ID " + person}],
        "number": 1234567890, "amount": 185.5, "state": "pending", "enabled": True}, indent=2)
    options = {"key_positions": {("tasks",), ("state",)}, "literal_values": {("state",): "pending"}}
    if not allow:
        with pytest.raises(ContextUnavailable, match="исходное"):
            session.record_call(producer, "call", "native_task", raw, raw, **options)
        assert session.raw_calls == {}
        return
    chosen = session.record_call(producer, "call", "native_task", raw, raw, allow_projection=True, **options)
    projected = json.loads(chosen)
    assert projected["tasks"][0]["prompt"] == " ".join([*words, person])
    assert MARKER.fullmatch(projected["number"])["json_type"] == "jint"
    assert projected["amount"] == 185.5 and type(projected["amount"]) is float
    assert projected["state"] == "pending" and projected["enabled"] is True
    assert session.record_call(producer, "call", "native_task", raw, raw, allow_projection=True, **options) == chosen
    cold = Session(SECRET, "actor", "root")
    sources = cold.import_checkpoint(session.checkpoint(producer), producer)
    assert cold.replay_arguments("call", "native_task", raw, sources=sources) == chosen
    safe_raw = '{\n  "prompt": "' + person + '"\n}'
    assert session.record_call(producer, "exact", "native_task", safe_raw, safe_raw,
        allow_projection=True) == safe_raw


def test_saved_call_projection_does_not_rewrite_unknown_machine_keys():
    session = Session(SECRET, "actor", "root")
    session.token("private-key", "ORG")
    producer = {"call_id": "dispatch", "model": "test", "chat_id": "root", "message_id": "answer"}
    with pytest.raises(ContextUnavailable, match="машинный ключ"):
        session.record_call(producer, "call", "native_task", '{"private-key":"safe"}', '{}', allow_projection=True)
    assert session.raw_calls == {}


def legacy_checkpoint(session, producer):
    """The retained v1 wire: cumulative maps, producer-local replay facts."""
    value = json.loads(session._fernet().decrypt(session.checkpoint(producer)[3:].encode()))
    value["schema"] = 1
    for field in ("calls", "opaque_protocol"):
        value[field] = {key: item for key, item in value[field].items() if item["producer"] == producer}
    return session._fernet().encrypt(json.dumps(value).encode()).decode()


@pytest.mark.parametrize("value,tag,number", [("1234567890", "jint", 1234567890), ("1234567890.0", "jfloat", 1234567890.0), ("-0.0", "jfloat", -0.0)])
def test_issued_numeric_occurrence_retains_base_and_only_whole_json_value_gets_type(value, tag, number):
    session = Session(SECRET, "actor", "root")
    base = session.token(value, "INN_RU")
    typed = session.token(value, "INN_RU", json_type=tag)
    assert typed == base[:-2] + "|" + tag + "]]"
    assert session.restore(typed) == value
    assert session.restore("prefix " + typed, json_value=True) == "prefix " + value
    assert session.restore(typed, json_fragment=True) == value
    restored = session.restore(typed, json_value=True)
    assert type(restored) is type(number) and restored == number
    assert session.mask_known(value) == base
    assert session.mask_known(base + " " + typed) == base + " " + typed
    assert session.known_recognizers([value]) == [{"supported_entity": "INN", "supported_language": "ru", "deny_list": [value]}]
    assert session.prepare(typed) != typed
    assert session.restore(session.prepare(typed), json_value=True) == typed


def test_public_occurrence_leaves_only_the_confirmed_kind_and_source_range_open():
    session = Session(SECRET, "actor", "root")
    digits, phone = "60000", "+7 999 555-44-33"
    amount = f"{digits},00"
    account_marker = session.token(digits, "ACC")
    phone_marker = session.token(phone, "TEL")
    text = f"Сумма: {amount}; Л/с: {digits}; Телефон ООО: {phone}; Телефон ИП: {phone}"
    amount_start, phone_start = text.index(amount), text.index(phone)
    fields = {(amount_start, amount_start + len(amount)): {"ACC"},
              (phone_start, phone_start + len(phone)): {"TEL"}}
    masked = session.mask_known(text, public_occurrences=fields)
    assert masked == (f"Сумма: {amount}; Л/с: {account_marker}; "
                      f"Телефон ООО: {phone}; Телефон ИП: {phone_marker}")
    assert session.restore(masked) == text

    # A public amount cannot exempt the same spelling as another private type.
    new_owner = Session(SECRET, "actor", "other")
    person_digits = new_owner.token(digits, "INN")
    assert new_owner.mask_known("Сумма: " + amount,
                                public_occurrences={(7, 7 + len(amount)): {"ACC"}}) == "Сумма: " + person_digits + ",00"


@pytest.mark.parametrize("private", ["123", "123 руб", "150 123"], ids=["nested", "crossing", "equal"])
def test_public_occurrence_cannot_exempt_an_overlapping_private_literal(private):
    session = Session(SECRET, "actor", "root")
    account = "150 123"
    session.token(account, "ACC")
    session.token(private, "PAS")
    text = "Сумма: " + account + " руб."
    occurrences = {(7, 7 + len(account)): {"ACC"}}
    if private == account:
        with pytest.raises(ContextUnavailable):
            session.mask_known(text, public_occurrences=occurrences)
    if private == "123 руб":
        with pytest.raises(ContextUnavailable, match="пересекает"):
            session.mask_known(text, public_occurrences=occurrences, local_markers=True)
        return
    masked = session.mask_known(text, public_occurrences=occurrences, local_markers=True)
    assert MARKER.search(masked)
    assert "123" not in MARKER.sub("", masked)
    assert session.restore(masked) == text


def test_numeric_variants_require_exact_issuance_and_do_not_authorize_other_types():
    session = Session(SECRET, "actor", "root")
    base = session.token("1234567890", "INN_RU")
    for tag in ("jint", "jfloat", "junknown", "jint|gent"):
        with pytest.raises(ContextUnavailable):
            session.restore(base[:-2] + "|" + tag + "]]", json_value=True)
    session.token("1234567890", "INN_RU", json_type="jint")
    with pytest.raises(ContextUnavailable):
        session.restore(base[:-2] + "|jfloat]]", json_value=True)
    for value, tag in (("123", "jfloat"), ("123.0", "jint"), ("true", "jint"), ("null", "jint"), ("NaN", "jfloat"), ("Infinity", "jfloat"), ("1e999", "jfloat")):
        before = dict(session.values)
        with pytest.raises(ContextUnavailable):
            session.token(value, "INN_RU", json_type=tag)
        assert session.values == before


def test_numeric_only_issuance_does_not_authorize_base_until_actual_plaintext_matching():
    session = Session(SECRET, "actor", "root")
    typed = session.token("1234567890", "INN_RU", json_type="jint")
    base = typed.replace("|jint", "")
    assert session.inventory() == [typed]
    with pytest.raises(ContextUnavailable):
        session.restore(base)
    assert session.known_recognizers(["1234567890"])
    assert session.inventory() == [typed]
    # This issues a base only after a real plaintext match. A token invalidates
    # the cache during replacement; repeated matches around an existing marker
    # still use the immutable local pattern and the same RLock-owned state.
    assert session.mask_known("1234567890 " + typed + " 1234567890") == base + " " + typed + " " + base
    assert sorted(session.inventory()) == sorted([base, typed])
    assert session.restore(base) == "1234567890"


def test_known_numeric_json_slot_issues_only_atomic_typed_occurrence_after_actual_match():
    session = Session(SECRET, "actor", "root")
    assert session.mask_known("1234", json_type="jint") == "1234"
    assert session.values == {}
    session.token("1234", "INN_RU")
    before = dict(session.values)
    floating = session.mask_known("1234.5", json_type="jfloat")
    assert floating.endswith("|jfloat]]")
    assert type(session.restore(floating, json_value=True)) is float
    assert session.restore(floating, json_value=True) == 1234.5
    assert set(session.values) - set(before) == {floating}
    assert session.mask_known("9999", json_type="jint") == "9999"


@pytest.mark.parametrize("first_tag,second_tag", [("jint", None), (None, "jint"), ("jint", "jint")])
def test_numeric_variants_preserve_collision_rejection_across_the_same_base(monkeypatch, first_tag, second_tag):
    monkeypatch.setattr("anonymizer_context.hmac.digest", lambda *args, **kwargs: b"\0" * 32)
    session = Session(SECRET, "actor", "root")
    first = session.token("1234", "INN_RU", json_type=first_tag)
    with pytest.raises(ContextUnavailable, match="коллизия"):
        session.token("5678", "INN_RU", json_type=second_tag)
    assert session.restore(first) == "1234"
    assert len(session.values) == 1


def test_numeric_checkpoint_resumes_types_and_old_v1_bases_without_extra_state():
    producer = {"call_id": "numeric", "model": "test", "chat_id": "root", "message_id": "answer"}
    source = Session(SECRET, "actor", "root")
    base = source.token("1234567890", "INN_RU")
    old_checkpoint = legacy_checkpoint(source, producer)
    old_resumed = Session(SECRET, "actor", "root")
    old_resumed.import_checkpoint(old_checkpoint, producer)
    assert old_resumed.restore(base, json_value=True) == "1234567890"
    integer = source.token("1234567890", "INN_RU", json_type="jint")
    floating = source.token("1234567890.0", "INN_RU", json_type="jfloat")
    checkpoint = source.checkpoint(producer)
    resumed = Session(SECRET, "actor", "root")
    resumed.import_checkpoint(checkpoint, producer)
    assert type(resumed.restore(integer, json_value=True)) is int
    assert type(resumed.restore(floating, json_value=True)) is float
    assert resumed.mask_known("1234567890") == base
    assert resumed.restore(integer) == "1234567890"
    for actor, root in (("foreign", "root"), ("actor", "foreign")):
        with pytest.raises(ContextUnavailable):
            Session(SECRET, actor, root).import_checkpoint(checkpoint, producer)
    # Even authenticated state must retain the exact base/value/type binding.
    forged = json.loads(source._fernet().decrypt(checkpoint[3:].encode()))
    forged["values"][floating] = "1234567890"
    mutated = "v2:" + source._fernet().encrypt(json.dumps(forged).encode()).decode()
    with pytest.raises(ContextUnavailable):
        Session(SECRET, "actor", "root").import_checkpoint(mutated, producer)
    numeric_only = Session(SECRET, "actor", "root")
    only_variant = numeric_only.token("1234", "INN_RU", json_type="jint")
    resumed_only = Session(SECRET, "actor", "root")
    resumed_only.import_checkpoint(numeric_only.checkpoint(producer), producer)
    assert resumed_only.values == {only_variant: "1234"}
    assert type(resumed_only.restore(only_variant, json_value=True)) is int
    with pytest.raises(ContextUnavailable):
        resumed_only.restore(only_variant.replace("|jint", ""))


def test_receipt_inventory_contains_only_owned_markers_and_is_a_snapshot():
    session = Session(SECRET, "actor", "root")
    first = session.token("Иван Петров", "PERSON")
    inventory = session.inventory()
    second = session.token('ООО "Ромашка"', "ORGANIZATION")
    assert inventory == [first] and session.inventory() == sorted([first, second])
    assert all(MARKER.fullmatch(item) for item in inventory)
    assert "Иван" not in json.dumps(inventory, ensure_ascii=False)
    inventory.clear()
    assert session.restore(first) == "Иван Петров"
    session.clear()
    with pytest.raises(ContextUnavailable):
        session.inventory()


@pytest.mark.parametrize("original,entity,kind", [
    ("Иван Петров", "PERSON", "PER"),
    ("ул. Тестовая, 16", "ADDRESS", "ADR"),
])
def test_known_values_survive_child_as_exact_native_detector_candidates(original, entity, kind):
    assert (kind_for("PHONE_RF"), kind_for("BANK_ACCOUNT_RF")) == ("TEL", "ACC")
    async def run():
        cache = ContextCache(SECRET)
        parent, _ = cache.acquire("actor", "root-chat")
        legacy = parent.token(original, "LOCATION")
        marker = parent.token(original, entity)
        child, fresh = cache.acquire("actor", "root-chat")
        assert not fresh and child is parent
        # Literal preparation grants no field-classification authority. The
        # detector receives exact candidates and retains its negative-field gate.
        assert child.prepare("Проверь " + original) == "Проверь " + original
        assert child.known_recognizers(["Проверь " + original]) == [{
            "supported_entity": kind, "supported_language": "ru", "deny_list": [original]}]
        assert child.mask_known(original) == marker
        assert child.restore(marker) == original
        assert child.restore(legacy) == original
        cache.release("actor", "root-chat", child)
        assert parent.users == 1 and not parent.closed
        cache.release("actor", "root-chat", parent)
    asyncio.run(run())


def test_legacy_quoted_org_is_readable_but_neither_full_name_nor_alias_is_remasked():
    session = Session(SECRET, "actor", "root")
    org = session.token("ПАО «Ветроград»", "ORG")
    quoted = session.token('АО "Северный Берег"', "ORG")
    session.token("ПАО «Чужой»", "LIT")
    before = session.inventory()
    text = 'ПАО «Ветроград», АО "Северный Берег", Ветроград — документы, Северный Берег'
    assert not session.known_recognizers([text, "Ветроградский", "ветроград", "Берег", "Чужой"])
    assert session.mask_known(text) == text
    assert session.restore(org) == "ПАО «Ветроград»"
    assert session.restore(quoted) == 'АО "Северный Берег"'
    assert session.inventory() == before


@pytest.mark.parametrize("entity,value", [("LOCATION", "ул. Офисная, 17"), ("KPP_RU", "770701001"), ("BIK_RU", "044525225")])
def test_legacy_public_mapping_is_exactly_readable_but_not_a_literal_candidate(entity, value):
    source = Session(SECRET, "actor", "root")
    marker = source.token(value, entity)
    producer = {"call_id": "dispatch", "model": "test", "chat_id": "root", "message_id": "answer"}
    resumed = Session(SECRET, "actor", "root")
    resumed.import_checkpoint(legacy_checkpoint(source, producer), producer)
    assert resumed.restore(marker) == value
    assert resumed.mask_known(value) == value
    assert not resumed.known_recognizers([value])


def test_actor_root_isolation_and_active_lease_survives_pressure():
    async def run():
        cache = ContextCache(SECRET, max_contexts=1, max_bytes=4096)
        active, _ = cache.acquire("actor", "root-a")
        marker = active.token("Иван Петров", "PERSON")
        with pytest.raises(ContextUnavailable):
            cache.acquire("another-actor", "root-b")
        assert active.restore(marker) == "Иван Петров"
        cache.release("actor", "root-a", active)
        other, _ = cache.acquire("another-actor", "root-b")
        assert active.closed
        with pytest.raises(ContextUnavailable):
            other.restore(marker)
        assert other.token("Иван Петров", "PERSON") != marker
        cache.release("another-actor", "root-b", other)
    asyncio.run(run())


def test_idle_expiry_does_not_remove_still_running_request():
    async def run():
        now = [0.0]
        cache = ContextCache(SECRET, ttl=10, clock=lambda: now[0])
        active, _ = cache.acquire("actor", "root")
        marker = active.token("1234567890", "INN_RU")
        now[0] = 100.0
        same, fresh = cache.acquire("actor", "root")
        assert same is active and not fresh
        cache.release("actor", "root", same)
        cache.release("actor", "root", active)
        now[0] = 111.0
        rebuilt, fresh = cache.acquire("actor", "root")
        assert fresh and active.closed
        with pytest.raises(ContextUnavailable):
            rebuilt.restore(marker)
        cache.release("actor", "root", rebuilt)
    asyncio.run(run())


def test_changed_marker_never_selects_a_nearby_person_and_source_marker_is_literal():
    session = Session(SECRET, "actor", "root")
    first = session.token("Иван Петров", "PERSON")
    second = session.token("Иван Сидоров", "PERSON")
    assert first != second and len(first) == 23
    for malformed in (first.lower(), first.replace(":", "_"), first[:-1]):
        with pytest.raises(ContextUnavailable, match="Повреждена служебная метка данных. Последний вызов остановлен."):
            session.restore(malformed)
    foreign = Session(SECRET, "other", "root").token("Иван Петров", "PERSON")
    with pytest.raises(ContextUnavailable, match="Метка изменена или её контекст утрачен"):
        session.restore(foreign)
    assert session.restore(first) == "Иван Петров"
    quoted_source = session.prepare(first)
    assert quoted_source != first and MARKER.fullmatch(quoted_source)
    assert session.restore(quoted_source) == first
    assert session.restore(quoted_source) != "Иван Петров"


def test_collision_rejects_second_value_without_overwriting_first(monkeypatch):
    monkeypatch.setattr("anonymizer_context.hmac.digest", lambda *args, **kwargs: b"\0" * 32)
    session = Session(SECRET, "actor", "root")
    marker = session.token("Анна", "PERSON")
    with pytest.raises(ContextUnavailable, match="коллизия"):
        session.token("Иван", "PERSON")
    assert session.restore(marker) == "Анна"


def test_known_short_value_never_changes_protocol_marker_interior():
    session = Session(SECRET, "actor", "root")
    marker = session.token("Иван Петров", "PERSON")
    session.token("PER", "ORGANIZATION")
    session.token(marker.split(":")[2][:-2], "TEXT")
    assert session.mask_known(marker) == marker
    assert session.mask_known("PER " + marker).endswith(" " + marker)
    assert session.restore(marker) == "Иван Петров"


def test_ordinary_typed_source_labels_are_not_confused_with_markers():
    session = Session(SECRET, "actor", "root")
    assert session.prepare("TEL:+74951234567 ORG-123 INN:1234567890") == "TEL:+74951234567 ORG-123 INN:1234567890"


def test_ambiguous_case_inverse_requires_original_protocol_instead_of_guessing():
    session = Session(SECRET, "actor", "root")
    first = session.token("Иван", "PERSON")
    second = session.token("Ивана", "PERSON")
    # Simulate two actually rendered variants without depending on morphology.
    variant = first[:-2] + "|gent]]"
    session.values[variant], session.kinds[variant] = "Ивана", "PER"
    session._pattern = None
    for local in (False, True):
        with pytest.raises(ContextUnavailable, match="нескольким"):
            session.mask_known("Ивана", local_markers=local)
    assert session.mask_known(second + " " + variant) == second + " " + variant


def test_fresh_scalar_uses_only_its_unique_issued_type_for_an_exact_repeat():
    session = Session(SECRET, "actor", "root")
    person = session.token("Вершина", "PERSON")
    session.token("Вершина", "ADDRESS")
    before = dict(session.values)
    scalar = "Повтор Вершина; уже определено " + person
    with pytest.raises(ContextUnavailable, match="нескольким"):
        session.mask_known(scalar)
    masked = session.mask_known(scalar, local_markers=True)
    assert masked == "Повтор " + person + "; уже определено " + person
    assert session.restore(masked) == "Повтор Вершина; уже определено Вершина"
    assert session.values == before


@pytest.mark.parametrize("value,kind", [("Заказчик", "PER"), ("Общество", "EML"), ("ИСПДн", "TEL")])
def test_fresh_exact_spelling_with_conflicting_types_is_neutral_only_in_source(value, kind):
    session = Session(SECRET, "actor", "root")
    first = session.token(value, kind)
    second = session.token(value, "ADR")
    masked = session.mask_known(value, local_markers=True)
    assert MARKER.fullmatch(masked)["kind"] == "DAT"
    assert session.restore(masked) == value
    suffix = " " + first + " " + second
    assert session.mask_known(value + suffix, local_markers=True) == masked + suffix
    with pytest.raises(ContextUnavailable, match="нескольким"):
        session.mask_known(value)
    with pytest.raises(ContextUnavailable):
        session.restore(masked[:-2] + "|gent]]")


def test_prepared_source_marker_does_not_authorize_a_type_for_an_ambiguous_form():
    session = Session(SECRET, "actor", "root")
    person = session.token("Вершина", "PERSON")
    session.token("Вершина", "ADDRESS")
    original = "Вершина " + person
    prepared = session.prepare(original)
    assert person not in prepared
    assert session.restore(prepared) == original
    masked = session.mask_known(prepared, local_markers=True)
    assert MARKER.fullmatch(masked.split()[0])["kind"] == "DAT"
    assert session.restore(masked) == original


@pytest.mark.parametrize("value,tag,number_type", [("1234", "jint", int), ("1234.5", "jfloat", float)])
def test_local_numeric_variants_resolve_only_their_owned_base_without_type_loss(value, tag, number_type):
    session = Session(SECRET, "actor", "root")
    typed = session.token(value, "INN_RU", json_type=tag)
    session.token(value, "ADDRESS")
    base = typed.replace("|" + tag, "")
    with pytest.raises(ContextUnavailable, match="нескольким"):
        session.mask_known(value, json_type=tag, local_markers=True)
    masked = session.mask_known(value + " " + typed, local_markers=True)
    assert masked == base + " " + typed
    assert session.restore(masked) == value + " " + value
    assert type(session.restore(typed, json_value=True)) is number_type
    assert session.mask_known(typed, local_markers=True) == typed


def test_ram_loss_with_full_original_history_exposes_reconstruction_gap():
    # A reproducible limitation, not a recovery acceptance claim. The available
    # history is complete and unchanged; the new detector can miss this value.
    full_portal_history = [{"role": "user", "content": 'Подготовь договор с ООО "Ромашка".'},
                           {"role": "assistant", "content": "Уточните реквизиты."}]
    original = 'ООО "Ромашка"'
    before = Session(SECRET, "actor", "root")
    old_marker = before.token(original, "ORGANIZATION")
    after = Session(SECRET, "actor", "root")
    assert after.prepare(full_portal_history[0]["content"]) == full_portal_history[0]["content"]
    with pytest.raises(ContextUnavailable):
        after.restore(old_marker)
    # Stable HMAC can validate a supplied exact value, but it cannot discover
    # this value from the ciphertext/marker without a trustworthy source binding.
    assert after.token(original, "ORGANIZATION") == old_marker
    assert after.restore(old_marker) == original


@pytest.mark.parametrize("loss", ["restart", "ttl", "eviction"])
def test_checkpoint_recovers_exact_mapping_and_raw_case_call_after_cache_loss(loss):
    async def run():
        now = [0]
        cache = ContextCache(SECRET, ttl=10, max_contexts=1, clock=lambda: now[0])
        first, _ = cache.acquire("actor", "root")
        company = 'ООО "Ромашка"'
        org = first.token(company, "ORG")
        person = first.token("Иван", "PER")
        first.token("Ивана", "PER")
        variant = person[:-2] + "|gent]]"
        # The actual morphology leaf's rendered output, as in the existing
        # ambiguity witness. Recovery must retain it instead of inflecting again.
        first.values[variant], first.kinds[variant] = "Ивана", "PER"
        producer = {"call_id": "dispatch-1", "model": "test", "chat_id": "root", "message_id": "answer"}
        raw = '{\n  "query": "' + variant + '", "company": "' + org + '", "role": "покупатель"\n}'
        served = json.dumps({"query": "Ивана", "company": company, "role": "покупатель"}, ensure_ascii=False)
        first.record_call(producer, "call-1", "research", raw, served)
        first.bind_url("https://example.org/" + org, "https://example.org/company")
        checkpoint = first.checkpoint(producer)
        assert company not in checkpoint and "Ивана" not in checkpoint
        cache.release("actor", "root", first)
        if loss == "restart":
            cache = ContextCache(SECRET)
        elif loss == "ttl":
            now[0] = 11
        else:
            other, _ = cache.acquire("actor", "another-root")
            cache.release("actor", "another-root", other)
        resumed, fresh = cache.acquire("actor", "root")
        assert fresh and resumed.values == {}
        sources = resumed.import_checkpoint(checkpoint, producer)
        # The prepared payload has no original first user message. The new
        # detector can return no entities. Historic public mappings remain
        # readable and do not classify the fresh literal without new evidence.
        prepared = [{"role": "assistant", "tool_calls": [{"id": "call-1", "function": {"name": "research", "arguments": served}}]},
                    {"role": "tool", "tool_call_id": "call-1", "content": "ready"},
                    {"role": "user", "content": "Продолжи с " + company}]
        assert resumed.mask_known(prepared[-1]["content"]) == prepared[-1]["content"]
        assert not resumed.known_recognizers([company])
        assert resumed.restore(org) == company
        assert resumed.restore(variant) == "Ивана"
        assert resumed.replay_arguments("call-1", "research", served, sources=sources) == raw
        assert resumed.urls == {"https://example.org/" + org: "https://example.org/company"}
        assert resumed.replay_arguments("call-1", "research", served, sources=set()) is None
        for name, arguments in (("foreign", served), ("research", '{"query":"changed"}')):
            with pytest.raises(ContextUnavailable):
                resumed.replay_arguments("call-1", name, arguments, sources=sources)
        cache.release("actor", "root", resumed)
    asyncio.run(run())


def test_checkpoint_authentication_actor_root_producer_and_conflicts():
    producer = {"call_id": "dispatch", "model": "test", "chat_id": "root", "message_id": "answer"}
    source = Session(SECRET, "actor", "root")
    marker = source.token('ООО "Ромашка"', "ORG")
    checkpoint = source.checkpoint(producer)
    for session, token, bound in (
        (Session(SECRET, "other", "root"), checkpoint, producer),
        (Session(SECRET, "actor", "other"), checkpoint, producer),
        (Session(SECRET, "actor", "root"), checkpoint[:-8] + "mutated!", producer),
        (Session(SECRET, "actor", "root"), checkpoint, {**producer, "message_id": "foreign"}),
    ):
        with pytest.raises(ContextUnavailable):
            session.import_checkpoint(token, bound)
        assert session.values == {}
    conflicting = Session(SECRET, "actor", "root")
    conflicting.values[marker], conflicting.kinds[marker] = "wrong", "ORG"
    with pytest.raises(ContextUnavailable, match="конфликт"):
        conflicting.import_checkpoint(checkpoint, producer)
    forged = json.loads(source._fernet().decrypt(checkpoint[3:].encode()))
    forged["values"][marker] = "A different exact value"
    mutated = "v2:" + source._fernet().encrypt(json.dumps(forged).encode()).decode()
    assert mutated != checkpoint
    with pytest.raises(ContextUnavailable):
        Session(SECRET, "actor", "root").import_checkpoint(mutated, producer)


def test_checkpoint_raw_replay_uses_the_same_context_budget_and_never_guesses():
    async def run():
        producer = {"call_id": "dispatch", "model": "test", "chat_id": "root", "message_id": "answer"}
        source = Session(SECRET, "actor", "root")
        marker = source.token("Иван", "PER")
        raw = json.dumps({"query": marker})
        served = json.dumps({"query": "Иван"})
        source.record_call(producer, "call", "research", raw, served)
        with pytest.raises(ContextUnavailable, match="исходное"):
            source.record_call(producer, "unsafe", "research", served, served)
        # Same served value may have two authenticated raw sources. Guessing
        # one would corrupt signed/provider history, even within the same actor.
        source.record_call({**producer, "call_id": "other-dispatch"}, "call", "research", "  " + raw, served)
        with pytest.raises(ContextUnavailable, match="неоднозначны"):
            source.replay_arguments("call", "research", served)
        cold = Session(SECRET, "actor", "root")
        owned = cold.import_checkpoint(source.checkpoint(producer), producer)
        other_producer = {**producer, "call_id": "other-dispatch"}
        owned.update(cold.import_checkpoint(source.checkpoint(other_producer), other_producer))
        with pytest.raises(ContextUnavailable, match="неоднозначны"):
            cold.replay_arguments("call", "research", served, sources=owned)
        limited = ContextCache(SECRET, max_context_bytes=1200)
        target, _ = limited.acquire("actor", "root")
        before = target.size
        with pytest.raises(ContextUnavailable, match="лимит"):
            target.import_checkpoint(source.checkpoint(producer), producer)
        assert target.size == before and target.values == {} and target.raw_calls == {}
        limited.release("actor", "root", target)
    asyncio.run(run())


def test_cold_opaque_origin_requires_protected_input_and_exact_model_and_verified_source():
    producer = {"call_id": "dispatch", "model": "test", "chat_id": "root", "message_id": "answer"}
    source = Session(SECRET, "actor", "root")
    with pytest.raises(ContextUnavailable):
        source.record_opaque(["a" * 64], producer, "test", "responses", None)
    assert source.opaque_protocol == {}
    source.record_opaque(["a" * 64], producer, "test", "responses", "b" * 64)
    resumed = Session(SECRET, "actor", "root")
    owned = resumed.import_checkpoint(source.checkpoint(producer), producer)
    resumed.admit_opaque(["a" * 64], "test", "responses", owned)
    for bindings, model, api, proof in ((["a" * 64], "test", "responses", set()),
            (["c" * 64], "test", "responses", owned), (["a" * 64], "foreign", "responses", owned),
            (["a" * 64], "test", "chat", owned)):
        with pytest.raises(ContextUnavailable, match="источника"):
            resumed.admit_opaque(bindings, model, api, proof)


def test_complete_snapshot_retains_all_active_calls_opaque_and_exact_values_after_ram_loss():
    source = Session(SECRET, "actor", "root")
    originals, producers, served, raw, checkpoints = [], [], [], [], []
    legacy_bytes = 0
    for turn in range(64):
        producer = {"call_id": f"dispatch-{turn}", "model": "model-a" if turn < 32 else "model-b",
            "chat_id": "root", "message_id": f"answer-{turn}"}
        fields = {f"document_field_{index}": f"Fictional document {turn} field {index}: " + "x" * 768
            for index in range(4)}
        markers = {key: source.token(value, "ORG") for key, value in fields.items()}
        exact_raw = json.dumps(markers, ensure_ascii=False, indent=2)
        exact_served = json.dumps(fields, ensure_ascii=False)
        source.record_call(producer, f"tool-{turn}", "research", exact_raw, exact_served)
        source.record_opaque([hashlib.sha256(str(turn).encode()).hexdigest()], producer,
            producer["model"], "responses", "a" * 64)
        source.bind_url("https://example.org/" + next(iter(markers.values())), f"https://example.org/document/{turn}")
        originals.append(fields)
        producers.append(producer)
        raw.append(exact_raw)
        served.append(exact_served)
        checkpoints.append(source.checkpoint(producer))
        legacy_bytes += len(legacy_checkpoint(source, producer))
    # This is synthetic fixture arithmetic, not a live model acceptance claim.
    # The old repeated snapshots cross the unchanged 6 MiB bundle cap; one
    # complete snapshot has ample space without dropping any model history.
    assert legacy_bytes > 6 * 1024 * 1024
    assert len(checkpoints[-1]) < 1024 * 1024
    assert len(checkpoints[-1]) < 2.5 * len(checkpoints[31])
    cold = Session(SECRET, "actor", "root")
    sources = cold.import_checkpoint(checkpoints[-1], producers[-1])
    assert cold.values == source.values and cold.urls == source.urls
    assert cold.raw_calls == source.raw_calls and cold.opaque_protocol == source.opaque_protocol
    for turn, producer in enumerate(producers):
        assert cold.replay_arguments(f"tool-{turn}", "research", served[turn], sources=sources) == raw[turn]
        binding = hashlib.sha256(str(turn).encode()).hexdigest()
        cold.admit_opaque([binding], producer["model"], "responses", sources)
        with pytest.raises(ContextUnavailable):
            cold.admit_opaque([binding], "foreign-model", "responses", sources)
    # A stale snapshot cannot replay a later call even when RAM contains it.
    stale = Session(SECRET, "actor", "root")
    stale_sources = stale.import_checkpoint(checkpoints[0], producers[0])
    assert stale.replay_arguments("tool-63", "research", served[-1], sources=stale_sources) is None


def test_known_literals_use_only_the_projected_inventory():
    session = Session(SECRET, "actor", "root")
    account = session.token("123456789", "ACC")
    person = session.token("Synthetic private name", "PER")
    text = "123456789 / Synthetic private name"
    assert session.mask_known(text) == account + " / " + person

    assert session.known_recognizers([text], inventory={person}) == [{
        "supported_entity": "PER", "supported_language": "ru", "deny_list": ["Synthetic private name"],
    }]
    assert session.known_recognizers([text], inventory=set()) == []
    assert session.mask_known(text, inventory={person}) == "123456789 / " + person
    assert session.mask_known(text, inventory=set()) == text
    assert session.mask_known(text, inventory={account}) == account + " / Synthetic private name"
    assert session.mask_known(text) == account + " / " + person
    assert session.restore(account + " / " + person) == text


def test_complete_snapshot_projects_active_sources_and_accepts_retained_legacy_state():
    source = Session(SECRET, "actor", "root")
    first = {"call_id": "old", "model": "test", "chat_id": "root", "message_id": "a"}
    marker = source.token("Active company", "ORG")
    raw, served = json.dumps({"query": marker}), '{"query":"Active company"}'
    source.record_call(first, "active-call", "research", raw, served)
    legacy = legacy_checkpoint(source, first)
    active_sources = source.import_checkpoint(legacy, first)
    sibling = {**first, "call_id": "sibling", "message_id": "sibling"}
    other_marker = source.token("Other branch company", "ORG")
    source.record_call(sibling, "sibling-call", "research", json.dumps({"query": other_marker}),
        '{"query":"Other branch company"}')
    source.record_opaque(["b" * 64], sibling, "test", "responses", "c" * 64)
    source.bind_url("https://example.org/" + other_marker, "https://example.org/sibling")
    current = {**first, "call_id": "current", "message_id": "current"}
    snapshot = source.checkpoint(current, inventory=[marker], sources=active_sources)
    cold = Session(SECRET, "actor", "root")
    restored = cold.import_checkpoint(snapshot, current)
    assert cold.values == {marker: "Active company"} and cold.urls == {}
    assert cold.replay_arguments("active-call", "research", served, sources=restored) == raw
    assert cold.replay_arguments("sibling-call", "research", '{"query":"Other branch company"}', sources=restored) is None
    assert cold.opaque_protocol == {}
    for malformed in (snapshot[3:], "v2:" + legacy):
        with pytest.raises(ContextUnavailable):
            Session(SECRET, "actor", "root").import_checkpoint(malformed, current if malformed == snapshot[3:] else first)


def test_exact_raw_call_binding_accepts_only_the_existing_responses_id_projection():
    source = Session(SECRET, "actor", "root")
    marker = source.token("Иван", "PER")
    producer = {"call_id": "dispatch", "model": "test", "chat_id": "root", "message_id": "answer"}
    identifier = "native-call" + "opaque-provider-signature" * 8
    raw, served = json.dumps({"query": marker}, indent=2), json.dumps({"query": "Иван"})
    source.record_call(producer, identifier, "research", raw, served)
    projected = hashlib.sha256(identifier.encode()).hexdigest()
    assert source.replay_arguments(projected, "research", served) is None
    assert source.replay_arguments(projected, "research", served, projected_ids=True) == raw
    assert next(iter(source.raw_calls.values()))["call_id"] == identifier


def test_saved_call_key_positions_do_not_authorize_values_or_nested_keys():
    producer = {"call_id": "dispatch", "model": "test", "chat_id": "root", "message_id": "answer"}
    source = Session(SECRET, "actor", "root")
    source.token("query", "ORG")  # prose recognition collides with a machine parameter
    person = source.token("Иванов", "PER")
    raw = json.dumps({"query": person})
    served = json.dumps({"query": "Иванов"})
    source.record_call(producer, "checked", "research", raw, served, key_positions={("query",)})
    cold = Session(SECRET, "actor", "root")
    owned = cold.import_checkpoint(source.checkpoint(producer), producer)
    assert cold.replay_arguments("checked", "research", served, sources=owned) == raw
    assert set(next(iter(cold.raw_calls.values()))) == {
        "producer", "call_id", "name", "raw_arguments", "served_arguments_sha256"}
    public = json.dumps({"query": "query"})
    assert source.record_call(producer, "public", "research", public, public, key_positions={("query",)}) == public
    for value in ({"query": "Иванов"}, {"meta": {"query": person}}, {"query": person, "Иванов": person}):
        with pytest.raises(ContextUnavailable, match="исходное"):
            source.record_call(producer, "unsafe", "research", json.dumps(value),
                               json.dumps(value), key_positions={("query",)})
    for actor, root in (("foreign", "root"), ("actor", "foreign")):
        with pytest.raises(ContextUnavailable):
            Session(SECRET, actor, root).import_checkpoint(source.checkpoint(producer), producer)


@pytest.mark.parametrize("original,value", [("set", "set"), ("body", "/body")])
def test_saved_call_office_value_collision_remains_denied(original, value):
    session = Session(SECRET, "actor", "root")
    session.token(original, "DAT")
    producer = {"call_id": "dispatch", "model": "test", "chat_id": "root", "message_id": "answer"}
    raw = json.dumps({"commands": [{"command": value}]})
    with pytest.raises(ContextUnavailable, match="исходное"):
        session.record_call(producer, "call", "apply", raw, raw, key_positions={("commands",)})
    assert session.raw_calls == {}


def test_saved_call_finite_literals_are_exact_position_values_and_survive_checkpoint():
    session = Session(SECRET, "actor", "root")
    session.token("raw-set", "DAT")
    producer = {"call_id": "dispatch", "model": "test", "chat_id": "root", "message_id": "answer"}
    raw = json.dumps({"commands": [{"command": "raw-set"}]}, indent=2)
    literal = {("commands", 0, "command"): "raw-set"}
    session.record_call(producer, "call", "apply", raw, raw,
                        key_positions={("commands",), *literal}, literal_values=literal)
    resumed = Session(SECRET, "actor", "root")
    sources = resumed.import_checkpoint(session.checkpoint(producer), producer)
    assert resumed.replay_arguments("call", "apply", raw, sources=sources) == raw
    for value in ({"commands": [{"command": "raw-set", "xml": "raw-set"}]},
                  {"commands": [{"command": "raw-set", "path": "raw-set"}]},
                  {"commands": [{"command": "raw-set"}], "raw-set": "data"}):
        with pytest.raises(ContextUnavailable, match="исходное"):
            session.record_call(producer, "bad", "apply", json.dumps(value), json.dumps(value),
                                key_positions={("commands",), *literal}, literal_values=literal)
    assert len(session.raw_calls) == 1


def test_saved_call_literal_mismatch_or_marker_is_refused():
    session = Session(SECRET, "actor", "root")
    marker = session.token("raw-set", "ORG")
    producer = {"call_id": "dispatch", "model": "test", "chat_id": "root", "message_id": "answer"}
    for value, expected in (("raw-set", "set"), (marker, marker)):
        raw = json.dumps({"commands": [{"command": value}]})
        with pytest.raises(ContextUnavailable, match="литерал"):
            session.record_call(producer, "bad", "apply", raw, raw,
                                literal_values={("commands", 0, "command"): expected})
    assert session.raw_calls == {}

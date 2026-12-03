"""Changed RAM/marker behavior, including an explicit unresolved loss repro."""

import asyncio
import json

import pytest

from anonymizer_context import ContextCache, ContextUnavailable, MARKER, Session, kind_for


SECRET = b"synthetic-context-secret-at-least-32bytes"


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


def test_known_values_survive_child_as_exact_native_detector_candidates():
    assert (kind_for("PHONE_RF"), kind_for("BANK_ACCOUNT_RF")) == ("TEL", "ACC")
    async def run():
        cache = ContextCache(SECRET)
        parent, _ = cache.acquire("actor", "root-chat")
        original = 'ООО "Ромашка"'
        marker = parent.token(original, "ORGANIZATION")
        child, fresh = cache.acquire("actor", "root-chat")
        assert not fresh and child is parent
        # Literal preparation grants no field-classification authority. The
        # detector receives exact candidates and retains its negative-field gate.
        assert child.prepare("Проверь " + original) == "Проверь " + original
        assert child.known_recognizers(["Проверь " + original]) == [{
            "supported_entity": "ORG", "supported_language": "ru", "deny_list": [original]}]
        assert child.restore(marker) == original
        cache.release("actor", "root-chat", child)
        assert parent.users == 1 and not parent.closed
        cache.release("actor", "root-chat", parent)
    asyncio.run(run())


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
    with pytest.raises(ContextUnavailable):
        session.restore(first.lower())
    with pytest.raises(ContextUnavailable):
        session.restore(first.replace(":", "_"))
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
    with pytest.raises(ContextUnavailable, match="нескольким"):
        session.mask_known("Ивана")
    assert session.mask_known(second + " " + variant) == second + " " + variant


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

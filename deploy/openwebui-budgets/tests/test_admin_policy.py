"""Exact proposal policy and native cap-only mutation boundary."""
from dataclasses import replace
from decimal import Decimal
import importlib.util
import json
from pathlib import Path
import sys
import unittest


HERE = Path(__file__).parents[1]


def load(name, filename):
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, HERE / filename)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


contract = load("employee_budget_admin_contract", "admin_contract.py")
policy = load("employee_budget_admin_policy", "admin_policy.py")
D = Decimal
USER = "11111111-1111-4111-8111-111111111111"
OTHER = "22222222-2222-4222-8222-222222222222"


def state():
    return contract.EmployeeBudget(USER, D("10"), D("1"), "30d", "2026-12-01T00:00:00Z", (
        contract.ModelBudget("a", "a" * 64, "private-alias-a", None, D(".4"), "30d", "2026-12-01T00:00:00Z", False),
        contract.ModelBudget("b", "b" * 64, "private-alias-b", None, D(".6"), "30d", "2026-12-01T00:00:00Z", False)))


def plan(before, budget="10"):
    return json.dumps({"schema": 2, "type": "employee_budget_plan", "changes": [{
        "user_id": before.user_id, "expected_revision": policy.revision(before),
        "budget_usd": budget}]})


def prepared(before, budget="10"):
    return policy.prepare_change(policy.parse_plan(plan(before, budget))[0], before)


class NativeClient:
    """External native owner double: only exposed writes may mutate its state."""
    def __init__(self, before, fail_at=None):
        self.state, self.writes, self.fail_at = before, [], fail_at

    async def read_employee(self, user_id, models):
        assert user_id == self.state.user_id
        assert set(models) == {m.model for m in self.state.models if m.allowed}
        return self.state

    def record(self, kind, target, cap):
        self.writes.append((kind, target, cap))
        if len(self.writes) == self.fail_at:
            raise contract.BudgetAdminError("native_unavailable")

    async def set_user_cap(self, user_id, cap):
        self.record("user", user_id, cap)
        self.state = replace(self.state, max_budget=cap)

    async def set_model_cap(self, key_hash, cap):
        self.record("model", key_hash, cap)
        self.state = replace(self.state, models=tuple(
            replace(m, max_budget=cap) if m.key_hash == key_hash else m for m in self.state.models))

    async def create_model_assignment(self, user_id, model):
        self.record("create", model, D(0))
        created = contract.ModelBudget(model, "c" * 64, "private-alias-new", D(0), D(0),
                                        "1mo", "2026-12-01T00:00:00Z", False)
        self.state = replace(self.state, models=tuple(created if m.model == model else m for m in self.state.models))
        return created


class PolicyTests(unittest.TestCase):
    def test_balance_plan_is_exact_bounded_signed_snapshot_without_actor_or_source_override(self):
        value = {"schema": 1, "type": "provider_balance_snapshot", "account_id": "gateway-main",
                 "expected_revision": "a" * 64, "amount": "-1.20", "currency": "USD",
                 "observed_at": "2026-11-11T10:00:00Z"}
        self.assertEqual(policy.parse_balance_plan(json.dumps(value)), value)
        self.assertEqual(policy.submission_kind(json.dumps(value)), "provider_balance_snapshot")
        for mutation in ({"amount": 1}, {"amount": "1e3"}, {"amount": "NaN"}, {"amount": "9" * 33},
                         {"currency": "usd"}, {"account_id": "bad/account"}, {"expected_revision": "A" * 64},
                         {"observed_at": "2026-11-11T10:00:00"}, {"actor": USER}, {"source": "api"}):
            with self.subTest(mutation=mutation), self.assertRaises(contract.BudgetAdminError):
                policy.parse_balance_plan(json.dumps(value | mutation))
        with self.assertRaisesRegex(contract.BudgetAdminError, "duplicate_json_field"):
            policy.parse_balance_plan(json.dumps(value).replace('"schema": 1', '"schema": 1, "schema": 1'))

    def test_missing_assignment_explicitly_unready_without_native_spend_or_period(self):
        before = state()
        pending = contract.ModelBudget("new", None, None, None, None, None, None, None, pending=True)
        expanded = replace(before, models=(*before.models, pending))
        public = policy.public_employee({"user_id": USER, "name": "Ada", "email": "a@example.invalid"}, expanded)
        self.assertEqual(public["models"][-1], {"id": "new", "label": "new", "pending": True,
            "spend_usd": None, "budget_duration": None, "budget_reset_at": None, "blocked": None,
            "allowed": True, "ready": False, "code": "missing_assignment", "period_known": False})
        self.assertTrue(public["needs_preparation"])
        self.assertFalse(public["ready"])
        self.assertEqual((public["budget_usd"], public["spend_usd"], public["remaining_usd"]), ("10", "1", "9"))
        self.assertNotEqual(policy.revision(before), policy.revision(expanded))
        with self.assertRaisesRegex(contract.BudgetAdminError, "invalid_pending_assignment"):
            policy.public_employee({"user_id": USER}, replace(expanded, models=(replace(pending, spend=D(0)),)))

    def test_revoked_last_model_keeps_history_and_common_remaining(self):
        before = state()
        removed = replace(before, max_budget=D(20), spend=D(12), models=(
            replace(before.models[0], allowed=False, spend=D(12)), replace(before.models[1], allowed=False, spend=D(0))))
        public = policy.public_employee({"user_id": USER, "name": "Ada", "email": "a@example.invalid"}, removed)
        self.assertEqual((public["models"][0]["spend_usd"], public["remaining_usd"]), ("12", "8"))
        self.assertFalse(public["models"][0]["allowed"])
        self.assertEqual(public["models"][0]["code"], "access_revoked")
        self.assertFalse(public["ready"])
        self.assertEqual(public["code"], "no_allowed_models")
        self.assertFalse(public["needs_preparation"])
        self.assertNotEqual(policy.revision(removed), policy.revision(before))

    def test_archived_missing_reset_date_preserves_counters_but_does_not_pass_write_guard(self):
        original = state()
        archived = replace(original.models[0], allowed=False, spend=D("12"), budget_reset_at=None)
        observed = replace(original, max_budget=D("20"), spend=D("12"),
                           models=(archived, original.models[1]))
        identity = {"user_id": USER, "name": "Ada", "email": "ada@example.invalid"}
        public = policy.public_employee(identity, observed)
        self.assertEqual((public["budget_usd"], public["spend_usd"], public["remaining_usd"]),
                         ("20", "12", "8"))
        model = public["models"][0]
        self.assertEqual(model["spend_usd"], "12")
        self.assertIsNone(model["budget_reset_at"])
        self.assertFalse(model["period_known"])
        self.assertFalse(model["ready"])
        self.assertTrue(public["models"][1]["period_known"])
        self.assertTrue(public["ready"])
        with self.assertRaisesRegex(contract.BudgetAdminError, "unsupported_budget_period"):
            prepared(observed)
        preparation = policy.AssignmentPreparation(USER, policy.revision(observed))
        with self.assertRaisesRegex(contract.BudgetAdminError, "unsupported_budget_period"):
            policy.prepare_assignments(preparation, observed)
        with self.assertRaisesRegex(contract.BudgetAdminError, "unsupported_budget_period"):
            policy.public_employee(identity, replace(observed, models=(replace(archived, allowed=True),)))

    def test_preparation_only_selects_missing_allowed_assignments_and_native_acl_gap(self):
        before = state()
        pending = contract.ModelBudget("new", None, None, None, None, None, None, None, pending=True)
        legacy = replace(before.models[0], model="legacy", max_budget=D(0))
        revoked = replace(before.models[0], allowed=False)
        gap = replace(before.models[1], native_allowed=False)
        before = replace(before, models=(legacy, revoked, gap, pending))
        payload = {"schema": 2, "type": "employee_budget_prepare", "changes": [
            {"user_id": USER, "expected_revision": policy.revision(before)}]}
        change = policy.parse_preparation(json.dumps(payload))[0]
        self.assertEqual(policy.prepare_assignments(change, before), ("b", "new"))
        with self.assertRaisesRegex(contract.BudgetAdminError, "stale_snapshot"):
            policy.prepare_assignments(change, replace(before, max_budget=D(20)))
        with self.assertRaises(contract.BudgetAdminError):
            policy.parse_preparation(json.dumps(payload | {"schema": 1}))

    def test_presence_projection_maps_only_true_to_unknown_without_changing_native_values(self):
        before = state()
        identity = {'user_id': USER, 'name': 'Ada', 'email': 'ada@example.invalid', 'models': ('a', 'b')}
        original = policy.public_employee(identity, before)
        observations = {'a': {'unknown_confirmed': True, 'as_of': '2026-11-08T10:00:00+00:00'},
                        'b': {'unknown_confirmed': False, 'as_of': '2026-11-08T10:00:01+00:00'}}
        public = policy.public_employee(identity, before, unknown_presence=observations)
        self.assertEqual(public['expense_status'], 'unknown')
        self.assertEqual(public['expense_as_of'], observations['a']['as_of'])
        self.assertEqual([m['expense_status'] for m in public['models']], ['unknown', 'unavailable'])
        self.assertEqual({k: v for k, v in public.items() if not k.startswith('expense_') and k != 'models'},
                         {k: v for k, v in original.items() if k != 'models'})
        for new, old in zip(public['models'], original['models']):
            self.assertEqual({k: v for k, v in new.items() if not k.startswith('expense_')}, old)
        self.assertNotIn('known_subtotal_usd', public)
        for private in ('a'*64, 'private-alias', 'unknown_confirmed', 'scanned_rows', 'pagination_complete'):
            self.assertNotIn(private, json.dumps(public))
        self.assertEqual(policy.public_employee(identity, before, unknown_presence=None), original)

    def test_presence_missing_false_or_bad_primitive_is_unavailable_never_known_zero(self):
        identity = {'user_id': USER, 'name': 'Ada', 'email': 'ada@example.invalid', 'models': ('a', 'b')}
        for values in ({}, {'a': {'unknown_confirmed': False, 'as_of': 'source-time'}},
                       {'a': {'unknown_confirmed': 1, 'as_of': 'source-time'}},
                       {'a': {'unknown_confirmed': True, 'as_of': None}},
                       {'a': {'unknown_confirmed': True, 'as_of': 'source-time', 'raw': 'not allowed'}}):
            with self.subTest(values=values):
                public = policy.public_employee(identity, state(), unknown_presence=values)
                self.assertEqual(public['expense_status'], 'unavailable')
                self.assertEqual([m['expense_status'] for m in public['models']], ['unavailable', 'unavailable'])
                self.assertEqual(public['spend_usd'], '1')
                self.assertEqual(public['remaining_usd'], '9')

    def test_presence_extra_model_or_mismatched_allowed_set_cannot_enter_projection(self):
        identity = {'user_id': USER, 'name': 'Ada', 'email': 'ada@example.invalid', 'models': ('a', 'b')}
        with self.assertRaisesRegex(contract.BudgetAdminError, 'invalid_expense_observations'):
            policy.public_employee(identity, state(), unknown_presence={'foreign': {'unknown_confirmed': True, 'as_of': 'x'}})
        for models in (('a',), ('a', 'b', 'foreign'), ('a', 'a')):
            with self.subTest(models=models), self.assertRaisesRegex(contract.BudgetAdminError, 'invalid_models'):
                policy.public_employee(identity | {'models': models}, state(), unknown_presence={})

    def test_exact_scalar_cap_and_hard_zero(self):
        self.assertEqual(prepared(state(), "0.3").budget_usd, D(".3"))
        self.assertEqual(prepared(state(), "40").budget_usd, D(40))
        self.assertEqual(prepared(state(), "0").budget_usd, D(0))

    def test_unsafe_precision_is_rejected_without_rounding(self):
        for value in ("10.000000000000000001", "99999999999999999999999999999999"):
            with self.subTest(value=value), self.assertRaisesRegex(contract.BudgetAdminError, "unsupported_amount_precision"):
                prepared(state(), value)

    def test_strict_json_amounts_and_stale_share_plans(self):
        for value in (True, 10, "1e2", "NaN", "-1", " 10", "١٠"):
            with self.subTest(value=value), self.assertRaises(contract.BudgetAdminError):
                policy.parse_plan(plan(state(), value))
        data = json.loads(plan(state()))
        with self.assertRaisesRegex(contract.BudgetAdminError, "invalid_plan"):
            policy.parse_plan(json.dumps(data | {"schema": 1}))
        data["changes"][0]["shares"] = {"a": "50", "b": "50"}
        with self.assertRaisesRegex(contract.BudgetAdminError, "invalid_plan"):
            policy.parse_plan(json.dumps(data))
        with self.assertRaisesRegex(contract.BudgetAdminError, "duplicate_json_field"):
            policy.parse_plan(plan(state()).replace('"schema": 2', '"schema": 2, "schema": 2'))
        data = json.loads(plan(state()))
        data["changes"].append(data["changes"][0])
        with self.assertRaisesRegex(contract.BudgetAdminError, "invalid_employee"):
            policy.parse_plan(json.dumps(data))

    def test_revision_binds_configuration_but_allows_spend_progress(self):
        before = state()
        spent = replace(before, spend=D("2"), models=(replace(before.models[0], spend=D("1.4")), before.models[1]))
        self.assertEqual(policy.revision(before), policy.revision(spent))
        for changed in (replace(before, max_budget=D("11")), replace(before, budget_reset_at="2027-01-01"),
                        replace(before, models=(replace(before.models[0], blocked=True), before.models[1])),
                        replace(before, models=(replace(before.models[0], key_hash="c" * 64), before.models[1]))):
            self.assertNotEqual(policy.revision(before), policy.revision(changed))
            with self.assertRaisesRegex(contract.BudgetAdminError, "stale_snapshot"):
                policy.prepare_change(policy.parse_plan(plan(before))[0], changed)

    def test_foreign_identity_models_and_period_fail_closed(self):
        before = state()
        change = policy.parse_plan(plan(before))[0]
        with self.assertRaisesRegex(contract.BudgetAdminError, "invalid_employee"):
            policy.prepare_change(change, replace(before, user_id=OTHER))
        with self.assertRaisesRegex(contract.BudgetAdminError, "invalid_models"):
            prepared(replace(before, models=(before.models[0], before.models[0])))
        with self.assertRaisesRegex(contract.BudgetAdminError, "unsupported_budget_period"):
            prepared(replace(before, budget_duration="7d"))

    def test_public_projection_hides_management_ids_and_unknown_is_not_zero(self):
        before = state()
        identity = {"user_id": USER, "name": "Ada", "email": "ada@example.invalid"}
        row = policy.public_employee(identity, before)
        text = json.dumps(row)
        self.assertNotIn("private-alias", text)
        self.assertNotIn("a" * 64, text)
        self.assertEqual([m["spend_usd"] for m in row["models"]], ["0.4", "0.6"])
        self.assertTrue(row["ready"])
        for model in row["models"]:
            self.assertFalse({"cap_usd", "remaining_usd", "share_percent"} & model.keys())
        unknown = policy.public_employee(identity, replace(before, max_budget=None))
        self.assertIsNone(unknown["budget_usd"])
        self.assertIsNone(unknown["remaining_usd"])
        self.assertFalse(unknown["ready"])

    def test_public_projection_preserves_native_block_tristate_and_revision(self):
        identity = {"user_id": USER, "name": "Ada", "email": "ada@example.invalid"}
        before = state()
        revisions = set()
        for blocked in (True, False, None):
            observed = replace(before, models=(before.models[1], replace(before.models[0], blocked=blocked)))
            row = policy.public_employee(identity, observed)
            self.assertEqual([model["id"] for model in row["models"]], ["a", "b"])
            self.assertIs(row["models"][0]["blocked"], blocked)
            self.assertIs(row["models"][0]["ready"], blocked is not True)
            self.assertEqual(row["models"][0]["code"], "assignment_blocked" if blocked is True else None)
            self.assertIs(row["models"][1]["blocked"], False)
            self.assertEqual(row["revision"], policy.revision(observed))
            revisions.add(row["revision"])
            self.assertEqual([model["spend_usd"] for model in row["models"]], ["0.4", "0.6"])
        self.assertEqual(len(revisions), 3)
        self.assertIs(before.models[0].blocked, False)

    def test_public_projection_keeps_native_periods_and_scalar_remaining(self):
        before = state()
        identity = {"user_id": USER, "name": "Ada", "email": "ada@example.invalid"}
        for cap, spend, expected in ((D("0"), D("0"), "0"), (D("1"), D("2"), "-1"),
                                     (None, D("2"), None)):
            with self.subTest(cap=cap, spend=spend):
                model = replace(before.models[0], max_budget=cap, spend=spend,
                                budget_duration="30d", budget_reset_at="2027-02-03T04:05:06Z")
                observed = replace(before, max_budget=cap, spend=spend, models=(model,))
                row = policy.public_employee(identity, observed)
                self.assertEqual((row["budget_duration"], row["budget_reset_at"]),
                                 (observed.budget_duration, observed.budget_reset_at))
                self.assertEqual(row["remaining_usd"], expected)
                self.assertEqual((row["models"][0]["budget_duration"], row["models"][0]["budget_reset_at"]),
                                 (model.budget_duration, model.budget_reset_at))
                self.assertNotIn("remaining_usd", row["models"][0])

    def test_display_filters_cannot_introduce_business_operations(self):
        with self.assertRaisesRegex(contract.BudgetAdminError, "invalid_view"):
            policy.parse_view('{"max_budget":"100"}')
        rows = [{"user_id": USER, "name": "Ada", "budget_usd": "10", "remaining_usd": "2"},
                {"user_id": OTHER, "name": "Bob", "budget_usd": "10", "remaining_usd": "9"}]
        result = policy.filter_view(rows, policy.parse_view('{"remaining_below_percent":"30","sort_by":"remaining"}'))
        self.assertEqual(result, [rows[0]])
        self.assertEqual(rows[1]["remaining_usd"], "9")

    def test_confirmation_treats_directory_names_and_labels_as_plain_text(self):
        identity = {"user_id": USER, "name": '<span style="display:none">**Ada**',
                    "email": "[hide](https://example.invalid)", "model_labels": {"a": "`**model**`"}}
        text = policy.confirmation_text((prepared(state(), "20"),), {USER: identity})
        self.assertNotIn("<span", text)
        self.assertIn("&lt;span", text)
        self.assertIn(r"\*\*Ada\*\*", text)
        self.assertIn(r"\[hide\]\(https://example\.invalid\)", text)
        self.assertIn("10 → 20", text)
        self.assertNotIn("model", text)


class BootstrapPolicyTests(unittest.TestCase):
    labels = {"a": "Model A", "b": "Model B"}

    def template_plan(self):
        return {"schema": 2, "type": "employee_budget_template",
                "expected_revision": policy.template_revision(None, self.labels),
                "budget_usd": "40", "budget_duration": "1mo"}

    def test_template_is_exact_config_and_does_not_encode_personal_state(self):
        value = policy.parse_template_plan(json.dumps(self.template_plan()), None, self.labels)
        self.assertEqual(value, {"budget_usd": "40", "budget_duration": "1mo"})
        public = policy.template_public(value, self.labels)
        self.assertEqual(public["budget_usd"], "40")
        self.assertNotIn("shares", public)
        self.assertNotEqual(public["revision"], policy.template_revision(None, self.labels))

    def test_template_scalar_is_independent_of_catalog_and_revision_binds_catalog(self):
        template = policy.parse_template_plan(json.dumps(self.template_plan()), None, self.labels)
        expanded = policy.template_value(template, {**self.labels, "new": "New"})
        self.assertEqual(expanded, template)
        self.assertEqual(policy.template_value(template, {}), template)
        self.assertNotEqual(policy.template_revision(template, self.labels),
                            policy.template_revision(template, {**self.labels, "new": "New"}))
        with self.assertRaisesRegex(contract.BudgetAdminError, "invalid_template"):
            policy.template_value(template | {"shares": {"a": "100"}}, self.labels)

    def test_template_rejects_stale_unknown_models_precision_and_mixed_operations(self):
        for update in ({"expected_revision": "0" * 64}, {"shares": {"a": "100"}},
                       {"budget_usd": 40}, {"budget_duration": "30d"}, {"changes": []},
                       {"budget_usd": "0.123456789012345678901"}):
            with self.subTest(update=update), self.assertRaises(contract.BudgetAdminError):
                policy.parse_template_plan(json.dumps(self.template_plan() | update), None, self.labels)
        with self.assertRaisesRegex(contract.BudgetAdminError, "duplicate_json_field"):
            policy.parse_template_plan('{"type":"employee_budget_template","type":"employee_budget_plan"}', None, self.labels)

    def test_absent_revision_binds_employee_allowed_models_and_template(self):
        rev = policy.absence_revision(USER, ("a", "b"), policy.template_revision(None, self.labels))
        value = {"schema": 2, "type": "employee_budget_initialize", "changes": [{
            "user_id": USER, "expected_revision": rev, "budget_usd": "40"}]}
        change = policy.parse_initialization(json.dumps(value))[0]
        absent = contract.EmployeeBudgetInspection(USER, ("a", "b"), "absent")
        identity = {"user_id": USER, "models": ("a", "b")}
        self.assertEqual(policy.prepare_initialization(change, absent, identity, None, self.labels),
                         ("a", "b"))
        for observation in (replace(absent, kind="incomplete"), replace(absent, kind="conflict"),
                            replace(absent, kind="ready", employee_budget=state())):
            with self.assertRaisesRegex(contract.BudgetAdminError, "employee_not_absent"):
                policy.prepare_initialization(change, observation, identity, None, self.labels)
        template = policy.parse_template_plan(json.dumps(self.template_plan()), None, self.labels)
        with self.assertRaisesRegex(contract.BudgetAdminError, "stale_snapshot"):
            policy.prepare_initialization(change, absent, identity, template, self.labels)
        with self.assertRaisesRegex(contract.BudgetAdminError, "stale_snapshot"):
            policy.prepare_initialization(change, absent, identity | {"models": ("a",)}, None, self.labels)

    def test_pending_suggestion_applies_to_any_allowed_set_without_claiming_spend(self):
        template = policy.parse_template_plan(json.dumps(self.template_plan()), None, self.labels)
        for models in (("a",), (), ("a", "b")):
            identity = {"user_id": USER, "name": "Ada", "email": "a@example.invalid", "models": models}
            absent = contract.EmployeeBudgetInspection(USER, models, "absent")
            public = policy.public_pending(identity, absent, template, self.labels)
            self.assertEqual(public["suggested_budget_usd"], "40")
            self.assertNotIn("suggested_shares", public)
            self.assertNotIn("spend_usd", public)
            change = policy.parse_initialization(json.dumps({"schema": 2, "type": "employee_budget_initialize",
                "changes": [{"user_id": USER, "expected_revision": public["revision"], "budget_usd": "40"}]}))[0]
            self.assertEqual(policy.prepare_initialization(change, absent, identity, template, self.labels), models)

    def test_old_initialize_plan_rejected(self):
        for schema, extra in ((1, {}), (2, {"shares": {"a": "100"}})):
            plan = {"schema": schema, "type": "employee_budget_initialize", "changes": [{
                "user_id": USER, "expected_revision": "a" * 64, "budget_usd": "20", **extra}]}
            with self.assertRaisesRegex(contract.BudgetAdminError, "invalid_plan"):
                policy.parse_initialization(json.dumps(plan))

class MutationTests(unittest.IsolatedAsyncioTestCase):
    async def test_cap_only_write_never_creates_pending_model(self):
        previous = state()
        pending = contract.ModelBudget("new", None, None, None, None, None, None, None, pending=True)
        before = replace(previous, models=(*previous.models, pending))
        client = NativeClient(before)
        after = await policy.apply_prepared(client, prepared(before, "20"))
        self.assertEqual(client.writes, [("user", USER, D(20))])
        self.assertEqual(after, replace(before, max_budget=D(20)))

    async def test_unchanged_cap_no_write_even_with_missing_model(self):
        before = replace(state(), models=(*state().models,
            contract.ModelBudget("new", None, None, None, None, None, None, None, pending=True)))
        client = NativeClient(before)
        self.assertEqual(await policy.apply_prepared(client, prepared(before)), before)
        self.assertEqual(client.writes, [])

    async def test_cap_change_preserves_each_native_block_state(self):
        for blocked in (True, False, None):
            with self.subTest(blocked=blocked):
                original = state()
                before = replace(original, models=(replace(original.models[0], blocked=blocked), original.models[1]))
                client = NativeClient(before)
                after = await policy.apply_prepared(client, prepared(before, "20"))
                self.assertIs(after.models[0].blocked, blocked)
                self.assertEqual([model.blocked for model in after.models], [model.blocked for model in before.models])
                self.assertEqual(after.spend, before.spend)
                self.assertEqual(after.budget_reset_at, before.budget_reset_at)

    async def test_lower_and_raise_total_preserves_actual_spend_and_history(self):
        before = replace(state(), max_budget=D(20), spend=D(12), models=(
            replace(state().models[0], spend=D(12), allowed=False), replace(state().models[1], spend=D(0))))
        client = NativeClient(before)
        lower = await policy.apply_prepared(client, prepared(before, "10"))
        self.assertEqual(lower, replace(before, max_budget=D(10)))
        after = await policy.apply_prepared(client, prepared(lower, "15"))
        self.assertEqual(after, replace(before, max_budget=D(15)))
        self.assertEqual(client.writes, [("user", USER, D(10)), ("user", USER, D(15))])

    async def test_hard_zero_common_cap_only(self):
        before = state()
        client = NativeClient(before)
        after = await policy.apply_prepared(client, prepared(before, "0"))
        self.assertEqual(client.writes, [("user", USER, D(0))])
        self.assertEqual(after.models, before.models)

    async def test_stale_native_state_prevents_every_write(self):
        before = state()
        client = NativeClient(replace(before, max_budget=D("20")))
        with self.assertRaisesRegex(contract.BudgetAdminError, "stale_snapshot"):
            await policy.apply_prepared(client, prepared(before))
        self.assertEqual(client.writes, [])

    async def test_lost_native_response_no_rollback_or_retry(self):
        before = state()
        class LostResponse(NativeClient):
            async def set_user_cap(self, user_id, cap):
                await super().set_user_cap(user_id, cap)
                raise contract.BudgetAdminError("native_transport")
        client = LostResponse(before)
        with self.assertRaisesRegex(contract.BudgetAdminError, "native_transport"):
            await policy.apply_prepared(client, prepared(before, "20"))
        self.assertEqual(client.writes, [("user", USER, D(20))])
        self.assertEqual(client.state, replace(before, max_budget=D(20)))

    async def test_nonzero_native_readback_cannot_confirm_zero(self):
        before = state()
        class WrongReadback(NativeClient):
            async def set_user_cap(self, user_id, cap):
                await super().set_user_cap(user_id, D(".0000000001") if cap == 0 else cap)
        client = WrongReadback(before)
        with self.assertRaisesRegex(contract.BudgetAdminError, "write_unconfirmed"):
            await policy.apply_prepared(client, prepared(before, "0"))

if __name__ == "__main__":
    unittest.main()

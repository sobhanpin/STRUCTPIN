"""S4 tests: date-enforced pinning (G-06), one in-force rule (G-07), factory-only design
contexts (G-05), and edition-declared methods (G-12).

All data is synthetic and labelled "[تست]". No engineering provision, method vocabulary, or
legal rule is asserted; method names are synthetic tokens.
"""

import dataclasses
import unittest

import codes_fixtures as fx
from structpin.codes import (
    CodeRegistry, LifecycleStatus, ParameterRecord, ProjectCodePolicy, RegistryError,
    edition_sha256,
)
from structpin.codes.records import edition_identity_dict
from structpin.codes.states import VerificationStatus
from structpin.codes.registry import _normalise_methods
from structpin.design.steel.interfaces import DesignContext, NotVerified

METHOD_A = "[تست] روش الف"
METHOD_B = "[تست] روش ب"


def _reg(effective_from="2030-03-01", until="", methods=(METHOD_A, METHOD_B), issued="2030-02-01"):
    reg = CodeRegistry()
    reg.add_family("s4.code", "IR", "[تست]", "[تست]")
    reg.add_edition("s4.code", "s4.code.ed1", "[تست] ویرایش", "edition", issued_date=issued,
                    effective_from=effective_from, effective_until=until, source=fx.OFFICIAL,
                    is_test_data=False, methods=methods)
    reg.add_parameter("s4.code", "s4.code.ed1", ParameterRecord("s4.v", "[تست] بند", 1.0, "-"))
    fx.activate(reg, "s4.code", "s4.code.ed1")
    return reg


def _pinned(basis="2030-06-01", **kwargs):
    reg = _reg(**kwargs)
    policy = ProjectCodePolicy("S4P", basis)
    fx.pin(policy, reg, "s4.code", "s4.code.ed1", actor="u")
    return reg, policy


class PinDateEnforcementTest(unittest.TestCase):
    """G-06: pin() requires the edition to be in force on date_basis."""

    def test_basis_equal_to_effective_from_is_accepted(self):
        reg = _reg(effective_from="2030-03-01")
        fx.pin(ProjectCodePolicy("S4P", "2030-03-01"), reg, "s4.code", "s4.code.ed1", actor="u")

    def test_basis_one_day_before_effective_from_is_refused(self):
        reg = _reg(effective_from="2030-03-01")
        with self.assertRaises(RegistryError):
            fx.pin(ProjectCodePolicy("S4P", "2030-02-28"), reg, "s4.code", "s4.code.ed1", actor="u")

    def test_basis_one_day_before_effective_until_is_accepted(self):
        reg = _reg(until="2031-01-01")
        fx.pin(ProjectCodePolicy("S4P", "2030-12-31"), reg, "s4.code", "s4.code.ed1", actor="u")

    def test_basis_equal_to_effective_until_is_refused(self):
        reg = _reg(until="2031-01-01")
        with self.assertRaises(RegistryError):
            fx.pin(ProjectCodePolicy("S4P", "2031-01-01"), reg, "s4.code", "s4.code.ed1", actor="u")

    def test_basis_after_effective_until_is_refused(self):
        reg = _reg(until="2031-01-01")
        with self.assertRaises(RegistryError):
            fx.pin(ProjectCodePolicy("S4P", "2031-06-01"), reg, "s4.code", "s4.code.ed1", actor="u")

    def test_invalid_basis_is_refused_at_pin(self):
        for bad in ("", "2030/06/01", "2030-13-01", "2030-02-30", 20300601, None):
            with self.subTest(basis=repr(bad)):
                reg = _reg()
                with self.assertRaises(RegistryError):
                    fx.pin(ProjectCodePolicy("S4P", bad), reg, "s4.code", "s4.code.ed1", actor="u")

    def test_pin_records_the_basis_it_was_validated_against(self):
        _, policy = _pinned(basis="2030-06-01")
        self.assertEqual(policy.pin_bases, {"s4.code": "2030-06-01"})

    def test_changing_basis_within_the_window_still_requires_repin(self):
        reg, policy = _pinned(basis="2030-06-01")
        policy.date_basis = "2030-07-01"
        problems = policy.verify_pins(reg)
        self.assertTrue(any("باید دوباره pin شود" in p for p in problems), problems)

    def test_changing_basis_outside_the_window_is_flagged_as_not_in_force(self):
        reg, policy = _pinned(basis="2030-06-01", until="2031-01-01")
        policy.date_basis = "2031-06-01"
        problems = policy.verify_pins(reg)
        self.assertTrue(any("لازم‌الاجرا نیست" in p for p in problems), problems)

    def test_snapshot_refuses_after_basis_change(self):
        reg, policy = _pinned(basis="2030-06-01")
        policy.date_basis = "2030-07-01"
        with self.assertRaises(RegistryError):
            policy.authoritative_snapshot(reg)
        with self.assertRaises(RegistryError):
            policy.snapshot(reg, engine_version="x")

    def test_repinning_under_the_new_basis_restores_validity(self):
        reg, policy = _pinned(basis="2030-06-01")
        policy.date_basis = "2030-07-01"
        fx.pin(policy, reg, "s4.code", "s4.code.ed1", actor="u")
        self.assertEqual(policy.verify_pins(reg), [])
        self.assertEqual(policy.pin_bases["s4.code"], "2030-07-01")
        policy.authoritative_snapshot(reg)

    def test_snapshot_in_force_flag_agrees_with_the_pin_rule(self):
        import json
        reg, policy = _pinned(basis="2030-06-01")
        window = json.loads(policy.authoritative_snapshot(reg).pin_windows[0])
        self.assertTrue(window["in_force_on_basis"])


class SingleInForceRuleTest(unittest.TestCase):
    """G-07: pin, pin verification, design contexts and snapshots share one rule."""

    DATES = ("2030-02-28", "2030-03-01", "2030-12-31", "2031-01-01", "2031-06-01")

    def test_is_in_force_matches_effective_on_at_every_boundary(self):
        reg = _reg(until="2031-01-01")
        for d in self.DATES:
            with self.subTest(date=d):
                via_list = any(e.edition_id == "s4.code.ed1" for e in reg.effective_on("s4.code", d))
                self.assertEqual(reg.is_in_force("s4.code", "s4.code.ed1", d), via_list)

    def test_pin_succeeds_exactly_when_is_in_force_holds(self):
        for d in self.DATES:
            with self.subTest(date=d):
                reg = _reg(until="2031-01-01")
                expected = reg.is_in_force("s4.code", "s4.code.ed1", d)
                policy = ProjectCodePolicy("S4P", d)
                if expected:
                    fx.pin(policy, reg, "s4.code", "s4.code.ed1", actor="u")
                else:
                    with self.assertRaises(RegistryError):
                        fx.pin(policy, reg, "s4.code", "s4.code.ed1", actor="u")

    def test_verify_pins_agrees_with_is_in_force(self):
        for d in self.DATES:
            with self.subTest(date=d):
                reg, policy = _pinned(basis="2030-06-01", until="2031-01-01")
                policy.date_basis = d
                policy.pin_bases["s4.code"] = d       # isolate the in-force check from the re-pin check
                problems = policy.code_pin_problems(reg, "s4.code")
                in_force = reg.is_in_force("s4.code", "s4.code.ed1", d)
                self.assertEqual(any("لازم‌الاجرا نیست" in p for p in problems), not in_force, problems)

    def test_snapshot_window_flag_agrees_with_is_in_force(self):
        import json
        reg, policy = _pinned(basis="2030-06-01", until="2031-01-01")
        window = json.loads(policy.authoritative_snapshot(reg).pin_windows[0])
        self.assertEqual(window["in_force_on_basis"],
                         reg.is_in_force("s4.code", "s4.code.ed1", "2030-06-01"))

    def test_unknown_edition_is_not_in_force(self):
        reg = _reg()
        self.assertFalse(reg.is_in_force("s4.code", "s4.code.nope", "2030-06-01"))

    def test_malformed_date_is_refused_by_the_rule(self):
        with self.assertRaises(RegistryError):
            _reg().is_in_force("s4.code", "s4.code.ed1", "2030/06/01")


class DesignContextFactoryTest(unittest.TestCase):
    """G-05: DesignContext is constructed only by from_project."""

    def test_direct_construction_is_refused(self):
        with self.assertRaises(TypeError):
            DesignContext("s4.code", "s4.code.ed1", METHOD_A, "0" * 64, "1" * 64)

    def test_replace_cannot_forge_a_context(self):
        reg, policy = _pinned()
        ctx = DesignContext.from_project(policy, reg, "s4.code", METHOD_A)
        with self.assertRaises(TypeError):
            dataclasses.replace(ctx, method=METHOD_B)
        with self.assertRaises(TypeError):
            dataclasses.replace(ctx, edition_id="s4.code.other")

    def test_context_requires_a_pin(self):
        reg = _reg()
        with self.assertRaises(NotVerified):
            DesignContext.from_project(ProjectCodePolicy("S4P", "2030-06-01"), reg, "s4.code", METHOD_A)

    def test_context_refused_when_pin_hashes_changed(self):
        reg, policy = _pinned()
        reg.update_edition("s4.code", "s4.code.ed1", actor="u", reason="[تست]", label="[تست] دیگر")
        with self.assertRaises(NotVerified):
            DesignContext.from_project(policy, reg, "s4.code", METHOD_A)

    def test_context_refused_when_basis_is_outside_the_window(self):
        reg, policy = _pinned(until="2031-01-01")
        policy.date_basis = "2031-06-01"
        with self.assertRaises(NotVerified):
            DesignContext.from_project(policy, reg, "s4.code", METHOD_A)

    def test_context_records_identity_basis_and_hashes(self):
        reg, policy = _pinned()
        ctx = DesignContext.from_project(policy, reg, "s4.code", METHOD_A)
        ed = reg.get_edition("s4.code", "s4.code.ed1")
        self.assertEqual(ctx.edition_sha256, edition_sha256(ed))
        self.assertEqual(ctx.date_basis, "2030-06-01")
        self.assertEqual(ctx.data_sha256, ed.data_sha256)
        self.assertEqual(ctx.source_sha256, fx.HASH_SRC)
        self.assertIs(ctx.require_verified(reg), ed)

    def test_context_is_frozen(self):
        reg, policy = _pinned()
        ctx = DesignContext.from_project(policy, reg, "s4.code", METHOD_A)
        with self.assertRaises(dataclasses.FrozenInstanceError):
            ctx.method = METHOD_B

    def test_old_context_dies_after_metadata_change_even_after_reverification(self):
        reg, policy = _pinned()
        old = DesignContext.from_project(policy, reg, "s4.code", METHOD_A)
        reg.update_edition("s4.code", "s4.code.ed1", actor="u", reason="[تست]", label="[تست] دیگر")
        with self.assertRaises(NotVerified):
            old.require_verified(reg)
        fx.authoritative_verify(reg, "s4.code", "s4.code.ed1", actor="t")
        self.assertEqual(reg.get_edition("s4.code", "s4.code.ed1").verification, VerificationStatus.VERIFIED)
        with self.assertRaises(NotVerified):
            old.require_verified(reg)               # هویت ویرایش تغییر کرده؛ زمینهٔ قدیمی مرده است

    def test_require_verified_refuses_data_change(self):
        reg, policy = _pinned()
        ctx = DesignContext.from_project(policy, reg, "s4.code", METHOD_A)
        reg.add_parameter("s4.code", "s4.code.ed1", ParameterRecord("s4.w", "[تست] بند", 2.0, "-"))
        with self.assertRaises(NotVerified):
            ctx.require_verified(reg)


class MethodDeclarationTest(unittest.TestCase):
    """G-12: an edition declares the methods it permits; undeclared methods are refused."""

    def test_editions_without_methods_declare_none(self):
        reg = _reg(methods=())
        self.assertEqual(reg.get_edition("s4.code", "s4.code.ed1").methods, ())

    def test_undeclared_method_is_refused(self):
        reg, policy = _pinned(methods=(METHOD_A,))
        with self.assertRaises(NotVerified):
            DesignContext.from_project(policy, reg, "s4.code", METHOD_B)

    def test_empty_declaration_refuses_every_method(self):
        reg, policy = _pinned(methods=())
        for method in (METHOD_A, METHOD_B):
            with self.subTest(method=method):
                with self.assertRaises(NotVerified):
                    DesignContext.from_project(policy, reg, "s4.code", method)

    def test_declared_method_is_accepted(self):
        reg, policy = _pinned(methods=(METHOD_A,))
        self.assertEqual(DesignContext.from_project(policy, reg, "s4.code", METHOD_A).method, METHOD_A)

    def test_non_string_or_empty_method_is_refused(self):
        reg, policy = _pinned()
        for bad in (5, "", None):
            with self.subTest(method=repr(bad)):
                with self.assertRaises(NotVerified):
                    DesignContext.from_project(policy, reg, "s4.code", bad)

    def test_declared_methods_are_strictly_validated(self):
        for bad in ("LRFD", ["ok", ""], ["  "], ["a", "a"], [5], ("x", None)):
            with self.subTest(methods=repr(bad)):
                with self.assertRaises(RegistryError):
                    _normalise_methods(bad)
        self.assertEqual(_normalise_methods([METHOD_A, METHOD_B]), (METHOD_A, METHOD_B))

    def test_declaration_is_part_of_the_edition_identity(self):
        a = _reg(methods=(METHOD_A,))
        b = _reg(methods=(METHOD_B,))
        self.assertNotEqual(edition_sha256(a.get_edition("s4.code", "s4.code.ed1")),
                            edition_sha256(b.get_edition("s4.code", "s4.code.ed1")))

    def test_editions_without_declaration_keep_their_identity_shape(self):
        ed = _reg(methods=()).get_edition("s4.code", "s4.code.ed1")
        self.assertNotIn("methods", edition_identity_dict(ed))

    def test_methods_cannot_be_changed_through_update(self):
        reg = _reg()
        with self.assertRaises(RegistryError):
            reg.update_edition("s4.code", "s4.code.ed1", actor="u", reason="[تست]", methods=(METHOD_B,))


if __name__ == "__main__":
    unittest.main()

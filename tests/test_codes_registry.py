"""آزمون‌های زیرساخت مدیریت آیین‌نامه‌ها (codes/).

داده‌های همهٔ این آزمون‌ها ساختگی و با is_test_data علامت‌دار است؛ هیچ ضریب یا مقدار آیین‌نامه‌ای
در این آزمون‌ها وجود ندارد. هدف اعتبارسنجی قواعد ساختاری است، نه صحت محتوای آیین‌نامه.
"""

import dataclasses
import unittest

from structpin.codes import (
    CodeRegistry,
    LifecycleStatus,
    VerificationStatus,
    InvalidTransition,
    NotVerified,
    SourceRef,
    ParameterRecord,
    ProjectCodePolicy,
    compare_snapshots,
)
from structpin.codes.registry import RegistryError

import codes_fixtures as fx
HASH_SRC = fx.HASH_SRC
OFFICIAL = fx.OFFICIAL
LEAD = SourceRef(authority="خبرگزاری", title="خبر", authority_kind="lead", file_sha256=HASH_SRC)


def _param(pid="t.value", value=1.0, test=True):
    # مقدار ساختگی؛ فقط برای آزمون مکانیزم، نه داده آیین‌نامه
    return ParameterRecord(param_id=pid, clause_ref="[تست] بند ۱", value=value, unit="-",
                           is_test_data=test)


def _registry_with_edition(test=True, with_param=True, dates=True):
    """ویرایش و پارامترها هم‌وضعیت آزمایشی‌اند؛ ترکیب مخلوط در این آزمون‌ها نیست."""
    reg = CodeRegistry()
    reg.add_family("t.code", "IR", "[تست] خانوادهٔ آزمایشی", "[تست] نهاد")
    reg.add_edition(
        "t.code", "t.code.ed1", "[تست] ویرایش ۱", "edition",
        issued_date="2030-02-01" if dates else "", effective_from="2030-03-01" if dates else "",
        source=OFFICIAL, is_test_data=test,
    )
    if with_param:
        reg.add_parameter("t.code", "t.code.ed1", _param(test=test))
    return reg


def _activate(reg, edition="t.code.ed1"):
    fx.activate(reg, "t.code", edition, actor="tester")




class RegistryStructureTest(unittest.TestCase):

    def test_duplicate_family_and_edition_rejected(self):
        reg = _registry_with_edition()
        with self.assertRaises(RegistryError):
            reg.add_family("t.code", "IR", "x", "y")
        with self.assertRaises(RegistryError):
            reg.add_edition("t.code", "t.code.ed1", "x", "edition")

    def test_amendment_requires_existing_parent(self):
        reg = _registry_with_edition()
        with self.assertRaises(RegistryError):
            reg.add_edition("t.code", "t.code.am1", "x", "amendment")
        with self.assertRaises(RegistryError):
            reg.add_edition("t.code", "t.code.am1", "x", "amendment", parent_id="t.code.missing")
        reg.add_edition("t.code", "t.code.am1", "اصلاحیه", "amendment", parent_id="t.code.ed1")

    def test_invalid_kind_and_reversed_dates_rejected(self):
        reg = _registry_with_edition()
        with self.assertRaises(RegistryError):
            reg.add_edition("t.code", "t.code.x", "x", "magic")
        with self.assertRaises(RegistryError):
            reg.add_edition("t.code", "t.code.y", "y", "edition",
                            effective_from="2031-01-01", effective_until="2030-01-01")
        with self.assertRaises(ValueError):
            reg.add_edition("t.code", "t.code.z", "z", "edition", issued_date="1405/01/01")


class LifecycleTest(unittest.TestCase):

    def test_effective_requires_verification_first(self):
        reg = _registry_with_edition()
        reg.transition_lifecycle("t.code", "t.code.ed1", LifecycleStatus.PUBLISHED, actor="t")
        reg.transition_lifecycle("t.code", "t.code.ed1", LifecycleStatus.ISSUED, actor="t")
        with self.assertRaises(InvalidTransition):
            reg.transition_lifecycle("t.code", "t.code.ed1", LifecycleStatus.EFFECTIVE, actor="t")

    def test_real_unverified_edition_cannot_become_effective(self):
        """ویرایش واقعی اما تأییدنشده: فعال‌سازی باید رد شود (مستقل از گیت داده آزمایشی)."""
        reg = _registry_with_edition(test=False)
        reg.transition_lifecycle("t.code", "t.code.ed1", LifecycleStatus.PUBLISHED, actor="t")
        reg.transition_lifecycle("t.code", "t.code.ed1", LifecycleStatus.ISSUED, actor="t")
        with self.assertRaises(InvalidTransition):
            reg.transition_lifecycle("t.code", "t.code.ed1", LifecycleStatus.EFFECTIVE, actor="t")
        self.assertEqual(reg.get_edition("t.code", "t.code.ed1").lifecycle, LifecycleStatus.ISSUED)

    def test_skipping_states_rejected(self):
        reg = _registry_with_edition()
        with self.assertRaises(InvalidTransition):
            reg.transition_lifecycle("t.code", "t.code.ed1", LifecycleStatus.EFFECTIVE, actor="t")

    def test_deprecated_is_terminal(self):
        reg = _registry_with_edition()
        reg.deprecate("t.code", "t.code.ed1", actor="t", reason="جایگزین شد")
        with self.assertRaises(InvalidTransition):
            reg.transition_lifecycle("t.code", "t.code.ed1", LifecycleStatus.PUBLISHED, actor="t")

    def test_effective_without_dates_rejected(self):
        reg = _registry_with_edition(test=False, dates=False)
        fx.authoritative_verify(reg, "t.code", "t.code.ed1", actor="t")
        reg.transition_lifecycle("t.code", "t.code.ed1", LifecycleStatus.PUBLISHED, actor="t")
        reg.transition_lifecycle("t.code", "t.code.ed1", LifecycleStatus.ISSUED, actor="t")
        with self.assertRaises(InvalidTransition):
            reg.transition_lifecycle("t.code", "t.code.ed1", LifecycleStatus.EFFECTIVE, actor="t")


class VerificationTest(unittest.TestCase):

    def test_lead_source_cannot_verify(self):
        reg = _registry_with_edition()
        with self.assertRaises(RegistryError):
            reg.verify("t.code", "t.code.ed1", source=LEAD, actor="t")

    def test_source_without_hash_cannot_verify(self):
        reg = _registry_with_edition()
        no_hash = SourceRef(authority="a", title="b", authority_kind="official")
        with self.assertRaises(RegistryError):
            reg.verify("t.code", "t.code.ed1", source=no_hash, actor="t")

    def test_edition_without_parameters_cannot_verify(self):
        reg = _registry_with_edition(with_param=False)
        with self.assertRaises(RegistryError):
            reg.verify("t.code", "t.code.ed1", source=OFFICIAL, actor="t")

    def test_test_data_can_never_be_verified(self):
        reg = _registry_with_edition(test=True)
        with self.assertRaises(RegistryError):
            reg.verify("t.code", "t.code.ed1", source=OFFICIAL, actor="t")

    def test_data_change_after_verification_resets_status(self):
        reg = _registry_with_edition(test=False)
        fx.authoritative_verify(reg, "t.code", "t.code.ed1", actor="t")
        self.assertEqual(reg.get_edition("t.code", "t.code.ed1").verification, VerificationStatus.VERIFIED)
        reg.add_parameter("t.code", "t.code.ed1", _param("t.other", 2.0, test=False))
        ed = reg.get_edition("t.code", "t.code.ed1")
        self.assertEqual(ed.verification, VerificationStatus.PENDING)
        self.assertTrue(all(p.verification == VerificationStatus.PENDING for p in ed.parameters.values()))
        self.assertTrue(any(e["event"] == "verification" and e.get("new") == "Pending" for e in reg.events()))

    def test_reject_moves_effective_to_deprecated(self):
        reg = _registry_with_edition(test=False)
        _activate(reg)
        reg.reject("t.code", "t.code.ed1", actor="t", reason="خطای کشف‌شده")
        ed = reg.get_edition("t.code", "t.code.ed1")
        self.assertEqual(ed.verification, VerificationStatus.REJECTED)
        self.assertEqual(ed.lifecycle, LifecycleStatus.DEPRECATED)


class ActivationAndParameterTest(unittest.TestCase):

    def test_real_edition_activates_and_is_listed_on_date(self):
        reg = _registry_with_edition(test=False)
        _activate(reg)
        self.assertTrue(reg.get_edition("t.code", "t.code.ed1").is_active_for_calculation())
        self.assertEqual([e.edition_id for e in reg.effective_on("t.code", "2030-06-01")], ["t.code.ed1"])
        self.assertEqual(reg.effective_on("t.code", "2030-01-01"), [])

    def test_test_data_edition_never_active_for_calculation(self):
        reg = _registry_with_edition(test=True)
        self.assertFalse(reg.get_edition("t.code", "t.code.ed1").is_active_for_calculation())
        self.assertEqual(reg.effective_on("t.code", "2030-06-01"), [])

    def test_parameter_value_refused_until_verified(self):
        reg = _registry_with_edition(test=False)
        param = reg.get_edition("t.code", "t.code.ed1").parameters["t.value"]
        with self.assertRaises(NotVerified):
            param.get_value()
        fx.authoritative_verify(reg, "t.code", "t.code.ed1", actor="t")
        self.assertEqual(param.get_value(), 1.0)

    def test_test_data_parameter_value_always_refused(self):
        reg = _registry_with_edition(test=True)
        reg.get_edition("t.code", "t.code.ed1").parameters["t.value"].verification = VerificationStatus.VERIFIED
        with self.assertRaises(NotVerified):
            reg.get_edition("t.code", "t.code.ed1").parameters["t.value"].get_value()

    def test_coexisting_editions_in_overlap_and_expiry(self):
        reg = CodeRegistry()
        reg.add_family("c.code", "IR", "x", "y")
        reg.add_edition("c.code", "c.code.old", "قدیم", "edition", issued_date="2020-01-01",
                        effective_from="2020-02-01", effective_until="2030-06-01",
                        source=dataclasses.replace(OFFICIAL, notification_date="2020-01-01"), is_test_data=False)
        reg.add_parameter("c.code", "c.code.old", _param("o.v", 1.0, test=False))
        reg.add_edition("c.code", "c.code.new", "جدید", "edition", issued_date="2029-01-01",
                        effective_from="2030-01-01", coexists_with=("c.code.old",),
                        source=dataclasses.replace(OFFICIAL, notification_date="2029-01-01"), is_test_data=False)
        reg.add_parameter("c.code", "c.code.new", _param("n.v", 2.0, test=False))
        for eid in ("c.code.old", "c.code.new"):
            fx.activate(reg, "c.code", eid, actor="t")
        overlap = [e.edition_id for e in reg.effective_on("c.code", "2030-03-01")]
        self.assertEqual(overlap, ["c.code.new", "c.code.old"])
        after = [e.edition_id for e in reg.effective_on("c.code", "2031-01-01")]
        self.assertEqual(after, ["c.code.new"])


class HistoryAndRollbackTest(unittest.TestCase):

    def test_checkpoint_and_rollback_restore_state_but_keep_history(self):
        reg = _registry_with_edition(test=False)
        reg.checkpoint("before")
        digest_before = reg.state_digest()
        _activate(reg)
        self.assertNotEqual(reg.state_digest(), digest_before)
        n_before_rollback = len(reg.events())
        reg.rollback("before", actor="t", reason="بازگشت آزمایشی")
        self.assertEqual(reg.state_digest(), digest_before)
        self.assertEqual(reg.get_edition("t.code", "t.code.ed1").lifecycle, LifecycleStatus.DRAFT)
        self.assertGreater(len(reg.events()), n_before_rollback)   # تاریخچه حذف نمی‌شود

    def test_events_are_sequential(self):
        reg = _registry_with_edition()
        seqs = [e["seq"] for e in reg.events()]
        self.assertEqual(seqs, list(range(1, len(seqs) + 1)))

    def test_missing_checkpoint_rejected(self):
        with self.assertRaises(RegistryError):
            CodeRegistry().rollback("nope", actor="t", reason="x")


class ProjectPolicyTest(unittest.TestCase):

    def _verified_registry(self):
        reg = CodeRegistry()
        reg.add_family("p.code", "IR", "x", "y")
        reg.add_edition("p.code", "p.code.ed1", "ed1", "edition", issued_date="2030-02-01",
                        effective_from="2030-03-01", source=OFFICIAL, is_test_data=False)
        reg.add_parameter("p.code", "p.code.ed1", _param("p.v", 1.0, test=False))
        _activate_generic(reg, "p.code", "p.code.ed1")
        reg.add_edition("p.code", "p.code.ed2", "ed2", "edition", issued_date="2031-02-01",
                        effective_from="2031-03-01", source=dataclasses.replace(OFFICIAL, notification_date="2031-02-01"), is_test_data=False)
        reg.add_parameter("p.code", "p.code.ed2", _param("p.v", 9.0, test=False))
        _activate_generic(reg, "p.code", "p.code.ed2")
        return reg

    def test_pin_requires_active_edition(self):
        reg = self._verified_registry()
        reg.add_edition("p.code", "p.code.ed3", "ed3", "edition", issued_date="2032-01-01",
                        effective_from="2032-02-01", source=dataclasses.replace(OFFICIAL, notification_date="2032-01-01"), is_test_data=False)
        reg.add_parameter("p.code", "p.code.ed3", _param("p.v", 5.0, test=False))
        fx.authoritative_verify(reg, "p.code", "p.code.ed3", actor="t")       # Verified ولی Effective نیست
        policy = ProjectCodePolicy("P1", "2030-06-01")
        with self.assertRaises(RegistryError):
            fx.pin(policy, reg, "p.code", "p.code.ed3", actor="u")
        fx.pin(policy, reg, "p.code", "p.code.ed1", actor="u")
        self.assertEqual(policy.pins["p.code"], "p.code.ed1")

    def test_silent_switch_refused(self):
        reg = self._verified_registry()
        policy = ProjectCodePolicy("P1", "2030-06-01")
        fx.pin(policy, reg, "p.code", "p.code.ed1", actor="u")
        with self.assertRaises(RegistryError):
            fx.pin(policy, reg, "p.code", "p.code.ed2", actor="u", user_confirmed=False)

    def test_snapshot_detects_data_change_and_comparison_reports_it(self):
        reg = self._verified_registry()
        policy = ProjectCodePolicy("P1", "2030-06-01")
        fx.pin(policy, reg, "p.code", "p.code.ed1", actor="u")
        old = policy.snapshot(reg, engine_version="1.0")
        new_same = policy.snapshot(reg, engine_version="1.0")
        self.assertEqual(compare_snapshots(old, new_same), [])
        reg.add_parameter("p.code", "p.code.ed1", _param("p.extra", 3.0, test=False))
        with self.assertRaises(RegistryError):
            policy.snapshot(reg, engine_version="1.0")          # داده تغییر کرده، snapshot ممنوع
        policy.date_basis = "2031-06-01"          # S4 (G-06): نسخهٔ جدید باید در تاریخ مبنای جدید لازم‌الاجرا باشد
        fx.pin(policy, reg, "p.code", "p.code.ed2", actor="u", user_confirmed=True)
        self.assertEqual(policy.verify_pins(reg), [])          # نسخهٔ جدید pin شده و سالم است
        changed = policy.snapshot(reg, engine_version="1.0")
        diffs = compare_snapshots(old, changed)
        self.assertTrue(any(d[0] == "pin:p.code" for d in diffs))


def _activate_generic(reg, code_id, edition):
    fx.activate(reg, code_id, edition, actor="t")




if __name__ == "__main__":
    unittest.main()

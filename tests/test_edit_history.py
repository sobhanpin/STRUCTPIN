"""تاریخچهٔ واگرد/بازگرد: منطق گام‌ها، و رفتار واقعی با مدل‌های SpaceProject (بدون Qt)."""

import unittest

from structpin.services.edit_history import EditHistory, HistoryError
from structpin.services.space_project import SpaceProject


def _state(name, definition_value, result=None):
    return {"definition": {"name": name, "v": definition_value}, "results": result or {}}


class HistoryStepTest(unittest.TestCase):

    def test_reset_then_record_creates_one_undo_step(self):
        h = EditHistory()
        h.reset(_state("a", 1))
        self.assertFalse(h.can_undo)
        self.assertTrue(h.record(_state("a", 2)))
        self.assertTrue(h.can_undo)
        self.assertEqual(h.depth, 1)

    def test_undo_returns_previous_state_and_enables_redo(self):
        h = EditHistory()
        h.reset(_state("a", 1))
        h.record(_state("a", 2))
        back = h.undo()
        self.assertEqual(back["definition"]["v"], 1)
        self.assertFalse(h.can_undo)
        self.assertTrue(h.can_redo)

    def test_redo_restores_the_undone_state(self):
        h = EditHistory()
        h.reset(_state("a", 1))
        h.record(_state("a", 2))
        h.undo()
        forward = h.redo()
        self.assertEqual(forward["definition"]["v"], 2)
        self.assertFalse(h.can_redo)

    def test_new_change_after_undo_clears_redo_branch(self):
        h = EditHistory()
        h.reset(_state("a", 1))
        h.record(_state("a", 2))
        h.undo()
        h.record(_state("a", 3))
        self.assertFalse(h.can_redo)
        with self.assertRaises(HistoryError):
            h.redo()

    def test_result_only_change_is_not_an_undo_step(self):
        h = EditHistory()
        h.reset(_state("a", 1, result={"DL": "missing"}))
        recorded = h.record(_state("a", 1, result={"DL": "verified"}))
        self.assertFalse(recorded)
        self.assertFalse(h.can_undo)

    def test_limit_discards_oldest_steps(self):
        h = EditHistory(limit=3)
        h.reset(_state("a", 0))
        for v in range(1, 6):
            h.record(_state("a", v))
        self.assertEqual(h.depth, 3)
        self.assertEqual(h.undo()["definition"]["v"], 4)

    def test_undo_and_redo_on_empty_history_are_refused(self):
        h = EditHistory()
        h.reset(_state("a", 1))
        with self.assertRaises(HistoryError):
            h.undo()
        with self.assertRaises(HistoryError):
            h.redo()

    def test_invalid_limit_is_refused(self):
        for bad in (0, -1, 2.5, True):
            with self.assertRaises(ValueError):
                EditHistory(limit=bad)


def _model():
    p = SpaceProject("hist")
    p.add_material("S", E=200e9, nu=0.3)
    p.add_section("SEC", A=0.01, Iy=1e-4, Iz=1e-4, J=2e-4)
    p.add_node("A", 0, 0, 0)
    p.add_node("B", 3, 0, 0)
    p.add_member("M1", "A", "B", material="S", section="SEC")
    p.set_restraint("A", ux=True, uy=True, uz=True, rx=True, ry=True, rz=True)
    p.add_load_case("LC")
    p.add_nodal_load("LC", "B", fz=-1000.0)
    return p


def _apply(history, project):
    """ادغام: تغییر پروژه سپس ثبت (همان کاری که پنجره در _changed می‌کند)."""
    history.record(project.to_dict())


class ProjectHistoryTest(unittest.TestCase):

    def test_undo_of_node_addition_restores_exact_definition(self):
        p = _model()
        h = EditHistory()
        h.reset(p.to_dict())
        before = p.digest()
        p.add_node("C", 5, 0, 0)
        _apply(h, p)
        p = SpaceProject.from_dict(h.undo())
        self.assertEqual(p.digest(), before)
        self.assertNotIn("C", p.nodes)

    def test_redo_after_undo_reproduces_the_changed_digest(self):
        p = _model()
        h = EditHistory()
        h.reset(p.to_dict())
        p.add_node("C", 5, 0, 0)
        _apply(h, p)
        after = p.digest()
        p = SpaceProject.from_dict(h.undo())
        p = SpaceProject.from_dict(h.redo())
        self.assertEqual(p.digest(), after)

    def test_undo_restores_the_verified_result_of_the_restored_model(self):
        p = _model()
        p.analyze()
        uz_before = p.verified_result("LC")["displacements"]["B"][2]
        h = EditHistory()
        h.reset(p.to_dict())
        p.move_node("B", 3.5, 0, 0)
        _apply(h, p)
        self.assertEqual(p.result_status("LC"), "stale")
        restored = SpaceProject.from_dict(h.undo())
        self.assertEqual(restored.result_status("LC"), "verified")
        self.assertAlmostEqual(restored.verified_result("LC")["displacements"]["B"][2], uz_before, delta=1e-15)
        self.assertLess(abs(uz_before), 1.0)      # guard: the value under test is a real, non-trivial displacement

    def test_analysis_run_after_edit_does_not_add_a_step_that_loses_results(self):
        p = _model()
        h = EditHistory()
        h.reset(p.to_dict())
        p.add_nodal_load("LC", "B", fz=-10.0)
        _apply(h, p)
        p.analyze()
        _apply(h, p)                      # result change only
        self.assertEqual(h.depth, 1)
        restored = SpaceProject.from_dict(h.undo())
        self.assertEqual(restored.result_status("LC"), "missing")

    def test_cascade_member_delete_is_undone_completely(self):
        p = _model()
        h = EditHistory()
        h.reset(p.to_dict())
        before = p.digest()
        p.remove_node("B", cascade=True)
        _apply(h, p)
        restored = SpaceProject.from_dict(h.undo())
        self.assertEqual(restored.digest(), before)
        self.assertIn("M1", restored.members)
        self.assertIn("LC", restored.cases)


if __name__ == "__main__":
    unittest.main()

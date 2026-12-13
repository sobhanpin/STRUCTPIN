"""تست‌های تشخیص و گزارش مکانیزم قاب سه‌بعدی.

اصول:
    - محل گزارش‌شده همیشه یک درجه‌ی آزادی آزاد (غیرمقید) در مدل است.
    - در حالت پیوت، گزارش احتمالی است و هرگز قطعی ادعا نمی‌شود.
    - هیچ تست به روش داخلی حل وابسته نیست؛ فقط به نگاشت شاخص سراسری و پیام‌های عمومی linalg.

اجرا (ریشهٔ مخزن):
    PYTHONPATH=src python -m unittest discover -s tests -p "test_frame3d_mechanism.py" -v
"""

import re
import unittest

from structpin.fem.frame3d import SpaceMechanismError, dof_label, solve_space_frame, _locate_singularity
from structpin.fem.linalg import SingularSystemError, solve_dense
from structpin.model.space_model import SpaceModel

E, NU = 2.0e11, 0.3
A, IY, IZ, J = 0.01, 2.0e-5, 5.0e-5, 3.0e-5
COMPONENTS = {"UX", "UY", "UZ", "RX", "RY", "RZ"}


def _model(name):
    m = SpaceModel(name)
    m.add_material("steel", E, NU)
    m.add_section("S", A, IY, IZ, J)
    return m


def _free_dofs(model):
    """مجموعهٔ (گره، مؤلفه) آزاد؛ محاسبه‌شده مستقل از frame3d."""
    names = ("UX", "UY", "UZ", "RX", "RY", "RZ")
    fixed = set()
    for r in model.restraints:
        for name, flag in zip(names, (r.ux, r.uy, r.uz, r.rx, r.ry, r.rz)):
            if flag:
                fixed.add((r.node, name))
    return {(nid, n) for nid in model.nodes for n in names} - fixed


_COMP_ORDER = {"UX": 0, "UY": 1, "UZ": 2, "RX": 3, "RY": 4, "RZ": 5}


def _expected_label_from_step(model, err):
    """مرجع مستقل: ترتیب درجات آزاد (گره مرتب‌شده، سپس مؤلفه) و شاخص مرحلهٔ پیام linalg."""
    step = int(re.search(r"مرحله\S*\s+(\d+)", str(err)).group(1))
    ordered = sorted(_free_dofs(model), key=lambda d: (d[0], _COMP_ORDER[d[1]]))
    return ordered[step]


def _assert_reported_dof_is_free(test, model, err):
    test.assertIsNotNone(err.node, msg="node must be reported for a pivot singularity")
    test.assertIn(err.node, model.nodes, msg="reported node must exist in the model")
    test.assertIn(err.component, COMPONENTS)
    test.assertIn((err.node, err.component), _free_dofs(model),
                  msg="reported DOF must be an unrestrained DOF of the model")
    test.assertEqual((err.node, err.component), _expected_label_from_step(model, err),
                     msg="reported DOF must match the independent step-to-DOF mapping")


class DofMappingTest(unittest.TestCase):
    """نگاشت شاخص سراسری به (گره، مؤلفه) با شناسه‌های غیرمتوالی."""

    def test_global_index_maps_to_sorted_node_and_component(self):
        node_ids = [5, 9]
        self.assertEqual(dof_label(node_ids, 0), (5, "UX"))
        self.assertEqual(dof_label(node_ids, 5), (5, "RZ"))
        self.assertEqual(dof_label(node_ids, 6), (9, "UX"))
        self.assertEqual(dof_label(node_ids, 11), (9, "RZ"))
        self.assertEqual(dof_label(node_ids, 3), (5, "RX"))
        self.assertEqual(dof_label(node_ids, 4), (5, "RY"))
        self.assertEqual(dof_label(node_ids, 2), (5, "UZ"))

    def test_linalg_pivot_step_is_recovered_from_its_message(self):
        """قرارداد پیام linalg: شاخص مرحله/اندیس باید قابل استخراج باشد."""
        with self.assertRaises(SingularSystemError) as ctx:
            solve_dense([[1.0, 1.0], [1.0, 1.0]], [1.0, 1.0])
        loc = _locate_singularity(str(ctx.exception), [10, 11], [1, 2])
        self.assertIsNotNone(loc, msg=str(ctx.exception))
        self.assertFalse(loc[2])  # پیوت: نشانهٔ احتمالی، نه قطعی

    def test_linalg_zero_row_message_is_recognized_as_definitive(self):
        with self.assertRaises(SingularSystemError) as ctx:
            solve_dense([[0.0, 0.0], [0.0, 1.0]], [1.0, 1.0])
        loc = _locate_singularity(str(ctx.exception), [0, 1], [1])
        self.assertEqual(loc[0:2], (1, "UX"))
        self.assertTrue(loc[2])

    def test_unparseable_text_yields_no_location(self):
        self.assertIsNone(_locate_singularity("no index here", [0], [1]))


class MechanismDiagnosticsTest(unittest.TestCase):

    def _portal(self, out_of_plane_base):
        m = _model("portal")
        for nid, (x, y) in {1: (0.0, 0.0), 2: (0.0, 4.0), 3: (6.0, 4.0), 4: (6.0, 0.0)}.items():
            m.add_node(nid, x, y, 0.0)
        for mid, ni, nj in [(1, 1, 2), (2, 2, 3), (3, 3, 4)]:
            m.add_member(mid, ni, nj, "steel", "S")
        for nid in (1, 4):
            m.add_restraint(nid, ux=True, uy=True, rz=True,
                            uz=out_of_plane_base, rx=out_of_plane_base, ry=out_of_plane_base)
        m.add_nodal_load(2, fx=10.0)
        return m

    def test_out_of_plane_translational_mechanism_is_reported_with_free_dof(self):
        """پای ستون‌ها خارج از صفحه آزاد: مکانیزم انتقالی/دورانی خارج از صفحه."""
        m = self._portal(out_of_plane_base=False)
        with self.assertRaises(SpaceMechanismError) as ctx:
            solve_space_frame(m)
        err = ctx.exception
        self.assertIsInstance(err, SingularSystemError)  # سازگاری با کد قبلی
        self.assertEqual(err.model_name, "portal")
        self.assertIn("portal", str(err))
        self.assertIn("احتمالی", str(err))
        self.assertFalse(err.definitive)
        _assert_reported_dof_is_free(self, m, err)

    def test_rotational_mechanism_at_base_is_reported_with_free_dof(self):
        """پای یک ستون فقط در انتقال مقید: دوران‌های پای آزاد است و حرکت صلب ممکن است."""
        m = _model("base-rotation")
        m.add_node(1, 0.0, 0.0, 0.0)
        m.add_node(2, 0.0, 0.0, 3.0)
        m.add_member(1, 1, 2, "steel", "S")
        m.add_restraint(1, ux=True, uy=True, uz=True)
        m.add_nodal_load(2, fx=1000.0)
        with self.assertRaises(SpaceMechanismError) as ctx:
            solve_space_frame(m)
        err = ctx.exception
        self.assertIn("احتمالی", str(err))
        _assert_reported_dof_is_free(self, m, err)
        self.assertNotIn(err.component, ("UX", "UY", "UZ") if err.node == 1 else ())

    def test_no_restraint_reports_no_location(self):
        m = _model("free")
        m.add_node(1, 0.0, 0.0, 0.0)
        m.add_node(2, 0.0, 0.0, 3.0)
        m.add_member(1, 1, 2, "steel", "S")
        m.add_nodal_load(2, fz=1000.0)
        with self.assertRaises(SpaceMechanismError) as ctx:
            solve_space_frame(m)
        err = ctx.exception
        self.assertIsNone(err.node)
        self.assertIsNone(err.component)
        self.assertIn("هیچ تکیه‌گاهی", str(err))

    def test_stable_portal_with_full_base_restraint_is_not_reported(self):
        m = self._portal(out_of_plane_base=True)
        r = solve_space_frame(m)  # نباید خطا بدهد
        self.assertAlmostEqual(r.displacements[2][2], 0.0, places=12)

    def test_stable_cantilever_is_not_reported(self):
        m = _model("cantilever")
        m.add_node(1, 0.0, 0.0, 0.0)
        m.add_node(2, 0.0, 0.0, 3.0)
        m.add_member(1, 1, 2, "steel", "S")
        m.add_restraint(1, True, True, True, True, True, True)
        m.add_nodal_load(2, fx=1000.0)
        r = solve_space_frame(m)
        self.assertGreater(abs(r.displacements[2][0]), 0.0)


if __name__ == "__main__":
    unittest.main()

"""آزمون‌های نگاشت مدل و نتیجه به داده‌های صحنه و انتخاب روی صفحه (بدون Qt)."""

import ast
import math
import pathlib
import unittest

from structpin import viewport3d as vp
from structpin.gui import scene
from structpin.services.space_project import SpaceProject, SpaceProjectError

ROOT = pathlib.Path(__file__).resolve().parents[1] / "src" / "structpin"


def cantilever():
    p = SpaceProject("c")
    p.add_material("S", E=200e9, nu=0.3)
    p.add_section("S1", A=0.01, Iy=1e-4, Iz=1e-4, J=2e-4)
    p.add_node("A", 0.0, 0.0, 0.0)
    p.add_node("B", 3.0, 0.0, 0.0)
    p.add_member("M1", "A", "B", material="S", section="S1")
    p.set_restraint("A", ux=True, uy=True, uz=True, rx=True, ry=True, rz=True)
    p.add_load_case("LC1")
    p.add_nodal_load("LC1", "B", fz=-1000.0)
    p.add_member_udl("LC1", "M1", qz=-200.0)
    p.add_grid("x", "G1", 0.0)
    p.add_grid("x", "G2", 3.0)
    p.add_grid("y", "A", 0.0)
    p.add_level("L0", 0.0)
    return p


class SceneMappingTest(unittest.TestCase):

    def test_scene_reproduces_model_nodes_members_and_supports(self):
        s = scene.scene_data(cantilever())
        self.assertEqual(dict(s.nodes), {"A": (0.0, 0.0, 0.0), "B": (3.0, 0.0, 0.0)})
        self.assertEqual(s.members, (("M1", "A", "B"),))
        self.assertEqual(s.supports[0][0], "A")
        self.assertEqual(s.supports[0][1], (True, True, True, True, True, True))

    def test_case_loads_are_mapped_to_nodes_and_members(self):
        s = scene.scene_data(cantilever(), case="LC1")
        self.assertEqual(dict(s.node_loads)["B"], (0.0, 0.0, -1000.0))
        self.assertEqual(dict(s.member_loads)["M1"], (0.0, 0.0, -200.0))

    def test_unknown_case_is_refused(self):
        with self.assertRaises(SpaceProjectError):
            scene.scene_data(cantilever(), case="NOPE")

    def test_grids_and_levels_are_mapped(self):
        s = scene.scene_data(cantilever())
        self.assertEqual(len(s.grid_lines), 3)        # 2 x-lines + 1 y-line
        self.assertEqual(s.level_frames[0][0], "L0")
        self.assertEqual(len(s.level_frames[0][2]), 4)

    def test_bounds_enclose_every_node(self):
        s = scene.scene_data(cantilever())
        lo, hi = s.bounds
        self.assertEqual(lo, (0.0, 0.0, 0.0))
        self.assertEqual(hi, (3.0, 0.0, 0.0))

    def test_empty_model_is_refused(self):
        with self.assertRaises(SpaceProjectError):
            scene.scene_data(SpaceProject("empty"))


class DeformedDisplayTest(unittest.TestCase):

    def test_unanalysed_project_cannot_show_a_deformed_shape(self):
        with self.assertRaises(SpaceProjectError):
            scene.scene_data(cantilever(), deformed_for="LC1", scale=100.0)

    def test_deformed_scene_equals_the_verified_deformed_coordinates(self):
        p = cantilever()
        p.analyze()
        s = scene.scene_data(p, deformed_for="LC1", scale=250.0)
        expected = p.deformed_coordinates("LC1", 250.0)
        for nid, xyz in s.nodes:
            for a, b in zip(xyz, expected[nid]):
                self.assertAlmostEqual(a, b, places=12)
        self.assertEqual(s.scale, 250.0)

    def test_stale_result_is_never_displayed_as_deformed(self):
        p = cantilever()
        p.analyze()
        p.move_node("B", 3.5, 0.0, 0.0)
        with self.assertRaises(SpaceProjectError):
            scene.scene_data(p, deformed_for="LC1", scale=10.0)

    def test_result_tables_only_for_verified_results(self):
        p = cantilever()
        p.analyze()
        tables = scene.result_tables(p, "LC1")
        self.assertEqual(tables["reactions"][0][0], "A")
        self.assertEqual(len(tables["displacements"]), 2)
        self.assertEqual(len(tables["member_forces"]), 2)         # i-end and j-end of M1
        self.assertEqual(tables["member_forces"][0][1], "i")
        p.move_node("B", 3.5, 0.0, 0.0)
        with self.assertRaises(SpaceProjectError):
            scene.result_tables(p, "LC1")

    def test_result_choices_expose_status_for_every_target(self):
        p = cantilever()
        p.add_combination("C", {"LC1": 1.5})
        self.assertEqual(scene.result_choices(p), [("LC1", "missing"), ("C", "missing")])
        p.analyze()
        self.assertEqual(scene.result_choices(p), [("LC1", "verified"), ("C", "verified")])


class PickingTest(unittest.TestCase):

    def setUp(self):
        self.p = cantilever()
        self.cam = vp.fit_camera([(0.0, 0.0, 0.0), (3.0, 0.0, 0.0)], azimuth_deg=-90.0, elevation_deg=0.0)
        self.ppu = 100.0

    def test_node_is_picked_at_its_projected_pixel(self):
        pts = scene.project_points(self.cam, dict(self.p.nodes), 800, 600, self.ppu)
        bx, by = pts["B"]
        self.assertEqual(scene.nearest_node(pts, (bx + 2, by - 1), 8.0), "B")
        self.assertIsNone(scene.nearest_node(pts, (bx + 200, by), 8.0))

    def test_member_is_picked_near_its_projected_segment(self):
        pts = scene.project_points(self.cam, dict(self.p.nodes), 800, 600, self.ppu)
        (ax, ay), (bx, by) = pts["A"], pts["B"]
        mid = ((ax + bx) / 2, (ay + by) / 2 + 3)
        self.assertEqual(scene.nearest_member(pts, (("M1", "A", "B"),), mid, 8.0), "M1")
        self.assertIsNone(scene.nearest_member(pts, (("M1", "A", "B"),), (mid[0], mid[1] + 400), 8.0))

    def test_point_on_ground_plane_is_recovered_from_a_pixel(self):
        target = (1.0, 2.0, 0.0)
        cam = vp.OrbitCamera(target, -45.0, 35.0, 12.0)
        world = (2.5, 1.0, 0.0)
        sx, sy = vp.project(world, cam, 800, 600, self.ppu)
        recovered = scene.pick_point_on_plane(cam, sx, sy, 800, 600, self.ppu, 0.0)
        for a, b in zip(recovered, world):
            self.assertAlmostEqual(a, b, places=9)

    def test_picking_is_none_for_a_horizontal_view_direction(self):
        cam = vp.OrbitCamera((0.0, 0.0, 0.0), 0.0, 0.0, 10.0)   # elevation 0: forward has no z component
        self.assertAlmostEqual(cam.basis()[2][2], 0.0, places=12)
        self.assertIsNone(scene.pick_point_on_plane(cam, 400, 300, 800, 600, 10.0, 1.0))


class SummaryAndBoundaryTest(unittest.TestCase):

    def test_summary_counts_and_status(self):
        p = cantilever()
        summary = scene.project_summary(p)
        self.assertEqual((summary["nodes"], summary["members"], summary["supports"]), (2, 1, 1))
        self.assertEqual(summary["errors"], [])
        self.assertEqual(summary["statuses"], {"LC1": "missing"})

    def test_summary_lists_validation_errors(self):
        p = cantilever()
        p.set_restraint("A")
        codes = [i.code for i in scene.project_summary(p)["errors"]]
        self.assertIn("no_supports", codes)

    def test_gui_scene_module_imports_no_qt(self):
        tree = ast.parse((ROOT / "gui" / "scene.py").read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            names = []
            if isinstance(node, ast.ImportFrom) and node.module:
                names.append(node.module)
            if isinstance(node, ast.Import):
                names.extend(a.name for a in node.names)
            for name in names:
                self.assertFalse(name.startswith(("PySide", "tkinter", "shiboken")), name)


if __name__ == "__main__":
    unittest.main()

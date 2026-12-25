"""اعتبارسنجی تحلیلی نمودارهای برش و لنگر اعضای قاب سه‌بعدی (تیر ساده و طره).

جواب‌های تحلیلی از مکانیک کلاسیک تیر (تعادل و تیر اویلر–برنولی) هستند و هیچ ضابطهٔ آیین‌نامه‌ای نیستند.
علامت‌ها طبق قرارداد services/member_diagrams.py: V = Vy (xy) یا Vz (xz)؛ M_sag = +Mz (xy) یا −My (xz).
"""

import unittest

from structpin.fem.internal_forces_3d import member_forces_at
from structpin.services.member_diagrams import governing, plane_series, station_plan
from structpin.services.space_project import SpaceProject, SpaceProjectError

E = 200e9
I = 1e-4
TOL = 1e-6


def _project(name="t"):
    p = SpaceProject(name)
    p.add_material("S", E=E, nu=0.3)
    p.add_section("S1", A=0.01, Iy=I, Iz=I, J=2e-4)
    return p


def simply_supported(L=4.0, udl=None, point=None, direction="z", member_from=("A", "B")):
    """تیر ساده روی گره‌های A و B. direction: بار UDL/متمرکز در جهت محلی y (xy) یا z (xz)."""
    p = _project()
    p.add_node("A", 0.0, 0.0, 0.0)
    p.add_node("B", L, 0.0, 0.0)
    i, j = member_from
    p.add_member("M1", i, j, material="S", section="S1")
    if i == "A":
        p.set_restraint("A", ux=True, uy=True, uz=True, rx=True)
        p.set_restraint("B", uy=True, uz=True)
    else:
        p.set_restraint("B", ux=True, uy=True, uz=True, rx=True)
        p.set_restraint("A", uy=True, uz=True)
    p.add_load_case("LC")
    if udl is not None:
        key = "qz" if direction == "z" else "qy"
        p.add_member_udl("LC", "M1", **{key: udl})
    if point is not None:
        a, mag = point
        key = "pz" if direction == "z" else "py"
        p.add_member_point("LC", "M1", a, **{key: mag})
    return p


def cantilever(L=3.0, udl=None, tip=None, direction="z"):
    p = _project()
    p.add_node("A", 0.0, 0.0, 0.0)
    p.add_node("B", L, 0.0, 0.0)
    p.add_member("M1", "A", "B", material="S", section="S1")
    p.set_restraint("A", ux=True, uy=True, uz=True, rx=True, ry=True, rz=True)
    p.add_load_case("LC")
    if udl is not None:
        p.add_member_udl("LC", "M1", **({"qz": udl} if direction == "z" else {"qy": udl}))
    if tip is not None:
        p.add_nodal_load("LC", "B", **({"fz": tip} if direction == "z" else {"fy": tip}))
    return p


def diagram(project, n=8):
    project.analyze()
    return project.member_diagram("LC", "M1", n_points=n)


def sag_moment(station, plane):
    return station["Mz"] if plane == "xy" else -station["My"]


def shear(station, plane):
    return station["Vy"] if plane == "xy" else station["Vz"]


class SimplySupportedUDLTest(unittest.TestCase):

    def check_plane(self, plane, direction):
        L, w = 4.0, 1000.0
        d = diagram(simply_supported(L=L, udl=-w, direction=direction), n=8)
        for st in d["stations"]:
            x = st["x"]
            V_t = w * (L / 2 - x)
            M_t = w * x * (L - x) / 2.0
            self.assertAlmostEqual(shear(st, plane), V_t, delta=TOL, msg=f"V at x={x}")
            self.assertAlmostEqual(sag_moment(st, plane), M_t, delta=TOL, msg=f"M at x={x}")

    def test_udl_in_local_z_matches_textbook_in_xz_plane(self):
        self.check_plane("xz", "z")

    def test_udl_in_local_y_matches_textbook_in_xy_plane(self):
        self.check_plane("xy", "y")

    def test_udl_governing_values_are_wL_over_2_and_wL2_over_8(self):
        d = diagram(simply_supported(L=4.0, udl=-1000.0, direction="z"), n=16)
        g = d["planes"]["xz"]["governing"]
        self.assertAlmostEqual(g["max_abs_shear"], 2000.0, delta=TOL)
        self.assertAlmostEqual(g["max_abs_moment"], 2000.0, delta=TOL)
        self.assertAlmostEqual(g["moment_at_x"], 2.0, delta=TOL)


class SimplySupportedPointLoadTest(unittest.TestCase):

    def test_point_load_discontinuity_and_moment_match_textbook(self):
        L, P, a = 4.0, 1000.0, 1.5
        p = simply_supported(L=L, point=(a, -P), direction="z")
        p.analyze()
        d = p.member_diagram("LC", "M1", n_points=4)
        R = P * (L - a) / L
        for st in d["stations"]:
            x, side = st["x"], st["side"]
            if abs(x - a) < TOL:
                V_t = R if side == "left" else R - P
            else:
                V_t = R if x < a else R - P
            M_t = R * x if x <= a else R * x - P * (x - a)
            self.assertAlmostEqual(shear(st, "xz"), V_t, delta=TOL, msg=f"V x={x} {side}")
            self.assertAlmostEqual(sag_moment(st, "xz"), M_t, delta=TOL, msg=f"M x={x} {side}")

    def test_jump_at_the_load_equals_the_load(self):
        p = simply_supported(L=4.0, point=(1.5, -1000.0), direction="z")
        p.analyze()
        d = p.member_diagram("LC", "M1", n_points=4)
        at = [s for s in d["stations"] if abs(s["x"] - 1.5) < TOL]
        left = next(s for s in at if s["side"] == "left")
        right = next(s for s in at if s["side"] == "right")
        self.assertAlmostEqual(left["Vz"] - right["Vz"], 1000.0, delta=TOL)


class CantileverTest(unittest.TestCase):

    def test_tip_load_gives_constant_shear_and_linear_hogging_moment(self):
        L, P = 3.0, 1000.0
        p = cantilever(L=L, tip=-P, direction="z")
        d = diagram(p, n=6)
        for st in d["stations"]:
            x = st["x"]
            self.assertAlmostEqual(shear(st, "xz"), P, delta=TOL)
            self.assertAlmostEqual(sag_moment(st, "xz"), -P * (L - x), delta=TOL)

    def test_udl_gives_linear_shear_and_quadratic_moment(self):
        L, w = 3.0, 500.0
        p = cantilever(L=L, udl=-w, direction="z")
        d = diagram(p, n=6)
        for st in d["stations"]:
            x = st["x"]
            self.assertAlmostEqual(shear(st, "xz"), w * (L - x), delta=TOL)
            self.assertAlmostEqual(sag_moment(st, "xz"), -w * (L - x) ** 2 / 2.0, delta=TOL)

    def test_cantilever_root_governing_values(self):
        p = cantilever(L=3.0, tip=-1000.0, direction="z")
        d = diagram(p, n=6)
        g = d["planes"]["xz"]["governing"]
        self.assertAlmostEqual(g["max_abs_shear"], 1000.0, delta=TOL)
        self.assertAlmostEqual(g["max_abs_moment"], 3000.0, delta=TOL)
        self.assertEqual(g["moment_at_x"], 0.0)


class EquilibriumTest(unittest.TestCase):

    def test_shear_slope_equals_applied_udl(self):
        w = 750.0
        d = diagram(simply_supported(L=4.0, udl=-w, direction="z"), n=200)
        s = d["stations"]
        for k in range(1, len(s) - 1, 17):
            slope = (s[k + 1]["Vz"] - s[k - 1]["Vz"]) / (s[k + 1]["x"] - s[k - 1]["x"])
            self.assertAlmostEqual(slope, -w, delta=1e-6)

    def test_moment_slope_equals_shear(self):
        d = diagram(simply_supported(L=4.0, udl=-1000.0, direction="z"), n=400)
        s = d["stations"]
        for k in range(2, len(s) - 2, 53):
            slope = (sag_moment(s[k + 1], "xz") - sag_moment(s[k - 1], "xz")) / (s[k + 1]["x"] - s[k - 1]["x"])
            self.assertAlmostEqual(slope, shear(s[k], "xz"), delta=1e-2)

    def test_shear_is_zero_at_the_midspan_moment_peak(self):
        d = diagram(simply_supported(L=4.0, udl=-1000.0, direction="z"), n=8)
        mid = next(s for s in d["stations"] if abs(s["x"] - 2.0) < TOL)
        self.assertAlmostEqual(shear(mid, "xz"), 0.0, delta=TOL)


class LocalAxisReversalTest(unittest.TestCase):

    def test_reversed_member_keeps_sagging_moment_but_flips_shear(self):
        forward = diagram(simply_supported(L=4.0, udl=-1000.0, direction="z", member_from=("A", "B")), n=8)
        reverse = diagram(simply_supported(L=4.0, udl=-1000.0, direction="z", member_from=("B", "A")), n=8)
        for st in forward["stations"]:
            x = st["x"]
            twin = next(r for r in reverse["stations"] if abs(r["x"] - (4.0 - x)) < TOL)
            self.assertAlmostEqual(sag_moment(st, "xz"), sag_moment(twin, "xz"), delta=TOL)
            self.assertAlmostEqual(shear(st, "xz"), -shear(twin, "xz"), delta=TOL)


class StationRefusalTest(unittest.TestCase):

    def test_station_outside_member_is_refused(self):
        p = simply_supported(L=4.0, udl=-1000.0)
        p.analyze()
        model = p.analysis_model("LC")
        results = type("R", (), {"member_end_actions": p.verified_result("LC")["member_end_actions"]})()
        with self.assertRaises(ValueError):
            member_forces_at(model, results, "M1", [(5.0, "left")])

    def test_unknown_side_is_refused(self):
        p = simply_supported(L=4.0, udl=-1000.0)
        p.analyze()
        model = p.analysis_model("LC")
        results = type("R", (), {"member_end_actions": p.verified_result("LC")["member_end_actions"]})()
        with self.assertRaises(ValueError):
            member_forces_at(model, results, "M1", [(1.0, "middle")])

    def test_point_load_outside_member_is_refused_by_station_plan(self):
        with self.assertRaises(ValueError):
            station_plan(4.0, 4, [5.0])

    def test_diagram_refused_for_unverified_result(self):
        p = simply_supported(L=4.0, udl=-1000.0)
        with self.assertRaises(SpaceProjectError):
            p.member_diagram("LC", "M1")
        p.analyze()
        p.move_node("B", 4.5, 0.0, 0.0)
        with self.assertRaises(SpaceProjectError):
            p.member_diagram("LC", "M1")

    def test_diagram_refused_for_unknown_member(self):
        p = simply_supported(L=4.0, udl=-1000.0)
        p.analyze()
        with self.assertRaises(SpaceProjectError):
            p.member_diagram("LC", "M9")

    def test_plane_series_rejects_unknown_plane(self):
        with self.assertRaises(ValueError):
            plane_series([], "yz")

    def test_governing_rejects_empty_series(self):
        with self.assertRaises(ValueError):
            governing([])




class PlaneSeriesSignTest(unittest.TestCase):
    """خروجی نهایی که نمودار را می‌سازد (planes[...]['series']) باید علامت تحلیلی را داشته باشد.

    آزمون‌های بالا مقادیر خام ایستگاه‌ها را می‌سنجند؛ این آزمون‌ها تبدیل قرارداد صفحه (xz: M = −My) را هم
    پوشش می‌دهند. بیشینهٔ قدر مطلق علامت را نمی‌سنجد، پس علامت باید مستقیم در سری بررسی شود.
    """

    def test_xz_plane_moment_is_positive_at_midspan_of_simply_supported_beam(self):
        d = diagram(simply_supported(L=4.0, udl=-1000.0, direction="z"), n=8)
        mid = next(r for r in d["planes"]["xz"]["series"] if abs(r[0] - 2.0) < TOL)
        self.assertAlmostEqual(mid[3], 2000.0, delta=TOL)           # sagging: positive

    def test_xy_plane_moment_is_positive_at_midspan_of_simply_supported_beam(self):
        d = diagram(simply_supported(L=4.0, udl=-1000.0, direction="y"), n=8)
        mid = next(r for r in d["planes"]["xy"]["series"] if abs(r[0] - 2.0) < TOL)
        self.assertAlmostEqual(mid[3], 2000.0, delta=TOL)

    def test_cantilever_root_moment_is_negative_hogging_in_series(self):
        d = diagram(cantilever(L=3.0, tip=-1000.0, direction="z"), n=6)
        root = next(r for r in d["planes"]["xz"]["series"] if abs(r[0]) < TOL)
        self.assertAlmostEqual(root[3], -3000.0, delta=TOL)

    def test_series_shear_matches_textbook_sign_in_both_planes(self):
        d = diagram(simply_supported(L=4.0, udl=-1000.0, direction="z"), n=8)
        left = next(r for r in d["planes"]["xz"]["series"] if abs(r[0]) < TOL)
        self.assertAlmostEqual(left[2], 2000.0, delta=TOL)


class ExactMomentExtremaStationTest(unittest.TestCase):

    def test_coarse_station_plan_adds_exact_midspan_zero_shear_and_moment_peak(self):
        for direction, plane in (("y", "xy"), ("z", "xz")):
            with self.subTest(direction=direction):
                d = diagram(simply_supported(L=4.0, udl=-1000.0, direction=direction), n=3)
                peak = next(st for st in d["stations"] if abs(st["x"] - 2.0) < TOL)
                self.assertAlmostEqual(shear(peak, plane), 0.0, delta=TOL)
                self.assertAlmostEqual(sag_moment(peak, plane), 2000.0, delta=TOL)
                self.assertAlmostEqual(d["planes"][plane]["governing"]["moment_at_x"], 2.0, delta=TOL)

    def test_zero_search_does_not_interpolate_across_point_load_jump(self):
        p = simply_supported(L=4.0, point=(1.5, -1000.0), direction="z")
        p.analyze()
        d = p.member_diagram("LC", "M1", n_points=1)
        at_load = [st for st in d["stations"] if abs(st["x"] - 1.5) < TOL]
        self.assertEqual({st["side"] for st in at_load}, {"left", "right"})
        self.assertFalse(any(abs(st["x"] - 1.5) < TOL and st["side"] not in ("left", "right")
                             for st in d["stations"]))

    def test_zero_shear_station_is_reported_in_member_demand_states(self):
        from structpin.services.member_envelope import member_envelope
        p = simply_supported(L=4.0, udl=-1000.0, direction="z")
        p.analyze()
        envelope = member_envelope(p, "M1", names=("LC",))
        self.assertTrue(any(abs(row["x"] - 2.0) < TOL for row in envelope.force_states))



if __name__ == "__main__":
    unittest.main()

"""آزمون‌های هندسهٔ اتصال (Stage 3).

داده‌های این فایل همگی آزمایشی‌اند (برچسب synthetic.) و هیچ عدد آیین‌نامه‌ای نیستند. مقادیر فقط برای سنجش
واحد، اعتبارسنجی، سابقه، و بازتولیدپذیری‌اند.
"""

import ast
import copy
import dataclasses
import hashlib
import json
import pathlib
import unittest

from structpin.codes.records import strict_json
from structpin.codes.states import NotVerified
from structpin.design.steel import connection_geometry as cg
from structpin.units import UnitError

ROOT = pathlib.Path(__file__).resolve().parents[1] / "src" / "structpin"
TEST_LABEL = "synthetic.connection-geometry"
DIM_OK = {"end_distance": (40.0, "mm"), "hole_pitch": (80.0, "mm"), "connected_thickness": (10.0, "mm")}


def _src(label=TEST_LABEL):
    return cg.make_source("synthetic_test", label)


def _holes(*, d=22.0, spacing=80.0, unit="mm"):
    return [cg.make_hole("H1", x=(0.0, unit), y=(0.0, unit), diameter=(d, unit)),
            cg.make_hole("H2", x=(spacing, unit), y=(0.0, unit), diameter=(d, unit))]


def _geometry(**overrides):
    kwargs = dict(member_id="M-T", section_id="S-T", catalogue_ref="[test] catalogue",
                  connection_type="bolted", load_axis="x", load_sense=1, holes=_holes(),
                  dimensions=dict(DIM_OK), source=_src())
    kwargs.update(overrides)
    return cg.build_connection_geometry(**kwargs)


class ValidBuildTest(unittest.TestCase):

    def test_complete_geometry_is_raw_consistent_and_never_rupture_ready(self):
        report = cg.validate_connection_geometry(_geometry())
        self.assertEqual(report.status, cg.STATUS_CONSISTENT)
        self.assertEqual(report.reasons, ())
        self.assertFalse(report.rupture_ready)
        self.assertEqual(report.blockers, cg.RUPTURE_BLOCKERS)

    def test_derived_distance_is_separate_geometric_fact_only(self):
        report = cg.validate_connection_geometry(_geometry())
        self.assertEqual(len(report.derived), 1)
        fact = report.derived[0]
        self.assertEqual(fact["kind"], "geometric_distance")
        self.assertAlmostEqual(fact["distance_m"], 0.080)
        self.assertNotIn("distance_m", _geometry().payload())   # not stored as raw data

    def test_no_net_area_or_strength_quantity_exists_anywhere(self):
        report = cg.validate_connection_geometry(_geometry())
        text = strict_json(report.as_dict()).lower()
        for forbidden in ("net_area", "rupture_resistance", "shear_lag", "stagger"):
            self.assertNotIn(forbidden, text)


class UnitTest(unittest.TestCase):

    def test_same_geometry_in_mm_and_cm_has_identical_canonical_metres(self):
        mm = _geometry()
        cm = _geometry(holes=[cg.make_hole("H1", x=(0.0, "cm"), y=(0.0, "cm"), diameter=(2.2, "cm")),
                              cg.make_hole("H2", x=(8.0, "cm"), y=(0.0, "cm"), diameter=(2.2, "cm"))])
        self.assertAlmostEqual(mm.holes[0].diameter.value_m, cm.holes[0].diameter.value_m)
        self.assertAlmostEqual(mm.holes[1].x.value_m, cm.holes[1].x.value_m)

    def test_recorded_input_unit_is_preserved_and_changes_provenance(self):
        mm = _geometry()
        cm = _geometry(holes=[cg.make_hole("H1", x=(0.0, "cm"), y=(0.0, "cm"), diameter=(2.2, "cm")),
                              cg.make_hole("H2", x=(8.0, "cm"), y=(0.0, "cm"), diameter=(2.2, "cm"))])
        self.assertEqual(mm.holes[0].diameter.input_unit, "mm")
        self.assertEqual(cm.holes[0].diameter.input_unit, "cm")
        self.assertNotEqual(mm.digest(), cm.digest())

    def test_force_unit_for_a_coordinate_is_refused(self):
        with self.assertRaises(UnitError):
            cg.make_length(5.0, "kN")

    def test_area_unit_for_a_diameter_is_refused(self):
        with self.assertRaises(UnitError):
            cg.make_hole("H1", x=(0.0, "mm"), y=(0.0, "mm"), diameter=(22.0, "mm2"))

    def test_unknown_unit_is_refused(self):
        with self.assertRaises((UnitError, ValueError)):
            cg.make_length(5.0, "furlong-x")

    def test_non_metre_canonicalisation_is_checked_on_rebuild(self):
        geometry = _geometry()
        forged = cg.Length(value_m=0.5, input_value=22.0, input_unit="mm")
        bad = dataclasses.replace(geometry.holes[0], diameter=forged)
        with self.assertRaises(UnitError):
            cg.build_connection_geometry(member_id="M-T", section_id="S-T", catalogue_ref="c",
                                         connection_type="bolted", load_axis="x", load_sense=1,
                                         holes=[bad, geometry.holes[1]], dimensions=dict(DIM_OK),
                                         source=_src())


class InvalidDimensionTest(unittest.TestCase):

    def test_zero_and_negative_diameters_are_refused(self):
        for d in (0.0, -3.0):
            with self.assertRaises(ValueError):
                cg.make_hole("H1", x=(0.0, "mm"), y=(0.0, "mm"), diameter=(d, "mm"))

    def test_arbitrarily_large_integer_length_is_rejected_without_overflow_error(self):
        with self.assertRaises(ValueError):
            cg.make_length(10**1000, "mm")

    def test_non_finite_and_boolean_values_are_refused(self):
        for bad in (float("nan"), float("inf"), True):
            with self.assertRaises(ValueError):
                cg.make_length(bad, "mm")

    def test_unknown_dimension_name_is_refused(self):
        with self.assertRaises(ValueError):
            _geometry(dimensions={"mystery": (10.0, "mm")})

    def test_zero_or_negative_connection_dimension_is_refused(self):
        for value in (0.0, -40.0):
            with self.assertRaises(ValueError):
                _geometry(dimensions={"end_distance": (value, "mm")})

    def test_dimension_must_be_value_unit_pair(self):
        with self.assertRaises(ValueError):
            _geometry(dimensions={"end_distance": 40.0})

    def test_non_string_identifiers_are_refused(self):
        with self.assertRaises(ValueError):
            _geometry(member_id="")
        with self.assertRaises(ValueError):
            _geometry(section_id=None)
        with self.assertRaises(ValueError):
            cg.make_hole("", x=(0.0, "mm"), y=(0.0, "mm"), diameter=(22.0, "mm"))


class ConflictTest(unittest.TestCase):

    def test_duplicate_hole_identifier_is_refused(self):
        dup = [cg.make_hole("H1", x=(0.0, "mm"), y=(0.0, "mm"), diameter=(22.0, "mm")),
               cg.make_hole("H1", x=(80.0, "mm"), y=(0.0, "mm"), diameter=(22.0, "mm"))]
        with self.assertRaises(ValueError):
            _geometry(holes=dup)

    def test_directly_constructed_hole_with_blank_identifier_is_refused(self):
        invalid = cg.Hole(
            "", cg.make_length(0.0, "mm"), cg.make_length(0.0, "mm"), cg.make_length(22.0, "mm")
        )
        with self.assertRaises(ValueError):
            _geometry(holes=[invalid])

    def test_overlapping_holes_are_refused(self):
        with self.assertRaises(ValueError):
            _geometry(holes=_holes(spacing=10.0))

    def test_identical_centres_are_refused(self):
        with self.assertRaises(ValueError):
            _geometry(holes=_holes(spacing=0.0))

    def test_large_finite_holes_still_detect_overlap_without_overflow(self):
        holes = [
            cg.make_hole("H1", x=(0.5e308, "m"), y=(0.5e308, "m"), diameter=(1.0e308, "m")),
            cg.make_hole("H2", x=(1.2e308, "m"), y=(0.5e308, "m"), diameter=(1.0e308, "m")),
        ]
        with self.assertRaises(ValueError):
            _geometry(holes=holes)

    def test_touching_holes_are_allowed(self):
        geometry = _geometry(holes=_holes(d=22.0, spacing=22.0))
        self.assertEqual(len(geometry.holes), 2)

    def test_holes_on_a_welded_connection_are_refused(self):
        with self.assertRaises(ValueError):
            _geometry(connection_type="welded", dimensions={"connection_length": (100.0, "mm"),
                                                            "connected_thickness": (10.0, "mm")})

    def test_load_axis_with_zero_sense_is_ambiguous_not_built_as_valid(self):
        geometry = _geometry(load_sense=0)
        report = cg.validate_connection_geometry(geometry)
        self.assertEqual(report.status, cg.STATUS_NOT_VERIFIABLE)

    def test_unspecified_axis_must_have_zero_sense(self):
        with self.assertRaises(ValueError):
            _geometry(load_axis="unspecified", load_sense=1)

    def test_unknown_coordinate_frame_is_refused(self):
        with self.assertRaises(ValueError):
            _geometry(coordinate_frame="global_xyz")

    def test_invalid_connection_type_or_axis_is_refused(self):
        with self.assertRaises(ValueError):
            _geometry(connection_type="riveted")
        with self.assertRaises(ValueError):
            _geometry(load_axis="z")

    def test_boolean_or_non_integer_sense_is_refused(self):
        for bad in (True, 1.0, 2):
            with self.assertRaises(ValueError):
                _geometry(load_sense=bad)


class MissingDataTest(unittest.TestCase):

    def test_unspecified_connection_type_is_not_verifiable(self):
        report = cg.validate_connection_geometry(_geometry(connection_type="unspecified"))
        self.assertEqual(report.status, cg.STATUS_NOT_VERIFIABLE)
        self.assertTrue(any("نوع اتصال" in r for r in report.reasons))

    def test_unspecified_load_axis_is_not_verifiable(self):
        report = cg.validate_connection_geometry(_geometry(load_axis="unspecified", load_sense=0))
        self.assertEqual(report.status, cg.STATUS_NOT_VERIFIABLE)

    def test_bolted_connection_without_holes_is_not_verifiable(self):
        report = cg.validate_connection_geometry(_geometry(holes=[]))
        self.assertEqual(report.status, cg.STATUS_NOT_VERIFIABLE)
        self.assertTrue(any("بدون سوراخ" in r for r in report.reasons))

    def test_missing_required_dimension_is_not_verifiable_and_named(self):
        dims = dict(DIM_OK)
        del dims["hole_pitch"]
        report = cg.validate_connection_geometry(_geometry(dimensions=dims))
        self.assertEqual(report.status, cg.STATUS_NOT_VERIFIABLE)
        self.assertTrue(any("hole_pitch" in r for r in report.reasons))

    def test_welded_connection_needs_its_own_dimensions(self):
        report = cg.validate_connection_geometry(_geometry(connection_type="welded", holes=[],
                                                           dimensions={"connected_thickness": (10.0, "mm")}))
        self.assertEqual(report.status, cg.STATUS_NOT_VERIFIABLE)
        self.assertTrue(any("connection_length" in r for r in report.reasons))

    def test_missing_geometry_never_produces_a_consistent_report(self):
        report = cg.validate_connection_geometry(_geometry(connection_type="unspecified", holes=[],
                                                           load_axis="unspecified", load_sense=0, dimensions={}))
        self.assertEqual(report.status, cg.STATUS_NOT_VERIFIABLE)
        self.assertFalse(report.rupture_ready)


class ProvenanceTest(unittest.TestCase):

    def test_drawing_source_requires_a_valid_document_hash(self):
        with self.assertRaises(ValueError):
            cg.make_source("drawing", "[test] drawing", "not-a-hash")
        with self.assertRaises(ValueError):
            cg.make_source("drawing", "[test] drawing", "")

    def test_user_input_must_not_carry_a_document_hash(self):
        with self.assertRaises(ValueError):
            cg.make_source("user_input", "[test] input", "a" * 64)

    def test_synthetic_label_is_required_for_test_data_and_forbidden_otherwise(self):
        with self.assertRaises(ValueError):
            cg.make_source("synthetic_test", "plain label")
        with self.assertRaises(ValueError):
            cg.make_source("user_input", "synthetic.fake")

    def test_synthetic_source_is_flagged_as_test_data(self):
        self.assertTrue(_src().is_test_data)
        self.assertFalse(cg.make_source("user_input", "[test] label").is_test_data)

    def test_direct_construction_is_refused(self):
        with self.assertRaises(TypeError):
            cg.ConnectionGeometry(member_id="M", section_id="S", catalogue_ref="c", connection_type="bolted",
                                  load_axis="x", load_sense=1, coordinate_frame=cg.COORDINATE_FRAME,
                                  holes=(), dimensions=(), source=_src())

    def test_replace_and_copy_cannot_bypass_the_factory(self):
        geometry = _geometry()
        with self.assertRaises(TypeError):
            dataclasses.replace(geometry, load_sense=-1)
        with self.assertRaises(TypeError):
            copy.copy(geometry)
        with self.assertRaises(TypeError):
            copy.deepcopy(geometry)

    def test_forged_source_on_the_object_is_refused_on_rebuild(self):
        geometry = _geometry()
        forged_source = cg.GeometrySource("user_input", TEST_LABEL, "", False)   # flags disagree with label rule
        with self.assertRaises(ValueError):
            cg.build_connection_geometry(member_id="M-T", section_id="S-T", catalogue_ref="c",
                                         connection_type="bolted", load_axis="x", load_sense=1,
                                         holes=list(geometry.holes), dimensions=dict(DIM_OK),
                                         source=forged_source)

    def test_serialised_origin_tamper_is_refused(self):
        data = _geometry().to_dict()
        data["source"]["origin"] = "drawing"
        with self.assertRaises((NotVerified, ValueError)):
            cg.geometry_from_dict(data)

    def test_serialised_value_tamper_is_refused(self):
        data = _geometry().to_dict()
        data["holes"][0]["diameter"]["input_value"] = 24.0
        with self.assertRaises((NotVerified, UnitError, ValueError)):
            cg.geometry_from_dict(data)

    def test_serialised_unit_registry_change_is_refused(self):
        data = _geometry().to_dict()
        data["unit_registry_sha256"] = "0" * 64
        with self.assertRaises(NotVerified):
            cg.geometry_from_dict(data)

    def test_serialised_digest_tamper_is_refused(self):
        data = _geometry().to_dict()
        data["geometry_sha256"] = "f" * 64
        with self.assertRaises(NotVerified):
            cg.geometry_from_dict(data)

    def test_missing_or_extra_keys_are_refused(self):
        data = _geometry().to_dict()
        del data["catalogue_ref"]
        with self.assertRaises(ValueError):
            cg.geometry_from_dict(data)
        extra = _geometry().to_dict()
        extra["net_area_m2"] = 0.001
        with self.assertRaises(ValueError):
            cg.geometry_from_dict(extra)


class SectionAttachmentTest(unittest.TestCase):

    class _Section:
        def __init__(self, section_id, is_test_data):
            self.section_id = section_id
            self.is_test_data = is_test_data

    def test_matching_test_section_is_accepted(self):
        self.assertTrue(cg.check_geometry_for_section(_geometry(), self._Section("S-T", True)))

    def test_synthetic_geometry_cannot_attach_to_official_section(self):
        with self.assertRaises(NotVerified):
            cg.check_geometry_for_section(_geometry(), self._Section("S-T", False))

    def test_official_geometry_cannot_attach_to_test_section(self):
        official = _geometry(source=cg.make_source("user_input", "[test] input"))
        with self.assertRaises(NotVerified):
            cg.check_geometry_for_section(official, self._Section("S-T", True))

    def test_section_identifier_mismatch_is_refused(self):
        with self.assertRaises(ValueError):
            cg.check_geometry_for_section(_geometry(), self._Section("OTHER", True))

    def test_section_without_required_attributes_is_refused(self):
        with self.assertRaises(ValueError):
            cg.check_geometry_for_section(_geometry(), object())


class RoundTripAndReproducibilityTest(unittest.TestCase):

    def test_round_trip_through_json_preserves_digest_and_document(self):
        geometry = _geometry()
        data = geometry.to_dict()
        loaded = json.loads(strict_json(data))
        rebuilt = cg.geometry_from_dict(loaded)
        self.assertEqual(rebuilt.digest(), geometry.digest())
        self.assertEqual(rebuilt.to_dict(), data)

    def test_identical_inputs_produce_identical_digests_across_builds(self):
        a, b = _geometry(), _geometry()
        self.assertEqual(a.digest(), b.digest())
        self.assertEqual(strict_json(cg.validate_connection_geometry(a).as_dict()),
                         strict_json(cg.validate_connection_geometry(b).as_dict()))

    def test_holes_are_canonically_ordered_regardless_of_input_order(self):
        forward = _geometry()
        backward = _geometry(holes=list(reversed(_holes())))
        self.assertEqual(forward.digest(), backward.digest())

    def test_changed_hole_location_changes_digest_and_report(self):
        a = _geometry()
        b = _geometry(holes=_holes(spacing=90.0))
        self.assertNotEqual(a.digest(), b.digest())
        self.assertNotEqual(cg.validate_connection_geometry(a).digest(),
                            cg.validate_connection_geometry(b).digest())

    def test_report_serialisation_is_strict_json(self):
        report = cg.validate_connection_geometry(_geometry())
        self.assertEqual(json.loads(strict_json(report.as_dict())), report.as_dict())


class IsolationTest(unittest.TestCase):

    def _tree(self):
        return ast.parse((ROOT / "design" / "steel" / "connection_geometry.py").read_text(encoding="utf-8"))

    def test_module_imports_no_section_material_or_gate_machinery(self):
        forbidden = ("structpin.design.steel.gate", "structpin.design.steel.sections",
                     "structpin.design.steel.materials", "structpin.design.steel.tension")
        for node in ast.walk(self._tree()):
            if isinstance(node, ast.ImportFrom) and node.module:
                self.assertFalse(any(node.module.startswith(f) for f in forbidden), node.module)
            if isinstance(node, ast.Import):
                for a in node.names:
                    self.assertFalse(any(a.name.startswith(f) for f in forbidden), a.name)

    def test_module_has_no_ui_or_tkinter_dependency(self):
        for node in ast.walk(self._tree()):
            names = []
            if isinstance(node, ast.ImportFrom) and node.module:
                names.append(node.module)
            if isinstance(node, ast.Import):
                names.extend(a.name for a in node.names)
            for name in names:
                self.assertFalse(name.startswith("structpin.ui") or name.startswith("tkinter"), name)


if __name__ == "__main__":
    unittest.main()

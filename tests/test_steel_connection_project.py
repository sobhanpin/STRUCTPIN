import unittest

from structpin.design.steel.connection_geometry import (
    build_connection_geometry, make_hole, make_source,
)
from structpin.services.space_project import SpaceProject, SpaceProjectError


def make_project():
    project = SpaceProject("Steel connection")
    project.add_node("N1", 0.0, 0.0, 0.0)
    project.add_node("N2", 0.0, 0.0, 3.0)
    project.add_material("M", E=200e9, nu=0.3)
    project.add_section("S1", A=0.01, Iy=1e-4, Iz=1e-4, J=2e-4)
    project.add_member("M1", "N1", "N2", material="M", section="S1")
    return project


def make_geometry(member_id="M1", section_id="S1", origin="user_input"):
    holes = tuple(
        make_hole(
            hole_id,
            x=(x, "m"),
            y=(y, "m"),
            diameter=(0.02, "m"),
        )
        for hole_id, x, y in (
            ("H1", -0.05, -0.05),
            ("H2", 0.05, -0.05),
            ("H3", -0.05, 0.05),
            ("H4", 0.05, 0.05),
        )
    )
    return build_connection_geometry(
        member_id=member_id,
        section_id=section_id,
        catalogue_ref="USER_DEFINED",
        connection_type="bolted",
        load_axis="x",
        load_sense=1,
        holes=holes,
        dimensions={
            "end_distance": (0.04, "m"),
            "hole_pitch": (0.1, "m"),
            "connected_thickness": (0.01, "m"),
        },
        source=make_source(origin, "synthetic.test.geometry" if origin == "synthetic_test" else "user-entered geometry"),
    )


class SteelConnectionProjectTests(unittest.TestCase):

    def test_connection_geometry_is_persisted_and_round_trips(self):
        project = make_project()
        digest_before = project.digest()
        analysis_before = project.analysis_digest()
        project.add_steel_connection("K1", make_geometry())
        project.add_concrete_section(
            "C1", ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)),
            concrete_law_points=((-0.01, -200e6), (0.0, 0.0), (0.01, 200e6)),
        )
        self.assertNotEqual(project.digest(), digest_before)
        self.assertEqual(project.analysis_digest(), analysis_before)
        restored = SpaceProject.from_dict(project.to_dict())
        self.assertEqual(restored.digest(), project.digest())
        self.assertEqual(restored.steel_connections, project.steel_connections)
        self.assertEqual(restored.concrete_sections, project.concrete_sections)

    def test_connection_blocks_member_removal_until_cascade_and_cascade_is_atomic(self):
        project = make_project()
        project.add_steel_connection("K1", make_geometry())
        with self.assertRaises(SpaceProjectError):
            project.remove_member("M1")
        self.assertIn("M1", project.members)
        self.assertIn("K1", project.steel_connections)
        project.remove_member("M1", cascade=True)
        self.assertNotIn("M1", project.members)
        self.assertNotIn("K1", project.steel_connections)

    def test_reassigning_member_section_flags_connection_conflict(self):
        project = make_project()
        project.add_steel_connection("K1", make_geometry())
        project.add_section("S2", A=0.02, Iy=2e-4, Iz=2e-4, J=3e-4)
        project.assign_member("M1", section="S2")
        issues = [item for item in project.validate() if item.code == "steel_connection_section_conflict"]
        self.assertEqual(len(issues), 1)
        self.assertEqual(issues[0].severity, "warning")

    def test_unknown_member_section_and_synthetic_geometry_are_rejected(self):
        project = make_project()
        with self.assertRaises(SpaceProjectError):
            project.add_steel_connection("K1", make_geometry(member_id="MISSING"))
        with self.assertRaises(SpaceProjectError):
            project.add_steel_connection("K1", make_geometry(section_id="MISSING"))
        with self.assertRaises(SpaceProjectError):
            project.add_steel_connection("K1", make_geometry(origin="synthetic_test"))

    def test_corrupted_non_mapping_connection_record_is_reported_without_crashing(self):
        project = make_project()
        project.add_steel_connection("K1", make_geometry())
        project.steel_connections["K1"] = None
        issues = [item for item in project.validate()
                  if item.code == "steel_connection_invalid_record"]
        self.assertEqual(len(issues), 1)
        self.assertEqual(issues[0].severity, "error")

    def test_tampered_connection_geometry_digest_is_reported_without_crashing(self):
        project = make_project()
        project.add_steel_connection("K1", make_geometry())
        project.steel_connections["K1"]["geometry_sha256"] = "0" * 64
        issues = [item for item in project.validate()
                  if item.code == "steel_connection_invalid_record"]
        self.assertEqual(len(issues), 1)
        self.assertEqual(issues[0].severity, "error")

    def test_corrupted_connection_collection_is_reported_without_crashing(self):
        project = make_project()
        project.steel_connections = None
        issues = [item for item in project.validate()
                  if item.code == "steel_connections_invalid_container"]
        self.assertEqual(len(issues), 1)
        self.assertEqual(issues[0].severity, "error")


if __name__ == "__main__":
    unittest.main()

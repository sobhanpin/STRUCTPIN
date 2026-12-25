import unittest

from structpin.services.space_project import (
    LEGACY_SCHEMAS, SCHEMA, SpaceProject, SpaceProjectError,
)


CONCRETE_LAW = ((-0.01, -200e6), (0.0, 0.0), (0.01, 200e6))
STEEL_LAW = ((-0.01, -2e9), (0.0, 0.0), (0.01, 2e9))
SQUARE = ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))


class ConcreteSectionProjectTests(unittest.TestCase):

    def test_user_defined_reinforced_section_is_stored_and_round_trips(self):
        project = SpaceProject("Concrete section project")
        analysis_digest = project.analysis_digest()
        project.add_concrete_section(
            "C1", SQUARE, bars=((0.5, 0.5, 0.1),),
            concrete_law_points=CONCRETE_LAW, steel_law_points=STEEL_LAW,
        )
        self.assertEqual(project.analysis_digest(), analysis_digest)
        self.assertIn("concrete_sections", project._definition())
        self.assertEqual(project.concrete_sections["C1"]["bars"], [[0.5, 0.5, 0.1]])

        data = project.to_dict()
        self.assertEqual(data["schema"], SCHEMA)
        restored = SpaceProject.from_dict(data)
        self.assertEqual(restored.digest(), project.digest())
        self.assertEqual(restored.concrete_sections, project.concrete_sections)

    def test_concrete_section_changes_project_digest_but_not_frame_analysis_digest(self):
        project = SpaceProject("Digest")
        before = project.digest()
        analysis_before = project.analysis_digest()
        project.add_concrete_section(
            "C1", SQUARE, concrete_law_points=CONCRETE_LAW,
        )
        self.assertNotEqual(project.digest(), before)
        self.assertEqual(project.analysis_digest(), analysis_before)

    def test_legacy_v1_project_without_concrete_sections_remains_loadable(self):
        project = SpaceProject("Legacy")
        data = project.to_dict()
        data["schema"] = next(iter(LEGACY_SCHEMAS))
        self.assertNotIn("concrete_sections", data["definition"])
        restored = SpaceProject.from_dict(data)
        self.assertEqual(restored.digest(), project.digest())
        self.assertEqual(restored.concrete_sections, {})
        self.assertEqual(restored.to_dict()["schema"], SCHEMA)

    def test_bars_require_steel_law_and_geometry_and_laws_are_validated(self):
        project = SpaceProject()
        with self.assertRaises(SpaceProjectError):
            project.add_concrete_section(
                "Missing steel law", SQUARE, bars=((0.5, 0.5, 0.1),),
                concrete_law_points=CONCRETE_LAW,
            )
        with self.assertRaises(SpaceProjectError):
            project.add_concrete_section(
                "Bad polygon", ((0.0, 0.0), (1.0, 1.0), (0.0, 1.0), (1.0, 0.0)),
                concrete_law_points=CONCRETE_LAW,
            )
        with self.assertRaises(SpaceProjectError):
            project.add_concrete_section(
                "Bad law", SQUARE,
                concrete_law_points=((0.0, 0.0), (-0.01, -200e6)),
            )
        with self.assertRaises(SpaceProjectError):
            project.add_concrete_section(
                "Bad bar", SQUARE, bars=((1.0, 0.5, 0.1),),
                concrete_law_points=CONCRETE_LAW, steel_law_points=STEEL_LAW,
            )

    def test_duplicate_and_remove_contract(self):
        project = SpaceProject()
        project.add_concrete_section("C1", SQUARE, concrete_law_points=CONCRETE_LAW)
        with self.assertRaises(SpaceProjectError):
            project.add_concrete_section("C1", SQUARE, concrete_law_points=CONCRETE_LAW)
        smaller = ((0.0, 0.0), (0.5, 0.0), (0.5, 0.5), (0.0, 0.5))
        project.add_concrete_section(
            "C1", smaller, concrete_law_points=CONCRETE_LAW, replace=True,
        )
        self.assertEqual(project.concrete_sections["C1"]["vertices"], [list(p) for p in smaller])
        project.remove_concrete_section("C1")
        self.assertNotIn("C1", project.concrete_sections)
        with self.assertRaises(SpaceProjectError):
            project.remove_concrete_section("C1")


if __name__ == "__main__":
    unittest.main()

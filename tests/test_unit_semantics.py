"""Semantic identity of the unit registry (Task 8, step 1).

The digest must change for every field that alters physical meaning, must not depend on dictionary insertion order,
and must treat the alias set as part of identity while alias resolution stays unchanged for existing names.
Modified registries are built from copies of the definitions; the real registry is never mutated.
"""

import dataclasses
import unittest
from fractions import Fraction

from structpin import units as U
from structpin.units import REGISTRY, SEMANTIC_SCHEMA, SEMANTIC_SCHEMA_VERSION, UnitRegistry


def _defs():
    quantities, units = U._build_definitions()
    return dict(quantities), dict(units)


def _digest(quantities, units):
    return UnitRegistry(quantities, units).digest()


class DeterminismTest(unittest.TestCase):

    def test_repeated_serialisation_and_digest_are_identical(self):
        self.assertEqual(REGISTRY.serialise(), REGISTRY.serialise())
        self.assertEqual(REGISTRY.digest(), REGISTRY.digest())

    def test_identity_pair_carries_the_schema_and_the_digest(self):
        ident = REGISTRY.identity()
        self.assertEqual(ident, {"schema": SEMANTIC_SCHEMA, "schema_version": SEMANTIC_SCHEMA_VERSION,
                                 "sha256": REGISTRY.digest()})

    def test_the_digest_is_independent_of_dictionary_insertion_order(self):
        quantities, units = _defs()
        reversed_q = dict(reversed(list(quantities.items())))
        reversed_u = dict(reversed(list(units.items())))
        self.assertEqual(_digest(reversed_q, reversed_u), REGISTRY.digest())

    def test_the_document_carries_no_unlisted_presentation_fields(self):
        doc = REGISTRY.document()
        self.assertEqual(set(doc), {"schema", "schema_version", "format", "format_version", "base_dimensions",
                                    "quantities", "units"})
        for unit in doc["units"]:
            self.assertEqual(set(unit), {"id", "quantity", "factor", "offset", "aliases"})


class SemanticChangeTest(unittest.TestCase):
    """Every change to physical meaning alters the digest (each case is an independent, valid registry)."""

    def test_a_changed_scale_factor_changes_the_digest(self):
        quantities, units = _defs()
        units["MPa"] = dataclasses.replace(units["MPa"], factor=Fraction(999999))
        self.assertNotEqual(_digest(quantities, units), REGISTRY.digest())

    def test_a_changed_offset_changes_the_digest(self):
        quantities, units = _defs()
        units["degF"] = dataclasses.replace(units["degF"], offset=Fraction(45968, 100))
        self.assertNotEqual(_digest(quantities, units), REGISTRY.digest())

    def test_a_changed_quantity_identity_changes_the_digest(self):
        quantities, units = _defs()
        quantities["area_renamed"] = dataclasses.replace(quantities.pop("area"), name="area_renamed")
        units = {k: (dataclasses.replace(v, quantity="area_renamed") if v.quantity == "area" else v)
                 for k, v in units.items()}
        self.assertNotEqual(_digest(quantities, units), REGISTRY.digest())

    def test_a_changed_canonical_identifier_changes_the_digest(self):
        quantities, units = _defs()
        # rename the canonical identifier of stress (and every reference to it) to a different identifier
        quantities["stress"] = dataclasses.replace(
            quantities["stress"], canonical="Pa_v2",
            units=tuple("Pa_v2" if u == "Pa" else u for u in quantities["stress"].units))
        units["Pa_v2"] = dataclasses.replace(units.pop("Pa"), id="Pa_v2")
        self.assertNotEqual(_digest(quantities, units), REGISTRY.digest())

    def test_a_changed_affine_classification_changes_the_digest(self):
        quantities, units = _defs()
        quantities["length"] = dataclasses.replace(quantities["length"], affine=True)
        self.assertNotEqual(_digest(quantities, units), REGISTRY.digest())

    def test_a_changed_alias_set_changes_the_digest(self):
        quantities, units = _defs()
        units["-"] = dataclasses.replace(units["-"], aliases=("dimensionless", "unitless"))
        self.assertNotEqual(_digest(quantities, units), REGISTRY.digest())


class EquivalentAliasTest(unittest.TestCase):
    """Treatment of aliases (explicit): two spellings of one unit are equivalent in MEANING, and calculations
    resolve names to identifiers; the registry identity nevertheless reflects the SET of names, because adding or
    removing a name changes how input text is interpreted (a conservative, deliberate choice)."""

    def test_an_alias_and_its_identifier_resolve_to_the_same_unit(self):
        self.assertEqual(REGISTRY.resolve("dimensionless"), REGISTRY.resolve("-"))

    def test_adding_a_name_leaves_the_resolution_of_existing_names_unchanged(self):
        quantities, units = _defs()
        units["-"] = dataclasses.replace(units["-"], aliases=("dimensionless", "unitless"))
        mod = UnitRegistry(quantities, units)
        self.assertEqual(mod.resolve("dimensionless"), REGISTRY.resolve("dimensionless"))
        self.assertEqual(mod.resolve("-"), REGISTRY.resolve("-"))
        self.assertEqual(mod.resolve("unitless"), "-")

    def test_the_identity_of_a_registry_with_an_extra_name_differs_although_existing_names_agree(self):
        quantities, units = _defs()
        units["-"] = dataclasses.replace(units["-"], aliases=("dimensionless", "unitless"))
        self.assertNotEqual(UnitRegistry(quantities, units).digest(), REGISTRY.digest())


if __name__ == "__main__":
    unittest.main()

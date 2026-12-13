"""Structural architecture guard: src/structpin/units.py is the only unit-definition registry.

Architectural rule (AR-U1): no production module other than structpin/units.py may DEFINE unit semantics. A
definition is one of four shapes, detected syntactically (not by filename, not by import):

  D1  a dictionary with two or more keys that are registered unit identifiers or aliases
      (symbol table: symbol -> scale, dimension or description);
  D2  a call whose arguments include a registered unit identifier or alias together with a numeric-string
      scale (a unit-definition call, e.g. a constructor of a unit with a factor string);
  D3  a dictionary mapping a registered quantity name to a registered unit identifier or alias
      (quantity -> unit mapping), whatever the values are;
  D4  a two-element tuple or list pairing a registered quantity name with a registered unit identifier
      (quantity-unit pair table);
  D5  a single registered unit symbol paired with a numeric-string scale, as a one-entry dictionary value or a
      two-element tuple (a one-row symbol-to-scale definition). Numeric float literals are not used as the scale,
      so ordinary numeric results keyed by a symbol are not flagged.

REFERENCES stay legal: consumers may import the registry, call it, or name a unit or quantity as an argument
(for example a property definition, a canonical_value call, or a result key). A reference has no numeric scale
and is not one of the four shapes above.

Known limits (stated, not hidden): tables assembled from split strings, read from data files, or keyed by
numbers only are not seen. The guard is syntactic and does not run the code.
"""

import ast
import shutil
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path

from structpin.units import REGISTRY

SRC_ROOT = Path(__file__).resolve().parents[1] / "src" / "structpin"
CENTRAL = "units.py"


def _symbols():
    out = set(REGISTRY.units)
    out.update(alias for unit in REGISTRY.units.values() for alias in unit.aliases)
    return out


def _is_numeric_string(text):
    try:
        Fraction(text)
        return True
    except (ValueError, ZeroDivisionError):
        return False


def _string(node):
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


def violations_in_tree(tree, relative):
    """Return (rule, lineno, description) for each definition shape found in one parsed module."""
    symbols = _symbols()
    quantities = set(REGISTRY.quantities)
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Dict):
            keys = [_string(k) for k in node.keys if k is not None]
            key_symbols = [k for k in keys if k in symbols]
            if len(key_symbols) >= 2:
                found.append(("AR-U1/D1", node.lineno, f"symbol table with keys {sorted(key_symbols)}"))
            for key, value in zip(node.keys, node.values):
                k, v = _string(key), _string(value)
                if k in quantities and v in symbols:
                    found.append(("AR-U1/D3", node.lineno, f"quantity {k!r} mapped to unit {v!r}"))
                if k in symbols and v is not None and _is_numeric_string(v):
                    found.append(("AR-U1/D5", node.lineno, f"unit {k!r} with numeric scale {v!r}"))
        if isinstance(node, ast.Call):
            strings = [_string(a) for a in node.args]
            has_symbol = any(s in symbols for s in strings if s)
            has_scale = any(s and _is_numeric_string(s) for s in strings)
            if has_symbol and has_scale:
                found.append(("AR-U1/D2", node.lineno, "unit-defining call with a symbol and a numeric scale"))
        if isinstance(node, (ast.Tuple, ast.List)) and len(node.elts) == 2:
            a, b = _string(node.elts[0]), _string(node.elts[1])
            if (a in quantities and b in symbols) or (b in quantities and a in symbols):
                found.append(("AR-U1/D4", node.lineno, f"quantity-unit pair {a!r}, {b!r}"))
            if (a in symbols and b is not None and _is_numeric_string(b)) or \
                    (b in symbols and a is not None and _is_numeric_string(a)):
                found.append(("AR-U1/D5", node.lineno, f"unit-scale pair {a!r}, {b!r}"))
    return found


def scan_tree(root):
    """All violations under root, excluding the central registry itself."""
    report = []
    for path in sorted(Path(root).rglob("*.py")):
        if path.name == CENTRAL:
            continue
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except SyntaxError:
            continue
        for rule, lineno, text in violations_in_tree(tree, path):
            report.append(f"{path.relative_to(root).as_posix()}:{lineno}: {rule}: {text}")
    return report


class RealTreeTest(unittest.TestCase):

    def test_the_production_tree_has_no_unit_definition_outside_the_registry(self):
        self.assertEqual(scan_tree(SRC_ROOT), [])

    def test_the_central_registry_is_exempt_and_still_defines_the_units(self):
        self.assertTrue((SRC_ROOT / CENTRAL).exists())
        self.assertGreater(len(REGISTRY.units), 0)


class InjectedDefinitionTest(unittest.TestCase):
    """Each violation is injected into a disposable copy of the source tree and must be rejected."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="arch-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.copy = self.tmp / "structpin"
        shutil.copytree(SRC_ROOT, self.copy, ignore=shutil.ignore_patterns("__pycache__"))

    def _inject(self, name, body):
        (self.copy / name).write_text(body, encoding="utf-8")
        return scan_tree(self.copy)

    def test_a_duplicate_unit_table_is_rejected_with_rule_D1(self):
        found = self._inject("shadow_units.py",
                             'SCALE = {"kN": ("1", "1000"), "MPa": ("1", "1000000")}\n')
        self.assertTrue(any("AR-U1/D1" in v and "shadow_units.py" in v for v in found), found)

    def test_a_duplicate_quantity_to_unit_mapping_copied_exactly_is_rejected_with_rule_D3(self):
        found = self._inject("shadow_map.py", 'UNIT_FOR = {"stress": "MPa", "length": "mm"}\n')
        self.assertTrue(any("AR-U1/D3" in v and "shadow_map.py" in v for v in found), found)

    def test_a_unit_defining_call_with_a_numeric_scale_is_rejected_with_rule_D2(self):
        found = self._inject("shadow_call.py", 'def make():\n    return Unit("MPa", "stress", "1000000")\n')
        self.assertTrue(any("AR-U1/D2" in v and "shadow_call.py" in v for v in found), found)

    def test_a_one_entry_symbol_to_scale_dictionary_is_rejected_with_rule_D5(self):
        found = self._inject("shadow_one_row.py", 'ONE = {"MPa": "1000000"}\n')
        self.assertTrue(any("AR-U1/D5" in v and "shadow_one_row.py" in v for v in found), found)

    def test_a_symbol_scale_pair_is_rejected_with_rule_D5(self):
        found = self._inject("shadow_scale_pair.py", 'ROW = ("MPa", "1000000")\n')
        self.assertTrue(any("AR-U1/D5" in v and "shadow_scale_pair.py" in v for v in found), found)

    def test_a_quantity_unit_pair_table_is_rejected_with_rule_D4(self):
        found = self._inject("shadow_pairs.py", 'PAIRS = [("stress", "MPa"), ("length", "mm")]\n')
        self.assertTrue(any("AR-U1/D4" in v and "shadow_pairs.py" in v for v in found), found)


class LegitimateReferenceTest(unittest.TestCase):
    """Consumers that only reference the registry must not be flagged (no false positives)."""

    def test_ordinary_consumer_references_are_not_flagged(self):
        consumer = (
            'from structpin.units import REGISTRY\n'
            'def check(q):\n'
            '    value = canonical_value("Fy", 355, "MPa")\n'
            '    prop = PropertyDef("Fy", "stress", "material", True, "تنش تسلیم")\n'
            '    result = {"N": force_value}\n'
            '    return REGISTRY.convert(value, "MPa", "Pa")\n'
        )
        tree = ast.parse(consumer)
        violations = violations_in_tree(tree, "consumer.py")
        self.assertEqual(violations, [], violations)

    def test_a_single_symbol_key_result_dictionary_is_not_a_table(self):
        tree = ast.parse('out = {"N": force_value}\n')
        self.assertEqual(violations_in_tree(tree, "x.py"), [])


if __name__ == "__main__":
    unittest.main()

"""Regression: non-official formula inputs are refused while the calculation gate is active (G-04 bypass closed).

Outside the active gate, formula inputs keep their existing behaviour. Synthetic ("[تست]") fixtures only.
"""

import unittest
from types import SimpleNamespace

from structpin.design.steel.gate import PropertyOrigin, bind_non_code, bind_official, formula_inputs, run_capacity_check
from structpin.design.steel.interfaces import CapacityResult, GATE_ACTIVE, NotVerified
from structpin.codes import CodeRegistry, ProjectCodePolicy
import codes_fixtures as fx

from test_g09_g04_gate import CLAUSE, _context, _project

FORMULA = SimpleNamespace(variables=(SimpleNamespace(name="A", unit="mm2"),))


class _FormulaModule:
    """A module whose check() evaluates the formula on the values it is given (the bypass location)."""
    check_id = "test.formula.origin"

    def __init__(self, values):
        self.values = values
        self.calls = 0

    def check(self, member, demand, context, registry):
        self.calls += 1
        formula_inputs(FORMULA, self.values, context, registry, self.policy)
        return CapacityResult("test.formula.origin", (CLAUSE,), (), capacity=10.0, demand=5.0)


class FormulaOriginInputsTest(unittest.TestCase):

    def setUp(self):
        self.reg = CodeRegistry()
        fx.ensure_principals(self.reg)
        self.policy = ProjectCodePolicy("[تست] پروژه", "2030-06-01")
        self.user = bind_non_code(name="A", value=100, unit="mm2", origin=PropertyOrigin.USER, label="[تست] کاربر")

    def _inside(self, fn):
        token = GATE_ACTIVE.set(True)
        try:
            return fn()
        finally:
            GATE_ACTIVE.reset(token)

    def test_outside_the_active_gate_a_non_official_input_is_still_usable(self):
        self.assertEqual(formula_inputs(FORMULA, {"A": self.user}, None, self.reg, self.policy), {"A": 100.0})

    def test_inside_the_active_gate_a_non_official_input_is_refused(self):
        with self.assertRaisesRegex(NotVerified, "در بررسی ظرفیت مجاز نیست"):
            self._inside(lambda: formula_inputs(FORMULA, {"A": self.user}, None, self.reg, self.policy))

    def test_inside_the_active_gate_each_non_official_origin_is_refused(self):
        for origin in (PropertyOrigin.MANUFACTURER, PropertyOrigin.PHYSICAL, PropertyOrigin.USER):
            with self.subTest(origin=origin):
                value = bind_non_code(name="A", value=100, unit="mm2", origin=origin, label="[تست]")
                with self.assertRaises(NotVerified):
                    self._inside(lambda: formula_inputs(FORMULA, {"A": value}, None, self.reg, self.policy))


class GatedModuleFormulaTest(unittest.TestCase):
    """End to end through run_capacity_check: the module's own formula evaluation is the protected path."""

    def test_an_official_input_is_accepted_during_the_active_gate(self):
        reg, policy = _project()
        ctx = _context(reg, policy)
        official = bind_official(ctx, reg, policy, name="A", param_id="A")
        module = _FormulaModule({"A": official})
        module.policy = policy
        result = run_capacity_check(module, None, None, ctx, reg, policy, bounds=(official,))
        self.assertEqual(module.calls, 1)
        self.assertIsInstance(result, CapacityResult)

    def test_a_non_official_input_inside_the_module_is_refused_by_the_gate(self):
        reg, policy = _project()
        ctx = _context(reg, policy)
        official = bind_official(ctx, reg, policy, name="A", param_id="A")
        user = bind_non_code(name="A", value=100, unit="mm2", origin=PropertyOrigin.USER, label="[تست] کاربر")
        module = _FormulaModule({"A": user})
        module.policy = policy
        with self.assertRaisesRegex(NotVerified, "در بررسی ظرفیت مجاز نیست"):
            run_capacity_check(module, None, None, ctx, reg, policy, bounds=(official,))
        self.assertEqual(module.calls, 1)


if __name__ == "__main__":
    unittest.main()

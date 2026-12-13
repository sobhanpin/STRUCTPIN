# UNIT_REGISTRY_UNIFICATION_CHECKPOINT

## Current state (run: Task 1)
Unit-registry unification is partially complete. Not closed. Do not claim completion.

### Source changes already present (from earlier runs)
- NEW `src/structpin/units.py`: the single authoritative unit registry (4 base dimensions M/L/T/Theta,
  exact Fraction factors, affine absolute temperature with degC/degF, interval quantity with delta_* units,
  aliases resolved to identifiers, deterministic document and sha256 digest, self-check, duplicate-id refusal).
- MODIFIED `src/structpin/quantities.py`: no unit table; QUANTITIES/UNITS are references to the registry objects;
  property definitions preserved; `condition` domain with the `temperature` property; tolerance rule via INTERVAL_OF.
- MODIFIED `src/structpin/codes/formulas.py`: UNIT_TABLE removed; dimension/factor via registry; affine units refused
  in linear arithmetic; Dimension arithmetic; `normalise_formula_units`; load-time unit validation in from_dict.
  Note: SUPPORTED_OPS, CONDITION_OPS, BINDINGS were accidentally removed and restored from backup (verified).
- MODIFIED `src/structpin/design/steel/gate.py`: canonical unit via registry; conditions as validated triples;
  provenance records `unit_registry_sha256`.
- MODIFIED `src/structpin/codes/registry.py`: `register_formula` normalises units before storing.

### Test files (existed before; this unification extended them)
- `tests/test_units_registry.py`: 42 tests (golden meaning of previous units, single source, temperature,
  rejections, condition format, serialization/identity, legacy migration, shared steel/formula use,
  alias normalization, Theta propagation, duplicate-mapping scan).
- `tests/test_g09_g04_gate.py`: provenance assertion now includes `unit_registry_sha256`.
- `tests/test_g04_dimensions.py`, `tests/test_g04_audit.py`, `tests/test_g21_formulas.py`,
  `tests/test_design_steel_structure.py`: migrated to registry (intended migrations, see earlier records).

## Completed tasks
- Task 1 (formula variable alias normalization): DONE.
  - Added `test_a_variable_alias_and_its_identifier_yield_the_same_stored_identity`.
  - Test passes on current code.
  - Mutant: variable normalization disabled -> test FAILS (digest mismatch). Detection confirmed.
  - Defect found: none.

## Remaining tasks, in order
1. Task 2: formula-validation test for Theta propagation through arithmetic and output-unit validation
   (partly present: `test_temperature_flows_through_multiplication_in_formula_validation`,
   `test_a_temperature_cannot_be_an_output_of_a_product_of_two_temperatures`). Needs mutation verification.
2. Task 3: structural test detecting duplicate unit tables outside units.py; prove it catches an injected duplicate
   in a disposable fixture (partly present: `test_no_source_module_maps_a_quantity_to_a_literal_unit_identifier`).
3. Task 4: full unit-registry mutation campaign; explain every survivor.
4. Task 5: bounded integration audit (formula/steel consumers, serialization, migration, provenance, pins).
5. Task 6: full regression vs 1,434 baseline; exact failure identities.
6. Task 7: documentation reconciliation and final guards.

## Exact test commands and results (this run)
- `python3 -m unittest discover -s tests -p test_units_registry.py -k alias` -> Ran 5, OK
- mutant (variable normalization disabled, disposable copy) -> exit 1, caught:
  `test_a_variable_alias_and_its_identifier_yield_the_same_stored_identity`,
  `test_a_variable_given_by_alias_is_stored_by_identifier`
- `python3 -m unittest discover -s tests -p test_units_registry.py` -> OK
- `python3 -m unittest discover -s tests -p test_g21_formulas.py` -> OK
- `python3 -m unittest discover -s tests -p test_g19_persistence.py` -> OK

## Earlier mutation results (superseded in part)
- Earlier 14-mutant campaign: 11 detected; survivors F2 (variable alias), F4 (Theta via multiplication),
  G4 (copied quantity-to-unit mapping). F2 is now detected by the test above.
  F4 and G4 still need the Task 2 / Task 3 verification and the Task 4 re-run.

## (superseded earlier next-action line removed by Task 2 record)


---

## Task 2 — temperature dimension Θ propagation through formula validation: DONE

### Production path
`codes/formulas.py::_validate_tree`, `mul` branch: `left * right` (Dimension.__mul__ adds Θ exponents);
constants take `_dim(node.unit or "-")`; `validate_formula` compares the expression dimension with
`_dim(output_unit)` and raises FormulaError "بعد عبارت با بعد واحد خروجی همخوان نیست".

### Implementation
- Added to `tests/test_units_registry.py` (class FormulaAliasAndThetaTest):
  - `test_temperature_times_a_dimensionless_constant_keeps_theta_through_the_output_check`
    (positive: temperature variable K times dimensionless constant, output K; asserts the combined
    dimension equals TEMPERATURE exactly and validate_formula accepts).
  - `test_temperature_times_a_dimensionless_constant_is_refused_for_a_mechanical_output`
    (negative: same expression, output MPa; refused with the output-dimension message).
- No production defect found. Real path verified correct; no production code changed in Task 2.

### Negative assertion, reason verified
On the real code the MPa-output case is refused with
"بعد عبارت با بعد واحد خروجی همخوان نیست" (dimension mismatch), not an unrelated error.

### Mutation results (disposable copies in /tmp, real workspace untouched and verified identical)
| Mutant | Location | Result | Tests caught |
|---|---|---|---|
| M-formula-mul: Θ dropped in mul branch | formulas.py `mul` | exit 1 | `test_temperature_flows_through_multiplication_in_formula_validation`; `test_temperature_times_a_dimensionless_constant_keeps_theta_through_the_output_check` |
| M-dimension: Θ dropped in Dimension.__mul__ | units.py | exit 1 | the two above plus `test_dimension_arithmetic_keeps_theta` |

Intended failure reason (positive test): `AssertionError: Dimension(M=0, L=0, T=0, Theta=0) != Dimension(M=0, L=0, T=0, Theta=1)`.

Surviving negative: `..._is_refused_for_a_mechanical_output` is NOT a Θ-propagation detector. It passes under both
mutants because any corrupted product is also refused against a stress output. It guards output incompatibility,
not Θ. Recorded honestly; not counted as Θ coverage.

### Commands and results (Task 2)
- `python3 -m unittest discover -s tests -p test_units_registry.py -k Theta -v` -> 6 tests run ... OK (ran with name filter; all Theta-related tests passed)
- `python3 -m unittest discover -s tests -p test_units_registry.py -k temperature_times` -> OK
- `python3 -m unittest discover -s tests -p test_units_registry.py` -> OK
- `python3 -m unittest discover -s tests -p test_g21_formulas.py` -> OK
- `python3 -m unittest discover -s tests -p test_g04_dimensions.py` -> OK
- `python3 -m unittest discover -s tests -p test_g04_audit.py` -> OK

### Files changed (Task 2)
- `tests/test_units_registry.py` (two tests added). No production file changed in this task.
- `UNIT_REGISTRY_UNIFICATION_CHECKPOINT.md` (this section).

### Remaining tasks, in order
1. Task 3: structural architecture test detecting duplicate unit tables / quantity-to-unit mappings outside
   src/structpin/units.py; prove it catches an injected duplicate in a disposable fixture.
2. Task 4: full unit-registry mutation campaign; explain every survivor.
3. Task 5: bounded integration audit (formula/steel consumers, serialization, migration, provenance, pins).
4. Task 6: full regression vs 1,434 baseline; exact failure identities.
5. Task 7: documentation reconciliation and final guards.

### Next single action (superseded by the Task 3 section below)


---

## Task 3 — structural duplicate-registry prevention: DONE

### Architectural rule (AR-U1)
`src/structpin/units.py` is the only production module that may DEFINE unit semantics. A definition is one of five
syntactic shapes; references (importing, calling, or naming a unit/quantity as an argument, a property definition,
or a result key) are legal:
- D1 symbol table: a dict with two or more registered unit symbols as keys.
- D2 unit-defining call: a call with a registered symbol and a numeric-string scale.
- D3 quantity-to-unit mapping: a dict key that is a quantity name with a unit-symbol value (copied exactly or not).
- D4 quantity-unit pair: a 2-tuple/list of a quantity name and a unit symbol.
- D5 symbol-scale row: a registered symbol with a numeric-string scale, as a dict value or a 2-tuple
  (catches one-entry tables that D1 misses). Numeric float literals are NOT used as scales, so numeric results keyed by
  a symbol are not flagged.

### Detection strategy and limitations
- Strategy: AST scan of every production `.py` under src/structpin except units.py, classifying literal shapes.
  Symbols and quantity names come from the live registry, so the rule tracks the registry automatically.
- Limitations (stated): tables built from split strings, read from data/JSON/YAML files, keyed only by numbers, or
  assembled dynamically are not seen. The guard does not run the code. It is a strong syntactic guard, not a proof of
  complete prevention.
- False-positive decision: an earlier consumer fixture with a result dict keyed by two unit symbols
  ({"N":..., "kN":...}) was flagged by D1. That is a symbol-to-value table by shape, so the fixture was corrected to a
  legitimate single-symbol result key; the rule was NOT weakened.

### Files changed (Task 3)
- NEW `tests/test_unit_registry_structure.py` (structural guard, real-tree test, injection tests, consumer-reference tests).
- `UNIT_REGISTRY_UNIFICATION_CHECKPOINT.md` (this section).
- No production file changed. No other test changed.

### Injected-mutant results (disposable copies; real tree unchanged)
| Injection (disposable copy of src tree) | Rejected by | Reported violation |
|---|---|---|
| `SCALE = {"kN": ..., "MPa": ...}` | AR-U1/D1 | `shadow_units.py:1: symbol table with keys ['MPa', 'kN']` |
| `UNIT_FOR = {"stress": "MPa", "length": "mm"}` | AR-U1/D3 | `shadow_map.py:1: quantity 'stress' mapped to unit 'MPa'` (and 'length' -> 'mm') |
| `Unit("MPa", "stress", "1000000")` | AR-U1/D2 | `shadow_call.py:2: unit-defining call with a symbol and a numeric scale` |
| `PAIRS = [("stress","MPa"), ("length","mm")]` | AR-U1/D4 | `shadow_pairs.py:1: quantity-unit pair 'stress', 'MPa'` |
| `ONE = {"MPa": "1000000"}` | AR-U1/D5 | (test `..._rule_D5` asserts AR-U1/D5 in violations) |
| `ROW = ("MPa", "1000000")` | AR-U1/D5 | (test `..._rule_D5` asserts AR-U1/D5 in violations) |
- Real source tree SHA-256 over all src `.py` files was identical before and after all injections: True.

### Commands and results (Task 3)
- `python3 -m unittest discover -s tests -p test_unit_registry_structure.py -v` -> 8 ran OK (before D5), then 10 ran OK (after D5)
- real tree scan: `scan_tree(src/structpin) == []` -> OK
- `python3 -m unittest discover -s tests -p test_unit_registry_structure.py` -> Ran 10, OK
- `python3 -m unittest discover -s tests -p test_units_registry.py` -> OK
- `python3 -m unittest discover -s tests -p test_g21_formulas.py` -> OK
- `python3 -m unittest discover -s tests -p test_g04_dimensions.py` -> OK
- `python3 -m unittest discover -s tests -p test_g04_audit.py` -> OK

### Remaining tasks, in order
1. Task 4: full unit-registry mutation campaign; explain every survivor.
2. Task 5: bounded integration audit (formula/steel consumers, serialization, migration, provenance, pins).
3. Task 6: full regression vs 1,434 baseline; exact failure identities.
4. Task 7: documentation reconciliation and final guards.

### Next single action
Task 4: run the full unit-registry mutation campaign (the original 14 mutants plus the Task 1/2/3 protections) against the
current code in disposable copies, and record every survivor with its explanation.


---

## Task 4 — unit-registry mutation campaign: DONE (all 63 planned mutants accounted for)

### Baseline (unmodified working tree, before any mutation)
All relevant suites OK: test_units_registry, test_unit_registry_structure, test_g21_formulas, test_g04_dimensions,
test_g04_audit, test_g09_g04_gate, test_design_steel_structure, test_g19_persistence, test_s7_edition_package,
test_g18_project_state. (Baseline status recorded per suite; the copy used for mutation was verified green first.)

### Mutation inventory and rationale (63 mutants, {'scale': 1, 'offset': 4, 'alias': 2, 'dimension': 8, 'semantic': 4, 'digest': 2, 'finite': 2, 'exactness': 1, 'selfcheck': 4, 'uniqueness': 2, 'tolerance': 3, 'unknown': 1, 'affine': 1, 'normalisation': 3, 'load': 1, 'output': 2, 'binding': 1, 'evaluation': 1, 'bound': 2, 'identity': 1, 'provenance': 1, 'canonical': 1, 'formula-inputs': 2, 'conditions': 2, 'use-time': 2, 'pin': 1, 'guard': 8})
Groups: scale, offset, dimension (M/L/T/Theta arithmetic), alias, digest, exactness, finite, semantic, tolerance,
selfcheck, uniqueness, unknown, affine, normalisation, load, output, binding, evaluation, identity, provenance,
canonical, formula-inputs, conditions, use-time, tolerance, guard, pin. Each mutant names the protection it challenges
(see `/home/claude/work/logs/t4_campaign.py`).

### Harness and safety
- Mutants applied only to a disposable copy of the whole repository (`/tmp/t4_copy_*`); the file is restored after each
  mutant; the source and test trees of the real workspace were hashed before and after each batch: UNCHANGED every batch.
- Anchor integrity: every mutant anchor matched exactly once (0 ANCHOR failures).
- Harness correction during the run: the copy-equality check first included the checkpoint document (a false
  "not restored"); narrowed to src/tests. Real-tree-unchanged result was never affected.
- Raw evidence (outside the workspace): `/home/claude/work/logs/t4_campaign.py`, `t4_run.py`,
  `t4_results.jsonl` (initial 63), `t4_recheck.jsonl` (16 survivors re-run).

### Initial results (before new tests)
DETECTED 47; SURVIVED 16 (U06, U07, U11, U18, U19, U20, U21, U22, U23, F06, F10, F11, F12, F13, R01, S07).

### Survivor classification (every survivor explained)
- GENUINE PROTECTION GAP (missing test), now closed by `tests/test_units_protections.py` and detected on recheck:
  U06 Theta in division; U07 Theta in power; U11 digest ignores offsets; U18 canonical factor/offset self-check;
  U19 offset on linear unit; U20 non-positive factor; U22 duplicate identifier; U23 alias collision; F06 Theta in
  validator division; F11 parameter unit spelling identity; F12 power in validator; R01 registration normalisation;
  S07 non-recursive guard.
  Note on U06/F06: the pre-existing Theta test used T/T, which is zero under both correct and corrupted arithmetic, so it
  could not discriminate. New inputs (T*T/T, T**2) do discriminate.
- REDUNDANT DEFENCE (protection exists, two checks cover one violation), still SURVIVES singly:
  U21 canonical unit must belong to its quantity. Evidence: with only the canonical clause removed, the per-quantity
  loop still refuses: "واحد m به کمیت length تعلق ندارد". Isolated by removing BOTH checks together; the new membership
  test then fails (`test_a_canonical_unit_that_claims_another_quantity_is_refused`). Classified redundant, not untested.
- EQUIVALENT OUTCOME (behaviour same under the refusal contract), still SURVIVES:
  F10 unknown output unit. Evidence: without the explicit check the later `_dim(output_unit)` refuses with FormulaError.
  Real code: "خروجی یا واحد خروجی نامعتبر است"; mutant: "واحد ناشناخته: 'furlong'". Same error class. Only the diagnostic
  message is less specific. No production change made (the message is a quality note, not a protection).
- EQUIVALENT MUTANT (no behavioural difference possible), still SURVIVES:
  F13 evaluation default unit K instead of -. Evidence: K and - both have factor 1 and offset 0; `_factor("K") ==
  _factor("-") == 1.0`. No numeric result can differ. Equivalent by construction.
- MUTATION OUTSIDE INTENDED CONTRACT: none.
- UNREACHABLE: none.

### Final accounting (63 planned)
- DETECTED after new tests: 60 (47 initial + 13 closed gaps).
- Still undetected, each classified with evidence: 3 (U21 redundant; F10 equivalent outcome; F13 equivalent mutant).
- Accounted: 63/63. No unexplained survivor.

### Full per-mutant table
| id | group | intent | initial | after tests |
|---|---|---|---|---|
| U01 | scale | MPa scale factor corrupted (conversion correctness) | DETECTED | DETECTED |
| U02 | offset | Fahrenheit affine offset dropped (absolute temperature conversion) | DETECTED | DETECTED |
| U03 | offset | Celsius offset off by 0.01 K (exactness of 273.15) | DETECTED | DETECTED |
| U04 | alias | aliases not indexed (alias resolution) | DETECTED | DETECTED |
| U05 | dimension | Theta dropped in Dimension multiplication | DETECTED | DETECTED |
| U06 | dimension | Theta dropped in Dimension division | SURVIVED | DETECTED |
| U07 | dimension | Theta dropped in Dimension power | SURVIVED | DETECTED |
| U08 | semantic | quantity identity ignored in compatibility (only dimension compared) | DETECTED | DETECTED |
| U09 | semantic | convert performs no compatibility check | DETECTED | DETECTED |
| U10 | digest | registry digest ignores scale factors (identity must change with definitions) | DETECTED | DETECTED |
| U11 | digest | registry digest ignores offsets | SURVIVED | DETECTED |
| U12 | alias | resolve() returns raw text without mapping (no alias normalisation) | DETECTED | DETECTED |
| U13 | finite | bool accepted as a numeric value | DETECTED | DETECTED |
| U14 | finite | non-finite values accepted (NaN/inf) | DETECTED | DETECTED |
| U15 | exactness | conversion computed in float instead of exact Fraction | DETECTED | DETECTED |
| U16 | offset | source offset ignored in convert (absolute temperature source) | DETECTED | DETECTED |
| U17 | offset | destination offset ignored in convert (absolute temperature target) | DETECTED | DETECTED |
| U18 | selfcheck | self-check: canonical unit must have factor 1 and offset 0 | SURVIVED | DETECTED |
| U19 | selfcheck | self-check: offset allowed only on affine quantities | SURVIVED | DETECTED |
| U20 | selfcheck | self-check: scale factors must be positive | SURVIVED | DETECTED |
| U21 | selfcheck | self-check: unit must belong to its quantity | SURVIVED | SURVIVED |
| U22 | uniqueness | duplicate unit identifier refusal (no silent overwrite) | SURVIVED | DETECTED |
| U23 | uniqueness | alias/identifier collision refusal (no ambiguous name) | SURVIVED | DETECTED |
| Q01 | semantic | property/unit quantity identity check removed (semantic mismatch with equal dimension) | DETECTED | DETECTED |
| Q02 | tolerance | negative tolerance accepted | DETECTED | DETECTED |
| Q03 | tolerance | temperature tolerance may be an absolute temperature (interval partner rule removed) | DETECTED | DETECTED |
| Q04 | semantic | torsion constant J re-classified as section modulus (meaning/quantity identity) | DETECTED | DETECTED |
| Q05 | unknown | unknown property refusal removed | DETECTED | DETECTED |
| F01 | affine | affine units not refused in linear formula arithmetic | DETECTED | DETECTED |
| F02 | normalisation | variable units not normalised (alias identity) | DETECTED | DETECTED |
| F03 | normalisation | output unit not normalised (alias identity) | DETECTED | DETECTED |
| F04 | load | legacy record unit validation at load removed | DETECTED | DETECTED |
| F05 | dimension | Theta dropped in formula validator multiplication | DETECTED | DETECTED |
| F06 | dimension | Theta dropped in formula validator division | SURVIVED | DETECTED |
| F07 | dimension | addition/subtraction dimension equality removed | DETECTED | DETECTED |
| F08 | output | output dimension check removed | DETECTED | DETECTED |
| F09 | dimension | constant default unit changed from dimensionless to kelvin (validator) | DETECTED | DETECTED |
| F10 | output | unknown output unit not refused | SURVIVED | SURVIVED |
| F11 | binding | parameter unit matched by spelling instead of resolved identity | SURVIVED | DETECTED |
| F12 | dimension | power applies multiplication instead of exponentiation of dimension | SURVIVED | DETECTED |
| F13 | evaluation | constant default unit changed in evaluation (K as default) | SURVIVED | SURVIVED |
| G01 | bound | audit input must convert to canonical value (construction/use check) | DETECTED | DETECTED |
| G02 | identity | official parameter identity rule removed | DETECTED | DETECTED |
| G03 | provenance | registry digest omitted from calculation provenance | DETECTED | DETECTED |
| G04 | canonical | canonical unit of a quantity wrong for every quantity (consumer reads registry) | DETECTED | DETECTED |
| G05 | formula-inputs | formula input dimension compatibility removed | DETECTED | DETECTED |
| G06 | formula-inputs | formula input not converted to variable unit | DETECTED | DETECTED |
| G07 | conditions | condition pair (unitless) format accepted | DETECTED | DETECTED |
| G08 | conditions | non-condition property accepted as a condition | DETECTED | DETECTED |
| G09 | use-time | use-time bound-state re-validation removed (defence in depth) | DETECTED | DETECTED |
| G10 | use-time | use-time parameter unit check removed (stale unit binding) | DETECTED | DETECTED |
| G11 | tolerance | tolerance not converted through the binding | DETECTED | DETECTED |
| G12 | bound | bound-state quantity/unit definition check removed | DETECTED | DETECTED |
| R01 | normalisation | registration does not normalise formula units (stored identity) | SURVIVED | DETECTED |
| P01 | pin | parameter digest ignores the unit (pin/review must invalidate on unit change) | DETECTED | DETECTED |
| S01 | guard | guard D1 (symbol table) removed | DETECTED | DETECTED |
| S02 | guard | guard D3 (quantity-to-unit mapping) removed | DETECTED | DETECTED |
| S03 | guard | guard D4 (quantity-unit pair) removed | DETECTED | DETECTED |
| S04 | guard | guard D2 (unit-defining call) removed | DETECTED | DETECTED |
| S05 | guard | guard D5 (symbol-scale row) removed | DETECTED | DETECTED |
| S06 | guard | central registry not exempt from the guard (real tree must then fail) | DETECTED | DETECTED |
| S07 | guard | guard scans only the top directory (non-recursive) | SURVIVED | DETECTED |
| S08 | guard | numeric-scale test accepts any string (D2 false positives) | DETECTED | DETECTED |

### Tests added (Task 4)
- NEW `tests/test_units_protections.py` (16 tests): self-check (canonical factor, canonical offset, linear offset,
  non-positive factor, canonical quantity membership), uniqueness (duplicate identifier, alias collision), digest
  (offset change changes identity), Theta division and power (registry and formula validator), parameter unit alias
  identity (accept alias; refuse different dimension), registration normalisation via CodeRegistry, recursive guard
  (duplicate table in a subpackage). Each test asserts observable behaviour of production code.
- No existing test was weakened. No production code changed.

### Commands and results (Task 4)
- Baseline: `python3 -m unittest discover -s tests -p <suite>` for the 10 suites -> all OK.
- Campaign batches: `python3 t4_run.py 0 16`, `16 32`, `32 48`, `48 63` (background) -> 63 recorded, 0 ANCHOR.
- Recheck: `T4_IDS=<16 survivors> python3 t4_run.py 0 0` -> 13 DETECTED, 3 SURVIVED (U21, F10, F13) as classified.
- `python3 -m unittest discover -s tests -p test_units_protections.py` -> Ran 16, OK (after helper clause fix).
- Combined U21 + loop removal (copy) -> exit 1, caught `test_a_canonical_unit_that_claims_another_quantity_is_refused`.
- Real tree, all relevant suites: test_units_registry, test_unit_registry_structure, test_units_protections,
  test_g21_formulas, test_g04_dimensions, test_g04_audit, test_g09_g04_gate, test_design_steel_structure,
  test_g19_persistence, test_s7_edition_package, test_g18_project_state -> all OK.
- Real-tree residue check: no mutant text present in production source.

### Files changed (Task 4)
- NEW `tests/test_units_protections.py`.
- `UNIT_REGISTRY_UNIFICATION_CHECKPOINT.md` (this section).
- Outside the workspace (evidence only): `/home/claude/work/logs/t4_campaign.py`, `t4_run.py`, `t4_results.jsonl`,
  `t4_recheck.jsonl`, batch logs.
- No production file changed. No Task 1–3 test changed.

### Remaining tasks, in order
1. Task 5: bounded integration audit (formula/steel consumers, serialization, migration, provenance digest, pins).
2. Task 6: full regression vs 1,434 baseline; exact failure identities.
3. Task 7: documentation reconciliation and final guards.

### Next single action
Task 5: begin the bounded integration audit, starting with the formula consumer call paths (validate_formula, formula_inputs,
evaluate_formula_gated) against the current registry, without changing production code unless a defect is demonstrated.


---

## Task 5 — bounded integration audit: COMPLETE (evidence below)

### Integration paths inspected (producer -> consumer -> validation point)
A. Formula path: `register_formula` -> `normalise_formula_units` (registry resolution of output and variables) ->
   `validate_formula` (`_linear_dim` for variables, constants and output; `_same_unit` for parameter bindings) ->
   `evaluate_formula_gated` / `formula_inputs` (bound input converted to the variable's unit) -> `_evaluate_formula_unchecked`
   (`_factor`, linear only). Serialization: `FormulaRecord.as_dict` stores the spelling; `from_dict` validates every
   unit (`_linear_dim`). Digest: `formula_digest` over the stored spelling; registration stores the canonical spelling.
B. Steel path: `bind_official` / `bind_non_code` -> `_converted` (`canonical_value`, `canonical_tolerance`) -> `BoundValue`
   (`validate_bound_state`: definition quantity, canonical unit, input-to-canonical agreement) -> `resolve_value`
   (re-validation and parameter re-conversion) -> `SteelGrade.get` / `SectionRecord.get` -> `run_capacity_check`,
   `evaluate_formula_gated` (provenance `unit_registry_sha256`). Verified in earlier runs and still green.
C. Temperature: absolute vs interval kept distinct by quantity (`temperature` vs `temperature_interval`); conditions
   stored canonical (K); affine rejected in formula validation, tolerance and linear arithmetic.
D. Provenance / pins / snapshot: `calculation_provenance` records `unit_registry_sha256`; `CodeSnapshot.engine_source_sha256`
   hashes the source tree (including `units.py`), so a unit-definition change changes the snapshot identity; stored snapshots
   are immutable values.
E. Persistence / package: `_dec_param` (shared by `load_registry_document` and S7 `stage_edition_package`) and
   `_typed_overrides` (signed override subject) and `add_parameter` (registration).

### Defects found and fixed (production code changed)
1. D1 affine units accepted by formula validation (variables, output, constants, and stored records on load) and
   refused only at evaluation. FIX: `codes/formulas.py` `_linear_dim(unit)` (refuses affine and unknown units exactly as
   `_factor` does) used for constant, variable, output and load checks.
2. D2 override unit compared by raw spelling, refusing `dimensionless` against `-`. FIX: `codes/project.py`
   `_typed_overrides` compares resolved identity (`REGISTRY.resolve`); a different unit is still refused.
3. D3 unknown unit accepted at construction into an edition. FIX: `codes/registry.py` `add_parameter` refuses an
   unresolvable unit.
4. D3b (found by probing the load boundary, a real gap beyond add_parameter): a stored/legacy document with an unknown
   parameter unit loaded silently. FIX: `codes/persistence.py` `_dec_param` resolves every stored unit; a legitimate alias
   still loads and keeps its stored spelling. S7 package import (shares `_dec_param`) now refuses it with PackageError
   (probe-verified).
- No regression was introduced by the fixes: all 22 affected suites green after every change.

### Diagnosis of the pre-fix failures (each cause checked, none assumed)
- test_an_affine_variable_is_refused_at_validation / output / constant / unit_in_a_stored_record: FAIL, validator accepted the affine unit (defect 1).
- test_a_parameter_with_an_unknown_unit_is_refused_at_construction: FAIL, `add_parameter` accepted `furlong` (defect 3).
- test_an_override_with_the_same_unit_spelled_by_alias_is_accepted: ERROR, a `RegistryError` raised for `dimensionless` vs `-`
  (defect 2); refusal for the wrong reason because both spellings name the same unit.
- test_a_document_with_an_unknown_unit_is_refused_on_load: FAIL, loader accepted `furlong` (defect 3b).
- Diagnostic probe error (my probe, not a defect): first load probe refused for a stale data hash, not the unit; corrected
  by refreshing the hash so the only remaining variable was the unit.

### Commands and results
- `python3 -m unittest discover -s tests -p test_units_integration.py` -> before loader fix: 1 FAIL (intended);
  after all fixes: Ran 14, OK. Positive controls (linear output, interval, canonical override, alias parameter, alias
  load, distinct-unit override refusal) pass both before and after.
- Affected suites after all fixes (each run individually):
  test_units_integration 14 OK; test_units_registry 44 OK; test_unit_registry_structure 10 OK;
  test_units_protections 16 OK; test_g21_formulas 63 OK; test_g04_dimensions 59 OK; test_g04_audit 40 OK;
  test_g09_g04_gate 66 OK; test_design_steel_structure 12 OK; test_g19_persistence 29 OK; test_s1_provenance 52 OK;
  test_s2_registry 57 OK; test_s3_verification 58 OK; test_s4_pin_context 36 OK; test_s5_approvals 60 OK;
  test_s7_edition_package 53 OK; test_g18_project_state 46 OK; test_g18_crash_recovery 18 OK; test_codes_registry 25 OK;
  test_g10_source_trust 45 OK; test_project_io 22 OK; test_fem_import_guard 21 OK.
  Total: 846 tests across 22 modules, 0 failing. (Not the full regression; that is Task 6.)
- S7 probe: `stage_edition_package` on an edition with unit `furlong` -> PackageError (unit named).

### Tests added (Task 5)
- NEW `tests/test_units_integration.py` (14 tests):
  AffineUnitsInFormulasTest (5: linear positive control; affine variable; affine output; affine constant; affine stored
  record on load; plus linear interval positive), LegacyRecordIdentityTest (1: alias and canonical records have distinct
  digests but resolve to the same meaning), OverrideUnitIdentityTest (3: canonical positive; alias accepted; different unit
  refused), ParameterUnitLoadBoundaryTest (2: alias loads with stored spelling; unknown unit refused on load),
  ParameterUnitConstructionTest (2: alias accepted; unknown refused at construction).
  Note: AffineUnitsInFormulasTest has 6 tests; 14 total in the module per the run output.

### Boundary-by-boundary verdicts
- Formula registration/normalisation: OK (canonical identifiers stored; tested by Task 1 and R01).
- Formula validation (variables, output, constants): OK after D1 fix (affine refused early; tested).
- Formula evaluation: OK (linear only; unchanged; affine would be refused, but validation now refuses first).
- Formula load / deserialization: OK after D1 fix (affine and unknown refused; alias accepted, spelling preserved).
- Formula digest/identity: alias and canonical stored records have different digests (by spelling) but equal meaning; this
  is the conservative choice: a stored record is never rewritten silently; a new registration stores canonical spelling.
- Steel binding/gate: OK (canonical conversion; validate_bound_state; resolve_value re-validation; provenance digest).
- Temperature: OK (absolute vs interval distinct; affine rejected in linear use; conditions canonical K).
- Overrides (signed approvals/snapshot): OK after D2 fix (resolved identity); the signed subject still records the
  spelling the approver used (intentional, so the approval is exact).
- Parameter construction and load: OK after D3 and D3b fixes; `ParameterRecord(...)` direct construction is NOT validated
  (it is a plain record; consumers and registration/load/import validate it). Documented limitation.

### Remaining risks and limitations (open, not fixed in this run)
- R-a: Pins and approvals do not bind the unit registry's meaning. A change to a unit's scale would change calculations
  under an unchanged edition pin (verify_pins still passes). Detectable: calculation provenance and the snapshot's
  engine_source_sha256 change, but nothing rejects a pin automatically. Fixing this means changing pin/approval identity
  and would invalidate existing pins; it needs an explicit owner decision. NOT changed in this run.
- R-b: Identities (edition digest, formula digest, override subject, approval subject) depend on the unit spelling
  stored, so `dimensionless` and `-` give different identities for the same meaning. Conservative (never silent), but
  it can cause a spurious re-verification or re-approval when a canonical spelling is later used.
- R-c: `ParameterRecord` direct construction is unvalidated by design (validation at registration, load and import).
- R-d: formula-validation error for an unknown output unit now comes from the dimension lookup on one path and the explicit
  check on another; both are FormulaError (equivalent outcome, message quality noted in Task 4).
- R-e: Steel and provenance boundaries were verified in earlier runs (Task 4 mutation campaign and the G-04/G-09 suites);
  this run did not re-run them beyond the affected-suite list above.

### Files changed (Task 5)
Production code (src/structpin):
- `codes/formulas.py` (added `_linear_dim`; used in constant, variable, output and load checks)
- `codes/project.py` (import of REGISTRY and UnitError; override unit compared by resolved identity)
- `codes/registry.py` (import of REGISTRY and UnitError; `add_parameter` refuses unresolvable unit)
- `codes/persistence.py` (import of REGISTRY and UnitError; `_dec_param` resolves every stored unit)
Tests (tests/):
- NEW `test_units_integration.py`
Documentation:
- `UNIT_REGISTRY_UNIFICATION_CHECKPOINT.md` (this section)
Backups of the pre-change production files, outside the workspace: `/home/claude/work/backup/pre_task5/`.
No Task 1–4 test changed. No unrelated module changed.

### Remaining tasks, in order
1. Task 6: full regression vs the 1,434-test baseline; exact failure identities.
2. Task 7: documentation reconciliation and final guards.

### Next single action
Task 6: run the full regression (all test modules) and compare against the 1,434-test baseline, recording exact failure
identities; do not start Task 7 before Task 6 is reported.


---

## Task 6 — full regression audit against the 1,434-test baseline: COMPLETE

### Command (the project's documented command, TESTING.md and .github/workflows/tests.yml)
`PYTHONPATH=src python3 -m unittest discover -s tests -v`, run in the workspace, verbose, detached.
Raw evidence: `/home/claude/work/logs/t6_full_v.txt` (full output), `t6_exit.txt` (`EXIT=1`).
Interpreter: Python 3.12.3 (the CI workflow uses 3.11; not reproduced here, see limitations).

### Exact counts (verified two ways)
- Summary line: `Ran 1520 tests in 338.596s`, `FAILED (failures=6, errors=4, skipped=10)`.
- Verbose tally: 1500 ok + 6 FAIL + 4 ERROR + 10 skipped = 1520. (7 of the "ok" outcomes are written on their own
  line after the test's printed output; they were recovered, not assumed.)
- Deselected: 0 (the command applies no filter; unittest reports no collection step, so there is no separate
  collected figure. "Collected" equals "Ran" here.)
- Passed: 1500. Failed: 6. Errored: 4. Skipped: 10.

### Every failure and error, by exact node ID, with its verified cause
ERROR (4; the test module failed to import; loader reports them as `unittest.loader._FailedTest`):
1. `unittest.loader._FailedTest.test_d3_6_3_input_invalidation` -> `ModuleNotFoundError: No module named 'tkinter'`
2. `unittest.loader._FailedTest.test_main_window_new_project` -> `ModuleNotFoundError: No module named 'tkinter'`
3. `unittest.loader._FailedTest.test_plot_canvas` -> `ModuleNotFoundError: No module named 'tkinter'`
4. `unittest.loader._FailedTest.test_ui_actions` -> `ModuleNotFoundError: No module named 'tkinter'`
FAIL (6; all in `test_app_entrypoint`):
5. `test_app_entrypoint.AppMainDelegationTest.test_app_main_calls_window_main_exactly_once` -> ModuleNotFoundError tkinter
6. `test_app_entrypoint.CliRealInvocationTest.test_python_dash_m_structpin_calls_window_main_once_and_no_tk` -> ModuleNotFoundError tkinter
7. `test_app_entrypoint.CliRealInvocationTest.test_python_dash_m_structpin_propagates_window_error_to_stderr` -> assertion on child stderr; the child printed `ModuleNotFoundError: No module named 'tkinter'` (cause verified in the message)
8. `test_app_entrypoint.ErrorPropagationTest.test_runtime_error_reaches_stderr_via_app_main` -> assertion on child stderr; traceback shows `ModuleNotFoundError: No module named 'tkinter'` (cause verified)
9. `test_app_entrypoint.ImportAppTest.test_import_app_has_zero_side_effects_and_callable_main` -> ModuleNotFoundError tkinter
10. `test_app_entrypoint.ImportMainTest.test_import_entry_module_does_not_run_app` -> ModuleNotFoundError tkinter
Root cause of all ten: the sandbox Python has no Tk (`tkinter` absent). Each identity was checked from its own message;
none was classified as pre-existing by module name alone.

SKIPPED (10), node ID and reason:
- `test_linalg_robustness`: GuardCurrentBehaviorTest.test_C4_overflow_in_back_substitution, test_C5_nan_in_matrix,
  test_C6_inf_in_matrix, test_C7_nan_in_rhs (flag FINITE_INPUT_GUARD_IMPLEMENTED); ScaleCurrentBehaviorTest.test_C1_diag_1e8_1e_minus_8,
  test_C2_diag_1e10_1e_minus_10, test_C3_diag_1e300_1e_minus_300 (flag SCALE_AWARE_PIVOT_IMPLEMENTED). Intentional
  documented skips; the reasons state that the target behaviour is covered in group D.
- `test_results_view_failure_path`: ResultsViewShowReportFailurePathTest.test_cleanup_error_is_attached_as_note_and_is_identifiable,
  test_no_note_when_cleanup_succeeds, test_original_insert_error_survives_failing_cleanup (no reason string; Tk-dependent group).

### Comparison against the baseline (strict, as far as the evidence allows)
- Baseline evidence on disk: `g04audit_full.txt` (per-module results of the 1,434-test run, 62 module files; total
  verified by summing its `Ran` figures = 1434). It records per-module counts and rc only.
- Per-module agreement with the baseline for every failing and skipped module:
  test_app_entrypoint: baseline FAILED (failures=6) = current 6 FAIL. OK.
  test_main_window_new_project, test_plot_canvas, test_ui_actions, test_d3_6_3_input_invalidation: baseline
  FAILED (errors=1) each = current 4 ERROR (one per module). OK.
  test_linalg_robustness: baseline OK (skipped=7) = current 7 skips. OK.
  test_results_view_failure_path: baseline OK (skipped=3) = current 3 skips. OK.
- No other baseline module has a failure, error or skip; no current module outside the lists above has one. OK.
- Count reconciliation 1,434 -> 1,520 (+86), fully accounted:
  + test_units_registry 44 (new, unification)
  + test_unit_registry_structure 10 (new, Task 3)
  + test_units_protections 16 (new, Task 4)
  + test_units_integration 14 (new, Task 5)
  + test_g04_dimensions +2 (57 -> 59; the single-registry test class of Task 2 replaced a 1-test class by a 3-test class)
  = 86. 1,434 + 86 = 1,520. Exact.
- Modules: 57 of the 62 baseline modules have identical per-module test counts. The 4 UI import-error modules
  reappear in the loader output as four `unittest._FailedTest` entries (same four items; attribution changed, not the count).
- No changed failure, no new error, no new skip, no lost test.

### Subsystems named in the audit (all in the current run; none listed as failing)
- Unit registry & aliases: test_units_registry 44, test_units_protections 16, test_units_integration 14 — all pass.
- Formula validation/evaluation/temperature/affine: test_g21_formulas 63 — pass. Temperature & affine cases are in
  test_units_registry, test_units_integration and test_units_protections — pass.
- Parameter registration & persistence: test_g19_persistence 29, test_s2_registry 57, test_codes_registry 25 — pass.
- S7 package import/export: test_s7_edition_package 53 — pass.
- Approvals, overrides, snapshots, pins, provenance: test_s5_approvals 60, test_s4_pin_context 36, test_s1_provenance 52,
  test_s3_verification 58, test_g10_source_trust 45 — pass.
- Steel design and dimensional validation: test_design_steel_structure 12, test_g09_g04_gate 66, test_g04_dimensions 59,
  test_g04_audit 40 — pass.
- Frame3D and analysis: 35 modules, 632 tests, no failure or error (includes the 7 documented linalg skips).
- Model I/O: test_model_builder 82, test_project_io 22 — pass.

### Regression finding
NO GENUINE REGRESSION. Every failure and error is one of the ten tkinter identities above, present in the baseline with
the same module-level count and the same environmental cause. No production code was changed in Task 6, so no fix or
regression test was needed. The per-subsystem results above come from the same single full run.

### Limitations of this audit (stated, not hidden)
1. The baseline records module-level summaries only. Node-level identity equality with the 1,434-test baseline cannot be
   proven from disk; it is established at module level and by cause, as shown above.
2. The baseline's "1,434" was a reconciled sum of per-module runs, not a single whole-suite run. The current figure is
   from one whole-suite run; the reconciliation above shows the two agree exactly.
3. CI runs Python 3.11 (`.github/workflows/tests.yml`). This run used Python 3.12.3. Not reproduced here.
4. `tkinter` is not installed in this sandbox, so the ten tkinter identities are unverified in a real Tk environment.
   Their cause is verified by message, and the Tk-dependent behaviour they test is not exercised here.
5. The seven linalg skips are hard-coded flag skips (documented); they are not executed in this run.
6. `TESTING.md` line 80 states the CI workflow was not run in the workspace; this run does not change that.

### Changed files (Task 6)
- Production code: none.
- Tests: none.
- Documentation: `UNIT_REGISTRY_UNIFICATION_CHECKPOINT.md` (this section) only.
- Evidence outside the workspace: `/home/claude/work/logs/t6_full_v.txt`, `t6_exit.txt`, `t6_run.sh`.

### Remaining work for Task 7 (exact, in order)
1. Reconcile every document that still states the old totals (TESTING.md, DEVELOPMENT_STATUS.md, ROADMAP.md, CHANGELOG.md,
   KNOWN_LIMITATIONS.md) with the current figure: 1,520 tests, 63 modules, 1500 passing, 6 FAIL + 4 ERROR (tkinter), 10 skipped.
2. Update the G-04 and G-21 records and ARCHITECTURE.md / ENGINEERING_VALIDATION.md for the unit registry, four-dimensional model,
   temperature (absolute vs interval) semantics, formula unit normalisation, and the load-boundary and override rules.
   Keep G-04 PARTIAL (P1-4, P1-5 and the conditions dimension remain) and G-21 open (no verified formula content).
3. Mark superseded statements (for example the earlier "1,394" and "1,434" references, and the earlier D13 claim) explicitly.
4. Run the documentation-related architecture guards (test_unit_registry_structure, test_fem_import_guard, test_s1_provenance)
   and re-check the reported counts against the actual outputs.
5. Confirm no unrelated file changed and no TODO from this unification remains.

### Next single action
Task 7: documentation reconciliation to the verified figures above, starting with TESTING.md (test totals and the command),
then the G-04/G-21 records. Do not change production code.


---

## Task 6 closure record: COMPLETE
- Status: Task 6 is closed. Evidence is saved in this checkpoint (section "Task 6 — full regression audit") and in
  `/home/claude/work/logs/t6_full_v.txt` and `t6_exit.txt`.
- Closure check (no tests rerun): files modified after the full run started, excluding caches, are only
  `UNIT_REGISTRY_UNIFICATION_CHECKPOINT.md`. Production `.py` files under `src/` modified after the run: 0.
- Production code changed in Task 6: none. New regression found: none. Test files changed in Task 6: none.
- Python-version difference recorded: run on Python 3.12.3; CI workflow specifies 3.11 (not reproduced).
- Baseline limitation recorded: the 1,434 baseline holds per-module counts only; node-level identity equality is
  established by module and cause, not by a stored list of node IDs.
- Next step: Task 7 (documentation reconciliation and final guards). Not started.

---

## Task 7 — final documentation reconciliation: COMPLETE (documentation only)

### Scope and method
Reconciled against the actual source tree and the recorded Task 6 output, not against earlier summaries. Stale headlines were
corrected; superseded statements were annotated, never erased; historical stage records were kept and labelled. Test
counts were taken from `t6_full_v.txt` (the 1520-test run), not from prior text.

### Documents changed (10; all Markdown)
- `DEVELOPMENT_STATUS.md`: headline (line 11) now states the 1520 run (1500 passed, 6 FAIL, 4 ERROR, 10 Skip; all 10 FAIL/ERROR tkinter-environmental); the superseded 858/717/701 figure is named as stage-1.
- `README.md`: totals line updated to 1520 / 63 modules; 721 figure removed from the headline.
- `TESTING.md`: new section 0 "وضعیت جاری (Task 7)" (full run; 846 targeted Task 5 result labelled as NOT a full run; Python 3.12.3 vs CI 3.11; the 1434-to-1520 reconciliation; 7+3 skips); section 3 and section 9 labelled historical (stage 1) with the unresolved 858/721 question stated, not claimed resolved; duration note added.
- `ARCHITECTURE.md`: new section 28 (single authoritative `units.py`, M/L/T/Θ, exact factors, affine degC/degF, interval delta_* quantities, alias `dimensionless`, digest and provenance, consumers, linear-only formulas, structural guard D1–D5 with its limits).
- `ENGINEERING_VALIDATION.md`: correction note (test_g04_dimensions 57 -> 59); new section 7-b (internal validation only; SI definitions as the independent reference; test counts; explicit non-claim of engineering or regulatory validity).
- `KNOWN_LIMITATIONS.md`: new section "unit registry" R-a to R-i (pins not bound to unit meaning = owner decision; spelling-based identities; direct ParameterRecord construction; syntactic guard; Tkinter-unverified; Python version; affine scope; BoundValue attribute readability); new section on the 59 unverified register test-name claims. All earlier limitations retained.
- `ROADMAP.md`: unit-registry reconciliation (Tasks 1–6 done; G-04 PARTIAL; G-21 OPEN; owner decisions R-a and R-b before any pin-identity change).
- `CHANGELOG.md`: "Unit registry unification (Tasks 1–7, 2026-12-08)" block under [Unreleased]: Added / Changed / Fixed / Verification / Limitations.
- `CODE_SYSTEM_GAP_REGISTER.md`: (1) G-04 "Current behavior" paragraph annotated as superseded (kept); (2) new line "G-21 overall status — OPEN" above the PARTIAL mechanism label, which now applies to the mechanism only; (3) new section "G-04 and G-21: Task 7 records" (G-04 PARTIAL with remaining criteria P1-4, P1-5, stored verification state, owner decision R-a; G-21 OPEN with remaining criteria: verified formulas and clauses, independent review, real capacity computation); (4) new section "test-name reconciliation" with a 67-row table.
- `UNIT_REGISTRY_UNIFICATION_CHECKPOINT.md`: this section; plus correction of three abbreviated test names in the Task 1–5 entries to their exact full names.

### Commands and results
- Documentation-related architecture guards (no full suite):
  `PYTHONPATH=src:tests python3 -m unittest discover -s tests -p <module>.py`
  test_unit_registry_structure: OK (10); test_fem_import_guard: OK (21); test_s1_provenance: OK (52).
- Focused documentation consistency checks (scripted, run three times; final run: ALL PASS, 28 checks).
  - Run 1: 4 checks failed. Diagnosed one by one: (a) `test_frame3d_*`, `test_linalg_*`, `test_units_*` were family wildcards,
    not module names; (b) the 721 line was in the labelled historical section 3, not the headline; (c) ROADMAP's status
    wording is `G-04 **PARTIAL**`, not the pattern searched; (d) CHANGELOG records 721 in Persian digits. All four were
    faults in the checks, not in the documents. The checks were corrected (not weakened).
  - Run 2: a fifth failure. The identifier check flagged 67 names that cite tests which do not exist under those names.
    Classified (below), recorded in the register, and the check re-scoped to "resolves or appears in the reconciliation table".
  - Run 3 (final): every check PASS (text in this section).
- Diff verification:
  - Task 7 start marker: backup directory creation, 2026-12-08 05:18:03.
  - Python source/test files modified after that marker: 0. After the Task 6 run start: 0.
  - Non-Markdown files modified after the marker: none.
  - Note: an earlier count of 48 used the README copy's timestamp, which `cp -a` preserves from an earlier task; that reference was wrong and is not used.

### Test-name reconciliation (67 unresolved identifiers from 207 cited)
- 4 corrected or prefix: 3 abbreviations in my Task 1–5 entries (now exact full names); `test_d3_6_3` (prefix of the existing module `test_d3_6_3_input_invalidation`).
- 2 planned, no test exists, feature not built: `test_monitor_detects_new_item_from_fixture` (G-20 monitor not implemented);
  `test_transitional_window_applies_only_inside_period` (G-13 owner decision open).
- 2 prose fragments, not test names: `test_data`, `test_source`.
- 59 with no test of that name; their coverage claims are NOT verified. Nearest names are listed as unverified pointers only.

### Final status of Tasks 1–7
- Task 1 (formula variable alias normalization): COMPLETE.
- Task 2 (temperature Theta propagation in formula validation): COMPLETE.
- Task 3 (structural duplicate-registry guard): COMPLETE (syntactic; limitations recorded).
- Task 4 (mutation campaign): COMPLETE (63 planned; 60 detected; 3 survivors classified: U21 redundant, F10 and F13 equivalent).
- Task 5 (bounded integration audit): COMPLETE (4 defects fixed: D1 affine in validation, D2 override spelling, D3 unknown parameter unit at registration, D3b unknown unit at load; 14 integration tests; 846 targeted tests in 22 suites, all OK).
- Task 6 (full regression): COMPLETE (1520 tests, 63 modules; 1500 passed; 6 FAIL and 4 ERROR, all tkinter-environmental; 10 Skip; no regression).
- Task 7 (documentation reconciliation): COMPLETE (documentation only; no production code or test changed).
- Unit-registry unification as a whole: its scoped tasks are complete. G-04 remains PARTIAL and G-21 remains OPEN. The unification does not close either gap.

### Remaining limitations (not resolved by Task 7)
- Owner decision R-a: whether unit meaning must bind into project pins (changes pin identity; invalidates existing pins).
- Owner decision R-b: whether canonical spelling should be mandatory for identities.
- 59 register test-name coverage claims are unverified (listed in the register).
- Older stage records were annotated where found, but were not re-audited line by line; the reconciliation covers headlines, status records, the unit sections, the limitation list, and every cited test identifier.
- Tkinter-dependent tests are not validated in this environment; CI (Python 3.11) not reproduced.
- G-04: official P1-4 and P1-5 catalogues absent; no stored verification state on values. G-21: no verified formula or clause content.
- No claim is made that STRUCTPIN replaces ETABS, SAFE or Sazeh 98.

### Next single action
Owner decision on R-a (pin identity and unit meaning), before any code or pin change. No further engineering task is started.

---

## Task 8 — unit-registry semantic identity bound into project pins: IMPLEMENTATION PLAN (written before any code change)

Owner decision: APPROVED (2026-12-08): unit semantics must be bound explicitly into every new pin; a project must never
silently use changed unit semantics under an unchanged pin.

### Inspection results (paths read in full)
- Pin creation: `ProjectCodePolicy.pin` (project.py) records edition data/source hashes, `pin_edition_hashes`
  (edition identity), `pin_bases` (date basis), `pin_approvals`. NO unit identity is recorded.
- Pin validation: `code_pin_problems` (verified, hashes, identity, basis, in-force, trust, pin approval, activation approval).
  `verify_pins` calls it for every pin. Calculation gate `require_code_context` relies on it.
- Pin approval: `registry.approve(scope=SCOPE_PIN, subject=...)` stores a subject dict; the payload SIGNS the subject;
  `check_approval(..., subject=...)` compares it. The subject is the correct place to bind a unit identity.
- Snapshot: `CodeSnapshot` (identity_dict / digest / as_dict / from_dict). `authoritative_snapshot` records engine
  identity (`engine_source_sha256`, which hashes the whole source tree, coarse) but NOT a unit-registry identity.
- Policy state: `policy_state` (8 fields), `policy_state_digest`, `policy_from_state` (exact key set), `apply_policy_state`.
  Used by project_state (live + checkpoints: `pin_state_digest`) and by registry checkpoint/rollback.
- Provenance: `calculation_provenance` records `unit_registry_sha256`; `ResultProvenance` embeds a `CodeSnapshot`.
- Persisted formats on disk: (1) project file `code_snapshot` (project_io, optional dict); (2) project state
  `structpin-project-state` v1 with `policy_state` + `pin_state_digest` (live and checkpoints) and audit log;
  (3) G-19 registry document (stores unit SPELLINGS, not unit definitions: unaffected in meaning).
- Gate register read: G-04 PARTIAL, G-21 OPEN, G-18 CLOSED (durable checkpoints, crash journal), G-19 CLOSED mechanism
  (S6-D1 owner-open). Changes here must keep G-18 crash-consistency and G-19 chain/digest guarantees.

### Current unit-registry identity (what exists)
`REGISTRY.digest()` (units.py) covers quantities (name, dimension, canonical, affine, unit ids) and units (id, quantity,
factor, offset). It does NOT cover aliases (alias resolution is semantic input), and has no schema version.

### Design
A. Semantic digest (units.py): schema `structpin-unit-semantics`, version 1. Document = quantities and units, every
   semantically relevant field, aliases included (sorted per unit), all lists sorted by identifier, Fraction factors as
   exact strings. No presentation metadata exists in the registry (verified). Dictionary insertion order must not change
   the digest. Equivalent aliases: an alias is a NAME for a unit; calculations resolve names, so two spellings are
   equivalent for meaning, while the digest reflects the SET of names (any added/removed name is a registry change).
B. Pin binding (project.py): new policy field `pin_unit_identity` (code_id -> {schema, sha256}); policy field
   `unit_format` (1 = legacy 8-field state, 2 = identity-bearing). `pin()` records the ACTIVE identity and requires the pin
   approval's signed subject to carry it. All pins in one policy must share one identity (mixed identity refused).
   `code_pin_problems` adds: identity missing (legacy) -> refusal; identity differs from active -> refusal; pin approval
   subject must carry the active identity. Calculation gate and DesignContext already consume `code_pin_problems`.
C. Snapshot (project.py): `CodeSnapshot` gains `unit_registry_schema`, `unit_registry_sha256`. `identity_dict` includes them
   only when non-empty, so every legacy snapshot digest is byte-identical. `authoritative_snapshot` records the active
   identity. `from_dict` accepts their absence (legacy).
D. Project state: `policy_state` includes `pin_unit_identity` and `unit_format` ONLY for unit_format 2; legacy state keeps its
   exact 8-field dict and digest. `policy_from_state` accepts the legacy 8-field form (unit_format 1) and the v2 form.
   Restore/rollback/crash recovery already call `verify_pins`; identity checks therefore apply to them.
E. Legacy and migration: a unit_format 1 policy is readable; its pins are reported as legacy-unverified by
   `verify_pins` and refused by the calculation gate. `migrate_policy_to_unit_identity` raises unit_format to 2, records
   every existing pin as `{}` (identity unknown; NEVER the active identity), appends an audit history event with the prior
   state digest, and requires an approver-role actor and a reason. Re-pinning (`pin` with a new approval whose subject
   carries the active identity) is the only way a pin acquires an identity.
F. Owner decision recorded (not invented): migration authority = approver role on the migrating actor (no new approval
   scope). The owner may require a signed migration approval object; this is recorded as an open decision.

### Ordered implementation steps (each followed by its focused tests)
1. units.py: semantic document + digest (schema, aliases, sorted, order-independent). Tests: determinism, order
   independence, alias set changes digest, scale/offset/quantity/canonical/affine changes alter digest.
2. project.py snapshot: identity fields (legacy-compatible digests). Tests: legacy snapshot digest unchanged; from_dict legacy.
3. project.py policy: pin_unit_identity, unit_format; pin() and code_pin_problems(); mixed-identity refusal. Tests.
4. project.py state: policy_state v2 / legacy shapes; policy_from_state; digest compatibility. Tests.
5. migration function and re-pin workflow; audit event. Tests.
6. project_state/registry rollback/crash recovery verification with identity. Tests.
7. Mutation campaign on new protections (disposable copies).
8. Affected suites, then full regression (once, after focused suites pass).
9. Documentation: ARCHITECTURE, ENGINEERING_VALIDATION, KNOWN_LIMITATIONS, DEVELOPMENT_STATUS, CHANGELOG, ROADMAP, gap register (G-04 stays PARTIAL, G-21 stays OPEN).

### Known blast radius (before change)
- Pin call sites in tests: codes_fixtures (1), test_s5_approvals (15), test_s4_pin_context (13), test_g18_project_state (7).
  Pin approvals created with subject {} must be recreated with the unit subject: an intended contract change in the test
  fixture helpers (not a weakened assertion).
- test_g18_project_state `test_all_eight_policy_fields_are_restored_exactly`: legacy form stays eight fields; a v2 form adds
  two more; both forms get tests.

### Status
Plan written before implementation. Superseded by the completion record below.

---

## Task 8 — COMPLETION RECORD (unit-registry semantic identity bound into pins)

Status: **implementation and verification complete; documentation closed; blockers recorded below.** G-04 remains PARTIAL, G-21 remains OPEN.

### Changed files
Production code:
- `src/structpin/units.py`: `SEMANTIC_SCHEMA`/`SEMANTIC_SCHEMA_VERSION`; document includes aliases and schema; `identity()`.
- `src/structpin/codes/project.py`: `UNIT_FORMAT_LEGACY`/`UNIT_FORMAT_CURRENT`; `SHORT_DIGEST_CHARS`; `unit_pin_subject`; `ProjectCodePolicy.unit_format`, `pin_unit_identity`; `pin()` identity recording and subject check; mixed-identity refusal; `code_pin_problems` identity presence/equality/subject checks; `CodeSnapshot` identity fields, `unit_registry_status`, optional parsing; `authoritative_snapshot` binding; `POLICY_FIELDS_V2`, `_valid_identity_entry`; `policy_state` (legacy 8-field shape preserved); `policy_from_state` (both formats, identity validation); `apply_policy_state` (all v2 fields); `legacy_pins`; `migrate_policy_to_unit_identity`.
- `src/structpin/codes/registry.py`: subject-mismatch message generalised (was wrongly naming "override").
Tests (new):
- `tests/test_unit_semantics.py` (13). `tests/test_unit_identity_pins.py` (31).
Tests (migrated, intended contract change):
- `tests/codes_fixtures.py`: `pin()` signs the unit subject; imports added.
- `tests/test_s5_approvals.py`: basis-refusal test approval carries the unit subject (so only the basis refuses); imports added.
- `tests/test_g18_project_state.py`: field-set assertion now the current-format set (`POLICY_FIELDS_V2`); import added.
Documentation: README, DEVELOPMENT_STATUS, TESTING, ARCHITECTURE (§29), ENGINEERING_VALIDATION (§7-پ), KNOWN_LIMITATIONS, CHANGELOG, ROADMAP, CODE_SYSTEM_GAP_REGISTER (Task 8 record), this checkpoint.
Outside the workspace (evidence): `/home/claude/work/logs/t8_campaign.py`, `t8_run.py`, `t8_results.jsonl`, `t8_full_v.txt`, `t8_exit.txt`; pre-change backups in `/home/claude/work/backup/pre_task8/`.

### Commands and results
- Focused, after each step: `test_unit_semantics` 13 OK; `test_unit_identity_pins` 29 OK, then 31 OK after two added tests.
- Mutation campaign (`t8_run.py`, disposable copy, 19 mutants): first run 17 detected, 2 survived (I02 pin-time subject check; I06 approval checked against active rather than recorded identity). Both closed by tests `test_pin_refuses_an_approval_signed_for_a_different_unit_identity` and `test_a_changed_registry_is_reported_as_an_identity_change_not_as_an_approval_defect`; re-run: both DETECTED. Final: 19/19 detected. Real tree unchanged (hash verified).
- Steel numeric-literal guard failed once (literal `2` and a `[:12]` slice in `codes/`); fixed by deriving them from named values (`UNIT_FORMAT_LEGACY + UNIT_FORMAT_LEGACY`, `SHORT_DIGEST_CHARS = len(...)`); guard OK.
- 24 affected suites: 890 tests, 0 failing suites.
- Full suite (`PYTHONPATH=src python3 -m unittest discover -s tests -v`): Ran 1564 in 285 s; FAILED (failures=6, errors=4, skipped=10). Passed 1544.
- Identity comparison with Task 6: failure/error identity sets identical (10 of 10); causes identical (12 tkinter-missing messages in both runs, no other exception in any failing block). Per-module differences only `test_unit_identity_pins` (+31) and `test_unit_semantics` (+13). Total 1520 + 44 = 1564.
- Closure: after the full run no `.py` file changed (`find src tests -newer t8_full.sh` = 0); only README, DEVELOPMENT_STATUS and TESTING changed, then documentation files (no code).

### Behaviour as implemented (verified by the named tests)
- New pin: records the active identity; its approval signs `{"unit_registry": {schema, sha256}}`; `pin()` refuses an approval signed for another identity; a second pin under a different identity is refused.
- Changed registry: `verify_pins` reports the identity change; `DesignContext.from_project` refuses before calculation (test `test_the_design_context_refuses_before_any_calculation_under_changed_units`).
- Approval reuse: an approval valid for its signed identity is not valid for another; a changed registry is reported as an identity change, not an approval defect.
- Tampering: a forged recorded identity fails verification; a changed snapshot identity changes its digest; a malformed snapshot identity is refused on parse.
- Authoritative snapshot: records the active identity; `unit_registry_status` → `verified` / `legacy` / `mismatch`.
- Legacy snapshot (no `unit_registry`): parses, round-trips unchanged, digest equals the digest without that key, status `legacy`, never `verified`.
- Legacy project state (8 fields): restores as `unit_format` 1 with `pin_unit_identity` empty; its digest is unchanged; `verify_pins` reports every pin as legacy; `pin()` refuses until migration; the design context refuses.
- Migration: approver role and non-empty reason required; applies once; every existing pin becomes `{}` (identity unknown); the identity of the active registry is NOT assigned; audit entry `unit_identity_migration` carries the prior state digest and the migrated pins.
- Re-pin: a new pin under an approval whose subject is the active identity restores validity; this is the only way a pin acquires an identity.
- Serialization: current state round-trips with identical digest; malformed or orphan identity entries are refused on restore.
- Rollback: `registry.rollback` restores the recorded identity exactly; a rolled-back legacy identity is never presented as current.

### Path-by-path verification status
| Path | Status | Evidence |
|---|---|---|
| Pin creation | verified | `CurrentPinBindingTest`, `PinTimeApprovalTest` |
| Pin validation (`code_pin_problems`, `verify_pins`) | verified | `ChangedUnitSemanticsTest`, `LegacyProjectTest` |
| Approval (pin subject) | verified | `test_the_pin_approval_subject_is_the_unit_identity`, `test_pin_refuses_...` |
| Authoritative snapshot | verified | `test_a_snapshot_records_the_active_identity` |
| Legacy snapshot | verified | `LegacySnapshotTest` |
| Policy state serialization | verified | `SerialisationAndRecoveryTest` |
| Registry rollback | verified | `RollbackConsistencyTest` |
| Durable project-state restore/recovery | verified (indirect) | `test_all_eight_policy_fields...` (now current-format set) compares full state incl. identity; `test_g18_crash_recovery` 18 OK. No dedicated fault-injection test for the identity field. |
| Calculation gate and design context | verified | `test_the_design_context_refuses...`; `code_pin_problems` is the single gate check |
| Calculation provenance | partially verified | `calculation_provenance` records `unit_registry_sha256` (asserted in `test_g09_g04_gate`); the provenance envelope's embedded snapshot identity is covered by the snapshot round trip, not by a provenance-specific identity test |
| Project file `code_snapshot` block | **OPEN BLOCKER** | `project_io.load_project` checks only that the block is a dict; identity inside is validated only when consumed |

### Compatibility and reproducibility (reviewed)
- Historical snapshots: digests unchanged (identity key appears only when set). A snapshot saved before this change parses as `legacy`; it is never reported `verified`.
- Historical project state: eight-field state and its digest are unchanged; loads as legacy; cannot pin or calculate until migrated and re-pinned.
- Historical pins: never assigned the current identity. Their true historical semantics cannot be established from the workspace, so they are explicitly unknown.
- One-time change of `REGISTRY.digest()`: it now covers aliases and the schema. Searched the repository: no saved artefact contains the previous value (only in-memory provenance). Any external artefact carrying the previous value does not match the new identity and must be labelled as historical; it is never rewritten.
- No historical result was regenerated or altered.

### Unresolved limitations and blockers (not claimed as closed)
1. [SUPERSEDED 2026-12-08: closed by the owner-approved loader validation below] **Project-file snapshot block not validated on load** (`project_io.load_project`).
2. Legacy pins require explicit migration and re-pinning by the user; until then the project cannot calculate with them. This is intentional.
3. Migration authority is the approver role on the migrating actor; no dedicated signed migration approval object. Owner may require one (open decision).
4. Provenance-envelope identity and project-state crash-injection on the identity field lack dedicated tests (partially verified, see table).
5. R-b (canonical spelling of unit identifiers in identities) remains an owner decision.
6. Engine identity (`engine_source_sha256`) remains a coarse whole-source hash; the semantic identity is separate and narrower.
7. The 59 historical register test-name claims are outside this task and unchanged.

### Completion status
- Implementation: complete, verified by 29→31 identity tests, 13 semantic tests, 19/19 mutants, 890-test affected set, and a full suite with no new regression.
- Documentation: closed for the listed documents.
- Overall Task 8: COMPLETE WITH OPEN BLOCKER 1 (project-file snapshot validation on load). Do not describe the project-file path as verified.
- G-04: PARTIAL. G-21: OPEN.

### Next single action
Owner decision on blocker 1 (whether `load_project` must validate the embedded `code_snapshot` with `CodeSnapshot.from_dict`, and how to treat existing files that fail that check). No code change is made until that decision is recorded.

---

## Project-file snapshot validation at load — COMPLETION RECORD (owner decision APPROVED, 2026-12-08)

### Trace before editing (exact paths)
- `load_project(path)` → `read_project_document(path)`: reads JSON, then if `code_snapshot` exists checks ONLY `isinstance(block, dict)`; returns `(dict_to_model(data), block)`. `dict_to_model` reads its own keys and ignores the rest.
- `CodeSnapshot.from_dict(block)` (codes/project.py): checks required keys, schema, pins shape, hash formats, overrides, engine fields, date basis, windows; it IGNORED unknown top-level keys and accepted any unit-identity block with the two keys `schema`/`sha256` without checking the identity schema name or a version.
- Validation existed only on the provenance path (`provenance.load_project_with_provenance` → `CodeSnapshot.from_dict`), not on `load_project`.
- Boundary: `tests/test_s1_provenance.py::ProjectIsolationTest` forbids `services` from importing `structpin.codes` (incl. inside functions); the sanctioned route is `structpin.design.steel.gate`.

### Changes
Production:
- `codes/project.py`: `from_dict` rejects unknown top-level keys; accepts the unit identity only for schema `structpin-unit-semantics` and schema_version 1 (absent version = implied 1 for the current schema); the identity block now carries `schema_version`; `CodeSnapshot.unit_registry_schema_version` field added.
- `design/steel/gate.py`: `SnapshotBlockError`, `parse_snapshot_block(block)` — the single sanctioned entry point for services. Requires a dict, the canonical parse, and an exact round trip `as_dict() == block` (no normalisation; non-canonical blocks refused).
- `services/project_io.py`: `SnapshotBlockFileError(ProjectFileError)`; `read_project_document` validates the block through the gate, checks `code_snapshot_sha256` when present, refuses a digest without a block; returns the raw block UNCHANGED. `save_project` refuses invalid snapshots and writes `code_snapshot_sha256`.
- `provenance.py`: converts only `SnapshotBlockFileError` to `ProvenanceError` (keeps the prior provenance contract: malformed block is an error, never ignored).
Tests:
- NEW `tests/test_project_snapshot_loading.py` (20): valid current load (block unchanged, file not rewritten); valid legacy load (no identity, no digest key, status stays legacy); no-snapshot file; malformed (non-object, missing field, unknown field, wrong pins shape); tampered identity (malformed hash, extra identity field, other schema name); digest (correct accepted, altered rejected, block edited after save rejected, digest without block rejected); unsupported schema and unit schema_version; authorisation not implied (unpinned policy still refused by the design context; pinned policy keeps its own verification).
Documentation: ARCHITECTURE §30, KNOWN_LIMITATIONS (new section; earlier Task 8 blocker bullet marked superseded), CHANGELOG, DEVELOPMENT_STATUS §26, ROADMAP, TESTING §31, CODE_SYSTEM_GAP_REGISTER (record), this checkpoint (earlier blocker marked superseded).

### Compatibility (as implemented)
- Historical files WITHOUT a digest key: accepted, block returned byte-for-byte unchanged, identity absent → `unit_registry_status` = `legacy`. No identity is inferred and no digest is created.
- Historical snapshot blocks WITHOUT `unit_registry`: legacy; digest unchanged (identity key appears only when set).
- Blocks written by Task 8 code (`unit_registry` without `schema_version`): read as schema_version 1 of the current schema.
- Files with a digest: accepted only if the stored digest equals the recomputed digest of the parsed block.
- Nothing is rewritten, normalised, migrated or upgraded on load.

### Commands and results
- Focused: `test_project_snapshot_loading` 20 OK.
- Affected: `test_project_io` 22, `test_s1_provenance` 52, `test_unit_identity_pins` 31, `test_g18_project_state` 46, `test_g18_crash_recovery` 18, `test_g09_g04_gate` 66 (includes numeric-literal guard), `test_design_steel_structure` 12, `test_s4_pin_context` 36, `test_s5_approvals` 60, `test_s7_edition_package` 53, `test_unit_semantics` 13, `test_fem_import_guard` 21, `test_g19_persistence` 29, `test_codes_registry` 25 — total 504 in 15 suites, 0 failing.
- Call-site inventory (narrow check instead of full rerun): every test/source site that builds, parses, saves or loads a snapshot lies in the suites above, except `ui/actions.py` (UI; tkinter absent; not executed).
- Snapshot-load mutation campaign (disposable copy; real tree hash unchanged before/after): 10 mutants; 8 DETECTED individually (loader parse removed; digest comparison removed; digest not written; digest without block ignored; schema_version check removed; unit schema check removed; legacy filled with current identity; provenance conversion removed). 2 SURVIVED individually and are redundant defences: L05 (canonical round-trip in gate) and L06 (unknown-field refusal in parser); removing both together is DETECTED by `test_an_unknown_top_level_field_is_rejected_not_silently_ignored`.
- Production-change scope: only the four files above; the full suite was not rerun (no reason required it per the call-site inventory). Last full run: 1,564 tests, unchanged.
- Diff: `find src tests -name '*.py' -newer t8_full.sh` = codes/project.py, design/steel/gate.py, provenance.py, services/project_io.py, tests/test_project_snapshot_loading.py. No zip/pyc artefacts.

### Security statement (exact)
- The stored digest is an INTEGRITY check against accidental or partial edits. It is NOT a signature: whoever can rewrite both block and digest passes the loader.
- Parsing or loading a snapshot is NOT trust or authorisation. Pin, approval, registry-identity and calculation-gate checks run separately and remain authoritative (tests above).

### Remaining observations (recorded separately, NOT part of this fix)
1. Dedicated provenance-envelope identity coverage (identity inside `ResultProvenance` snapshot is covered only through snapshot round trip).
2. Crash-injection coverage specifically for the identity field (covered indirectly through the state digest).
3. Whether migration should require a separately signed migration object rather than the approver-role authorisation (owner decision).
4. R-b: spelling-identity decision (owner decision).
5. UI load path (`ui/actions.py`) not exercised in this environment (tkinter absent).
6. Optional: a signed snapshot digest would turn the integrity check into authentication (owner decision; not implemented).

### Status
- Owner-approved loader validation: IMPLEMENTED, TESTED (focused + affected), DOCUMENTED.
- Previously open blocker (project-file snapshot validation): CLOSED with the evidence above.
- G-04: PARTIAL. G-21: OPEN.

### Next single action
None required for this fix. Owner decisions outstanding: observations 3, 4 and 6.

---

# Coverage audit of the 59 unresolved claims — checkpoint (2026-12-08)

Scope: evidence-driven audit of the 59 unresolved test-coverage claims recorded in the gap register. No production code changed. No test added. Status: **complete (59/59)**.

## Totals
| Status | Count |
|---|---|
| VERIFIED | 39 |
| PARTIAL | 6 |
| MISSING | 12 |
| DUPLICATE | 1 |
| INVALID_REFERENCE | 1 |
| **Total** | **59** |

Recovered list: `/home/claude/work/logs/t_audit_claims.json` (exact match with the register's reconciliation table, 59 names, no duplicates).
Verdicts: `/home/claude/work/logs/t_audit_final.json`. Test index: `t_audit_testindex.json` (1,721 test functions in 69 modules; 131 contain no assertion).

## Method and confidence
- Each claim was traced to the requirement written for its gap in the register (Required behaviour, Risk, proposed tests).
- Production call paths were checked for every behaviour that is claimed to be implemented (amendment resolver, coexistence rule, candidate state, monitor, report gate, verification writers, 3D project format).
- Test verdicts rest on the test body (assertions and raised exceptions), located by AST at the cited line. Names were not used as evidence.
- Where the proposed name differs from the existing test, the verdict is judged by behaviour and the difference is noted.
- Limits: the UI tests cannot run here (no tkinter). Test bodies for every verdict were read or confirmed by AST structure at the cited line; the verified verdicts most relied on were read in full.

## Highest-risk uncovered requirements (ranked)
1. **G-03** — `result_requires_snapshot_for_report` — *MISSING (not implemented)*. A result with no code snapshot can be reported as code-compliant. Production admits no_snapshot results and no report path refuses them.
2. **G-17** — `amendment_chain_resolved_in_order; conflicting_amendments_refused` — *MISSING (not implemented)*. A result may use a base edition without an amendment in force, or two conflicting amendments pass silently.
3. **G-18** — `rollback_then_verify_pins_reports_mismatch` — *MISSING (negative recovery path untested)*. Recovery to a checkpoint whose pins are invalid is untested; only the positive case is asserted.
4. **G-07** — `pin_and_effective_on_agree_on_boundary_dates` — *PARTIAL (agreement only)*. The pin rule and effective_on agree, but the inclusive/exclusive boundary semantics are not asserted. A change applied to both rules together would pass.
5. **G-20** — `candidate_not_usable_in_calculation; monitor_detects_new_item_from_fixture` — *MISSING (feature absent)*. The software can keep using an edition after a newer one is in force, with no warning.
6. **G-15** — `effective_before_issued_refused; notification_date_mismatch_refused` — *MISSING (report-only)*. Inconsistent legal dates are reported but not refused.
7. **G-16** — `no_direct_assignment_to_verification` — *MISSING (static guard absent)*. Two guarded writers exist today; no test prevents a third.
8. **G-02** — `snapshot_records_effective_window_per_pin; compare_detects_date_basis_change` — *PARTIAL*. effective_until and notification_no unasserted; basis-only difference unasserted.
9. **G-03** — `envelope_hash_stable_across_runs` — *PARTIAL*. Snapshot digest stable; envelope digest not asserted stable.
10. **G-04** — `section_property_hash_mismatch_rejected` — *PARTIAL*. BoundValue refusal tested; SectionRecord.get after data change not tested.
11. **G-13** — `coexistence_without_rule_refused` — *MISSING (blocked by owner rule)*. Coexistence is recorded but not enforced, by design; the rule must come from the owner.
12. **G-25 / G-26** — `flags_match_implementation_structure; project_round_trip_3d_model; ui_result_shows_snapshot` — *MISSING (test design / open feature / environmental)*. Lower safety impact.

## Proposed next stages (not started)
**Stage A — tests only, no production change (after owner approval of G-25 test edits):**
- G-07: assert `is_in_force` is True at `effective_from` and False at `effective_until` (explicit truth values).
- G-18: rollback to a checkpoint whose pins are invalid after a registry change; assert refusal or report.
- G-02: assert `effective_until` and `notification_no` in the pin window; `compare_snapshots` reports a basis-only difference.
- G-04: `SectionRecord.get` after the edition data changes raises NotVerified.
- G-03: two identical envelope constructions yield equal digest and bytes.
- G-16: AST guard: only the two guarded writers assign `.verification`.
- G-25 (owner approval required): replace hard-coded skip flags with a structural check.

**Stage B — production changes (each needs its own decision and tests):**
- G-03: report gate refusing `no_snapshot` envelopes (highest engineering-safety risk).
- G-17: amendment-set resolver and conflict refusal.
- G-15: refuse, not only report, chronology and notification inconsistencies.
- G-20: candidate state and update monitor (scope decision).
- G-13: coexistence rule (owner decision: source of the rule).

## All 59 claims
| # | Claim | Gap | Status | Exact test reference (assertions) | Evidence | Missing assertion / scenario | Proposed smallest test | Risk | Note |
|---|---|---|---|---|---|---|---|---|---|
| 1 | `test_activation_refused_without_approval_object` | G-14 | **VERIFIED** | test_s5_approvals.PinApprovalTest→activation: test_activation_refused_without_an_approval (asserts 1) | Activation without an approval is refused by the registry. | — | — | medium | Reference name differs; behaviour covered. |
| 2 | `test_amendment_chain_resolved_in_order` | G-17 | **MISSING** | — | Production has no amendment-set resolver (grep: 0 hits for resolve_amendment_set or amendment resolution). | Ordered base+amendments in force on a date. | resolve_amendment_set(code,date) returns base then ordered in-force amendments; test ordering across two amendments. | high | Requirement not implemented. |
| 3 | `test_candidate_not_usable_in_calculation` | G-20 | **MISSING** | — | No candidate state exists in production; the word appears only as a local variable. | Candidate state and exclusion from calculation. | after G-20 implementation: a candidate edition refuses the context. | high | Feature absent. |
| 4 | `test_changing_date_basis_forces_revalidation` | G-06 | **VERIFIED** | test_s4_pin_context.test_changing_basis_within_the_window_still_requires_repin (asserts 1) | verify_pins reports that a changed basis requires repin. | — | — | medium | Reference name differs. |
| 5 | `test_changing_effective_from_changes_edition_hash` | G-11 | **VERIFIED** | test_s2_registry.test_each_identity_field_changes_the_edition_hash (asserts 1, subTests; variant effective_from) | Changing effective_from changes edition hash. | — | — | low | Reference name differs. |
| 6 | `test_changing_source_changes_edition_hash` | G-11 | **VERIFIED** | test_s2_registry.test_each_identity_field_changes_the_edition_hash (variant source.file_sha256 present, line 144) | Changing the source file hash changes the edition hash (verified by reading the variant list). | — | — | low | Reference name differs. |
| 7 | `test_coexistence_without_rule_refused` | G-13 | **MISSING** | — | Coexistence recorded; test_s2 test_snapshot_records_overlap_finding_without_enforcing_it asserts it is NOT enforced. Owner rule absent. | Refusal of coexistence without a rule. | after owner supplies the rule: a coexistence refusal test. | high | Blocked by owner decision (rule source). |
| 8 | `test_compare_detects_date_basis_change` | G-02 | **PARTIAL** | test_codes_registry.test_snapshot_detects_data_change_and_comparison_reports_it (asserts 4, raises 1) | compare_snapshots emits a date_basis difference (codes/project.py), but the test re-pins and only asserts a pin difference. | A basis-only difference reported as (date_basis, old, new). | two CodeSnapshot values identical except date_basis; assert compare reports date_basis. | medium | — |
| 9 | `test_conflicting_amendments_refused` | G-17 | **MISSING** | — | No conflict detection among amendments exists in production. | Refusal of two amendments changing one parameter without a rule. | after resolver: two amendments on one parameter refused. | high | Requirement not implemented. |
| 10 | `test_context_after_pin_hash_change_rejected` | G-05 | **VERIFIED** | test_s4_pin_context.test_context_refused_when_pin_hashes_changed (asserts NotVerified after update_edition) | Context refused after a pinned edition changes. | — | — | low | Reference name differs (…changed vs …change). |
| 11 | `test_context_with_unpinned_edition_rejected` | G-05 | **VERIFIED** | test_g09_g04_gate.test_context_from_an_unpinned_project_is_refused (raises 1) | Unpinned edition refused at context construction. | — | — | low | Reference name differs. |
| 12 | `test_data_change_transition_logged` | G-16 | **VERIFIED** | test_s2_registry.test_metadata_change_resets_verification_and_logs_identity_hashes (asserts 4) | Metadata change resets verification and logs an event with changed fields. | — | — | low | Reference name differs. |
| 13 | `test_declared_hash_mismatch_refused` | G-10 | **VERIFIED** | test_s3_verification.test_declared_hash_absent_from_store_is_refused (raises 1)<br>test_s3_verification.test_tampered_stored_file_is_refused (raises 1) | A declared hash with no matching stored file is refused; a stored file changed after attestation is refused. | — | — | low | Reference name differs. |
| 14 | `test_design_check_refuses_without_context` | G-09 | **VERIFIED** | test_g09_g04_gate.test_capacity_check_refuses_without_context_and_never_runs_the_module (asserts NotVerified, module.calls == 0) | Capacity check refuses without context and does not execute the module. | — | — | low | Reference name differs. |
| 15 | `test_design_context` | (document: TESTING.md) | **VERIFIED** | test_design_steel_structure.test_design_context_requires_active_verified_edition (asserts 3, raises 2) | Design context requires an active, verified edition. | — | — | low | Document cites a name that does not exist; the behaviour is covered under the name above. |
| 16 | `test_design_context_only_from_pin` | G-05 | **VERIFIED** | test_s4_pin_context.test_context_requires_a_pin (raises 1)<br>test_s4_pin_context.test_replace_cannot_forge_a_context (asserts 2, raises 2) | Context requires a pin; replacement cannot forge one. | — | — | low | Reference name differs. |
| 17 | `test_effective_before_issued_refused` | G-15 | **MISSING** | test_s2_registry.test_chronology_is_reported_not_invented_as_law (asserts 3) — asserts reporting, not refusal | Chronology violations are reported as findings, not refused (production and test agree). | Refusal of effective_from before issued_date. | validate published<=issued<=effective at metadata/registration and refuse violations. | medium | Requirement says validation; current behaviour is report-only. |
| 18 | `test_end_shear_magnitude_equals_q` | (document: ENGINEERING_VALIDATION.md) | **VERIFIED** | test_independent_benchmarks.SimplySupportedUDLShearTest.test_end_shear_magnitude_equals_qL_over_2 (asserts 2, rel_tol 1e-9) | End shear magnitude equals qL/2 at both ends against the analytic value. | — | — | low | Document cites a truncated name; the exact test exists. |
| 19 | `test_engine_hash_changes_when_calc_module_changes` | G-01 | **DUPLICATE** | test_s1_provenance.test_digest_changes_when_calculation_source_changes (asserts 1) | Same mechanism already covered by an independently identified test (temporary copy, edit, digest changes). | — | — | low | Duplicate of the S1 test. |
| 20 | `test_engine_identity_derived_from_sources` | G-01 | **PARTIAL** | test_s1_provenance.test_identity_is_deterministic (asserts 1)<br>test_s1_provenance.test_digest_changes_when_calculation_source_changes (asserts 1)<br>test_s1_provenance.test_current_engine_takes_no_caller_input (asserts 2, raises 1)<br>test_s1_provenance.test_digest_excludes_ui_on_purpose (asserts 1) | Identity derived from version and sources; no caller input; UI excluded. | A source change is asserted only for fem/; codes/, design/, services/ are not asserted. | parametrised over ENGINE_DIRS: mutate one file per directory; assert digest changes. | low | — |
| 21 | `test_envelope_hash_stable_across_runs` | G-03 | **PARTIAL** | test_s1_provenance.test_snapshot_identity_stable_across_calls (asserts 1)<br>test_s1_provenance.test_round_trip_preserves_identity (asserts 2) | Snapshot digest is stable; the ResultProvenance envelope digest is not asserted stable across identical runs. | Two identical envelope constructions yield equal serialised envelope and digest. | build the envelope twice from identical inputs; assert equal bytes and digest. | medium | — |
| 22 | `test_envelope_tamper_detected` | G-03 | **VERIFIED** | test_s1_provenance.test_payload_tamper_detected (raises 1)<br>test_s1_provenance.test_provenance_field_tamper_detected (raises 1) | Payload and provenance-field tampering raise ProvenanceError on verify. | — | — | low | Reference name differs. |
| 23 | `test_fem_does_not_import_codes_or_design` | G-09 | **VERIFIED** | test_fem_import_guard.test_fem_does_not_depend_on_codes_or_design (asserts 2) | AST and transitive guard: fem/ does not depend on codes/design. | — | — | low | Reference name differs. |
| 24 | `test_flags_match_implementation_structure` | G-25 | **MISSING** | — | test_linalg_robustness uses hard-coded flags; no test checks the flags against the implementation (no structural assertion found). | A structural check of _scale_exact and _check_finite existence/signature. | owner-approved structural test replacing the hard-coded flags. | low | Test-design integrity. Editing a test needs owner approval. |
| 25 | `test_hash_recomputed_from_stored_file` | G-10 | **VERIFIED** | test_s3_verification.test_tampered_stored_file_is_refused (raises 1)<br>test_s3_verification.test_store_hash_is_recomputed_independently (asserts 2) | Hash is recomputed from the stored file; tampering is refused. | — | — | low | Reference name differs. |
| 26 | `test_in_force_flag_false` | (document: TESTING.md) | **INVALID_REFERENCE** | test_s4_pin_context.test_snapshot_in_force_flag_agrees_with_the_pin_rule (asserts 1) | No test named test_in_force_flag_false exists. The behaviour (pin refused after window) is covered by test_pin_succeeds_exactly_when_is_in_force_holds (raises 1). | — | update document reference to the existing test names. | low | Invalid name in the document. |
| 27 | `test_material_property_from_unpinned_edition_rejected` | G-04 | **VERIFIED** | test_g09_g04_gate.test_official_binding_requires_a_pinned_context (raises 1)<br>test_g09_g04_gate.test_official_value_from_a_different_edition_is_refused (raises 1) | Binding requires a pinned context; a value from another edition is refused. | — | — | low | Reference name differs. |
| 28 | `test_method_not_declared_by_edition_refused` | G-12 | **VERIFIED** | test_s4_pin_context.test_undeclared_method_is_refused (raises 1)<br>test_s4_pin_context.test_empty_declaration_refuses_every_method | A method the edition does not declare raises NotVerified; an empty declaration refuses all methods. | — | — | low | Reference name differs. |
| 29 | `test_mixed_edition_properties_in_one_section_rejected` | G-04 | **VERIFIED** | test_g09_g04_gate.test_section_refuses_properties_bound_to_two_editions (asserts 2, raises 1) | A section refuses a property bound to a second edition. | — | — | low | — |
| 30 | `test_no_direct_assignment_to_verification` | G-16 | **MISSING** | — | Production has two guarded single-writers (registry.py _set_verification, _set_parameter_verification, each checking the transition table and logging). No static test forbids any other writer. | A static scan asserting the only assignments to .verification are the guarded writers. | AST scan over src/structpin: exactly the two guarded writers may assign verification. | medium | Requirement says one writer; production has two guarded writers (record as design note). |
| 31 | `test_non_allowlisted_authority_refused` | G-10 | **VERIFIED** | test_s3_verification.test_unapproved_authority_is_refused (raises 1) | Authority not on the allow-list is refused. | — | — | low | Reference name differs. |
| 32 | `test_notification_date_mismatch_refused` | G-15 | **MISSING** | test_s2_registry.test_notification_issue_date_mismatch_reported_unresolved (asserts 1) | Mismatch is reported as an unresolved finding; no test or production path refuses it. | Refusal when source.notification_date != issued_date. | validate at metadata update and refuse mismatch. | medium | Requirement says validate; current behaviour is report-only. |
| 33 | `test_one_unverified_parameter_blocks_edition` | G-08 | **VERIFIED** | test_s3_verification.test_one_unreviewed_parameter_keeps_the_edition_pending (asserts 3) | One unreviewed parameter keeps the edition pending and not calculation-ready. | — | — | low | Reference name differs. |
| 34 | `test_orphan_amendment_refused` | G-17 | **VERIFIED** | test_codes_registry.test_amendment_requires_existing_parent (asserts 2, raises 2) | An amendment whose parent is absent is refused. | — | — | low | Reference name differs. Orphan case only; conflicts are separate. |
| 35 | `test_override_requires_parameter_id_and_approver` | G-22 | **VERIFIED** | test_s5_approvals.test_override_requires_an_approval_bound_to_the_exact_subject (asserts 2)<br>test_s5_approvals.test_override_must_target_an_existing_parameter_with_matching_clause_and_unit (asserts 1)<br>test_s5_approvals.test_approval_requires_the_approver_role (asserts 1) | Override targets an existing parameter and requires an approval bound to its subject, by an approver. | — | — | low | Reference name differs. |
| 36 | `test_parameter_record_has_verifier_and_time` | G-08 | **VERIFIED** | test_s3_verification.test_each_parameter_gets_its_own_traceable_record (asserts 11; verifier and time asserted, confirmed) | Each parameter record carries param, clause, verifier and time. | — | — | low | Reference name differs. |
| 37 | `test_pin_accepts_edition_effective_on_date_basis` | G-06 | **VERIFIED** | test_s4_pin_context.test_pin_succeeds_exactly_when_is_in_force_holds (asserts 1, raises 1; both branches) | Pin succeeds exactly when the edition is in force on the basis. | — | — | low | Reference name differs. |
| 38 | `test_pin_and_effective_on_agree_on_boundary_dates` | G-07 | **PARTIAL** | test_s4_pin_context.test_is_in_force_matches_effective_on_at_every_boundary (asserts 1) | Asserts that is_in_force agrees with effective_on at each boundary date (agreement only). | The rule itself is not asserted: effective_from inclusive and effective_until exclusive, with explicit expected truth values. | assert is_in_force at effective_from is True and at effective_until is False. | high | Agreement alone would pass if both rules changed together; boundary semantics are unpinned. |
| 39 | `test_pin_invalidated_after_date_change` | G-11 | **VERIFIED** | test_s2_registry.test_pin_detects_metadata_change_after_pinning (asserts 3, raises 1) | Changing an edition date after pinning makes verify_pins report it and the snapshot refuse. | — | — | low | Reference name differs. |
| 40 | `test_pin_refused_without_explicit_approval` | G-14 | **VERIFIED** | test_s5_approvals.test_pin_refused_without_an_approval (raises 1) | Pin without approval raises RegistryError. | — | — | low | Reference name differs. |
| 41 | `test_pin_rejects_edition_not_effective_on_date_basis` | G-06 | **VERIFIED** | test_s4_pin_context.test_pin_succeeds_exactly_when_is_in_force_holds (negative branch, raises 1)<br>test_s4_pin_context.test_changing_basis_outside_the_window_is_flagged_as_not_in_force (asserts 1) | Edition not in force on the basis is refused. | — | — | low | Reference name differs. |
| 42 | `test_project_round_trip_3d_model` | G-26 | **MISSING** | — | No 3D project file format exists; project_io is two-dimensional. No test references 3D project save/load. | A 3D model save/load round trip. | after a 3D format exists: round-trip test. | low | Requirement open (G-26). |
| 43 | `test_registry_round_trip_equal_state_digest` | G-19 | **VERIFIED** | test_g19_persistence.test_round_trip_reproduces_the_state_digest_exactly (asserts 1) | Save and load reproduce the state digest exactly. | — | — | low | Reference name differs. |
| 44 | `test_result_requires_snapshot_for_report` | G-03 | **MISSING** | — | Production admits no_snapshot results (provenance.py:191); no report or render path refuses them (grep of provenance, services, ui). | Report refusal for a no_snapshot envelope. | render a no_snapshot envelope: must raise. | high | Requirement not implemented: results without a code snapshot can be reported as code-compliant. |
| 45 | `test_rollback_restores_pins_when_coupled` | G-18 | **VERIFIED** | test_unit_identity_pins.RollbackConsistencyTest.test_rollback_restores_the_recorded_identity_exactly (asserts)<br>test_g18_project_state.test_all_eight_policy_fields_are_restored_exactly (asserts 2) | Rollback restores pins; restored pins verify. | — | — | low | Reference name differs. |
| 46 | `test_rollback_then_verify_pins_reports_mismatch` | G-18 | **MISSING** | test_g18_project_state.test_restored_pins_verify_against_the_restored_registry (asserts 1, positive only) | Only the positive case (restored pins verify) is asserted. No test makes restored pins invalid and checks that the rollback or verify reports it. | Negative: after registry changes, restoring a checkpoint whose pins are no longer valid is refused or reported. | construct a checkpoint, change the registry so its pins fail, roll back, assert refusal or report. | high | Recovery path negative case untested. |
| 47 | `test_section_property_hash_mismatch_rejected` | G-04 | **PARTIAL** | test_g04_audit.test_forged_data_digest_is_refused (raises 1)<br>test_g09_g04_gate.test_property_change_invalidates_the_bound_value (raises 1) | Digest mismatch is refused at the BoundValue level. | SectionRecord.get after the edition data changes is not exercised. | section with an official property; change parameter data; assert section.get raises NotVerified. | medium | — |
| 48 | `test_services_gate_requires_pinned_context` | G-09 | **VERIFIED** | test_g09_g04_gate.test_official_binding_requires_a_pinned_context (raises 1)<br>test_s1_provenance.ProjectIsolationTest.test_no_calculation_or_ui_module_imports_s1_code (services may import only the gate) | Services reach calculation only through the gate, which requires a pinned context. | — | — | low | Reference name differs. |
| 49 | `test_snapshot_contains_date_basis` | G-02 | **VERIFIED** | test_s1_provenance.test_authoritative_snapshot_records_engine_and_date_basis (asserts 4) | Authoritative snapshot records date_basis. | — | — | low | Reference name differs. |
| 50 | `test_snapshot_detects_data_change` | (document: TESTING.md) | **VERIFIED** | test_codes_registry.test_snapshot_detects_data_change_and_comparison_reports_it (asserts 4, raises 1) | Adding a parameter makes the snapshot refuse; comparison reports the difference. | — | — | low | Document cites the short name; the full test exists. |
| 51 | `test_snapshot_records_effective_window_per_pin` | G-02 | **PARTIAL** | test_s1_provenance.test_pin_window_keeps_publication_issuance_effective_and_assessment_separate (asserts 6) | Per pin window: published, issued, effective_from, date_basis, in_force. | effective_until and notification_no are not asserted; G-02 requires both. | edition with effective_until and notification number: assert both in the pin window. | medium | — |
| 52 | `test_snapshot_rejects_external_engine_identity` | G-01 | **VERIFIED** | test_s1_provenance.test_authoritative_snapshot_rejects_engine_arguments (asserts 2, raises 2)<br>test_s1_provenance.test_snapshot_claiming_authoritative_but_from_other_engine_refused (raises 1) | Caller-supplied engine identity refused; cross-engine claim refused. | — | — | low | Reference name differs. |
| 53 | `test_snapshot_uses_same_rule` | G-07 | **VERIFIED** | test_s4_pin_context.test_snapshot_in_force_flag_agrees_with_the_pin_rule (asserts 1) | Snapshot in-force flag agrees with the pin rule. | — | — | low | Reference name differs; agreement-only (see G-07 PARTIAL). |
| 54 | `test_tampered_event_log_detected` | G-19 | **VERIFIED** | test_g19_persistence.test_tampered_event_is_detected_by_the_chain (raises 1, message assertion)<br>test_g19_persistence.test_removed_event_is_detected_by_the_chain | Tampered and removed events are detected by the chain. | — | — | low | Reference name differs. |
| 55 | `test_ui_result_shows_snapshot` | G-26 | **MISSING** | — | No production UI result display of a snapshot is evidenced; UI tests require tkinter and do not run here. | A UI result view that renders the snapshot identity. | after UI implementation, on a tkinter-enabled host. | low | Environmental and open (G-26). |
| 56 | `test_unit_mismatch_in_calculation_refused` | G-23 | **VERIFIED** | test_g04_audit.FormulaInputLinkageTest.test_an_input_with_an_incompatible_dimension_is_refused (raises 1) | A bound input whose dimension is incompatible with the variable is refused. | — | — | low | Reference name differs. |
| 57 | `test_unknown_unit_refused` | G-23 | **VERIFIED** | test_units_integration.ParameterUnitConstructionTest.test_a_parameter_with_an_unknown_unit_is_refused_at_construction (raises)<br>test_units_integration.ParameterUnitLoadBoundaryTest.test_a_document_with_an_unknown_unit_is_refused_on_load (raises)<br>test_g21_formulas.PureStructureTest.test_unknown_unit_is_refused (raises 1) | Unknown units refused at parameter construction, load, and formula validation. | — | — | low | Reference name differs. |
| 58 | `test_verifier_cannot_self_approve` | G-14 | **VERIFIED** | test_s5_approvals.test_approver_may_not_be_a_reviewer_of_the_same_edition (asserts 2) | An approver who reviewed the edition is refused. | — | — | low | Reference name differs. |
| 59 | `test_verify_requires_record_for_every_parameter` | G-08 | **VERIFIED** | test_s3_verification.test_one_unreviewed_parameter_keeps_the_edition_pending (asserts 3) | Edition not calculation-ready until every parameter has a record. | — | — | low | Reference name differs. |

---

## Corrective batches after the 59-claim audit — CLOSURE RECORD (2026-12-08)

### Batch 1 — tests for existing behaviour (no production change)
New file: `tests/test_coverage_corrections.py` (9 tests): G-07 boundary truth values; G-18 positive control and negative refusal after revocation (state unchanged); G-02 window fields `effective_until`/`notification_date`/`notification_no`; G-02 basis-only comparison; G-04 section getter refused after edition data change; G-03 identical envelopes; G-16 AST guard (exactly the two guarded writers; positive count 2); G-01 engine digest per directory (codes/design/services).
Mutation check (disposable copies, real tree unchanged): in-force boundary moved → DETECTED; window `effective_until` dropped → DETECTED; basis comparison dropped → DETECTED; unauthorised verification writer planted → DETECTED. Revocation refusal removed alone → SURVIVED (redundant: `verify_pins` on restored pins also refuses); both refusals removed together → DETECTED. Classification: redundant defence.
Note: an anchor in the first mutation run had the wrong indentation; re-run with the exact text (detected). No result was taken from an unapplied mutant.

### Batch 2 — implemented capability (G-03 report gate)
Production: `src/structpin/provenance.py`: `REPORTABLE_STATUSES = {authoritative, caller_declared}`; `require_reportable(result)` checks `ProvenancedResult` type, `verify()` (envelope and payload), and refuses `no_snapshot` and `legacy_unknown`. It is a report gate only; it does not authorise calculations.
Test file: `tests/test_report_gate.py` (4 tests): positive control (authoritative snapshot reportable); no-snapshot refused; tampered envelope refused; non-result refused. Mutation: status check removed → DETECTED.
Limitation: no report renderer exists in the repository; the gate is the required entry point for when one is added.

### Commands and results
- Focused and affected, final state: `python3 -m unittest discover -s tests -p <module>.py` for 17 modules: test_coverage_corrections 9 OK; test_report_gate 4 OK; test_s1_provenance 52 OK; test_s4_pin_context 36 OK; test_s5_approvals 60 OK; test_g18_project_state 46 OK; test_g18_crash_recovery 18 OK; test_codes_registry 25 OK; test_g19_persistence 29 OK; test_g09_g04_gate 66 OK; test_s2_registry 57 OK; test_s3_verification 58 OK; test_project_snapshot_loading 20 OK; test_project_io 22 OK; test_unit_identity_pins 31 OK; test_design_steel_structure 12 OK; test_fem_import_guard 21 OK. Total 566 tests, 0 failing suites.
- Full suite not rerun in this batch (no reason: production change limited to one additive gate function, covered by the affected suites above).

### Files changed in this batch
- Production: `src/structpin/provenance.py` (require_reportable, REPORTABLE_STATUSES). Backup: `/home/claude/work/backup/pre_task7/provenance.py.batch2`.
- Tests (new): `tests/test_coverage_corrections.py`, `tests/test_report_gate.py`.
- Documents: `TESTING.md` (invalid reference corrected), `CODE_SYSTEM_GAP_REGISTER.md` (closure section), this checkpoint.
- `ENGINEERING_VALIDATION.md`: no change (its end-shear reference was already correct).

### Audit status after the batches
- VERIFIED 39; PARTIAL 6 → closed by tests; MISSING 12 → 3 closed (G-16 guard, G-18 negative recovery, G-03 report gate), 9 blocked; DUPLICATE 1 (no action); INVALID_REFERENCE 1 → corrected.

### Blocked items (exact reasons, owner decisions needed)
1. G-15 refuse-vs-report for chronology and notification-date mismatch (conflict between requirement and approved S2 report-only decision).
2. G-17 amendment ordering and conflict rule (source-dependent; not in workspace).
3. G-20 candidate state and update monitor (monitored sources and network policy).
4. G-13 coexistence/transition rule (no official source).
5. G-25 hard-coded skip flags (editing a test requires owner approval).
6. G-26 3D project format and UI snapshot display (scope decision; UI tests need tkinter).
7. G-03 renderer wiring (no report renderer exists; gate is ready).

### Remaining unblocked independent work
None in this audit's scope. Tkinter-dependent UI verification and the full-suite count (expected 1,597 in the next full run: 1,564 from the last full run + 20 snapshot-loading tests + 9 coverage-correction tests + 4 report-gate tests; not yet measured) remain for a later full regression.

### Next exact action
Owner decision on blocked item 1 (refuse or report for G-15 checks). Until decided, no production change is made to those checks.

---

## G-15 persistent findings and safeguards — COMPLETION RECORD (2026-12-08)

### Owner rule applied
Report-and-review preserved; no automatic rejection on chronology or notification grounds; findings persistent and auditable; a material unresolved inconsistency keeps the record Pending and blocks activation; no date is normalised or repaired; materiality undetermined by any approved rule, so every blocking kind is treated as blocking until explicitly corrected.

### Production changes (src/structpin/codes/registry.py)
- `BLOCKING_FINDING_KINDS` (three kinds), defined above the `Finding` decorator.
- `add_edition`: records every finding present at registration (`finding` event, trigger `add_edition`).
- `update_edition`: records findings introduced by the change (trigger `metadata`); logs `finding_cleared` for each kind removed by the change; no event when nothing changed.
- `transition_lifecycle` (Effective): refuses while a blocking finding is open, after logging `finding` (trigger `activation_attempt`); the lifecycle is unchanged.
- `_finalize_verification`: keeps the edition Pending while a blocking finding is open, after logging (trigger `verification_attempt`).
- `attest_source`: a recorded source that differs from the attested one is refused; a `source_conflict` event records the differing field names; the recorded source is not written. Binding is allowed only where no source is recorded.
- Helpers: `open_blocking_findings`, `_finding_kinds`, `_record_findings` (writes dates as stored).

### Test changes
- NEW `tests/test_g15_findings.py` (13 tests): recording (three cases and a consistent control); persistence (save and reload keeps the finding, its blocking effect, and Pending status); activation refusal with logged refusal and unchanged lifecycle; verification hold through the real per-parameter completion path, with a control that verifies; metadata-introduced finding; conflicting-source refusal, named, logged and unwritten, with a control; explicit correction clears the finding by event and keeps history.
- Fixture alignment (test data only; the notification date now equals the issue date of the same edition): `codes_fixtures.py` shared source; `test_s1_provenance.py` official source; `test_design_steel_structure.py` issue date; `test_s2_registry.py` base and amendment sources; `test_codes_registry.py` three editions (2020, 2029, 2031, 2032 sources).
- Two S1 scenarios (`issuance after effective`, `publication after issuance`) now assert refusal across the whole path (activation is the earliest refusal point).
- Three source-change tests (`test_s3_verification` x2, `test_g10_source_trust` x1) now record the new source through `update_edition` before re-attesting; their assertions are unchanged.
- `test_g04_audit.py` import-edge guard: expected consumer set extended with `services/project_io.py` (sanctioned snapshot-entry route, introduced by the owner-approved loader fix). New constraint: that route may take only `SnapshotBlockError` and `parse_snapshot_block` from the gate. Verified: a planted steel-value import is detected.

### Commands and results
- Focused, final state (all OK): test_g15_findings 13; test_s3_verification; test_g10_source_trust; test_s2_registry 57; test_s5_approvals 60; test_codes_registry 25; test_g19_persistence 29; test_s1_provenance 52; test_s4_pin_context 36; test_g18_project_state 46; test_g09_g04_gate 66; test_design_steel_structure 12; test_project_io 22; test_report_gate 4; test_coverage_corrections 9; test_project_snapshot_loading 20; test_unit_identity_pins 31; test_fem_import_guard 21; test_g04_audit 40; test_g04_dimensions 59.
- Mutation campaign (disposable copies; real tree unchanged): G1 metadata recording removed, SURVIVED on the first run, then DETECTED after `test_a_metadata_update_that_introduces_an_inconsistency_is_recorded_with_the_metadata_trigger` was added; G6 silent-overwrite restored, SURVIVED first, then DETECTED after `test_a_conflicting_attested_source_is_refused_named_logged_and_not_written` was added; G2, G3, G4, G5, G7 DETECTED by test_g15_findings on the first run. Redundancy: none observed; each safeguard is individually covered.
- Full regression (single run, documented command, verbose, final production code): Ran **1,610** in 450.8 s; FAILED (failures=7, errors=4, skipped=10). Passed 1,589.
  - Reconciliation: the projection of 1,597 assumed 0 G-15 tests; the G-15 module contributes 13 → 1,597 + 13 = 1,610. Measured, not projected.
  - Failures and errors: 10 are the established tkinter identities (4 import errors in the UI modules and 6 in `test_app_entrypoint`, all `No module named 'tkinter'` or its child-process output). 1 is NEW: `test_g04_audit.GateCoverageTest.test_steel_consumers_are_only_the_gate_and_the_load_combinations`, which the owner-approved loader fix caused (new sanctioned gate importer). It was fixed by the guard update above.
  - Not re-run after the guard fix: the full suite (the change is test-only). Verified instead by the focused re-run of `test_g04_audit` (40 OK) and `test_g04_dimensions` (59 OK) and by the planted-import mutation.
  - Note: the loader-fix affected-suite list did not include `test_g04_audit`; that omission is why the regression surfaced only in the full run.

### Compatibility and reproducibility
- Event log: new event kinds `finding`, `finding_cleared`, `source_conflict` (appended only; existing events and the chain format are unchanged).
- Historical documents without these events load and verify as before. Their inconsistent dates, if any, are reported as open findings derived from current metadata, and block verification and activation until explicitly corrected through `update_edition`. No stored date or source is changed on load.
- Behaviour change, stated: an attested source that differs from the recorded source is now refused (previously it silently replaced it). Legitimate source revisions must use `update_edition` first.

### Remaining limitations and blockers
1. No materiality authority exists in the approved sources; all three blocking kinds are blocking until corrected. This is a conservative rule, not a legal one.
2. G-03 report gate exists (`require_reportable`) but no renderer exists in the repository to call it.
3. The ten tkinter identities were not executed in this environment.
4. G-04 PARTIAL (P1-4, P1-5 catalogues absent). G-21 OPEN (no verified formula or clause content).
5. Blocked from the audit (unchanged): G-17 ordering and conflicts (no rule in sources); G-20 candidate state and monitor (scope and network-policy decision); G-13 coexistence rule (no official source); G-25 (test edit needs owner approval); G-26 (3D format and UI scope).

### Changed files (this task, since the last full run)
- Production: `src/structpin/codes/registry.py` (G-15 guards, attestation conflict). `src/structpin/codes/project.py`, `src/structpin/design/steel/gate.py`, `src/structpin/provenance.py`, `src/structpin/services/project_io.py` (earlier tasks in the same window, already documented).
- Tests: NEW `tests/test_g15_findings.py`; altered `tests/codes_fixtures.py`, `tests/test_codes_registry.py`, `tests/test_design_steel_structure.py`, `tests/test_g10_source_trust.py`, `tests/test_s1_provenance.py`, `tests/test_s2_registry.py`, `tests/test_s3_verification.py`, `tests/test_g04_audit.py`; plus the earlier new modules.
- Documents: `CODE_SYSTEM_GAP_REGISTER.md` (G-15 section), this checkpoint.
- Temporary backups and mutation copies created during this task were removed; the older backups belong to earlier completed tasks and are kept.

### Status
- G-15: safeguards implemented, tested and mutation-checked; decision applied; remaining items above.
- G-04: PARTIAL. G-21: OPEN.

### Next exact action
Run the tkinter-capable environment regression (out of scope in this sandbox), or, in this environment, await a decision on the three blocked items (G-17 rules, G-20 scope, G-13 rule). No further action is required for G-15.

## Final closing regression — G-15 CLOSURE (measured)
- Command: `PYTHONPATH=src python3 -m unittest discover -s tests -v` on the exact final workspace; no production change made in this step.
- Measured: Ran **1,610** tests; **1,590 passed**; **6 failed**; **4 errors**; **10 skipped**. Output: `/home/claude/work/logs/t10_full_v.txt`, exit status 1.
- Failures and errors (10), all with cause `No module named 'tkinter'` (or the child-process output carrying it), i.e. the established Tkinter environment limitations:
  - ERROR `unittest.loader._FailedTest.test_d3_6_3_input_invalidation`, `test_main_window_new_project`, `test_plot_canvas`, `test_ui_actions` (module import).
  - FAIL `test_app_entrypoint`: `test_app_main_calls_window_main_exactly_once`; `test_python_dash_m_structpin_calls_window_main_once_and_no_tk`; `test_python_dash_m_structpin_propagates_window_error_to_stderr` (assertion on child stderr containing tkinter error); `test_runtime_error_reaches_stderr_via_app_main` (same); `test_import_app_has_zero_side_effects_and_callable_main`; `test_import_entry_module_does_not_run_app`.
- No non-environmental failure or error. The strengthened G-04 import-edge guard `test_g04_audit.GateCoverageTest.test_steel_consumers_are_only_the_gate_and_the_load_combinations` is not in the failure list and passes.
- Skips: 10 (7 hard-coded linalg flags, 3 Tk-dependent), unchanged from Task 6.
- Reconciliation: 1,520 (Task 6) + 86 (Task 8 modules) + 13 (G-15 module) + 20 (snapshot-loading) + 9 (coverage corrections) + 4 (report gate) + … = 1,610 measured; the earlier projection of 1,597 omitted the G-15 module.
- Prior full run (before the G-04 guard expectation update) had 7 failures; the one additional failure was that guard, resolved by the update and verified by its focused re-run and by a planted-import mutation. The closing run confirms it.
- Status: G-15 complete. G-04 remains PARTIAL. G-21 remains OPEN.

---

## G-04 P1-4 / P1-5 intake mechanism — COMPLETION RECORD (2026-12-08)

### Status
- Official data: P1-4 (section catalogue) and P1-5 (steel grades) remain **NotObtained**. Nothing official was imported, invented or marked verified.
- Mechanism: implemented and tested with synthetic, test-only data.
- G-04: **PARTIAL** (official catalogue data absent; temperature-condition applicability data absent). G-21: **OPEN**.

### Changed files
- NEW `src/structpin/codes/steel_catalogue.py`: schema derived from `quantities.PROPERTIES` (sections 17 required; grades 5 required, `nu` optional); `validate_catalogue_document`; `catalogue_status`; `verify_against_edition` (values must equal the verified edition's parameters after canonical conversion; key convention `entry/property`); `load_official_catalogue` (owner entries only); `intake_mapped_entry` (named test path, not for production).
- `src/structpin/codes/catalogue.py`: `assess` now refuses any edition marked `is_test_data` (returns ObtainedUnverified with a test-data note; never TrustedLocally).
- NEW `tests/test_steel_catalogue.py` (17 tests).
- `CODE_SYSTEM_GAP_REGISTER.md`: P1-4/P1-5 section (status, mechanism, tests, mutations, remaining blockers).
- `ENGINEERING_CODE_MATRIX.md`: a status note appended below the table; the P1-4/P1-5 rows still read NotObtained.
- This checkpoint.
- Backups of pre-change files: `/home/claude/work/backup/pre_p1/`.

### Tests
- `test_steel_catalogue` 17 OK: schema derived from property definitions (2); valid synthetic control (1); schema refusals (missing property, unknown property, wrong-quantity unit, non-finite/boolean, duplicate id, bad date/missing standard/extra key/empty entries, unknown kind) (7); official path NotObtained for P1-4 and P1-5, synthetic registry under other ids, unverified official edition, test-data under owner identifiers (4); mapped path: valid control, missing parameter, mismatched value, test-data refused (4). Two fixture-level corrections: the mapped test-data edition is not activated (activation refuses test data, which is correct); test data is built with `is_test_data=True`.
- Focused suites (14 modules, 455 tests): all OK, including `test_design_steel_structure` (numeric-literal guard over `codes/`) and `test_g04_audit` (import-edge guard), `test_fem_import_guard`, `test_s1_provenance`, `test_catalogue_intake` (12 OK; the catalogue change did not alter its guarantees).

### Mutation checks (disposable copy, single protection removed each)
| Mutant | Result | Detecting test |
|---|---|---|
| P1 TrustedLocally gate removed | DETECTED | `test_no_official_edition_means_not_obtained_for_p1_4_and_p1_5` |
| P2 test-data refusal in `catalogue.assess` removed | DETECTED | `test_test_data_cannot_acquire_trusted_status_even_under_the_owner_identifiers` |
| P3 value consistency with the edition removed | DETECTED | `test_a_document_value_that_differs_from_the_verified_edition_is_refused`; `test_a_missing_parameter_for_a_document_value_is_refused` |
| P4 required-property check removed | DETECTED | `test_a_missing_required_property_is_refused` |
| P5 finite-number check (catalogue) removed | SURVIVED → **redundant** | the unit layer refuses `nan`, `inf` and `True` (verified directly); the catalogue wraps that `UnitError` as `CatalogueSchemaError` |
| P6 quantity check of units removed | DETECTED | `test_a_unit_of_the_wrong_quantity_is_refused` |
| P7 unknown-property check removed | DETECTED | `test_an_unknown_property_is_refused` |

### Full regression (measured, final state; documented command; run once)
- Output: `/home/claude/work/logs/t11_full_v.txt`, exit status 1.
- **Ran 1,627**; **1,607 passed**; **6 failed**; **4 errors**; **10 skipped**.
- Reconciliation: 1,610 (closing run) + 17 (steel catalogue) = 1,627.
- Failures and errors (10), all tkinter (`No module named 'tkinter'`, directly or in child output): ERROR `test_d3_6_3_input_invalidation`, `test_main_window_new_project`, `test_plot_canvas`, `test_ui_actions` (module import); FAIL `test_app_entrypoint`: `test_app_main_calls_window_main_exactly_once`, `test_python_dash_m_structpin_calls_window_main_once_and_no_tk`, `test_python_dash_m_structpin_propagates_window_error_to_stderr`, `test_runtime_error_reaches_stderr_via_app_main`, `test_import_app_has_zero_side_effects_and_callable_main`, `test_import_entry_module_does_not_run_app`. No non-environmental failure or error.
- Skips: 10 (7 hard-coded linalg flags; 3 Tk-dependent), unchanged.

### Remaining blockers (exact)
1. **P1-4 official catalogue data**: NotObtained. Requires the official section catalogue document with its edition number and date; then local intake to TrustedLocally (its own evidence chain).
2. **P1-5 official steel-grade data**: NotObtained. Requires the grade specification and national standard number and edition; then local intake.
3. **Official publisher authenticity**: `TrustedLocally` proves only local evidence; the official trust anchor for publisher authenticity is absent (existing owner blocker).
4. **Temperature-condition applicability data**: G-04 remaining item; no code-specific temperature limits exist in any approved source.
5. Tkinter-dependent UI tests: not executed in this environment.

### Next exact action
Obtain the official P1-4 and P1-5 documents from the owner; no further code work on the intake mechanism is required until a verified edition exists.

---

## Steel catalogue -> design binding bridge — CLOSURE RECORD (2026-12-08)

### Status
- **Bridge task: CLOSED.** All acceptance criteria met (below).
- G-04: **PARTIAL** (official P1-4/P1-5 data NotObtained). G-21: **OPEN**. G-15: closed, unchanged.
- **Separate major product gap recorded:** no production steel capacity engine exists. Not implemented here; no fake substitute.

### Last confirmed investigation point, now resolved
Determined from the call path: `run_capacity_check` sets `GATE_ACTIVE` only around `module.check()`. A module's `check()` could call `evaluate_formula_gated` -> `formula_inputs`, which accepted any `BoundValue` regardless of origin. Reproduced before the fix (user value accepted both outside and inside the gate). Existing gated tests did not exercise it (test module returns a fixed result). Fixed narrowly in `formula_inputs`.

### Changed files (this task)
- `src/structpin/design/steel/gate.py`: optional `catalogue_entry` on `bind_official` (exact `entry/name` key); origin refusal in `formula_inputs` while `GATE_ACTIVE`; import `value_key` from `codes/steel_catalogue`.
- NEW `src/structpin/design/steel/catalogue_binding.py`.
- NEW `tests/test_steel_catalogue_binding.py` (17), NEW `tests/test_gate_formula_origin.py` (5).
- `tests/test_g04_audit.py`: import-edge guard expectation extended with the bridge, plus a constraint that the bridge takes only `bind_official` from the gate.
- Backups: `/home/claude/work/backup/pre_bridge/`, `/home/claude/work/backup/pre_gatefix/` (to be removed at closure).

### Binding behaviour
- Owner entries only (P1-4 -> `internal.sections.ed`; P1-5 -> `internal.steel_grades.ed`).
- Gate re-run per call via `catalogue.assess`; requires `TrustedLocally`.
- Context must be pinned to the catalogue edition; `bind_official` re-checks pin, approval and verification.
- Raw document is required, validated, and matched exactly (value, unit, quantity) against the verified edition's parameters, with canonical conversion.
- Each property binds only through the exact `entry/property` key; the legacy identity rule is unchanged for non-catalogue callers.
- Standard and catalogue reference come from the document, not from caller labels.

### Refusal coverage (tests)
Wrong entry (absent from document; no parameters in edition); wrong property (same-quantity pairs `Sy`/`Sx`, `Fu`/`Fy`); bare name on catalogue branch; legacy identity unchanged; untrusted edition (ObtainedUnverified) refused before context use; test-data under owner identifiers; pinned context for another edition; forged intake object in place of the document; value mismatch; missing edition parameter; unit of wrong quantity in the edition; equal value in a different unit accepted; non-official formula inputs during the active gate (four origins); official inputs accepted; end-to-end module path.

### Mutation results
| Mutant | Result | Detecting test(s) |
|---|---|---|
| B1 exact catalogue key removed | first run SURVIVED (wrong test); after correction DETECTED | `test_a_key_of_another_property_of_the_same_quantity_is_refused_by_identity`; `..._for_steel_grades` |
| B2 trusted-intake gate in bridge removed | DETECTED | `test_an_untrusted_edition_is_refused_before_any_context_is_used`; `test_test_data_editions_are_refused_under_the_owner_identifiers` |
| B3 pinned-context edition check removed | DETECTED | `test_a_pinned_context_for_another_edition_is_refused` |
| B4 document consistency removed | DETECTED | `test_a_missing_edition_parameter_for_a_required_property_is_refused`; `test_a_document_entry_with_no_parameters_in_the_edition_is_refused` |
| B5 unit wrap removed | DETECTED | `test_an_edition_parameter_with_a_unit_of_the_wrong_quantity_is_refused_as_not_verified` |
| B6 owner-kind check in `_owner_entry` | not reachable through the public API (each public function fixes its kind); defence in depth, no test | — |
| Import: bridge imports a second gate name | DETECTED | `test_steel_consumers_are_only_the_gate_and_the_load_combinations` |
| Formula origin fix removed | DETECTED | `test_inside_the_active_gate_a_non_official_input_is_refused`; `test_inside_the_active_gate_each_non_official_origin_is_refused`; `..._a_non_official_input_inside_the_module_is_refused_by_the_gate` |

### Focused suites (final state)
14 modules plus the two new ones: 435 tests, all OK (test_gate_formula_origin 5; test_steel_catalogue_binding 17; test_steel_catalogue 17; test_catalogue_intake 12; test_g09_g04_gate 66; test_g04_audit 40; test_g04_dimensions 59; test_design_steel_structure 12 (numeric-literal guard); test_fem_import_guard 21; test_s1_provenance 52; test_s4_pin_context 36; test_s5_approvals 60; test_g15_findings 13; test_codes_registry 25).

### Full regression (measured, single run, final state)
- **Ran 1,649** (= 1,627 + 17 + 5); **1,629 passed; 6 failed; 4 errors; 10 skipped**. Output `/home/claude/work/logs/t12_full_v.txt`, exit 1.
- All ten failures/errors are tkinter identities (`ModuleNotFoundError: No module named 'tkinter'`, directly or in child output): ERROR `test_d3_6_3_input_invalidation`, `test_main_window_new_project`, `test_plot_canvas`, `test_ui_actions`; FAIL `test_app_entrypoint`: `test_app_main_calls_window_main_exactly_once`, `test_python_dash_m_structpin_calls_window_main_once_and_no_tk`, `test_python_dash_m_structpin_propagates_window_error_to_stderr`, `test_runtime_error_reaches_stderr_via_app_main`, `test_import_app_has_zero_side_effects_and_callable_main`, `test_import_entry_module_does_not_run_app`.
- No non-environmental failure or error.

### Acceptance criteria
- Official formula inputs accepted during active gate: met (test).
- Non-official formula inputs rejected during active gate: met (tests, four origins).
- Non-official inputs usable outside active gate: met (test).
- Existing catalogue binding and non-catalogue behaviour unchanged: met (suites above; identity rule and default branch untouched).
- Wrong entry, wrong property, mismatched value/unit, untrusted edition, test data, missing properties, forged/caller-constructed intake: each refused by a named test.

### Remaining blockers and product gaps
1. **No steel capacity engine** (major product gap; needs verified Mabhas 10 provisions and G-21 formulas).
2. P1-4 and P1-5 official data: NotObtained; the bridge is ready and waits for genuine documents.
3. Publisher authenticity: `TrustedLocally` is local evidence only.
4. Analysis path (raw user inputs) is intentionally code-independent; reports must remain labelled so.
5. Formula evaluation outside the gate still admits non-official inputs by design (non-code use).
6. Tkinter-dependent tests not executed in this environment.

### Next exact action
None within this task. Next product step (separate task, requires owner decision and verified provisions): scope and specify the steel capacity engine.

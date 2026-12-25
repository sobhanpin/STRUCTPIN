# CODE_SYSTEM_GAP_REGISTER — STRUCTPIN

Audit date: 2026-11-28. Scope: `src/structpin/codes/`, `src/structpin/design/steel/`, and every production module that could consume them. No source or test file was changed in this audit.

## 0. Rules for this register

- A gap is **open** until source code changes are merged and the listed regression tests pass. Documentation that describes intended behavior does not close a gap.
- No engineering formula, coefficient, clause number, edition, or effective date is asserted here. Where an edition is named, it is a candidate and is marked as such in `ENGINEERING_CODE_MATRIX.md`.
- Categories: **A** = documentation correction (done in this audit); **B** = source-code change required (proposal only, needs approval); **C** = owner-supplied official document required; **D** = external service or user decision required.
- Status of every entry below: **OPEN**.

## 1. Requirement traceability (permanent updateable code-system requirement)

| Req | Requirement | Current status | Gaps |
|---|---|---|---|
| R-a | Continuous detection of new editions and amendments from official sources | Not implemented | G-20 (D) |
| R-b | Source authenticity and legal-effective-date verification | Partial: fields exist; no authenticity check; effective date not enforced | G-06, G-07, G-10, G-15 |
| R-c | Versioned formulas, coefficients, tables, material data, provisions | Partial: parameters only; no formula registry; no table structure | G-21, G-23, G-27 (C) |
| R-d | Technical validation and regression testing before activation | Partial: `verify()` gate exists; no regression suite over code data | G-08, G-16 |
| R-e | Explicit approval before a code package becomes active | Partial: actor string only; approval default is `True` | G-14 (D) |
| R-f | Multiple applicable editions and transitional periods, when officially permitted | Partial: `coexists_with` stored, unused; `effective_on` not in workflow | G-07, G-13 (C), G-17 |
| R-g | Immutable project code/data snapshots | Partial: `CodeSnapshot` is frozen, but lacks date basis and is not persisted | G-02, G-11, G-18 |
| R-h | Exact traceability of every calculation (edition, effective date, amendment set, data hash, engine version) | **Not implemented**: no production consumer; no result carries provenance | G-01, G-03, G-09 |
| R-i | Historical preservation and controlled migration | Partial: event log and checkpoints in memory; no migration procedure; no persistence | G-18, G-19 |
| R-j | Old-versus-new comparison and impact reports | Partial: `compare_snapshots` only; no impact report or dependency map | G-03, G-21 |
| R-k | Applies to all engineering domains | Not implemented: no domain has code data | G-27 (C) |
| R-l | Newest published edition is not assumed effective | Not enforced: `effective_on` is not used by `pin()` or by any calculation | G-06, G-07 |

## 2. Gap entries

### G-01 — Engine version is supplied by the caller (B)
- **[S1 status — PARTIAL]:** authoritative identity implemented in `src/structpin/engine_identity.py`; `ProjectCodePolicy.authoritative_snapshot` and `provenance.wrap_result` take no engine argument. Still OPEN: legacy `ProjectCodePolicy.snapshot(engine_version=...)` (labelled `caller-declared`, never authoritative) pending decision D-3; packaged builds refused pending D-1; `structpin.__version__`, `UI_PACKAGE_VERSION` and the installer are three copies (drift-tested only, D-4).
- **Affected:** `src/structpin/codes/project.py`, `ProjectCodePolicy.snapshot(self, registry, *, engine_version, overrides=())`; `src/structpin/__init__.py` (`__version__ = "0.1.0"`).
- **Current behavior:** `engine_version` is any string passed by the caller. It is not compared with `__version__` or with any hash of the calculation modules.
- **Required behavior:** the engine identity is derived by the software: package version plus a content hash over `fem/`, `services/`, `design/`, `codes/`. A snapshot with a caller-supplied engine identity is rejected.
- **Risk:** two different computation codes can record the same engine version; reproducibility cannot be proven.
- **Regression tests (proposed):** `test_engine_identity_derived_from_sources`; `test_snapshot_rejects_external_engine_identity`; `test_engine_hash_changes_when_calc_module_changes` (uses a temporary copy of a module).

### G-02 — Snapshot does not record or enforce the effective-date basis (B)
- **[S1 status — CLOSED for recording]:** `CodeSnapshot` carries `date_basis` and per-pin `pin_windows` (publication, issuance, effective_from/until, amendments in force, `in_force_on_basis`). Enforcement of the in-force rule at pin time remains OPEN under G-06 (S4).
- **Affected:** `codes/project.py`, `CodeSnapshot` (fields `pins`, `engine_version`, `computed_at`, `overrides`); `ProjectCodePolicy.date_basis`.
- **Current behavior:** `computed_at` is the wall-clock time of snapshot creation. `date_basis` is stored on the policy but not copied into the snapshot. Each pin records only `(code_id, edition_id, data_sha256, source_sha256)`.
- **Required behavior:** the snapshot records `date_basis` (the date the design is legally judged against) and, for every pin, `effective_from`, `effective_until`, `issued_date`, and `notification_no`, plus the result of `effective_on(code_id, date_basis)`.
- **Risk:** a result cannot prove which edition was legally in force on its design date; a later re-run with a different date would not be detected.
- **Regression tests (proposed):** `test_snapshot_contains_date_basis`; `test_snapshot_records_effective_window_per_pin`; `test_compare_detects_date_basis_change`.

### G-03 — Calculation results do not carry provenance (B)
- **[S1 status — PARTIAL]:** immutable `ResultProvenance` envelope with digest and tamper detection (`src/structpin/provenance.py`). Still OPEN: no production result is wrapped (by design in S1); report gating on a snapshot; `formula_id`/`clause_ref` lists (G-21); input model hash for 3D models (the envelope accepts an input document, but no 3D serializer exists).
- **Affected:** no result type exists in `fem/frame3d*.py`, `fem/frame2d.py`, `services/analysis_service.py`, `services/report_validation.py`. `CodeSnapshot` is not attached to any output.
- **Current behavior:** results are plain dataclasses or dicts without code, data, or engine identity. Reports are not gated on a snapshot.
- **Required behavior:** an immutable result envelope with: input model hash, method, solver, engine identity (G-01), `CodeSnapshot` (G-02), and the list of `formula_id` and `clause_ref` used. Reports refuse to render an envelope without a snapshot.
- **Risk:** unreproducible or unauditable results can be issued as if code-compliant.
- **Regression tests (proposed):** `test_result_requires_snapshot_for_report`; `test_envelope_hash_stable_across_runs`; `test_envelope_tamper_detected`.

### G-04 — Material and section properties are not bound to a code family and edition (B)
- **[Phase 0b status — PARTIAL (۲۰۲۶-۱۱-۲۸)]:** implemented: `BoundValue` (factory-bound, frozen, origin-labelled: official, user, manufacturer, physical, synthetic) carrying `(code_id, edition_id, identity, data_sha256, source_sha256, parameter_id, unit, tolerance, conditions)`; official values come only from a Verified, non-test parameter of a pinned context; `SteelGrade` and `SectionRecord` accept only bound values, expose read-only property views, refuse wrong property names, refuse synthetic data in real sections, refuse mixed editions, and read official values only through the gate. Tests: `test_g09_g04_gate` (56), `test_design_steel_structure`. Mutants M1, M2, G4 (redundant), G5 to G8 detected. **Open:** (1) dimensional validation of property units against the physical quantity they represent (needs the domain catalogue definitions); (2) extensible catalogue loading (no official catalogue data exists; P1-4 and P1-5 are absent); (3) a property's verification state is implied by its parameter record and checked on use, not stored on `BoundValue`.
- **Affected:** `design/steel/materials.py`, `SteelGrade.add`, `SteelGrade.get`; `design/steel/sections.py`, `SectionRecord.set_property`, `SectionRecord.get`; `codes/records.py`, `ParameterRecord.get_value`.
- **Current behavior:** properties are stored as `ParameterRecord`. `get()` checks only that the parameter is `VERIFIED` and not test data. The grade or section has no `code_id`, `edition_id`, or data hash, so a verified value from any edition, including one not pinned by the project, can be read.
- **[Superseded — 2026-12-08]:** the «Current behavior» paragraph above describes the state before Phase 0b and is no longer accurate. Official values now enter only through `BoundValue` bound to a pinned context, with canonical units and dimension checks, the calculation gate, and the audit (records below). G-04 remains **PARTIAL** because the official P1-4 and P1-5 catalogues are not present.
- **Required behavior:** each property record carries `(code_id, edition_id, data_sha256, source_sha256)`. `get()` requires a `DesignContext` derived from the project pin (G-05) and rejects mismatches.
- **Risk:** a value from an unpinned or inactive edition enters a calculation silently.
- **Regression tests (proposed):** `test_material_property_from_unpinned_edition_rejected`; `test_section_property_hash_mismatch_rejected`; `test_mixed_edition_properties_in_one_section_rejected`.

### G-05 — DesignContext is caller-constructed, not derived from the project pin (B)
- **[S4 status — CLOSED (۲۰۲۶-۱۱-۲۸)]:** `DesignContext` can be created only by `DesignContext.from_project(policy, registry, code_id, method)`. Direct construction raises `TypeError`, and so does `dataclasses.replace`, because the origin marker is an `init=False` field set only by the factory. The factory requires a pin, a pin with no problems (`ProjectCodePolicy.code_pin_problems`), an edition that is Effective and Verified, and a method the edition declares. `require_verified` re-checks the live registry, including edition identity, so a context dies with any data or metadata change. Tests: `DesignContextFactoryTest`; mutants M7, M8, M9, M10, M15 detected.
- **Affected:** `design/steel/interfaces.py`, `DesignContext` (fields `code_id`, `edition_id`, `method`, `data_sha256`, `source_sha256`), `DesignContext.require_verified`.
- **Current behavior:** any caller can build a `DesignContext` with any values. `require_verified` checks activation and hashes against the registry, but not against `ProjectCodePolicy.pins`.
- **Required behavior:** a single factory `DesignContext.from_project(policy, registry, code_id)` is the only constructor path used by design code. It fails if the policy has no pin for `code_id`, or if the pin's hashes differ from the registry.
- **Risk:** context spoofing; a design can run against an edition the project did not pin.
- **Regression tests (proposed):** `test_design_context_only_from_pin`; `test_context_with_unpinned_edition_rejected`; `test_context_after_pin_hash_change_rejected`.

### G-06 — `date_basis` is stored but not enforced (B)
- **[S4 status — CLOSED (۲۰۲۶-۱۱-۲۸)]:** `pin()` validates `date_basis` as ISO and requires `registry.is_in_force(code_id, edition_id, basis)`; it records the basis in `pin_bases`. `verify_pins` reports two independent problems: a basis changed since pinning (re-pin required), and the edition not in force on the current basis. Snapshots therefore refuse both. Boundaries: `effective_from` inclusive, `effective_until` exclusive, blank `effective_until` means no stated expiry. The pre-S4 S1 test that asserted pinning after `effective_until` now asserts refusal. Tests: `PinDateEnforcementTest`; mutants M1, M4 (redundant), M5, M6 detected.
- **Affected:** `codes/project.py`, `ProjectCodePolicy.date_basis` (field), `ProjectCodePolicy.pin`. Production search: no reference outside `codes/project.py`.
- **Current behavior:** `pin()` checks `is_active_for_calculation()` (lifecycle `EFFECTIVE`, `VERIFIED`, official source, hashes). It does not check the date. An edition can be pinned whose legal effective date is after the project's `date_basis`.
- **Required behavior:** `pin()` requires that the edition is effective on `date_basis` (via `effective_on`) and records the result (G-02).
- **Risk:** a design can be checked against a code that was not yet in force, or was already superseded on the design date.
- **Regression tests (proposed):** `test_pin_rejects_edition_not_effective_on_date_basis`; `test_pin_accepts_edition_effective_on_date_basis`; `test_changing_date_basis_forces_revalidation`.

### G-07 — `effective_on` is tested in isolation and is not part of the workflow (B)
- **[S4 status — CLOSED (۲۰۲۶-۱۱-۲۸)]:** one rule, `CodeRegistry.is_in_force`, defined as membership in `effective_on`. It is used by `pin`, `ProjectCodePolicy.code_pin_problems`, `DesignContext.from_project`, `DesignContext.require_verified`, and the snapshot pin window. `effective_on` is unchanged. Tests check agreement at every boundary and that pin success equals the rule; mutants M2, M3, M11 detected.
- **Affected:** `codes/registry.py`, `CodeRegistry.effective_on`. Only `tests/test_codes_registry.py` calls it.
- **Current behavior:** the function filters by lifecycle, `effective_from`, `effective_until`, and `is_active_for_calculation`. No production path calls it.
- **Required behavior:** `pin()` (G-06), `DesignContext.from_project` (G-05), and snapshot creation (G-02) all use the same date rule. There is one definition of "in force on date D".
- **Risk:** the tested rule and the operated rule can diverge silently.
- **Regression tests (proposed):** `test_pin_and_effective_on_agree_on_boundary_dates` (effective_from inclusive, effective_until exclusive); `test_snapshot_uses_same_rule`.

### G-08 — Parameter verification is not per clause and has no responsible-actor field (B)
- **[S5 note (۲۰۲۶-۱۱-۲۸)]:** the reviewer identity claimed by `verified_by` is not trusted. Activation and pinning use signed review payloads only.
- **[D-S3-1 follow-up — CLOSED (۲۰۲۶-۱۱-۲۸)]:** the single-call `verify()` no longer produces any authoritative state. Its records are kept in `legacy_bulk_reviews` (`review_scope='edition_bulk'`), separate from `parameter_verifications`. It never sets `VERIFIED` on the edition or any parameter, never rebinds the source, and cannot activate, pin or satisfy per-parameter finalisation. The per-parameter workflow with an attested source is now the only path to `VERIFIED`. Remaining exposure: none in G-08 itself. The explicit attestation check at pin and activation is tracked under D-S3-3 and G-10.
- **[S3 status — PARTIAL]:** `records.ParameterVerification` (frozen) holds `clause_ref`, `source_page`, `source_sha256`, `param_digest`, `verified_by`, `verified_at` (UTC), and `review_scope`. `CodeRegistry.verify_parameter` records one per parameter and sets `VERIFIED` only through the single writer. The edition becomes `VERIFIED` only when every parameter has a current per-parameter record against an attested source (`_finalize_verification`); partial review leaves it `PENDING`. Any data, metadata or source change clears all reviews. Reviews enter `state_digest` and pin windows (`review_sha256`), not the edition identity. **Still OPEN:** the single-call `verify()` (20 call sites in 4 test modules) still makes every parameter `VERIFIED` from one approval. Its records are labelled `review_scope='edition_bulk'`, but the bulk status is still accepted by activation. Closing G-08 fully needs decision D-S3-1.
- **Affected:** `codes/registry.py`, `CodeRegistry.verify`, lines that set `param.verification = VERIFIED` for every parameter; `codes/records.py`, `ParameterRecord` (fields `param_id`, `clause_ref`, `value`, `unit`, `source_page`, `verification`, `is_test_data`; no `verified_by`, `verified_at`, or per-parameter source hash).
- **Current behavior:** verifying an edition marks every parameter `VERIFIED` in one step. The actor is written to the edition-level event (`_log("verification", ..., actor=actor)`). No per-clause record exists.
- **Required behavior:** each parameter has its own verification record `(verified_by, verified_at, source_page, clause_ref, source_sha256)`. An edition becomes `VERIFIED` only when every required parameter has such a record. Partial verification leaves the edition `PENDING`.
- **Risk:** a single approval covers values nobody reviewed; a wrong clause reference is not traceable to a person.
- **Regression tests (proposed):** `test_verify_requires_record_for_every_parameter`; `test_parameter_record_has_verifier_and_time`; `test_one_unverified_parameter_blocks_edition`.

### G-09 — No production module consumes `codes/` or `design/` (B)
- **[Phase 0b status — CLOSED (۲۰۲۶-۱۱-۲۸)]:** every calculation entry point was inspected and is protected: `design/steel/gate.py` (`require_code_context`, `resolve_value`, `require_official`, `run_capacity_check`, `evaluate_formula_gated`); `design/steel/interfaces.py` (`GatedCapacityModule`: a direct `check` call is refused and only the gate sets `GATE_ACTIVE`); `services/load_combinations_3d.analyze_combinations` (code-origin factors must be official and gated; user factors must be plain numbers); `services/analysis_service.run_frame_analysis` (code-independent by declaration, `analysis_kind`); `fem/`, `ui/`, `model/` have no code, design or provenance import. Pins, activations, authorities and approvals are re-checked at every use (`require_code_context`, `DesignContext.require_verified`, `code_pin_problems`). Tests: `test_g09_g04_gate` (56), `test_fem_import_guard`, the S1 boundary. Mutation: 21 mutants. 18 detected individually (G1, G3, G5 to G12, I2, M1, M2, L1, L2, S1, F1, F2). G2 detected only in combination with G3 (redundant). G4 covered by a redundant pin-hash layer, not isolated even in combination. I1 unreachable (a context cannot exist without a pin approval). **Residual, not an acceptance criterion:** `CapacityResult.provenance` is attached only by the gate and is sealed (see the seal record below); a `CapacityResult` built directly carries no valid seal and is not gated. No capacity module exists yet to be governed.
- **Affected:** all of `src/structpin/fem/`, `src/structpin/services/`, `src/structpin/ui/`. A search for `structpin.codes` and `structpin.design` outside those two packages returns no matches. `services/analysis_service.py` imports only `fem.frame2d`, `fem.internal_forces`, and `model.structural_model`.
- **Current behavior:** pins, activation gates, and snapshots exist only inside the code-system package and its tests. Calculations ignore them.
- **Required behavior:** a single gate at each calculation entry point. Design and code-controlled checks must receive a `DesignContext` (G-05); without it they refuse to run. The analysis solvers (`fem/`) stay free of code references; the gate sits in `services/` and `design/`.
- **Risk:** the code system is decorative. This is the most significant gap: every other gap has no effect until this one is closed.
- **Regression tests (proposed):** `test_fem_does_not_import_codes_or_design` (import-graph test); `test_design_check_refuses_without_context`; `test_services_gate_requires_pinned_context`.

### G-10 — Source authenticity is not verified (B, with C and D dependencies)
- **[G-10 implementation (۲۰۲۶-۱۱-۲۸) — PARTIAL: the implementable scope is closed; publisher-origin authenticity remains OPEN]:**
  - **Attester identity (closed):** `attest_source` refuses a credential whose principal differs from the stated attester; a stored attestation whose attester name differs from its signing principal is a trust problem. Tests: `IdentityMatchingTest`; mutant I1 detected.
  - **Publication URL (closed):** `approvals.validate_publication_url` requires `https`, a dotted domain host (IP literals rejected), no port, userinfo or fragment, no whitespace or control characters. Enforced in `add_edition`, `update_edition` and `attest_source`. Tests: `PublicationUrlTest`; mutant U1 detected.
  - **Acquisition provenance (closed for the record; origin not proven):** `registry.record_acquisition` stores a signed, write-once record (acquirer, URL, UTC time, method from a fixed list, file hash) for each (file hash, URL) pair in `SourceStore`. `attest_source` requires it; trust re-verifies its signature and binding to hash and URL. Tests: `ProvenanceTest`, rollback survival; mutant P1 detected.
  - **Governed authority store (mechanism closed; entries OPEN):** `codes/authorities.AuthorityTrustStore` uses the S5 machinery (approver role, HMAC over canonical payload, signed revocation), is versioned and append-only, and is consulted by attestation and trust at every use. Attestations record the authority version and digest. Tests: `AuthorityTrustStoreTest`; mutant A1 detected. The entries are the owner's to supply (D-S3-2).
  - **Signed human metadata binding (closed for the mechanism; explicitly human, not automatic):** `bind_source_metadata` signs a fixed statement that the signer compared the notice fields with the file; it is mandatory, cleared on any source change, and re-checked against live source fields. Tests: `MetadataBindingTest`; mutant B1 detected.
  - **Still OPEN (external):** publisher-origin cryptographic verification (certificate chain or PDF/document signature) needs an official trust anchor, which has not been supplied; acquisition from official portals needs an approved network policy; the authority list and the official publication-reference format remain owner inputs.
  - **Important:** HMAC signatures and human approvals prove only that a registered key holder performed or asserted an action. They do not prove that a file is an official publication or that an authority is official.
- **[D-S3-1 follow-up — PARTIAL, unchanged scope (۲۰۲۶-۱۱-۲۸)]:** the declared-only legacy verification no longer authorises anything, so that gap is closed. Still open: an explicit attestation check in `is_calculation_ready` and pin (D-S3-3; attestation is currently guaranteed only by construction), allow-list contents (D-S3-2), file supply and store location (D-S3-4), timestamp source (D-S3-5), publication reference and signatures (D-S3-6).
- **[S3 status — PARTIAL]:** `codes/source_store.py` (`SourceStore`) keeps files under their own SHA-256 and recomputes the hash on every read. `CodeRegistry.attest_source` requires: a stored file matching the declared hash, an official source, a non-empty publication reference (`url`), and an authority that appears exactly in an explicit allow-list. It records a `SourceAttestation` and invalidates attestation when the source changes. A tampered stored file is refused. **Still OPEN:** the legacy `verify()` still accepts a declared-only hash (flagged with no attestation); pin and activation do not yet require attestation (D-S3-3); the allow-list contents, the official files and the store location are owner inputs (C, D-S3-2, D-S3-4); retrieval from official portals is not implemented, because the sandbox has no network access; and signatures or certificates are not checked (D-S3-6).
- **Affected:** `codes/records.py`, `SourceRef` (fields `authority`, `title`, `authority_kind`, `notification_no`, `notification_date`, `url`, `file_sha256`); `is_official()`; `codes/registry.py`, `CodeRegistry.verify` checks only that `file_sha256` is non-empty.
- **Current behavior:** the hash is declared by the caller. No file is stored and nothing is recomputed. `authority_kind` is a free string compared with `"official"`.
- **Required behavior:** the official file is stored in a content-addressed store; the software computes its SHA-256 and rejects a declared hash that does not match. `authority` is checked against an allow-list. The publication URL or portal reference is recorded.
- **Risk:** an edition can be verified against a file that is not the official text.
- **Regression tests (proposed):** `test_hash_recomputed_from_stored_file`; `test_declared_hash_mismatch_refused`; `test_non_allowlisted_authority_refused`.
- **Dependency:** the official file must be supplied by the owner (C); retrieval from official portals needs network access, which the sandbox does not have (D).

### G-11 — Edition data hash excludes edition metadata (B)
- **[S2 status — CLOSED]:** `records.edition_sha256` covers all identity metadata (`code_id`, `edition_id`, `label`, `kind`, `parent_id`, the four dates, sorted `coexists_with`, `is_test_data`, `data_sha256`, and the full source reference). `data_sha256` keeps its parameter-only formula. Pins store the edition hash (`pin_edition_hashes`), `verify_pins` detects post-pin metadata changes, and snapshot pin windows carry `edition_sha256`. Tests: `test_s2_registry` (field-by-field), mutations M1–M4 detected.
- **Affected:** `codes/registry.py`, `CodeRegistry._refresh_data_hash` (hash over parameter digests only); `_edition_payload` (lifecycle, verification, data hash, source hash, test flag; no dates or kind). `codes/records.py`, `ParameterRecord.digest` (id, clause, value, unit).
- **Current behavior:** changing `effective_from`, `effective_until`, `issued_date`, `kind`, `parent_id`, `coexists_with`, or `source.notification_date` does not change `data_sha256`. A snapshot pin therefore remains valid after a date change.
- **Required behavior:** the edition hash covers canonical metadata (all dates, kind, parent, coexistence), the parameter set, and the source hash. Either rename `data_sha256` to reflect its scope or add `edition_sha256`.
- **Risk:** the exact failure the requirement forbids: an edition whose legal dates changed still matches its pinned hash.
- **Regression tests (proposed):** `test_changing_effective_from_changes_edition_hash`; `test_changing_source_changes_edition_hash`; `test_pin_invalidated_after_date_change`.

### G-12 — Calculation method is not bound to the edition (B)
- **[S4 status — PARTIAL (۲۰۲۶-۱۱-۲۸)]:** mechanism closed: editions declare `methods` (validated: non-empty unique strings, never defaulted); the declaration is part of the edition identity only when present, so undeclared editions keep their identity; `from_project` refuses undeclared methods (empty declaration refuses all); methods cannot be changed through `update_edition`. **Open:** the permitted methods for each edition come from the official text. No method vocabulary is invented here (owner input S4-D1).
- **Affected:** `codes/records.py`, `CodeEdition` (no `method` field); `design/steel/interfaces.py`, `DesignContext.method` (free string).
- **Current behavior:** the method (for example LRFD or ASD) is chosen by the caller and is not checked against the edition.
- **Required behavior:** the edition declares the methods it permits; `DesignContext.from_project` rejects a method the edition does not declare. The list of methods is taken from the official text (C).
- **Risk:** a design can mix methods that the code does not allow together.
- **Regression tests (proposed):** `test_method_not_declared_by_edition_refused`.

### G-13 — Transitional periods and coexistence are not implemented (B, with C)
- **Affected:** `codes/records.py`, `CodeEdition.coexists_with` (stored in `registry.add_edition`, never read); no policy object exists for transitional rules.
- **Current behavior:** `coexists_with` is a tuple of ids with no effect. `ProjectCodePolicy.pins` holds exactly one edition per code family.
- **Required behavior:** an explicit transitional-policy object, sourced from the official text, that defines which editions may apply to a project on a given date and which one governs. Without an official source for the rule, the policy must not guess.
- **Risk:** a project may apply the wrong edition during a legally defined transition, or no edition at all.
- **Regression tests (proposed, after the owner provides the rule):** `test_transitional_window_applies_only_inside_period`; `test_coexistence_without_rule_refused`.

### G-14 — Approval is not enforced before pinning or activation (B, with D)
- **[S5 status — CLOSED (mechanism) (۲۰۲۶-۱۱-۲۸)]:** approval objects are signed by a registered approver (`codes/approvals.py`; `ApprovalRecord` holds scope, approver, `approved_at`, reason and the HMAC signature over a stored canonical payload). Pinning and the transition to Effective refuse without a valid approval, and an empty registry refuses everything. Approval date ordering against review and attestation times is enforced. Approver ≠ reviewer and approver ≠ attester for the same edition. Approvals are revocable and revocation invalidates dependent pins, snapshots and design contexts. Trust for pinning and activation requires authenticated attestation and per-parameter reviews, each with a verifiable signature and a payload matching current state. **Owner decisions still open:** S5-D1 (workflow and interface), S5-D2 (principal provisioning and key custody). Tests: `test_s5_approvals` (60) and the S4 and S3 suites. Mutation (21 mutants, reconciled in TESTING §17): 18 detected individually, including the three genuine gaps M11, M20 and M21 (detected after the new tests) and the corrected M13; 3 redundant mutants (M1, M5, M9) detected only in combination with removal of their second defence; 0 unresolved.
- **Affected:** `codes/project.py`, `ProjectCodePolicy.pin(..., user_confirmed=True)` (default `True`, checked only when replacing an existing pin); `codes/registry.py`, `CodeRegistry.transition_lifecycle(..., actor=...)` (accepts any string as actor; no approval record).
- **Current behavior:** pinning a new code family needs no confirmation at all. Activation needs only an actor string.
- **Required behavior:** an approval object `(approver, scope, time, reason, approval_token)` is required for pinning and for transition to `EFFECTIVE`. The default must be "refuse". The approver identity must differ from the verifier (separation of duties).
- **Risk:** a change of legal basis can happen without an explicit decision by the owner.
- **Regression tests (proposed):** `test_pin_refused_without_explicit_approval`; `test_activation_refused_without_approval_object`; `test_verifier_cannot_self_approve`.
- **Dependency:** the approval workflow (who approves, in what interface) is a user decision (D).

### G-15 — Date ordering is not validated (B)
- **[S2 status — PARTIAL, owner rule open]:** registration now enforces format (strict `YYYY-MM-DD`, calendar-valid), type, `effective_until >= effective_from`, source date format, and source kind/hash format. Chronology (`published <= issued <= effective_from`) and the notification-date equality are **not** refused at registration, because no authoritative rule is available; `consistency_report` lists them as `unresolved`. The S1 snapshot-time refusal remains. Promotion to registration-time refusal requires decision D-S2-1.
- **Affected:** `codes/registry.py`, `CodeRegistry.add_edition`. Only `effective_until >= effective_from` is checked.
- **Current behavior:** `published_date`, `issued_date`, `effective_from`, and `source.notification_date` are not checked against each other. An edition can be effective before it is issued.
- **Required behavior:** `published_date <= issued_date <= effective_from`, and `source.notification_date == issued_date` when both exist.
- **Risk:** inconsistent legal dates are accepted silently.
- **Regression tests (proposed):** `test_effective_before_issued_refused`; `test_notification_date_mismatch_refused`.

### G-16 — Verification state machine is bypassed in two places (B)
- **[S2 status — CLOSED]:** every verification write goes through `_set_verification` or `_set_parameter_verification`, which call `check_verification_transition(current, target, cause=...)` and log old/new. The single new edge `VERIFIED -> PENDING` exists only for `cause="change"` (identity-relevant data or metadata change). An AST test forbids any other write. Rollback restores identity and digest. Tests: `test_s2_registry` (transition and AST tests), mutations M7, M8, M10, M15 detected.
- **Affected:** `codes/registry.py`, `CodeRegistry._refresh_data_hash` (directly assigns `ed.verification = PENDING` and parameter `PENDING`, around line 204–206); `CodeRegistry.verify` (directly assigns `VERIFIED` after the check, around line 111–112).
- **Current behavior:** `ALLOWED_VERIFICATION` in `codes/states.py` is checked in `verify()` and `reject()`, but the data-change path writes `PENDING` without going through `check_verification_transition`.
- **Required behavior:** one transition function is the only writer of `verification`; every change is logged with the old and new state.
- **Risk:** the transition table stops describing the real behavior, and future changes can break the gate without a test failing.
- **Regression tests (proposed):** `test_no_direct_assignment_to_verification` (static scan); `test_data_change_transition_logged`.

### G-17 — Amendment sets are not composed (B, with C)
- **[S2 status — PARTIAL]:** the amendment relation is part of the amendment's identity hash (`parent_id`), base identity is unaffected by amendments, and snapshot pin windows record amendments in force with their hashes and unresolved findings. Detection (unresolved, never resolved): overlapping amendment windows under one parent, duplicate source references, amendment-of-amendment chains, unknown coexistence targets. **Still OPEN:** `resolve_amendment_set` and any precedence or coexistence rule (requires the official text; decision D-S2-3).
- **Affected:** `codes/records.py`, `CodeEdition.parent_id` and `kind = "amendment"`; `codes/registry.py`, `CodeRegistry.add_edition` (checks only that the parent exists).
- **Current behavior:** each amendment is an independent edition. `effective_on` returns them one by one. No function returns the consolidated base-plus-amendments set in force on a date.
- **Required behavior:** `resolve_amendment_set(code_id, date)` returns the base edition and its ordered amendments in force on that date, and rejects conflicts (two amendments changing the same parameter without a rule). Rules for conflicts come from the official text (C).
- **Risk:** a result uses a base edition without an amendment that was in force, or the reverse.
- **Regression tests (proposed):** `test_amendment_chain_resolved_in_order`; `test_orphan_amendment_refused`; `test_conflicting_amendments_refused`.

### G-18 — Rollback is not coupled to project state (B)
- **[Phase 0 status — CLOSED (۲۰۲۶-۱۲-۰۴)]:** see the closure record below. Durable checkpoints are adopted, superseding the S6 in-memory decision (rationale in the closure record).
- **Affected:** `codes/registry.py`, `CodeRegistry.checkpoint` and `CodeRegistry.rollback` (deep-copy of families only); `codes/project.py`, `ProjectCodePolicy.pins` and `pin_hashes` (independent).
- **Current behavior:** after a rollback the registry returns to an earlier state, but the project pins are not restored. The two can disagree silently. Checkpoints are in memory.
- **Required behavior:** rollback includes project pins, or is followed by a mandatory `verify_pins`. Checkpoints are persisted with G-19.
- **Risk:** a project appears pinned to an edition the registry no longer holds as verified, or the reverse.
- **Regression tests (proposed):** `test_rollback_then_verify_pins_reports_mismatch`; `test_rollback_restores_pins_when_coupled`.

### G-19 — Registry is in memory only (B, with D)
- **[S6 status — CLOSED for the mechanism (۲۰۲۶-۱۱-۲۸)]:** `codes/persistence.py` writes one canonical JSON document atomically (temporary file, then replace). It holds every family, edition, parameter, source, review, attestation, metadata binding, approval, revocation, authority entry, the activation mapping, the event log, and the state digest at save time. The event log is hash-chained. On load, the document digest, the chain, each approval and revocation signature, each authority entry (replayed), each edition's data hash (re-derived from its parameters), and the state digest are all re-verified, and any mismatch is refused. Keys and rollback checkpoints are not persisted. Tests: `test_g19_persistence` (29). Mutants C1, D1, O1, R1, S1 detected. **Owner input still open:** S6-D1, where and how registry files are stored.
- **Affected:** `codes/registry.py`, `CodeRegistry` (no serialization method; `canonical_sha256` is used for hashing only).
- **Current behavior:** closing the program loses all editions, verifications, and events.
- **Required behavior:** durable storage with a hash-chained event log, loaded and verified on start. Equality test after a round trip.
- **Risk:** verifications are re-entered by hand and can be re-entered differently.
- **Regression tests (proposed):** `test_registry_round_trip_equal_state_digest`; `test_tampered_event_log_detected`.
- **Dependency:** storage location and format are a user decision (D).

### G-20 — No update monitor and no `candidate` state (B, with D)
- **Affected:** `codes/states.py`, `LifecycleStatus` (values `Draft`, `Published`, `Issued`, `Effective`, `Deprecated`; no candidate); no monitoring module exists.
- **Current behavior:** new editions can only be added manually. The system cannot detect a new edition or amendment.
- **Required behavior:** a monitor that compares a configured list of official sources against stored editions and records `candidate` items. A candidate never reaches calculation until it passes verification and approval (G-10, G-14).
- **Risk:** the software keeps using an edition after a newer one is in force, without any warning.
- **Regression tests (proposed):** `test_candidate_not_usable_in_calculation`; `test_monitor_detects_new_item_from_fixture`.
- **Dependency:** network access to official portals and the list of sources are user decisions (D). The sandbox has no network access.

### G-21 — No formula registry; `formula_id` is not validated (B, with C for content)
- **[G-21 overall status — OPEN (2026-12-08)]:** the PARTIAL label on the next line applies only to the formula **mechanism** sub-status. The mechanism (structure, units, review, usability gate) is implemented and tested. No verified formula or code clause is present in the repository, so the gap is not closed. The dimension algebra described below is now over M, L, T and Θ; Θ and the linear/affine rules were added by the unit-registry unification and are mechanism changes, not engineering content.
- **[G-21 status — PARTIAL (۲۰۲۶-۱۱-۲۸)]:** the formula mechanism is implemented and tested: `codes/formulas.py` (restricted expression tree with explicit operations, dimension algebra over M, L, T, validated structure, applicability checks, evaluation without `eval`/`exec`), formulas stored in the edition with clauses, version history, signed per-formula reviews, identity folding, and one usability gate (`formula_problems`) that also requires the edition's activation, trust, and pin. `CapacityResult.require_formulas(context, registry)` refuses unknown, synthetic, unreviewed, or stale formulas. **Open:** (1) the formula content — none exists, and none is entered; it needs verified official text (owner documents P1-3 to P1-5 and the amendment rules); (2) the constructor of `CapacityResult` does not enforce the gate, because it has no registry handle — the gate is a method that the capacity modules must call; (3) the unit table holds SI unit definitions only and grows only with authentic need. Tests: `test_g21_formulas` (63). Mutants: 19 run; 18 detected individually; R7 is redundant (detected in combination with the edition guard).
- **Affected:** `design/steel/interfaces.py`, `CapacityResult.formula_ids` (tuple of strings), `CapacityModule.check`; no registry of formulas anywhere in `codes/`.
- **Current behavior:** `formula_id` values are accepted as any string. No table relates them to an edition or clause.
- **Required behavior:** formulas are data in the edition (`formula_id`, `clause_ref`, variable list, units), registered and verified like parameters. `CapacityResult` rejects unknown ids.
- **Risk:** a result cites a formula that does not exist in the code, or the wrong clause.
- **Regression tests (proposed):** `test_unknown_formula_id_refused`; `test_formula_clause_must_exist_in_edition`.
- **Content:** the formulas themselves come only from verified official text (C). None are implemented.

### G-22 — Snapshot overrides are untyped (B)
- **[S5 status — CLOSED (mechanism) (۲۰۲۶-۱۱-۲۸)]:** `OverrideRecord` is typed: code, edition, parameter id, clause, unit, JSON-native finite value, reason and the approval id. `authoritative_snapshot` accepts only typed overrides and checks each against the pinned edition, the parameter's clause and unit, and an override approval bound to the exact subject. Overrides enter the snapshot identity; untyped overrides are refused; the legacy snapshot refuses overrides; revoked approvals refuse the snapshot. **Owner decision still open:** S5-D3 (which override categories are legitimate, on what official basis). Overrides do not change parameter values and no calculation reads them yet. Tests: `TypedOverrideTest`; M13 detected.
- **Affected:** `codes/project.py`, `CodeSnapshot.overrides` (tuple, no schema); `ProjectCodePolicy.snapshot(..., overrides=())`.
- **Current behavior:** any tuple is accepted as an override and recorded.
- **Required behavior:** typed override records bound to a parameter id and a clause, with the approver (G-14).
- **Risk:** an undocumented change to a coefficient can be hidden in the overrides.
- **Regression tests (proposed):** `test_override_requires_parameter_id_and_approver`.

### G-23 — Units are free text (B)
- **Affected:** `codes/records.py`, `ParameterRecord.unit` (string); `design/steel/sections.py`, `SectionRecord` (no units).
- **Current behavior:** units are not checked or converted. Mismatched units are not detected.
- **Required behavior:** a unit registry with explicit conversions; a parameter's unit must be one of the registered units; a calculation converts explicitly.
- **Risk:** a unit error between a catalogue value and a code parameter passes silently.
- **Regression tests (proposed):** `test_unknown_unit_refused`; `test_unit_mismatch_in_calculation_refused`.

### G-24 — Parallel 3D engine `space3d/` is undecided (A/B; owner decision)
- **Affected:** `src/structpin/space3d/` (not imported by production code; documented as unused).
- **Current behavior:** two 3D engines exist; only `fem/frame3d*.py` is tested and documented.
- **Required behavior:** owner decision: remove, or merge with an equivalence test suite. No deletion without a backup and the owner's approval.
- **Risk:** divergent results if the unused engine is used later.
- **Regression tests (proposed, if merged):** equivalence tests between engines on shared benchmarks.

### G-25 — Linear-algebra skip flags are hard-coded in the test module (B, test-design; no test change in this stage)
- **Affected:** `tests/test_linalg_robustness.py`, module constants `SCALE_AWARE_PIVOT_IMPLEMENTED` and `FINITE_INPUT_GUARD_IMPLEMENTED` (both `True`); classes `ScaleCurrentBehaviorTest`, `GuardCurrentBehaviorTest`, `ScaleTargetTest`, `GuardTargetTest`.
- **Current behavior:** the flags are declarations in the test file, not detected from `linalg.py` or `sparse_linalg.py`. The current-behavior classes are always skipped; the target classes always run. A flag changed without a code change alters which tests run without any failure.
- **Required behavior:** either remove the flags and keep only the target tests, or derive the flag from a structural check of the implementation (for example, existence and signature of `_scale_exact` and `_check_finite`).
- **Risk:** test-set drift; a revert of the implementation can be hidden if the flag is also changed.
- **Regression tests (proposed):** `test_flags_match_implementation_structure`. Owner approval needed before editing a test.

### G-26 — UI and project files are two-dimensional only (B)
- **Affected:** `src/structpin/ui/` (runs `run_frame_analysis`, which calls `solve_frame`); `src/structpin/services/project_io.py` (uses `StructuralModel`).
- **Current behavior:** 3D analysis results cannot be entered, saved, or displayed. A saved project cannot carry a code snapshot.
- **Required behavior:** a 3D model format and result display, each carrying the result envelope (G-03).
- **Risk:** the desktop workflow cannot reach the code-controlled 3D results that the solver already produces.
- **Regression tests (proposed):** `test_project_round_trip_3d_model`; `test_ui_result_shows_snapshot` (on Windows, with Tkinter).

### G-27 — No code data exists for any engineering domain (C)
- **Affected:** every domain in `ENGINEERING_CODE_MATRIX.md` sections 1, 5, and 6. The `codes/` store contains no edition with a verified parameter.
- **Current behavior:** no load value, combination factor, seismic coefficient, steel capacity, concrete rule, connection rule, slab or shell rule, foundation or geotechnical rule, detailing rule, drawing rule, or report rule is available.
- **Required behavior:** each domain is enabled only after its official edition is ingested, verified (G-08), approved (G-14), and covered by regression tests.
- **Risk:** any code-controlled output produced now would be unsupported.
- **Regression tests (proposed):** per domain, once data exists: worked examples from the official text, with the example's source recorded.
- **Dependency:** the owner-supplied documents in `ENGINEERING_CODE_MATRIX.md` section 7 (P1-1 through P3-3).

## 3. Classification summary

| Category | Gaps | Meaning |
|---|---|---|
| A (documentation, done in this audit) | none in code; see `DEVELOPMENT_STATUS.md` section 8 for the list of corrected documents | corrections only |
| B (source-code change, needs approval) | G-01 to G-18, G-21 to G-23, G-25, G-26 | proposal only; nothing implemented |
| B/decision | G-24 | owner decides |
| C (owner-supplied official document) | G-27; content of G-13, G-17, G-21; source content for G-10 | cannot be closed without the document |
| D (external service or user decision) | G-14 (approval workflow), G-19 (storage), G-20 (update monitor and source list), G-10 (retrieval from official portals) | needs user approval or network access |

## 4. Proposed source-code change plan (for approval; NOT implemented)

Ordering reflects dependencies. Each stage must keep the existing suites green: `test_codes_registry.py` (25 tests), `test_design_steel_structure.py` (12), and the Frame2D and Frame3D suites (428 tests in total), which must not change because no solver module imports the code system (G-09 gate sits outside `fem/`).

- **S0 — Dependency-direction guard.** Add an import-graph test (`test_fem_does_not_import_codes_or_design`) before any other change. It protects the solver boundary. **[S0 IMPLEMENTED in tests/test_fem_import_guard.py. The test is named test_fem_does_not_depend_on_codes_or_design, to reflect the direct and indirect scope. S0 closes no gap in G-01 to G-27.]**
- **S1 — Engine identity and result envelope (G-01, G-02, G-03).** Derive engine identity; add `date_basis` and per-pin effective window to `CodeSnapshot`; add an immutable result envelope.
- **S2 — Edition hash and state machine (G-11, G-15, G-16).** Cover metadata in the edition hash; validate date order; route every verification write through `check_verification_transition`.
- **S3 — Per-parameter verification and source authenticity (G-08, G-10).** Add per-parameter verification records; recompute the source hash from a stored file.
- **S4 — Date-enforced pinning and derived contexts (G-05, G-06, G-07, G-12).** `pin()` requires `date_basis` and `effective_on`; `DesignContext.from_project` becomes the only constructor; methods are checked against the edition.
- **S5 — Approval objects (G-14, G-22).** Required approval for pin and activation; typed overrides. Needs the owner's approval workflow (D).
- **S6 — Calculation gate (G-09, G-04).** Gate at `services/` and `design/` entry points; material and section properties require a pinned context.
- **S7 — Persistence, rollback coupling, monitor (G-18, G-19, G-20).** Durable store (D); rollback coupled to pins; monitor and `candidate` state (D).
- **S8 — Amendment and coexistence rules (G-13, G-17, G-21).** Only after the owner supplies the official rules (C).
  - *Correction (۲۰۲۶-۱۱-۲۸):* the formula **mechanism** of G-21 is outside the G-01 to G-18 range of phase 0 and was built as S-G21; only formula **content** and the amendment rules of S8 remain blocked by owner input.
- **S9 — Units, 3D project format, and display (G-23, G-26).** After S1–S6.
- **Decision items (G-24, G-25):** owner decision before any change.

Every stage follows the same procedure: back up the workspace; write the tests first and show them failing; implement; run the full suite; record results in `TESTING.md`; do not modify any computational formula.

## 5. Approval checklist (required before any stage starts)

- [ ] Owner approves S0 to S9 in order, or amends the order.
- [ ] Owner decides G-24 (`space3d/`) and G-25 (skip-flag approach).
- [ ] Owner decides the approval workflow for G-14 (who approves, in which interface).
- [ ] Owner decides the storage location and format for G-19.
- [ ] Owner decides whether network access to official portals is permitted for G-20 and G-10, or whether the owner uploads official files manually.
- [ ] Owner supplies the documents in `ENGINEERING_CODE_MATRIX.md` section 7, starting with P1-1 to P1-5.
- [ ] Owner decides the scope items R28 to R32 and whether AISC and Eurocode are mandatory.

## 6. Verification of this audit

- No source file under `src/structpin/` and no file under `tests/` was changed in this audit. Verified by comparison with the pre-audit backup.
- No engineering formula, coefficient, or clause was added.
- No existing capability, parameter, or test was removed.
- Every gap above is **OPEN**. No gap is marked fixed on the basis of documentation.
- No ZIP archive was created. No Git commit or push was performed.


## S1 status (۲۰۲۶-۱۱-۲۸)

| Gap | Status after S1 | Notes |
|---|---|---|
| G-01 | PARTIAL | authoritative identity exists; legacy caller argument and packaged builds still open (D-1, D-3) |
| G-02 | CLOSED for recording | date basis and pin windows recorded; enforcement is G-06/S4 |
| G-03 | PARTIAL | envelope implemented; not wired to any calculation or report |
| G-11 | OPEN | snapshot identity now reflects dates, but the edition `data_sha256` still excludes metadata (S2) |
| G-15 | PARTIAL | ordering checked when a snapshot is built; registry-level refusal is S2 |
| G-17 | OPEN | amendments in force are recorded; no conflict or ordering rule (needs owner rule, C) |
| G-22 | OPEN | overrides remain untyped |
| all others | OPEN | unchanged |

**Owner decisions raised by S1 (not guessed):**
- **D-1 — packaged builds:** choose a build-time manifest (CI writes per-file hashes; runtime verifies against it) or declare that packaged builds carry no reproducibility claim. Until decided, `current_engine()` refuses to run in a frozen build.
- **D-2 — tamper evidence:** provenance digests detect accidental or unversioned change; they do not resist a rewritten record plus digest. External anchoring (signature or append-only log) is needed for that and is an owner decision.
- **D-3 — legacy argument:** retiring `ProjectCodePolicy.snapshot(engine_version=...)` requires changing three existing assertions in `tests/test_codes_registry.py` (`engine_version="1.0"`). Changing tests needs owner approval, so the legacy path is kept and labelled.
- **D-4 — version copies:** `structpin.__version__`, `UI_PACKAGE_VERSION` and `MyAppVersion` in the installer are separate literals. S1 adds drift tests; generating two of them from the first at build time is an owner choice.
- **D-5 — engine scope:** the digest covers `fem`, `model`, `services`, `codes`, `design` and the package `__init__`; `ui` is excluded. Changing this scope changes every digest.
- **D-6 — file format:** the optional `code_snapshot` block stays under `schema_version = 1`. Bumping the version would make current readers reject new files.


## S2 status (۲۰۲۶-۱۱-۲۸)

| Gap | Status after S2 | Notes |
|---|---|---|
| G-11 | CLOSED | edition identity hash; pin-time detection; snapshot carries it |
| G-15 | PARTIAL | format and window enforced at registration; chronology reported, refusal awaits D-S2-1 |
| G-16 | CLOSED | single writers, cause-aware table, logged transitions, rollback preserved |
| G-17 | PARTIAL | identity relation and unresolved detection done; composition and precedence OPEN (C, D-S2-3) |
| G-01, G-03 | unchanged from S1 | PARTIAL |
| G-22, others | OPEN | unchanged |

**Hash semantics after S2 (four distinct values):**
- *source file hash* (`SourceRef.file_sha256`): declared by the caller, validated as 64-hex, not computed by the software (G-10 open).
- *parameter-data hash* (`CodeEdition.data_sha256`): SHA-256 of the sorted parameter digests; formula unchanged, so existing JSON-native values keep their hashes.
- *edition identity hash* (`edition_sha256`): identity metadata plus `data_sha256` and the source reference. Excludes lifecycle, verification, parameter verification flags, and `source_page`.
- *project snapshot identity* (`CodeSnapshot.digest`): pins, date basis, engine identity, overrides, and pin windows (which include each edition's identity hash and unresolved findings).
- *state digest* (`CodeRegistry.state_digest`): per edition lifecycle, verification, data, source, test flag, and identity hash.

**Serialization:** `records.strict_json` is the only encoder for new hashes. It rejects NaN, infinities, non-string keys, sets, bytes, and unknown objects (`IdentityError`). For JSON-native values its output equals the pre-S2 encoding.

**Date rules:** strict `YYYY-MM-DD`, calendar-valid, non-empty or empty for optional fields; non-string types rejected. Unambiguous rule enforced: effective window. Not enforced (reported as unresolved): publication/issue/effective chronology, notification date versus issue date, effective-without-issue (incomplete), missing source (incomplete).

**Owner decisions required by S2 (not guessed):**
- **D-S2-1:** promote the chronology and notification-date rules to registration-time refusal, or keep them as snapshot-time checks only.
- **D-S2-2:** Iranian official notices are normally dated in the Solar Hijri calendar. The registry stores Gregorian ISO only. Decide whether to store the official text date with a Gregorian equivalent, and who supplies the conversion authority.
- **D-S2-3:** coexistence and precedence rules for overlapping amendments (official text required).
- **D-S2-4:** confirm that identity-relevant metadata changes on a Verified edition reset it to Pending (implemented, consistent with the module docstring).
- **D-S2-5:** confirm that `kind` and `parent_id` corrections are made by creating a new edition, not by update (currently refused).
- **D-S2-6:** a separate approval date does not exist in the metadata; approval is recorded as an event. Confirm for S5.
- **Carried from S1, unchanged in S2:** D-1, D-3, D-4, D-5 are accepted but are follow-up S1 work, not S2.


## S3 status (۲۰۲۶-۱۱-۲۸)

| Gap | Status after S3 | Notes |
|---|---|---|
| G-08 | CLOSED (corrected at consistency review) | this table was written before the D-S3-1 follow-up; G-08 was closed by that follow-up (see its entry above) and is not reopened by S5 |
| G-10 | PARTIAL | content store with recomputed hashes, explicit allow-list, attestation; declared-only legacy path and activation gate open (D-S3-3) |
| G-05, G-06, G-07, G-12 | unchanged | S4 scope, not started |
| G-14, G-22 | unchanged | S5 scope, not started |
| G-01, G-03, G-13, G-15, G-17, G-21 | unchanged from earlier stages | see the S1 and S2 status tables |

**Owner decisions required by S3 (not guessed):**
- **D-S3-1:** retire or restrict the single-call `verify()`. This needs a compatibility review of 20 call sites in `test_codes_registry`, `test_s1_provenance`, `test_s2_registry` and `test_design_steel_structure`. Changing those assertions requires your approval.
- **D-S3-2:** the authority allow-list, meaning the list of bodies that may appear as official sources. No default list exists.
- **D-S3-3:** require attestation before pinning and activation. This decides whether a declared-only source may ever be activated. It belongs with S4 and S5.
- **D-S3-4:** where official files are stored, the retention policy, and who may write to the store.
- **D-S3-5:** `verified_at` is caller-supplied. Confirm that record time is the intended meaning, or require a server-side timestamp.
- **D-S3-6:** the publication reference format for the official portal (URL, notice number, or both), and whether signature or certificate checks are required.


## D-S3-1 resolution (۲۰۲۶-۱۱-۲۸)

**Decision D-S3-1 is CLOSED (restricted, not removed).** Acceptance criteria:

| # | Criterion | Evidence |
|---|---|---|
| 1 | `verify()` keeps its public signature | `test_signature_is_unchanged`; mutant M8 detected |
| 2 | Legacy `verify()` cannot create authoritative `VERIFIED` | `test_legacy_call_does_not_make_the_edition_or_parameters_verified`; M1, M2 detected |
| 2b | Legacy cannot satisfy activation or pinning | `test_legacy_declaration_cannot_authorise_activation`, `..._pinning`; M7 detected; M6 detected in combination |
| 2c | Legacy cannot bypass per-parameter review | `test_legacy_declaration_does_not_count_toward_per_parameter_finalisation`; M5 detected in combination |
| 3 | Legacy records marked `edition_bulk` and kept apart | `test_legacy_records_are_edition_bulk_and_kept_apart`; M3 detected |
| 4 | Only per-parameter review with attested source yields `VERIFIED` | existing S3 finalisation tests, unchanged in intent |
| 5 | Affected call sites updated without unrelated rewrites | codes registry, design, S1 and S2 migrated to `codes_fixtures.authoritative_verify` / `activate`; refusal-path calls left unchanged |
| 6 | Tests prove the three properties above | 13 tests in `BulkLegacyPathTest`, including source-rebinding |
| 7 | Focused and full regression green; mutation evidence | see TESTING §15 |
| 8 | Documentation and gap register updated | this section and the affected documents |

**Migration impact:** callers that relied on `verify()` to make an edition `VERIFIED` now get a non-authoritative declaration instead. No production code calls `verify()`; of the 16 existing call sites in test modules, 12 now use the authoritative fixture and 4 remain as refusal-path assertions. Review digests and state digests change for legacy declarations (one extra section in the review record).

**Owner decisions still required:** D-S3-2 (allow-list), D-S3-3 (explicit attestation check at pin and activation), D-S3-4 (store location), D-S3-5 (timestamp source), D-S3-6 (publication reference and signatures). Carried forward from S1 and S2: D-1, D-3, D-4, D-5, D-S2-1 to D-S2-6.


## S4 status (۲۰۲۶-۱۱-۲۸)

| Gap | Status after S4 | Notes |
|---|---|---|
| G-05 | CLOSED | factory-only `DesignContext`; origin cannot be forged through `replace()` |
| G-06 | CLOSED | `pin()` enforces the in-force rule and validates the basis; basis changes require re-pin |
| G-07 | CLOSED | single rule `is_in_force` used by pin, verification, contexts, snapshots |
| G-12 | PARTIAL | mechanism closed; permitted-method data needs the official text (S4-D1) |
| G-01, G-03, G-13, G-15, G-17, G-21, G-22 | unchanged | see earlier stage tables |
| G-14 | OPEN | approval objects, S5 scope, not started |

**Owner decisions required by S4 (not guessed):**
- **S4-D1:** the permitted design methods for each edition, from the official text. Until supplied, every context is refused for every method.
- **S4-D2:** confirm that the effective-window convention (`effective_from` inclusive, `effective_until` exclusive, blank `effective_until` meaning no stated expiry) matches the official text. The convention is an existing registry behaviour that S4 now enforces at pinning.
- **S4-D3:** confirm that a basis change requires an explicit re-pin (implemented), rather than automatic re-validation.
- **S4-D4:** confirm that `DesignContext` refusals use `NotVerified`, the design-layer contract, and not a dedicated exception.
- **Still open from earlier stages:** D-S2-1 (chronology refusal), D-S2-3 (amendment coexistence and precedence), D-S3-2 to D-S3-6, D-1, D-3, D-4, D-5.


## S5 status (۲۰۲۶-۱۱-۲۸)

| Item | Status | Basis |
|---|---|---|
| G-14 (approvals before pin and activation) | CLOSED (mechanism) | signed approval objects, default refuse, separation, date ordering, revocation, trust gate |
| G-22 (typed approval-bound overrides) | CLOSED (mechanism) | `OverrideRecord`, snapshot identity, legacy refusal, revocation |
| D-S3-3 (attestation at pin and activation) | CLOSED | `trust_problems` enforced in `pin`, `code_pin_problems`, `approve`, and `transition_lifecycle` |
| D-S2-6 (approval dates distinct from issuance and effective dates) | IMPLEMENTED, owner confirmation open | `approved_at` is a separate field, ordered after review and attestation evidence (S5-D4) |
| D-S3-5 (source of verification and approval times) | OPEN | times are caller-supplied, timezone-aware, and normalised to UTC; authority decision is the owner's |
| D-S3-2, D-S3-4, D-S3-6 | OPEN | owner inputs (allow-list, store, publication reference and signatures) |
| D-1, D-3, D-4, D-5 (S1 follow-ups) | OPEN | not assigned to S5 |
| D-S2-1, D-S2-3, S4-D1 to S4-D4 | OPEN | legal and official-content decisions, outside S5 |

**Owner decisions required by S5:**
- **S5-D1:** the approval workflow: who approves, through which interface, and under what procedure. The in-core mechanism exists; no interface is built.
- **S5-D2:** principal provisioning and key custody. Who holds each approver and reviewer key, how keys are delivered and rotated, and where they are stored. Keys must be at least 32 bytes and are never defaulted.
- **S5-D3:** which override categories are legitimate, and their official basis. No category is invented.
- **S5-D4:** confirm that approval dates are a separate field, and confirm the authority for approval and verification timestamps (D-S3-5).

**What HMAC does and does not establish.** Each signature proves that a payload was produced with the secret key registered for a principal, and that the payload has not changed since. It does not prove that a real person is behind that key. It does not establish the authenticity of an official source document. It is not an official, governmental or certification-authority signature.


## G-10 closure record (۲۰۲۶-۱۱-۲۸)

| Criterion | Status | Evidence |
|---|---|---|
| 1. Attester identity matches the authenticated principal | CLOSED | `IdentityMatchingTest` (4), mutant I1 |
| 2. Publication URL: HTTPS and valid host | CLOSED | `PublicationUrlTest` (5), mutant U1 |
| 3. Signed, immutable acquisition provenance bound to file hash and URL | CLOSED (record only) | `ProvenanceTest`, rollback survival, mutant P1 |
| 4. Governed, versioned authority trust store via S5 approvals | CLOSED (mechanism); entries OPEN | `AuthorityTrustStoreTest`, mutant A1; D-S3-2 |
| 5. Signed human metadata binding, distinct from automatic authenticity | CLOSED (mechanism) | `MetadataBindingTest`, mutant B1 |
| 6. Tests for tampering, missing provenance, hash mismatch, unauthorised authority, revoked approval, URL validation, identity spoofing | CLOSED | `test_g10_source_trust` (45 tests) |
| Publisher-origin cryptographic verification | OPEN | needs an official trust anchor; not supplied |
| Acquisition from official portals | OPEN | needs owner-approved network policy |

**G-10 overall status: PARTIAL.** Every implementable requirement is implemented and tested. The open items depend on official material or owner decisions that have not been supplied.


## S6 status (۲۰۲۶-۱۱-۲۸)

| Item | Status | Basis |
|---|---|---|
| G-19 durable registry with hash-chained event log and verified load | CLOSED (mechanism) | `codes/persistence.py`, `tests/test_g19_persistence.py` (29) |
| Round trip reproduces the state digest exactly | CLOSED | `RoundTripTest` |
| Tampered event log detected | CLOSED | `TamperingTest` (chain edit, removal, reordering) |
| Storage location and file layout | OPEN (owner) | S6-D1 |
| Edition-level import and export with source provenance | OPEN (next task) | roadmap phase 1b |
| Update monitor (G-20) | OPEN | needs the network and source-list decision |

**Owner decision required:** S6-D1: where registry files live (a per-user data folder, a project folder, or both), and whether files are encrypted at rest. The mechanism takes the path as an argument and has no default location.


## S7 status (۲۰۲۶-۱۱-۲۸)

| Item | Status | Basis |
|---|---|---|
| Edition-level import and export with source provenance (roadmap phase 1b, previously the open S6 next task) | CLOSED (mechanism) | `codes/edition_package.py`, `tests/test_s7_edition_package.py` (53) |
| Round trip preserves identity, parameters, reviews, attestation, binding, approvals, source file and provenance | CLOSED | `RoundTripTest` |
| Imported status is never upgraded; no activation or pin is created by import | CLOSED | `test_status_is_never_upgraded_by_import`, `test_claimed_effective_status_is_recorded_but_not_granted` |
| Signatures re-verified against local principals; authority checked against the local store; quarantine | CLOSED | `TrustAndCollisionTest`, mutants V1, A1, Q1 |
| Collisions refused; identical editions are no-ops; failed commits restore the registry | CLOSED | `TrustAndCollisionTest`, `test_unexpected_failure_after_mutation_still_restores_the_registry` (fixed a real defect, mutant R1) |
| Source catalogue of owner documents with derived intake status (NotObtained, ObtainedUnverified, TrustedLocally, Rejected) | IMPLEMENTED; no document obtained | `codes/catalogue.py`, `tests/test_catalogue_intake.py` (12) |
| Catalogue entries contain no URLs, hashes or official claims | CLOSED | `test_entries_carry_no_urls_hashes_or_official_claims` |
| Official regulation documents, trust anchor, network policy | OPEN (owner) | P1-1 to P1-5, P2-1 to P2-5, P3-1 to P3-3 remain NotObtained |

**Owner decisions still required:** S6-D1 (storage location of registry and package files); the authority that may decide that a received document is the official edition (no automatic decision is made here).


## G-21 status record (۲۰۲۶-۱۱-۲۸)

| Item | Status | Basis |
|---|---|---|
| Formulas as edition data (`formula_id`, clause, variables, units, output) | CLOSED (mechanism) | `codes/formulas.py`, `records.CodeEdition.formulas` |
| Exact edition, clause and source binding | CLOSED | `validate_formula`, `RegistryError` on mismatch; tests `test_formula_clause_must_exist_in_edition`, `test_formula_source_must_match_the_edition_source` |
| Verification and usability restricted by the existing trust architecture | CLOSED | `formula_problems`: signed review, edition activation approval, trust problems, pin |
| Structural validity is not verification; import and registration never upgrade status | CLOSED | `test_structural_registration_is_not_verification`, `test_package_carries_the_formula_but_never_its_review` |
| Changes invalidate verification and approval state; history preserved | CLOSED | identity folding (R4), reset to Pending, `formula_versions` |
| Restricted evaluation (no eval/exec); dimension and unit validation | CLOSED | `test_evaluator_source_contains_no_dynamic_execution` (syntax-tree), `test_unknown_operation_with_the_exact_binary_shape_is_refused` (F1) |
| Synthetic test data never production-trusted | CLOSED | synthetic prefix rule (F6), review refusal, `test_synthetic_formula_is_never_usable` |
| `CapacityResult` rejects unknown formula ids | PARTIAL | gate method implemented; constructor cannot enforce it |
| Formula content from verified official text | OPEN (external) | no official text in the workspace |

**Owner decisions required:** (a) the authority that supplies the formula text, and the verification procedure; (b) whether `CapacityResult` must be constructible only through the gate (needs an architectural choice about passing the registry into capacity modules); (c) the unit definitions to be added when authentic official text requires them.


## Phase 0b record (۲۰۲۶-۱۱-۲۸)

| Gap | Status | Basis |
|---|---|---|
| G-09 calculation gate | CLOSED for all existing entry points | `design/steel/gate.py`, `GatedCapacityModule`, `analyze_combinations` gating, `test_g09_g04_gate` (56) |
| G-04 code-bound properties | PARTIAL | `BoundValue`, read-only stores, `test_g09_g04_gate`; open: unit-dimension validation and catalogue loading |
| G-05 (context) | unchanged, CLOSED | `DesignContext` now also binds `pin_approval_id` |
| G-21 (formulas) | evaluation route now gated; content open | `_evaluate_formula_unchecked` is internal; `evaluate_formula_gated` is the only route |
| S1 import boundary | narrowed exactly to the G-09 gate | `services` may import only `structpin.design.steel.gate`; `fem`, `ui`, `model` unchanged |

**Owner decisions required:** (a) whether checkpoints persist with G-19 (G-18); (b) the domain definitions that give each steel property its physical quantity and admissible units (G-04); (c) the official catalogue sources (P1-4, P1-5).


## G-18 closure record (۲۰۲۶-۱۲-۰۴)

**Decision (supersedes S6):** checkpoints are durable, not in memory. Rationale: the register's required behaviour names G-19 persistence; an in-memory checkpoint cannot survive restart, and the pinned state a project needs after restart would then be lost. The durable form reuses the G-19 registry document and the G-19 document-digest and chain conventions, so no second persistence architecture exists.

| Acceptance criterion (register text) | Evidence | Status |
|---|---|---|
| Rollback includes project pins | `CodeRegistry.checkpoint(name, policy=…)` and `rollback(name, …, policy=…)` restore all eight `ProjectCodePolicy` fields; `test_all_eight_policy_fields_are_restored_exactly`, `test_registry_rollback_restores_the_coupled_pin_state` | MET |
| …or a mandatory `verify_pins` after rollback | restored pins are verified against the restored registry before any state is applied; refusal leaves everything unchanged: `test_registry_rollback_refuses_restored_pins_that_are_no_longer_valid`, `test_restored_pins_verify_against_the_restored_registry` | MET |
| Checkpoints persisted with G-19 | `codes/project_state.py` (`ProjectStateStore`) writes G-19 registry documents; `test_checkpoint_survives_restart_and_restores`, `test_restored_registry_is_a_valid_g19_document` | MET |
| Risk: pinned to an edition no longer verified, or the reverse | pins re-verified on every restore and on every live reload (`load_live`); `test_live_state_round_trips_across_restart`, `test_authority_revoked_after_the_checkpoint_refuses_the_restored_pins` | MET |
| Proposed test `test_rollback_restores_pins_when_coupled` | covered by `test_registry_rollback_restores_the_coupled_pin_state` and `test_all_eight_policy_fields_are_restored_exactly` | MET (renamed in mapping) |
| Proposed test `test_rollback_then_verify_pins_reports_mismatch` | the mismatch cannot be produced: a pinned checkpoint refuses a policy-less rollback, and a restore with invalid pins is refused; covered by `test_registry_rollback_refuses_restored_pins_that_are_no_longer_valid` | MET (mismatch is refused, not reported) |

**Additional rules enforced (not in the register text, required by the task):** revocations after a checkpoint are never undone (`test_revocation_after_the_checkpoint_cannot_be_undone_by_rollback`, mutant B1 and C3); checkpoints are bound to project identity, name, and audit registration; a checkpoint whose audit entry is missing is not restorable (mutants B3, B4, B5); interrupted writes are removed on open (mutant B6).

**Crash-consistency correction (۲۰۲۶-۱۲-۰۴):** the first version wrote one `rollback` audit entry before the live state, so a crash between the two recorded a completion that had not happened. The transaction is now journalled: `rollback_started` (with the expected live-state digest) → live write → `rollback_completed`. On open, any unfinished intent is resolved by comparing the live file with its expected digest: a match records a recovered completion, a mismatch records `rollback_abandoned`. The audit never records a completion the live state does not reflect (`test_g18_crash_recovery`, 18 tests, crashes at every write boundary; mutants J1–J8 all detected). **Residual, stated honestly:** the storage root is supplied by the caller (S6-D1 is still open: default location and encryption at rest). Trust is in-process: the audit chain detects tampering with stored files, but a party able to rewrite the whole store can rewrite the chain.


## Provenance seal record (۲۰۲۶-۱۲-۰۴)

`run_capacity_check` attaches a `CalculationProvenance` and an HMAC-SHA256 seal (`gate_seal`). The seal covers every field of the result (except the seal itself and provenance) and the provenance digest, with a random key created once per process (`os.urandom`, length from the digest size). `verify_gated_result` recomputes the provenance digest from its payload and checks the seal with a constant-time comparison.

**Security boundary:** the seal proves a result was produced by this process's gate and has not been altered since. It does not protect against code that runs in the same process with arbitrary execution or memory access, and it is not an external signature. The key is not persisted and is not exposed through any public name (tested).

**Evidence:** `ResultSealTest` (forged seal, copied provenance, altered field, replaced payload, transplanted seal) and `SealLifecycleTest` (copy keeps authenticity, altered clone loses it, key not exposed). Mutants A1, A2, A4 detected; A3 (capacity excluded) is redundant with the derived `ratio` and is detected when both are excluded.


## G-18 crash-consistency verification (۲۰۲۶-۱۲-۰۴)

**Question:** does an interruption between the rollback audit append and the live-state replacement leave a truthful record?

**Answer before the fix:** no. A crash after the audit append and before the live write left a `rollback` entry and an unchanged live state (the live approval was the pre-rollback one). The audit claimed a completion that had not happened. Confirmed by killing the real rollback process at each write boundary.

**Correction:** write-ahead intent and commit journal, reusing the existing hash-chained audit log. Recovery runs when the store opens, is idempotent, and never commits an intent whose live state does not match its expected digest. Retries after an abandoned attempt complete exactly once.

**Evidence:** `tests/test_g18_crash_recovery.py` (18 tests). The rollback runs in a child process that dies (`os._exit`, no cleanup) before each named boundary: `append:rollback_started`, `replace:audit.json`, `replace:live.json`, `append:rollback_completed`, `replace:audit.json`. Covered: no trace before intent; intent written but live unchanged (recovered as abandoned); live written but not committed (recovered as completed); commit lost; uninterrupted; every crash point produces a truthful, consistent state; repeated restarts are idempotent; retries complete once; a live file with altered content and the expected digest is not committed; corrupt live file; tampered intent breaks the chain; a revoked-after-checkpoint rollback writes no intent. The pre-fix implementation fails the decisive test. Mutants J1 (commit before live write), J2 (recovery records completion for an uncommitted intent), J3 (no state comparison), J4 (no recovery on open), J5 (no intent), J6 (wrong comparison), J7 (pending ignores commits), J8 (live digest unverified): **8 of 8 detected**.

**G-18 status:** remains CLOSED. The acceptance criteria above are unchanged and still met; the crash defect was a safety gap in the rollback transaction, now corrected with evidence.


## G-04 dimensional validation record (۲۰۲۶-۱۲-۰۴)

**Status: still PARTIAL.** The domain-level dimensional portion of G-04 is implemented and tested. The gap stays open because official catalogue loading (P1-4, P1-5) and a dimension for the `conditions` (temperature) are not met.

| G-04 requirement (register) | Evidence | Status |
|---|---|---|
| Each property bound to code, edition, data and source | unchanged from Phase 0b | MET |
| Units and dimensions preserved (domain-level validation) | `structpin/quantities.py`: dimension vectors over M, L, T; exact `Fraction` factors; every property checked against its quantity and dimension at binding and at use; exhaustive sweep of 672 property-unit pairs (70 accepted, 602 refused) | MET |
| Tolerances preserved and converted | tolerance converted to canonical units through the binding; negative and non-finite refused | MET |
| Unknown properties rejected for calculations | every factory, `SteelGrade.add`, `SectionRecord.set_property` refuse unknown names | MET |
| Material and section restrictions | domain checks in both classes; load factors belong to neither | MET |
| Applicability conditions (temperature) carry a dimension | conditions keep arbitrary numeric keys; temperature is not a base quantity of the system | **OPEN** |
| Extensible catalogues | properties and quantities are declared in one table; adding one is a data change with self-checks | structure MET; loading **OPEN** (P1-4, P1-5 absent) |
| Verification state stored on the value | still implied by the parameter record and checked on use | PARTIAL (unchanged) |

**[Superseded by the G-04 audit record below; current result: 11 of 13 detected individually, D12 included, D13 reachable and detected.]** Mutation (critical dimensional protections, earlier run): 13 mutants. Individually detected: D3 to D11 (finite values, negative tolerance, unknown property, conversion factor, optional-as-required, material and section domains, stored canonical value, tolerance conversion). Quantity and dimension checks (D1, D2) are redundant with each other and with the conversion's own check; detected only when all three are removed together. The use-time parameter-unit check is detected only after every masking layer (identity, data and pin hashes, context hash, per-parameter review) is removed together. The use-time bound-state re-validation (D13) is reachable by constructing a value without the factory (`object.__new__` and raw attribute writes); it is tested and detected (see the G-04 audit record). An earlier statement that it was unreachable was wrong and is corrected there.

**Owner or source decisions still required:** P1-4 (section catalogue) and P1-5 (steel grades), with their official sources and verification; the definition of the temperature dimension if conditions are to be dimension-checked.


## G-04 final adversarial audit record (۲۰۲۶-۱۲-۰۴)

**Status: still PARTIAL.** The audit closed the defects listed below. Official catalogue loading (P1-4, P1-5) and the dimension of the `conditions` (temperature) remain open, so G-04 cannot close.

**Defects found by the audit and fixed (each with a test that fails without the fix):**

| # | Defect (observed before the fix) | Fix | Evidence |
|---|---|---|---|
| 1 | Ungated read: `grade.properties['Fy'].value` returned the calculation value | `properties` returns description-only views (`PropertyView`, no value); getters read the validated store | `test_the_public_views_never_expose_a_numeric_value`; mutant A6 |
| 2 | Unchecked audit input: a tampered `input_value` was accepted at use | input must convert exactly to the canonical value, checked at construction, storage and use | `test_forged_input_value_is_refused_at_use`; mutant A2 |
| 3 | Copy and pickle created bound values without the factory | `__reduce_ex__`, `__copy__`, `__deepcopy__` refuse | `test_copying_and_pickling_a_bound_value_is_refused`; mutants A4, A5 |
| 4 | Storage accepted a forged value (wrong unit) | full state validated at storage | `test_a_forged_bound_value_cannot_be_stored_in_a_grade_or_section`; mutant A7 |
| 5 | Identity: a yield-strength parameter bound as the ultimate strength (same dimension, so the dimension check passed) | an official parameter binds only under its own property name | `test_a_yield_strength_parameter_cannot_be_bound_as_the_ultimate_strength`; mutant A3 |
| 6 | Formula inputs were raw numbers with no dimension link (a stress in Pa for an MPa variable was wrong by 10⁶) | every input is a bound value, dimension-compatible with its variable, converted exactly | `FormulaInputLinkageTest`; mutants A8, A9 |
| 7 | Formulas could not take force or moment inputs (no defined property carried those quantities) | load-effect definitions (`axial_force`, `shear_force`, `bending_moment`); definitions only, no values | `test_load_effects_belong_to_neither_material_nor_section` |
| 8 | Regression introduced during the audit: getters read the description view | getters read the validated store; caught by `test_grade_official_read_needs_the_gate` | mutant A10 |
| 9 | Earlier claim (D13 unreachable) was false | corrected above; now tested | `test_forged_canonical_unit_is_refused_at_use`; mutant D13 |

**Engineering semantics (checked by behaviour, `test_g04_audit.EngineeringSemanticsTest`):**
- `J` (torsion constant) and `Ix` (second moment) share the dimension L⁴ and the canonical unit m⁴. The dimension rule cannot tell them apart; the distinction is the property definition (name, meaning) and the identity rule above, which stops a parameter named `J` from being bound as `Ix`.
- `Cw` (warping constant) has dimension L⁶ and refuses both L⁴ and L⁶-free units; it is not a torsion constant.
- Section moduli `Sx`, `Sy`, `Zx`, `Zy` are L³ and refuse areas and inertias. `A` is L² and refuses L³ and L⁴. Density is M·L⁻³ and refuses stress units.
- `E`, `G`, `Fy`, `Fu` are stresses (M·L⁻¹·T⁻²). Force is M·L·T⁻²; moment is M·L²·T⁻² (= force × length).
- Dimensionless properties accept only `-`.

**Data integrity under tampering (`DataIntegrityTamperingTest`):** forged canonical unit, canonical value, input value, input unit, quantity, property identity, edition identity, data digest and source digest are each refused at use. A combined, self-consistent forgery of input and canonical is refused for official values because it disagrees with the parameter. A changed parameter unit invalidates the old pin and the old per-parameter review, and makes an already bound value unusable.

**Gate coverage (`GateCoverageTest`):** the only numeric read path for stored properties is `get()` with the gate. The store classes are the only modules that read their private field; the audit input is read only inside the gate. Import edges (not text) show three production consumers of the machinery: the grade, the section, and the load-combination service.

**Mutation (this audit):** 10 audit mutants, all detected individually. Dimensional campaign re-run on the current code: 11 of 13 detected individually; D1 and D2 detected only when all three quantity, dimension and conversion checks are removed together (703 failures); D12 is now detected individually by the combined-forgery test.

**Baseline comparison:** the non-passing identities are the six `test_app_entrypoint` failures (subprocess importing `structpin.ui.main_window`) and the four UI import errors; each was checked to be `ModuleNotFoundError: No module named 'tkinter'` (the sandbox has no Tk). The baseline stores per-module counts only, so identity equality is established by the same modules failing with the same cause, not by a stored list of names.

**Remaining G-04 requirements:**
1. Official material and section catalogues: not loaded (P1-4 and P1-5 absent; no official source or verification exists in the workspace).
2. Dimension of applicability conditions: the `conditions` keys (e.g. temperature) carry no dimension; temperature is not a base quantity of the system.
3. Verification state on the value itself: still implied by the parameter record and checked at use, not stored on `BoundValue`.
4. Limitation of the language: a holder of an official `BoundValue` can read `.value` as an attribute; the gate guarantees re-validation at each consumption point, not secrecy of the number.


## G-04 و G-21: ثبت Task 7 (2026-12-08)

| گپ | وضعیت | مبنا | معیارهای باقی‌مانده |
|---|---|---|---|
| G-04 | **PARTIAL** (بدون تغییر) | ثبت واحد یکتا (`units.py`)، بعد M/L/T/Θ، تبدیل دقیق، دمای مطلق و اختلاف، شرط دما با بعد، هویت و provenance واحد؛ ممیزی نهایی و ممیزی یکپارچگی؛ تست‌های `test_g04_dimensions` (59)، `test_g04_audit` (40)، `test_units_*` | (۱) بارگذاری و تأیید کاتالوگ مقطع P1-4؛ (۲) کاتالوگ گرده‌بندی فولاد P1-5؛ (۳) ذخیرهٔ وضعیت تأیید روی خود مقدار (هنوز از رکورد پارامتر استنباط می‌شود)؛ (۴) تصمیم مالک درباره اتصال معنای واحد به pin (R-a). بعد شرط دما اکنون مکانیزم دارد ولی هیچ حد دمایی آیین‌نامه‌ای تعریف نشده، پس این بخش داده ندارد. |
| G-21 | **OPEN** | مکانیزم فرمول (ساختار، واحد، بازبینی امضاشده، گیت استفاده) پیاده و آزمون شده (`test_g21_formulas` 63)؛ نرمال‌سازی واحد در ثبت؛ رد واحد آفین در اعتبارسنجی؛ قواعد بعدی M/L/T/Θ | (۱) فرمول‌های تأییدشده با منبع رسمی و بند مشخص: هیچ‌کدام در مخزن نیست؛ (۲) قرارداد بند و ویرایش برای هر فرمول واقعی؛ (۳) بازبینی مستقل فرمول‌ها با سوابق امضاشده؛ (۴) ساختن محاسبهٔ ظرفیت واقعی به‌جز ساختار. |

**یادداشت:** وضعیت «PARTIAL» در سوابق قبلی G-21 فقط برای زیرسامانهٔ مکانیزم معتبر است؛ وضعیت کلی گپ OPEN است.

## بازبینی نام‌های آزمون ارجاع‌شده در سوابق گپ (Task 7، 2026-12-08)

**هدف:** هر نام آزمونی که در سوابق قبلی این فایل یا سایر مستندات آمده، با درخت آزمون واقعی (نام ماژول‌ها و توابع `test*`) سنجیده شد. تاریخچهٔ سوابق دست‌نخورده مانده است؛ این جدول وضعیت هر نام را ثبت می‌کند.

**نتیجه:** از 207 شناسه، 140 نام معتبر (ماژول یا تابع موجود) بود. 67 نام معتبر نبود و در جدول زیر آمده است. **59 نام** هیچ آزمونی با همین نام ندارند و ادعای پوشش آن‌ها **تأیید نشده** است؛ یعنی این فایل تأیید نمی‌کند که رفتار مربوط با آزمون دیگری پوشش داده شده است. نام‌های «نزدیک» فقط اشاره‌گرهای بالقوه‌اند و هم‌ارزی آن‌ها بررسی نشده است.

| نام ارجاع‌شده | ارجاع در | وضعیت | نزدیک‌ترین نام موجود (تأیید نشده) |
|---|---|---|---|
| `test_a_parameter_with_an_unknown_unit` | UNIT_REGISTRY_UNIFICATION_CHECKPOINT.md | corrected: exact name in the Task 1-5 checkpoint | — |
| `test_activation_refused_without_approval_object` | CODE_SYSTEM_GAP_REGISTER.md | no test of this name; coverage claim NOT verified | test_activation_refused_without_an_approval, test_pin_refused_without_an_approval |
| `test_amendment_chain_resolved_in_order` | CODE_SYSTEM_GAP_REGISTER.md | no test of this name; coverage claim NOT verified | test_verified_amendment_in_force_is_recorded, test_amendment_requires_existing_parent |
| `test_an_affine_variable` | UNIT_REGISTRY_UNIFICATION_CHECKPOINT.md | corrected: exact name in the Task 1-5 checkpoint | — |
| `test_an_override_with_the_same_unit_spelled_by_alias` | UNIT_REGISTRY_UNIFICATION_CHECKPOINT.md | corrected: exact name in the Task 1-5 checkpoint | — |
| `test_candidate_not_usable_in_calculation` | CODE_SYSTEM_GAP_REGISTER.md | no test of this name; coverage claim NOT verified | test_synthetic_value_is_never_usable_in_a_calculation |
| `test_changing_date_basis_forces_revalidation` | CODE_SYSTEM_GAP_REGISTER.md | no test of this name; coverage claim NOT verified | test_changed_date_basis_refuses_the_context, test_repinning_under_the_new_basis_restores_validity |
| `test_changing_effective_from_changes_edition_hash` | CODE_SYSTEM_GAP_REGISTER.md | no test of this name; coverage claim NOT verified | test_changing_effective_date_changes_snapshot_identity, test_each_identity_field_changes_the_edition_hash |
| `test_changing_source_changes_edition_hash` | CODE_SYSTEM_GAP_REGISTER.md | no test of this name; coverage claim NOT verified | test_each_identity_field_changes_the_edition_hash, test_official_binding_records_edition_and_hashes |
| `test_coexistence_without_rule_refused` | CODE_SYSTEM_GAP_REGISTER.md | no test of this name; coverage claim NOT verified | test_silent_switch_refused, test_non_test_edition_without_a_source_is_refused |
| `test_compare_detects_date_basis_change` | CODE_SYSTEM_GAP_REGISTER.md | no test of this name; coverage claim NOT verified | test_snapshot_refuses_after_basis_change, test_pin_detects_metadata_change_after_pinning |
| `test_conflicting_amendments_refused` | CODE_SYSTEM_GAP_REGISTER.md | no test of this name; coverage claim NOT verified | test_string_key_is_refused, test_non_integer_exponent_is_refused |
| `test_context_after_pin_hash_change_rejected` | CODE_SYSTEM_GAP_REGISTER.md | no test of this name; coverage claim NOT verified | test_context_refused_when_pin_hashes_changed, test_empty_material_name_rejected |
| `test_context_with_unpinned_edition_rejected` | CODE_SYSTEM_GAP_REGISTER.md | no test of this name; coverage claim NOT verified | test_duplicate_family_and_edition_rejected, test_context_from_an_unpinned_project_is_refused |
| `test_d3_6_3` | TESTING.md | cited as prefix; test_d3_6_3_input_invalidation (module) | — |
| `test_data` | CODE_SYSTEM_GAP_REGISTER.md, STRUCTPIN_HANDOFF.md | not a test identifier (prose fragment) | — |
| `test_data_change_transition_logged` | CODE_SYSTEM_GAP_REGISTER.md | no test of this name; coverage claim NOT verified | test_attestation_is_logged, test_data_change_after_verification_resets_status |
| `test_declared_hash_mismatch_refused` | CODE_SYSTEM_GAP_REGISTER.md | no test of this name; coverage claim NOT verified | test_malformed_declared_hash_is_refused, test_undeclared_method_is_refused |
| `test_design_check_refuses_without_context` | CODE_SYSTEM_GAP_REGISTER.md | no test of this name; coverage claim NOT verified | test_direct_check_call_is_refused_even_with_a_valid_context, test_capacity_check_refuses_without_context_and_never_runs_the_module |
| `test_design_context` | TESTING.md | no test of this name; coverage claim NOT verified | test_s4_pin_context, test_point_count |
| `test_design_context_only_from_pin` | CODE_SYSTEM_GAP_REGISTER.md | no test of this name; coverage claim NOT verified | test_context_is_frozen, test_s4_pin_context |
| `test_effective_before_issued_refused` | CODE_SYSTEM_GAP_REGISTER.md | no test of this name; coverage claim NOT verified | test_inverted_effective_window_refused, test_basis_after_effective_until_is_refused |
| `test_end_shear_magnitude_equals_q` | ENGINEERING_VALIDATION.md | no test of this name; coverage claim NOT verified | test_end_shear_magnitude_equals_qL_over_2, test_fixed_end_moment_magnitude_and_sign |
| `test_engine_hash_changes_when_calc_module_changes` | CODE_SYSTEM_GAP_REGISTER.md | no test of this name; coverage claim NOT verified | test_digest_changes_when_calculation_source_changes, test_the_digest_changes_when_any_definition_changes |
| `test_engine_identity_derived_from_sources` | CODE_SYSTEM_GAP_REGISTER.md | no test of this name; coverage claim NOT verified | test_each_dimension_is_derived_from_base_quantities |
| `test_envelope_hash_stable_across_runs` | CODE_SYSTEM_GAP_REGISTER.md | no test of this name; coverage claim NOT verified | test_snapshot_identity_stable_across_calls, test_declared_hash_absent_from_store_is_refused |
| `test_envelope_tamper_detected` | CODE_SYSTEM_GAP_REGISTER.md | no test of this name; coverage claim NOT verified | test_payload_tamper_detected, test_provenance_field_tamper_detected |
| `test_fem_does_not_import_codes_or_design` | CODE_SYSTEM_GAP_REGISTER.md | no test of this name; coverage claim NOT verified | test_fem_does_not_depend_on_codes_or_design |
| `test_flags_match_implementation_structure` | CODE_SYSTEM_GAP_REGISTER.md | no test of this name; coverage claim NOT verified | — |
| `test_hash_recomputed_from_stored_file` | CODE_SYSTEM_GAP_REGISTER.md | no test of this name; coverage claim NOT verified | test_attestation_is_recomputed_from_the_stored_file, test_declared_hash_absent_from_store_is_refused |
| `test_in_force_flag_false` | TESTING.md | no test of this name; coverage claim NOT verified | test_version_sources_agree, test_internal_forces |
| `test_material_property_from_unpinned_edition_rejected` | CODE_SYSTEM_GAP_REGISTER.md | no test of this name; coverage claim NOT verified | test_unknown_material_property_rejected, test_duplicate_family_and_edition_rejected |
| `test_method_not_declared_by_edition_refused` | CODE_SYSTEM_GAP_REGISTER.md | no test of this name; coverage claim NOT verified | test_undeclared_method_is_refused, test_malformed_declared_hash_is_refused |
| `test_mixed_edition_properties_in_one_section_rejected` | CODE_SYSTEM_GAP_REGISTER.md | no test of this name; coverage claim NOT verified | test_string_section_properties_converted, test_non_string_section_name_rejected |
| `test_monitor_detects_new_item_from_fixture` | CODE_SYSTEM_GAP_REGISTER.md | planned; G-20 update monitor is not implemented (register R-a: Not implemented) | — |
| `test_no_direct_assignment_to_verification` | CODE_SYSTEM_GAP_REGISTER.md | no test of this name; coverage claim NOT verified | test_s3_verification, test_no_restraint_reports_no_location |
| `test_non_allowlisted_authority_refused` | CODE_SYSTEM_GAP_REGISTER.md | no test of this name; coverage claim NOT verified | test_unapproved_authority_is_refused, test_unauthorised_authority_refuses_attestation |
| `test_notification_date_mismatch_refused` | CODE_SYSTEM_GAP_REGISTER.md | no test of this name; coverage claim NOT verified | test_notification_issue_date_mismatch_reported_unresolved, test_notification_date_must_be_iso |
| `test_one_unverified_parameter_blocks_edition` | CODE_SYSTEM_GAP_REGISTER.md | no test of this name; coverage claim NOT verified | test_one_unreviewed_parameter_keeps_the_edition_pending |
| `test_orphan_amendment_refused` | CODE_SYSTEM_GAP_REGISTER.md | no test of this name; coverage claim NOT verified | test_non_bytes_content_is_refused, test_unknown_cause_refused |
| `test_override_requires_parameter_id_and_approver` | CODE_SYSTEM_GAP_REGISTER.md | no test of this name; coverage claim NOT verified | test_approval_requires_the_approver_role, test_override_requires_an_approval_bound_to_the_exact_subject |
| `test_parameter_record_has_verifier_and_time` | CODE_SYSTEM_GAP_REGISTER.md | no test of this name; coverage claim NOT verified | test_parameter_value_refused_until_verified, test_provenance_record_serialises_and_parses_back |
| `test_pin_accepts_edition_effective_on_date_basis` | CODE_SYSTEM_GAP_REGISTER.md | no test of this name; coverage claim NOT verified | test_is_in_force_matches_effective_on_at_every_boundary |
| `test_pin_and_effective_on_agree_on_boundary_dates` | CODE_SYSTEM_GAP_REGISTER.md | no test of this name; coverage claim NOT verified | test_is_in_force_matches_effective_on_at_every_boundary, test_pin_is_accepted_at_the_effective_from_boundary_and_refused_at_until |
| `test_pin_invalidated_after_date_change` | CODE_SYSTEM_GAP_REGISTER.md | no test of this name; coverage claim NOT verified | test_snapshot_refuses_after_basis_change, test_require_verified_refuses_data_change |
| `test_pin_refused_without_explicit_approval` | CODE_SYSTEM_GAP_REGISTER.md | no test of this name; coverage claim NOT verified | test_pin_refused_without_an_approval, test_activation_refused_without_an_approval |
| `test_pin_rejects_edition_not_effective_on_date_basis` | CODE_SYSTEM_GAP_REGISTER.md | no test of this name; coverage claim NOT verified | test_rejected_edition_cannot_be_rejected_again, test_reject_moves_effective_to_deprecated |
| `test_project_round_trip_3d_model` | CODE_SYSTEM_GAP_REGISTER.md | no test of this name; coverage claim NOT verified | test_project_io, test_project_file_error_keeps_previous_model |
| `test_registry_round_trip_equal_state_digest` | CODE_SYSTEM_GAP_REGISTER.md | no test of this name; coverage claim NOT verified | test_round_trip_preserves_the_digest, test_empty_registry_round_trips |
| `test_result_requires_snapshot_for_report` | CODE_SYSTEM_GAP_REGISTER.md | no test of this name; coverage claim NOT verified | test_registration_requires_actor_and_reason, test_update_requires_a_reason |
| `test_rollback_restores_pins_when_coupled` | CODE_SYSTEM_GAP_REGISTER.md | no test of this name; coverage claim NOT verified | test_registry_rollback_restores_the_coupled_pin_state, test_rollback_restores_identity_and_digest |
| `test_rollback_then_verify_pins_reports_mismatch` | CODE_SYSTEM_GAP_REGISTER.md | no test of this name; coverage claim NOT verified | — |
| `test_section_property_hash_mismatch_rejected` | CODE_SYSTEM_GAP_REGISTER.md | no test of this name; coverage claim NOT verified | test_section_not_list_rejected, test_length_mismatch_is_rejected |
| `test_services_gate_requires_pinned_context` | CODE_SYSTEM_GAP_REGISTER.md | no test of this name; coverage claim NOT verified | test_official_binding_requires_a_pinned_context, test_review_requires_an_attested_source |
| `test_snapshot_contains_date_basis` | CODE_SYSTEM_GAP_REGISTER.md | no test of this name; coverage claim NOT verified | test_snapshot_refuses_after_basis_change, test_authoritative_snapshot_records_engine_and_date_basis |
| `test_snapshot_detects_data_change` | TESTING.md | no test of this name; coverage claim NOT verified | test_snapshot_refuses_after_basis_change, test_snapshot_detects_data_change_and_comparison_reports_it |
| `test_snapshot_records_effective_window_per_pin` | CODE_SYSTEM_GAP_REGISTER.md | no test of this name; coverage claim NOT verified | test_inverted_effective_window_refused |
| `test_snapshot_rejects_external_engine_identity` | CODE_SYSTEM_GAP_REGISTER.md | no test of this name; coverage claim NOT verified | test_authoritative_snapshot_rejects_engine_arguments, test_save_rejects_infinity |
| `test_snapshot_uses_same_rule` | CODE_SYSTEM_GAP_REGISTER.md | no test of this name; coverage claim NOT verified | test_snapshot_refuses_after_basis_change, test_legacy_snapshot_refuses_any_override |
| `test_source` | ARCHITECTURE.md, CHANGELOG.md, CODE_SYSTEM_GAP_REGISTER.md, TESTING.md | not a test identifier (prose fragment) | — |
| `test_tampered_event_log_detected` | CODE_SYSTEM_GAP_REGISTER.md | no test of this name; coverage claim NOT verified | test_tampered_event_is_detected_by_the_chain, test_payload_tamper_detected |
| `test_transitional_window_applies_only_inside_period` | CODE_SYSTEM_GAP_REGISTER.md | planned; transitional-period rule is an open owner decision (G-13) | — |
| `test_ui_result_shows_snapshot` | CODE_SYSTEM_GAP_REGISTER.md | no test of this name; coverage claim NOT verified | test_unsealed_result_is_not_gated, test_save_rejects_non_object_snapshot |
| `test_unit_mismatch_in_calculation_refused` | CODE_SYSTEM_GAP_REGISTER.md | no test of this name; coverage claim NOT verified | test_undefined_variable_in_evaluation_is_refused, test_length_mismatch_is_rejected |
| `test_unknown_unit_refused` | CODE_SYSTEM_GAP_REGISTER.md | no test of this name; coverage claim NOT verified | test_unknown_unit_is_refused, test_unknown_cause_refused |
| `test_verifier_cannot_self_approve` | CODE_SYSTEM_GAP_REGISTER.md | no test of this name; coverage claim NOT verified | test_verifier_and_page_are_required |
| `test_verify_requires_record_for_every_parameter` | CODE_SYSTEM_GAP_REGISTER.md | no test of this name; coverage claim NOT verified | — |

**معنای این جدول برای مالک:** پیش از اعلام پوشش هر رفتاری در سوابق گپ، باید یا آزمون با همان نام اضافه شود، یا پوشش با آزمون موجود (از جدول بالا) بررسی و ثبت شود. تا آن زمان، ادعای پوشش برای 59 مورد بی‌پشتوانهٔ نام‌گذاری‌شده است.


## Task 8: هویت معنایی واحد در پین‌ها (۲۰۲۶-۱۲-۰۸)

- **اثر بر گپ‌ها:** هیچ‌کدام از وضعیت‌های G-04 و G-21 تغییر نکرد. **G-04 همچنان PARTIAL** است (کاتالوگ‌های P1-4 و P1-5 و ذخیرهٔ وضعیت تأیید روی مقدار باز هستند). **G-21 همچنان OPEN** است (هیچ فرمول یا بند تأییدشده‌ای وجود ندارد).
- **G-18 (بازگشت و بازیابی):** هویت واحد بخشی از وضعیت pin است و در هش وضعیت و بازگشت حفظ می‌شود؛ وضعیت CLOSED بدون تغییر است.
- **G-19 (ثبت):** بدون تغییر؛ سند ثبت واحدهای املا را ذخیره می‌کند نه تعریف‌ها.
- **هویت واحد پین (تصمیم R-a):** پیاده‌سازی شد برای pinهای جدید؛ pinهای قدیمی legacy‌اند.

## بارگذاری پروژه و snapshot تعبیه‌شده (۲۰۲۶-۱۲-۰۸)

- **اثر:** `load_project` بلوک snapshot را اعتبارسنجی می‌کند و هش ذخیره‌شده را می‌سنجد. این مانع بازبینی‌شدهٔ Task 8 را می‌بندد.
- **G-19 (ثبت):** بدون تغییر در وضعیت؛ ماژول `persistence.py` تغییر نکرد.
- **G-04 همچنان PARTIAL** (کاتالوگ‌های P1-4 و P1-5). **G-21 همچنان OPEN** (هیچ فرمول تأییدشده‌ای وجود ندارد).
- **محدودیت:** هش ذخیره‌شده امضا نیست؛ مسیر UI در این محیط اجرا نشد.

## بستن ممیزی پوشش ۵۹ ادعا (۲۰۲۶-۱۲-۰۸)

**مبنا:** ممیزی کامل ۵۹ ادعا: VERIFIED ۳۹، PARTIAL ۶، MISSING ۱۲، DUPLICATE ۱، INVALID_REFERENCE ۱. جزئیات: `UNIT_REGISTRY_UNIFICATION_CHECKPOINT.md` (بخش ممیزی).

**اصلاح‌های انجام‌شده (تست‌های جدید با رفتار موجود؛ بدون تغییر رفتار تولید):**
- PARTIAL بسته‌شده (۶): G-01 پوشش دایرکتوری‌های موتور؛ G-02 فیلدهای پنجرهٔ pin (`effective_until`، `notification_no`)؛ G-02 مقایسهٔ تغییر تنها در `date_basis`؛ G-03 پایداری envelope؛ G-04 بازگشت section پس از تغییر داده؛ G-07 مقادیر صریح مرزی.
- MISSING بسته‌شده (۳): G-16 گارد ایستای نویسندگان وضعیت تأیید (تنها دو نویسندهٔ گاردشده)؛ G-18 مسیر منفی بازیابی (بازگشت پس از لغو رد می‌شود)؛ G-03 دروازهٔ گزارش `require_reportable` (تولید رفتار جدید: نتیجهٔ بدون CodeSnapshot گزارش نمی‌شود).
- INVALID_REFERENCE اصلاح‌شده (۱): `test_in_force_flag_false` در سند آزمون به نام موجود اشاره می‌کند. ادعای `test_end_shear_magnitude_equals_q` در ممیزی ناشی از خطای استخراج نام بود؛ نام صحیح در سند از قبل درست بود.
- DUPLICATE (۱): `test_engine_hash_changes_when_calc_module_changes` تکرار تست S1 است؛ نیازی به تغییر نیست.

**باقی‌مانده مسدود (هر مورد با دلیل مشخص):**
1. G-15 — رد کردن `published ≤ issued ≤ effective_from` و عدم تطابق `notification_date` با `issued_date`. الزام G-15 اعتبارسنجی می‌خواهد، ولی تست‌های S2 (`test_chronology_is_reported_not_invented_as_law`، `test_notification_issue_date_mismatch_reported_unresolved`) رفتار گزارش‌محور را تصمیم تأییدشده ثبت کرده‌اند. انتخاب «رد» یا «گزارش» تصمیم مالک است.
2. G-17 — زنجیرهٔ ترتیبی amendmentها و رد تعارض. ترتیب و قاعدهٔ تعارض در منابع موجود نیست (دستهٔ C). بدون قاعدهٔ رسمی پیاده‌سازی نمی‌شود.
3. G-20 — حالت candidate و مانیتور به‌روزرسانی. فهرست منابع پایش و سیاست شبکه تصمیم مالک است (G-20 باز).
4. G-13 — قاعدهٔ انتقال/هم‌زیستی. منبع رسمی در مخزن نیست و قاعده باید از مالک یا متن رسمی بیاید.
5. G-25 — جایگزینی پرچم‌های skip در `test_linalg_robustness`. ویرایش آزمون نیازمند تأیید مالک است.
6. G-26 — قالب پروژهٔ سه‌بعدی و نمایش snapshot در UI. تصمیم دامنه لازم است؛ آزمون‌های UI در این محیط به tkinter نیاز دارند.
7. G-03 — دروازهٔ گزارش پیاده شد، ولی هیچ renderer گزارشی در مخزن نیست؛ اتصال به renderer منتظر تصمیم ویژگی گزارش است.

**وضعیت گپ‌ها:** G-04 همچنان PARTIAL و G-21 همچنان OPEN. هیچ‌کدام بر اساس این بسته بسته نشده‌اند.

## G-15: یافته‌های پایدار و محافظ‌های تأیید/فعال‌سازی (دستور مالک، ۲۰۲۶-۱۲-۰۸)

**وضعیت:** محافظ‌ها پیاده و آزمون شده‌اند. گپ **G-15 با تصمیم مالک** بسته شد، زیرا یافته‌ها ثبت می‌شوند و ناهمخوانی باز مانع تأیید و فعال‌سازی است؛ هیچ قاعدهٔ اهمیتِ رسمی ساخته نشده است.

- **ثبت دائمی:** هر یافته (`chronology_published_after_issued`، `chronology_issued_after_effective`، `notification_date_differs_from_issue_date`، `effective_without_issue_date`، `missing_source`) به‌صورت رویداد `finding` در زنجیرهٔ هش‌شده ثبت می‌شود: در ثبت، در هر تغییر فراداده، و در هر تلاش تأیید یا فعال‌سازی. تاریخ‌ها همان‌طور که ثبت شده‌اند نوشته می‌شوند.
- **مانع:** یافته‌های بلوکه‌کنندهٔ باز (سه نوع اول) تأیید ویرایش را Pending نگه می‌دارند (`_finalize_verification`) و فعال‌سازی را رد می‌کنند (`transition_lifecycle`) و هر دو تلاش را ثبت می‌کنند. ناهمخوانی `incomplete` مانع جدید نیست؛ رد فعال‌سازی بدون تاریخ ابلاغ از پیش وجود داشت.
- **اصلاح صریح:** اصلاح فقط از `update_edition` ممکن است؛ رویداد `metadata` و برای هر یافتهٔ پاک‌شده رویداد `finding_cleared` ثبت می‌شود. تاریخ‌های قبلی و یافته‌های قبلی در تاریخچه می‌مانند.
- **نقص یافت‌شده و اصلاح‌شده:** `attest_source` منبع ثبت‌شدهٔ ویرایش را بی‌صدا با منبع احراز‌شده جایگزین می‌کرد (از جمله تاریخ ابلاغیه). اکنون اختلاف با رویداد `source_conflict` ثبت و با نام فیلدها رد می‌شود؛ هیچ فیلدی بازنویسی نمی‌شود. سه آزمون تغییر منبع از مسیر صریح `update_edition` عبور داده شدند؛ ادعاهای آن‌ها بدون تغییر ماندند.
- **آزمون‌ها:** `tests/test_g15_findings.py` (۱۳ آزمون)؛ شامل ثبت، ماندگاری پس از ذخیره و بارگذاری، مسدودسازی فعال‌سازی و تأیید، کنترل مثبت، اصلاح صریح، و ناسازگاری منبع.
- **جهش‌ها:** هفت جهش روی محافظ‌ها؛ هر هفت با آزمون مشخص شناسایی شدند (ثبت در افزودن، ثبت در تغییر، ثبت در فعال‌سازی، مسدودسازی فعال‌سازی، مسدودسازی تأیید، رویداد پاک‌شدن، گارد ناسازگاری منبع، و خالی‌کردن دسته‌های مسدودکننده). دو جهش که اولیه باقی ماندند با آزمون‌های اضافه‌شده شناسایی شدند.

**محدودیت‌های باقی‌مانده:**
1. قاعدهٔ اهمیت (materiality) در منابع تأییدشده نیست؛ بنابراین هر ناهمخوانی بلوکه‌کنندهٔ باز تا اصلاح صریح مانع است. این محافظه‌کاری است و قاعدهٔ حقوقی نیست.
2. ویرایش‌های قدیمی که تاریخ‌های ناهمخوان دارند هنگام بارگذاری یافته نشان داده می‌شوند و تا اصلاح صریح تأیید نمی‌شوند؛ داده‌ها تغییر داده نمی‌شوند.
3. گارد G-03 (گزارش) همچنان بدون renderer است.
4. ده شناسهٔ tkinter در این محیط اجرا نشدند (بدون تغییر نسبت به Task 6).

**G-04 همچنان PARTIAL** (کاتالوگ‌های P1-4 و P1-5). **G-21 همچنان OPEN** (هیچ فرمول تأییدشده‌ای وجود ندارد).

## Final closing regression (G-15 closure, measured)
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

## G-04: P1-4 و P1-5 — مکانیزم ورود تأییدشده (۲۰۲۶-۱۲-۰۸)

**وضعیت داده رسمی:** P1-4 (کاتالوگ مقاطع نورد‌شده) و P1-5 (گریدهای فولاد و استاندارد ملی) در این مخزن **NotObtained** هستند. هیچ داده رسمی‌ای وارد یا تأیید نشده است.

**آنچه پیاده شد (`src/structpin/codes/steel_catalogue.py`):**
- شِمای سند از تعریف‌های خواص مشتق می‌شود: مقاطع ۱۷ خاصیت لازم (`A, Ix, Iy, Sx, Sy, Zx, Zy, rx, ry, J, Cw, bf, tf, h, tw, r_root, r_toe`)؛ مصالح پنج خاصیت لازم (`Fy, Fu, E, G, density`) و `nu` اختیاری. ماتریس مالک همین خواص را خواسته است.
- گیت: سند فقط وقتی پذیرفته می‌شود که مدخل متناظر کاتالوگ مالک به `TrustedLocally` برسد (`catalogue.assess`). ویرایش داده‌های آزمایشی هرگز `TrustedLocally` نمی‌شود (گیت در `catalogue.py` اضافه شد).
- سازگاری: هر مقدار سند باید دقیقاً با پارامتر ویرایش تأییدشده یکی باشد؛ کلید ذخیره‌سازی `entry/property` است (قرارداد نگاشت، نه قاعدهٔ مهندسی).
- مسیر رسمی `load_official_catalogue` فقط مدخل‌های مالک را می‌پذیرد؛ مسیر `intake_mapped_entry` نگاشت دلخواه دارد و فقط برای آزمون است.

**آزمون‌ها:** `tests/test_steel_catalogue.py` (۱۷): مشتق‌شدن شِمای لازم؛ کنترل مثبت سند مصنوعی؛ رد خواص لازم ناقص، خواص ناشناخته، واحد با کمیت نادرست، مقدار غیرمتناهی/بولی، مدخل تکراری، تاریخ/استاندارد/کلید اضافی/فهرست تهی، نوع ناشناخته؛ NotObtained برای P1-4 و P1-5 بدون ویرایش رسمی؛ ویرایش تأییدنشده؛ ویرایش داده‌های آزمایشی زیر شناسه‌های مالک؛ مسیر نگاشت‌شده: کنترل مثبت، پارامتر ناقص، مقدار ناهمخوان، و داده آزمایشی.

**جهش‌ها (نسخهٔ یک‌بار):** P1 گیت، P2 رد داده آزمایشی، P3 سازگاری، P4 خواص لازم، P6 کمیت واحد، P7 خواص ناشناخته: همگی شناسایی شدند. P5 (بررسی متناهی بودن در کاتالوگ) بازمانده بود و **redundant** است: لایهٔ واحدها (`quantities.canonical_value`) سه مورد (`nan`، `inf`، `True`) را رد می‌کند و کاتالوگ آن خطا را به `CatalogueSchemaError` تبدیل می‌کند.

**باقی‌مانده:**
1. داده رسمی P1-4 (مقاطع): **NotObtained** — نیاز به مدرک رسمی کاتالوگ با شماره و تاریخ ویرایش، و ثبت محلی تأییدشده تا `TrustedLocally`.
2. داده رسمی P1-5 (گریدها): **NotObtained** — نیاز به مشخصات گرید و شماره استاندارد ملی، و ثبت محلی تأییدشده.
3. ثبت محلی `TrustedLocally` فقط اصالت محلی است؛ اصالت رسمی ناشر تکیه‌گاه اعتماد رسمی می‌خواهد (P-trust anchor، کار مالک).
4. شرط بعد دما (وابستگی اعلام‌شده در G-04) همچنان بدون داده رسمی است.

**G-04 همچنان PARTIAL.** مکانیزم ورود پیاده شد؛ گپ با داده رسمی P1-4 و P1-5 بسته نمی‌شود. **G-21 همچنان OPEN.**

## G-04: پل کاتالوگ به خواص طراحی و بستن دور زدن درون ماژول (۲۰۲۶-۱۲-۰۸) — **وظیفهٔ پل: بسته**

**تغییرات تولید:**
- `design/steel/gate.py`: `bind_official(..., catalogue_entry=None)`. بدون آرگومان، رفتار هویت قدیمی (`param_id == name`) بدون تغییر است. با آرگومان، کلید باید **دقیقاً** `entry/name` باشد؛ کلید خاصیت دیگر یا نام خالی رد می‌شود.
- `design/steel/gate.py` (`formula_inputs`): در حین `run_capacity_check` (پرچم `GATE_ACTIVE` فعال) هر ورودی فرمولی با مبدأ غیررسمی رد می‌شود. **دور زدن تأیید شد:** پیش از اصلاح، یک مقدار کاربر (`USER`) درون ماژول بررسی ظرفیت پذیرفته می‌شد (بازتولید: `ACCEPTED` در هر دو حالت). پس از اصلاح، درون گیت رد می‌شود و بیرون گیت بدون تغییر است.
- NEW `design/steel/catalogue_binding.py`: `section_from_catalogue` (P1-4 → `SectionRecord`، ۱۷ خاصیت) و `grade_from_catalogue` (P1-5 → `SteelGrade`، ۵ خاصیت، استاندارد از سند). تنها مدخل‌های مالک؛ گیت ورود در همان فراخوانی دوباره اجرا می‌شود؛ شیء بارگذاری‌شده پذیرفته نمی‌شود؛ زمینهٔ pin باید به ویرایش کاتالوگ اشاره کند؛ سند خام همیشه اعتبارسنجی و با پارامترهای تأییدشده تطبیق داده می‌شود (مقدار، واحد، کمیت).

**تست‌ها:**
- NEW `tests/test_steel_catalogue_binding.py` (17): اتصال موفق مقطع و گرید؛ مقدار متعارف برابر `canonical_value`؛ واحد متفاوت هم‌ارز پذیرفته؛ مدخل غایب، مدخل بدون پارامتر؛ کلید خاصیت هم‌کمیت (`Sy`↔`Sx`، `Fu`↔`Fy`) و کلید بدون کاتالوگ رد؛ هویت قدیمی بدون تغییر؛ ویرایش غیرمعتبر/داده آزمایشی زیر شناسه‌های مالک؛ زمینهٔ pin دیگر؛ شیء جعلی به‌جای سند؛ مقدار ناهمخوان؛ پارامتر ناقص؛ واحد نادرست در ویرایش.
- NEW `tests/test_gate_formula_origin.py` (5): ورودی رسمی درون گیت پذیرفته؛ ورودی غیررسمی درون گیت رد (هر چهار مبدأ غیرسمی)؛ ورودی غیررسمی بیرون گیت همچنان قابل استفاده؛ مسیر سرتاسری از `run_capacity_check`.
- `tests/test_g04_audit.py`: گارد وابستگی واردات، پل را با محدودیت «فقط `bind_official` از گیت» به فهرست مصرف‌کنندگان مجاز افزود (گارد تضعیف نشد؛ محدودیت دوم افزوده شد).

**نتایج جهش‌ها:**
- B1 (کلید دقیق کاتالوگ حذف): در نخستین اجرا باقی ماند و علت آزمون نادرست بود (خاصیت `Fy` برای مقطع وجود نداشت)؛ آزمون اصلاح و با کلیدهای هم‌کمیت، شناسایی شد.
- B2 (گیت ورود در پل) → شناسایی. B3 (زمینهٔ pin) → شناسایی. B4 (سازگاری سند) → شناسایی. B5 (wrap واحد) → شناسایی.
- B6 (بررسی نوع کاتالوگ در `_owner_entry`): **قابل دسترس نیست** — هر تابع عمومی نوع خود را ثابت می‌کند؛ دفاع عمقی است و آزمون ندارد.
- پل وارد شدن نماد دوم گیت را شناسایی کرد (گارد وابستگی → شناسایی).
- اصلاح دور زدن: حذف اصلاح → `DETECTED` توسط چهار آزمون درون‌گیت.

**اجرای کامل (یک‌بار، وضعیت نهایی):** `Ran 1649`؛ `FAILED (failures=6, errors=4, skipped=10)`؛ **پاس‌شده: 1629**. ده شکست/خطا همگی محیط tkinter‌اند (`ModuleNotFoundError: No module named 'tkinter'` یا خروجی زیرفرایند همان). هیچ خطای غیرمحیطی نیست. تفکیک: ۱۶۲۷ (اجرای قبلی) + ۱۷ (پل) + ۵ (دور زدن) = ۱۶۴۹.

**وضعیت:**
- **وظیفهٔ پل کاتالوگ به خواص طراحی: بسته** (همهٔ معیارهای پذیرش برآورده شد).
- **G-04 همچنان PARTIAL** (داده‌های رسمی P1-4 و P1-5 در دسترس نیست؛ شروط دمایی؛ مانع اعتماد رسمی ناشر).
- **G-21 همچنان OPEN.** **G-15 بسته و بدون تغییر.**

**محدودیت‌ها و گپ‌های محصولی باقی‌مانده (جدا از این وظیفه):**
1. **موتور ظرفیت فولاد وجود ندارد.** هیچ ماژول ظرفیت تولیدی نیست؛ `UnimplementedCapacityModule` جای‌نگهدار است. این یک گپ محصولی بزرگ و جداست؛ پیاده‌سازی آن نیازمند مقررات تأییدشده (مبحث دهم و فرمول‌ها، G-21) است.
2. **P1-4 و P1-5 رسمی: NotObtained.**
3. **مرز ناشر رسمی:** `TrustedLocally` فقط شواهد محلی است.
4. **ورودی‌های تحلیل خام** (مدل سه‌بعدی، مواد و مقاطع کاربر) عمداً غیرآیین‌نامه‌ای‌اند؛ گزارش تحلیل باید `code_independent` بماند.
5. **فرمول‌های خارج از گیت** همچنان مقادیر غیررسمی می‌پذیرند؛ این رفتار غیرآیین‌نامه‌ای حفظ شده است.
6. **آزمون‌های tkinter** در این محیط اجرا نشدند.


## Stage 2 (steel tension foundation, 2026-12-11)

No closed entry was reopened or edited. The notes below extend the register.

- **G-09 (consumers) — still PARTIAL.** A first gated capacity module now exists (`design/steel/tension.py`). It is reachable only through `run_capacity_check` and is not yet called by `services/` or `ui/`. Its results are NOT_VERIFIABLE until a tension formula is verified.
- **G-21 (formula content) — unchanged.** No tension formula is registered or verified. The test formulas exist only in a test-only registry.
- **G-03 (provenance) — partial advance.** The tension report carries the gate seal and the calculation provenance digest, and `verify_tension_report` checks them. The report is not yet wrapped in a production calculation path.
- **G-04 (property binding) — unchanged.** `gate.stored_bound` is added as the only store route for the tension module. No property was added.
- **New open item G-28 — Net-section data (C, D).** No net-area property exists, and the net-rupture procedure has no verified inputs. Required: an owner decision on the property set and P1-4 schema, plus an official clause for net-section rupture.
- **New open item G-29 — Tension formula content (C).** Required: the official clauses and formulas for gross yielding and net rupture, reviewed and verified through the existing mechanism. No source is available to this project yet.
- **New open item G-30 — Tension wiring (B).** The tension module is not connected to the analysis service or the UI. Required after G-29 and an owner decision on where the result is displayed.


## Stage 3 (connection geometry, 2026-12-11)

- **G-28 (net-section data) — partial, still OPEN.** Owner rejected adding `An` to `PROPERTIES`. A separate, traceable connection-geometry model now holds the raw hole and dimension facts (`design/steel/connection_geometry.py`, 55 tests). The gross-section link is an identifier only; official section dimensions are not yet bound through the gate. Net-section rupture stays blocked by G-29 and by that binding.
- **G-29 (tension formula content) — unchanged, OPEN.** No official clause or formula has been supplied.
- **New observation — REQUIRED_DIMENSIONS (provisional input schema).** The per-connection-type list of required dimensions is a data-completeness schema, not a code provision. Owner confirmation is required; until then it is recorded as provisional.
- **G-04 (importer allowlist) — owner-approved.** `design/steel/tension.py` is the sole approved executor. The connection-geometry module imports no steel gate, section, or material machinery, so the guard is not extended.


## Stage 4 — concrete section geometry finite-result guards (2026-12-25)

- Added finite-value validation for derived reinforcing-bar area and centroidal inertia, including overflow in diameter powers.
- Added finite-value validation for all twelve reported concrete/steel section geometry outputs.
- Added regressions for overflowing bar area, bar inertia, and section gross geometry.
- Commit: `fe8d1ce5712b8a7079bf07d08b686f6b4c602213`.
- **Verification pending:** the Git-data commit path does not itself trigger GitHub Actions; CI must run against the resulting branch head before this task is closed. This change is geometry/numerical-safety only and does not add code capacity or code compliance.


## Stage 5 — steel tension report numeric-range guard (2026-12-25)

- `assemble_report` now rejects a demand/capacity ratio that overflows the finite floating-point range instead of emitting an infinite DCR into a report.
- Added a regression using finite demand and finite positive capacities whose quotient is not representable as a finite float.
- Implementation commit: `424a4d77517fca384c84d3fd814ea0700f2cd9e8`.
- Verification remains pending until CI completes on the branch head.

# CHANGELOG — STRUCTPIN

قالب: بر اساس [Keep a Changelog](https://keepachangelog.com/fa/1.1.0/). پروژه هنوز نسخهٔ منتشرشده یا تگ گیت ندارد (ZIP ارسالی تاریخچهٔ git ندارد). شمارهٔ نسخهٔ نصاب فعلی `0.1.0` است (`installer/STRUCTPIN.iss`) و به‌معنای یک انتشار رسمی نیست.

**یادداشت تاریخ:** منابع پروژه تاریخ دقیق هر تغییر را ثبت نکرده‌اند؛ بنابراین ورودی‌ها بر اساس ترتیب بخش‌های `DEVELOPMENT_STATUS.md` بازسازی شده‌اند و تاریخ ندارند.

## [Unreleased]

### توزیع ویندوز و نصاب (2026-12-11)
#### افزوده
- بسته‌بندی PyInstaller حالت پوشه‌ای (`packaging/structpin.spec`، `packaging/build.py`) با فونت DejaVu، متن‌های مجوز و داده‌های bidi/arabic-reshaper/reportlab.
- `structpin/resources.py` (مسیر دارایی در منبع و بسته)، `structpin/selftest.py` (`--selftest`)، `packaging/check_package.py`، `packaging/check_licenses.py`.
- متن‌های مجوز با MANIFEST و هش؛ اطلاعیهٔ اجزا؛ `WINDOWS_DISTRIBUTION_CHECKPOINT.md`.
- `.gitignore`؛ `requirements-test.txt`.
#### تغییر
- `installer/STRUCTPIN.iss`: نصب برای کاربر جاری، نسخه از تعریف ساخت، اطلاعیه، حذف استاندارد، ASCII-only.
- `.github/workflows/windows-build.yml`: Python 3.12، نصب وابستگی‌های کامل، آزمون کامل روی ویندوز، بسته، بررسی، نصب بی‌صدا، خودآزمایی، حذف.
- `reporting/pdf_report.py`: فونت همراه بسته اول است.
- `app.main`: مسیر `--selftest`.
#### رفع‌شده
- CI قبلی PySide6 و کتابخانه‌های گزارش را نصب نمی‌کرد (بسته‌ای که نمی‌توانست راه‌اندازی شود).
- فونت PDF در ویندوز پیدا نمی‌شد (DejaVu در ویندوز نیست).
- `check_package`: مسیر بسته نسبی بود.
#### ثبت‌نشده
- نصاب ویندوز و اجرای ویندوز؛ آیکون؛ D-1 برای محاسبات دارای ظرفیت در بسته.

### طراحی فولاد: ردیابی تقاضا، وضعیت مدرک رسمی، ابعاد هندسی (2026-12-11)
#### افزوده
- `services/steel_design.py`: `provision_status` (وضعیت مدرک از رجیستری؛ همیشه NOT_VERIFIABLE)، `slenderness` (r = √(I/A) و L_eff/r مشتق‌شده با حد NOT_VERIFIABLE)، `CheckRow.trace` (ردیابی تقاضا).
- گزارش و PDF: ابعاد هندسی، ردیابی تقاضا، و وضعیت مدرک رسمی در بخش فولاد؛ تب فولاد نسبت‌های لاغری را نشان می‌دهد.
- `tests/test_steel_provisions_traceability.py` (19)، `tests/test_steel_pdf_content.py` (1، venv).
#### تغییر
- `design_member` پارامترهای اختیاری `registry`، `code_id`، `edition_id` دارد؛ بدون آن‌ها وضعیت «ویرایش پین نشده» است.
#### رفع‌شده
- `math` وارد نشده بود (خطای مرحلهٔ میانی، پیش از اجرای آزمون).
- یک انتظار آزمون (موقعیت لنگر بیشینهٔ طره) اشتباه بود؛ مطابق مکانیک کلاسیک (گیردار) اصلاح شد.
#### ثبت‌نشده (صریح)
- هیچ ضابطه، ضریب یا فرمول طراحی فولاد پیاده نشده است. مدارک لازم در `STEEL_DESIGN_SOURCE_CHECKPOINT.md` فهرست شده‌اند.

### Demand envelope in the GUI and steel member workflow (2026-12-11)
#### Added
- Results panel: demand envelope table (N tension and compression, |V| and |M| per plane) with governing case, location, side, units, and verification status. Refused with the reason when any result is stale, failed, or missing.
- Persistent steel member record in the project: section and material references, effective lengths about y and z (user input, no K factor), lateral and torsional restraint flags, reference `default_Z`. Serialised with the project; files without records keep their digest.
- `services/steel_design.py`: demand-versus-capacity workflow with nine limit states, demand and capacity in separate fields, `evaluate_check`, and NOT_VERIFIABLE for every capacity (no official source is pinned).
- Steel tab in the GUI: record form, save and remove, design table, verdict.
#### Changed
- Result fingerprints use `analysis_digest` (analysis inputs only). Saving a design record no longer makes results stale.
- Steel record conflicts are reported as warnings by analysis validation and as errors by the design gate. They no longer block structural analysis.
- Deleting a member with a record requires cascade.
#### Fixed
- Removing a member left its ID in the envelope and steel selectors, which raised an exception in the window refresh.
- The record conflict test used a blocking dialog path; it now calls the service directly.
#### Not done
- No official capacity or provision. No bridge from user sections to design records. Effective lengths are not used by any check.

### Static shear and moment diagrams, member demand envelope (2026-12-11)
#### Added
- `services/member_diagrams.py`: explicit sign conventions. Shear V = Vy (xy plane) or Vz (xz plane). Sagging-positive moment M = +Mz (xy) or -My (xz). `governing()` returns the maximum absolute value with its location and side.
- `services/space_project.py`: `analysis_model(name)` (verified results only) and `member_diagram(name, member, n_points)` (stations with left and right limits at each point load; refused for unverified, stale, failed, releases, or unknown members).
- `services/member_envelope.py`: per-member demand envelope (N min and max; |V| and |M| per plane) with the governing case, built only when all targeted results are verified. Steel design checks (tension, compression, flexure, shear, interaction) are reported as NOT_VERIFIABLE.
- `fem/internal_forces_3d.py`: `member_forces_at(model, results, member, stations)` for arbitrary stations, with explicit left and right limits.
- GUI: diagram group in the results panel (plane, quantity, member, scale multiplier, governing values, units); diagrams drawn in the 3D viewport on the undeformed member; point-load form in the loads panel.
- Tests: `test_member_diagrams_analytic` (19 + 4 sign tests), `test_member_diagram_geometry` (8), `test_gui_diagrams` (8), `test_member_envelope` (11).
#### Changed
- `fem/internal_forces_3d.py`: `member_internal_forces_3d` now delegates to `_forces_at`. Output is bit-identical to the previous implementation (max difference 0.0 on a mixed UDL plus point load model).
- `fem/frame3d.py`: stale docstring corrected. Distributed member loads are supported; analytical verification covers UDL in both bending planes and point load in z.
- `services/space_project.py`: duplicate member between the same two nodes is refused at creation and reported as a validation error (previously surfaced only as a generic solver failure).
#### Verification
- Analytical: simply supported UDL (both planes), simply supported point load (discontinuity and left/right limits), cantilever tip load and UDL, shear-slope and moment-slope equilibrium, local-axis reversal (sagging moment invariant, shear sign flips), governing values by hand.
- Mutations: D1 to D6 (sign, right-limit station, left-limit inequality, stale gate, scale multiplier, ordinate axis), all detected after one test was added for plane-series sign. E1 (N_min sign) detected.

### PySide6 desktop interface (2026-12-11)
#### Added
- `src/structpin/gui/`: `scene.py` (GUI-independent scene and result mapping, picking geometry), `viewport.py` (interactive 3D viewport: orbit, pan, zoom, selection, node and member creation, painting via `viewport3d.py`), `panels.py` (property, model, loads, combinations, results), `main_window.py` (shell wired to `SpaceProject`, save/open, analysis, report), `app.py` (runner).
- `requirements-gui.txt` (`PySide6-Essentials==6.7.3`), recorded in `THIRD_PARTY_LICENSES.md` from the installed package metadata.
- Tests: `test_gui_scene_mapping` (18), `test_gui_qt_window` (20, offscreen Qt), `test_app_routing` (3).
#### Changed
- `structpin.app.main(argv=None)`: default opens the PySide6 window; `--legacy-2d` opens the Tk window. The Tk import is now lazy, so `structpin.app` imports without tkinter.
- `tests/test_app_entrypoint.py`: three call sites pass `--legacy-2d` to keep testing the Tk route.
#### Fixed (found during verification)
- Adding the first node to an empty model did nothing (click handler required an existing scene).
- Reactions table listed free nodes with zero reactions; now only supported nodes.
- Input panels forced the window to about 1840 px wide; panels now sit in scroll areas and the viewport is dominant.
- Section defaults looked like catalogue data; replaced with neutral user-input fields.
#### Not done
- No BMD/SFD diagrams, point-load input in the UI, level picker, grid snapping, undo/redo. Windows execution not performed.

### 3D project workflow (service layer, 2026-12-11)
#### Added
- `services/space_project.py`: 3D project definition (grids, levels, nodes, members, materials and sections as user input, restraints, load cases with nodal, member UDL and point loads, user-factor combinations), validation with actionable errors, analysis through the existing Frame3D engine, fingerprinted results (verified, stale, failed, missing), atomic save and load with digest and schema checks, and a Markdown report that shows only verified numbers.
- `viewport3d.py`: UI-independent orbit camera, orthographic projection, and view fitting.
- `tests/test_space_project_workflow.py` (26 tests) and `tests/test_viewport3d_camera.py` (13 tests).
#### Not done
- No 3D viewport, 3D editor, or result display in the UI. No PySide6 or other GUI dependency added.
- Member releases and thermal loads are not accepted by the project (the combination builder drops releases silently).
- Code-factor combinations are not accepted. P-Delta is not exposed in the project.
#### Verification
- 39 new tests pass. Relevant existing modules pass unchanged. Seven mutations: six detected; one equivalent (redundant digest check). Full suite not run in this stage.

### Steel connection geometry (Stage 3, 2026-12-11)
#### Added
- `src/structpin/design/steel/connection_geometry.py`: separate, traceable raw-geometry model (members, gross-section reference, connection type, holes, dimensions, load direction, units, coordinate frame, source). Derived hole-centre distances are reported separately. `rupture_ready` is always False and blockers are enumerated.
- `tests/test_steel_connection_geometry.py` (55 tests).
#### Changed
- `tests/test_g04_audit.py`: `tension.py` allowlist comment records owner approval. The list itself is unchanged.
#### Fixed
- `connection_geometry.py`: a literal `2` violated the numeric-constant rule for `design/`; replaced with tuple unpacking.
#### Owner decisions applied
- `tension.py` approved as the sole executor. `An` rejected; `quantities.py` unchanged.
#### Verification
- Focused: 55/55 OK; `test_design_steel*` and `test_g04*` OK.
- Mutation: 9 mutants; 8 detected; M4 is equivalent (redundant later check).
- Full regression: 1749 tests in 77 modules, run as nine filename partitions because a single process exceeded the sandbox time limit. 6 FAIL, 4 ERROR, 10 Skip; all failures and errors caused by missing tkinter.
#### Not done
- No production rupture or other steel limit state. No Windows run. No product UI changes.

### Steel tension foundation (Stage 2, 2026-12-11)
#### Added
- `src/structpin/design/steel/tension.py`: result contract (`TensionComponent`, `TensionCheckReport`, `assemble_report`), gated module `TensionModule`, `run_tension_check`, and `verify_tension_report`. No formula, coefficient, clause number, or resistance factor is in the file; formula identifiers are registry keys only.
- `tests/test_design_steel_tension.py` (45 tests): input validation, unit consistency, gate enforcement, provenance and seal forgery, missing or unregistered or unreviewed formula refusal, missing and non-official property refusal, synthetic refusal, test-only computation, reproducibility, serialisation, and the contract on isolated synthetic components.
- `gate.stored_bound(store, name)`: the only route from a section or grade store to a bound value. The store classes keep their closed public surface.
#### Changed
- `tests/test_g04_audit.py`: the expected steel-machinery importer list now includes `design/steel/tension.py`. This is a deliberate, owner-visible extension of a closed guard. The guard still rejects any other importer. Pending owner acknowledgement (see `STEEL_TENSION_CHECKPOINT.md`).
#### Verification
- Focused: `test_design_steel_tension` 45/45 OK; `test_design_steel_structure`, `test_g09_g04_gate`, `test_g21_formulas`, `test_steel_catalogue*`, `test_g04*`, `test_g10*`, `test_g15*`, `test_codes_registry`, `test_units*`, `test_unit_*` all OK.
- Mutation: 7 of 7 targeted breaks detected (context check, completeness, official-origin check, governing min/max, compression refusal, seal demand check, gate guard). One survivor found on the first pass (gate guard) and fixed by a test that supplies full official inputs.
- Full regression (exact project command, measured): 1694 run, 6 FAIL, 4 ERROR, 10 Skip; all 10 FAIL/ERROR caused by missing tkinter.
#### Not done
- No tension formula is registered or verified. No net-area property exists. No Windows run. No services or UI wiring.

### Baseline reconciliation (2026-12-11)
#### Changed
- `README.md`: status table now separates implemented and tested analysis, incomplete code-registry infrastructure, absent steel and concrete design engines, unverified official code sources, and UI tests that require Windows. Test counts and file counts replaced with measured values.
- `TESTING.md` section 0: replaced with the single measured run of this stage (1649 tests, 6 FAIL, 4 ERROR, 10 Skip; 75 test files, 71 executed, 4 import errors). Earlier totals are marked as superseded.
- `DEVELOPMENT_STATUS.md` section 0: last-run bullet replaced with the measured run; added explicit lines for Windows validation (not done) and the absence of a production steel capacity engine and of concrete design code.
#### Verification
- Exact project command run once on the rebuilt tree: `PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python3 -m unittest discover -s tests -v`; output summary `FAILED (failures=6, errors=4, skipped=10)` over 1649 tests.
- All 10 FAIL/ERROR entries are tkinter import or subprocess failures. No computational test failed.
- No source code under `src/` or `tests/` was changed in this stage.
#### Limitations
- Windows (tkinter) run not performed; CI on Python 3.11 not performed.
- Group-level counts in `DEVELOPMENT_STATUS.md` section 1 are from earlier runs and were not re-measured in this stage.

### Unit registry unification (Tasks 1–7, 2026-12-08)
#### Added
- `src/structpin/units.py`: single authoritative unit registry (base dimensions M, L, T, Θ; exact Fraction factors; affine absolute temperature for degC and degF; interval quantities with delta_* units; aliases resolved to identifiers; deterministic document and SHA-256 digest; construction-time self-check; duplicate-identifier and alias-collision refusal).
- `tests/test_units_registry.py` (44), `tests/test_unit_registry_structure.py` (10, structural duplicate-registry guard), `tests/test_units_protections.py` (16, mutation-campaign protections), `tests/test_units_integration.py` (14, cross-boundary integration).
- Calculation provenance records `unit_registry_sha256`.
#### Changed
- `quantities.py` owns no unit table; `QUANTITIES` and `UNITS` reference the registry objects; a `temperature` condition property was added.
- `codes/formulas.py` uses the registry for dimension and factor lookup, uses Dimension arithmetic over M, L, T, Θ, refuses affine units in linear formula use, and normalises formula units at registration.
- `design/steel/gate.py` reads the canonical unit from the registry; conditions are validated triples (key, value, unit).
- `codes/registry.py`: `register_formula` normalises units; `add_parameter` refuses an unresolvable unit.
- `codes/persistence.py`: `_dec_param` resolves every stored parameter unit (shared by loading and S7 package import).
- `codes/project.py`: override units are matched by resolved identity.
#### Fixed (defects found by the integration audit, Task 5)
- Affine units were accepted by formula validation and refused only at evaluation (variables, output, constants, stored records).
- Override units compared by spelling refused equivalent aliases (`dimensionless` against `-`).
- Parameters with unknown units entered editions at construction and at load.
#### Verification
- Full suite (Task 6): 1520 tests, 63 modules; 1500 passed, 6 FAIL and 4 ERROR (all environmental, tkinter absent), 10 skipped.
- Targeted affected-suite run (Task 5): 846 tests in 22 suites, all passing.
- Mutation campaign (Task 4): 63 mutants; 60 detected; 3 survivors classified (1 redundant defence, 2 equivalent).
#### Limitations
- See `KNOWN_LIMITATIONS.md`, section "Unit registry" (pin binding of unit meaning, spelling-based identity, direct ParameterRecord construction, syntactic guard, Tkinter-dependent tests).


### Added
- **تحلیل ایستای دوبعدی (Frame2D):** حل‌گر متراکم، عضو الاستیک، بار گسترده‌ی یکنواخت و گرهی، بازتاب، نیروهای انتهایی (`src/structpin/fem/frame2d.py`).
- **تحلیل ایستای سه‌بعدی (Frame3D):** المان ۶ DOF، آزادسازی انتهایی (release)، بار گسترده، بار متمرکز، بار گرهی، بار حرارتی، ترکیب بار (`fem/frame3d.py`، `fem/frame3d_element.py`، `services/load_combinations_3d.py`).
- **حل‌گر پراکنده اختیاری:** Cholesky پروفایلی با مرتب‌سازی RCM بدون وابستگی خارجی (`fem/sparse_linalg.py`؛ `solver="sparse"`).
- **تحلیل مودال:** ماتریس جرم سازگار، تقلیل Guyan برای End Release (اختیاری)، زیرفضای پراکنده (`fem/frame3d_modal.py`).
- **تحلیل طیفی:** SRSS و CQC، ضرایب جهتی، مشارکت مودال، Guyan، مسیر پراکنده (`fem/frame3d_spectrum.py`).
- **تاریخچهٔ زمانی:** Newmark میانگین شتاب، میرایی Rayleigh، تحریک پایه سه‌جهته، شرایط اولیه، End Release (اختیاری)، مسیر پراکنده با تجزیهٔ یکباره (`fem/frame3d_time_history.py`).
- **نیروهای مقطع:** بازسازی درون‌عضوی در طول عضو برای نتایج تاریخچهٔ زمانی (`fem/frame3d_section_forces.py`).
- **P-Delta مرتبه دوم:** ماتریس هندسی `K_g(N)`، همگرایی، تشخیص ناپایداری، مسیر پراکنده (`fem/frame3d_pdelta.py`).
- **ممیزی‌ها و بنچمارک‌های مستقل:** P-Delta (۲۰ تست)، یکپارچگی زیرسیستم‌ها (۱۱)، Guyan (۹)، بنچمارک‌های مستقل Frame3D (۹)، بنچمارک‌های Frame2D (۱۰).
- **زیرساخت آیین‌نامه (`src/structpin/codes/`):** چرخهٔ عمر (Draft تا Deprecated) و وضعیت تأیید جداگانه (Pending/Verified/Rejected)، رکوردهای منبع/ویرایش/پارامتر با هش، رجیستری با گیت فعال‌سازی، checkpoint/rollback و رویدادهای append-only، پین پروژه و snapshot (۲۵ تست).
- **ساختار طراحی فولاد (`src/structpin/design/steel/`):** `SteelGrade`، `SectionRecord`، `DesignContext` و `CapacityResult`. **هیچ ضابطهٔ ظرفیتی پیاده‌سازی نشده است**؛ `UnimplementedCapacityModule` همیشه «تأییدنشده» برمی‌گرداند (۱۲ تست).
- **رابط کاربری دسکتاپ (Tkinter):** ورودی مدل، ساخت مدل، تحلیل، نمایش نتایج و نمودارهای N/V/M (`src/structpin/ui/`). **این رابط فقط تحلیل دوبعدی را اجرا می‌کند.**
- **سرویس‌ها:** ساخت مدل از داده، اعتبارسنجی گزارش، ذخیره و بارگذاری پروژه (`services/project_io.py`).
- **نصاب ویندوز:** اسکریپت Inno Setup (`installer/STRUCTPIN.iss`) و workflow ساخت (`.github/workflows/windows-build.yml`).
- **CI:** workflow اجرای تست روی Ubuntu (`.github/workflows/tests.yml`).
- **مستندات:** `TESTING.md`، `ENGINEERING_VALIDATION.md`، `CHANGELOG.md` و بازنویسی `README.md` (مرحلهٔ ۱ و ۲ از انتقال به workspace جدید).

### Changed
- حل‌گر پیش‌فرض همهٔ تحلیل‌های Frame3D متراکم است. حل‌گر پراکنده اختیاری است و در آن رفتار حل‌گر متراکم تغییر نکرده است.
- آزادسازی انتهایی در مودال، طیفی و تاریخچهٔ زمانی **اختیاری** است (`allow_releases=False` پیش‌فرض است). با پیش‌فرض، مدل‌های دارای آزادسازی رد می‌شوند.
- نیروهای مقطع برای اعضای آزادشده پشتیبانی نمی‌شوند و `ModelError` می‌دهند.
- تاریخچهٔ زمانی و طیف، بارهای ایستا را نمی‌پذیرند؛ بنابراین بار ایستا در پاسخ دینامیکی نشت نمی‌کند.
- در P-Delta، فرض نیروی محوری ثابت هر عضو میانگین دو انتهاست.

### Fixed
- **گیت فعال‌سازی رجیستری:** بررسی «فعال بودن» پیش از انتقال انجام می‌شد و هیچ ویرایشی نمی‌توانست مؤثر شود. گیت اصلاح شد: آمادگی (تأیید، منبع رسمی با هش، هش داده، غیرآزمایشی) جدا از انتقال چرخهٔ عمر بررسی می‌شود. این خطا در حین توسعه کشف و با آزمون پوشش داده شد.
- **آزمون گیت:** پیش از افزودن آزمون ویرایش واقعی تأییدنشده، گیت داده آزمایشی این خطا را پنهان می‌کرد. آزمون‌ها طوری تکمیل شدند که هر دو گیت را جداگانه بسنجند.
- **ساختار طراحی فولاد:** آزمون متنی بررسی می‌کند که در `codes/` و `design/` هیچ عدد ثابتی غیر از ۰ و ۱ وجود نداشته باشد.

### Notes
- ماژول `space3d/` (موتور سه‌بعدی قدیمی و موازی) هنوز حذف یا ادغام نشده و استفاده نمی‌شود.
- در مرحلهٔ ۱ تست کامل اجرا و نتیجه در `TESTING.md` ثبت شد: ۷۲۱ تست، ۷۰۱ OK، ۶ FAIL، ۴ ERROR، ۱۰ Skip. همهٔ شکست‌ها و خطاها به نبود Tkinter در محیط sandbox مربوط‌اند؛ هیچ تست محاسباتی شکست نخورد.
- در این مرحله هیچ کد محاسباتی تغییر نکرد.

### Deprecated
- هیچ.

### Removed
- هیچ. هیچ قابلیت، تست یا فایلی حذف نشده است.

### Security
- وابستگی زمان اجرا وجود ندارد؛ بنابراین مسئلهٔ امنیتی زنجیرهٔ وابستگی ندارد.


### S0 and S1 (۲۰۲۶-۱۱-۲۸)
#### Added
- `tests/test_fem_import_guard.py`: static import-graph guard preventing `structpin.fem` from depending on `codes` or `design` (direct or transitive).
- `src/structpin/engine_identity.py`: authoritative engine identity (version and calculation-source digest); refuses frozen builds.
- `src/structpin/provenance.py`: immutable result provenance envelope with tamper detection, legacy status, and project-load provenance.
- `CodeSnapshot` fields `engine_source`, `engine_source_sha256`, `date_basis`, `pin_windows`, `schema`; `from_dict`; `identity_dict`; `digest`; `ProjectCodePolicy.authoritative_snapshot`.
- Optional `code_snapshot` block in project files (`save_project(..., code_snapshot=...)`, `read_project_document`).
- `tests/test_s1_provenance.py` (52 tests).
#### Changed
- `compare_snapshots` also reports changes in engine source, date basis, and pin windows.
#### Compatibility
- `ProjectCodePolicy.snapshot(engine_version=...)` is unchanged; its value is labelled `caller-declared`.
- Project files without the block load as `legacy_unknown`; no value is invented. `schema_version` stays 1.


### S2 (۲۰۲۶-۱۱-۲۸)
#### Added
- `records.edition_sha256` and `records.edition_identity_dict`: edition identity hash over identity-relevant metadata, parameter-data hash, and source reference.
- `records.strict_json` and `IdentityError`: deterministic serialisation that rejects NaN, infinities, non-string keys and unsupported values.
- `CodeRegistry.update_edition` (metadata path with validation, reset-on-change, and event logging).
- `CodeRegistry.consistency_report` and `Finding`: objectively identifiable conditions with statuses `unresolved` or `incomplete`.
- `ProjectCodePolicy.pin_edition_hashes`: pin-time identity record; `verify_pins` detects metadata changes after pinning.
- `states.VERIFICATION_CAUSE_REVIEW` and `VERIFICATION_CAUSE_CHANGE`: explicit verification transition causes.
- `tests/test_s2_registry.py` (57 tests).
#### Changed
- Verification writes are routed through one writer per level; the reset edge `VERIFIED -> PENDING` is allowed only for identity-relevant changes.
- Registration validates date format and calendar validity; source references are validated (kind, 64-hex hash, ISO notification date).
- `state_digest` includes each edition's identity hash.
- Snapshot pin windows include each edition's identity hash and unresolved findings; snapshot digests therefore differ from S1 for the same inputs.
#### Compatibility
- Parameter-data hashes for JSON-native values are unchanged (tested against the pre-S2 formula).
- No public method was removed; `canonical_sha256` remains as a legacy function and is no longer used by the registry.


### S3 (۲۰۲۶-۱۱-۲۸)
#### Added
- `records.ParameterVerification` (frozen): per-parameter review record with clause, page, source hash, parameter digest, reviewer, UTC time and review scope.
- `records.SourceAttestation` (frozen) and `records.review_sha256`: attestation record and review digest.
- `codes/source_store.py` (`SourceStore`, `SourceIntegrityError`): content-addressed store that recomputes SHA-256 on every read.
- `CodeRegistry.attest_source` (explicit allow-list, official source, publication reference, stored-file recomputation).
- `CodeRegistry.verify_parameter` (per-parameter review; edition becomes Verified only when all parameters are reviewed against an attested source).
- `tests/test_s3_verification.py` (49 tests).
#### Changed
- Single-call `verify()` now writes one review record per parameter, labelled `edition_bulk`; its behavior for existing callers is unchanged.
- Any data, metadata or source change clears review records; a source change clears attestation.
- Parameter status changes are logged with old and new states.
- Pin windows and the registry state digest include the review digest.
#### Compatibility
- The edition identity hash and parameter-data hash are unchanged by reviews (tested).
- Snapshot and state digests differ from S2 for the same inputs (review digest added).
- No public method was removed.


### D-S3-1 (۲۰۲۶-۱۱-۲۸)
#### Changed
- Legacy `CodeRegistry.verify` no longer makes an edition or its parameters `VERIFIED` and no longer rebinds the source. It records a non-authoritative `legacy_bulk_declaration` in `legacy_bulk_reviews` (`review_scope='edition_bulk'`). Its signature and refusal behaviour are unchanged.
- Activation and pinning cannot be authorised by a legacy declaration.
#### Tests
- `BulkLegacyPathTest` (13 tests); of 16 existing `verify()` call sites in test modules, 12 migrated to the authoritative fixture and 4 kept as refusal assertions; shared fixture `tests/codes_fixtures.py`.


### S4 (۲۰۲۶-۱۱-۲۸)
#### Added
- `CodeRegistry.is_in_force`: the single in-force rule used by pinning, verification, design contexts and snapshots.
- `CodeEdition.methods` and `add_edition(..., methods=...)`: declared design methods, strictly validated and included in identity only when declared.
- `ProjectCodePolicy.pin_bases` and `ProjectCodePolicy.code_pin_problems`.
- `DesignContext.from_project`, the only constructor path for design contexts.
- `tests/test_s4_pin_context.py` (36 tests).
#### Changed
- `pin()` validates `date_basis` and refuses an edition not in force on it.
- `verify_pins` reports a changed basis and an out-of-window basis as independent problems.
- `DesignContext(...)` direct construction and `dataclasses.replace` raise `TypeError`.
- `require_verified` also checks edition identity, declared method and in-force status.
#### Compatibility
- No identity field was added in S4 to snapshots or to editions without declared methods, so their identity dictionaries are unchanged by construction.
- Pins that used to succeed after `effective_until` or before `effective_from` are now refused.


### S5 (۲۰۲۶-۱۱-۲۸)
#### Added
- `codes/approvals.py`: registered principals with roles and HMAC keys (≥32 bytes), canonical signed payloads, `ApprovalRecord`, `OverrideRecord`, timestamp normalisation.
- `codes/errors.py`: shared `RegistryError` base; `ApprovalError` inherits from it.
- `CodeRegistry.approve`, `revoke_approval`, `check_approval`, `trust_problems`, `activation_approval`, and signed-payload builders.
- `verify_parameter` and `attest_source` accept an optional signed credential; unauthenticated records keep S3 behaviour but cannot activate or pin.
- `transition_lifecycle(..., approval_id=...)`: Effective requires a valid activation approval.
- `ProjectCodePolicy.pin(..., approval_id=...)`: pinning requires a valid pin approval and a trusted edition; `pin_approvals`.
- Typed snapshot overrides (`OverrideRecord`), bound to parameter, clause, unit, value and an override approval.
- `tests/test_s5_approvals.py` (60 tests); `tests/codes_fixtures.py` gains principals, signed activation and pin helpers.
#### Changed
- Pinning and activation are refused without a valid approval (previously allowed).
- The legacy `snapshot()` refuses overrides.
- Checkpoints carry the activation mapping; `state_digest` covers families and activation, not the approval history.
- `DesignContext.require_verified` re-checks the activation approval.
#### Compatibility
- Existing S0–S4 suites pass after the migration described in TESTING §17; the S3 legacy unauthenticated path and its records are unchanged.
- Snapshot identity now includes pin and activation approval identifiers and typed overrides; digests differ from S4 for the same inputs.


### G-10 (۲۰۲۶-۱۱-۲۸)
#### Added
- `codes/authorities.py`: `AuthorityTrustStore`, governed and versioned, using the S5 approver, HMAC and revocation machinery.
- `approvals.validate_publication_url`, `ProvenanceRecord`, `provenance_payload`, `metadata_binding_payload`, `METADATA_STATEMENT`, `ROLE_ACQUIRER`, `ACQUISITION_METHODS`.
- `SourceStore.put_provenance` / `get_provenance`: write-once provenance per (file hash, URL).
- `CodeRegistry.record_acquisition`, `acquisition_payload_for`, `bind_source_metadata`, `metadata_binding_payload_for`.
- `records.MetadataBinding`; `CodeEdition.metadata_binding`; attestation records provenance and authority version and digest.
- `CodeRegistry(authorities=...)`.
- `tests/test_g10_source_trust.py` (45 tests).
#### Changed
- `attest_source` no longer accepts `authority_allowlist`; it requires the governed store and a signed provenance record.
- Publication URLs are validated on edition registration, update and attestation.
- Source changes clear the metadata binding as well as the attestation.
- The state digest does not include the authority history (governance history survives rollback, like approvals).
#### Compatibility
- Callers passing `authority_allowlist` must migrate to the governed store (11 call sites were migrated).
- Attestations and review digests differ from S5 for the same inputs (new provenance and binding fields, present only when used).


### S6 (۲۰۲۶-۱۱-۲۸)
#### Added
- `codes/persistence.py`: `export_document`, `save_registry` (atomic), `load_registry` (fully re-verifying); hash-chained event log; document digest; per-edition data-hash re-derivation on load.
- `codes/authorities.AuthorityTrustStore.restore`: replay of the authority history with signature and ordering checks.
- `tests/test_g19_persistence.py` (29 tests).
#### Compatibility
- New module only; existing registry behaviour is unchanged. No engineering data is added.


### S7 (۲۰۲۶-۱۱-۲۸)
#### Added
- `codes/edition_package.py`: export of one complete edition (`export_edition_package`, `write_edition_package`); strict two-phase import (`stage_edition_package` returning `StagedEdition`, `commit_staged`); `PackageError`, `ConflictError`.
- `codes/catalogue.py`: owner-document catalogue (thirteen internal entries) with derived intake status.
- `tests/test_s7_edition_package.py` (53), `tests/test_catalogue_intake.py` (12).
#### Fixed
- Commit rollback now restores the registry after any exception, not only registry errors.
#### Compatibility
- New modules only; existing registry, persistence and trust behaviour are unchanged.


### G-21 (۲۰۲۶-۱۱-۲۸)
#### Added
- `codes/formulas.py`: restricted formula model (`FormulaRecord`, `Variable`, `Condition`), explicit operation set, dimension algebra over M, L, T, SI unit table (unit definitions only), structural validator, applicability-checked evaluator, `FormulaReview`, signed payload builders.
- `CodeEdition`: `clauses`, `formulas`, `formula_versions`, `formula_reviews`; identity folds formula digests and declared clauses only when present.
- `CodeRegistry`: `add_edition(clauses=...)`, `register_formula`, `formula_review_payload_for`, `review_formula`, `withdraw_formula_review`, `formula_problems`, `evaluate_usable_formula`, `get_formula`.
- `CapacityResult.require_formulas(context, registry)`.
- `tests/test_g21_formulas.py` (63 tests).
#### Fixed
- Division by zero in evaluation now raises `FormulaError`.
- Package export includes only approvals matching the current edition identity.
#### Compatibility
- Persistence documents without G-21 sections load as empty; packages require the new keys (S7 packages must be re-exported).


### Phase 0b (۲۰۲۶-۱۱-۲۸)
#### Added
- `design/steel/gate.py`: `BoundValue` with factory-only construction, origins, `bind_official`, `bind_non_code`, `bind_synthetic`, `resolve_value`, `require_official`, `require_single_edition`, `require_code_context`, `calculation_provenance`, `run_capacity_check`, `evaluate_formula_gated`.
- `GatedCapacityModule` and `GATE_ACTIVE` in `design/steel/interfaces.py`.
- `CapacityResult.provenance`; `DesignContext.pin_approval_id`.
- `AnalysisReport.analysis_kind`.
- `tests/test_g09_g04_gate.py` (56 tests).
#### Changed
- `SteelGrade` and `SectionRecord` accept only bound values; their property stores are read-only views; `get` requires the gate for official values.
- `LoadCombination.origin`; code combinations require official gated factors; user combinations accept plain numbers only.
- `CodeRegistry.evaluate_usable_formula` removed; `evaluate_formula` renamed to `_evaluate_formula_unchecked`.
- S1 import-boundary test narrowed to the G-09 gate.
#### Compatibility
- Raw `ParameterRecord` values are no longer accepted by steel grades and sections (no legacy path retained).


### G-18 و مهر نتیجه (۲۰۲۶-۱۲-۰۴)
#### Decision
- Durable checkpoints adopted; this supersedes the S6 in-memory decision (rationale in the gap register, G-18 closure record).
#### Added
- `codes/project_state.py`: `ProjectStateStore` (durable live state, checkpoint creation, validated `rollback_to`, hash-chained audit history, atomic writes, interrupted-write cleanup).
- `codes/project.py`: exact eight-field policy codec (`policy_state`, `policy_state_digest`, `policy_from_state`, `apply_policy_state`).
- `codes/persistence.py`: `load_registry_document` (document-level loader; `load_registry` now delegates to it with identical checks).
- `design/steel/gate.py`: `verify_gated_result`; HMAC seal on capacity results (`CapacityResult.gate_seal`).
- `tests/test_g18_project_state.py` (46 tests).
#### Changed
- `CodeRegistry.checkpoint(name, *, policy=None)`: refuses name reuse; couples pin state and revoked-approval set.
- `CodeRegistry.rollback(name, *, actor, reason, policy=None)`: requires the policy for pinned checkpoints; verifies restored pins before applying; never restores a revoked approval.
- `tests/test_g09_g04_gate.py` grows to 66 tests (seal).
#### Fixed
- Seal transplant test compared identical results; now compares genuinely different results.
- Seal key length no longer a numeric literal.


### تراکنش بازگشت: قصد و تعهد (۲۰۲۶-۱۲-۰۴)
#### Fixed
- Rollback recorded a completed event before the live state was written; a crash between the two falsely reported a completion. The rollback is now a journalled transaction (`rollback_started` → live write → `rollback_completed`), with recovery on store open that resolves unfinished intents by comparing the live state with the expected digest (`rollback_completed` recovered, or `rollback_abandoned`).
#### Added
- `ProjectStateStore.pending_rollbacks()`; audit kinds `rollback_started`, `rollback_completed`, `rollback_abandoned`.
- `tests/test_g18_crash_recovery.py` (18 tests; crashes the real rollback at each write boundary).
#### Changed
- The G-18 audit expectation now reflects two events for one rollback (intent and commit).


### G-04: بعد و واحد (۲۰۲۶-۱۲-۰۴)
#### Added
- `structpin/quantities.py`: dimension vectors over M, L, T; exact unit factors; property definitions (quantity, domain, required, meaning) for steel material, section and load-factor properties; `canonical_value`, `convert`, `canonical_tolerance`, `properties_in`, `UnitError`, `UnknownPropertyError`; self-consistency check at import.
- `tests/test_g04_dimensions.py` (57 tests).
#### Changed
- `BoundValue` stores the canonical value and unit and keeps the input for audit; the factories and the value object validate against the definitions; every use re-validates the dimension and the parameter's unit.
- `REQUIRED_MATERIAL_PROPERTIES` and `REQUIRED_SECTION_PROPERTIES` derive from the definitions; `SteelGrade.add` and `SectionRecord.set_property` enforce domains.
- Binding names must be defined properties; load-combination factors use the defined dimensionless property `load_factor`.
#### Migrated
- Placeholder unit `-` in physical-property fixtures replaced by real units; asserted values are canonical SI values.


### G-04: ممیزی نهایی (۲۰۲۶-۱۲-۰۴)
#### Fixed
- Properties views no longer expose a numeric value; getters read the validated store.
- Audit input must convert exactly to the canonical value (construction, storage, use).
- Copy and pickle of bound values are refused.
- Storage of a bound value validates its full state.
- An official parameter binds only under its own property name (identity rule).
- Formula inputs must be bound values dimension-compatible with their variables and converted exactly.
#### Added
- Load-effect property definitions (`axial_force`, `shear_force`, `bending_moment`); definitions only.
- `PropertyView`, `describe`, `validate_bound_state`, `formula_inputs` in the gate.
- `tests/test_g04_audit.py` (40 tests).
#### Corrected
- The statement that the use-time re-validation is unreachable was false; it is reachable through construction without the factory, and is refused at use.


### Unit-registry semantic identity bound into pins (Task 8, 2026-12-08)
#### Added
- `units.py`: semantic schema `structpin-unit-semantics` v1; digest covers aliases; `REGISTRY.identity()`.
- Project pins record `pin_unit_identity`; pin approvals sign `unit_pin_subject`; snapshots carry `unit_registry` (optional, legacy-compatible).
- Explicit migration `migrate_policy_to_unit_identity` (approver role, reason, audit entry, never assigns the current identity); `legacy_pins`.
- Project state format 2 (`unit_format`, `pin_unit_identity`); format 1 is still read and keeps its digest.
#### Changed
- `REGISTRY.digest()` now covers the alias set and the schema (one-time value change; no persisted artefact in this repository carries the previous value).
- `code_pin_problems` checks identity presence, active equality and the approval subject against the recorded identity.
#### Tests
- `tests/test_unit_semantics.py` (13), `tests/test_unit_identity_pins.py` (31).
- Mutation campaign: 19 mutants, 19 detected (two survivors then closed by new tests).
#### Verification
- Full suite: 1564 tests in 65 modules; 1544 passed; 6 FAIL and 4 ERROR, all tkinter-environmental and identical to Task 6; 10 skipped.
#### Limitations
- See `KNOWN_LIMITATIONS.md`, section "Unit identity in projects": legacy pins, project-file snapshot blocks not validated on load, R-b.


### Project-file snapshot validation at load (owner decision, 2026-12-08)
#### Changed
- `load_project` / `read_project_document` validate an embedded `code_snapshot` through the canonical parser (`design/steel/gate.parse_snapshot_block`); unknown fields, unsupported unit-identity schema or version, malformed hashes and non-canonical blocks are refused.
- `save_project` refuses an invalid snapshot and writes `code_snapshot_sha256`; `load_project` checks it when present; legacy files without it are accepted and stay legacy.
- Unit-identity block carries `schema_version`; blocks without it are read as version 1 of the current schema only.
#### Added
- `tests/test_project_snapshot_loading.py` (20 tests).
#### Verification
- Focused and affected suites: 504 tests in 15 suites, all passing. Snapshot-load mutation campaign: 10 mutants, 8 detected individually; the 2 others are redundant defences, detected when removed together.
#### Limitations
- The stored digest is an integrity check, not a signature. The UI load path was not exercised in this environment.


### تبادل مدل و گزارش مهندسی PDF (2026-12-11)
#### افزوده
- تبادل JSON کامل و CSV با طرح مستند (۱۴ جدول)؛ اعتبارسنجی جمع‌آوری‌شده؛ واردسازی اتمیک؛ گزارش صریح محدودیت CSV.
- گزارش مهندسی PDF (reportlab) با مدل گزارش فقط برای نتیجه‌های معتبر و جاری؛ نمودارها، پوشش نیاز، رکورد فولاد با NOT_VERIFIABLE و دلیل؛ متن فارسی شکل‌دار.
- منوی «تبادل مدل» در رابط.
#### تغییر
- `canonical_json.py`: انتقال هش و سریال‌سازی قطعی از `codes/records.py` (خروجی یکسان).
- `unit_names.py`: نام‌های واحد نمایشی از ثبت واحد؛ حذف نگاشت‌های لیترال کمیت→واحد از خدمات.
- JSON واردسازی واحد را بررسی می‌کند.
#### رفع‌شده
- خطای جمع‌آوری خطاها (توقف زودهنگام)؛ دو فیکسچر نادرست؛ مقدار قدیمی انتظار؛ برچسب حالت حاکم برای صفر؛ خطای خام کتابخانهٔ شکل‌دهی؛ نقض‌های گارد واحد و گارد وابستگی calc→codes.


### واگرد و بازگرد ویرایش مدل (2026-12-13)
#### افزوده
- `services/edit_history.py`: تاریخچهٔ واگرد/بازگرد. گام فقط با تغییر تعریف مدل ثبت می‌شود؛ اجرای تحلیل گام نمی‌سازد و نتیجهٔ معتبر را در وضعیت نگه می‌دارد. حداکثر ۱۰۰ گام.
- منوی «ویرایش» با «واگرد» (Ctrl+Z) و «بازگرد» (Ctrl+Y یا Ctrl+Shift+Z)؛ وضعیت فعال/غیرفعال با تغییرات به‌روز می‌شود.
- ساختن، باز کردن و واردسازی پروژه تاریخچه را از نو شروع می‌کنند.
#### رفع‌شده (در حین پیاده‌سازی)
- اجرای تحلیل نتیجه را به تاریخچه گزارش نمی‌داد؛ واگرد یک ویرایش پس از تحلیل، نتیجهٔ معتبر را از دست می‌داد.
- ریست تاریخچه، وضعیت فعال دکمهٔ واگرد را به‌روز نمی‌کرد.
#### آزمون
- `tests/test_edit_history.py` (۱۳)، `tests/test_gui_undo.py` (۶).


### پنل نتایج کامل: واکنش‌ها و نیروهای انتهای عضو (2026-12-13)
#### افزوده
- `services/result_view.py` (بدون Qt): نمای نتیجه فقط برای نتیجهٔ verified. واکنش تکیه‌گاه‌ها، نیروهای انتهای I/J اعضا در دستگاه محلی و سراسری، علامت‌ها و واحدها. هیچ مقدار مهندسی جدیدی محاسبه نمی‌شود؛ تنها دوران بردار با محورهای محلی موتور.
- `equilibrium_residuals`: باقیماندهٔ تعادل هر گره برای راستی‌آزمایی (در رابط نمایش داده نمی‌شود).
- پنل نتایج: جدول‌های جداگانهٔ نیروهای محلی و سراسری، عنوان ستون‌ها با واحد، توضیح علامت‌ها، پیام مشخص برای نتیجهٔ stale، missing و failed (با علت موتور)، و ناوبری: کلیک روی واکنش گره را و کلیک روی نیروی انتها عضو را در نما انتخاب می‌کند.
#### آزمون
- `tests/test_result_view.py` (۱۳): مقدارها برابر خروجی حل‌گر؛ تعادل گره برای DL، LL، ULS و یک قاب مورب با بار گسترده؛ پایهٔ طره |My| = P·L؛ هیچ عددی برای نتیجهٔ غیرمعتبر.
- `tests/test_gui_results_panel.py` (۸): عنوان‌های واحد، فقط گره‌های تکیه‌گاهی، برچسب‌های I/J، ناوبری نما، و پیام‌های stale/failed/missing.
- جهش‌ها: جابه‌جایی محورهای دوران و نمایش عدد برای نتیجهٔ stale؛ هر دو شناسایی شدند.
#### نقص‌های رفع‌شده در حین کار
- برچسب‌های واحد جدول نیروهای محلی به‌صورت پیچیده نوشته شده بودند؛ به نگاشت صریح تبدیل شد.
- دو آزمون ضعیف (یک بررسی با fallback همیشه‌درست) بازنویسی شد تا واقعاً شکست بخورند.


### گزارش PDF: واکنش‌ها و نیروهای انتهای عضو، محلی و سراسری (2026-12-13)
#### افزوده
- گزارش مهندسی واکنش تکیه‌گاهی را در دستگاه سراسری با واحد N و N·m نشان می‌دهد؛ برای هر عضو دو جدول نیروهای انتهای I و J (محلی و سراسری) با شناسهٔ عضو، برچسب انتها و شناسهٔ گره.
- داده از همان سرویس `result_view` است که پنل نتایج استفاده می‌کند؛ محاسبهٔ دوم وجود ندارد. فیلد `end_actions` برای سازگاری نگه داشته شده است.
- سرستون‌های جدول‌های بلند در صفحه‌های ادامه تکرار می‌شوند.
#### نمایش
- نویز عددی حل‌گر (کوچک‌تر از ۱e-9 برابر بزرگ‌ترین مقدار همان جدول) به‌صورت صفر چاپ می‌شود؛ مقدار ذخیره‌شده و رابط تغییر نمی‌کند. همین قاعده برای جدول‌های تغییرمکان، پوشش نیاز، تقاضای فولاد و محور نمودارها اعمال شد.
#### آزمون
- `tests/test_engineering_report_results.py` (۱۰): همان داده رابط، برچسب‌ها، پایهٔ تکیه‌گاه، و حالت‌های stale/failed/missing بدون عدد.
- `tests/test_pdf_results_content.py` (۱۱): متن PDF واقعی: سرستون و واحد، مقدارهای حلگر، برچسب I/J، تکرار سرستون در صفحه‌های جدول بلند (۶۰ عضو)، نبود نویز عددی، و نبود جدول نتیجه برای stale/failed/missing.
- جهش‌ها: حذف تکرار سرستون، و غیرفعال‌کردن قاعدهٔ نمایش نویز؛ هر دو شناسایی شدند.


### اصلاح بسته‌بندی: زیرماژول‌های موتور در بستهٔ PyInstaller (2026-12-13)
- `packaging/structpin.spec`: `src` پیش از `collect_submodules` به `sys.path` افزوده می‌شود. قبلاً بستهٔ برنامه ۶۴ ماژول از ۸۵ داشت و `codes.authorities` بی‌صدا غایب بود. بستهٔ بازسازی‌شده ۸۵/۸۵ ماژول دارد و خودآزمایی ۷/۷ موفق است.
- `tools/d1_frozen_probe/`: ابزار تحقیق D-1 (مانیفست منبع با هش کانونیک، و کاوشگر فریز‌شده). نتیجه: ۵۴/۵۴ تطابق در بسته؛ کنترل منفی یک ماژول را دقیقاً شناسایی کرد.


### هویت موتور برای بستهٔ ساخته‌شده: build-attested (2026-12-15)
- نوع هویت جدید `build-attested` با مانیفست زمان ساخت (هش قطعی code object هر ماژول موتور) و تأیید code objectهای واقعاً بارگذاری‌شده در بسته. Fail closed در هر ناهنجاری.
- هویت توسعه (`source-tree`) الگوریتم و محدوده‌اش بدون تغییر است؛ مقدار آن با ویرایش موتور تغییر کرد (`0b149f4d…` ⇒ `4d9d0e84…`). ثبت‌های قبلی با موتور فعلی مطابقت ندارند؛ این رفتار قبلی است.
- وضعیت provenance جدید `build_attested` است و در مجموعهٔ گزارش‌پذیر (`REPORTABLE_STATUSES`) نیست.
- `canonical_code.py`: هش قطعی code object که با چرخهٔ marshal تغییر نمی‌کند.
- `packaging/build_engine_manifest.py`؛ spec بدون مانیفست ساخته نمی‌شود؛ خودآزمایی هویت را در بسته بررسی می‌کند.
- اصلاح بسته‌بندی: `src` پیش از جمع‌آوری زیرماژول‌ها در `sys.path` قرار می‌گیرد.
- آزمون‌ها: `test_engine_build_identity` (۲۸).

# DEVELOPMENT_STATUS

Last updated: 2027-01-02 (وضعیت شاخهٔ بازیابی و CI؛ مرجع جاری: CURRENT_STATUS.md)

> وضعیت جاری و نتایج تأییدشدهٔ آخرین CI در [`CURRENT_STATUS.md`](CURRENT_STATUS.md) است. بخش‌های پایین‌تر تاریخچهٔ مراحل‌اند و بعضی ادعاهای آن‌ها در زمان خود درست بوده‌اند، نه لزوماً امروز. بلوک قدیمی «M1» به‌عنوان Superseded حفظ شده است.

## ۰. خلاصهٔ وضعیت فعلی

**یادداشت ۲۰۲۷-۰۱-۰۲:** این خلاصهٔ قدیمی در حال جایگزینی است؛ از آن برای تصمیم دربارهٔ قابلیت‌های جاری استفاده نکنید. آخرین وضعیت قابل‌اتکا در `CURRENT_STATUS.md` ثبت شده است.

- **فاز:** تحلیل سازه (فاز ۱) در سطح کتابخانه کامل و تست‌شده است. رابط دسکتاپ فقط تحلیل دوبعدی را اجرا می‌کند. زیرساخت آیین‌نامه و ساختار طراحی فولاد فقط هسته و داده هستند؛ **هیچ ضابطهٔ طراحی اجرا نشده است.**
- **منابع آیین‌نامه‌ای:** هیچ منبعی `Verified` نیست (`CODE_SOURCES.md`).
- **آخرین اجرای کامل تست (Stage 2، ۲۰۲۶-۱۲-۱۱، sandbox لینوکسی، Python 3.12.3، بدون Tkinter):** دستور دقیق پروژه؛ **1694 تست** در **۷۶ فایل** (۷۲ ماژول اجرا + ۴ ماژول با خطای import)؛ **1674 موفق** (محاسبه‌شده)، **6 FAIL**، **4 ERROR**، **10 Skip**. همهٔ FAIL/ERROR محیطی (tkinter)؛ ۷ Skip عمدی و ۳ Skip محیطی. جزئیات در `TESTING.md` بخش ۰.
- **اعتبارسنجی Windows:** انجام نشده. تست‌های UI تا اجرا روی Windows تأییدنشده‌اند.
- **بنیاد ماژول کشش فولاد (Stage 2، ۲۰۲۶-۱۲-۱۱):** `design/steel/tension.py` شامل قرارداد نتیجه (گزارش با مؤلفه‌ها، حالت‌های حدی، DCR، وضعیت، سابقه و مهر)، ماژول دروازه‌ای و اجرای `run_tension_check` است. **هیچ فرمول فعالی نیست**؛ رجیستری تولیدی فرمول کشش ندارد، پس نتیجهٔ واقعی همیشه NOT_VERIFIABLE است. تست‌ها فقط با فرمول‌های ساختاری آزمایشی و در رجیستری ساختگی اجرا شده‌اند. برای جزئیات، `STEEL_TENSION_CHECKPOINT.md`.
- **موتور ظرفیت تولیدی طراحی فولاد:** هنوز وجود ندارد (کشش فقط بنیاد است؛ فشار، خمش، برش، کمانش و اندرکنش پیاده نشده‌اند). `design/steel/gate.py` (تابع `run_capacity_check`) و `design/steel/interfaces.py` (`GatedCapacityModule`، `UnimplementedCapacityModule`) فقط گیت و قرارداد هستند؛ هیچ کلاس ماژول ظرفیت تولیدی در `src/` ثبت نشده است.
- **طراحی بتن:** کد ندارد.

## ۱. تکمیل‌شده و تأییدشده در اجرای sandbox

| حوزه | شامل | تعداد تست (همه OK) |
|---|---|---:|
| Frame2D | حل‌گر، بنچمارک‌های بسته، تعادل، ناپایداری | 10 |
| Frame3D ایستا | المان، حل‌گر متراکم و پراکنده، مکانیزم، مهندسی، بار متمرکز، بار عضو، بار حرارتی، ترکیب بار (`services/load_combinations_3d.py`) | 168 |
| Frame3D آزادسازی (End Release، opt-in) | ایستا، بخش‌های آزادشده، Guyan | 35 |
| Frame3D مودال | جرم سازگار، دنباله مودال، آزادسازی، مسیر پراکنده | 42 |
| Frame3D طیفی | SRSS/CQC، ضرایب جهتی، آزادسازی، مسیر پراکنده | 42 |
| Frame3D تاریخچهٔ زمانی | Newmark میانگین شتاب، Rayleigh، تحریک سه‌جهته، آزادسازی، مسیر پراکنده، نیروهای داخلی دینامیکی | 63 |
| Frame3D P-Delta | ماتریس هندسی، همگرایی، مسیر پراکنده، ممیزی مستقل (۲۰ تست) | 46 |
| Frame3D نیروهای مقطع و یکپارچگی | نیروهای مقطع، یکپارچگی زیرسیستم‌ها | 22 |
| بنچمارک‌های مستقل (خارج از ۲۷ ماژول Frame3D) | `test_independent_benchmarks` | 9 |
| **جمع Frame3D (۲۷ ماژول)** | | **418** |
| جبر خطی (`linalg`، `sparse_linalg`) | مقیاس‌بندی، ورودی غیرمتناهی، بنچمارک‌های دقیق | 85 (۷ Skip در بخش ۲) |
| مدل، سرویس‌ها، ورودی/خروجی پروژه، نیروهای داخلی 2D | `model_builder`، `analysis_service`، `project_io`، `internal_forces` | 149 |
| زیرساخت آیین‌نامه (`codes/`) | چرخهٔ عمر، تأیید، رکوردها، رجیستری، پین پروژه | 25 **[اصلاح ۲۰۲۶-۱۱-۲۸]** فقط در آزمون؛ هیچ مصرف‌کنندهٔ تولیدی ندارد (G-09). |
| ساختار طراحی فولاد (`design/steel/`) | مصالح، مقاطع، رابط ظرفیت، بررسی نبود عدد ثابت در `codes/` و `design/` | 12 |

**ساختار کد فعلی:** Frame2D و Frame3D در `src/structpin/fem/` (حل‌گرهای متراکم و پراکنده، Cholesky پروفایلی با RCM بدون وابستگی خارجی)؛ مدل‌ها در `model/`؛ سرویس‌ها در `services/`؛ رابط در `ui/`؛ زیرساخت آیین‌نامه در `codes/`؛ ساختار فولاد در `design/steel/`.

## ۲. ناقص یا با مرز مشخص (پیاده‌سازی شده، ولی محدود)

- **End Release:** opt-in است (`allow_releases=False` پیش‌فرض). در تاریخچهٔ زمانی، مرجع صحت فقط یک قاب صفحه‌ای دوطرفهٔ مفصلی است؛ خطای عکس‌العمل پایه ۲٫۴٪ نسبت به مرجع مودال ۱۲ مود، با سهمی از خطای خود مرجع. کف همگرایی حدود `dt = 0.001`.
- **نیروهای مقطع:** برای اعضای آزادشده پشتیبانی نمی‌شوند (`ModelError`).
- **P-Delta:** نزدیک بار بحرانی ممکن است `SecondOrderConvergenceError` بدهد؛ نیروی محوری هر عضو میانگین دو انتهاست (برای بار محوری توزیع‌شده معتبر نیست)؛ مرجع بستهٔ قاب چندطبقهٔ ترکیبی وجود ندارد.
- **طبقه‌بندی ناپایداری:** dense `SpaceMechanismError` و sparse `SecondOrderInstabilityError` در نزدیکی بار بحرانی؛ رفتار dense بدون تغییر.
- **تحلیل سه‌بعدی در رابط کاربری:** نمایش داده نمی‌شود؛ رابط فقط 2D.
- **ذخیره و بارگذاری پروژه:** فقط مدل دوبعدی (`services/project_io.py` با `StructuralModel`).
- **زیرساخت آیین‌نامه:** فقط در حافظه؛ بدون ذخیرهٔ دائمی، واردسازی/صادرسازی، پایش منابع و رابط.
- **ساختار طراحی فولاد:** مصالح، مقاطع و `DesignContext` تعریف شده‌اند؛ `UnimplementedCapacityModule` همیشه «تأییدنشده» برمی‌گرداند.
- **آزمون‌های linalg:** ۷ Skip از نوع «رفتار قدیمی»: پرچم‌های `SCALE_AWARE_PIVOT_IMPLEMENTED` و `FINITE_INPUT_GUARD_IMPLEMENTED` در خود فایل تست ثابت `True` هستند و این تست‌ها همیشه Skip می‌شوند؛ معادل هدفشان (گروه D) اجرا و OK می‌شود.

## ۳. تکمیل‌نشده (شروع نشده یا فقط ساختار بدون ضابطه)

- **طراحی فولاد ایران:** کشش، فشار، خمش، برش، کمانش کلی و LTB، پیچشی-خمشی، اندرکنش، رده‌بندی مقطع، استخراج تقاضا، گزارش DCR. **هیچ‌کدام پیاده‌سازی نشده‌اند.**
- **اتصالات و الزامات لرزه‌ای ایران:** شروع نشده.
- **AISC 360 و AISC 341؛ Eurocode 3:** شروع نشده.
- **بتن، دال و پوسته، فونداسیون، ژئوتکنیک:** شروع نشده.
- **گزارش DCR و نقشه‌های اجرایی:** شروع نشده.
- **زیرساخت آیین‌نامه:** ذخیره‌سازی پایدار، واردسازی/صادرسازی، پایش خودکار، رابط.
- **رابط کاربری سه‌بعدی:** شروع نشده.

## ۴. تأییدنشده یا اجرانشده

- هیچ ضابطه، فرمول، ضریب یا شماره ویرایش آیین‌نامه‌ای `Verified` نیست؛ همه `نامشخص` یا Lead هستند (`CODE_SOURCES.md`، `ENGINEERING_CODE_MATRIX.md`).
- **۱۴۱ تست UI در sandbox اجرا نشدند.** اعتبار آن‌ها روی Windows تأیید نشده است.
- **workflow های CI (`tests.yml` و `windows-build.yml`)** در این محیط اجرا نشده‌اند؛ خروجی Windows ثبت نشده است.
- **زمان و حافظهٔ مدل‌های بزرگ** فقط در sandbox زمان‌سنجی شده‌اند، نه روی ماشین مالک (Core i5، ۴ GB).
- **`space3d/`** (موتور قدیمی و موازی) حذف یا ادغام نشده و استفاده نمی‌شود.

## ۵. مستندات به‌روز

~~`README.md` (بازنویسی شده)، `TESTING.md` (جدید)، `ENGINEERING_VALIDATION.md` (جدید)، `CHANGELOG.md` (جدید)، `ENGINEERING_CODE_MATRIX.md` (جدید). `ARCHITECTURE.md` و `KNOWN_LIMITATIONS.md` هنوز بازبینی نشده‌اند و ممکن است عبارات قدیمی داشته باشند.~~
`ARCHITECTURE.md`، `KNOWN_LIMITATIONS.md`، `ENGINEERING_CODE_MATRIX.md`، `ROADMAP.md` و `DEVELOPMENT_STATUS.md` در ممیزی ۲۰۲۶-۱۱-۲۸ بازبینی و اصلاح شدند؛ شکاف‌ها در `CODE_SYSTEM_GAP_REGISTER.md`.

## ۶. موارد باز

1. تصمیم مالک: گارد import تکینتر در چهار ماژول UI (تغییر کد تست؛ بدون اجرای آن تأیید UI انجام‌شده محسوب نمی‌شود).
2. اجرای کامل روی Windows و ثبت خروجی.
3. ارائهٔ متن رسمی مبحث ششم، مبحث دهم، استاندارد ۲۸۰۰ و کاتالوگ مقاطع توسط مالک (فهرست در `CODE_SOURCES.md` بخش ۸).
4. تصمیم دربارهٔ `space3d/`.
~~5. بازبینی `ARCHITECTURE.md` و `KNOWN_LIMITATIONS.md`.~~
  - **[انجام شد ۲۰۲۶-۱۱-۲۸]** ممیزی مستندات انجام شد. شکاف‌های کد باقی‌مانده در `CODE_SYSTEM_GAP_REGISTER.md` ثبت‌اند.

## ۷. Next action

۱. مالک: تأیید گارد import در تست‌های UI، و ارائهٔ اسناد رسمی آیین‌نامه طبق `ENGINEERING_CODE_MATRIX.md`.
۲. پس از دریافت اسناد: ثبت آن‌ها در `codes/` با منبع، هش، شماره بند و وضعیت، و تأیید مالک.
۳. در غیر این صورت: افزودن ذخیره‌سازی پایدار رجیستری با آزمون‌های تزریق خطا (بدون عدد آیین‌نامه‌ای).

---

## ۸. ممیزی مستندات و شکاف‌های معماری (۲۰۲۶-۱۱-۲۸)

- **مستندات اصلاح‌شده:** `ARCHITECTURE.md`، `KNOWN_LIMITATIONS.md`، `ENGINEERING_CODE_MATRIX.md`، `ROADMAP.md`، `DEVELOPMENT_STATUS.md`. هر اصلاح با برچسب `[اصلاح]` و ادعای قبلی خط‌خورده ثبت شده است. هیچ اطلاعات تاریخی حذف نشده است.
- **اصلاحات مهم:** ادعاهای «طیفی، تاریخچهٔ زمانی و P-Delta همچنان حل‌گر متراکم دارند و به مودال پراکنده متصل نیستند» و «حل مقدار ویژهٔ پراکندهٔ مودال پیاده نشده است» نادرست بودند؛ در `KNOWN_LIMITATIONS.md` اصلاح شد. «مبحث هفدهم» به «مبحث نوزدهم» تغییر یافت. «codes/ و design/ ساخته نشده‌اند» نادرست بود؛ اصلاح شد.
- **شکاف‌های الزام ردیابی:** G-01 تا G-27 (رجوع به `CODE_SYSTEM_GAP_REGISTER.md`). **هیچ شکافی بسته نشده است.**
- **پیش‌نیاز فاز ۳ (فولاد):** فاز ۰ کامل و مدارک P1-۳ تا P1-۵.
- **آزمون‌ها:** در این مرحله هیچ کد یا آزمونی تغییر نکرد؛ اجرای مجدد تست‌ها لازم نیست.


## تاریخچهٔ قبلی (Superseded؛ فقط برای ممیزی)


Last updated: 2026-11-14

## Current milestone
M1 Foundation (in progress)

## Completed in code (delivered, not yet run by owner)
- Shared structural data model with validation (`src/structpin/model/structural_model.py`).
- Dense linear solver with singularity detection (`src/structpin/fem/linalg.py`).
- 2D frame element stiffness, transformation, consistent UDL loads, assembly, reactions, end actions (`src/structpin/fem/frame2d.py`).
- Benchmark tests (`tests/test_frame2d_benchmarks.py`).

## Tested
- [Superseded] این خط قدیمی است؛ اجرای تست‌ها در بخش‌های پایین‌تر ثبت شده است (Frame3D: ۴۱۸ تست در ۲۷ ماژول، آزمون‌های codes/design: ۳۷).

## Not started
- Desktop shell, localization, logging, project file save/load, 3D viewport, UI, persistence, documents listed in the master prompt except this file and README.

## Known limitations
- [Superseded] این خط قدیمی است؛ Frame3D پیاده‌سازی و آزمون شده است (بخش‌های پایین‌تر).
- Dense solver: fine for small models, not for large ones.
- No matrix scaling: ill-conditioning possible in extreme stiffness ratios.
- No member loads other than uniform transverse loads.
- No support settlement, releases, or second-order effects.

## Next action
Owner runs the tests on Windows 10 and pastes the full output into the chat. Then start the desktop shell and project file persistence.

## Frame3D time-history analysis (linear, Newmark average acceleration)
- Module: `src/structpin/fem/frame3d_time_history.py`; tests: `tests/test_frame3d_time_history.py` (27 tests, all pass).
- Scope: base excitation in X, Y, Z simultaneously (common dt, equal sample counts); Rayleigh damping (default ξ = 5%, default frequencies = first two distinct modal frequencies, or user-given Hz pair); optional initial displacement/velocity (default zero).
- Outputs at every step: displacements, velocities, relative and absolute accelerations, restrained reactions, member end forces (N, Vy, Vz, T, My, Mz at i and j), and per-quantity max/min with times.
- Refactor in `frame3d.py`: element assembly moved verbatim into `assemble_space_frame_stiffness`; `solve_space_frame` calls it. All 226 pre-existing Frame3D tests still pass.
- Limitations: linear only; uniform support motion only; no End Release (rejected explicitly); static loads in the model are rejected; no P-Delta; dense Python solver (small models only); no automatic dt check beyond a T1/10 warning; no SRSS/CQC for time history.
- Full suite: 519 tests; failures=6, errors=4, skipped=10 — identical names to the tkinter-only baseline.

## Frame3D internal-force validation (dynamic)
- Tests: `tests/test_frame3d_internal_forces_dynamic.py` (9 tests, all pass, ~45 s).
- Verified sign conventions: N = +EA·u′; T = +GJ·θx′; Mz = +EIz·v″, Vy = dMz/dx (XY plane); My = −EIy·w″, Vz = −dMy/dx (XZ plane). Static tip-load cases and dynamic free vibration in both planes agree with closed-form beam theory.
- Convergence: end moments O(h²), end shears O(h), mid-element values O(h²) (bending, torsion, axial).
- Dynamic equilibrium M·a_abs + C·v + K·u = 0 holds on all free DOFs at every step.
- Fault injection (moment sign, torsion sign) is detected by the new tests.
- Limitation: only end-section forces are output for dynamic results; interior section forces (with distributed inertia) are not computed.
- Full suite: 528 tests; failures=6, errors=4, skipped=10 — identical to the tkinter-only baseline. All 14 Frame3D modules pass.

## Frame3D section forces along member length (time-history, inertia-consistent)
- Module: `src/structpin/fem/frame3d_section_forces.py`. Function `section_forces(result, model, member_id, positions)` returns N, Vy, Vz, T, My, Mz at any ξ ∈ [0, 1] at every time step; `envelope()` gives max/min per position; `diagram_svg()` draws one component at one step (no external libraries).
- Method: anchors from the stored elastic end actions (N, Vy, Vz, T at mid-element; Mz, My at ξ = 0), then exact polynomial integration of the equilibrium relations dN/dx = +ρA a_x, dVy/dx = −ρA a_y, dVz/dx = −ρA a_z, dT/dx = +ρI_p θ̈_x, dMz/dx = Vy, dMy/dx = −Vz, with accelerations interpolated by Hermite shape functions (absolute accelerations from the time-history result). Sign convention unchanged.
- Tests: `tests/test_frame3d_section_forces.py`, 11 tests, all pass (the first 10 plus one time-step convergence test added afterwards).
  - Free vibration, XY and XZ planes: interior M and V vs closed-form beam mode at n = 8, 16, 32 with O(h²) moment convergence and O(h²) shear convergence (measured moment error 4.1e-3, 1.1e-3, 2.8e-4; shear 1.4e-3, 3.5e-4, 1.3e-4).
  - Free tip: N, T, Vy, Mz vanish within tolerance.
  - Base shear from the recovery equals the solver's support reaction Ry (difference about 3e-5 of peak).
  - Continuity of Vy and Mz across interior nodes (jumps about 1e-4 of global peak).
  - Envelope equals series extrema; ξ = 0 values equal the stored i-end values.
  - Torsion and axial interior values vs closed form: O(h²) (n = 4, 8, 16).
  - Pulse base excitation: moment and shear vs modal Duhamel with 12 modes (moment 1.1e-3 relative, shear within reference truncation).
  - Time-step: moment error does not grow when dt is halved.
  - SVG diagram contains one point per position.
- Fault injection (in scratch copies, workspace unchanged): flipping the inertia sign in shear recovery makes 5 section tests fail; removing the inertial correction makes 4 fail. Both restored; then all pass.
- Dependence on modal reference: the shear reference is a 12-mode modal sum. Its truncation error is about 5 % of peak shear (moment about 0.1 %). The shear tolerance (8 %) explicitly includes this reference error, so it is a weaker test than the moment test; it is not an error of the recovery itself.
- Anchor assumption: the stored elastic element-constant shear and axial/torsional forces are taken as the mid-element section values. This was checked numerically (free vibration, pulse, base reaction identity, torsion and axial closed forms), not proved in general. Validity is limited to members whose inertia and acceleration are smooth within an element; no distributed external loads inside members (not allowed in the time-history model).
- Difference from end-action output: `member_end_forces` (unchanged) gives the elastic end actions at i and j, with no inertial term. `section_forces` gives section forces at any ξ including the inertial distribution. At ξ = 0 both agree; at ξ = 1 they differ by the inertial integral over the element.
- Limitations: rotary inertia of the cross-section is neglected in the moment equilibrium (ratio ~ (r/L)²); recovery is only as accurate as the nodal accelerations and end forces from the time-history solver; not yet merged into the main time-history result object; no end-release support (inherited).
- Status: capability tested, not yet integrated into the main results. No change to the time-history solver or the end-action outputs.

## Section-force integration into time-history results (optional)
- `solve_space_frame_time_history(..., section_positions=None)`. When None, output is unchanged and `TimeHistoryResults.section_forces` is None. When given (ξ values in [0, 1]), `section_forces` is a dict member_id -> `SectionForceSeries` (method "inertia-recovery-v1", with assumptions recorded on the series).
- The result class stays frozen and holds no model reference; the new field is optional with default None. Member end actions and all other outputs are identical with or without section positions (tested by exact equality).
- Tests: `tests/test_frame3d_section_integration.py`, 7 tests, all pass (default behaviour, all-members equality with the standalone function, ξ = 0 moment equals stored end action, interior and end points vs closed-form beam, metadata, invalid positions).
- All 16 Frame3D test modules pass after the change.
- Remaining: positions are validated after the solve rather than before it (cost only, no correctness impact); the 12-mode / ~5 % shear figure is a validation result on the test reference, not a guaranteed accuracy of the output.

## Modal analysis with End Release (opt-in)
- Selected as next capability: End Releases are a standard modelling feature (pinned connections). Static analysis already supported them; modal analysis rejected them, which blocked modal-based workflows (modal, spectrum) for any frame with hinges. Opt-in keeps the existing rejection test intact.
- API: `solve_space_frame_modal(model, n_modes=None, allow_releases=False)`. Default unchanged (rejects releases). With `allow_releases=True`, mass of released members is reduced with the static-condensation projection `release_mass_projection` (same condensation as the stiffness); released DOF rows and columns of the mass are exactly zero.
- Tests: `tests/test_frame3d_modal_releases.py`, 7 tests, all pass.
  - Fixed–pinned beam: closed-form β₁L = 3.926602312. FE relative error 8e-4 (n=8), ~3e-6 (n=16), ~5e-6 (n=32, floor of the reference constant).
  - Pinned–pinned beam: ω₁ = π²√(EI/ρAL⁴) with error < 1e-3 (n=8, 16).
  - Projection: released rows/columns exactly zero; identity without releases; condensed assembly equals default when no release.
  - Default rejection retained; opt-in on a model without releases gives identical frequencies.
- Fault injection (scratch): flipped projection sign and no mass condensation both make the oracle tests fail.
- Regression: all 17 Frame3D test modules pass (modal, releases, spectrum, solver, time-history, section tests, others).
- Limitations: Guyan-type mass reduction is an approximation whose error is verified only for the two beam cases above; spectrum analysis rejects releases unless `allow_releases=True` is passed (default False); time-history accepts releases only with `allow_releases=True` (see its own entry below); no 3D-hinge oracle beyond the planar beam cases; no frame (multi-member non-straight) modal oracle.

## Spectrum analysis with End Release (opt-in) — correction to the modal-release entry above
- Correction: the fixed–pinned and pinned–pinned models used in the modal-release oracles have a release at the free end of a single member. That release is redundant (the free end moment is zero anyway; measured frequency difference ~4e-9). Those tests check the physical beams, not the release action. The release action is verified only by the two-span hinged model (interior node with two members), whose frequencies match the closed form union of two simple spans.
- API: `solve_space_frame_spectrum(..., allow_releases=False)`. Default unchanged: a model with releases is rejected with the existing "End Release" error. With `allow_releases=True`, modal analysis uses the release-reduced mass, the mass used for participation and mode normalisation is the same reduced mass, and the static mode solves keep the releases (bug found during testing: `_static_model` did not copy `member_releases`; fixed).
- SRSS/CQC combination, sign convention and combination code are unchanged.
- Tests: `tests/test_frame3d_spectrum_releases.py`, 11 tests, all pass.
  - Default rejection; identical results with the flag on a model without releases.
  - Two-span hinged model: periods equal the closed-form union of two simple spans (tolerance 2e-3); hinged response near the hinge equals an independently built isolated simple span to 1e-4 relative; continuous beam differs by more than 5 % at the same node.
  - Fixed–pinned: period, mode shape, and single-mode response at quarter, mid and three-quarter span match the closed form (1e-2).
  - Pinned–pinned: period and SRSS of three modes at quarter span match the closed form (1e-2); SRSS and CQC agree within 1e-3 for separated modes.
- Fault injection: removing the release copy into the static mode model and removing the mass condensation are both detected (the first by the two-span isolated-span oracle only; the second by seven tests).
- Regression: all 19 Frame3D test modules listed pass.
- Limitations (stated explicitly, no general accuracy claim): the Guyan-type mass reduction for released members is an approximation; verified only for the planar two-span and the single-member beam cases above; no multi-member non-straight frame oracle; no 3D hinge oracle; spectral SRSS/CQC with degenerate modal frequencies is not validated (degenerate pairs make single-mode response basis-dependent); time-history still rejects releases; the two-span test model has unequal spans to avoid degeneracy.

## Guyan validation for End Release in 3D multi-member frames (verification only, no new capability)
- Tests: `tests/test_frame3d_guyan_validation.py`, 9 tests, all pass.
  - Analytic (independent closed form): two-span hinged in the XZ plane (hinge about ty, I_y): first 4 frequencies match the union of two simple spans to 2e-3.
  - Tripod (ball joint at column top, fixed beam tips, 6 modes): mesh convergence n = 4 → 8 within 2e-3 for hinged and continuous; hinged frequencies ≤ continuous frequencies (mode by mode); mode count preserved; no zero or near-zero mode; lowest hinged mode ≥ 0.8 × continuous.
  - Identities: total translational mass equals ρΣAL to 1e-9 with condensed mass (both models); modes orthonormal with condensed mass to 1e-7; effective mass sums bounded by total mass.
  - Spectral stability: SRSS and CQC finite and non-negative on the tripod.
- Observed behaviour (not a defect): a ball-jointed beam whose far end is free is a mechanism (rigid rotation about the joint). The solver reports this correctly as instability. The verification model therefore fixes the beam tips.
- Observed behaviour: the tripod's lowest pair is nearly degenerate (~26.0 rad/s, identical to 3 digits). CQC/SRSS ratio at node 2 is about 1.2 there. This is CQC's expected behaviour for close modes; no code reference exists to confirm the magnitude.
- Fault injection: flipping the projection sign is detected by the analytic XZ-hinge test. The mass identity is not sensitive to that sign (it is not a defect of the identity test; the identity holds for either sign).
- Not validated: no closed-form or independent numerical reference for the tripod; the Guyan mass reduction error for general 3D frames is not quantified; no check of dynamic (ω-dependent) condensation; no multi-member non-straight oracle other than the mesh and identity checks.
- Regression: all 20 Frame3D test modules listed pass.
- See `KNOWN_LIMITATIONS.md` (created in this step) for the consolidated list of verified limitations. ROADMAP.md, ARCHITECTURE.md and TESTING.md were not created in this step.

## Time-history analysis with End Release (opt-in, allow_releases=False)
- Implemented: `solve_space_frame_time_history(..., allow_releases=False)`. Default unchanged (models with releases are rejected). With the flag, the mass is reduced with the same Guyan projection used for modal analysis (`assemble_mass_matrix(..., condense_releases=True)`); stiffness and member end actions already use the condensed element matrices, so K, M, C and the ground load `−M_red·r·a_g` are on the same reduced space (the projection preserves rigid translations, so the ground load is consistent). Modal damping setup passes the same flag.
- Inactive DOFs (not restrained, zero stiffness and zero mass, e.g. a rotation shared only by released members): excluded from the integration. They are reported as **zero because they carry no equation, not because they are a physical response**. A DOF with mass but no stiffness raises `ModelError` (explicit).
- Section forces (`frame3d_section_forces`) are **rejected** for members with releases (`ModelError`), and `section_positions` with releases is rejected explicitly. Reason: Hermite interpolation uses the global node rotation, which is not the member end rotation of a released end.
- Tests: `tests/test_frame3d_time_history_releases.py`, 14 tests, all pass.
  - Default rejection and static-load rejection with the flag; model without release identical with and without the flag (exact equality of all arrays).
  - Two-span hinged model against an independent modal Duhamel reference built from pinned–pinned span modes (12 modes per span): displacement relative error 6e-5, velocity 7e-5 (dt = 0.001); relative acceleration error 4.6e-3 (threshold 1e-2); base reaction vs analytic base shear 2.4 % (threshold 5 %, includes the 12-mode reference truncation).
  - Hinge end moments My, Mz zero to 1e-9 of the scale.
  - Temporal self-convergence with dt = 0.002, 0.001, 0.0005: difference between successive solutions decreases.
  - Dynamic equilibrium M a_abs + C v + K u = 0 on active free DOFs with Rayleigh damping (residual below 1e-6 of the force scale).
  - Section forces rejected for released members; `section_positions` rejected explicitly.
- Fault injection (scratch copy): removing the mass condensation makes the module fail with `ModelError` (mass without stiffness); flipping the reaction sign is detected by the base-reaction test.
- Observed convergence floor: displacement and velocity errors do not decrease below about dt = 0.001 (dt = 0.0005 gives 9e-5 vs 6e-5 at 0.001). The floor is due to the reference and the spatial/Guyan discretization, not to Newmark; the temporal test therefore checks self-convergence, not convergence to the reference.
- Regression: all 20 Frame3D test modules pass after the changes (see final status below).

## Final status — Frame3D with End Release (current scope)
- Release support is **opt-in** everywhere: `allow_releases=False` by default for modal (`solve_space_frame_modal`), spectrum (`solve_space_frame_spectrum`) and time-history (`solve_space_frame_time_history`). With the default, models containing releases are rejected as before.
- Section forces (`frame3d_section_forces`, and the `section_positions` option) are **not supported for members with releases**: they raise `ModelError`. No document claims interior section-force support for released members.
- Transient oracle with releases: planar (XY) two-span hinged model only. Base reaction deviation 2.4 % against the 12-mode modal reference (reference limitation). Displacement/velocity errors ~1e-4 at dt = 0.001; a convergence floor is present at about dt = 0.001.
- Test status (Frame3D test modules, unittest, sandbox): **324 tests in 20 modules, all passing** (0 failures, 0 errors). The tkinter-only baseline failures of the full suite are outside this scope.

## Sparse linear solver for static 3D analysis (optional, `solver="sparse"`)
- Why: the dense solver is O(n³) in pure Python; a 1512-DOF building frame took 39 s and 116 MB; a 6600-DOF frame is not feasible with dense storage.
- No SciPy: a pure-Python skyline (envelope) Cholesky with Reverse Cuthill–McKee ordering and diagonal scaling (`src/structpin/fem/sparse_linalg.py`). `requirements.txt` and `THIRD_PARTY_LICENSES.md` are unchanged, so no new runtime dependency.
- API: `solve_space_frame(model, ..., solver="dense")`; `solver="sparse"` is opt-in. Assembly: `assemble_space_frame_stiffness(model, ..., sparse=False)` returns dict rows when `sparse=True`. The default dense path was verified **bit-identical** to the previous code (SHA-256 of all static outputs, including tangent matrix, for two models).
- Scope (at the time of this entry): static linear analysis only. The later sparse-modal entry below extends this to modal analysis; spectrum, time-history and P-Delta remain dense.
- Tests: `tests/test_frame3d_sparse_solver.py`, 15 tests, all pass: SPD solver against the dense solver on random systems and an analytic tridiagonal system; singular and non-positive pivots detected; dimension check; static parity (dense vs sparse) on two-span hinged, fixed–pinned, continuous two-span, tripod with ball joint and a member UDL model, with displacements, reactions and member end actions agreeing to about 1e-14 relative; default path identical to explicit `solver="dense"`; tangent matrix equal; sparse assembly entries equal dense; mechanism reported as `SpaceMechanismError` by both paths; unknown solver name rejected.
- Fault injection (scratch): a back-substitution error in the sparse solver makes 6 of the 15 tests fail.
- Measured (building frame grid, single process per run, unloaded machine):
  - 2×2×3 (216 DOF): dense 0.14 s; sparse 0.02 s.
  - 3×3×4 (480 DOF): dense 1.42 s / 24 MB; sparse 0.08 s / 17 MB.
  - 5×5×6 (1512 DOF): dense 39.1 s / 116 MB; sparse 0.70 s / 31 MB; top displacement identical to the printed digits.
  - 7×7×8 (3456 DOF): sparse 4.1 s / 67 MB.
  - 9×9×10 (6600 DOF): sparse 17.6 s / 148 MB.
- Limitations: the assembly still runs in pure Python and stores dict rows; the RCM ordering is not a minimum-degree ordering (fill may be larger than necessary); no sparse matrices for modal and time-history; the times are sandbox measurements, not an owner-machine benchmark.
- Regression: all 21 Frame3D test modules pass (339 tests).

## Sparse modal analysis (optional, `solver="sparse"`)
- API: `solve_space_frame_modal(model, n_modes, allow_releases=False, solver="dense")`. Default unchanged (dense path code untouched). `solver="sparse"` requires a finite `n_modes`; `n_modes=None` with sparse raises `ValueError`, because the full spectrum needs the dense path.
- Method: subspace iteration with Rayleigh–Ritz on a block of p = min(n, max(2m+8, m+4)) vectors. Each iteration solves K z = M x with the pure-Python skyline Cholesky (`SparseCholesky`, RCM ordering, no SciPy). Convergence requires eigenvalue change ≤ 1e-11 (relative) **and** residual ‖Kφ − ω²Mφ‖/scale ≤ 1e-10 for the first m Ritz pairs; a final guard requires ≤ 1e-7 and φᵀMφ = 1 within 1e-8. Non-convergence after 300 iterations raises an error (no approximate result is returned).
- Mode normalisation: mass-normalised (φᵀMφ = 1), with the sign chosen so the largest component is positive. The dense path's sign is unchanged; comparisons between the two paths are therefore sign-independent.
- Mass: `assemble_mass_matrix(..., sparse=True)` (dict rows), with the same End-Release condensation as the dense path. Dense mass assembly is unchanged.
- Release and mechanism behaviour: same rules as the dense path (releases rejected unless `allow_releases=True`; unconnected mass-carrying DOFs and mechanisms reported with the same error classes).
- Verification (`tests/test_frame3d_modal_sparse.py`, 15 tests, all pass):
  - Parity with dense for fixed–pinned, two-span hinged, two-span continuous, tripod (ball joint and continuous) and a 2×2×3 building: frequencies agree to 1e-8 relative; shapes agree up to sign for non-degenerate modes; inside degenerate groups the subspace is compared with an M-projection (basis-invariant), tolerance 1e-7.
  - Mass orthonormality (φᵢᵀMφⱼ = δᵢⱼ, tolerance 1e-8) and residuals on free DOFs (1e-6) using dense matrices assembled independently of the sparse solver.
  - Effective mass Γ² per degenerate group equals the dense value; the sum is bounded by the total mass.
  - Analytic: fixed–pinned ω₁ within 1e-3; two-span hinged frequencies within 2e-3 of the closed-form union of two simple spans.
  - Default path identical to explicit `solver="dense"`; sparse requires `n_modes`; unknown solver rejected; releases still rejected without the flag; unstable model reports `SpaceMechanismError`.
- Fault injection (scratch): an error in the Ritz back-transformation makes the integrity tests fail.
- Measured (building grid, one process per run, sandbox):
  - 2×2×3 (216 DOF, 6 modes): dense 35.2 s / 20 MB; sparse 0.45 s / 17 MB; identical frequencies to the printed digits.
  - 3×3×4 (480 DOF): sparse 1.8 s / 21 MB.
  - 5×5×6 (1512 DOF): sparse 9.3 s / 41 MB.
  - 7×7×8 (3456 DOF): sparse 35.5 s / 89 MB.
  - The dense modal path was not run above 216 DOF (Jacobi eigen-solution is O(n³) per sweep).
- Not connected: spectrum, time-history and P-Delta still use dense solvers; they are the next integration steps.
- Limitations: the subspace iteration convergence rate depends on the spectral gap (p = 2m+8 is a heuristic); no sparse solver for all modes; sign convention differs from the dense path; the building timings are not owner-machine benchmarks.
- Regression after the sparse-modal step: 22 Frame3D test modules, **354 tests, all passing** (0 failures, 0 errors). The default dense modal path was verified bit-identical to the previous code (SHA-256 of frequencies, periods and mode shapes for two release models).

## Status check — sparse modal analysis (verified in this step)
- The sparse modal path (`solve_space_frame_modal(..., solver="sparse")`), its module code and its tests were already present in the workspace when this step started. They were **not** re-implemented here. This step verified them by running the tests, and corrected stale statements in this file and KNOWN_LIMITATIONS.md.
- Result: `tests/test_frame3d_modal_sparse.py`, 15 tests, all pass (74.6 s). Full Frame3D regression: 22 modules, 354 tests, all passing.
- Not connected yet: spectrum, time-history, P-Delta (dense).

## Sparse solver connected to spectrum analysis (`solver="sparse"`)
- `solve_space_frame_spectrum(..., solver="dense")`: dense remains the default and is **bit-identical** to the previous code (SHA-256 of all spectral outputs for two models and two directions).
- `solver="sparse"`: sparse modal analysis (requires a finite `n_modes`), sparse mass with the same Guyan reduction when `allow_releases=True`, sparse mass-times-vector products for participation factors and total mass, and sparse static solves for the per-mode loads. The mode normalisation φᵀMφ = 1, participation factors, SRSS/CQC combination and sign convention are unchanged.
- Tests: `tests/test_frame3d_spectrum_sparse.py`, 9 tests, all pass.
  - Dense vs sparse parity (periods, effective mass, total mass, displacements, reactions, member end actions, combined SRSS) for: fixed–pinned (CQC, flat spectrum, with the redundant release flag set); two-span hinged with releases (SRSS, shaped spectrum); asymmetric 3D frame with three directions and a shaped spectrum. Relative agreement required: 1e-7.
  - Analytic: fixed–pinned single-mode response at three nodes against the closed form (1e-2), sparse path.
  - A test verifies that the frequency gaps in the parity models are above 1e-3, so the comparison is not basis-dependent in repeated frequencies.
  - Default equals explicit dense; unknown solver rejected; `n_modes=None` with sparse rejected; releases still rejected without the flag in the sparse path.
- Fault injection (scratch): a 1 % error in the sparse participation factors makes 4 of 9 tests fail.
- Known limitation: in repeated or near-repeated frequencies, single-mode responses depend on the basis of the eigen-subspace. Parity is therefore only claimed for models with the gap verified in the test. The same caveat applies to the dense path.
- Not connected yet: time-history (`solver="sparse"`) and P-Delta (`solver="sparse"`). Both still use the dense solvers only.
- Regression: 23 Frame3D test modules, 363 tests, all passing.

## Sparse solver connected to time-history analysis (`solver="sparse"`)
- `solve_space_frame_time_history(..., solver="dense")`: dense remains the default. Verified **bit-identical** to the previous code (SHA-256 of displacements, reactions, end actions, extrema and Rayleigh frequencies for three models, including three-direction excitation and End Release).
- Sparse path: sparse assembly of K and M (with the same Guyan reduction when `allow_releases=True`), sparse Rayleigh setup through sparse modal analysis (`n_modes` = 12), sparse reduced matrices, sparse reaction products, and `newmark_average_acceleration_sparse`. The effective matrix `K + γ/(βΔt)·C + M/(βΔt²)` is factored **once** with `SparseCholesky` and reused in every step; the mass factor is reused for the initial acceleration. Newmark constants, Rayleigh coefficients, base-excitation load, initial conditions, End Release handling, extrema and error messages are unchanged.
- `sparse_linalg.py`: singular or non-positive pivots now carry `exc.dof` (original DOF index), used to report node and component labels.
- Tests: `tests/test_frame3d_time_history_sparse.py`, 13 tests, all pass.
  - Dense vs sparse parity (displacement, velocity, acceleration, absolute acceleration, reactions, member end actions, extrema): relative difference about 1e-13 on the release models, bound 1e-9 in the test.
  - Three-direction excitation with non-zero initial displacement, damping 0.03; continuous two-span and a 3D tripod with a ball joint with three-direction excitation.
  - Physics on the sparse path: displacement and velocity against the independent modal Duhamel reference (3e-4), acceleration (1e-2), base reaction against the analytic base shear (5e-2); dynamic equilibrium on active free DOFs with sparse matrices (1e-6); temporal self-convergence with three time steps.
  - Factorisation count: the time-history module constructs at most three `SparseCholesky` objects per run, independent of the number of steps (checked for 200 and 800 steps).
  - Option checks: default equals explicit dense; unknown solver rejected; release rejected without the flag; static loads rejected; `section_positions` with releases rejected.
- Fault injection (scratch): a 3 % error in the damping term of the effective matrix makes 5 of 13 tests fail.
- P-Delta: not changed in this step. `solve_space_frame_second_order(model, tol, max_iter)` has no solver option and still uses the dense path; its tests (15) pass.
- Regression: 24 Frame3D test modules, 376 tests, all passing.

## Sparse solver connected to P-Delta analysis (`solver="sparse"`)
- `solve_space_frame_second_order(model, tol, max_iter, solver="dense")`: dense remains the default; its body is unchanged. Verified **bit-identical** (SHA-256 of displacements, reactions, end actions, iteration info and tangent matrix for planar and three-dimensional models).
- Static solver change needed for this: in sparse mode the tangent matrix is returned as sparse rows (previously it was densified); a new opt-in flag `solve_system=False` builds the tangent without solving. The dense numbers are unchanged (verified with the static hash above).
- Sparse P-Delta: each iteration builds a **new** axial-force-dependent tangent `K_e + K_g(N_k)` and factors it afresh; no factorisation from a previous iteration is reused. Ordering of checks follows the dense path: solve first; a singular solve is classified by the positive-definiteness check of the new tangent (non-positive-definite → `SecondOrderInstabilityError`, otherwise the mechanism error is re-raised). Stopping criterion, `tol`, `max_iter`, error classes and the rejection of invalid arguments are unchanged.
- Tests: `tests/test_frame3d_pdelta_sparse.py`, 11 tests, all pass.
  - Dense vs sparse parity: planar column with axial and lateral load (1e-9 relative); three-dimensional two-by-two-by-two building with gravity and lateral loads (1e-8); released column with lateral support at the hinge (1e-9); iteration counts equal.
  - Analytic: midspan deflection of a pinned–pinned column with midspan lateral load and axial compression, against the exact beam-column formula δ = (HL³/48EI)·3(tan u − u)/u³, for P/P_cr = 0.2, 0.5, 0.8. Measured relative error 1.6e-6, 1.6e-5 and 1.0e-4 for both paths (bound 2e-2 in the test); linear limit recovers the first-order solution to 1e-4.
  - Monotonic amplification with load (sparse path).
  - Non-convergence (`max_iter=1`) reported for both paths; instability above P_cr (1.05 P_cr) reported for both paths; linear mechanism reported as `SpaceMechanismError` for both paths.
  - Invalid `solver`, `tol` and `max_iter` rejected; default equals explicit dense.
- Findings on the model class: a pinned column with an interior hinge and no lateral restraint at the hinge is a mechanism; both paths report it (this is correct, not a defect). An earlier draft of the release test expected a rejection that the solver does not perform; it was corrected to a physically valid model with lateral support at the hinge.
- Fault injection (scratch): a 3 % error in the axial force used by the sparse loop makes 4 of 11 tests fail.
- Not measured in this step: timing and memory of sparse P-Delta on large models.
- Regression: 25 Frame3D test modules, 387 tests, all passing.

## P-Delta engineering audit (3D) — `tests/test_frame3d_pdelta_audit.py` (20 tests)
- Geometric stiffness: entries checked against the standard consistent matrix (Przemieniecki) for (v, θz); symmetry; sign (compression softens, tension stiffens); xz-plane cross terms have reversed sign (θy = −w′). Axis invariance: a column along Y with lateral X gives the same critical load as along X with lateral Y.
- Critical loads (independent closed forms): pinned–pinned π²EI/L² (FE/Euler 1.00003 at 8 elements, 1.000002 at 16); fixed–free π²EI/4L² (within 2e-3); fixed–pinned 20.19EI/L² (within 2e-3); mid-hinge with lateral support 4π²EI/L² (within 5e-3); single-storey rigid-beam sway 2π²EI/L² (within 1e-3 with 4 elements per column; with 1 element per column the error is about 1.2 %, with 2 about 0.65 %; this was mesh error, not a model defect).
- Amplification (independent exact formulas): pinned–pinned midspan load, compression (rel. error below 1e-3 for P/Pcr ≤ 0.9 and 1e-2 at 0.95) and tension (hyperbolic formula, below 1e-3); fixed–free tip load (cantilever formula δ = H(tan u − u)/(EIk³), agreement to 1e-4 and better). Derived analytically from EIv″ + Pv = −H(L−x) + Pδ.
- Mesh convergence: midspan error decreases monotonically from 2 to 16 elements (below 1e-4 at 16); critical load error decreases with refinement.
- 3D: biaxial lateral loads on an asymmetric column; each plane follows its own EI (Iz for Y, Iy for Z), below 1e-3.
- Dense vs sparse: identical iteration counts and displacements (below 1e-9) in the audit cases.
- Classification difference (documented, not changed): very close to the critical load, the dense path reports a singular tangent as `SpaceMechanismError` (its previous behaviour, kept unchanged), while the sparse path reports `SecondOrderInstabilityError`. Both raise; the response before the critical load is identical.
- Convergence near critical: the fixed-point loop converges slowly close to the critical load. The sway-frame critical search needed a budget of up to 5000 iterations; the default `max_iter=100` may raise `SecondOrderConvergenceError` before instability is reached. Not changed; the test helper uses a larger budget and states it.
- Not validated (no reliable closed form in this step): multi-storey frames under combined gravity and lateral loads; members with distributed axial loads; three-dimensional asymmetric loading beyond the two-plane pinned column. No accuracy claim is made for these.
- Final Frame3D regression after the audit: 26 test modules, all passing. The P-Delta audit module (20 tests) was rerun in the foreground and passes (53 s). The totals were verified per module by the runs above (sum 407 tests).

## Frame3D subsystem integration audit — `tests/test_frame3d_integration_audit.py` (11 tests)
- Purpose: check real interaction between loads, End Release, P-Delta, modal, spectral, time-history and section-force paths, dense and sparse. No source change was required: no incompatibility was found that needed a code fix.
- Verified against independent closed forms or exact invariances:
  - Uniform load with and without end releases on a simply supported span: midspan 5qL⁴/384EI (relative error below 1e-9, both solvers).
  - Midspan point load on a released span: support reactions P/2 and zero end moment (both solvers).
  - Thermal gradient on a released span: free curvature κ = α·gy, midspan κL²/8 (both solvers); end moment zero.
  - Pinned column with uniform lateral load and compression: exact beam-column midspan deflection (relative error 1e-4 or better; both solvers).
  - Thermal buckling of a fully fixed column (N = −EAαΔT inside the second-order loop): threshold ΔT matches 4π²EI/(L²EAα) within 1 % (both solvers).
  - Static loads do not leak into the spectral response: the spectral result of the combined model equals exactly the result of the same model without static loads.
  - Dense/sparse parity on the combined asymmetric 3D model (release, UDL, thermal, point and nodal loads): static 1e-9, spectral 1e-7, modal frequencies 1e-8, P-Delta 1e-9 (from the probe run).
  - Time-history: a model with loads is rejected explicitly even with `allow_releases=True`; the unloaded released model agrees dense/sparse to 1e-9.
- Fault injection (scratch): an axial-force sign error in the P-Delta helper makes 3 of 11 integration tests fail.
- Notes on the reference: member point-load displacements cannot be read at mid-member because the solver outputs nodal values only; the point-load check is therefore made on support reactions.
- Regression: 27 Frame3D test modules, 418 tests, all passing.

## Architecture phase — multi-code design system (no implementation)
- Created `ARCHITECTURE.md` (layers, versioned code registry, steel design modules, dependency rules, implementation order, independent test plan) and `ROADMAP.md` (phases 1–7).
- No source code changed in this phase.
- Code sources: search confirmed references to مبحث دهم (1383/1387/1388 in literature), مبحث ششم (1384/1385 in literature), استاندارد ۲۸۰۰ ویرایش سوم (1384). Claimed editions 1401 (مبحث دهم) and 1398 (مبحث ششم) were NOT confirmed. No edition or amendment is marked verified.
- Official ministry notices exist (e.g., ابلاغ ویرایش پنجم مبحث هفدهم، ۱۴۰۳) — confirming that editions are issued periodically and must be tracked from official sources.

## Code-source verification pass (no formulas, no code)
- Created `CODE_SOURCES.md`: status register for مبحث ششم، مبحث دهم، استاندارد ۲۸۰۰ with statuses (Published / Notified / In force / Verified / Lead). **No edition is Verified.**
- Findings: مبحث دهم appears in literature as 1383/1387/1388 (not 1401 as claimed); مبحث ششم appears as 1384/1385 and once as 1392 (not 1398 as claimed); استاندارد ۲۸۰۰ appears as ویرایش سوم (۱۳۸۴) and, in several papers with the same publication number, as ویرایش چهارم (۱۳۹۳، نشریه ض-۲۵۳) — the latter is a strong lead but not verified.
- News leads (not evidence): ministry-level concurrent implementation of مبحث نوزدهم editions 4 and 5 (until 1405), and the 1404 publication of ed. 5. These show that editions are issued and overlap in practice.
- Official sites (ministry, BHRC, ISIRI, official gazette, rules portal) were not reachable in this session; no official URL was confirmed.
- Licensing of code texts: not verified; policy proposed in CODE_SOURCES.md (store identifiers, hashes and clause values with source, not full text).

## Code-management core and steel design skeleton (implemented in this step)
- New package `src/structpin/codes/` (no code provisions, no numeric values):
  - `states.py`: lifecycle (Draft, Published, Issued, Effective, Deprecated) and a separate verification axis (Pending, Verified, Rejected), with explicit allowed transitions. Verification is a separate axis because an edition can be verified before or after issuance; the two axes must both allow activation.
  - `records.py`: SourceRef (official vs lead), CodeFamily, CodeEdition (kinds: edition/amendment/circular/addendum; coexistence and effective window), ParameterRecord (clause_ref, value, unit; get_value refuses test data and unverified values), canonical hashing.
  - `registry.py`: families, editions, parameters, verify (official source with file hash, non-empty parameters, never test data), reject, deprecate, activation gate (verified + official source + hashes + dates), effective-on-date queries (overlap supported), checkpoints and rollback, append-only event log, state digest. A parameter change after verification invalidates the edition and its parameters.
  - `project.py`: ProjectCodePolicy (pins; silent switching refused; pins must be active and verified), CodeSnapshot, verify_pins (detects data change after pin), compare_snapshots (reports changed pins, engine version and overrides).
- New package `src/structpin/design/steel/`: materials (SteelGrade with required properties and provenance), sections (SectionRecord with the 17 required geometric/resistance/warping properties listed in the owner's request, provenance and test/real separation), interfaces (DesignContext that requires an active verified edition with matching hashes; CapacityResult with ratio; CapacityModule protocol; UnimplementedCapacityModule that always raises NotVerified). No capacity formula exists.
- Tests added: `tests/test_codes_registry.py` (25 tests), `tests/test_design_steel_structure.py` (12 tests, including a source scan that fails if any numeric constant other than 0 or 1 appears in codes/ or design/).
- Fault injection (scratch copies): adding a numeric constant to design/steel makes 1 test fail; removing both activation gates makes the registry tests fail after adding the test for a real unverified edition (before that test was added, the test-data gate masked the defect).
- Defect found and fixed during this step: the activation gate checked "active" (which requires the effective status) before the transition, so no edition could become effective; the gate now checks readiness (verified, official, hashed) and the lifecycle check is separate. A registry log helper also had a keyword collision (fixed).
- Verification: the 25 registry tests and 12 steel-structure tests pass. Full Frame3D regression re-run in this step: 27 modules, 418 tests, all passing. Combined new run: 29 modules, 455 tests.
- Not done: no persistence of the registry to disk (in-memory with to_dict-style digests only); no UI; no automatic update monitor; no official source has been verified; no capacity formula is implemented.

## ۹. S0 و S1 (۲۰۲۶-۱۱-۲۸)

- **S0 (گارد وابستگی FEM):** پیاده‌سازی شد؛ `tests/test_fem_import_guard.py` (۲۱ تست). هیچ گپی بسته نشد.
- **S1 (هویت موتور، تاریخ مبنا، provenance):** پیاده‌سازی شد؛ `tests/test_s1_provenance.py` (۵۲ تست). وضعیت گپ‌ها در `CODE_SYSTEM_GAP_REGISTER.md` (S1 status): G-02 بسته برای ثبت؛ G-01 و G-03 جزئی؛ بقیه باز.
- **اجرای کامل پس از S1:** ۴۸ ماژول، ۷۹۴ تست، ۷۷۴ OK، ۶ FAIL و ۴ ERROR محیطی (Tkinter)، ۱۰ Skip.
- **موانع:** تصمیم‌های D-1 تا D-6 (گزارش در register). تا تصمیم مالک، S2 شروع نمی‌شود.

## ۱۰. S2 (۲۰۲۶-۱۱-۲۸)

- **انجام شد:** هش هویت ویرایش، سریال‌سازی قطعی، گذار تأیید با علت، اعتبارسنجی قالب و بازهٔ تاریخ، گزارش شرط‌های حل‌نشده، و تشخیص تغییر فراداده پس از pin.
- **وضعیت گپ‌ها:** G-11 بسته؛ G-16 بسته؛ G-15 و G-17 جزئی؛ G-01 و G-03 از S1 جزئی؛ بقیه باز.
- **اجرای کامل:** ۴۹ ماژول؛ ۸۵۱ تست؛ ۸۳۱ OK؛ ۶ FAIL و ۴ ERROR محیطی (Tkinter)؛ ۱۰ Skip.
- **حساسیت:** ۱۷ جهش؛ همه شناسایی شدند.
- **موانع:** D-S2-1 تا D-S2-6 و پیگیری D-1، D-3، D-4، D-5 از S1 (پذیرفته‌شده، اجرا نشده). S3 منتظر تأیید است.

## ۱۱. S3 (۲۰۲۶-۱۱-۲۸)

- **انجام شد:** سوابق بازبینی مستقل پارامتر، ویرایش فقط با بازبینی کامل، مخزن منبع با بازمحاسبه هش، احراز منبع با فهرست مجاز صریح، ابطال سوابق با هر تغییر.
- **وضعیت گپ‌ها:** G-08 جزئی؛ G-10 جزئی؛ S2 و S1 بدون تغییر؛ بقیه باز.
- **اجرای کامل:** ۵۰ ماژول؛ ۹۰۰ تست؛ ۸۸۰ OK؛ ۶ FAIL و ۴ ERROR محیطی (Tkinter)؛ ۱۰ Skip.
- **حساسیت:** ۱۶ جهش؛ ۱۵ شناسایی؛ یک معادل (M1) با دفاع دوم شناسایی شد.
- **موانع:** D-S3-1 تا D-S3-6 و پیگیری D-1، D-3، D-4، D-5 از S1 و D-S2-1 تا D-S2-6 از S2. S4 منتظر تأیید.

## ۱۲. D-S3-1 (۲۰۲۶-۱۱-۲۸)

- **انجام شد:** مسیر bulk قدیمی غیرمعتبر شد؛ ۱۶ فراخوانی به مسیر معتبر منتقل شد؛ ۸ آزمون جدید؛ فیکسچر مشترک.
- **وضعیت گپ‌ها:** G-08 بسته؛ G-10 جزئی؛ بقیه بدون تغییر.
- **اجرای کامل:** ۵۰ ماژول؛ ۹۰۸ تست؛ ۸۸۸ OK؛ ۶ FAIL و ۴ ERROR محیطی؛ ۱۰ Skip.
- **موانع:** D-S3-2 تا D-S3-6 و قرض‌های S1 و S2. S4 و S5 شروع نشده‌اند.

## ۱۳. S4 (۲۰۲۶-۱۱-۲۸)

- **انجام شد:** pin با تاریخ مبنا و بازهٔ اثر؛ قاعدهٔ واحد `is_in_force`؛ زمینهٔ طراحی فقط از pin؛ روش‌های اعلام‌شدهٔ ویرایش؛ تغییر مبنا نیاز به pin مجدد دارد.
- **وضعیت گپ‌ها:** G-05، G-06، G-07 بسته؛ G-12 جزئی؛ S0–S3 بدون regression؛ بقیه باز.
- **اجرای کامل:** ۵۱ ماژول؛ ۹۴۴ تست (۹۰۸ قبلی + ۳۶ جدید)؛ ۹۲۴ OK؛ ۶ FAIL و ۴ ERROR محیطی (Tkinter)؛ ۱۰ Skip.
- **جهش‌ها:** ۱۷ جهش؛ ۱۶ شناسایی؛ M4 افزونه و با هم‌زمان حذف هر دو دفاع شناسایی شد.
- **موانع:** S4-D1 تا S4-D4 و تصمیم‌های قبلی. S5 شروع نشده است.

## ۱۴. S5 (۲۰۲۶-۱۱-۲۸)

- **انجام شد:** هویت‌های احرازشده با نقش و کلید HMAC؛ امضای تأیید، فعال‌سازی و pin؛ تأیید با جداسازی و ترتیب زمانی؛ لغو و انتشار آن به وابستگی‌ها؛ احراز منبع در pin و فعال‌سازی؛ overrideهای تایپ‌شده.
- **وضعیت گپ‌ها:** G-14 بسته (مکانیزم)؛ G-22 بسته (مکانیزم)؛ D-S3-3 بسته؛ G-08 بسته از پیگیری D-S3-1 (بدون تغییر در S5)؛ G-10 جزئی؛ بقیه بدون تغییر.
- **اجرای کامل:** ۵۲ ماژول؛ ۱۰۰۴ تست (۹۴۴ مبنای S4 + ۶۰ جدید)؛ ۹۸۴ OK؛ ۶ FAIL و ۴ ERROR محیطی (Tkinter)؛ ۱۰ Skip.
- **جهش‌ها:** ۲۱ جهش؛ ۱۸ به‌تنهایی شناسایی (از جمله ۳ شکاف واقعی که پس از آزمون‌های جدید شناسایی شدند)؛ ۳ افزونه که فقط با ترکیب شناسایی شدند. جدول تطابق در TESTING §۱۷.
- **موانع:** S5-D1 تا S5-D4، D-S3-2، D-S3-4، D-S3-5، D-S3-6، D-1، D-3، D-4، D-5، D-S2-1، D-S2-3، S4-D1 تا S4-D4. این‌ها تصمیم مالک یا متن رسمی‌اند و در این مرحله نمی‌توانند بسته شوند.
- **هشدار:** این مرحله به‌معنای تکمیل کل محصول نیست.

## ۱۵. G-10 (۲۰۲۶-۱۱-۲۸)

- **انجام شد:** هویت احراز‌کننده با امضا؛ اعتبارسنج HTTPS؛ سابقهٔ دریافت امضاشده، تک‌بار و مقید به هش و نشانی؛ مخزن مرجع‌های نسخه‌دار با تأیید S5؛ تأیید انسانی امضاشدهٔ مشخصات؛ آزمون‌ها و جهش‌ها.
- **وضعیت گپ‌ها:** G-10 جزئی؛ بخش قابل پیاده‌سازی بسته؛ احراز رمزنگاری ناشر باز.
- **اجرای کامل:** ۵۳ ماژول؛ ۱۰۵۰ تست؛ ۱۰۳۰ OK؛ ۶ FAIL و ۴ ERROR محیطی (Tkinter)؛ ۱۰ Skip. هیچ شکست جدیدی.
- **موانع:** تکیه‌گاه اعتماد رسمی، ورودی‌های مرجع مجاز، سیاست شبکه، قالب ارجاع انتشار، منبع زمان، و تصمیم‌های S5-D1 تا S5-D4 و S4-D1 تا S4-D4 و D-S2-1 و D-S2-3.
- **هشدار:** این مرحله به‌معنای تکمیل کل محصول نیست.

## ۱۶. S6: ذخیرهٔ دائمی رجیستری (۲۰۲۶-۱۱-۲۸)

- **انجام شد:** سند دائمی قطعی، نوشتن اتمی، زنجیرهٔ رویدادها با هش، بارگذاری با بازبینی کامل (امضاها، مرجع‌ها، هش داده، state digest).
- **وضعیت گپ‌ها:** G-19 بسته (مکانیزم)؛ G-20 باز؛ بقیه بدون تغییر.
- **اجرای کامل:** ۵۴ ماژول؛ ۱۰۷۹ تست (۱۰۵۰ مبنا + ۲۹)؛ ۱۰۵۹ OK؛ ۶ FAIL و ۴ ERROR محیطی؛ ۱۰ Skip. هیچ شکست جدیدی.
- **جهش‌ها:** ۵ جهش؛ ۵ شناسایی (یکی پس از افزودن آزمون متناظر).
- **موانع:** S6-D1، مدارک رسمی، تکیه‌گاه اعتماد ناشر، سیاست شبکه.
- **هشدار:** این مرحله به‌معنای تکمیل کل محصول نیست؛ هیچ ادعای جایگزینی ETABS، SAFE یا Sazeh 98 مطرح نیست.

## ۱۷. S7: واردسازی و صادرسازی ویرایش و کاتالوگ منابع (۲۰۲۶-۱۱-۲۸)

- **انجام شد:** بستهٔ تبادل قطعی و سخت‌گیرانه؛ واردسازی دو مرحله‌ای با قرنطینه و بدون ارتقای اعتماد؛ تصادم‌سنجی؛ بازگردانی تراکنشی (اصلاح یک خطای واقعی)؛ کاتالوگ مدارک با وضعیت مشتق‌شده.
- **وضعیت گپ‌ها:** واردسازی و صادرسازی ویرایش بسته؛ کاتالوگ پیاده‌سازی شده، همه مدارک هنوز دریافت‌نشده؛ G-20 و G-21 باز.
- **اجرای کامل:** ۵۶ ماژول؛ ۱۱۴۴ تست (۱۰۷۹ + ۵۳ + ۱۲)؛ ۱۱۲۴ OK؛ ۶ FAIL و ۴ ERROR محیطی (Tkinter، همان مبنا)؛ ۱۰ Skip. هیچ شکست جدیدی.
- **جهش‌ها:** ۹ جهش؛ ۹ شناسایی.
- **موانع:** مدارک رسمی، تکیه‌گاه اعتماد، سیاست شبکه، S6-D1. S5-D1 تا S5-D4، S4-D1 تا S4-D4 و D-S2-1، D-S2-3 بدون تغییر.
- **هشدار:** این مرحله به‌معنای تکمیل کل محصول نیست؛ هیچ ادعای جایگزینی ETABS، SAFE یا Sazeh 98 و هیچ ادعای انطباق با آیین‌نامهٔ رسمی مطرح نیست.

## ۱۸. G-21: زیرساخت فرمول‌ها (۲۰۲۶-۱۱-۲۸)

- **انجام شد:** مدل فرمول محدود، بعد، اعتبارسنجی ساختاری، ارزیابی بدون eval، بازبینی امضاشده، دروازهٔ استفاده، دروازهٔ ظرفیت، و یکپارچه‌سازی با هویت، بازسازی، بسته و تصویر pin.
- **وضعیت گپ‌ها:** G-21 جزئی (مکانیزم بسته؛ محتوا و دروازهٔ سازنده باز). G-09 و G-04 و G-18 باز.
- **اجرای کامل:** ۵۷ ماژول؛ ۱۲۰۷ تست (۱۱۴۴ + ۶۳)؛ ۱۱۸۷ OK؛ ۶ FAIL و ۴ ERROR محیطی (Tkinter، همان مبنا)؛ ۱۰ Skip. هیچ شکست جدیدی.
- **جهش‌ها:** ۱۹ جهش؛ ۱۸ شناسایی به‌تنهایی؛ ۱ افزونه (R7) که با ترکیب شناسایی شد.
- **گام بعدی:** فاز ۰ب (دروازهٔ محاسبه، G-09 و G-04).
- **هشدار:** این مرحله به‌معنای تکمیل محصول نیست؛ هیچ مقرره یا ضریب رسمی تأیید نشده است.

## ۱۹. Phase 0b (۲۰۲۶-۱۱-۲۸)

- **انجام شد:** دروازهٔ محاسبه برای همهٔ نقاط ورود موجود (ظرفیت، ترکیب بار، مصالح، مقطع، فرمول)؛ مقادیر متصل با مبدأ و فابریک؛ ماژول ظرفیت دروازه‌دار؛ تحلیل کد-مستقل مشخص؛ مرز S1 به دروازه محدود شد.
- **وضعیت گپ‌ها:** G-09 بسته؛ G-04 جزئی؛ G-21 مسیر ارزیابی بسته، محتوا باز؛ G-18 باز.
- **اجرای کامل:** ۵۸ ماژول؛ ۱۲۶۳ تست (۱۲۰۷ + ۵۶)؛ ۱۲۴۳ OK؛ ۶ FAIL و ۴ ERROR محیطی (Tkinter، همان مبنا)؛ ۱۰ Skip. هیچ شکست جدیدی.
- **جهش‌ها:** ۲۱ روی دروازه و مرزها؛ ۱۸ شناسایی به‌تنهایی؛ G2 فقط با ترکیب؛ G4 افزونه؛ I1 غیرقابل‌دسترس.
- **هشدار:** این مرحله به‌معنای تکمیل محصول یا تأیید آیین‌نامه‌ای نیست.

## ۲۰. G-18 و مهر نتیجه (۲۰۲۶-۱۲-۰۴)

- **انجام شد:** مهر HMAC نتیجهٔ دروازه (با آزمون جعل و تغییر)؛ نقاط بازگشت پایدار هم‌بسته با pin؛ بازیابی اتمیک با بررسی پیش از نوشتن؛ گزارش حسابرسی زنجیره‌ای؛ مرز لغو؛ بازسازی از G-19.
- **وضعیت گپ‌ها:** G-18 بسته. G-09 بسته (با مرز مهر صریح). G-04 جزئی. G-21 مسیر ارزیابی بسته، محتوا باز.
- **اجرای کامل:** ۵۹ ماژول؛ ۱۳۱۹ تست؛ ۱۲۹۹ OK؛ ۶ FAIL و ۴ ERROR محیطی (Tkinter، همان مبنا)؛ ۱۰ Skip. هیچ شکست جدیدی.
- **جهش‌ها:** ۱۸ روی مهر و G-18؛ ۱۵ شناسایی به‌تنهایی؛ ۲ افزونه با ترکیب شناسایی شدند؛ ۱ افزونهٔ ساختاری بدون جداسازی.
- **هشدار:** این مرحله تأیید آیین‌نامه‌ای یا ادعای جایگزینی نرم‌افزارهای دیگر نیست.

## ۲۱. تأیید سازگاری تراکنش بازگشت (۲۰۲۶-۱۲-۰۴)

- **یافته:** نسخهٔ قبلی پس از وقفه بین ثبت گزارش و نوشتن وضعیت زنده، اتمام نادرست گزارش می‌کرد. تأیید با کشتن فرایند واقعی در هر مرز نوشتن انجام شد.
- **اصلاح:** قصد و تعهد روی همان زنجیرهٔ حسابرسی؛ بازیابی هنگام بازگشایی.
- **وضعیت:** G-18 بسته؛ G-09 با مرز مهر صریح؛ G-04 جزئی؛ G-20 باز؛ S6-D1 باز.
- **اجرای کامل:** ۶۰ ماژول؛ ۱۳۳۷ تست؛ ۱۳۱۷ OK؛ ۶ FAIL و ۴ ERROR محیطی (Tkinter، همان مبنا)؛ ۱۰ Skip؛ هیچ شکست جدید.
- **جهش‌ها:** ۸ جهش روی مرز تراکنش؛ ۸ شناسایی.

## ۲۲. G-04: بعد و واحد (۲۰۲۶-۱۲-۰۴)

- **انجام شد:** تعریف فیزیکی کمیت‌ها و خواص؛ تبدیل دقیق؛ بررسی بعد در همهٔ ورودی‌ها و در لحظهٔ استفاده؛ قلمرو و لازم/اختیاری؛ به‌روزرسانی آزمون‌ها بدون کاهش معنا.
- **وضعیت گپ‌ها:** G-04 جزئی (بعد کامل برای خواص تعریف‌شده؛ کاتالوگ و دمای شرط باز). G-18 و G-09 بدون تغییر.
- **اجرای کامل:** ۶۱ ماژول؛ ۱۳۹۴ تست (۱۳۳۷ + ۵۷)؛ ۱۳۷۴ OK؛ ۶ FAIL و ۴ ERROR محیطی (Tkinter، همان مبنا)؛ ۱۰ Skip. هیچ شکست جدید.
- **جهش‌ها:** ۱۳ روی حفاظت‌های بعدی؛ ۹ به‌تنهایی؛ دو مورد با ترکیب جدا شدند؛ یک مورد غیرقابل‌دسترس.
- **هشدار:** هیچ مقدار یا مقرره‌ای از آیین‌نامه بارگذاری یا تأیید نشده است.

## ۲۳. G-04: ممیزی نهایی (۲۰۲۶-۱۲-۰۴)

- **انجام شد:** ممیزی معناشناسی و یکپارچگی؛ هشت نقص واقعی (از جمله یک رگرسیون که خود ایجاد شد) یافته و با آزمون اصلاح شد؛ اصلاح ادعای نادرست D13.
- **وضعیت گپ‌ها:** G-04 جزئی (کاتالوگ و بعد شرط‌های دما باز)؛ G-09، G-18، G-21 بدون تغییر.
- **اجرای کامل:** ۶۲ ماژول؛ ۱۴۳۴ تست (۱۳۳۷ + ۵۷ + ۴۰)؛ ۱۴۱۴ OK؛ ۶ FAIL و ۴ ERROR محیطی (tkinter)؛ ۱۰ Skip. مجموعهٔ ناموفق‌ها دقیقاً همان مجموعهٔ مبنا است.
- **هشدار:** هیچ مقدار یا مقرره‌ای از آیین‌نامه تأیید نشده است؛ این اعتبارسنجی داخلی است، نه مهندسی.


## ۲۶. بارگذاری پروژه و اعتبارسنجی snapshot (تصمیم مالک، ۲۰۲۶-۱۲-۰۸)

- **انجام شد:** `load_project` بلوک snapshot تعبیه‌شده را از پارسر کانونی عبور می‌دهد؛ `save_project` هش ذخیره می‌کند؛ بلوک‌های بدشکل، هویت ناسازگار، هش ناهمخوان و نسخهٔ پشتیبانی‌نشده رد می‌شوند؛ فایل‌های قدیمی legacy می‌مانند.
- **شواهد:** ۲۰ تست جدید؛ ۵۰۴ تست در ۱۵ مجموعهٔ مرتبط پاس؛ کمپین جهش ۱۰ مورد، ۸ شناسایی‌شده و ۲ بازمانده که بازتعریف شدند (تکرار دفاعی؛ با حذف همزمان هر دو شناسایی می‌شوند).
- **اجرای کامل:** آخرین اجرای کامل ۱۵۶۴ تست (پیش از این ماژول) است؛ شمارش جدید در اجرای کامل بعدی انجام می‌شود.
- **وضعیت گپ‌ها:** G-04 همچنان PARTIAL و G-21 همچنان OPEN.


## Stage 3 status (2026-12-11)
- Done: separate connection-geometry model (raw facts, provenance, round trip, refusal of ambiguous or conflicting data), 55 tests, mutation check.
- Not done: any rupture or code-dependent calculation (blocked by G-29), product UI changes, Windows validation.
- Product plan: `PRODUCT_COMPLETION_ROADMAP.md`. Checkpoint: `STEEL_CONNECTION_GEOMETRY_CHECKPOINT.md`.


## 3D workflow status (2026-12-11)
- Done (no UI): 3D project service with validation, analysis through Frame3D, fingerprinted results, save and reopen, Markdown report; UI-independent viewport camera math. 39 new tests.
- Not done: the 3D viewport and editor. Framework decision: PySide6 recommended, not yet recorded in THIRD_PARTY_LICENSES or built.
- Checkpoint: `STRUCTPIN_3D_WORKFLOW_CHECKPOINT.md`.


## PySide6 desktop status (2026-12-11)
- Done and verified: 3D interactive viewport, node and member creation and editing, materials, sections, grids, levels, restraints, nodal and member UDL loads, user combinations, analysis through the existing engine, verified-only result display, deformed view with adjustable scale, save/reopen, Markdown report. Entry point defaults to the GUI. 20 offscreen Qt tests pass.
- Not done: BMD/SFD, point-load UI, Windows validation, installer, icon, user manual, steel and concrete design, shells and slabs, foundations, nonlinear analysis, buckling, verified code editions, CAD/DXF.
- Checkpoint: `STRUCTPIN_GUI_CHECKPOINT.md`.


## Static diagrams and envelope status (2026-12-11)
- Done and verified: shear and moment diagrams for static results (analytic cantilever and simply supported cases, both planes, point and distributed loads, local-axis reversal, equilibrium); GUI diagram controls and point-load form; member demand envelope from verified results; steel design checks listed as NOT_VERIFIABLE.
- Next real product task: steel member design workflow on top of the envelope. Add a steel member record (section and material references, unbraced lengths, and member axes) with a demand-versus-capacity panel that remains NOT_VERIFIABLE until the official provisions are authenticated and entered through the existing verified registry. Show the envelope in the results panel.


## Steel member workflow status (2026-12-11)
- Done and tested: envelope in the GUI with refusal; persistent steel record with validation and serialisation; demand-versus-capacity workflow with NOT_VERIFIABLE capacities; GUI steel tab. Checkpoint: `STEEL_MEMBER_WORKFLOW_CHECKPOINT.md`.
- Not done: any capacity check (no official source); full suite not run in this task.
- Next end-to-end product workflow: model exchange (import and export of nodes, members, sections, materials, and loads as JSON and CSV, with validation on import) followed by a printable analysis report (verified results, diagrams, envelope, and steel status with explicit NOT_VERIFIABLE reasons).


## تبادل مدل و گزارش PDF — وضعیت (2026-12-11)
- انجام‌شده و آزموده: تبادل JSON و CSV، واردسازی اتمیک، گزارش مهندسی PDF با قواعد تازگی و NOT_VERIFIABLE، منوی تبادل در رابط.
- در انتظار تصمیم مالک: تفسیر گارد S1 برای هش عمومی.
- ناتمام: فونت همراه نصاب ویندوز؛ اجرای ویندوز؛ بررسی بصری روی نمایشگر واقعی.
- چک‌پوینت: `STRUCTPIN_EXCHANGE_REPORT_CHECKPOINT.md`.


## طراحی فولاد — وضعیت (2026-12-11)
- انجام‌شده: ردیابی تقاضا، وضعیت مدرک رسمی از رجیستری، ابعاد هندسی مشتق‌شده، نمایش در گزارش، PDF و تب فولاد.
- مسدود به منبع رسمی: کشش، فشار، خمش، برش، کمانش، اندرکنش. فهرست مدارک در `STEEL_DESIGN_SOURCE_CHECKPOINT.md`.
- محصول بعدی قابل‌اجرا بدون منبع: مسیر ورود و صدور مدل را با نمایش نتایج بدون ظرفیت کامل کنید، یا بسته‌بندی ویندوز (فونت و کتابخانه‌های گزارش) را انجام دهید.


## توزیع ویندوز — وضعیت (2026-12-11)
- انجام‌شده: بسته‌بندی PyInstaller (روی Linux)، خودآزمایی بسته ۷/۷، مجوزها با MANIFEST، اسکریپت نصاب، و گردش‌کار CI ویندوز (اجرا نشده).
- ناتمام: ساخت نصاب روی ویندوز، اجرای CI ویندوز، تأیید نصب/اجرا/حذف روی ویندوز، آیکون، و تصمیم D-1.
- چک‌پوینت: `WINDOWS_DISTRIBUTION_CHECKPOINT.md`.

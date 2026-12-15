# KNOWN_LIMITATIONS

این فایل محدودیت‌های **تأییدشده** پیاده‌سازی را ثبت می‌کند. هر ادعایی که مرجع مستقل ندارد، به‌صورت «اعتبارسنجی نشده» آمده است.

## Frame3D — End Release (تقلیل جرم Guyan)
- تقلیل جرم برای عضوهای آزادسازی‌شده تقریب است: اینرسی دورانی DOFهای آزادشده حذف می‌شود و نگاشت از تقلیل استاتیکی سختی گرفته شده است. خطا به‌صورت کمی فقط در مرجع‌های تحلیلی زیر اندازه‌گیری شده است:
  - تیر گیردار–مفصلی و تیر ساده (آزادسازی تکی؛ اثر آزادسازی در این حالت ناچیز است)،
  - دو دهانهٔ ساده با مفصل میانی در صفحهٔ XY و XZ (اثر واقعی مفصل).
  خطای نسبی اندازه‌گیری‌شده در این مراجع کمتر از ۱e-۳ بوده است (در مرجع دو دهانه با n=12 حدود ۱e-۴).
- برای قاب‌های سه‌بعدی کلی با مفصل کروی (تریپود) مرجع تحلیلی وجود ندارد. اعتبارسنجی آن فقط شامل همگرایی المان‌بندی، کرانهٔ ترتیب فرکانس‌ها، حفظ جرم انتقالی کل و تعامد مودها است. **تطابق کمی با جواب دقیق اعلام نمی‌شود.**
- اینرسی دورانی ناشی از مفصل و جفت‌شدگی دینامیکی وابسته به ω (تقلیل دینامیکی) پیاده‌سازی نشده است.
- ~~تحلیل تاریخچهٔ زمانی هنوز آزادسازی را رد می‌کند.~~
  - **[اصلاح ۲۰۲۶-۱۱-۲۸]** تحلیل تاریخچهٔ زمانی آزادسازی را فقط با `allow_releases=True` می‌پذیرد (تقلیل Guyan؛ محدودیت‌ها در بخش «Time-history with End Release»).
- تحلیل مودال، طیفی و تاریخچهٔ زمانی آزادسازی را فقط با `allow_releases=True` می‌پذیرند؛ پیش‌فرض (`False`) رد است.

## Frame3D — تحلیل طیفی
- ترکیب SRSS و CQC برای مودهای نزدیک (فرکانس‌های مضاعف یا تقریباً مضاعف) رفتار متفاوتی دارند. در تریپود مفصلی، جفت مود تقریباً مضاعف ~۲۶ rad/s، نسبت CQC/SRSS حدود ۱٫۲ است. این تفاوت مورد انتظار CQC است، ولی برای این نوع ساختار مرجع آیین‌نامه‌ای وجود ندارد.
- پاسخ تک‌مودی در فرکانس مضاعف به پایهٔ بردار مودها وابسته است؛ برای این حالت پاسخ طیفی معتبر محسوب نمی‌شود.
- ترکیب‌های آیین‌نامه‌ای (۱۰۰/۳۰، ۱۰۰/۴۰/۴۰) و ضرایب کد پیاده‌سازی نشده‌اند.

## Frame3D — تحلیل تاریخچهٔ زمانی و نیروهای مقطع
- خطی؛ بدون P-Delta و اثر تنش اولیه.
- تحریک پایهٔ یکنواخت؛ حرکت تفاضلی تکیه‌گاه‌ها پشتیبانی نمی‌شود.
- ~~End Release رد می‌شود؛ بارهای استاتیکی درون مدل تاریخچهٔ زمانی مجاز نیستند.~~
  - **[اصلاح ۲۰۲۶-۱۱-۲۸]** End Release فقط با `allow_releases=True` پذیرفته می‌شود؛ بارهای استاتیکی درون مدل تاریخچهٔ زمانی همچنان مجاز نیستند.
- بازسازی نیروهای مقطع (`frame3d_section_forces`): برش به مرجع مودی ۱۲ مودی وابسته است و خطای کوتاه‌سازی حدود ۵٪ دارد؛ این عدد نتیجهٔ اعتبارسنجی روی آن مرجع است، نه تضمین دقت خروجی. اینرسی دورانی مقطع در معادلهٔ لنگر نادیده گرفته شده است.

## Frame2D
- فقط دو بعدی (x, y, rz)، بدون تقسیم بار به‌صورت انتگرال دقیق برای بارهای غیر یکنواخت.
- حل متراکم با مقیاس‌بندی محدود؛ برای مدل‌های بزرگ مناسب نیست.
  - **[افزوده ۲۰۲۶-۱۱-۲۸]** مقیاس‌بندی‌های تست‌شده در `linalg.py` (`_scale_exact`، `_unscale_solution`، `_check_finite`) فقط روی موارد گروه D در `test_linalg_robustness.py` تأیید شده‌اند؛ پوشش عمومی ادعا نمی‌شود.

## کلی
- اجرای تست‌های رابط کاربری (tkinter) در محیط sandbox ممکن نیست؛ این تست‌ها در خط مبنا به‌عنوان خطای محیطی ثبت شده‌اند و باید روی ویندوز اجرا شوند.
  - **[اصلاح ۲۰۲۶-۱۱-۲۸]** در اجرای sandbox: ۱۴۱ تعریف تست در ۴ ماژول UI به‌دلیل `import tkinter` اجرا نشدند (۱۰۴ دستهٔ A، ۳۷ دستهٔ B نیازمند نمایشگر). ۶ FAIL و ۳ Skip محیطی‌اند. جزئیات در `TESTING.md` بخش ۹.
- هیچ مرجع مهندسی آیین‌نامه‌ای (مبحث ۶، استاندارد ۲۸۰۰) در کد پیاده‌سازی نشده و هیچ بند آیین‌نامه‌ای از حافظهٔ مدل نقل نشده است.

## Time-history analysis with End Release (`allow_releases=True`)
- Guyan mass reduction is a static-condensation approximation for the transient problem. Its error grows with frequency (the released rotation's dynamic coupling is ω-dependent); it is verified only for low-frequency base excitation (half-second pulse) on the two-span hinged model. No general accuracy claim is made.
- Verified response (XY, dt = 0.001): displacement relative error 6e-5 and velocity 7e-5 against the modal reference; acceleration 4.6e-3 (threshold 1e-2).
- Base reaction: maximum relative deviation **2.4 %** from the analytic base shear over the sampled record (threshold 5 %). This deviation is a limitation of the reference (12-mode truncation; shear is more sensitive to high modes than displacement) and is not claimed as a solver accuracy. It is largest near the pulse peak.
- Temporal convergence floor: displacement/velocity errors stop decreasing at about dt = 0.001 (reference and spatial discretization dominate).
- DOFs without stiffness and mass (e.g. the shared rotation at a node where all members are released) are excluded from the equations and reported as zero. Zero means "no equation", not a physical response.
- **Section forces inside released members are not supported** (`ModelError`): Hermite recovery is inconsistent with released end rotations. Section forces are available only for members without releases.
- `section_positions` with releases is rejected.
- اعتبارسنجی پاسخ گذرای با آزادسازی **فقط در صفحهٔ XY** و فقط برای مدل دو دهانهٔ مفصل‌دار انجام شده است؛ هیچ مرجع گذرای سه‌بعدی با آزادسازی (مثلاً تریپود) وجود ندارد.
- Spectral response with releases is supported only through the modal path (see the spectral entries above).

## Frame3D — linear solver
- Dense path (default, `solver="dense"`): O(n³) pure Python; practical up to a few hundred to about one thousand DOF.
- Sparse path (`solver="sparse"`): static linear analysis (6600 DOF in about 18 s in the sandbox) and modal analysis with a finite `n_modes` (subspace iteration with Rayleigh–Ritz, 3456 DOF in about 36 s in the sandbox). Pure-Python skyline Cholesky with RCM ordering; no SciPy.
- Sparse modal analysis does not compute all modes (`n_modes=None` raises `ValueError`); the convergence rate depends on the spectral gap (block size p = 2m+8 is a heuristic). Sign convention of mode shapes differs from the dense path; comparisons are sign-independent.
- Spectrum, time-history and P-Delta analysis support `solver="sparse"` (verified against dense on several models; P-Delta also against the exact beam-column formula). Timing and memory of sparse P-Delta on large models have not been measured.
- Spectral responses in repeated or near-repeated frequencies depend on the eigen-subspace basis (both paths); parity is claimed only where the frequency gap is verified.
- ~~The sparse path has no third-party dependency (no SciPy); a sparse eigen-solver for modal analysis is not implemented.~~
  - **[اصلاح ۲۰۲۶-۱۱-۲۸]** مودال پراکنده با زیرفضای Rayleigh–Ritz در `fem/frame3d_modal.py` (خط‌های ۲۷۷ تا ۳۰۲) پیاده شده است و به `n_modes` متناهی نیاز دارد. کتابخانهٔ مقدار ویژهٔ پراکندهٔ عمومی (مثل ARPACK) استفاده نمی‌شود.
- Benchmark times are sandbox measurements only; owner-machine performance has not been measured.

## Frame3D — modal analysis with sparse solver (`solver="sparse"`)
- Requires a finite `n_modes`; full-spectrum modal analysis is available only through the dense path (`n_modes=None` or `solver="dense"`), which is limited to a few hundred DOF.
- Subspace iteration with Rayleigh–Ritz: convergence depends on the spectral gap; the block size p = min(n, max(2m+8, m+4)) is a heuristic. Non-convergence raises an error and no approximate result is returned.
- Mode signs follow the largest-component-positive rule and differ from the dense path; comparisons must be sign-independent. Degenerate groups are compared by subspace projection, since their eigenvectors are basis-dependent.
- ~~Spectrum, time-history and P-Delta analyses still use dense solvers and are not connected to the sparse modal path.~~
  - **[اصلاح ۲۰۲۶-۱۱-۲۸]** `frame3d_spectrum.py` (خط ۱۷۳) و `frame3d_time_history.py` (خط ۵۰۸ برای میرایی Rayleigh) با `solver="sparse"` مودال پراکنده را فراخوانی می‌کنند. P-Delta با `_second_order_sparse` (`frame3d_pdelta.py` خط ۹۲ و ۱۳۹) مماس پراکنده را حل می‌کند و به مودال متصل نیست. این ادعا قبلاً نادرست بود.
- Benchmark times are sandbox measurements only.

## Frame3D — sparse time-history
- Sparse path factors the effective matrix once; the modal Rayleigh setup inside it also uses the sparse modal solver (`n_modes` = 12).
- The sparse time-history path inherits the limitations of the dense path (Guyan approximation for releases, no P-Delta, no interior section forces for released members, planar XY-only transient oracle with releases).
- Parity with dense is verified to about 1e-13 on the tested models; no claim is made for models outside those tested (in particular for very large models, where only timing was not measured).

## Frame3D — sparse P-Delta
- Each iteration rebuilds and refactors the tangent `K_e + K_g(N)`; no stale factorisation is reused. The sparse path does not change the P-Delta model assumptions below.
- P-Delta assumptions (unchanged): axial force constant per member (mean of the two ends); torsional effects in the geometric stiffness are not included; no material nonlinearity and no large-displacement kinematics.
- Accuracy is verified for the pinned–pinned beam-column with midspan lateral load (relative error below 2e-4 for P/P_cr up to 0.8). No general accuracy claim is made for other configurations.
- A pinned column with an interior hinge and no lateral restraint at the hinge is a mechanism and is reported as such.

## P-Delta — audit findings (3D)
- Axial force per member is taken as the mean of the two end values (constant along the member). This is exact when no axial distributed load acts on the member; members with axial distributed loads are not validated and may have error that is not quantified here.
- Near the critical load the fixed-point iteration converges slowly. With the default `max_iter=100` a near-critical case can raise `SecondOrderConvergenceError` instead of instability. Larger budgets are needed for critical searches.
- Dense and sparse classify singularity near the critical load differently (`SpaceMechanismError` vs `SecondOrderInstabilityError`). Both raise; this is documented and not unified.
- Multi-storey frames under combined gravity and lateral loads, and three-dimensional asymmetric loading beyond the two-plane column, have no independent closed-form reference in this audit; no accuracy claim is made.

## Frame3D — subsystem interactions (audit)
- Static loads (nodal, member UDL, member point, thermal) are not part of spectral or modal analysis; they are excluded from the dynamic response by design. This is verified (exact invariance), but it means that a spectral analysis does not include the static state.
- Time-history analysis rejects models with any static load, including loads combined with `allow_releases=True`.
- Section-force recovery rejects members with releases; section forces inside released members are not available.
- Second-order (P-Delta) analysis takes the axial force of a member as the mean of its end values. Axial distributed loads or axial point loads on a member make the axial force vary along the member; that case is not validated and its error is not quantified.
- Near the critical load the dense path reports a singular tangent as a mechanism error and the sparse path as a second-order instability. Both raise; the classification difference is documented.
- Member point-load displacements are not directly verifiable from nodal outputs at mid-member; checks use support reactions.

## Design codes (architecture phase)
- No design-code provisions are implemented. Steel, concrete, connection, and foundation design are not available.
- Edition status of مبحث دهم، مبحث ششم و استاندارد ۲۸۰۰ is not verified; no clause or value is taken from memory.
- Section and material data lack the properties needed for design (Z, S, r, flange/web dimensions, Cw, Fy, Fu).
  - **[اصلاح ۲۰۲۶-۱۱-۲۸]** ساختار `design/steel` وجود دارد (`SteelGrade`، `SectionRecord`) ولی هیچ مقدار واقعی در آن نیست؛ هر مقدار تا تأیید مالک `NotVerified` است.

## Code sources (verification status)
- No Iranian code edition is Verified. Claimed editions (مبحث دهم ۱۴۰۱، مبحث ششم ۱۳۹۸) were not confirmed by any source found; literature cites other years.
- Standard 2800 edition 4 (ض-۲۵۳، ۱۳۹۳) is a strong lead from several papers; official notification not found.
- Official publication portals were not reachable; text licensing terms are unverified.

## Code-management core (status)
- The registry is in memory. Persistence to disk, import/export of editions, and the update monitor (detection of new official issues) are not implemented.
- No edition is Verified. Activation is possible in the software only after an official source with a file hash and parameter values are entered and verified by the owner. Test data cannot be activated or verified.
- Verification of a parameter set happens at the edition level; parameters inherit the edition status and are reset together on any data change.
- Steel design capacity modules are contracts only; each raises NotVerified until a verified edition supplies its clauses.
  - **[افزوده ۲۰۲۶-۱۱-۲۸]** شکاف‌های اتصال مقادیر به ویرایش (G-04، G-05) و رجیستری فرمول (G-21) پیش از پیاده‌سازی هر ضابطه باید بسته شوند.

## سامانهٔ آیین‌نامه: محدودیت‌های اجرایی (ممیزی ۲۰۲۶-۱۱-۲۸)

- **بدون مصرف‌کنندهٔ تولیدی:** هیچ ماژول `fem/`، `services/` یا `ui/` از `codes/` یا `design/` استفاده نمی‌کند. هیچ کدام از کنترل‌های pin، گیت فعال‌سازی یا snapshot در مسیر محاسبه اعمال نمی‌شوند (G-09).
- **تاریخ مبنا اعمال نمی‌شود:** `ProjectCodePolicy.date_basis` ذخیره می‌شود ولی بررسی نمی‌شود؛ `effective_on` فقط در آزمون فراخوانی می‌شود (G-06، G-07).
- **Snapshot ناقص:** نسخهٔ موتور از فراخواننده گرفته می‌شود (G-01)، تاریخ مبنا ثبت نمی‌شود (G-02)، و نتیجه‌ای حامل snapshot نیست (G-03).
- **هش داده فقط پارامترها را می‌پوشاند:** `data_sha256` تاریخ‌ها، منبع و نوع ویرایش را شامل نمی‌شود؛ تغییر تاریخ اجرا هش را تغییر نمی‌دهد (G-11).
- **منشأ منبع تأیید نمی‌شود:** `file_sha256` اعلامی است و با فایل ذخیره‌شده مقایسه نمی‌شود؛ `authority_kind` رشتهٔ آزاد است (G-10).
- **تأیید یک‌جا و بدون هویت بند:** `verify()` همهٔ پارامترها را یک‌جا Verified می‌کند؛ `verified_by` در سطح پارامتر وجود ندارد (G-08).
- **تأیید بدون تأیید صریح:** `ProjectCodePolicy.pin(user_confirmed=True)` پیش‌فرض تأیید دارد (G-14).
- **تاریخ‌ها اعتبارسنجی نمی‌شوند:** ترتیب انتشار، ابلاغ و اجرا در `add_edition` بررسی نمی‌شود (G-15).
- **انتقال حالت تأیید بدون جدول مجاز:** `_refresh_data_hash` مستقیم به `PENDING` می‌برد (G-16).
- **هم‌زیستی و دوره‌های انتقالی:** `coexists_with` ذخیره می‌شود اما خوانده نمی‌شود (G-13).
- **مجموعهٔ اصلاحیه‌ها ترکیب نمی‌شود:** فقط `parent_id` ثبت می‌شود (G-17).
- **بدون ذخیره‌سازی و پایش:** رجیستری در حافظه است؛ هیچ پایش منابع رسمی یا وضعیت `candidate` وجود ندارد (G-19، G-20).
- **ضرایب و واحدها بدون کنترل نوع:** `overrides` بدون نوع است و `unit` رشتهٔ آزاد است (G-22، G-23).
- **رابط کاربری و ذخیرهٔ پروژه فقط دوبعدی‌اند:** نتایج سه‌بعدی و snapshot در UI نمایش داده نمی‌شوند؛ `project_io` مدل `StructuralModel` را ذخیره می‌کند (G-26).
- **هیچ ضابطه‌ای پیاده نشده است:** تمام شکاف‌های دامنهٔ آیین‌نامه (بار، ترکیب، زلزله، فولاد، بتن، اتصال، دال، پوسته، پی، ژئوتکنیک، جزئیات، نقشه، گزارش) در `ENGINEERING_CODE_MATRIX.md` و G-27 ثبت شده‌اند.

## S1: هویت موتور و provenance (۲۰۲۶-۱۱-۲۸)

- **بسته‌بندی‌شده (frozen):** هویت موتور در نسخهٔ PyInstaller تعیین نمی‌شود و `EngineIdentityError` می‌دهد (تصمیم D-1).
- **مسیر قدیمی snapshot:** `ProjectCodePolicy.snapshot(engine_version=...)` هنوز مقدار فراخواننده را می‌پذیرد؛ این مقدار فقط با `caller-declared` برچسب می‌خورد و هرگز هویت معتبر نیست (تصمیم D-3).
- **digest امضا نمی‌شود:** تغییر تصادفی یا بدون نسخه‌بندی تشخیص داده می‌شود؛ بازنویسی همزمان رکورد و digest تشخیص داده نمی‌شود (تصمیم D-2).
- **هیچ نتیجهٔ تولیدی provenance ندارد:** `wrap_result` فقط در آزمون‌ها به کار رفته است؛ محاسبه، گزارش و UI به آن وصل نیستند.
- **تاریخ مبنا اعمال نمی‌شود:** `in_force_on_basis` ثبت می‌شود اما `pin()` هنوز ویرایش خارج از اجرا را رد نمی‌کند (G-06).
- **تاریخ تصویب ثبت نمی‌شود:** متادیتای ویرایش تاریخ تصویب جداگانه ندارد؛ ثبت تأیید در رویداد رجیستری است.
- **هم‌زیستی و قاعدهٔ اصلاحیه‌ها:** بازهٔ اثر اصلاحیه‌ها ثبت می‌شود، ولی تعارض یا ترتیب اعمال آن‌ها بدون قاعدهٔ رسمی بررسی نمی‌شود (G-13، G-17).
- **نسخهٔ موتور در چند جا تکرار شده:** `__version__`، `UI_PACKAGE_VERSION` و `MyAppVersion` در installer؛ همگامی آن‌ها با آزمون بررسی می‌شود، نه با تولید خودکار (D-4).

## S2: هویت ویرایش و قواعد تاریخ (۲۰۲۶-۱۱-۲۸)

- **تاریخ شمسی:** ثبت تاریخ فقط به‌صورت میلادی ISO است. اسناد رسمی ایران معمولاً شمسی‌اند؛ تبدیل و نگهداری تاریخ متنی رسمی هنوز تعریف نشده است (D-S2-2).
- **ترتیب زمانی حقوقی:** انتشار/ابلاغ/اجرا فقط گزارش می‌شوند و در ثبت رد نمی‌شوند؛ رد در snapshot همچنان از S1 باقی است (D-S2-1).
- **اصلاحیه‌ها:** هم‌پوشانی، زنجیرهٔ اصلاحیه و فایل‌های تکراری گزارش می‌شوند؛ هیچ تقدم یا هم‌زیستی استنباط نمی‌شود. ترکیب مجموعهٔ اصلاحیه‌ها (`resolve_amendment_set`) هنوز پیاده نشده است (G-17، D-S2-3).
- **تشخیص تکراری:** فقط بر اساس هش یکسان فایل منبع است؛ تکراری بودن محتوایی با هش‌های متفاوت تشخیص داده نمی‌شود.
- **هش فایل منبع:** اعلامی است و محاسبه نمی‌شود (G-10).
- **تغییر فراداده روی ویرایش Verified:** تأیید به Pending برمی‌گردد و از محاسبه خارج می‌شود (D-S2-4).
- **تغییر `kind` و `parent_id`:** از مسیر به‌روزرسانی رد می‌شود؛ اصلاح رابطه باید با ویرایش جدید انجام شود (D-S2-5).
- **سازگاری digest:** digest حالت و هویت snapshot برای ورودی‌های یکسان نسبت به S1 تغییر کرده‌اند (بخش مهاجرت گزارش در TESTING و register).

## S3: بازبینی پارامتر و احراز اصالت (۲۰۲۶-۱۱-۲۸)

- **مسیر bulk باز است:** `verify()` یکباره همهٔ پارامترها را Verified می‌کند؛ سوابق آن با `review_scope='edition_bulk'` مشخص است، ولی برای فعال‌سازی پذیرفته می‌شود (D-S3-1).
- **منبع اعلامی بدون احراز:** مسیر bulk هش اعلامی را بدون بازمحاسبه می‌پذیرد (`source_attestation = None`). تا زمانی که فعال‌سازی و pin احراز را الزامی نکنند، این ویرایش‌ها ممکن است فعال شوند (D-S3-3).
- **فایل رسمی و فهرست مجاز:** فایل‌ها و فهرست مراجع مجاز را مالک باید فراهم کند؛ هیچ فهرست پیش‌فرضی وجود ندارد (C، D-S3-2، D-S3-4).
- **دریافت از پرتال رسمی:** پیاده‌سازی نشده است؛ sandbox دسترسی شبکه ندارد و دریافت خودکار اصولاً در این مرحله تعریف نشده است.
- **امضا و گواهی:** بررسی امضا یا گواهی پرتال انجام نمی‌شود؛ فقط هش محتوا بازمحاسبه می‌شود (D-S3-6).
- **هویت بازبین:** `verified_by` یک رشته است و احراز هویت ندارد (تأیید هویت به S5 تعلق دارد).
- **زمان بازبینی:** زمان را فراخواننده می‌دهد؛ زمان سرور تأیید نمی‌شود (D-S3-5).
- **مخزن بدون اتصال:** `SourceStore` به هیچ مسیر تولیدی، رابط یا گزارش وصل نیست.

## D-S3-1 به‌روزرسانی (۲۰۲۶-۱۱-۲۸)

- **بسته‌شده:** مسیر bulk دیگر وضعیت `VERIFIED` یا مجوز فعال‌سازی و pin نمی‌دهد.
- **هنوز باز (D-S3-3):** بررسی صریح احراز منبع در `is_calculation_ready` و pin وجود ندارد؛ تضمین فعلی از راه ساختار است (VERIFIED فقط از مسیر احراز شده می‌آید).
- **سازگاری:** فراخوانی‌های قدیمی `verify()` که انتظار `VERIFIED` داشتند، اکنون اعلام غیرمعتبر ثبت می‌کنند. هیچ کد تولیدی این فراخوانی را ندارد.

## S4: پین با تاریخ و زمینهٔ طراحی (۲۰۲۶-۱۱-۲۸)

- **روش‌های مجاز:** هیچ ویرایشی روش مجاز ندارد مگر اعلام شود؛ داده‌های روش از متن رسمی (S4-D1) تأمین نشده است، پس هر زمینهٔ طراحی فعلاً رد می‌شود.
- **قراردادهای بازه:** شروع شامل، پایان مستثنا، و پایان خالی به‌معنای نبود انقضای اعلام‌شده؛ این قرارداد باید با متن رسمی تأیید شود (S4-D2).
- **تغییر مبنا:** نیاز به pin مجدد است؛ بازمحاسبهٔ خودکار وجود ندارد (S4-D3).
- **هم‌زیستی و زنجیرهٔ زمانی:** قواعد هم‌زیستی، تقدم اصلاحیه‌ها، و ترتیب حقوقی انتشار/ابلاغ/اجرا همچنان بدون متن رسمی اعمال نمی‌شوند (D-S2-1، D-S2-3).
- **سازگاری:** ویرایش‌های بدون روش اعلام‌شده هویت قبلی را حفظ می‌کنند؛ `DesignContext` مستقیم دیگر ساخته نمی‌شود (تغییر عمدی).

## S5: تأیید، امضا و overrideها (۲۰۲۶-۱۱-۲۸)

- **HMAC یک هویت واقعی را ثابت نمی‌کند.** هر امضا نشان می‌دهد که payload با کلید ثبت‌شدهٔ یک هویت تولید شده و تغییر نکرده است. نشان نمی‌دهد که شخص واقعی پشت کلید است، و اصالت هیچ سند رسمی را ثابت نمی‌کند. این امضا هیچ‌گاه امضای دولتی یا مرجع گواهی نیست.
- **مدیریت کلید بیرون از کد است.** ثبت، توزیع، چرخش و نگهداری کلیدها تصمیم مالک است (S5-D2). بدون کلید هیچ تأییدی ممکن نیست.
- **رابط تأیید وجود ندارد.** مکانیزم در هسته است؛ چه کسی از چه رابطی تأیید می‌کند، تعریف نشده است (S5-D1).
- **زمان‌ها توسط فراخواننده داده می‌شوند.** مرجع زمان تأیید و تصویب تعریف نشده است (D-S3-5)؛ ترتیب زمانی نسبت به شواهد اعمال می‌شود اما زمان آینده رد نمی‌شود.
- **overrideها فقط ثبت و تأیید می‌شوند.** هیچ محاسبه‌ای هنوز آن‌ها را نمی‌خواند؛ دسته‌های قانونی override از متن رسمی نیستند (S5-D3).
- **فعال‌سازی و pin قوانین حقوقی را ارزیابی نمی‌کنند.** شرط‌های زمانی و هم‌زیستی همچنان بدون متن رسمی اعمال نمی‌شوند (D-S2-1، D-S2-3).
- **تاریخچه و بازگشت:** تأییدها و لغوها پس از بازگشت حفظ می‌شوند؛ اعتبار آن‌ها با وضعیت بازگردانده‌شده سنجیده می‌شود.
- **مسیر قدیمی bulk** همچنان هیچ اعتباری ایجاد نمی‌کند (D-S3-1، بسته‌شده در مرحلهٔ قبل).

## G-10: احراز منبع، سابقه، مرجع و تأیید مشخصات (۲۰۲۶-۱۱-۲۸)

- **احراز رمزنگاری ناشر باز است.** هیچ زنجیرهٔ گواهی یا امضای سند رسمی بررسی نمی‌شود؛ تکیه‌گاه اعتماد رسمی تأمین نشده است. تا آن زمان هیچ فایلی به‌طور خودکار اصالت رسمی ندارد.
- **HMAC و تأیید انسانی اصالت انتشار را ثابت نمی‌کنند.** امضای HMAC نشان می‌دهد یک کلید ثبت‌شده امضا کرده و payload تغییر نکرده؛ امضای تأیید مشخصات نشان می‌دهد یک انسان ثبت‌شده مطابقت را گفته است. هیچ‌کدام نشان نمی‌دهد فایل از ناشر رسمی است.
- **سابقهٔ دریافت ادعای کارگزار است.** زمان و روش و نشانی را کارگزار ثبت می‌کند؛ منشأ واقعی فایل تأیید نمی‌شود.
- **ورودی‌های مرجع مجاز** باید توسط مالک و با متن رسمی تأمین شوند (D-S3-2). مخزن در حافظه است و هنوز ماندگار نیست.
- **دریافت خودکار از پرتال‌های رسمی** پیاده‌سازی نشده است؛ sandbox دسترسی شبکه ندارد و سیاست شبکه تصمیم مالک است (D-S3-4).
- **قالب ارجاع انتشار رسمی** (شمارهٔ ابلاغیه یا پیوند) هنوز تعیین نشده است؛ فقط نشانی https با دامنهٔ معتبر پذیرفته می‌شود (D-S3-6).
- **زمان‌ها** (دریافت، احراز، تأیید مشخصات، تصویب) توسط فراخواننده داده می‌شوند (D-S3-5).

## S6: ذخیرهٔ دائمی (۲۰۲۶-۱۱-۲۸)

- **مکان ذخیره** به‌صورت پیش‌فرض تعیین نشده؛ مسیر را فراخواننده می‌دهد (S6-D1).
- **رمزنگاری در حالت سکون** وجود ندارد. سند شامل هش‌ها و امضاهاست، نه کلید؛ محرمانگی نیست.
- **کلیدهای هویت** در سند نیستند؛ بارگذاری بدون آن‌ها ممکن نیست و باید توسط مالک فراهم شود.
- **فایل‌های منبع** در `SourceStore` جدا هستند و همراه سند کپی نمی‌شوند؛ انتقال کامل پروژه باید هر دو را ببرد.
- **نقاط بازگشت** ذخیره نمی‌شوند؛ تاریخچهٔ بازگشت به‌صورت رویداد باقی می‌ماند.
- **واردسازی و صادرسازی ویرایش منفرد** هنوز پیاده‌سازی نشده است؛ فقط کل رجیستری ذخیره و بارگذاری می‌شود.
- **پایش به‌روزرسانی منابع** (G-20) پیاده‌سازی نشده است.

## S7: بسته تبادل و کاتالوگ منابع (۲۰۲۶-۱۱-۲۸)

- **اصالت رسمی ناشر تأیید نمی‌شود.** هش موفق، امضای HMAC یا تأیید انسانی فقط سازگاری داخلی و کلیدهای ثبت‌شده را نشان می‌دهد؛ هیچ‌کدام اصالت رسمی را ثابت نمی‌کند.
- **کاتالوگ خالی است.** همه سیزده مدخل NotObtained هستند؛ هیچ مدرکی، نشانی یا شماره‌ای درج نشده است و نباید بدون مدرک مالک درج شود.
- **شناسه‌های داخلی کاتالوگ** (`internal.*`) ساختگی‌اند و برای نگاشت به رجیستری‌اند؛ نام رسمی هیچ مدرکی نیستند.
- **بسته فایل منبع را شامل می‌شود** (در صورت وجود در مخزن)؛ بسته‌های بزرگ یا محرمانه‌بودن آن‌ها در حالت سکون پوشش داده نمی‌شود.
- **واردسازی بازبینی را از نو انجام نمی‌دهد:** ویرایش وارد‌شده Pending است و بازبینی محلی با کلیدهای محلی لازم است؛ این عمداً سخت‌گیرانه است.
- **مکان فایل‌های بسته** پیش‌فرض ندارد (S6-D1).

## G-21: فرمول‌ها (۲۰۲۶-۱۱-۲۸)

- **هیچ فرمول رسمی وجود ندارد.** محتوای فرمول، بندها و ضرایب باید از متن رسمی تأیید‌شده تأمین شوند؛ تاکنون هیچ‌کدام وارد نشده است.
- **دروازهٔ ظرفیت اختیاری است:** سازندهٔ `CapacityResult` تغییر نکرده؛ ماژول ظرفیت باید `require_formulas` را صدا بزند.
- **جدول واحد محدود است:** فقط واحدهای تعریف SI و چند واحد پایه؛ افزودن واحد به نیاز متن رسمی بستگی دارد.
- **ساختار معتبر تأیید نیست:** موفقیت ثبت، ارزیابی یا محاسبه، هیچ‌کدام تأیید رسمی فرمول نیست.
- **حدهای ایمنی ارزیابی** (عمق ۳۲ و ۱۰۲۴ گره) فنی‌اند و مقرره نیستند؛ با نیاز واقعی تغییر می‌کنند.
- **بسته‌های S7 با کلیدهای جدید** سخت‌گیرانه‌اند؛ بسته‌های نسخهٔ پیش از G-21 باید دوباره صادر شوند. اسناد S6 بدون بخش‌های G-21 بدون تغییر بارگذاری می‌شوند.

## Phase 0b: دروازه و G-04 (۲۰۲۶-۱۱-۲۸)

- **سابقهٔ CapacityResult** توسط دروازه تعیین می‌شود، اما یک `CapacityResult` که مستقیم ساخته شود می‌تواند هر سابقه‌ای حمل کند؛ هیچ مقدار یا تأییدی به آن اعتبار نمی‌دهد مگر از `run_capacity_check`.
- **هیچ ماژول ظرفیت واقعی وجود ندارد**؛ دروازه برای ماژول‌های آینده ساخته شده است.
- **تحلیل الاستیک** ورودی‌های عددی کاربر (از جمله مقطع) را می‌پذیرد و کد-مستقل است؛ بررسی‌های آیین‌نامه‌ای فقط از دروازه می‌گذرند.
- **واحد خواص مصالح و مقاطع** هنوز با کمیت فیزیکی‌شان سنجیده نمی‌شود (نیاز به تعاریف دامنه).
- **کاتالوگ مصالح و مقاطع** بارگذاری نشده است؛ داده رسمی وجود ندارد.
- **G-18** (هم‌بستگی بازگشت با pin) باز است.

## G-18 و مهر نتیجه (۲۰۲۶-۱۲-۰۴)

- **انبار و مسیر:** مسیر انبار را فراخواننده تعیین می‌کند؛ پیش‌فرض وجود ندارد. رمزنگاری در حالت سکون پیاده‌سازی نشده است (S6-D1).
- **اعتماد درون‌فرایندی:** زنجیرهٔ حسابرسی و مهر نتیجه دست‌کاری فایل‌ها را آشکار می‌کنند، اما کسی که کل انبار را بازنویسی کند می‌تواند زنجیره را هم بازنویسی کند. هیچ امضای خارجی وجود ندارد.
- **مهر نتیجه** در برابر کد مخرب هم‌فرایند محافظت نمی‌کند.
- **ترتیب بازگشت:** گزارش پیش از وضعیت زنده نوشته می‌شود؛ شکست میان این دو یک ورودی بازگشت بدون تغییر وضعیت باقی می‌گذارد. تلاش مجدد idempotent است.
- **زمان‌های گزارش حسابرسی** از ساعت سیستم‌اند و در قطعیت سند وضعیت شرکت نمی‌کنند.
- **نقاط بازگشت خودکار نیستند:** ایجاد نقطه با فراخوانی صریح انجام می‌شود.

## تراکنش بازگشت و بازگشایی پس از تغییر pin (۲۰۲۶-۱۲-۰۴)

- **قصد بدون تعهد** پس از بازگشایی به‌صورت `rollback_abandoned` یا `rollback_completed` (بازیابی‌شده) بسته می‌شود؛ اما اگر کل انبار بازنویسی شود، زنجیرهٔ حسابرسی هم می‌تواند بازنویسی شود (بدون امضای خارجی).
- **پس از لغو pin، انبار زنده بارگذاری نمی‌شود:** `load_live` وضعیت زنده‌ای را که pin آن لغو شده رد می‌کند. این درست است، اما یعنی پروژه نمی‌تواند با repin ساده بازیابی شود. مسیر بازیابی مالک‌محور هنوز پیاده‌سازی نشده است.
- **ترتیب نوشتن** در صورت شکست فیزیکی دیسک (نه فرایند) با fsync تضمین نشده است؛ نوشتن‌ها با `os.replace` اتمیک‌اند اما بدون `fsync` روی دایرکتوری.

## G-04: بعد و واحد (۲۰۲۶-۱۲-۰۴)

- **کاتالوگ‌ها بارگذاری نشده‌اند** (P1-4، P1-5). ساختار آماده است؛ داده رسمی وجود ندارد.
- **شرط‌های کاربرد (دما) بعد ندارند:** دما در پایهٔ M، L، T نیست؛ کلیدهای شرط عددی بدون بعد باقی مانده‌اند.
- **دو جدول واحد:** `quantities.py` و `codes/formulas.py`. سازگاری مشترک‌ها آزمون شده؛ یکپارچه‌سازی هنوز انجام نشده.
- **خواص بی‌بعد دیگر** (غیر از نسبت پواسون و ضریب بار) هنوز تعریف نشده‌اند.
- **بعد نیروی ترکیب و لنگر** تعریف شده‌اند اما هیچ خاصیت مصالح یا مقطع از آن‌ها استفاده نمی‌کند.

## G-04: ممیزی نهایی (۲۰۲۶-۱۲-۰۴)

- **کاتالوگ‌های رسمی بارگذاری نشده‌اند** (P1-4، P1-5). مقادیر، مقرره‌ها و درجه‌های فولاد یا مقطع هیچ‌کدام در مخزن نیست.
- **شرط‌های کاربرد (دما) بعد ندارند.**
- **خواندن عدد از مقدار متصل:** مهاجم یا کدی که یک `BoundValue` رسمی در اختیار دارد می‌تواند `.value` را به‌عنوان ویژگی بخواند؛ زبان پایتون پنهان‌سازی نمی‌کند. گیت تضمین می‌کند که هر مصرف‌کنندهٔ محاسباتی مقدار را دوباره بسنجد، نه اینکه عدد پنهان بماند.
- **ساخت بدون کارخانه:** با `object.__new__` می‌توان یک `BoundValue` بدون کارخانه ساخت؛ چنین مقداری هنگام استفاده رد می‌شود اما در زمان ساخت جلوگیری نمی‌شود.
- **دو جدول واحد:** `quantities.py` و `codes/formulas.py`؛ سازگاری مشترک‌ها آزمون شده، یکپارچه‌سازی انجام نشده.
- **ورودی فرمول رسمی:** مسیر مثبت (ارزیابی فرمول رسمی و مجاز) هنوز تمرین نشده، چون فرمول رسمی وجود ندارد؛ تبدیل ورودی فقط با فرمول ساختاری آزمون شده است.
- **پیش‌فرض‌های نبود کاتالوگ:** هیچ ماده یا مقطعی در مخزن تعریف نشده است؛ بنابراین هیچ محاسبه‌ای با مقدار رسمی فولاد اجرا نشده است.


## سامانهٔ واحد و بعد (unit registry) — ۲۰۲۶-۱۲-۰۸

محدودیت‌های زیر به وضعیت واقعی پیاده‌سازی مربوط‌اند. محدودیت‌های قبلی همچنان معتبرند و حذف نشده‌اند.

- **R-a. معنای واحد به pin و تأیید متصل نیست (تصمیم مالک لازم است).** تغییر ضریب یک واحد در ثبت، محاسبات را تغییر می‌دهد، اما `verify_pins` و تأیید ویرایش همچنان موفق می‌مانند. تشخیص از راه `unit_registry_sha256` در provenance و `engine_source_sha256` در snapshot ممکن است، ولی هیچ‌کدام pin را رد نمی‌کنند. اتصال هویت pin به معنای واحد، هویت pinهای موجود را تغییر می‌دهد؛ این تغییر فقط با تصمیم صریح مالک انجام می‌شود.
- **R-b. هویت وابسته به املای ذخیره‌شده است.** `dimensionless` و `-` معنای یکسان دارند، اما هش ویرایش، هش فرمول، موضوع override و موضوع تأیید به املای ذخیره‌شده وابسته‌اند. این محافظه‌کارانه است (سند ذخیره‌شده هرگز بی‌صدا بازنویسی نمی‌شود)، ولی می‌تواند بازبینی یا تأیید مجدد بی‌دلیل ایجاد کند.
- **R-c. `ParameterRecord(...)` مستقیم اعتبارسنجی نمی‌شود.** واحد در ثبت (`add_parameter`)، بارگذاری سند و ورود بستهٔ S7 بررسی می‌شود، نه در سازنده. ساختن دستی یک رکورد با واحد ناشناخته ممکن است و تنها در این سه مرز رد می‌شود.
- **R-d. گارد ساختاری نحوی است.** `test_unit_registry_structure` پنج شکل تعریف را در AST تشخیص می‌دهد. جدول‌هایی که از رشته‌های شکسته ساخته شوند، از فایل‌های داده خوانده شوند، فقط با عدد کلید بخورند یا در زمان اجرا ساخته شوند، دیده نمی‌شوند. این گارد اثبات کامل نیست.
- **R-e. کشف جهش‌های معادل.** از ۶۳ جهش کمپین Task 4، ۶۰ شناسایی شدند. سه باقی‌مانده طبقه‌بندی شده‌اند: یک جهش **redundant** (U21: کنترل دوم عضویت کمیت را همان کار را می‌کند؛ با حذف هر دو کنترل شناسایی می‌شود)، و دو جهش **equivalent** (F10: پیام خطای کمتر مشخص ولی همان کلاس خطا؛ F13: `K` و `-` ضریب و جابه‌جایی یکسان دارند). هیچ‌کدام به معنای آسیب پنهان نیست، ولی F10 کیفیت پیام را کاهش می‌دهد.
- **R-f. آزمون‌های Tkinter در این محیط اجرا نشدند.** ده مورد FAIL/ERROR و ده Skip (شامل سه مورد Tk-وابسته) فقط با پیام خطای `tkinter` ثبت شده‌اند؛ رفتار رابط در این محیط تأیید نشده است.
- **R-g. نسخهٔ Python.** نتیجهٔ کامل روی Python 3.12.3 گرفته شد. CI از Python 3.11 استفاده می‌کند و بازتولید نشده است.
- **R-h. آفین فقط در فرمول خطی رد می‌شود.** دمای آفین در ثبت خاصیت‌ها (شرط دما) مجاز است و به K متعارف تبدیل می‌شود. هیچ دمای آیین‌نامه‌ای یا حد دمایی در مخزن تعریف نشده است.
- **R-i. مقدار واحد بدون مسیر مالکیت.** `BoundValue.value` یک ویژگی عادی پایتون است؛ دارندهٔ مقدار رسمی می‌تواند آن را بخواند. گیت تضمین می‌کند که مصرف‌کنندهٔ محاسباتی مقدار را دوباره بسنجد، نه اینکه عدد پنهان بماند.

## نام‌های آزمون در سوابق گپ (Task 7، 2026-12-08)

- **59 نام آزمون ارجاع‌شده در سوابق گپ هیچ آزمونی با همان نام ندارند.** پوشش ادعاشدهٔ این رفتارها با آزمون موجود تأیید نشده است. جزئیات در `CODE_SYSTEM_GAP_REGISTER.md` (بخش بازبینی نام‌های آزمون). دو نام برنامه‌ریزی‌شده برای قابلیت‌های هنوز باز (monitor و دورهٔ انتقالی) است.
- تنها موردی که در Task 7 به‌صورت قطعی اصلاح شد، نام‌های کوتاه‌شده در چک‌پوینت خود Task 1–5 بود.


## هویت واحد در پروژه‌ها (Task 8) — ۲۰۲۶-۱۲-۰۸

- **R-a به‌روز: پیاده‌سازی شد برای pinهای جدید.** تصمیم مالک (تأیید شده) اجرا شد: هر pin جدید هویت معنایی واحد جاری را ثبت و در تأیید امضا می‌کند. متن قبلی R-a (که «هویت pin به معنای واحد متصل نیست») برای pinهای **قدیمی** معتبر است و با ثبت «legacy» مدیریت می‌شود؛ برای pinهای جدید دیگر معتبر نیست.
- **pinهای قدیمی (legacy):** هویت معنای واحدشان با سند قابل اثبات نیست. مهاجرت آن‌ها را `{}` (نامعلوم) ثبت می‌کند و تا بازپین با تأیید جدید از بررسی و محاسبه عبور نمی‌کنند. این رفتار عمدی است و هویت جاری به آن‌ها نسبت داده نمی‌شود.
- **تأیید قدیمی:** تأییدهای pin ثبت‌شده پیش از این تغییر، موضوع هویت واحد ندارند؛ برای pinهای آن‌ها هیچ هویتی ثابت نمی‌شود.
[منسوخ در ۲۰۲۶-۱۲-۰۸ — بسته شد؛ ببینید بخش «امنیت و پایداری بارگذاری پروژه»]  **بلوک snapshot در فایل پروژه:** `project_io.load_project` بلوک `code_snapshot` را فقط به‌عنوان دیکشنری بررسی می‌کند و آن را با `CodeSnapshot.from_dict` اعتبارسنجی نمی‌کند. یعنی هویت واحد جعل‌شده در بلوک ذخیره‌شده هنگام بارگذاری پذیرفته می‌شود و تنها هنگام مصرف (مثلاً در provenance) رد می‌شود. **مانع باز:** برای بستن این مسیر باید بارگذاری فایل پروژه اعتبارسنجی شود؛ این تغییر رفتاری است و تصمیم و آزمون جداگانه می‌خواهد.
- **هش معنایی و اثر آن:** مقدار `REGISTRY.digest()` یک‌بار تغییر کرد (افزودن طرح و نام‌های جایگزین). هیچ فایل ذخیره‌شده در مخزن این مقدار را ندارد؛ provenance با مقدار قدیمی در حافظه محاسبه شده است و در هیچ سند دائمی نوشته نشده است. اگر نتیجه‌ای خارج از این مخزن با مقدار قبلی ذخیره شده باشد، هش آن با هویت جدید برابر نیست و باید به‌عنوان سابقهٔ قدیمی برچسب بخورد؛ نتیجهٔ تاریخی بازنویسی نمی‌شود.
- **snapshot قدیمی:** بدون فیلد هویت واحد خوانده می‌شود، هش آن بدون تغییر است و وضعیت آن `legacy` است؛ هرگز `verified` گزارش نمی‌شود.
- **پوشش بازیابی خرابی:** هویت واحد بخشی از وضعیت pin است و در هش وضعیت ثبت می‌شود؛ آزمون‌های بازیابی موجود (`test_g18_project_state`، `test_g18_crash_recovery`) برابری وضعیت را بررسی می‌کنند، ولی آزمون تزریق خرابی اختصاصی برای فیلد هویت وجود ندارد.
- **هویت موتور هنوز درشت است:** `engine_source_sha256` کل درخت منبع را هش می‌کند و هر تغییر منبع (حتی بی‌معنا) آن را عوض می‌کند؛ هویت معنایی واحد از آن جداست و تنها معنای واحدها را پوشش می‌دهد.
- **تأیید حدس‌زده‌نشده:** بین «تأیید برای هویت جاری» و «تأیید برای هویت ثبت‌شدهٔ pin» تفاوت وجود دارد؛ این تفاوت در بررسی همان هویت ثبت‌شده است و هیچ هویتی از روی سکوت تعیین نمی‌شود.
- **R-b (هنوز باز، تصمیم مالک):** هویت به املای ذخیره‌شده وابسته است؛ اجباری‌سازی شکل متعارف تصمیم مالک است.


## امنیت و پایداری بارگذاری پروژه (تصمیم مالک، ۲۰۲۶-۱۲-۰۸)

- **مانع ۱ بسته شد (با شواهد):** `load_project` بلوک `code_snapshot` را اکنون از پارسر کانونی عبور می‌دهد؛ کلیدهای ناشناخته، طرح یا نسخهٔ پشتیبانی‌نشدهٔ هویت واحد، هش نامعتبر، بازتولید غیرکانونی و هش ناهمخوان رد می‌شوند. (شواهد: `tests/test_project_snapshot_loading.py` (۲۰)، `test_project_io` (۲۲)، `test_s1_provenance` (۵۲)).
- **هش ذخیره‌شده امضا نیست.** `code_snapshot_sha256` دستکاری ناقص یا تصادفی را آشکار می‌کند، اما کسی که بلوک و هش را با هم بازنویسد از بررسی بارگذاری عبور می‌کند. حفاظت واقعی در برابر دستکاری عمدی، زنجیرهٔ pin، تأیید و هویت ثبت واحد است. امضای جداگانهٔ snapshot تصمیم مالک است و پیاده نشده است.
- **فایل‌های قدیمی بدون هش:** پذیرفته می‌شوند و legacy می‌مانند؛ هش آن‌ها ساخته نمی‌شود و بلوکشان بازنویسی نمی‌شود.
- **مسیر UI تأیید نشد:** `ui/actions.py` و آزمون‌های UI (`test_ui_actions`، `test_main_window_new_project`، `test_plot_canvas`، `test_d3_6_3_input_invalidation`) در این محیط به دلیل نبود tkinter اجرا نشدند؛ این مسیر فقط با استدلال کد پوشش داده شده است.
- **اجرای کامل:** آخرین اجرای کامل (۱۵۶۴ تست) پیش از افزودن `test_project_snapshot_loading` بود؛ این ماژول ۲۰ تست جدید دارد که در اجرای کامل بعدی شمرده می‌شوند. بازبینی هدفمند ۵۰۴ تست در ۱۵ مجموعهٔ مرتبط پاس شد.
- **بقیهٔ مشاهدات جداگانه (ثبت شده، پیاده نشده):** (الف) پوشش اختصاصی هویت واحد در پوشش provenance-envelope؛ (ب) آزمون تزریق خرابی اختصاصاً برای فیلد هویت واحد؛ (پ) اینکه آیا مهاجرت باید شیء امضاشدهٔ مستقل بخواهد یا تأیید با نقش approver کافی است؛ (ت) تصمیم R-b دربارهٔ املای متعارف هویت.


## Stage 2: steel tension foundation (2026-12-11)

- **No tension formula is active.** The production registry has no formula for `steel.tension.gross_yielding` or `steel.tension.net_rupture`. Every tension check therefore reports NOT_VERIFIABLE with no capacity, DCR, or verdict.
- **Net-section data is absent.** No net-area property exists in `quantities.PROPERTIES`. Adding one changes the P1-4 schema derived from it, so it requires an owner decision. Net-section rupture (shear lag, holes, coefficients) is blocked.
- **Partial scope never yields a verdict.** A computation over a subset of limit states returns NOT_VERIFIABLE with `complete=False`, even when every computed value is valid.
- **Sealed capacity is the minimum over evaluated states only.** Component values are carried in the report but are not individually sealed; the seal covers the governing capacity, the demand, and the provenance digest. A tampered non-governing component is not detected by the seal alone.
- **Tension only.** Compression, flexure, shear, buckling, and interaction are not implemented. Negative (compressive) demand is refused.
- **Test formulas are structural only.** The fixtures in `test_design_steel_tension.py` are `Fy·A` and `Fu·A`, registered in a test-only registry. They validate units, the gate, and provenance; they are not code provisions.
- **The steel-machinery importer allowlist changed.** `design/steel/tension.py` is a new, guarded consumer (see CHANGELOG).
- **Windows and CI runs are not performed** for this stage.


## Stage 3: connection geometry (2026-12-11)

- The connection-geometry model records facts only. It computes no net area, reduction, shear lag, stagger, or rupture resistance, and `rupture_ready` is always False.
- Its gross-section link is an identifier. Official section dimensions are not bound through the gate.
- `REQUIRED_DIMENSIONS` is a provisional input schema pending owner confirmation.
- Not connected to any UI or service.


## 3D project workflow (2026-12-11)
- No 3D viewport, editor, or result display exists in the application. The UI is still the 2D Tkinter application.
- The project does not support member releases or thermal loads. Silent loss of releases would be a defect, so they are refused by omission.
- Code-factor combinations are not accepted by the project. P-Delta is not exposed in the project.
- `fem/frame3d.py` docstring says distributed loads are not supported. The code and `test_frame3d_member_loads` show they are. The docstring is stale and must be corrected.
- Windows execution of the workflow and viewport is not performed.


## PySide6 interface (2026-12-11)
- No bending-moment or shear diagrams. Member forces appear only as a table of local end actions.
- Point loads exist in the service but not in the UI. Member releases, thermal loads, code combinations and P-Delta are refused by the project.
- Nodes are placed on the lowest level. No level picker, grid snapping, or undo/redo.
- Visual behaviour was checked only offscreen. Windows display, DPI scaling and touch are unverified.
- The Tk legacy window (`--legacy-2d`) is unchanged and was not executed in this environment (no tkinter).
- PySide6 Qt libraries are LGPLv3. The Qt license text is not included in the wheel and must be added to any distribution.


## Static diagrams and envelope (2026-12-11)
- Diagrams cover shear and sagging moment only. Axial force is computed and used for the envelope but is not drawn.
- Axial distributed load (qx) affects N only; it is not analytically verified and does not appear in the diagrams.
- Diagrams use the undeformed member. They are not drawn on the displaced geometry.
- Diagrams and the envelope use the member's local axes as the solver defines them (default reference Z). A custom reference vector is not exposed.
- The envelope is not displayed in the GUI yet; it is available from the service only.
- Steel design checks are NOT_VERIFIABLE for every code clause (G-29). No code formula, coefficient, or resistance factor is implemented.
- Member releases cannot enter a project, so the release refusal path is reachable only by direct model manipulation.
- Visual layout of the diagrams was checked offscreen, not on a real display or at Windows DPI.


## Steel member workflow (2026-12-11)
- All steel capacities are NOT_VERIFIABLE. No authenticated provision, formula, coefficient, or resistance factor is implemented; the project has no pinned official edition.
- User sections and materials are user input. No bridge exists from them to `design/steel` records; those remain unverified.
- Effective lengths and restraint flags are recorded but not used by any check.
- The lateral-torsional buckling demand uses the moment about the xy plane. No unbraced-length check exists.
- Interaction has no defined demand, so it is always NOT_VERIFIABLE.
- Reference vector is limited to default_Z.
- Visual layout of the envelope and steel tabs was checked offscreen only.


## تبادل مدل و گزارش PDF (2026-12-11)
- CSV نتیجه‌ها، دیجست‌ها و سابقهٔ تحلیل را نگه نمی‌دارد؛ گزارش صادرات این را اعلام می‌کند. JSON کامل است.
- تبادل واحد تبدیل نمی‌کند؛ فقط واحدهای ثابت برنامه پذیرفته می‌شوند.
- جهت محور مرجع سفارشی و سازه‌های دیگر (رهایی، حرارتی، ترکیب آیین‌نامه‌ای) پشتیبانی نمی‌شوند.
- PDF: فونت DejaVu فقط از مسیر لینوکس یا `STRUCTPIN_FONT_DIR`؛ در نصاب ویندوز هنوز همراه نیست.
- کپشن نمودارهای ترکیبی فارسی/لاتین ترتیب بیدی ناخوش‌آیند دارد؛ عدد درست است.
- نمودارهای PDF خط ساده با برچسب محور؛ بدون شبکهٔ دقیق یا شمارهٔ کل صفحات یا فهرست مطالب.
- گزارش بدون زمان تولید و بدون امضای دیجیتال.
- تفسیر گارد S1 برای هش عمومی در `canonical_json.py` نیازمند بازبینی مالک است (چک‌پوینت را ببینید).


## طراحی فولاد (2026-12-11)
- **هیچ ظرفیت طراحی فولاد محاسبه نمی‌شود.** مدارک رسمی (ابلاغیه و ویرایش معتبر مبحث طراحی فولاد و مبحث بارها و استاندارد لرزه‌ای در صورت نیاز، و کاتالوگ مقاطع و گریدهای تأییدشده) در دسترس نیستند. فهرست دقیق در `STEEL_DESIGN_SOURCE_CHECKPOINT.md`.
- وضعیت مدرک رسمی فقط از رجیستری خوانده می‌شود؛ حتی فرمول آماده هم به ظرفیت متصل نیست.
- نسبت لاغری مشتق‌شده است؛ حد آن و تمامی کنترل‌های مبتنی بر آن NOT_VERIFIABLE می‌مانند.
- ردیابی تقاضا به نتیجهٔ تحلیل و ایستگاه وابسته است؛ برای ترکیب‌های آیین‌نامه‌ای (که اصلاً پشتیبانی نمی‌شوند) ردیابی وجود ندارد.
- اندرکنش تقاضای تعریف‌شده ندارد.


## توزیع ویندوز (2026-12-11)
- نصاب ویندوز ساخته نشده و روی ویندوز تأیید نشده است. Windows CI اجرا نشده است.
- بستهٔ آزموده‌شده روی Linux است؛ رفتار DLLهای Qt و نصب روی ویندوز تأیید نشده است.
- آیکون برند موجود نیست؛ برنامه و نصاب آیکون پیش‌فرض دارند.
- `current_engine()` در بسته عمداً خطا می‌دهد (تصمیم D-1). محاسبات دارای کنترل کد در بسته رد می‌شوند؛ این محدودیت تا تصمیم مالک باقی است.
- متن کامل مجوز Qt همراه wheel نیست؛ متن LGPL-3.0 و اطلاعیهٔ منبع همراه است. استثناهای Qt پیش از توزیع تجاری باید بررسی شوند.
- اجرای بسته فقط با Python 3.12 بررسی شده است.
- نصاب و برنامه از شیوهٔ حذف پروژه‌های کاربر پیروی می‌کنند؛ پروژه‌ها در پوشهٔ ذخیره‌شدهٔ کاربر می‌مانند.


## واگرد و بازگرد (2026-12-13)
- حداکثر ۱۰۰ گام؛ گام‌های قدیمی‌تر حذف می‌شوند.
- واگرد فقط تعریف مدل و نتیجه‌ها را دربر می‌گیرد؛ وضعیت نما (دوربین) و انتخاب آن را بازنمی‌گرداند.
- عملیات ذخیرهٔ فایل یا تغییر مسیر پرونده گام واگرد نمی‌سازد.
- پس از واگرد، پروژه «ذخیره‌نشده» علامت می‌خورد؛ ذخیرهٔ خودکار وجود ندارد.


## پنل نتایج (2026-12-13)
- نیروهای سراسری انتهای عضو دوران بردارهای verified هستند، نه حل جداگانه؛ باقیماندهٔ تعادل آزمون می‌شود اما در رابط نمایش داده نمی‌شود.
- گزارش PDF هنوز نیروهای انتهای محلی را نشان می‌دهد؛ نیروهای سراسری و جدول واکنش‌های سراسری به گزارش اضافه نشده‌اند.
- ناوبری فقط از جدول‌ها به نما است؛ انتخاب از نما به ردیف جدول برگردانده نمی‌شود.
- شرط تعادل فقط برای بارهای گرهی و نیروهای انتهای موتور سنجیده شده است؛ بارهای حرارتی و رهایی عضو در مدل ذخیره‌شده پشتیبانی نمی‌شوند.


## گزارش PDF نتایج (2026-12-13)
- جدول‌های واکنش و نیروهای انتهای در گزارش به‌صورت عدد هستند؛ نمودار تأثیری از نیروهای سراسری ندارد.
- نمایش صفر برای نویز بر پایهٔ آستانهٔ نسبی ۱e-9 است؛ مقادیر واقعی بسیار کوچک (کمتر از این آستانه نسبت به بزرگ‌ترین مقدار جدول) به‌صورت صفر دیده می‌شوند.
- جدول تعریف اعضا (بخش ۴) سرستون را در صفحه‌های ادامه تکرار می‌کند؛ این قاعده فقط برای جدول‌های نتیجه آزمون شده است.


## هویت build-attested (2026-12-15)
- مانیفست امضا نشده است؛ شاهد ساخت است، نه اصالت رمزنگاری‌شده.
- هویت توسعه با هر تغییر منبع موتور عوض می‌شود؛ ثبت‌های قدیمی با موتور فعلی مطابقت ندارند.
- provenance با هویت build-attested وضعیت `build_attested` دارد و به‌عنوان نتیجهٔ گزارش‌پذیر معتبر شمرده نمی‌شود؛ ارتقای آن نیاز به تصمیم جدا دارد.
- محدودهٔ هویت فقط بسته‌های `fem`، `model`، `services`، `codes`، `design` و `__init__` است؛ `units` و `quantities` و `canonical_json` در هیچ‌کدام از دو نوع هویت نیستند (همان محدودهٔ قبلی).
- تأیید روی ویندوز اجرا نشده است.

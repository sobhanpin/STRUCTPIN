# STRUCTPIN — سند انتقال به گفت‌وگوی جدید

تاریخ تهیه: این جلسه (پس از اجرای آزمون‌های نهایی همین مرحله).
مسیر workspace: `/home/claude/work/latest/STRUCTPIN-main` (کپی کاری)؛ نسخهٔ مرجع اولیه: `/home/claude/work/orig/STRUCTPIN-main`.
این سند بدون نیاز به دسترسی به گفت‌وگوی قبلی قابل خواندن است.

## A. Project Overview
STRUCTPIN یک نرم‌افزار مستقل و حرفه‌ای مهندسی سازه (دسکتاپ، Python خالص بدون وابستگی زمان اجرا) است که هدف نهایی آن جایگزینی ETABS، SAFE و Sazeh 98 برای گردش‌کارهای پیاده‌سازی‌شده و اعتبارسنجی‌شده است. قابلیت‌های هدف: مدل‌سازی سازه، تحلیل FEM، لرزه‌ای، طراحی بتن و فولاد، فونداسیون، جزئیات، نقشه، گزارش، با تطبیق آیین‌نامه‌های ایران و سپس AISC 360/341 و Eurocode 3.
مالک پروژه: سوبهان (Sobhan). توسعه‌دهنده: دستیار (Claude) به‌عنوان معمار و توسعه‌دهندهٔ اصلی. سخت‌افزار توسعه: Intel Core i5، ۴ گیگابایت RAM، Windows 10. تست‌های Tkinter روی Windows اجرا می‌شوند ولی در sandbox اجرا نمی‌شوند.

## B. Current Workspace
- `src/structpin/`:
  - `fem/`: `frame2d.py`، `linalg.py` (حل‌گر متراکم)، `sparse_linalg.py` (Cholesky پروفایلی با RCM؛ کلاس `SparseCholesky`)، و مجموعهٔ `frame3d_*.py` (المان، مونتاژ، حل ایستا، مودال، طیفی، تاریخچهٔ زمانی، P-Delta، نیروهای مقطع، بارهای گسترده/متمرکز/حرارتی، آزادسازی، ترکیب بار).
  - `model/`: `structural_model.py` (2D)، `space_model.py` (3D: SpaceModel، SpaceMaterial، SpaceSection، SpaceMemberPoint و...).
  - `codes/` (جدید): `states.py`، `records.py`، `registry.py`، `project.py`، `__init__.py`.
  - `design/` (جدید): `__init__.py`، `steel/` با `materials.py`، `sections.py`، `interfaces.py`، `__init__.py`.
  - `services/`: ترکیب بار سه‌بعدی و اعتبارسنجی گزارش (بخشی).
  - `ui/`: رابط دسکتاپ Tkinter (نمایش نتایج تحلیل؛ بدون گزارش طراحی).
  - `space3d/`: موتور سه‌بعدی قدیمی و موازی که استفاده نمی‌شود؛ تصمیم حذف یا ادغام هنوز گرفته نشده است.
- `tests/`: ۲۷ ماژول `test_frame3d_*.py`، به‌علاوه `test_codes_registry.py` و `test_design_steel_structure.py`.
- مستندات ریشه: `README.md` (قدیمی؛ فقط تحلیل دوبعدی را توصیف می‌کند)، `ARCHITECTURE.md`، `ROADMAP.md`، `DEVELOPMENT_STATUS.md`، `KNOWN_LIMITATIONS.md`، `CODE_SOURCES.md`، `STRUCTPIN_HANDOFF.md` (همین فایل). فایل‌های `TESTING.md`، `ENGINEERING_VALIDATION.md`، `THIRD_PARTY_LICENSES.md` در صورت نبود باید ایجاد شوند (فهرست الزامی مالک).

## C. Completed Work (تأییدشده با آزمون)
- **تحلیل Frame2D** (از پیش موجود).
- **Frame3D:** ایستا (6 DOF، releases، حرارتی، بار گسترده/متمرکز/گرهی)، حل‌گر متراکم پیش‌فرض و **حل‌گر پراکنده اختیاری** (`solver="sparse"`) برای ایستا، مودال، طیفی، تاریخچهٔ زمانی و P-Delta.
- **مودال:** جرم سازگار، Guyan برای End Release (opt-in)، مودال پراکنده با زیرفضا (نیاز به `n_modes` عددی).
- **طیف پاسخ:** SRSS و CQC، ضرایب جهتی، مشارکت مودال، Guyan، sparse.
- **تاریخچهٔ زمانی:** Newmark میانگین شتاب، Rayleigh، تحریک پایه سه‌جهته، شرایط اولیه، End Release (opt-in)، sparse با تجزیهٔ یکباره ماتریس مؤثر.
- **نیروهای مقطع:** بازسازی درون‌عضوی برای تاریخچهٔ زمانی (غیر از اعضای آزادشده).
- **P-Delta:** مماس هندسی K_g(N)، همگرایی و تشخیص ناپایداری؛ مسیر sparse با تجزیهٔ تازه در هر تکرار.
- **ممیزی P-Delta:** مقایسه با مراجع بسته (اویلر، گیردار–آزاد، گیردار–مفصل، تیر-ستون با بار گسترده و بار میانی، قاب سرجنبشی با تیر صلب، گرمایش ستون گیردار).
- **یکپارچگی Frame3D:** ترکیب بار و آزادسازی، P-Delta با بار گسترده، بار حرارتی، بار متمرکز، و بی‌اثر بودن بارهای ایستا در پاسخ طیفی (مقایسهٔ دقیق).
- **زیرساخت آیین‌نامه (جدید در این مرحله):** states (چرخهٔ عمر و تأیید جدا)، records (منبع، ویرایش، پارامتر با منشأ)، registry (گیت فعال‌سازی، بازگشت، تاریخچهٔ append-only)، project (پین و snapshot).
- **مدل‌های مصالح و مقطع فولادی (ساختار):** با منبع، وضعیت تأیید، کامل بودن و جدایی داده آزمایشی.

## D. Engineering Decisions (نباید بدون دلیل معتبر تغییر کنند)
1. حل‌گر متراکم پیش‌فرض است و نباید رفتار یا اعداد آن تغییر کند؛ همهٔ مراحل بعدی با هش SHA-256 بیت‌به‌بیت با نسخهٔ قبل مقایسه شده‌اند.
2. حل‌گر پراکنده opt-in است، با Cholesky پروفایلی + RCM و بدون SciPy (تا وابستگی جدید ایجاد نشود).
3. End Release با کاهش Guyan برای جرم انجام می‌شود؛ بدون آن، تحلیل مودال و آزادسازی رد می‌شود (opt-in).
4. تاریخچهٔ زمانی و طیف بارهای ایستا را نمی‌پذیرند (بار ایستا در پاسخ دینامیکی نشت نمی‌کند).
5. نیروی محوری P-Delta برای هر عضو میانگین دو انتهاست (فرض صریح؛ برای بار محوری توزیع‌شده معتبر نیست).
6. تفاوت طبقه‌بندی dense/sparse نزدیک بار بحرانی پذیرفته و مستند شده است (dense: `SpaceMechanismError`؛ sparse: `SecondOrderInstabilityError`)؛ رفتار dense تغییر نکرده است.
7. ترکیب بار فولاد و آیین‌نامه‌ها: هیچ عدد یا فرمول آیین‌نامه‌ای در کد نیست؛ هر ضابطه فقط از داده‌های ثبت‌شده با منبع رسمی و وضعیت Verified وارد می‌شود.
8. آیین‌نامه‌ها چندآیین‌نامه‌ای و نسخه‌پذیر طراحی شده‌اند: هر پروژه نسخه را pin می‌کند؛ تغییر بی‌صدای نسخه ممنوع است؛ هر نتیجه با snapshot ثبت می‌شود.
9. وضعیت تأیید از چرخهٔ عمر جداست؛ تغییر داده پس از تأیید، تأیید را به Pending برمی‌گرداند.
10. داده آزمایشی (`is_test_data`) هرگز فعال یا Verified نمی‌شود و مقدار آن در محاسبه خوانده نمی‌شود.

## E. Current Status (آخرین کار این جلسه)
- آخرین کار: پیاده‌سازی هستهٔ زیرساخت آیین‌نامه و ساختار طراحی فولاد، و آزمون‌های آن.
- وضعیت: **هسته و ساختار پیاده‌سازی شده‌اند؛ هیچ ضابطهٔ طراحی اجرا نشده است.**
- آخرین وضعیت آزمون قبل از نوشتن این سند: ۲۵ آزمون codes و ۱۲ آزمون design موفق؛ ۲۷ ماژول Frame3D با ۴۱۸ تست موفق (جمع جدید ۴۵۵ تست در ۲۹ ماژول).
- یک گیت (فعال‌سازی) که در حین کار خراب بود (گیت آماده‌سازی قبل از وضعیت «فعال»)، اصلاح و با آزمون جدید پوشش داده شد.

## F. Known Limitations
- **آیین‌نامه‌ها:** هیچ نسخه‌ای `Verified` نیست. مبحث دهم (ادعای ۱۴۰۱) و مبحث ششم (ادعای ۱۳۹۸) تأیید نشده‌اند؛ ارجاعات علمی سال‌های دیگری (۱۳۸۳، ۱۳۸۷، ۱۳۸۸ برای مبحث دهم؛ ۱۳۸۴، ۱۳۸۵، و یک‌بار ۱۳۹۲ برای مبحث ششم) ذکر می‌کنند. استاندارد ۲۸۰۰ ویرایش چهارم (۱۳۹۳، نشریهٔ ض-۲۵۳) سرنخ قوی است اما ابلاغ آن تأیید نشده است. سایت‌های رسمی در جلسه باز نشدند.
- **داده‌های مقطع و مصالح:** هیچ داده واقعی وارد نشده است؛ Z، S، r، ابعاد، Cw، Fy، Fu، گرید و کاتالوگ منبع‌دار لازم است.
- **زیرساخت آیین‌نامه:** ذخیره‌سازی دائمی روی دیسک، واردسازی/صادرسازی ویرایش، پایش خودکار منابع رسمی، و رابط کاربری وجود ندارند.
- **طراحی فولاد:** کششی، فشاری، خمشی، برشی، کمانش، اندرکنش، اتصالات، الزامات لرزه‌ای و گزارش DCR پیاده‌سازی نشده‌اند.
- **تحلیل:** P-Delta نزدیک بار بحرانی با تکرار محدود ممکن است به `SecondOrderConvergenceError` برسد؛ فرض نیروی محوری ثابت در عضو؛ مدل‌های بزرگ‌تر از چند هزار DOF فقط در sandbox زمان‌سنجی شده‌اند؛ آزمون‌های Tkinter فقط روی Windows.
- **پاک‌سازی:** `space3d/` هنوز تصمیم نشده؛ `README.md` قدیمی است و هنوز «Milestone 1 در حال انجام» را نشان می‌دهد؛ `TESTING.md` و `ENGINEERING_VALIDATION.md` وجود ندارند؛ `THIRD_PARTY_LICENSES.md` موجود است ولی در این مرحله بازبینی نشده است (هیچ وابستگی زمان اجرای جدیدی اضافه نشده است).
- **مستندات وضعیت:** در `DEVELOPMENT_STATUS.md` دو خط قدیمی (مربوط به M1: «NOT YET EXECUTED» و «2D only») با برچسب Superseded مشخص شده‌اند؛ بخش‌های پایین‌تر وضعیت واقعی را دارند. جمله‌های «هنوز dense» در بخش‌های تاریخی طیف و تاریخچهٔ زمانی مربوط به زمان همان ورودی‌اند و امروز نادرست‌اند.
- **حقوق نشر:** متن آیین‌نامه‌های رسمی و امکان بازتوزیع آن‌ها تأیید نشده است.

## G. Roadmap (ترتیب دقیق)
1. مالک: ارائهٔ متن رسمی ابلاغیه/نشریه‌های مبحث ششم، مبحث دهم، استاندارد ۲۸۰۰ (با شماره ابلاغ و تاریخ) و کاتالوگ مقاطع.
2. ثبت این اسناد در `codes/` (منبع، هش فایل، پارامترها با بند) و تأیید مالک.
3. پیاده‌سازی ذخیره‌سازی پایدار و واردسازی/صادرسازی رجیستری.
4. طراحی فولاد ایران: مصالح و مقاطع با داده‌های تأییدشده؛ کشش، برش، خمش فشرده؛ رده‌بندی؛ کمانش کلی و LTB؛ پیچشی‌-خمشی؛ اندرکنش؛ استخراج تقاضا؛ گزارش DCR.
5. اتصالات و الزامات لرزه‌ای ایران.
6. AISC 360 و AISC 341 (ماژول‌های جدید در `design/`).
7. Eurocode 3.
8. بتن، بارگذاری/زلزله، دال/پوسته، فونداسیون، ژئوتکنیک (همه با زیرساخت `codes/`).
9. به‌روزرسانی `README.md` (حذف وضعیت M1 و ثبت Frame3D و زیرساخت آیین‌نامه)، ایجاد `TESTING.md` (فهرست ماژول‌ها، دستور اجرا، نتایج واقعی)، ایجاد `ENGINEERING_VALIDATION.md` (مراجع تحلیلی و وضعیت هر مرجع)، و بازبینی `THIRD_PARTY_LICENSES.md`.
10. تصمیم دربارهٔ `space3d/` و پاک‌سازی.

## H. Next Action (اولین اقدام چت جدید)
۱. این فایل را بخوان و `DEVELOPMENT_STATUS.md` و `KNOWN_LIMITATIONS.md` را بررسی کن.
۲. از مالک فهرست اسناد رسمی (بخش J و ``CODE_SOURCES.md`` بخش ۸) را بخواه.
۳. تا رسیدن سند رسمی، کار مجاز بعدی (بدون هیچ عدد آیین‌نامه‌ای): (الف) ایجاد `TESTING.md` و `ENGINEERING_VALIDATION.md` بر اساس نتایج واقعی ثبت‌شده در بخش J و `DEVELOPMENT_STATUS.md`؛ (ب) بازبینی و به‌روزرسانی `README.md`؛ (ج) افزودن ذخیره‌سازی پایدار رجیستری با آزمون‌های آن (تست‌های جدید باید با تزریق خطا ارزیابی شوند).

## I. Collaboration Rules (توافق‌شده با مالک)
- همهٔ تغییرات مستقیم در workspace انجام شود؛ فایل‌های پراکنده برای مالک ارسال نشوند؛ ZIP ساخته نشود؛ Commit یا Push انجام نشود مگر با دستور صریح مالک.
- هیچ فرمول، ضریب یا مقدار آیین‌نامه‌ای بدون مدرک رسمی Verified وارد محاسبه نشود؛ نسخه‌ای بدون مدرک رسمی Verified نشود؛ منابع خبری فقط سرنخ‌اند.
- هیچ قابلیت، پارامتر یا کنترل مهندسی حذف یا ساده‌سازی نشود؛ کد تحلیل موجود بدون دلیل فنی بازنویسی نشود.
- مستندات به‌روز و هماهنگ نگه داشته شوند: `ARCHITECTURE.md`، `ROADMAP.md`، `DEVELOPMENT_STATUS.md`، `KNOWN_LIMITATIONS.md`، `CODE_SOURCES.md`.
- ادعای تکمیل فقط با نتیجهٔ واقعی آزمون؛ گزارش دقیق تعداد تست‌ها و نتیجه.
- در پاسخ‌ها: مستقیم، گام‌به‌گام، بدون تکرار سؤال، فارسی.
- مالک نقشهٔ کامل و ساختار دقیق خروجی را ترجیح می‌دهد؛ هر طراحی جزئی با مشخصات دقیق باید دقیقاً اجرا شود.

## J. Verification
- تاریخ تهیه: این جلسه.
- نسخهٔ آزمون‌ها در پایان این انتقال: `test_codes_registry` (۲۵)، `test_design_steel_structure` (۱۲)، و ۲۷ ماژول `test_frame3d_*` با مجموع ۴۱۸ تست — همه OK.
- آزمون‌های اجراشده و نتیجه‌ها:
  - `test_codes_registry`: ۲۵ تست — OK.
  - `test_design_steel_structure`: ۱۲ تست — OK.
  - ماژول‌های Frame3D (۲۷ ماژول، ۴۱۸ تست) — همه OK (اجرا به‌صورت جداگانه برای هر ماژول).
  - تزریق خطا: یک عدد ثابت آیین‌نامه‌ای در design → یک آزمون شکست؛ حذف هر دو گیت فعال‌سازی → آزمون پذیرش ویرایش واقعی تأییدنشده شکست.
- فایل‌های ایجاد یا تغییرشده در این مرحله (نسبت به نقطهٔ شروع این مرحله):
  - ساختار دقیق زیرساخت آیین‌نامه (برای ادامهٔ کار):
  - `codes/states.py`: `LifecycleStatus` (Draft، Published، Issued، Effective، Deprecated) و `VerificationStatus` (Pending، Verified، Rejected)، با جدول انتقال‌های مجاز و استثناهای `InvalidTransition` و `NotVerified`.
  - `codes/records.py`: `SourceRef` (authority_kind = official یا lead؛ file_sha256)، `CodeFamily`، `CodeEdition` (kind = edition/amendment/circular/addendum؛ parent_id؛ effective_from/until؛ coexists_with؛ data_sha256؛ `is_calculation_ready()` و `is_active_for_calculation()`)، `ParameterRecord` (clause_ref، value، unit، verification، is_test_data؛ `get_value()` برای داده آزمایشی یا Pending خطا می‌دهد)، و `canonical_sha256`.
  - `codes/registry.py`: `CodeRegistry` با add_family، add_edition، add_parameter، transition_lifecycle، verify، reject، deprecate، effective_on (هم‌پوشانی مجاز)، checkpoint و rollback، events (append-only با seq)، state_digest. تغییر داده پس از تأیید، ویرایش و پارامترها را به Pending برمی‌گرداند. گیت فعال‌سازی: آمادگی (تأیید، منبع رسمی با هش، هش داده، غیرآزمایشی) و وجود تاریخ ابلاغ و اجرا.
  - `codes/project.py`: `ProjectCodePolicy` (تعویض نسخه بدون تأیید صریح کاربر ممنوع؛ فقط ویرایش آماده؛ verify_pins؛ snapshot)، `CodeSnapshot`، `compare_snapshots`.
  - `design/steel/materials.py`: `SteelGrade` با `REQUIRED_MATERIAL_PROPERTIES = (Fy، Fu، E، G، density)`.
  - `design/steel/sections.py`: `SectionRecord` با `REQUIRED_SECTION_PROPERTIES` (A، Ix، Iy، Sx، Sy، Zx، Zy، rx، ry، J، Cw، bf، tf، h، tw، r_root، r_toe) و جداسازی داده آزمایشی از معتبر.
  - `design/steel/interfaces.py`: `DesignContext` (require_verified)، `CapacityResult` (ratio = demand/capacity؛ ظرفیت باید مثبت باشد)، پروتکل `CapacityModule`، و `UnimplementedCapacityModule` که همیشه NotVerified می‌دهد.
- آزمون ساختاری `test_design_steel_structure` منبع‌های `codes/` و `design/` را اسکن می‌کند و هر عدد ثابتی غیر از ۰ و ۱ را خطا می‌گیرد.
- جدید: `src/structpin/codes/__init__.py`، `states.py`، `records.py`، `registry.py`، `project.py`؛ `src/structpin/design/__init__.py`، `design/steel/__init__.py`، `materials.py`، `sections.py`، `interfaces.py`؛ `tests/test_codes_registry.py`، `tests/test_design_steel_structure.py`؛ `STRUCTPIN_HANDOFF.md`، `ROADMAP.md` (بازنویسی).
  - به‌روزشده: `ARCHITECTURE.md`، `DEVELOPMENT_STATUS.md`، `KNOWN_LIMITATIONS.md`.
  - بدون تغییر در کد تحلیل (Frame2D و Frame3D).
- Commit/ZIP/Push: انجام نشد.

## K. فایل‌های ضروری دیگر (مسیر دقیق، در workspace)
- `/home/claude/work/latest/STRUCTPIN-main/DEVELOPMENT_STATUS.md`: تاریخچهٔ کامل آزمون‌ها و مراحل؛ بخش‌های اول (M1) Superseded هستند.
- `/home/claude/work/latest/STRUCTPIN-main/KNOWN_LIMITATIONS.md`: محدودیت‌های تحلیل، P-Delta، زیرساخت آیین‌نامه.
- `/home/claude/work/latest/STRUCTPIN-main/ROADMAP.md`: نقشهٔ راه اولویت‌بندی‌شده (فاز ۱ تا ۷).
- `/home/claude/work/latest/STRUCTPIN-main/ARCHITECTURE.md`: معماری لایه‌ای، سامانهٔ آیین‌نامه، طراحی فولاد، برنامهٔ تست.
- `/home/claude/work/latest/STRUCTPIN-main/CODE_SOURCES.md`: وضعیت منابع آیین‌نامه‌ای (هیچ‌کدام Verified نیست)، فهرست اسناد مورد نیاز از مالک.
- `/home/claude/work/latest/STRUCTPIN-main/THIRD_PARTY_LICENSES.md`: موجود؛ بازبینی نشده.
- `/home/claude/work/latest/STRUCTPIN-main/README.md`: قدیمی (Milestone 1)؛ نیاز به به‌روزرسانی.
- `/home/claude/work/orig/STRUCTPIN-main`: نسخهٔ مرجع اولیه برای مقایسه (diff). به آن دست نزنید.

## L. هشدارها (workspace قدیمی، نسخه‌های ناقص، جلوگیری از تکرار)
- نسخهٔ GitHub با نام `STRUCTPIN-main-2.zip` قدیمی است و کار Frame3D و زیرساخت آیین‌نامه را ندارد. از آن شروع نکنید.
- هیچ نسخهٔ ZIP جدیدی ساخته نشده است. اگر نیاز به نسخهٔ کامل باشد، فقط با دستور صریح مالک.
- پوشهٔ `src/structpin/space3d/` یک موتور قدیمی و موازی است؛ استفاده نمی‌شود و نباید بدون تصمیم حذف یا با آن ادغام شود.
- کارهای تحلیل (Frame2D، Frame3D و همهٔ گونه‌های حل‌گر، P-Delta، ممیزی، یکپارچگی) تکمیل و تست شده‌اند؛ بازنویسی آن‌ها بدون دلیل ممنوع است.
- زیرساخت `codes/` و `design/steel/` ساختار است و هیچ ضابطه‌ای را اجرا نمی‌کند؛ برای افزودن ضابطه باید ابتدا منبع Verified اضافه شود.
- داده‌های ساختگی تست با `is_test_data=True` علامت خورده‌اند و نباید به داده‌های واقعی تبدیل شوند.
- وضعیت ناسازگار در مستندات: خطوط قدیمی DEVELOPMENT_STATUS (M1، NOT YET EXECUTED، 2D only) Superseded‌اند؛ جملات «هنوز dense» در بخش‌های تاریخی طیف و تاریخچهٔ زمانی مربوط به زمان همان ورودی‌اند. وضعیت معتبر همین سند و بخش‌های آخر DEVELOPMENT_STATUS است.
- Commit، ZIP و Push انجام نشده‌اند.

## M. نگاشت به درخواست‌های مالک
- ۱ هدف: بخش A. ۲ workspace: بخش B. ۳ معماری: B و ARCHITECTURE.md. ۴ قابلیت‌های تأییدشده: C. ۵ تصمیمات: D. ۶ آزمون‌ها: J. ۷ محدودیت‌ها: F. ۸ زیرساخت آیین‌نامه و فولاد: C و F و B. ۹ مباحث و ۲۸۰۰: F و CODE_SOURCES.md. ۱۰ کارهای باقی‌مانده: G. ۱۱ قواعد همکاری: I. ۱۲ نقطه توقف و شروع: E و H. ۱۳ فایل‌ها: K. ۱۴ هشدارها: L.

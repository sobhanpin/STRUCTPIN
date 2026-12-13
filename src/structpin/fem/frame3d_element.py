"""عنصر تیر-ستون فضایی سه‌بعدی (ماتریس سختی ۱۲×۱۲) و تبدیل مختصات.

این ماژول توابع خالص است و هیچ وضعیت سراسری ندارد. ماژول‌های موتور دوبعدی
(frame2d.py و غیره) تغییر نمی‌کنند.

محورهای محلی عضو (دستگاه راست‌گرد):
    x: از گره i به گره j.
    z: مؤلفهٔ عمود بر x از بردار مرجع.
       پیش‌فرض (P1): Z سراسری برای هر عضوی که تصویر افقی آن غیرصفر است؛
       برای عضو قائم دقیق (تصویر افقی در حد گرد کردن ماشین صفر): X سراسری.
       بنابراین تنها ناپیوستگی قاعده، خود تکینگی قائم است؛ هیچ آستانهٔ مهندسی دیگری نیست.
    y = z × x.

درجات آزادی محلی هر گره به ترتیب: [u, v, w, tx, ty, tz]
    u، v، w: انتقال در امتداد x، y، z محلی.
    tx، ty، tz: دوران حول x، y، z محلی.
    خمش در صفحهٔ xy (v و tz) با ممان اینرسی Iz.
    خمش در صفحهٔ xz (w و ty) با ممان اینرسی Iy.
    پیچش (tx) با ثابت J و مدول برشی G = E / (2 (1 + nu)).

نیروهای انتهایی محلی q = k_local · u_local؛ یعنی نیرویی که گره‌ها بر عضو وارد می‌کنند.

ایمنی عددی:
    - نرم‌ها با math.hypot محاسبه می‌شوند (بدون سرریز میانی).
    - بردار مرجع پیش از استفاده نرمال می‌شود؛ بزرگی یا کوچکی مطلق آن اثر ندارد.
    - توان‌ها به‌صورت ضرب محاسبه می‌شوند تا OverflowError خام پایتون رخ ندهد.
    - check_local_stiffness درایه‌های غیرمتناهی و قطرهای صفرشده را رد می‌کند.

فرض‌ها: عضو مستقیم، مقطع منشوری، رفتار خطی، بدون بار بین دو گره، و بدون اثر برشی
تیموشنکو. این فرض‌ها در KNOWN_LIMITATIONS باید ثبت شوند.
"""

import math
from fractions import Fraction

from structpin.fem.linalg import SingularSystemError, solve_dense
from structpin.model.structural_model import ModelError

POLE_TOL = 1e-12
NEAR_VERTICAL_WARN_RATIO = 1e-6
_DEFAULT_REF_VERTICAL = (1.0, 0.0, 0.0)


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a, b):
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def _norm(a):
    """نرم اقلیدسی بدون سرریز میانی (math.hypot)."""
    return math.hypot(*a)


def _exact_perpendicular_direction(p_i, p_j, ref):
    """جهت مؤلفهٔ عمود ref بر محور عضو، با حساب دقیق بدون حذف صفرشونده.

    بردار عضو D = p_j − p_i و ref با اعداد گویای دقیق (Fraction) از مقادیر float ورودی
    ساخته می‌شوند. مؤلفهٔ عمود به‌صورت دقیق c = ref·|D|² − (ref·D)·D محاسبه می‌شود؛
    این مقدار هیچ تفریق تقریبی ندارد، پس جهت آن تا دقت نسبی ماشین درست است حتی وقتی
    ref تقریباً موازی عضو است. تنها پس از محاسبهٔ دقیق به float تبدیل و نرمال می‌شود.

    Raises:
        ModelError: ref دقیقاً موازی محور عضو است (مؤلفهٔ عمود دقیقاً صفر است).
    """
    D = [Fraction(p_j[k]) - Fraction(p_i[k]) for k in range(3)]
    R = [Fraction(v) for v in ref]
    dd = D[0] * D[0] + D[1] * D[1] + D[2] * D[2]
    rd = R[0] * D[0] + R[1] * D[1] + R[2] * D[2]
    c = [R[k] * dd - rd * D[k] for k in range(3)]
    if all(v == 0 for v in c):
        raise ModelError(
            "بردار مرجع دقیقاً موازی محور عضو است و محور محلی z تعریف نمی‌شود"
        )
    m = max(abs(v) for v in c)
    scaled = [float(v / m) for v in c]  # بزرگ‌ترین مؤلفه برابر ±1؛ بدون سرریز
    n = _norm(scaled)
    return tuple(v / n for v in scaled)


def near_vertical_ratio(x):
    """نسبت تصویر افقی محور عضو به طول آن (x یکه است): hypot(x_x, x_y).

    صفر یعنی عضو قائم است؛ مقادیر کوچک یعنی عضو نزدیک قائم است.
    """
    return math.hypot(x[0], x[1])


def is_sign_sensitive(x, ref):
    """آیا علامت محورهای محلی این عضو به انحراف نویزی حساس است؟

    فقط برای عضو با بردار مرجع پیش‌فرض و تصویر افقی در بازهٔ (POLE_TOL, NEAR_VERTICAL_WARN_RATIO)
    True است. با ref صریح کاربر، کنترل با کاربر است و هشدار داده نمی‌شود.
    """
    if ref is not None:
        return False
    s = near_vertical_ratio(x)
    return POLE_TOL < s < NEAR_VERTICAL_WARN_RATIO


def member_axes(p_i, p_j, ref=None):
    """محورهای محلی عضو به‌صورت (x, y, z) بردارهای یکه در مختصات سراسری، و طول عضو.

    Args:
        p_i, p_j: مختصات سراسری دو سر عضو (دنباله‌ای با سه مؤلفهٔ متناهی).
        ref: بردار مرجع اختیاری برای تعیین محور محلی z. None یعنی پیش‌فرض.

    Raises:
        ModelError: مختصات یا بردار مرجع غیرمتناهی، اختلاف مختصات یا طول سرریز،
            طول صفر، یا بردار مرجع صفر/موازی محور عضو.
    """
    d = (p_j[0] - p_i[0], p_j[1] - p_i[1], p_j[2] - p_i[2])
    if not all(math.isfinite(c) for c in d):
        raise ModelError("اختلاف مختصات دو سر عضو از محدودهٔ float64 بیرون است")
    length = _norm(d)
    if not math.isfinite(length):
        raise ModelError("طول عضو از محدودهٔ float64 بیرون است")
    if length == 0.0:
        raise ModelError("طول عضو صفر است")
    x = (d[0] / length, d[1] / length, d[2] / length)

    if ref is None:
        # P1: قاعدهٔ واحد Z. فرم بستهٔ پایدار unit(Z − x_z·x) از 1 − x_z² = s² استفاده می‌کند
        # تا حذف صفرشونده نزدیک قائم رخ ندهد؛ هیچ آستانهٔ PARALLEL روی آن اعمال نمی‌شود.
        s = near_vertical_ratio(x)
        if s > POLE_TOL:
            z = (-x[2] * x[0] / s, -x[2] * x[1] / s, s)
            z_norm = _norm(z)
            z = (z[0] / z_norm, z[1] / z_norm, z[2] / z_norm)
            return x, _cross(z, x), z, length
        # تنها تکینگی واقعی (قائم دقیق در حد گرد کردن): قرارداد X
        ref = _DEFAULT_REF_VERTICAL
    else:
        ref = tuple(ref)
        if len(ref) != 3:
            raise ModelError("بردار مرجع باید سه مؤلفه داشته باشد")
        if not all(math.isfinite(float(v)) for v in ref):
            raise ModelError("مؤلفه‌های بردار مرجع باید متناهی باشند")
        ref = tuple(float(v) for v in ref)

    if _norm(ref) == 0.0:
        raise ModelError("بردار مرجع صفر است")

    # ref صریح: مؤلفهٔ عمود با حساب دقیق (پایدار حتی برای ref نزدیک به موازی)
    z = _exact_perpendicular_direction(p_i, p_j, ref)
    y = _cross(z, x)
    return x, y, z, length


def transformation_12(axes):
    """ماتریس تبدیل ۱۲×۱۲ که u_local = T · u_global را می‌دهد.

    Args:
        axes: سه‌تایی (x, y, z) محورهای محلی به‌صورت بردارهای سراسری.
    """
    R = [list(axes[0]), list(axes[1]), list(axes[2])]
    T = [[0.0] * 12 for _ in range(12)]
    for block in range(4):
        for r in range(3):
            for c in range(3):
                T[3 * block + r][3 * block + c] = R[r][c]
    return T


def element_stiffness_local(E, G, A, Iy, Iz, J, L):
    """ماتریس سختی محلی ۱۲×۱۲ برای DOFهای [u1,v1,w1,tx1,ty1,tz1, u2,v2,w2,tx2,ty2,tz2].

    توان‌ها به‌صورت ضرب محاسبه می‌شوند تا OverflowError پایتون رخ ندهد؛ درایه‌های
    حاصل‌شده از سرریز یا زیرسرریز با check_local_stiffness ارزیابی می‌شوند.
    """
    k = [[0.0] * 12 for _ in range(12)]
    L3 = L * L * L
    L2 = L * L

    # محوری
    ea = E * A / L
    k[0][0] = k[6][6] = ea
    k[0][6] = k[6][0] = -ea

    # پیچشی
    gj = G * J / L
    k[3][3] = k[9][9] = gj
    k[3][9] = k[9][3] = -gj

    # خمش در صفحهٔ xy (v، tz) با Iz
    c = E * Iz
    a = 12.0 * c / L3
    b = 6.0 * c / L2
    cc = 4.0 * c / L
    d = 2.0 * c / L
    block_xy = [
        [a, b, -a, b],
        [b, cc, -b, d],
        [-a, -b, a, -b],
        [b, d, -b, cc],
    ]
    _scatter(k, [1, 5, 7, 11], block_xy)

    # خمش در صفحهٔ xz (w، ty) با Iy؛ علامت جملات متقاطع دوران برای ty معکوس است
    c = E * Iy
    a = 12.0 * c / L3
    b = 6.0 * c / L2
    cc = 4.0 * c / L
    d = 2.0 * c / L
    block_xz = [
        [a, -b, -a, -b],
        [-b, cc, b, d],
        [-a, b, a, b],
        [-b, d, b, cc],
    ]
    _scatter(k, [2, 4, 8, 10], block_xz)

    return k


def check_local_stiffness(k_local, E, G, A, Iy, Iz, J):
    """ارزیابی عددی ماتریس محلی پیش از مونتاژ.

    برای ورودی‌های مثبت، همهٔ درایه‌ها باید متناهی و همهٔ قطرها مثبت باشند. در غیر این
    صورت مقیاس طول یا مقطع با float64 قابل نمایش نیست (سرریز یا زیرسرریز) و ModelError
    پرتاب می‌شود.
    """
    for r in range(12):
        for c in range(12):
            if not math.isfinite(k_local[r][c]):
                raise ModelError(
                    "ماتریس سختی عضو غیرمتناهی است (سرریز در طول، مدول یا مقطع)"
                )
    for i in range(12):
        if not k_local[i][i] > 0.0:
            raise ModelError(
                "ماتریس سختی عضو به صفر زیرسرریز کرده است "
                "(مقیاس طول یا مقطع با float64 قابل نمایش نیست)"
            )


def _scatter(k, indices, block):
    for r, gr in enumerate(indices):
        for c, gc in enumerate(indices):
            k[gr][gc] += block[r][c]


def _matmul(A, B):
    m = len(B)
    p = len(B[0])
    return [[sum(A[i][k] * B[k][j] for k in range(m)) for j in range(p)] for i in range(len(A))]


def _transpose(A):
    return [list(row) for row in zip(*A)]


def _mat_vec(A, v):
    return [sum(a * x for a, x in zip(row, v)) for row in A]


def element_stiffness_global(k_local, T):
    """ماتریس سختی سراسری: Tᵀ · k_local · T."""
    return _matmul(_transpose(T), _matmul(k_local, T))


def consistent_udl_loads_local(qx, qy, qz, L):
    """بار معادل گرهی (هم‌ارز کار) برای بار گسترده‌ی یکنواخت محلی (qx, qy, qz) روی طول L.

    ترتیب DOF محلی: [u1,v1,w1,tx1,ty1,tz1, u2,v2,w2,tx2,ty2,tz2].
    - محوری: u1 = u2 = qx·L/2.
    - عرضی در y (صفحهٔ xy، با θz = dv/dx): v1 = v2 = qy·L/2، tz1 = +qy·L²/12، tz2 = −qy·L²/12.
    - عرضی در z (صفحهٔ xz، با ty = −dw/dx): w1 = w2 = qz·L/2، ty1 = −qz·L²/12، ty2 = +qz·L²/12.
      علامت دوران‌ها از تعریف ty = −dw/dx ناشی می‌شود (فرم هرمیتی θ = dw/dx با تغییر علامت).
    """
    f = [0.0] * 12
    f[0] = f[6] = qx * L / 2.0
    f[1] = f[7] = qy * L / 2.0
    f[5] = qy * L * L / 12.0
    f[11] = -qy * L * L / 12.0
    f[2] = f[8] = qz * L / 2.0
    f[4] = -qz * L * L / 12.0
    f[10] = qz * L * L / 12.0
    return f


def consistent_point_load_local(px, py, pz, a, L):
    """بار معادل گرهی (نیروهای ثابت انتهایی کلاسیک) برای بار متمرکز محلی در فاصلهٔ a از گره ۱.

    b = L − a. ترتیب DOF محلی مانند consistent_udl_loads_local.
    - محوری: u1 = px·b/L، u2 = px·a/L.
    - عرضی y (θz = dv/dx): v1 = py·b²(3a+b)/L³، tz1 = py·a·b²/L²،
      v2 = py·a²(a+3b)/L³، tz2 = −py·a²·b/L².
    - عرضی z (ty = −dw/dx): علامت دوران‌ها معکوس می‌شود:
      w1 = pz·b²(3a+b)/L³، ty1 = −pz·a·b²/L²، w2 = pz·a²(a+3b)/L³، ty2 = +pz·a²·b/L².
    """
    b = L - a
    f = [0.0] * 12
    f[0] = px * b / L
    f[6] = px * a / L
    f[1] = py * b * b * (3.0 * a + b) / (L * L * L)
    f[5] = py * a * b * b / (L * L)
    f[7] = py * a * a * (a + 3.0 * b) / (L * L * L)
    f[11] = -py * a * a * b / (L * L)
    f[2] = pz * b * b * (3.0 * a + b) / (L * L * L)
    f[4] = -pz * a * b * b / (L * L)
    f[8] = pz * a * a * (a + 3.0 * b) / (L * L * L)
    f[10] = pz * a * a * b / (L * L)
    return f


def thermal_load_local(E, alpha, A, Iy, Iz, dT_mean, gy, gz):
    """بار معادل گرهی محلی (۱۲ DOF) برای اثر حرارتی یک عضو منشوری.

    تنش حرارتی σ_T = −E·α·T؛ برای عضو کاملاً مقید:
        N_T  = −E·α·dT_mean·A        (نیروی محوری ثابت؛ کشش مثبت)
        M_z  = +E·α·gy·Iz            (لنگر ثابت حول z؛ خمش در صفحهٔ xy)
        M_y  = −E·α·gz·Iy            (لنگر ثابت حول y؛ خمش در صفحهٔ xz)
    بار معادل f (با q = k·u − f) برای انتهای i: (N_T, M_y, M_z) و برای انتهای j قرینه (منفی).
    ترتیب DOF محلی: [u1,v1,w1,tx1,ty1,tz1, u2,v2,w2,tx2,ty2,tz2].
    """
    N_T = -E * alpha * dT_mean * A
    Mz_T = E * alpha * gy * Iz
    My_T = -E * alpha * gz * Iy
    f = [0.0] * 12
    f[0] = N_T
    f[6] = -N_T
    f[4] = My_T
    f[10] = -My_T
    f[5] = Mz_T
    f[11] = -Mz_T
    return f


LOCAL_DOF_NAMES = ("u", "v", "w", "tx", "ty", "tz")
RELEASE_ENDS = ("i", "j")


def release_index(end, name):
    """شاخص محلی (۰ تا ۱۱) یک DOF انتهای i یا j؛ نام‌های معتبر: u، v، w، tx، ty، tz."""
    if end not in RELEASE_ENDS:
        raise ModelError(f"انتهای آزادسازی باید 'i' یا 'j' باشد؛ مقدار داده‌شده: {end!r}")
    if name not in LOCAL_DOF_NAMES:
        raise ModelError(f"نام DOF محلی نامعتبر: {name!r}؛ مجاز: {', '.join(LOCAL_DOF_NAMES)}")
    return (0 if end == "i" else 6) + LOCAL_DOF_NAMES.index(name)


def _release_label(index):
    return f"{'i' if index < 6 else 'j'}:{LOCAL_DOF_NAMES[index % 6]}"


def condense_releases(k, f, released, member_id):
    """مقاوم‌سازی ایستای DOFهای آزادشده (بدون حذف ساده‌ی سطر و ستون).

    با r = DOFهای آزادشده و f = بقیه: نیروی انتهایی آزادشده صفر است، پس
        u_r = k_rr⁻¹ (f_r − k_rf u_f)،   q_f = k* u_f − f*،
        k* = k_ff − k_fr · k_rr⁻¹ · k_rf،   f* = f_f − k_fr · k_rr⁻¹ · f_r.
    k* و f* با صفرهای ردیف و ستون DOFهای آزادشده برمی‌گردند. اگر k_rr تکین باشد (یعنی
    آزادسازی‌ها یک حرکت صلب سختی‌صفر در خود عضو ایجاد کنند)، ModelError با پیام روشن می‌دهد.
    """
    R = sorted(set(released))
    if not R:
        return k, f
    Fi = [i for i in range(12) if i not in set(R)]
    krr = [[k[r][c] for c in R] for r in R]
    labels = [_release_label(r) for r in R]

    def _solve(vec):
        try:
            return solve_dense(krr, vec)
        except SingularSystemError as exc:
            raise ModelError(
                f"عضو {member_id}: آزادسازی‌های {labels} سختی صفر در یک حرکت صلب خود عضو ایجاد "
                "می‌کنند؛ این آزادسازی‌ها پشتیبانی نمی‌شوند (آزادسازی ترکیبی انتقالی و پیچشی کمتر انتخاب کنید)"
            ) from exc

    sol = {b: _solve([k[r][b] for r in R]) for b in Fi}
    sol_f = _solve([f[r] for r in R])
    k2 = [[0.0] * 12 for _ in range(12)]
    for a in Fi:
        for b in Fi:
            k2[a][b] = k[a][b] - sum(k[a][r] * sol[b][j] for j, r in enumerate(R))
    for a in Fi:
        for b in Fi:
            if b > a:
                avg = 0.5 * (k2[a][b] + k2[b][a])
                k2[a][b] = k2[b][a] = avg
    f2 = [0.0] * 12
    for a in Fi:
        f2[a] = f[a] - sum(k[a][r] * sol_f[j] for j, r in enumerate(R))
    return k2, f2


def geometric_stiffness_local(N, L):
    """ماتریس سختی هندسی سازگار (۱۲×۱۲، محلی) برای نیروی محوری ثابت N؛ کشش مثبت.

    مشتق‌شده از تابع شکل هرمیتی برای جملهٔ N·(dθ/dx)² (فرم استاندارد تیر-ستون):
        k_g = N/(30L) · [[36, 3L, −36, 3L], [3L, 4L², −3L, −L²], [−36, −3L, 36, −3L], [3L, −L², −3L, 4L²]]
    روی DOFهای (v1, tz1, v2, tz2) در صفحهٔ xy و با همان ساختار برای (w1, ty1, w2, ty2) در صفحهٔ xz؛
    در صفحهٔ xz علامت جملات متقاطع دوران به‌دلیل ty = −dw/dx معکوس است.
    علامت: N>0 (کشش) سختی را زیاد و N<0 (فشار) سختی را کم می‌کند. پیچش و اثر محوری بر لنگر بی‌اثر است.
    """
    g = N / (30.0 * L)
    kg = [[0.0] * 12 for _ in range(12)]
    blk_xy = [
        [36.0, 3.0 * L, -36.0, 3.0 * L],
        [3.0 * L, 4.0 * L * L, -3.0 * L, -L * L],
        [-36.0, -3.0 * L, 36.0, -3.0 * L],
        [3.0 * L, -L * L, -3.0 * L, 4.0 * L * L],
    ]
    blk_xz = [
        [36.0, -3.0 * L, -36.0, -3.0 * L],
        [-3.0 * L, 4.0 * L * L, 3.0 * L, -L * L],
        [-36.0, 3.0 * L, 36.0, 3.0 * L],
        [-3.0 * L, -L * L, 3.0 * L, 4.0 * L * L],
    ]
    _scatter(kg, [1, 5, 7, 11], [[g * v for v in row] for row in blk_xy])
    _scatter(kg, [2, 4, 8, 10], [[g * v for v in row] for row in blk_xz])
    return kg


def consistent_mass_local(rho, A, Iy, Iz, L):
    """ماتریس جرم سازگار محلی ۱۲×۱۲ (تیر اویلر-برنولی با اینرسی دورانی و پیچشی).

    - محوری (u): ρAL/6 · [[2,1],[1,2]].
    - پیچشی (tx): ρ(Iy+Iz)L/6 · [[2,1],[1,2]]  (اینرسی قطبی جرمی ρ·I_p، I_p = Iy + Iz).
    - خمشی صفحهٔ xy (v, tz): ρAL/420 · B1 + ρIz/(30L) · R،   B1 = [[156,22L,54,−13L],[22L,4L²,13L,−3L²],[54,13L,156,−22L],[−13L,−3L²,−22L,4L²]]
      و R همان ساختار ماتریس هندسی (با N→ρIz).
    - خمشی صفحهٔ xz (w, ty): همان، با Iy و علامت جملات متقاطع دوران معکوس (ty = −dw/dx).
    ترتیب DOF محلی: [u1,v1,w1,tx1,ty1,tz1, u2,v2,w2,tx2,ty2,tz2].
    """
    m = [[0.0] * 12 for _ in range(12)]
    # محوری
    a = rho * A * L / 6.0
    _scatter(m, [0, 6], [[2.0 * a, a], [a, 2.0 * a]])
    # پیچشی
    t = rho * (Iy + Iz) * L / 6.0
    _scatter(m, [3, 9], [[2.0 * t, t], [t, 2.0 * t]])
    # خمشی
    trans = rho * A * L / 420.0
    b1 = [
        [156.0, 22.0 * L, 54.0, -13.0 * L],
        [22.0 * L, 4.0 * L * L, 13.0 * L, -3.0 * L * L],
        [54.0, 13.0 * L, 156.0, -22.0 * L],
        [-13.0 * L, -3.0 * L * L, -22.0 * L, 4.0 * L * L],
    ]
    rot_xy = [
        [36.0, 3.0 * L, -36.0, 3.0 * L],
        [3.0 * L, 4.0 * L * L, -3.0 * L, -L * L],
        [-36.0, -3.0 * L, 36.0, -3.0 * L],
        [3.0 * L, -L * L, -3.0 * L, 4.0 * L * L],
    ]
    rot_xz = [
        [36.0, -3.0 * L, -36.0, -3.0 * L],
        [-3.0 * L, 4.0 * L * L, 3.0 * L, -L * L],
        [-36.0, 3.0 * L, 36.0, 3.0 * L],
        [-3.0 * L, -L * L, 3.0 * L, 4.0 * L * L],
    ]
    rz = rho * Iz / (30.0 * L)
    ry = rho * Iy / (30.0 * L)
    _scatter(m, [1, 5, 7, 11], [[trans * b1[r][c] + rz * rot_xy[r][c] for c in range(4)] for r in range(4)])
    # صفحهٔ xz: ty = −dw/dx؛ جملات انتقال-دوران (ستون/سطرهایی که دقیقاً یکی از آن‌ها دوران است) علامت معکوس دارند
    b1_xz = [[(-b1[r][c] if ((r in (1, 3)) != (c in (1, 3))) else b1[r][c]) for c in range(4)] for r in range(4)]
    _scatter(m, [2, 4, 8, 10], [[trans * b1_xz[r][c] + ry * rot_xz[r][c] for c in range(4)] for r in range(4)])
    return m


def local_end_actions(k_local, T, u_global):
    """نیروهای انتهایی محلی q = k_local · (T · u_global) برای ۱۲ درجه آزادی عضو."""
    u_local = _mat_vec(T, u_global)
    return _mat_vec(k_local, u_local)

"""تحلیل تاریخچهٔ زمانی دینامیکی خطی قاب فضایی Frame3D (تحریک شتاب پایه، روش Newmark).

معادلهٔ حرکت (u نسبت به پایه، همه درجات آزادی شش‌گانه):
    M ü + C u̇ + K u = −M r a_g(t)
    r_d: بردار تک‌واحد در مؤلفه‌های انتقالی جهت d روی همهٔ گره‌ها؛ a_d(t): شتاب زمین در جهت d.
    مؤلفه‌های X، Y و Z هم‌زمان با هم اعمال می‌شوند؛ بردار نیرو F(t) = −Σ_d M r_d a_d(t).

روش عددی: Newmark با شتاب متوسط، β = 1/4 و γ = 1/2 (پایدار بی‌قیدوشرط برای سیستم خطی).
میرایی: Rayleigh، C = α M + β_R K (α = rayleigh_mass، β_R = rayleigh_stiffness؛ نام‌ها عمداً با
β نیوم‌مارک متفاوت‌اند). α = 2ξω₁ω₂/(ω₁+ω₂)، β_R = 2ξ/(ω₁+ω₂).
اگر دو فرکانس هدف (Hz) داده نشود، ω₁ نخستین فرکانس مودال و ω₂ نخستین فرکانس **متمایز** بعدی
(در ۱۲ مود اول) گرفته می‌شود؛ مودهای تکراری (مثلاً خمش Y و Z در مقطع متقارن) یک هدف می‌دهند.

ورودی:
    GroundMotion: گام زمانی dt (s) مشترک، شتاب هر مؤلفه (m/s² یا g؛ g = 9.80665 m/s²) با طول یکسان.
    u0، v0 (اختیاری): جابه‌جایی و سرعت اولیهٔ {node: 6-tuple}؛ پیش‌فرض صفر. مقدار غیرصفر در
    درجهٔ مقیّد خطا است.

خروجی (TimeHistoryResults): برای هر گام زمانی (شامل t = 0):
    جابه‌جایی، سرعت، شتاب نسبی، شتاب مطلق گره‌ها؛ واکنش‌های تکیه‌گاهی؛ نیروهای انتهایی اعضا
    (N، Vy، Vz، T، My، Mz) در دو انتها (i و j)؛ و بیشینه/کمینه هر مؤلفه با زمان وقوع آن.
    نتایج هر گام به‌صورت هم‌زمان حفظ می‌شوند؛ ترکیب SRSS یا CQC استفاده نمی‌شود.

قرارداد علامت:
    جابه‌جایی و سرعت و شتاب نسبی: نسبت به پایهٔ مقیّد.
    واکنش تکیه‌گاهی: نیرویی که تکیه‌گاه بر سازه وارد می‌کند؛ R = M ü_مطلق + C u̇ + K u در سطرهای مقیّد
    (همان قرارداد حل‌گر استاتیکی).
    نیروهای داخلی: همان قرارداد internal_forces_3d (N(0) = −q_i[0] و غیره).

استفاده از موتور موجود: مونتاژ سختی و بار عضو از frame3d.assemble_space_frame_stiffness،
ماتریس جرم از frame3d_modal.assemble_mass_matrix، تحلیل مودال برای میرایی از solve_space_frame_modal،
و نیروهای داخلی از internal_forces_3d.member_internal_forces_3d. کد این موارد کپی نشده است.

فرض‌ها و محدودیت‌های نسخهٔ اول (مستند):
    - خطی: مصالح و هندسه خطی؛ بدون P-Delta و بدون اثر تنش اولیه.
    - پایه‌های همه‌جا یکنواخت: همهٔ تکیه‌گاه‌ها با یک شتاب زمین حرکت می‌کنند. نشست یا حرکت
      تفاضلی تکیه‌گاه‌ها پشتیبانی نمی‌شود.
    - آزادسازی انتهای اعضا (End Release) پشتیبانی نمی‌شود و در مدل وجود نداشته باشد (خطا می‌دهد).
    - بارهای استاتیکی (گره‌ای، گسترده، متمرکز، حرارتی) در مدل تاریخچه زمانی مجازند؛ اگر در مدل
      باشند خطا می‌دهند تا نادیده گرفته نشوند.
    - جرم فقط از ρ مصالح و هندسهٔ مقطع می‌آید؛ جرم‌های متمرکز یا غیرسازه‌ای پشتیبانی نمی‌شوند.
    - میرایی Rayleigh و گام زمانی: گام زمانی باید برای مودهای مورد نظر کوچک باشد. این ماژول
      مودهای بالاتر را برای کفایت dt بررسی نمی‌کند؛ هشدار فقط بر اساس T₁ داده می‌شود. کنترل همگرایی
      با کوچک‌کردن dt بر عهدهٔ کاربر است (تست همگرایی در سطح مدل وجود دارد).
    - مودهای محوری بالاتر از مودهای خمشی‌اند؛ برای پاسخ محوری گام زمانی باید ~۱/۲۰ دورهٔ مود محوری
      مورد نظر باشد. تحریک پله‌ای در گام زمانی درشت، مودهای بالای نرم‌نشده تولید می‌کند.
    - حل دستگاه‌ها با ماتریس‌های متراکم و Cholesky در Python خالص است؛ برای مدل‌های بزرگ زمان و
      حافظهٔ اجرا زیاد است (حدود ۲۴ بایت برای هر مقدار عددی ذخیره‌شده، به‌علاوهٔ سربار Python).

خطاها:
    ModelError            مدل نامعتبر، جرم یا ماتریس نامعتبر، بار/آزادسازی/حرارت در مدل، یا ورودی‌های
                          ناسازگار (u0/v0 در درجهٔ مقیّد).
    SpaceMechanismError   ناپایداری (قیود ناکافی، سختی آزاد معین مثبت نیست).
    ValueError            ورودی عددی نامعتبر (dt، میرایی، فرکانس‌ها، طول رکورد، جهت، واحد).
"""

import math
from dataclasses import dataclass, field, replace

from structpin.fem.frame3d import (
    DOF_PER_NODE,
    SpaceFrameResults,
    SpaceMechanismError,
    _restrained_dofs,
    assemble_space_frame_stiffness,
    dof_label,
)
from structpin.fem.frame3d_element import local_end_actions
from structpin.fem.frame3d_section_forces import section_forces as _section_forces
from structpin.fem.sparse_linalg import SparseCholesky, sparse_matvec
from structpin.fem.linalg import SingularSystemError
from structpin.fem.frame3d_modal import assemble_mass_matrix, solve_space_frame_modal
from structpin.fem.internal_forces_3d import member_internal_forces_3d
from structpin.model.structural_model import ModelError

G_ACCEL = 9.80665          # m/s² (شتاب ثقل استاندارد؛ تبدیل رکورد برحسب g)
NEWMARK_BETA = 0.25        # شتاب متوسط ثابت
NEWMARK_GAMMA = 0.5
DIRECTIONS = {"X": 0, "Y": 1, "Z": 2}
NODE_COMPONENTS = ("UX", "UY", "UZ", "RX", "RY", "RZ")
MEMBER_COMPONENTS = ("N", "Vy", "Vz", "T", "My", "Mz")
_DEFAULT_DAMPING_SEARCH_MODES = 12   # برای یافتن دو فرکانس متمایز پیش‌فرض Rayleigh
_DISTINCT_TOL = 1e-6
_PIVOT_TOL = 1e-12         # آستانهٔ نسبی پیوت Cholesky پس از مقیاس‌بندی قطری (ماتریس مقیاس‌شده، قطر ۱)


# ----------------------------------------------------------------------------- ورودی زلزله

@dataclass(frozen=True)
class GroundMotion:
    """رکورد شتاب زمین چندمؤلفه‌ای با گام زمانی مشترک.

    dt: گام زمانی (s)، مثبت و متناهی.
    records: {'X'|'Y'|'Z': sequence}؛ همه با طول یکسان ≥ ۲ نمونه. مقادیر در واحد unit.
    unit: 'm/s2' یا 'g'. مقادیر داخلی همیشه به m/s² تبدیل می‌شوند (accelerations).
    """
    dt: float
    records: dict
    unit: str = "m/s2"
    accelerations: dict = field(init=False, repr=False, compare=False, default_factory=dict)

    def __post_init__(self):
        dt = self.dt
        if isinstance(dt, bool) or not isinstance(dt, (int, float)) or not (math.isfinite(dt) and dt > 0.0):
            raise ValueError(f"گام زمانی dt باید عدد مثبت متناهی باشد؛ مقدار داده‌شده: {dt!r}")
        if self.unit not in ("m/s2", "g"):
            raise ValueError(f"واحد شتاب باید 'm/s2' یا 'g' باشد؛ مقدار داده‌شده: {self.unit!r}")
        if not isinstance(self.records, dict) or not self.records:
            raise ValueError("حداقل یک مؤلفهٔ شتاب (X، Y یا Z) لازم است")
        for d in self.records:
            if d not in DIRECTIONS:
                raise ValueError(f"جهت نامعتبر {d!r}؛ مجاز: X، Y، Z")
        lengths = set()
        si = {}
        factor = G_ACCEL if self.unit == "g" else 1.0
        for d, series in self.records.items():
            try:
                values = [float(v) for v in series]
            except (TypeError, ValueError) as exc:
                raise ValueError(f"رکورد مؤلفهٔ {d} باید دنباله‌ای از عدد باشد") from exc
            if any(not math.isfinite(v) for v in values):
                raise ValueError(f"رکورد مؤلفهٔ {d} شامل مقدار غیرمتناهی است")
            lengths.add(len(values))
            si[d] = tuple(v * factor for v in values)
        if len(lengths) != 1:
            raise ValueError(f"طول رکوردهای مؤلفه‌ها باید یکسان باشد؛ طول‌های داده‌شده: {sorted(lengths)}")
        if lengths.pop() < 2:
            raise ValueError("هر رکورد باید حداقل ۲ نمونه داشته باشد")
        object.__setattr__(self, "accelerations", si)

    @property
    def n_samples(self):
        return len(next(iter(self.accelerations.values())))

    @property
    def directions(self):
        return tuple(d for d in ("X", "Y", "Z") if d in self.accelerations)


# ----------------------------------------------------------------------------- جبر خطی

def _check_square(A, n, what):
    if len(A) != n or any(len(row) != n for row in A):
        raise ValueError(f"{what} باید ماتریس {n}×{n} باشد")
    for row in A:
        for v in row:
            if not math.isfinite(v):
                raise ValueError(f"{what} شامل مقدار غیرمتناهی است")


def _matvec(A, x):
    return [sum(row[j] * x[j] for j in range(len(x))) for row in A]


def _factor_spd(A, on_pivot_error):
    """Cholesky با مقیاس‌بندی قطری (D A D با قطر یکه). بازمی‌گرداند (L, d).

    on_pivot_error(i) استثنای مناسب را برای اندیس i می‌سازد (مثلاً برای DOF با برچسب گره/مؤلفه).
    """
    n = len(A)
    d = []
    for i in range(n):
        aii = A[i][i]
        if not (math.isfinite(aii) and aii > 0.0):
            raise on_pivot_error(i)
        d.append(1.0 / math.sqrt(aii))
    S = [[d[i] * A[i][j] * d[j] for j in range(n)] for i in range(n)]
    L = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(i + 1):
            acc = S[i][j] - sum(L[i][k] * L[j][k] for k in range(j))
            if i == j:
                if not acc > _PIVOT_TOL:
                    raise on_pivot_error(i)
                L[i][i] = math.sqrt(acc)
            else:
                L[i][j] = acc / L[j][j]
    return L, d


def _factor_solve(factor, b):
    L, d = factor
    n = len(L)
    y = [d[i] * b[i] for i in range(n)]
    z = [0.0] * n
    for i in range(n):
        z[i] = (y[i] - sum(L[i][k] * z[k] for k in range(i))) / L[i][i]
    w = [0.0] * n
    for i in reversed(range(n)):
        w[i] = (z[i] - sum(L[k][i] * w[k] for k in range(i + 1, n))) / L[i][i]
    return [d[i] * w[i] for i in range(n)]


# ----------------------------------------------------------------------------- Newmark

def newmark_average_acceleration(M, C, K, forces, dt, u0, v0):
    """انتگرال‌گیری Newmark شتاب متوسط برای M ü + C u̇ + K u = F_k.

    M، C، K: ماتریس‌های متراکم n×n (M و K متقارن معین مثبت؛ C متقارن).
    forces: دنباله‌ای از N بردار نیرو (هر کدام طول n) در t_k = k·dt، k = 0..N−1.
    u0، v0: بردارهای اولیه (طول n). شتاب اولیه از تعادل در t = 0 به دست می‌آید.

    Returns: (U, V, A) فهرست‌هایی به طول N از بردارهای جابه‌جایی، سرعت و شتاب.
    """
    n = len(M)
    if not n:
        raise ValueError("ماتریس‌ها خالی‌اند")
    if not (isinstance(dt, (int, float)) and math.isfinite(dt) and dt > 0.0):
        raise ValueError("dt باید عدد مثبت متناهی باشد")
    _check_square(M, n, "ماتریس جرم")
    _check_square(C, n, "ماتریس میرایی")
    _check_square(K, n, "ماتریس سختی")
    if len(forces) < 1 or any(len(f) != n for f in forces):
        raise ValueError("هر بردار نیرو باید طول n داشته باشد")
    if len(u0) != n or len(v0) != n:
        raise ValueError("بردارهای اولیه باید طول n داشته باشند")

    beta, gamma = NEWMARK_BETA, NEWMARK_GAMMA
    a1 = 1.0 / (beta * dt * dt)
    a2 = 1.0 / (beta * dt)
    a3 = 1.0 / (2.0 * beta) - 1.0
    a4 = gamma / (beta * dt)
    a5 = gamma / beta - 1.0
    a6 = dt * (gamma / (2.0 * beta) - 1.0)

    def pivot_error_mass(i):
        return ModelError(f"ماتریس جرم آزاد معین مثبت نیست (درجهٔ آزاد شمارهٔ {i})")

    def pivot_error_keff(i):
        return SpaceMechanismError(
            f"ماتریس مؤثر Newmark معین مثبت نیست (درجهٔ آزاد شمارهٔ {i})؛ "
            "سختی یا جرم یا میرایی نامعتبر است",
            model_name="time-history",
        )

    f_mass = _factor_spd(M, pivot_error_mass)
    Keff = [[K[i][j] + a4 * C[i][j] + a1 * M[i][j] for j in range(n)] for i in range(n)]
    f_keff = _factor_spd(Keff, pivot_error_keff)

    u = [float(x) for x in u0]
    v = [float(x) for x in v0]
    Cv = _matvec(C, v)
    Ku = _matvec(K, u)
    rhs0 = [forces[0][i] - Cv[i] - Ku[i] for i in range(n)]
    acc = _factor_solve(f_mass, rhs0)

    U, V, A = [u], [v], [acc]
    for k in range(len(forces) - 1):
        q1 = [a1 * u[j] + a2 * v[j] + a3 * acc[j] for j in range(n)]
        q2 = [a4 * u[j] + a5 * v[j] + a6 * acc[j] for j in range(n)]
        Mq1 = _matvec(M, q1)
        Cq2 = _matvec(C, q2)
        p = [forces[k + 1][i] + Mq1[i] + Cq2[i] for i in range(n)]
        u_new = _factor_solve(f_keff, p)
        acc_new = [a1 * (u_new[j] - u[j]) - a2 * v[j] - a3 * acc[j] for j in range(n)]
        v_new = [v[j] + dt * ((1.0 - gamma) * acc[j] + gamma * acc_new[j]) for j in range(n)]
        u, v, acc = u_new, v_new, acc_new
        U.append(u)
        V.append(v)
        A.append(acc)
    return U, V, A


# ----------------------------------------------------------------------------- نتایج

@dataclass(frozen=True)
class TimeHistoryResults:
    t: tuple
    dt: float
    directions: tuple
    damping: float
    rayleigh_mass: float        # α
    rayleigh_stiffness: float   # β_R
    damping_omega: tuple        # (ω₁, ω₂) rad/s، فرکانس‌های هدف Rayleigh
    node_ids: tuple
    displacements: dict         # nid -> [6-tuple per step] (نسبی به پایه)
    velocities: dict            # nid -> [6-tuple per step]
    accelerations: dict         # nid -> [6-tuple per step] (نسبی)
    absolute_accelerations: dict  # nid -> [6-tuple per step] (مطلق)
    reactions: dict             # nid (مقیّد) -> [6-tuple per step]
    member_end_forces: dict     # mid -> {'i': [6-tuple per step], 'j': [6-tuple per step]} (N, Vy, Vz, T, My, Mz)
    extrema: dict               # کمیت -> {موجودیت: {مؤلفه: {max, t_max, min, t_min}}}
    warnings: tuple = ()
    section_forces: object = None   # dict mid -> SectionForceSeries اگر section_positions داده شده باشد


def _series_extrema(series, names, t):
    """series: [tuple per step]؛ برای هر مؤلفه بیشینه و کمینه با زمان وقوع."""
    out = {}
    for c, name in enumerate(names):
        values = [row[c] for row in series]
        kmax = max(range(len(values)), key=lambda k: values[k])
        kmin = min(range(len(values)), key=lambda k: values[k])
        out[name] = {"max": values[kmax], "t_max": t[kmax], "min": values[kmin], "t_min": t[kmin]}
    return out


def _check_model_for_time_history(model, allow_releases=False):
    if model.nodal_loads:
        raise ModelError("تحلیل تاریخچه زمانی: بار گره‌ای استاتیکی در مدل مجاز نیست (فقط تحریک پایه)")
    if model.member_udls:
        raise ModelError("تحلیل تاریخچه زمانی: بار گسترده روی عضو در مدل مجاز نیست (فقط تحریک پایه)")
    if model.member_points:
        raise ModelError("تحلیل تاریخچه زمانی: بار متمرکز روی عضو در مدل مجاز نیست (فقط تحریک پایه)")
    if model.member_thermals:
        raise ModelError("تحلیل تاریخچه زمانی: بار حرارتی در مدل مجاز نیست (فقط تحریک پایه)")
    if model.member_releases and not allow_releases:
        raise ModelError(
            "تحلیل تاریخچه زمانی: End Release پشتیبانی نمی‌شود؛ آزادسازی‌ها را از مدل حذف کنید"
        )


def _rayleigh_coefficients(damping, omega1, omega2):
    if omega1 == omega2:
        raise ValueError("دو فرکانس هدف Rayleigh باید متمایز باشند")
    alpha = 2.0 * damping * omega1 * omega2 / (omega1 + omega2)
    beta_r = 2.0 * damping / (omega1 + omega2)
    return alpha, beta_r


def _diag(A, d):
    """A_dd برای ماتریس متراکم (لیست سطرها) یا پراکنده (لیست دیکشنری‌ها)."""
    row = A[d]
    return row.get(d, 0.0) if isinstance(row, dict) else row[d]


def _row_dot(A, d, vec):
    """(A v)_d؛ برای متراکم همان عبارت قبلی (ترتیب جمع حفظ شده)."""
    row = A[d]
    if isinstance(row, dict):
        return sum(v * vec[j] for j, v in row.items())
    return sum(row[j] * vec[j] for j in range(len(vec)))


def _rows_combine(terms):
    """ترکیب خطی ماتریس‌های پراکنده: Σ c·A (هر term = (c, rows))."""
    n = len(terms[0][1])
    out = [dict() for _ in range(n)]
    for c, rows in terms:
        for i, row in enumerate(rows):
            target = out[i]
            for j, v in row.items():
                target[j] = target.get(j, 0.0) + c * v
    return out


def newmark_average_acceleration_sparse(M, C, K, forces, dt, u0, v0, f_mass=None):
    """نسخهٔ پراکندهٔ newmark_average_acceleration؛ ماتریس مؤثر یک‌بار تجزیه و در همه گام‌ها استفاده می‌شود.

    M, C, K: لیست دیکشنری‌های پراکنده (ماتریس‌های کاهش‌یافته‌ی DOFهای آزاد).
    f_mass: SparseCholesky از M (اختیاری؛ در صورت None ساخته می‌شود).
    """
    n = len(M)
    if not n:
        raise ValueError("ماتریس‌ها خالی‌اند")
    if not (isinstance(dt, (int, float)) and math.isfinite(dt) and dt > 0.0):
        raise ValueError("dt باید عدد مثبت متناهی باشد")
    if len(forces) < 1 or any(len(f) != n for f in forces):
        raise ValueError("هر بردار نیرو باید طول n داشته باشد")
    if len(u0) != n or len(v0) != n:
        raise ValueError("بردارهای اولیه باید طول n داشته باشند")

    beta, gamma = NEWMARK_BETA, NEWMARK_GAMMA
    a1 = 1.0 / (beta * dt * dt)
    a2 = 1.0 / (beta * dt)
    a3 = 1.0 / (2.0 * beta) - 1.0
    a4 = gamma / (beta * dt)
    a5 = gamma / beta - 1.0
    a6 = dt * (gamma / (2.0 * beta) - 1.0)

    Keff = _rows_combine([(1.0, K), (a4, C), (a1, M)])
    f_keff = SparseCholesky(Keff)                  # تجزیهٔ واحد برای همهٔ گام‌ها
    if f_mass is None:
        f_mass = SparseCholesky(M)

    u = [float(x) for x in u0]
    v = [float(x) for x in v0]
    Cv = sparse_matvec(C, v)
    Ku = sparse_matvec(K, u)
    rhs0 = [forces[0][i] - Cv[i] - Ku[i] for i in range(n)]
    acc = f_mass.solve(rhs0)

    U, V, A = [u], [v], [acc]
    for k in range(len(forces) - 1):
        q1 = [a1 * u[j] + a2 * v[j] + a3 * acc[j] for j in range(n)]
        q2 = [a4 * u[j] + a5 * v[j] + a6 * acc[j] for j in range(n)]
        Mq1 = sparse_matvec(M, q1)
        Cq2 = sparse_matvec(C, q2)
        p = [forces[k + 1][i] + Mq1[i] + Cq2[i] for i in range(n)]
        u_new = f_keff.solve(p)
        acc_new = [a1 * (u_new[j] - u[j]) - a2 * v[j] - a3 * acc[j] for j in range(n)]
        v_new = [v[j] + dt * ((1.0 - gamma) * acc[j] + gamma * acc_new[j]) for j in range(n)]
        u, v, acc = u_new, v_new, acc_new
        U.append(u)
        V.append(v)
        A.append(acc)
    return U, V, A


def solve_space_frame_time_history(model, ground_motion, damping=0.05,
                                   damping_frequencies_hz=None, u0=None, v0=None,
                                   section_positions=None, allow_releases=False, solver="dense"):
    """تحلیل تاریخچهٔ زمانی دینامیکی خطی Frame3D تحت تحریک شتاب پایه.

    ground_motion: GroundMotion.
    damping: نسبت میرایی ξ در [0, 1)؛ پیش‌فرض ۵٪.
    damping_frequencies_hz: (f₁, f₂) به Hz برای Rayleigh؛ None یعنی مودهای ۱ و ۲ مدل.
    u0, v0: {node_id: 6-tuple} اولیه (پیش‌فرض صفر).

    Returns: TimeHistoryResults.
    """
    if not isinstance(ground_motion, GroundMotion):
        raise ValueError("ground_motion باید از نوع GroundMotion باشد")
    if section_positions is not None:
        positions = tuple(section_positions)
        if not positions:
            raise ValueError("section_positions نباید خالی باشد")
        for p in positions:
            if not (isinstance(p, (int, float)) and math.isfinite(p) and 0.0 <= p <= 1.0):
                raise ValueError(f"موقعیت مقطع باید عدد در [0, 1] باشد؛ مقدار داده‌شده: {p!r}")
    else:
        positions = None
    if not (isinstance(damping, (int, float)) and math.isfinite(damping) and 0.0 <= damping < 1.0):
        raise ValueError("نسبت میرایی باید در بازهٔ [0, 1) باشد")

    if solver not in ("dense", "sparse"):
        raise ValueError(f"solver باید 'dense' یا 'sparse' باشد؛ مقدار داده‌شده: {solver!r}")
    use_sparse = solver == "sparse"
    errors = model.validate()
    if errors:
        raise ModelError("; ".join(errors))
    _check_model_for_time_history(model, allow_releases=allow_releases)

    # --- ماتریس‌های کامل از موتور موجود ---
    node_ids, K_full, F_elem, element_cache, _axis = assemble_space_frame_stiffness(model, sparse=use_sparse)
    # جرم با همان تقلیل Guyan آزادسازی‌ها که مودها و سختی (k_eff عضوها) را سازگار می‌کند
    M_full, node_ids_m = assemble_mass_matrix(model, condense_releases=allow_releases, sparse=use_sparse)
    if list(node_ids) != list(node_ids_m):
        raise ModelError("ترتیب گره‌ها در مونتاژ سختی و جرم متفاوت است")
    ndof = DOF_PER_NODE * len(node_ids)
    pos = {nid: k for k, nid in enumerate(node_ids)}

    def gdofs(nid):
        base = DOF_PER_NODE * pos[nid]
        return [base + k for k in range(DOF_PER_NODE)]

    if not model.restraints:
        raise SpaceMechanismError(
            f"model '{model.name}' is unstable: no restraints defined (rigid body motion)",
            model_name=model.name,
        )
    restrained = _restrained_dofs(model, gdofs)
    # DOFهای بی‌اتصال (سختی و جرم صفر، مثلاً دوران گرهٔ میانی وقتی هر دو عضو آن مفصل‌دارند) هیچ
    # معادله‌ای ندارند و صفر می‌مانند؛ DOF با جرم بدون سختی خطاست (همان قاعدهٔ مودال).
    inactive = set()
    for d in range(ndof) if allow_releases else ():   # مسیر پیش‌فرض (بدون آزادسازی) بدون تغییر می‌ماند
        if d in restrained:
            continue
        if _diag(K_full, d) == 0.0 and _diag(M_full, d) == 0.0:
            inactive.add(d)
        elif _diag(K_full, d) == 0.0:
            nid, comp = dof_label(node_ids, d)
            raise ModelError(
                f"تحلیل تاریخچه زمانی: DOF گرهٔ {nid} ({comp}) جرم دارد ولی سختی ندارد"
            )
    free = [d for d in range(ndof) if d not in restrained and d not in inactive]
    if not free:
        raise ModelError("تحلیل تاریخچه زمانی: همهٔ درجات آزادی مقیّدند؛ پاسخ دینامیکی وجود ندارد")

    # --- ماتریس‌های آزاد و تشخیص خطا با برچسب گره/مؤلفه ---
    def label_error_stiffness(i):
        nid, comp = dof_label(node_ids, free[i])
        return SpaceMechanismError(
            f"model '{model.name}' is unstable (time-history): گرهٔ {nid}، مؤلفهٔ {comp} "
            "سختی متصل ندارد یا قیود کافی نیست",
            model_name=model.name, node=nid, component=comp, definitive=False,
        )

    def label_error_mass(i):
        nid, comp = dof_label(node_ids, free[i])
        return ModelError(
            f"تحلیل تاریخچه زمانی: جرم درجهٔ آزاد گرهٔ {nid}، مؤلفهٔ {comp} صفر یا منفی است؛ "
            "جرم مصالح یا مقطع کافی نیست"
        )

    f_mass_sparse = None
    if use_sparse:
        pos_free = {d: k for k, d in enumerate(free)}
        Kff = [{pos_free[j]: v for j, v in K_full[i].items() if j in pos_free} for i in free]
        Mff = [{pos_free[j]: v for j, v in M_full[i].items() if j in pos_free} for i in free]
        try:
            SparseCholesky(Kff)                    # تشخیص ناپایداری (سختی آزاد معین مثبت)
        except SingularSystemError as exc:
            raise label_error_stiffness(exc.dof) from exc
        try:
            f_mass_sparse = SparseCholesky(Mff)    # جرم معین مثبت
        except SingularSystemError as exc:
            raise label_error_mass(exc.dof) from exc
    else:
        Kff = [[K_full[i][j] for j in free] for i in free]
        Mff = [[M_full[i][j] for j in free] for i in free]
        _factor_spd(Kff, label_error_stiffness)   # تشخیص ناپایداری (سختی آزاد معین مثبت)
        _factor_spd(Mff, label_error_mass)        # جرم معین مثبت

    # --- میرایی Rayleigh ---
    warnings = []
    if damping_frequencies_hz is None:
        modal = solve_space_frame_modal(model, n_modes=_DEFAULT_DAMPING_SEARCH_MODES,
                                        allow_releases=allow_releases, solver=solver)
        if len(modal.omega) < 2:
            raise ModelError("تحلیل تاریخچه زمانی: برای میرایی پیش‌فرض دو مود آزاد لازم است")
        omega1 = modal.omega[0]
        # دو فرکانس متمایز: مودهای تکراری (مثلاً خمش Y و Z در مقطع متقارن) تنها یک هدف می‌دهند
        distinct = [w for w in modal.omega[1:] if w > omega1 * (1.0 + _DISTINCT_TOL)]
        if not distinct:
            raise ModelError(
                "تحلیل تاریخچه زمانی: در "
                f"{_DEFAULT_DAMPING_SEARCH_MODES} مود اول دو فرکانس متمایز برای میرایی Rayleigh یافت نشد؛ "
                "damping_frequencies_hz را صریح وارد کنید"
            )
        omega2 = distinct[0]
        f_src = "modal"
    else:
        fs = list(damping_frequencies_hz)
        if len(fs) != 2 or any(not (isinstance(f, (int, float)) and math.isfinite(f) and f > 0.0) for f in fs):
            raise ValueError("damping_frequencies_hz باید دو عدد مثبت متناهی (Hz) باشد")
        omega1, omega2 = 2.0 * math.pi * fs[0], 2.0 * math.pi * fs[1]
        f_src = "given"
    if not (math.isfinite(omega1) and omega1 > 0.0 and math.isfinite(omega2) and omega2 > 0.0):
        raise ValueError("فرکانس‌های Rayleigh نامعتبرند")
    alpha, beta_r = _rayleigh_coefficients(damping, omega1, omega2)   # متقارن نسبت به ω₁ و ω₂

    if use_sparse:
        Cff = _rows_combine([(alpha, Mff), (beta_r, Kff)])
    else:
        Cff = [[alpha * Mff[i][j] + beta_r * Kff[i][j] for j in range(len(free))] for i in range(len(free))]

    # --- ورودی‌های اولیه ---
    def initial_vector(src, name):
        vec = [0.0] * ndof
        if src is None:
            return vec
        for nid, comps in src.items():
            if nid not in pos:
                raise ModelError(f"{name}: گرهٔ {nid} وجود ندارد")
            if len(comps) != DOF_PER_NODE or any(not math.isfinite(c) for c in comps):
                raise ValueError(f"{name}: گرهٔ {nid} باید شش مؤلفهٔ متناهی داشته باشد")
            for k, c in enumerate(comps):
                vec[gdofs(nid)[k]] = float(c)
        for d in restrained:
            if vec[d] != 0.0:
                nid, comp = dof_label(node_ids, d)
                raise ModelError(f"{name}: مقدار اولیهٔ غیرصفر در درجهٔ مقیّد گرهٔ {nid} ({comp}) مجاز نیست")
        return vec

    u_full0 = initial_vector(u0, "u0")
    v_full0 = initial_vector(v0, "v0")

    # --- بار زلزله: F(t) = −Σ_d (M r_d) a_d(t) روی DOFهای آزاد ---
    n_samples = ground_motion.n_samples
    dt = ground_motion.dt
    influence = {}
    for d in ground_motion.directions:
        c = DIRECTIONS[d]
        r = [0.0] * ndof
        for nid in node_ids:
            r[gdofs(nid)[c]] = 1.0
        Mr = sparse_matvec(M_full, r) if use_sparse else _matvec(M_full, r)
        influence[d] = (r, Mr)
    forces = []
    for k in range(n_samples):
        f = [0.0] * len(free)
        for d in ground_motion.directions:
            Mr = influence[d][1]
            a = ground_motion.accelerations[d][k]
            for idx, dof in enumerate(free):
                f[idx] -= Mr[dof] * a
        forces.append(f)

    if use_sparse:
        U_f, V_f, A_f = newmark_average_acceleration_sparse(
            Mff, Cff, Kff, forces, dt,
            [u_full0[d] for d in free], [v_full0[d] for d in free], f_mass=f_mass_sparse,
        )
    else:
        U_f, V_f, A_f = newmark_average_acceleration(
            Mff, Cff, Kff, forces, dt,
            [u_full0[d] for d in free], [v_full0[d] for d in free],
        )

    # --- بازسازی درجات کامل در هر گام و خروجی‌ها ---
    t = tuple(k * dt for k in range(n_samples))
    omega_pair = (omega1, omega2)
    rel_u, rel_v, rel_a, abs_a, reac = {}, {}, {}, {}, {}
    for nid in node_ids:
        rel_u[nid], rel_v[nid], rel_a[nid], abs_a[nid] = [], [], [], []
    for nid in node_ids:
        if any(d in restrained for d in gdofs(nid)):
            reac[nid] = []

    member_forces = {mid: {"i": [], "j": []} for mid in model.members}
    member_ids = list(model.members)

    for k in range(n_samples):
        u_full = [0.0] * ndof
        v_full = [0.0] * ndof
        a_rel_full = [0.0] * ndof
        for idx, dof in enumerate(free):
            u_full[dof] = U_f[k][idx]
            v_full[dof] = V_f[k][idx]
            a_rel_full[dof] = A_f[k][idx]
        a_abs_full = list(a_rel_full)
        for d in ground_motion.directions:
            r = influence[d][0]
            a = ground_motion.accelerations[d][k]
            for dof in range(ndof):
                if r[dof] != 0.0:
                    a_abs_full[dof] += r[dof] * a

        for nid in node_ids:
            g = gdofs(nid)
            rel_u[nid].append(tuple(u_full[d] for d in g))
            rel_v[nid].append(tuple(v_full[d] for d in g))
            rel_a[nid].append(tuple(a_rel_full[d] for d in g))
            abs_a[nid].append(tuple(a_abs_full[d] for d in g))

        # واکنش‌های مقیّد: R = M a_مطلق + C v + K u در سطرهای مقیّد (C = αM + β_R K)
        for nid in reac:
            g = gdofs(nid)
            comps = []
            for d in g:
                if d in restrained:
                    Ma = _row_dot(M_full, d, a_abs_full)
                    Mv = _row_dot(M_full, d, v_full)
                    Kv = _row_dot(K_full, d, v_full)
                    Ku = _row_dot(K_full, d, u_full)
                    comps.append(Ma + alpha * Mv + beta_r * Kv + Ku)
                else:
                    comps.append(0.0)
            reac[nid].append(tuple(comps))

        # نیروهای انتهایی اعضا با قرارداد internal_forces_3d (q = k·T·u، بدون بار عضو)
        member_end = {}
        for mid in member_ids:
            dofs, k_eff, T, _fl = element_cache[mid]
            ue = [u_full[d] for d in dofs]
            q = local_end_actions(k_eff, T, ue)
            member_end[mid] = (tuple(q[0:6]), tuple(q[6:12]))
        forces_step = member_internal_forces_3d(
            model,
            SpaceFrameResults(displacements={}, reactions={}, member_end_actions=member_end),
            n_points=1,
        )
        for mid in member_ids:
            cols = forces_step[mid]
            member_forces[mid]["i"].append(tuple(cols[c][0] for c in MEMBER_COMPONENTS))
            member_forces[mid]["j"].append(tuple(cols[c][1] for c in MEMBER_COMPONENTS))

    # --- بیشینه و کمینه ---
    extrema = {
        "displacements": {nid: _series_extrema(rel_u[nid], NODE_COMPONENTS, t) for nid in node_ids},
        "velocities": {nid: _series_extrema(rel_v[nid], NODE_COMPONENTS, t) for nid in node_ids},
        "accelerations": {nid: _series_extrema(rel_a[nid], NODE_COMPONENTS, t) for nid in node_ids},
        "absolute_accelerations": {nid: _series_extrema(abs_a[nid], NODE_COMPONENTS, t) for nid in node_ids},
        "reactions": {nid: _series_extrema(reac[nid], NODE_COMPONENTS, t) for nid in reac},
        "member_end_forces": {
            mid: {
                "i": _series_extrema(member_forces[mid]["i"], MEMBER_COMPONENTS, t),
                "j": _series_extrema(member_forces[mid]["j"], MEMBER_COMPONENTS, t),
            }
            for mid in member_ids
        },
    }

    # --- هشدار تشخیصی گام زمانی (فقط نسبت به T₁ که همیشه در دسترس است) ---
    T1 = 2.0 * math.pi / min(omega_pair)
    if dt > T1 / 10.0:
        warnings.append(
            f"گام زمانی dt={dt:g} s بزرگ‌تر از T₁/10 = {T1 / 10.0:g} s است؛ "
            "برای دقت مودهای اول dt را کوچک کنید و همگرایی را بررسی کنید"
        )
    if f_src == "modal":
        warnings.append("میرایی Rayleigh از فرکانس‌های ۱ و ۲ مودال مدل تنظیم شده است")

    result = TimeHistoryResults(
        t=t,
        dt=dt,
        directions=ground_motion.directions,
        damping=damping,
        rayleigh_mass=alpha,
        rayleigh_stiffness=beta_r,
        damping_omega=omega_pair,
        node_ids=tuple(node_ids),
        displacements=rel_u,
        velocities=rel_v,
        accelerations=rel_a,
        absolute_accelerations=abs_a,
        reactions=reac,
        member_end_forces=member_forces,
        extrema=extrema,
        warnings=tuple(warnings),
    )
    if positions is None:
        return result
    sections = {mid: _section_forces(result, model, mid, positions) for mid in model.members}
    return replace(result, section_forces=sections)

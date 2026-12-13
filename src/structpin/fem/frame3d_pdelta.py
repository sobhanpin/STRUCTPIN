"""تحلیل مرتبه دوم هندسی (P-Delta) برای قاب فضایی سه‌بعدی STRUCTPIN.

روش:
    ماتریس سختی مماسی: K_t(u) = K_e + K_g(N(u))، که N نیروی محوری هر عضو از پاسخ آخرین تکرار است.
    تکرار نقطه‌ثابت: u_{k+1} = K_t(u_k)⁻¹ F، تا وقتی که
        ‖u_{k+1} − u_k‖ ≤ tol · ‖u_{k+1}‖   و   max|N_{k+1} − N_k| ≤ tol · max(1, max|N_{k+1}|).
    پایداری: در هر تکرار، ماتریس سختی مماسی آزاد باید معین مثبت باشد (Cholesky با مقیاس‌بندی
    قطری). ماتریس نامعین مثبت یعنی تعادل ناپایدار؛ یعنی بار بحرانی یا بالاتر از آن. این حالت
    با SecondOrderInstabilityError گزارش می‌شود و هرگز جواب ناپایدار به‌عنوان جواب پذیرفته نمی‌شود.
    واگرایی یا عدم همگرایی تا max_iter با SecondOrderConvergenceError گزارش می‌شود.

محدودیت‌ها: N برای هر عضو ثابت فرض می‌شود (میانگین دو انتها؛ دقیق برای بارهای عرضی، و برای
بار محوری گسترده تقریب است). اثر پیچشی بر ماتریس هندسی لحاظ نشده است. تحلیل غیرخطی مصالح
و هندسهٔ بزرگ‌تغییرشکل (کرنش‌های بزرگ) پشتیبانی نمی‌شود.
"""

import math
from dataclasses import dataclass

from structpin.fem.frame3d import SpaceMechanismError, solve_space_frame
from structpin.fem.linalg import SingularSystemError
from structpin.fem.sparse_linalg import SparseCholesky


class SecondOrderInstabilityError(SingularSystemError):
    """ماتریس سختی مماسی معین مثبت نیست: تعادل ناپایدار (نزدیک یا بالاتر از بار بحرانی)."""


class SecondOrderConvergenceError(ArithmeticError):
    """تکرار مرتبه دوم در تعداد مجاز همگرا نشد."""


@dataclass(frozen=True)
class SecondOrderInfo:
    iterations: int
    converged: bool
    displacement_change: float
    axial_change: float


def _is_positive_definite(A):
    """Cholesky با مقیاس‌بندی قطری؛ True اگر A معین مثبت باشد."""
    n = len(A)
    diag = [A[i][i] for i in range(n)]
    if any(not (d > 0.0 and math.isfinite(d)) for d in diag):
        return False
    s = [1.0 / math.sqrt(d) for d in diag]
    B = [[A[i][j] * s[i] * s[j] for j in range(n)] for i in range(n)]
    Lm = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(i + 1):
            acc = B[i][j] - sum(Lm[i][k] * Lm[j][k] for k in range(j))
            if i == j:
                if not acc > 1e-12:
                    return False
                Lm[i][i] = math.sqrt(acc)
            else:
                Lm[i][j] = acc / Lm[j][j]
    return True


def _axial_from_results(res):
    """N_mean = (q_j[0] − q_i[0]) / 2 برای هر عضو (N(0) = −q_i[0]، N(L) = q_j[0])."""
    out = {}
    for mem_id, (qi, qj) in res.member_end_actions.items():
        out[mem_id] = 0.5 * (qj[0] - qi[0])
    return out


def _flatten(res):
    return [v for k in sorted(res.displacements) for v in res.displacements[k]]


def solve_space_frame_second_order(model, tol=1e-10, max_iter=100, solver="dense"):
    """تحلیل P-Delta. Returns (SpaceFrameResults, SecondOrderInfo).

    Raises:
        ModelError: مدل نامعتبر (مانند تحلیل خطی).
        SecondOrderInstabilityError: تعادل ناپایدار در این بار.
        SecondOrderConvergenceError: عدم همگرایی.

    solver: "dense" (پیش‌فرض، مسیر قبلی بدون تغییر) یا "sparse" (مماس و حل پراکنده؛ هر تکرار
    مماس تازه‌ساخته و تجزیهٔ تازه دارد؛ هیچ تجزیهٔ تکرار قبلی استفاده نمی‌شود).
    """
    if not (math.isfinite(tol) and tol > 0.0):
        raise ValueError("tol باید عدد مثبت و متناهی باشد")
    if isinstance(max_iter, bool) or not isinstance(max_iter, int) or max_iter < 1:
        raise ValueError("max_iter باید عدد صحیح مثبت باشد")
    if solver not in ("dense", "sparse"):
        raise ValueError(f"solver باید 'dense' یا 'sparse' باشد؛ مقدار داده‌شده: {solver!r}")
    if solver == "sparse":
        return _second_order_sparse(model, tol, max_iter)

    res = solve_space_frame(model, keep_tangent=True)
    if not _is_positive_definite(res.tangent_free):
        raise SecondOrderInstabilityError(
            f"model '{model.name}': تعادل خطی خود ناپایدار است (ماتریس سختی معین مثبت نیست)"
        )
    u_prev = _flatten(res)
    N_prev = _axial_from_results(res)
    last_disp = last_axial = float("inf")

    for it in range(1, max_iter + 1):
        res = solve_space_frame(model, axial_forces=N_prev, keep_tangent=True)
        if not _is_positive_definite(res.tangent_free):
            raise SecondOrderInstabilityError(
                f"model '{model.name}': در تکرار مرتبه دوم {it} ماتریس سختی مماسی معین مثبت نیست؛ "
                "بار نزدیک یا بالاتر از بار بحرانی ارتجاعی است و تعادل پایدار وجود ندارد"
            )
        u_new = _flatten(res)
        N_new = _axial_from_results(res)
        un = math.sqrt(sum(v * v for v in u_new)) or 1.0
        last_disp = math.sqrt(sum((a - b) ** 2 for a, b in zip(u_new, u_prev))) / un
        scale = max(1.0, max((abs(v) for v in N_new.values()), default=0.0))
        last_axial = max((abs(N_new[k] - N_prev.get(k, 0.0)) for k in N_new), default=0.0) / scale
        if last_disp <= tol and last_axial <= tol:
            info = SecondOrderInfo(it, True, last_disp, last_axial)
            return res, info
        u_prev = u_new
        N_prev = N_new

    raise SecondOrderConvergenceError(
        f"model '{model.name}': تحلیل مرتبه دوم در {max_iter} تکرار همگرا نشد "
        f"(تغییر جابه‌جایی نسبی {last_disp:.3e}، تغییر نیروی محوری نسبی {last_axial:.3e})"
    )


def _sparse_is_pd(rows):
    """True اگر ماتریس پراکندهٔ مماسی معین مثبت باشد (تجزیهٔ Cholesky مقیاس‌شده با همان آستانه)."""
    if not rows:
        return True
    try:
        SparseCholesky(rows)
    except SingularSystemError:
        return False
    return True


def _second_order_sparse(model, tol, max_iter):
    """حلقهٔ P-Delta با مماس و حل پراکنده؛ منطق توقف و تشخیص‌ها مانند مسیر dense است.

    ترتیب کنترل‌ها مثل مسیر dense است: ابتدا حل؛ اگر حل به‌دلیل تکینگی شکست خورد، مماس کنترل می‌شود:
    مماس غیرمعین مثبت یعنی ناپایداری مرتبهٔ دوم، وگرنه خطای مکانیزم بازپرتاب می‌شود.
    """
    res = solve_space_frame(model, keep_tangent=True, solver="sparse")
    if not _sparse_is_pd(res.tangent_free):
        raise SecondOrderInstabilityError(
            f"model '{model.name}': تعادل خطی خود ناپایدار است (ماتریس سختی معین مثبت نیست)"
        )
    u_prev = _flatten(res)
    N_prev = _axial_from_results(res)
    last_disp = last_axial = float("inf")

    for it in range(1, max_iter + 1):
        try:
            res = solve_space_frame(model, axial_forces=N_prev, keep_tangent=True, solver="sparse")
        except SpaceMechanismError:
            tangent = solve_space_frame(model, axial_forces=N_prev, keep_tangent=True, solver="sparse",
                                        solve_system=False).tangent_free
            if not _sparse_is_pd(tangent):
                raise SecondOrderInstabilityError(
                    f"model '{model.name}': در تکرار مرتبه دوم {it} ماتریس سختی مماسی معین مثبت نیست؛ "
                    "بار نزدیک یا بالاتر از بار بحرانی ارتجاعی است و تعادل پایدار وجود ندارد"
                )
            raise
        if not _sparse_is_pd(res.tangent_free):
            raise SecondOrderInstabilityError(
                f"model '{model.name}': در تکرار مرتبه دوم {it} ماتریس سختی مماسی معین مثبت نیست؛ "
                "بار نزدیک یا بالاتر از بار بحرانی ارتجاعی است و تعادل پایدار وجود ندارد"
            )
        u_new = _flatten(res)
        N_new = _axial_from_results(res)
        un = math.sqrt(sum(v * v for v in u_new)) or 1.0
        last_disp = math.sqrt(sum((a - b) ** 2 for a, b in zip(u_new, u_prev))) / un
        scale = max(1.0, max((abs(v) for v in N_new.values()), default=0.0))
        last_axial = max((abs(N_new[k] - N_prev.get(k, 0.0)) for k in N_new), default=0.0) / scale
        if last_disp <= tol and last_axial <= tol:
            info = SecondOrderInfo(it, True, last_disp, last_axial)
            return res, info
        u_prev = u_new
        N_prev = N_new

    raise SecondOrderConvergenceError(
        f"model '{model.name}': تحلیل مرتبه دوم در {max_iter} تکرار همگرا نشد "
        f"(تغییر جابه‌جایی نسبی {last_disp:.3e}، تغییر نیروی محوری نسبی {last_axial:.3e})"
    )

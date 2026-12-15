"""نیروهای داخلی در طول اعضای قاب فضایی سه‌بعدی (N، Vy، Vz، T، My، Mz).

این ماژول تابعی خالص است و SpaceModel و SpaceFrameResults را می‌خواند؛ هیچ فایل موتور را تغییر
نمی‌دهد. قرارداد با internal_forces.py (دوبعدی) سازگار است:

    x: از گره i (x=0) تا گره j (x=L) در امتداد محور محلی x.
    N(x): کشش مثبت.                       N(0) = −q_i[0]
    Vy(x), Vz(x): برشی در جهت y و z محلی. Vy(0) = q_i[1]، Vz(0) = q_i[2]
    T(x): پیچش.                           T = −q_i[3]
    Mz(x): لنگر حول z (خمش در صفحهٔ xy).   Mz(0) = −q_i[5]
    My(x): لنگر حول y (خمش در صفحهٔ xz).   My(0) = −q_i[4]

روابط داخل عضو با بارهای گسترده‌ی یکنواخت (qx، qy، qz) محلی:
    N(x)  = N(0) − qx·x
    Vy(x) = Vy(0) + qy·x
    Vz(x) = Vz(0) + qz·x
    Mz(x) = Mz(0) + Vy(0)·x + qy·x²/2        (همان فرم دوبعدی)
    My(x) = My(0) − Vz(0)·x − qz·x²/2        (از تعادل؛ علامت متفاوت به دلیل جهت محور y)

بار متمرکز داخل عضو در فاصلهٔ a (با مؤلفه‌های px، py، pz):
    برای x > a (قرارداد: مقدار در x = a برابر حد چپ است؛ یعنی فقط بارهای a < x لحاظ می‌شوند):
    N(x)  = ... − px                 (ناپیوستگی N در a)
    Vy(x) = ... + py                 (ناپیوستگی برش در a)
    Vz(x) = ... + pz
    Mz(x) = ... + py·(x − a)         (لنگر پیوسته است)
    My(x) = ... − pz·(x − a)
"""

import math


def _validate_n_points(n_points):
    if isinstance(n_points, bool) or not isinstance(n_points, int):
        raise ValueError(f"n_points باید عدد صحیح باشد، مقدار داده‌شده: {n_points!r}")
    if n_points < 1:
        raise ValueError(f"n_points باید حداقل ۱ باشد، مقدار داده‌شده: {n_points}")
    return n_points


def _member_context(model, results, member_id):
    if member_id not in results.member_end_actions:
        raise ValueError(f"عضو {member_id} در نتایج تحلیل وجود ندارد")
    qi, _qj = results.member_end_actions[member_id]
    L = model.member_length(member_id)
    if not L > 0.0 or not math.isfinite(L):
        raise ValueError(f"طول عضو {member_id} نامعتبر است")
    loads = model.member_load_totals()
    qx, qy, qz = loads.get(member_id, (0.0, 0.0, 0.0))
    pts = model.member_point_totals().get(member_id, [])
    return qi, L, (qx, qy, qz), pts


def _forces_at(ctx, x, right):
    """نیروهای داخلی در طول x. right=False: بار متمرکز در a=x لحاظ نمی‌شود (حد چپ)؛ right=True: لحاظ می‌شود (حد راست)."""
    qi, _L, (qx, qy, qz), pts = ctx
    N0 = -qi[0]
    Vy0 = qi[1]
    Vz0 = qi[2]
    T0 = -qi[3]
    My0 = -qi[4]
    Mz0 = -qi[5]
    if right:
        active = [p for p in pts if p[0] <= x]
    else:
        active = [p for p in pts if p[0] < x]
    sx = sum(px for a, px, _, _ in active)
    sy = sum(py for a, _, py, _ in active)
    sz = sum(pz for a, _, _, pz in active)
    mz_pts = sum(py * (x - a) for a, _, py, _ in active)
    my_pts = sum(pz * (x - a) for a, _, _, pz in active)
    return {
        "x": x,
        "N": N0 - qx * x - sx,
        "Vy": Vy0 + qy * x + sy,
        "Vz": Vz0 + qz * x + sz,
        "T": T0,
        "Mz": Mz0 + Vy0 * x + qy * x * x / 2.0 + mz_pts,
        "My": My0 - Vz0 * x - qz * x * x / 2.0 - my_pts,
    }


def member_forces_at(model, results, member_id, stations):
    """نیروهای داخلی در ایستگاه‌های دلخواه یک عضو.

    stations: دنباله‌ای از (x, side) با x در [0, L] و side ∈ {"left", "right"}.
    side فقط در موقعیت بار متمرکز اثر دارد؛ در بقیهٔ طول دو حد برابرند.
    Returns: فهرست dict با کلیدهای x، side، N، Vy، Vz، T، My، Mz.
    """
    ctx = _member_context(model, results, member_id)
    L = ctx[1]
    out = []
    for x, side in stations:
        if side not in ("left", "right"):
            raise ValueError(f"side باید left یا right باشد: {side!r}")
        if not (isinstance(x, (int, float)) and math.isfinite(x) and 0.0 <= x <= L):
            raise ValueError(f"ایستگاه {x!r} خارج از طول عضو [0, {L}] است")
        vals = _forces_at(ctx, float(x), side == "right")
        vals["side"] = side
        out.append(vals)
    return out


def member_internal_forces_3d(model, results, n_points=20):
    """نیروهای داخلی n_points+1 نقطهٔ یکنواخت برای هر عضو.

    Returns:
        dict[member_id] -> {'x', 'N', 'Vy', 'Vz', 'T', 'My', 'Mz'} (فهرست‌های هم‌طول).
    """
    n_points = _validate_n_points(n_points)
    out = {}
    for member_id in model.members:
        ctx = _member_context(model, results, member_id)
        L = ctx[1]
        cols = {k: [] for k in ("x", "N", "Vy", "Vz", "T", "My", "Mz")}
        for k in range(n_points + 1):
            vals = _forces_at(ctx, L * k / n_points, False)
            for name in cols:
                cols[name].append(vals[name])
        out[member_id] = cols
    return out

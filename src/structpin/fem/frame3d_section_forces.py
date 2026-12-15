"""نیروهای مقطع در طول عضو برای تحلیل تاریخچهٔ زمانی Frame3D (با اثر اینرسی توزیع‌شده).

روش
----
نتایج تحلیل تاریخچهٔ زمانی، برای هر عضو و هر گام، نیروهای انتهایی الاستیک را نگه می‌دارند
(قرارداد internal_forces_3d). در المان Hermite با ماتریس جرم سازگار، نیروهای الاستیک در امتداد
عضو ثابت (N، Vy، Vz، T) یا خطی (My، Mz) هستند؛ مقدار ثابت الاستیک با خطای مرتبهٔ دوم، مقدار
مرکز المان است (مؤلفهٔ محوری و پیچشی و برشی همگی در آزمون‌های همگرایی مرتبهٔ دوم دارند). بنابراین:

    مرکز المان (ξ = ½):  N، Vy، Vz، T  از مقادیر الاستیک ثابت
    انتهای i (ξ = 0):    Mz، My  از لنگرهای انتهایی الاستیک (مرتبهٔ دوم در انتها)

و معادلات تعادل دینامیکی مقطع (x طول محوری، s = x/L، ρ چگالی، A سطح، I_p = Iy + Iz):

    dN/dx  = +ρA a_x            (a: شتاب مطلق؛ معادلهٔ موج محوری EA u″ = ρA ü)
    dVy/dx = −ρA a_y            (EI v⁗ = −ρA v̈)
    dVz/dx = −ρA a_z
    dT/dx  = +ρ I_p θ̈_x         (GJ θ″ = ρ I_p θ̈)
    dMz/dx = +Vy                (Mz = EIz v″)
    dMy/dx = −Vz                (My = −EIy w″)

شتاب a(x,t) در داخل المان با همان توابع شکل Hermite از شتاب گره‌ها (مطلق) درون‌یابی می‌شود؛ بنابراین
نیروی اینرسی توزیع‌شده در بازسازی وارد می‌شود و با ماتریس جرم سازگار مطابقت دارد. انتگرال‌ها دقیقاً
روی چندجمله‌ای‌ها محاسبه می‌شوند (بدون تقریب عددی).

قرارداد علامت
--------------
هیچ قرارداد علامتی تغییر نکرده است. مقادیر انتهای i خروجی انتهایی فعلی (member_end_forces["i"])
هستند و مقادیر بازسازی‌شده در ξ = 0 با آن‌ها یکسان است. خروجی انتهایی فعلی بدون تغییر می‌ماند.

محدودیت‌ها (مستند)
-------------------
- اینرسی دورانی مقطع (ρ I_y، ρ I_z) در معادلهٔ گشتاور خمشی نادیده گرفته می‌شود؛ نسبت آن به ρA L
  از مرتبهٔ (r/L)² است و در مقاطع لاغر ناچیز است.
- بازسازی روی شتاب مطلق گره‌های ذخیره‌شده (absolute_accelerations) انجام می‌شود؛ بنابراین
  دقت آن به دقت پاسخ گره‌ای تحلیل تاریخچهٔ زمانی وابسته است.
- فقط خروجی انتهای ثابت (N، Vy، Vz، T) و لنگر انتهایی i از نتایج ذخیره‌شده استفاده می‌شوند؛
  پاسخ‌های قبلی تغییر داده نمی‌شوند.
- بارهای استاتیکی درون عضو در مدل تاریخچهٔ زمانی مجاز نیستند؛ بنابراین بازسازی نیز بار عضو ندارد.
- انتخاب لنگر مرجع برای برش: مقدار الاستیک ثابت المان به‌عنوان برش مرکز المان پذیرفته شده است. این انتخاب
  با جواب تحلیلی (نوسان آزاد و پالس) و با برابری برش پایه با واکنش تکیه‌گاهی حل‌گر تأیید شده است، نه
  با اثبات کلی؛ فرض پیوستگی درون عضو و شتاب هموار در آزمون‌ها بررسی شده است.
- اعتبارسنجی با جواب تحلیلی مودی به تعداد مودهای مرجع وابسته است؛ برای برش، خطای کوتاه‌سازی مودی
  (۱۲ مود) حدود ۵٪ است و در آزمون‌ها به‌عنوان بخشی از آستانهٔ مرجع لحاظ شده است.
"""

import math
from dataclasses import dataclass

from structpin.fem.frame3d_element import member_axes, transformation_12
from structpin.model.structural_model import ModelError

NAMES = ("N", "Vy", "Vz", "T", "My", "Mz")
DEFAULT_POSITIONS = tuple(k / 10.0 for k in range(11))
METHOD = "inertia-recovery-v1"
ASSUMPTIONS = (
    "نیروهای انتهایی الاستیک: N، Vy، Vz، T در مرکز المان؛ Mz، My در ξ = 0 (لنگر مرجع)",
    "اینرسی دورانی مقطع در معادلهٔ گشتاور خمشی نادیده گرفته می‌شود",
    "شتاب مطلق گره‌ها با توابع شکل Hermite درون‌یابی می‌شود؛ بار استاتیکی عضو وجود ندارد",
    "کیفیت برش به مرجع ۱۲ مودی و خطای حدود ۵٪ وابسته است (ویژگی اعتبارسنجی، نه تضمین خروجی)",
)


@dataclass(frozen=True)
class SectionForceSeries:
    """نیروهای مقطع یک عضو: values[name][k][p] = مقدار در گام k و موقعیت p."""
    member_id: int
    length: float
    positions: tuple     # ξ ∈ [0, 1] (کسری از طول عضو)
    x: tuple             # فاصله از گره i (m)
    t: tuple             # زمان گام‌ها (s)
    values: dict
    method: str = METHOD
    assumptions: tuple = ASSUMPTIONS

    def at(self, name, step):
        """مقادیر یک مؤلفه در یک گام، به ترتیب موقعیت‌ها."""
        return self.values[name][step]

    def envelope(self, name):
        """بیشینه و کمینهٔ زمانی هر موقعیت برای یک مؤلفه."""
        series = self.values[name]
        npos = len(self.positions)
        mx = tuple(max(row[p] for row in series) for p in range(npos))
        mn = tuple(min(row[p] for row in series) for p in range(npos))
        return {"max": mx, "min": mn}


# ----------------------------------------------------------------------------- چندجمله‌ای‌ها (ضرایب بر حسب توان s)

def _poly_add(a, b):
    n = max(len(a), len(b))
    return [(a[k] if k < len(a) else 0.0) + (b[k] if k < len(b) else 0.0) for k in range(n)]


def _poly_scale(a, c):
    return [c * v for v in a]


def _poly_integral(a):
    """∫₀^s a(t) dt با ثابت انتگرال صفر."""
    return [0.0] + [a[k] / (k + 1) for k in range(len(a))]


def _poly_eval(a, s):
    acc = 0.0
    for v in reversed(a):
        acc = acc * s + v
    return acc


# ----------------------------------------------------------------------------- هندسه و خواص عضو

def _member_props(model, mid):
    mem = model.members[mid]
    ni, nj = model.nodes[mem.node_i], model.nodes[mem.node_j]
    x_ax, y_ax, z_ax, length = member_axes((ni.x, ni.y, ni.z), (nj.x, nj.y, nj.z), mem.ref_vector)
    T = transformation_12((x_ax, y_ax, z_ax))
    mat = model.materials[mem.material]
    sec = model.sections[mem.section]
    rho_a = mat.rho * sec.A
    rho_ip = mat.rho * (sec.Iy + sec.Iz)
    return {
        "L": length,
        "T": T,
        "rho_A": rho_a,
        "rho_Ip": rho_ip,
        "node_i": mem.node_i,
        "node_j": mem.node_j,
    }


def _local_accels(absacc, node_i, node_j, T):
    """شتاب مطلق دو گره به دستگاه محلی عضو (12 مؤلفه)."""
    g = list(absacc[node_i]) + list(absacc[node_j])
    return [sum(T[r][c] * g[c] for c in range(12)) for r in range(12)]


def _element_profiles(props, end_values, loc_acc):
    """چندجمله‌ای‌های نیروهای مقطع در s ∈ [0,1] برای یک عضو و یک گام.

    end_values: (N, Vy, Vz, T, My, Mz) الاستیک i-end (قرارداد فعلی).
    loc_acc:   شتاب محلی 12 مؤلفه‌ای (i: 0..5، j: 6..11).
    Returns: dict name -> poly (ضرایب بر حسب توان s).
    """
    L = props["L"]
    rho_a = props["rho_A"]
    rho_ip = props["rho_Ip"]
    N0, Vy0, Vz0, T0, My0, Mz0 = end_values
    a_i = loc_acc[0:6]
    a_j = loc_acc[6:12]

    # توابع شکل Hermite بر حسب s
    c1 = [1.0, 0.0, -3.0, 2.0]
    c2 = [0.0, 1.0, -2.0, 1.0]
    c3 = [0.0, 0.0, 3.0, -2.0]
    c4 = [0.0, 0.0, -1.0, 1.0]

    # شتاب محوری (خطی)
    ax = [a_i[0], a_j[0] - a_i[0]]
    # شتاب عرضی در صفحهٔ xy: v با دوران θz = +v′  ->  L·c2·θ
    ay = _poly_add(_poly_add(_poly_scale(c1, a_i[1]), _poly_scale(c2, L * a_i[5])),
                   _poly_add(_poly_scale(c3, a_j[1]), _poly_scale(c4, L * a_j[5])))
    # شتاب عرضی در صفحهٔ xz: w با دوران θy = −w′  ->  w′ = −θy
    az = _poly_add(_poly_add(_poly_scale(c1, a_i[2]), _poly_scale(c2, -L * a_i[4])),
                   _poly_add(_poly_scale(c3, a_j[2]), _poly_scale(c4, -L * a_j[4])))
    # شتاب پیچشی (خطی)
    thx = [a_i[3], a_j[3] - a_i[3]]

    # N(s) = N0 + ρA L ∫_{½}^{s} a_x
    Fx = _poly_integral(ax)
    Fx_half = _poly_eval(Fx, 0.5)
    N_poly = _poly_add([N0 - rho_a * L * Fx_half], _poly_scale(Fx, rho_a * L))

    # Vy(s) = Vy0 − ρA L ∫_{½}^{s} a_y ; Vz similar
    Fy = _poly_integral(ay)
    Vy_poly = _poly_add([Vy0 + rho_a * L * _poly_eval(Fy, 0.5)], _poly_scale(Fy, -rho_a * L))
    Fz = _poly_integral(az)
    Vz_poly = _poly_add([Vz0 + rho_a * L * _poly_eval(Fz, 0.5)], _poly_scale(Fz, -rho_a * L))

    # T(s) = T0 + ρ I_p L ∫_{½}^{s} θ̈_x
    Ft = _poly_integral(thx)
    T_poly = _poly_add([T0 - rho_ip * L * _poly_eval(Ft, 0.5)], _poly_scale(Ft, rho_ip * L))

    # Mz(s) = Mz0 + L ∫_0^s Vy ;  My(s) = My0 − L ∫_0^s Vz
    Mz_poly = _poly_add([Mz0], _poly_scale(_poly_integral(Vy_poly), L))
    My_poly = _poly_add([My0], _poly_scale(_poly_integral(Vz_poly), -L))

    return {
        "N": N_poly,
        "Vy": Vy_poly,
        "Vz": Vz_poly,
        "T": T_poly,
        "My": My_poly,
        "Mz": Mz_poly,
    }


def section_forces(result, model, member_id, positions=None):
    """نیروهای مقطع یک عضو در نقاط دلخواه طول در تمام گام‌های زمانی.

    result: TimeHistoryResults از solve_space_frame_time_history.
    positions: دنباله‌ای از ξ ∈ [0, 1] (کسری از طول عضو از گره i). پیش‌فرض ۱۱ نقطهٔ یکنواخت.
    Returns: SectionForceSeries.
    """
    if member_id not in model.members:
        raise ValueError(f"عضو {member_id} در مدل وجود ندارد")
    if positions is None:
        positions = DEFAULT_POSITIONS
    pos = tuple(float(p) for p in positions)
    if not pos:
        raise ValueError("حداقل یک موقعیت لازم است")
    for p in pos:
        if not (math.isfinite(p) and 0.0 <= p <= 1.0):
            raise ValueError(f"موقعیت ξ باید در [0, 1] باشد؛ مقدار داده‌شده: {p!r}")

    if model.member_release_totals().get(member_id):
        raise ModelError(
            f"بازسازی نیروهای مقطع برای عضو {member_id} با End Release پشتیبانی نمی‌شود: "
            "دوران گرهٔ مشترک در درون‌یابی هرمیت با دوران انتهای مفصل‌دار سازگار نیست"
        )
    props = _member_props(model, member_id)
    L = props["L"]
    n_steps = len(result.t)
    values = {name: [] for name in NAMES}
    for k in range(n_steps):
        end = result.member_end_forces[member_id]["i"][k]
        absacc = {nid: result.absolute_accelerations[nid][k] for nid in (props["node_i"], props["node_j"])}
        loc_acc = _local_accels(absacc, props["node_i"], props["node_j"], props["T"])
        polys = _element_profiles(props, end, loc_acc)
        for name in NAMES:
            values[name].append(tuple(_poly_eval(polys[name], s) for s in pos))

    return SectionForceSeries(
        member_id=member_id,
        length=L,
        positions=pos,
        x=tuple(s * L for s in pos),
        t=tuple(result.t),
        values=values,
        method=METHOD,
        assumptions=ASSUMPTIONS,
    )


# ----------------------------------------------------------------------------- نمودار

def diagram_svg(series, name, step, width=480, height=220, title=None):
    """نمودار SVG ساده از یک مؤلفهٔ نیروی مقطع در یک گام (بدون وابستگی به کتابخانهٔ خارجی)."""
    if name not in NAMES:
        raise ValueError(f"مؤلفهٔ نامعتبر {name!r}")
    xs = series.x
    ys = series.values[name][step]
    if len(xs) < 2:
        raise ValueError("برای نمودار حداقل دو نقطه لازم است")
    pad = 30
    x0, x1 = xs[0], xs[-1]
    ymin, ymax = min(ys), max(ys)
    if ymax == ymin:
        ymax, ymin = ymax + 1.0, ymin - 1.0
    def px(x):
        return pad + (x - x0) / (x1 - x0 if x1 != x0 else 1.0) * (width - 2 * pad)
    def py(y):
        return height - pad - (y - ymin) / (ymax - ymin) * (height - 2 * pad)
    pts = " ".join(f"{px(x):.2f},{py(y):.2f}" for x, y in zip(xs, ys))
    label = title or f"{name} — عضو {series.member_id}، t = {series.t[step]:.6g} s"
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}">'
        f'<text x="{pad}" y="16" font-size="12">{label}</text>'
        f'<line x1="{pad}" y1="{py(0.0) if ymin < 0 < ymax else height - pad}" '
        f'x2="{width - pad}" y2="{py(0.0) if ymin < 0 < ymax else height - pad}" stroke="#999"/>'
        f'<polyline fill="none" stroke="#1f5fbf" stroke-width="2" points="{pts}"/>'
        "</svg>"
    )

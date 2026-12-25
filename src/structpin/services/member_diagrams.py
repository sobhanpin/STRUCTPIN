"""سری‌های نمودار برش و لنگر برای اعضای قاب سه‌بعدی، از نتیجه‌های verified.

قرارداد علامت (تأییدشده با تحلیل تیر ساده و طره در tests/test_member_diagrams_analytic.py):
- صفحهٔ xy (بار در جهت محلی y): برش V = Vy؛ لنگر خمشی (کششی تار پایین مثبت، «sagging») M = +Mz.
- صفحهٔ xz (بار در جهت محلی z): برش V = Vz؛ لنگر خمشی M = −My.
- در هر دو صفحه: dM/dx = V (تعادل درون عضو) و برش در ابتدای عضو با نیروی انتهایی i هم‌علامت است.
- جهت x محلی از گره i به گره j است. تغییر جهت عضو علامت برش را معکوس می‌کند؛ لنگر خمشی (sagging) ثابت می‌ماند.
- ناپیوستگی برش زیر بار متمرکز: مقدار «left» حد چپ و «right» حد راست است.

این ماژول هیچ ضریب آیین‌نامه‌ای ندارد؛ فقط تبدیل نیروهای موتور تحلیل به سری قابل نمایش است.
"""

PLANES = ("xy", "xz")
PLANE_INFO = {
    "xy": {"shear": "Vy", "moment": "Mz", "moment_sign": +1,
           "label": "صفحهٔ xy (بار در جهت محلی y): V = Vy، M = +Mz"},
    "xz": {"shear": "Vz", "moment": "My", "moment_sign": -1,
           "label": "صفحهٔ xz (بار در جهت محلی z): V = Vz، M = −My"},
}
import math

from structpin.unit_names import FORCE, LENGTH, MOMENT  # noqa: E402
UNITS = {"length": LENGTH, "force": FORCE, "moment": MOMENT}


def plane_series(stations, plane):
    """فهرست (x, side, V, M) برای صفحهٔ داده‌شده. M بر اساس قرارداد sagging-positive است."""
    if plane not in PLANES:
        raise ValueError(f"صفحه باید xy یا xz باشد: {plane!r}")
    info = PLANE_INFO[plane]
    out = []
    for st in stations:
        out.append((st["x"], st["side"], st[info["shear"]], info["moment_sign"] * st[info["moment"]]))
    return out


def governing(series):
    """بیشینهٔ قدر مطلق برش و لنگر با محل (x و حد) آن‌ها. سری خالی خطا می‌دهد."""
    if not series:
        raise ValueError("سری خالی است")
    max_v = max(series, key=lambda r: abs(r[2]))
    max_m = max(series, key=lambda r: abs(r[3]))
    return {
        "max_abs_shear": abs(max_v[2]), "shear_at_x": max_v[0], "shear_side": max_v[1],
        "max_abs_moment": abs(max_m[3]), "moment_at_x": max_m[0], "moment_side": max_m[1],
    }


def station_plan(length, n_points, point_positions):
    """ایستگاه‌های (x, side) برای یک عضو: n+1 نقطهٔ یکنواخت، و برای هر بار متمرکز دو حد چپ و راست."""
    if isinstance(n_points, bool) or not isinstance(n_points, int) or n_points < 1:
        raise ValueError("تعداد تقسیمات باید عدد صحیح مثبت باشد")
    if not length > 0.0:
        raise ValueError("طول عضو باید مثبت باشد")
    stations = [(length * k / n_points, "left") for k in range(n_points + 1)]
    for a in point_positions:
        if not 0.0 < a < length:
            raise ValueError(f"موقعیت بار متمرکز {a!r} داخل عضو نیست")
        stations.append((a, "left"))
        stations.append((a, "right"))
    stations.sort(key=lambda s: (s[0], 0 if s[1] == "left" else 1))
    return stations



def shear_zero_stations(stations):
    """ایستگاه دقیق صفرشدن Vy/Vz در بازه‌های بدون بار متمرکز.

    چون برش تحت UDL در هر بازه خطی است، صفر برش نقطهٔ اکسترمم لنگر متناظر است.
    بازه‌های دو سوی بار متمرکز با زوج left/right جدا می‌شوند و هرگز از روی جهش
    برش، ریشهٔ کاذب ساخته نمی‌شود.
    """
    roots = set()
    for start, end in zip(stations, stations[1:]):
        x0, x1 = start["x"], end["x"]
        if x1 <= x0:
            continue
        for component in ("Vy", "Vz"):
            v0, v1 = start[component], end[component]
            if not (math.isfinite(v0) and math.isfinite(v1)):
                raise ValueError(f"نیروی برشی {component} باید متناهی باشد")
            if not ((v0 < 0.0 < v1) or (v1 < 0.0 < v0)):
                continue
            scale = max(abs(v0), abs(v1))
            a, b = v0 / scale, v1 / scale
            fraction = a / (a - b)
            x = x0 + (x1 - x0) * fraction
            if x0 < x < x1 and math.isfinite(x):
                roots.add(x)
    return tuple((x, "right") for x in sorted(roots))

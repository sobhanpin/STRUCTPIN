"""هندسهٔ نمای سه‌بعدی: دوربین مداری و تصویر متعامد، بدون وابستگی به هیچ کتابخانهٔ گرافیکی.

قرارداد: محور Z قائم به بالا؛ دوربین حول هدف می‌چرخد. زاویهٔ ارتفاع به بازهٔ امن محدود می‌شود تا
بردار رو به جلو موازی Z نشود (در آن حالت پایهٔ دوربین تعریف‌نشده است).
این ماژول فقط محاسبهٔ مختصات صفحه را انجام می‌دهد؛ رسم روی صفحه را یک رابط کاربری جداگانه انجام می‌دهد.
"""

import math
from dataclasses import dataclass

MAX_ELEVATION_DEG = 89.0
UP = (0.0, 0.0, 1.0)


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _unit(v):
    n = math.sqrt(_dot(v, v))
    if not n > 0.0:
        raise ValueError("بردار صفر قابل نرمال‌سازی نیست")
    return (v[0] / n, v[1] / n, v[2] / n)


@dataclass(frozen=True)
class OrbitCamera:
    """دوربین مداری: azimuth و elevation بر حسب درجه، distance فاصله از هدف (هم‌واحد با مدل)."""
    target: tuple
    azimuth_deg: float
    elevation_deg: float
    distance: float

    def __post_init__(self):
        if not self.distance > 0.0:
            raise ValueError("فاصلهٔ دوربین باید مثبت باشد")
        for v in (self.azimuth_deg, self.elevation_deg, self.distance) + tuple(self.target):
            if not math.isfinite(v):
                raise ValueError("پارامترهای دوربین باید متناهی باشند")
        if not -MAX_ELEVATION_DEG <= self.elevation_deg <= MAX_ELEVATION_DEG:
            raise ValueError(f"زاویهٔ ارتفاع باید بین -{MAX_ELEVATION_DEG} و {MAX_ELEVATION_DEG} باشد")

    def eye(self):
        az = math.radians(self.azimuth_deg)
        el = math.radians(self.elevation_deg)
        off = (math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el))
        return tuple(self.target[k] + self.distance * off[k] for k in range(3))

    def basis(self):
        """(right, true_up, forward): سه بردار یکه و متعامد دوربین."""
        eye = self.eye()
        forward = _unit(_sub(self.target, eye))
        right = _unit(_cross(forward, UP))
        true_up = _cross(right, forward)
        return right, true_up, forward, eye


def project(point, camera, width, height, pixels_per_unit):
    """مختصات صفحه (x, y) برای یک نقطه با تصویر متعامد؛ مرکز صفحه = هدف دوربین."""
    if not (width > 0 and height > 0 and pixels_per_unit > 0):
        raise ValueError("ابعاد صفحه و مقیاس باید مثبت باشند")
    right, true_up, _forward, eye = camera.basis()
    rel = _sub(point, eye)
    x = _dot(rel, right)
    y = _dot(rel, true_up)
    return (width / 2 + pixels_per_unit * x, height / 2 - pixels_per_unit * y)


def fit_camera(points, azimuth_deg=-60.0, elevation_deg=30.0, margin=1.2):
    """دوربینی که همهٔ نقاط را در بر می‌گیرد. هدف مرکز جعبهٔ محور-هم‌راستا است."""
    pts = [tuple(p) for p in points]
    if not pts:
        raise ValueError("برای برازش دوربین حداقل یک نقطه لازم است")
    lo = [min(p[k] for p in pts) for k in range(3)]
    hi = [max(p[k] for p in pts) for k in range(3)]
    center = tuple((lo[k] + hi[k]) / 2 for k in range(3))
    radius = math.sqrt(sum((hi[k] - lo[k]) ** 2 for k in range(3))) / 2
    if not radius > 0.0:
        radius = 1.0
    return OrbitCamera(center, azimuth_deg, elevation_deg, radius * margin * 2)


def pixels_for_fit(camera, points, width, height):
    """مقیاس (پیکسل بر واحد مدل) که همهٔ نقاط را داخل صفحه نگه می‌دارد."""
    scale = None
    for p in points:
        sx, sy = project(p, camera, width, height, 1.0)
        dx = abs(sx - width / 2)
        dy = abs(sy - height / 2)
        for extent, half in ((dx, width / 2), (dy, height / 2)):
            if extent > 0.0:
                candidate = half / extent
                scale = candidate if scale is None else min(scale, candidate)
    return scale if scale is not None else 1.0

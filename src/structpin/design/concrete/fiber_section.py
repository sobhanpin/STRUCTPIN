"""تحلیل عمومی مقطع الیافی با روابط تنش-کرنشِ ورودی کاربر؛ بدون ضوابط آیین‌نامه‌ای.

تنش بر حسب پاسکال، مساحت بر حسب مترمربع، کرنش بی‌بعد و مختصات بر حسب متر است.
قانون مصالح باید تمام بازهٔ کرنش مورد تحلیل را پوشش دهد؛ برون‌یابی انجام نمی‌شود.
قرارداد تعمیم‌یافته: eps = eps0 + kx*dy - ky*dx و
[N, Mx, My] = [ΣF, Σ(F*dy), -Σ(F*dx)]؛ بنابراین ماتریس مماسی متقارن است.
"""
from dataclasses import dataclass
import math


def _finite(value, name):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} باید عدد متناهی باشد")
    try:
        converted = float(value)
    except (OverflowError, TypeError, ValueError) as exc:
        raise ValueError(f"{name} باید عدد متناهی باشد") from exc
    if not math.isfinite(converted):
        raise ValueError(f"{name} باید عدد متناهی باشد")
    return converted


def _positive(value, name):
    value = _finite(value, name)
    if value <= 0.0:
        raise ValueError(f"{name} باید مثبت باشد")
    return value


def _segment_slope(left, right):
    strain_span = _finite(right[0] - left[0], "بازهٔ کرنش قانون مصالح")
    stress_span = _finite(right[1] - left[1], "بازهٔ تنش قانون مصالح")
    if strain_span <= 0.0:
        raise ValueError("بازهٔ کرنش قانون مصالح باید مثبت باشد")
    return _finite(stress_span / strain_span, "مدول مماسی")


@dataclass(frozen=True)
class StressStrainLaw:
    """قانون تنش-کرنش خطی-تکه‌ای؛ نقاط به ترتیب کرنش و با تنش پاسکال."""
    points: tuple

    def __post_init__(self):
        try:
            points = tuple(tuple(_finite(v, "نقطهٔ تنش-کرنش") for v in point) for point in self.points)
        except (TypeError, ValueError) as exc:
            raise ValueError("هر نقطه باید شامل کرنش و تنش متناهی باشد") from exc
        pair_length = len(("strain", "stress"))
        if len(points) <= 1 or any(len(point) != pair_length for point in points):
            raise ValueError("قانون باید دست‌کم دو جفت کرنش-تنش داشته باشد")
        if any(right[0] <= left[0] for left, right in zip(points, points[1:])):
            raise ValueError("کرنش نقاط قانون باید اکیداً صعودی باشد")
        for left, right in zip(points, points[1:]):
            _segment_slope(left, right)
        object.__setattr__(self, "points", points)

    def stress(self, strain):
        strain = _finite(strain, "کرنش")
        if strain < self.points[0][0] or strain > self.points[-1][0]:
            raise ValueError("کرنش خارج از بازهٔ قانون مصالح است؛ برون‌یابی مجاز نیست")
        for left, right in zip(self.points, self.points[1:]):
            if left[0] <= strain <= right[0]:
                strain_span = _finite(right[0] - left[0], "بازهٔ کرنش قانون مصالح")
                stress_span = _finite(right[1] - left[1], "بازهٔ تنش قانون مصالح")
                fraction = _finite((strain - left[0]) / strain_span, "نسبت درون‌یابی")
                return _finite(left[1] + fraction * stress_span, "تنش محاسبه‌شده")
        raise ValueError("قانون مصالح برای کرنش داده‌شده بازهٔ معتبری ندارد")

    def tangent_modulus(self, strain, *, side="right"):
        """شیب قطعهٔ خطی در کرنش؛ در شکستگی، سمت چپ یا راست صریحاً انتخاب می‌شود."""
        strain = _finite(strain, "کرنش")
        if side not in ("left", "right"):
            raise ValueError("side باید 'left' یا 'right' باشد")
        if strain < self.points[0][0] or strain > self.points[-1][0]:
            raise ValueError("کرنش خارج از بازهٔ قانون مصالح است")
        candidates = []
        for left, right in zip(self.points, self.points[1:]):
            if left[0] <= strain <= right[0]:
                candidates.append(_segment_slope(left, right))
        if not candidates:
            raise ValueError("شیب مماسی برای کرنش داده‌شده موجود نیست")
        return candidates[-1] if side == "right" else candidates[0]


@dataclass(frozen=True)
class Fiber:
    """یک الیاف با مرکز، مساحت و قانون مصالح مستقل."""
    x: float
    y: float
    area: float
    law: StressStrainLaw

    def __post_init__(self):
        object.__setattr__(self, "x", _finite(self.x, "مختصات x"))
        object.__setattr__(self, "y", _finite(self.y, "مختصات y"))
        object.__setattr__(self, "area", _positive(self.area, "مساحت الیاف"))
        if not isinstance(self.law, StressStrainLaw):
            raise TypeError("قانون الیاف باید StressStrainLaw باشد")


@dataclass(frozen=True)
class FiberCorrection:
    """ناحیهٔ جابه‌جاشده از یک ماده؛ سهم آن با علامت منفی وارد انتگرال می‌شود."""
    x: float
    y: float
    area: float
    law: StressStrainLaw

    def __post_init__(self):
        object.__setattr__(self, "x", _finite(self.x, "مختصات اصلاح سطح x"))
        object.__setattr__(self, "y", _finite(self.y, "مختصات اصلاح سطح y"))
        object.__setattr__(self, "area", _positive(self.area, "مساحت اصلاح سطح"))
        if not isinstance(self.law, StressStrainLaw):
            raise TypeError("قانون اصلاح سطح باید StressStrainLaw باشد")


@dataclass(frozen=True)
class FiberState:
    strain: float
    stress: float
    force: float
    contribution: str = "material"
    x: float = 0.0
    y: float = 0.0
    area: float = 0.0
    area_sign: int = 1

    @property
    def signed_area(self):
        return self.area * self.area_sign


@dataclass(frozen=True)
class SectionResponse:
    """برآیندها و ماتریس مماسی حول نقطهٔ مرجع؛ ترتیب DOFها [eps0, kx, ky] است."""
    axial_force: float
    moment_x: float
    moment_y: float
    fiber_states: tuple
    tangent_stiffness: tuple


@dataclass(frozen=True)
class FiberSection:
    """مقطع گسستهٔ الیافی با الیاف ماده و اصلاح‌های سطح جابه‌جاشده."""
    fibers: tuple
    area_corrections: tuple = ()

    def __post_init__(self):
        fibers = tuple(self.fibers)
        corrections = tuple(self.area_corrections)
        if not fibers:
            raise ValueError("مقطع باید دست‌کم یک الیاف ماده داشته باشد")
        if any(not isinstance(fiber, Fiber) for fiber in fibers):
            raise TypeError("تمام اعضای fibers باید Fiber باشند")
        if any(not isinstance(item, FiberCorrection) for item in corrections):
            raise TypeError("تمام اصلاح‌های سطح باید FiberCorrection باشند")
        try:
            positive_area = _finite(math.fsum(fiber.area for fiber in fibers), "مساحت مثبت مقطع")
            corrected_area = _finite(math.fsum(item.area for item in corrections), "مساحت اصلاح‌شده")
        except (OverflowError, ValueError) as exc:
            raise ValueError("مساحت کل مقطع الیافی خارج از محدودهٔ عددی است") from exc
        if corrected_area >= positive_area:
            raise ValueError("مساحت اصلاح‌شده باید از مساحت مثبت الیاف کمتر باشد")
        object.__setattr__(self, "fibers", fibers)
        object.__setattr__(self, "area_corrections", corrections)

    def evaluate(self, *, axial_strain, curvature_x=0.0, curvature_y=0.0,
                 reference_x=0.0, reference_y=0.0, tangent_side="right"):
        axial_strain = _finite(axial_strain, "کرنش محوری")
        curvature_x = _finite(curvature_x, "انحنای حول x")
        curvature_y = _finite(curvature_y, "انحنای حول y")
        reference_x = _finite(reference_x, "مختصات مرجع x")
        reference_y = _finite(reference_y, "مختصات مرجع y")
        if tangent_side not in ("left", "right"):
            raise ValueError("tangent_side باید 'left' یا 'right' باشد")
        axial_force = 0.0
        moment_x = 0.0
        moment_y = 0.0
        dof_basis = (1.0, 0.0, 0.0)
        tangent = [[0.0 for _ in dof_basis] for _ in dof_basis]
        states = []

        contributions = (
            (fiber, 1.0, "material") for fiber in self.fibers
        )
        for fiber, sign, contribution in contributions:
            dx = fiber.x - reference_x
            dy = fiber.y - reference_y
            strain = _finite(axial_strain + curvature_x * dy - curvature_y * dx, "کرنش الیاف")
            stress = fiber.law.stress(strain)
            force = _finite(sign * stress * fiber.area, "نیروی الیاف")
            axial_force = _finite(axial_force + force, "نیروی محوری مقطع")
            moment_x = _finite(moment_x + force * dy, "لنگر حول x")
            moment_y = _finite(moment_y - force * dx, "لنگر حول y")
            states.append(FiberState(strain, stress, force, contribution,
                                     fiber.x, fiber.y, fiber.area, 1))
            b = (1.0, dy, -dx)
            stiffness = _finite(sign * fiber.law.tangent_modulus(strain, side=tangent_side)
                                 * fiber.area, "سختی مماسی الیاف")
            for row in range(len(dof_basis)):
                for column in range(len(dof_basis)):
                    tangent[row][column] = _finite(
                        tangent[row][column] + stiffness * b[row] * b[column],
                        "درایهٔ سختی مماسی مقطع",
                    )

        for correction in self.area_corrections:
            dx = correction.x - reference_x
            dy = correction.y - reference_y
            strain = _finite(axial_strain + curvature_x * dy - curvature_y * dx,
                             "کرنش اصلاح سطح")
            stress = correction.law.stress(strain)
            force = _finite(-stress * correction.area, "نیروی اصلاح سطح")
            axial_force = _finite(axial_force + force, "نیروی محوری مقطع")
            moment_x = _finite(moment_x + force * dy, "لنگر حول x")
            moment_y = _finite(moment_y - force * dx, "لنگر حول y")
            states.append(FiberState(strain, stress, force, "area_correction",
                                     correction.x, correction.y, correction.area, -1))
            b = (1.0, dy, -dx)
            stiffness = _finite(-correction.law.tangent_modulus(strain, side=tangent_side)
                                 * correction.area, "سختی مماسی اصلاح سطح")
            for row in range(len(dof_basis)):
                for column in range(len(dof_basis)):
                    tangent[row][column] = _finite(
                        tangent[row][column] + stiffness * b[row] * b[column],
                        "درایهٔ سختی مماسی مقطع",
                    )
        return SectionResponse(
            axial_force, moment_x, moment_y, tuple(states),
            tuple(tuple(row) for row in tangent),
        )


@dataclass(frozen=True)
class NeutralAxis:
    point_x: float
    point_y: float
    normal_x: float
    normal_y: float
    direction_angle_rad: float
    signed_distance_from_reference: float
    curvature_magnitude: float


def neutral_axis_from_strain_plane(
    axial_strain,
    curvature_x,
    curvature_y,
    *,
    reference_x=0.0,
    reference_y=0.0,
):
    """Return the zero-strain line for eps=eps0+kx*(y-y0)-ky*(x-x0).

    A zero-curvature plane has no unique neutral axis and returns None.
    """
    eps0 = _finite(axial_strain, "کرنش محوری")
    kx = _finite(curvature_x, "انحنای حول x")
    ky = _finite(curvature_y, "انحنای حول y")
    x0 = _finite(reference_x, "مختصات مرجع x")
    y0 = _finite(reference_y, "مختصات مرجع y")
    magnitude = _finite(math.hypot(kx, ky), "بزرگی بردار انحنا")
    if magnitude == 0.0:
        return None
    normal_x = _finite(-ky / magnitude, "بردار نرمال محور خنثی x")
    normal_y = _finite(kx / magnitude, "بردار نرمال محور خنثی y")
    distance = _finite(-eps0 / magnitude, "فاصلهٔ علامت‌دار محور خنثی")
    point_x = _finite(x0 + distance * normal_x, "نقطهٔ محور خنثی x")
    point_y = _finite(y0 + distance * normal_y, "نقطهٔ محور خنثی y")
    angle = _finite(math.atan2(ky, kx), "زاویهٔ محور خنثی")
    return NeutralAxis(
        point_x, point_y, normal_x, normal_y, angle, distance, magnitude,
    )

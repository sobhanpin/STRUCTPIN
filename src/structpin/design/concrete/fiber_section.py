"""تحلیل عمومی مقطع الیافی با روابط تنش-کرنشِ ورودی کاربر؛ بدون ضوابط آیین‌نامه‌ای.

تنش بر حسب پاسکال، مساحت بر حسب مترمربع، کرنش بی‌بعد و مختصات بر حسب متر است.
قانون مصالح باید تمام بازهٔ کرنش مورد تحلیل را پوشش دهد؛ برون‌یابی انجام نمی‌شود.
"""
from dataclasses import dataclass
import math


def _finite(value, name):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"{name} باید عدد متناهی باشد")
    return float(value)


def _positive(value, name):
    value = _finite(value, name)
    if value <= 0.0:
        raise ValueError(f"{name} باید مثبت باشد")
    return value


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
        object.__setattr__(self, "points", points)

    def stress(self, strain):
        strain = _finite(strain, "کرنش")
        if strain < self.points[0][0] or strain > self.points[-1][0]:
            raise ValueError("کرنش خارج از بازهٔ قانون مصالح است؛ برون‌یابی مجاز نیست")
        for left, right in zip(self.points, self.points[1:]):
            if left[0] <= strain <= right[0]:
                fraction = (strain - left[0]) / (right[0] - left[0])
                return left[1] + fraction * (right[1] - left[1])
        raise ValueError("قانون مصالح برای کرنش داده‌شده بازهٔ معتبری ندارد")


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
class FiberState:
    strain: float
    stress: float
    force: float


@dataclass(frozen=True)
class SectionResponse:
    """برآیندها حول نقطهٔ مرجع؛ Mx=Σ(F·dy)، My=−Σ(F·dx)."""
    axial_force: float
    moment_x: float
    moment_y: float
    fiber_states: tuple


@dataclass(frozen=True)
class FiberSection:
    """مقطع گسستهٔ الیافی؛ گسسته‌سازی و قانون هر مصالح را فراخواننده تعیین می‌کند."""
    fibers: tuple

    def __post_init__(self):
        fibers = tuple(self.fibers)
        if not fibers:
            raise ValueError("مقطع باید دست‌کم یک الیاف داشته باشد")
        if any(not isinstance(fiber, Fiber) for fiber in fibers):
            raise TypeError("تمام اعضای مقطع باید Fiber باشند")
        object.__setattr__(self, "fibers", fibers)

    def evaluate(self, *, axial_strain, curvature_x=0.0, curvature_y=0.0,
                 reference_x=0.0, reference_y=0.0):
        axial_strain = _finite(axial_strain, "کرنش محوری")
        curvature_x = _finite(curvature_x, "انحنای حول x")
        curvature_y = _finite(curvature_y, "انحنای حول y")
        reference_x = _finite(reference_x, "مختصات مرجع x")
        reference_y = _finite(reference_y, "مختصات مرجع y")
        axial_force = 0.0
        moment_x = 0.0
        moment_y = 0.0
        states = []
        for fiber in self.fibers:
            dx = fiber.x - reference_x
            dy = fiber.y - reference_y
            strain = axial_strain + curvature_x * dy + curvature_y * dx
            stress = fiber.law.stress(strain)
            force = stress * fiber.area
            axial_force += force
            moment_x += force * dy
            moment_y -= force * dx
            states.append(FiberState(strain, stress, force))
        return SectionResponse(axial_force, moment_x, moment_y, tuple(states))

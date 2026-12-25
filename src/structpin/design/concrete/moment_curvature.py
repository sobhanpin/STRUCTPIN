"""حل تعادل نیروی محوری برای مقطع الیافی با قوانین مصالحِ ورودی کاربر.

این حل‌گر فقط مکانیک مقطع است؛ کرنش‌های حدی، مدل مصالح، ضوابط آیین‌نامه‌ای و ظرفیت طراحی را تعیین نمی‌کند.
"""

from dataclasses import dataclass
import math

from structpin.design.concrete.fiber_section import FiberSection, SectionResponse


def _finite(value, label):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label} باید عدد متناهی باشد")
    try:
        result = float(value)
    except (OverflowError, TypeError, ValueError) as exc:
        raise ValueError(f"{label} باید عدد متناهی باشد") from exc
    if not math.isfinite(result):
        raise ValueError(f"{label} باید عدد متناهی باشد")
    return result


def _positive(value, label):
    result = _finite(value, label)
    if result <= 0.0:
        raise ValueError(f"{label} باید مثبت باشد")
    return result


@dataclass(frozen=True)
class AxialEquilibriumPoint:
    """نقطهٔ تعادل مقطع؛ خروجی مکانیکی است و ظرفیت طراحی نیست."""
    axial_strain: float
    curvature_x: float
    curvature_y: float
    target_axial_force_N: float
    axial_residual_N: float
    iterations: int
    response: SectionResponse
    status: str = "MECHANICS_ONLY_NOT_DESIGN_CAPACITY"


def solve_axial_equilibrium(
    section,
    *,
    curvature_x=0.0,
    curvature_y=0.0,
    target_axial_force_N=0.0,
    axial_strain_bounds,
    reference_x=0.0,
    reference_y=0.0,
    force_tolerance_N=1e-6,
    max_iterations=100,
    tangent_side="right",
):
    """با دونیم‌سازی، کرنش محوری متناظر با نیروی محوری هدف را در بازهٔ اعلام‌شده می‌یابد.

    بازه باید ریشه را محصور کند. قانون هر الیاف باید تمام کرنش‌های مسیر را پوشش دهد؛
    هیچ برون‌یابی یا فرضی دربارهٔ کرنش نهایی مصالح انجام نمی‌شود.
    """
    if not isinstance(section, FiberSection):
        raise TypeError("section باید FiberSection باشد")
    kx = _finite(curvature_x, "انحنای حول x")
    ky = _finite(curvature_y, "انحنای حول y")
    target = _finite(target_axial_force_N, "نیروی محوری هدف")
    rx = _finite(reference_x, "مختصات مرجع x")
    ry = _finite(reference_y, "مختصات مرجع y")
    tolerance = _positive(force_tolerance_N, "تلورانس نیرو")
    if (not isinstance(max_iterations, int) or isinstance(max_iterations, bool)
            or max_iterations <= 0):
        raise ValueError("حداکثر تکرار باید عدد صحیح مثبت باشد")
    if not isinstance(axial_strain_bounds, (tuple, list)) or len(axial_strain_bounds) != 2:
        raise ValueError("بازهٔ کرنش محوری باید شامل کران پایین و بالا باشد")
    lower = _finite(axial_strain_bounds[0], "کران پایین کرنش")
    upper = _finite(axial_strain_bounds[1], "کران بالای کرنش")
    if not lower < upper:
        raise ValueError("کران پایین کرنش باید از کران بالا کمتر باشد")

    def evaluate(strain):
        response = section.evaluate(
            axial_strain=strain,
            curvature_x=kx,
            curvature_y=ky,
            reference_x=rx,
            reference_y=ry,
            tangent_side=tangent_side,
        )
        residual = _finite(response.axial_force - target, "باقیماندهٔ نیروی محوری")
        return residual, response

    f_lower, response_lower = evaluate(lower)
    if abs(f_lower) <= tolerance:
        return AxialEquilibriumPoint(lower, kx, ky, target, f_lower, 0, response_lower)
    f_upper, response_upper = evaluate(upper)
    if abs(f_upper) <= tolerance:
        return AxialEquilibriumPoint(upper, kx, ky, target, f_upper, 0, response_upper)
    if (f_lower > 0.0) == (f_upper > 0.0):
        raise ValueError("بازهٔ کرنش اعلام‌شده نیروی محوری هدف را محصور نمی‌کند")

    for iteration in range(1, max_iterations + 1):
        midpoint = lower * 0.5 + upper * 0.5
        if midpoint <= lower or midpoint >= upper:
            raise ValueError("دقت عددی برای ادامهٔ حل تعادل محوری کافی نیست")
        f_mid, response_mid = evaluate(midpoint)
        if abs(f_mid) <= tolerance:
            return AxialEquilibriumPoint(midpoint, kx, ky, target, f_mid, iteration, response_mid)
        if (f_mid > 0.0) == (f_lower > 0.0):
            lower, f_lower = midpoint, f_mid
        else:
            upper, f_upper = midpoint, f_mid

    raise ValueError(
        f"حل تعادل محوری در {max_iterations} تکرار همگرا نشد؛ "
        f"باقیماندهٔ آخرین تکرار {f_mid:g} N است"
    )

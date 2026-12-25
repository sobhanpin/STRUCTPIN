"""Load-controlled equilibrium solver for nonlinear biaxial fiber sections.

The solver returns a mechanics-only strain state. It does not infer a failure
criterion, ultimate strain, design resistance, or code pass/fail result.
"""
from dataclasses import dataclass
import math

from structpin.design.concrete.fiber_section import FiberSection, SectionResponse


STATUS_MECHANICS_ONLY = "MECHANICS_ONLY_NOT_DESIGN_CAPACITY"


def _finite(value, label):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label} باید عدد متناهی باشد")
    try:
        converted = float(value)
    except (OverflowError, TypeError, ValueError) as exc:
        raise ValueError(f"{label} باید عدد متناهی باشد") from exc
    if not math.isfinite(converted):
        raise ValueError(f"{label} باید عدد متناهی باشد")
    return converted


def _solve_3x3(matrix, rhs):
    augmented = [
        [_finite(value, "درایهٔ سختی مقطع") for value in row]
        + [_finite(rhs[index], "بردار باقیماندهٔ مقطع")]
        for index, row in enumerate(matrix)
    ]
    scale = max(abs(value) for row in matrix for value in row)
    if not math.isfinite(scale) or scale <= 0.0:
        raise ValueError("ماتریس سختی مماسی مقطع منفرد است")
    threshold = math.ulp(scale) * 64.0
    for column in range(3):
        pivot_row = max(range(column, 3), key=lambda row: abs(augmented[row][column]))
        if abs(augmented[pivot_row][column]) <= threshold:
            raise ValueError("ماتریس سختی مماسی مقطع منفرد یا بدشرط است")
        if pivot_row != column:
            augmented[column], augmented[pivot_row] = augmented[pivot_row], augmented[column]
        pivot = augmented[column][column]
        augmented[column] = [_finite(value / pivot, "حل دستگاه سختی") for value in augmented[column]]
        for row in range(3):
            if row == column:
                continue
            factor = augmented[row][column]
            augmented[row] = [
                _finite(augmented[row][index] - factor * augmented[column][index],
                        "حذف گاوسی سختی")
                for index in range(4)
            ]
    return tuple(_finite(augmented[index][3], "تصحیح کرنش تعمیم‌یافته") for index in range(3))


@dataclass(frozen=True)
class SectionEquilibriumSolution:
    axial_strain: float
    curvature_x: float
    curvature_y: float
    response: SectionResponse
    iterations: int
    residual_axial_N: float
    residual_moment_x_Nm: float
    residual_moment_y_Nm: float
    status: str = STATUS_MECHANICS_ONLY


def solve_section_equilibrium(
    section,
    *,
    target_axial_force_N,
    target_moment_x_Nm,
    target_moment_y_Nm,
    initial_axial_strain=0.0,
    initial_curvature_x=0.0,
    initial_curvature_y=0.0,
    reference_x=0.0,
    reference_y=0.0,
    force_tolerance_N=1e-3,
    moment_tolerance_Nm=1e-3,
    max_iterations=50,
    tangent_side="right",
):
    """Solve N/Mx/My equilibrium with damped Newton iterations.

    Curvatures and strains are solved simultaneously. A characteristic section
    length scales moment residuals and curvature increments to improve conditioning.
    """
    if not isinstance(section, FiberSection):
        raise TypeError("section باید FiberSection باشد")
    target = (
        _finite(target_axial_force_N, "نیروی محوری هدف"),
        _finite(target_moment_x_Nm, "لنگر هدف حول x"),
        _finite(target_moment_y_Nm, "لنگر هدف حول y"),
    )
    q = [
        _finite(initial_axial_strain, "کرنش محوری اولیه"),
        _finite(initial_curvature_x, "انحنای اولیه حول x"),
        _finite(initial_curvature_y, "انحنای اولیه حول y"),
    ]
    rx = _finite(reference_x, "مختصات مرجع x")
    ry = _finite(reference_y, "مختصات مرجع y")
    force_tol = _finite(force_tolerance_N, "تلورانس نیروی محوری")
    moment_tol = _finite(moment_tolerance_Nm, "تلورانس لنگر")
    if force_tol <= 0.0 or moment_tol <= 0.0:
        raise ValueError("تلورانس نیرو و لنگر باید مثبت باشند")
    if (not isinstance(max_iterations, int) or isinstance(max_iterations, bool)
            or max_iterations < 1):
        raise ValueError("max_iterations باید عدد صحیح مثبت باشد")

    coordinates = [
        (fiber.x - rx, fiber.y - ry) for fiber in section.fibers
    ] + [
        (item.x - rx, item.y - ry) for item in section.area_corrections
    ]
    length_scale = max((math.hypot(x, y) for x, y in coordinates), default=0.0)
    length_scale = _finite(length_scale, "مقیاس طول مقطع")
    if length_scale <= 0.0:
        raise ValueError("مقطع فاقد گسترهٔ هندسی لازم برای تعادل لنگر است")

    def residual(response):
        raw = (
            _finite(target[0] - response.axial_force, "باقیماندهٔ نیروی محوری"),
            _finite(target[1] - response.moment_x, "باقیماندهٔ لنگر x"),
            _finite(target[2] - response.moment_y, "باقیماندهٔ لنگر y"),
        )
        scaled = (raw[0], _finite(raw[1] / length_scale, "باقیماندهٔ مقیاس‌شدهٔ x"),
                  _finite(raw[2] / length_scale, "باقیماندهٔ مقیاس‌شدهٔ y"))
        norm = _finite(math.hypot(*scaled), "هنجار باقیماندهٔ تعادل")
        return raw, scaled, norm

    for iteration in range(max_iterations + 1):
        response = section.evaluate(
            axial_strain=q[0], curvature_x=q[1], curvature_y=q[2],
            reference_x=rx, reference_y=ry, tangent_side=tangent_side,
        )
        raw_residual, scaled_residual, norm = residual(response)
        if (abs(raw_residual[0]) <= force_tol
                and abs(raw_residual[1]) <= moment_tol
                and abs(raw_residual[2]) <= moment_tol):
            return SectionEquilibriumSolution(
                q[0], q[1], q[2], response, iteration,
                raw_residual[0], raw_residual[1], raw_residual[2],
            )
        if iteration == max_iterations:
            break

        scales = (1.0, length_scale, length_scale)
        scaled_matrix = tuple(tuple(
            _finite(response.tangent_stiffness[i][j] / scales[i] / scales[j],
                    "سختی مماسی مقیاس‌شده")
            for j in range(3)
        ) for i in range(3))
        correction = _solve_3x3(scaled_matrix, scaled_residual)
        delta = (
            correction[0],
            _finite(correction[1] / length_scale, "تصحیح انحنای x"),
            _finite(correction[2] / length_scale, "تصحیح انحنای y"),
        )

        accepted = False
        factor = 1.0
        for _ in range(16):
            trial = [
                _finite(q[index] + factor * delta[index], "گام نیوتن")
                for index in range(3)
            ]
            try:
                trial_response = section.evaluate(
                    axial_strain=trial[0], curvature_x=trial[1], curvature_y=trial[2],
                    reference_x=rx, reference_y=ry, tangent_side=tangent_side,
                )
                _, _, trial_norm = residual(trial_response)
            except ValueError:
                trial_norm = math.inf
            if trial_norm < norm:
                q = trial
                accepted = True
                break
            factor *= 0.5
        if not accepted:
            raise ValueError("حل تعادل مقطع همگرا نشد؛ گام نیوتن کاهشی پاسخ را بهبود نداد")

    raise ValueError("حل تعادل مقطع در تعداد تکرار مجاز همگرا نشد")

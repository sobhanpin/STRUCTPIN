"""Service pipeline for user-defined concrete-section mechanics.

No code capacity or pass/fail verdict is produced by this service.
"""
from dataclasses import dataclass
import math

from structpin.design.concrete import (
    PolygonConcreteSection,
    ReinforcingBar,
    StressStrainLaw,
    assess_polygon_mesh_convergence,
    neutral_axis_from_strain_plane,
    polygon_to_fiber_section,
    solve_section_equilibrium,
    trace_biaxial_moment_curvature,
    trace_moment_curvature,
)
from structpin.services.space_project import SpaceProjectError
from structpin.units import REGISTRY


CONCRETE_LIMIT_STATES = (
    ("axial", "ظرفیت محوری"),
    ("flexure_x", "خمش حول x"),
    ("flexure_y", "خمش حول y"),
    ("biaxial_interaction", "اندرکنش دومحوره"),
    ("shear", "برش"),
    ("torsion", "پیچش"),
    ("punching_shear", "برش پانچ"),
    ("serviceability", "بهره‌برداری و ترک"),
    ("detailing", "جزئیات و حداقل آرماتور"),
)


@dataclass(frozen=True)
class ConcreteLimitStateStatus:
    check_id: str
    title: str
    status: str = "NOT_VERIFIABLE"
    reason: str = "ضابطهٔ رسمی و Verified برای این کنترل هنوز در موتور طراحی فعال نشده است"


@dataclass(frozen=True)
class FiberStressEnvelope:
    """Global sampled constitutive response of positive material fibers; not a design limit."""
    minimum_stress_Pa: float
    maximum_stress_Pa: float
    minimum_strain: float
    maximum_strain: float
    minimum_stress_location_m: tuple
    maximum_stress_location_m: tuple
    maximum_absolute_strain: float
    maximum_absolute_strain_location_m: tuple


def fiber_stress_envelope(response):
    """Summarize material-fiber stress/strain extrema; exclude negative area corrections."""
    states = tuple(
        state for state in response.fiber_states
        if getattr(state, "contribution", "material") == "material"
    )
    if not states:
        return None
    minimum_stress = min(states, key=lambda state: state.stress)
    maximum_stress = max(states, key=lambda state: state.stress)
    minimum_strain = min(states, key=lambda state: state.strain)
    maximum_strain = max(states, key=lambda state: state.strain)
    maximum_absolute_strain_state = max(states, key=lambda state: abs(state.strain))
    return FiberStressEnvelope(
        minimum_stress_Pa=minimum_stress.stress,
        maximum_stress_Pa=maximum_stress.stress,
        minimum_strain=minimum_strain.strain,
        maximum_strain=maximum_strain.strain,
        minimum_stress_location_m=(minimum_stress.x, minimum_stress.y),
        maximum_stress_location_m=(maximum_stress.x, maximum_stress.y),
        maximum_absolute_strain=abs(maximum_absolute_strain_state.strain),
        maximum_absolute_strain_location_m=(
            maximum_absolute_strain_state.x, maximum_absolute_strain_state.y,
        ),
    )


@dataclass(frozen=True)
class ConcreteSectionAnalysisReport:
    section_name: str
    geometry: object
    solution: object
    neutral_axis: object
    mesh_convergence: object
    limit_states: tuple
    fiber_envelope: object = None
    moment_curvature: object = None
    moment_curvature_error: str = ""
    status: str = "MECHANICS_ONLY_NOT_DESIGN_CAPACITY"
    capacity_status: str = "NOT_VERIFIABLE"
    reasons: tuple = (
        "این گزارش فقط پاسخ مکانیکی مقطع را ارائه می‌کند؛ ظرفیت طراحی یا حکم PASS/FAIL تولید نشده است.",
        "قوانین تنش-کرنش و کرنش‌های قابل استفاده، ورودی کاربر هستند و به‌عنوان مقادیر آیین‌نامه‌ای تأیید نشده‌اند.",
    )


def analyze_concrete_section(
    project,
    section_name,
    *,
    target_axial_force_N=0.0,
    target_moment_x_Nm=0.0,
    target_moment_y_Nm=0.0,
    subdivisions=2,
    convergence_levels=None,
    force_tolerance_N=1e-3,
    moment_tolerance_Nm=1e-3,
    max_iterations=50,
    moment_curvatures=None,
    moment_curvature_axis="x",
    moment_curvature_angle_rad=0.0,
):
    """Run polygon mesh, load-controlled equilibrium and mesh-sensitivity checks."""
    try:
        record = project.concrete_sections[section_name]
    except (AttributeError, KeyError, TypeError) as exc:
        raise SpaceProjectError(f"مقطع بتن {section_name!r} در پروژه وجود ندارد") from exc
    try:
        section = PolygonConcreteSection(
            record["vertices"],
            tuple(ReinforcingBar(*bar) for bar in record.get("bars", ())),
        )
        concrete_law = StressStrainLaw(record["concrete_law"])
        steel_law = (None if record.get("steel_law") is None
                     else StressStrainLaw(record["steel_law"]))
        geometry = section.geometry()
        fiber_section = polygon_to_fiber_section(
            section, concrete_law, steel_law=steel_law, subdivisions=subdivisions,
        )
        solution = solve_section_equilibrium(
            fiber_section,
            target_axial_force_N=target_axial_force_N,
            target_moment_x_Nm=target_moment_x_Nm,
            target_moment_y_Nm=target_moment_y_Nm,
            force_tolerance_N=force_tolerance_N,
            moment_tolerance_Nm=moment_tolerance_Nm,
            max_iterations=max_iterations,
        )
        levels = convergence_levels
        if levels is None:
            lower = max(0, subdivisions - 1)
            upper = min(6, subdivisions + 1)
            levels = tuple(range(lower, upper + 1))
            if len(levels) < 2:
                levels = (max(0, subdivisions - 1), subdivisions)
        convergence = assess_polygon_mesh_convergence(
            section, concrete_law, steel_law=steel_law, subdivisions=levels,
            axial_strain=solution.axial_strain,
            curvature_x=solution.curvature_x,
            curvature_y=solution.curvature_y,
        )
        neutral_axis = neutral_axis_from_strain_plane(
            solution.axial_strain, solution.curvature_x, solution.curvature_y,
        )
    except (KeyError, TypeError, ValueError, OverflowError) as exc:
        raise SpaceProjectError(f"تحلیل مکانیکی مقطع بتن {section_name!r} ناموفق بود: {exc}") from exc
    moment_curve = None
    moment_curve_error = ""
    if moment_curvatures is not None:
        try:
            curvature_values = tuple(curvature_values for curvature_values in moment_curvatures)
            if not curvature_values or len(curvature_values) > 101:
                raise ValueError("تعداد انحناهای منحنی باید بین ۱ تا ۱۰۱ باشد")
            if moment_curvature_axis == "biaxial":
                angle = float(moment_curvature_angle_rad)
                direction = (math.cos(angle), math.sin(angle))
            elif moment_curvature_axis == "x":
                direction = (1.0, 0.0)
            elif moment_curvature_axis == "y":
                direction = (0.0, 1.0)
            else:
                raise ValueError("محور منحنی باید x، y یا biaxial باشد")

            # Axial strain bounds must account for curvature at every fiber.
            # Using material-law endpoints directly ignores the strain offset
            # kx*dy-ky*dx and makes otherwise valid curves fail at their bracket.
            all_fibers = tuple(fiber_section.fibers) + tuple(fiber_section.area_corrections)
            lower_candidates, upper_candidates = [], []
            for curvature in curvature_values:
                kx, ky = curvature * direction[0], curvature * direction[1]
                for fiber in all_fibers:
                    offset = kx * fiber.y - ky * fiber.x
                    lower_candidates.append(fiber.law.points[0][0] - offset)
                    upper_candidates.append(fiber.law.points[-1][0] - offset)
            lower_strain = max(lower_candidates)
            upper_strain = min(upper_candidates)
            if not lower_strain < upper_strain:
                raise ValueError("بازهٔ کرنش محوری مشترک برای تمام الیاف و انحناهای منحنی وجود ندارد")
            if moment_curvature_axis == "biaxial":
                moment_curve = trace_biaxial_moment_curvature(
                    fiber_section,
                    curvature_values,
                    angle_rad=moment_curvature_angle_rad,
                    target_axial_force_N=target_axial_force_N,
                    axial_strain_bounds=(lower_strain, upper_strain),
                    force_tolerance_N=force_tolerance_N,
                    max_iterations=max_iterations,
                )
            else:
                moment_curve = trace_moment_curvature(
                    fiber_section,
                    curvature_values,
                    axis=moment_curvature_axis,
                    target_axial_force_N=target_axial_force_N,
                    axial_strain_bounds=(lower_strain, upper_strain),
                    force_tolerance_N=force_tolerance_N,
                    max_iterations=max_iterations,
                )
        except (TypeError, ValueError, OverflowError) as exc:
            moment_curve_error = str(exc)
    return ConcreteSectionAnalysisReport(
        section_name=section_name,
        geometry=geometry,
        solution=solution,
        neutral_axis=neutral_axis,
        mesh_convergence=convergence,
        limit_states=tuple(ConcreteLimitStateStatus(*item) for item in CONCRETE_LIMIT_STATES),
        fiber_envelope=fiber_stress_envelope(solution.response),
        moment_curvature=moment_curve,
        moment_curvature_error=moment_curve_error,
    )


def concrete_section_report_text(report):
    """Render a standalone Markdown report for a completed concrete-section analysis."""
    if not isinstance(report, ConcreteSectionAnalysisReport):
        raise TypeError("report باید ConcreteSectionAnalysisReport باشد")
    geometry = report.geometry
    solution = report.solution
    mesh = report.mesh_convergence
    lines = [
        f"# گزارش تحلیل مکانیکی مقطع بتن — {report.section_name}",
        "",
        f"- وضعیت تحلیل: {report.status}",
        "- وضعیت ظرفیت طراحی:",
        "",
        "| شاخص | وضعیت |",
        "|---|---|",
        f"| ظرفیت طراحی | {report.capacity_status} |",
        "- هیچ PASS/FAIL آیین‌نامه‌ای ارائه نمی‌شود؛ این گزارش فقط پاسخ مکانیکی را نشان می‌دهد.",
        "",
        "## خواص هندسی",
        "",
        "| کمیت | مقدار | واحد |",
        "|---|---:|---|",
        f"| مساحت بتن | {REGISTRY.convert(geometry.concrete_area, 'm2', 'mm2'):.9g} | mm² |",
        f"| مرکز سطح بتن x | {REGISTRY.convert(geometry.concrete_centroid_x, 'm', 'mm'):.9g} | mm |",
        f"| مرکز سطح بتن y | {REGISTRY.convert(geometry.concrete_centroid_y, 'm', 'mm'):.9g} | mm |",
        f"| Ixx بتن | {REGISTRY.convert(geometry.concrete_ixx, 'm4', 'mm4'):.9g} | mm⁴ |",
        f"| Iyy بتن | {REGISTRY.convert(geometry.concrete_iyy, 'm4', 'mm4'):.9g} | mm⁴ |",
        f"| Ixy بتن | {REGISTRY.convert(geometry.concrete_ixy, 'm4', 'mm4'):.9g} | mm⁴ |",
        f"| مساحت فولاد | {REGISTRY.convert(geometry.steel_area, 'm2', 'mm2'):.9g} | mm² |",
        f"| مرکز سطح فولاد x | {REGISTRY.convert(geometry.steel_centroid_x, 'm', 'mm'):.9g} | mm |",
        f"| مرکز سطح فولاد y | {REGISTRY.convert(geometry.steel_centroid_y, 'm', 'mm'):.9g} | mm |",
        f"| Ixx فولاد | {REGISTRY.convert(geometry.steel_ixx, 'm4', 'mm4'):.9g} | mm⁴ |",
        f"| Iyy فولاد | {REGISTRY.convert(geometry.steel_iyy, 'm4', 'mm4'):.9g} | mm⁴ |",
        f"| Ixy فولاد | {REGISTRY.convert(geometry.steel_ixy, 'm4', 'mm4'):.9g} | mm⁴ |",
        "",
        "## تعادل و پاسخ مکانیکی",
        "",
        f"- نیروی هدف N: {REGISTRY.convert(solution.response.axial_force + solution.residual_axial_N, 'N', 'kN'):.9g} kN",
        f"- لنگر هدف Mx: {REGISTRY.convert(solution.response.moment_x + solution.residual_moment_x_Nm, 'N.m', 'kN.m'):.9g} kN·m",
        f"- لنگر هدف My: {REGISTRY.convert(solution.response.moment_y + solution.residual_moment_y_Nm, 'N.m', 'kN.m'):.9g} kN·m",
        f"- کرنش محوری: {solution.axial_strain:.9g}",
        f"- انحنای x: {solution.curvature_x:.9g} 1/m",
        f"- انحنای y: {solution.curvature_y:.9g} 1/m",
        f"- تکرار حل‌گر: {solution.iterations}",
        f"- باقیماندهٔ نیرو: {REGISTRY.convert(solution.residual_axial_N, 'N', 'kN'):.9g} kN",
        f"- باقیماندهٔ لنگر x: {REGISTRY.convert(solution.residual_moment_x_Nm, 'N.m', 'kN.m'):.9g} kN·m",
        f"- باقیماندهٔ لنگر y: {REGISTRY.convert(solution.residual_moment_y_Nm, 'N.m', 'kN.m'):.9g} kN·m",
        "",
        "### محور خنثی",
        "",
    ]
    if report.neutral_axis is None:
        lines.append("محور خنثی یکتا نیست؛ انحنای مقطع صفر است.")
    else:
        axis = report.neutral_axis
        lines.extend((
            f"- نقطه: ({REGISTRY.convert(axis.point_x, 'm', 'mm'):.9g}, {REGISTRY.convert(axis.point_y, 'm', 'mm'):.9g}) mm",
            f"- بردار نرمال: ({axis.normal_x:.9g}, {axis.normal_y:.9g})",
            f"- زاویه: {axis.direction_angle_rad:.9g} rad",
            f"- فاصلهٔ علامت‌دار: {REGISTRY.convert(axis.signed_distance_from_reference, 'm', 'mm'):.9g} mm",
        ))
    envelope = report.fiber_envelope or fiber_stress_envelope(solution.response)
    if envelope is not None:
        min_x, min_y = envelope.minimum_stress_location_m
        max_x, max_y = envelope.maximum_stress_location_m
        lines.extend((
            "",
            "## پوش پاسخ تنش و کرنش الیاف (مکانیکی)",
            "",
            f"- کمینه تنش نمونه‌برداری‌شده: {REGISTRY.convert(envelope.minimum_stress_Pa, 'Pa', 'MPa'):.9g} MPa "
            f"در ({REGISTRY.convert(min_x, 'm', 'mm'):.9g}, {REGISTRY.convert(min_y, 'm', 'mm'):.9g}) mm",
            f"- بیشینه تنش نمونه‌برداری‌شده: {REGISTRY.convert(envelope.maximum_stress_Pa, 'Pa', 'MPa'):.9g} MPa "
            f"در ({REGISTRY.convert(max_x, 'm', 'mm'):.9g}, {REGISTRY.convert(max_y, 'm', 'mm'):.9g}) mm",
            f"- بازه کرنش الیاف: {envelope.minimum_strain:.9g} تا {envelope.maximum_strain:.9g}",
            f"- بیشینه قدرمطلق کرنش نمونه‌برداری‌شده: {envelope.maximum_absolute_strain:.9g}",
            "- این پوش فقط پاسخ نقاط انتگرال‌گیری با قوانین ورودی کاربر است؛ تنش سطحی پیوسته یا حد مقاومت آیین‌نامه‌ای نیست.",
        ))
    if report.moment_curvature is not None:
        curve = report.moment_curvature
        lines.extend((
            "",
            f"## منحنی لنگر–انحنا ({'دومحوره با زاویه ' + format(curve.angle_rad, '.9g') + ' rad' if hasattr(curve, 'angle_rad') else 'محور ' + curve.axis}؛ مکانیکی)",
            "",
            f"- نیروی محوری ثابت هدف: {REGISTRY.convert(curve.target_axial_force_N, 'N', 'kN'):.9g} kN",
            "| κx (1/m) | κy (1/m) | ε0 | N (kN) | Mx (kN·m) | My (kN·m) | تکرار |",
            "|---:|---:|---:|---:|---:|---:|---:|",
        ))
        for point in curve.points:
            lines.append(
                f"| {point.curvature_x:.9g} | {point.curvature_y:.9g} | {point.axial_strain:.9g} | "
                f"{REGISTRY.convert(point.response.axial_force, 'N', 'kN'):.9g} | "
                f"{REGISTRY.convert(point.response.moment_x, 'N.m', 'kN.m'):.9g} | "
                f"{REGISTRY.convert(point.response.moment_y, 'N.m', 'kN.m'):.9g} | "
                f"{point.iterations} |"
            )
        lines.append("- منحنی فقط در بازهٔ مشترک قوانین مصالح ورودی محاسبه شده و ظرفیت نهایی یا نقطهٔ شکست نیست.")
    elif report.moment_curvature_error:
        lines.extend(("", "## منحنی لنگر–انحنا", "", f"- محاسبه نشد: {report.moment_curvature_error}"))
    lines.extend((
        "",
        "## حساسیت مش",
        "",
        f"- سطوح ریزسازی: {mesh.subdivisions}",
        f"- تلورانس نسبی اعلام‌شده: {mesh.relative_tolerance:.9g}",
        f"- نتیجهٔ حساسیت عددی: {'در تلورانس' if mesh.converged else 'خارج از تلورانس'}",
        "",
        "| سطح | خطای نسبی نسبت به مش قبلی |",
        "|---:|---:|",
    ))
    for level, error in zip(mesh.subdivisions, mesh.relative_errors):
        lines.append(f"| {level} | {'—' if error is None else format(error, '.9g')} |")
    lines.extend(("", "## وضعیت کنترل‌های طراحی", "",
                  "| کنترل | وضعیت | دلیل |", "|---|---|---|"))
    lines.extend(f"| {item.title} | {item.status} | {item.reason} |"
                 for item in report.limit_states)
    lines.extend(("", "## محدودیت‌ها", ""))
    lines.extend(f"- {reason}" for reason in report.reasons)
    return "\n".join(lines) + "\n"

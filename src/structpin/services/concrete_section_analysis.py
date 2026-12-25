"""Service pipeline for user-defined concrete-section mechanics.

No code capacity or pass/fail verdict is produced by this service.
"""
from dataclasses import dataclass

from structpin.design.concrete import (
    PolygonConcreteSection,
    ReinforcingBar,
    StressStrainLaw,
    assess_polygon_mesh_convergence,
    neutral_axis_from_strain_plane,
    polygon_to_fiber_section,
    solve_section_equilibrium,
)
from structpin.services.space_project import SpaceProjectError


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
class ConcreteSectionAnalysisReport:
    section_name: str
    geometry: object
    solution: object
    neutral_axis: object
    mesh_convergence: object
    limit_states: tuple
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
    return ConcreteSectionAnalysisReport(
        section_name=section_name,
        geometry=geometry,
        solution=solution,
        neutral_axis=neutral_axis,
        mesh_convergence=convergence,
        limit_states=tuple(ConcreteLimitStateStatus(*item) for item in CONCRETE_LIMIT_STATES),
    )

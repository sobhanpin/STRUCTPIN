"""Project-backed elastic weld-group analysis; no code capacity verdict."""
from dataclasses import dataclass
import math

from structpin.design.steel.weld_group_out_of_plane import (
    analyze_elastic_weld_group_out_of_plane,
    weld_group_geometry_from_dict,
)
from structpin.services.space_project import SpaceProjectError


@dataclass(frozen=True)
class SteelWeldGroupAnalysisReport:
    group_name: str
    member_id: str
    section_id: str
    geometry_sha256: str
    response: object
    status: str = "MECHANICS_ONLY_NOT_DESIGN_CAPACITY"
    capacity_status: str = "NOT_VERIFIABLE"
    limitations: tuple = (
        "تحلیل بر مبنای فرض صفحه صلب و سختی یکسان به ازای طول جوش است.",
        "مقاومت فلز جوش، فلز پایه، گلوگاه مؤثر و ضرایب آیین‌نامه‌ای محاسبه نشده‌اند.",
        "این گزارش ظرفیت طراحی یا حکم PASS/FAIL نیست.",
    )


def analyze_steel_weld_group(
    project, group_name, *, axial_force_N=0.0, moment_x_Nm=0.0, moment_y_Nm=0.0
):
    try:
        record = project.steel_weld_groups[group_name]
        segments, member_id, section_id = weld_group_geometry_from_dict(record)
        if member_id not in project.members or section_id not in project.sections:
            raise ValueError("عضو یا مقطع مرجع گروه جوش در پروژه موجود نیست")
        if project.members[member_id].get("section") != section_id:
            raise ValueError("مقطع گروه جوش با مقطع تخصیص‌یافته به عضو یکسان نیست")
        values = (axial_force_N, moment_x_Nm, moment_y_Nm)
        if any(isinstance(v, bool) or not isinstance(v, (int, float))
               or not math.isfinite(v) for v in values):
            raise ValueError("بارهای گروه جوش باید عددی و متناهی باشند")
        response = analyze_elastic_weld_group_out_of_plane(
            segments, axial_force_N=axial_force_N,
            moment_x_Nm=moment_x_Nm, moment_y_Nm=moment_y_Nm,
        )
        for actual, expected, label in (
            (response.recovered_axial_N, axial_force_N, "نیروی محوری"),
            (response.recovered_moment_x_Nm, moment_x_Nm, "لنگر x"),
            (response.recovered_moment_y_Nm, moment_y_Nm, "لنگر y"),
        ):
            if not math.isclose(actual, expected, rel_tol=1e-9, abs_tol=1e-6):
                raise ValueError(f"تعادل {label} در گروه جوش برقرار نیست")
    except (AttributeError, KeyError, TypeError, ValueError, OverflowError) as exc:
        raise SpaceProjectError(
            f"تحلیل گروه جوش {group_name!r} ناموفق بود: {exc}"
        ) from exc
    return SteelWeldGroupAnalysisReport(
        group_name, member_id, section_id, record["geometry_sha256"], response
    )


def steel_weld_group_report_text(report):
    response = report.response
    lines = [
        f"# گزارش مکانیکی گروه جوش: {report.group_name}",
        "",
        f"- عضو: {report.member_id}",
        f"- مقطع: {report.section_id}",
        f"- SHA-256 هندسه: `{report.geometry_sha256}`",
        f"- وضعیت تحلیل: **{report.status}**",
        f"- وضعیت ظرفیت طراحی: **{report.capacity_status}**",
        f"- طول کل جوش: {response.total_length_m:.9g} m",
        f"- مرکز طول‌وزن: ({response.centroid_x_m:.9g}, {response.centroid_y_m:.9g}) m",
        "",
        "## بار و تعادل بازیابی‌شده",
        "| مؤلفه | اعمالی | بازیابی‌شده |",
        "|---|---:|---:|",
        f"| N (N) | {response.applied_axial_N:.9g} | {response.recovered_axial_N:.9g} |",
        f"| Mx (N·m) | {response.applied_moment_x_Nm:.9g} | {response.recovered_moment_x_Nm:.9g} |",
        f"| My (N·m) | {response.applied_moment_y_Nm:.9g} | {response.recovered_moment_y_Nm:.9g} |",
        "",
        "## جریان نیروی انتهای قطعات",
        "| قطعه | x (m) | y (m) | qz (N/m) |",
        "|---|---:|---:|---:|",
    ]
    for item in response.endpoint_forces:
        lines.append(
            f"| {item.segment_id} | {item.x_m:.9g} | {item.y_m:.9g} | {item.force_z_N_per_m:.9g} |"
        )
    lines.extend(["", "## محدودیت‌ها"])
    lines.extend(f"- {item}" for item in report.limitations)
    return "\n".join(lines) + "\n"

"""Project-backed elastic weld-group analysis; no code capacity verdict."""
from dataclasses import dataclass
import math

from structpin.design.steel.weld_group_out_of_plane import (
    analyze_elastic_weld_group_out_of_plane,
    weld_group_geometry_from_dict,
)
from structpin.design.steel.weld_group_mechanics import (
    WeldSegment, analyze_elastic_weld_group,
)
from structpin.services.space_project import SpaceProjectError


@dataclass(frozen=True)
class SteelWeldGroupAnalysisReport:
    group_name: str
    member_id: str
    section_id: str
    geometry_sha256: str
    response: object
    in_plane_response: object
    combined_endpoint_forces: tuple
    maximum_combined_endpoint_force_N_per_m: float
    status: str = "MECHANICS_ONLY_NOT_DESIGN_CAPACITY"
    capacity_status: str = "NOT_VERIFIABLE"
    limitations: tuple = (
        "تحلیل بر مبنای فرض صفحه صلب و سختی یکسان به ازای طول جوش است.",
        "مقاومت فلز جوش، فلز پایه، گلوگاه مؤثر و ضرایب آیین‌نامه‌ای محاسبه نشده‌اند.",
        "این گزارش ظرفیت طراحی یا حکم PASS/FAIL نیست.",
    )


def analyze_steel_weld_group(
    project, group_name, *, axial_force_N=0.0, moment_x_Nm=0.0, moment_y_Nm=0.0,
    shear_x_N=0.0, shear_y_N=0.0, moment_z_Nm=0.0
):
    try:
        record = project.steel_weld_groups[group_name]
        segments, member_id, section_id = weld_group_geometry_from_dict(record)
        if member_id not in project.members or section_id not in project.sections:
            raise ValueError("عضو یا مقطع مرجع گروه جوش در پروژه موجود نیست")
        if project.members[member_id].get("section") != section_id:
            raise ValueError("مقطع گروه جوش با مقطع تخصیص‌یافته به عضو یکسان نیست")
        values = (axial_force_N, moment_x_Nm, moment_y_Nm,
                  shear_x_N, shear_y_N, moment_z_Nm)
        if any(isinstance(v, bool) or not isinstance(v, (int, float))
               or not math.isfinite(v) for v in values):
            raise ValueError("بارهای گروه جوش باید عددی و متناهی باشند")
        response = analyze_elastic_weld_group_out_of_plane(
            segments, axial_force_N=axial_force_N,
            moment_x_Nm=moment_x_Nm, moment_y_Nm=moment_y_Nm,
        )
        in_plane = analyze_elastic_weld_group(
            tuple(WeldSegment(s.segment_id, s.x1_m, s.y1_m, s.x2_m, s.y2_m)
                  for s in segments),
            shear_x_N=shear_x_N, shear_y_N=shear_y_N, moment_z_Nm=moment_z_Nm,
        )
        for actual, expected, label in (
            (response.recovered_axial_N, axial_force_N, "نیروی محوری"),
            (response.recovered_moment_x_Nm, moment_x_Nm, "لنگر x"),
            (response.recovered_moment_y_Nm, moment_y_Nm, "لنگر y"),
            (in_plane.recovered_shear_x_N, shear_x_N, "برش x"),
            (in_plane.recovered_shear_y_N, shear_y_N, "برش y"),
            (in_plane.recovered_moment_z_Nm, moment_z_Nm, "لنگر z"),
        ):
            if not math.isclose(actual, expected, rel_tol=1e-9, abs_tol=1e-6):
                raise ValueError(f"تعادل {label} در گروه جوش برقرار نیست")
    except (AttributeError, KeyError, TypeError, ValueError, OverflowError) as exc:
        raise SpaceProjectError(
            f"تحلیل گروه جوش {group_name!r} ناموفق بود: {exc}"
        ) from exc
    combined = []
    if len(response.endpoint_forces) != len(in_plane.endpoint_forces):
        raise SpaceProjectError("تعداد نقاط انتهایی پاسخ‌های جوش با یکدیگر سازگار نیست")
    for out_force, in_force in zip(response.endpoint_forces, in_plane.endpoint_forces):
        if out_force.segment_id != in_force.segment_id or (
            not math.isclose(out_force.x_m, in_force.x_m, abs_tol=1e-12)
            or not math.isclose(out_force.y_m, in_force.y_m, abs_tol=1e-12)
        ):
            raise SpaceProjectError("ترتیب یا مختصات نقاط انتهایی پاسخ‌های جوش سازگار نیست")
        resultant = math.sqrt(
            in_force.force_x_N_per_m ** 2 + in_force.force_y_N_per_m ** 2
            + out_force.force_z_N_per_m ** 2
        )
        combined.append({
            "segment_id": out_force.segment_id,
            "x_m": out_force.x_m,
            "y_m": out_force.y_m,
            "force_x_N_per_m": in_force.force_x_N_per_m,
            "force_y_N_per_m": in_force.force_y_N_per_m,
            "force_z_N_per_m": out_force.force_z_N_per_m,
            "resultant_N_per_m": resultant,
        })
    return SteelWeldGroupAnalysisReport(
        group_name, member_id, section_id, record["geometry_sha256"],
        response, in_plane, tuple(combined),
        max(item["resultant_N_per_m"] for item in combined),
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
        f"- بیشینه برآیند سه‌بعدی جریان نیرو: {report.maximum_combined_endpoint_force_N_per_m:.9g} N/m",
        "",
        "## جریان نیروی ترکیبی در نقاط انتهایی",
        "| قطعه | x (m) | y (m) | qx (N/m) | qy (N/m) | qz (N/m) | برآیند (N/m) |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for item in report.combined_endpoint_forces:
        lines.append(
            f"| {item['segment_id']} | {item['x_m']:.9g} | {item['y_m']:.9g} | "
            f"{item['force_x_N_per_m']:.9g} | {item['force_y_N_per_m']:.9g} | "
            f"{item['force_z_N_per_m']:.9g} | {item['resultant_N_per_m']:.9g} |"
        )
    lines.extend(["", "## محدودیت‌ها"])
    lines.extend(f"- {item}" for item in report.limitations)
    return "\n".join(lines) + "\n"

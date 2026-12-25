"""Service pipeline for elastic bolted-connection mechanics; no code capacities."""
from dataclasses import dataclass

from structpin.design.steel.connection_geometry import (
    geometry_from_dict,
    validate_connection_geometry,
)
from structpin.design.steel.bolt_group_mechanics import (
    analyze_elastic_bolt_group_combined,
)
from structpin.services.space_project import SpaceProjectError
from structpin.units import REGISTRY


CONNECTION_LIMIT_STATES = (
    ("bolt_tension", "کشش پیچ"),
    ("bolt_shear", "برش پیچ"),
    ("bolt_interaction", "اندرکنش کشش و برش پیچ"),
    ("bearing", "لهیدگی سوراخ"),
    ("tearout", "پارگی لبه"),
    ("block_shear", "پارگی بلوکی"),
    ("net_section", "گسیختگی سطح خالص"),
    ("plate_bending", "خمش ورق اتصال"),
    ("weld", "جوش (در این تحلیل پیچی محاسبه نمی‌شود)"),
)


@dataclass(frozen=True)
class ConnectionLimitStateStatus:
    check_id: str
    title: str
    status: str = "NOT_VERIFIABLE"
    reason: str = "ظرفیت آیین‌نامه‌ای و منبع Verified برای این کنترل فعال نیست"


@dataclass(frozen=True)
class SteelConnectionAnalysisReport:
    connection_name: str
    geometry: object
    geometry_report: object
    response: object
    limit_states: tuple
    status: str = "MECHANICS_ONLY_NOT_DESIGN_CAPACITY"
    capacity_status: str = "NOT_VERIFIABLE"
    reasons: tuple = (
        "نیروهای پیچ فقط با فرض الاستیک و سختی برابر توزیع شده‌اند.",
        "این گزارش ظرفیت پیچ، لهیدگی، پارگی، سطح خالص، جوش یا حکم PASS/FAIL تولید نمی‌کند.",
    )


def analyze_steel_connection(
    project,
    connection_name,
    *,
    axial_force_N=0.0,
    moment_x_Nm=0.0,
    moment_y_Nm=0.0,
    shear_x_N=0.0,
    shear_y_N=0.0,
    moment_z_Nm=0.0,
):
    try:
        record = project.steel_connections[connection_name]
        geometry = geometry_from_dict(record)
        if geometry.member_id not in project.members:
            raise ValueError(f"عضو {geometry.member_id!r} در پروژه وجود ندارد")
        if geometry.section_id not in project.sections:
            raise ValueError(f"مقطع {geometry.section_id!r} در پروژه وجود ندارد")
        assigned_section = project.members[geometry.member_id].get("section")
        if assigned_section and assigned_section != geometry.section_id:
            raise ValueError("مقطع هندسهٔ اتصال با مقطع تخصیص‌یافته به عضو متفاوت است")
        geometry_report = validate_connection_geometry(geometry)
        response = analyze_elastic_bolt_group_combined(
            geometry,
            axial_force_N=axial_force_N,
            moment_x_Nm=moment_x_Nm,
            moment_y_Nm=moment_y_Nm,
            shear_x_N=shear_x_N,
            shear_y_N=shear_y_N,
            moment_z_Nm=moment_z_Nm,
        )
    except (AttributeError, KeyError, TypeError, ValueError, OverflowError) as exc:
        raise SpaceProjectError(
            f"تحلیل مکانیکی اتصال {connection_name!r} ناموفق بود: {exc}"
        ) from exc
    return SteelConnectionAnalysisReport(
        connection_name,
        geometry,
        geometry_report,
        response,
        tuple(ConnectionLimitStateStatus(*item) for item in CONNECTION_LIMIT_STATES),
    )


def steel_connection_report_text(report):
    """Create a reproducible Markdown mechanics report; no design capacity is implied."""
    response = report.response
    lines = [
        f"# گزارش مکانیکی اتصال فولادی: {report.connection_name}",
        "",
        f"- وضعیت تحلیل: **{report.status}**",
        f"- وضعیت ظرفیت طراحی: **{report.capacity_status}**",
        f"- شناسه عضو: {report.geometry.member_id}",
        f"- شناسه مقطع: {report.geometry.section_id}",
        f"- نوع اتصال: {report.geometry.connection_type}",
        f"- وضعیت هندسه: {report.geometry_report.status}",
        f"- SHA-256 هندسه: `{report.geometry.digest()}`",
        "",
        "## تعادل گروه پیچ",
        f"- نیروی محوری بازیابی‌شده: {REGISTRY.convert(response.axial_response.recovered_axial_force_N, 'N', 'kN'):.9g} kN",
        f"- لنگر x بازیابی‌شده: {REGISTRY.convert(response.axial_response.recovered_moment_x_Nm, 'N.m', 'kN.m'):.9g} kN·m",
        f"- لنگر y بازیابی‌شده: {REGISTRY.convert(response.axial_response.recovered_moment_y_Nm, 'N.m', 'kN.m'):.9g} kN·m",
        f"- برش x بازیابی‌شده: {REGISTRY.convert(response.shear_response.recovered_shear_x_N, 'N', 'kN'):.9g} kN",
        f"- برش y بازیابی‌شده: {REGISTRY.convert(response.shear_response.recovered_shear_y_N, 'N', 'kN'):.9g} kN",
        f"- پیچش z بازیابی‌شده: {REGISTRY.convert(response.shear_response.recovered_moment_z_Nm, 'N.m', 'kN.m'):.9g} kN·m",
        "",
        "## نیروهای هر پیچ",
        "",
        "| سوراخ | N (kN) | Vx (kN) | Vy (kN) | برآیند برش (kN) | برآیند کل (kN) |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for bolt in response.bolt_forces:
        lines.append(
            f"| {bolt.hole_id} | {REGISTRY.convert(bolt.axial_force_N, 'N', 'kN'):.9g} | "
            f"{REGISTRY.convert(bolt.shear_x_N, 'N', 'kN'):.9g} | "
            f"{REGISTRY.convert(bolt.shear_y_N, 'N', 'kN'):.9g} | "
            f"{REGISTRY.convert(bolt.resultant_shear_N, 'N', 'kN'):.9g} | "
            f"{REGISTRY.convert(bolt.resultant_force_N, 'N', 'kN'):.9g} |"
        )
    lines.extend(["", "## موانع هندسی"])
    lines.extend(f"- {item}" for item in report.geometry_report.blockers)
    lines.extend(["", "## کنترل‌های ظرفیت"])
    lines.extend(f"- {item.title}: **{item.status}** — {item.reason}" for item in report.limit_states)
    lines.extend(["", "## محدودیت‌ها"])
    lines.extend(f"- {reason}" for reason in report.reasons)
    lines.append("")
    return "\n".join(lines)

"""Service pipeline for elastic bolted-connection mechanics; no code capacities."""
from dataclasses import dataclass
import math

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


def _validate_combined_response(geometry, response, expected_loads):
    """Treat the mechanics result as untrusted until identity and equilibrium reconcile."""
    if response.member_id != geometry.member_id:
        raise ValueError("شناسه عضو در پاسخ مکانیکی با هندسه یکسان نیست")
    digest = geometry.digest()
    if response.geometry_sha256 != digest:
        raise ValueError("هش هندسه در پاسخ مکانیکی با ورودی یکسان نیست")
    if response.is_test_data != geometry.source.is_test_data:
        raise ValueError("نشان داده آزمایشی پاسخ با منبع هندسه یکسان نیست")

    axial = response.axial_response
    shear = response.shear_response
    if response.status != "MECHANICS_ONLY_NOT_DESIGN_CAPACITY" or axial.status != "MECHANICS_ONLY_NOT_DESIGN_CAPACITY" or shear.status != "MECHANICS_ONLY_NOT_DESIGN_CAPACITY":
        raise ValueError("وضعیت پاسخ مکانیکی معتبر نیست")
    for component in (axial, shear):
        if component.member_id != geometry.member_id or component.geometry_sha256 != digest:
            raise ValueError("هویت هندسه در زیرپاسخ مکانیکی یکسان نیست")
        if component.is_test_data != geometry.source.is_test_data:
            raise ValueError("منشأ زیرپاسخ مکانیکی با هندسه یکسان نیست")

    expected_ids = tuple(hole.hole_id for hole in geometry.holes)
    axial_ids = tuple(item.hole_id for item in axial.bolt_forces)
    shear_ids = tuple(item.hole_id for item in shear.bolt_forces)
    combined_ids = tuple(item.hole_id for item in response.bolt_forces)
    if not expected_ids or axial_ids != expected_ids or shear_ids != expected_ids or combined_ids != expected_ids:
        raise ValueError("هویت یا ترتیب پیچ‌ها در پاسخ مکانیکی با هندسه یکسان نیست")

    def reconcile(actual, expected, label):
        if (isinstance(actual, bool) or not isinstance(actual, (int, float))
                or isinstance(expected, bool) or not isinstance(expected, (int, float))
                or not math.isfinite(actual) or not math.isfinite(expected)
                or not math.isclose(actual, expected, rel_tol=1e-9, abs_tol=1e-6)):
            raise ValueError(f"تعادل {label} در پاسخ مکانیکی برقرار نیست")

    # Reconcile reported group geometry as well as the applied/recovered loads.
    # A forged response must not be able to carry valid forces with unrelated centroids
    # or a fabricated polar sum in the report.
    count = len(geometry.holes)
    expected_cx = math.fsum(hole.x.value_m / count for hole in geometry.holes)
    expected_cy = math.fsum(hole.y.value_m / count for hole in geometry.holes)
    expected_offsets = tuple(
        (hole.x.value_m - expected_cx, hole.y.value_m - expected_cy)
        for hole in geometry.holes
    )
    expected_polar_sum = math.fsum(x * x + y * y for x, y in expected_offsets)
    for actual, expected, label in (
        (axial.centroid_x_m, expected_cx, "مرکز محوری x"),
        (axial.centroid_y_m, expected_cy, "مرکز محوری y"),
        (shear.centroid_x_m, expected_cx, "مرکز برشی x"),
        (shear.centroid_y_m, expected_cy, "مرکز برشی y"),
        (shear.polar_sum_m2, expected_polar_sum, "ممان قطبی گروه پیچ"),
    ):
        reconcile(actual, expected, label)
    for bolt, axial_bolt, (expected_x, expected_y) in zip(
            shear.bolt_forces, axial.bolt_forces, expected_offsets):
        reconcile(bolt.x_from_centroid_m, expected_x, f"مختصات نسبی x پیچ {bolt.hole_id}")
        reconcile(bolt.y_from_centroid_m, expected_y, f"مختصات نسبی y پیچ {bolt.hole_id}")
        reconcile(axial_bolt.axial_force_N, axial_bolt.axial_force_N,
                  f"نیروی محوری پیچ {axial_bolt.hole_id}")

    for actual, expected, label in (
        (axial.applied_axial_force_N, expected_loads["axial_force_N"], "بار محوری درخواستی"),
        (axial.applied_moment_x_Nm, expected_loads["moment_x_Nm"], "لنگر x درخواستی"),
        (axial.applied_moment_y_Nm, expected_loads["moment_y_Nm"], "لنگر y درخواستی"),
        (shear.applied_shear_x_N, expected_loads["shear_x_N"], "برش x درخواستی"),
        (shear.applied_shear_y_N, expected_loads["shear_y_N"], "برش y درخواستی"),
        (shear.applied_moment_z_Nm, expected_loads["moment_z_Nm"], "پیچش z درخواستی"),
        (axial.recovered_axial_force_N, axial.applied_axial_force_N, "نیروی محوری"),
        (axial.recovered_moment_x_Nm, axial.applied_moment_x_Nm, "لنگر x"),
        (axial.recovered_moment_y_Nm, axial.applied_moment_y_Nm, "لنگر y"),
        (shear.recovered_shear_x_N, shear.applied_shear_x_N, "برش x"),
        (shear.recovered_shear_y_N, shear.applied_shear_y_N, "برش y"),
        (shear.recovered_moment_z_Nm, shear.applied_moment_z_Nm, "لنگر z"),
    ):
        reconcile(actual, expected, label)

    for bolt, axial_bolt, shear_bolt in zip(
            response.bolt_forces, axial.bolt_forces, shear.bolt_forces):
        values = (bolt.axial_force_N, bolt.shear_x_N, bolt.shear_y_N,
                  bolt.resultant_shear_N, bolt.resultant_force_N)
        if any(isinstance(value, bool) or not isinstance(value, (int, float))
               or not math.isfinite(value) for value in values):
            raise ValueError("نیروی پیچ در پاسخ مکانیکی باید متناهی و عددی باشد")
        reconcile(bolt.axial_force_N, axial_bolt.axial_force_N,
                  f"نیروی محوری پیچ {bolt.hole_id}")
        reconcile(bolt.shear_x_N, shear_bolt.shear_x_N, f"برش x پیچ {bolt.hole_id}")
        reconcile(bolt.shear_y_N, shear_bolt.shear_y_N, f"برش y پیچ {bolt.hole_id}")
        reconcile(bolt.resultant_shear_N, shear_bolt.resultant_shear_N,
                  f"برآیند برش پیچ {bolt.hole_id}")
        reconcile(bolt.resultant_shear_N, math.hypot(bolt.shear_x_N, bolt.shear_y_N),
                  f"برآیند برش پیچ {bolt.hole_id}")
        reconcile(bolt.resultant_force_N, math.hypot(bolt.axial_force_N, bolt.resultant_shear_N),
                  f"برآیند کل پیچ {bolt.hole_id}")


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
        if assigned_section != geometry.section_id:
            raise ValueError("مقطع هندسهٔ اتصال با مقطع تخصیص‌یافته به عضو یکسان نیست یا تخصیص ندارد")
        geometry_report = validate_connection_geometry(geometry)
        if geometry_report.status != "raw_consistent":
            raise ValueError("هندسه برای تحلیل مکانیکی قابل اتکا نیست: " + "؛ ".join(geometry_report.reasons))
        response = analyze_elastic_bolt_group_combined(
            geometry,
            axial_force_N=axial_force_N,
            moment_x_Nm=moment_x_Nm,
            moment_y_Nm=moment_y_Nm,
            shear_x_N=shear_x_N,
            shear_y_N=shear_y_N,
            moment_z_Nm=moment_z_Nm,
        )
        _validate_combined_response(geometry, response, {"axial_force_N": axial_force_N, "moment_x_Nm": moment_x_Nm, "moment_y_Nm": moment_y_Nm, "shear_x_N": shear_x_N, "shear_y_N": shear_y_N, "moment_z_Nm": moment_z_Nm})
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

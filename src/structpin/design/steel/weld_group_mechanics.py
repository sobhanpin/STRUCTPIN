"""Elastic line-weld group mechanics under a rigid connected-plate assumption.

This module computes only force flow per unit weld length. It does not infer
weld throat, electrode strength, effective length, resistance factors, or code
capacity. All weld segments are assumed to have equal stiffness per unit
length; unequal weld sizes/stiffnesses are deliberately unsupported.
"""
from dataclasses import dataclass
import math


STATUS_MECHANICS_ONLY = "MECHANICS_ONLY_NOT_DESIGN_CAPACITY"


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


@dataclass(frozen=True)
class WeldSegment:
    segment_id: str
    x1_m: float
    y1_m: float
    x2_m: float
    y2_m: float


@dataclass(frozen=True)
class WeldLineForce:
    segment_id: str
    x_m: float
    y_m: float
    force_x_N_per_m: float
    force_y_N_per_m: float
    resultant_N_per_m: float


@dataclass(frozen=True)
class WeldGroupResponse:
    segments: tuple
    total_length_m: float
    centroid_x_m: float
    centroid_y_m: float
    polar_line_moment_m3: float
    applied_shear_x_N: float
    applied_shear_y_N: float
    applied_moment_z_Nm: float
    recovered_shear_x_N: float
    recovered_shear_y_N: float
    recovered_moment_z_Nm: float
    endpoint_forces: tuple
    maximum_endpoint_force_N_per_m: float
    status: str = STATUS_MECHANICS_ONLY
    limitations: tuple = (
        "فرض سختی یکسان به ازای واحد طول برای تمام خطوط جوش",
        "ضخامت مؤثر گلوگاه، اندازه جوش و الکترود محاسبه یا حدس زده نشده‌اند",
        "تنش موضعی، تمرکز تنش، مقاومت جوش و ضرایب آیین‌نامه‌ای محاسبه نمی‌شوند",
        "این پاسخ ظرفیت طراحی یا حکم PASS/FAIL نیست",
    )


def analyze_elastic_weld_group(
    segments,
    *,
    shear_x_N=0.0,
    shear_y_N=0.0,
    moment_z_Nm=0.0,
):
    """Return elastic weld-line force flow for explicit 2D straight segments.

    Coordinates are metres; applied forces are newtons and moment is N*m.
    Force flow is N/m. The connected plate is assumed rigid and all weld lines
    have equal stiffness per unit length. The load resultant is referenced to
    the weld-group centroid; eccentricity must be supplied as moment_z_Nm.
    """
    try:
        items = tuple(segments)
    except TypeError as exc:
        raise ValueError("فهرست خطوط جوش باید قابل پیمایش باشد") from exc
    if not items:
        raise ValueError("گروه جوش باید دست‌کم یک قطعه خطی داشته باشد")
    seen = set()
    normalized = []
    lengths = []
    for item in items:
        if not isinstance(item, WeldSegment):
            raise ValueError("هر عضو گروه جوش باید WeldSegment باشد")
        if not isinstance(item.segment_id, str) or not item.segment_id.strip():
            raise ValueError("شناسه قطعه جوش باید رشته غیرخالی باشد")
        if item.segment_id in seen:
            raise ValueError("شناسه قطعه جوش تکراری است")
        seen.add(item.segment_id)
        x1 = _finite(item.x1_m, "مختصات x ابتدا")
        y1 = _finite(item.y1_m, "مختصات y ابتدا")
        x2 = _finite(item.x2_m, "مختصات x انتها")
        y2 = _finite(item.y2_m, "مختصات y انتها")
        length = _finite(math.hypot(x2 - x1, y2 - y1), "طول قطعه جوش")
        if length <= 0.0:
            raise ValueError("طول هر قطعه جوش باید مثبت باشد")
        normalized.append(WeldSegment(item.segment_id, x1, y1, x2, y2))
        lengths.append(length)

    vx = _finite(shear_x_N, "برش اعمالی x")
    vy = _finite(shear_y_N, "برش اعمالی y")
    mz = _finite(moment_z_Nm, "لنگر اعمالی حول z")
    total_length = _finite(math.fsum(lengths), "طول کل خطوط جوش")
    if total_length <= 0.0:
        raise ValueError("طول کل خطوط جوش باید مثبت باشد")

    cx = _finite(math.fsum(
        length * (segment.x1_m + segment.x2_m) / 2.0
        for segment, length in zip(normalized, lengths)
    ) / total_length, "مرکز گروه جوش x")
    cy = _finite(math.fsum(
        length * (segment.y1_m + segment.y2_m) / 2.0
        for segment, length in zip(normalized, lengths)
    ) / total_length, "مرکز گروه جوش y")

    polar_terms = []
    for segment, length in zip(normalized, lengths):
        x1, y1 = segment.x1_m - cx, segment.y1_m - cy
        x2, y2 = segment.x2_m - cx, segment.y2_m - cy
        dx, dy = x2 - x1, y2 - y1
        mean_square = (
            x1 * x1 + y1 * y1
            + x1 * dx + y1 * dy
            + (dx * dx + dy * dy) / 3.0
        )
        polar_terms.append(_finite(length * mean_square, "ممان قطبی خطی گروه جوش"))
    polar = _finite(math.fsum(polar_terms), "ممان قطبی خطی گروه جوش")
    if mz != 0.0 and polar <= 0.0:
        raise ValueError("آرایش خطوط جوش برای تعادل لنگر حول z کافی نیست")

    direct_x = _finite(vx / total_length, "جریان برش مستقیم x")
    direct_y = _finite(vy / total_length, "جریان برش مستقیم y")
    endpoint_forces = []
    recovered_x_terms, recovered_y_terms, recovered_m_terms = [], [], []
    for segment, length in zip(normalized, lengths):
        x1, y1 = segment.x1_m - cx, segment.y1_m - cy
        x2, y2 = segment.x2_m - cx, segment.y2_m - cy
        dx, dy = x2 - x1, y2 - y1
        # Integrate the linear force-flow field exactly along each segment.
        avg_x = _finite(direct_x - mz * (y1 + y2) / (2.0 * polar)
                        if polar > 0.0 else direct_x, "جریان جوش x")
        avg_y = _finite(direct_y + mz * (x1 + x2) / (2.0 * polar)
                        if polar > 0.0 else direct_y, "جریان جوش y")
        recovered_x_terms.append(length * avg_x)
        recovered_y_terms.append(length * avg_y)
        # Exact integral of x*q_y - y*q_x along a straight segment.
        mean_r2 = (x1*x1 + y1*y1 + x1*dx + y1*dy
                   + (dx*dx + dy*dy) / 3.0)
        mean_xy_cross = (x1*y2 - y1*x2)
        recovered_m_terms.append(length * (
            direct_y * (x1 + x2) / 2.0
            - direct_x * (y1 + y2) / 2.0
            + (mz * mean_r2 / polar if polar > 0.0 else 0.0)
        ))
        for x, y in ((x1, y1), (x2, y2)):
            qx = _finite(direct_x - mz * y / polar if polar > 0.0 else direct_x,
                         "جریان جوش x در انتها")
            qy = _finite(direct_y + mz * x / polar if polar > 0.0 else direct_y,
                         "جریان جوش y در انتها")
            endpoint_forces.append(WeldLineForce(
                segment.segment_id, x + cx, y + cy, qx, qy,
                _finite(math.hypot(qx, qy), "برآیند جریان جوش"),
            ))

    recovered_x = _finite(math.fsum(recovered_x_terms), "برش بازیابی‌شده x")
    recovered_y = _finite(math.fsum(recovered_y_terms), "برش بازیابی‌شده y")
    recovered_m = _finite(math.fsum(recovered_m_terms), "لنگر بازیابی‌شده")
    return WeldGroupResponse(
        tuple(normalized), total_length, cx, cy, polar, vx, vy, mz,
        recovered_x, recovered_y, recovered_m, tuple(endpoint_forces),
        max(item.resultant_N_per_m for item in endpoint_forces),
    )

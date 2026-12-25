"""Elastic bolt-group force distribution under a rigid-plate assumption.

Mechanics-only reference: no bolt shear/bearing, tear-out, block shear, slip,
prying, weld, code-factor, or connection-capacity checks.
Coordinates are metres, forces newtons, and in-plane moment is N*m.
"""
from dataclasses import dataclass
import math

from structpin.design.steel.connection_geometry import (
    ConnectionGeometry,
    STATUS_CONSISTENT,
    validate_connection_geometry,
)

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


@dataclass(frozen=True)
class BoltForce:
    hole_id: str
    x_from_centroid_m: float
    y_from_centroid_m: float
    shear_x_N: float
    shear_y_N: float
    resultant_shear_N: float


@dataclass(frozen=True)
class BoltGroupResponse:
    member_id: str
    geometry_sha256: str
    bolt_forces: tuple
    centroid_x_m: float
    centroid_y_m: float
    polar_sum_m2: float
    applied_shear_x_N: float
    applied_shear_y_N: float
    applied_moment_z_Nm: float
    recovered_shear_x_N: float
    recovered_shear_y_N: float
    recovered_moment_z_Nm: float
    is_test_data: bool
    status: str = STATUS_MECHANICS_ONLY


def analyze_elastic_bolt_group(
    geometry,
    *,
    shear_x_N=0.0,
    shear_y_N=0.0,
    moment_z_Nm=0.0,
):
    """Distribute in-plane shear and torsion by equal elastic bolt stiffness.

    Assumptions: equal translational stiffness, rigid connected plate in-plane,
    and linear elastic response. The applied load is at the bolt-group centroid;
    represent eccentricity as moment_z_Nm. This routine calculates no capacity.
    """
    if not isinstance(geometry, ConnectionGeometry):
        raise TypeError("geometry باید ConnectionGeometry باشد")
    report = validate_connection_geometry(geometry)
    if report.status != STATUS_CONSISTENT:
        raise ValueError("هندسهٔ اتصال برای توزیع نیروی گروه پیچ کامل نیست: "
                         + "؛ ".join(report.reasons))
    if geometry.connection_type != "bolted":
        raise ValueError("توزیع گروه پیچ فقط برای اتصال پیچی تعریف شده است")
    if not geometry.holes:
        raise ValueError("گروه پیچ باید دست‌کم یک سوراخ داشته باشد")

    vx = _finite(shear_x_N, "برش اعمالی x")
    vy = _finite(shear_y_N, "برش اعمالی y")
    mz = _finite(moment_z_Nm, "لنگر اعمالی حول z")
    count = len(geometry.holes)

    try:
        cx = math.fsum(hole.x.value_m / count for hole in geometry.holes)
        cy = math.fsum(hole.y.value_m / count for hole in geometry.holes)
    except (OverflowError, ValueError) as exc:
        raise ValueError("مرکز گروه پیچ خارج از محدودهٔ عددی است") from exc
    cx = _finite(cx, "مرکز گروه پیچ x")
    cy = _finite(cy, "مرکز گروه پیچ y")

    offsets = tuple(
        (_finite(hole.x.value_m - cx, "فاصلهٔ پیچ از مرکز x"),
         _finite(hole.y.value_m - cy, "فاصلهٔ پیچ از مرکز y"))
        for hole in geometry.holes
    )
    try:
        polar_sum = math.fsum(_finite(x * x + y * y, "مربع شعاع پیچ") for x, y in offsets)
    except (OverflowError, ValueError) as exc:
        raise ValueError("ممان قطبی گروه پیچ خارج از محدودهٔ عددی است") from exc
    polar_sum = _finite(polar_sum, "ممان قطبی گروه پیچ")

    if mz != 0.0 and polar_sum <= 0.0:
        raise ValueError("گروه پیچ هم‌مکان نمی‌تواند لنگر حول z را متعادل کند")

    direct_x = _finite(vx / count, "برش مستقیم هر پیچ x")
    direct_y = _finite(vy / count, "برش مستقیم هر پیچ y")
    bolt_forces = []
    for hole, (x, y) in zip(geometry.holes, offsets):
        if mz == 0.0:
            torsion_x = torsion_y = 0.0
        else:
            torsion_x = _finite(-mz * (y / polar_sum), "مؤلفهٔ پیچشی نیروی پیچ x")
            torsion_y = _finite(mz * (x / polar_sum), "مؤلفهٔ پیچشی نیروی پیچ y")
        fx = _finite(direct_x + torsion_x, "نیروی پیچ x")
        fy = _finite(direct_y + torsion_y, "نیروی پیچ y")
        bolt_forces.append(BoltForce(
            hole.hole_id, x, y, fx, fy, _finite(math.hypot(fx, fy), "برآیند نیروی پیچ")
        ))

    try:
        recovered_x = _finite(math.fsum(item.shear_x_N for item in bolt_forces), "برش بازیابی‌شده x")
        recovered_y = _finite(math.fsum(item.shear_y_N for item in bolt_forces), "برش بازیابی‌شده y")
        recovered_moment = _finite(math.fsum(
            item.x_from_centroid_m * item.shear_y_N
            - item.y_from_centroid_m * item.shear_x_N
            for item in bolt_forces
        ), "لنگر بازیابی‌شده")
    except (OverflowError, ValueError) as exc:
        raise ValueError("تعادل گروه پیچ خارج از محدودهٔ عددی است") from exc

    return BoltGroupResponse(
        geometry.member_id, geometry.digest(), tuple(bolt_forces), cx, cy, polar_sum,
        vx, vy, mz, recovered_x, recovered_y, recovered_moment, geometry.source.is_test_data,
    )

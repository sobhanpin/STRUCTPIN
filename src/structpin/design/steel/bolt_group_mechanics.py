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


@dataclass(frozen=True)
class BoltAxialForce:
    hole_id: str
    axial_force_N: float


@dataclass(frozen=True)
class BoltGroupAxialResponse:
    member_id: str
    geometry_sha256: str
    bolt_forces: tuple
    centroid_x_m: float
    centroid_y_m: float
    applied_axial_force_N: float
    applied_moment_x_Nm: float
    applied_moment_y_Nm: float
    recovered_axial_force_N: float
    recovered_moment_x_Nm: float
    recovered_moment_y_Nm: float
    is_test_data: bool
    status: str = STATUS_MECHANICS_ONLY


def _solve_three_by_three(matrix, rhs):
    """Solve a dimensionless 3x3 system with partial pivoting."""
    augmented = [
        [_finite(value, "درایهٔ ماتریس گروه پیچ") for value in row]
        + [_finite(rhs[index], "بردار بار گروه پیچ")]
        for index, row in enumerate(matrix)
    ]
    scale = max(abs(value) for row in matrix for value in row)
    if not math.isfinite(scale) or scale <= 0.0:
        raise ValueError("آرایش پیچ‌ها برای تعادل لنگر کافی نیست")
    threshold = math.ulp(scale) * 64.0
    for column in range(3):
        pivot_row = max(range(column, 3), key=lambda row: abs(augmented[row][column]))
        if abs(augmented[pivot_row][column]) <= threshold:
            raise ValueError("آرایش پیچ‌ها برای تعادل دو لنگر مستقل کافی نیست")
        if pivot_row != column:
            augmented[column], augmented[pivot_row] = augmented[pivot_row], augmented[column]
        pivot = augmented[column][column]
        augmented[column] = [_finite(value / pivot, "حذف گاوسی") for value in augmented[column]]
        for row in range(3):
            if row == column:
                continue
            factor = augmented[row][column]
            augmented[row] = [
                _finite(augmented[row][index] - factor * augmented[column][index], "حذف گاوسی")
                for index in range(4)
            ]
    return tuple(_finite(augmented[index][3], "جابجایی تعمیم‌یافتهٔ گروه پیچ") for index in range(3))


def analyze_elastic_bolt_group_axial(
    geometry,
    *,
    axial_force_N=0.0,
    moment_x_Nm=0.0,
    moment_y_Nm=0.0,
):
    """Distribute axial tension/compression and biaxial bending to equal-stiffness bolts.

    Positive axial force is tension. The connected plate is rigid, all bolts have
    equal axial stiffness, and response is linear elastic. Biaxial moment requires
    a non-collinear bolt layout. No prying, contact, uplift separation, or capacity
    checks are included.
    """
    if not isinstance(geometry, ConnectionGeometry):
        raise TypeError("geometry باید ConnectionGeometry باشد")
    report = validate_connection_geometry(geometry)
    if report.status != STATUS_CONSISTENT:
        raise ValueError("هندسهٔ اتصال برای توزیع نیروی گروه پیچ کامل نیست: "
                         + "؛ ".join(report.reasons))
    if geometry.connection_type != "bolted":
        raise ValueError("توزیع نیروی محوری فقط برای اتصال پیچی تعریف شده است")
    if not geometry.holes:
        raise ValueError("گروه پیچ باید دست‌کم یک سوراخ داشته باشد")

    axial = _finite(axial_force_N, "نیروی محوری اعمالی")
    mx = _finite(moment_x_Nm, "لنگر اعمالی حول x")
    my = _finite(moment_y_Nm, "لنگر اعمالی حول y")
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

    if mx == 0.0 and my == 0.0:
        forces = tuple(_finite(axial / count, "نیروی محوری هر پیچ") for _ in geometry.holes)
    else:
        length_scale = _finite(max(math.hypot(x, y) for x, y in offsets),
                               "مقیاس هندسی گروه پیچ")
        if length_scale <= 0.0:
            raise ValueError("مقیاس هندسی گروه پیچ باید مثبت باشد")
        normalized = tuple((x / length_scale, y / length_scale) for x, y in offsets)
        basis = tuple((1.0, y, -x) for x, y in normalized)
        matrix = tuple(tuple(
            _finite(math.fsum(row[i] * row[j] for row in basis), "سختی هندسی گروه پیچ")
            for j in range(3)
        ) for i in range(3))
        rhs = (
            axial,
            _finite(mx / length_scale, "لنگر نرمال‌شده حول x"),
            _finite(my / length_scale, "لنگر نرمال‌شده حول y"),
        )
        generalized = _solve_three_by_three(matrix, rhs)
        forces = tuple(
            _finite(math.fsum(basis[index][dof] * generalized[dof] for dof in range(3)),
                    "نیروی محوری پیچ")
            for index in range(count)
        )

    bolt_forces = tuple(
        BoltAxialForce(hole.hole_id, force)
        for hole, force in zip(geometry.holes, forces)
    )
    try:
        recovered_axial = _finite(math.fsum(forces), "نیروی محوری بازیابی‌شده")
        recovered_mx = _finite(math.fsum(
            offset[1] * force for offset, force in zip(offsets, forces)
        ), "لنگر بازیابی‌شده حول x")
        recovered_my = _finite(math.fsum(
            -offset[0] * force for offset, force in zip(offsets, forces)
        ), "لنگر بازیابی‌شده حول y")
    except (OverflowError, ValueError) as exc:
        raise ValueError("تعادل محوری گروه پیچ خارج از محدودهٔ عددی است") from exc

    return BoltGroupAxialResponse(
        geometry.member_id, geometry.digest(), bolt_forces, cx, cy,
        axial, mx, my, recovered_axial, recovered_mx, recovered_my,
        geometry.source.is_test_data,
    )


@dataclass(frozen=True)
class BoltCombinedForce:
    hole_id: str
    axial_force_N: float
    shear_x_N: float
    shear_y_N: float
    resultant_shear_N: float
    resultant_force_N: float


@dataclass(frozen=True)
class BoltGroupCombinedResponse:
    member_id: str
    geometry_sha256: str
    bolt_forces: tuple
    axial_response: BoltGroupAxialResponse
    shear_response: BoltGroupResponse
    is_test_data: bool
    status: str = STATUS_MECHANICS_ONLY


def analyze_elastic_bolt_group_combined(
    geometry,
    *,
    axial_force_N=0.0,
    moment_x_Nm=0.0,
    moment_y_Nm=0.0,
    shear_x_N=0.0,
    shear_y_N=0.0,
    moment_z_Nm=0.0,
):
    """Combine equal-stiffness axial/biaxial and in-plane shear/torsion mechanics."""
    axial = analyze_elastic_bolt_group_axial(
        geometry,
        axial_force_N=axial_force_N,
        moment_x_Nm=moment_x_Nm,
        moment_y_Nm=moment_y_Nm,
    )
    shear = analyze_elastic_bolt_group(
        geometry,
        shear_x_N=shear_x_N,
        shear_y_N=shear_y_N,
        moment_z_Nm=moment_z_Nm,
    )
    if tuple(item.hole_id for item in axial.bolt_forces) != tuple(
        item.hole_id for item in shear.bolt_forces
    ):
        raise ValueError("ترتیب/هویت سوراخ‌ها در پاسخ محوری و برشی یکسان نیست")
    combined = tuple(
        BoltCombinedForce(
            axial_force.hole_id,
            axial_force.axial_force_N,
            shear_force.shear_x_N,
            shear_force.shear_y_N,
            shear_force.resultant_shear_N,
            _finite(math.hypot(axial_force.axial_force_N, shear_force.resultant_shear_N),
                    "برآیند نیروی کل پیچ"),
        )
        for axial_force, shear_force in zip(axial.bolt_forces, shear.bolt_forces)
    )
    return BoltGroupCombinedResponse(
        geometry.member_id, geometry.digest(), combined, axial, shear,
        geometry.source.is_test_data,
    )

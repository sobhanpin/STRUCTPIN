"""Out-of-plane elastic line-weld group mechanics (mechanics only).

The weld group is represented by straight segments in the global XY plane.
The out-of-plane line force is qz = a + b*y - c*x, with coefficients found
from the exact line-integral equilibrium system. No weld capacity is inferred.
"""
from dataclasses import dataclass
import math

STATUS_MECHANICS_ONLY = "MECHANICS_ONLY_NOT_DESIGN_CAPACITY"


def _finite(value, label):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label} باید عدد متناهی باشد")
    result = float(value)
    if not math.isfinite(result):
        raise ValueError(f"{label} باید عدد متناهی باشد")
    return result


@dataclass(frozen=True)
class WeldSegment3D:
    segment_id: str
    x1_m: float
    y1_m: float
    x2_m: float
    y2_m: float


@dataclass(frozen=True)
class WeldOutOfPlaneEndpointForce:
    segment_id: str
    x_m: float
    y_m: float
    force_z_N_per_m: float


@dataclass(frozen=True)
class WeldOutOfPlaneResponse:
    total_length_m: float
    centroid_x_m: float
    centroid_y_m: float
    applied_axial_N: float
    applied_moment_x_Nm: float
    applied_moment_y_Nm: float
    recovered_axial_N: float
    recovered_moment_x_Nm: float
    recovered_moment_y_Nm: float
    coefficients: tuple
    endpoint_forces: tuple
    maximum_endpoint_force_N_per_m: float
    status: str = STATUS_MECHANICS_ONLY
    limitations: tuple = (
        "فرض صفحه صلب و سختی یکسان به ازای واحد طول جوش",
        "فقط جریان نیروی الاستیک خارج از صفحه محاسبه می‌شود",
        "گلوگاه، الکترود، مقاومت، ضرایب و ظرفیت آیین‌نامه‌ای محاسبه نمی‌شوند",
        "این پاسخ ظرفیت طراحی یا حکم PASS/FAIL نیست",
    )


def _integrals(segment, cx, cy):
    """Return exact integrals of 1, y, -x, y², -xy, x² over one line."""
    x0, y0 = segment.x1_m - cx, segment.y1_m - cy
    dx, dy = segment.x2_m - segment.x1_m, segment.y2_m
    length = math.hypot(dx, dy)
    # Uniform line parameter t in [0, 1]; polynomial averages are exact.
    avg_x = x0 + dx / 2.0
    avg_y = y0 + dy / 2.0
    avg_x2 = x0*x0 + x0*dx + dx*dx/3.0
    avg_y2 = y0*y0 + y0*dy + dy*dy/3.0
    avg_xy = x0*y0 + (x0*dy + y0*dx)/2.0 + dx*dy/3.0
    return (length, length*avg_y, -length*avg_x,
            length*avg_y2, -length*avg_xy, length*avg_x2)


def _solve3(matrix, rhs):
    """Gaussian elimination with scaled pivoting; reject singular geometry."""
    a = [list(map(float, row)) + [float(rhs[i])] for i, row in enumerate(matrix)]
    scale = max((abs(v) for row in matrix for v in row), default=0.0)
    if not math.isfinite(scale) or scale == 0.0:
        raise ValueError("هندسه گروه جوش برای تعادل سه‌محوره کافی نیست")
    for col in range(3):
        pivot = max(range(col, 3), key=lambda r: abs(a[r][col]))
        if abs(a[pivot][col]) <= 1e-12 * scale:
            raise ValueError("آرایش خطوط جوش برای بار خارج از صفحه پایدار نیست")
        a[col], a[pivot] = a[pivot], a[col]
        divisor = a[col][col]
        for j in range(col, 4):
            a[col][j] /= divisor
        for row in range(3):
            if row == col:
                continue
            factor = a[row][col]
            for j in range(col, 4):
                a[row][j] -= factor * a[col][j]
    result = tuple(a[i][3] for i in range(3))
    if not all(math.isfinite(v) for v in result):
        raise ValueError("حل جریان جوش خارج از صفحه نامتناهی شد")
    return result


def analyze_elastic_weld_group_out_of_plane(
    segments, *, axial_force_N=0.0, moment_x_Nm=0.0, moment_y_Nm=0.0
):
    """Analyze qz = a + b*y - c*x and recover N, Mx, My exactly.

    Coordinates are metres, force is N, moments are N*m, and qz is N/m.
    Moments are taken about the weld-group length centroid.
    """
    try:
        items = tuple(segments)
    except TypeError as exc:
        raise ValueError("فهرست خطوط جوش باید قابل پیمایش باشد") from exc
    if not items:
        raise ValueError("گروه جوش باید دست‌کم یک قطعه خطی داشته باشد")
    seen, normalized, lengths = set(), [], []
    for item in items:
        if not isinstance(item, WeldSegment3D):
            raise ValueError("هر عضو باید WeldSegment3D باشد")
        if not isinstance(item.segment_id, str) or not item.segment_id.strip():
            raise ValueError("شناسه قطعه جوش باید رشته غیرخالی باشد")
        if item.segment_id in seen:
            raise ValueError("شناسه قطعه جوش تکراری است")
        seen.add(item.segment_id)
        coords = tuple(_finite(v, "مختصات قطعه جوش") for v in
                       (item.x1_m, item.y1_m, item.x2_m, item.y2_m))
        length = math.hypot(coords[2]-coords[0], coords[3]-coords[1])
        if not math.isfinite(length) or length <= 0.0:
            raise ValueError("طول هر قطعه جوش باید مثبت باشد")
        normalized.append(WeldSegment3D(item.segment_id, *coords))
        lengths.append(length)
    p = _finite(axial_force_N, "نیروی محوری")
    mx = _finite(moment_x_Nm, "لنگر حول x")
    my = _finite(moment_y_Nm, "لنگر حول y")
    total = math.fsum(lengths)
    cx = math.fsum(l*(s.x1_m+s.x2_m)/2 for s, l in zip(normalized, lengths))/total
    cy = math.fsum(l*(s.y1_m+s.y2_m)/2 for s, l in zip(normalized, lengths))/total

    sums = [math.fsum(row[i] for row in
                      (_integrals(s, cx, cy) for s in normalized))
            for i in range(6)]
    l0, iy, minus_ix, iyy, minus_ixy, ixx = sums
    matrix = ((l0, iy, minus_ix),
              (iy, iyy, minus_ixy),
              (minus_ix, minus_ixy, ixx))
    a, b, c = _solve3(matrix, (p, mx, my))

    endpoints, recovered = [], [0.0, 0.0, 0.0]
    for segment in normalized:
        x1, y1 = segment.x1_m-cx, segment.y1_m-cy
        x2, y2 = segment.x2_m-cx, segment.y2_m-cy
        row = _integrals(segment, cx, cy)
        recovered[0] += a*row[0] + b*row[1] + c*row[2]
        recovered[1] += a*row[1] + b*row[3] + c*row[4]
        recovered[2] += a*row[2] + b*row[4] + c*row[5]
        for x, y in ((x1, y1), (x2, y2)):
            qz = _finite(a+b*y+c*(-x), "جریان جوش خارج از صفحه")
            endpoints.append(WeldOutOfPlaneEndpointForce(
                segment.segment_id, x+cx, y+cy, qz))
    recovered = tuple(_finite(v, "برآیند بازیابی‌شده") for v in recovered)
    forces = tuple(endpoints)
    return WeldOutOfPlaneResponse(
        total, cx, cy, p, mx, my, *recovered, (a, b, c), forces,
        max(abs(item.force_z_N_per_m) for item in forces),
    )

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
    try:
        result = float(value)
    except (OverflowError, TypeError, ValueError) as exc:
        raise ValueError(f"{label} باید عدد متناهی باشد") from exc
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


def _integrals(segment, cx, cy, length=None):
    """Return exact integrals of 1, y, -x, y², -xy, x² over one line."""
    x0, y0 = segment.x1_m - cx, segment.y1_m - cy
    dx, dy = segment.x2_m - segment.x1_m, segment.y2_m - segment.y1_m
    if length is None:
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

    integrals = tuple(
        _integrals(segment, cx, cy, length)
        for segment, length in zip(normalized, lengths)
    )
    sums = [math.fsum(row[i] for row in integrals) for i in range(6)]
    l0, iy, minus_ix, iyy, minus_ixy, ixx = sums
    if l0 != total:
        raise ValueError("طول انتگرالی گروه جوش با طول هندسی اعتبارسنجی‌شده برابر نیست")
    # The raw matrix mixes L, L^2 and L^3 terms. Solve in normalized
    # coordinates so a global pivot tolerance does not reject valid scales.
    characteristic_length = max(lengths)
    iy_n = iy / characteristic_length
    minus_ix_n = minus_ix / characteristic_length
    iyy_n = iyy / (characteristic_length ** 2)
    minus_ixy_n = minus_ixy / (characteristic_length ** 2)
    ixx_n = ixx / (characteristic_length ** 2)
    matrix = ((l0, iy_n, minus_ix_n),
              (iy_n, iyy_n, minus_ixy_n),
              (minus_ix_n, minus_ixy_n, ixx_n))
    # Validate the geometry independently of the applied load. A zero-moment
    # axial case must not bypass the rank check: a collinear weld layout cannot
    # provide a stable three-component out-of-plane force/moment distribution.
    _solve3(matrix, (0.0, 0.0, 0.0))
    if mx == 0.0 and my == 0.0:
        # A load through the length centroid with no applied moments produces
        # uniform line flow for equal stiffness per unit length. Use the exact
        # closed form instead of solving a numerically unnecessary 3x3 system.
        a = _finite(p / l0, "جریان یکنواخت نیروی محوری")
        b_n = c_n = 0.0
    else:
        a, b_n, c_n = _solve3(
            matrix, (p, mx / characteristic_length, my / characteristic_length)
        )
    b, c = b_n / characteristic_length, c_n / characteristic_length

    endpoints, recovered = [], [0.0, 0.0, 0.0]
    for segment, row in zip(normalized, integrals):
        x1, y1 = segment.x1_m-cx, segment.y1_m-cy
        x2, y2 = segment.x2_m-cx, segment.y2_m-cy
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


# Canonical persisted weld-group geometry. The digest covers identity and all raw
# segment coordinates; it is not a design-code verification.
import hashlib
import json

WELD_GROUP_SCHEMA = "structpin.steel.weld_group_geometry/1"


def weld_group_geometry_dict(member_id, section_id, segments):
    if not isinstance(member_id, str) or not member_id.strip():
        raise ValueError("شناسه عضو جوش باید رشته غیرخالی باشد")
    if not isinstance(section_id, str) or not section_id.strip():
        raise ValueError("شناسه مقطع جوش باید رشته غیرخالی باشد")
    items = tuple(segments)
    # Reuse the mechanics input validation with a zero-load solve. This also
    # rejects degenerate line arrangements, which cannot define a 3D weld group.
    analyze_elastic_weld_group_out_of_plane(items)
    payload = {
        "schema": WELD_GROUP_SCHEMA,
        "member_id": member_id,
        "section_id": section_id,
        "segments": [
            {"segment_id": s.segment_id, "x1_m": float(s.x1_m), "y1_m": float(s.y1_m),
             "x2_m": float(s.x2_m), "y2_m": float(s.y2_m)}
            for s in items
        ],
    }
    canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True,
                           separators=(",", ":"), allow_nan=False)
    payload["geometry_sha256"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return payload


def weld_group_geometry_from_dict(data):
    if not isinstance(data, dict) or set(data) != {
        "schema", "member_id", "section_id", "segments", "geometry_sha256"
    }:
        raise ValueError("سند هندسه گروه جوش ناقص یا دارای کلید اضافی است")
    if data["schema"] != WELD_GROUP_SCHEMA:
        raise ValueError("نسخه سند هندسه گروه جوش پشتیبانی نمی‌شود")
    if not isinstance(data["segments"], list):
        raise ValueError("فهرست قطعات جوش باید آرایه باشد")
    segments = []
    for row in data["segments"]:
        if not isinstance(row, dict) or set(row) != {
            "segment_id", "x1_m", "y1_m", "x2_m", "y2_m"
        }:
            raise ValueError("رکورد قطعه جوش ناقص یا دارای کلید اضافی است")
        segments.append(WeldSegment3D(
            row["segment_id"], row["x1_m"], row["y1_m"], row["x2_m"], row["y2_m"]
        ))
    rebuilt = weld_group_geometry_dict(data["member_id"], data["section_id"], segments)
    if rebuilt != data:
        raise ValueError("هش یا محتوای هندسه گروه جوش با بازسازی کانونی سازگار نیست")
    return tuple(segments), data["member_id"], data["section_id"]

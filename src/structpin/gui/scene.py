"""نگاشت پروژه و نتیجه‌های معتبر به داده‌های نمایش، بدون هیچ وابستگی به Qt.

اصول:
- هیچ محاسبهٔ مهندسی اینجا نیست. تغییرشکل فقط از ``SpaceProject.deformed_coordinates`` می‌آید که خودش
  فقط برای نتیجهٔ verified کار می‌کند.
- نتیجهٔ stale یا failed هرگز به‌عنوان داده نمایشی برگردانده نمی‌شود؛ خطای صریح پرتاب می‌شود.
- انتخاب گره و عضو با هندسهٔ صفحهٔ viewport3d انجام می‌شود، نه با منطق رابط.
"""

import math
from dataclasses import dataclass

from structpin import viewport3d as vp
from structpin.services.space_project import RESTRAINT_FIELDS, SpaceProjectError

FORCE_LABELS = ("N", "Vy", "Vz", "T", "My", "Mz")
DISPLACEMENT_LABELS = ("ux", "uy", "uz", "rx", "ry", "rz")
REACTION_LABELS = ("Fx", "Fy", "Fz", "Mx", "My", "Mz")
NODE_LOAD_LABELS = ("fx", "fy", "fz", "mx", "my", "mz")


@dataclass(frozen=True)
class SceneData:
    nodes: tuple          # ((id, (x, y, z)), ...) مختصات نمایشی (اصلی یا تغییرشکل‌یافته)
    members: tuple        # ((id, node_i, node_j), ...)
    supports: tuple       # ((node_id, (ux, uy, uz, rx, ry, rz) bools), ...)
    node_loads: tuple     # ((node_id, (fx, fy, fz)), ...) از الگوی انتخاب‌شده
    member_loads: tuple   # ((member_id, (qx, qy, qz)), ...) بار گسترده
    grid_lines: tuple     # ((p1, p2), ...)
    level_frames: tuple   # ((name, z, ((x,y,z) x4)), ...)
    bounds: tuple         # ((lo_x, lo_y, lo_z), (hi_x, hi_y, hi_z))
    deformed_for: object  # نام نتیجهٔ verified یا None
    scale: float


def _bounds(points):
    lo = tuple(min(p[k] for p in points) for k in range(3))
    hi = tuple(max(p[k] for p in points) for k in range(3))
    return lo, hi


def scene_data(project, *, case=None, deformed_for=None, scale=1.0):
    """داده‌های صحنه. case: الگوی بار برای نمایش بارها. deformed_for: نام نتیجهٔ verified برای تغییرشکل."""
    if deformed_for is not None:
        coords = project.deformed_coordinates(deformed_for, scale)
    else:
        coords = dict(project.nodes)
    if not coords:
        raise SpaceProjectError("مدل گره ندارد")
    lo, hi = _bounds(list(coords.values()))

    supports = tuple(
        (nid, tuple(bool(b) for b in flags)) for nid, flags in sorted(project.restraints.items())
    )
    node_loads = ()
    member_loads = ()
    if case is not None:
        data = project.cases.get(case)
        if data is None:
            raise SpaceProjectError(f"الگوی بار {case!r} وجود ندارد")
        acc = {}
        for row in data["nodal"]:
            acc.setdefault(row[0], [0.0, 0.0, 0.0])
            for k in range(3):
                acc[row[0]][k] += row[1 + k]
        node_loads = tuple((n, tuple(v)) for n, v in sorted(acc.items()))
        macc = {}
        for row in data["udl"]:
            macc.setdefault(row[0], [0.0, 0.0, 0.0])
            for k in range(3):
                macc[row[0]][k] += row[1 + k]
        member_loads = tuple((m, tuple(v)) for m, v in sorted(macc.items()))

    grid_lines = []
    z_base = lo[2]
    ys = [v for v in project.grids_y.values()] or [lo[1], hi[1]]
    xs = [v for v in project.grids_x.values()] or [lo[0], hi[0]]
    for gx in sorted(project.grids_x.values()):
        grid_lines.append(((gx, min(ys), z_base), (gx, max(ys), z_base)))
    for gy in sorted(project.grids_y.values()):
        grid_lines.append(((min(xs), gy, z_base), (max(xs), gy, z_base)))

    level_frames = []
    for name, z in sorted(project.levels.items(), key=lambda kv: kv[1]):
        corners = (
            (min(xs), min(ys), z), (max(xs), min(ys), z),
            (max(xs), max(ys), z), (min(xs), max(ys), z),
        )
        level_frames.append((name, z, corners))

    members = tuple((mid, d["i"], d["j"]) for mid, d in sorted(project.members.items()))
    return SceneData(
        nodes=tuple((nid, tuple(xyz)) for nid, xyz in sorted(coords.items())),
        members=members,
        supports=supports,
        node_loads=node_loads,
        member_loads=member_loads,
        grid_lines=tuple(grid_lines),
        level_frames=tuple(level_frames),
        bounds=(lo, hi),
        deformed_for=deformed_for,
        scale=float(scale) if deformed_for is not None else 1.0,
    )


def result_tables(project, name):
    """جدول‌های نتیجهٔ verified. برای stale یا failed خطا می‌دهد؛ هیچ عدد ساختگی برنمی‌گرداند."""
    result = project.verified_result(name)
    disp = [(nid, *vals) for nid, vals in sorted(result["displacements"].items())]
    # واکنش فقط در گره‌های تکیه‌گاهی معنا دارد؛ گره‌های آزاد همیشه صفر هستند و نمایش داده نمی‌شوند.
    supported = project.restraints
    reac = [(nid, *vals) for nid, vals in sorted(result["reactions"].items()) if nid in supported]
    forces = []
    for mid, (qi, qj) in sorted(result["member_end_actions"].items()):
        forces.append((mid, "i", *qi))
        forces.append((mid, "j", *qj))
    return {
        "displacements": disp,
        "reactions": reac,
        "member_forces": forces,
        "warnings": list(result["warnings"]),
    }


def result_choices(project):
    """(نام، وضعیت) برای همهٔ الگوها و ترکیب‌ها؛ فقط verified قابل انتخاب برای نمایش است."""
    return [(name, project.result_status(name)) for name in project.targets()]


def restraint_flags(project, node_id):
    flags = project.restraints.get(node_id, (False,) * len(RESTRAINT_FIELDS))
    return dict(zip(RESTRAINT_FIELDS, flags))


def project_summary(project):
    issues = project.validate()
    return {
        "name": project.name,
        "nodes": len(project.nodes),
        "members": len(project.members),
        "supports": len(project.restraints),
        "materials": len(project.materials),
        "sections": len(project.sections),
        "cases": len(project.cases),
        "combinations": len(project.combinations),
        "errors": [i for i in issues if i.severity == "error"],
        "warnings": [i for i in issues if i.severity == "warning"],
        "statuses": {n: project.result_status(n) for n in project.targets()},
    }


# ---------- هندسهٔ انتخاب و ترسیم روی صفحه ----------

def project_points(camera, points, width, height, pixels_per_unit):
    return {k: vp.project(p, camera, width, height, pixels_per_unit) for k, p in points.items()}


def nearest_node(screen_points, click, radius):
    """نزدیک‌ترین گره به نقطهٔ کلیک در شعاع داده‌شده، یا None."""
    best, best_d = None, None
    for nid, (sx, sy) in screen_points.items():
        d = math.hypot(sx - click[0], sy - click[1])
        if d <= radius and (best_d is None or d < best_d):
            best, best_d = nid, d
    return best


def _segment_distance(p, a, b):
    ax, ay = a
    bx, by = b
    px, py = p
    dx, dy = bx - ax, by - ay
    denom = dx * dx + dy * dy
    if denom == 0:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / denom))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def nearest_member(screen_points, members, click, radius):
    """نزدیک‌ترین عضو به نقطهٔ کلیک (فاصلهٔ نقطه تا پاره‌خط روی صفحه)، یا None."""
    best, best_d = None, None
    for mid, i, j in members:
        if i not in screen_points or j not in screen_points:
            continue
        d = _segment_distance(click, screen_points[i], screen_points[j])
        if d <= radius and (best_d is None or d < best_d):
            best, best_d = mid, d
    return best


def pick_point_on_plane(camera, px, py, width, height, pixels_per_unit, z0):
    """نقطهٔ روی صفحهٔ افقی z=z0 که زیر پیکسل (px, py) قرار دارد (تصویر متعامد). None اگر دوربین تقریباً افقی نگاه می‌کند."""
    right, up, forward, _eye = camera.basis()
    u = (px - width / 2) / pixels_per_unit
    v = -(py - height / 2) / pixels_per_unit
    base = tuple(camera.target[k] + right[k] * u + up[k] * v for k in range(3))
    if abs(forward[2]) < 1e-9:
        return None
    t = (z0 - base[2]) / forward[2]
    return tuple(base[k] + t * forward[k] for k in range(3))


# ---------- هندسهٔ نمودار نیروهای داخلی ----------

DIAGRAM_EXTENT_FRACTION = 0.18


def diagram_scale(max_abs_value, extent, multiplier=1.0):
    """مقیاس واحد-به-مدل به‌طوری‌که بزرگ‌ترین مقدار، کسری از ابعاد مدل را پر کند. مقدار صفر یعنی بدون نمودار."""
    if not math.isfinite(multiplier) or not multiplier > 0.0:
        raise ValueError("ضریب مقیاس باید مثبت و متناهی باشد")
    if not max_abs_value > 0.0:
        return 0.0
    if not extent > 0.0:
        raise ValueError("اندازهٔ مدل باید مثبت باشد")
    return multiplier * DIAGRAM_EXTENT_FRACTION * extent / max_abs_value


def diagram_points(p_i, p_j, series, plane, quantity, scale):
    """نقاط سه‌بعدی نمودار یک عضو.

    series: فهرست (x, side, V, M) از services.member_diagrams.plane_series.
    plane: 'xy' (ordinate در جهت محلی y) یا 'xz' (ordinate در جهت محلی z).
    quantity: 'V' یا 'M'. scale: مقیاس (از diagram_scale).
    Returns: (points, baseline) که points فهرست (x, y, z) مرتب بر حسب طول عضو است.
    """
    from structpin.fem.frame3d_element import member_axes

    if plane not in ("xy", "xz"):
        raise ValueError(f"صفحه نامعتبر: {plane!r}")
    if quantity not in ("V", "M"):
        raise ValueError(f"کمیت نامعتبر: {quantity!r}")
    ax, ay, az, L = member_axes(p_i, p_j)
    ordinate_axis = ay if plane == "xy" else az
    idx = 2 if quantity == "V" else 3
    points = []
    for row in series:
        x = row[0]
        value = row[idx]
        t = x / L
        base = tuple(p_i[k] + t * (p_j[k] - p_i[k]) for k in range(3))
        points.append(tuple(base[k] + scale * value * ordinate_axis[k] for k in range(3)))
    return points, (tuple(p_i), tuple(p_j))

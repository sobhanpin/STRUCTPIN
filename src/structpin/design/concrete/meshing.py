"""Deterministic polygon-to-fiber meshing for mechanics-only section analysis.

The mesher handles simple polygonal boundaries and optional circular reinforcing
bars. Bar locations receive a negative concrete-area correction and a positive
steel fiber, avoiding double-counting while retaining the centroid-fiber model.
"""
from dataclasses import dataclass
import math

from structpin.design.concrete.fiber_section import (
    Fiber, FiberCorrection, FiberSection, StressStrainLaw,
)
from structpin.design.concrete.geometry import PolygonConcreteSection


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


def _cross(a, b, c):
    return _finite(
        _finite(b[0] - a[0], "اختلاف x مثلث")
        * _finite(c[1] - a[1], "اختلاف y مثلث")
        - _finite(b[1] - a[1], "اختلاف y مثلث")
        * _finite(c[0] - a[0], "اختلاف x مثلث"),
        "مساحت جهت‌دار مثلث",
    )


def _inside_triangle(point, a, b, c):
    return (
        _cross(a, b, point) >= 0.0
        and _cross(b, c, point) >= 0.0
        and _cross(c, a, point) >= 0.0
    )


def _remove_collinear(vertices):
    points = list(vertices)
    changed = True
    while changed and len(points) > 3:
        changed = False
        for index in range(len(points)):
            a = points[index - 1]
            b = points[index]
            c = points[(index + 1) % len(points)]
            if _cross(a, b, c) == 0.0:
                points.pop(index)
                changed = True
                break
    return tuple(points)


def _triangulate(vertices):
    points = _remove_collinear(vertices)
    if len(points) < 3:
        raise ValueError("مرز چندضلعی برای مثلث‌بندی کافی نیست")
    remaining = list(range(len(points)))
    triangles = []
    while len(remaining) > 3:
        ear_found = False
        for position, current in enumerate(remaining):
            previous = remaining[position - 1]
            following = remaining[(position + 1) % len(remaining)]
            a, b, c = points[previous], points[current], points[following]
            if _cross(a, b, c) <= 0.0:
                continue
            if any(
                _inside_triangle(points[other], a, b, c)
                for other in remaining
                if other not in (previous, current, following)
            ):
                continue
            triangles.append((a, b, c))
            remaining.pop(position)
            ear_found = True
            break
        if not ear_found:
            raise ValueError("مثلث‌بندی گوش‌بری برای این چندضلعی همگرا نشد")
    final = tuple(points[index] for index in remaining)
    if _cross(*final) <= 0.0:
        raise ValueError("مثلث نهایی چندضلعی معتبر نیست")
    triangles.append(final)
    return tuple(triangles)


def _subdivide(triangle, levels):
    triangles = [triangle]
    for _ in range(levels):
        refined = []
        for a, b, c in triangles:
            ab = (_finite(a[0] / 2.0 + b[0] / 2.0, "میانگین x"),
                  _finite(a[1] / 2.0 + b[1] / 2.0, "میانگین y"))
            bc = (_finite(b[0] / 2.0 + c[0] / 2.0, "میانگین x"),
                  _finite(b[1] / 2.0 + c[1] / 2.0, "میانگین y"))
            ca = (_finite(c[0] / 2.0 + a[0] / 2.0, "میانگین x"),
                  _finite(c[1] / 2.0 + a[1] / 2.0, "میانگین y"))
            refined.extend(((a, ab, ca), (ab, b, bc), (ca, bc, c), (ab, bc, ca)))
        triangles = refined
    return tuple(triangles)


def polygon_to_fiber_section(section, concrete_law, *, steel_law=None, subdivisions=2):
    """Triangulate a polygon into centroid fibers, with optional reinforcement.

    Each subdivision level splits every triangle into four. Reinforcing bars add
    positive steel fibers and matching negative concrete-area corrections at their
    centroids. This is geometric quadrature, not a code-prescribed mesh density.
    """
    if not isinstance(section, PolygonConcreteSection):
        raise TypeError("section باید PolygonConcreteSection باشد")
    if not isinstance(concrete_law, StressStrainLaw):
        raise TypeError("concrete_law باید StressStrainLaw باشد")
    if section.bars and steel_law is None:
        raise ValueError("برای مقطع دارای میلگرد، steel_law الزامی است")
    if steel_law is not None and not isinstance(steel_law, StressStrainLaw):
        raise TypeError("steel_law باید StressStrainLaw باشد")
    if (not isinstance(subdivisions, int) or isinstance(subdivisions, bool)
            or not 0 <= subdivisions <= 6):
        raise ValueError("تعداد سطوح ریزسازی باید عدد صحیح بین صفر و شش باشد")

    triangles = tuple(
        refined
        for triangle in _triangulate(section.vertices)
        for refined in _subdivide(triangle, subdivisions)
    )
    fibers = []
    for a, b, c in triangles:
        area = _finite(abs(_cross(a, b, c)) / 2.0, "مساحت الیاف مثلثی")
        if area <= 0.0:
            raise ValueError("مش چندضلعی شامل الیاف با مساحت صفر است")
        x = _finite(a[0] / 3.0 + b[0] / 3.0 + c[0] / 3.0, "مرکز الیاف x")
        y = _finite(a[1] / 3.0 + b[1] / 3.0 + c[1] / 3.0, "مرکز الیاف y")
        fibers.append(Fiber(x, y, area, concrete_law))

    geometry = section.geometry()
    corrections = tuple(
        FiberCorrection(bar.x, bar.y, bar.area, concrete_law)
        for bar in section.bars
    )
    fibers.extend(
        Fiber(bar.x, bar.y, bar.area, steel_law)
        for bar in section.bars
    )
    expected_area = geometry.concrete_area + geometry.steel_area
    try:
        positive_area = math.fsum(fiber.area for fiber in fibers)
        correction_area = math.fsum(item.area for item in corrections)
        actual_area = _finite(positive_area - correction_area, "مساحت خالص مش الیافی")
    except (OverflowError, ValueError) as exc:
        raise ValueError("مساحت مش الیافی خارج از محدودهٔ عددی است") from exc
    if not math.isclose(actual_area, expected_area, rel_tol=1e-10,
                        abs_tol=math.ulp(expected_area) * 64.0):
        raise ValueError("مساحت خالص مش الیافی با مساحت مقطع همخوان نیست")
    return FiberSection(tuple(fibers), corrections)


@dataclass(frozen=True)
class MeshConvergenceReport:
    subdivisions: tuple
    responses: tuple
    relative_errors: tuple
    relative_tolerance: float
    converged: bool
    status: str = "MECHANICS_ONLY_NOT_DESIGN_CAPACITY"


def _response_vector(response):
    return (
        response.axial_force,
        response.moment_x,
        response.moment_y,
        *(value for row in response.tangent_stiffness for value in row),
    )


def _componentwise_relative_error(previous, current):
    """Return the worst component-relative change without mixing physical units.

    Resultants and tangent terms have different dimensions and magnitudes. A
    single Euclidean norm can hide a large relative change in a small component
    behind a large axial-force component, so each component is normalized by
    its own pairwise magnitude before taking the maximum.
    """
    if len(previous) != len(current) or not previous:
        raise ValueError("بردارهای پاسخ مش باید طول یکسان و غیرصفر داشته باشند")
    errors = []
    for old, new in zip(previous, current):
        old_value = _finite(old, "مولفهٔ پاسخ مش قبلی")
        new_value = _finite(new, "مولفهٔ پاسخ مش فعلی")
        scale = max(abs(old_value), abs(new_value))
        errors.append(0.0 if scale == 0.0 else _finite(
            abs(new_value - old_value) / scale, "خطای نسبی مولفهٔ مش",
        ))
    return max(errors)


def assess_polygon_mesh_convergence(
    section,
    concrete_law,
    *,
    subdivisions=(0, 1, 2, 3),
    steel_law=None,
    axial_strain=0.0,
    curvature_x=0.0,
    curvature_y=0.0,
    reference_x=0.0,
    reference_y=0.0,
    relative_tolerance=1e-3,
    tangent_side="right",
):
    """Compare resultants and tangent stiffness across successively refined meshes.

    The report is a numerical mesh-sensitivity indicator only. Passing it is not
    proof of constitutive validity, physical convergence, or code compliance.
    """
    if not isinstance(section, PolygonConcreteSection):
        raise TypeError("section باید PolygonConcreteSection باشد")
    try:
        levels = tuple(subdivisions)
    except TypeError as exc:
        raise ValueError("سطوح ریزسازی باید دنباله‌ای از اعداد صحیح باشد") from exc
    if len(levels) < 2:
        raise ValueError("برای ارزیابی همگرایی دست‌کم دو سطح ریزسازی لازم است")
    if any(not isinstance(level, int) or isinstance(level, bool) or not 0 <= level <= 6
           for level in levels):
        raise ValueError("هر سطح ریزسازی باید عدد صحیح بین صفر و شش باشد")
    if any(right <= left for left, right in zip(levels, levels[1:])):
        raise ValueError("سطوح ریزسازی باید اکیداً صعودی باشند")
    tolerance = _finite(relative_tolerance, "تلورانس نسبی همگرایی")
    if tolerance <= 0.0:
        raise ValueError("تلورانس نسبی همگرایی باید مثبت باشد")

    responses = []
    vectors = []
    for level in levels:
        fiber_section = polygon_to_fiber_section(
            section, concrete_law, steel_law=steel_law, subdivisions=level,
        )
        response = fiber_section.evaluate(
            axial_strain=axial_strain,
            curvature_x=curvature_x,
            curvature_y=curvature_y,
            reference_x=reference_x,
            reference_y=reference_y,
            tangent_side=tangent_side,
        )
        responses.append(response)
        vectors.append(_response_vector(response))

    errors = [None]
    for previous, current in zip(vectors, vectors[1:]):
        errors.append(_componentwise_relative_error(previous, current))
    converged = errors[-1] <= tolerance
    return MeshConvergenceReport(
        levels, tuple(responses), tuple(errors), tolerance, converged,
    )

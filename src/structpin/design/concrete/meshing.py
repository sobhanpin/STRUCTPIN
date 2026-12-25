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
    """Triangulate an unreinforced polygon into equal-area centroid fibers.

    Each subdivision level splits every triangle into four. This is a geometric
    quadrature mesh, not a constitutive model or a code-prescribed mesh density.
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

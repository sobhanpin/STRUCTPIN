"""Arbitrary-orientation flat triangular plate stiffness embedded in 3D.

This maps the existing 5-DOF/node CST+DKT flat-plate formulation into global
6-DOF/node coordinates. The local drilling rotation is intentionally unstiffened:
this element matrix is a component for shell assembly, not a stand-alone
well-posed 6-DOF shell solver. No artificial drilling penalty is introduced.
"""
import math

from structpin.model.structural_model import ModelError
from structpin.fem.plate_triangle import triangle_plate_stiffness


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1],
            a[2] * b[0] - a[0] * b[2],
            a[0] * b[1] - a[1] * b[0])


def flat_triangle_local_frame(coordinates):
    """Return (origin, ex, ey, normal, local_xy) for a non-degenerate 3D triangle."""
    try:
        p = tuple(tuple(float(v) for v in point) for point in coordinates)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ModelError("shell triangle coordinates must be numeric") from exc
    if len(p) != 3 or any(len(q) != 3 for q in p):
        raise ModelError("shell triangle requires exactly three 3D points")
    if not all(math.isfinite(v) for q in p for v in q):
        raise ModelError("shell triangle coordinates must be finite")
    a = tuple(p[1][i] - p[0][i] for i in range(3))
    b = tuple(p[2][i] - p[0][i] for i in range(3))
    length = math.hypot(*a)
    if not math.isfinite(length) or length <= 0.0:
        raise ModelError("shell triangle first edge is degenerate")
    ex = tuple(v / length for v in a)
    c = _cross(a, b)
    twice_area = math.hypot(*c)
    if not math.isfinite(twice_area) or twice_area <= 0.0:
        raise ModelError("shell triangle is degenerate or unrepresentable")
    normal = tuple(v / twice_area for v in c)
    ey = _cross(normal, ex)
    local_xy = ((0.0, 0.0), (length, 0.0),
                (_dot(b, ex), _dot(b, ey)))
    if not all(math.isfinite(v) for q in local_xy for v in q):
        raise ModelError("shell local coordinates exceed float64 range")
    return p[0], ex, ey, normal, local_xy


def flat_triangle_shell_transform(coordinates):
    """Return the 15x18 map from global (ux,uy,uz,rx,ry,rz) to local plate DOFs.

    Local DOFs are (u,v,w,rx,ry) per node. The local normal rotation rz is
    omitted (drilling mode); consequently the transformed 18x18 stiffness has
    three zero-energy drilling modes for an isolated element.
    """
    _, ex, ey, normal, local_xy = flat_triangle_local_frame(coordinates)
    basis = (ex, ey, normal)
    transform = [[0.0] * 18 for _ in range(15)]
    for node in range(3):
        base_g, base_l = 6 * node, 5 * node
        for axis in range(3):
            transform[base_l][base_g + axis] = ex[axis]
            transform[base_l + 1][base_g + axis] = ey[axis]
            transform[base_l + 2][base_g + axis] = normal[axis]
            transform[base_l + 3][base_g + 3 + axis] = ex[axis]
            transform[base_l + 4][base_g + 3 + axis] = ey[axis]
    return transform, local_xy, basis


def flat_triangle_shell_stiffness(coordinates, *, elastic_modulus, poisson_ratio, thickness):
    """Return (K_global_18x18, transform_15x18, local_basis).

    The local constitutive matrix is the existing flat CST membrane + DKT
    bending element. This is a linear, isotropic, thin-plate contribution for
    any planar orientation in 3D. It excludes transverse shear, curvature,
    membrane-bending coupling, geometric nonlinearity and drilling stiffness.
    """
    transform, local_xy, basis = flat_triangle_shell_transform(coordinates)
    local_k = triangle_plate_stiffness(
        local_xy, elastic_modulus=elastic_modulus,
        poisson_ratio=poisson_ratio, thickness=thickness
    )
    temp = [[sum(local_k[i][q] * transform[q][j] for q in range(15))
             for j in range(18)] for i in range(15)]
    global_k = [[sum(transform[q][i] * temp[q][j] for q in range(15))
                 for j in range(18)] for i in range(18)]
    if not all(math.isfinite(v) for row in global_k for v in row):
        raise ModelError("transformed shell stiffness exceeds float64 range")
    return global_k, transform, basis



def project_global_nodal_loads_to_local(coordinates, global_loads):
    """Project global nodal force/moment components onto represented local DOFs.

    The three local drilling moments are intentionally discarded. Loads whose
    work is carried only by drilling rotations are therefore not represented.
    """
    transform, _, _ = flat_triangle_shell_transform(coordinates)
    try:
        loads = tuple(float(v) for v in global_loads)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ModelError("global shell loads must contain 18 numeric values") from exc
    if len(loads) != 18 or not all(math.isfinite(v) for v in loads):
        raise ModelError("global shell loads must contain 18 finite values")
    local = tuple(sum(transform[i][j] * loads[j] for j in range(18))
                  for i in range(15))
    if not all(math.isfinite(v) for v in local):
        raise ModelError("projected shell loads exceed float64 range")
    return local

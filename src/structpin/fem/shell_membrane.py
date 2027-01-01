"""Three-node constant-strain triangular membrane element for flat shell meshes.

This is the in-plane (membrane) contribution only. It is not a complete plate
or shell element: bending, transverse shear, drilling stiffness, assembly and
global boundary-condition handling are deliberately outside this module.
Coordinates and material values must use one consistent unit system.
"""
import math

from structpin.model.structural_model import ModelError


def triangle_membrane_stiffness(coordinates, *, elastic_modulus, poisson_ratio, thickness):
    """Return the 6x6 global in-plane stiffness of a 3-node CST triangle.

    Args:
        coordinates: ((x1, y1), (x2, y2), (x3, y3)); node order may be CW or CCW.
        elastic_modulus: positive isotropic Young's modulus.
        poisson_ratio: isotropic plane-stress Poisson ratio, -1 < nu < 1.
        thickness: positive plate thickness.

    DOF order is (u1, v1, u2, v2, u3, v3). The signed area is used only
    in derivatives; the integration measure is the positive area.
    """
    try:
        points = tuple(tuple(float(v) for v in point) for point in coordinates)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ModelError("triangle coordinates must contain three finite 2D points") from exc
    if len(points) != 3 or any(len(p) != 2 for p in points):
        raise ModelError("triangle coordinates must contain exactly three 2D points")
    if not all(math.isfinite(v) for p in points for v in p):
        raise ModelError("triangle coordinates must be finite")

    try:
        E, nu, t = float(elastic_modulus), float(poisson_ratio), float(thickness)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ModelError("E, nu and thickness must be finite numbers") from exc
    if not all(math.isfinite(v) for v in (E, nu, t)):
        raise ModelError("E, nu and thickness must be finite numbers")
    if E <= 0.0:
        raise ModelError("elastic_modulus must be positive")
    if not -1.0 < nu < 1.0:
        raise ModelError("plane-stress poisson_ratio must satisfy -1 < nu < 1")
    if t <= 0.0:
        raise ModelError("thickness must be positive")

    (x1, y1), (x2, y2), (x3, y3) = points
    twice_area = (x2 - x1) * (y3 - y1) - (x3 - x1) * (y2 - y1)
    if not math.isfinite(twice_area) or twice_area == 0.0:
        raise ModelError("triangle geometry is degenerate or outside float64 range")
    area = abs(twice_area) * 0.5
    if not math.isfinite(area) or area == 0.0:
        raise ModelError("triangle area is not representable")

    b = (y2 - y3, y3 - y1, y1 - y2)
    c = (x3 - x2, x1 - x3, x2 - x1)
    scale = 1.0 / twice_area
    B = [[0.0] * 6 for _ in range(3)]
    for i in range(3):
        B[0][2 * i] = b[i] * scale
        B[1][2 * i + 1] = c[i] * scale
        B[2][2 * i] = c[i] * scale
        B[2][2 * i + 1] = b[i] * scale

    factor = E / (1.0 - nu * nu)
    D = (
        (factor, factor * nu, 0.0),
        (factor * nu, factor, 0.0),
        (0.0, 0.0, factor * (1.0 - nu) * 0.5),
    )
    weight = area * t
    stiffness = [[0.0] * 6 for _ in range(6)]
    for i in range(6):
        for j in range(i, 6):
            value = weight * sum(
                B[k][i] * D[k][m] * B[m][j]
                for k in range(3) for m in range(3)
            )
            if not math.isfinite(value):
                raise ModelError("triangle membrane stiffness exceeds float64 range")
            stiffness[i][j] = value
            stiffness[j][i] = value
    return stiffness

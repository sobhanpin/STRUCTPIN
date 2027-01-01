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


def triangle_membrane_response(
    coordinates, displacements, *, elastic_modulus, poisson_ratio, thickness
):
    """Return constant CST strain, plane-stress stress and membrane resultants.

    Returns (strain, stress, resultants), with strain components (epsilon_x,
    epsilon_y, gamma_xy), stress components (sigma_x, sigma_y, tau_xy), and
    resultants equal to stress times thickness. Displacements use the DOF order
    (u1, v1, u2, v2, u3, v3). This is elastic response recovery, not a design
    capacity or code-compliance check.
    """
    try:
        points = tuple(tuple(float(value) for value in point) for point in coordinates)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ModelError("triangle coordinates must contain three finite 2D points") from exc
    # Keep the element stiffness routine as the single input/geometry gate.
    triangle_membrane_stiffness(
        points, elastic_modulus=elastic_modulus,
        poisson_ratio=poisson_ratio, thickness=thickness
    )
    try:
        u = tuple(float(value) for value in displacements)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ModelError("triangle displacements must contain six finite numbers") from exc
    if len(u) != 6 or not all(math.isfinite(value) for value in u):
        raise ModelError("triangle displacements must contain six finite numbers")
    (x1, y1), (x2, y2), (x3, y3) = points
    twice_area = (x2-x1)*(y3-y1) - (x3-x1)*(y2-y1)
    b = (y2-y3, y3-y1, y1-y2)
    c = (x3-x2, x1-x3, x2-x1)
    inv = 1.0 / twice_area
    B = (
        (b[0]*inv, 0.0, b[1]*inv, 0.0, b[2]*inv, 0.0),
        (0.0, c[0]*inv, 0.0, c[1]*inv, 0.0, c[2]*inv),
        (c[0]*inv, b[0]*inv, c[1]*inv, b[1]*inv, c[2]*inv, b[2]*inv),
    )
    strain = tuple(sum(B[i][j]*u[j] for j in range(6)) for i in range(3))
    E, nu, t = float(elastic_modulus), float(poisson_ratio), float(thickness)
    factor = E / (1.0 - nu*nu)
    D = ((factor, factor*nu, 0.0), (factor*nu, factor, 0.0),
         (0.0, 0.0, factor*(1.0-nu)*0.5))
    stress = tuple(sum(D[i][j]*strain[j] for j in range(3)) for i in range(3))
    resultants = tuple(value*t for value in stress)
    if not all(math.isfinite(value) for values in (strain, stress, resultants) for value in values):
        raise ModelError("triangle membrane response exceeds float64 range")
    return strain, stress, resultants


def triangle_membrane_stiffness_3d(
    coordinates, *, elastic_modulus, poisson_ratio, thickness
):
    """Return the 9x9 global stiffness of a flat CST membrane in 3D space.

    Each node has global translations (Ux, Uy, Uz). The triangle must be
    non-degenerate and planar (three points define its plane); the local
    in-plane basis is built from node 1 to node 2 and the oriented normal.
    This adds membrane action only: no bending, transverse shear or drilling
    stiffness is present.
    """
    try:
        points = tuple(tuple(float(v) for v in point) for point in coordinates)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ModelError("3D triangle coordinates must contain three finite 3D points") from exc
    if len(points) != 3 or any(len(point) != 3 for point in points):
        raise ModelError("3D triangle coordinates must contain exactly three 3D points")
    if not all(math.isfinite(v) for point in points for v in point):
        raise ModelError("3D triangle coordinates must be finite")
    p1, p2, p3 = points
    a = tuple(p2[i] - p1[i] for i in range(3))
    b = tuple(p3[i] - p1[i] for i in range(3))
    length = math.hypot(*a)
    if not math.isfinite(length) or length == 0.0:
        raise ModelError("3D triangle has a zero or unrepresentable first edge")
    ex = tuple(value / length for value in a)
    cross = (a[1]*b[2] - a[2]*b[1], a[2]*b[0] - a[0]*b[2], a[0]*b[1] - a[1]*b[0])
    norm = math.hypot(*cross)
    if not math.isfinite(norm) or norm == 0.0:
        raise ModelError("3D triangle geometry is degenerate or unrepresentable")
    normal = tuple(value / norm for value in cross)
    ey = (normal[1]*ex[2] - normal[2]*ex[1],
          normal[2]*ex[0] - normal[0]*ex[2],
          normal[0]*ex[1] - normal[1]*ex[0])
    local = ((0.0, 0.0), (length, 0.0),
             (sum(b[i]*ex[i] for i in range(3)), sum(b[i]*ey[i] for i in range(3))))
    k2 = triangle_membrane_stiffness(
        local, elastic_modulus=elastic_modulus,
        poisson_ratio=poisson_ratio, thickness=thickness
    )
    transform = [[0.0] * 9 for _ in range(6)]
    for node in range(3):
        for axis in range(3):
            transform[2*node][3*node+axis] = ex[axis]
            transform[2*node+1][3*node+axis] = ey[axis]
    temp = [[sum(k2[i][q]*transform[q][j] for q in range(6))
             for j in range(9)] for i in range(6)]
    result = [[sum(transform[q][i]*temp[q][j] for q in range(6))
               for j in range(9)] for i in range(9)]
    if not all(math.isfinite(value) for row in result for value in row):
        raise ModelError("3D triangle membrane stiffness exceeds float64 range")
    return result


def assemble_triangle_membrane_3d(
    node_coordinates, elements, *, elastic_modulus, poisson_ratio, thickness
):
    """Assemble a sparse global stiffness for a 3D CST membrane mesh.

    Args:
        node_coordinates: mapping of node id to a finite (x, y, z) coordinate.
        elements: iterable of 3-node connectivity tuples in node-id space.
        elastic_modulus, poisson_ratio, thickness: isotropic plane-stress data.

    Returns (node_ids, rows), where node_ids is sorted and rows is a list of
    sparse dictionaries with rows[i][j] = K_ij. DOF order is three global
    translations per node, in node_ids order. No constraints, loads, bending,
    transverse shear, drilling stiffness or solver call are applied here.
    """
    from collections.abc import Mapping
    if not isinstance(node_coordinates, Mapping) or not node_coordinates:
        raise ModelError("node_coordinates must be a non-empty node-id mapping")
    node_ids = sorted(node_coordinates)
    if len(set(node_ids)) != len(node_ids):
        raise ModelError("node identifiers must be unique")
    points = {}
    for node_id in node_ids:
        try:
            point = tuple(float(v) for v in node_coordinates[node_id])
        except (TypeError, ValueError, OverflowError) as exc:
            raise ModelError(f"node {node_id!r} must have three finite coordinates") from exc
        if len(point) != 3 or not all(math.isfinite(v) for v in point):
            raise ModelError(f"node {node_id!r} must have three finite coordinates")
        points[node_id] = point
    try:
        connectivity = tuple(tuple(element) for element in elements)
    except TypeError as exc:
        raise ModelError("elements must be an iterable of 3-node connectivities") from exc
    if not connectivity:
        raise ModelError("at least one triangle element is required")
    position = {node_id: i for i, node_id in enumerate(node_ids)}
    ndof = 3 * len(node_ids)
    rows = [dict() for _ in range(ndof)]
    for element_index, element in enumerate(connectivity):
        if len(element) != 3 or len(set(element)) != 3:
            raise ModelError(f"element {element_index} must reference three distinct nodes")
        missing = [node_id for node_id in element if node_id not in points]
        if missing:
            raise ModelError(f"element {element_index} references unknown nodes: {missing!r}")
        ke = triangle_membrane_stiffness_3d(
            tuple(points[node_id] for node_id in element),
            elastic_modulus=elastic_modulus, poisson_ratio=poisson_ratio,
            thickness=thickness
        )
        dofs = [3 * position[node_id] + axis for node_id in element for axis in range(3)]
        for i, gi in enumerate(dofs):
            row = rows[gi]
            for j, gj in enumerate(dofs):
                value = row.get(gj, 0.0) + ke[i][j]
                if not math.isfinite(value):
                    raise ModelError("global membrane stiffness exceeds float64 range during assembly")
                if value == 0.0:
                    row.pop(gj, None)
                else:
                    row[gj] = value
    return tuple(node_ids), rows


def assemble_triangle_membrane_edge_loads(node_coordinates, edge_loads):
    """Assemble consistent nodal forces from constant global edge line loads.

    edge_loads is an iterable of (node_i, node_j, (qx, qy, qz)); each q
    is force per unit length in global axes. The straight two-node edge gets
    half of its resultant at each endpoint. Returns a global 3*n vector in
    sorted node-id order. This is an edge traction, not a transverse pressure
    interpolation over triangle area.
    """
    from collections.abc import Mapping
    if not isinstance(node_coordinates, Mapping) or not node_coordinates:
        raise ModelError("node_coordinates must be a non-empty node-id mapping")
    node_ids = sorted(node_coordinates)
    position = {node_id: i for i, node_id in enumerate(node_ids)}
    points = {}
    for node_id in node_ids:
        try:
            point = tuple(float(v) for v in node_coordinates[node_id])
        except (TypeError, ValueError, OverflowError) as exc:
            raise ModelError(f"node {node_id!r} must have three finite coordinates") from exc
        if len(point) != 3 or not all(math.isfinite(v) for v in point):
            raise ModelError(f"node {node_id!r} must have three finite coordinates")
        points[node_id] = point
    try:
        loads = tuple(edge_loads)
    except TypeError as exc:
        raise ModelError("edge_loads must be iterable") from exc
    result = [0.0] * (3 * len(node_ids))
    for index, item in enumerate(loads):
        try:
            node_i, node_j, q_raw = item
            q = tuple(float(v) for v in q_raw)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ModelError(f"edge load {index} must contain two node ids and a 3D line load") from exc
        if node_i == node_j or node_i not in points or node_j not in points:
            raise ModelError(f"edge load {index} references invalid or identical nodes")
        if len(q) != 3 or not all(math.isfinite(v) for v in q):
            raise ModelError(f"edge load {index} must have three finite global components")
        pi, pj = points[node_i], points[node_j]
        length = math.hypot(*(pj[k] - pi[k] for k in range(3)))
        if not math.isfinite(length) or length <= 0.0:
            raise ModelError(f"edge load {index} has zero or unrepresentable length")
        for node_id in (node_i, node_j):
            base = 3 * position[node_id]
            for axis in range(3):
                value = result[base + axis] + 0.5 * length * q[axis]
                if not math.isfinite(value):
                    raise ModelError("assembled membrane edge load exceeds float64 range")
                result[base + axis] = value
    return tuple(node_ids), result



def assemble_triangle_surface_pressure_loads(node_coordinates, elements):
    """Assemble consistent nodal forces from constant pressure on flat triangles.

    Each element is (node_i, node_j, node_k, pressure), with pressure measured
    as force/area in a consistent unit system. Positive pressure acts along
    the oriented element normal (right-hand node order). The constant
    triangular traction is integrated exactly: each vertex receives one third
    of pressure * area * normal. Returns (sorted_node_ids, global_force_vector)
    with three translational components per node. This assembles loads only;
    it does not add transverse stiffness or make the CST membrane a shell.
    """
    from collections.abc import Mapping
    if not isinstance(node_coordinates, Mapping) or not node_coordinates:
        raise ModelError("node_coordinates must be a non-empty node-id mapping")
    try:
        node_ids = tuple(sorted(node_coordinates))
    except TypeError as exc:
        raise ModelError("node identifiers must have a consistent sortable order") from exc
    position = {node_id: i for i, node_id in enumerate(node_ids)}
    points = {}
    for node_id in node_ids:
        try:
            point = tuple(float(v) for v in node_coordinates[node_id])
        except (TypeError, ValueError, OverflowError) as exc:
            raise ModelError(f"node {node_id!r} must have three finite coordinates") from exc
        if len(point) != 3 or not all(math.isfinite(v) for v in point):
            raise ModelError(f"node {node_id!r} must have three finite coordinates")
        points[node_id] = point
    try:
        triangles = tuple(elements)
    except TypeError as exc:
        raise ModelError("elements must be iterable") from exc
    if not triangles:
        raise ModelError("at least one pressure triangle is required")
    result = [0.0] * (3 * len(node_ids))
    for index, item in enumerate(triangles):
        try:
            ni, nj, nk, pressure_raw = item
            pressure = float(pressure_raw)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ModelError(
                f"pressure element {index} must contain three node ids and one numeric pressure"
            ) from exc
        nodes = (ni, nj, nk)
        if len(set(nodes)) != 3 or any(node not in points for node in nodes):
            raise ModelError(f"pressure element {index} references invalid or repeated nodes")
        if not math.isfinite(pressure):
            raise ModelError(f"pressure element {index} must have finite pressure")
        p1, p2, p3 = (points[node] for node in nodes)
        a = tuple(p2[k] - p1[k] for k in range(3))
        b = tuple(p3[k] - p1[k] for k in range(3))
        cross = (a[1]*b[2] - a[2]*b[1],
                 a[2]*b[0] - a[0]*b[2],
                 a[0]*b[1] - a[1]*b[0])
        twice_area = math.hypot(*cross)
        if not math.isfinite(twice_area) or twice_area <= 0.0:
            raise ModelError(f"pressure element {index} has degenerate or unrepresentable area")
        scale = pressure * (twice_area / 6.0)
        if not math.isfinite(scale):
            raise ModelError(f"pressure element {index} load exceeds float64 range")
        for node in nodes:
            base = 3 * position[node]
            for axis in range(3):
                value = result[base + axis] + scale * (cross[axis] / twice_area)
                if not math.isfinite(value):
                    raise ModelError("assembled surface pressure load exceeds float64 range")
                result[base + axis] = value
    return node_ids, tuple(result)


def assemble_triangle_membrane_2d(
    node_coordinates, elements, *, elastic_modulus, poisson_ratio, thickness
):
    """Assemble a sparse global stiffness for a 2D CST plane-stress mesh.

    Args:
        node_coordinates: mapping of node id to finite (x, y) coordinates.
        elements: iterable of 3-node connectivities in node-id space.
        elastic_modulus, poisson_ratio, thickness: isotropic plane-stress data.

    Returns (node_ids, rows), where node_ids is sorted and rows is a list of
    sparse dictionaries with rows[i][j] = K_ij. DOF order is (ux, uy) for
    each node in node_ids order. This is an in-plane membrane assembly; it
    does not represent plate bending or transverse shell behavior.
    """
    from collections.abc import Mapping

    if not isinstance(node_coordinates, Mapping) or not node_coordinates:
        raise ModelError("node_coordinates must be a non-empty node-id mapping")
    try:
        node_ids = tuple(sorted(node_coordinates))
    except TypeError as exc:
        raise ModelError("node identifiers must have a consistent sortable order") from exc
    points = {}
    for node_id in node_ids:
        try:
            point = tuple(float(value) for value in node_coordinates[node_id])
        except (TypeError, ValueError, OverflowError) as exc:
            raise ModelError(f"node {node_id!r} must have two finite coordinates") from exc
        if len(point) != 2 or not all(math.isfinite(value) for value in point):
            raise ModelError(f"node {node_id!r} must have two finite coordinates")
        points[node_id] = point
    try:
        connectivity = tuple(tuple(element) for element in elements)
    except TypeError as exc:
        raise ModelError("elements must be an iterable of 3-node connectivities") from exc
    if not connectivity:
        raise ModelError("at least one triangle element is required")

    position = {node_id: index for index, node_id in enumerate(node_ids)}
    rows = [dict() for _ in range(2 * len(node_ids))]
    for element_index, element in enumerate(connectivity):
        if len(element) != 3 or len(set(element)) != 3:
            raise ModelError(f"element {element_index} must reference three distinct nodes")
        missing = [node_id for node_id in element if node_id not in points]
        if missing:
            raise ModelError(f"element {element_index} references unknown nodes: {missing!r}")
        ke = triangle_membrane_stiffness(
            tuple(points[node_id] for node_id in element),
            elastic_modulus=elastic_modulus,
            poisson_ratio=poisson_ratio,
            thickness=thickness,
        )
        dofs = [2 * position[node_id] + axis for node_id in element for axis in range(2)]
        for local_i, global_i in enumerate(dofs):
            row = rows[global_i]
            for local_j, global_j in enumerate(dofs):
                value = row.get(global_j, 0.0) + ke[local_i][local_j]
                if not math.isfinite(value):
                    raise ModelError("global 2D membrane stiffness exceeds float64 range")
                if value == 0.0:
                    row.pop(global_j, None)
                else:
                    row[global_j] = value
    return node_ids, rows


def solve_triangle_membrane_2d(
    node_coordinates, elements, *, elastic_modulus, poisson_ratio, thickness,
    nodal_loads, restraints
):
    """Solve a restrained 2D CST plane-stress mesh and recover element response.

    nodal_loads maps node ids to (Fx, Fy). restraints maps node ids to
    (fix_ux, fix_uy), where each flag must be bool. Supports are homogeneous
    (zero prescribed displacement). Returns node_ids, displacements,
    reactions, and per-element strain/stress/resultants. The reduced system
    uses the sparse SPD Cholesky solver; an unstable or insufficiently
    restrained mesh raises SingularSystemError rather than returning a
    pseudo-solution. This is linear elastic membrane analysis only.
    """
    from collections.abc import Mapping
    from structpin.fem.sparse_linalg import solve_spd_sparse

    if not isinstance(nodal_loads, Mapping) or not isinstance(restraints, Mapping):
        raise ModelError("nodal_loads and restraints must be mappings")
    try:
        elements = tuple(tuple(item) for item in elements)
    except TypeError as exc:
        raise ModelError("elements must be an iterable of 3-node connectivities") from exc
    node_ids, rows = assemble_triangle_membrane_2d(
        node_coordinates, elements, elastic_modulus=elastic_modulus,
        poisson_ratio=poisson_ratio, thickness=thickness
    )
    known = set(node_ids)
    force = [0.0] * (2 * len(node_ids))
    position = {node_id: index for index, node_id in enumerate(node_ids)}
    for node_id, raw in nodal_loads.items():
        if node_id not in known:
            raise ModelError(f"nodal load references unknown node {node_id!r}")
        try:
            values = tuple(float(value) for value in raw)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ModelError(f"nodal load at {node_id!r} must contain two finite values") from exc
        if len(values) != 2 or not all(math.isfinite(value) for value in values):
            raise ModelError(f"nodal load at {node_id!r} must contain two finite values")
        base = 2 * position[node_id]
        for axis in range(2):
            updated = force[base + axis] + values[axis]
            if not math.isfinite(updated):
                raise ModelError("assembled nodal load exceeds float64 range")
            force[base + axis] = updated

    fixed = set()
    for node_id, raw in restraints.items():
        if node_id not in known:
            raise ModelError(f"restraint references unknown node {node_id!r}")
        try:
            flags = tuple(raw)
        except TypeError as exc:
            raise ModelError(f"restraint at {node_id!r} must contain two bool flags") from exc
        if len(flags) != 2 or any(type(flag) is not bool for flag in flags):
            raise ModelError(f"restraint at {node_id!r} must contain two bool flags")
        base = 2 * position[node_id]
        for axis, flag in enumerate(flags):
            if flag:
                fixed.add(base + axis)
    if not fixed:
        raise ModelError("at least one translational restraint is required")

    ndof = len(force)
    free = [dof for dof in range(ndof) if dof not in fixed]
    displacement = [0.0] * ndof
    if free:
        reduced_position = {dof: index for index, dof in enumerate(free)}
        reduced_rows = [dict() for _ in free]
        reduced_force = [force[dof] for dof in free]
        for reduced_i, global_i in enumerate(free):
            for global_j, value in rows[global_i].items():
                reduced_j = reduced_position.get(global_j)
                if reduced_j is not None:
                    reduced_rows[reduced_i][reduced_j] = value
        try:
            solved = solve_spd_sparse(reduced_rows, reduced_force)
        except (ValueError, ArithmeticError) as exc:
            from structpin.fem.linalg import SingularSystemError
            if isinstance(exc, SingularSystemError):
                raise SingularSystemError(f"2D membrane mesh is unstable: {exc}") from exc
            raise
        for index, dof in enumerate(free):
            displacement[dof] = solved[index]

    internal = [
        sum(value * displacement[column] for column, value in row.items())
        for row in rows
    ]
    if not all(math.isfinite(value) for value in internal):
        raise ModelError("2D membrane internal force recovery exceeds float64 range")
    reactions = [internal[dof] - force[dof] for dof in range(ndof)]
    if not all(math.isfinite(value) for value in reactions):
        raise ModelError("2D membrane reaction recovery exceeds float64 range")

    displacements = {
        node_id: (displacement[2 * position[node_id]], displacement[2 * position[node_id] + 1])
        for node_id in node_ids
    }
    reaction_map = {
        node_id: (reactions[2 * position[node_id]], reactions[2 * position[node_id] + 1])
        for node_id in node_ids
    }
    element_results = {}
    for element_index, element in enumerate(elements):
        element_u = tuple(
            component
            for node_id in element
            for component in displacements[node_id]
        )
        strain, stress, resultants = triangle_membrane_response(
            tuple(node_coordinates[node_id] for node_id in element), element_u,
            elastic_modulus=elastic_modulus, poisson_ratio=poisson_ratio,
            thickness=thickness
        )
        element_results[element_index] = {
            "strain": strain, "stress": stress, "resultants": resultants
        }
    return {
        "node_ids": node_ids,
        "displacements": displacements,
        "reactions": reaction_map,
        "element_results": element_results,
    }

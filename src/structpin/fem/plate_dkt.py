"""Discrete Kirchhoff triangular (DKT) thin-plate bending element.

Nine local degrees of freedom are ordered (w, theta_x, theta_y) at each
vertex. Kirchhoff rotations are beta_x = theta_y and beta_y = -theta_x.
The formulation follows Batoz, Bathe & Ho (1980), with quadratic
interpolation of the two rotations over the six-node triangle and the
discrete Kirchhoff edge constraints. Transverse shear energy is omitted:
this is a thin-plate element, not a Mindlin thick-plate or complete shell.
Coordinates and material properties must use one consistent unit system.
"""
import math

from structpin.model.structural_model import ModelError


def _validated_inputs(coordinates, elastic_modulus, poisson_ratio, thickness):
    try:
        points = tuple(tuple(float(v) for v in point) for point in coordinates)
        E, nu, t = float(elastic_modulus), float(poisson_ratio), float(thickness)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ModelError("DKT geometry and material properties must be numeric") from exc
    if len(points) != 3 or any(len(point) != 2 for point in points):
        raise ModelError("DKT requires exactly three 2D vertices")
    if not all(math.isfinite(v) for point in points for v in point):
        raise ModelError("DKT coordinates must be finite")
    if not all(math.isfinite(v) for v in (E, nu, t)):
        raise ModelError("DKT material properties must be finite")
    if E <= 0.0 or t <= 0.0 or not -1.0 < nu < 1.0:
        raise ModelError("DKT requires E > 0, thickness > 0 and -1 < nu < 1")
    (x1, y1), (x2, y2), (x3, y3) = points
    x23, x31, x12 = x2-x3, x3-x1, x1-x2
    y23, y31, y12 = y2-y3, y3-y1, y1-y2
    det_j = x31*y12 - x12*y31
    if not math.isfinite(det_j) or det_j == 0.0:
        raise ModelError("DKT triangle is degenerate or unrepresentable")
    edges = ((x23, y23), (x31, y31), (x12, y12))
    lengths2 = tuple(x*x + y*y for x, y in edges)
    if any(not math.isfinite(value) or value <= 0.0 for value in lengths2):
        raise ModelError("DKT edge length is zero or unrepresentable")
    # Edge 23, 31, 12 respectively; coefficients are dimensionally scaled
    # forms from the original DKT interpolation.
    a = tuple(-edges[i][0] / lengths2[i] for i in range(3))
    b = tuple(3.0*edges[i][0]*edges[i][1] / (4.0*lengths2[i]) for i in range(3))
    c = tuple((edges[i][0]**2 - 2.0*edges[i][1]**2) / (4.0*lengths2[i]) for i in range(3))
    d = tuple(-edges[i][1] / lengths2[i] for i in range(3))
    e = tuple((edges[i][1]**2 - 2.0*edges[i][0]**2) / (4.0*lengths2[i]) for i in range(3))
    p = tuple(-6.0*edges[i][0] / lengths2[i] for i in range(3))
    q = tuple(3.0*edges[i][0]*edges[i][1] / lengths2[i] for i in range(3))
    r = tuple(3.0*edges[i][1]**2 / lengths2[i] for i in range(3))
    tcoef = tuple(-6.0*edges[i][1] / lengths2[i] for i in range(3))
    if not all(math.isfinite(v) for group in (a,b,c,d,e,p,q,r,tcoef) for v in group):
        raise ModelError("DKT geometry coefficients exceed float64 range")
    return points, E, nu, t, det_j, (a,b,c,d,e,p,q,r,tcoef)


def _rotation_interpolation(xi, eta, coeffs):
    a,b,c,d,e,p,q,r,t = coeffs
    n1 = 2.0*(1.0-xi-eta)*(0.5-xi-eta)
    n2 = xi*(2.0*xi-1.0)
    n3 = eta*(2.0*eta-1.0)
    n4 = 4.0*xi*eta
    n5 = 4.0*eta*(1.0-xi-eta)
    n6 = 4.0*xi*(1.0-xi-eta)
    N = (n1,n2,n3,n4,n5,n6)
    # Derivatives of quadratic six-node triangle shape functions.
    Nx = (-3.0+4.0*xi+4.0*eta, 4.0*xi-1.0, 0.0,
          4.0*eta, -4.0*eta, 4.0*(1.0-2.0*xi-eta))
    Ny = (-3.0+4.0*xi+4.0*eta, 0.0, 4.0*eta-1.0,
          4.0*xi, 4.0*(1.0-xi-2.0*eta), -4.0*xi)

    hx = (
        1.5*(a[2]*n6-a[1]*n5),
        b[1]*n5+b[2]*n6,
        n1-c[1]*n5-c[2]*n6,
        1.5*(a[0]*n4-a[2]*n6),
        b[0]*n4+b[2]*n6,
        n2-c[0]*n4-c[2]*n6,
        1.5*(a[1]*n5-a[0]*n4),
        b[0]*n4+b[1]*n5,
        n3-c[0]*n4-c[1]*n5,
    )
    hy = (
        1.5*(d[2]*n6-d[1]*n5),
        -n1+e[1]*n5+e[2]*n6,
        -b[1]*n5-b[2]*n6,
        1.5*(d[0]*n4-d[2]*n6),
        -n2+e[0]*n4+e[2]*n6,
        -b[0]*n4-b[2]*n6,
        1.5*(d[1]*n5-d[0]*n4),
        -n3+e[0]*n4+e[1]*n5,
        -b[0]*n4-b[1]*n5,
    )
    hxx = (
        1.5*(a[2]*Nx[5]-a[1]*Nx[4]),
        b[1]*Nx[4]+b[2]*Nx[5],
        Nx[0]-c[1]*Nx[4]-c[2]*Nx[5],
        1.5*(a[0]*Nx[3]-a[2]*Nx[5]),
        b[0]*Nx[3]+b[2]*Nx[5],
        Nx[1]-c[0]*Nx[3]-c[2]*Nx[5],
        1.5*(a[1]*Nx[4]-a[0]*Nx[3]),
        b[0]*Nx[3]+b[1]*Nx[4],
        Nx[2]-c[0]*Nx[3]-c[1]*Nx[4],
    )
    hxy = (
        1.5*(a[2]*Ny[5]-a[1]*Ny[4]),
        b[1]*Ny[4]+b[2]*Ny[5],
        Ny[0]-c[1]*Ny[4]-c[2]*Ny[5],
        1.5*(a[0]*Ny[3]-a[2]*Ny[5]),
        b[0]*Ny[3]+b[2]*Ny[5],
        Ny[1]-c[0]*Ny[3]-c[2]*Ny[5],
        1.5*(a[1]*Ny[4]-a[0]*Ny[3]),
        b[0]*Ny[3]+b[1]*Ny[4],
        Ny[2]-c[0]*Ny[3]-c[1]*Ny[4],
    )
    hyx = (
        1.5*(d[2]*Nx[5]-d[1]*Nx[4]),
        -Nx[0]+e[1]*Nx[4]+e[2]*Nx[5],
        -b[1]*Nx[4]-b[2]*Nx[5],
        1.5*(d[0]*Nx[3]-d[2]*Nx[5]),
        -Nx[1]+e[0]*Nx[3]+e[2]*Nx[5],
        -b[0]*Nx[3]-b[2]*Nx[5],
        1.5*(d[1]*Nx[4]-d[0]*Nx[3]),
        -Nx[2]+e[0]*Nx[3]+e[1]*Nx[4],
        -b[0]*Nx[3]-b[1]*Nx[4],
    )
    hyy = (
        1.5*(d[2]*Ny[5]-d[1]*Ny[4]),
        -Ny[0]+e[1]*Ny[4]+e[2]*Ny[5],
        -b[1]*Ny[4]-b[2]*Ny[5],
        1.5*(d[0]*Ny[3]-d[2]*Ny[5]),
        -Ny[1]+e[0]*Ny[3]+e[2]*Ny[5],
        -b[0]*Ny[3]-b[2]*Ny[5],
        1.5*(d[1]*Ny[4]-d[0]*Ny[3]),
        -Ny[2]+e[0]*Ny[3]+e[1]*Ny[4],
        -b[0]*Ny[3]-b[1]*Ny[4],
    )
    return hx, hy, hxx, hxy, hyx, hyy


def triangle_dkt_bending_stiffness(coordinates, *, elastic_modulus, poisson_ratio, thickness):
    """Return the 9x9 DKT thin-plate bending stiffness matrix.

    Nodal DOFs are (w, theta_x, theta_y) at nodes 1..3. The Kirchhoff
    rotation interpolation uses beta_x=theta_y and beta_y=-theta_x.
    Three-point degree-2 triangle quadrature integrates the DKT curvature
    stiffness. Transverse shear and membrane stiffness are not included.
    """
    points,E,nu,h,det_j,coeffs = _validated_inputs(
        coordinates, elastic_modulus, poisson_ratio, thickness
    )
    x1,y1 = points[0]
    x2,y2 = points[1]
    x3,y3 = points[2]
    x31,y31 = x3-x1,y3-y1
    x12,y12 = x1-x2,y1-y2
    factor = E*h**3/(12.0*(1.0-nu*nu))
    D = ((factor, factor*nu, 0.0),
         (factor*nu, factor, 0.0),
         (0.0, 0.0, factor*(1.0-nu)*0.5))
    stiffness = [[0.0]*9 for _ in range(9)]
    # Three-point exact rule for quadratic polynomials on the reference triangle.
    for xi,eta in ((1.0/6.0,1.0/6.0),(2.0/3.0,1.0/6.0),(1.0/6.0,2.0/3.0)):
        _,_,hxx,hxy,hyx,hyy = _rotation_interpolation(xi,eta,coeffs)
        bx = tuple(-(y31*hxx[j]+y12*hxy[j])/det_j for j in range(9))
        by = tuple(-(-x31*hyx[j]-x12*hyy[j])/det_j for j in range(9))
        bxy = tuple(-(-x31*hxx[j]-x12*hxy[j]+y31*hyx[j]+y12*hyy[j])/det_j
                    for j in range(9))
        B = (bx,by,bxy)
        weight = abs(det_j)/6.0
        for i in range(9):
            for j in range(i,9):
                value = weight*sum(B[k][i]*D[k][m]*B[m][j]
                                   for k in range(3) for m in range(3))
                updated = stiffness[i][j]+value
                if not math.isfinite(updated):
                    raise ModelError("DKT bending stiffness exceeds float64 range")
                stiffness[i][j]=updated
                stiffness[j][i]=updated
    return stiffness


def triangle_dkt_bending_response(coordinates, displacements, *, elastic_modulus,
                                  poisson_ratio, thickness, natural_coordinates=(1/3,1/3)):
    """Recover DKT curvature and plate bending moments at one natural point.

    Returns (curvature_x, curvature_y, twist_curvature), (Mx, My, Mxy).
    Nodal DOF order is (w, theta_x, theta_y) for each vertex.
    """
    points,E,nu,h,det_j,coeffs = _validated_inputs(
        coordinates, elastic_modulus, poisson_ratio, thickness
    )
    try:
        u=tuple(float(v) for v in displacements)
        xi,eta=(float(v) for v in natural_coordinates)
    except (TypeError,ValueError,OverflowError) as exc:
        raise ModelError("DKT response requires nine displacements and two natural coordinates") from exc
    if len(u)!=9 or not all(math.isfinite(v) for v in u) or not math.isfinite(xi) or not math.isfinite(eta):
        raise ModelError("DKT response inputs must be finite with nine displacement values")
    if xi < 0.0 or eta < 0.0 or xi+eta > 1.0:
        raise ModelError("DKT natural coordinates must lie inside the reference triangle")
    x1,y1=points[0]
    x2,y2=points[1]
    x3,y3=points[2]
    x31,y31=x3-x1,y3-y1
    x12,y12=x1-x2,y1-y2
    _,_,hxx,hxy,hyx,hyy=_rotation_interpolation(xi,eta,coeffs)
    B=(
        tuple(-(y31*hxx[j]+y12*hxy[j])/det_j for j in range(9)),
        tuple(-(-x31*hyx[j]-x12*hyy[j])/det_j for j in range(9)),
        tuple(-(-x31*hxx[j]-x12*hxy[j]+y31*hyx[j]+y12*hyy[j])/det_j for j in range(9)),
    )
    curvature=tuple(sum(B[i][j]*u[j] for j in range(9)) for i in range(3))
    factor=E*h**3/(12.0*(1.0-nu*nu))
    D=((factor,factor*nu,0.0),(factor*nu,factor,0.0),(0.0,0.0,factor*(1.0-nu)*0.5))
    moments=tuple(sum(D[i][j]*curvature[j] for j in range(3)) for i in range(3))
    if not all(math.isfinite(v) for v in curvature+moments):
        raise ModelError("DKT bending response exceeds float64 range")
    return curvature,moments


def assemble_triangle_dkt_mesh(node_coordinates, elements, *, elastic_modulus,
                               poisson_ratio, thickness):
    """Assemble sparse DKT bending stiffness; each node has (w, theta_x, theta_y)."""
    from collections.abc import Mapping
    if not isinstance(node_coordinates, Mapping) or not node_coordinates:
        raise ModelError("node_coordinates must be a non-empty node-id mapping")
    try:
        node_ids=tuple(sorted(node_coordinates))
    except TypeError as exc:
        raise ModelError("node identifiers must have a consistent sortable order") from exc
    points={}
    for node_id in node_ids:
        try: point=tuple(float(v) for v in node_coordinates[node_id])
        except (TypeError,ValueError,OverflowError) as exc:
            raise ModelError(f"node {node_id!r} must have two finite coordinates") from exc
        if len(point)!=2 or not all(math.isfinite(v) for v in point):
            raise ModelError(f"node {node_id!r} must have two finite coordinates")
        points[node_id]=point
    try: connectivity=tuple(tuple(item) for item in elements)
    except TypeError as exc: raise ModelError("elements must be iterable") from exc
    if not connectivity: raise ModelError("at least one DKT triangle is required")
    position={node_id:i for i,node_id in enumerate(node_ids)}
    rows=[dict() for _ in range(3*len(node_ids))]
    for ei,element in enumerate(connectivity):
        if len(element)!=3 or len(set(element))!=3 or any(n not in points for n in element):
            raise ModelError(f"DKT element {ei} has invalid connectivity")
        ke=triangle_dkt_bending_stiffness(tuple(points[n] for n in element),
            elastic_modulus=elastic_modulus,poisson_ratio=poisson_ratio,thickness=thickness)
        dofs=[3*position[n]+k for n in element for k in range(3)]
        for i,gi in enumerate(dofs):
            for j,gj in enumerate(dofs):
                value=rows[gi].get(gj,0.0)+ke[i][j]
                if not math.isfinite(value): raise ModelError("DKT mesh stiffness overflow")
                if value: rows[gi][gj]=value
                else: rows[gi].pop(gj,None)
    return node_ids,rows,connectivity


def solve_triangle_dkt_mesh(node_coordinates, elements, *, elastic_modulus,
                            poisson_ratio, thickness, nodal_loads, restraints,
                            element_pressures=None):
    """Linear static DKT mesh solver; nodal loads are (Fz, Mx, My)."""
    from collections.abc import Mapping
    from structpin.fem.sparse_linalg import solve_spd_sparse
    from structpin.fem.linalg import SingularSystemError
    if not isinstance(nodal_loads,Mapping) or not isinstance(restraints,Mapping):
        raise ModelError("nodal_loads and restraints must be mappings")
    if element_pressures is not None and not isinstance(element_pressures,Mapping):
        raise ModelError("element_pressures must map element indices to finite pressures")
    node_ids,rows,connectivity=assemble_triangle_dkt_mesh(node_coordinates,elements,
        elastic_modulus=elastic_modulus,poisson_ratio=poisson_ratio,thickness=thickness)
    pos={n:i for i,n in enumerate(node_ids)}; known=set(node_ids)
    force=[0.0]*(3*len(node_ids))
    for node,raw in nodal_loads.items():
        if node not in known: raise ModelError(f"unknown DKT load node {node!r}")
        try: values=tuple(float(v) for v in raw)
        except (TypeError,ValueError,OverflowError) as exc: raise ModelError("DKT load needs three finite values") from exc
        if len(values)!=3 or not all(math.isfinite(v) for v in values): raise ModelError("DKT load needs three finite values")
        for k,v in enumerate(values):
            force[3*pos[node]+k]+=v
            if not math.isfinite(force[3*pos[node]+k]): raise ModelError("DKT load overflow")
    if element_pressures is not None:
        for element_index,pressure in element_pressures.items():
            if type(element_index) is not int or not 0 <= element_index < len(connectivity):
                raise ModelError(f"invalid DKT pressure element index {element_index!r}")
            element=connectivity[element_index]
            local=triangle_dkt_uniform_pressure_load(
                tuple(node_coordinates[n] for n in element),pressure
            )
            for local_node,node in enumerate(element):
                base=3*pos[node]
                for axis in range(3):
                    force[base+axis]+=local[3*local_node+axis]
                    if not math.isfinite(force[base+axis]):
                        raise ModelError("assembled DKT pressure load exceeds float64 range")
    fixed=set()
    for node,raw in restraints.items():
        if node not in known: raise ModelError(f"unknown DKT restraint node {node!r}")
        try: flags=tuple(raw)
        except TypeError as exc: raise ModelError("DKT restraint needs three bool flags") from exc
        if len(flags)!=3 or any(type(v) is not bool for v in flags): raise ModelError("DKT restraint needs three bool flags")
        fixed.update(3*pos[node]+k for k,v in enumerate(flags) if v)
    if not fixed: raise ModelError("at least one DKT DOF must be restrained")
    free=[i for i in range(len(force)) if i not in fixed]
    u=[0.0]*len(force)
    if free:
        rpos={d:i for i,d in enumerate(free)}
        reduced=[{} for _ in free]
        for ri,gi in enumerate(free):
            for gj,value in rows[gi].items():
                if gj in rpos: reduced[ri][rpos[gj]]=value
        try: solved=solve_spd_sparse(reduced,[force[d] for d in free])
        except SingularSystemError as exc: raise SingularSystemError(f"DKT plate mesh is unstable: {exc}") from exc
        for i,d in enumerate(free): u[d]=solved[i]
    internal=[sum(v*u[j] for j,v in row.items()) for row in rows]
    if not all(math.isfinite(v) for v in internal): raise ModelError("DKT internal force overflow")
    reactions=[internal[i]-force[i] for i in range(len(force))]
    disp={n:tuple(u[3*pos[n]+k] for k in range(3)) for n in node_ids}
    react={n:tuple(reactions[3*pos[n]+k] for k in range(3)) for n in node_ids}
    results={}
    for ei,element in enumerate(connectivity):
        local=tuple(v for n in element for v in disp[n])
        curv,mom=triangle_dkt_bending_response(tuple(node_coordinates[n] for n in element),
            local,elastic_modulus=elastic_modulus,poisson_ratio=poisson_ratio,thickness=thickness)
        results[ei]={"curvature":curv,"moments":mom}
    return {"node_ids":node_ids,"displacements":disp,"reactions":react,"element_results":results}


def triangle_dkt_uniform_pressure_load(coordinates, pressure):
    """Consistent nodal load for constant transverse pressure on a DKT triangle.

    Pressure is force/area in the local positive-w direction. The standard
    linear triangular interpolation of transverse displacement gives p*A/3
    at each vertex and zero nodal moments. Returns nine components ordered
    (Fz, Mx, My) per node. This is a transverse plate load, not a 3D shell
    traction transformation.
    """
    try:
        points=tuple(tuple(float(v) for v in point) for point in coordinates)
        p=float(pressure)
    except (TypeError,ValueError,OverflowError) as exc:
        raise ModelError("DKT pressure and coordinates must be numeric") from exc
    if len(points)!=3 or any(len(point)!=2 for point in points) or not math.isfinite(p):
        raise ModelError("DKT pressure requires three finite 2D points and finite pressure")
    if not all(math.isfinite(v) for point in points for v in point):
        raise ModelError("DKT pressure coordinates must be finite")
    (x1,y1),(x2,y2),(x3,y3)=points
    twice_area=(x2-x1)*(y3-y1)-(x3-x1)*(y2-y1)
    area=abs(twice_area)*0.5
    if not math.isfinite(area) or area<=0.0:
        raise ModelError("DKT pressure triangle is degenerate or unrepresentable")
    nodal=p*area/3.0
    if not math.isfinite(nodal):
        raise ModelError("DKT pressure load exceeds float64 range")
    return (nodal,0.0,0.0,nodal,0.0,0.0,nodal,0.0,0.0)

"""Flat triangular plate: coupled CST membrane and DKT bending contributions.

Five DOFs per node: (ux, uy, w, theta_x, theta_y). This is a linear,
small-displacement, isotropic flat-plate formulation. Membrane and bending
blocks are assembled into one element/global system. It has no drilling DOF,
transverse-shear energy, curved-shell kinematics, or geometric nonlinearity.
"""
import math

from structpin.model.structural_model import ModelError
from structpin.fem.shell_membrane import triangle_membrane_stiffness
from structpin.fem.plate_dkt import triangle_dkt_bending_stiffness, triangle_dkt_bending_response


def triangle_plate_stiffness(coordinates, *, elastic_modulus, poisson_ratio, thickness):
    """Return 15x15 flat-plate stiffness, DOFs (ux,uy,w,theta_x,theta_y)/node."""
    km=triangle_membrane_stiffness(coordinates,elastic_modulus=elastic_modulus,
        poisson_ratio=poisson_ratio,thickness=thickness)
    kb=triangle_dkt_bending_stiffness(coordinates,elastic_modulus=elastic_modulus,
        poisson_ratio=poisson_ratio,thickness=thickness)
    result=[[0.0]*15 for _ in range(15)]
    for node_i in range(3):
        for node_j in range(3):
            for a in range(2):
                for b in range(2):
                    result[5*node_i+a][5*node_j+b]=km[2*node_i+a][2*node_j+b]
            for a in range(3):
                for b in range(3):
                    result[5*node_i+2+a][5*node_j+2+b]=kb[3*node_i+a][3*node_j+b]
    return result


def assemble_triangle_plate_mesh(node_coordinates,elements,*,elastic_modulus,poisson_ratio,thickness):
    """Assemble sparse flat-plate stiffness with five global DOFs per node."""
    from collections.abc import Mapping
    if not isinstance(node_coordinates,Mapping) or not node_coordinates:
        raise ModelError("node_coordinates must be a non-empty node-id mapping")
    try: node_ids=tuple(sorted(node_coordinates))
    except TypeError as exc: raise ModelError("node identifiers must have a consistent sortable order") from exc
    points={}
    for node in node_ids:
        try: point=tuple(float(v) for v in node_coordinates[node])
        except (TypeError,ValueError,OverflowError) as exc: raise ModelError(f"node {node!r} must have 2D coordinates") from exc
        if len(point)!=2 or not all(math.isfinite(v) for v in point): raise ModelError(f"node {node!r} must have finite 2D coordinates")
        points[node]=point
    try: connectivity=tuple(tuple(e) for e in elements)
    except TypeError as exc: raise ModelError("elements must be iterable") from exc
    if not connectivity: raise ModelError("at least one triangular plate element is required")
    pos={node:i for i,node in enumerate(node_ids)}
    rows=[dict() for _ in range(5*len(node_ids))]
    for ei,e in enumerate(connectivity):
        if len(e)!=3 or len(set(e))!=3 or any(n not in points for n in e):
            raise ModelError(f"plate element {ei} has invalid connectivity")
        ke=triangle_plate_stiffness(tuple(points[n] for n in e),
            elastic_modulus=elastic_modulus,poisson_ratio=poisson_ratio,thickness=thickness)
        dofs=[5*pos[n]+k for n in e for k in range(5)]
        for i,gi in enumerate(dofs):
            for j,gj in enumerate(dofs):
                value=rows[gi].get(gj,0.0)+ke[i][j]
                if not math.isfinite(value): raise ModelError("plate mesh stiffness overflow")
                if value: rows[gi][gj]=value
                else: rows[gi].pop(gj,None)
    return node_ids,rows,connectivity


def solve_triangle_plate_mesh(node_coordinates,elements,*,elastic_modulus,poisson_ratio,thickness,
                              nodal_loads,restraints):
    """Solve a linear flat-plate mesh.

    Nodal loads are (Fx,Fy,Fz,Mx,My); restraints are five strict bool flags
    for (ux,uy,w,theta_x,theta_y). All prescribed displacements are zero.
    The two physical blocks are solved together through the sparse SPD solver.
    """
    from collections.abc import Mapping
    from structpin.fem.sparse_linalg import solve_spd_sparse
    from structpin.fem.linalg import SingularSystemError
    if not isinstance(nodal_loads,Mapping) or not isinstance(restraints,Mapping):
        raise ModelError("nodal_loads and restraints must be mappings")
    ids,rows,connectivity=assemble_triangle_plate_mesh(node_coordinates,elements,
        elastic_modulus=elastic_modulus,poisson_ratio=poisson_ratio,thickness=thickness)
    pos={n:i for i,n in enumerate(ids)}; known=set(ids); ndof=5*len(ids)
    force=[0.0]*ndof
    for node,raw in nodal_loads.items():
        if node not in known: raise ModelError(f"plate load references unknown node {node!r}")
        try: values=tuple(float(v) for v in raw)
        except (TypeError,ValueError,OverflowError) as exc: raise ModelError("plate load requires five finite components") from exc
        if len(values)!=5 or not all(math.isfinite(v) for v in values): raise ModelError("plate load requires five finite components")
        for k,v in enumerate(values):
            force[5*pos[node]+k]+=v
            if not math.isfinite(force[5*pos[node]+k]): raise ModelError("plate load overflow")
    fixed=set()
    for node,raw in restraints.items():
        if node not in known: raise ModelError(f"plate restraint references unknown node {node!r}")
        try: flags=tuple(raw)
        except TypeError as exc: raise ModelError("plate restraint requires five bool flags") from exc
        if len(flags)!=5 or any(type(v) is not bool for v in flags): raise ModelError("plate restraint requires five bool flags")
        fixed.update(5*pos[node]+k for k,v in enumerate(flags) if v)
    if not fixed: raise ModelError("at least one plate DOF must be restrained")
    free=[i for i in range(ndof) if i not in fixed]; u=[0.0]*ndof
    if free:
        rpos={d:i for i,d in enumerate(free)}; reduced=[{} for _ in free]
        for ri,gi in enumerate(free):
            for gj,value in rows[gi].items():
                if gj in rpos: reduced[ri][rpos[gj]]=value
        try: solved=solve_spd_sparse(reduced,[force[d] for d in free])
        except SingularSystemError as exc: raise SingularSystemError(f"flat plate mesh is unstable: {exc}") from exc
        for i,d in enumerate(free): u[d]=solved[i]
    internal=[sum(v*u[j] for j,v in row.items()) for row in rows]
    if not all(math.isfinite(v) for v in internal): raise ModelError("plate internal force overflow")
    reactions=[internal[i]-force[i] for i in range(ndof)]
    disp={n:tuple(u[5*pos[n]+k] for k in range(5)) for n in ids}
    react={n:tuple(reactions[5*pos[n]+k] for k in range(5)) for n in ids}
    response={}
    for ei,e in enumerate(connectivity):
        local_bend=tuple(v for n in e for v in disp[n][2:5])
        curvature,moments=triangle_dkt_bending_response(tuple(node_coordinates[n] for n in e),
            local_bend,elastic_modulus=elastic_modulus,poisson_ratio=poisson_ratio,thickness=thickness)
        response[ei]={"curvature":curvature,"moments":moments}
    return {"node_ids":ids,"displacements":disp,"reactions":react,"element_results":response}

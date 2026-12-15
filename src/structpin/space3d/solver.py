"""حل‌گر قاب فضایی سه‌بعدی STRUCTPIN.

مراحل:
    1. اعتبارسنجی مدل (SpaceModel.validate).
    2. اسمبلی ماتریس سختی سراسری و بردار بار گره‌ای (ماتریس متراکم، مانند موتور دوبعدی).
    3. اعمال قیود و حل درجات آزاد با linalg.solve_dense (بدون تغییر).
    4. محاسبهٔ جابه‌جایی‌ها، واکنش‌های تکیه‌گاهی و نیروهای انتهایی محلی اعضا.

قراردادها:
    displacements[node]        = (ux, uy, uz, rx, ry, rz)   سراسری.
    reactions[node]            = (Fx, Fy, Fz, Mx, My, Mz)    نیروی تکیه‌گاه وارد بر سازه؛
                                 فقط در درجات مقیدِ غیرصفر است.
    member_end_actions[member] = (q_i, q_j)                  نیروهای محلی که گره‌ها بر عضو
                                 وارد می‌کنند: q = K_محلی · u_محلی. برای کشش، مؤلفهٔ
                                 محوری در انتهای j مثبت است (q_j[0] = +N).

محدودیت‌های این مرحله:
    - فقط بارهای گره‌ای؛ بار عضوی (گسترده یا متمرکز داخل عضو) پشتیبانی نمی‌شود.
    - ماتریس متراکم و حل‌گر پایتونی خالص؛ برای مدل‌های بزرگ کند است.
    - تشخیص ناپایداری بر پایهٔ تکینگی دستگاه است؛ درجهٔ آزادیِ مسئول ناپایداری
      شناسایی نمی‌شود (فقط پیام کلی گزارش می‌شود).
"""

from dataclasses import dataclass

from structpin.fem.linalg import SingularSystemError, solve_dense
from structpin.space3d.element import (
    global_stiffness,
    local_axes,
    local_stiffness,
    matvec,
    transformation_matrix,
)
from structpin.space3d.model import DOF_PER_NODE, ModelError3D


class StabilityError3D(SingularSystemError):
    """مدل ناپایدار یا دارای قیود ناکافی است (زیرکلاس SingularSystemError)."""


@dataclass(frozen=True)
class SpaceFrameResults:
    displacements: dict
    reactions: dict
    member_end_actions: dict


def _node_dofs(pos, node_id):
    base = DOF_PER_NODE * pos[node_id]
    return list(range(base, base + DOF_PER_NODE))


def solve_space_frame(model, rel_tol=1e-9):
    """حل قاب فضایی سه‌بعدی.

    Raises:
        ModelError3D: مدل نامعتبر (با فهرست خطاها در پیام).
        StabilityError3D: مدل ناپایدار یا قیود ناکافی.
    """
    errors = model.validate()
    if errors:
        raise ModelError3D("; ".join(errors))

    node_ids = sorted(model.nodes)
    pos = {nid: k for k, nid in enumerate(node_ids)}
    ndof = DOF_PER_NODE * len(node_ids)

    K = [[0.0] * ndof for _ in range(ndof)]
    F = [0.0] * ndof

    for ld in model.nodal_loads:
        g = _node_dofs(pos, ld.node)
        for k, value in enumerate((ld.fx, ld.fy, ld.fz, ld.mx, ld.my, ld.mz)):
            F[g[k]] += value

    elements = {}
    for mem in sorted(model.members.values(), key=lambda m: m.id):
        p_i = model.coords(mem.node_i)
        p_j = model.coords(mem.node_j)
        length = model.member_length(mem.id)
        axes = local_axes(p_i, p_j, mem.ref)
        mat = model.materials[mem.material]
        sec = model.sections[mem.section]

        kl = local_stiffness(mat.E, mat.G, sec.A, sec.Iy, sec.Iz, sec.J, length)
        T = transformation_matrix(axes)
        kg = global_stiffness(kl, T)

        dofs = _node_dofs(pos, mem.node_i) + _node_dofs(pos, mem.node_j)
        for a, ga in enumerate(dofs):
            for b, gb in enumerate(dofs):
                K[ga][gb] += kg[a][b]
        elements[mem.id] = (dofs, kl, T)

    restrained = set()
    for r in model.restraints:
        g = _node_dofs(pos, r.node)
        for k, flag in enumerate((r.ux, r.uy, r.uz, r.rx, r.ry, r.rz)):
            if flag:
                restrained.add(g[k])

    free = [d for d in range(ndof) if d not in restrained]
    u = [0.0] * ndof
    if free:
        Kff = [[K[i][j] for j in free] for i in free]
        Ff = [F[i] for i in free]
        try:
            uf = solve_dense(Kff, Ff, rel_tol=rel_tol)
        except SingularSystemError as exc:
            raise StabilityError3D(
                "مدل ناپایدار است یا قیود کافی ندارد؛ "
                f"تعداد درجات آزاد {len(free)} و تکینگی دستگاه: {exc}"
            ) from exc
        for idx, d in enumerate(free):
            u[d] = uf[idx]

    Ku = matvec(K, u)

    displacements = {}
    reactions = {}
    for nid in node_ids:
        g = _node_dofs(pos, nid)
        displacements[nid] = tuple(u[d] for d in g)
        reactions[nid] = tuple(
            (Ku[d] - F[d]) if d in restrained else 0.0 for d in g
        )

    member_end_actions = {}
    for mem_id, (dofs, kl, T) in elements.items():
        ue = [u[d] for d in dofs]
        q = matvec(kl, matvec(T, ue))
        member_end_actions[mem_id] = (tuple(q[0:6]), tuple(q[6:12]))

    return SpaceFrameResults(displacements, reactions, member_end_actions)

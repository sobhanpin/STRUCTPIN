"""تحلیل خطی استاتیکی قاب فضایی سه‌بعدی STRUCTPIN (شش درجه آزادی در هر گره).

ورودی: SpaceModel (از structpin.model.space_model).
خروجی: SpaceFrameResults با فیلدهای زیر (همه در دستگاه سراسری، مگر یادداشت شود):
    displacements:      node -> (ux, uy, uz, rx, ry, rz)
    reactions:          node -> (Fx, Fy, Fz, Mx, My, Mz)
                        نیروی تکیه‌گاهی که تکیه‌گاه بر سازه وارد می‌کند؛ برای
                        درجات آزادی آزاد صفر است.
    member_end_actions: member -> (q_i, q_j)
                        هر کدام شش مؤلفه (N, Vy, Vz, T, My, Mz) در دستگاه محلی عضو؛
                        نیرویی که گره بر آن انتها وارد می‌کند.

خطاها:
    ModelError           مدل نامعتبر، یا محور محلی عضو تعریف‌نشدنی است.
    SingularSystemError  ناپایداری: هیچ تکیه‌گاهی نیست، یا حل‌گر دستگاه را تکین می‌یابد.
                         پیام اصلی حفظ می‌شود.

روش: مونتاژ ماتریس سختی سراسری، اعمال قیود با حذف سطر و ستون درجات آزادی مقیدشده،
حل با linalg.solve_dense (بدون تغییر). بارهای گرهی و بارهای عضو (گسترده یکنواخت در جهت محلی y و z، و متمرکز) پشتیبانی می‌شوند؛ اعتبارسنجی تحلیلی بار گسترده در هر دو صفحهٔ خمش و بار متمرکز در جهت z در tests/test_member_diagrams_analytic.py انجام شده است.
"""

import math
import re
from dataclasses import dataclass

from structpin.fem.frame3d_element import (
    check_local_stiffness,
    condense_releases,
    consistent_point_load_local,
    consistent_udl_loads_local,
    release_index,
    thermal_load_local,
    element_stiffness_global,
    element_stiffness_local,
    geometric_stiffness_local,
    is_sign_sensitive,
    local_end_actions,
    member_axes,
    transformation_12,
)
from structpin.fem.linalg import NumericalOverflowError, SingularSystemError, solve_dense
from structpin.fem.sparse_linalg import solve_spd_sparse
from structpin.model.structural_model import ModelError

DOF_PER_NODE = 6
_COMPONENT_NAMES = ("UX", "UY", "UZ", "RX", "RY", "RZ")
_STEP_RE = re.compile(r"(?:مرحله\S*|اندیس)\s+(\d+)")


def dof_label(node_ids, global_dof):
    """نگاشت شاخص سراسری درجه‌ی آزادی به (شناسهٔ گره، نام مؤلفه).

    شاخص سراسری d = DOF_PER_NODE·pos(node) + k؛ pos نگاشت شناسهٔ گره به ترتیب مرتب‌شده است.
    """
    pos, k = divmod(global_dof, DOF_PER_NODE)
    return node_ids[pos], _COMPONENT_NAMES[k]


class SpaceMechanismError(SingularSystemError):
    """ناپایداری قاب سه‌بعدی با محل احتمالی یا قطعی مکانیزم.

    ویژگی‌ها:
        model_name: نام مدل.
        node: شناسهٔ گرهٔ مرتبط، یا None اگر محل قابل تعیین نیست.
        component: یکی از UX، UY، UZ، RX، RY، RZ، یا None.
        definitive: True فقط وقتی درجهٔ آزادی هیچ سختی متصل ندارد (سطر/ستون صفر)؛
                    در حالت پیوت، همیشه False است و نشانهٔ احتمالی است.
    """

    def __init__(self, message, *, model_name, node=None, component=None, definitive=False):
        super().__init__(message)
        self.model_name = model_name
        self.node = node
        self.component = component
        self.definitive = definitive


def _locate_singularity(text, free, node_ids):
    """استخراج محل تکینگی از پیام linalg. برمی‌گرداند (node, component, definitive) یا None."""
    m = _STEP_RE.search(text)
    if m is None:
        return None
    idx = int(m.group(1))
    if not 0 <= idx < len(free):
        return None
    node, comp = dof_label(node_ids, free[idx])
    definitive = ("سطر صفر" in text) or ("ستون صفر" in text)
    return node, comp, definitive


def _mechanism_error(model_name, exc, free, node_ids):
    """ساخت پیام خطای قابل فهم از استثنای linalg بدون تغییر در روش حل."""
    loc = _locate_singularity(str(exc), free, node_ids)
    head = f"model '{model_name}' is unstable"
    if loc is None:
        detail = "؛ محل مشخص نیست: احتمالاً مکانیزم یا قید ناکافی در سازه وجود دارد"
        return SpaceMechanismError(
            f"{head}{detail}. جزئیات فنی: {exc}",
            model_name=model_name,
        )
    node, comp, definitive = loc
    if definitive:
        detail = (
            f"؛ قطعی: درجهٔ آزادی گرهٔ {node}، مؤلفهٔ {comp} هیچ سختی متصل ندارد "
            "(قید یا عضو کافی برای آن تعریف نشده است)"
        )
    else:
        detail = (
            f"؛ احتمالی: گرهٔ {node}، مؤلفهٔ {comp} نخستین درجه‌ای است که در حذف گاوسی "
            "به درجه‌های قبلی وابسته شد. این نشانهٔ احتمالی است، نه تشخیص قطعی؛ "
            "مکانیزم ممکن است از ترکیب چند درجه‌ی آزادی باشد"
        )
    return SpaceMechanismError(
        f"{head}{detail}. جزئیات فنی: {exc}",
        model_name=model_name,
        node=node,
        component=comp,
        definitive=definitive,
    )


@dataclass
class SpaceFrameResults:
    displacements: dict
    reactions: dict
    member_end_actions: dict
    warnings: tuple = ()  # هشدارهای تشخیصی (مثلاً عضو نزدیک قائم با محور حساس به علامت)
    tangent_free: object = None  # ماتریس سختی آزاد (فقط با keep_tangent=True)
    free_dofs: tuple = ()        # شاخص‌های سراسری DOFهای آزاد متناظر tangent_free


def _restrained_dofs(model, gdofs):
    restrained = set()
    for r in model.restraints:
        g = gdofs(r.node)
        flags = (r.ux, r.uy, r.uz, r.rx, r.ry, r.rz)
        for k, flag in enumerate(flags):
            if flag:
                restrained.add(g[k])
    return restrained


def assemble_space_frame_stiffness(model, axial_forces=None, sparse=False):
    """مونتاژ ماتریس سختی سراسری و بارهای معادل عضوها (بدون بار گرهی و بدون اعمال قید).

    axial_forces: همان معنای solve_space_frame (ماتریس هندسی P-Delta) یا None.

    Returns:
        node_ids: شناسه‌های گره مرتب‌شده (ترتیب DOFها).
        K: ماتریس سختی سراسری کامل (ndof×ndof).
        F_elem: بار معادل عضوها (گسترده، متمرکز، حرارتی) در DOFهای سراسری.
        element_cache: {member_id: (dofs, k_eff, T, fl_eff)}.
        axis_warnings: هشدارهای محور محلی.
    """
    node_ids = sorted(model.nodes)
    pos = {nid: k for k, nid in enumerate(node_ids)}
    ndof = DOF_PER_NODE * len(node_ids)

    def gdofs(nid):
        base = DOF_PER_NODE * pos[nid]
        return [base + k for k in range(DOF_PER_NODE)]

    if sparse:
        K = [dict() for _ in range(ndof)]       # ذخیرهٔ پراکنده: K[i][j] فقط برای ورودی‌های ناصفر
    else:
        K = [[0.0] * ndof for _ in range(ndof)]
    F_elem = [0.0] * ndof

    member_loads = model.member_load_totals()
    member_points = model.member_point_totals()
    member_thermals = model.member_thermal_totals()
    member_releases = model.member_release_totals()
    element_cache = {}
    axis_warnings = []
    for mem in model.members.values():
        ni = model.nodes[mem.node_i]
        nj = model.nodes[mem.node_j]
        try:
            x, y, z, L = member_axes((ni.x, ni.y, ni.z), (nj.x, nj.y, nj.z), mem.ref_vector)
        except ModelError as exc:
            raise ModelError(f"عضو {mem.id}: {exc}") from exc
        if is_sign_sensitive(x, mem.ref_vector):
            axis_warnings.append(
                f"member {mem.id}: nearly vertical (horizontal ratio < 1e-6); local transverse "
                "signs depend on the tilt direction. Set ref_vector explicitly to fix them."
            )

        mat = model.materials[mem.material]
        sec = model.sections[mem.section]
        G = mat.E / (2.0 * (1.0 + mat.nu))

        k_local = element_stiffness_local(mat.E, G, sec.A, sec.Iy, sec.Iz, sec.J, L)
        try:
            check_local_stiffness(k_local, mat.E, G, sec.A, sec.Iy, sec.Iz, sec.J)
        except ModelError as exc:
            raise ModelError(f"عضو {mem.id}: {exc}") from exc
        if axial_forces and mem.id in axial_forces:
            kg = geometric_stiffness_local(axial_forces[mem.id], L)
            k_local = [[a + b for a, b in zip(k_row, g_row)] for k_row, g_row in zip(k_local, kg)]
        T = transformation_12((x, y, z))

        qx, qy, qz = member_loads.get(mem.id, (0.0, 0.0, 0.0))
        fl = consistent_udl_loads_local(qx, qy, qz, L)
        for a_pos, px, py, pz in member_points.get(mem.id, []):
            fp = consistent_point_load_local(px, py, pz, a_pos, L)
            fl = [u + v for u, v in zip(fl, fp)]
        if mem.id in member_thermals:
            dT, gy, gz = member_thermals[mem.id]
            ft = thermal_load_local(mat.E, mat.alpha, sec.A, sec.Iy, sec.Iz, dT, gy, gz)
            fl = [u + v for u, v in zip(fl, ft)]

        rel_idx = [release_index(end, name) for end, name in member_releases.get(mem.id, ())]
        k_eff, fl_eff = condense_releases(k_local, fl, rel_idx, mem.id)
        k_global = element_stiffness_global(k_eff, T)

        dofs = gdofs(mem.node_i) + gdofs(mem.node_j)
        for a, ga in enumerate(dofs):
            if sparse:
                row = K[ga]
                for b, gb in enumerate(dofs):
                    row[gb] = row.get(gb, 0.0) + k_global[a][b]
            else:
                for b, gb in enumerate(dofs):
                    K[ga][gb] += k_global[a][b]
        for a, ga in enumerate(dofs):
            F_elem[ga] += sum(T[k][a] * fl_eff[k] for k in range(12))  # Tᵀ · f_local (condensed)

        element_cache[mem.id] = (dofs, k_eff, T, fl_eff)

    values = (v for row in K for v in (row.values() if sparse else row))
    if not all(math.isfinite(v) for v in values):
        raise ModelError("ماتریس سختی سراسری از محدودهٔ float64 بیرون است (سرریز در مونتاژ)")

    return node_ids, K, F_elem, element_cache, tuple(axis_warnings)



def solve_space_frame(model, axial_forces=None, keep_tangent=False, solver="dense", solve_system=True):
    """حل قاب فضایی سه‌بعدی و بازگرداندن SpaceFrameResults.

    axial_forces: None (تحلیل خطی) یا {member_id: N} برای افزودن ماتریس هندسی (P-Delta)؛
        N کشش مثبت است و ثابت در طول عضو فرض می‌شود.
    keep_tangent: اگر True، ماتریس سختی آزاد (شامل اثر هندسی) در نتیجه ذخیره می‌شود.

    Raises:
        ModelError: مدل ساختاری نامعتبر دارد.
        SingularSystemError: سازه ناپایدار است.
    """
    errors = model.validate()
    if errors:
        raise ModelError("; ".join(errors))
    if not model.restraints:
        raise SpaceMechanismError(
            f"model '{model.name}' is unstable: no restraints defined (rigid body motion); "
            "هیچ تکیه‌گاهی تعریف نشده است؛ همهٔ درجات آزادی آزادند و محل مکانیزم مشخص نیست",
            model_name=model.name,
        )

    if solver not in ("dense", "sparse"):
        raise ValueError(f"solver باید 'dense' یا 'sparse' باشد؛ مقدار داده‌شده: {solver!r}")
    use_sparse = solver == "sparse"
    node_ids, K, F_elem, element_cache, axis_warnings = assemble_space_frame_stiffness(
        model, axial_forces=axial_forces, sparse=use_sparse
    )
    ndof = DOF_PER_NODE * len(node_ids)
    pos = {nid: k for k, nid in enumerate(node_ids)}

    def gdofs(nid):
        base = DOF_PER_NODE * pos[nid]
        return [base + k for k in range(DOF_PER_NODE)]

    F = [0.0] * ndof

    for ld in model.nodal_loads:
        g = gdofs(ld.node)
        values = (ld.fx, ld.fy, ld.fz, ld.mx, ld.my, ld.mz)
        for k, value in enumerate(values):
            F[g[k]] += value
    if not all(math.isfinite(v) for v in F):
        raise ModelError("بردار بار گره‌ای از محدودهٔ float64 بیرون است (سرریز در جمع بارها)")
    F = [a + b for a, b in zip(F, F_elem)]
    axis_warnings = list(axis_warnings)

    restrained = _restrained_dofs(model, gdofs)
    # DOFهای بدون سختی متصل و بدون بار (مثلاً دوران گرهٔ مفصل‌شده) در دستگاه شرکت نمی‌کنند؛
    # مقدارشان صفر و واکنششان صفر است. سطر صفر با بار غیرصفر همچنان به‌عنوان مکانیزم گزارش می‌شود.
    if use_sparse:
        inactive = {
            d for d in range(ndof)
            if d not in restrained and F[d] == 0.0 and all(v == 0.0 for v in K[d].values())
        }
    else:
        inactive = {
            d for d in range(ndof)
            if d not in restrained and F[d] == 0.0 and all(K[d][j] == 0.0 for j in range(ndof))
        }
    free = [d for d in range(ndof) if d not in restrained and d not in inactive]
    tangent_free = None
    free_dofs = tuple(free)
    u = [0.0] * ndof
    if free:
        Ff = [F[i] for i in free]
        if use_sparse:
            pos_free = {d: k for k, d in enumerate(free)}
            rows_free = [{pos_free[j]: v for j, v in K[i].items() if j in pos_free} for i in free]
            if keep_tangent:
                tangent_free = rows_free          # سطرهای پراکنده (بدون تبدیل به متراکم)
            if solve_system:
                try:
                    uf = solve_spd_sparse(rows_free, Ff)
                except SingularSystemError as exc:
                    raise _mechanism_error(model.name, exc, free, node_ids) from exc
        else:
            Kff = [[K[i][j] for j in free] for i in free]
            if keep_tangent:
                tangent_free = Kff
            if solve_system:
                try:
                    uf = solve_dense(Kff, Ff)
                except SingularSystemError as exc:
                    raise _mechanism_error(model.name, exc, free, node_ids) from exc
        if solve_system:
            for idx, d in enumerate(free):
                u[d] = uf[idx]
            if not all(math.isfinite(v) for v in uf):
                raise NumericalOverflowError(f"model '{model.name}': displacement is not finite")

    if use_sparse:
        Ku = [sum(v * u[j] for j, v in K[i].items()) for i in range(ndof)]
    else:
        Ku = [sum(K[i][j] * u[j] for j in range(ndof)) for i in range(ndof)]

    displacements = {}
    reactions = {}
    for nid in node_ids:
        g = gdofs(nid)
        displacements[nid] = tuple(u[d] for d in g)
        reactions[nid] = tuple(
            (Ku[d] - F[d]) if d in restrained else 0.0 for d in g
        )

    member_end_actions = {}
    for mem_id, (dofs, k_local, T, fl) in element_cache.items():
        ue = [u[d] for d in dofs]
        q = [a - b for a, b in zip(local_end_actions(k_local, T, ue), fl)]
        if not all(math.isfinite(v) for v in q):
            raise NumericalOverflowError(f"member {mem_id}: end action is not finite")
        member_end_actions[mem_id] = (tuple(q[0:6]), tuple(q[6:12]))

    return SpaceFrameResults(
        displacements, reactions, member_end_actions, tuple(axis_warnings),
        tangent_free=tangent_free, free_dofs=free_dofs,
    )

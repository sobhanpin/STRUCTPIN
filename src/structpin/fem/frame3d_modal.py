"""تحلیل مودال خطی Frame3D: حل K φ = ω² M φ روی DOFهای آزاد.

قرارداد: همان DOF و محورهای محلی frame3d. شکل‌مودها جرم‌نرمال‌اند: φᵢᵀ M φᵢ = 1، و بردار
مودها در DOFهای مقید صفر است. فرکانس‌ها صعودی مرتب می‌شوند.

روش: M_ff = R Rᵀ (Cholesky جرم)؛ C = R⁻¹ K_ff R⁻ᵀ؛ مقادیر ویژهٔ متقارن C با Jacobi دورانی
(= ω²)؛ φ = R⁻ᵀ y. Cholesky سختی فقط برای تشخیص مکانیزم استفاده می‌شود.

محدودیت‌ها (مستند):
    - اعضای دارای End Release پشتیبانی نمی‌شوند (کاهش جرم با آزادسازی فرمول‌بندی جدا لازم دارد).
    - بار، حرارت و نیروی محوری (P-Delta) در تحلیل مودال اعمال نمی‌شوند؛ ماتریس سختی خطی است.
    - جرم فقط از ρ مصالح و هندسهٔ مقطع می‌آید؛ جرم‌های غیرسازه‌ای یا متمرکز گره‌ای پشتیبانی نمی‌شوند.
    - تحلیل طیفی و تاریخچه زمانی در این مرحله پیاده نشده‌اند؛ ModalResults برای توسعهٔ آن‌ها استفاده می‌شود.

خطاها: ModelError (آزادسازی، جرم صفر یا منفی)، SpaceMechanismError (سختی تکین یعنی ناپایداری
یا حرکت صلب)، و ارزیابی جرم تکین با پیام روشن.
"""

import math
from dataclasses import dataclass

from structpin.fem.frame3d import (
    DOF_PER_NODE,
    SpaceMechanismError,
    _restrained_dofs,
    assemble_space_frame_stiffness,
    release_index,
    solve_space_frame,
)
from structpin.fem.frame3d_element import element_stiffness_local
from structpin.fem.linalg import SingularSystemError, solve_dense
from structpin.fem.sparse_linalg import SparseCholesky, sparse_matvec
from structpin.fem.frame3d_element import consistent_mass_local, member_axes, transformation_12
from structpin.model.structural_model import ModelError


@dataclass(frozen=True)
class ModalResults:
    omega: tuple          # rad/s، صعودی
    frequencies_hz: tuple  # Hz
    periods: tuple        # s
    shapes: tuple         # هر مود: {node_id: (ux, uy, uz, rx, ry, rz)}، جرم‌نرمال


def _cholesky(A, model_name):
    n = len(A)
    Lm = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(i + 1):
            acc = A[i][j] - sum(Lm[i][k] * Lm[j][k] for k in range(j))
            if i == j:
                if not acc > 0.0:
                    raise SpaceMechanismError(
                        f"model '{model_name}' is unstable (modal): ماتریس سختی آزاد معین مثبت نیست؛ "
                        "سازه مکانیزم یا حرکت صلب دارد (قیود کافی نیست)",
                        model_name=model_name,
                    )
                Lm[i][i] = math.sqrt(acc)
            else:
                Lm[i][j] = acc / Lm[j][j]
    return Lm


def _cholesky_mass(M):
    n = len(M)
    Rm = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(i + 1):
            acc = M[i][j] - sum(Rm[i][k] * Rm[j][k] for k in range(j))
            if i == j:
                if not acc > 0.0:
                    raise ModelError("تحلیل مودال: ماتریس جرم آزاد معین مثبت نیست (جرم صفر یا منفی)")
                Rm[i][i] = math.sqrt(acc)
            else:
                Rm[i][j] = acc / Rm[j][j]
    return Rm


def _lower_inverse(Lm):
    n = len(Lm)
    inv = [[0.0] * n for _ in range(n)]
    for i in range(n):
        inv[i][i] = 1.0 / Lm[i][i]
        for j in range(i):
            s = sum(Lm[i][k] * inv[k][j] for k in range(j, i))
            inv[i][j] = -s / Lm[i][i]
    return inv


def _jacobi_eigh(A, tol=1e-14, max_sweeps=100):
    """مقادیر و بردارهای ویژهٔ ماتریس متقارن با Jacobi دورانی (بردارها ستونی در V)."""
    n = len(A)
    a = [row[:] for row in A]
    V = [[1.0 if i == j else 0.0 for j in range(n)] for i in range(n)]
    for _ in range(max_sweeps):
        off = sum(a[i][j] ** 2 for i in range(n) for j in range(i + 1, n))
        diag = sum(a[i][i] ** 2 for i in range(n)) or 1.0
        if off <= tol * tol * diag:
            break
        for p in range(n):
            for q in range(p + 1, n):
                if a[p][q] == 0.0:
                    continue
                phi = 0.5 * math.atan2(2.0 * a[p][q], a[q][q] - a[p][p])
                c, s = math.cos(phi), math.sin(phi)
                for k in range(n):  # کاهش ستون‌ها: a ← a J
                    akp, akq = a[k][p], a[k][q]
                    a[k][p] = c * akp - s * akq
                    a[k][q] = s * akp + c * akq
                    vkp, vkq = V[k][p], V[k][q]
                    V[k][p] = c * vkp - s * vkq
                    V[k][q] = s * vkp + c * vkq
                for k in range(n):  # کاهش سطرها: a ← Jᵀ a
                    apk, aqk = a[p][k], a[q][k]
                    a[p][k] = c * apk - s * aqk
                    a[q][k] = s * apk + c * aqk
    return [a[i][i] for i in range(n)], V


def release_mass_projection(k_local, released):
    """ماتریس تصویر ۱۲×۱۲ برای تقلیل جرم عضو با آزادسازی‌ها (تقلیل استاتیکی همسان سختی).

    u_all = P u_ret؛ ستون‌های DOFهای آزاد صفر‌اند، و سطرهای آزاد از −K_ii⁻¹K_ir پیروی می‌کنند.
    بنابراین Pᵀ M P در DOFهای آزاد صفر است و در بقیه با جرم کاهش‌یافته سازگار است.
    """
    rel = sorted(set(released))
    ret = [i for i in range(12) if i not in set(rel)]
    P = [[0.0] * 12 for _ in range(12)]
    for r in ret:
        P[r][r] = 1.0
    if not rel:
        return P
    Kii = [[k_local[i][j] for j in rel] for i in rel]
    try:
        cols = [solve_dense(Kii, [k_local[i][r] for i in rel]) for r in ret]
    except SingularSystemError as exc:
        raise ModelError(f"تقلیل جرم آزادسازی: ماتریس سختی DOFهای آزاد منفرد است ({exc})") from exc
    for a, i in enumerate(rel):
        for b, r in enumerate(ret):
            P[i][r] = -cols[b][a]
    return P


def _mat_mul(A, B):
    n = len(A)
    return [[sum(A[i][k] * B[k][j] for k in range(n)) for j in range(len(B[0]))] for i in range(n)]


def _transpose(A):
    return [list(row) for row in zip(*A)]


def assemble_mass_matrix(model, condense_releases=False, sparse=False):
    """ماتریس جرم سراسری کامل (ndof×ndof) با همان نگاشت DOF مدل؛ node_ids مرتب‌شده برمی‌گردد."""
    node_ids = sorted(model.nodes)
    pos = {nid: k for k, nid in enumerate(node_ids)}
    ndof = DOF_PER_NODE * len(node_ids)
    if sparse:
        M = [dict() for _ in range(ndof)]
    else:
        M = [[0.0] * ndof for _ in range(ndof)]
    releases_by_member = model.member_release_totals() if condense_releases else {}
    for mem in model.members.values():
        mat = model.materials[mem.material]
        sec = model.sections[mem.section]
        ni, nj = model.nodes[mem.node_i], model.nodes[mem.node_j]
        x, y, z, L = member_axes((ni.x, ni.y, ni.z), (nj.x, nj.y, nj.z), mem.ref_vector)
        Ml = consistent_mass_local(mat.rho, sec.A, sec.Iy, sec.Iz, L)
        T = transformation_12((x, y, z))
        if condense_releases:
            rel_idx = [release_index(end, name) for end, name in releases_by_member.get(mem.id, ())]
            if rel_idx:
                G = mat.E / (2.0 * (1.0 + mat.nu))
                k_loc = element_stiffness_local(mat.E, G, sec.A, sec.Iy, sec.Iz, sec.J, L)
                P = release_mass_projection(k_loc, rel_idx)
                Ml = _mat_mul(_transpose(P), _mat_mul(Ml, P))
        Mg = [[sum(T[k][a] * Ml[k][l] * T[l][b] for k in range(12) for l in range(12))
               for b in range(12)] for a in range(12)]
        dofs = ([DOF_PER_NODE * pos[mem.node_i] + k for k in range(6)]
                + [DOF_PER_NODE * pos[mem.node_j] + k for k in range(6)])
        for a, ga in enumerate(dofs):
            if sparse:
                row = M[ga]
                for b, gb in enumerate(dofs):
                    row[gb] = row.get(gb, 0.0) + Mg[a][b]
            else:
                for b, gb in enumerate(dofs):
                    M[ga][gb] += Mg[a][b]
    return M, node_ids


def solve_space_frame_modal(model, n_modes=None, allow_releases=False, solver="dense"):
    """حل مودال خطی: ModalResults با فرکانس‌های مرتب‌شده و شکل‌مودهای جرم‌نرمال.

    Raises:
        ModelError: آزادسازی، جرم صفر یا منفی، یا مدل نامعتبر.
        SpaceMechanismError: سختی آزاد معین مثبت نیست (مکانیزم یا قید ناکافی).
    """
    has_releases = any(rel for rel in model.member_release_totals().values())
    if has_releases and not allow_releases:
        raise ModelError("تحلیل مودال با End Release پشتیبانی نمی‌شود")
    if not any(m.rho > 0.0 for m in model.materials.values()):
        raise ModelError("تحلیل مودال: هیچ مصالحی چگالی مثبت (rho) ندارد؛ جرم صفر است")
    if n_modes is not None and (isinstance(n_modes, bool) or not isinstance(n_modes, int) or n_modes < 1):
        raise ValueError("n_modes باید عدد صحیح مثبت یا None باشد")
    if solver not in ("dense", "sparse"):
        raise ValueError(f"solver باید 'dense' یا 'sparse' باشد؛ مقدار داده‌شده: {solver!r}")
    if solver == "sparse":
        return _solve_modal_sparse(model, n_modes, has_releases)

    res = solve_space_frame(model, keep_tangent=True)
    Kff = res.tangent_free
    free = list(res.free_dofs)
    M_full, node_ids = assemble_mass_matrix(model, condense_releases=has_releases)

    # DOFهای غیرمقید و غیرآزاد (بی‌اتصال) نباید جرم داشته باشند: آن‌ها حرکت صلب با فرکانس صفر می‌دهند
    free_set = set(free)
    node_index = {nid: k for k, nid in enumerate(node_ids)}
    fixed_set = set()
    for r in model.restraints:
        base = DOF_PER_NODE * node_index[r.node]
        for k, flag in enumerate((r.ux, r.uy, r.uz, r.rx, r.ry, r.rz)):
            if flag:
                fixed_set.add(base + k)
    for d in range(len(M_full)):
        if d not in free_set and d not in fixed_set and M_full[d][d] > 0.0:
            pos_, comp = divmod(d, DOF_PER_NODE)
            raise ModelError(
                f"DOF مقیدنشده با جرم بدون سختی: گرهٔ {node_ids[pos_]} درجهٔ {comp}؛ "
                "این درجه به هیچ عضو سختی‌داری متصل نیست"
            )
    Mff = [[M_full[i][j] for j in free] for i in free]
    if any(not Mff[i][i] > 0.0 for i in range(len(free))):
        raise ModelError("تحلیل مودال: یک درجهٔ آزاد جرم صفر دارد؛ جرم مصالح یا مقطع کافی نیست")

    _cholesky(Kff, model.name)  # تشخیص مکانیزم: K آزاد باید معین مثبت باشد
    n = len(free)
    Rm = _cholesky_mass(Mff)           # M = R Rᵀ
    Rinv = _lower_inverse(Rm)          # R⁻¹
    # C = R⁻¹ K R⁻ᵀ؛ مقادیر ویژهٔ آن ω² است و φ = R⁻ᵀ y جرم‌نرمال (φᵀMφ = yᵀy = 1)
    C = [[sum(Rinv[i][k] * Kff[k][l] * Rinv[j][l] for k in range(n) for l in range(n))
          for j in range(n)] for i in range(n)]
    lam, Y = _jacobi_eigh(C)
    if any(not v > 0.0 for v in lam):
        raise ModelError("تحلیل مودال: مقدار ویژهٔ غیرمثبت یافت؛ ماتریس جرم یا سختی نامعتبر است")

    order = sorted(range(n), key=lambda i: lam[i])
    if n_modes is not None:
        order = order[:n_modes]

    shapes = []
    omegas = []
    for i in order:
        y = [Y[k][i] for k in range(n)]
        # φ = R⁻ᵀ y
        phi = [sum(Rinv[k][j] * y[k] for k in range(j, n)) for j in range(n)]
        full = [0.0] * len(M_full)
        for idx, d in enumerate(free):
            full[d] = phi[idx]
        mode = {}
        for pos_, nid in enumerate(node_ids):
            base = DOF_PER_NODE * pos_
            mode[nid] = tuple(full[base + k] for k in range(DOF_PER_NODE))
        shapes.append(mode)
        omegas.append(math.sqrt(lam[i]))

    freqs = tuple(w / (2.0 * math.pi) for w in omegas)
    return ModalResults(
        omega=tuple(omegas),
        frequencies_hz=freqs,
        periods=tuple(1.0 / f for f in freqs),
        shapes=tuple(shapes),
    )


# ---------------------------------------------------------------------------
# مسیر پراکندهٔ مودال (اختیاری): زیرفضای Rayleigh–Ritz با تجزیهٔ Cholesky پروفایلی K
# ---------------------------------------------------------------------------

SPARSE_MAX_ITER = 300
SPARSE_EIG_REL_TOL = 1e-11
SPARSE_RESIDUAL_REL_TOL = 1e-7        # آستانهٔ تأیید نهایی (دفاعی)
SPARSE_CONVERGED_RESIDUAL = 1e-10     # آستانهٔ همگرایی تکرار: باقی‌مانده نسبی بردارهای Ritz


def _det_vectors(count, n):
    """بردارهای شروع دترمینیستیک (LCG) برای زیرفضا."""
    state = 12345
    vecs = []
    for _ in range(count):
        v = []
        for _ in range(n):
            state = (1103515245 * state + 12345) % (2 ** 31)
            v.append(state / 2 ** 31 - 0.5)
        vecs.append(v)
    return vecs


def _solve_modal_sparse(model, n_modes, has_releases):
    """مقادیر ویژهٔ K φ = ω² M φ با زیرفضای Rayleigh–Ritz (تکرار زیرفضایی) و K پراکنده.

    روش: تکرار زیرفضایی با حل K z = M x توسط Cholesky پروفایلی، و در هر تکرار Rayleigh–Ritz
    روی زیرفضای p = min(n, max(2m+8, m+4)) بعدی. همگرایی روی m مقدار ویژهٔ اول با نسبت نسبی
    SPARSE_EIG_REL_TOL؛ نتیجه با باقی‌مانده K φ − ω² M φ و تعامد جرمی تأیید می‌شود. در عدم همگرایی
    یا باقی‌مانده بزرگ، خطا گزارش می‌شود (تقریب پذیرفته نمی‌شود).

    شکل مودها جرم‌نرمال (φᵀMφ = 1)؛ علامت هر مود به‌گونه‌ای انتخاب می‌شود که بزرگ‌ترین
    مؤلفهٔ (قدرمطلق) مثبت باشد. مسیر متراکم علامت را تغییر نمی‌دهد؛ مقایسه‌ها باید علامت‑مستقل باشند.
    """
    if n_modes is None:
        raise ValueError("solver='sparse' نیاز به n_modes عددی دارد؛ مودهای کامل فقط با مسیر متراکم")

    node_ids, K, F_elem, _cache, _ax = assemble_space_frame_stiffness(model, sparse=True)
    ndof = DOF_PER_NODE * len(node_ids)
    pos = {nid: k for k, nid in enumerate(node_ids)}

    def gdofs(nid):
        base = DOF_PER_NODE * pos[nid]
        return [base + k for k in range(DOF_PER_NODE)]

    F = [0.0] * ndof
    for ld in model.nodal_loads:
        g = gdofs(ld.node)
        for k, value in enumerate((ld.fx, ld.fy, ld.fz, ld.mx, ld.my, ld.mz)):
            F[g[k]] += value
    F = [a + b for a, b in zip(F, F_elem)]
    restrained = _restrained_dofs(model, gdofs)
    # همان قاعدهٔ DOF بی‌اتصال و بدون بار که در solve_space_frame به‌کار می‌رود
    inactive = {
        d for d in range(ndof)
        if d not in restrained and F[d] == 0.0 and all(v == 0.0 for v in K[d].values())
    }
    free = [d for d in range(ndof) if d not in restrained and d not in inactive]
    free_set = set(free)
    if not free:
        raise ModelError("تحلیل مودال: هیچ درجهٔ آزادی فعالی وجود ندارد")
    M_rows, node_ids_m = assemble_mass_matrix(model, condense_releases=has_releases, sparse=True)

    for d in range(ndof):
        if d not in free_set and d not in restrained and M_rows[d].get(d, 0.0) > 0.0:
            pos_, comp = divmod(d, DOF_PER_NODE)
            raise ModelError(
                f"DOF مقیدنشده با جرم بدون سختی: گرهٔ {node_ids[pos_]} درجهٔ {comp}؛ "
                "این درجه به هیچ عضو سختی‌داری متصل نیست"
            )
    pos_free = {d: k for k, d in enumerate(free)}
    K_rows = [{pos_free[j]: v for j, v in K[i].items() if j in pos_free} for i in free]
    M_rows_f = [{pos_free[j]: v for j, v in M_rows[i].items() if j in pos_free} for i in free]
    n = len(free)
    if any(M_rows_f[i].get(i, 0.0) <= 0.0 for i in range(n)):
        raise ModelError("تحلیل مودال: یک درجهٔ آزاد جرم صفر دارد؛ جرم مصالح یا مقطع کافی نیست")

    try:
        factor = SparseCholesky(K_rows)
    except SingularSystemError as exc:
        raise SpaceMechanismError(
            f"model '{model.name}' is unstable (modal, sparse): سختی آزاد معین مثبت نیست؛ "
            f"سازه مکانیزم یا حرکت صلب دارد. جزئیات: {exc}",
            model_name=model.name,
        ) from exc

    m = min(n_modes, n)
    p = min(n, max(2 * m + 8, m + 4))
    X = _det_vectors(p, n)
    lam_prev = None
    lam = phi = None
    for _it in range(SPARSE_MAX_ITER):
        Z = [factor.solve(sparse_matvec(M_rows_f, x)) for x in X]
        KZ = [sparse_matvec(K_rows, z) for z in Z]
        MZ = [sparse_matvec(M_rows_f, z) for z in Z]
        Ks = [[sum(a * b for a, b in zip(Z[i], KZ[j])) for j in range(p)] for i in range(p)]
        Ms = [[sum(a * b for a, b in zip(Z[i], MZ[j])) for j in range(p)] for i in range(p)]
        Rm = _cholesky_mass(Ms)
        Rinv = _lower_inverse(Rm)
        Csm = [[sum(Rinv[i][k] * Ks[k][l] * Rinv[j][l] for k in range(p) for l in range(p))
                for j in range(p)] for i in range(p)]
        lam_all, V = _jacobi_eigh(Csm)
        order = sorted(range(p), key=lambda i: lam_all[i])
        lam = [lam_all[i] for i in order]
        if any(not v > 0.0 for v in lam[:m]):
            raise ModelError("تحلیل مودال: مقدار ویژهٔ غیرمثبت یافت؛ ماتریس جرم یا سختی نامعتبر است")
        # بردارهای Ritz: φ_i = Z · (R⁻ᵀ v_i)
        X = []
        for i in order:
            y = [V[k][i] for k in range(p)]
            c = [sum(Rinv[k][j] * y[k] for k in range(j, p)) for j in range(p)]
            X.append([sum(c[j] * Z[j][r] for j in range(p)) for r in range(n)])
        eig_ok = lam_prev is not None and all(abs(lam[k] - lam_prev[k]) <= SPARSE_EIG_REL_TOL * lam[k]
                                              for k in range(m))
        if eig_ok:
            # همگرایی همزمان مقدار و بردار: باقی‌مانده K φ − λ M φ برای m مود اول
            KX = [sparse_matvec(K_rows, x) for x in X[:m]]
            MX = [sparse_matvec(M_rows_f, x) for x in X[:m]]
            worst = 0.0
            for k in range(m):
                r_k = max(abs(KX[k][r] - lam[k] * MX[k][r]) for r in range(n))
                sc_k = max(max(abs(a) for a in KX[k]), lam[k] * max(abs(a) for a in MX[k]), 1e-300)
                worst = max(worst, r_k / sc_k)
            if worst <= SPARSE_CONVERGED_RESIDUAL:
                phi = X
                break
        lam_prev = lam
    else:
        raise ModelError(
            f"تحلیل مودال پراکنده همگرا نشد ({SPARSE_MAX_ITER} تکرار)؛ نتیجه پذیرفته نیست"
        )

    shapes = []
    omegas = []
    for k in range(m):
        v = phi[k]
        big = max(range(n), key=lambda r: abs(v[r]))
        sign = 1.0 if v[big] >= 0.0 else -1.0
        v = [sign * a for a in v]
        # باقی‌مانده و تعامد جرمی
        Kv = sparse_matvec(K_rows, v)
        Mv = sparse_matvec(M_rows_f, v)
        resid = max(abs(Kv[r] - lam[k] * Mv[r]) for r in range(n))
        scale_r = max(max(abs(a) for a in Kv), lam[k] * max(abs(a) for a in Mv), 1e-300)
        if resid > SPARSE_RESIDUAL_REL_TOL * scale_r:
            raise ModelError("تحلیل مودال پراکنده: باقی‌مانده K φ − ω² M φ بزرگ است؛ نتیجه پذیرفته نیست")
        mass_norm = sum(a * b for a, b in zip(v, Mv))
        if abs(mass_norm - 1.0) > 1e-8:
            raise ModelError("تحلیل مودال پراکنده: نرمال‌سازی جرمی ناموفق است")
        full = [0.0] * ndof
        for idx, d in enumerate(free):
            full[d] = v[idx]
        mode = {}
        for pos_, nid in enumerate(node_ids):
            base = DOF_PER_NODE * pos_
            mode[nid] = tuple(full[base + c] for c in range(DOF_PER_NODE))
        shapes.append(mode)
        omegas.append(math.sqrt(lam[k]))

    freqs = tuple(w / (2.0 * math.pi) for w in omegas)
    return ModalResults(
        omega=tuple(omegas),
        frequencies_hz=freqs,
        periods=tuple(1.0 / f for f in freqs),
        shapes=tuple(shapes),
    )

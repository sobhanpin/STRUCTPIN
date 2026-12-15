"""تحلیل طیف پاسخ لرزه‌ای خطی Frame3D (روش مودال، ترکیب SRSS و CQC).

واحدها (SI، ثابت): طول m، جرم kg، نیرو N، زمان s، شتاب طیفی m/s².
    ورودی طیف: دوره‌های T (s) و شتاب طیفی Sa(T) (m/s²). Sa با درون‌یابی خطی بین نقاط به‌دست می‌آید.
    T خارج از بازهٔ طیف خطا می‌دهد (برون‌یابی انجام نمی‌شود).

روش:
    1. مودها و فرکانس‌ها از solve_space_frame_modal (جرم‌نرمال: φᵀMφ = 1).
    2. ضریب مشارکت هر مود در جهت d: Γⱼd = φⱼᵀ M r_d؛ r_d بردار تک‌واحد در DOFهای انتقالی جهت d.
       جرم مؤثر m_eff = Γ²؛ نسبت مشارکت جرمی = Σ m_eff / (r_dᵀ M r_d).
    3. برای هر مود بار اینرسی معادل F = Γ·Sa(T)·Mφ (در شش مؤلفهٔ هر گره) به حل‌گر استاتیکی
       داده می‌شود. چون Kφ = ω²Mφ، پاسخ استاتیکی همان پاسخ مودال Γ·Sa/ω²·φ است؛ واکنش‌ها و
       نیروهای انتهایی از همان حل‌گر (با قرارداد موجود) به‌دست می‌آیند.
    4. ترکیب مودها روی مقادیر علامت‌دار:
        SRSS: r = √(Σ rⱼ²)
        CQC:  r = √(Σᵢ Σⱼ ρᵢⱼ rᵢ rⱼ)،  ρᵢⱼ = 8ξ²(1+β)β^{3/2} / [(1−β²)² + 4ξ²β(1+β)²]،  β = ωⱼ/ωᵢ (ξ یکسان برای همه‌ی مودها).
    5. خروجی: مقادیر ترکیب‌شدهٔ مطلق (پوش) جابه‌جایی، واکنش و نیروی انتهایی هر عضو در هر جهت؛ و ترکیب
       SRSS از سه جهت (گزینه‌ای برای جمع پوش‌ها، نه ترکیب رسمی آیین‌نامه‌ای).

فرض‌ها و محدودیت‌ها (مستند):
    - خطی و کوچک‌تغییرشکل؛ مصالح و هندسه خطی.
    - ساختار میرایی با نسبت میرایی یکسان ξ برای همهٔ مودها (ضرایب CQC بر همین فرض‌اند).
    - طیف فقط شتاب پایه‌ی یکنواخت در یک جهت است؛ مقیاس هر جهت با پارامتر scale_<dir> داده می‌شود.
    - ترکیب جهت‌ها (100/30 یا SRSS) و ضرایب آیین‌نامه‌ای در این ماژول تعریف نشده‌اند؛ کد هیچ بند آیین‌نامه‌ای ندارد.
    - ضرایب مشارکت جرمی و تعداد مود: اگر مجموع نسبت مشارکت از حد داده‌شده کمتر باشد هشدار داده می‌شود؛
      آستانه یک پارامتر است، نه ادعای آیین‌نامه‌ای.
    - نیروی انتهایی و واکنش‌ها علامت‌دار در هر مود محاسبه و سپس مطلق ترکیب می‌شوند؛ علامت ترکیب‌شده وجود ندارد.
    - تحلیل تاریخچه زمانی و طیف‌های چندجهته‌ی همزمان پیاده نشده‌اند.
    - End Release و نیروی محوری P-Delta در تحلیل مودال اعمال نمی‌شوند (از مودال به ارث می‌رسد).
    - ترکیب‌های آیین‌نامه‌ای (100/30، 100/40/40) و هرگونه ضریب کد پیاده نشده است.
    - بار اینرسی مودی F = Γ·Sa·Mφ یک‌بار اعمال می‌شود؛ تقسیم اضافی بر ω² خطاست و تست‌های
      tests/test_frame3d_spectrum.py (از جمله OmegaSquaredMutationTest) آن را تشخیص می‌دهند.
    - اعتبارسنجی عددی فقط روی طرهٔ یکنواخت (جواب تحلیلی مود اول) و SDOF انجام شده است؛
      قاب‌های چندطبقه و سازه‌های نامنظم در تست‌ها بررسی نشده‌اند.
"""

import math
from dataclasses import dataclass, field

from structpin.fem.frame3d import DOF_PER_NODE, solve_space_frame
from structpin.fem.frame3d_modal import assemble_mass_matrix, solve_space_frame_modal
from structpin.fem.sparse_linalg import sparse_matvec
from structpin.model.space_model import SpaceModel

DIRECTIONS = {"X": 0, "Y": 1, "Z": 2}


@dataclass(frozen=True)
class ResponseSpectrum:
    """طیف پاسخ: دوره‌ها T (s) و شتاب طیفی Sa (m/s²)، صعودی در T."""
    periods: tuple
    accelerations: tuple

    def __post_init__(self):
        p, a = tuple(map(float, self.periods)), tuple(map(float, self.accelerations))
        if len(p) != len(a) or len(p) < 2:
            raise ValueError("طیف باید حداقل دو نقطه و تعداد برابر T و Sa داشته باشد")
        if any(not math.isfinite(v) for v in p + a):
            raise ValueError("مقادیر طیف باید متناهی باشند")
        if any(v <= 0.0 for v in p):
            raise ValueError("دوره‌های طیف باید مثبت باشند")
        if any(v < 0.0 for v in a):
            raise ValueError("شتاب طیفی نمی‌تواند منفی باشد")
        if any(p[i + 1] <= p[i] for i in range(len(p) - 1)):
            raise ValueError("دوره‌های طیف باید اکیداً صعودی باشند")
        object.__setattr__(self, "periods", p)
        object.__setattr__(self, "accelerations", a)

    def sa(self, T):
        """Sa(T) با درون‌یابی خطی؛ خارج از بازه خطا می‌دهد."""
        if not (math.isfinite(T) and self.periods[0] <= T <= self.periods[-1]):
            raise ValueError(
                f"دورهٔ مود T={T:.6g} s خارج از بازهٔ طیف [{self.periods[0]:g}, {self.periods[-1]:g}] s است"
            )
        for i in range(len(self.periods) - 1):
            t0, t1 = self.periods[i], self.periods[i + 1]
            if t0 <= T <= t1:
                w = (T - t0) / (t1 - t0)
                return self.accelerations[i] * (1.0 - w) + self.accelerations[i + 1] * w
        return self.accelerations[-1]


def cqc_coefficient(omega_i, omega_j, xi):
    """ضریب همبستگی CQC برای دو مود با فرکانس‌های زاویه‌ای و میرایی یکسان ξ."""
    beta = omega_j / omega_i
    num = 8.0 * xi * xi * (1.0 + beta) * beta ** 1.5
    den = (1.0 - beta * beta) ** 2 + 4.0 * xi * xi * beta * (1.0 + beta) ** 2
    return num / den


def modal_combine(values, omegas, xi, method):
    """ترکیب مقادیر علامت‌دار مودی؛ خروجی مقدار مطلق (ریشهٔ مربع)."""
    if method not in ("SRSS", "CQC"):
        raise ValueError(f"روش ترکیب ناشناخته: {method!r} (مجاز: SRSS، CQC)")
    n = len(values)
    if method == "SRSS":
        return math.sqrt(sum(v * v for v in values))
    total = 0.0
    for i in range(n):
        total += values[i] * values[i]
        for j in range(n):
            if i != j:
                total += cqc_coefficient(omegas[i], omegas[j], xi) * values[i] * values[j]
    return math.sqrt(max(total, 0.0))


@dataclass(frozen=True)
class DirectionSpectrumResult:
    direction: str
    omega: tuple
    periods: tuple
    spectral_accel: tuple
    participation: tuple       # Γⱼ
    effective_mass: tuple      # Γⱼ² (با φᵀMφ = 1)
    total_mass: float
    mass_ratio: float          # Σ m_eff / m_total
    displacements: dict        # nid -> 6-tuple، مقدار مطلق ترکیب‌شده
    reactions: dict            # nid -> 6-tuple، مقدار مطلق ترکیب‌شده
    member_end_actions: dict   # mid -> (q_i, q_j)، مقدار مطلق ترکیب‌شده
    warnings: tuple = ()


@dataclass(frozen=True)
class SpectrumResult:
    directions: dict           # 'X'/'Y'/'Z' -> DirectionSpectrumResult
    combined_srss: dict        # جمع SRSS سه جهت (گزینه‌ای؛ نه ترکیب آیین‌نامه‌ای)
    method: str
    damping: float


def _static_model(model, nodal_loads):
    """مدل استاتیکی هم‌هندسه با همان مصالح، مقاطع، قیود و بار گرهی داده‌شده."""
    m = SpaceModel(f"{model.name}:spectrum")
    m.materials = dict(model.materials)
    m.sections = dict(model.sections)
    m.nodes = dict(model.nodes)
    m.members = dict(model.members)
    m.restraints = list(model.restraints)
    m.member_releases = list(model.member_releases)  # آزادسازی‌ها باید در مدل استاتیکی مودها بمانند
    for nid, comps in nodal_loads.items():
        m.add_nodal_load(nid, *comps)
    return m


def solve_space_frame_spectrum(model, spectrum, directions=("X", "Y", "Z"), n_modes=None,
                               damping=0.05, method="CQC", min_mass_participation=0.9,
                               scales=None, allow_releases=False, solver="dense"):
    """تحلیل طیف پاسخ Frame3D. Returns SpectrumResult.

    solver: "dense" (پیش‌فرض، مسیر قبلی بدون تغییر) یا "sparse" (مودال و حل استاتیکی پراکنده؛
    جرم پراکنده؛ نیاز به n_modes عددی). ترکیب مودها، جرم مؤثر و قرارداد علامت در هر دو مسیر یکسان است.
    """
    if solver not in ("dense", "sparse"):
        raise ValueError(f"solver باید 'dense' یا 'sparse' باشد؛ مقدار داده‌شده: {solver!r}")
    if not isinstance(spectrum, ResponseSpectrum):
        raise ValueError("spectrum باید از نوع ResponseSpectrum باشد")
    if not (math.isfinite(damping) and 0.0 <= damping < 1.0):
        raise ValueError("نسبت میرایی باید در بازهٔ [0, 1) باشد")
    if method not in ("SRSS", "CQC"):
        raise ValueError(f"روش ترکیب ناشناخته: {method!r}")
    if not (math.isfinite(min_mass_participation) and 0.0 < min_mass_participation <= 1.0):
        raise ValueError("حد مشارکت جرمی باید در (0, 1] باشد")
    dirs = list(directions)
    for d in dirs:
        if d not in DIRECTIONS:
            raise ValueError(f"جهت نامعتبر {d!r}؛ مجاز: X، Y، Z")
    scales = dict(scales or {})
    for d in dirs:
        scales.setdefault(d, 1.0)
        if not math.isfinite(scales[d]):
            raise ValueError(f"مقیاس جهت {d} باید متناهی باشد")

    modal = solve_space_frame_modal(model, n_modes=n_modes, allow_releases=allow_releases, solver=solver)
    # جرم باید با همان تقلیل آزادسازی‌ها باشد که مودها با آن جرم‌نرمال شده‌اند
    use_sparse = solver == "sparse"
    if use_sparse:
        M, node_ids = assemble_mass_matrix(model, condense_releases=allow_releases, sparse=True)
        ndof = len(M)
    else:
        M, node_ids = assemble_mass_matrix(model, condense_releases=allow_releases)
        ndof = len(M)
    phis = []
    for shape in modal.shapes:
        vec = [0.0] * ndof
        for k, nid in enumerate(node_ids):
            for c in range(DOF_PER_NODE):
                vec[DOF_PER_NODE * k + c] = shape[nid][c]
        phis.append(vec)
    if use_sparse:
        Mphi = [sparse_matvec(M, phi) for phi in phis]
    else:
        Mphi = [[sum(M[a][b] * phi[b] for b in range(ndof)) for a in range(ndof)] for phi in phis]
    omegas = modal.omega
    periods = modal.periods
    spec_acc = tuple(spectrum.sa(T) * 1.0 for T in periods)

    results = {}
    for d in dirs:
        c = DIRECTIONS[d]
        r = [0.0] * ndof
        for k in range(len(node_ids)):
            r[DOF_PER_NODE * k + c] = 1.0
        if use_sparse:
            Mr = sparse_matvec(M, r)
            total_mass = sum(r[a] * Mr[a] for a in range(ndof))
            gammas = [sum(phis[j][a] * Mr[a] for a in range(ndof)) for j in range(len(phis))]
        else:
            total_mass = sum(r[a] * M[a][b] * r[b] for a in range(ndof) for b in range(ndof))
            gammas = [sum(phis[j][a] * M[a][b] * r[b] for a in range(ndof) for b in range(ndof))
                      for j in range(len(phis))]
        m_eff = [g * g for g in gammas]
        ratio = sum(m_eff) / total_mass
        warnings = []
        if ratio < min_mass_participation:
            warnings.append(
                f"جهت {d}: مجموع مشارکت جرمی {ratio:.4f} کمتر از حد {min_mass_participation:.4f} است؛ "
                "تعداد مودها را افزایش دهید"
            )

        disp_by_mode, react_by_mode, end_by_mode = [], [], []
        for j in range(len(phis)):
            scale = scales[d] * spec_acc[j]
            loads = {}
            for k, nid in enumerate(node_ids):
                comps = tuple(gammas[j] * scale * Mphi[j][DOF_PER_NODE * k + q] for q in range(DOF_PER_NODE))
                if any(v != 0.0 for v in comps):
                    loads[nid] = comps
            sres = solve_space_frame(_static_model(model, loads), solver=solver)
            disp_by_mode.append(sres.displacements)
            react_by_mode.append(sres.reactions)
            end_by_mode.append(sres.member_end_actions)

        def combine_nodal(by_mode, key_nodes):
            out = {}
            for nid in key_nodes:
                comps = []
                for q in range(DOF_PER_NODE):
                    vals = [by_mode[j][nid][q] for j in range(len(by_mode))]
                    comps.append(modal_combine(vals, omegas, damping, method))
                out[nid] = tuple(comps)
            return out

        disp = combine_nodal(disp_by_mode, node_ids)
        reac = combine_nodal(react_by_mode, node_ids)
        end_out = {}
        for mid in model.members:
            qi = tuple(modal_combine([end_by_mode[j][mid][0][q] for j in range(len(end_by_mode))],
                                     omegas, damping, method) for q in range(DOF_PER_NODE))
            qj = tuple(modal_combine([end_by_mode[j][mid][1][q] for j in range(len(end_by_mode))],
                                     omegas, damping, method) for q in range(DOF_PER_NODE))
            end_out[mid] = (qi, qj)

        results[d] = DirectionSpectrumResult(
            direction=d,
            omega=tuple(omegas),
            periods=tuple(periods),
            spectral_accel=spec_acc,
            participation=tuple(gammas),
            effective_mass=tuple(m_eff),
            total_mass=total_mass,
            mass_ratio=ratio,
            displacements=disp,
            reactions=reac,
            member_end_actions=end_out,
            warnings=tuple(warnings),
        )

    combined = {}
    if dirs:
        for key in ("displacements", "reactions"):
            combined[key] = {
                nid: tuple(math.sqrt(sum(getattr(results[d], key)[nid][q] ** 2 for d in dirs))
                           for q in range(DOF_PER_NODE))
                for nid in node_ids
            }
    return SpectrumResult(results, combined, method, damping)

"""مدل داده‌ای گزارش مهندسی (بدون رندر).

قواعد:
- نتیجهٔ عددی فقط برای نتیجه‌های verified و جاری (fingerprint = analysis_digest) است.
- stale، failed و missing هیچ عدد جابه‌جایی، واکنش، نیرو یا نمودار ندارند؛ فقط وضعیت و علت.
- کنترل‌های طراحی فولاد که ظرفیت رسمی ندارند NOT_VERIFIABLE با دلیل صریح‌اند؛ هیچ PASS/FAIL ساخته نمی‌شود.
- هیچ ضریب آیین‌نامه‌ای، ضریب مقاومت، یا مقدار مرجع رسمی در این مدل نیست.
"""

import math
from dataclasses import dataclass, field

from structpin.canonical_json import sha256_text, strict_json
from structpin.services.member_diagrams import PLANE_INFO, governing, plane_series
from structpin.services.member_envelope import member_envelope
from structpin.services.result_view import CONVENTIONS, result_view
from structpin.services.space_project import RESTRAINT_FIELDS, UNITS
from structpin.unit_names import FORCE, MOMENT
from structpin.services.steel_design import design_member
from structpin.units import REGISTRY

REPORT_SCHEMA = "structpin.engineering_report/1"
SOLVER_INFO = (
    "موتور: Frame3D، تحلیل خطی ایستا (solve_space_frame)، حل‌گر متراکم پیش‌فرض، "
    "بدون اثر مرتبهٔ دوم، بدون رهایی عضو، بدون بار حرارتی"
)
SIGN_CONVENTIONS = (
    "دستگاه سراسری: X و Y افقی، Z قائم به بالا، راست‌گرد. تغییرمکان مثبت در جهت محور مثبت است.",
    "نیروی محوری N: کشش مثبت. برش V = Vy (صفحهٔ xy) یا Vz (صفحهٔ xz) با علامت موتور تحلیل.",
    "لنگر خمشی M: کشش پایین (sagging) مثبت؛ در صفحهٔ xy برابر +Mz و در صفحهٔ xz برابر −My است.",
    "نیروهای انتهایی عضو در دستگاه محلی عضو گزارش می‌شوند؛ محور محلی x از گره i به گره j است.",
)
LIMITATIONS = (
    "تحلیل خطی ایستا است؛ اثر مرتبهٔ دوم، رفتار غیرخطی و اثرات دینامیکی در نظر گرفته نشده‌اند.",
    "ابعاد و خواص مقطع و مصالح داده‌های ورودی کاربرند؛ هیچ داده‌ای از کاتالوگ یا منبع رسمی به کار نرفته است.",
    "هیچ کنترل آیین‌نامه‌ای انجام نشده است. ظرفیت‌های طراحی فولاد در منبع رسمی و Verified پین نشده‌اند.",
    "پوشش نیاز از نیروهای تحلیل و ترکیب‌های عددی کاربر ساخته شده است؛ ترکیب بار آیین‌نامه‌ای وجود ندارد.",
    "نتیجه‌ها فقط برای مدل و ورودی‌های ثبت‌شده در این گزارش معتبرند؛ هر تغییر مدل نتیجه‌ها را قدیمی می‌کند.",
)


@dataclass(frozen=True)
class ResultRecord:
    name: str
    kind: str
    status: str
    reason: str
    displacements: tuple = ()     # ((node, (ux..rz)), ...) فقط verified
    reactions: tuple = ()         # فقط تکیه‌گاه‌ها، فقط verified
    end_actions: tuple = ()       # ((member, qi(6), qj(6)), ...) فقط verified (سازگاری با نسخه‌های قبلی)
    member_ends: tuple = ()       # ((member, end 'I'|'J', node, local(6), global(6)), ...) از result_view
    warnings: tuple = ()
    max_displacement: object = None   # (مقدار، گره، مؤلفه) فقط verified


@dataclass(frozen=True)
class DiagramRecord:
    member: str
    result: str
    plane: str
    label: str
    stations: tuple               # ((x, side, V, M), ...)
    governing: dict


@dataclass(frozen=True)
class EnvelopeRecord:
    member: str
    complete: bool
    reason: str
    rows: tuple                   # ((label, value, unit, case, x, side), ...)


@dataclass(frozen=True)
class SteelRecord:
    member: str
    record: object                # dict یا None
    record_issues: tuple
    verdict: str
    complete: bool
    reasons: tuple
    rows: tuple                   # (title, demand, demand_unit, case, capacity, status, reason)
    traces: tuple = ()            # ردیابی هر ردیف (dict یا None)
    slenderness: object = None    # ابعاد هندسی مشتق‌شده؛ حد NOT_VERIFIABLE
    provision_note: str = ""      # علت خلأ مدرک رسمی (از رجیستری یا نبود پین)


@dataclass
class ReportModel:
    title: str
    project_name: str
    digest: str
    analysis_digest: str
    units: dict
    unit_registry_sha256: str
    generated_at: object
    solver: str
    sign_conventions: tuple
    limitations: tuple
    summary: dict
    validation: tuple             # ((severity, code, message), ...)
    materials: tuple
    sections: tuple
    nodes: tuple
    members: tuple                # (id, i, j, length, material, section)
    supports: tuple               # (node, (flags...))
    grids: dict
    levels: dict
    cases: tuple                  # (name, nodal_count, udl_count, point_count)
    combinations: tuple           # (name, ((case, factor), ...))
    results: tuple                # ResultRecord
    diagrams: tuple               # DiagramRecord
    envelopes: tuple              # EnvelopeRecord
    steel: tuple                  # SteelRecord
    freshness: tuple              # (name, status, provenance-text)
    warnings: tuple = field(default_factory=tuple)


def _result_record(project, name):
    status = project.result_status(name)
    kind = project.results[name]["kind"] if name in project.results else (
        "combination" if name in project.combinations else "case")
    if status == "missing":
        return ResultRecord(name, kind, status, "تحلیل انجام نشده است؛ هیچ عددی گزارش نمی‌شود")
    if status == "stale":
        return ResultRecord(name, kind, status,
                            "نتیجه قدیمی است: ورودی‌های تحلیل پس از تحلیل تغییر کرده‌اند؛ هیچ عددی گزارش نمی‌شود")
    if status == "failed":
        return ResultRecord(name, kind, status,
                            f"تحلیل ناموفق بوده است؛ علت موتور: {project.results[name]['failed']}")
    res = project.verified_result(name)
    # همان سرویس نمای نتیجه که رابط گرافیکی استفاده می‌کند؛ محاسبهٔ دوم وجود ندارد
    view = result_view(project, name)
    disp = tuple((n, tuple(v)) for n, v in sorted(res["displacements"].items()))
    reac = tuple((row[0], tuple(row[1:])) for row in view["reactions"])
    member_ends = tuple((e["member"], e["end"], e["node"], e["local"], e["global"]) for e in view["member_ends"])
    ends = tuple((m, tuple(a[0]), tuple(a[1])) for m, a in sorted(res["member_end_actions"].items()))
    best = None
    for node, vals in disp:
        for k, comp in enumerate(RESTRAINT_FIELDS):
            candidate = (abs(vals[k]), node, comp, vals[k])
            if best is None or candidate[0] > best[0]:
                best = candidate
    max_disp = None if best is None else (best[3], best[1], best[2])
    return ResultRecord(name, kind, status, "معتبر و جاری (fingerprint با ورودی‌های فعلی برابر است)",
                        displacements=disp, reactions=reac, end_actions=ends, member_ends=member_ends,
                        warnings=tuple(res["warnings"]), max_displacement=max_disp)


def _diagrams(project, verified_names, n_points=24):
    out = []
    for name in verified_names:
        for mid in project.members:
            d = project.member_diagram(name, mid, n_points=n_points)
            for plane in PLANE_INFO:
                series = plane_series(d["stations"], plane)
                gv = governing(series)
                out.append(DiagramRecord(
                    member=mid, result=name, plane=plane, label=PLANE_INFO[plane]["label"],
                    stations=tuple((r[0], r[1], r[2], r[3]) for r in series), governing=gv))
    return tuple(out)


ZERO_FORCE_TOL = 1e-6   # N و N·m: کمتر از این، صفر عددی است (نویز حل‌گر) و حالت حاکم ندارد


def _envelope(project, mid):
    env = member_envelope(project, mid)
    if not env.complete:
        pairs = "، ".join(f"{n} ({s})" for n, s in env.not_verified) or "نتیجه‌ای تحلیل نشده"
        return EnvelopeRecord(mid, False, f"پوشش نیاز ساخته نشد؛ نتیجه‌های غیرمعتبر: {pairs}", ())
    labels = (
        ("N_max", "N (کشش بیشینه)", FORCE),
        ("N_min", "N (فشار بیشینه؛ مقدار جبری)", FORCE),
        ("Vy_max_abs", "|V| صفحهٔ xy", FORCE),
        ("Vz_max_abs", "|V| صفحهٔ xz", FORCE),
        ("M_xy_max_abs", "|M| صفحهٔ xy", MOMENT),
        ("M_xz_max_abs", "|M| صفحهٔ xz", MOMENT),
    )
    rows = []
    for key, label, unit in labels:
        e = env.values.get(key)
        if e is None or abs(e["value"]) <= ZERO_FORCE_TOL:
            # مقدار صفر حالت حاکم ندارد؛ برچسب بار ساختگی نمایش داده نمی‌شود
            rows.append((label, 0.0 if e is not None else None, unit, None, None, None))
            continue
        rows.append((label, e["value"], unit, e["case"], e["x"], e["side"]))
    return EnvelopeRecord(mid, True, "پوشش از همهٔ نتیجه‌های verified و جاری", tuple(rows))


def _steel(project, mid):
    rep = design_member(project, mid)
    rows = tuple((r.title, r.demand, r.demand_unit, r.demand_case, r.capacity, r.status, r.reason)
                 for r in rep.rows)
    issues = tuple(f"{i.severity}: {i.message}" for i in rep.record_issues)
    traces = tuple(r.trace for r in rep.rows)
    note = next((r.reason for r in rep.rows if r.capacity is None), "")
    return SteelRecord(mid, rep.record, issues, rep.verdict, rep.complete, rep.reasons, rows,
                       traces=traces, slenderness=rep.slenderness, provision_note=note)


def build_report(project, *, generated_at=None, include_diagrams=True):
    """مدل گزارش برای یک پروژه. نتیجه‌های غیرجاری فقط وضعیت‌شان را دارند."""
    names = project.targets()
    results = tuple(_result_record(project, n) for n in names)
    verified = [r.name for r in results if r.status == "verified"]
    issues = project.validate()
    materials = tuple((n, m["E"], m["nu"], m["alpha"], m["rho"]) for n, m in sorted(project.materials.items()))
    sections = tuple((n, s["A"], s["Iy"], s["Iz"], s["J"]) for n, s in sorted(project.sections.items()))
    nodes = tuple((n, *xyz) for n, xyz in sorted(project.nodes.items()))
    members = []
    for mid, d in sorted(project.members.items()):
        members.append((mid, d["i"], d["j"], project.member_length(mid), d["material"] or "—", d["section"] or "—"))
    supports = tuple((n, tuple(bool(b) for b in f)) for n, f in sorted(project.restraints.items()))
    cases = []
    for cname, data in sorted(project.cases.items()):
        cases.append((cname, len(data["nodal"]), len(data["udl"]), len(data["points"])))
    combos = tuple((c, tuple(tuple(f) for f in fs)) for c, fs in sorted(project.combinations.items()))
    diagrams = _diagrams(project, verified) if (include_diagrams and verified) else ()
    envelopes = tuple(_envelope(project, m) for m in sorted(project.members)) if project.members else ()
    steel = tuple(_steel(project, m) for m in sorted(project.members)) if project.members else ()
    freshness = []
    for r in results:
        if r.status == "verified":
            prov = f"fingerprint = {project.analysis_digest()[:16]}…؛ برابر با ورودی‌های فعلی"
        else:
            prov = f"وضعیت {r.status}؛ هیچ عددی گزارش نمی‌شود"
        freshness.append((r.name, r.status, prov))
    summary = {
        "nodes": len(project.nodes), "members": len(project.members), "supports": len(project.restraints),
        "materials": len(project.materials), "sections": len(project.sections),
        "cases": len(project.cases), "combinations": len(project.combinations),
        "steel_records": len(project.steel_members),
        "verified": len(verified),
        "not_verified": len(results) - len(verified),
    }
    warnings = []
    for r in results:
        if r.status != "verified":
            warnings.append(f"نتیجهٔ {r.name}: {r.reason}")
    for i in issues:
        if i.severity == "error":
            warnings.append(f"خطای اعتبارسنجی [{i.code}]: {i.message}")
    return ReportModel(
        title="گزارش مهندسی تحلیل قاب سه‌بعدی",
        project_name=project.name,
        digest=project.digest(),
        analysis_digest=project.analysis_digest(),
        units=dict(UNITS),
        unit_registry_sha256=REGISTRY.digest(),
        generated_at=generated_at,
        solver=SOLVER_INFO,
        sign_conventions=SIGN_CONVENTIONS,
        limitations=LIMITATIONS,
        summary=summary,
        validation=tuple((i.severity, i.code, i.message) for i in issues),
        materials=materials, sections=sections, nodes=nodes, members=tuple(members),
        supports=supports, grids=dict(sorted(project.grids_x.items())) | {
            f"Y:{k}": v for k, v in sorted(project.grids_y.items())},
        levels=dict(sorted(project.levels.items(), key=lambda kv: kv[1])),
        cases=tuple(cases), combinations=combos,
        results=results, diagrams=diagrams, envelopes=envelopes, steel=steel,
        freshness=tuple(freshness), warnings=tuple(warnings),
    )


def model_fingerprint(model):
    """دیجست پایدار مدل گزارش (برای آزمون بازتولیدپذیری). زمان تولید عمداً کنار گذاشته می‌شود."""
    payload = {
        "project": model.project_name, "digest": model.digest, "analysis": model.analysis_digest,
        "results": [(r.name, r.status, r.max_displacement, r.reactions, r.end_actions) for r in model.results],
    }
    return sha256_text(strict_json(payload))

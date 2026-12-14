"""نمای نتیجه برای رابط گرافیکی: واکنش‌ها و نیروهای انتهای عضو، محلی و سراسری.

اصول:
- فقط از نتیجه‌های verified مقدار عددی گزارش می‌شود. stale، failed و missing فقط وضعیت و علت دارند.
- هیچ مقدار مهندسی جدیدی ساخته نمی‌شود. تنها عملیات عددی، دوران بردارهای verified به دستگاه سراسری با
  همان محورهای محلی موتور تحلیل (member_axes) است.
- علامت‌ها:
  * واکنش تکیه‌گاهی: نیرو/لنگر وارد از تکیه‌گاه بر سازه، در دستگاه سراسری.
  * نیروی انتهای عضو: نیروی وارد از گره بر عضو در انتهای I یا J. محور محلی x از I به J است.
  * شرط تعادل گره: مجموع نیروهای انتهای عضو‌های متصل به گره = بار گرهی اعمال‌شده + واکنش (اگر گره تکیه‌گاه دارد).
"""

from structpin.fem.frame3d_element import member_axes
from structpin.services.space_project import RESTRAINT_FIELDS
from structpin.unit_names import FORCE, MOMENT

CONVENTIONS = (
    f"واکنش تکیه‌گاهی: نیرو ({FORCE}) و لنگر ({MOMENT}) وارد از تکیه‌گاه بر سازه، در دستگاه سراسری.",
    f"نیروی انتهای عضو: نیرو ({FORCE}) و لنگر ({MOMENT}) وارد از گره بر عضو؛ محور محلی x از گرهٔ I به گرهٔ J.",
    "نیروهای محلی: N (کشش مثبت)، Vy و Vz (قرارداد موتور تحلیل)، T (پیچش)، My و Mz (لنگر در صفحات xz و xy).",
    "نیروهای سراسری همان بردار در محورهای X، Y، Z هستند؛ Z قائم به بالا است.",
    "شرط تعادل گره: مجموع نیروهای انتهای عضوها = بار گرهی اعمال‌شده + واکنش تکیه‌گاه (در صورت وجود).",
)
LOCAL_HEADERS = ("N", "Vy", "Vz", "T", "My", "Mz")
GLOBAL_HEADERS = ("Fx", "Fy", "Fz", "Mx", "My", "Mz")
DISPLACEMENT_HEADERS = RESTRAINT_FIELDS


def _to_global(local6, ax, ay, az):
    """دوران دو بردار سه‌تایی (نیرو و لنگر) از دستگاه محلی به سراسری با محورهای محلی موتور."""
    def rot(v):
        return tuple(v[0] * ax[k] + v[1] * ay[k] + v[2] * az[k] for k in range(3))
    force = rot(local6[0:3])
    moment = rot(local6[3:6])
    return force + moment


def _state_message(project, name, status):
    if status == "missing":
        return "این تحلیل اجرا نشده است؛ عددی نمایش داده نمی‌شود. «تحلیل» را اجرا کنید."
    if status == "stale":
        return "نتیجه قدیمی است: مدل پس از تحلیل تغییر کرده. تحلیل را دوباره اجرا کنید؛ عددی نمایش داده نمی‌شود."
    if status == "failed":
        reason = project.results.get(name, {}).get("failed", "علت گزارش نشده")
        return f"تحلیل ناموفق بوده است؛ عددی نمایش داده نمی‌شود. علت موتور: {reason}"
    return ""


def result_view(project, name):
    """نمای کامل یک نتیجه. برای وضعیت‌های غیر-verified هیچ عددی برنمی‌گرداند."""
    status = project.result_status(name)
    view = {
        "name": name,
        "status": status,
        "message": _state_message(project, name, status),
        "units": {"force": FORCE, "moment": MOMENT},
        "conventions": CONVENTIONS,
        "displacements": [],
        "reactions": [],
        "member_ends": [],
        "warnings": [],
    }
    if status != "verified":
        return view
    result = project.verified_result(name)
    view["displacements"] = [(nid, *vals) for nid, vals in sorted(result["displacements"].items())]
    # واکنش فقط در تکیه‌گاه‌ها معنا دارد؛ گرهٔ آزاد نیروی واکنش ندارد
    view["reactions"] = [(nid, *result["reactions"][nid]) for nid in sorted(project.restraints)
                         if nid in result["reactions"]]
    ends = []
    for mid, (qi, qj) in sorted(result["member_end_actions"].items()):
        d = project.members[mid]
        ax, ay, az, _L = member_axes(project.nodes[d["i"]], project.nodes[d["j"]])
        for label, node, q in (("I", d["i"], qi), ("J", d["j"], qj)):
            ends.append({
                "member": mid,
                "end": label,
                "node": node,
                "local": tuple(q),
                "global": _to_global(tuple(q), ax, ay, az),
            })
    view["member_ends"] = ends
    view["warnings"] = list(result["warnings"])
    return view


def equilibrium_residuals(project, name):
    """باقیماندهٔ تعادل هر گره: (مجموع نیروهای انتهای عضو) − (بار گرهی اعمال‌شده) − (واکنش تکیه‌گاه).

    فقط برای نتیجهٔ verified است. این مقدار برای راستی‌آزمایی به کار می‌رود؛ در رابط به‌عنوان نتیجهٔ
    مهندسی نمایش داده نمی‌شود.
    """
    view = result_view(project, name)
    if view["status"] != "verified":
        raise ValueError(f"باقیماندهٔ تعادل فقط برای نتیجهٔ معتبر تعریف می‌شود (وضعیت: {view['status']})")
    model = project.analysis_model(name)
    applied = {nid: [0.0] * 6 for nid in project.nodes}
    for load in model.nodal_loads:
        applied[load.node] = [a + b for a, b in zip(
            applied[load.node], (load.fx, load.fy, load.fz, load.mx, load.my, load.mz))]
    summed = {nid: [0.0] * 6 for nid in project.nodes}
    for end in view["member_ends"]:
        summed[end["node"]] = [a + b for a, b in zip(summed[end["node"]], end["global"])]
    reactions = {row[0]: row[1:] for row in view["reactions"]}
    residuals = {}
    for nid in project.nodes:
        react = reactions.get(nid, (0.0,) * 6)
        residuals[nid] = tuple(summed[nid][k] - applied[nid][k] - react[k] for k in range(6))
    return residuals

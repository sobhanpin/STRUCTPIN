"""پوشش نیازهای عضو (demand envelope) از نتیجه‌های verified، و فهرست کنترل‌های طراحی فولاد با وضعیت صریح.

- پوشش فقط از نیروهای تحلیل ساخته می‌شود (N، V، M در دو صفحه). هیچ ضریب آیین‌نامه‌ای ندارد.
- اگر هر نتیجهٔ درخواستی verified نباشد، پوشش ساخته نمی‌شود؛ فهرست نتایج ناقص برگردانده می‌شود.
- کنترل‌های طراحی فولاد (کشش، فشار، خمش، برش، اندرکنش) همیشه NOT_VERIFIABLE هستند تا منابع رسمی
  معتبر و بازبینی‌شده در رجیستری ثبت شوند. هیچ فرمول یا ضریبی در این ماژول نیست.
"""

from dataclasses import dataclass

from structpin.services.member_diagrams import PLANE_INFO
from structpin.services.space_project import SpaceProjectError

STEEL_CHECKS = (
    ("tension", "کشش (تسلیم ناخالص و پارگی خالص)"),
    ("compression", "فشار (کمانش)"),
    ("flexure", "خمش (حالت‌های حدی لنگر)"),
    ("shear", "برش"),
    ("interaction", "اندرکنش نیرو و لنگر"),
)
NOT_VERIFIABLE_REASON = "هیچ بند رسمی و بازبینی‌شده برای این کنترل در رجیستری ثبت نشده است (G-29)"


@dataclass(frozen=True)
class EnvelopeResult:
    member: str
    complete: bool
    not_verified: tuple          # ((name, status), ...) نتایجی که verified نبودند
    values: dict                 # کلیدها: N_max, N_min, Vy/Vz max، M max ... هر کدام با name و x
    checks: tuple                # ((code, title, status, reason), ...)
    force_states: tuple = ()     # نیروهای هم‌زمان N/Vy/Vz/T/My/Mz در هر ایستگاه و همان نتیجه


def _entry(value, name, x, side):
    return {"value": value, "case": name, "x": x, "side": side}


def member_envelope(project, member_id, names=None):
    """پوشش نیازهای عضو روی همهٔ نتیجه‌های verified (یا فهرست names). بدون نتیجهٔ کامل پوشش ساخته نمی‌شود."""
    if member_id not in project.members:
        raise SpaceProjectError(f"عضو {member_id!r} در مدل نیست")
    names = tuple(names) if names is not None else project.targets()
    not_verified = tuple((n, project.result_status(n)) for n in names if project.result_status(n) != "verified")
    checks = tuple(
        (code, title, "NOT_VERIFIABLE", NOT_VERIFIABLE_REASON) for code, title in STEEL_CHECKS
    )
    if not_verified or not names:
        return EnvelopeResult(member_id, False, not_verified, {}, checks)

    best = {}
    force_states = []

    def consider(key, value, name, x, side, signed, prefer_later=False):
        candidate = value if signed else abs(value)
        current = best.get(key)
        # For tied absolute extrema (notably constant torsion), allow the caller
        # to select the last station deterministically without changing the
        # governing-value comparison for any other envelope component.
        later_tie = (prefer_later and current is not None
                     and candidate == current["_cmp"]
                     and (x, side == "right") > (current["x"], current["side"] == "right"))
        if current is None or candidate > current["_cmp"] or later_tie:
            best[key] = {**_entry(value, name, x, side), "_cmp": candidate}

    for name in names:
        d = project.member_diagram(name, member_id, n_points=24)
        for st in d["stations"]:
            force_states.append({
                "result": name,
                "x": st["x"],
                "side": st["side"],
                "N": st["N"],
                "Vy": st["Vy"],
                "Vz": st["Vz"],
                "T": st["T"],
                "My": st["My"],
                "Mz": st["Mz"],
            })
        for st in d["stations"]:
            consider("N_max", st["N"], name, st["x"], st["side"], signed=True)
            consider("N_min", -st["N"], name, st["x"], st["side"], signed=True)
            # Constant torsion can tie at both member ends; prefer the last
            # station so the reported location is deterministic at the j-end.
            consider("T_max_abs", st["T"], name, st["x"], st["side"],
                     signed=False, prefer_later=True)
        for plane, info in PLANE_INFO.items():
            vkey = f"{info['shear']}_max_abs"
            mkey = f"M_{plane}_max_abs"
            for st in d["stations"]:
                consider(vkey, abs(st[info["shear"]]), name, st["x"], st["side"], signed=True)
                consider(mkey, abs(info["moment_sign"] * st[info["moment"]]), name, st["x"], st["side"], signed=True)
    values = {}
    for key, entry in best.items():
        values[key] = {k: v for k, v in entry.items() if k != "_cmp"}
    if "N_min" in values:
        values["N_min"]["value"] = -values["N_min"]["value"]
    return EnvelopeResult(member_id, True, (), values, checks, tuple(force_states))

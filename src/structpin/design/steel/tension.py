"""ماژول کشش فولاد: بنیاد (Stage 2) بدون هیچ فرمول، ضریب یا بند آیین‌نامه‌ای.

اصول قابل حسابرسی:
1. هیچ عبارت، ضریب، شماره بند یا ضریب مقاومت در این فایل نیست. شناسه‌های فرمول فقط کلید مدخل‌های
   رجیستری‌اند. هر مدخل باید بازبینی امضاشده، ویرایش Effective و Verified، و pin شده باشد؛ در غیر این
   صورت حالت حدی NOT_VERIFIABLE است و هیچ عددی تولید نمی‌شود.
2. اجرای هر حالت حدی فقط از ``evaluate_formula_gated`` و از داخل ``run_capacity_check`` می‌گذرد.
   فراخوانی مستقیم ``TensionModule.check`` خطای NotVerified می‌دهد.
3. کفایت یا عدم‌کفایت (PASS/FAIL در این گزارش: within/exceeds) فقط وقتی داده می‌شود که همهٔ حالت‌های حدی
   کشش ارزیابی و محاسبه شده باشند. نتیجهٔ جزئی یا ناکامل همیشه NOT_VERIFIABLE است و DCR ندارد.
4. ورودی فشاری (نیروی محوری منفی) رد می‌شود. خمش، برش، کمانش و اندرکنش در این ماژول نیست.
5. نیروی کششی، خواص مقطع و گرید با واحد متعارف و مبدأ قابل حسابرسی ثبت می‌شوند. داده آزمایشی هرگز
   محاسبه نمی‌شود.
"""

import math
from dataclasses import dataclass, field

from structpin.codes.records import sha256_text, strict_json
from structpin.codes.states import NotVerified
from structpin.design.steel.gate import (
    BoundValue, PropertyOrigin, canonical_unit_of, evaluate_formula_gated, require_code_context,
    resolve_value, run_capacity_check, stored_bound, verify_gated_result,
)
from structpin.design.steel.interfaces import CapacityResult, GatedCapacityModule
from structpin.design.steel.materials import SteelGrade
from structpin.design.steel.sections import SectionRecord
from structpin.quantities import compatible, convert
from structpin.units import UnitError

TENSION_CHECK_ID = "steel.tension"
GROSS_YIELDING = "gross_yielding"
NET_RUPTURE = "net_rupture"
LIMIT_STATES = (GROSS_YIELDING, NET_RUPTURE)

# شناسه‌ها فقط کلید مدخل رجیستری‌اند؛ هیچ عبارتی در کد نیست.
TENSION_FORMULA_IDS = {
    GROSS_YIELDING: "steel.tension.gross_yielding",
    NET_RUPTURE: "steel.tension.net_rupture",
}

DEMAND_PROPERTY = "axial_force"
STATUS_COMPUTED = "computed"
STATUS_NOT_VERIFIABLE = "not_verifiable"
VERDICT_WITHIN = "within_capacity"          # DCR <= 1 با ظرفیت محاسبه‌شده از فرمول Verified
VERDICT_EXCEEDS = "exceeds_capacity"        # DCR > 1
VERDICT_NOT_VERIFIABLE = "not_verifiable"   # کفایت تعیین نشده؛ هیچ DCR تعریف نمی‌شود
REPORT_SCHEMA = "structpin.steel.tension.report/1"


def _finite_report_number(value, label):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label} باید عدد متناهی باشد")
    try:
        converted = float(value)
    except (OverflowError, TypeError, ValueError) as exc:
        raise ValueError(f"{label} باید عدد متناهی باشد") from exc
    if not math.isfinite(converted):
        raise ValueError(f"{label} باید عدد متناهی باشد")
    return converted


def _force_unit():
    return canonical_unit_of("force")


def _to_force(value, unit):
    """خروجی فرمول به نیروی متعارف. واحد غیر نیرو یعنی فرمول معتبر نیست."""
    if not compatible(unit, _force_unit()):
        raise NotVerified(f"خروجی فرمول با واحد {unit!r} نیرو نیست")
    return convert(value, unit, _force_unit())


def _normalise_states(limit_states):
    states = tuple(limit_states)
    if not states:
        raise ValueError("حداقل یک حالت حدی لازم است")
    for s in states:
        if s not in LIMIT_STATES:
            raise ValueError(f"حالت حدی ناشناخته: {s!r}")
    if len(set(states)) != len(states):
        raise ValueError("حالت حدی تکراری است")
    return tuple(s for s in LIMIT_STATES if s in states)


@dataclass(frozen=True)
class TensionComponent:
    """وضعیت یک حالت حدی. capacity_N فقط وقتی مقدار دارد که از فرمول Verified و دروازه محاسبه شده باشد."""
    limit_state: str
    status: str
    capacity_N: object            # float متناهی و مثبت، یا None
    formula_id: str
    clause_ref: str
    reasons: tuple

    def __post_init__(self):
        if self.limit_state not in LIMIT_STATES:
            raise ValueError(f"حالت حدی ناشناخته: {self.limit_state!r}")
        if self.status == STATUS_COMPUTED:
            if not isinstance(self.capacity_N, float) or not math.isfinite(self.capacity_N) or not self.capacity_N > 0:
                raise ValueError("ظرفیت محاسبه‌شده باید عدد متناهی و مثبت باشد")
        elif self.status == STATUS_NOT_VERIFIABLE:
            if self.capacity_N is not None:
                raise ValueError("حالت حدی غیرقابل‌تأیید نباید ظرفیت داشته باشد")
        else:
            raise ValueError(f"وضعیت حالت حدی نامعتبر: {self.status!r}")

    def as_dict(self):
        return {"limit_state": self.limit_state, "status": self.status, "capacity_N": self.capacity_N,
                "formula_id": self.formula_id, "clause_ref": self.clause_ref, "reasons": list(self.reasons)}


@dataclass(frozen=True)
class TensionCheckReport:
    """گزارش کشش. همهٔ مقادیر قابل سریال‌سازی‌اند؛ gated_result فقط برای حسابرسی و مهر است."""
    member_id: str
    code_id: str
    edition_id: str
    method: str
    date_basis: str
    limit_states: tuple
    complete: bool
    components: tuple
    verdict: str
    governing_limit_state: object
    governing_capacity_N: object
    demand_N: float
    dcr: object
    reasons: tuple
    inputs: tuple
    gate_seal: str
    provenance_digest: str
    gated_result: object = field(default=None, compare=False, repr=False)

    def as_dict(self):
        return {
            "schema": REPORT_SCHEMA,
            "check_id": TENSION_CHECK_ID,
            "member_id": self.member_id,
            "code_id": self.code_id,
            "edition_id": self.edition_id,
            "method": self.method,
            "date_basis": self.date_basis,
            "limit_states": list(self.limit_states),
            "complete": self.complete,
            "verdict": self.verdict,
            "governing_limit_state": self.governing_limit_state,
            "governing_capacity_N": self.governing_capacity_N,
            "demand_N": self.demand_N,
            "dcr": self.dcr,
            "components": [c.as_dict() for c in self.components],
            "reasons": list(self.reasons),
            "inputs": [dict(i) for i in self.inputs],
            "gate_seal": self.gate_seal,
            "provenance_digest": self.provenance_digest,
            "units": {"force": _force_unit()},
        }

    def digest(self):
        return sha256_text(strict_json(self.as_dict()))


def assemble_report(*, member_id, code_id, edition_id, method, date_basis, limit_states, components,
                    demand_N, inputs=(), reasons=(), gated=None):
    """قرارداد نتیجه: از مؤلفه‌ها، حالت‌های درخواستی و نیروی کشش، گزارش و وضعیت را تعیین می‌کند.

    این تابع محاسبهٔ فرمول نمی‌کند و خودش نتیجهٔ معتبر نمی‌سازد؛ اعتبار فقط از ``gated`` (مهر دروازه) می‌آید.
    """
    if not isinstance(member_id, str) or not member_id.strip():
        raise ValueError("شناسهٔ عضو لازم است")
    demand_N = _finite_report_number(demand_N, "نیروی کششی")
    if demand_N < 0:
        raise ValueError("نیروی کششی منفی در ماژول کشش پذیرفته نیست (فشار پیاده‌سازی نشده)")
    states = _normalise_states(limit_states)
    by_state = {}
    for c in components:
        if not isinstance(c, TensionComponent):
            raise ValueError("مؤلفهٔ نامعتبر")
        if c.limit_state in by_state:
            raise ValueError(f"مؤلفهٔ تکراری برای {c.limit_state}")
        by_state[c.limit_state] = c
    if set(by_state) != set(states):
        raise ValueError("مؤلفه‌ها باید دقیقاً حالت‌های درخواستی باشند")
    ordered = tuple(by_state[s] for s in states)

    report_reasons = list(reasons)
    complete = set(states) == set(LIMIT_STATES)
    governing = None
    dcr = None
    verdict = VERDICT_NOT_VERIFIABLE
    if not complete:
        message = "نتیجهٔ جزئی: کفایت کشش فقط وقتی تعیین می‌شود که همهٔ حالت‌های حدی ارزیابی شوند"
        if message not in report_reasons:
            report_reasons.append(message)
    not_computed = [c for c in ordered if c.status != STATUS_COMPUTED]
    if not_computed:
        message = "حالت‌های حدی غیرقابل‌تأیید: " + "، ".join(c.limit_state for c in not_computed)
        if message not in report_reasons:
            report_reasons.append(message)
    if complete and not not_computed:
        governing = min(ordered, key=lambda c: (c.capacity_N, c.limit_state))
        dcr = demand_N / governing.capacity_N
        if not math.isfinite(dcr):
            raise ValueError("نسبت تقاضا به ظرفیت خارج از محدودهٔ عددی قابل نمایش است")
        verdict = VERDICT_WITHIN if dcr <= 1 else VERDICT_EXCEEDS

    return TensionCheckReport(
        member_id=member_id, code_id=code_id, edition_id=edition_id, method=method, date_basis=date_basis,
        limit_states=states, complete=complete, components=ordered, verdict=verdict,
        governing_limit_state=governing.limit_state if governing else None,
        governing_capacity_N=governing.capacity_N if governing else None,
        demand_N=float(demand_N), dcr=dcr, reasons=tuple(report_reasons), inputs=tuple(inputs),
        gate_seal=gated.gate_seal if gated is not None else "",
        provenance_digest=gated.provenance.digest if gated is not None else "",
        gated_result=gated,
    )


class TensionModule(GatedCapacityModule):
    """اجرای حالت‌های حدی کشش داخل دروازه. فقط ``run_tension_check`` آن را می‌سازد."""

    check_id = TENSION_CHECK_ID

    def __init__(self, *, policy, limit_states, inputs):
        self.policy = policy
        self.limit_states = _normalise_states(limit_states)
        self.inputs = dict(inputs)          # name -> BoundValue رسمی
        self.components = ()                # فقط داخل دروازه پر می‌شود

    def check(self, member, demand, context, registry):
        ed = registry.get_edition(context.code_id, context.edition_id)
        demand_N = resolve_value(demand, context, registry, self.policy)
        computed = []
        for state in self.limit_states:
            fid = TENSION_FORMULA_IDS[state]
            formula = ed.formulas.get(fid)
            if formula is None:
                raise NotVerified(f"فرمول {fid!r} در ویرایش ثبت نشده است")
            values = {}
            for var in formula.variables:
                if var.name not in self.inputs:
                    raise NotVerified(f"ورودی {var.name!r} برای {fid} در دسترس نیست")
                values[var.name] = self.inputs[var.name]
            value, _prov = evaluate_formula_gated(context, registry, self.policy, fid, values)
            capacity = _to_force(value, formula.output_unit)
            if not (math.isfinite(capacity) and capacity > 0):
                raise NotVerified(f"{fid}: ظرفیت غیرمثبت یا غیرمتناهی از فرمول خارج شد")
            computed.append(TensionComponent(state, STATUS_COMPUTED, float(capacity), fid,
                                             formula.clause_ref, ()))
        self.components = tuple(computed)
        governing = min(computed, key=lambda c: (c.capacity_N, c.limit_state))
        details = ((
            "report_context", member, context.code_id, context.edition_id, context.method, context.date_basis,
        ),) + tuple((c.limit_state, c.capacity_N, c.formula_id, c.clause_ref) for c in computed)
        return CapacityResult(
            TENSION_CHECK_ID,
            tuple(sorted({c.clause_ref for c in computed})),
            tuple(c.formula_id for c in computed),
            capacity=governing.capacity_N,
            demand=demand_N,
            details=details,
        )


def _source_bound(name, section, grade):
    if name in section.properties:
        return stored_bound(section, name)
    if name in grade.properties:
        return stored_bound(grade, name)
    return None


def _validate_demand(demand):
    if not isinstance(demand, BoundValue):
        raise ValueError("نیروی کششی باید BoundValue باشد")
    if demand.name != DEMAND_PROPERTY:
        raise ValueError(f"نام نیروی کششی باید {DEMAND_PROPERTY!r} باشد")
    if demand.origin is PropertyOrigin.SYNTHETIC:
        raise NotVerified("داده آزمایشی هرگز به‌عنوان نیروی کششی به کار نمی‌رود")
    if demand.quantity != "force":
        raise UnitError("نیروی کششی باید کمیت نیرو داشته باشد")
    if demand.value < 0:
        raise ValueError("نیروی کششی منفی در ماژول کشش پذیرفته نیست")
    return demand


def run_tension_check(*, member_id, section, grade, demand, context, registry, policy,
                      limit_states=LIMIT_STATES):
    """نقطهٔ ورود کنترل کشش. خطاهای ساختاری و زمینه خطا می‌دهند؛ نبود داده یا فرمول گزارش NOT_VERIFIABLE است.

    هیچ عددی محاسبه نمی‌شود مگر همهٔ حالت‌های درخواستی قابل ارزیابی باشند؛ در این صورت همه از دروازه می‌گذرند.
    """
    require_code_context(context, registry, policy)           # زمینه و pin پیش از هر چیز
    if not isinstance(section, SectionRecord) or not isinstance(grade, SteelGrade):
        raise ValueError("مقطع و گرید باید SectionRecord و SteelGrade باشند")
    states = _normalise_states(limit_states)
    demand = _validate_demand(demand)
    ed = registry.get_edition(context.code_id, context.edition_id)

    per_state = {}
    inputs_used = {}
    runnable = True
    for state in states:
        fid = TENSION_FORMULA_IDS[state]
        formula = ed.formulas.get(fid)
        reasons = []
        clause = ""
        if formula is None:
            reasons.append(f"فرمول {fid!r} در ویرایش ثبت نشده است")
        else:
            clause = formula.clause_ref
            reasons.extend(registry.formula_problems(context.code_id, context.edition_id, fid, policy=policy))
            if not compatible(formula.output_unit, _force_unit()):
                reasons.append("خروجی فرمول نیرو نیست")
            for var in formula.variables:
                bound = _source_bound(var.name, section, grade)
                if bound is None:
                    reasons.append(f"خاصیت {var.name!r} برای مقطع یا گرید ثبت نشده است")
                elif bound.origin is not PropertyOrigin.OFFICIAL:
                    reasons.append(f"خاصیت {var.name!r} رسمی نیست (مبدأ {bound.origin.value})")
                else:
                    inputs_used[var.name] = bound
        per_state[state] = (reasons, clause, fid)
        if reasons:
            runnable = False

    if not runnable:
        components = []
        for state in states:
            reasons, clause, fid = per_state[state]
            if not reasons:
                reasons = ["اجرا نشد: یک یا چند حالت حدی درخواستی قابل ارزیابی نیستند"]
            components.append(TensionComponent(state, STATUS_NOT_VERIFIABLE, None, fid, clause, tuple(reasons)))
        return assemble_report(
            member_id=member_id, code_id=context.code_id, edition_id=context.edition_id,
            method=context.method, date_basis=context.date_basis, limit_states=states,
            components=components, demand_N=demand.value, inputs=(demand.as_dict(),),
        )

    module = TensionModule(policy=policy, limit_states=states, inputs=inputs_used)
    bounds = tuple(inputs_used[name] for name in sorted(inputs_used))
    gated = run_capacity_check(module, member_id, demand, context, registry, policy, bounds=bounds)
    components = list(module.components)
    inputs = [b.as_dict() for b in bounds] + [demand.as_dict()]
    return assemble_report(
        member_id=member_id, code_id=context.code_id, edition_id=context.edition_id,
        method=context.method, date_basis=context.date_basis, limit_states=states,
        components=components, demand_N=demand.value, inputs=inputs, gated=gated,
    )


def verify_tension_report(report):
    """اصالت گزارش: مهر و سابقهٔ نتیجهٔ دروازه باید با گزارش همخوان باشند. هر ناهمخوانی NotVerified است."""
    if not isinstance(report, TensionCheckReport):
        raise NotVerified("گزارش کشش معتبر نیست")
    if report.gated_result is None:
        if report.gate_seal or report.provenance_digest or report.verdict != VERDICT_NOT_VERIFIABLE:
            raise NotVerified("گزارش بدون نتیجهٔ دروازه نباید مهر یا حکم کفایت داشته باشد")
        if any(c.status != STATUS_NOT_VERIFIABLE or c.capacity_N is not None for c in report.components):
            raise NotVerified("گزارش بدون نتیجهٔ دروازه نمی‌تواند مؤلفهٔ ظرفیت محاسبه‌شده داشته باشد")
        if report.dcr is not None or report.governing_limit_state is not None or report.governing_capacity_N is not None:
            raise NotVerified("گزارش بدون نتیجهٔ دروازه نباید DCR یا ظرفیت حاکم داشته باشد")
        return True
    gated = report.gated_result
    verify_gated_result(gated)
    if gated.gate_seal != report.gate_seal:
        raise NotVerified("مهر گزارش با مهر نتیجهٔ دروازه یکی نیست")
    if gated.provenance.digest != report.provenance_digest:
        raise NotVerified("سابقهٔ گزارش با سابقهٔ نتیجهٔ دروازه یکی نیست")
    if gated.check_id != TENSION_CHECK_ID:
        raise NotVerified("شناسهٔ کنترل نتیجهٔ مهرشده با گزارش کشش همخوان نیست")
    if gated.demand != report.demand_N:
        raise NotVerified("نیروی گزارش با نیروی مهرشده یکی نیست")
    computed = [c for c in report.components if c.status == STATUS_COMPUTED]
    if len(computed) != len(report.limit_states) or len(computed) != len(report.components):
        raise NotVerified("گزارش مهرشده باید برای تمام حالت‌های حدی مؤلفهٔ محاسبه‌شده داشته باشد")
    provenance = gated.provenance.as_dict()
    if (report.code_id, report.edition_id, report.date_basis) != (
        provenance.get("code_id"), provenance.get("edition_id"), provenance.get("date_basis")
    ):
        raise NotVerified("هویت آیین‌نامه و تاریخ گزارش با سابقهٔ مهرشده یکی نیست")
    if not report.inputs or report.inputs[-1].get("name") != DEMAND_PROPERTY:
        raise NotVerified("ورودی آخر گزارش باید نیروی تقاضای محوری باشد")
    if report.inputs[-1].get("value") != report.demand_N:
        raise NotVerified("نیروی ورودی گزارش با تقاضای مهرشده یکی نیست")
    if list(report.inputs[:-1]) != provenance.get("bounded_values"):
        raise NotVerified("خواص ورودی گزارش با مقادیر متصل در سابقهٔ مهرشده یکی نیستند")
    expected_details = (("report_context", report.member_id, report.code_id, report.edition_id,
                         report.method, report.date_basis),) + tuple(
        (c.limit_state, c.capacity_N, c.formula_id, c.clause_ref) for c in computed
    )
    if gated.details != expected_details:
        raise NotVerified("زمینه و جزئیات مؤلفه‌ای گزارش با جزئیات مهرشدهٔ دروازه یکی نیست")
    if gated.formula_ids != tuple(c.formula_id for c in computed):
        raise NotVerified("شناسهٔ فرمول‌های گزارش با نتیجهٔ مهرشده یکی نیست")
    if gated.clause_refs != tuple(sorted({c.clause_ref for c in computed})):
        raise NotVerified("ارجاعات بند گزارش با نتیجهٔ مهرشده یکی نیست")
    if not computed or gated.capacity != min(c.capacity_N for c in computed):
        raise NotVerified("ظرفیت حاکم مهرشده با مؤلفه‌های محاسبه‌شده همخوان نیست")
    expected = assemble_report(
        member_id=report.member_id, code_id=report.code_id, edition_id=report.edition_id,
        method=report.method, date_basis=report.date_basis, limit_states=report.limit_states,
        components=report.components, demand_N=report.demand_N, inputs=report.inputs,
        reasons=report.reasons, gated=gated,
    )
    if expected.as_dict() != report.as_dict():
        raise NotVerified("فیلدهای گزارش با نتیجهٔ محاسبه‌شده و مهرشده همخوان نیستند")
    return True

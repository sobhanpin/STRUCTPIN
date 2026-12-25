"""قرارداد ماژول‌های ظرفیت. هر ماژول پیاده‌سازی مستقل دارد و فقط از مدل‌های مشترک استفاده می‌کند.

این فایل هیچ رفتار محاسباتی ندارد. هر ماژول ظرفیت باید:
- نسخهٔ آیین‌نامه را از DesignContext بگیرد (نه از عدد ثابت)،
- در صورت نبودن ویرایش تأییدشده، NotVerified بدهد،
- نتیجه را با شناسه‌های بند و formula_id گزارش کند.
"""

from dataclasses import dataclass, field
import math
from typing import Protocol

from structpin.codes.states import NotVerified


_FACTORY_ORIGIN = object()


@dataclass(frozen=True)
class DesignContext:
    """زمینهٔ طراحی: ویرایش pin شدهٔ پروژه، روش اعلام‌شده، و هش‌های ثبت‌شده (S4، G-05).

    فقط ``DesignContext.from_project`` این شیء را می‌سازد. ساخت مستقیم با ``DesignContext(...)``
    و ``dataclasses.replace`` خطای ``TypeError`` می‌دهد، چون مبدأ (``_origin``) فقط در فابریک تنظیم می‌شود.
    """
    code_id: str
    edition_id: str
    method: str                      # "LRFD" | "ASD" | ... فقط اگر ویرایش همین روش را اعلام کرده باشد
    data_sha256: str                 # هش داده‌های ویرایش مورد استفاده
    source_sha256: str               # هش منبع رسمی ویرایش
    edition_sha256: str = ""         # هویت ویرایش در لحظهٔ ساخت زمینه
    date_basis: str = ""             # تاریخ مبنای pin، که ویرایش باید در آن لازم‌الاجرا باشد
    pin_approval_id: str = ""        # تأیید pin در لحظهٔ ساخت؛ لغو آن زمینه را بی‌اعتبار می‌کند (G-09)
    _origin: object = field(default=None, init=False, repr=False, compare=False)

    def __post_init__(self):
        if self._origin is not _FACTORY_ORIGIN:
            raise TypeError("DesignContext فقط از طریق DesignContext.from_project ساخته می‌شود (S4، G-05)")

    @classmethod
    def from_project(cls, policy, registry, code_id, method):
        """تنها سازندهٔ مجاز: ویرایش pin شده در پروژه، معتبر و لازم‌الاجرا در تاریخ مبنا، با روش اعلام‌شده."""
        from structpin.codes.records import edition_sha256
        if not isinstance(method, str) or not method:
            raise NotVerified("روش طراحی باید رشتهٔ غیرخالی باشد")
        if code_id not in policy.pins:
            raise NotVerified(f"{code_id} در پروژه pin نشده است")
        problems = policy.code_pin_problems(registry, code_id)
        if problems:
            raise NotVerified("pin معتبر نیست: " + "؛ ".join(problems))
        edition_id = policy.pins[code_id]
        ed = registry.get_edition(code_id, edition_id)
        if not ed.is_active_for_calculation():
            raise NotVerified(f"ویرایش {edition_id} Effective و Verified نیست")
        if method not in ed.methods:
            raise NotVerified(f"روش {method!r} در ویرایش {edition_id} مجاز اعلام نشده است")
        ctx = object.__new__(cls)
        for name, value in (
            ("code_id", code_id), ("edition_id", edition_id), ("method", method),
            ("data_sha256", ed.data_sha256), ("source_sha256", ed.source.file_sha256),
            ("edition_sha256", edition_sha256(ed)), ("date_basis", policy.date_basis),
            ("pin_approval_id", policy.pin_approvals.get(code_id, "")),
            ("_origin", _FACTORY_ORIGIN),
        ):
            object.__setattr__(ctx, name, value)
        return ctx

    def require_verified(self, registry):
        """بررسی زنده در برابر رجیستری: فعال بودن، هش‌ها، هویت، روش، و لازم‌الاجرا بودن در تاریخ مبنا."""
        ed = registry.get_edition(self.code_id, self.edition_id)
        if not ed.is_active_for_calculation():
            raise NotVerified(f"ویرایش {self.edition_id} Effective و Verified نیست")
        if ed.data_sha256 != self.data_sha256 or ed.source.file_sha256 != self.source_sha256:
            raise NotVerified("هش داده یا منبع با ویرایش ثبت‌شده هم‌خوان نیست")
        from structpin.codes.records import edition_sha256
        if edition_sha256(ed) != self.edition_sha256:
            raise NotVerified("هویت ویرایش پس از ساخت زمینه تغییر کرده است")
        if self.method not in ed.methods:
            raise NotVerified(f"روش {self.method!r} دیگر در ویرایش اعلام نشده است")
        if not registry.is_in_force(self.code_id, self.edition_id, self.date_basis):
            raise NotVerified(f"ویرایش {self.edition_id} در تاریخ مبنای {self.date_basis} لازم‌الاجرا نیست")
        from structpin.codes.approvals import SCOPE_ACTIVATION
        approval_problems = registry.check_approval(
            registry.activation_approval(self.code_id, self.edition_id), scope=SCOPE_ACTIVATION,
            code_id=self.code_id, edition_id=self.edition_id)
        if approval_problems:
            raise NotVerified("تأیید فعال‌سازی معتبر نیست: " + "؛ ".join(approval_problems))
        if not self.pin_approval_id:
            raise NotVerified("زمینه بدون تأیید pin ساخته شده است")
        from structpin.codes.approvals import SCOPE_PIN
        pin_problems = registry.check_approval(self.pin_approval_id, scope=SCOPE_PIN, code_id=self.code_id,
                                               edition_id=self.edition_id, date_basis=self.date_basis)
        if pin_problems:
            raise NotVerified("تأیید pin معتبر نیست: " + "؛ ".join(pin_problems))
        return ed


def _finite_capacity_number(value, label):
    """Normalize public capacity-result numbers before ratios or provenance are created."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label} باید عدد متناهی باشد")
    try:
        converted = float(value)
    except (OverflowError, TypeError, ValueError) as exc:
        raise ValueError(f"{label} باید عدد متناهی باشد") from exc
    if not math.isfinite(converted):
        raise ValueError(f"{label} باید عدد متناهی باشد")
    return converted


@dataclass
class CapacityResult:
    """نتیجهٔ یک کنترل: مقدار ظرفیت، تقاضا، نسبت، و ارجاعات بند."""
    check_id: str
    clause_refs: tuple
    formula_ids: tuple
    capacity: float
    demand: float
    ratio: float = field(init=False)
    provenance: object = None        # CalculationProvenance؛ فقط دروازهٔ محاسبه این را پر می‌کند
    gate_seal: str = ""              # مهر HMAC دروازه روی همهٔ فیلدها؛ بدون آن نتیجه «دروازه‌ای» نیست
    details: tuple = ()             # جزئیات مؤلفه‌ایِ مهرشده برای گزارش‌هایی با چند حالت حدی

    def __post_init__(self):
        capacity = _finite_capacity_number(self.capacity, "ظرفیت")
        demand = _finite_capacity_number(self.demand, "تقاضا")
        if capacity <= 0.0:
            raise ValueError("ظرفیت باید مثبت باشد")
        if demand < 0.0:
            raise ValueError("تقاضا نمی‌تواند منفی باشد")
        ratio = _finite_capacity_number(demand / capacity, "نسبت تقاضا به ظرفیت")
        object.__setattr__(self, "capacity", capacity)
        object.__setattr__(self, "demand", demand)
        object.__setattr__(self, "ratio", ratio)

    def require_formulas(self, context, registry, policy=None):
        """دروازهٔ G-21: هر شناسهٔ فرمول باید ثبت، بازبینی‌شده، و در زمینهٔ pin معتبر باشد.

        سازندهٔ CapacityResult این بررسی را انجام نمی‌دهد (ثبت‌کننده رجیستری را نمی‌شناسد)؛
        ماژول ظرفیت باید این متد را قبل از استفاده از نتیجه فراخوانی کند.
        """
        context.require_verified(registry)
        for fid in self.formula_ids:
            problems = registry.formula_problems(context.code_id, context.edition_id, fid, policy=policy)
            if problems:
                raise NotVerified(f"فرمول {fid!r} قابل استفاده نیست: " + "؛ ".join(problems))
        return True


class CapacityModule(Protocol):
    """قرارداد ماژول ظرفیت (کشش، فشار، خمش، برش، کمانش، اندرکنش، اتصال)."""
    check_id: str

    def check(self, member, demand, context: DesignContext, registry) -> CapacityResult:
        ...


import contextvars as _contextvars
import functools as _functools

# فقط run_capacity_check این پرچم را روشن می‌کند؛ ماژول ظرفیت بدون آن اجرا نمی‌شود (G-09).
GATE_ACTIVE = _contextvars.ContextVar("structpin_calculation_gate_active", default=False)


class GatedCapacityModule:
    """پایهٔ ماژول‌های ظرفیت. متد check هر زیرکلاس فقط داخل دروازهٔ محاسبه اجرا می‌شود.

    فراخوانی مستقیم check (بدون run_capacity_check) خطای NotVerified می‌دهد. این حفاظت خودکار است:
    زیرکلاس‌ها نیازی به یادآوری آن ندارند.
    """

    def check(self, member, demand, context, registry):
        raise NotVerified("ماژول ظرفیت فقط از طریق دروازهٔ محاسبه اجرا می‌شود")

    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)
        original = cls.__dict__.get("check")
        if original is None:
            return

        @_functools.wraps(original)
        def guarded(self, member, demand, context, registry):
            if not GATE_ACTIVE.get():
                raise NotVerified("ماژول ظرفیت فقط از طریق دروازهٔ محاسبه (run_capacity_check) اجرا می‌شود")
            return original(self, member, demand, context, registry)

        cls.check = guarded


class UnimplementedCapacityModule(GatedCapacityModule):
    """نگه‌دارنده برای ماژول‌های هنوز پیاده‌نشده: هر فراخوانی با خطای صریح متوقف می‌شود."""

    def __init__(self, check_id):
        self.check_id = check_id

    def check(self, member, demand, context, registry):
        raise NotVerified(
            f"ماژول {self.check_id} هنوز پیاده‌سازی و با ضابطهٔ تأییدشده اعتبارسنجی نشده است"
        )

"""مدل مقطع فولادی: تمام خواص موردنیاز طراحی با منبع، واحد و وضعیت تأیید.

خواص ثبت می‌شوند اما هیچ خاصیتی محاسبه یا حدس زده نمی‌شود. کامل بودن یک مقطع فقط با وجود
رکورد برای هر خاصیت سنجیده می‌شود؛ مقدار بدون منبع یا داده آزمایشی برای طراحی معتبر نیست.
"""

from dataclasses import dataclass, field
from types import MappingProxyType

from structpin.codes.states import NotVerified
from structpin.design.steel.gate import (
    BoundValue, PropertyOrigin, describe, require_single_edition, resolve_value, validate_bound_state,
)
from structpin.quantities import properties_in, property_def

# ویژگی‌های لازم مقطع از تعریف فیزیکی گرفته می‌شوند (تعریف نام و بعد، نه مقدار).
REQUIRED_SECTION_PROPERTIES = properties_in("section", required_only=True)
SECTION_KINDS = ("rolled", "built_up")


@dataclass
class SectionRecord:
    """مقطع فولادی. خواص فقط BoundValue؛ همهٔ خواص رسمی یک مقطع باید از یک ویرایش باشند (G-04)."""
    section_id: str
    kind: str                       # rolled | built_up
    catalogue: str                  # مرجع کاتالوگ یا مشخصات ساخت (برای مقطع ساخته‌شده: طرح ورق‌ها)
    _props: dict = field(default_factory=dict, init=False, repr=False)   # name -> BoundValue (داخلی)

    @property
    def properties(self):
        """نمای فقط‌خواندنی؛ نوشتن مستقیم مقدار خام یا بدون اعتبارسنجی ممکن نیست (G-04)."""
        return MappingProxyType({k: describe(v) for k, v in self._props.items()})
    is_test_data: bool = False

    def __post_init__(self):
        if self.kind not in SECTION_KINDS:
            raise ValueError(f"نوع مقطع نامعتبر: {self.kind}")

    def set_property(self, name, bound: BoundValue):
        definition = property_def(name)                     # ناشناخته: UnknownPropertyError (ValueError)
        if definition.domain != "section":
            raise ValueError(f"{name} خاصیت مقطع نیست (قلمرو: {definition.domain})")
        if not isinstance(bound, BoundValue):
            raise ValueError("خاصیت مقطع باید BoundValue از bind_official / bind_non_code باشد")
        if bound.name != name:
            raise ValueError(f"نام مقدار {bound.name!r} با نام خاصیت {name!r} یکی نیست")
        if any((item.origin is PropertyOrigin.SYNTHETIC) != self.is_test_data for item in self._props.values()):
            raise ValueError("پرچم آزمایشی مقطع پس از ثبت خواص تغییر کرده و با داده‌های موجود ناسازگار است")
        if (bound.origin is PropertyOrigin.SYNTHETIC) != self.is_test_data:
            raise ValueError("داده آزمایشی و معتبر نباید در یک مقطع مخلوط شوند")
        validate_bound_state(bound)
        candidate = dict(self._props)
        candidate[name] = bound
        require_single_edition(candidate.values())
        self._props[name] = bound

    def missing(self):
        return [p for p in REQUIRED_SECTION_PROPERTIES if p not in self.properties]

    def is_complete(self):
        return not self.missing()

    def get(self, name, *, context=None, registry=None, policy=None):
        if name not in self.properties:
            raise NotVerified(f"خاصیت {name} برای مقطع {self.section_id} ثبت نشده است")
        return resolve_value(self._props[name], context, registry, policy)

"""مدل مصالح فولادی: گرید و ویژگی‌ها با منبع، واحد و وضعیت تأیید.

هیچ مقدار واقعی در این فایل نوشته نشده است. مقدار ویژگی فقط با ParameterRecord (منبع + Verified)
از طریق get_value قابل خواندن است؛ داده آزمایشی با is_test_data جدا می‌شود.
"""

from dataclasses import dataclass, field
from types import MappingProxyType

from structpin.codes.states import NotVerified
from structpin.design.steel.gate import (BoundValue, PropertyOrigin, describe, resolve_value,
                                          require_single_edition, validate_bound_state)

from structpin.quantities import properties_in, property_def

# ویژگی‌های لازم از تعریف فیزیکی گرفته می‌شوند؛ نام‌ها و ابعاد فقط یک جا تعریف شده‌اند.
REQUIRED_MATERIAL_PROPERTIES = properties_in("material", required_only=True)


@dataclass
class SteelGrade:
    """گرید فولادی. هر ویژگی فقط BoundValue است (G-04): ParameterRecord خام پذیرفته نمی‌شود."""
    grade: str                     # مثلاً نام گرید طبق منبع رسمی
    standard: str                  # استانداردی که گرید را تعریف می‌کند (با منبع)
    _props: dict = field(default_factory=dict, init=False, repr=False)   # name -> BoundValue (داخلی)
    is_test_data: bool = False

    @property
    def properties(self):
        """نمای فقط‌خواندنی؛ نوشتن مستقیم مقدار خام یا بدون اعتبارسنجی ممکن نیست (G-04)."""
        return MappingProxyType({k: describe(v) for k, v in self._props.items()})

    def add(self, name, bound: BoundValue):
        definition = property_def(name)                     # ناشناخته: UnknownPropertyError (ValueError)
        if definition.domain != "material":
            raise ValueError(f"{name} ویژگی مصالح نیست (قلمرو: {definition.domain})")
        if not isinstance(bound, BoundValue):
            raise ValueError("ویژگی گرید باید BoundValue از bind_official / bind_non_code باشد")
        if bound.name != name:
            raise ValueError(f"نام مقدار {bound.name!r} با نام ویژگی {name!r} یکی نیست")
        if any((item.origin is PropertyOrigin.SYNTHETIC) != self.is_test_data for item in self._props.values()):
            raise ValueError("پرچم آزمایشی گرید پس از ثبت ویژگی‌ها تغییر کرده و با داده‌های موجود ناسازگار است")
        if (bound.origin is PropertyOrigin.SYNTHETIC) != self.is_test_data:
            raise ValueError("داده آزمایشی و معتبر نباید در یک گرید مخلوط شوند")
        validate_bound_state(bound)
        candidate = dict(self._props)
        candidate[name] = bound
        require_single_edition(candidate.values())
        self._props[name] = bound

    def missing(self):
        return [p for p in REQUIRED_MATERIAL_PROPERTIES if p not in self.properties]

    def is_complete(self):
        return not self.missing()

    def get(self, name, *, context=None, registry=None, policy=None):
        """مقدار ویژگی. رسمی فقط با دروازهٔ کامل؛ غیرآیین‌نامه‌ای برچسب‌دار؛ آزمایشی هرگز."""
        if name not in self.properties:
            raise NotVerified(f"ویژگی {name} برای گرید {self.grade} ثبت نشده است")
        return resolve_value(self._props[name], context, registry, policy)

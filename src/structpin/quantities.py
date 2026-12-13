"""تعریف خواص فولاد و مقطع بر پایهٔ سامانهٔ یکتای واحد (structpin.units).

این ماژول دیگر جدول واحد ندارد. کمیت‌ها و واحدها فقط در structpin/units.py تعریف می‌شوند؛ اینجا فقط
خواص (نام، کمیت، قلمرو، لازم یا اختیاری، معنای فیزیکی) تعریف می‌شوند. هیچ مقدار مصالح یا مقطعی در آن نیست.

- QUANTITIES و UNITS همان اشیای ثبت مرکزی‌اند (ارجاع، نه کپی).
- هیچ کمیت یا واحدی با خاصیت یکی نیست؛ سازگاری واحد با کمیت خاصیت در canonical_value بررسی می‌شود.
"""

from dataclasses import dataclass

from structpin.units import (  # noqa: F401  (بازصادرات برای سازگاری با کد موجود)
    BASE_DIMENSIONS, DIMENSIONLESS, FORCE, INTERVAL_OF, LENGTH, MASS, PRESSURE, REGISTRY, TEMPERATURE, TIME,
    Dimension, Quantity, Unit, UnitError, finite_number,
)

QUANTITIES = REGISTRY.quantities
UNITS = REGISTRY.units


class UnknownPropertyError(ValueError):
    """خاصیت ناشناخته: هیچ تعریف فیزیکی ندارد و نمی‌تواند وارد محاسبه شود."""


@dataclass(frozen=True)
class PropertyDef:
    prop_id: str
    quantity: str
    domain: str               # material | section | load_factor | load_effect | condition
    required: bool
    meaning: str              # معنای فیزیکی، نه مقدار


_PROPERTY_DEFS = [
    PropertyDef("Fy", "stress", "material", True, "تنش تسلیم"),
    PropertyDef("Fu", "stress", "material", True, "مقاومت کششی نهایی"),
    PropertyDef("E", "stress", "material", True, "مدول الاستیسیته"),
    PropertyDef("G", "stress", "material", True, "مدول برشی"),
    PropertyDef("density", "density", "material", True, "چگالی"),
    PropertyDef("nu", "dimensionless", "material", False, "نسبت پواسون"),
    PropertyDef("A", "area", "section", True, "سطح مقطع"),
    PropertyDef("Ix", "second_moment_of_area", "section", True, "ممان اینرسی حول محور قوی"),
    PropertyDef("Iy", "second_moment_of_area", "section", True, "ممان اینرسی حول محور ضعیف"),
    PropertyDef("Sx", "section_modulus", "section", True, "اساس مقطع الاستیک حول محور قوی"),
    PropertyDef("Sy", "section_modulus", "section", True, "اساس مقطع الاستیک حول محور ضعیف"),
    PropertyDef("Zx", "section_modulus", "section", True, "اساس مقطع پلاستیک حول محور قوی"),
    PropertyDef("Zy", "section_modulus", "section", True, "اساس مقطع پلاستیک حول محور ضعیف"),
    PropertyDef("rx", "length", "section", True, "شعاع ژیراسیون حول محور قوی"),
    PropertyDef("ry", "length", "section", True, "شعاع ژیراسیون حول محور ضعیف"),
    # J ثابت پیچشی است و بعدش همان ممان دوم سطح (L^4) است؛ واحدها مشترک‌اند، معنا در توضیح.
    PropertyDef("J", "second_moment_of_area", "section", True, "ثابت پیچشی سن‌ونان (بعد L^4)"),
    PropertyDef("Cw", "warping_constant", "section", True, "ثابت پیچشی کژشکلی"),
    PropertyDef("bf", "length", "section", True, "عرض بال"),
    PropertyDef("tf", "length", "section", True, "ضخامت بال"),
    PropertyDef("h", "length", "section", True, "ارتفاع جان"),
    PropertyDef("tw", "length", "section", True, "ضخامت جان"),
    PropertyDef("r_root", "length", "section", True, "شعاع گوشهٔ اتصال جان و بال"),
    PropertyDef("r_toe", "length", "section", True, "شعاع انتهای بال"),
    PropertyDef("load_factor", "dimensionless", "load_factor", True, "ضریب بدون بعد ترکیب بار"),
    # شرط کاربرد دما: دمای مطلق (K متعارف). اختیاری؛ هیچ حدی از آیین‌نامه در اینجا نیست.
    PropertyDef("temperature", "temperature", "condition", False, "دمای کاربرد (مطلق)"),
    # اثرهای بار: تعریف بعد و معنا، بدون هیچ مقدار. ورودی فرمول‌ها و ترکیب‌ها هستند، نه خاصیت مصالح.
    PropertyDef("axial_force", "force", "load_effect", True, "نیروی محوری"),
    PropertyDef("shear_force", "force", "load_effect", True, "نیروی برشی"),
    PropertyDef("bending_moment", "moment", "load_effect", True, "لنگر خمشی"),
]
PROPERTIES = {p.prop_id: p for p in _PROPERTY_DEFS}


def _self_check():
    """هر خاصیت باید کمیت شناخته و قلمرو معتبر داشته باشد."""
    for prop in PROPERTIES.values():
        if prop.quantity not in QUANTITIES:
            raise RuntimeError(f"کمیت ناشناخته برای {prop.prop_id}")
        if prop.domain not in ("material", "section", "load_factor", "load_effect", "condition"):
            raise RuntimeError(f"قلمرو نامعتبر برای {prop.prop_id}")


_self_check()


def unit(symbol):
    """واحد ثبت‌شده برای نماد یا نام جایگزین."""
    return REGISTRY.unit(symbol)


def property_def(prop_id):
    if not isinstance(prop_id, str) or prop_id not in PROPERTIES:
        raise UnknownPropertyError(f"خاصیت ناشناخته: {prop_id!r}")
    return PROPERTIES[prop_id]


def compatible(from_symbol, to_symbol):
    """سازگاری کمیتی و بعدی بر پایهٔ ثبت مرکزی."""
    return REGISTRY.compatible(from_symbol, to_symbol)


def convert(value, from_symbol, to_symbol):
    """تبدیل دقیق بین دو واحد هم‌کمیت (ثبت مرکزی)."""
    return REGISTRY.convert(value, from_symbol, to_symbol)


def canonical_value(prop_id, value, unit_symbol):
    """مقدار و واحد متعارف یک خاصیت. کمیت واحد باید با کمیت خاصیت یکی باشد.

    سازگاری بعدی به‌تنهایی کافی نیست: J و Ix هر دو L⁴ هستند، اما کمیت‌های جدا دارند؛ و
    کمیت هر خاصیت تعریف مستقل خودش است (معنای فیزیکی)."""
    prop = property_def(prop_id)
    quantity = REGISTRY.quantity_of(unit_symbol)
    if quantity.name != prop.quantity:
        raise UnitError(f"{prop_id} از کمیت {prop.quantity} است؛ واحد {unit_symbol} از کمیت {quantity.name}")
    canonical_quantity = QUANTITIES[prop.quantity]
    value, _ = REGISTRY.to_canonical(value, unit_symbol)
    return value, canonical_quantity.canonical


def canonical_tolerance(prop_id, tolerance, unit_symbol):
    """تواتر یک خاصیت در واحد متعارف آن. برای خاصیت با کمیت دمای مطلق، تواتر باید اختلاف دما باشد.

    دمای مطلق هرگز به‌عنوان تواتر پذیرفته نمی‌شود: ۱۰ °C به‌عنوان تواتر یعنی ۱۰ کلوین اختلاف،
    نه دمای ۱۰ درجه؛ این دو با هم تبدیل نمی‌شوند."""
    value = finite_number(tolerance, "تواتر")
    if value < 0:
        raise UnitError("تواتر نمی‌تواند منفی باشد")
    prop = property_def(prop_id)
    unit_quantity = REGISTRY.quantity_of(unit_symbol)
    expected = INTERVAL_OF.get(prop.quantity, prop.quantity)
    if unit_quantity.name != expected:
        raise UnitError(f"تواتر {prop_id} باید از کمیت {expected} باشد؛ واحد {unit_symbol} از کمیت {unit_quantity.name} است")
    canonical, _ = REGISTRY.to_canonical(value, unit_symbol)
    return canonical


def properties_in(domain, *, required_only=False):
    return tuple(p.prop_id for p in _PROPERTY_DEFS
                 if p.domain == domain and (p.required or not required_only))

"""سامانهٔ یکتای واحد و بعد (منبع واحد مرکزی).

این ماژول تنها تعریف واحد‌ها در STRUCTPIN است. هر ماژولی که به واحد نیاز دارد (کمیت‌های خاصیت فولاد
در quantities، فرمول‌های آیین‌نامه در codes/formulas، و دروازهٔ محاسبه) از همین ثبت استفاده می‌کند.
هیچ جدول واحد دیگری نباید تعریف شود؛ آزمون‌ها این را بررسی می‌کنند.

اصول:
- بعد با بردار توان روی چهار بُعد پایه M (جرم)، L (طول)، T (زمان)، Θ (دما) نمایش داده می‌شود.
- ضرایب تبدیل دقیقاً با Fraction نگه داشته می‌شوند. دماهای مطلق (درجه سلسیوس و فارنهایت) تبدیل
  آفین دارند؛ اختلاف دما (interval) خطی است. این دو کمیت جدا هستند و با هم مخلوط نمی‌شوند.
- شناسهٔ واحد همان نماد متعارف است و پایدار می‌ماند. نام‌های جایگزین (alias) فقط ورودی‌اند و هنگام
  ثبت در سند به شناسه تبدیل می‌شوند.
- هویت ثبت از راه هش قطعی تعریف‌ها به‌دست می‌آید؛ هر تغییر در تعریف، هویت را عوض می‌کند.
"""

import hashlib
import json
from dataclasses import dataclass
from fractions import Fraction

BASE_DIMENSIONS = ("M", "L", "T", "Theta")
REGISTRY_FORMAT = "structpin-unit-registry"
REGISTRY_VERSION = 1
# هویت معنایی ثبت: هر فیلدی که معنای فیزیکی را تغییر دهد (نماد، کمیت، ضریب، جابه‌جایی، کلاس آفین،
# مجموعهٔ نام‌های جایگزین) داخل آن است؛ ترتیب درج دیکشنری‌ها داخل آن نیست. نسخهٔ این طرح جداگانه ثبت می‌شود.
SEMANTIC_SCHEMA = "structpin-unit-semantics"
SEMANTIC_SCHEMA_VERSION = 1


class UnitError(ValueError):
    """واحد ناشناخته، ناسازگار با کمیت، یا تبدیل نامعتبر."""


def finite_number(value, where="مقدار"):
    """عدد متناهی غیربولی؛ هر دیگری خطای UnitError است."""
    import math
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise UnitError(f"{where} باید عدد متناهی باشد")
    try:
        finite = math.isfinite(value)
    except (OverflowError, TypeError, ValueError):
        finite = False
    if not finite:
        raise UnitError(f"{where} باید عدد متناهی باشد")
    return value


@dataclass(frozen=True)
class Dimension:
    M: int = 0
    L: int = 0
    T: int = 0
    Theta: int = 0

    def __mul__(self, other):
        return Dimension(self.M + other.M, self.L + other.L, self.T + other.T, self.Theta + other.Theta)

    def __truediv__(self, other):
        return Dimension(self.M - other.M, self.L - other.L, self.T - other.T, self.Theta - other.Theta)

    def __pow__(self, k):
        return Dimension(self.M * k, self.L * k, self.T * k, self.Theta * k)

    def as_tuple(self):
        return (self.M, self.L, self.T, self.Theta)

    def __str__(self):
        return f"M^{self.M} L^{self.L} T^{self.T} Θ^{self.Theta}"


DIMENSIONLESS = Dimension()
MASS = Dimension(M=1)
LENGTH = Dimension(L=1)
TIME = Dimension(T=1)
TEMPERATURE = Dimension(Theta=1)
FORCE = MASS * LENGTH / (TIME ** 2)
PRESSURE = FORCE / (LENGTH ** 2)


@dataclass(frozen=True)
class Unit:
    id: str                    # شناسهٔ پایدار = نماد متعارف
    quantity: str
    factor: Fraction           # ضریب خطی به واحد متعارف کمیت
    offset: Fraction = Fraction(0)   # جابه‌جایی آفین (فقط دمای مطلق)
    aliases: tuple = ()        # نام‌های ورودی؛ در سند ذخیره نمی‌شوند


@dataclass(frozen=True)
class Quantity:
    name: str
    dimension: Dimension
    canonical: str             # شناسهٔ واحد متعارف
    units: tuple               # شناسه‌های واحدهای این کمیت
    affine: bool = False       # آیا دمای مطلق است (تبدیل آفین)


# ---------- تعریف‌ها: تنها جدول واحد در کل سیستم ----------

def _q(name, dimension, canonical, units, affine):
    return Quantity(name, dimension, canonical, tuple(u.id for u in units), affine)


def _u(quantity, symbol, factor, offset="0", aliases=()):
    return Unit(symbol, quantity, Fraction(factor), Fraction(offset), tuple(aliases))


_QUANTITY_UNITS = {
    "stress": (PRESSURE, "Pa", [
        _u("stress", "Pa", "1"), _u("stress", "kPa", "1000"), _u("stress", "MPa", "1000000"),
        _u("stress", "GPa", "1000000000")]),
    "density": (MASS / (LENGTH ** 3), "kg/m3", [
        _u("density", "kg/m3", "1"), _u("density", "g/cm3", "1000")]),
    "length": (LENGTH, "m", [
        _u("length", "m", "1"), _u("length", "cm", "1/100"), _u("length", "mm", "1/1000")]),
    "area": (LENGTH ** 2, "m2", [
        _u("area", "m2", "1"), _u("area", "cm2", "1/10000"), _u("area", "mm2", "1/1000000")]),
    "second_moment_of_area": (LENGTH ** 4, "m4", [
        _u("second_moment_of_area", "m4", "1"), _u("second_moment_of_area", "cm4", "1/100000000"),
        _u("second_moment_of_area", "mm4", "1/1000000000000")]),
    "section_modulus": (LENGTH ** 3, "m3", [
        _u("section_modulus", "m3", "1"), _u("section_modulus", "cm3", "1/1000000"),
        _u("section_modulus", "mm3", "1/1000000000")]),
    "warping_constant": (LENGTH ** 6, "m6", [
        _u("warping_constant", "m6", "1"), _u("warping_constant", "mm6", "1/1000000000000000000")]),
    "force": (FORCE, "N", [
        _u("force", "N", "1"), _u("force", "kN", "1000"), _u("force", "MN", "1000000")]),
    "moment": (FORCE * LENGTH, "N.m", [
        _u("moment", "N.m", "1"), _u("moment", "kN.m", "1000"), _u("moment", "N.mm", "1/1000"),
        _u("moment", "kN.mm", "1")]),
    "mass": (MASS, "kg", [_u("mass", "kg", "1")]),
    "time": (TIME, "s", [_u("time", "s", "1")]),
    "dimensionless": (DIMENSIONLESS, "-", [
        _u("dimensionless", "-", "1", aliases=("dimensionless",))]),
    # دمای مطلق: تبدیل آفین. K متعارف است؛ °C = K − 273.15؛ °F = (F + 459.67)·5/9.
    "temperature": (TEMPERATURE, "K", [
        _u("temperature", "K", "1"),
        _u("temperature", "degC", "1", offset="27315/100"),
        _u("temperature", "degF", "5/9", offset="229835/900")], True),   # 459.67 × 5/9 به‌صورت کسر دقیق
    # اختلاف دما: خطی؛ هیچ جابه‌جایی ندارد. ΔK = ΔC؛ ΔF = 5/9 ΔK.
    "temperature_interval": (TEMPERATURE, "delta_K", [
        _u("temperature_interval", "delta_K", "1"),
        _u("temperature_interval", "delta_degC", "1"),
        _u("temperature_interval", "delta_degF", "5/9")]),
}


def _build_definitions():
    quantities = {}
    units = {}
    for name, entry in _QUANTITY_UNITS.items():
        dimension, canonical, unit_list = entry[0], entry[1], entry[2]
        affine = entry[3] if len(entry) > 3 else False
        quantities[name] = _q(name, dimension, canonical, unit_list, affine)
        for unit in unit_list:
            if unit.id in units:
                raise RuntimeError(f"شناسهٔ واحد تکراری: {unit.id}")
            units[unit.id] = unit
    return quantities, units


class UnitRegistry:
    """ثبت واحد. نمونهٔ یکتای REGISTRY در همین ماژول است."""

    def __init__(self, quantities, units):
        self.quantities = dict(quantities)
        self.units = dict(units)
        self._index = {}
        for unit in self.units.values():
            for name in (unit.id,) + unit.aliases:
                if name in self._index and self._index[name] != unit.id:
                    raise RuntimeError(f"نام واحد تکراری یا برخورد نام: {name!r}")
                self._index[name] = unit.id
        self._self_check()

    def _self_check(self):
        for quantity in self.quantities.values():
            canonical = self.units.get(quantity.canonical)
            if canonical is None or canonical.quantity != quantity.name:
                raise RuntimeError(f"واحد متعارف کمیت {quantity.name} نامعتبر است")
            if canonical.factor != 1 or canonical.offset != 0:
                raise RuntimeError(f"واحد متعارف {quantity.canonical} باید ضریب ۱ و جابه‌جایی ۰ باشد")
            for unit_id in quantity.units:
                if self.units[unit_id].quantity != quantity.name:
                    raise RuntimeError(f"واحد {unit_id} به کمیت {quantity.name} تعلق ندارد")
        for unit in self.units.values():
            if unit.quantity not in self.quantities:
                raise RuntimeError(f"کمیت ناشناخته برای واحد {unit.id}")
            if unit.factor <= 0:
                raise RuntimeError(f"ضریب واحد {unit.id} باید مثبت باشد")
            if unit.offset != 0 and not self.quantities[unit.quantity].affine:
                raise RuntimeError(f"جابه‌جایی فقط برای دمای مطلق مجاز است: {unit.id}")

    # ---------- دسترسی ----------
    def resolve(self, text):
        """شناسهٔ واحد برای نماد یا نام جایگزین. ناشناخته خطا می‌دهد."""
        if not isinstance(text, str) or text not in self._index:
            raise UnitError(f"واحد ناشناخته: {text!r}")
        return self._index[text]

    def unit(self, text):
        return self.units[self.resolve(text)]

    def quantity_of(self, text):
        return self.quantities[self.unit(text).quantity]

    def dimension(self, text):
        return self.quantity_of(text).dimension

    def canonical(self, quantity_name):
        return self.quantities[quantity_name].canonical

    def compatible(self, a, b):
        """سازگاری بعدی و کمیتی: هر دو کمیت یکی باشند (بعد لازم است اما کافی نیست)."""
        ua, ub = self.unit(a), self.unit(b)
        return ua.quantity == ub.quantity and self.quantities[ua.quantity].dimension == \
            self.quantities[ub.quantity].dimension

    # ---------- تبدیل ----------
    @staticmethod
    def _finite(value):
        return finite_number(value)

    def to_canonical(self, value, text):
        """مقدار متعارف (دقیق) یک مقدار در واحد داده‌شده."""
        value = self._finite(value)
        unit = self.unit(text)
        exact = Fraction(value) * unit.factor + unit.offset
        return float(exact), self.canonical(unit.quantity)

    def convert(self, value, from_text, to_text):
        """تبدیل دقیق بین دو واحد هم‌کمیت. تبدیل بین کمیت‌های متفاوت (مثلاً دمای مطلق و اختلاف) خطاست."""
        value = self._finite(value)
        src, dst = self.unit(from_text), self.unit(to_text)
        if not self.compatible(from_text, to_text):
            raise UnitError(f"تبدیل ناسازگار: {from_text} به {to_text}")
        canonical = Fraction(value) * src.factor + src.offset
        return float((canonical - dst.offset) / dst.factor)

    # ---------- سند و هویت ----------
    def document(self):
        """نمای قطعی و مرتب از هویت معنایی ثبت. همهٔ فیلدهای معنادار شامل نام‌های جایگزین هستند.

        ترتیب با مرتب‌سازی بر پایهٔ شناسه تعیین می‌شود (مستقل از ترتیب درج). هیچ فراداده‌ای برای نمایش
        در ثبت وجود ندارد که از هویت حذف شده باشد.
        """
        return {
            "schema": SEMANTIC_SCHEMA,
            "schema_version": SEMANTIC_SCHEMA_VERSION,
            "format": REGISTRY_FORMAT,
            "format_version": REGISTRY_VERSION,
            "base_dimensions": list(BASE_DIMENSIONS),
            "quantities": [
                {"name": q.name, "dimension": list(q.dimension.as_tuple()), "canonical": q.canonical,
                 "affine": q.affine, "units": sorted(q.units)}
                for q in sorted(self.quantities.values(), key=lambda x: x.name)],
            "units": [
                {"id": u.id, "quantity": u.quantity, "factor": str(u.factor), "offset": str(u.offset),
                 "aliases": sorted(u.aliases)}
                for u in sorted(self.units.values(), key=lambda x: x.id)],
        }

    def serialise(self):
        return json.dumps(self.document(), ensure_ascii=False, sort_keys=True, separators=(",", ":"))

    def digest(self):
        """هش هویت معنایی ثبت (SHA-256 روی سند قطعی)."""
        return hashlib.sha256(self.serialise().encode("utf-8")).hexdigest()

    def identity(self):
        """زوج هویتی که پین‌ها و snapshot ها ثبت می‌کنند: طرح و هش معنایی."""
        return {"schema": SEMANTIC_SCHEMA, "schema_version": SEMANTIC_SCHEMA_VERSION, "sha256": self.digest()}


# کمیت دمای مطلق و همتای اختلاف آن؛ تواتر یک دما باید از همتای اختلاف باشد.
INTERVAL_OF = {"temperature": "temperature_interval"}

QUANTITIES_DEF, UNITS_DEF = _build_definitions()
REGISTRY = UnitRegistry(QUANTITIES_DEF, UNITS_DEF)

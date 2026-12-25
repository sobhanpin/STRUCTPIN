"""دروازهٔ محاسبه (G-09) و مقادیر متصل به آیین‌نامه (G-04).

تنها راه‌های ورود مقدار آیین‌نامه‌ای یا فرمول به محاسبه از این ماژول می‌گذرند:

- BoundValue فقط با bind_official / bind_non_code / bind_synthetic ساخته می‌شود؛ سازندهٔ مستقیم
  خطای TypeError می‌دهد و dataclasses.replace نیز نمی‌تواند مبدأ را جعل کند.
- مقدار رسمی (OFFICIAL) فقط از پارامتر Verified و غیرآزمایشی یک ویرایش pin شده ساخته می‌شود و
  در هر استفاده دوباره با زمینه، pin، هش داده، هش منبع، و هویت ویرایش سنجیده می‌شود.
- مقدار کاربر، سازنده، یا ثابت فیزیکی (NON-CODE) بدون دروازه قابل خواندن است، اما برچسب
  غیرآیین‌نامه‌ای دارد و هرگز به‌عنوان رسمی پذیرفته نمی‌شود؛ بررسی‌های آیین‌نامه‌ای با
  require_official آن‌ها را رد می‌کنند.
- مقدار آزمایشی (SYNTHETIC) هرگز در محاسبه به کار نمی‌رود.
- فرمول فقط از evaluate_formula_gated اجرا می‌شود؛ ارزیابی خام به‌صورت داخلی مانده است.
- نتیجهٔ کنترل و محاسبه، سابقهٔ قطعی (CalculationProvenance) شامل ویرایش، هش‌ها، فرمول‌ها،
  تأییدها، snapshot، و هویت موتور را حمل می‌کند.

این ماژول هیچ مقرره، ضریب، یا مقدار رسمی ندارد. ساختار آماده است؛ داده‌های رسمی هنوز وارد نشده‌اند.
"""

import dataclasses
import hashlib
import hmac
import json
import math
import os
from dataclasses import dataclass, field
from enum import Enum

from structpin.codes.approvals import SCOPE_PIN
from structpin.codes.formulas import SYNTHETIC_PREFIX, _evaluate_formula_unchecked, formula_digest
from structpin.codes.errors import RegistryError
from structpin.codes.project import CodeSnapshot, ProjectCodePolicy
from structpin.codes.steel_catalogue import value_key
from structpin.codes.records import edition_sha256, sha256_text, strict_json
from structpin.codes.registry import CodeRegistry
from structpin.codes.states import VerificationStatus
from structpin.design.steel.interfaces import GATE_ACTIVE, CapacityResult, DesignContext, NotVerified
from structpin.engine_identity import SOURCE_TREE, current_engine
from structpin.quantities import (
    UnitError, canonical_tolerance, canonical_value, compatible, convert, property_def,
)
from structpin.units import REGISTRY


class PropertyOrigin(Enum):
    OFFICIAL = "official"            # پارامتر Verified یک ویرایش pin شده؛ تنها منبع کنترل آیین‌نامه‌ای
    USER = "user"                    # ورودی پروژه؛ غیرآیین‌نامه‌ای
    MANUFACTURER = "manufacturer"    # داده سازنده؛ غیرآیین‌نامه‌ای و غیررسمی
    PHYSICAL = "physical_constant"   # ثابت تعریفی؛ غیرآیین‌نامه‌ای
    SYNTHETIC = "synthetic"          # داده آزمایشی؛ هرگز در محاسبه نیست


_NON_CODE_ORIGINS = (PropertyOrigin.USER, PropertyOrigin.MANUFACTURER, PropertyOrigin.PHYSICAL)
_TOKEN = object()


def _finite_number(value, where):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{where} باید عدد متناهی باشد")
    try:
        converted = float(value)
    except (OverflowError, TypeError, ValueError) as exc:
        raise ValueError(f"{where} باید عدد متناهی باشد") from exc
    if not math.isfinite(converted):
        raise ValueError(f"{where} باید عدد متناهی باشد")
    return converted


def _conditions(triples):
    """شرط کاربرد: (کلید، مقدار، واحد). کلید باید شرط تعریف‌شده باشد؛ مقدار به واحد متعارف تبدیل می‌شود.

    شکل قدیمی دوتایی (بدون واحد) پذیرفته نمی‌شود: یک مقدار بدون بعد نمی‌تواند شرط دما را بسنجد."""
    out = []
    for item in triples:
        if not isinstance(item, (tuple, list)) or len(item) != len(("کلید", "مقدار", "واحد")):
            raise ValueError("شرط کاربرد باید سه‌تایی (کلید، مقدار، واحد) باشد؛ شکل بدون واحد پذیرفته نیست")
        key, value, unit_text = item
        definition = property_def(key)
        if definition.domain != "condition":
            raise ValueError(f"{key!r} شرط کاربرد تعریف‌شده نیست")
        canon, canon_unit = canonical_value(key, value, unit_text)
        out.append((key, canon, canon_unit))
    return tuple(sorted(out))


@dataclass(frozen=True)
class BoundValue:
    """مقدار ویژگی با مبدأ، واحد، شرط کاربرد، تواتر خطا، و اتصال به ویرایش."""
    name: str
    value: float                  # مقدار متعارف (SI) پس از تبدیل دقیق
    unit: str                     # واحد متعارف کمیت خاصیت
    origin: PropertyOrigin
    label: str                    # شرح مبدأ؛ ادعای رسمی نیست مگر origin=OFFICIAL
    quantity: str = ""            # کمیت فیزیکی خاصیت (از تعریف)
    input_value: float = 0.0      # مقدار ورودی پیش از تبدیل، برای حسابرسی
    input_unit: str = ""          # واحد ورودی پیش از تبدیل
    code_id: str = ""
    edition_id: str = ""
    identity_sha256: str = ""
    data_sha256: str = ""
    source_sha256: str = ""
    parameter_id: str = ""
    conditions: tuple = ()        # ((کلید، مقدار متعارف، واحد متعارف), ...) مثلاً دمای کاربرد؛ مرتب و قطعی
    tolerance: float = 0.0
    _origin_token: object = field(default=None, init=False, repr=False, compare=False)

    def __post_init__(self):
        if self._origin_token is not _TOKEN:
            raise TypeError("BoundValue فقط از طریق bind_official / bind_non_code / bind_synthetic ساخته می‌شود")
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("نام ویژگی لازم است")
        if not isinstance(self.origin, PropertyOrigin):
            raise ValueError("مبدأ ویژگی نامعتبر است")
        if not isinstance(self.label, str) or not self.label.strip():
            raise ValueError("برچسب مبدأ لازم است")
        # تعریف فیزیکی: خاصیت باید شناخته باشد و مقدار متعارف باید بعد کمیت خودش را داشته باشد
        definition = property_def(self.name)
        if self.quantity != definition.quantity or self.unit != canonical_unit_of(definition.quantity):
            raise UnitError(f"{self.name}: کمیت یا واحد متعارف با تعریف فیزیکی همخوان نیست")
        validate_bound_state(self)
        object.__setattr__(self, "tolerance", _finite_number(self.tolerance, "تواتر"))
        if self.tolerance < 0:
            raise ValueError("تواتر نمی‌تواند منفی باشد")
        if self.origin is PropertyOrigin.OFFICIAL:
            for field_name in ("code_id", "edition_id", "identity_sha256", "data_sha256", "source_sha256",
                               "parameter_id"):
                if not getattr(self, field_name):
                    raise ValueError(f"مقدار رسمی بدون {field_name} پذیرفته نیست")

    def __reduce_ex__(self, protocol):
        raise TypeError("BoundValue را نمی‌توان کپی یا سریال کرد؛ تنها راه ساخت، کارخانهٔ اعتبارسنجی‌کننده است")

    def __copy__(self):
        raise TypeError("BoundValue قابل کپی نیست؛ دوباره از کارخانه بسازید")

    def __deepcopy__(self, memo):
        raise TypeError("BoundValue قابل کپی عمیق نیست؛ دوباره از کارخانه بسازید")

    def as_dict(self):
        return {"name": self.name, "value": self.value, "unit": self.unit, "quantity": self.quantity,
                "input_value": self.input_value, "input_unit": self.input_unit, "origin": self.origin.value,
                "label": self.label, "code_id": self.code_id, "edition_id": self.edition_id,
                "identity_sha256": self.identity_sha256, "data_sha256": self.data_sha256,
                "source_sha256": self.source_sha256, "parameter_id": self.parameter_id,
                "conditions": [list(c) for c in self.conditions], "tolerance": self.tolerance}


def _make(**kwargs):
    bound = object.__new__(BoundValue)
    for name, value in kwargs.items():
        object.__setattr__(bound, name, value)
    object.__setattr__(bound, "_origin_token", _TOKEN)
    bound.__post_init__()
    return bound


class SnapshotBlockError(ValueError):
    """بلوک snapshot تعبیه‌شده در فایل پروژه معتبر نیست. پیام برای کاربر و قابل اقدام است."""


def parse_snapshot_block(block):
    """ورودی مجاز سرویس‌ها برای اعتبارسنجی بلوک snapshot تعبیه‌شده (G-09، مرز S1).

    سرویس‌ها فقط از گیت محاسبه ایمپورت می‌کنند؛ این تابع تنها راه رسیدن به پارسر کانونی ``CodeSnapshot.from_dict``
    از بیرون بسته‌های کد است. نتیجهٔ موفق **اعتماد یا مجوز نیست**: بررسی pin، تأیید، هویت ثبت واحد و گیت
    محاسبه همچنان جداگانه و پیش از هر محاسبه اجرا می‌شوند.

    قواعد: بلوک باید دیکشنری باشد؛ پارسر کانونی باید بپذیرد (کلیدهای ناشناخته، طرح یا نسخهٔ هویت واحد
    پشتیبانی‌نشده، و هش‌های نامعتبر رد می‌شوند)؛ و بازتولید کانونی باید **دقیقاً** همان محتوا را بدهد؛ یعنی
    بلوک غیرکانونی (مثلاً فیلدی که پارسر آن را نادیده می‌گیرد) پذیرفته نمی‌شود. هیچ بلوکی بازنویسی نمی‌شود.
    """
    if not isinstance(block, dict):
        raise SnapshotBlockError("بلوک snapshot باید شیء JSON باشد")
    try:
        snapshot = CodeSnapshot.from_dict(block)
    except RegistryError as exc:
        raise SnapshotBlockError(str(exc)) from exc
    if snapshot.as_dict() != block:
        raise SnapshotBlockError(
            "بلوک snapshot با بازتولید کانونی آن همخوان نیست (فیلد ناشناخته یا غیرکانونی)؛ فایل احتمالاً دستکاری یا ناسازگار است")
    return snapshot


def require_code_context(context, registry, policy):
    """دروازهٔ اصلی: زمینه، رجیستری، و pin پروژه باید همه با هم معتبر و همخوان باشند. ویرایش را برمی‌گرداند."""
    if not isinstance(context, DesignContext):
        raise NotVerified("زمینهٔ طراحی معتبر نیست؛ محاسبهٔ آیین‌نامه‌ای بدون DesignContext ممکن نیست")
    if not isinstance(registry, CodeRegistry):
        raise NotVerified("رجیستری آیین‌نامه معتبر نیست")
    if not isinstance(policy, ProjectCodePolicy):
        raise NotVerified("pin پروژه معتبر نیست؛ محاسبهٔ آیین‌نامه‌ای بدون pin ممکن نیست")
    ed = context.require_verified(registry)
    if policy.pins.get(context.code_id) != context.edition_id:
        raise NotVerified("زمینه با pin فعلی پروژه همخوان نیست (منسوخ شده)")
    if policy.pin_approvals.get(context.code_id) != context.pin_approval_id:
        raise NotVerified("تأیید pin زمینه با تأیید فعلی پروژه یکی نیست (منسوخ شده)")
    if policy.date_basis != context.date_basis:
        raise NotVerified("تاریخ مبنای زمینه با تاریخ مبنای فعلی پروژه یکی نیست")
    problems = policy.code_pin_problems(registry, context.code_id)
    if problems:
        raise NotVerified("pin پروژه معتبر نیست: " + "؛ ".join(problems))
    return ed


def validate_bound_state(bound):
    """بازبینی کامل حالت یک مقدار: تعریف، بعد، متناهی بودن، و همخوانی ورودی با مقدار متعارف.

    این تابع هم در سازنده، هم در ذخیره‌سازی روی مصالح و مقطع، و هم در هر استفاده در محاسبه صدا زده می‌شود.
    """
    definition = property_def(bound.name)
    if bound.quantity != definition.quantity or bound.unit != canonical_unit_of(definition.quantity):
        raise UnitError(f"{bound.name}: کمیت یا واحد متعارف با تعریف فیزیکی همخوان نیست")
    canon, canon_unit = canonical_value(bound.name, bound.value, bound.unit)
    audit_canon, audit_unit = canonical_value(bound.name, bound.input_value, bound.input_unit)
    if (canon, canon_unit) != (audit_canon, audit_unit):
        raise UnitError(f"{bound.name}: ورودی حسابرسی با مقدار متعارف همخوان نیست")
    return True


@dataclass(frozen=True)
class PropertyView:
    """توصیف یک ویژگی بدون مقدار عددی. خواندن مقدار فقط از طریق دروازه (get) ممکن است."""
    name: str
    origin: str
    quantity: str
    unit: str
    label: str
    code_id: str
    edition_id: str


def describe(bound):
    return PropertyView(name=bound.name, origin=bound.origin.value, quantity=bound.quantity, unit=bound.unit,
                        label=bound.label, code_id=bound.code_id, edition_id=bound.edition_id)


def canonical_unit_of(quantity_name):
    """واحد متعارف کمیت از ثبت مرکزی واحد (همان منبعی که فرمول‌ها و خواص استفاده می‌کنند)."""
    return REGISTRY.canonical(quantity_name)


def _converted(name, value, unit, tolerance):
    """تبدیل دقیق مقدار و تواتر به واحد متعارف. ناسازگاری بعد یا نام ناشناخته خطا می‌دهد."""
    canon, canon_unit = canonical_value(name, value, unit)
    tol = canonical_tolerance(name, tolerance, unit)
    return canon, canon_unit, tol, property_def(name).quantity


def bind_official(context, registry, policy, *, name, param_id, conditions=(), tolerance=0.0, catalogue_entry=None):
    """مقدار رسمی از پارامتر Verified ویرایش pin شده. بدون دروازه ساخته نمی‌شود.

    ``catalogue_entry`` فقط برای پل کاتالوگ (G-04، P1-4/P1-5): کلید پارامتر باید دقیقاً ``entry/name`` باشد؛
    بدون آن، هویت قدیمی (param_id == name) بدون تغییر اجرا می‌شود.
    """
    ed = require_code_context(context, registry, policy)
    if catalogue_entry is None:
        expected_key = name
    else:
        expected_key = value_key(catalogue_entry, name)
    if param_id != expected_key:
        # هویت: پارامتر فقط با نام خاصیتی که نمایندهٔ آن است متصل می‌شود؛ پارامتر تسلیم نمی‌تواند مقاومت نهایی شود
        raise NotVerified(f"پارامتر {param_id!r} نمایندهٔ خاصیت {name!r} نیست؛ اتصال رسمی باید هم‌نام باشد")
    if param_id not in ed.parameters:
        raise NotVerified(f"پارامتر {param_id!r} در ویرایش {ed.edition_id} نیست")
    param = ed.parameters[param_id]
    if param.is_test_data or param.verification != VerificationStatus.VERIFIED:
        raise NotVerified(f"پارامتر {param_id!r} رسمی و Verified نیست")
    value, canon_unit, tol, quantity = _converted(name, param.value, param.unit, tolerance)
    return _make(name=name, value=value, unit=canon_unit, quantity=quantity, input_value=param.value,
                 input_unit=param.unit, origin=PropertyOrigin.OFFICIAL,
                 label=f"{param_id} از ویرایش {ed.edition_id}", code_id=ed.code_id, edition_id=ed.edition_id,
                 identity_sha256=edition_sha256(ed), data_sha256=ed.data_sha256,
                 source_sha256=ed.source.file_sha256, parameter_id=param_id,
                 conditions=_conditions(conditions), tolerance=tol)


def bind_non_code(*, name, value, unit, origin, label, conditions=(), tolerance=0.0):
    """ورودی غیرآیین‌نامه‌ای: کاربر، سازنده، یا ثابت تعریفی. هرگز رسمی نیست؛ بعد هم بررسی می‌شود."""
    if origin not in _NON_CODE_ORIGINS:
        raise ValueError("bind_non_code فقط برای مبدأ غیرآیین‌نامه‌ای است")
    canon, canon_unit, tol, quantity = _converted(name, value, unit, tolerance)
    return _make(name=name, value=canon, unit=canon_unit, quantity=quantity, input_value=value,
                 input_unit=unit, origin=origin, label=label, conditions=_conditions(conditions), tolerance=tol)


def bind_synthetic(*, name, value, unit, label, conditions=()):
    """داده آزمایشی: برچسب مبدأ باید با پیشوند synthetic. شروع شود؛ هرگز در محاسبه پذیرفته نمی‌شود.

    نشانگر آزمایشی در برچسب مبدأ است (نه نام ویژگی)، تا نام ویژگی‌های یک مقطع بدون تغییر بماند.
    """
    if not isinstance(label, str) or not label.startswith(SYNTHETIC_PREFIX):
        raise ValueError("برچسب داده آزمایشی باید با پیشوند synthetic. شروع شود")
    canon, canon_unit, tol, quantity = _converted(name, value, unit, 0.0)
    return _make(name=name, value=canon, unit=canon_unit, quantity=quantity, input_value=value,
                 input_unit=unit, origin=PropertyOrigin.SYNTHETIC, label=label,
                 conditions=_conditions(conditions))


def resolve_value(bound, context, registry, policy):
    """مقدار قابل استفاده در محاسبه. OFFICIAL از دروازه می‌گذرد؛ غیرآیین‌نامه‌ای برچسب‌دار برمی‌گردد."""
    if not isinstance(bound, BoundValue):
        raise NotVerified("ورودی بدون اتصال به آیین‌نامه یا منبع پذیرفته نیست")
    if bound.origin is PropertyOrigin.SYNTHETIC:
        raise NotVerified(f"داده آزمایشی {bound.name!r} هرگز در محاسبه به کار نمی‌رود")
    try:
        validate_bound_state(bound)                               # بازبینی بعد و حسابرسی در لحظهٔ استفاده
    except (UnitError, ValueError) as exc:
        raise NotVerified(f"{bound.name}: حالت مقدار نامعتبر است: {exc}") from exc
    if bound.origin is not PropertyOrigin.OFFICIAL:
        return bound.value
    ed = require_code_context(context, registry, policy)
    if bound.code_id != context.code_id or bound.edition_id != context.edition_id:
        raise NotVerified(f"{bound.name}: مقدار متعلق به ویرایش دیگری است ({bound.edition_id})")
    if (bound.identity_sha256 != edition_sha256(ed) or bound.data_sha256 != ed.data_sha256
            or bound.source_sha256 != ed.source.file_sha256):
        raise NotVerified(f"{bound.name}: مقدار پس از تغییر ویرایش منسوخ شده است")
    param = ed.parameters.get(bound.parameter_id)
    if param is None or param.verification != VerificationStatus.VERIFIED:
        raise NotVerified(f"{bound.name}: پارامتر مبنا دیگر Verified نیست")
    try:
        canon, canon_unit = canonical_value(bound.name, param.value, param.unit)
    except (UnitError, ValueError) as exc:
        raise NotVerified(f"{bound.name}: واحد پارامتر مبنا با بعد خاصیت همخوان نیست: {exc}") from exc
    if canon != bound.value or canon_unit != bound.unit:
        raise NotVerified(f"{bound.name}: مقدار یا واحد پارامتر مبنا تغییر کرده است")
    return bound.value


def stored_bound(store, name):
    """BoundValue ثبت‌شدهٔ یک ویژگی از مخزن مقطع یا گرید (Stage 2). فقط دروازه به مخزن داخلی دسترسی دارد.

    مقدار حل نمی‌شود؛ حل و بررسی رسمیت فقط داخل ``run_capacity_check`` و ``resolve_value`` انجام می‌شود.
    """
    if name not in store.properties:
        raise NotVerified(f"ویژگی {name} در مخزن ثبت نشده است")
    return store._props[name]


def require_official(bounds, context, registry, policy):
    """بررسی آیین‌نامه‌ای: همهٔ ورودی‌ها باید رسمی و از دروازه گذشته باشند."""
    values = {}
    for b in bounds:
        if not isinstance(b, BoundValue) or b.origin is not PropertyOrigin.OFFICIAL:
            name = getattr(b, "name", "?")
            raise NotVerified(f"ویژگی {name!r} برای کنترل آیین‌نامه‌ای باید رسمی باشد")
        values[b.name] = resolve_value(b, context, registry, policy)
    return values


def require_single_edition(bounds):
    """یک مقطع نمی‌تواند خواص رسمی از ویرایش‌های مختلف داشته باشد (G-04)."""
    keys = {(b.code_id, b.edition_id, b.identity_sha256, b.data_sha256, b.source_sha256)
            for b in bounds if b.origin is PropertyOrigin.OFFICIAL}
    if len(keys) > 1:
        raise NotVerified("خواص رسمی از ویرایش‌های مختلف در یک محاسبه مخلوط شده‌اند")


@dataclass(frozen=True)
class CalculationProvenance:
    """سابقهٔ قطعی: با همین ورودی‌ها و همین موتور، همین digest تولید می‌شود."""
    digest: str
    payload_json: str

    def as_dict(self):
        return json.loads(self.payload_json)


def calculation_provenance(context, registry, policy, *, bounds=(), formula_ids=()):
    ed = require_code_context(context, registry, policy)
    engine = current_engine()
    formulas = []
    for fid in sorted(formula_ids):
        formulas.append([fid, formula_digest(ed.formulas[fid])])
    payload = {
        "unit_registry_sha256": REGISTRY.digest(),
        "code_id": ed.code_id,
        "edition_id": ed.edition_id,
        "edition_identity_sha256": edition_sha256(ed),
        "data_sha256": ed.data_sha256,
        "source_sha256": ed.source.file_sha256,
        "date_basis": policy.date_basis,
        "pin_approval_id": context.pin_approval_id,
        "activation_approval_id": registry.activation_approval(context.code_id, context.edition_id) or "",
        "snapshot_digest": policy.authoritative_snapshot(registry).digest(),
        "engine_version": engine.version,
        "engine_source_sha256": engine.source_sha256,
        "bounded_values": [b.as_dict() for b in sorted(bounds, key=lambda x: x.name)],
        "formulas": formulas,
    }
    if engine.source != SOURCE_TREE:
        # هویت غیرتوسعه باید در payload برچسب بخورد؛ payload توسعه بدون تغییر می‌ماند
        payload["engine_source"] = engine.source
    text = strict_json(payload)
    return CalculationProvenance(digest=sha256_text(text), payload_json=text)


# کلید مهر فقط در حافظهٔ همین فرایند است؛ هرگز ذخیره یا منتقل نمی‌شود. بنابراین مهر یک نتیجه را
# فقط همین فرایند می‌تواند بسازد. این تضمین درون‌فرایندی است، نه در برابر کد مخرب هم‌فرایند.
_SEAL_KEY = os.urandom(hashlib.sha256().digest_size)     # طول کلید = اندازهٔ خروجی SHA-256


def _result_seal(result):
    """مهر HMAC روی همهٔ فیلدهای نتیجه (به‌جز مهر) و دیجست سابقه: تغییر هر فیلد مهر را باطل می‌کند."""
    if not isinstance(result.provenance, CalculationProvenance):
        raise NotVerified("سابقهٔ محاسبه برای مهرزنی وجود ندارد")
    body = {}
    for f in dataclasses.fields(result):
        if f.name in ("provenance", "gate_seal"):
            continue
        value = getattr(result, f.name)
        body[f.name] = list(value) if isinstance(value, tuple) else value
    body["provenance_digest"] = result.provenance.digest
    text = strict_json(body)
    return hmac.new(_SEAL_KEY, text.encode("utf-8"), hashlib.sha256).hexdigest()


def verify_gated_result(result):
    """بررسی اصالت یک نتیجه: سابقه با متن خودش همخوان، و مهر دروازه درست. هر نتیجهٔ دیگری رد می‌شود."""
    if not isinstance(result, CapacityResult):
        raise NotVerified("نتیجهٔ ظرفیت معتبر نیست")
    if not isinstance(result.provenance, CalculationProvenance):
        raise NotVerified("نتیجه سابقهٔ دروازه ندارد")
    if hashlib.sha256(result.provenance.payload_json.encode("utf-8")).hexdigest() != result.provenance.digest:
        raise NotVerified("سابقهٔ محاسبه با دیجست خودش همخوان نیست")
    if not result.gate_seal or not hmac.compare_digest(result.gate_seal, _result_seal(result)):
        raise NotVerified("نتیجه مهر دروازهٔ محاسبه ندارد یا تغییر کرده است")
    return True


def run_capacity_check(module, member, demand, context, registry, policy, *, bounds=()):
    """نقطهٔ ورود کنترل ظرفیت: دروازه، بررسی خواص رسمی، فرمول‌ها، و سابقهٔ قطعی."""
    require_code_context(context, registry, policy)
    require_single_edition(bounds)
    require_official(bounds, context, registry, policy)
    token = GATE_ACTIVE.set(True)
    try:
        result = module.check(member, demand, context, registry)
    finally:
        GATE_ACTIVE.reset(token)
    if not isinstance(result, CapacityResult):
        raise NotVerified("ماژول ظرفیت نتیجهٔ معتبر برنگردانده است")
    result.require_formulas(context, registry, policy=policy)
    provenance = calculation_provenance(context, registry, policy, bounds=bounds,
                                        formula_ids=result.formula_ids)
    sealed = dataclasses.replace(result, provenance=provenance, gate_seal="")
    return dataclasses.replace(sealed, gate_seal=_result_seal(sealed))


def formula_inputs(formula, values, context, registry, policy):
    """ورودی‌های فرمول: هر متغیر باید مقدار متصل (BoundValue) با بعد سازگار باشد؛ تبدیل دقیق به واحد متغیر.

    مقدار خام پذیرفته نمی‌شود: عدد بدون واحد نمی‌تواند بعد فرمول را تضمین کند.
    """
    names = {v.name for v in formula.variables}
    extra = set(values) - names
    if extra:
        raise NotVerified(f"ورودی‌های ناشناخته برای فرمول: {sorted(extra)}")
    converted = {}
    for var in formula.variables:
        if var.name not in values:
            raise NotVerified(f"ورودی {var.name!r} داده نشده است")
        bound = values[var.name]
        if not isinstance(bound, BoundValue):
            raise NotVerified(f"ورودی {var.name!r} باید مقدار متصل باشد، نه عدد خام")
        if GATE_ACTIVE.get() and bound.origin is not PropertyOrigin.OFFICIAL:
            # در حین بررسی ظرفیت فقط خواص رسمی ورودی فرمول آیین‌نامه‌ای می‌شوند (بستن دور زدن از درون ماژول)
            raise NotVerified(f"ورودی {var.name!r} با مبدأ {bound.origin.value!r} در بررسی ظرفیت مجاز نیست؛ فقط خاصیت رسمی")
        canonical = resolve_value(bound, context, registry, policy)
        if not compatible(bound.unit, var.unit):
            raise NotVerified(f"بعد ورودی {var.name!r} ({bound.unit}) با واحد متغیر ({var.unit}) سازگار نیست")
        converted[var.name] = convert(canonical, bound.unit, var.unit)
    return converted


def evaluate_formula_gated(context, registry, policy, formula_id, values):
    """تنها راه ارزیابی فرمول. فرمول باید ثبت، بازبینی، در زمینهٔ pin آماده باشد، و ورودی‌ها بعد درست داشته باشند."""
    ed = require_code_context(context, registry, policy)
    problems = registry.formula_problems(context.code_id, context.edition_id, formula_id, policy=policy)
    if problems:
        raise NotVerified(f"فرمول {formula_id!r} برای محاسبه آماده نیست: " + "؛ ".join(problems))
    formula = ed.formulas[formula_id]
    numbers = formula_inputs(formula, values, context, registry, policy)
    value = _evaluate_formula_unchecked(formula, numbers)
    provenance = calculation_provenance(context, registry, policy,
                                        bounds=tuple(values[v.name] for v in formula.variables),
                                        formula_ids=(formula_id,))
    return value, provenance

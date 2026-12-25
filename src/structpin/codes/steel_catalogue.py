"""کاتالوگ‌های مالک P1-4 (مقاطع نورد‌شده) و P1-5 (گریدهای فولاد) — بارگذاری فقط از مدخل تأییدشدهٔ محلی.

قواعد این ماژول (بدون هیچ داده یا مقرره‌ای از منابع رسمی):

1. **شِمای سند** از تعریف‌های خواص (`quantities.PROPERTIES`) مشتق می‌شود، نه از فهرستی تایپ‌شده: خواص لازم هر
   نوع همان خواص لازم محاسبات‌اند. ماتریس مالک (بخش ۷) همین خواص را خواسته است.
2. **گیت:** سندی بارگذاری نمی‌شود مگر مدخل متناظر در کاتالوگ مالک وضعیت ``TrustedLocally`` داشته باشد
   (`catalogue.assess`). وضعیت محلی اصالت رسمی ناشر را ثابت نمی‌کند؛ این محدودیت در خود گزارش ثبت است.
3. **سازگاری:** مقادیر سند باید دقیقاً با پارامترهای ویرایش تأییدشدهٔ متناظر یکی باشند؛ هیچ مقداری بازنویسی،
   گرد یا نرمال نمی‌شود.
4. **کلید ذخیره‌سازی:** چون هر ویرایش رجیستری پارامتر با شناسهٔ یکتا دارد و هر مدخل کاتالوگ خواص هم‌نام دارد،
   مقدار خاصیت یک مدخل در ویرایش با کلید ``"<entry_id>/<property_id>"`` ذخیره می‌شود. این یک قرارداد نگاشت است
   و یک قاعدهٔ مهندسی نیست.
"""

import math
from dataclasses import dataclass
from datetime import date

from structpin.codes.catalogue import IntakeStatus, assess, catalogue_by_id
from structpin.codes.errors import RegistryError
from structpin.quantities import PROPERTIES, canonical_value, property_def
from structpin.units import REGISTRY, UnitError

KIND_DOMAIN = {"sections": "section", "steel_grades": "material"}
KIND_ENTRY = {"sections": "P1-4", "steel_grades": "P1-5"}
DOCUMENT_KEYS = frozenset({"catalogue_edition", "catalogue_date", "standard", "entries"})
ENTRY_KEYS = frozenset({"id", "values"})


class CatalogueSchemaError(ValueError):
    """سند کاتالوگ با شِمای مشتق‌شده همخوان نیست."""


class CatalogueNotVerified(RegistryError):
    """مدخل کاتالوگ به وضعیت TrustedLocally نرسیده است؛ سند بارگذاری نمی‌شود."""


@dataclass(frozen=True)
class CatalogueLoad:
    kind: str
    entry_id: str
    catalogue_edition: str
    catalogue_date: str
    standard: str
    entries: tuple            # ((entry_id, ((property_id, canonical_value, canonical_unit), ...)), ...)


def required_properties(kind):
    domain = KIND_DOMAIN[kind]
    return tuple(p.prop_id for p in PROPERTIES.values() if p.domain == domain and p.required)


def optional_properties(kind):
    domain = KIND_DOMAIN[kind]
    return tuple(p.prop_id for p in PROPERTIES.values() if p.domain == domain and not p.required)


def value_key(entry_id, property_id):
    return f"{entry_id}/{property_id}"


def _finite_number(value, where):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise CatalogueSchemaError(f"{where}: مقدار باید عدد متناهی باشد")
    try:
        converted = float(value)
    except (OverflowError, TypeError, ValueError) as exc:
        raise CatalogueSchemaError(f"{where}: مقدار باید عدد متناهی باشد") from exc
    if not math.isfinite(converted):
        raise CatalogueSchemaError(f"{where}: مقدار باید عدد متناهی باشد")
    return converted


def validate_catalogue_document(kind, document):
    """شِمای سند را می‌سنجد و مقادیر متعارف را برمی‌گرداند. هیچ ورودی‌ای تغییر نمی‌کند."""
    if kind not in KIND_DOMAIN:
        raise CatalogueSchemaError(f"نوع کاتالوگ ناشناخته: {kind!r}")
    if not isinstance(document, dict):
        raise CatalogueSchemaError("سند کاتالوگ باید شیء JSON باشد")
    keys = set(document)
    if keys != DOCUMENT_KEYS:
        raise CatalogueSchemaError(f"کلیدهای سند نادرست‌اند؛ کم: {sorted(DOCUMENT_KEYS - keys)}، زیاد: {sorted(keys - DOCUMENT_KEYS)}")
    for name in ("catalogue_edition", "standard"):
        if not isinstance(document[name], str) or not document[name].strip():
            raise CatalogueSchemaError(f"{name} باید رشتهٔ غیرخالی باشد")
    try:
        date.fromisoformat(document["catalogue_date"])
    except (TypeError, ValueError) as exc:
        raise CatalogueSchemaError("catalogue_date باید تاریخ ISO معتبر باشد") from exc
    entries = document["entries"]
    if not isinstance(entries, list) or not entries:
        raise CatalogueSchemaError("entries باید فهرست غیرخالی باشد")
    required, optional = set(required_properties(kind)), set(optional_properties(kind))
    seen, out = set(), []
    for raw in entries:
        if not isinstance(raw, dict) or set(raw) != ENTRY_KEYS:
            raise CatalogueSchemaError("هر مدخل باید دقیقاً کلیدهای id و values داشته باشد")
        entry_id = raw["id"]
        if not isinstance(entry_id, str) or not entry_id.strip():
            raise CatalogueSchemaError("شناسهٔ مدخل باید رشتهٔ غیرخالی باشد")
        if entry_id in seen:
            raise CatalogueSchemaError(f"شناسهٔ مدخل تکراری: {entry_id}")
        seen.add(entry_id)
        values = raw["values"]
        if not isinstance(values, dict):
            raise CatalogueSchemaError(f"{entry_id}: values باید شیء باشد")
        present = set(values)
        if not required <= present:
            raise CatalogueSchemaError(f"{entry_id}: خواص لازم ناقص‌اند: {sorted(required - present)}")
        if not present <= required | optional:
            raise CatalogueSchemaError(f"{entry_id}: خواص ناشناخته: {sorted(present - required - optional)}")
        canon = []
        for pid in sorted(present):
            item = values[pid]
            if not isinstance(item, dict) or set(item) != {"value", "unit"} or not isinstance(item["unit"], str):
                raise CatalogueSchemaError(f"{entry_id}/{pid}: هر مقدار باید {{value, unit}} باشد")
            where = f"{entry_id}/{pid}"
            value = _finite_number(item["value"], where)
            try:
                canon_value, canon_unit = canonical_value(pid, value, item["unit"])
            except (UnitError, ValueError) as exc:
                raise CatalogueSchemaError(f"{where}: {exc}") from exc
            canon.append((pid, canon_value, canon_unit))
        out.append((entry_id, tuple(canon)))
    return tuple(out)


def catalogue_status(entry, registry, store=None):
    """وضعیت فعلی مدخل از شواهد؛ هرگز وضعیت را تغییر نمی‌دهد."""
    return assess(entry, registry, store)


def verify_against_edition(canonical_entries, edition):
    """هر مقدار سند باید با پارامتر متناظر در ویرایش تأییدشده یکی باشد (دقیقاً، پس از تبدیل متعارف)."""
    for entry_id, props in canonical_entries:
        for pid, canon_value, canon_unit in props:
            key = value_key(entry_id, pid)
            param = edition.parameters.get(key)
            if param is None:
                raise CatalogueSchemaError(f"پارامتر {key} در ویرایش متناظر وجود ندارد")
            stored_value, stored_unit = canonical_value(pid, param.value, param.unit)
            if (stored_value, stored_unit) != (canon_value, canon_unit):
                raise CatalogueSchemaError(f"{key}: مقدار سند با ویرایش تأییدشده همخوان نیست")


def _intake(kind, registry, store, entry, document):
    report = catalogue_status(entry, registry, store)
    if report.status is not IntakeStatus.TRUSTED_LOCALLY:
        raise CatalogueNotVerified(f"{entry.entry_id}: وضعیت {report.status.value}؛ "
                                   + "؛ ".join(report.missing or ("مدخل تأیید محلی ندارد",)))
    canonical = validate_catalogue_document(kind, document)
    edition = registry._families[entry.expected_code_id].editions[entry.expected_edition_id]
    verify_against_edition(canonical, edition)
    return CatalogueLoad(kind=kind, entry_id=entry.entry_id, catalogue_edition=document["catalogue_edition"],
                         catalogue_date=document["catalogue_date"], standard=document["standard"],
                         entries=canonical)


def load_official_catalogue(kind, registry, store, document):
    """تنها مسیر بارگذاری رسمی: فقط مدخل مالک (P1-4 یا P1-5) پذیرفته می‌شود؛ هیچ نگاشت دلخواهی نیست."""
    if kind not in KIND_ENTRY:
        raise CatalogueSchemaError(f"نوع کاتالوگ ناشناخته: {kind!r}")
    entry = catalogue_by_id()[KIND_ENTRY[kind]]
    return _intake(kind, registry, store, entry, document)


def intake_mapped_entry(kind, registry, store, entry, document):
    """فقط برای آزمون‌ها و نگاشت‌های صریح. مدخل دلخواه را می‌پذیرد؛ مسیر رسمی نیست و نباید در تولید به کار رود."""
    return _intake(kind, registry, store, entry, document)

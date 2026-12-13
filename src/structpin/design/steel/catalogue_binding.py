"""پل ورود کاتالوگ تأییدشده به خواص طراحی فولاد (G-04، P1-4 مقاطع و P1-5 گریدها).

قواعد:
1. فقط مدخل‌های مالک (P1-4، P1-5) پذیرفته می‌شوند؛ نگاشت دلخواه وجود ندارد.
2. گیت ورود در همین‌جا دوباره اجرا می‌شود (``catalogue.assess``)؛ هیچ شیء بارگذاری‌شده‌ای پذیرفته نمی‌شود.
3. زمینهٔ pin باید به همان ویرایش کاتالوگ اشاره کند؛ ``bind_official`` خود pin و تأیید را می‌سنجد.
4. سند خام همیشه اعتبارسنجی و با پارامترهای ویرایش تأییدشده تطبیق داده می‌شود (مقدار، واحد، کمیت).
5. هر خاصیت فقط با کلید ``entry/property`` دقیق متصل می‌شود (گسترش کنترل‌شدهٔ هویت؛ هویت قدیمی بدون تغییر است).
"""

from structpin.codes.catalogue import IntakeStatus, assess, catalogue_by_id
from structpin.codes.steel_catalogue import (
    CatalogueNotVerified, required_properties, validate_catalogue_document, verify_against_edition, value_key,
)
from structpin.design.steel.gate import bind_official
from structpin.design.steel.interfaces import NotVerified
from structpin.design.steel.materials import SteelGrade
from structpin.design.steel.sections import SectionRecord
from structpin.units import UnitError

CATALOGUE_KINDS = {"P1-4": "sections", "P1-5": "steel_grades"}


def _owner_entry(catalogue_key, kind, registry, store, context):
    if CATALOGUE_KINDS.get(catalogue_key) != kind:
        raise NotVerified(f"کاتالوگ {catalogue_key!r} برای نوع {kind!r} نیست")
    entry = catalogue_by_id()[catalogue_key]
    report = assess(entry, registry, store)
    if report.status is not IntakeStatus.TRUSTED_LOCALLY:
        raise CatalogueNotVerified(f"{catalogue_key}: وضعیت {report.status.value}؛ "
                                   + "؛ ".join(report.missing or ("مدخل تأیید محلی ندارد",)))
    if (context.code_id, context.edition_id) != (entry.expected_code_id, entry.expected_edition_id):
        raise NotVerified(f"زمینهٔ pin به ویرایش کاتالوگ {catalogue_key} اشاره نمی‌کند")
    return entry


def _bind_entry(catalogue_key, kind, entry_id, document, *, registry, store, policy, context):
    entry = _owner_entry(catalogue_key, kind, registry, store, context)
    canonical = validate_catalogue_document(kind, document)            # شِمای سند (بدون تغییر ورودی)
    wanted = [item for item in canonical if item[0] == entry_id]
    if not wanted:
        raise NotVerified(f"مدخل {entry_id!r} در سند کاتالوگ نیست")
    edition = registry._families[entry.expected_code_id].editions[entry.expected_edition_id]
    try:
        verify_against_edition(wanted, edition)                       # مقدار و واحد با ویرایش تأییدشده یکی
    except UnitError as exc:
        raise NotVerified(f"{entry_id}: ناسازگاری واحد/کمیت در ویرایش تأییدشده ({exc})") from exc
    bound = {}
    for pid in required_properties(kind):
        try:
            bound[pid] = bind_official(context, registry, policy, name=pid, param_id=value_key(entry_id, pid),
                                       catalogue_entry=entry_id)
        except UnitError as exc:
            raise NotVerified(f"{entry_id}/{pid}: ناسازگاری واحد/کمیت ({exc})") from exc
    return entry, bound


def section_from_catalogue(*, section_entry_id, document, registry, store, policy, context):
    """مقطع نورد‌شده از مدخل تأییدشدهٔ P1-4؛ تمام خواص لازم رسمی‌اند یا خطا."""
    entry, bound = _bind_entry("P1-4", "sections", section_entry_id, document,
                               registry=registry, store=store, policy=policy, context=context)
    record = SectionRecord(section_entry_id, "rolled",
                           f"P1-4:{document['catalogue_edition']}:{section_entry_id}")
    for pid, bv in bound.items():
        record.set_property(pid, bv)
    return record


def grade_from_catalogue(*, grade_entry_id, document, registry, store, policy, context):
    """گرید فولاد از مدخل تأییدشدهٔ P1-5؛ استاندارد از سند خوانده می‌شود، نه از برچسب فراخواننده."""
    entry, bound = _bind_entry("P1-5", "steel_grades", grade_entry_id, document,
                               registry=registry, store=store, policy=policy, context=context)
    grade = SteelGrade(grade_entry_id, document["standard"])
    for pid, bv in bound.items():
        grade.add(pid, bv)
    return grade

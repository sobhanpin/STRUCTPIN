"""کاتالوگ منابع رسمی و وضعیت دریافت (roadmap فاز ۱ب، گام ۲).

این ماژول هیچ مدرکی، نشانی، شماره ابلاغیه، یا تاریخ اجرایی را نمی‌داند. فقط شناسه‌های داخلی
مدارک مورد انتظار مالک (از ENGINEERING_CODE_MATRIX، بخش ۷) را نگه می‌دارد. وضعیت هر مدخل
هرگز دستی تعیین نمی‌شود؛ از روی شواهد رجیستری و مخزن منبع محاسبه می‌شود:

- NOT_OBTAINED: هنوز ویرایش متناظری در رجیستری نیست. هیچ مقداری از این مدخل وارد نشده است.
- OBTAINED_UNVERIFIED: ویرایش هست، اما شواهد محلی آن کامل یا معتبر نیست (فهرست کمبودها).
- TRUSTED_LOCALLY: ویرایش Verified است، فایل منبع در مخزن است، و همهٔ شواهد امضاشدهٔ محلی
  معتبرند. این وضعیت اصالت رسمی ناشر را ثابت نمی‌کند؛ فقط سازگاری شواهد محلی را نشان می‌دهد.
- REJECTED: ویرایش توسط بازبین رد شده است.
"""

from dataclasses import dataclass
from enum import Enum

from structpin.codes.states import VerificationStatus

LOCAL_ONLY_NOTE = ("وضعیت محلی است؛ این وضعیت اصالت رسمی ناشر را ثابت نمی‌کند و "
                   "تأیید گواهی یا امضای ناشر را شامل نمی‌شود.")


class IntakeStatus(Enum):
    NOT_OBTAINED = "NotObtained"
    OBTAINED_UNVERIFIED = "ObtainedUnverified"
    TRUSTED_LOCALLY = "TrustedLocally"
    REJECTED = "Rejected"


@dataclass(frozen=True)
class CatalogueEntry:
    entry_id: str            # شناسهٔ مدرک مورد انتظار، همان شناسهٔ ماتریس مالک
    title: str               # عنوان داخلی مدخل (نام رسمی مدرک نیست مگر مالک تأیید کند)
    expected_code_id: str    # شناسهٔ داخلی خانواده در رجیستری
    expected_edition_id: str # شناسهٔ داخلی ویرایش در رجیستری


@dataclass(frozen=True)
class IntakeReport:
    entry_id: str
    status: IntakeStatus
    missing: tuple           # کمبودهای مشخص (فارسی)، خالی فقط برای TRUSTED_LOCALLY
    note: str


# مدخل‌های مالک، بر پایهٔ فهرست ماتریس. هیچ نشانی یا مدرکی درج نشده است.
OWNER_DOCUMENTS = (
    CatalogueEntry("P1-1", "P1-1 مدرک بارگذاری (مبحث ششم، کاندید)", "internal.loads", "internal.loads.ed"),
    CatalogueEntry("P1-2", "P1-2 مدرک زلزله (استاندارد ۲۸۰۰، کاندید)", "internal.seismic", "internal.seismic.ed"),
    CatalogueEntry("P1-3", "P1-3 مدرک فولاد (مبحث دهم، کاندید)", "internal.steel", "internal.steel.ed"),
    CatalogueEntry("P1-4", "P1-4 کاتالوگ مقاطع نورد‌شده", "internal.sections", "internal.sections.ed"),
    CatalogueEntry("P1-5", "P1-5 مشخصات گریدهای فولاد و استاندارد ملی", "internal.steel_grades", "internal.steel_grades.ed"),
    CatalogueEntry("P2-1", "P2-1 مبحث نهم (بتن)", "internal.concrete", "internal.concrete.ed"),
    CatalogueEntry("P2-2", "P2-2 مرجع پی و ژئوتکنیک", "internal.foundation", "internal.foundation.ed"),
    CatalogueEntry("P2-3", "P2-3 مرجع جزئیات اجرایی (در صورت جدا بودن)", "internal.detailing", "internal.detailing.ed"),
    CatalogueEntry("P2-4", "P2-4 اعلامیه‌های وزارت راه و شهرسازی", "internal.ministry_notices", "internal.ministry_notices.ed"),
    CatalogueEntry("P2-5", "P2-5 مرجع تغییرمکان و محدودیت drift", "internal.serviceability", "internal.serviceability.ed"),
    CatalogueEntry("P3-1", "P3-1 AISC 360 و 341 (با مجوز)", "internal.aisc", "internal.aisc.ed"),
    CatalogueEntry("P3-2", "P3-2 Eurocode 3 با ضمیمهٔ ملی (با مجوز)", "internal.eurocode3", "internal.eurocode3.ed"),
    CatalogueEntry("P3-3", "P3-3 استانداردهای نقشه و الزامات گزارش مهندسی", "internal.drawings", "internal.drawings.ed"),
)


def catalogue_by_id():
    ids = [e.entry_id for e in OWNER_DOCUMENTS]
    if len(set(ids)) != len(ids):
        raise ValueError("شناسهٔ تکراری در کاتالوگ")
    return {e.entry_id: e for e in OWNER_DOCUMENTS}


def assess(entry, reg, store=None):
    """وضعیت یک مدخل از روی شواهد رجیستری و مخزن. هیچ‌گاه وضعیت را تغییر نمی‌دهد."""
    family = reg._families.get(entry.expected_code_id)
    ed = family.editions.get(entry.expected_edition_id) if family is not None else None
    if ed is None:
        return IntakeReport(entry.entry_id, IntakeStatus.NOT_OBTAINED,
                            ("ویرایش متناظر در رجیستری ثبت نشده است",), LOCAL_ONLY_NOTE)
    if getattr(ed, "is_test_data", False):
        return IntakeReport(entry.entry_id, IntakeStatus.OBTAINED_UNVERIFIED,
                            ("ویرایش داده‌های آزمایشی است؛ هرگز TrustedLocally نمی‌شود",), LOCAL_ONLY_NOTE)
    if ed.verification == VerificationStatus.REJECTED:
        return IntakeReport(entry.entry_id, IntakeStatus.REJECTED,
                            ("بازبین این ویرایش را رد کرده است",), LOCAL_ONLY_NOTE)
    missing = []
    if ed.source is None or store is None or not ed.source.file_sha256 or not store.has(ed.source.file_sha256):
        missing.append("فایل منبع در مخزن موجود نیست")
    if reg.principals is None:
        missing.append("هویت‌های محلی پیکربندی نشده‌اند")
    else:
        missing.extend(reg.trust_problems(entry.expected_code_id, ed))
    if ed.verification != VerificationStatus.VERIFIED:
        missing.append("بازبینی محلی به وضعیت Verified نرسیده است")
    if missing:
        return IntakeReport(entry.entry_id, IntakeStatus.OBTAINED_UNVERIFIED, tuple(missing), LOCAL_ONLY_NOTE)
    return IntakeReport(entry.entry_id, IntakeStatus.TRUSTED_LOCALLY, (), LOCAL_ONLY_NOTE)


def assess_all(reg, store=None):
    return tuple(assess(e, reg, store) for e in OWNER_DOCUMENTS)

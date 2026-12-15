"""وضعیت‌های چرخهٔ عمر و وضعیت تأیید.

چرا دو محور؟ یک ویرایش می‌تواند پیش از یا پس از ابلاغ تأیید شود. اگر تأیید و چرخهٔ عمر در یک
فهرست باشند، یک ویرایش تأییدشده اما منتشرنشده ممکن نیست نمایش داده شود، و تأیید با تغییر
وضعیت عمر پاک می‌شود. پس دو محور مستقل است و فعال‌سازی هر دو را لازم دارد.
"""

from enum import Enum


class LifecycleStatus(str, Enum):
    DRAFT = "Draft"            # پیش‌نویس داخلی؛ هنوز منتشر نشده
    PUBLISHED = "Published"    # منتشر شده (نشریه)
    ISSUED = "Issued"          # ابلاغ شده (ابلاغیه رسمی با شماره و تاریخ)
    EFFECTIVE = "Effective"    # لازم‌الاجرا (تاریخ اجرا رسیده یا معین شده)
    DEPRECATED = "Deprecated"  # از اعتبار ساقط یا جایگزین شده (ثبت می‌ماند)


class VerificationStatus(str, Enum):
    PENDING = "Pending"        # هنوز مدرک رسمی بررسی نشده است
    VERIFIED = "Verified"      # مدرک رسمی شناسایی و تطبیق داده شده است
    REJECTED = "Rejected"      # مدرک بررسی و نادرست یا نامعتبر تشخیص داده شد


# انتقال‌های مجاز چرخهٔ عمر
ALLOWED_LIFECYCLE = {
    LifecycleStatus.DRAFT: {LifecycleStatus.PUBLISHED, LifecycleStatus.DEPRECATED},
    LifecycleStatus.PUBLISHED: {LifecycleStatus.ISSUED, LifecycleStatus.DEPRECATED},
    LifecycleStatus.ISSUED: {LifecycleStatus.EFFECTIVE, LifecycleStatus.DEPRECATED},
    LifecycleStatus.EFFECTIVE: {LifecycleStatus.DEPRECATED},
    LifecycleStatus.DEPRECATED: set(),
}

# انتقال‌های مجاز تأیید
ALLOWED_VERIFICATION = {
    VerificationStatus.PENDING: {VerificationStatus.VERIFIED, VerificationStatus.REJECTED},
    VerificationStatus.VERIFIED: {VerificationStatus.REJECTED},   # کشف خطا بعد از تأیید
    VerificationStatus.REJECTED: {VerificationStatus.PENDING},    # بررسی مجدد با مدرک جدید
}


# S2 (G-16): تنها مسیر مجاز VERIFIED -> PENDING، تغییر هویتی پس از تأیید است.
# هیچ انتقال دیگری با cause="change" مجاز نیست.
VERIFICATION_CAUSE_REVIEW = "review"   # verify() و reject()
VERIFICATION_CAUSE_CHANGE = "change"   # تغییر داده یا هویت ویرایش پس از تأیید
ALLOWED_VERIFICATION_ON_CHANGE = {
    VerificationStatus.VERIFIED: {VerificationStatus.PENDING},
}


class InvalidTransition(ValueError):
    """انتقال وضعیت مجاز نیست."""


class NotVerified(RuntimeError):
    """داده یا نسخهٔ تأییدنشده در محاسبه درخواست شده است."""


def check_lifecycle_transition(current, target):
    if target not in ALLOWED_LIFECYCLE[current]:
        raise InvalidTransition(f"انتقال عمر از {current.value} به {target.value} مجاز نیست")


def check_verification_transition(current, target, *, cause=VERIFICATION_CAUSE_REVIEW):
    """بررسی انتقال تأیید. cause مشخص می‌کند انتقال از بررسی مدرک است یا از تغییر هویتی."""
    if cause == VERIFICATION_CAUSE_CHANGE:
        if target in ALLOWED_VERIFICATION_ON_CHANGE.get(current, set()):
            return
        raise InvalidTransition(
            f"تغییر هویتی فقط می‌تواند تأیید را از {VerificationStatus.VERIFIED.value} "
            f"به {VerificationStatus.PENDING.value} ببرد؛ انتقال {current.value} -> {target.value} مجاز نیست")
    if cause != VERIFICATION_CAUSE_REVIEW:
        raise InvalidTransition(f"علت انتقال تأیید ناشناخته است: {cause!r}")
    if target not in ALLOWED_VERIFICATION[current]:
        raise InvalidTransition(f"انتقال تأیید از {current.value} به {target.value} مجاز نیست")

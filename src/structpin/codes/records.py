"""مدل داده: منبع، خانوادهٔ آیین‌نامه، ویرایش/اصلاحیه، و پارامتر با منشأ.

هیچ مقدار آیین‌نامه‌ای در این فایل نوشته نشده است. فیلدهای عددی فقط با منبع و وضعیت تأیید
معنا دارند؛ داده‌های آزمایشی با `is_test_data=True` علامت می‌خورند و هرگز Verified نمی‌شوند.

هش‌ها (S2) — چهار مفهوم جدا:
- هش فایل منبع (`SourceRef.file_sha256`): هش اعلام‌شدهٔ فایل رسمی؛ نرم‌افزار آن را محاسبه نمی‌کند.
- هش داده‌های پارامتر (`CodeEdition.data_sha256`): هش مجموعهٔ `ParameterRecord.digest` ها؛ فرمول آن
  برای مقادیر JSON-native بدون تغییر مانده است تا هش‌های موجود پایدار بمانند.
- هش هویت ویرایش (`edition_sha256`): فرادادهٔ هویتی (شناسه‌ها، خانواده، تاریخ‌ها، منبع، رابطهٔ
  اصلاحیه، هم‌زیستی) به‌علاوه `data_sha256`. وضعیت چرخهٔ عمر و تأیید عمداً جزو آن نیست.
- هش هویت snapshot (در `codes/project.py`): ترکیب پین‌ها، تاریخ مبنا، هویت موتور و بازهٔ اثر.
"""

import hashlib
import json
import math
from collections.abc import Mapping
from dataclasses import dataclass, field, asdict

from structpin.codes.states import LifecycleStatus, VerificationStatus, NotVerified

EDITION_IDENTITY_SCHEMA = 1


class IdentityError(ValueError):
    """مقداری قابل سریال‌سازی قطعی نیست؛ به‌جای تبدیل خاموش به رشته خطا داده می‌شود."""



from structpin.canonical_json import CanonicalJSONError, sha256_text  # noqa: F401  (re-export)
from structpin.canonical_json import strict_json as _canonical_strict_json


def strict_json(obj):
    """نام S1 حفظ شده است؛ خطا به IdentityError تبدیل می‌شود تا رفتار قبلی کدهای موجود بماند."""
    try:
        return _canonical_strict_json(obj)
    except CanonicalJSONError as exc:
        raise IdentityError(str(exc)) from exc

@dataclass(frozen=True)
class SourceRef:
    """منبع رسمی یک سند. authority_kind مشخص می‌کند منبع رسمی است یا سرنخ خبری/علمی."""
    authority: str                 # مثلاً دفتر مقررات ملی و کنترل ساختمان
    title: str
    authority_kind: str            # "official" | "lead" (خبر، مقاله، ارجاع)
    notification_no: str = ""      # شماره ابلاغیه (در صورت وجود)
    notification_date: str = ""    # تاریخ ابلاغ ISO (YYYY-MM-DD)
    url: str = ""
    file_sha256: str = ""          # هش فایل مرجع رسمی؛ برای فعال‌سازی لازم است

    def is_official(self):
        return self.authority_kind == "official"


@dataclass
class CodeFamily:
    """خانوادهٔ آیین‌نامه، مثلاً «مبحث دهم». شامل ویرایش‌ها و اصلاحیه‌ها."""
    code_id: str                   # شناسهٔ یکتای خانواده، مثل "ir.mabhas10"
    country: str
    title: str
    issuing_body: str
    editions: dict = field(default_factory=dict)   # edition_id -> CodeEdition
    history: list = field(default_factory=list)    # رویدادهای append-only


@dataclass
class CodeEdition:
    """یک ویرایش یا اصلاحیه با شناسه، وضعیت دوگانه، بازهٔ اجرا و منبع."""
    edition_id: str                # مثل "ir.mabhas10.ed2"
    code_id: str
    label: str                     # برچسب انسانی (سال، شماره)
    kind: str                      # "edition" | "amendment" | "circular" | "addendum"
    parent_id: str = ""            # برای اصلاحیه: ویرایش مبنا
    published_date: str = ""       # ISO
    issued_date: str = ""          # ISO (تاریخ ابلاغ)
    effective_from: str = ""       # ISO (تاریخ لازم‌الاجرا شدن)
    effective_until: str = ""      # ISO (خالی = بدون انقضای تعیین‌شده)
    coexists_with: tuple = ()      # شناسه‌های ویرایش‌هایی که هم‌زمان مجازند (ادعای مالک)
    source: SourceRef = None
    lifecycle: LifecycleStatus = LifecycleStatus.DRAFT
    verification: VerificationStatus = VerificationStatus.PENDING
    is_test_data: bool = False
    data_sha256: str = ""          # هش مجموعهٔ داده‌های ضرایب و جداول این ویرایش
    parameters: dict = field(default_factory=dict)  # param_id -> ParameterRecord
    # S3 (G-08، G-10): سوابق بازبینی؛ جزو هویت ویرایش نیستند، ولی در digest حالت و snapshot ثبت می‌شوند.
    parameter_verifications: dict = field(default_factory=dict)  # param_id -> ParameterVerification
    source_attestation: "SourceAttestation" = None
    # D-S3-1: قرائن مسیر قدیمی bulk. این‌ها هرگز تأیید معتبر نیستند و در فعال‌سازی یا pin نقشی ندارند.
    legacy_bulk_reviews: dict = field(default_factory=dict)  # param_id -> ParameterVerification (edition_bulk)
    # S4 (G-12): روش‌های طراحی که متن رسمی این ویرایش مجاز می‌داند. خالی یعنی هیچ روشی مجاز اعلام نشده است.
    methods: tuple = ()
    # G-10، بند ۵: اتصال مشخصات ابلاغیه به هش فایل با تأیید انسانی امضاشده (نه اصالت خودکار)
    metadata_binding: object = None
    # G-21: بندهای اعلام‌شدهٔ متن رسمی، فرمول‌ها، تاریخچهٔ نسخه‌ها، و بازبینی‌های امضاشدهٔ فرمول
    clauses: tuple = ()
    formulas: dict = field(default_factory=dict)          # formula_id -> FormulaRecord
    formula_versions: dict = field(default_factory=dict)  # formula_id -> tuple(FormulaRecord) پیشین
    formula_reviews: dict = field(default_factory=dict)   # formula_id -> FormulaReview

    def is_calculation_ready(self):
        """آماده برای فعال‌سازی: Verified، غیرآزمایشی، منبع رسمی با هش، و هش داده."""
        return (
            self.verification == VerificationStatus.VERIFIED
            and not self.is_test_data
            and self.source is not None
            and self.source.is_official()
            and bool(self.source.file_sha256)
            and bool(self.data_sha256)
        )

    def is_active_for_calculation(self):
        """فعال برای محاسبه: آماده + وضعیت لازم‌الاجرا (Effective)."""
        return self.lifecycle == LifecycleStatus.EFFECTIVE and self.is_calculation_ready()


@dataclass
class ParameterRecord:
    """یک پارامتر آیین‌نامه‌ای با منشأ کامل. مقدار فقط از طریق get_value قابل خواندن است."""
    param_id: str                  # شناسهٔ مستقل مثل "steel.fy.table.st37"
    clause_ref: str                # شماره بند/جدول در متن رسمی
    value: object                  # عدد، جدول یا رابطه (ساختار داده)
    unit: str
    source_page: str = ""
    verification: VerificationStatus = VerificationStatus.PENDING
    is_test_data: bool = False

    def digest(self):
        """هش پارامتر. فرمت برای مقادیر JSON-native با نسخهٔ قبل از S2 یکسان است."""
        payload = strict_json({"id": self.param_id, "clause": self.clause_ref,
                               "value": self.value, "unit": self.unit})
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    def get_value(self):
        if self.is_test_data:
            raise NotVerified(f"پارامتر {self.param_id} داده آزمایشی است و در محاسبه مجاز نیست")
        if self.verification != VerificationStatus.VERIFIED:
            raise NotVerified(f"پارامتر {self.param_id} هنوز Verified نیست")
        return self.value








def canonical_sha256(obj):
    """LEGACY: هش با ``default=str`` (مقادیر ناشناخته را خاموش به رشته تبدیل می‌کند).

    کد جدید از ``strict_json`` استفاده می‌کند. این تابع فقط برای سازگاری نگه داشته شده است.
    """
    payload = json.dumps(obj, ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()





def edition_identity_dict(ed):
    """فرادادهٔ هویتی ویرایش. وضعیت چرخهٔ عمر و تأیید و مقادیر پارامترها جز `data_sha256` نیست.

    کلید ``methods`` فقط وقتی اضافه می‌شود که روشی اعلام شده باشد؛ بنابراین هویت ویرایش‌های
    بدون روش اعلام‌شده بدون تغییر می‌ماند (سازگاری با S2 و S3).
    """
    src = ed.source
    source = None if src is None else {
        "authority": src.authority,
        "title": src.title,
        "authority_kind": src.authority_kind,
        "notification_no": src.notification_no,
        "notification_date": src.notification_date,
        "url": src.url,
        "file_sha256": src.file_sha256,
    }
    identity = {
        "schema": EDITION_IDENTITY_SCHEMA,
        "code_id": ed.code_id,
        "edition_id": ed.edition_id,
        "label": ed.label,
        "kind": ed.kind,
        "parent_id": ed.parent_id,
        "published_date": ed.published_date,
        "issued_date": ed.issued_date,
        "effective_from": ed.effective_from,
        "effective_until": ed.effective_until,
        "coexists_with": sorted(ed.coexists_with),
        "is_test_data": ed.is_test_data,
        "data_sha256": ed.data_sha256,
        "source": source,
    }
    if ed.methods:
        identity["methods"] = sorted(ed.methods)
    if ed.clauses:
        identity["clauses"] = sorted(ed.clauses)
    if ed.formulas:
        # هر تغییر فرمول، هویت ویرایش را عوض می‌کند و همهٔ تأییدها و pinهای وابسته را بی‌اعتبار می‌کند
        identity["formulas"] = {fid: sha256_text(strict_json(f.as_dict())) for fid, f in sorted(ed.formulas.items())}
    return identity


def edition_sha256(ed):
    """هش هویت ویرایش. با تغییر هر فراداده یا داده یا منبع هویتی تغییر می‌کند."""
    return sha256_text(strict_json(edition_identity_dict(ed)))


REVIEW_SCOPE_PER_PARAMETER = "per_parameter"   # هر پارامتر با یک بازبینی مستقل و فردی تأیید شده است
REVIEW_SCOPE_EDITION_BULK = "edition_bulk"     # مسیر قدیمی: یک تأیید برای همهٔ پارامترها (علامت‌گذاری شده)


@dataclass(frozen=True)
class ParameterVerification:
    """سند بازبینی یک پارامتر: چه کسی، کی، کدام بند، کدام صفحه، با کدام منبع و کدام مقدار."""
    param_id: str
    clause_ref: str
    source_page: str
    source_sha256: str      # هش فایل منبعی که بازبینی روی آن انجام شده
    param_digest: str       # ParameterRecord.digest() در زمان بازبینی؛ با تغییر مقدار بی‌اعتبار می‌شود
    verified_by: str
    verified_at: str        # زمان UTC به‌صورت ISO با ثانیه
    review_scope: str       # REVIEW_SCOPE_PER_PARAMETER | REVIEW_SCOPE_EDITION_BULK
    # S5 (G-14): هویت احرازشده فقط با امضا معتبر است؛ verified_by رشتهٔ گزارشی است و اعتماد نمی‌آورد.
    reviewer_principal: str = ""   # شناسهٔ هویت امضاکنندهٔ بازبینی (خالی = بدون احراز)
    identity_sha256: str = ""      # هویت ویرایش در لحظهٔ بازبینی
    signature: str = ""            # امضای HMAC روی signed_payload
    signed_payload: str = ""       # payload قطعی‌ای که امضا روی آن است


@dataclass(frozen=True)
class SourceAttestation:
    """احراز اصالت منبع: فایل ذخیره‌شده، هش آن بازمحاسبه شده، و مرجع در فهرست مجاز."""
    file_sha256: str        # هش بازمحاسبه‌شدهٔ فایل ذخیره‌شده
    authority: str
    attested_by: str
    attested_at: str        # زمان UTC به‌صورت ISO با ثانیه
    store_ref: str          # "sha256:<hash>" در مخزن محتوایی
    attested_by_principal: str = ""   # S5: هویت احرازشده (خالی = بدون احراز)
    signature: str = ""
    signed_payload: str = ""
    # G-10: سابقهٔ دریافت امضاشده و نسخهٔ مرجع‌های مجاز در لحظهٔ احراز (در digest بازبینی ثبت می‌شوند)
    provenance_principal: str = ""
    provenance_payload: str = ""
    provenance_signature: str = ""
    authority_version: int = 0
    authority_trust_digest: str = ""


def _review_view(r):
    view = {
        "clause_ref": r.clause_ref, "source_page": r.source_page,
        "source_sha256": r.source_sha256, "param_digest": r.param_digest,
        "verified_by": r.verified_by, "verified_at": r.verified_at,
        "review_scope": r.review_scope,
    }
    if r.reviewer_principal:  # کلیدهای احراز فقط وقتی اضافه می‌شوند که امضا وجود دارد
        view.update({"reviewer_principal": r.reviewer_principal, "identity_sha256": r.identity_sha256,
                     "signature": r.signature, "signed_payload": r.signed_payload})
    return view


@dataclass(frozen=True)
class MetadataBinding:
    """تأیید انسانی امضاشده که مشخصات ابلاغیه با هش فایل تطبیق داده شده است."""
    bound_by: str
    bound_at: str
    signature: str
    signed_payload: str
    file_sha256: str
    authority: str
    title: str
    notification_no: str
    notification_date: str
    url: str


def review_dict(ed):
    """بخش بازبینی ویرایش برای digest حالت و snapshot. مقادیر پارامتر را جز digest آن‌ها نمی‌آورد."""
    params = {pid: _review_view(r) for pid, r in sorted(ed.parameter_verifications.items())}
    att = None
    if ed.source_attestation is not None:
        a = ed.source_attestation
        att = {"file_sha256": a.file_sha256, "authority": a.authority,
               "attested_by": a.attested_by, "attested_at": a.attested_at, "store_ref": a.store_ref}
        if a.attested_by_principal:
            att.update({"attested_by_principal": a.attested_by_principal, "signature": a.signature,
                        "signed_payload": a.signed_payload,
                        "provenance_principal": a.provenance_principal,
                        "provenance_payload": a.provenance_payload,
                        "provenance_signature": a.provenance_signature,
                        "authority_version": a.authority_version,
                        "authority_trust_digest": a.authority_trust_digest})
    formula_block = {}
    if ed.formula_reviews:
        formula_block["reviews"] = {
            fid: {"formula_digest": r.formula_digest, "source_sha256": r.source_sha256,
                  "verified_at": r.verified_at, "source_page": r.source_page,
                  "reviewer_principal": r.reviewer_principal, "signature": r.signature,
                  "signed_payload": r.signed_payload}
            for fid, r in sorted(ed.formula_reviews.items())}
    if ed.formula_versions:
        formula_block["history"] = {
            fid: [sha256_text(strict_json(f.as_dict())) for f in versions]
            for fid, versions in sorted(ed.formula_versions.items())}
    binding = None
    if ed.metadata_binding is not None:
        b = ed.metadata_binding
        binding = {"bound_by": b.bound_by, "bound_at": b.bound_at, "signature": b.signature,
                   "signed_payload": b.signed_payload, "file_sha256": b.file_sha256,
                   "authority": b.authority, "title": b.title, "notification_no": b.notification_no,
                   "notification_date": b.notification_date, "url": b.url}
    legacy = {pid: _review_view(r) for pid, r in sorted(ed.legacy_bulk_reviews.items())}
    view = {"schema": 1, "parameters": params, "attestation": att, "legacy_bulk": legacy}
    if binding is not None:
        view["metadata_binding"] = binding
    if formula_block:
        view["formulas"] = formula_block
    return view


def review_sha256(ed):
    return sha256_text(strict_json(review_dict(ed)))

"""بستهٔ تبادل ویرایش منفرد: صادرسازی، اعتبارسنجی سخت‌گیرانه، و واردسازی قرنطینه‌شده (S7).

قالب: JSON قطعی با `format` و `package_version`. کلیدهای سطح بالا دقیقاً مشخص‌اند؛ هر کلید
ناشناخته یا ناقص، بسته را رد می‌کند. محتوا: سرآیند خانواده، ویرایش کامل (همان رمزگذاری سند
S6)، هویت و digest بازبینی، فایل منبع (base64، اختیاری)، تأییدهای مربوط به همان ویرایش، و
package_sha256.

قواعد واردسازی:
- اعتبارسنجی سخت: قالب، نسخه، digest بسته، هویت و digest بازبینی، هش داده، هش فایل منبع،
  هر امضا (بازبین، احراز‌کننده، دریافت‌کننده، تأیید مشخصات، تأیید) با کلیدهای محلی. امضای
  نامعتبر، فایل دست‌کاری‌شده، یا عدم تطابق‌ها بسته را رد می‌کنند.
- هیچ وضعیت اعتماد ارتقا نمی‌یابد: ویرایش وارد‌شده همیشه Draft و Pending است و پارامترها
  Pending. وضعیت ادعایی بسته فقط ثبت می‌شود.
- هیچ فعال‌سازی یا pin ساخته نمی‌شود؛ نگاشت فعال‌سازی و نقاط بازگشت هیچ‌گاه وارد نمی‌شوند.
- مرجع منبع باید در مخزن مرجع‌های محلی فعال باشد؛ در غیر این صورت بسته قرنطینه می‌شود و
  واردسازی تا رفع آن ثبت نمی‌شود.
- تصادم: همان شناسهٔ ویرایش با هویت متفاوت، سرآیند خانواده ناهمخوان، یا تأیید با همان شناسه
  اما وضعیت لغو متفاوت، خطای تصادم می‌دهد و رجیستری را دست نمی‌زند.
- هش موفق یا امضای معتبر اصالت رسمی ناشر را ثابت نمی‌کند؛ فقط سازگاری داخلی و امضای کلیدهای
  ثبت‌شده را نشان می‌دهد.
"""

import base64
import binascii
import copy
import dataclasses
import json
import os
import tempfile
from dataclasses import asdict, fields
from pathlib import Path

from structpin.codes.approvals import (
    ROLE_ACQUIRER, ROLE_REVIEWER, ApprovalError, ApprovalRecord, ProvenanceRecord,
    attestation_payload, metadata_binding_payload, provenance_payload, review_payload,
    validate_publication_url,
)
from structpin.codes.errors import RegistryError
from structpin.codes.persistence import _dec_edition, _enc_edition, _verify_approval
from structpin.codes.formulas import FormulaReview, formula_digest, formula_review_payload
from structpin.codes.records import (
    CodeFamily, MetadataBinding, ParameterRecord, ParameterVerification, SourceAttestation, SourceRef,
    edition_sha256, review_sha256, sha256_text, strict_json,
)
from structpin.codes.source_store import SourceIntegrityError, sha256_bytes
from structpin.codes.states import LifecycleStatus, VerificationStatus

PACKAGE_FORMAT = "structpin-edition-package"
PACKAGE_VERSION = 1
_TOP_KEYS = frozenset({"format", "package_version", "family", "edition", "identity_sha256",
                       "review_sha256", "source_file_b64", "approvals", "package_sha256"})
_FAMILY_KEYS = frozenset({"code_id", "country", "title", "issuing_body"})


class PackageError(RegistryError):
    """بستهٔ ناسالم، ناکامل، ناسازگار، یا دست‌کاری‌شده."""


class ConflictError(RegistryError):
    """تصادم با وضعیت موجود رجیستری؛ بازنویسی بی‌صدا مجاز نیست."""


@dataclasses.dataclass(frozen=True)
class StagedEdition:
    code_id: str
    edition_id: str
    identity_sha256: str
    package_sha256: str
    family: dict
    edition: object                  # CodeEdition با وضعیت‌های اجباری واردسازی
    approvals: tuple                 # ApprovalRecord
    source_file: object              # bytes | None
    provenance: object               # ProvenanceRecord | None
    claimed_lifecycle: str
    claimed_verification: str
    blocked: tuple                   # دلایل قرنطینه؛ خالی یعنی قابل ثبت
    already_present: bool


# شکل دقیق هر رکورد بسته، از تعریف dataclassها. هر کلید ناشناخته یا جاافتاده رد می‌شود.
_EDITION_KEYS = frozenset({
    "edition_id", "code_id", "label", "kind", "parent_id", "published_date", "issued_date",
    "effective_from", "effective_until", "coexists_with", "source", "lifecycle", "verification",
    "is_test_data", "data_sha256", "parameters", "parameter_verifications", "legacy_bulk_reviews",
    "source_attestation", "methods", "metadata_binding", "clauses", "formulas", "formula_versions",
    "formula_reviews",
})
_PARAM_KEYS = frozenset({"param_id", "clause_ref", "value", "unit", "source_page", "verification",
                         "is_test_data"})
_SOURCE_KEYS = frozenset(f.name for f in fields(SourceRef))
_REVIEW_KEYS = frozenset(f.name for f in fields(ParameterVerification))
_ATTEST_KEYS = frozenset(f.name for f in fields(SourceAttestation))
_BINDING_KEYS = frozenset(f.name for f in fields(MetadataBinding))
_APPROVAL_KEYS = frozenset(f.name for f in fields(ApprovalRecord))
_FORMULA_REVIEW_KEYS = frozenset(f.name for f in fields(FormulaReview))


def _strict_shape(doc):
    ed = doc["edition"]
    if not isinstance(ed, dict) or set(ed) != _EDITION_KEYS:
        raise PackageError(f"ساختار ویرایش ناقص یا اضافی است: {sorted(set(ed) ^ _EDITION_KEYS) if isinstance(ed, dict) else ''}")
    for p in ed["parameters"].values():
        if not isinstance(p, dict) or set(p) != _PARAM_KEYS:
            raise PackageError("ساختار پارامتر ناقص یا اضافی است")
    if ed["source"] is not None and (not isinstance(ed["source"], dict) or set(ed["source"]) != _SOURCE_KEYS):
        raise PackageError("ساختار منبع ناقص یا اضافی است")
    for bucket in (ed["parameter_verifications"], ed["legacy_bulk_reviews"]):
        for r in bucket.values():
            if not isinstance(r, dict) or set(r) != _REVIEW_KEYS:
                raise PackageError("ساختار سابقهٔ بازبینی ناقص یا اضافی است")
    if ed["source_attestation"] is not None and set(ed["source_attestation"]) != _ATTEST_KEYS:
        raise PackageError("ساختار احراز ناقص یا اضافی است")
    if ed["metadata_binding"] is not None and set(ed["metadata_binding"]) != _BINDING_KEYS:
        raise PackageError("ساختار تأیید مشخصات ناقص یا اضافی است")
    for a in doc["approvals"]:
        if not isinstance(a, dict) or set(a) != _APPROVAL_KEYS:
            raise PackageError("ساختار تأیید ناقص یا اضافی است")
    for r in ed["formula_reviews"].values():
        if not isinstance(r, dict) or set(r) != _FORMULA_REVIEW_KEYS:
            raise PackageError("ساختار بازبینی فرمول ناقص یا اضافی است")


def _package_digest(doc):
    return sha256_text(strict_json({k: v for k, v in doc.items() if k != "package_sha256"}))


def export_edition_package(reg, code_id, edition_id, *, store=None):
    """بستهٔ قطعی یک ویرایش. بدون کلید، بدون نقطهٔ بازگشت، بدون نگاشت فعال‌سازی."""
    ed = reg.get_edition(code_id, edition_id)
    fam = reg._families[code_id]
    source_b64 = None
    if store is not None and ed.source is not None and ed.source.file_sha256 and store.has(ed.source.file_sha256):
        source_b64 = base64.b64encode(store.get(ed.source.file_sha256)).decode("ascii")
    # فقط تأییدهایی که با هویت فعلی ویرایش همخوان‌اند صادر می‌شوند؛ تأیید هویت پیشین در تاریخچهٔ
    # رجیستری مبدأ می‌ماند و در بسته‌ای که با هویت فعلی ناسازگار است قرار نمی‌گیرد.
    identity = edition_sha256(ed)
    approvals = sorted((r for r in reg.approvals()
                        if r.code_id == code_id and r.edition_id == edition_id and r.identity_sha256 == identity),
                       key=lambda r: r.approval_id)
    doc = {
        "format": PACKAGE_FORMAT,
        "package_version": PACKAGE_VERSION,
        "family": {"code_id": fam.code_id, "country": fam.country, "title": fam.title,
                   "issuing_body": fam.issuing_body},
        "edition": _enc_edition(ed),
        "identity_sha256": edition_sha256(ed),
        "review_sha256": review_sha256(ed),
        "source_file_b64": source_b64,
        "approvals": [asdict(r) for r in approvals],
    }
    doc["package_sha256"] = _package_digest(doc)
    return doc


def serialise_package(doc):
    return strict_json(doc)


def write_edition_package(reg, code_id, edition_id, path, *, store=None):
    text = serialise_package(export_edition_package(reg, code_id, edition_id, store=store))
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(target.parent), prefix=".tmp-", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
        os.replace(tmp, target)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    return target


def _parse(text):
    try:
        doc = json.loads(text)
    except (TypeError, ValueError) as exc:
        raise PackageError("بسته JSON معتبر نیست") from exc
    if not isinstance(doc, dict):
        raise PackageError("ساختار بسته نادرست است")
    if doc.get("format") != PACKAGE_FORMAT:
        raise PackageError("قالب بسته شناخته‌شده نیست")
    if doc.get("package_version") != PACKAGE_VERSION:
        raise PackageError("نسخهٔ بسته پشتیبانی نمی‌شود")
    if set(doc) != _TOP_KEYS:
        raise PackageError(f"کلیدهای بسته ناقص یا اضافی‌اند: {sorted(set(doc) ^ _TOP_KEYS)}")
    if doc["package_sha256"] != _package_digest(doc):
        raise PackageError("digest بسته با محتوا همخوان نیست (احتمال دست‌کاری)")
    return doc


def _check_data_hash(ed):
    if ed.parameters and ed.data_sha256 != sha256_text(
            strict_json({pid: p.digest() for pid, p in ed.parameters.items()})):
        raise PackageError("هش داده‌های ویرایش با پارامترهای بسته همخوان نیست")


def _check_source(ed):
    src = ed.source
    if src is None:
        if not ed.is_test_data:
            raise PackageError("ویرایش غیرآزمایشی بدون منبع پذیرفته نیست")
        return
    if src.url:
        try:
            validate_publication_url(src.url)
        except ApprovalError as exc:
            raise PackageError(f"نشانی منبع نامعتبر است: {exc}") from exc


def _check_attestation(ed, principals):
    """احراز و سابقهٔ دریافت بسته؛ بازمحاسبه و تأیید با کلیدهای محلی. بازگرداندن سابقه برای ذخیره."""
    att = ed.source_attestation
    if att is None:
        return None
    src = ed.source
    if src is None or att.file_sha256 != src.file_sha256:
        raise PackageError("احراز منبع به هش دیگری مربوط است")
    if att.attested_by_principal:
        if att.attested_by != att.attested_by_principal:
            raise PackageError("نام احراز‌کننده با هویت امضاکننده همخوان نیست")
        if att.signed_payload != attestation_payload(ed.code_id, ed.edition_id,
                                                     att.file_sha256, att.authority, att.attested_by_principal):
            raise PackageError("payload احراز منبع با فیلدها همخوان نیست")
        if not principals.verify(att.attested_by_principal, ROLE_REVIEWER, att.signed_payload, att.signature):
            raise PackageError("امضای احراز منبع معتبر نیست")
    if not att.provenance_principal:
        raise PackageError("سابقهٔ دریافت امضاشده در احراز وجود ندارد")
    try:
        data = json.loads(att.provenance_payload)
        record = ProvenanceRecord(file_sha256=data["file_sha256"], source_url=data["source_url"],
                                  acquired_by=data["acquired_by"], acquired_at=data["acquired_at"],
                                  method=data["method"], signed_payload=att.provenance_payload,
                                  signature=att.provenance_signature)
    except (ValueError, KeyError, TypeError) as exc:
        raise PackageError("سابقهٔ دریافت خوانا نیست") from exc
    if (record.file_sha256 != att.file_sha256 or record.source_url != src.url
            or record.acquired_by != att.provenance_principal):
        raise PackageError("سابقهٔ دریافت با فایل یا نشانی منبع همخوان نیست")
    if provenance_payload(record.file_sha256, record.source_url, record.acquired_by,
                          record.acquired_at, record.method) != att.provenance_payload:
        raise PackageError("payload سابقهٔ دریافت دست‌کاری شده است")
    if not principals.verify(record.acquired_by, ROLE_ACQUIRER, record.signed_payload, record.signature):
        raise PackageError("امضای سابقهٔ دریافت معتبر نیست")
    return record


def _check_reviews(ed, principals):
    identity = edition_sha256(ed)
    src_sha = ed.source.file_sha256 if ed.source else ""
    for bucket in (ed.parameter_verifications, ed.legacy_bulk_reviews):
        for pid, rec in bucket.items():
            param = ed.parameters.get(pid)
            if param is None:
                raise PackageError(f"بازبینی برای پارامتر ناموجود {pid}")
            if rec.param_digest != param.digest() or rec.source_sha256 != src_sha:
                raise PackageError(f"بازبینی {pid} با مقدار یا منبع بسته همخوان نیست")
            if rec.reviewer_principal:
                if rec.identity_sha256 != identity:
                    raise PackageError(f"بازبینی {pid} به هویت دیگری مربوط است")
                expected = review_payload(ed.code_id, ed.edition_id, rec.identity_sha256, pid, param.digest(),
                                          param.clause_ref, rec.source_page, rec.source_sha256,
                                          rec.verified_at, rec.reviewer_principal)
                if rec.signed_payload != expected:
                    raise PackageError(f"payload بازبینی {pid} دست‌کاری شده است")
                if not principals.verify(rec.reviewer_principal, ROLE_REVIEWER, rec.signed_payload, rec.signature):
                    raise PackageError(f"امضای بازبینی {pid} معتبر نیست")


def _check_binding(ed, principals):
    b = ed.metadata_binding
    if b is None:
        return
    src = ed.source
    if src is None or (b.file_sha256, b.authority, b.title, b.notification_no,
                       b.notification_date, b.url) != (src.file_sha256, src.authority, src.title,
                                                       src.notification_no, src.notification_date, src.url):
        raise PackageError("تأیید مشخصات با منبع بسته همخوان نیست")
    expected = metadata_binding_payload(b.file_sha256, b.authority, b.title, b.notification_no,
                                        b.notification_date, b.url, b.bound_by, b.bound_at)
    if b.signed_payload != expected:
        raise PackageError("payload تأیید مشخصات دست‌کاری شده است")
    if not principals.verify(b.bound_by, ROLE_REVIEWER, b.signed_payload, b.signature):
        raise PackageError("امضای تأیید مشخصات معتبر نیست")


def _check_formula_reviews(ed, principals):
    """امضای بازبینی فرمول باید با کلیدهای محلی و با متن و هش فعلی همخوان باشد؛ وگرنه بسته رد می‌شود."""
    src_sha = ed.source.file_sha256 if ed.source else ""
    for fid, rev in ed.formula_reviews.items():
        formula = ed.formulas.get(fid)
        if formula is None or rev.formula_id != fid:
            raise PackageError(f"بازبینی فرمول {fid} به فرمول موجود ارجاع ندارد")
        if rev.formula_digest != formula_digest(formula) or rev.source_sha256 != src_sha:
            raise PackageError(f"بازبینی فرمول {fid} با فرمول یا منبع بسته همخوان نیست")
        expected = formula_review_payload(ed.code_id, ed.edition_id, fid, rev.formula_digest, rev.source_sha256,
                                          rev.verified_at, rev.source_page, rev.reviewer_principal)
        if rev.signed_payload != expected:
            raise PackageError(f"payload بازبینی فرمول {fid} دست‌کاری شده است")
        if not principals.verify(rev.reviewer_principal, ROLE_REVIEWER, rev.signed_payload, rev.signature):
            raise PackageError(f"امضای بازبینی فرمول {fid} معتبر نیست")


def _decode_approvals(items, code_id, edition_id, identity, principals):
    out, seen = [], set()
    for item in items:
        try:
            rec = ApprovalRecord(**item)
        except TypeError as exc:
            raise PackageError("ساختار تأیید ناسازگار است") from exc
        if rec.approval_id in seen:
            raise PackageError("شناسهٔ تأیید تکراری در بسته")
        seen.add(rec.approval_id)
        if rec.code_id != code_id or rec.edition_id != edition_id:
            raise PackageError("تأیید به ویرایش دیگری مربوط است")
        if rec.identity_sha256 != identity:
            raise PackageError("تأیید به هویت دیگری از همان ویرایش مربوط است")
        try:
            _verify_approval(rec, principals)
        except ApprovalError as exc:
            raise PackageError(str(exc)) from exc
        out.append(rec)
    return tuple(out)


def _forced_status(ed):
    """واردسازی هیچ وضعیت اعتمادی را نمی‌پذیرد؛ بازبینی‌های فرمول باید به‌صورت محلی تکرار شوند."""
    params = {pid: dataclasses.replace(p, verification=VerificationStatus.PENDING)
              for pid, p in ed.parameters.items()}
    return dataclasses.replace(ed, lifecycle=LifecycleStatus.DRAFT,
                               verification=VerificationStatus.PENDING, parameters=params,
                               formula_reviews={})


def stage_edition_package(reg, text, *, principals, authorities, store=None):
    """اعتبارسنجی کامل بدون هیچ تغییر در رجیستری. خروجی: StagedEdition یا خطا."""
    if principals is None:
        raise PackageError("واردسازی بدون هویت‌های احرازشدهٔ محلی مجاز نیست")
    doc = _parse(text)
    family = doc["family"]
    if not isinstance(family, dict) or set(family) != _FAMILY_KEYS:
        raise PackageError("سرآیند خانواده ناقص یا اضافی است")
    _strict_shape(doc)
    try:
        ed = _dec_edition(doc["edition"])
    except (KeyError, TypeError, ValueError) as exc:
        raise PackageError(f"ویرایش ناقص یا ناسازگار است: {exc}") from exc
    if ed.code_id != family["code_id"] or not ed.edition_id:
        raise PackageError("شناسهٔ خانواده یا ویرایش نادرست است")
    _check_data_hash(ed)
    if edition_sha256(ed) != doc["identity_sha256"]:
        raise PackageError("هویت ویرایش با مقدار اعلام‌شده همخوان نیست")
    if review_sha256(ed) != doc["review_sha256"]:
        raise PackageError("digest بازبینی با محتوا همخوان نیست")
    _check_source(ed)
    source_file = None
    if doc["source_file_b64"] is not None:
        try:
            source_file = base64.b64decode(doc["source_file_b64"], validate=True)
        except (binascii.Error, ValueError) as exc:
            raise PackageError("فایل منبع در بسته خوانا نیست") from exc
        if ed.source is None or sha256_bytes(source_file) != ed.source.file_sha256:
            raise PackageError("فایل منبع دست‌کاری شده است؛ هش آن با هش اعلامی همخوان نیست")
    provenance = _check_attestation(ed, principals)
    _check_reviews(ed, principals)
    _check_binding(ed, principals)
    _check_formula_reviews(ed, principals)
    approvals = _decode_approvals(doc["approvals"], ed.code_id, ed.edition_id,
                                  doc["identity_sha256"], principals)

    blocked = []
    if ed.source_attestation is not None:
        if authorities is None:
            blocked.append("مخزن مرجع‌های محلی پیکربندی نشده است")
        elif not authorities.is_authorized(ed.source_attestation.authority):
            blocked.append(f"مرجع {ed.source_attestation.authority!r} در مخزن محلی مجاز نیست یا لغو شده است")

    # تصادم‌ها: هیچ بازنویسی بی‌صدا نیست
    existing_fam = reg._families.get(ed.code_id)
    if existing_fam is not None and (existing_fam.country, existing_fam.title, existing_fam.issuing_body) != (
            family["country"], family["title"], family["issuing_body"]):
        raise ConflictError("سرآیند خانوادهٔ موجود با بسته ناهمخوان است")
    already_present = False
    if existing_fam is not None and ed.edition_id in existing_fam.editions:
        if edition_sha256(existing_fam.editions[ed.edition_id]) != doc["identity_sha256"]:
            raise ConflictError("ویرایشی با همین شناسه اما هویت متفاوت از پیش وجود دارد؛ بازنویسی مجاز نیست")
        already_present = True
    for rec in approvals:
        local = reg._approvals.get(rec.approval_id)
        if local is None or local == rec:
            continue
        if local.revoked_at and not rec.revoked_at:
            continue                       # لغوی که محلی ثبت شده، بسته آن را پاک نمی‌کند
        raise ConflictError("تأیید با همان شناسه اما وضعیت متفاوت از پیش وجود دارد؛ تغییر بی‌صدا مجاز نیست")

    forced = _forced_status(ed)
    return StagedEdition(
        code_id=ed.code_id, edition_id=ed.edition_id, identity_sha256=doc["identity_sha256"],
        package_sha256=doc["package_sha256"], family=dict(family), edition=forced,
        approvals=approvals, source_file=source_file, provenance=provenance,
        claimed_lifecycle=ed.lifecycle.value, claimed_verification=ed.verification.value,
        blocked=tuple(blocked), already_present=already_present)


def commit_staged(reg, staged, *, actor, reason, store=None):
    """ثبت قرنطینه‌نشدهٔ بسته. هر خطایی وضعیت رجیستری را به حالت پیش از فراخوانی برمی‌گرداند."""
    if staged.blocked:
        raise PackageError("بسته قرنطینه است و ثبت نمی‌شود: " + "؛ ".join(staged.blocked))
    if not isinstance(actor, str) or not actor.strip() or not isinstance(reason, str) or not reason.strip():
        raise PackageError("واردکننده و دلیل واردسازی الزامی است")
    fam_exists = staged.code_id in reg._families
    if staged.already_present and all(r.approval_id in reg._approvals for r in staged.approvals):
        return reg.get_edition(staged.code_id, staged.edition_id)
    saved_families = copy.deepcopy(reg._families)
    saved_approvals = dict(reg._approvals)
    saved_events = list(reg._events)
    saved_activation = dict(reg._activation_approvals)
    try:
        if store is not None:
            if staged.source_file is not None:
                store.put(staged.source_file)
            prov = staged.provenance
            if prov is not None:
                existing = store.get_provenance(prov.file_sha256, prov.source_url)
                if existing is None:
                    store.put_provenance(prov.file_sha256, prov.source_url, prov.serialised())
                elif existing != prov.serialised():
                    raise ConflictError("سابقهٔ دریافت متفاوتی برای این فایل و نشانی در مخزن است")
        if not fam_exists:
            reg._families[staged.code_id] = CodeFamily(
                code_id=staged.code_id, country=staged.family["country"], title=staged.family["title"],
                issuing_body=staged.family["issuing_body"], editions={}, history=[])
        fam = reg._families[staged.code_id]
        if staged.edition_id not in fam.editions:
            fam.editions[staged.edition_id] = staged.edition
        for rec in staged.approvals:
            reg._approvals.setdefault(rec.approval_id, rec)
        reg._log("edition_import", staged.edition_id, actor=actor.strip(), reason=reason.strip(),
                 package_sha256=staged.package_sha256, identity_sha256=staged.identity_sha256,
                 claimed_lifecycle=staged.claimed_lifecycle, claimed_verification=staged.claimed_verification)
        return fam.editions[staged.edition_id]
    except BaseException as exc:
        # هر خطایی، حتی غیرRegistryError، پس از تغییر رجیستری باید آن را به حالت پیش از ثبت برگرداند
        reg._families, reg._approvals = saved_families, saved_approvals
        reg._events, reg._activation_approvals = saved_events, saved_activation
        if isinstance(exc, SourceIntegrityError):
            raise ConflictError(f"فایل منبع با مخزن ناسازگار است: {exc}") from exc
        raise


def read_edition_package(path):
    try:
        return Path(path).read_text(encoding="utf-8")
    except OSError as exc:
        raise PackageError(f"بسته خوانا نیست: {exc}") from exc

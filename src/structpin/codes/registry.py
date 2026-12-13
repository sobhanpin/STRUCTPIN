"""هستهٔ ثبت آیین‌نامه‌ها: خانواده‌ها، ویرایش‌ها، انتقال وضعیت، تأیید، فعال‌سازی و بازگشت.

قواعد سخت:
- انتقال عمر و تأیید فقط از مسیرهای مجاز (states.py) انجام می‌شود؛ هیچ مقداردهی مستقیم
  به وضعیت تأیید خارج از `_set_verification` و `_set_parameter_verification` نیست (S2، G-16).
- فعال‌سازی (Effective) و استفاده در محاسبه فقط برای ویرایشی ممکن است که:
  منبع رسمی با هش فایل، هش داده، وضعیت Verified و غیرآزمایشی داشته باشد.
- تغییر داده، منبع یا فراداده‌ٔ هویتی یک ویرایش Verified، تأیید را به Pending برمی‌گرداند (S2).
- تاریخچه append-only است؛ بازگشت (rollback) رویداد جدید ثبت می‌کند و تاریخچه را پاک نمی‌کند.
- اعتبارسنجی تاریخ فقط قواعد بدون ابهام را اجرا می‌کند (قالب، نوع، و بازهٔ اجرا). قواعد زمانی
  حقوقی (ترتیب انتشار/ابلاغ/اجرا، هم‌زیستی، جانشینی) بدون متن رسمی اجرا نمی‌شوند؛ آن‌ها فقط در
  `consistency_report` به‌عنوان وضعیت «نامشخص» گزارش می‌شوند.
"""

import copy
import re

from structpin.codes.errors import RegistryError
from dataclasses import dataclass
from datetime import date as _date
from datetime import datetime, timezone

from structpin.codes.records import (
    CodeEdition, CodeFamily, SourceRef, ParameterRecord,
    ParameterVerification, SourceAttestation, MetadataBinding,
    REVIEW_SCOPE_PER_PARAMETER, REVIEW_SCOPE_EDITION_BULK,
    edition_sha256, review_sha256, sha256_text, strict_json,
)
from structpin.codes.source_store import SourceStore, SourceIntegrityError, sha256_bytes
from structpin.units import REGISTRY, UnitError
from structpin.codes.formulas import (
    FormulaError, FormulaRecord, FormulaReview, formula_digest, formula_review_payload, normalise_formula_units,
    formula_withdrawal_payload, validate_formula, _CLAUSE_RE,
)
from dataclasses import replace as _dc_replace
from structpin.codes.approvals import (
    ApprovalError, ApprovalRecord, PrincipalRegistry, ROLE_APPROVER, ROLE_REVIEWER,
    SCOPE_ACTIVATION, SCOPE_OVERRIDE, SCOPE_PIN, SCOPES, approval_payload, attestation_payload,
    normalise_timestamp, parse_timestamp, review_payload, revocation_payload,
    ACQUISITION_METHODS, ROLE_ACQUIRER, METADATA_STATEMENT, ProvenanceRecord,
    metadata_binding_payload, provenance_payload, validate_publication_url,
)
from structpin.codes.states import (
    LifecycleStatus,
    VerificationStatus,
    check_lifecycle_transition,
    check_verification_transition,
    InvalidTransition,
    VERIFICATION_CAUSE_REVIEW,
    VERIFICATION_CAUSE_CHANGE,
)

EDITION_KINDS = ("edition", "amendment", "circular", "addendum")
SOURCE_KINDS = ("official", "lead")
MUTABLE_METADATA = ("label", "published_date", "issued_date", "effective_from",
                    "effective_until", "coexists_with", "source")
_ISO_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")




# ناهمخوانی‌های زمانی و ابلاغ که تا اصلاح صریح، تأیید و فعال‌سازی ویرایش را نگه می‌دارند (G-15).
# قاعدهٔ اهمیت (materiality) در منابع تأییدشده موجود نیست؛ بنابراین هر ناهمخوانی باز تا اصلاح، مانع است.
# هیچ رد خودکاری انجام نمی‌شود و تاریخ‌ها هرگز نرمال یا اصلاح نمی‌شوند.
BLOCKING_FINDING_KINDS = frozenset({
    "chronology_published_after_issued",
    "chronology_issued_after_effective",
    "notification_date_differs_from_issue_date",
})


@dataclass(frozen=True)
class Finding:
    """شرط قابل مشاهده در داده‌های ثبت‌شده.

    status همیشه یکی از «unresolved» (نیازمند قاعدهٔ رسمی یا تصمیم مالک) یا
    «incomplete» (داده لازم ثبت نشده) است. هیچ وضعیت «resolved» وجود ندارد.
    """
    kind: str
    status: str
    subjects: tuple
    detail: str


def _iso(value):
    """تاریخ ISO با قالب YYYY-MM-DD؛ مقدار خالی مجاز است. هر چیز دیگر خطا می‌دهد."""
    if value is None or value == "":
        return ""
    if not isinstance(value, str):
        raise RegistryError(f"تاریخ باید رشتهٔ ISO باشد؛ نوع دریافتی: {type(value).__name__}")
    if not _ISO_RE.match(value):
        raise RegistryError(f"تاریخ باید به شکل YYYY-MM-DD باشد: {value!r}")
    try:
        _date.fromisoformat(value)
    except ValueError as exc:
        raise RegistryError(f"تاریخ نامعتبر: {value!r}") from exc
    return value


def _validate_source(src):
    if src is None:
        return None
    if not isinstance(src, SourceRef):
        raise RegistryError("source باید SourceRef یا None باشد")
    for name in ("authority", "title", "authority_kind", "notification_no",
                 "notification_date", "url", "file_sha256"):
        if not isinstance(getattr(src, name), str):
            raise RegistryError(f"source.{name} باید رشته باشد")
    if src.authority_kind not in SOURCE_KINDS:
        raise RegistryError(f"authority_kind نامعتبر است: {src.authority_kind!r}")
    _iso(src.notification_date)
    if src.file_sha256 and not _SHA256_RE.match(src.file_sha256):
        raise RegistryError("file_sha256 باید هش SHA-256 (۶۴ نویسهٔ hex) یا خالی باشد")
    if src.url:
        validate_publication_url(src.url)     # G-10: https با میزبان دامنه‌ای معتبر
    return src


def _normalise_metadata(edition_id, *, label, kind, parent_id, published_date, issued_date,
                        effective_from, effective_until, coexists_with, source, is_test_data):
    for name, value in (("label", label), ("kind", kind), ("parent_id", parent_id)):
        if not isinstance(value, str):
            raise RegistryError(f"{name} باید رشته باشد")
    if kind not in EDITION_KINDS:
        raise RegistryError(f"نوع {kind!r} نامعتبر است")
    if kind != "edition" and not parent_id:
        raise RegistryError("اصلاحیه/الحاقیه/بخشنامه باید parent_id داشته باشد")
    if not isinstance(is_test_data, bool):
        raise RegistryError("is_test_data باید bool باشد")
    pub = _iso(published_date)
    iss = _iso(issued_date)
    eff = _iso(effective_from)
    until = _iso(effective_until)
    if until and eff and until < eff:
        raise RegistryError("تاریخ انقضا نمی‌تواند قبل از تاریخ اجرا باشد")
    if not isinstance(coexists_with, (tuple, list)) or not all(
            isinstance(x, str) for x in coexists_with):
        raise RegistryError("coexists_with باید فهرستی از شناسه‌های رشته‌ای باشد")
    co = tuple(coexists_with)
    if len(set(co)) != len(co):
        raise RegistryError("coexists_with شناسهٔ تکراری دارد")
    if edition_id in co:
        raise RegistryError("ویرایش نمی‌تواند با خودش هم‌زیست تعریف شود")
    return {
        "label": label, "kind": kind, "parent_id": parent_id,
        "published_date": pub, "issued_date": iss, "effective_from": eff,
        "effective_until": until, "coexists_with": co,
        "source": _validate_source(source), "is_test_data": is_test_data,
    }


def _normalise_clauses(clauses):
    """فهرست بندهای اعلام‌شدهٔ متن رسمی: رشته‌های غیرخالی و یکتا. هیچ بندی از پیش ساخته نمی‌شود."""
    if not isinstance(clauses, (list, tuple)) or not all(isinstance(c, str) for c in clauses):
        raise RegistryError("clauses باید فهرستی از رشته‌ها باشد")
    if any(not _CLAUSE_RE.match(c) for c in clauses):
        raise RegistryError("شناسهٔ بند نامعتبر است")
    if len(set(clauses)) != len(clauses):
        raise RegistryError("بند تکراری در clauses")
    return tuple(clauses)


def _normalise_methods(methods):
    """روش‌های طراحی اعلام‌شده: فهرست رشته‌های غیرخالی و یکتا. هیچ روشی از پیش فرض نمی‌شود."""
    if not isinstance(methods, (list, tuple)) or not all(isinstance(m, str) for m in methods):
        raise RegistryError("methods باید فهرستی از رشته‌ها باشد")
    if any(not m.strip() for m in methods):
        raise RegistryError("نام روش طراحی نمی‌تواند خالی باشد")
    if len(set(methods)) != len(methods):
        raise RegistryError("روش طراحی تکراری در methods")
    return tuple(methods)


def _validated_basis(value):
    if not isinstance(value, str) or not value:
        raise RegistryError("تاریخ مبنا برای تأیید pin لازم است")
    return _iso(value)


def _windows_overlap(a, b):
    """هم‌پوشانی دو بازهٔ [effective_from, effective_until). بازهٔ بدون تاریخ شروع قابل سنجش نیست."""
    if not a.effective_from or not b.effective_from:
        return False
    start = max(a.effective_from, b.effective_from)
    a_open = not a.effective_until or start < a.effective_until
    b_open = not b.effective_until or start < b.effective_until
    return a_open and b_open


def _utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _aware_utc_timestamp(value):
    """زمان بازبینی باید ISO با منطقهٔ زمانی باشد؛ زمان ساده (بدون منطقه) پذیرفته نمی‌شود."""
    if not isinstance(value, str):
        raise RegistryError("زمان بازبینی باید رشته‌ای ISO باشد")
    try:
        moment = datetime.fromisoformat(value)
    except ValueError as exc:
        raise RegistryError(f"زمان بازبینی نامعتبر است: {value!r}") from exc
    if moment.tzinfo is None or moment.utcoffset() is None:
        raise RegistryError("زمان بازبینی باید منطقهٔ زمانی داشته باشد")
    return moment.astimezone(timezone.utc).isoformat(timespec="seconds")


_CREDENTIAL_FIELDS = ("principal_id", "signature")


class CodeRegistry:
    def __init__(self, principals=None, authorities=None):
        self._families = {}
        self._checkpoints = {}
        self._events = []      # تاریخچهٔ کل، append-only
        # S5 (G-14): هویت‌های احرازشده. بدون این مؤلفه هیچ امضایی پذیرفته نمی‌شود (fail closed).
        self.principals = principals
        # G-10: مخزن نسخه‌دار مرجع‌های مجاز (AuthorityTrustStore). بدون آن هیچ منبعی احراز نمی‌شود.
        self.authorities = authorities
        self._approvals = {}               # approval_id -> ApprovalRecord (append-only، پس از بازگشت هم باقی می‌ماند)
        self._activation_approvals = {}    # (code_id, edition_id) -> approval_id فعال‌سازی

    # ---------- ساخت ----------
    def add_family(self, code_id, country, title, issuing_body):
        if code_id in self._families:
            raise RegistryError(f"خانواده {code_id} تکراری است")
        self._families[code_id] = CodeFamily(code_id=code_id, country=country, title=title,
                                             issuing_body=issuing_body)
        self._log("add_family", code_id)
        return self._families[code_id]

    def add_edition(self, code_id, edition_id, label, kind, *, parent_id="", published_date="",
                    issued_date="", effective_from="", effective_until="", coexists_with=(),
                    source=None, is_test_data=False, methods=(), clauses=()):
        fam = self._family(code_id)
        if not isinstance(edition_id, str) or not edition_id:
            raise RegistryError("شناسهٔ ویرایش باید رشتهٔ غیرخالی باشد")
        if edition_id in fam.editions:
            raise RegistryError(f"ویرایش {edition_id} تکراری است")
        meta = _normalise_metadata(
            edition_id, label=label, kind=kind, parent_id=parent_id,
            published_date=published_date, issued_date=issued_date,
            effective_from=effective_from, effective_until=effective_until,
            coexists_with=coexists_with, source=source, is_test_data=is_test_data)
        if meta["parent_id"] and meta["parent_id"] not in fam.editions:
            raise RegistryError(f"ویرایش مبنای {meta['parent_id']} ثبت نشده است")
        ed = CodeEdition(
            edition_id=edition_id, code_id=code_id, label=meta["label"], kind=meta["kind"],
            parent_id=meta["parent_id"], published_date=meta["published_date"],
            issued_date=meta["issued_date"], effective_from=meta["effective_from"],
            effective_until=meta["effective_until"], coexists_with=meta["coexists_with"],
            source=meta["source"], is_test_data=meta["is_test_data"],
            methods=_normalise_methods(methods), clauses=_normalise_clauses(clauses),
        )
        fam.editions[edition_id] = ed
        self._log("add_edition", edition_id, kind=kind)
        self._record_findings(code_id, edition_id, actor="", trigger="add_edition")
        return ed

    def update_edition(self, code_id, edition_id, *, actor, reason, **changes):
        """به‌روزرسانی فراداده‌های هویتی یک ویرایش با اعتبارسنجی کامل و ثبت رویداد.

        فقط فیلدهای ``MUTABLE_METADATA`` پذیرفته می‌شوند. ``kind``، ``parent_id``،
        ``is_test_data`` و وضعیت‌ها از این مسیر تغییر نمی‌کنند. اگر ویرایش Verified باشد،
        تغییر هویتی تأیید را به Pending برمی‌گرداند. بدون تغییر واقعی، هیچ رویدادی ثبت نمی‌شود.
        """
        if not reason:
            raise RegistryError("دلیل تغییر فراداده لازم است")
        unknown = sorted(set(changes) - set(MUTABLE_METADATA))
        if unknown:
            raise RegistryError(f"فیلدهای {unknown} از این مسیر قابل تغییر نیستند")
        ed = self._edition(code_id, edition_id)
        current = {name: getattr(ed, name) for name in MUTABLE_METADATA}
        merged = {**current, **changes}
        meta = _normalise_metadata(
            edition_id, label=merged["label"], kind=ed.kind, parent_id=ed.parent_id,
            published_date=merged["published_date"], issued_date=merged["issued_date"],
            effective_from=merged["effective_from"], effective_until=merged["effective_until"],
            coexists_with=merged["coexists_with"], source=merged["source"],
            is_test_data=ed.is_test_data)
        changed = [name for name in MUTABLE_METADATA if meta[name] != current[name]]
        if not changed:
            return ed
        open_before = self._finding_kinds(code_id, edition_id)
        before = edition_sha256(ed)
        for name in changed:
            setattr(ed, name, meta[name])
        after = edition_sha256(ed)
        self._clear_reviews(ed)
        if "source" in changed:
            self._clear_source_evidence(ed)
        if ed.verification == VerificationStatus.VERIFIED:
            self._reset_after_change(ed, reason=f"metadata changed: {', '.join(changed)}")
        self._log("metadata", edition_id, actor=actor, reason=reason, changed=changed,
                  old_sha=before, new_sha=after)
        self._record_findings(code_id, edition_id, actor=actor, trigger="metadata")
        for kind in sorted(open_before - self._finding_kinds(code_id, edition_id)):
            self._log("finding_cleared", edition_id, actor=actor, reason=reason, kind=kind)
        return ed

    def add_parameter(self, code_id, edition_id, param):
        """پارامتر با منشأ به ویرایش افزوده می‌شود؛ تغییر داده تأیید را Pending می‌کند."""
        if not isinstance(param, ParameterRecord):
            raise RegistryError("param باید ParameterRecord باشد")
        try:
            REGISTRY.resolve(param.unit)
        except UnitError as exc:
            raise RegistryError(f"واحد پارامتر {param.param_id} ناشناخته است: {exc}") from exc
        ed = self._edition(code_id, edition_id)
        if param.param_id in ed.parameters:
            raise RegistryError(f"پارامتر {param.param_id} تکراری است")
        ed.parameters[param.param_id] = param
        self._refresh_data_hash(ed, changed_by="add_parameter")
        return ed

    # ---------- وضعیت ----------
    def transition_lifecycle(self, code_id, edition_id, target, *, actor, reason="", approval_id=None):
        """انتقال چرخهٔ عمر. فعال‌سازی (Effective) بدون شیء تأیید صریح و معتبر رد می‌شود (S5، G-14)."""
        ed = self._edition(code_id, edition_id)
        if target == LifecycleStatus.EFFECTIVE:
            blocking = self.open_blocking_findings(code_id, edition_id)
            if blocking:
                self._record_findings(code_id, edition_id, actor=actor, trigger="activation_attempt")
                raise InvalidTransition("فعال‌سازی ممکن نیست؛ ناهمخوانی باز وجود دارد (G-15): "
                                        + "؛ ".join(f.kind for f in blocking))
            self._require_activation_fields(ed)
            if approval_id is None:
                raise InvalidTransition("فعال‌سازی نیازمند شیء تأیید صریح است (G-14)")
            problems = self.trust_problems(code_id, ed) + self.check_approval(
                approval_id, scope=SCOPE_ACTIVATION, code_id=code_id, edition_id=edition_id)
            if problems:
                raise InvalidTransition("فعال‌سازی رد شد: " + "؛ ".join(problems))
        check_lifecycle_transition(ed.lifecycle, target)
        old = ed.lifecycle
        ed.lifecycle = target
        if target == LifecycleStatus.EFFECTIVE:
            self._activation_approvals[(code_id, edition_id)] = approval_id
        self._log("lifecycle", edition_id, actor=actor, old=old.value, new=target.value, reason=reason,
                  approval_id=approval_id or "")
        return ed

    def verify(self, code_id, edition_id, *, source, actor):
        """LEGACY (D-S3-1): ثبت یک اعلام تأیید یکجا؛ هرگز تأیید معتبر تولید نمی‌کند.

        امضای قدیمی حفظ شده است. این فراخوانی فقط قرائن ``edition_bulk`` را در
        ``legacy_bulk_reviews`` ثبت می‌کند و وضعیت ویرایش و پارامترها را تغییر نمی‌دهد.
        منبع به ویرایش متصل نمی‌شود و احراز نمی‌شود. فعال‌سازی و pin فقط با تأیید
        بازبینی‌فردی و احراز منبع (``verify_parameter`` و ``attest_source``) ممکن است.
        """
        ed = self._edition(code_id, edition_id)
        if ed.is_test_data:
            raise RegistryError("داده آزمایشی قابل تأیید نیست")
        if source is None or not source.is_official():
            raise RegistryError("تأیید فقط با منبع رسمی (authority_kind='official') مجاز است")
        if not source.file_sha256:
            raise RegistryError("تأیید بدون هش فایل مرجع مجاز نیست")
        if not ed.parameters:
            raise RegistryError("ویرایش بدون پارامتر را نمی‌توان تأیید کرد")
        check_verification_transition(ed.verification, VerificationStatus.VERIFIED,
                                      cause=VERIFICATION_CAUSE_REVIEW)
        _validate_source(source)
        stamp = _utc_now()
        for param in ed.parameters.values():
            self._store_legacy_bulk(ed, param, verified_by=actor, verified_at=stamp,
                                    source_sha256=source.file_sha256)
        self._log("legacy_bulk_declaration", edition_id, actor=actor, authoritative=False,
                  source_sha256=source.file_sha256)
        return ed

    def attest_source(self, code_id, edition_id, *, store, source, actor, credential=None, attested_at=None):
        """احراز اصالت منبع (G-10).

        شرط‌ها: مرجع در مخزن نسخه‌دار مرجع‌های مجاز فعال باشد؛ نشانی انتشار https معتبر باشد؛ سابقهٔ
        دریافت امضاشده برای همین (هش، نشانی) وجود داشته باشد و با فایل همخوان باشد؛ هش فایل در مخزن
        بازمحاسبه شود. با credential، نام احراز‌کننده باید با هویت امضاکننده یکی باشد. احراز
        بدون امضا ثبت می‌شود ولی برای فعال‌سازی و pin کافی نیست.
        """
        ed = self._edition(code_id, edition_id)
        if self.authorities is None:
            raise RegistryError("مخزن مرجع‌های مجاز پیکربندی نشده است؛ احراز منبع ممکن نیست")
        if not isinstance(store, SourceStore):
            raise RegistryError("store باید SourceStore باشد")
        if ed.is_test_data:
            raise RegistryError("داده آزمایشی احراز اصالت نمی‌شود")
        if not isinstance(source, SourceRef):
            raise RegistryError("source باید SourceRef باشد")
        if not source.is_official():
            raise RegistryError("فقط منبع رسمی قابل احراز اصالت است")
        _validate_source(source)
        if not source.file_sha256:
            raise RegistryError("هش اعلامی منبع لازم است")
        if not source.url:
            raise RegistryError("نشانی یا ارجاع انتشار منبع ثبت نشده است")
        if not isinstance(actor, str) or not actor.strip():
            raise RegistryError("نام احراز‌کننده الزامی است")
        if not self.authorities.is_authorized(source.authority):
            raise RegistryError(f"مرجع {source.authority!r} در مخزن مرجع‌های مجاز فعال نیست")
        try:
            data = store.get(source.file_sha256)
        except SourceIntegrityError as exc:
            raise RegistryError(str(exc)) from exc
        recomputed = sha256_bytes(data)
        if recomputed != source.file_sha256:
            raise RegistryError("هش بازمحاسبه‌شدهٔ فایل با هش اعلامی همخوانی ندارد")
        provenance = self._load_provenance(store, source)
        attester = actor.strip()
        principal, signature, payload = "", "", ""
        if credential is not None:
            principal, signature = self._credential(credential)
            if principal != attester:
                raise RegistryError("نام احراز‌کننده باید با هویت امضاکننده یکی باشد")
            payload = attestation_payload(code_id, edition_id, recomputed, source.authority, principal)
            if not self._sig_ok(principal, ROLE_REVIEWER, payload, signature):
                raise RegistryError("امضای احراز منبع معتبر نیست")
        if ed.source is not None and ed.source != source:
            # G-15: هیچ فراداده‌ای بی‌صدا بازنویسی نمی‌شود. اختلاف ثبت و رویداد حسابرسی می‌شود؛ اصلاح فقط از مسیر
            # صریح update_edition (با رویداد) انجام می‌شود.
            import dataclasses as _dc
            differing = sorted(f.name for f in _dc.fields(SourceRef)
                               if getattr(ed.source, f.name) != getattr(source, f.name))
            self._log("source_conflict", edition_id, actor=attester, fields=differing)
            raise RegistryError("منبع احراز‌شده با سابقهٔ ثبت‌شدهٔ ویرایش متفاوت است؛ هیچ فیلدی بی‌صدا "
                                f"بازنویسی نمی‌شود (فیلدهای مختلف: {', '.join(differing)}). ابتدا اصلاح صریح ویرایش")
        if ed.source is None:
            ed.source = source
            self._clear_source_evidence(ed)
            self._clear_reviews(ed)
            if ed.verification == VerificationStatus.VERIFIED:
                self._reset_after_change(ed, reason="source changed")
        # زمان احراز: پیش‌فرض زمان فعلی؛ مقدار صریح (مثلاً در آزمون‌ها) باید ISO با منطقهٔ زمانی باشد.
        # این زمان جزو digest بازبینی و در نتیجه snapshot و provenance است؛ بدون مقدار صریح، هر اجرا
        # به‌خاطر ثانیهٔ متفاوت هویت متفاوت می‌سازد.
        if attested_at is None:
            stamp = _utc_now()
        else:
            try:
                parsed = datetime.fromisoformat(attested_at)
            except (TypeError, ValueError) as exc:
                raise RegistryError("attested_at باید زمان ISO باشد") from exc
            if parsed.tzinfo is None:
                raise RegistryError("attested_at باید منطقهٔ زمانی داشته باشد")
            stamp = attested_at
        ed.source_attestation = SourceAttestation(
            file_sha256=recomputed, authority=source.authority, attested_by=attester,
            attested_at=stamp, store_ref=f"sha256:{recomputed}",
            attested_by_principal=principal, signature=signature, signed_payload=payload,
            provenance_principal=provenance.acquired_by, provenance_payload=provenance.signed_payload,
            provenance_signature=provenance.signature, authority_version=self.authorities.version,
            authority_trust_digest=self.authorities.digest())
        self._log("source_attestation", edition_id, actor=attester, file_sha256=recomputed,
                  authority=source.authority, authenticated=bool(principal))
        self._finalize_verification(ed, attester)
        return ed.source_attestation

    def verify_parameter(self, code_id, edition_id, param_id, *, actor, verified_at, source_page,
                         credential=None):
        """بازبینی مستقل یک پارامتر (S3، G-08) با امضای اختیاری هویت احرازشده (S5، G-14).

        ``credential=(principal_id, signature)``: امضای HMAC روی payload بازبینی با کلید هویت
        دارای نقش reviewer. نام ``actor`` باید با همان هویت یکسان باشد. بدون credential، سابقه
        ثبت می‌شود ولی برای فعال‌سازی و pin کافی نیست.
        """
        ed = self._edition(code_id, edition_id)
        if ed.is_test_data:
            raise RegistryError("داده آزمایشی قابل بازبینی نیست")
        if ed.verification == VerificationStatus.REJECTED:
            raise RegistryError("ویرایش رد شده است؛ ابتدا بررسی مجدد لازم است")
        self._require_attested_source(ed)
        if param_id not in ed.parameters:
            raise RegistryError(f"پارامتر {param_id} در {edition_id} ثبت نشده است")
        param = ed.parameters[param_id]
        if param.is_test_data:
            raise RegistryError("پارامتر آزمایشی قابل بازبینی نیست")
        if not isinstance(actor, str) or not actor.strip():
            raise RegistryError("verified_by الزامی است")
        if not isinstance(source_page, str) or not source_page.strip():
            raise RegistryError("source_page الزامی است")
        if not param.clause_ref:
            raise RegistryError("پارامتر بدون clause_ref قابل بازبینی نیست")
        stamp = _aware_utc_timestamp(verified_at)
        attester = actor.strip()
        page = source_page.strip()
        identity = edition_sha256(ed)
        principal, signature, payload = "", "", ""
        if credential is not None:
            principal, signature = self._credential(credential)
            if principal != attester:
                raise RegistryError("نام بازبین باید با هویت امضاکننده یکی باشد")
            payload = review_payload(code_id, edition_id, identity, param_id, param.digest(),
                                     param.clause_ref, page, ed.source.file_sha256, stamp, principal)
            if not self._sig_ok(principal, ROLE_REVIEWER, payload, signature):
                raise RegistryError("امضای بازبینی معتبر نیست")
        self._store_review(ed, param, verified_by=attester, verified_at=stamp, source_page=page,
                           scope=REVIEW_SCOPE_PER_PARAMETER, principal=principal,
                           signature=signature, identity=identity, payload=payload)
        self._set_parameter_verification(ed, VerificationStatus.VERIFIED,
                                         cause=VERIFICATION_CAUSE_REVIEW, params=[param])
        self._log("parameter_review", edition_id, actor=attester, param_id=param_id,
                  clause_ref=param.clause_ref, source_page=page, authenticated=bool(principal))
        self._finalize_verification(ed, attester)
        return ed.parameter_verifications[param_id]

    # ---------- S5: هویت، امضا، تأیید و لغو ----------
    def _credential(self, credential):
        if self.principals is None:
            raise RegistryError("هویت‌ها پیکربندی نشده‌اند؛ امضا پذیرفته نمی‌شود")
        if not (isinstance(credential, tuple) and len(credential) == len(_CREDENTIAL_FIELDS)
                and all(isinstance(x, str) and x for x in credential)):
            raise RegistryError("credential باید (principal_id, signature) از رشته‌های غیرخالی باشد")
        return credential

    def _sig_ok(self, principal_id, role, text, signature):
        return (self.principals is not None and bool(principal_id)
                and self.principals.verify(principal_id, role, text, signature))

    def _reviewer_principals(self, ed):
        found = {r.reviewer_principal for r in ed.parameter_verifications.values() if r.reviewer_principal}
        if ed.source_attestation is not None and ed.source_attestation.attested_by_principal:
            found.add(ed.source_attestation.attested_by_principal)
        return found

    def trust_problems(self, code_id, ed):
        """چرا این ویرایش برای فعال‌سازی و pin معتبر نیست؟ فهرست خالی یعنی معتبر.

        منبع: احراز امضاشده با هویت یکسان با نام احراز‌کننده، سابقهٔ دریافت امضاشده، مرجع فعال در مخزن،
        و تأیید انسانی امضاشدهٔ مشخصات. بازبینی‌ها: امضا و payload همخوان با وضعیت فعلی.
        """
        if self.principals is None:
            return ["هویت‌ها پیکربندی نشده‌اند (principals)"]
        problems = []
        att = ed.source_attestation
        if ed.source is None or att is None or att.file_sha256 != ed.source.file_sha256:
            problems.append("منبع احراز اصالت نشده است")
        elif not att.attested_by_principal:
            problems.append("احراز منبع با هویت امضاشده نیست")
        elif not self._sig_ok(att.attested_by_principal, ROLE_REVIEWER, att.signed_payload, att.signature):
            problems.append("امضای احراز منبع معتبر نیست")
        elif att.signed_payload != attestation_payload(code_id, ed.edition_id, att.file_sha256,
                                                       att.authority, att.attested_by_principal):
            problems.append("payload احراز منبع با سابقه همخوان نیست")
        if att is not None and ed.source is not None and att.file_sha256 == ed.source.file_sha256:
            if att.attested_by_principal and att.attested_by != att.attested_by_principal:
                problems.append("نام احراز‌کننده با هویت امضاکننده همخوان نیست")
            problems.extend(self._stored_provenance_problems(att, ed.source.url))
            if self.authorities is None:
                problems.append("مخزن مرجع‌های مجاز پیکربندی نشده است")
            else:
                problems.extend(self.authorities.entry_problems(att.authority))
        if ed.metadata_binding is None:
            problems.append("مشخصات ابلاغیه با هش فایل تأیید انسانی امضاشده ندارد")
        else:
            problems.extend(self._binding_problems(ed))
        identity = edition_sha256(ed)
        source_sha = ed.source.file_sha256 if ed.source else ""
        for pid, param in ed.parameters.items():
            rec = ed.parameter_verifications.get(pid)
            if rec is None or rec.review_scope != REVIEW_SCOPE_PER_PARAMETER:
                problems.append(f"{pid}: بازبینی فردی ندارد")
                continue
            if not rec.reviewer_principal:
                problems.append(f"{pid}: بازبینی هویت امضاشده ندارد")
                continue
            if not self._sig_ok(rec.reviewer_principal, ROLE_REVIEWER, rec.signed_payload, rec.signature):
                problems.append(f"{pid}: امضای بازبینی معتبر نیست")
                continue
            expected = review_payload(code_id, ed.edition_id, rec.identity_sha256, pid, param.digest(),
                                      param.clause_ref, rec.source_page, rec.source_sha256,
                                      rec.verified_at, rec.reviewer_principal)
            if (rec.signed_payload != expected or rec.identity_sha256 != identity
                    or rec.param_digest != param.digest() or rec.source_sha256 != source_sha):
                problems.append(f"{pid}: بازبینی با هویت یا مقدار فعلی همخوان نیست")
        return problems

    def review_payload_for(self, code_id, edition_id, param_id, *, actor, verified_at, source_page):
        """متن دقیقی که بازبین باید امضا کند (همان منطق verify_parameter)."""
        ed = self._edition(code_id, edition_id)
        param = ed.parameters[param_id]
        return review_payload(code_id, edition_id, edition_sha256(ed), param_id, param.digest(),
                              param.clause_ref, source_page.strip(), ed.source.file_sha256,
                              _aware_utc_timestamp(verified_at), actor.strip())

    def attestation_payload_for(self, code_id, edition_id, source, *, actor):
        return attestation_payload(code_id, edition_id, source.file_sha256, source.authority, actor.strip())

    def approval_payload_for(self, code_id, edition_id, *, scope, approver, approved_at, reason,
                             date_basis="", subject=None):
        ed = self._edition(code_id, edition_id)
        return approval_payload(scope, code_id, edition_id, edition_sha256(ed), ed.data_sha256,
                                ed.source.file_sha256 if ed.source else "",
                                date_basis if scope == SCOPE_PIN else "", approver,
                                normalise_timestamp(approved_at, "زمان تصویب"), reason,
                                {} if subject is None else subject)

    def revocation_payload_for(self, approval_id, *, approver, revoked_at, reason):
        return revocation_payload(approval_id, approver, normalise_timestamp(revoked_at, "زمان لغو"), reason)

    def approve(self, code_id, edition_id, *, scope, approver, signature, approved_at, reason,
                date_basis="", subject=None):
        """ثبت تأیید امضاشده (S5، G-14). تأییدکننده باید نقش approver و امضای معتبر داشته باشد.

        - ``activation``: ویرایش Issued، Verified و معتبر؛ تأیید پس از همهٔ بازبینی‌ها و احراز.
        - ``pin``: ویرایش Effective و معتبر، و لازم‌الاجرا در ``date_basis``.
        - ``override``: موضوع override (از ``OverrideRecord.subject``) به‌همراه تأیید.
        تأییدکننده نمی‌تواند بازبین یا احراز‌کنندهٔ همان ویرایش باشد. تأیید تکراری (payload یکسان)
        همان شیء قبلی را برمی‌گرداند.
        """
        if self.principals is None:
            raise ApprovalError("هویت‌ها پیکربندی نشده‌اند؛ تأیید ثبت نمی‌شود")
        if scope not in SCOPES:
            raise ApprovalError(f"دامنهٔ تأیید ناشناخته: {scope!r}")
        if not isinstance(reason, str) or not reason.strip():
            raise ApprovalError("دلیل تأیید لازم است")
        if not self.principals.has_role(approver, ROLE_APPROVER):
            raise ApprovalError("تأییدکننده نقش approver ندارد")
        ed = self._edition(code_id, edition_id)
        stamp = normalise_timestamp(approved_at, "زمان تصویب")
        basis = date_basis if scope == SCOPE_PIN else ""
        if scope == SCOPE_PIN:
            basis = _validated_basis(date_basis)
        subj = {} if subject is None else subject
        if scope == SCOPE_ACTIVATION:
            if ed.lifecycle != LifecycleStatus.ISSUED:
                raise ApprovalError("تأیید فعال‌سازی فقط برای ویرایش Issued مجاز است")
            if ed.verification != VerificationStatus.VERIFIED:
                raise ApprovalError("تأیید فعال‌سازی فقط برای ویرایش Verified مجاز است")
            problems = self.trust_problems(code_id, ed)
            if problems:
                raise ApprovalError("تأیید رد شد: " + "؛ ".join(problems))
        elif scope == SCOPE_PIN:
            if ed.lifecycle != LifecycleStatus.EFFECTIVE:
                raise ApprovalError("تأیید pin فقط برای ویرایش Effective مجاز است")
            problems = self.trust_problems(code_id, ed)
            if problems:
                raise ApprovalError("تأیید رد شد: " + "؛ ".join(problems))
            if not self.is_in_force(code_id, edition_id, basis):
                raise ApprovalError(f"{edition_id} در تاریخ مبنای {basis} لازم‌الاجرا نیست")
        elif not subj:
            raise ApprovalError("تأیید override بدون موضوع")
        reviewers = self._reviewer_principals(ed)
        if approver in reviewers:
            raise ApprovalError("تأییدکننده نمی‌تواند بازبین یا احراز‌کنندهٔ همان ویرایش باشد")
        if scope != SCOPE_OVERRIDE:
            for latest in self._latest_evidence_times(ed):
                if parse_timestamp(stamp) < parse_timestamp(latest):
                    raise ApprovalError("زمان تصویب قبل از زمان بازبینی یا احراز منبع است")
        payload = approval_payload(scope, code_id, edition_id, edition_sha256(ed), ed.data_sha256,
                                   ed.source.file_sha256 if ed.source else "", basis, approver, stamp,
                                   reason, subj)
        if not self.principals.verify(approver, ROLE_APPROVER, payload, signature):
            raise ApprovalError("امضای تأیید معتبر نیست")
        approval_id = sha256_text(payload)
        if approval_id in self._approvals:
            return self._approvals[approval_id]
        record = ApprovalRecord(
            approval_id=approval_id, scope=scope, code_id=code_id, edition_id=edition_id,
            identity_sha256=edition_sha256(ed), data_sha256=ed.data_sha256,
            source_sha256=ed.source.file_sha256 if ed.source else "", date_basis=basis,
            approver=approver, approved_at=stamp, reason=reason, subject_json=strict_json(subj),
            signed_payload=payload, signature=signature)
        self._approvals[approval_id] = record
        self._log("approval", edition_id, approval_id=approval_id, scope=scope, approver=approver,
                  approved_at=stamp)
        return record

    def _latest_evidence_times(self, ed):
        times = [r.verified_at for r in ed.parameter_verifications.values() if r.verified_at]
        if ed.source_attestation is not None and ed.source_attestation.attested_at:
            times.append(ed.source_attestation.attested_at)
        return times

    def revoke_approval(self, approval_id, *, approver, signature, revoked_at, reason):
        """لغو یک تأیید امضاشده. تأیید لغوشده دیگر برای pin یا فعال‌سازی معتبر نیست."""
        record = self.get_approval(approval_id)
        if not self.principals or not self.principals.has_role(approver, ROLE_APPROVER):
            raise ApprovalError("لغو کننده باید نقش approver داشته باشد")
        if record.revoked_at:
            raise ApprovalError("این تأیید قبلاً لغو شده است")
        if not isinstance(reason, str) or not reason.strip():
            raise ApprovalError("دلیل لغو لازم است")
        stamp = normalise_timestamp(revoked_at, "زمان لغو")
        payload = revocation_payload(approval_id, approver, stamp, reason)
        if not self.principals.verify(approver, ROLE_APPROVER, payload, signature):
            raise ApprovalError("امضای لغو معتبر نیست")
        updated = _dc_replace(record, revoked_at=stamp, revoked_by=approver,
                              revocation_reason=reason, revocation_signature=signature)
        self._approvals[approval_id] = updated
        self._log("revocation", record.edition_id, approval_id=approval_id, approver=approver,
                  revoked_at=stamp)
        return updated

    def get_approval(self, approval_id):
        if approval_id not in self._approvals:
            raise ApprovalError(f"شیء تأیید {approval_id!r} وجود ندارد")
        return self._approvals[approval_id]

    def approvals(self):
        return list(self._approvals.values())

    def activation_approval(self, code_id, edition_id):
        return self._activation_approvals.get((code_id, edition_id))

    def check_approval(self, approval_id, *, scope, code_id, edition_id, subject=None, date_basis=None):
        """مشکلات یک تأیید برای استفادهٔ فعلی. فهرست خالی یعنی معتبر و همخوان با وضعیت فعلی."""
        if approval_id is None or approval_id not in self._approvals:
            return ["شیء تأیید وجود ندارد"]
        rec = self._approvals[approval_id]
        problems = []
        if rec.revoked_at:
            problems.append("تأیید لغو شده است")
        if rec.scope != scope or rec.code_id != code_id or rec.edition_id != edition_id:
            problems.append("دامنه یا هویت تأیید همخوان نیست")
            return problems
        ed = self._edition(code_id, edition_id)
        if rec.identity_sha256 != edition_sha256(ed):
            problems.append("هویت ویرایش پس از تأیید تغییر کرده است")
        if rec.data_sha256 != ed.data_sha256 or rec.source_sha256 != (ed.source.file_sha256 if ed.source else ""):
            problems.append("داده یا منبع پس از تأیید تغییر کرده است")
        if date_basis is not None and rec.date_basis != date_basis:
            problems.append("تاریخ مبنای تأیید با مبنای جاری همخوان نیست")
        if subject is not None and rec.subject() != subject:
            problems.append("موضوع تأیید همخوان نیست")
        expected_payload = approval_payload(rec.scope, rec.code_id, rec.edition_id, rec.identity_sha256,
                                            rec.data_sha256, rec.source_sha256, rec.date_basis,
                                            rec.approver, rec.approved_at, rec.reason, rec.subject())
        if rec.signed_payload != expected_payload:
            problems.append("payload تأیید با فیلدهای ذخیره‌شده همخوان نیست (احتمال دست‌کاری)")
        if not self._sig_ok(rec.approver, ROLE_APPROVER, rec.signed_payload, rec.signature):
            problems.append("امضای تأیید معتبر نیست")
        return problems

    # ---------- G-10: سابقهٔ دریافت، تأیید مشخصات ----------
    def _load_provenance(self, store, source):
        try:
            text = store.get_provenance(source.file_sha256, source.url)
        except SourceIntegrityError as exc:
            raise RegistryError(str(exc)) from exc
        if text is None:
            raise RegistryError("سابقهٔ دریافت امضاشده برای این فایل و نشانی ثبت نشده است")
        try:
            rec = ProvenanceRecord.from_serialised(text)
        except ApprovalError as exc:
            raise RegistryError(str(exc)) from exc
        problems = self._provenance_problems(rec, source.file_sha256, source.url)
        if problems:
            raise RegistryError("سابقهٔ دریافت معتبر نیست: " + "؛ ".join(problems))
        return rec

    def _provenance_problems(self, rec, file_sha256, url):
        problems = []
        if rec.file_sha256 != file_sha256:
            problems.append("هش فایل در سابقه با فایل همخوان نیست")
        if rec.source_url != url:
            problems.append("نشانی در سابقه با نشانی انتشار همخوان نیست")
        expected = provenance_payload(rec.file_sha256, rec.source_url, rec.acquired_by, rec.acquired_at, rec.method)
        if rec.signed_payload != expected:
            problems.append("payload سابقه با فیلدهای ذخیره‌شده همخوان نیست (احتمال دست‌کاری)")
        if not self._sig_ok(rec.acquired_by, ROLE_ACQUIRER, rec.signed_payload, rec.signature):
            problems.append("امضای سابقهٔ دریافت معتبر نیست")
        return problems

    def _stored_provenance_problems(self, att, url):
        import json
        if not att.provenance_principal:
            return ["سابقهٔ دریافت امضاشده ندارد"]
        try:
            data = json.loads(att.provenance_payload)
        except ValueError:
            return ["payload سابقهٔ دریافت خوانا نیست"]
        problems = []
        if data.get("kind") != "acquisition_provenance":
            problems.append("نوع payload سابقهٔ دریافت نادرست است")
        if data.get("file_sha256") != att.file_sha256:
            problems.append("سابقهٔ دریافت برای فایل دیگری است")
        if data.get("source_url") != url:
            problems.append("سابقهٔ دریافت برای نشانی دیگری است")
        if not self._sig_ok(att.provenance_principal, ROLE_ACQUIRER, att.provenance_payload, att.provenance_signature):
            problems.append("امضای سابقهٔ دریافت معتبر نیست")
        return problems

    def acquisition_payload_for(self, file_sha256, source_url, *, acquired_by, method, acquired_at):
        return provenance_payload(file_sha256, source_url, acquired_by.strip(), _aware_utc_timestamp(acquired_at), method)

    def record_acquisition(self, store, *, file_sha256, source_url, acquired_by, method, acquired_at, signature):
        """ثبت تغییرناپذیر سابقهٔ دریافت امضاشده برای یک فایل مخزن و یک نشانی (G-10، بند ۳).

        این سابقه ثبت «چه کسی، از کجا، کی، با چه روشی» است. اصالت منبع را ثابت نمی‌کند.
        """
        if not isinstance(store, SourceStore):
            raise RegistryError("store باید SourceStore باشد")
        if self.principals is None:
            raise RegistryError("هویت‌ها پیکربندی نشده‌اند؛ سابقهٔ دریافت ثبت نمی‌شود")
        if not isinstance(file_sha256, str) or not _SHA256_RE.match(file_sha256):
            raise RegistryError("هش فایل باید SHA-256 معتبر باشد")
        if not store.has(file_sha256):
            raise RegistryError("فایل در مخزن نیست؛ سابقه برای فایل ثبت‌نشده ثبت نمی‌شود")
        validate_publication_url(source_url)
        if method not in ACQUISITION_METHODS:
            raise RegistryError(f"روش دریافت ناشناخته: {method!r}")
        if not isinstance(acquired_by, str) or not acquired_by.strip():
            raise RegistryError("دریافت‌کننده الزامی است")
        payload = self.acquisition_payload_for(file_sha256, source_url, acquired_by=acquired_by,
                                               method=method, acquired_at=acquired_at)
        stamp = _aware_utc_timestamp(acquired_at)
        if not self._sig_ok(acquired_by.strip(), ROLE_ACQUIRER, payload, signature):
            raise RegistryError("امضای سابقهٔ دریافت معتبر نیست")
        record = ProvenanceRecord(file_sha256=file_sha256, source_url=source_url,
                                  acquired_by=acquired_by.strip(), acquired_at=stamp, method=method,
                                  signed_payload=payload, signature=signature)
        try:
            store.put_provenance(file_sha256, source_url, record.serialised())
        except SourceIntegrityError as exc:
            raise RegistryError(str(exc)) from exc
        self._log("acquisition_provenance", "", actor=record.acquired_by, file_sha256=file_sha256,
                  source_url=source_url, method=method)
        return record

    def metadata_binding_payload_for(self, code_id, edition_id, *, actor, bound_at):
        ed = self._edition(code_id, edition_id)
        src = ed.source
        return metadata_binding_payload(src.file_sha256, src.authority, src.title, src.notification_no,
                                        src.notification_date, src.url, actor.strip(),
                                        _aware_utc_timestamp(bound_at))

    def bind_source_metadata(self, code_id, edition_id, *, actor, credential, bound_at):
        """تأیید انسانی امضاشده: مشخصات ابلاغیه با هش فایل تطبیق داده شده است (G-10، بند ۵).

        امضا اجباری است. این تأیید بررسی انسانی است و اصالت خودکار سند، یا تأیید ناشر، را ثابت نمی‌کند.
        با هر تغییر منبع پاک می‌شود.
        """
        ed = self._edition(code_id, edition_id)
        if credential is None:
            raise RegistryError("تأیید مشخصات بدون امضای هویت احرازشده مجاز نیست")
        principal, signature = self._credential(credential)
        if not isinstance(actor, str) or principal != actor.strip():
            raise RegistryError("نام تأییدکننده باید با هویت امضاکننده یکی باشد")
        if (ed.source is None or ed.source_attestation is None
                or ed.source_attestation.file_sha256 != ed.source.file_sha256):
            raise RegistryError("پیش از تأیید مشخصات، منبع باید احراز شود")
        stamp = _aware_utc_timestamp(bound_at)
        src = ed.source
        payload = metadata_binding_payload(src.file_sha256, src.authority, src.title, src.notification_no,
                                           src.notification_date, src.url, principal, stamp)
        if not self._sig_ok(principal, ROLE_REVIEWER, payload, signature):
            raise RegistryError("امضای تأیید مشخصات معتبر نیست")
        ed.metadata_binding = MetadataBinding(
            bound_by=principal, bound_at=stamp, signature=signature, signed_payload=payload,
            file_sha256=src.file_sha256, authority=src.authority, title=src.title,
            notification_no=src.notification_no, notification_date=src.notification_date, url=src.url)
        self._log("metadata_binding", edition_id, actor=principal, file_sha256=src.file_sha256)
        return ed.metadata_binding

    def _binding_problems(self, ed):
        b = ed.metadata_binding
        src = ed.source
        if src is None or (b.file_sha256, b.authority, b.title, b.notification_no,
                           b.notification_date, b.url) != (src.file_sha256, src.authority, src.title,
                                                           src.notification_no, src.notification_date, src.url):
            return ["تأیید مشخصات با مقدار فعلی منبع همخوان نیست"]
        problems = []
        expected = metadata_binding_payload(b.file_sha256, b.authority, b.title, b.notification_no,
                                            b.notification_date, b.url, b.bound_by, b.bound_at)
        if b.signed_payload != expected:
            problems.append("payload تأیید مشخصات دست‌کاری شده است")
        if not self._sig_ok(b.bound_by, ROLE_REVIEWER, b.signed_payload, b.signature):
            problems.append("امضای تأیید مشخصات معتبر نیست")
        return problems

    def _clear_source_evidence(self, ed):
        """هر تغییر منبع، احراز و تأیید مشخصات را بی‌اعتبار می‌کند."""
        ed.source_attestation = None
        ed.metadata_binding = None

    # ---------- G-21: فرمول‌ها ----------
    def get_formula(self, code_id, edition_id, formula_id):
        ed = self._edition(code_id, edition_id)
        if formula_id not in ed.formulas:
            raise RegistryError(f"فرمول {formula_id!r} در {edition_id} ثبت نشده است")
        return ed.formulas[formula_id]

    def register_formula(self, code_id, edition_id, formula, *, actor, reason):
        formula = normalise_formula_units(formula)
        """ثبت ساختاری فرمول. ساختار معتبر، تأیید رسمی نیست؛ هر تغییر هویت ویرایش را عوض می‌کند.

        فرمول آزمایشی فقط در ویرایش آزمایشی و فرمول رسمی فقط در ویرایش رسمی پذیرفته می‌شود.
        نسخهٔ پیشین در تاریخچه می‌ماند. ویرایش Verified به Pending بازنشانی می‌شود.
        """
        ed = self._edition(code_id, edition_id)
        if not isinstance(actor, str) or not actor.strip() or not isinstance(reason, str) or not reason.strip():
            raise RegistryError("ثبت‌کننده و دلیل ثبت فرمول لازم است")
        if ed.source is None:
            raise RegistryError("ویرایش بدون منبع فرمول نمی‌پذیرد")
        if formula.code_id != code_id or formula.edition_id != edition_id:
            raise RegistryError("فرمول به خانواده یا ویرایش دیگری ارجاع دارد")
        if formula.is_test_data != bool(ed.is_test_data):
            raise RegistryError("فرمول آزمایشی فقط در ویرایش آزمایشی و برعکس ثبت می‌شود")
        validate_formula(formula, edition_clauses=ed.clauses, edition_parameters=ed.parameters,
                         edition_source_sha256=ed.source.file_sha256)
        digest = formula_digest(formula)
        existing = ed.formulas.get(formula.formula_id)
        if existing is not None:
            if formula_digest(existing) == digest:
                return existing
            ed.formula_versions[formula.formula_id] = ed.formula_versions.get(formula.formula_id, ()) + (existing,)
        ed.formulas[formula.formula_id] = formula
        ed.formula_reviews.pop(formula.formula_id, None)
        if ed.verification == VerificationStatus.VERIFIED:
            self._reset_after_change(ed, reason=f"formula {formula.formula_id} registered")
        self._log("formula_registered", edition_id, actor=actor.strip(), formula_id=formula.formula_id,
                  digest=digest, replaced=existing is not None, reason=reason.strip())
        return formula

    def formula_review_payload_for(self, code_id, edition_id, formula_id, *, actor, verified_at, source_page):
        ed = self._edition(code_id, edition_id)
        formula = ed.formulas[formula_id]
        return formula_review_payload(code_id, edition_id, formula_id, formula_digest(formula),
                                      ed.source.file_sha256, _aware_utc_timestamp(verified_at),
                                      source_page.strip(), actor.strip())

    def review_formula(self, code_id, edition_id, formula_id, *, actor, verified_at, source_page, credential):
        """بازبینی امضاشدهٔ فرمول. فرمول آزمایشی و ویرایش بدون احراز منبع پذیرفته نمی‌شوند."""
        ed = self._edition(code_id, edition_id)
        if ed.is_test_data:
            raise RegistryError("ویرایش آزمایشی قابل بازبینی برای استفادهٔ مهندسی نیست")
        formula = self.get_formula(code_id, edition_id, formula_id)
        if formula.is_test_data:
            raise RegistryError("فرمول آزمایشی هرگز قابل بازبینی برای استفاده نیست")
        principal, signature = self._credential(credential)
        if not isinstance(actor, str) or principal != actor.strip():
            raise RegistryError("نام بازبین باید با هویت امضاکننده یکی باشد")
        self._require_attested_source(ed)
        stamp = _aware_utc_timestamp(verified_at)
        if not isinstance(source_page, str) or not source_page.strip():
            raise RegistryError("صفحهٔ منبع لازم است")
        payload = formula_review_payload(code_id, edition_id, formula_id, formula_digest(formula),
                                         ed.source.file_sha256, stamp, source_page.strip(), principal)
        if not self._sig_ok(principal, ROLE_REVIEWER, payload, signature):
            raise RegistryError("امضای بازبینی فرمول معتبر نیست")
        review = FormulaReview(formula_id=formula_id, formula_digest=formula_digest(formula),
                               source_sha256=ed.source.file_sha256, verified_at=stamp,
                               source_page=source_page.strip(), reviewer_principal=principal,
                               signature=signature, signed_payload=payload)
        ed.formula_reviews[formula_id] = review
        self._log("formula_reviewed", edition_id, actor=principal, formula_id=formula_id,
                  digest=review.formula_digest)
        return review

    def withdraw_formula_review(self, code_id, edition_id, formula_id, *, approver, signature, withdrawn_at, reason):
        """لغو بازبینی فرمول با امضای approver. بدون بازبینی معتبر، فرمول قابل استفاده نیست."""
        ed = self._edition(code_id, edition_id)
        formula = self.get_formula(code_id, edition_id, formula_id)
        if formula_id not in ed.formula_reviews:
            raise RegistryError("بازبینی برای لغو وجود ندارد")
        if not self.principals or not self.principals.has_role(approver, ROLE_APPROVER):
            raise RegistryError("لغوکننده باید نقش approver داشته باشد")
        if not isinstance(reason, str) or not reason.strip():
            raise RegistryError("دلیل لغو بازبینی لازم است")
        stamp = normalise_timestamp(withdrawn_at, "زمان لغو بازبینی")
        payload = formula_withdrawal_payload(code_id, edition_id, formula_id, formula_digest(formula),
                                             stamp, reason.strip(), approver)
        if not self.principals.verify(approver, ROLE_APPROVER, payload, signature):
            raise RegistryError("امضای لغو بازبینی فرمول معتبر نیست")
        del ed.formula_reviews[formula_id]
        self._log("formula_review_withdrawn", edition_id, approver=approver, formula_id=formula_id,
                  withdrawn_at=stamp, reason=reason.strip())

    def formula_problems(self, code_id, edition_id, formula_id, *, policy=None):
        """چرا این فرمول برای استفادهٔ مهندسی آماده نیست؟ فهرست خالی یعنی آماده."""
        ed = self._edition(code_id, edition_id)
        formula = ed.formulas.get(formula_id)
        if formula is None:
            return [f"فرمول {formula_id!r} ثبت نشده است"]
        problems = []
        if formula.is_test_data:
            problems.append("داده آزمایشی هرگز برای استفاده نیست")
        review = ed.formula_reviews.get(formula_id)
        if review is None:
            problems.append("بازبینی امضاشدهٔ فرمول ندارد")
        else:
            if review.formula_digest != formula_digest(formula):
                problems.append("فرمول پس از بازبینی تغییر کرده است")
            if ed.source is None or review.source_sha256 != ed.source.file_sha256:
                problems.append("منبع پس از بازبینی فرمول تغییر کرده است")
            if not self._sig_ok(review.reviewer_principal, ROLE_REVIEWER, review.signed_payload, review.signature):
                problems.append("امضای بازبینی فرمول معتبر نیست")
            elif review.signed_payload != formula_review_payload(
                    code_id, edition_id, formula_id, review.formula_digest, review.source_sha256,
                    review.verified_at, review.source_page, review.reviewer_principal):
                problems.append("payload بازبینی فرمول با سابقه همخوان نیست")
        if not ed.is_active_for_calculation():
            problems.append("ویرایش Effective و Verified نیست")
        problems.extend(self.trust_problems(code_id, ed))
        problems.extend(self.check_approval(self.activation_approval(code_id, edition_id),
                                            scope=SCOPE_ACTIVATION, code_id=code_id, edition_id=edition_id))
        if policy is not None:
            if policy.pins.get(code_id) != edition_id:
                problems.append("نسخه pin نشده است")
            problems.extend(policy.code_pin_problems(self, code_id))
        return problems

    def _require_attested_source(self, ed):
        if (ed.source is None or ed.source_attestation is None
                or ed.source_attestation.file_sha256 != ed.source.file_sha256):
            raise RegistryError("منبع این ویرایش احراز اصالت نشده است (attest_source لازم است)")

    def _store_legacy_bulk(self, ed, param, *, verified_by, verified_at, source_sha256):
        """قرینهٔ مسیر قدیمی؛ در فیلد جدا نگه داشته می‌شود تا با بازبینی فردی مخلوط نشود."""
        ed.legacy_bulk_reviews[param.param_id] = ParameterVerification(
            param_id=param.param_id, clause_ref=param.clause_ref, source_page=param.source_page,
            source_sha256=source_sha256, param_digest=param.digest(),
            verified_by=verified_by, verified_at=verified_at, review_scope=REVIEW_SCOPE_EDITION_BULK)

    def _clear_reviews(self, ed):
        """پاک‌سازی همهٔ قرائن بازبینی (فردی و مسیر قدیمی) پس از تغییر هویتی."""
        ed.parameter_verifications = {}
        ed.legacy_bulk_reviews = {}

    def _store_review(self, ed, param, *, verified_by, verified_at, source_page, scope,
                      principal="", signature="", identity="", payload=""):
        ed.parameter_verifications[param.param_id] = ParameterVerification(
            param_id=param.param_id, clause_ref=param.clause_ref, source_page=source_page,
            source_sha256=ed.source.file_sha256, param_digest=param.digest(),
            verified_by=verified_by, verified_at=verified_at, review_scope=scope,
            reviewer_principal=principal, identity_sha256=identity, signature=signature,
            signed_payload=payload)

    def _finalize_verification(self, ed, actor):
        """ویرایش را فقط وقتی Verified می‌کند که همهٔ شرط‌های بازبینی مستقل برقرار باشد."""
        if ed.verification != VerificationStatus.PENDING or not ed.parameters:
            return
        if ed.source is None or ed.source_attestation is None:
            return
        if ed.source_attestation.file_sha256 != ed.source.file_sha256:
            return
        for pid, param in ed.parameters.items():
            if param.is_test_data:
                return
            rec = ed.parameter_verifications.get(pid)
            if (rec is None or rec.review_scope != REVIEW_SCOPE_PER_PARAMETER
                    or rec.param_digest != param.digest()
                    or rec.source_sha256 != ed.source.file_sha256):
                return
        blocking = self.open_blocking_findings(ed.code_id, ed.edition_id)
        if blocking:
            self._record_findings(ed.code_id, ed.edition_id, actor=actor, trigger="verification_attempt")
            return
        self._set_verification(ed, VerificationStatus.VERIFIED, cause=VERIFICATION_CAUSE_REVIEW,
                               actor=actor, reason="every parameter reviewed individually")

    def reject(self, code_id, edition_id, *, actor, reason):
        ed = self._edition(code_id, edition_id)
        self._set_verification(ed, VerificationStatus.REJECTED, cause=VERIFICATION_CAUSE_REVIEW,
                               actor=actor, reason=reason)
        if ed.lifecycle == LifecycleStatus.EFFECTIVE:
            check_lifecycle_transition(ed.lifecycle, LifecycleStatus.DEPRECATED)
            old = ed.lifecycle
            ed.lifecycle = LifecycleStatus.DEPRECATED
            self._log("lifecycle", edition_id, actor=actor, old=old.value,
                      new=LifecycleStatus.DEPRECATED.value, reason="rejected")
        return ed

    def deprecate(self, code_id, edition_id, *, actor, reason, replaced_by=""):
        ed = self._edition(code_id, edition_id)
        check_lifecycle_transition(ed.lifecycle, LifecycleStatus.DEPRECATED)
        ed.lifecycle = LifecycleStatus.DEPRECATED
        self._log("lifecycle", edition_id, actor=actor, new="Deprecated", reason=reason,
                  replaced_by=replaced_by)
        return ed

    # ---------- پرس‌وجو ----------
    def get_edition(self, code_id, edition_id):
        return self._edition(code_id, edition_id)

    def effective_on(self, code_id, on_date, *, calculation_only=True):
        """ویرایش‌های لازم‌الاجرا در تاریخ داده‌شده (ممکن است چند ویرایش هم‌زمان باشند)."""
        d = _iso(on_date)
        out = []
        for ed in self._family(code_id).editions.values():
            if ed.lifecycle != LifecycleStatus.EFFECTIVE:
                continue
            if ed.effective_from and d < ed.effective_from:
                continue
            if ed.effective_until and d >= ed.effective_until:
                continue
            if calculation_only and not ed.is_active_for_calculation():
                continue
            out.append(ed)
        return sorted(out, key=lambda e: e.edition_id)

    def open_blocking_findings(self, code_id, edition_id):
        """ناهمخوانی‌های بازِ مانع تأیید و فعال‌سازی یک ویرایش (G-15)."""
        return [f for f in self.consistency_report(code_id)
                if f.subjects == (edition_id,) and f.kind in BLOCKING_FINDING_KINDS]

    def _finding_kinds(self, code_id, edition_id):
        return frozenset(f.kind for f in self.consistency_report(code_id) if f.subjects == (edition_id,))

    def _record_findings(self, code_id, edition_id, *, actor, trigger):
        """ثبت دائمی و قابل حسابرسی هر یافتهٔ ویرایش در گزارش رویدادهای زنجیره‌ای.

        تاریخ‌ها همان‌طور که ثبت شده‌اند نوشته می‌شوند؛ هیچ تاریخی نرمال یا اصلاح نمی‌شود.
        """
        ed = self._edition(code_id, edition_id)
        dates = {"published_date": ed.published_date, "issued_date": ed.issued_date,
                 "effective_from": ed.effective_from,
                 "notification_date": ed.source.notification_date if ed.source else ""}
        for f in self.consistency_report(code_id):
            if f.subjects == (edition_id,):
                self._log("finding", edition_id, actor=actor, trigger=trigger, kind=f.kind,
                          status=f.status, dates=dates, blocking=f.kind in BLOCKING_FINDING_KINDS)

    def consistency_report(self, code_id):
        """شرط‌های قابل مشاهدهٔ داده‌های ثبت‌شده، بدون حکم حقوقی. فهرست مرتب و قطعی."""
        fam = self._family(code_id)
        eds = sorted(fam.editions.values(), key=lambda e: e.edition_id)
        findings = []
        for ed in eds:
            eid = (ed.edition_id,)
            if ed.published_date and ed.issued_date and ed.published_date > ed.issued_date:
                findings.append(Finding("chronology_published_after_issued", "unresolved", eid,
                                        "تاریخ انتشار بعد از تاریخ ابلاغ است؛ قاعدهٔ زمانی رسمی ثبت نشده است"))
            if ed.issued_date and ed.effective_from and ed.issued_date > ed.effective_from:
                findings.append(Finding("chronology_issued_after_effective", "unresolved", eid,
                                        "تاریخ ابلاغ بعد از تاریخ اجرا است؛ قاعدهٔ زمانی رسمی ثبت نشده است"))
            if ed.effective_from and not ed.issued_date:
                findings.append(Finding("effective_without_issue_date", "incomplete", eid,
                                        "تاریخ اجرا ثبت شده ولی تاریخ ابلاغ خالی است"))
            if ed.source is None:
                findings.append(Finding("missing_source", "incomplete", eid, "منبع ثبت نشده است"))
            elif (ed.source.notification_date and ed.issued_date
                  and ed.source.notification_date != ed.issued_date):
                findings.append(Finding("notification_date_differs_from_issue_date", "unresolved", eid,
                                        "تاریخ ابلاغیه با تاریخ ابلاغ ثبت‌شده برابر نیست؛ "
                                        "مالک باید معتبر را تعیین کند"))
            for other in ed.coexists_with:
                if other not in fam.editions:
                    findings.append(Finding("coexistence_unknown_edition", "incomplete",
                                            (ed.edition_id, other),
                                            "شناسهٔ هم‌زیست در این خانواده ثبت نشده است"))
            if ed.kind != "edition" and ed.parent_id in fam.editions:
                parent = fam.editions[ed.parent_id]
                if parent.kind != "edition":
                    findings.append(Finding("amendment_of_amendment", "unresolved",
                                            (parent.edition_id, ed.edition_id),
                                            "اصلاحیه به اصلاحیه ارجاع دارد؛ وضعیت حقوقی زنجیره تعیین نشده است"))
        by_source = {}
        for ed in eds:
            if ed.source and ed.source.file_sha256:
                by_source.setdefault(ed.source.file_sha256, []).append(ed.edition_id)
        for digest in sorted(by_source):
            ids = by_source[digest]
            if len(ids) > 1:
                findings.append(Finding("duplicate_source_reference", "unresolved", tuple(ids),
                                        "چند ویرایش به یک فایل منبع ارجاع می‌دهند؛ بررسی تکراری بودن لازم است"))
        children = {}
        for ed in eds:
            if ed.kind != "edition" and ed.parent_id:
                children.setdefault(ed.parent_id, []).append(ed)
        for parent_id in sorted(children):
            kids = children[parent_id]
            for i, first in enumerate(kids):
                for second in kids[i + 1:]:
                    if _windows_overlap(first, second):
                        findings.append(Finding(
                            "amendment_window_overlap", "unresolved",
                            (first.edition_id, second.edition_id),
                            f"بازه‌های اجرای دو اصلاحیهٔ {parent_id} هم‌پوشانی دارند؛ "
                            "قاعدهٔ هم‌زیستی یا تقدم در متن رسمی ثبت نشده است"))
        return findings

    def is_in_force(self, code_id, edition_id, on_date):
        """قاعدهٔ واحد «لازم‌الاجرا در تاریخ D» (S4، G-07). همان effective_on است.

        pin، بررسی pin، زمینهٔ طراحی، و snapshot همگی فقط از این تابع استفاده می‌کنند.
        """
        return any(ed.edition_id == edition_id for ed in self.effective_on(code_id, on_date))

    def families(self):
        return dict(self._families)

    def events(self):
        return [dict(e) for e in self._events]

    # ---------- بازگشت ----------
    def checkpoint(self, name, *, policy=None):
        """ذخیرهٔ وضعیت هم‌بسته: خانواده‌ها، نگاشت فعال‌سازی، مجموعهٔ تأییدهای لغوشده، و (در صورت
        داشتن policy) وضعیت کامل pin پروژه. نام تکراری پذیرفته نمی‌شود: نقطه‌ها بازنویسی نمی‌شوند."""
        if not isinstance(name, str) or not name.strip():
            raise RegistryError("نام نقطهٔ بازگشت لازم است")
        if name in self._checkpoints:
            raise RegistryError(f"نقطهٔ بازگشت {name} از پیش وجود دارد؛ بازنویسی مجاز نیست")
        from structpin.codes.project import policy_state
        pin_state = None if policy is None else copy.deepcopy(policy_state(policy))
        revoked = frozenset(aid for aid, rec in self._approvals.items() if rec.revoked_at)
        self._checkpoints[name] = (copy.deepcopy(self._families), dict(self._activation_approvals),
                                   pin_state, revoked)
        self._log("checkpoint", name, project_id=pin_state["project_id"] if pin_state else "")

    def rollback(self, name, *, actor, reason, policy=None):
        """بازگشت هم‌بسته. تأیید لغوشده برگردانده نمی‌شود؛ نقطهٔ دارای pin فقط با policy همان پروژه
        اعمال می‌شود و پیش از اعمال، pinهای نقطه در وضعیت فعلی بررسی می‌شوند. هر خطا وضعیت را دست نمی‌زند."""
        from structpin.codes.project import apply_policy_state, policy_from_state, policy_state_digest
        if name not in self._checkpoints:
            raise RegistryError(f"نقطهٔ بازگشت {name} وجود ندارد")
        families, activation, pin_state, revoked_then = self._checkpoints[name]
        revoked_now = frozenset(aid for aid, rec in self._approvals.items() if rec.revoked_at)
        if revoked_now - revoked_then:
            raise RegistryError("تأیید لغوشده پس از نقطهٔ بازگشت وجود دارد؛ بازگرداندن آن ممکن نیست")
        if pin_state is not None:
            if policy is None:
                raise RegistryError("این نقطه به pin پروژه متصل است؛ بازگشت باید policy همان پروژه را بگیرد")
            if pin_state["project_id"] != policy.project_id:
                raise RegistryError("نقطهٔ بازگشت متعلق به پروژهٔ دیگری است")
            restored_policy = policy_from_state(copy.deepcopy(pin_state))
            saved_families, saved_activation = self._families, self._activation_approvals
            self._families = copy.deepcopy(families)
            self._activation_approvals = dict(activation)
            try:
                problems = restored_policy.verify_pins(self)
            finally:
                self._families, self._activation_approvals = saved_families, saved_activation
            if problems:
                raise RegistryError("pinهای نقطهٔ بازگشت با وضعیت فعلی معتبر نیستند: " + "؛ ".join(problems))
            apply_policy_state(policy, copy.deepcopy(pin_state))
        elif policy is not None:
            raise RegistryError("نقطهٔ بازگشت بدون pin را نمی‌توان با policy پروژه اعمال کرد")
        self._families = copy.deepcopy(families)
        self._activation_approvals = dict(activation)
        self._log("rollback", name, actor=actor, reason=reason,
                  policy_state_digest=policy_state_digest(policy) if policy is not None else "")

    # ---------- هش و سریال‌سازی ----------
    def state_digest(self):
        return sha256_text(strict_json({
            "families": {
                cid: {eid: self._edition_payload(ed) for eid, ed in fam.editions.items()}
                for cid, fam in self._families.items()
            },
            "activation": sorted(
                [list(k), v] for k, v in self._activation_approvals.items()),
        }))

    # ---------- داخلی ----------
    def _family(self, code_id):
        if code_id not in self._families:
            raise RegistryError(f"خانواده {code_id} ثبت نشده است")
        return self._families[code_id]

    def _edition(self, code_id, edition_id):
        fam = self._family(code_id)
        if edition_id not in fam.editions:
            raise RegistryError(f"ویرایش {edition_id} در {code_id} ثبت نشده است")
        return fam.editions[edition_id]

    def _require_activation_fields(self, ed):
        if ed.is_test_data:
            raise InvalidTransition("داده آزمایشی نمی‌تواند Effective شود")
        if ed.verification != VerificationStatus.VERIFIED:
            raise InvalidTransition(f"ویرایش {ed.edition_id} Verified نیست؛ فعال‌سازی مجاز نیست")
        if not ed.issued_date or not ed.effective_from:
            raise InvalidTransition("فعال‌سازی نیازمند تاریخ ابلاغ و تاریخ اجراست")
        if not ed.is_calculation_ready():
            raise InvalidTransition("منبع رسمی یا هش داده کامل نیست")

    def _set_verification(self, ed, target, *, cause, actor="", reason=""):
        """تنها نویسندهٔ مجاز وضعیت تأیید یک ویرایش (S2، G-16)."""
        old = ed.verification
        check_verification_transition(old, target, cause=cause)
        ed.verification = target
        self._log("verification", ed.edition_id, actor=actor, old=old.value, new=target.value,
                  cause=cause, reason=reason)

    def _set_parameter_verification(self, ed, target, *, cause, params=None):
        """تنها نویسندهٔ وضعیت تأیید پارامترها؛ همان جدول انتقال و علت، با ثبت old/new."""
        for param in (ed.parameters.values() if params is None else params):
            if param.verification == target:
                continue
            old = param.verification
            check_verification_transition(old, target, cause=cause)
            param.verification = target
            self._log("parameter_status", ed.edition_id, param_id=param.param_id,
                      old=old.value, new=target.value, cause=cause)

    def _reset_after_change(self, ed, *, reason):
        """بازنشانی تأیید پس از تغییر هویتی. سوابق بازبینی پارامترها بی‌اعتبار می‌شوند."""
        self._clear_reviews(ed)
        self._set_verification(ed, VerificationStatus.PENDING, cause=VERIFICATION_CAUSE_CHANGE,
                               reason=reason)
        self._set_parameter_verification(ed, VerificationStatus.PENDING, cause=VERIFICATION_CAUSE_CHANGE)

    def _refresh_data_hash(self, ed, *, changed_by):
        new_hash = sha256_text(strict_json({pid: p.digest() for pid, p in ed.parameters.items()}))
        changed = new_hash != ed.data_sha256
        ed.data_sha256 = new_hash
        if changed:
            self._clear_reviews(ed)
            if ed.verification == VerificationStatus.VERIFIED and changed_by != "verify":
                self._reset_after_change(ed, reason=f"data changed by {changed_by}")
            self._log("data_hash", ed.edition_id, new=new_hash, reason=changed_by)

    def _edition_payload(self, ed):
        return {
            "lifecycle": ed.lifecycle.value,
            "verification": ed.verification.value,
            "data": ed.data_sha256,
            "source": (ed.source.file_sha256 if ed.source else ""),
            "test": ed.is_test_data,
            "identity": edition_sha256(ed),
            "review": review_sha256(ed),
        }

    def _log(self, event, subject, **extra):
        self._events.append({**extra, "seq": len(self._events) + 1, "event": event, "subject": subject})

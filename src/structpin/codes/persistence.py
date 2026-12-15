"""ذخیرهٔ دائمی و بازیابی‌پذیر رجیستری آیین‌نامه (G-19).

قالب: یک سند JSON قطعی (کلیدها مرتب، بدون فاصلهٔ اضافه). سند شامل:
- خانواده‌ها و ویرایش‌ها با همهٔ پارامترها، منابع، سوابق بازبینی، احراز و اتصال مشخصات؛
- تأییدها و لغوهای امضاشده، تاریخچهٔ مرجع‌های مجاز، و نگاشت فعال‌سازی؛
- گزارش رویدادها با زنجیرهٔ هش (هر رویداد هش رویداد قبلی را دارد)؛
- state_digest زمان ذخیره و digest کل سند.

هنگام بارگذاری همه‌چیز از نو بررسی می‌شود: digest سند، زنجیرهٔ رویدادها، هر امضای تأیید، لغو و
مرجع، و سرانجام state_digest که باید دقیقاً با مقدار ذخیره‌شده برابر باشد. هر ناهمخوانی یعنی
سند دست‌کاری شده یا ناقص است و بارگذاری رد می‌شود.

آنچه ذخیره نمی‌شود: کلیدهای هویت (سِر است و باید توسط مالک فراهم شود)، نقاط بازگشت (موقتی)،
و فایل‌های منبع (در SourceStore جداگانه، با هش آدرس‌دهی‌شده). بارگذاری بدون PrincipalRegistry
بی‌اثر است؛ امضاها بدون کلید قابل تأیید نیستند.
"""

import json
import os
import tempfile
from dataclasses import asdict, fields
from pathlib import Path

from structpin.codes.approvals import (
    ApprovalError, ApprovalRecord, ROLE_APPROVER, approval_payload, revocation_payload,
)
from structpin.codes.authorities import AuthorityEntry, AuthorityTrustStore
from structpin.codes.formulas import FormulaRecord, FormulaReview
from structpin.codes.errors import RegistryError
from structpin.units import REGISTRY, UnitError
from structpin.codes.records import (
    CodeEdition, CodeFamily, MetadataBinding, ParameterRecord, ParameterVerification,
    SourceAttestation, SourceRef, edition_sha256, sha256_text, strict_json,
)
from structpin.codes.registry import CodeRegistry
from structpin.codes.states import LifecycleStatus, VerificationStatus

FORMAT_NAME = "structpin-code-registry"
FORMAT_VERSION = 1
GENESIS = "0" * len(sha256_text(""))   # هش ابتدای زنجیرهٔ رویدادها (هم‌اندازهٔ هش واقعی)


# ---------- رمزگذاری ----------

def _enc_source(src):
    return None if src is None else asdict(src)


def _enc_param(p):
    return {"param_id": p.param_id, "clause_ref": p.clause_ref, "value": p.value, "unit": p.unit,
            "source_page": p.source_page, "verification": p.verification.value,
            "is_test_data": p.is_test_data}


def _enc_edition(ed):
    return {
        "edition_id": ed.edition_id, "code_id": ed.code_id, "label": ed.label, "kind": ed.kind,
        "parent_id": ed.parent_id, "published_date": ed.published_date, "issued_date": ed.issued_date,
        "effective_from": ed.effective_from, "effective_until": ed.effective_until,
        "coexists_with": list(ed.coexists_with), "source": _enc_source(ed.source),
        "lifecycle": ed.lifecycle.value, "verification": ed.verification.value,
        "is_test_data": ed.is_test_data, "data_sha256": ed.data_sha256,
        "parameters": {pid: _enc_param(p) for pid, p in sorted(ed.parameters.items())},
        "parameter_verifications": {pid: asdict(r) for pid, r in sorted(ed.parameter_verifications.items())},
        "legacy_bulk_reviews": {pid: asdict(r) for pid, r in sorted(ed.legacy_bulk_reviews.items())},
        "source_attestation": None if ed.source_attestation is None else asdict(ed.source_attestation),
        "methods": list(ed.methods),
        "metadata_binding": None if ed.metadata_binding is None else asdict(ed.metadata_binding),
        "clauses": list(ed.clauses),
        "formulas": {fid: f.as_dict() for fid, f in sorted(ed.formulas.items())},
        "formula_versions": {fid: [f.as_dict() for f in vs] for fid, vs in sorted(ed.formula_versions.items())},
        "formula_reviews": {fid: asdict(r) for fid, r in sorted(ed.formula_reviews.items())},
    }


def _enc_family(fam):
    return {"code_id": fam.code_id, "country": fam.country, "title": fam.title,
            "issuing_body": fam.issuing_body, "history": list(fam.history),
            "editions": [_enc_edition(e) for _, e in sorted(fam.editions.items())]}


# ---------- رمزگشایی ----------

def _dec_source(d):
    return None if d is None else SourceRef(**d)


def _dec_param(d):
    # مرز بارگذاری: واحد پارامتر باید در ثبت مرکزی حل شود (نام جایگزین مجاز است و املای ذخیره‌شده حفظ می‌شود)
    try:
        REGISTRY.resolve(d["unit"])
    except UnitError as exc:
        raise RegistryError(f"واحد پارامتر {d['param_id']} در سند ناشناخته است: {exc}") from exc
    return ParameterRecord(param_id=d["param_id"], clause_ref=d["clause_ref"], value=d["value"],
                           unit=d["unit"], source_page=d["source_page"],
                           verification=VerificationStatus(d["verification"]),
                           is_test_data=d["is_test_data"])


def _dec_edition(d):
    return CodeEdition(
        edition_id=d["edition_id"], code_id=d["code_id"], label=d["label"], kind=d["kind"],
        parent_id=d["parent_id"], published_date=d["published_date"], issued_date=d["issued_date"],
        effective_from=d["effective_from"], effective_until=d["effective_until"],
        coexists_with=tuple(d["coexists_with"]), source=_dec_source(d["source"]),
        lifecycle=LifecycleStatus(d["lifecycle"]), verification=VerificationStatus(d["verification"]),
        is_test_data=d["is_test_data"], data_sha256=d["data_sha256"],
        parameters={pid: _dec_param(p) for pid, p in d["parameters"].items()},
        parameter_verifications={pid: ParameterVerification(**r) for pid, r in d["parameter_verifications"].items()},
        legacy_bulk_reviews={pid: ParameterVerification(**r) for pid, r in d["legacy_bulk_reviews"].items()},
        source_attestation=None if d["source_attestation"] is None else SourceAttestation(**d["source_attestation"]),
        methods=tuple(d["methods"]),
        metadata_binding=None if d["metadata_binding"] is None else MetadataBinding(**d["metadata_binding"]),
        # بخش‌های G-21 در اسناد S6 نیستند؛ نبودنشان یعنی «بدون فرمول»، همان وضعیت پیشین.
        clauses=tuple(d.get("clauses", [])),
        formulas={fid: FormulaRecord.from_dict(f) for fid, f in d.get("formulas", {}).items()},
        formula_versions={fid: tuple(FormulaRecord.from_dict(f) for f in vs)
                          for fid, vs in d.get("formula_versions", {}).items()},
        formula_reviews={fid: FormulaReview(**r) for fid, r in d.get("formula_reviews", {}).items()},
    )


def _dec_family(d):
    fam = CodeFamily(code_id=d["code_id"], country=d["country"], title=d["title"],
                     issuing_body=d["issuing_body"], editions={}, history=list(d["history"]))
    for ed_data in d["editions"]:
        ed = _dec_edition(ed_data)
        fam.editions[ed.edition_id] = ed
    return fam


# ---------- زنجیرهٔ رویدادها و کل سند ----------

def _chain(events):
    prev = GENESIS
    out = []
    for ev in events:
        body = dict(ev)
        h = sha256_text(prev + strict_json(body))
        out.append({**body, "prev": prev, "hash": h})
        prev = h
    return out, prev


def _document_digest(doc):
    return sha256_text(strict_json({k: v for k, v in doc.items() if k != "document_sha256"}))


def export_document(reg):
    """سند قطعی رجیستری (بدون نوشتن روی دیسک)."""
    events, head = _chain(reg.events())
    doc = {
        "format": FORMAT_NAME,
        "format_version": FORMAT_VERSION,
        "state_digest": reg.state_digest(),
        "families": [_enc_family(f) for _, f in sorted(reg._families.items())],
        "activation": [[c, e, a] for (c, e), a in sorted(reg._activation_approvals.items())],
        "approvals": [asdict(r) for _, r in sorted(reg._approvals.items())],
        "authorities": [asdict(e) for e in reg.authorities.history()] if reg.authorities is not None else [],
        "events": events,
        "event_chain_head": head,
    }
    doc["document_sha256"] = _document_digest(doc)
    return doc


def save_registry(reg, path):
    """نوشتن اتمی: فایل موقت در همان پوشه و سپس جایگزینی؛ هیچ‌گاه نوشتن نیمه‌کارهٔ قبلی نمی‌ماند."""
    text = strict_json(export_document(reg))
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


def _verify_approval(rec, principals):
    expected = approval_payload(rec.scope, rec.code_id, rec.edition_id, rec.identity_sha256, rec.data_sha256,
                                rec.source_sha256, rec.date_basis, rec.approver, rec.approved_at,
                                rec.reason, rec.subject())
    if rec.signed_payload != expected:
        raise ApprovalError(f"payload تأیید {rec.approval_id} با فیلدهای ذخیره‌شده همخوان نیست")
    if rec.approval_id != sha256_text(rec.signed_payload):
        raise ApprovalError("شناسهٔ تأیید با payload همخوان نیست")
    if not principals.verify(rec.approver, ROLE_APPROVER, rec.signed_payload, rec.signature):
        raise ApprovalError(f"امضای تأیید {rec.approval_id} معتبر نیست")
    if rec.revoked_at:
        text = revocation_payload(rec.approval_id, rec.revoked_by, rec.revoked_at, rec.revocation_reason)
        if not principals.verify(rec.revoked_by, ROLE_APPROVER, text, rec.revocation_signature):
            raise ApprovalError(f"امضای لغو {rec.approval_id} معتبر نیست")


def load_registry(path, *, principals):
    """بارگذاری و بازبینی کامل از فایل. هر ناهمخوانی RegistryError یا ApprovalError می‌دهد."""
    if principals is None:
        raise RegistryError("بارگذاری بدون هویت‌های احرازشده مجاز نیست")
    try:
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise RegistryError(f"سند رجیستری خوانا نیست: {exc}") from exc
    return load_registry_document(doc, principals=principals)


def load_registry_document(doc, *, principals, authorities=None):
    """بازسازی و بازبینی یک سند رجیستری (G-19) که از قبل پارس شده است.

    authorities: اگر داده شود، مخزن مرجع‌های زنده است و تاریخچهٔ مرجع‌های سند نادیده گرفته می‌شود.
    این برای بازگرداندن نقطهٔ بازگشت لازم است: لغو مرجعی که بعد از نقطه رخ داده نباید برگردد.
    """
    if principals is None:
        raise RegistryError("بارگذاری بدون هویت‌های احرازشده مجاز نیست")
    if not isinstance(doc, dict) or doc.get("format") != FORMAT_NAME:
        raise RegistryError("قالب سند رجیستری شناخته‌شده نیست")
    if doc.get("format_version") != FORMAT_VERSION:
        raise RegistryError("نسخهٔ قالب سند پشتیبانی نمی‌شود")
    if doc.get("document_sha256") != _document_digest(doc):
        raise RegistryError("digest سند با محتوا همخوان نیست (احتمال دست‌کاری)")
    # زنجیرهٔ رویدادها
    prev = GENESIS
    events = []
    for ev in doc["events"]:
        body = {k: v for k, v in ev.items() if k not in ("prev", "hash")}
        if ev.get("prev") != prev or sha256_text(prev + strict_json(body)) != ev.get("hash"):
            raise RegistryError(f"زنجیرهٔ رویدادها در رویداد {body.get('seq')} شکسته است")
        prev = ev["hash"]
        events.append(body)
    if prev != doc["event_chain_head"]:
        raise RegistryError("سر زنجیرهٔ رویدادها با سند همخوان نیست")
    # مرجع‌ها و تأییدها (امضا در بازسازی بررسی می‌شود)
    if authorities is None:
        authorities = AuthorityTrustStore(principals)
        authorities.restore([AuthorityEntry(**e) for e in doc["authorities"]])
    reg = CodeRegistry(principals=principals, authorities=authorities)
    for fam_data in doc["families"]:
        fam = _dec_family(fam_data)
        if fam.code_id in reg._families:
            raise RegistryError(f"خانوادهٔ تکراری در سند: {fam.code_id}")
        for ed in fam.editions.values():
            # هش داده باید از پارامترهای ذخیره‌شده بازمحاسبه و با مقدار سند یکی باشد (همان فرمول رجیستری)
            if ed.parameters and ed.data_sha256 != sha256_text(
                    strict_json({pid: p.digest() for pid, p in ed.parameters.items()})):
                raise RegistryError(f"هش داده‌های {ed.edition_id} با پارامترهای ذخیره‌شده همخوان نیست")
        reg._families[fam.code_id] = fam
    for rec_data in doc["approvals"]:
        rec = ApprovalRecord(**rec_data)
        _verify_approval(rec, principals)
        reg._approvals[rec.approval_id] = rec
    reg._activation_approvals = {(c, e): a for c, e, a in doc["activation"]}
    reg._events = events
    if reg.state_digest() != doc["state_digest"]:
        raise RegistryError("state_digest بازسازی‌شده با مقدار ذخیره‌شده همخوان نیست")
    return reg

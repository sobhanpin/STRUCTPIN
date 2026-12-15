"""هویت‌های احرازشده، امضای HMAC، و شیء‌های تأیید/لغو/override (S5، G-14 و G-22).

اصول:
- هیچ نام تکرارشونده‌ای هویت احرازشده نیست. هویت فقط وقتی معتبر است که کلید محرمانهٔ آن
  مالک (ثبت‌شده در ``PrincipalRegistry``) امضای درست یک payload پایدار را تأیید کند.
- کلید به‌صورت پیش‌فرض وجود ندارد؛ بدون کلید هیچ امضایی پذیرفته نمی‌شود (fail closed).
- هر امضا روی payload قطعی (``strict_json``) است و payload همراه سابقه ذخیره می‌شود، تا
  اعتبار امضا در لحظهٔ استفاده دوباره سنجیده شود.
- زمان‌های تأیید/تصویب/لغو توسط فراخواننده داده می‌شوند و باید منطقهٔ زمانی داشته باشند.
  منبع رسمی زمان (سرور یا مالک) تصمیم مالک است (D-S3-5)؛ این ماژول آن را حدس نمی‌زند.
- این ماژول هیچ قاعدهٔ حقوقی یا ضریب مهندسی ندارد.
"""

import hashlib
import hmac
import math
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone

from structpin.codes.errors import RegistryError
from structpin.codes.records import strict_json

MIN_KEY_BYTES = hashlib.sha256().digest_size   # کلید باید حداقل به‌اندازهٔ هش باشد
ROLE_REVIEWER = "reviewer"
ROLE_APPROVER = "approver"
ROLE_ACQUIRER = "acquirer"   # ثبت سابقهٔ دریافت فایل (G-10)
ROLES = (ROLE_REVIEWER, ROLE_APPROVER, ROLE_ACQUIRER)
# روش‌های دریافت: توصیف اینکه یک انسان فایل را چگونه به دست آورده است. هیچ نهاد یا منبعی را تأیید نمی‌کند.
ACQUISITION_METHODS = ("manual_download", "portal_export", "owner_supplied")
AUTHORITY_ADD = "add"
AUTHORITY_REVOKE = "revoke"
# متن ثابتی که امضاکننده تأیید می‌کند. صریحاً بررسی انسانی است، نه اصالت خودکار سند.
METADATA_STATEMENT = ("این بررسی انسانی است: صاحب امضا تطابق مشخصات ابلاغیه با این فایل را دیده است. "
                      "این تأیید اصالت خودکار سند یا تأیید ناشر را ثابت نمی‌کند.")
_URL_RE = re.compile(
    r"https://(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}(?:/[^\s#?]*)?(?:\?[^\s#]*)?",
    re.IGNORECASE)
SCOPE_ACTIVATION = "activation"
SCOPE_PIN = "pin"
SCOPE_OVERRIDE = "override"
SCOPES = (SCOPE_ACTIVATION, SCOPE_PIN, SCOPE_OVERRIDE)
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


class ApprovalError(RegistryError):
    """امضا، هویت، شیء تأیید یا لغو نامعتبر است، یا شرط ثبت برقرار نیست."""


def sign_payload(key, text):
    """امضای HMAC-SHA256 یک payload متنی با کلید محرمانه."""
    if not isinstance(key, (bytes, bytearray)) or len(key) < MIN_KEY_BYTES:
        raise ApprovalError(f"کلید امضا باید حداقل {MIN_KEY_BYTES} بایت باشد")
    return hmac.new(bytes(key), text.encode("utf-8"), hashlib.sha256).hexdigest()


def normalise_timestamp(value, name="زمان"):
    """زمان ISO با منطقهٔ زمانی، بازگردانده‌شده به UTC با دقت ثانیه. زمان ساده پذیرفته نمی‌شود."""
    if not isinstance(value, str):
        raise ApprovalError(f"{name} باید رشته‌ای ISO باشد")
    try:
        moment = datetime.fromisoformat(value)
    except ValueError as exc:
        raise ApprovalError(f"{name} نامعتبر است: {value!r}") from exc
    if moment.tzinfo is None or moment.utcoffset() is None:
        raise ApprovalError(f"{name} باید منطقهٔ زمانی داشته باشد")
    return moment.astimezone(timezone.utc).isoformat(timespec="seconds")


def parse_timestamp(value):
    return datetime.fromisoformat(value)


class PrincipalRegistry:
    """هویت‌های مجاز با نقش و کلید محرمانه. ثبت فقط توسط کد مالک/راه‌انداز انجام می‌شود."""

    def __init__(self):
        self._roles = {}
        self._keys = {}

    def add(self, principal_id, roles, key):
        if not isinstance(principal_id, str) or not principal_id.strip():
            raise ApprovalError("شناسهٔ هویت باید رشتهٔ غیرخالی باشد")
        if principal_id in self._roles:
            raise ApprovalError(f"هویت {principal_id!r} تکراری است")
        roles = tuple(roles)
        if not roles or any(r not in ROLES for r in roles) or len(set(roles)) != len(roles):
            raise ApprovalError("نقش‌ها باید غیرخالی، یکتا و از میان نقش‌های مجاز باشند")
        if not isinstance(key, (bytes, bytearray)) or len(key) < MIN_KEY_BYTES:
            raise ApprovalError(f"کلید هویت باید حداقل {MIN_KEY_BYTES} بایت باشد")
        self._roles[principal_id] = frozenset(roles)
        self._keys[principal_id] = bytes(key)

    def has_role(self, principal_id, role):
        return role in self._roles.get(principal_id, frozenset())

    def verify(self, principal_id, role, text, signature):
        """آیا ``signature`` امضای ``text`` با کلید هویتی است که نقش لازم را دارد؟"""
        if principal_id not in self._keys or not self.has_role(principal_id, role):
            return False
        if not isinstance(signature, str) or not signature:
            return False
        expected = sign_payload(self._keys[principal_id], text)
        return hmac.compare_digest(expected, signature)


def review_payload(code_id, edition_id, identity_sha256, param_id, param_digest, clause_ref,
                   source_page, source_sha256, verified_at, principal_id):
    return strict_json({
        "kind": "parameter_review", "code_id": code_id, "edition_id": edition_id,
        "identity_sha256": identity_sha256, "param_id": param_id, "param_digest": param_digest,
        "clause_ref": clause_ref, "source_page": source_page, "source_sha256": source_sha256,
        "verified_at": verified_at, "principal_id": principal_id,
    })


def attestation_payload(code_id, edition_id, file_sha256, authority, principal_id):
    return strict_json({
        "kind": "source_attestation", "code_id": code_id, "edition_id": edition_id,
        "file_sha256": file_sha256, "authority": authority, "principal_id": principal_id,
    })


def validate_publication_url(url):
    """نشانی انتشار: فقط https، میزبان دامنه‌ای معتبر (نه IP)، بدون پورت، کاربر، یا fragment."""
    if not isinstance(url, str) or not url:
        raise ApprovalError("نشانی انتشار لازم است")
    if not url.isprintable() or any(ch.isspace() for ch in url):
        raise ApprovalError("نشانی انتشار نباید فاصله یا نویسهٔ کنترلی داشته باشد")
    if not _URL_RE.fullmatch(url):
        raise ApprovalError("نشانی انتشار باید https با میزبان دامنه‌ای معتبر باشد؛ پورت، کاربر و fragment مجاز نیست")
    return url


def provenance_payload(file_sha256, source_url, acquired_by, acquired_at, method):
    return strict_json({
        "kind": "acquisition_provenance", "file_sha256": file_sha256, "source_url": source_url,
        "acquired_by": acquired_by, "acquired_at": acquired_at, "method": method,
    })


def authority_payload(action, authority, approver, approved_at, reason):
    return strict_json({
        "kind": "authority_trust", "action": action, "authority": authority,
        "approver": approver, "approved_at": approved_at, "reason": reason,
    })


def metadata_binding_payload(file_sha256, authority, title, notification_no, notification_date, url,
                             bound_by, bound_at):
    return strict_json({
        "kind": "metadata_binding", "file_sha256": file_sha256, "authority": authority, "title": title,
        "notification_no": notification_no, "notification_date": notification_date, "url": url,
        "bound_by": bound_by, "bound_at": bound_at, "statement": METADATA_STATEMENT,
    })


def approval_payload(scope, code_id, edition_id, identity_sha256, data_sha256, source_sha256,
                     date_basis, approver, approved_at, reason, subject):
    return strict_json({
        "kind": "approval", "scope": scope, "code_id": code_id, "edition_id": edition_id,
        "identity_sha256": identity_sha256, "data_sha256": data_sha256,
        "source_sha256": source_sha256, "date_basis": date_basis, "approver": approver,
        "approved_at": approved_at, "reason": reason, "subject": subject,
    })


def revocation_payload(approval_id, approver, revoked_at, reason):
    return strict_json({
        "kind": "revocation", "approval_id": approval_id, "approver": approver,
        "revoked_at": revoked_at, "reason": reason,
    })


def _json_native(value, path="value"):
    if value is None or isinstance(value, (bool, int, str)):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ApprovalError(f"{path}: مقدار غیرمتناهی پذیرفته نیست")
        return value
    if isinstance(value, (list, tuple)):
        return [_json_native(v, f"{path}[{i}]") for i, v in enumerate(value)]
    if isinstance(value, dict):
        out = {}
        for k, v in value.items():
            if not isinstance(k, str):
                raise ApprovalError(f"{path}: کلید غیررشته‌ای پذیرفته نیست")
            out[k] = _json_native(v, f"{path}.{k}")
        return out
    raise ApprovalError(f"{path}: نوع {type(value).__name__} برای override پذیرفته نیست")


@dataclass(frozen=True)
class OverrideRecord:
    """override تایپ‌شده: مقدار جایگزین یک پارامتر ثبت‌شده، با بند، واحد، دلیل، و تأیید (G-22).

    overrides فقط در snapshot ثبت می‌شوند و مقدار پارامتر را تغییر نمی‌دهند؛ هیچ محاسبه‌ای
    هنوز از آن‌ها استفاده نمی‌کند.
    """
    code_id: str
    edition_id: str
    parameter_id: str
    clause_ref: str
    unit: str
    value: object
    reason: str
    approval_id: str

    def __post_init__(self):
        for name in ("code_id", "edition_id", "parameter_id", "clause_ref", "unit", "reason", "approval_id"):
            if not isinstance(getattr(self, name), str) or not getattr(self, name).strip():
                raise ApprovalError(f"override.{name} باید رشتهٔ غیرخالی باشد")
        object.__setattr__(self, "value", _json_native(self.value))

    def subject(self):
        return {"code_id": self.code_id, "edition_id": self.edition_id,
                "parameter_id": self.parameter_id, "clause_ref": self.clause_ref,
                "unit": self.unit, "value": self.value}

    def as_dict(self):
        return {**self.subject(), "reason": self.reason, "approval_id": self.approval_id}


@dataclass(frozen=True)
class ApprovalRecord:
    """شیء تأیید امضاشده: چه کسی، برای کدام هویت، در کدام تاریخ، برای چه دامنه‌ای."""
    approval_id: str
    scope: str
    code_id: str
    edition_id: str
    identity_sha256: str
    data_sha256: str
    source_sha256: str
    date_basis: str
    approver: str
    approved_at: str
    reason: str
    subject_json: str
    signed_payload: str
    signature: str
    revoked_at: str = ""
    revoked_by: str = ""
    revocation_reason: str = ""
    revocation_signature: str = ""

    def subject(self):
        import json
        return json.loads(self.subject_json)


@dataclass(frozen=True)
class ProvenanceRecord:
    """سابقهٔ دریافت امضاشده: چه کسی، از کدام نشانی، کی، با چه روشی، برای کدام هش فایل."""
    file_sha256: str
    source_url: str
    acquired_by: str
    acquired_at: str
    method: str
    signed_payload: str
    signature: str

    def serialised(self):
        return strict_json({
            "file_sha256": self.file_sha256, "source_url": self.source_url,
            "acquired_by": self.acquired_by, "acquired_at": self.acquired_at, "method": self.method,
            "signed_payload": self.signed_payload, "signature": self.signature,
        })

    @classmethod
    def from_serialised(cls, text):
        import json
        try:
            data = json.loads(text)
            return cls(**{k: data[k] for k in ("file_sha256", "source_url", "acquired_by", "acquired_at",
                                                "method", "signed_payload", "signature")})
        except (ValueError, KeyError, TypeError) as exc:
            raise ApprovalError("سابقهٔ دریافت خوانا نیست") from exc

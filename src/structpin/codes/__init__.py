"""زیرساخت مرکزی مدیریت آیین‌نامه‌ها و استانداردهای STRUCTPIN.

اصول:
- هیچ عدد یا فرمول آیین‌نامه‌ای در این بسته تعریف نمی‌شود؛ فقط ساختار داده و قواعد وضعیت.
- هیچ داده‌ای بدون وضعیت Verified در محاسبه قابل استفاده نیست (GetValue خطا می‌دهد).
- هیچ نسخه‌ای بدون مرجع رسمی و هش فایل فعال نمی‌شود.
- تاریخچهٔ تغییرات append-only است.
"""

from structpin.codes.registry import CodeRegistry, Finding, RegistryError
from structpin.codes.states import (
    LifecycleStatus,
    VerificationStatus,
    InvalidTransition,
    NotVerified,
)
from structpin.codes.records import (
    SourceRef, ParameterRecord, CodeEdition, CodeFamily,
    IdentityError, edition_sha256, edition_identity_dict, strict_json,
    ParameterVerification, SourceAttestation, review_sha256,
    REVIEW_SCOPE_PER_PARAMETER, REVIEW_SCOPE_EDITION_BULK,
)
from structpin.codes.source_store import SourceStore, SourceIntegrityError
from structpin.codes.approvals import (
    ApprovalError, ApprovalRecord, OverrideRecord, PrincipalRegistry, sign_payload,
    SCOPE_ACTIVATION, SCOPE_PIN, SCOPE_OVERRIDE,
)
from structpin.codes.project import ProjectCodePolicy, CodeSnapshot, compare_snapshots

__all__ = [
    "CodeRegistry",
    "LifecycleStatus",
    "VerificationStatus",
    "InvalidTransition",
    "NotVerified",
    "SourceRef",
    "ParameterRecord",
    "CodeEdition",
    "CodeFamily",
    "ProjectCodePolicy",
    "CodeSnapshot",
    "compare_snapshots",
    "Finding",
    "RegistryError",
    "IdentityError",
    "edition_sha256",
    "edition_identity_dict",
    "strict_json",
    "ParameterVerification",
    "SourceAttestation",
    "review_sha256",
    "REVIEW_SCOPE_PER_PARAMETER",
    "REVIEW_SCOPE_EDITION_BULK",
    "SourceStore",
    "SourceIntegrityError",
    "ApprovalError",
    "ApprovalRecord",
    "OverrideRecord",
    "PrincipalRegistry",
    "sign_payload",
    "SCOPE_ACTIVATION",
    "SCOPE_PIN",
    "SCOPE_OVERRIDE",
]

"""Result provenance and project-load provenance (S1; gaps G-02, G-03).

What this module provides:

* ``wrap_result`` builds an immutable :class:`ResultProvenance` for a computed result. It
  records the authoritative engine identity, the code snapshot (or the explicit absence of
  one), the assessment date, the method and configuration, and SHA-256 digests of the input
  document and of the result payload. The digest of the provenance record itself covers
  every field except ``recorded_at``.
* ``verify_provenance`` and :meth:`ProvenancedResult.verify` detect any later change to the
  provenance record or to the result payload.
* ``load_project_with_provenance`` reads a project file. A file without a ``code_snapshot``
  block gets status ``legacy_unknown`` and no snapshot. No value is fabricated for it.

Explicit limits:

* The digest detects accidental or unversioned modification. It is not a signature: an
  attacker who rewrites both the record and its digest is not detected. External anchoring
  is an owner decision (D-2 in CODE_SYSTEM_GAP_REGISTER.md).
* Nothing in ``fem/``, ``services/``, ``ui/`` or ``model/`` imports this module in S1
  (enforced by tests/test_s1_provenance.py). Calculation paths therefore do not produce
  provenance yet, and code compliance is not enforced by this module.
"""

import dataclasses
import hashlib
import json
import math
import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date

from structpin.codes.project import CodeSnapshot
from structpin.codes.registry import RegistryError
from structpin.engine_identity import BUILD_ATTESTED, SOURCE_TREE, EngineIdentityError, current_engine
from structpin.services.project_io import SnapshotBlockFileError, read_project_document

PROVENANCE_SCHEMA = 1
STATUS_AUTHORITATIVE = "authoritative"        # snapshot whose engine identity was derived by software
STATUS_CALLER_DECLARED = "caller_declared"    # snapshot whose engine value was declared by a caller
STATUS_BUILD_ATTESTED = "build_attested"      # snapshot from a frozen build: build evidence, NOT authoritative
STATUS_NO_SNAPSHOT = "no_snapshot"            # result not tied to any code snapshot
STATUS_LEGACY_UNKNOWN = "legacy_unknown"      # loaded from a file that predates provenance


class ProvenanceError(ValueError):
    """Provenance cannot be built, or an existing provenance record fails verification."""


def _canonical(value):
    if value is None or isinstance(value, (bool, int, str)):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ProvenanceError("مقدار غیرمتناهی در payload پذیرفته نیست")
        return value
    if isinstance(value, Mapping):
        out = {}
        for key, item in value.items():
            if not isinstance(key, str):
                raise ProvenanceError("کلید غیررشته‌ای در payload پذیرفته نیست")
            out[key] = _canonical(item)
        return out
    if isinstance(value, (list, tuple)):
        return [_canonical(item) for item in value]
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return {f.name: _canonical(getattr(value, f.name)) for f in dataclasses.fields(value)}
    raise ProvenanceError(f"نوع پشتیبانی‌نشده در payload: {type(value).__name__}")


def canonical_json(value):
    """JSON پایدار و سخت‌گیر: نوع ناشناخته خطا می‌دهد و هیچ‌چیز به رشته تبدیل نمی‌شود."""
    return json.dumps(_canonical(value), sort_keys=True, ensure_ascii=False,
                      allow_nan=False, separators=(",", ":"))


def sha256_text(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def payload_sha256(obj):
    return sha256_text(canonical_json(obj))


def _is_iso(value):
    try:
        date.fromisoformat(value)
        return True
    except (TypeError, ValueError):
        return False


@dataclass(frozen=True)
class ResultProvenance:
    schema: int
    status: str
    engine_json: str
    snapshot_json: str           # "" when there is no snapshot
    snapshot_sha256: str         # "" when there is no snapshot
    result_kind: str
    method: str
    configuration_json: str
    input_sha256: str            # "" when the input is unknown (legacy)
    payload_sha256: str          # "" when the payload is unknown (legacy)
    assessment_date: str         # "" when unknown (legacy)
    digest: str
    recorded_at: str = ""        # زمان ثبت؛ عمداً جزو digest نیست

    @property
    def engine(self):
        return json.loads(self.engine_json)

    @property
    def snapshot(self):
        return json.loads(self.snapshot_json) if self.snapshot_json else None

    @property
    def configuration(self):
        return json.loads(self.configuration_json)

    def body(self):
        return {
            "schema": self.schema, "status": self.status, "engine": self.engine,
            "snapshot": self.snapshot, "snapshot_sha256": self.snapshot_sha256,
            "result_kind": self.result_kind, "method": self.method,
            "configuration": self.configuration, "input_sha256": self.input_sha256,
            "payload_sha256": self.payload_sha256, "assessment_date": self.assessment_date,
        }


def _finalise(body, recorded_at=""):
    digest = sha256_text(canonical_json(body))
    snapshot = body["snapshot"]
    return ResultProvenance(
        schema=body["schema"], status=body["status"],
        engine_json=canonical_json(body["engine"]),
        snapshot_json=canonical_json(snapshot) if snapshot is not None else "",
        snapshot_sha256=body["snapshot_sha256"], result_kind=body["result_kind"],
        method=body["method"], configuration_json=canonical_json(body["configuration"]),
        input_sha256=body["input_sha256"], payload_sha256=body["payload_sha256"],
        assessment_date=body["assessment_date"], digest=digest, recorded_at=recorded_at,
    )


def verify_provenance(record):
    """Raise ProvenanceError unless the record's digest matches its content."""
    if not isinstance(record, ResultProvenance):
        raise ProvenanceError("رکورد provenance از نوع نادرست است")
    if record.schema != PROVENANCE_SCHEMA:
        raise ProvenanceError(f"نسخهٔ provenance {record.schema} پشتیبانی نمی‌شود")
    if sha256_text(canonical_json(record.body())) != record.digest:
        raise ProvenanceError("رکورد provenance تغییر کرده است (digest ناسازگار)")
    return True


@dataclass(frozen=True)
class ProvenancedResult:
    result: object
    provenance: ResultProvenance

    def verify(self):
        verify_provenance(self.provenance)
        if payload_sha256(self.result) != self.provenance.payload_sha256:
            raise ProvenanceError("payload نتیجه پس از نهایی‌سازی تغییر کرده است")
        return True


# وضعیت‌هایی که یک CodeSnapshot به نتیجه وصل دارند. هر وضعیت دیگر (بدون snapshot، یا فایل قدیمی بدون provenance)
# برای گزارش پذیرفته نیست.
REPORTABLE_STATUSES = frozenset({STATUS_AUTHORITATIVE, STATUS_CALLER_DECLARED})


def require_reportable(result):
    """ورودی الزامی هر گزارش (G-03): نتیجه باید سالم و به یک CodeSnapshot متصل باشد.

    نتیجهٔ بدون snapshot یا بدون provenance گزارش نمی‌شود. یکپارچگی envelope و payload پیش از وضعیت سنجیده
    می‌شود. این تابع مجوز محاسبه نیست؛ فقط دروازهٔ گزارش است.
    """
    if not isinstance(result, ProvenancedResult):
        raise ProvenanceError("گزارش فقط از نتیجهٔ ProvenancedResult ساخته می‌شود")
    result.verify()
    if result.provenance.status not in REPORTABLE_STATUSES:
        raise ProvenanceError(
            f"گزارش بدون CodeSnapshot مجاز نیست (وضعیت {result.provenance.status!r}؛ G-03)")
    return result


def _resolve_basis(snapshot_basis, assessment_date):
    if assessment_date is not None and not _is_iso(assessment_date):
        raise ProvenanceError(f"تاریخ ارزیابی باید ISO باشد: {assessment_date!r}")
    if snapshot_basis:
        if assessment_date is not None and assessment_date != snapshot_basis:
            raise ProvenanceError("تاریخ ارزیابی با تاریخ مبنای snapshot یکسان نیست")
        return snapshot_basis
    if assessment_date is None:
        raise ProvenanceError("تاریخ ارزیابی لازم است (snapshot تاریخ مبنا ندارد)")
    return assessment_date


def wrap_result(result, *, result_kind, method, configuration, input_document,
                snapshot=None, assessment_date=None, recorded_at=""):
    """Finalise provenance for a computed result. The engine identity is never a parameter."""
    if not isinstance(result_kind, str) or not result_kind:
        raise ProvenanceError("result_kind باید رشتهٔ غیرخالی باشد")
    if not isinstance(method, str) or not method:
        raise ProvenanceError("method باید رشتهٔ غیرخالی باشد")
    engine = current_engine()
    engine_block = {"version": engine.version, "source_sha256": engine.source_sha256,
                    "source": engine.source}
    if snapshot is None:
        status, snapshot_block, snapshot_sha = STATUS_NO_SNAPSHOT, None, ""
        basis = _resolve_basis("", assessment_date)
    else:
        if not isinstance(snapshot, CodeSnapshot):
            raise ProvenanceError("snapshot باید CodeSnapshot باشد")
        if snapshot.engine_source == SOURCE_TREE:
            if (snapshot.engine_version != engine.version
                    or snapshot.engine_source_sha256 != engine.source_sha256):
                raise ProvenanceError("snapshot با موتور فعلی تولید نشده است؛ ترکیب ممنوع است")
            status = STATUS_AUTHORITATIVE
        elif snapshot.engine_source == BUILD_ATTESTED:
            status = STATUS_BUILD_ATTESTED
        else:
            status = STATUS_CALLER_DECLARED
        basis = _resolve_basis(snapshot.date_basis, assessment_date)
        snapshot_block, snapshot_sha = snapshot.identity_dict(), snapshot.digest()
    body = {
        "schema": PROVENANCE_SCHEMA, "status": status, "engine": engine_block,
        "snapshot": snapshot_block, "snapshot_sha256": snapshot_sha,
        "result_kind": result_kind, "method": method,
        "configuration": configuration, "input_sha256": payload_sha256(input_document),
        "payload_sha256": payload_sha256(result), "assessment_date": basis,
    }
    return ProvenancedResult(result=result, provenance=_finalise(body, recorded_at))


def legacy_provenance(result, *, result_kind, method, configuration, reason,
                      input_document=None, recorded_at=""):
    """Provenance for a result whose origin is unknown. Unknown fields stay empty."""
    if not isinstance(reason, str) or not reason:
        raise ProvenanceError("دلیل legacy باید ذکر شود")
    body = {
        "schema": PROVENANCE_SCHEMA, "status": STATUS_LEGACY_UNKNOWN,
        "engine": {"status": "unknown", "reason": reason},
        "snapshot": None, "snapshot_sha256": "", "result_kind": result_kind, "method": method,
        "configuration": configuration,
        "input_sha256": payload_sha256(input_document) if input_document is not None else "",
        "payload_sha256": payload_sha256(result), "assessment_date": "",
    }
    return ProvenancedResult(result=result, provenance=_finalise(body, recorded_at))


@dataclass(frozen=True)
class LoadedProjectProvenance:
    model: object
    snapshot: object              # CodeSnapshot or None
    status: str                   # authoritative | caller_declared | legacy_unknown
    engine_matches_current: bool  # False when there is no snapshot or it came from another engine


def load_project_with_provenance(path):
    """Load a project file together with its code snapshot status.

    * No ``code_snapshot`` block: ``legacy_unknown``, snapshot ``None``. Nothing is invented.
    * A present but malformed block raises :class:`ProvenanceError`; it is never ignored.
    """
    try:
        model, block = read_project_document(path)
    except SnapshotBlockFileError as exc:
        # قرارداد پیشین provenance حفظ می‌شود: بلوک بدشکل خطای ProvenanceError است و هرگز نادیده گرفته نمی‌شود
        raise ProvenanceError(str(exc)) from exc
    if block is None:
        return LoadedProjectProvenance(model, None, STATUS_LEGACY_UNKNOWN, False)
    try:
        snapshot = CodeSnapshot.from_dict(block)
    except RegistryError as exc:
        raise ProvenanceError(str(exc)) from exc
    if snapshot.engine_source == SOURCE_TREE:
        status = STATUS_AUTHORITATIVE
    elif snapshot.engine_source == BUILD_ATTESTED:
        status = STATUS_BUILD_ATTESTED
    else:
        status = STATUS_CALLER_DECLARED
    try:
        engine = current_engine()
        matches = (snapshot.engine_source == SOURCE_TREE
                   and snapshot.engine_source_sha256 == engine.source_sha256
                   and snapshot.engine_version == engine.version)
    except EngineIdentityError:
        matches = False
    return LoadedProjectProvenance(model, snapshot, status, matches)

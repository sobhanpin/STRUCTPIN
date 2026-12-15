"""اتصال آیین‌نامه به پروژه و ثبت نسخهٔ دقیق نتایج (code_snapshot).

- پروژه نسخه‌ها را pin می‌کند؛ تغییر نسخه بی‌صدا انجام نمی‌شود (نیاز به تأیید صریح کاربر).
- هر نتیجه یک CodeSnapshot دارد؛ نتیجهٔ بدون snapshot معتبر تلقی نمی‌شود.
- compare_snapshots تفاوت دو اجرا را گزارش می‌دهد (برای مقایسهٔ قبل/بعد از به‌روزرسانی).

S1 (ممیزی ۲۰۲۶-۱۱-۲۸):
- ``authoritative_snapshot`` هویت موتور را از ``engine_identity.current_engine()`` می‌گیرد
  و هیچ پارامتری برای فراخواننده نگذاشته است؛ تاریخ مبنا و بازهٔ اثر هر ویرایش را ثبت می‌کند.
- ``snapshot(engine_version=...)`` رفتار قدیمی را حفظ می‌کند؛ مقدار فراخواننده فقط با
  ``engine_source="caller-declared"`` برچسب می‌خورد و هرگز هویت معتبر تلقی نمی‌شود.
  حذف این پارامتر به تصمیم مالک نیاز دارد (سه آزمون موجود از آن استفاده می‌کنند).
"""

import json
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timezone

from structpin.codes.states import VerificationStatus
from structpin.codes.registry import RegistryError
from structpin.codes.records import edition_sha256, review_sha256, sha256_text, strict_json
from structpin.codes.approvals import OverrideRecord, SCOPE_ACTIVATION, SCOPE_OVERRIDE, SCOPE_PIN
from structpin.engine_identity import BUILD_ATTESTED, SOURCE_TREE, current_engine
from structpin.units import REGISTRY, SEMANTIC_SCHEMA, SEMANTIC_SCHEMA_VERSION, UnitError
from structpin.codes.approvals import ROLE_APPROVER

SNAPSHOT_SCHEMA = 1
ENGINE_CALLER_DECLARED = "caller-declared"
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_PIN_FIELDS = ("code_id", "edition_id", "data_sha256", "source_sha256")


@dataclass(frozen=True)
class CodeSnapshot:
    pins: tuple                  # ((code_id, edition_id, data_sha256, source_sha256), ...)
    engine_version: str
    computed_at: str             # زمان دیواری؛ جزو هویت snapshot نیست
    overrides: tuple = ()        # تنظیمات مهندسی صریح کاربر (مثلاً ضرایب انتخابی) با نام
    engine_source: str = ENGINE_CALLER_DECLARED   # "source-tree" (معتبر) | "build-attested" (بسته) | "caller-declared" (قدیمی)
    engine_source_sha256: str = ""
    date_basis: str = ""         # تاریخ مبنای ارزیابی (ISO)؛ برای snapshot قدیمی خالی است
    pin_windows: tuple = ()      # هر عنصر: سند JSON مرتب‌شدهٔ بازهٔ اثر یک ویرایش pin شده
    schema: int = SNAPSHOT_SCHEMA
    # هویت معنایی ثبت واحد (Task 8). خالی یعنی snapshot قدیمی و هویت واحد آن ثابت نشده است (legacy).
    unit_registry_schema: str = ""
    unit_registry_schema_version: int = 0
    unit_registry_sha256: str = ""

    def unit_registry_status(self, active_sha256):
        """وضعیت هویت واحد این snapshot در برابر ثبت فعال: verified | legacy | mismatch."""
        if not self.unit_registry_sha256:
            return "legacy"
        return "verified" if self.unit_registry_sha256 == active_sha256 else "mismatch"

    def identity_dict(self):
        """بخش هویتی snapshot (بدون computed_at). overrideها تایپ‌شده و قطعی‌اند (S5، G-22)."""
        return {
            "schema": self.schema,
            "pins": [list(p) for p in self.pins],
            "engine_version": self.engine_version,
            "engine_source": self.engine_source,
            "engine_source_sha256": self.engine_source_sha256,
            "date_basis": self.date_basis,
            "pin_windows": [json.loads(w) for w in self.pin_windows],
            "overrides": [json.loads(o) for o in self.overrides],
            **({"unit_registry": {"schema": self.unit_registry_schema,
                                  "schema_version": self.unit_registry_schema_version,
                                  "sha256": self.unit_registry_sha256}}
               if self.unit_registry_sha256 else {}),
        }

    def digest(self):
        """هش هویتی snapshot؛ با تغییر هر پین، تاریخ، بازهٔ اثر یا منبع تغییر می‌کند."""
        return sha256_text(strict_json(self.identity_dict()))

    def as_dict(self):
        return {"pins": [list(p) for p in self.pins], "engine_version": self.engine_version,
                "computed_at": self.computed_at, "overrides": [json.loads(o) for o in self.overrides],
                **{k: v for k, v in self.identity_dict().items()
                   if k not in ("pins", "engine_version", "overrides")}}

    @classmethod
    def from_dict(cls, data):
        """بازسازی سخت‌گیرانه از دیکشنری؛ هر ناسازگاری خطای صریح می‌دهد."""
        def bad(msg):
            raise RegistryError(f"code_snapshot نامعتبر: {msg}")

        if not isinstance(data, dict):
            bad("باید شیء باشد")
        needed = ("schema", "pins", "engine_version", "computed_at", "overrides", "engine_source",
                  "engine_source_sha256", "date_basis", "pin_windows")
        for key in needed:
            if key not in data:
                bad(f"کلید {key!r} وجود ندارد")
        extra = set(data) - set(needed) - {"unit_registry"}
        if extra:
            bad(f"کلیدهای ناشناخته یا اضافی: {sorted(extra)}")
        if isinstance(data["schema"], bool) or data["schema"] != SNAPSHOT_SCHEMA:
            bad(f"schema باید {SNAPSHOT_SCHEMA} باشد")
        pins = data["pins"]
        if not isinstance(pins, list) or not all(
                isinstance(p, list) and len(p) == len(_PIN_FIELDS)
                and all(isinstance(x, str) for x in p) for p in pins):
            bad(f"pins باید فهرستی از {len(_PIN_FIELDS)}-تایی‌های رشته‌ای {_PIN_FIELDS} باشد")
        for p in pins:
            code_id, _edition, data_sha, source_sha = p
            if not _SHA256_RE.match(data_sha) or not _SHA256_RE.match(source_sha):
                bad(f"هش داده یا منبع پین {code_id} معتبر نیست")
        if not isinstance(data["engine_version"], str) or not isinstance(data["computed_at"], str):
            bad("engine_version و computed_at باید رشته باشند")
        overrides = data["overrides"]
        if not isinstance(overrides, list) or not all(_is_override_dict(o) for o in overrides):
            bad("overrides باید فهرست overrideهای تایپ‌شده باشد")
        source = data["engine_source"]
        if source not in (SOURCE_TREE, BUILD_ATTESTED, ENGINE_CALLER_DECLARED):
            bad(f"engine_source ناشناخته: {source!r}")
        esha = data["engine_source_sha256"]
        if not isinstance(esha, str) or (esha and not _SHA256_RE.match(esha)):
            bad("engine_source_sha256 باید هش ۶۴ نویسه‌ای یا خالی باشد")
        basis = data["date_basis"]
        if not isinstance(basis, str) or (basis and not _is_iso(basis)):
            bad("date_basis باید تاریخ ISO یا خالی باشد")
        windows = data["pin_windows"]
        if not isinstance(windows, list) or not all(isinstance(w, dict) for w in windows):
            bad("pin_windows باید فهرست اشیاء باشد")
        if source == SOURCE_TREE and (not esha or not basis):
            bad("snapshot با هویت معتبر باید هش موتور و تاریخ مبنا داشته باشد")
        unit_schema, unit_version, unit_sha = "", 0, ""
        if "unit_registry" in data:
            ur = data["unit_registry"]
            if not isinstance(ur, dict) or not {"schema", "sha256"} <= set(ur) <= {"schema", "schema_version", "sha256"}:
                bad("unit_registry باید شیء {schema, [schema_version], sha256} باشد")
            if ur["schema"] != SEMANTIC_SCHEMA:
                bad(f"طرح هویت واحد پشتیبانی نمی‌شود: {ur['schema']!r} (مورد انتظار {SEMANTIC_SCHEMA!r})")
            # نسخهٔ طرح: بلوک‌های قبل از افزودن این فیلد فقط برای طرح جاری ضمنی نسخهٔ ۱ هستند
            version = ur.get("schema_version", SEMANTIC_SCHEMA_VERSION)
            if isinstance(version, bool) or not isinstance(version, int) or version != SEMANTIC_SCHEMA_VERSION:
                bad(f"نسخهٔ طرح هویت واحد پشتیبانی نمی‌شود: {version!r} (پشتیبانی‌شده: {SEMANTIC_SCHEMA_VERSION})")
            if not isinstance(ur["sha256"], str) or not _SHA256_RE.match(ur["sha256"]):
                bad("هش هویت واحد نامعتبر است")
            unit_schema, unit_version, unit_sha = ur["schema"], version, ur["sha256"]
        return cls(
            pins=tuple(tuple(p) for p in pins),
            engine_version=data["engine_version"],
            computed_at=data["computed_at"],
            overrides=tuple(_canonical_json(o) for o in overrides),
            engine_source=source,
            engine_source_sha256=esha,
            date_basis=basis,
            pin_windows=tuple(_canonical_json(w) for w in windows),
            unit_registry_schema=unit_schema,
            unit_registry_schema_version=unit_version,
            unit_registry_sha256=unit_sha,
        )


UNIT_FORMAT_LEGACY = 1     # وضعیت پیش از هویت واحد (هشت فیلد)؛ pinهایش هویت واحد ثابت‌شده ندارند
UNIT_FORMAT_CURRENT = UNIT_FORMAT_LEGACY + UNIT_FORMAT_LEGACY   # وضعیت با هویت معنایی واحد (Task 8)
# طول کوتاه هش در پیام‌های خطا (بدون عدد جادویی در codes/)
SHORT_DIGEST_CHARS = len("abcdef123456")


def unit_pin_subject(identity):
    """موضوع امضاشدهٔ تأیید pin: هویت معنایی ثبت واحد. تأیید با هویت دیگر همخوان نیست."""
    return {"unit_registry": {"schema": identity["schema"], "sha256": identity["sha256"]}}


@dataclass
class ProjectCodePolicy:
    project_id: str
    date_basis: str                          # تاریخ مبنای انتخاب ویرایش و ارزیابی (ISO)
    pins: dict = field(default_factory=dict) # code_id -> edition_id
    pin_hashes: dict = field(default_factory=dict)  # code_id -> (data_sha, source_sha) در زمان pin
    history: list = field(default_factory=list)
    pin_edition_hashes: dict = field(default_factory=dict)  # code_id -> edition_sha256 در زمان pin (S2)
    pin_bases: dict = field(default_factory=dict)           # code_id -> date_basis در زمان pin (S4)
    pin_approvals: dict = field(default_factory=dict)       # code_id -> approval_id تأیید pin (S5)
    unit_format: int = UNIT_FORMAT_CURRENT                  # Task 8: نسخهٔ قالب وضعیت (1 قدیمی، 2 با هویت واحد)
    pin_unit_identity: dict = field(default_factory=dict)   # code_id -> {schema, schema_version, sha256}؛ {} = نامعلوم

    def pin(self, registry, code_id, edition_id, *, actor, user_confirmed=True, approval_id=None):
        """ثبت نسخه برای پروژه (S4، G-06).

        شرط‌ها: تاریخ مبنا ISO باشد؛ ویرایش Effective و Verified و آمادهٔ محاسبه باشد؛ و در تاریخ
        مبنا لازم‌الاجرا باشد (قاعدهٔ واحد ``registry.is_in_force``). در غیر این صورت pin رد می‌شود.
        """
        basis = _validated_iso_date(self.date_basis, "date_basis")
        ed = registry.get_edition(code_id, edition_id)
        if not ed.is_active_for_calculation():
            raise RegistryError(f"{edition_id} برای محاسبه فعال نیست (Effective و Verified لازم است)")
        if not registry.is_in_force(code_id, edition_id, basis):
            raise RegistryError(f"{edition_id} در تاریخ مبنای {basis} لازم‌الاجرا نیست؛ pin رد شد")
        if approval_id is None:
            raise RegistryError("pin بدون تأیید صریح (approval) مجاز نیست (G-14)")
        if self.unit_format != UNIT_FORMAT_CURRENT:
            raise RegistryError("پروژهٔ قدیمی است و هویت واحد ندارد؛ ابتدا مهاجرت هویت واحد لازم است")
        identity = REGISTRY.identity()
        for other, other_identity in self.pin_unit_identity.items():
            if other != code_id and other in self.pins and other_identity != identity:
                raise RegistryError("pin رد شد: پروژه با هویت معنایی دیگری از واحدها pin شده است")
        trust = registry.trust_problems(code_id, ed)
        if trust:
            raise RegistryError("pin رد شد: " + "؛ ".join(trust))
        approval = registry.check_approval(approval_id, scope=SCOPE_PIN, code_id=code_id,
                                           edition_id=edition_id, date_basis=basis,
                                           subject=unit_pin_subject(identity))
        if approval:
            raise RegistryError("pin رد شد: " + "؛ ".join(approval))
        if code_id in self.pins and self.pins[code_id] != edition_id and not user_confirmed:
            raise RegistryError("تغییر نسخهٔ پروژهٔ موجود بدون تأیید صریح کاربر مجاز نیست")
        old = self.pins.get(code_id)
        self.pins[code_id] = edition_id
        self.pin_hashes[code_id] = (ed.data_sha256, ed.source.file_sha256)
        self.pin_edition_hashes[code_id] = edition_sha256(ed)
        self.pin_bases[code_id] = basis
        self.pin_approvals[code_id] = approval_id
        self.pin_unit_identity[code_id] = dict(identity)
        self.history.append({"at": _now(), "actor": actor, "code_id": code_id,
                             "old": old, "new": edition_id, "approval_id": approval_id,
                             "unit_registry_sha256": identity["sha256"]})
        return self

    def verify_pins(self, registry):
        """آیا همهٔ نسخه‌های pin شده هنوز معتبرند؟ (فهرست مشکلات؛ خالی یعنی سالم)"""
        problems = []
        for code_id in self.pins:
            problems.extend(self.code_pin_problems(registry, code_id))
        return problems

    def code_pin_problems(self, registry, code_id):
        """مشکلات pin یک خانواده (S4). زمینهٔ طراحی فقط با فهرست خالی ساخته می‌شود."""
        if code_id not in self.pins:
            return [f"{code_id}: نسخه‌ای pin نشده است"]
        edition_id = self.pins[code_id]
        ed = registry.get_edition(code_id, edition_id)
        problems = []
        if ed.verification != VerificationStatus.VERIFIED:
            problems.append(f"{edition_id}: Verified نیست")
        if (ed.data_sha256, ed.source.file_sha256 if ed.source else "") != self.pin_hashes.get(code_id):
            problems.append(f"{edition_id}: داده یا منبع پس از pin تغییر کرده است")
        if edition_sha256(ed) != self.pin_edition_hashes.get(code_id):
            problems.append(f"{edition_id}: فراداده یا هویت ویرایش پس از pin تغییر کرده است")
        if self.pin_bases.get(code_id) != self.date_basis:
            problems.append(f"{edition_id}: تاریخ مبنا پس از pin تغییر کرده؛ نسخه باید دوباره pin شود")
        if not registry.is_in_force(code_id, edition_id, self.date_basis):
            problems.append(f"{edition_id}: در تاریخ مبنای جاری لازم‌الاجرا نیست")
        problems.extend(registry.trust_problems(code_id, ed))
        recorded = self.pin_unit_identity.get(code_id) if self.unit_format == UNIT_FORMAT_CURRENT else None
        active = REGISTRY.identity()
        if not recorded:
            problems.append(f"{edition_id}: هویت معنایی واحد این pin ثبت نشده است (legacy)؛ نیاز به بازپین")
        elif recorded != active:
            problems.append(f"{edition_id}: هویت معنایی واحدها تغییر کرده است "
                            f"(pin با {recorded['sha256'][:SHORT_DIGEST_CHARS]}، جاری {active['sha256'][:SHORT_DIGEST_CHARS]}؛ نیاز به بازپین)")
        pin_approval = self.pin_approvals.get(code_id)
        if pin_approval is None:
            problems.append(f"{edition_id}: تأیید pin ندارد")
        else:
            subject = unit_pin_subject(recorded) if recorded else unit_pin_subject(active)
            problems.extend(registry.check_approval(pin_approval, scope=SCOPE_PIN, code_id=code_id,
                                                    edition_id=edition_id, date_basis=self.date_basis,
                                                    subject=subject))
        activation = registry.activation_approval(code_id, edition_id)
        if activation is None:
            problems.append(f"{edition_id}: تأیید فعال‌سازی ندارد")
        else:
            problems.extend(registry.check_approval(activation, scope=SCOPE_ACTIVATION,
                                                    code_id=code_id, edition_id=edition_id))
        return problems

    def snapshot(self, registry, *, engine_version, overrides=()):
        """LEGACY: مقدار engine_version فراخواننده فقط برچسب ``caller-declared`` می‌گیرد.

        این مسیر هویت معتبر موتور تولید نمی‌کند؛ برای هویت معتبر از ``authoritative_snapshot``
        استفاده کنید.
        """
        if overrides:
            raise RegistryError("مسیر قدیمی snapshot override نمی‌پذیرد؛ از authoritative_snapshot با overrideهای تأییدشده استفاده کنید (G-22)")
        problems = self.verify_pins(registry)
        if problems:
            raise RegistryError("snapshot ممکن نیست: " + "؛ ".join(problems))
        pins = tuple(
            (code_id, edition_id, *self.pin_hashes[code_id])
            for code_id, edition_id in sorted(self.pins.items())
        )
        return CodeSnapshot(pins=pins, engine_version=engine_version, computed_at=_now(),
                            overrides=tuple(overrides), engine_source=ENGINE_CALLER_DECLARED)

    def authoritative_snapshot(self, registry, *, overrides=()):
        """snapshot با هویت موتور که نرم‌افزار تعیین می‌کند.

        این تابع هیچ پارامتری برای نسخهٔ موتور ندارد؛ فراخواننده نمی‌تواند هویت را تعیین کند.
        تاریخ مبنا و بازهٔ اثر هر ویرایش pin شده و اصلاحیه‌های در اثر در آن تاریخ ثبت می‌شوند.
        """
        basis = _validated_iso_date(self.date_basis, "date_basis")
        problems = self.verify_pins(registry)
        if problems:
            raise RegistryError("snapshot ممکن نیست: " + "؛ ".join(problems))
        engine = current_engine()
        unit_identity = REGISTRY.identity()
        pins, windows = [], []
        for code_id, edition_id in sorted(self.pins.items()):
            windows.append(_pin_window(registry, code_id, edition_id, basis,
                                       self.pin_approvals.get(code_id, "")))
            pins.append((code_id, edition_id, *self.pin_hashes[code_id]))
        typed = _typed_overrides(registry, self.pins, overrides)
        return CodeSnapshot(
            pins=tuple(pins),
            engine_version=engine.version,
            computed_at=_now(),
            overrides=typed,
            engine_source=engine.source,
            engine_source_sha256=engine.source_sha256,
            date_basis=basis,
            pin_windows=tuple(windows),
            unit_registry_schema=unit_identity["schema"],
            unit_registry_schema_version=unit_identity["schema_version"],
            unit_registry_sha256=unit_identity["sha256"],
        )


def compare_snapshots(old, new):
    """فهرست تفاوت‌های دو snapshot (برای گزارش تأثیر به‌روزرسانی)."""
    diffs = []
    if old.engine_version != new.engine_version:
        diffs.append(("engine_version", old.engine_version, new.engine_version))
    old_map = {p[0]: p for p in old.pins}
    new_map = {p[0]: p for p in new.pins}
    for code_id in sorted(set(old_map) | set(new_map)):
        a, b = old_map.get(code_id), new_map.get(code_id)
        if a != b:
            diffs.append((f"pin:{code_id}", a, b))
    if old.overrides != new.overrides:
        diffs.append(("overrides", old.overrides, new.overrides))
    for name in ("engine_source", "engine_source_sha256", "date_basis"):
        a, b = getattr(old, name), getattr(new, name)
        if a != b:
            diffs.append((name, a, b))
    if old.pin_windows != new.pin_windows:
        diffs.append(("pin_windows", old.pin_windows, new.pin_windows))
    return diffs


def _typed_overrides(registry, pins, overrides):
    """overrideهای تایپ‌شده (S5، G-22): هر override به نسخهٔ pin شده، پارامتر، بند، واحد و تأیید بسته است."""
    out = []
    for item in overrides:
        if not isinstance(item, OverrideRecord):
            raise RegistryError("override باید OverrideRecord تایپ‌شده باشد (G-22)")
        if pins.get(item.code_id) != item.edition_id:
            raise RegistryError(f"override برای نسخهٔ pin نشدهٔ {item.edition_id} است")
        ed = registry.get_edition(item.code_id, item.edition_id)
        if item.parameter_id not in ed.parameters:
            raise RegistryError(f"override پارامتر ناموجود {item.parameter_id} را هدف گرفته است")
        param = ed.parameters[item.parameter_id]
        try:
            same_unit = REGISTRY.resolve(item.unit) == REGISTRY.resolve(param.unit)
        except UnitError as exc:
            raise RegistryError(f"واحد override ناشناخته است: {exc}") from exc
        if item.clause_ref != param.clause_ref or not same_unit:
            raise RegistryError(f"override با بند یا واحد پارامتر {item.parameter_id} همخوان نیست")
        problems = registry.check_approval(item.approval_id, scope=SCOPE_OVERRIDE,
                                           code_id=item.code_id, edition_id=item.edition_id,
                                           subject=item.subject())
        if problems:
            raise RegistryError("override رد شد: " + "؛ ".join(problems))
        out.append(_canonical_json(item.as_dict()))
    return tuple(sorted(out))


_OVERRIDE_KEYS = ("code_id", "edition_id", "parameter_id", "clause_ref", "unit", "value", "reason", "approval_id")


def _is_override_dict(value):
    return isinstance(value, dict) and set(value) == set(_OVERRIDE_KEYS) and all(
        isinstance(value[k], str) for k in _OVERRIDE_KEYS if k != "value")


def _pin_window(registry, code_id, edition_id, basis, pin_approval_id=""):
    ed = registry.get_edition(code_id, edition_id)
    _check_dates(ed)
    in_force = registry.effective_on(code_id, basis)
    amendments = []
    for amd in in_force:
        if amd.kind == "amendment" and amd.parent_id == edition_id:
            _check_dates(amd)
            amendments.append(_edition_facts(amd))
    record = _edition_facts(ed)
    amendments = sorted(amendments, key=lambda a: a["edition_id"])
    subjects = {edition_id} | {a["edition_id"] for a in amendments}
    findings = [
        {"kind": f.kind, "status": f.status, "subjects": list(f.subjects), "detail": f.detail}
        for f in registry.consistency_report(code_id)
        if subjects & set(f.subjects)
    ]
    record.update({"code_id": code_id, "pin_approval_id": pin_approval_id,
                   "activation_approval_id": registry.activation_approval(code_id, edition_id) or "",
                   "in_force_on_basis": registry.is_in_force(code_id, edition_id, basis),
                   "amendments_in_force": amendments, "unresolved_findings": findings})
    return _canonical_json(record)


def _edition_facts(ed):
    return {
        "edition_id": ed.edition_id,
        "kind": ed.kind,
        "parent_id": ed.parent_id,
        "published_date": ed.published_date,
        "issued_date": ed.issued_date,
        "effective_from": ed.effective_from,
        "effective_until": ed.effective_until,
        "notification_no": ed.source.notification_no if ed.source else "",
        "notification_date": ed.source.notification_date if ed.source else "",
        "data_sha256": ed.data_sha256,
        "source_sha256": ed.source.file_sha256 if ed.source else "",
        "edition_sha256": edition_sha256(ed),
        "review_sha256": review_sha256(ed),
    }


def _check_dates(ed):
    """ترتیب تاریخ‌های موجود در متادیتای ویرایش (فقط جایی که داده موجود است)."""
    pub, iss, eff = ed.published_date, ed.issued_date, ed.effective_from
    if pub and iss and pub > iss:
        raise RegistryError(f"{ed.edition_id}: تاریخ انتشار بعد از تاریخ ابلاغ است")
    if iss and eff and iss > eff:
        raise RegistryError(f"{ed.edition_id}: تاریخ ابلاغ بعد از تاریخ اجرا است")


def _validated_iso_date(value, name):
    if not isinstance(value, str) or not _is_iso(value):
        raise RegistryError(f"{name} باید تاریخ ISO (YYYY-MM-DD) باشد: {value!r}")
    return value


def _is_iso(value):
    try:
        date.fromisoformat(value)
        return True
    except (TypeError, ValueError):
        return False


def _canonical_json(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# ---------- G-18: کدک کامل وضعیت pin (هر هشت فیلد) ----------
POLICY_FIELDS = ("project_id", "date_basis", "pins", "pin_hashes", "pin_edition_hashes",
                 "pin_bases", "pin_approvals", "history")                 # قالب قدیمی (هشت فیلد، legacy)
POLICY_FIELDS_V2 = POLICY_FIELDS + ("unit_format", "pin_unit_identity")   # قالب با هویت واحد (Task 8)


def _valid_identity_entry(entry):
    """{} (هویت نامعلوم) یا هویت کامل {schema, schema_version, sha256}؛ هر چیز دیگر نامعتبر است."""
    if entry == {}:
        return True
    return (isinstance(entry, dict) and set(entry) == {"schema", "schema_version", "sha256"}
            and isinstance(entry["schema"], str) and bool(entry["schema"])
            and isinstance(entry["schema_version"], int) and not isinstance(entry["schema_version"], bool)
            and isinstance(entry["sha256"], str) and bool(_SHA256_RE.match(entry["sha256"])))


def policy_state(policy):
    """نمای قطعی و JSON-native از همهٔ فیلدهای وضعیت pin.

    پروژهٔ قالب قدیمی (legacy) همان هشت فیلد پیشین را می‌نویسد، تا هش وضعیت آن‌ها بدون تغییر بماند.
    پروژهٔ قالب جاری دو فیلد هویت واحد را هم دارد.
    """
    state = {
        "project_id": policy.project_id,
        "date_basis": policy.date_basis,
        "pins": dict(sorted(policy.pins.items())),
        "pin_hashes": {k: list(v) for k, v in sorted(policy.pin_hashes.items())},
        "pin_edition_hashes": dict(sorted(policy.pin_edition_hashes.items())),
        "pin_bases": dict(sorted(policy.pin_bases.items())),
        "pin_approvals": dict(sorted(policy.pin_approvals.items())),
        "history": [dict(h) for h in policy.history],
    }
    if policy.unit_format == UNIT_FORMAT_CURRENT:
        state["unit_format"] = UNIT_FORMAT_CURRENT
        state["pin_unit_identity"] = {k: dict(v) for k, v in sorted(policy.pin_unit_identity.items())}
    return state


def policy_state_digest(policy):
    return sha256_text(strict_json(policy_state(policy)))


def policy_from_state(state):
    """بازسازی سیاست از نمای ذخیره‌شده. کلیدهای ناشناخته یا ناقص خطا می‌دهند.

    قالب قدیمی (هشت فیلد) پذیرفته می‌شود و به‌صورت legacy بازسازی می‌شود: هویت واحد pinهایش نامعلوم است
    و تا بازپین نشوند از بررسی‌ها عبور نمی‌کنند. هیچ هویتی به‌طور ضمنی به آن‌ها داده نمی‌شود.
    """
    keys = set(state) if isinstance(state, dict) else set()
    if keys == set(POLICY_FIELDS):
        unit_format, identity = UNIT_FORMAT_LEGACY, {}
    elif keys == set(POLICY_FIELDS_V2):
        unit_format, identity = state["unit_format"], state["pin_unit_identity"]
        if unit_format != UNIT_FORMAT_CURRENT or not isinstance(identity, dict):
            raise RegistryError("قالب هویت واحد وضعیت pin معتبر نیست")
        for code, entry in identity.items():
            if not _valid_identity_entry(entry):
                raise RegistryError(f"هویت واحد pin {code} معتبر نیست")
        if not set(identity) <= set(state["pins"]):
            raise RegistryError("هویت واحد برای پین ناشناخته در وضعیت وجود دارد")
    else:
        raise RegistryError("وضعیت pin ناقص یا اضافی است")
    if not isinstance(state["project_id"], str) or not state["project_id"].strip():
        raise RegistryError("شناسهٔ پروژه در وضعیت pin معتبر نیست")
    hashes = {}
    for code, pair in state["pin_hashes"].items():
        if not isinstance(pair, list) or len(pair) != len(("data", "source")):
            raise RegistryError("هش pin ناسازگار است")
        hashes[code] = tuple(pair)
    return ProjectCodePolicy(
        project_id=state["project_id"], date_basis=state["date_basis"], pins=dict(state["pins"]),
        pin_hashes=hashes, history=[dict(h) for h in state["history"]],
        pin_edition_hashes=dict(state["pin_edition_hashes"]), pin_bases=dict(state["pin_bases"]),
        pin_approvals=dict(state["pin_approvals"]),
        unit_format=unit_format, pin_unit_identity={k: dict(v) for k, v in identity.items()})


def legacy_pins(policy):
    """کدهایی که هویت معنایی واحد pin آن‌ها نامعلوم است (هم‌اکنون pin شده ولی هویت ثبت نشده)."""
    if policy.unit_format != UNIT_FORMAT_CURRENT:
        return sorted(policy.pins)
    return sorted(code for code in policy.pins if not policy.pin_unit_identity.get(code))


def migrate_policy_to_unit_identity(policy, registry, *, actor, reason):
    """مهاجرت صریح پروژهٔ قدیمی به قالب هویت واحد (Task 8).

    - فقط برای قالب قدیمی؛ فقط برای بازیگری با نقش approver و دلیل غیرخالی.
    - هویت هیچ pin موجودی را **حدس نمی‌زند**: همهٔ pinهای موجود با هویت نامعلوم ({}) ثبت می‌شوند و تا
      بازپین با تأیید جدید (موضوع امضاشدهٔ هویت جاری) از بررسی‌ها عبور نمی‌کنند.
    - رکورد حسابرسی شامل هش وضعیت پیشین است تا جایگزینی قابل ردیابی باشد.
    """
    if policy.unit_format == UNIT_FORMAT_CURRENT:
        raise RegistryError("پروژه از پیش در قالب هویت واحد است؛ مهاجرت لازم نیست")
    principals = getattr(registry, "principals", None)
    if principals is None or not isinstance(actor, str) or not principals.has_role(actor, ROLE_APPROVER):
        raise RegistryError("مهاجرت هویت واحد فقط توسط بازیگر با نقش approver مجاز است")
    if not isinstance(reason, str) or not reason.strip():
        raise RegistryError("دلیل مهاجرت هویت واحد لازم است")
    prior = policy_state_digest(policy)
    policy.unit_format = UNIT_FORMAT_CURRENT
    policy.pin_unit_identity = {code: {} for code in policy.pins}
    policy.history.append({"at": _now(), "actor": actor, "kind": "unit_identity_migration",
                           "reason": reason.strip(), "prior_state_sha256": prior,
                           "migrated_pins": sorted(policy.pins)})
    return policy


def apply_policy_state(policy, state):
    """جایگزینی درجا همهٔ فیلدهای سیاست، فقط پس از موفقیت بازسازی و بررسی."""
    restored = policy_from_state(state)
    for name in POLICY_FIELDS_V2:
        setattr(policy, name, getattr(restored, name))

"""G-18: نقطه‌های بازگشت پایدار و وضعیت زندهٔ پروژه.

تصمیم معماری (جایگزین تصمیم S6): نقاط بازگشت پایدار و ماندگارند. این ماژول جایگزین ذخیرهٔ درون‌حافظه‌ای
نیست؛ همان نمایش G-19 (export_document) را برای رجیستری و همان کدک pin را برای سیاست پروژه به کار می‌برد.
یک سند وضعیت پروژه (structpin-project-state) = سند رجیستری + وضعیت کامل pin + شناسهٔ پروژه + هش‌ها.

قواعد:
- هر نقطه به یک شناسهٔ پروژه، سند رجیستری، و وضعیت کامل pin (هشت فیلد) متصل است.
- نقطه فقط وقتی بازیابی می‌شود که: سند خودش سالم باشد، نام و پروژه‌اش همخوان باشد، ثبت آن در گزارش
  حسابرسی (زنجیره‌ای) با همان هش باشد، رجیستری سند سالم باشد، pinهایش با مرجع‌ها و تأییدهای زنده
  معتبر باشند، و هیچ تأیید لغوشده‌ای بازگردانده نشود.
- مرجع‌های زنده (با لغوهایشان) همیشه بر مرجع‌های نقطه غالب‌اند؛ نقطه هیچ اعتمادی را ارتقا نمی‌دهد.
- نوشتن اتمیک است (فایل موقت و os.replace). فایل‌های موقت باقی‌مانده هنگام بازگشایی حذف می‌شوند.
- ترتیب بازیابی: ابتدا همه‌چیز بررسی و ساخته می‌شود؛ سپس گزارش حسابرسی، سپس وضعیت زنده. هر خطا
  پیش از نوشتن رد می‌شود و وضعیت زنده دست‌نخورده می‌ماند.
"""

import copy
import json
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from structpin.codes.errors import RegistryError
from structpin.codes.persistence import export_document, load_registry_document
from structpin.codes.project import apply_policy_state, policy_from_state, policy_state, policy_state_digest
from structpin.codes.records import sha256_text, strict_json

STATE_FORMAT = "structpin-project-state"
STATE_VERSION = 1
AUDIT_FORMAT = "structpin-project-audit"
AUDIT_VERSION = 1
AUDIT_GENESIS = "0" * len(sha256_text(""))
NAME_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_TEMP_PREFIX = ".tmp-"


class ProjectStateError(RegistryError):
    """نقطه یا وضعیت پروژه نامعتبر، ناهمخوان، دست‌کاری‌شده، یا لغوشده است."""


def _now():
    return datetime.now(timezone.utc).isoformat()


class ProjectStateStore:
    """انبار پایدار یک پروژه. مسیر ریشه را فراخواننده می‌دهد؛ مسیر پیش‌فرض وجود ندارد (S6-D1)."""

    def __init__(self, root):
        if not isinstance(root, (str, os.PathLike)) or not str(root).strip():
            raise ProjectStateError("مسیر انبار وضعیت پروژه لازم است")
        self.root = Path(root)
        self.checkpoint_dir = self.root / "checkpoints"
        self.checkpoint_dir.mkdir(parents=True, exist_ok=True)
        self._remove_interrupted_writes()
        self._recover()

    # ---------- نوشتن اتمیک و پاکسازی ----------
    def _remove_interrupted_writes(self):
        for folder in (self.root, self.checkpoint_dir):
            for path in folder.glob(_TEMP_PREFIX + "*"):
                path.unlink()

    @staticmethod
    def _atomic_write(path, text):
        path = Path(path)
        fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=_TEMP_PREFIX, suffix=".json")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(text)
            os.replace(tmp, path)
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)

    # ---------- گزارش حسابرسی زنجیره‌ای ----------
    def _read_audit(self):
        path = self.root / "audit.json"
        if not path.exists():
            return []
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise ProjectStateError(f"گزارش حسابرسی خوانا نیست: {exc}") from exc
        if not isinstance(doc, dict) or doc.get("format") != AUDIT_FORMAT or doc.get("format_version") != AUDIT_VERSION:
            raise ProjectStateError("قالب گزارش حسابرسی شناخته‌شده نیست")
        prev = AUDIT_GENESIS
        for entry in doc["entries"]:
            body = {k: v for k, v in entry.items() if k != "hash"}
            if entry.get("prev") != prev or sha256_text(prev + strict_json(body)) != entry.get("hash"):
                raise ProjectStateError(f"زنجیرهٔ حسابرسی در رویداد {entry.get('seq')} شکسته است")
            prev = entry["hash"]
        return doc["entries"]

    def _append_audit(self, kind, *, project_id, name, document_sha256, actor, reason, extra=None):
        entries = self._read_audit()
        prev = entries[-1]["hash"] if entries else AUDIT_GENESIS
        body = {"seq": len(entries), "kind": kind, "project_id": project_id, "name": name,
                "document_sha256": document_sha256, "actor": actor, "reason": reason,
                "at": _now(), "prev": prev}
        body.update(extra or {})
        body["hash"] = sha256_text(prev + strict_json({k: v for k, v in body.items() if k != "hash"}))
        entries.append(body)
        doc = {"format": AUDIT_FORMAT, "format_version": AUDIT_VERSION, "entries": entries}
        self._atomic_write(self.root / "audit.json", strict_json(doc))
        return body

    # ---------- ژورنال بازگشت: قصد، سپس تعهد ----------
    @staticmethod
    def _pending(entries):
        """قصدهایی که هنوز تعهد یا لغو ندارند؛ یعنی بازگشت شروع شده و نتیجه‌اش ثبت نشده است."""
        open_intents = {}
        for e in entries:
            if e["kind"] == "rollback_started":
                open_intents[e["seq"]] = e
            elif e["kind"] in ("rollback_completed", "rollback_abandoned"):
                open_intents.pop(e.get("intent"), None)
        return list(open_intents.values())

    def pending_rollbacks(self):
        """بازگشت‌هایی که شروع شده‌اند ولی هنوز به «کامل» یا «رهاشده» نرسیده‌اند (پس از بازیابی خالی است)."""
        return [dict(e) for e in self._pending(self._read_audit())]

    def _live_document_sha(self):
        path = self.root / "live.json"
        if not path.exists():
            return None
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
            self._check_document(doc, kind="live")
            return doc["document_sha256"]
        except (ValueError, ProjectStateError):
            return None

    def _recover(self):
        """هر بازگشت ناتمام را حل می‌کند. تعهد فقط وقتی ثبت می‌شود که وضعیت زنده دقیقاً همان سند قصد باشد.

        این تابع idempotent است: پس از یک اجرا هیچ قصد بازی نمی‌ماند و اجرای مجدد چیزی نمی‌نویسد.
        """
        pending = self._pending(self._read_audit())
        if not pending:
            return
        live_sha = self._live_document_sha()
        for intent in pending:
            committed = live_sha == intent["expected_live_sha"]
            self._append_audit("rollback_completed" if committed else "rollback_abandoned",
                               project_id=intent["project_id"], name=intent["name"],
                               document_sha256=intent["document_sha256"], actor="recovery",
                               reason="بازیابی پس از وقفه" if committed else "وقفه پیش از نوشتن وضعیت زنده",
                               extra={"intent": intent["seq"], "expected_live_sha": intent["expected_live_sha"],
                                      "recovered": True})

    def audit_history(self):
        """تاریخچهٔ کامل و بازبینی‌شده: ایجاد، بازگشت، رد، و بازگردانی نقطه‌ها."""
        return [dict(e) for e in self._read_audit()]

    # ---------- اسناد وضعیت ----------
    @staticmethod
    def _document(kind, registry, policy, name=""):
        doc = {
            "format": STATE_FORMAT, "format_version": STATE_VERSION, "kind": kind,
            "name": name, "project_id": policy.project_id,
            "registry_document": export_document(registry),
            "policy_state": policy_state(policy),
            "pin_state_digest": policy_state_digest(policy),
            "revoked_approvals": sorted(aid for aid, rec in registry._approvals.items() if rec.revoked_at),
        }
        doc["document_sha256"] = sha256_text(strict_json(doc))
        return doc

    @staticmethod
    def _check_document(doc, *, kind):
        if not isinstance(doc, dict) or doc.get("format") != STATE_FORMAT:
            raise ProjectStateError("قالب وضعیت پروژه شناخته‌شده نیست")
        if doc.get("format_version") != STATE_VERSION:
            raise ProjectStateError("نسخهٔ وضعیت پروژه پشتیبانی نمی‌شود")
        if doc.get("kind") != kind:
            raise ProjectStateError(f"نوع سند {doc.get('kind')!r} با {kind!r} همخوان نیست")
        expected = sha256_text(strict_json({k: v for k, v in doc.items() if k != "document_sha256"}))
        if doc.get("document_sha256") != expected:
            raise ProjectStateError("digest سند وضعیت با محتوا همخوان نیست (احتمال دست‌کاری)")

    # ---------- وضعیت زنده ----------
    def save_live(self, registry, policy):
        doc = self._document("live", registry, policy)
        self._atomic_write(self.root / "live.json", strict_json(doc))
        return doc["document_sha256"]

    def load_live(self, *, principals, project_id):
        path = self.root / "live.json"
        if not path.exists():
            raise ProjectStateError("وضعیت زنده‌ای ذخیره نشده است")
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise ProjectStateError(f"وضعیت زنده خوانا نیست: {exc}") from exc
        self._check_document(doc, kind="live")
        if doc["project_id"] != project_id:
            raise ProjectStateError("وضعیت زنده متعلق به پروژهٔ دیگری است")
        registry = load_registry_document(doc["registry_document"], principals=principals)
        policy = policy_from_state(doc["policy_state"])
        if policy_state_digest(policy) != doc["pin_state_digest"]:
            raise ProjectStateError("وضعیت pin با digest ذخیره‌شده همخوان نیست")
        problems = policy.verify_pins(registry)
        if problems:
            raise ProjectStateError("pinهای ذخیره‌شده با رجیستری معتبر نیستند: " + "؛ ".join(problems))
        return registry, policy

    # ---------- نقاط بازگشت ----------
    def _checkpoint_path(self, name):
        if not isinstance(name, str) or not NAME_RE.match(name):
            raise ProjectStateError("نام نقطه فقط حروف لاتین، ارقام، خط‌تیره و زیرخط، حداکثر ۶۴ نویسه")
        return self.checkpoint_dir / f"{name}.json"

    def create_checkpoint(self, name, registry, policy, *, actor, reason):
        path = self._checkpoint_path(name)
        if path.exists():
            raise ProjectStateError(f"نقطهٔ {name} از پیش وجود دارد؛ بازنویسی مجاز نیست")
        if not isinstance(actor, str) or not actor.strip() or not isinstance(reason, str) or not reason.strip():
            raise ProjectStateError("ایجادکننده و دلیل نقطه لازم است")
        doc = self._document("checkpoint", registry, policy, name=name)
        self._atomic_write(path, strict_json(doc))
        self._append_audit("checkpoint_created", project_id=policy.project_id, name=name,
                           document_sha256=doc["document_sha256"], actor=actor.strip(), reason=reason.strip())
        registry.checkpoint(name, policy=policy)     # نمای درون‌فرایندی هم‌بسته، برای همین فرایند
        return doc["document_sha256"]

    def _reject(self, name, project_id, reason, actor):
        try:
            self._append_audit("checkpoint_rejected", project_id=project_id, name=name, document_sha256="",
                               actor=actor, reason=reason)
        except ProjectStateError:
            pass                                    # گزارش حسابرسی خراب است؛ رد همچنان رخ می‌دهد
        return ProjectStateError(reason)

    def _require_registered(self, doc, name):
        for entry in self._read_audit():
            if (entry["kind"] == "checkpoint_created" and entry["name"] == name
                    and entry["document_sha256"] == doc["document_sha256"]
                    and entry["project_id"] == doc["project_id"]):
                return
        raise ProjectStateError("این نقطه در گزارش حسابرسی ثبت نشده است (ساخته‌شده یا دست‌کاری‌شده)")

    def rollback_to(self, name, *, live_registry, live_policy, actor, reason):
        """بازگشت به نقطه. هیچ‌چیز نوشته نمی‌شود مگر همهٔ بررسی‌ها موفق باشند. خروجی: (رجیستری، سیاست) زنده."""
        if not isinstance(actor, str) or not actor.strip() or not isinstance(reason, str) or not reason.strip():
            raise ProjectStateError("بازگرداننده و دلیل بازگشت لازم است")
        self._recover()
        try:
            path = self._checkpoint_path(name)
            if not path.exists():
                raise ProjectStateError(f"نقطهٔ {name} وجود ندارد")
            try:
                doc = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                raise ProjectStateError(f"نقطه خوانا نیست: {exc}") from exc
            self._check_document(doc, kind="checkpoint")
            if doc["name"] != name:
                raise ProjectStateError("نام داخل سند با نام فایل همخوان نیست (احتمال جعل هویت)")
            if doc["project_id"] != live_policy.project_id:
                raise ProjectStateError("نقطهٔ بازگشت متعلق به پروژهٔ دیگری است")
            self._require_registered(doc, name)

            live_revoked = {aid for aid, rec in live_registry._approvals.items() if rec.revoked_at}
            if live_revoked - set(doc["revoked_approvals"]):
                raise ProjectStateError("تأیید لغوشده پس از نقطه وجود دارد؛ بازگرداندن آن ممکن نیست")
            restored = load_registry_document(doc["registry_document"], principals=live_registry.principals,
                                             authorities=live_registry.authorities)
            restored_revoked = {aid for aid, rec in restored._approvals.items() if rec.revoked_at}
            if restored_revoked != set(doc["revoked_approvals"]):
                raise ProjectStateError("مجموعهٔ تأییدهای لغوشدهٔ نقطه با رجیستری بازسازی‌شده همخوان نیست")
            restored_policy = policy_from_state(doc["policy_state"])
            if policy_state_digest(restored_policy) != doc["pin_state_digest"]:
                raise ProjectStateError("وضعیت pin نقطه با digest خودش همخوان نیست")
            problems = restored_policy.verify_pins(restored)
            if problems:
                raise ProjectStateError("pinهای نقطه با مرجع‌ها و تأییدهای زنده معتبر نیستند: " + "؛ ".join(problems))

            # ترکیب نهایی: خانواده‌ها و نگاشت فعال‌سازی از نقطه؛ تاریخچهٔ تأییدها و رویدادها و مرجع‌ها از زنده
            merged_families = copy.deepcopy(restored._families)
            merged_activation = dict(restored._activation_approvals)
            merged_view = type(live_registry)(principals=live_registry.principals,
                                              authorities=live_registry.authorities)
            merged_view._families = merged_families
            merged_view._approvals = dict(live_registry._approvals)
            merged_view._activation_approvals = merged_activation
            merged_view._events = list(live_registry._events)
            merged_policy = policy_from_state(doc["policy_state"])
        except ProjectStateError as exc:
            raise self._reject(name, live_policy.project_id, str(exc), actor.strip()) from exc

        live_doc = self._document("live", merged_view, merged_policy)
        expected = live_doc["document_sha256"]
        intent = self._append_audit("rollback_started", project_id=live_policy.project_id, name=name,
                                    document_sha256=doc["document_sha256"], actor=actor.strip(),
                                    reason=reason.strip(), extra={"expected_live_sha": expected})
        self._atomic_write(self.root / "live.json", strict_json(live_doc))
        self._append_audit("rollback_completed", project_id=live_policy.project_id, name=name,
                           document_sha256=doc["document_sha256"], actor=actor.strip(),
                           reason=reason.strip(), extra={"intent": intent["seq"], "expected_live_sha": expected,
                                                         "recovered": False})
        live_registry._families = merged_families
        live_registry._activation_approvals = merged_activation
        apply_policy_state(live_policy, doc["policy_state"])
        return live_registry, live_policy

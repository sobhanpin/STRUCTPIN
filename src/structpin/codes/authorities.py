"""مخزن مرجع‌های مجاز، نسخه‌دار و تأییدشده (G-10، بند ۴).

همان سازوکار S5 به کار می‌رود: هویت‌های ثبت‌شده با نقش approver، امضای HMAC روی payload قطعی،
و لغو امضاشده. هر تغییر یک ورودی append-only با شمارهٔ نسخه می‌سازد؛ عضویت فعلی فقط از روی
ورودی‌های فعال تعیین می‌شود.

این مخزن فهرست «مرجع‌های معتبر» را از نظر فنی ثابت نمی‌کند؛ فقط نشان می‌دهد که یک تأییدکنندهٔ
ثبت‌شده، این نام را مجاز کرده است. تعیین اینکه کدام نهاد واقعاً رسمی است، تصمیم مالک و متن رسمی است.
"""

from dataclasses import dataclass

from structpin.codes.approvals import (
    AUTHORITY_ADD, AUTHORITY_REVOKE, ApprovalError, ROLE_APPROVER, authority_payload,
    normalise_timestamp,
)
from structpin.codes.records import sha256_text, strict_json


@dataclass(frozen=True)
class AuthorityEntry:
    version: int
    action: str            # AUTHORITY_ADD | AUTHORITY_REVOKE
    authority: str
    approver: str
    approved_at: str
    reason: str
    signed_payload: str
    signature: str


class AuthorityTrustStore:
    def __init__(self, principals):
        if principals is None:
            raise ApprovalError("برای مخزن مرجع‌ها هویت‌های احرازشده لازم است")
        self.principals = principals
        self._history = []
        self._active = {}

    @property
    def version(self):
        return len(self._history)

    def history(self):
        return list(self._history)

    def is_authorized(self, authority):
        return authority in self._active

    def digest(self):
        return sha256_text(strict_json([
            [e.version, e.action, e.authority, e.approver, e.approved_at, e.signature]
            for e in self._history
        ]))

    def payload_for(self, action, authority, *, approver, approved_at, reason):
        return authority_payload(action, authority, approver, normalise_timestamp(approved_at, "زمان تأیید"), reason)

    @staticmethod
    def _name(authority):
        if not isinstance(authority, str) or not authority or authority != authority.strip():
            raise ApprovalError("نام مرجع باید رشتهٔ غیرخالی بدون فاصلهٔ ابتدا و انتها باشد")
        return authority

    def approve(self, authority, *, approver, signature, approved_at, reason):
        authority = self._name(authority)
        if authority in self._active:
            raise ApprovalError("این مرجع قبلاً مجاز شده است")
        return self._record(AUTHORITY_ADD, authority, approver=approver, signature=signature,
                            when=approved_at, reason=reason)

    def revoke(self, authority, *, approver, signature, revoked_at, reason):
        authority = self._name(authority)
        if authority not in self._active:
            raise ApprovalError("این مرجع مجاز نیست و لغوی برای آن وجود ندارد")
        return self._record(AUTHORITY_REVOKE, authority, approver=approver, signature=signature,
                            when=revoked_at, reason=reason)

    def _record(self, action, authority, *, approver, signature, when, reason):
        if not isinstance(reason, str) or not reason.strip():
            raise ApprovalError("دلیل تغییر مرجع لازم است")
        if not self.principals.has_role(approver, ROLE_APPROVER):
            raise ApprovalError("تأییدکننده نقش approver ندارد")
        stamp = normalise_timestamp(when, "زمان تغییر مرجع")
        payload = authority_payload(action, authority, approver, stamp, reason)
        if not self.principals.verify(approver, ROLE_APPROVER, payload, signature):
            raise ApprovalError("امضای تغییر مرجع معتبر نیست")
        entry = AuthorityEntry(version=self.version + 1, action=action, authority=authority,
                               approver=approver, approved_at=stamp, reason=reason,
                               signed_payload=payload, signature=signature)
        self._history.append(entry)
        if action == AUTHORITY_ADD:
            self._active[authority] = entry
        else:
            del self._active[authority]
        return entry

    def restore(self, entries):
        """بازسازی تاریخچه از سند ذخیره‌شده (G-19). هر ورودی امضا و payload و ترتیب نسخه را تأیید می‌کند.

        فقط روی مخزن خالی مجاز است. ورودی نامعتبر، ترتیب شکسته، یا لغو ورودی غیرفعال، خطا می‌دهد.
        """
        if self._history:
            raise ApprovalError("بازسازی فقط روی مخزن مرجع خالی مجاز است")
        for e in entries:
            if e.version != self.version + 1:
                raise ApprovalError("ترتیب نسخه‌های مرجع شکسته است")
            if e.action not in (AUTHORITY_ADD, AUTHORITY_REVOKE):
                raise ApprovalError("عمل مرجع ناشناخته است")
            expected = authority_payload(e.action, e.authority, e.approver, e.approved_at, e.reason)
            if e.signed_payload != expected:
                raise ApprovalError("payload ورودی مرجع با فیلدهای ذخیره‌شده همخوان نیست")
            if not self.principals.verify(e.approver, ROLE_APPROVER, e.signed_payload, e.signature):
                raise ApprovalError("امضای ورودی مرجع معتبر نیست")
            if e.action == AUTHORITY_ADD:
                if e.authority in self._active:
                    raise ApprovalError("مرجع دوبار مجاز شده است")
                self._active[e.authority] = e
            else:
                if e.authority not in self._active:
                    raise ApprovalError("لغو مرجعی که فعال نیست")
                del self._active[e.authority]
            self._history.append(e)

    def entry_problems(self, authority):
        """بررسی دوباره: آیا ورودی فعال هنوز امضای معتبر و payload همخوان دارد؟"""
        if authority not in self._active:
            return ["مرجع منبع مجاز نیست یا تأیید آن لغو شده است"]
        e = self._active[authority]
        expected = authority_payload(AUTHORITY_ADD, authority, e.approver, e.approved_at, e.reason)
        problems = []
        if e.signed_payload != expected:
            problems.append("ورودی مرجع با payload امضاشده همخوان نیست")
        if not self.principals.verify(e.approver, ROLE_APPROVER, e.signed_payload, e.signature):
            problems.append("امضای تأیید مرجع معتبر نیست")
        return problems

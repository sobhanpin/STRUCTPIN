"""مخزن محتوایی فایل‌های منبع رسمی (S3، G-10).

فایل با نشانی SHA-256 خودش ذخیره می‌شود. هر خواندن، هش فایل را دوباره محاسبه می‌کند؛ اگر
محتوا با نشانی همخوانی نداشته باشد، خطا داده می‌شود. نشانی فقط یک رشتهٔ ۶۴ نویسهٔ hex
پذیرفته می‌شود، بنابراین مسیر خارج از پوشهٔ مخزن ساخته نمی‌شود.

این ماژول هیچ منبعی را از اینترنت دریافت نمی‌کند. فایل رسمی را مالک فراهم می‌کند.
"""

import hashlib
import os
import re
import tempfile
from pathlib import Path

_DIGEST_RE = re.compile(r"^[0-9a-f]{64}$")


class SourceIntegrityError(RuntimeError):
    """فایل منبع در مخزن نیست، نشانی نامعتبر است، یا محتوا با هش خود همخوانی ندارد."""


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


class SourceStore:
    def __init__(self, root):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, digest):
        if not isinstance(digest, str) or not _DIGEST_RE.match(digest):
            raise SourceIntegrityError("نشانی مخزن باید هش SHA-256 با ۶۴ نویسهٔ hex باشد")
        return self.root / (digest[0] + digest[1]) / digest

    def has(self, digest):
        return self._path(digest).is_file()

    def put(self, data):
        """ذخیرهٔ محتوا و بازگرداندن هش آن. ذخیرهٔ دوباره ایمن و idempotent است."""
        if not isinstance(data, (bytes, bytearray)):
            raise SourceIntegrityError("محتوای منبع باید بایت باشد")
        data = bytes(data)
        digest = sha256_bytes(data)
        path = self._path(digest)
        if path.exists():
            if sha256_bytes(path.read_bytes()) != digest:
                raise SourceIntegrityError("فایل موجود در مخزن با نشانی خود همخوانی ندارد")
            return digest
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".tmp-")
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(data)
            os.replace(tmp, path)
        except BaseException:
            if os.path.exists(tmp):
                os.remove(tmp)
            raise
        return digest

    def get(self, digest):
        """بازگرداندن محتوا پس از بازمحاسبهٔ هش. هش ناسازگار خطا می‌دهد."""
        path = self._path(digest)
        if not path.is_file():
            raise SourceIntegrityError("فایل منبع در مخزن وجود ندارد")
        data = path.read_bytes()
        if sha256_bytes(data) != digest:
            raise SourceIntegrityError("فایل ذخیره‌شده تغییر کرده است؛ هش بازمحاسبه‌شده همخوانی ندارد")
        return data

    # ---------- سابقهٔ دریافت (G-10، بند ۳) ----------
    def _provenance_path(self, digest, url):
        if not isinstance(url, str) or not url:
            raise SourceIntegrityError("نشانی سابقهٔ دریافت نامعتبر است")
        return self._path(digest).parent / f"{digest}.prov.{sha256_bytes(url.encode('utf-8'))}.json"

    def get_provenance(self, digest, url):
        path = self._provenance_path(digest, url)
        return path.read_text(encoding="utf-8") if path.is_file() else None

    def put_provenance(self, digest, url, text):
        """ثبت تغییرناپذیر: یک سابقه برای هر (هش فایل، نشانی). ثبت دوباره خطا می‌دهد."""
        if not self.has(digest):
            raise SourceIntegrityError("فایلی که سابقهٔ دریافتش ثبت می‌شود باید در مخزن باشد")
        path = self._provenance_path(digest, url)
        if path.exists():
            raise SourceIntegrityError("سابقهٔ دریافت قبلاً ثبت شده و تغییرناپذیر است")
        fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".tmp-")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(text)
            os.link(tmp, path)          # شکست می‌خورد اگر مقصد موجود باشد: نوشتن تک‌بار
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)
        return path

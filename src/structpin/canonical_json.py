"""سریال‌سازی قطعی JSON و هش SHA-256. ابزار عمومی؛ بدون منطق سابقه، هویت یا ضابطه.

این ماژول عمداً خارج از بستهٔ codes است تا لایه‌های محاسبه، سرویس و رابط بتوانند دیجست پروژه را بدون وابستگی
به کد S1 محاسبه کنند. قالب خروجی با نسخهٔ قبلی یکسان است؛ هش‌های ذخیره‌شده تغییر نمی‌کنند.
"""

import hashlib
import json
import math
from collections.abc import Mapping


class CanonicalJSONError(ValueError):
    """مقدار قابل سریال‌سازی قطعی نیست (غیرمتناهی، کلید غیررشته‌ای، یا نوع ناشناخته)."""


def _strict(value, path):
    if value is None or isinstance(value, (bool, int, str)):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise CanonicalJSONError(f"{path}: مقدار غیرمتناهی ({value!r}) قابل سریال‌سازی قطعی نیست")
        return value
    if isinstance(value, Mapping):
        out = {}
        for key, item in value.items():
            if not isinstance(key, str):
                raise CanonicalJSONError(f"{path}: کلید غیررشته‌ای {key!r} پذیرفته نیست")
            out[key] = _strict(item, f"{path}.{key}")
        return out
    if isinstance(value, (list, tuple)):
        return [_strict(item, f"{path}[{i}]") for i, item in enumerate(value)]
    raise CanonicalJSONError(f"{path}: نوع {type(value).__name__} قابل سریال‌سازی قطعی نیست")


def strict_json(obj):
    """JSON مرتب‌شده و سخت‌گیر. هیچ مقدار ناشناخته‌ای به رشته تبدیل نمی‌شود.

    برای مقادیر JSON-native خروجی همان ``json.dumps(..., ensure_ascii=False, sort_keys=True)``
    است، پس هش‌های پارامتر موجود تغییر نمی‌کنند.
    """
    return json.dumps(_strict(obj, "$"), ensure_ascii=False, sort_keys=True, allow_nan=False)


def sha256_text(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()

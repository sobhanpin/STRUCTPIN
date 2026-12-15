"""هش قطعی کد کامپایل‌شدهٔ موتور (برای مانیفست زمان ساخت و تأیید زمان اجرا).

چرا این الگوریتم مانند marshal نیست: ``marshal`` بایت‌ها را با ارجاع به اشیای مشترک می‌نویسد، پس خروجی آن به
هویت اشیای درون حافظه وابسته است، نه به معنای کد. یک code object که از بسته بارگذاری شده، پس از یک چرخهٔ
marshal.loads/marshal.dumps بایت‌های متفاوت می‌دهد، با آنکه معنا یکسان است (آزموده‌شده: دو هش متفاوت برای
یک کد). لذا هش روی نمایش مقداری قطعی ساخته می‌شود:

* همهٔ فیلدهای معنایی code object (دستورالعمل‌ها، نام‌ها، ثابت‌ها بازگشتی، جدول خط و استثنا، پرچم‌ها).
* ``co_filename`` با نام نسبی بستهٔ structpin جایگزین می‌شود تا محل کامپایل یا بسته‌بندی تأثیری نداشته باشد.
* مجموعه‌ها به ترتیب مرتب‌شده نمایش داده می‌شوند.

این ماژول فقط کتابخانهٔ استاندارد را وارد می‌کند و هیچ ماژول محاسباتی را نمی‌خواند.
"""

import hashlib
import types


def _norm(obj, rel):
    if isinstance(obj, types.CodeType):
        return ("code", obj.co_name, obj.co_qualname, rel, obj.co_argcount, obj.co_posonlyargcount,
                obj.co_kwonlyargcount, obj.co_nlocals, obj.co_stacksize, obj.co_flags, obj.co_code,
                tuple(obj.co_names), tuple(obj.co_varnames), tuple(obj.co_freevars), tuple(obj.co_cellvars),
                tuple(_norm(c, rel) for c in obj.co_consts), obj.co_linetable, obj.co_exceptiontable,
                obj.co_firstlineno)
    if isinstance(obj, tuple):
        return ("tuple", tuple(_norm(x, rel) for x in obj))
    if isinstance(obj, frozenset):
        return ("frozenset", tuple(sorted((_norm(x, rel) for x in obj), key=repr)))
    if obj is None or obj is Ellipsis:
        return (type(obj).__name__, repr(obj))
    return (type(obj).__name__, repr(obj))


def canonical_code_bytes(code, rel):
    """نمایش قطعی code object با نام فایل نسبی ``rel`` (UTF-8)."""
    return repr(_norm(code, rel)).encode("utf-8")


def canonical_code_digest(code, rel):
    """SHA-256 قطعی یک code object (فایل منبع به نام نسبی ``rel``)."""
    return hashlib.sha256(canonical_code_bytes(code, rel)).hexdigest()


def compile_source_file(path, rel):
    """کامپایل بایت‌های فایل منبع با نام نسبی؛ همان کدی که مانیفست زمان ساخت از آن هش می‌گیرد."""
    with open(path, "rb") as fh:
        return compile(fh.read(), rel, "exec")

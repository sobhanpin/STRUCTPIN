"""هویت موتور (S1، گپ G-01) با دو نوع جدا.

* ``source-tree`` (توسعه، CI، آزمون‌ها): ``source_sha256`` هش متن منبع فایل‌های موتور است. مقدار و محدودهٔ
  آن بدون تغییر است؛ همهٔ پین‌ها و snapshotهای موجود بر همین نوع ساخته شده‌اند.
* ``build-attested`` (بستهٔ PyInstaller): هویت از یک مانیفست زمان ساخت می‌آید که هش قطعی code object هر
  ماژول موتور را دارد. هنگام اجرا، code objectهای واقعاً بارگذاری‌شده با مانیفست مقایسه می‌شوند.

قواعد بستن‌شده (fail closed):
* مانیفست نبود، قالب نامعتبر، نسخهٔ نامطابق، ماژول گم‌شده، ماژول ناخواسته در بستهٔ موتور، یا هر
  عدم تطابق هش ⇒ :class:`EngineIdentityError`. هیچ هویت جایگزینی ساخته نمی‌شود.
* هویت ``build-attested`` هرگز به‌صورت خودکار با هویت توسعه یکی گرفته نمی‌شود: برچسب ``source`` متفاوت است
  و هش آن برابر هش منبع نیست.

محدودیت امنیتی (مهم): مانیفست **امضا نشده** است. فقط شاهد هویت ساخت است، نه اصالت رمزنگاری‌شده؛ کسی که
به بسته دسترسی نوشتن دارد می‌تواند مانیفست و کد را هم‌زمان عوض کند. امضای انتشار اجرا نشده است.

محدودهٔ موتور (بدون تغییر): ``fem``، ``model``، ``services``، ``codes``، ``design`` و ``__init__.py`` بستهٔ
اصلی. ``ui/`` عمداً خارج است. تغییر محدوده هر دو نوع هویت را تغییر می‌دهد و باید تأیید شود.

این ماژول هیچ ماژول محاسباتی را وارد نمی‌کند.
"""

import hashlib
import importlib
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path

import structpin
from structpin.canonical_code import canonical_code_digest, compile_source_file
from structpin.canonical_json import strict_json

ENGINE_SOURCE_DIRS = ("fem", "model", "services", "codes", "design")
ENGINE_SOURCE_FILES = ("__init__.py",)
SOURCE_TREE = "source-tree"
BUILD_ATTESTED = "build-attested"
MANIFEST_SCHEMA = "structpin.engine_manifest/1"
MANIFEST_AUTHENTICITY = "unsigned-build-evidence"
MANIFEST_RELATIVE = ("assets", "engine_manifest.json")
_VERSION_RE = re.compile(r"^\d+\.\d+\.\d+([\-+][0-9A-Za-z.\-]+)?$")
_HEX64 = re.compile(r"^[0-9a-f]{64}$")
_MANIFEST_KEYS = frozenset({"schema", "version", "source_tree_sha256", "authenticity", "modules"})
_MODULE_KEYS = frozenset({"file", "sha256"})


class EngineIdentityError(RuntimeError):
    """The authoritative engine identity cannot be established in this environment."""


@dataclass(frozen=True)
class EngineIdentity:
    version: str
    source_sha256: str   # برای source-tree: هش منبع؛ برای build-attested: هش هویت مانیفست
    source: str          # SOURCE_TREE یا BUILD_ATTESTED


def _normalized_bytes(path):
    data = path.read_bytes()
    return data.replace(b"\r\n", b"\n").replace(b"\r", b"\n")


def _root_or_default(package_root):
    return Path(package_root) if package_root is not None else Path(structpin.__file__).resolve().parent


def engine_module_files(package_root=None):
    """فهرست مرتب ``(نام ماژول، مسیر نسبی)`` دقیقاً همان فایل‌هایی که در هش منبع می‌آیند."""
    root = _root_or_default(package_root)
    files = []
    for name in ENGINE_SOURCE_DIRS:
        base = root / name
        if not base.is_dir():
            raise EngineIdentityError(f"پوشهٔ منبع موتور پیدا نشد: {name}")
        files.extend(p for p in base.rglob("*.py") if "__pycache__" not in p.parts)
    for name in ENGINE_SOURCE_FILES:
        path = root / name
        if not path.is_file():
            raise EngineIdentityError(f"فایل منبع موتور پیدا نشد: {name}")
        files.append(path)
    out = []
    for path in sorted(files, key=lambda p: p.relative_to(root).as_posix()):
        rel = "structpin/" + path.relative_to(root).as_posix()
        out.append((_module_name(rel), rel, path))
    return out


def _module_name(rel):
    """``structpin/fem/frame3d.py`` ⇒ ``structpin.fem.frame3d``؛ ``__init__.py`` نام بسته را می‌دهد."""
    if not rel.startswith("structpin/") or not rel.endswith(".py"):
        raise EngineIdentityError(f"مسیر خارج از بستهٔ structpin: {rel}")
    parts = rel[:-3].split("/")
    if parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


def compute_source_sha256(package_root=None):
    """هش منبع (نوع source-tree). الگوریتم و محدوده بدون تغییر نسبت به نسخهٔ قبلی."""
    lines = []
    for _name, rel, path in engine_module_files(package_root):
        lines.append(f"{rel[len('structpin/'):]}\t{hashlib.sha256(_normalized_bytes(path)).hexdigest()}")
    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()


def build_manifest(package_root=None):
    """مانیفست زمان ساخت از همین منبع: هش قطعی code object هر ماژول موتور و هش منبع توسعه."""
    modules = {}
    for name, rel, path in engine_module_files(package_root):
        if name in modules:
            raise EngineIdentityError(f"نام ماژول تکراری در محدوده: {name}")
        code = compile_source_file(path, rel)
        modules[name] = {"file": rel, "sha256": canonical_code_digest(code, rel)}
    return {
        "schema": MANIFEST_SCHEMA,
        "version": structpin.__version__,
        "source_tree_sha256": compute_source_sha256(package_root),
        "authenticity": MANIFEST_AUTHENTICITY,
        "modules": modules,
    }


def manifest_identity_digest(manifest):
    """هش هویت مانیفست: فقط محتوای قطعی (نسخه، هش منبع، هش ماژول‌ها)."""
    body = {"schema": manifest["schema"], "version": manifest["version"],
            "source_tree_sha256": manifest["source_tree_sha256"],
            "modules": {n: manifest["modules"][n]["sha256"] for n in sorted(manifest["modules"])}}
    return hashlib.sha256(strict_json(body).encode("utf-8")).hexdigest()


def load_build_manifest(path=None):
    """خواندن و اعتبارسنجی سخت‌گیرانهٔ مانیفست. هر ناهنجاری ⇒ EngineIdentityError."""
    path = Path(path) if path is not None else _default_manifest_path()
    if not path.is_file():
        raise EngineIdentityError(f"مانیفست زمان ساخت پیدا نشد: {path.name}؛ بستهٔ بدون مانیفست هویت ندارد")
    try:
        data = json.loads(path.read_bytes().decode("utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise EngineIdentityError(f"مانیفست خوانده یا تجزیه نشد: {exc}") from exc
    if not isinstance(data, dict) or set(data) != _MANIFEST_KEYS:
        raise EngineIdentityError("قالب مانیفست نامعتبر است (کلیدهای ناشناخته یا گم‌شده)")
    if data["schema"] != MANIFEST_SCHEMA:
        raise EngineIdentityError(f"طرح مانیفست پشتیبانی نمی‌شود: {data['schema']!r}")
    if data["authenticity"] != MANIFEST_AUTHENTICITY:
        raise EngineIdentityError("ادعای اصالت مانیفست نامعتبر است؛ مانیفست امضانشده فقط شاهد ساخت است")
    if data["version"] != structpin.__version__:
        raise EngineIdentityError(f"نسخهٔ مانیفست {data['version']!r} با نسخهٔ موتور {structpin.__version__!r} یکی نیست")
    if not isinstance(data["source_tree_sha256"], str) or not _HEX64.match(data["source_tree_sha256"]):
        raise EngineIdentityError("source_tree_sha256 معتبر نیست")
    modules = data["modules"]
    if not isinstance(modules, dict) or not modules:
        raise EngineIdentityError("فهرست ماژول‌های مانیفست خالی یا نامعتبر است")
    for name, entry in modules.items():
        if not isinstance(name, str) or not isinstance(entry, dict) or set(entry) != _MODULE_KEYS:
            raise EngineIdentityError(f"ورودی ماژول نامعتبر: {name!r}")
        if not isinstance(entry["file"], str) or not entry["file"].endswith(".py"):
            raise EngineIdentityError(f"مسیر فایل ماژول نامعتبر: {name!r}")
        if _module_name(entry["file"]) != name:
            raise EngineIdentityError(f"نام ماژول با مسیر فایل نمی‌خواند: {name!r}")
        if not isinstance(entry["sha256"], str) or not _HEX64.match(entry["sha256"]):
            raise EngineIdentityError(f"هش ماژول معتبر نیست: {name!r}")
    return data


def _default_manifest_path():
    from structpin.resources import resource_path
    return resource_path(*MANIFEST_RELATIVE)


def _engine_prefixes():
    return tuple(f"structpin.{p}" for p in ENGINE_SOURCE_DIRS)


def verify_loaded_modules(manifest):
    """تأیید code objectهای واقعاً بارگذاری‌شده با مانیفست. هر ناهمخوانی ⇒ EngineIdentityError.

    * ماژول مانیفست باید بارگذاری شود (گم‌شده ⇒ خطا).
    * کد آن باید از بارگذار قابل‌دسترس باشد و هش قطعی‌اش برابر مانیفست باشد.
    * هیچ ماژول موتور بارگذاری‌شده‌ای نباید خارج از مانیفست باشد (ناخواسته ⇒ خطا).
    """
    modules = manifest["modules"]
    for name in sorted(modules):
        entry = modules[name]
        try:
            mod = importlib.import_module(name)
        except Exception as exc:
            raise EngineIdentityError(f"ماژول موتور گم‌شده یا بارگذاری‌نشدنی: {name} ({type(exc).__name__})") from exc
        get_code = getattr(getattr(mod, "__loader__", None), "get_code", None)
        if get_code is None:
            raise EngineIdentityError(f"بارگذار {name} کد شیء در اختیار نمی‌گذارد؛ تأیید ممکن نیست")
        code = get_code(name)
        if code is None:
            raise EngineIdentityError(f"کد شیء ماژول {name} پیدا نشد")
        if canonical_code_digest(code, entry["file"]) != entry["sha256"]:
            raise EngineIdentityError(f"کد ماژول {name} با مانیفست زمان ساخت یکی نیست (تغییر یافته یا نسخهٔ دیگر)")
    prefixes = _engine_prefixes()
    for name in list(sys.modules):
        in_scope = name == "structpin" or any(name == p or name.startswith(p + ".") for p in prefixes)
        if in_scope and name not in modules:
            raise EngineIdentityError(f"ماژول موتور ناخواسته در بسته: {name}")


def _build_attested_identity(manifest_path=None):
    manifest = load_build_manifest(manifest_path)
    verify_loaded_modules(manifest)
    return EngineIdentity(version=manifest["version"], source_sha256=manifest_identity_digest(manifest),
                          source=BUILD_ATTESTED)


def current_engine():
    """هویت معتبر موتور. بدون آرگومان؛ در توسعه source-tree، در بستهٔ فریز‌شده build-attested."""
    if getattr(sys, "frozen", False):
        return _build_attested_identity()
    version = structpin.__version__
    if not isinstance(version, str) or not _VERSION_RE.match(version):
        raise EngineIdentityError(f"نسخهٔ موتور نامعتبر است: {version!r}")
    return EngineIdentity(version=version, source_sha256=compute_source_sha256(), source=SOURCE_TREE)

"""Authoritative engine identity for STRUCTPIN (S1, gap G-01).

The identity is derived by software, never supplied by a caller:

* ``version`` is ``structpin.__version__``, the single Python-side version constant.
* ``source_sha256`` is a SHA-256 digest over the calculation source files
  (``fem``, ``model``, ``services``, ``codes``, ``design`` and the package
  ``__init__.py``). Line endings are normalised to LF so that the digest is the same
  on Windows (CRLF checkout) and Linux (LF checkout).

Limits (owner decisions, not guessed here):

* The identity exists only when the source tree is present (development checkout,
  CI, tests). A frozen/packaged build raises :class:`EngineIdentityError`. A build-time
  manifest for packaged builds is decision D-1 in CODE_SYSTEM_GAP_REGISTER.md.
* ``ui/`` is excluded on purpose: it displays results but does not compute them.
  Changing this scope changes every digest and must be approved.

This module does not import ``codes`` or any calculation module.
"""

import hashlib
import re
import sys
from dataclasses import dataclass
from pathlib import Path

import structpin

ENGINE_SOURCE_DIRS = ("fem", "model", "services", "codes", "design")
ENGINE_SOURCE_FILES = ("__init__.py",)
SOURCE_TREE = "source-tree"
_VERSION_RE = re.compile(r"^\d+\.\d+\.\d+([\-+][0-9A-Za-z.\-]+)?$")


class EngineIdentityError(RuntimeError):
    """The authoritative engine identity cannot be established in this environment."""


@dataclass(frozen=True)
class EngineIdentity:
    version: str
    source_sha256: str
    source: str  # always SOURCE_TREE for an identity produced by this module


def _normalized_bytes(path):
    data = path.read_bytes()
    return data.replace(b"\r\n", b"\n").replace(b"\r", b"\n")


def compute_source_sha256(package_root=None):
    """Digest of the calculation sources under ``package_root`` (default: this package)."""
    root = Path(package_root) if package_root is not None else Path(structpin.__file__).resolve().parent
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
    lines = []
    for path in sorted(files, key=lambda p: p.relative_to(root).as_posix()):
        rel = path.relative_to(root).as_posix()
        lines.append(f"{rel}\t{hashlib.sha256(_normalized_bytes(path)).hexdigest()}")
    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()


def current_engine():
    """Return the authoritative engine identity. Takes no arguments by design."""
    if getattr(sys, "frozen", False):
        raise EngineIdentityError(
            "هویت موتور در نسخهٔ بسته‌بندی‌شده قابل تعیین نیست؛ "
            "نیاز به مانیفست زمان ساخت است (تصمیم مالک D-1)"
        )
    version = structpin.__version__
    if not isinstance(version, str) or not _VERSION_RE.match(version):
        raise EngineIdentityError(f"نسخهٔ موتور نامعتبر است: {version!r}")
    return EngineIdentity(version=version, source_sha256=compute_source_sha256(), source=SOURCE_TREE)

"""دسترسی به دارایی‌های بسته (فونت، متن مجوز) در اجرای مستقیم و در بستهٔ PyInstaller.

در بسته‌بندی PyInstaller، دارایی‌ها زیر ``sys._MEIPASS`` قرار می‌گیرند؛ در اجرای مستقیم زیر پوشهٔ بستهٔ structpin.
"""

import os
import sys
from pathlib import Path


def package_root():
    base = getattr(sys, "_MEIPASS", None)
    if getattr(sys, "frozen", False) and base:
        return Path(base) / "structpin"
    return Path(__file__).resolve().parent


def resource_path(*parts):
    """مسیر یک دارایی. وجود فایل بررسی نمی‌شود؛ فراخواننده باید بررسی کند."""
    return package_root().joinpath(*parts)


def bundled_fonts_dir():
    return resource_path("assets", "fonts")


def bundled_license_dir():
    return resource_path("assets", "licenses")

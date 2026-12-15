# -*- mode: python ; coding: utf-8 -*-
"""مشخصات PyInstaller برای STRUCTPIN (حالت پوشه‌ای، بدون کنسول).

ساخت: python packaging/build.py  (از ریشهٔ مخزن). این فایل مستقیماً هم با PyInstaller قابل اجراست.
دارایی‌ها (فونت DejaVu و متن‌های مجوز) زیر structpin/assets همراه می‌شوند؛ داده‌های کتابخانه‌های
bidi، arabic_reshaper و reportlab نیز جمع‌آوری می‌شوند.
"""

import os
import sys

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))
SRC = os.path.join(ROOT, "src")
# collect_submodules همان زمان ارزیابی spec اجرا می‌شود؛ بدون این مسیر، زیرماژول‌ها پیدا نمی‌شوند
# و بسته بی‌صدا ناقص می‌ماند (نقص شناسایی‌شده: codes.authorities و دیگران در بستهٔ قبلی نبودند).
if SRC not in sys.path:
    sys.path.insert(0, SRC)

datas = [(os.path.join(SRC, "structpin", "assets"), "structpin/assets")]
# مانیفست زمان ساخت هویت موتور (D-1). نبودنش بستهٔ بدون هویت می‌سازد؛ پس ساخت متوقف می‌شود.
ENGINE_MANIFEST = os.path.join(ROOT, "packaging", "generated", "engine_manifest.json")
if not os.path.isfile(ENGINE_MANIFEST):
    raise SystemExit("مانیفست هویت موتور پیدا نشد؛ ابتدا packaging/build_engine_manifest.py را اجرا کنید")
datas.append((ENGINE_MANIFEST, "structpin/assets"))
datas += collect_data_files("bidi")
datas += collect_data_files("arabic_reshaper")
datas += collect_data_files("reportlab")

hiddenimports = collect_submodules("structpin")

a = Analysis(
    [os.path.join(SRC, "structpin", "__main__.py")],
    pathex=[SRC],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["pytest", "_pytest", "pyinstaller"],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="STRUCTPIN",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="STRUCTPIN",
)

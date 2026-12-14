# -*- mode: python ; coding: utf-8 -*-
# D-1 frozen probe. Run from repository root:  python tools/d1_frozen_probe/make_manifest.py . ; then PyInstaller.
import os
HERE = os.path.dirname(os.path.abspath(SPECPATH))
SRC_DIR = os.path.abspath(os.path.join(SPECPATH, "..", "..", "src"))
PROBE_MAIN = os.path.join(SPECPATH, "probe_main.py")
MANIFEST = os.path.join(SPECPATH, "manifest.json")
import sys
sys.path.insert(0, "SRC_DIR")
from PyInstaller.utils.hooks import collect_submodules
hidden = ["structpin", "structpin.fem", "structpin.model", "structpin.services", "structpin.codes", "structpin.design"]
for pkg in ("structpin.fem", "structpin.model", "structpin.services", "structpin.codes", "structpin.design"):
    hidden += collect_submodules(pkg)
a = Analysis([PROBE_MAIN], pathex=["SRC_DIR"],
             datas=[(MANIFEST, ".")], hiddenimports=hidden)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="probe", console=True)
coll = COLLECT(exe, a.binaries, a.datas, name="probe")

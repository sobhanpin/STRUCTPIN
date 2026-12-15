"""ساخت بستهٔ ویندوز/لینوکس: بررسی مجوزها، PyInstaller، بررسی بسته، و (اختیاری) نصاب Inno Setup.

استفاده (از ریشهٔ مخزن):
  python packaging/build.py                 # بستهٔ پوشه‌ای در dist/STRUCTPIN
  python packaging/build.py --installer     # به‌علاوهٔ نصاب (نیاز به ISCC.exe روی ویندوز)
"""

import argparse
import pathlib
import shutil
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent


def run(cmd, cwd=ROOT):
    print("+", " ".join(str(c) for c in cmd), flush=True)
    result = subprocess.run([str(c) for c in cmd], cwd=str(cwd))
    if result.returncode != 0:
        raise SystemExit(f"مرحله با کد {result.returncode} شکست خورد: {cmd[0]}")


def find_iscc():
    found = shutil.which("ISCC") or shutil.which("ISCC.exe")
    if found:
        return found
    for candidate in (r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe", r"C:\Program Files\Inno Setup 6\ISCC.exe"):
        if pathlib.Path(candidate).is_file():
            return candidate
    return None


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--installer", action="store_true")
    ap.add_argument("--skip-selftest", action="store_true")
    args = ap.parse_args(argv)
    run([sys.executable, HERE / "check_licenses.py"])
    run([sys.executable, HERE / "build_engine_manifest.py"])
    run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
         "--distpath", ROOT / "dist", "--workpath", ROOT / "build", HERE / "structpin.spec"])
    check_cmd = [sys.executable, HERE / "check_package.py", "--dist", ROOT / "dist" / "STRUCTPIN"]
    if args.skip_selftest:
        check_cmd.append("--skip-selftest")
    run(check_cmd)
    if args.installer:
        iscc = find_iscc()
        if iscc is None:
            raise SystemExit("ISCC.exe پیدا نشد؛ Inno Setup 6 را نصب کنید یا بدون --installer اجرا کنید")
        version = (ROOT / "src" / "structpin" / "__init__.py").read_text(encoding="utf-8")
        import re
        ver = re.search(r'__version__\s*=\s*"([^"]+)"', version).group(1)
        run([iscc, f"/DMyAppVersion={ver}", ROOT / "installer" / "STRUCTPIN.iss"])
    print("build OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())

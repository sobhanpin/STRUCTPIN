"""بررسی بستهٔ ساخته‌شده و اجرای خودآزمایی آن.

- وجود فایل اجرایی، فونت‌ها، متن‌های مجوز، و افزونهٔ پلتفرم Qt
- نبود پوشه‌های توسعه (__pycache__، tests، .git)
- اجرای STRUCTPIN --selftest از خود بسته و بررسی همهٔ بررسی‌ها
- نوشتن فهرست فایل‌ها با SHA-256 در STRUCTPIN-manifest.json (فهرست توزیع؛ نه هویت موتور)

کد خروج ۰ یعنی همه بررسی‌ها موفق‌اند.
"""

import argparse
import hashlib
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
EXE_NAME = "STRUCTPIN.exe" if sys.platform.startswith("win") else "STRUCTPIN"
REQUIRED_FILES = ("DejaVuSans.ttf", "DejaVuSans-Bold.ttf", "LGPL-3.0.txt", "NOTICE.txt",
                  "THIRD_PARTY_LICENSES.md", "MANIFEST.json", "engine_manifest.json")
QT_PLATFORM = ("qwindows.dll",) if sys.platform.startswith("win") else ("libqxcb.so", "libqoffscreen.so")
FORBIDDEN_DIRS = ("__pycache__", "tests", ".git")


def app_version():
    text = (ROOT / "src" / "structpin" / "__init__.py").read_text(encoding="utf-8")
    return re.search(r'__version__\s*=\s*"([^"]+)"', text).group(1)


def check(dist_dir):
    problems = []
    if not dist_dir.is_dir():
        return [f"پوشهٔ بسته وجود ندارد: {dist_dir}"], None
    exe = dist_dir / EXE_NAME
    if not exe.is_file():
        problems.append(f"فایل اجرایی وجود ندارد: {exe.name}")
    files = [p for p in dist_dir.rglob("*") if p.is_file()]
    names = {p.name for p in files}
    for need in REQUIRED_FILES:
        if need not in names:
            problems.append(f"فایل همراه بسته نیست: {need}")
    if not any(n in names for n in QT_PLATFORM):
        problems.append(f"افزونهٔ پلتفرم Qt پیدا نشد ({'/'.join(QT_PLATFORM)})")
    for d in dist_dir.rglob("*"):
        if d.is_dir() and d.name in FORBIDDEN_DIRS:
            problems.append(f"پوشهٔ توسعه در بسته است: {d.relative_to(dist_dir)}")
    return problems, files


def run_selftest(dist_dir):
    exe = dist_dir / EXE_NAME
    with tempfile.TemporaryDirectory() as tmp:
        report = pathlib.Path(tmp) / "selftest.json"
        progress = pathlib.Path(tmp) / "selftest-progress.json"
        env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
        command = [str(exe), "--selftest", "--no-gui", "--selftest-report", str(report),
                   "--selftest-progress", str(progress)]
        try:
            proc = subprocess.run(command, capture_output=True, text=True, timeout=600,
                                  env=env, cwd=str(dist_dir))
        except subprocess.TimeoutExpired:
            last = "هیچ بررسی‌ای کامل نشده است"
            if progress.is_file():
                try:
                    snapshot = json.loads(progress.read_text(encoding="utf-8"))
                    active = snapshot.get("active_check")
                    if active:
                        last = f"بررسی فعال هنگام توقف: {active}"
                    elif snapshot.get("checks"):
                        last = f"آخرین بررسی تکمیل‌شده: {snapshot['checks'][-1]['check']}"
                except (OSError, ValueError, KeyError, TypeError):
                    last = "فایل پیشرفت خودآزمایی ناقص یا نامعتبر است"
            return None, [f"خودآزمایی پس از ۶۰۰ ثانیه متوقف شد؛ {last}"]
        if not report.is_file():
            detail = (proc.stderr or proc.stdout or "")[-500:]
            return None, [f"خودآزمایی گزارشی ننوشت (کد خروج {proc.returncode}): {detail}"]
        data = json.loads(report.read_text(encoding="utf-8"))
    problems = [f"بررسی ناموفق: {c['check']} — {c['detail']}" for c in data["checks"] if not c["ok"]]
    if proc.returncode != 0 and not problems:
        problems.append(f"کد خروج خودآزمایی {proc.returncode}")
    return data, problems


def write_manifest(dist_dir, files):
    entries = []
    for p in sorted(files, key=lambda x: x.relative_to(dist_dir).as_posix()):
        rel = p.relative_to(dist_dir).as_posix()
        if rel.endswith("STRUCTPIN-manifest.json"):
            continue
        entries.append({"path": rel, "bytes": p.stat().st_size,
                        "sha256": hashlib.sha256(p.read_bytes()).hexdigest()})
    manifest = {"schema": "structpin.distribution_manifest/1", "version": app_version(),
                "platform": sys.platform, "file_count": len(entries), "files": entries}
    (dist_dir / "STRUCTPIN-manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2),
                                                      encoding="utf-8")
    return manifest


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--dist", default=str(ROOT / "dist" / "STRUCTPIN"))
    ap.add_argument("--skip-selftest", action="store_true")
    args = ap.parse_args(argv)
    dist_dir = pathlib.Path(args.dist).resolve()
    problems, files = check(dist_dir)
    selftest = None
    if files is not None and not problems and not args.skip_selftest:
        selftest, st_problems = run_selftest(dist_dir)
        problems += st_problems
    if files is not None and not problems:
        write_manifest(dist_dir, [p for p in dist_dir.rglob("*") if p.is_file()])
    for line in problems:
        print("ERROR:", line)
    print("package OK" if not problems else f"{len(problems)} problem(s)")
    if selftest:
        print(f"selftest: {sum(c['ok'] for c in selftest['checks'])}/{len(selftest['checks'])} checks OK")
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())

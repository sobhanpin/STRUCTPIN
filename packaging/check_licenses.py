"""بررسی سازگاری مجوزها: MANIFEST.json با فایل‌ها، و THIRD_PARTY_LICENSES.md با نسخهٔ ریشه یکسان باشند.

خروجی: کد ۰ اگر همه چیز سازگار است؛ در غیر این صورت فهرست خطاها و کد ۱.
"""

import hashlib
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
LIC_DIR = ROOT / "src" / "structpin" / "assets" / "licenses"
REQUIRED = ("LGPL-3.0.txt", "NOTICE.txt", "THIRD_PARTY_LICENSES.md", "MANIFEST.json",
            "DejaVu-FONTS-LICENSE.txt", "reportlab-LICENSE.txt", "arabic-reshaper-LICENSE.txt",
            "python-bidi-COPYING.LESSER.txt", "pillow-LICENSE.txt")


def problems():
    out = []
    for name in REQUIRED:
        if not (LIC_DIR / name).is_file():
            out.append(f"فایل مجوز موجود نیست: {name}")
    manifest_path = LIC_DIR / "MANIFEST.json"
    if manifest_path.is_file():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        listed = set()
        for entry in manifest.get("entries", []):
            listed.add(entry["file"])
            path = LIC_DIR / entry["file"]
            if not path.is_file():
                out.append(f"فایلِ فهرست‌شده وجود ندارد: {entry['file']}")
                continue
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            if digest != entry["sha256"]:
                out.append(f"هش {entry['file']} با MANIFEST نمی‌خواند")
        for path in LIC_DIR.iterdir():
            if path.name not in listed and path.name != "MANIFEST.json":
                out.append(f"فایل بدون ثبت در MANIFEST: {path.name}")
    root_copy = ROOT / "THIRD_PARTY_LICENSES.md"
    bundled = LIC_DIR / "THIRD_PARTY_LICENSES.md"
    if root_copy.is_file() and bundled.is_file() and root_copy.read_bytes() != bundled.read_bytes():
        out.append("THIRD_PARTY_LICENSES.md بسته با نسخهٔ ریشه یکسان نیست؛ آن را همگام کنید")
    return out


def main():
    found = problems()
    for line in found:
        print("ERROR:", line)
    print("licenses OK" if not found else f"{len(found)} problem(s)")
    return 0 if not found else 1


if __name__ == "__main__":
    sys.exit(main())

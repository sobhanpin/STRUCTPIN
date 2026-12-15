"""ساخت مانیفست زمان ساخت هویت موتور از همان درخت منبعی که PyInstaller کامپایل می‌کند.

خروجی: packaging/generated/engine_manifest.json (پوشهٔ تولیدی؛ در مخزن commit نمی‌شود).
این مانیفست امضا نشده است و فقط شاهد هویت ساخت است؛ اصالت رمزنگاری‌شده نیست.
"""

import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from structpin.engine_identity import build_manifest  # noqa: E402

OUT = ROOT / "packaging" / "generated" / "engine_manifest.json"


def main():
    document = build_manifest(ROOT / "src" / "structpin")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(document, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
    print(f"engine manifest: {len(document['modules'])} modules -> {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

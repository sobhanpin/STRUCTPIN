"""Build-time manifest for the D-1 probe: canonical digests of the engine modules, from source.
Usage: python tools/d1_frozen_probe/make_manifest.py <repository root>"""
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from canonical_digest import canonical_code_digest as digest_of_module  # noqa: E402

root = pathlib.Path(sys.argv[1]).resolve()
SRC = root / "src"
out = {}
for pkg in ("fem", "model", "services", "codes", "design"):
    for f in sorted((SRC / "structpin" / pkg).rglob("*.py")):
        rel = f.relative_to(SRC).as_posix()
        name = rel[:-3].replace("/", ".")
        if name.endswith(".__init__"):
            name = name[:-9]
        code = compile(f.read_bytes(), rel, "exec")
        out[name] = {"file": rel, "sha256": digest_of_module(code, rel)}
(HERE / "manifest.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
print("manifest modules:", len(out))

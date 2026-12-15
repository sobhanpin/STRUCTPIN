"""Frozen-build probe (diagnostic, not an identity scheme): recompute canonical digests of the engine code
objects the frozen loader returns, and compare with the manifest that was made from source at build time."""
import importlib, json, os, sys

from canonical_digest import canonical_code_digest as digest_of_module  # noqa: E402

def main(out_path):
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    manifest = json.load(open(os.path.join(base, "manifest.json"), encoding="utf-8"))
    results, mismatched, errors, loader_types = [], [], [], set()
    for name, entry in sorted(manifest.items()):
        try:
            mod = importlib.import_module(name)
            loader = getattr(mod, "__loader__", None)
            loader_types.add(type(loader).__name__)
            code = loader.get_code(name)
            got = digest_of_module(code, entry["file"])
            ok = got == entry["sha256"]
            results.append((name, ok))
            if not ok:
                mismatched.append(name)
        except Exception as exc:
            errors.append(f"{name}: {type(exc).__name__}: {exc}")
    summary = {"frozen": bool(getattr(sys, "frozen", False)), "modules": len(manifest),
               "checked": len(results), "matched": sum(ok for _n, ok in results),
               "mismatched": mismatched, "errors": errors, "loader_types": sorted(loader_types)}
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=1)
    return 0 if not mismatched and not errors and summary["checked"] == summary["modules"] else 1

if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "probe_result.json"))

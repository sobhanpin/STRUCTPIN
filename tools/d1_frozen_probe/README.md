# D-1: frozen-build identity probe

Diagnostic experiment for the build-attested engine identity (see ENGINE_IDENTITY_D1_ANALYSIS.md).
It does not change provenance or engine identity.

1. `python tools/d1_frozen_probe/make_manifest.py .` writes `tools/d1_frozen_probe/manifest.json` from the source.
2. `pyinstaller --noconfirm tools/d1_frozen_probe/probe.spec` builds the probe (outputs under build/ and dist/; do not commit).
3. Run `dist/probe/probe result.json`. The result lists checked, matched and mismatched modules.

Canonicalisation: `co_filename` is replaced by a package-relative name in every nested code object before hashing.
Without it, the same source gives different digests in different directories.

Evidence (2026-12-13, Linux, Python 3.12.3, PyInstaller 6.10.0): 54/54 engine modules matched in the frozen bundle.
Negative control (copy at another path, one module changed): exactly that module mismatched, 53 matched.

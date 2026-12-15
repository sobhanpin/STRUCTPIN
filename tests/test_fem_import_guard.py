"""S0 dependency-direction guard: structpin.fem must not depend on codes or design.

Rule (CODE_SYSTEM_GAP_REGISTER.md, S0): no module under ``src/structpin/fem/`` may
import ``structpin.codes`` or ``structpin.design``, directly or transitively through
any other ``structpin`` module.

Method (static, no import of the package under test):
  * every ``.py`` file is parsed with ``ast``; comments and string literals never
    produce findings;
  * handled forms: ``import x.y``; ``from x.y import z``; ``from x import y`` (y may
    be a submodule); relative imports ``from ..x import y`` resolved against the
    importing module's package; imports nested in functions or ``try`` blocks;
    ``__import__("x")`` and ``importlib.import_module("x")`` with a string literal;
  * a name is prohibited only when it equals ``structpin.codes`` / ``structpin.design``
    or starts with that name followed by a dot (``structpin.codes_helper`` is not
    prohibited);
  * the walk starts at every module under ``structpin.fem`` and follows only
    ``structpin`` modules; ancestor packages (``structpin``, ``structpin.fem``) are
    included because importing a submodule executes them.

Limitations (see also CODE_SYSTEM_GAP_REGISTER.md, S0):
  * a dynamic import whose argument is not a string literal cannot be resolved; it is
    reported as a failure, never ignored;
  * ``exec``/``eval``, ``importlib.util.spec_from_file_location``, ``pkgutil`` and
    ``__getattr__``-based lazy loading are not analysed;
  * ``from structpin import codes`` is flagged even if ``codes`` were only a plain
    attribute of ``structpin``; this is deliberately conservative;
  * only modules under ``src/structpin`` are analysed; external packages are ignored.
"""

import ast
import tempfile
import textwrap
import unittest
from collections import deque
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
PKG = "structpin"
FEM = "structpin.fem"
PROHIBITED = ("structpin.codes", "structpin.design")


def _is_prohibited(name):
    return any(name == p or name.startswith(p + ".") for p in PROHIBITED)


def _module_name(src_root, path):
    parts = list(path.relative_to(src_root).with_suffix("").parts)
    if parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


def _module_files(src_root):
    return {_module_name(src_root, p): p for p in (Path(src_root) / PKG).rglob("*.py")}


def _resolve_relative(module_name, is_package, level, target):
    parts = module_name.split(".")
    pkg = parts if is_package else parts[:-1]
    drop = level - 1
    if drop >= len(pkg):
        return None
    pkg = pkg[: len(pkg) - drop] if drop else pkg
    base = ".".join(pkg)
    if target:
        return f"{base}.{target}" if base else target
    return base or None


def _collect_imports(path, module_name, source):
    """Return (edges, unresolved).

    edges: list of (lineno, statement_text, target_name) for every import found;
    unresolved: list of (lineno, statement_text) for dynamic imports that cannot be
    resolved statically.
    """
    tree = ast.parse(source, filename=str(path))
    is_package = path.name == "__init__.py"
    edges, unresolved = [], []
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom, ast.Call)):
            stmt = (ast.get_source_segment(source, node) or "").strip()
        if isinstance(node, ast.Import):
            for alias in node.names:
                edges.append((node.lineno, stmt, alias.name))
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base = _resolve_relative(module_name, is_package, node.level, node.module)
            else:
                base = node.module
            if not base:
                continue
            edges.append((node.lineno, stmt, base))
            for alias in node.names:
                if alias.name != "*":
                    edges.append((node.lineno, stmt, f"{base}.{alias.name}"))
        elif isinstance(node, ast.Call):
            func = node.func
            is_dynamic = (
                (isinstance(func, ast.Name) and func.id == "__import__")
                or (isinstance(func, ast.Attribute) and func.attr == "import_module")
            )
            if not is_dynamic:
                continue
            arg = node.args[0] if node.args else None
            if isinstance(arg, ast.Constant) and isinstance(arg.value, str) and not arg.value.startswith("."):
                edges.append((node.lineno, stmt, arg.value))
            else:
                unresolved.append((node.lineno, stmt))
    return edges, unresolved


def _longest_internal(name, module_files):
    parts = name.split(".")
    for k in range(len(parts), 0, -1):
        cand = ".".join(parts[:k])
        if cand in module_files:
            return cand
    return None


def _ancestors(name):
    parts = name.split(".")
    return [".".join(parts[:k]) for k in range(1, len(parts))]


def find_violations(src_root, start=FEM):
    """Return (violations, scanned_modules). Each violation is a dict with keys
    kind, file, line, statement, target, chain."""
    src_root = Path(src_root)
    files = _module_files(src_root)
    starts = sorted(m for m in files if m == start or m.startswith(start + "."))
    parent = {m: None for m in starts}
    queue = deque(starts)
    scanned = []
    violations = []

    def chain_of(mod):
        out = []
        cur = mod
        while cur is not None:
            out.append(cur)
            cur = parent[cur]
        return list(reversed(out))

    while queue:
        mod = queue.popleft()
        if mod in scanned:
            continue
        scanned.append(mod)
        path = files[mod]
        source = path.read_text(encoding="utf-8")
        edges, unresolved = _collect_imports(path, mod, source)
        rel = path.relative_to(src_root).as_posix()
        for lineno, stmt, target in edges:
            if _is_prohibited(target):
                violations.append({"kind": "forbidden", "file": rel, "line": lineno,
                                   "statement": stmt, "target": target,
                                   "chain": chain_of(mod)})
                continue
            resolved = _longest_internal(target, files)
            if resolved is None:
                continue
            if resolved not in parent:
                parent[resolved] = mod
                queue.append(resolved)
        for lineno, stmt in unresolved:
            violations.append({"kind": "unresolved_dynamic", "file": rel, "line": lineno,
                               "statement": stmt, "target": None, "chain": chain_of(mod)})
        for anc in _ancestors(mod):
            if anc in files and anc not in parent:
                parent[anc] = mod
                queue.append(anc)
    unique, seen_keys = [], set()
    for v in violations:
        key = (v["kind"], v["file"], v["line"], v["statement"])
        if key not in seen_keys:
            seen_keys.add(key)
            unique.append(v)
    return unique, scanned


def format_violations(violations):
    lines = []
    for v in violations:
        chain = " -> ".join(v["chain"])
        if v["kind"] == "forbidden":
            lines.append(f"{v['file']}:{v['line']}: {v['statement']}  "
                         f"[imports {v['target']}]  chain: {chain}")
        else:
            lines.append(f"{v['file']}:{v['line']}: {v['statement']}  "
                         f"[non-literal dynamic import; cannot verify]  chain: {chain}")
    return "\n".join(lines)


class FemDependencyDirectionTest(unittest.TestCase):
    """Runs the guard on the real source tree."""

    def test_fem_does_not_depend_on_codes_or_design(self):
        violations, scanned = find_violations(SRC)
        self.assertGreater(len(scanned), 0, "no structpin.fem modules were found")
        self.assertEqual(violations, [], "forbidden dependency:\n" + format_violations(violations))

    def test_fem_package_is_fully_scanned(self):
        files = _module_files(SRC)
        fem_files = sorted(m for m in files if m == FEM or m.startswith(FEM + "."))
        _, scanned = find_violations(SRC)
        for mod in fem_files:
            self.assertIn(mod, scanned, f"{mod} was not reached by the scan")

    def test_parser_sees_known_internal_edges(self):
        """Guards against a parser that silently sees nothing."""
        files = _module_files(SRC)
        edges, _ = _collect_imports(files[FEM + ".frame3d_time_history"],
                                    FEM + ".frame3d_time_history",
                                    files[FEM + ".frame3d_time_history"].read_text(encoding="utf-8"))
        targets = {t for _, _, t in edges}
        self.assertIn(FEM + ".frame3d_modal", targets)
        self.assertIn(FEM + ".linalg", targets)


class DetectorSelfTest(unittest.TestCase):
    """Synthetic trees prove the detector catches every form and ignores false positives.

    These trees are temporary; production files are never written.
    """

    def _tree(self, files):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        src = Path(tmp.name) / "src"
        for rel, text in files.items():
            p = src / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(textwrap.dedent(text), encoding="utf-8")
            pkg_dir = p.parent
            while pkg_dir != src:
                init = pkg_dir / "__init__.py"
                if not init.exists():
                    init.write_text("", encoding="utf-8")
                pkg_dir = pkg_dir.parent
        return src

    def _assert_forbidden(self, violations, file_rel, target=None):
        hits = [v for v in violations if v["file"] == file_rel and v["kind"] == "forbidden"
                and (target is None or v["target"] == target)]
        self.assertTrue(hits, f"expected forbidden import in {file_rel}; got: {violations}")
        return hits[0]

    # ---- forms that must be detected ----

    def test_detects_absolute_import(self):
        src = self._tree({"structpin/fem/a.py": "import structpin.codes.records\n"})
        v, _ = find_violations(src)
        self._assert_forbidden(v, "structpin/fem/a.py", "structpin.codes.records")

    def test_detects_from_import_of_package_content(self):
        src = self._tree({"structpin/fem/a.py": "from structpin.design.steel import sections\n"})
        v, _ = find_violations(src)
        self._assert_forbidden(v, "structpin/fem/a.py")

    def test_detects_from_package_import_submodule(self):
        src = self._tree({"structpin/fem/a.py": "from structpin import codes\n"})
        v, _ = find_violations(src)
        self._assert_forbidden(v, "structpin/fem/a.py", "structpin.codes")

    def test_detects_relative_import(self):
        src = self._tree({"structpin/fem/a.py": "from ..codes import records\n"})
        v, _ = find_violations(src)
        self._assert_forbidden(v, "structpin/fem/a.py")

    def test_detects_relative_import_of_package(self):
        src = self._tree({"structpin/fem/a.py": "from .. import design\n"})
        v, _ = find_violations(src)
        self._assert_forbidden(v, "structpin/fem/a.py", "structpin.design")

    def test_detects_lazy_import_inside_function(self):
        src = self._tree({"structpin/fem/a.py": """
            def f():
                from structpin.design import steel
                return steel
            """})
        v, _ = find_violations(src)
        self._assert_forbidden(v, "structpin/fem/a.py")

    def test_detects_import_inside_try_block(self):
        src = self._tree({"structpin/fem/a.py": """
            try:
                import structpin.codes
            except ImportError:
                pass
            """})
        v, _ = find_violations(src)
        self._assert_forbidden(v, "structpin/fem/a.py")

    def test_detects_literal_dynamic_import(self):
        src = self._tree({"structpin/fem/a.py": 'import importlib\nimportlib.import_module("structpin.codes")\n'})
        v, _ = find_violations(src)
        self._assert_forbidden(v, "structpin/fem/a.py", "structpin.codes")

    def test_non_literal_dynamic_import_is_reported_not_ignored(self):
        src = self._tree({"structpin/fem/a.py": 'import importlib\nname = "x"\nimportlib.import_module(name)\n'})
        v, _ = find_violations(src)
        hits = [x for x in v if x["kind"] == "unresolved_dynamic" and x["file"] == "structpin/fem/a.py"]
        self.assertTrue(hits, v)

    def test_detects_indirect_dependency_through_other_module(self):
        src = self._tree({
            "structpin/fem/a.py": "from structpin.model import m\n",
            "structpin/model/m.py": "import structpin.codes.records\n",
        })
        v, scanned = find_violations(src)
        self.assertIn("structpin.model.m", scanned)
        hit = self._assert_forbidden(v, "structpin/model/m.py", "structpin.codes.records")
        self.assertEqual(hit["chain"], ["structpin.fem.a", "structpin.model.m"])

    def test_detects_forbidden_import_in_fem_package_init(self):
        src = self._tree({"structpin/fem/__init__.py": "import structpin.design\n"})
        v, _ = find_violations(src)
        self._assert_forbidden(v, "structpin/fem/__init__.py", "structpin.design")

    def test_detects_forbidden_import_in_ancestor_package_init(self):
        """structpin/__init__.py runs whenever any structpin module is imported."""
        src = self._tree({
            "structpin/__init__.py": "import structpin.codes\n",
            "structpin/fem/a.py": "x = 1\n",
        })
        v, _ = find_violations(src)
        self._assert_forbidden(v, "structpin/__init__.py", "structpin.codes")

    # ---- false positives that must NOT be reported ----

    def test_comment_mentioning_codes_is_ignored(self):
        src = self._tree({"structpin/fem/a.py": "# from structpin.codes import records\nx = 1\n"})
        v, _ = find_violations(src)
        self.assertEqual(v, [])

    def test_string_and_docstring_mentioning_codes_is_ignored(self):
        src = self._tree({"structpin/fem/a.py": '"""See structpin.codes and structpin.design."""\nS = "from structpin.codes import x"\n'})
        v, _ = find_violations(src)
        self.assertEqual(v, [])

    def test_similar_names_are_not_prohibited(self):
        src = self._tree({
            "structpin/fem/a.py": "import codes_helper\nfrom structpin.codes_extra import x\nfrom structpin.designer import y\n",
            "structpin/codes_extra.py": "",
            "structpin/designer.py": "",
        })
        v, _ = find_violations(src)
        self.assertEqual([x for x in v if x["kind"] == "forbidden"], [])

    def test_allowed_internal_import_is_not_reported(self):
        src = self._tree({
            "structpin/fem/a.py": "from structpin.model.m import thing\nfrom structpin.fem import b\n",
            "structpin/fem/b.py": "",
            "structpin/model/m.py": "thing = 1\n",
        })
        v, _ = find_violations(src)
        self.assertEqual(v, [])

    def test_codes_importing_codes_outside_fem_is_out_of_scope(self):
        """The guard protects fem only; services and ui may use codes."""
        src = self._tree({
            "structpin/fem/a.py": "x = 1\n",
            "structpin/services/s.py": "import structpin.codes.records\n",
        })
        v, scanned = find_violations(src)
        self.assertNotIn("structpin.services.s", scanned)
        self.assertEqual(v, [])

    def test_violation_message_names_file_line_and_statement(self):
        src = self._tree({"structpin/fem/a.py": "x = 1\nfrom structpin.codes import records\n"})
        v, _ = find_violations(src)
        text = format_violations(v)
        self.assertIn("structpin/fem/a.py:2", text)
        self.assertIn("from structpin.codes import records", text)


if __name__ == "__main__":
    unittest.main()

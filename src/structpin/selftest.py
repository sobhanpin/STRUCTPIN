"""خودآزمایی برنامه (``--selftest``): همان جریان‌های کاربر را در نسخهٔ اجرایی (منبع یا بسته) اجرا می‌کند.

بررسی‌ها: مدل و تحلیل، ذخیره و بازخوانی JSON، صادرات و واردسازی CSV، رندر PDF فارسی، و ساخت پنجرهٔ رابط.
نتیجه در فایل گزارش JSON نوشته می‌شود (مسیر با ``--selftest-report``) و کد خروج ۰ یعنی همهٔ بررسی‌ها موفق.
این حالت بدون کنسول کار می‌کند؛ خروجی روی stdout فقط وقتی نوشته می‌شود که stdout وجود داشته باشد.
"""

import json
import os
import sys
import tempfile
import traceback

from structpin.resources import bundled_fonts_dir, resource_path


def _cantilever():
    from structpin.services.space_project import SpaceProject
    p = SpaceProject("selftest")
    p.add_material("MAT", E=200e9, nu=0.3)
    p.add_section("SEC", A=0.01, Iy=1e-4, Iz=1e-4, J=2e-4)
    p.add_node("A", 0, 0, 0)
    p.add_node("B", 3, 0, 0)
    p.add_member("M1", "A", "B", material="MAT", section="SEC")
    p.set_restraint("A", ux=True, uy=True, uz=True, rx=True, ry=True, rz=True)
    p.add_load_case("LC")
    p.add_nodal_load("LC", "B", fz=-1000.0)
    return p


def _check(results, name, fn, progress=None):
    if progress is not None:
        progress(results, active=name)
    try:
        detail = fn()
        results.append({"check": name, "ok": True, "detail": "" if detail is None else str(detail)})
    except Exception as exc:  # گزارش دقیق؛ هیچ شکستی پنهان نمی‌شود
        results.append({"check": name, "ok": False, "detail": f"{type(exc).__name__}: {exc}",
                        "trace": traceback.format_exc(limit=4)})
    finally:
        if progress is not None:
            progress(results, active=None)


def run_selftest(workdir=None, *, with_gui=True, progress_path=None):
    from structpin.services import model_exchange as mx
    from structpin.services.space_project import load_space_project, save_space_project

    workdir = workdir or tempfile.mkdtemp(prefix="structpin-selftest-")
    os.makedirs(workdir, exist_ok=True)
    results = []
    state = {}

    def analysis():
        p = _cantilever()
        status = p.analyze()
        if status != {"LC": "verified"}:
            raise RuntimeError(f"وضعیت تحلیل {status}")
        state["project"] = p
        return f"tip uz = {p.verified_result('LC')['displacements']['B'][2]:.6e} m"

    def json_round_trip():
        p = state["project"]
        path = os.path.join(workdir, "model.spj.json")
        save_space_project(p, path)
        q = load_space_project(path)
        if q.digest() != p.digest():
            raise RuntimeError("دیجست پس از بازخوانی تغییر کرد")
        if q.result_status("LC") != "verified":
            raise RuntimeError("نتیجهٔ معتبر پس از بازخوانی حفظ نشد")
        return "digest and verified result preserved"

    def csv_round_trip():
        p = state["project"]
        d = os.path.join(workdir, "csv")
        mx.export_csv(p, d)
        q = mx.import_csv(d)
        if q.digest() != p.digest():
            raise RuntimeError("دیجست پس از واردسازی CSV تغییر کرد")
        return "14 tables, digest preserved"

    def pdf_persian():
        from structpin.reporting.pdf_report import render_pdf
        from structpin.services.engineering_report import build_report
        path = os.path.join(workdir, "report.pdf")
        render_pdf(build_report(state["project"]), path)
        with open(path, "rb") as fh:
            if fh.read(5) != b"%PDF-":
                raise RuntimeError("فایل PDF معتبر نیست")
        size = os.path.getsize(path)
        if size < 2000:
            raise RuntimeError(f"PDF بسیار کوچک است ({size} بایت)")
        return f"{size} bytes"

    def fonts_bundled():
        needed = ["DejaVuSans.ttf", "DejaVuSans-Bold.ttf"]
        missing = [n for n in needed if not (bundled_fonts_dir() / n).is_file()]
        if missing:
            raise RuntimeError(f"فونت همراه بسته نیست: {missing}")
        return str(bundled_fonts_dir())

    def licenses_bundled():
        missing = [n for n in ("LGPL-3.0.txt", "THIRD_PARTY_LICENSES.md", "NOTICE.txt")
                   if not resource_path("assets", "licenses", n).is_file()]
        if missing:
            raise RuntimeError(f"متن مجوز همراه بسته نیست: {missing}")
        return "LGPL-3.0 and notices present"

    def engine_identity():
        from structpin.engine_identity import BUILD_ATTESTED, SOURCE_TREE, current_engine
        expected = BUILD_ATTESTED if getattr(sys, "frozen", False) else SOURCE_TREE
        identity = current_engine()
        if identity.source != expected:
            raise RuntimeError(f"نوع هویت {identity.source!r} با انتظار {expected!r} یکی نیست")
        return f"{identity.source} {identity.source_sha256[:16]}"

    def gui_window():
        if not with_gui:
            return "skipped (--no-gui)"
        from PySide6.QtWidgets import QApplication
        from structpin.gui.main_window import MainWindow
        app = QApplication.instance() or QApplication([sys.argv[0]])
        window = MainWindow()
        window.show()
        app.processEvents()
        title = window.windowTitle()
        window.close()
        if not title.startswith("STRUCTPIN"):
            raise RuntimeError(f"عنوان پنجره {title!r}")
        return title

    def write_progress(checks, *, active=None):
        if progress_path:
            snapshot = {
                "frozen": bool(getattr(sys, "frozen", False)),
                "python": sys.version.split()[0],
                "platform": sys.platform,
                "all_ok": False,
                "active_check": active,
                "checks": list(checks),
            }
            path = os.fspath(progress_path)
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
            with open(path, "w", encoding="utf-8", ) as fh:
                json.dump(snapshot, fh, ensure_ascii=False, indent=2)

    _check(results, "analysis", analysis, write_progress)
    _check(results, "json_round_trip", json_round_trip, write_progress)
    _check(results, "csv_round_trip", csv_round_trip, write_progress)
    _check(results, "pdf_persian", pdf_persian, write_progress)
    _check(results, "fonts_bundled", fonts_bundled, write_progress)
    _check(results, "licenses_bundled", licenses_bundled, write_progress)
    _check(results, "engine_identity", engine_identity, write_progress)
    _check(results, "gui_window", gui_window, write_progress)
    report = {
        "frozen": bool(getattr(sys, "frozen", False)),
        "python": sys.version.split()[0],
        "platform": sys.platform,
        "all_ok": all(r["ok"] for r in results),
        "checks": results,
    }
    return report


def main(argv):
    report_path = None
    if "--selftest-report" in argv:
        idx = argv.index("--selftest-report")
        report_path = argv[idx + 1] if idx + 1 < len(argv) else None
    progress_path = None
    if "--selftest-progress" in argv:
        idx = argv.index("--selftest-progress")
        progress_path = argv[idx + 1] if idx + 1 < len(argv) else None
    report = run_selftest(with_gui="--no-gui" not in argv, progress_path=progress_path)
    # Keep the machine-readable report fully Unicode in UTF-8, but emit an
    # ASCII-only console representation. Frozen Windows executables may inherit
    # a cp1252 console even when PYTHONUTF8 is set by the parent process.
    report_text = json.dumps(report, ensure_ascii=False, indent=2)
    console_text = json.dumps(report, ensure_ascii=True, indent=2)
    if report_path:
        with open(report_path, "w", encoding="utf-8", ) as fh:
            fh.write(report_text)
    if sys.stdout is not None:
        try:
            print(console_text)
        except (UnicodeEncodeError, OSError):
            # The report file is authoritative; a detached/no-console process
            # must not fail merely because stdout is unavailable.
            pass
    return 0 if report["all_ok"] else 1

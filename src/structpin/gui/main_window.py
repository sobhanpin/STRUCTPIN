"""پنجرهٔ اصلی STRUCTPIN (PySide6). پوستهٔ رابط: هر کنش کاربر به یک متد سرویس ختم می‌شود.

قواعد:
- هیچ محاسبهٔ مهندسی اینجا نیست. تحلیل فقط از SpaceProject.analyze فراخوانی می‌شود.
- خطای سرویس یا ورودی نادرست به‌صورت پیام قابل فهم نمایش داده می‌شود و مدل تغییر نمی‌کند.
- نتیجهٔ قدیمی (stale) یا ناموفق (failed) در نمایش به‌عنوان معتبر نشان داده نمی‌شود؛ وضعیت همیشه نمایش داده می‌شود.
"""

import os

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QDockWidget, QFileDialog, QLabel, QListWidget, QListWidgetItem, QMainWindow, QMessageBox,
    QPushButton, QScrollArea, QTabWidget, QVBoxLayout, QWidget,
)

from structpin.gui import scene
from structpin.gui.panels import (
    CombinationPanel, ConcretePanel, LoadPanel, ModelPanel, PropertyPanel, ResultsPanel,
    SteelConnectionPanel, SteelPanel, parse_factors,
    status_text,
)
from structpin.gui.viewport import MODE_ADD_MEMBER, MODE_ADD_NODE, MODE_SELECT, Viewport
from structpin.services.edit_history import EditHistory
from structpin.services.member_diagrams import governing, plane_series
from structpin.design.steel.connection_geometry import build_connection_geometry, make_hole, make_source
from structpin.services.concrete_section_analysis import (
    analyze_concrete_section, concrete_section_report_text,
)
from structpin.services.steel_connection_analysis import (
    analyze_steel_connection, steel_connection_report_text,
)
from structpin.services.steel_design import design_member, steel_member_report_text
from structpin.units import REGISTRY
from structpin.reporting.concrete_section_pdf import render_concrete_section_pdf
from structpin.reporting.steel_member_pdf import render_steel_member_pdf
from structpin.reporting.steel_connection_pdf import render_steel_connection_pdf
from structpin.services.member_envelope import member_envelope
from structpin.services.space_project import (
    AnalysisRefused, SpaceProject, SpaceProjectError, load_space_project, report_text, save_space_project,
)

PROJECT_FILTER = "پروژهٔ سه‌بعدی STRUCTPIN (*.spj.json);;همه فایل‌ها (*)"
REPORT_FILTER = "گزارش PDF (*.pdf);;گزارش Markdown (*.md)"


def governing_text(plane):
    from structpin.services.member_diagrams import PLANE_INFO
    return PLANE_INFO[plane]["label"]


def _scrolled(widget):
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setWidget(widget)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
    return area


class MainWindow(QMainWindow):
    def __init__(self, project=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("STRUCTPIN")
        self.resize(1360, 860)
        self.project = project or SpaceProject("Untitled")
        self.path = None
        self.dirty = False
        self.history = EditHistory()
        self.history.reset(self.project.to_dict())
        self._pending_member_node = None
        self._node_counter = 0
        self._member_counter = 0

        self.viewport = Viewport(self)
        self.setCentralWidget(self.viewport)

        self.model_panel = ModelPanel()
        self.property_panel = PropertyPanel()
        self.load_panel = LoadPanel()
        self.combo_panel = CombinationPanel()
        self.results_panel = ResultsPanel()
        self.steel_panel = SteelPanel()
        self.concrete_panel = ConcretePanel()
        self.steel_connection_panel = SteelConnectionPanel()
        tabs = QTabWidget()
        # هر پنل داخل ScrollArea است تا محتوای پهن (ردیف‌های عددی) حداقل عرض پنجره را تعیین نکند.
        tabs.addTab(_scrolled(self.property_panel), "گره / عضو")
        tabs.addTab(_scrolled(self.model_panel), "مدل و مصالح")
        tabs.addTab(_scrolled(self.load_panel), "بارگذاری")
        tabs.addTab(_scrolled(self.combo_panel), "ترکیب")
        tabs.addTab(_scrolled(self.results_panel), "نتایج")
        tabs.addTab(_scrolled(self.steel_panel), "فولاد")
        tabs.addTab(_scrolled(self.concrete_panel), "بتن")
        tabs.addTab(_scrolled(self.steel_connection_panel), "اتصالات فولادی")
        right = QDockWidget("ویرایش", self)
        right.setWidget(tabs)
        right.setAllowedAreas(Qt.RightDockWidgetArea | Qt.LeftDockWidgetArea)
        self.addDockWidget(Qt.RightDockWidgetArea, right)
        self._right_dock = right

        left_widget = QWidget()
        lv = QVBoxLayout(left_widget)
        self.summary_label = QLabel("")
        self.summary_label.setWordWrap(True)
        lv.addWidget(self.summary_label)
        self.issue_list = QListWidget()
        lv.addWidget(QLabel("خطاها و هشدارهای اعتبارسنجی:"))
        lv.addWidget(self.issue_list, 1)
        btn_validate = QPushButton("اعتبارسنجی")
        btn_validate.clicked.connect(self.validate_model)
        btn_analyze = QPushButton("تحلیل مدل")
        btn_analyze.clicked.connect(self.analyze)
        btn_report = QPushButton("ذخیرهٔ گزارش")
        btn_report.clicked.connect(self.save_report)
        lv.addWidget(btn_validate)
        lv.addWidget(btn_analyze)
        lv.addWidget(btn_report)
        left = QDockWidget("مدل", self)
        left.setWidget(left_widget)
        self.addDockWidget(Qt.LeftDockWidgetArea, left)
        self._left_dock = left

        right.setMinimumWidth(380)
        left.setMinimumWidth(200)
        self.resizeDocks([right], [420], Qt.Horizontal)
        self.resizeDocks([left], [210], Qt.Horizontal)
        self._build_menu_and_toolbar()
        self.statusBar().showMessage("آماده")
        self._connect_signals()
        self.refresh_all()

    # ---------- ساخت رابط ----------

    def _build_menu_and_toolbar(self):
        file_menu = self.menuBar().addMenu("پرونده")
        for text, slot, shortcut in (
            ("جدید", self.new_project, "Ctrl+N"),
            ("باز کردن...", self.open_project, "Ctrl+O"),
            ("ذخیره", self.save_project, "Ctrl+S"),
            ("ذخیرهٔ به‌عنوان...", self.save_project_as, "Ctrl+Shift+S"),
        ):
            act = QAction(text, self)
            act.setShortcut(shortcut)
            act.triggered.connect(slot)
            file_menu.addAction(act)
        exchange_menu = self.menuBar().addMenu("تبادل مدل")
        for text, slot in (
            ("وارد کردن JSON کامل…", self.import_json_dialog),
            ("وارد کردن پوشهٔ CSV…", self.import_csv_dialog),
            ("صادر کردن JSON کامل…", self.export_json_dialog),
            ("صادر کردن پوشهٔ CSV…", self.export_csv_dialog),
            ("گزارش مهندسی PDF…", self.export_pdf_report),
        ):
            act = QAction(text, self)
            act.triggered.connect(slot)
            exchange_menu.addAction(act)
        analysis_menu = self.menuBar().addMenu("تحلیل")
        for text, slot in (("اعتبارسنجی", self.validate_model), ("تحلیل", self.analyze),
                           ("ذخیرهٔ گزارش...", self.save_report)):
            act = QAction(text, self)
            act.triggered.connect(slot)
            analysis_menu.addAction(act)

        edit_menu = self.menuBar().addMenu("ویرایش")
        self.undo_action = QAction("واگرد", self)
        self.undo_action.setShortcut("Ctrl+Z")
        self.undo_action.triggered.connect(self.undo_edit)
        edit_menu.addAction(self.undo_action)
        self.redo_action = QAction("بازگرد", self)
        self.redo_action.setShortcuts(["Ctrl+Y", "Ctrl+Shift+Z"])
        self.redo_action.triggered.connect(self.redo_edit)
        edit_menu.addAction(self.redo_action)
        tb = self.addToolBar("ابزار")
        tb.setObjectName("main_toolbar")
        self.mode_actions = {}
        for text, mode in (("انتخاب", MODE_SELECT), ("افزودن گره", MODE_ADD_NODE), ("افزودن عضو", MODE_ADD_MEMBER)):
            act = QAction(text, self)
            act.setCheckable(True)
            act.triggered.connect(lambda _checked=False, m=mode: self.set_mode(m))
            tb.addAction(act)
            self.mode_actions[mode] = act
        self.mode_actions[MODE_SELECT].setChecked(True)
        tb.addSeparator()
        fit = QAction("نمای کامل", self)
        fit.triggered.connect(self.viewport.fit_view)
        tb.addAction(fit)
        delete = QAction("حذف انتخاب", self)
        delete.setShortcut("Delete")
        delete.triggered.connect(self.delete_selection)
        tb.addAction(delete)

    def _connect_signals(self):
        vp = self.viewport
        vp.selectionChanged.connect(self._on_selection)
        vp.nodeCreateRequested.connect(self.add_node_at)
        vp.memberNodeChosen.connect(self._on_member_node)
        pp = self.property_panel
        pp.applyNode.connect(self.apply_node)
        pp.applyRestraint.connect(self.apply_restraint)
        pp.applyMember.connect(self.apply_member)
        pp.deleteRequested.connect(self._delete_entity)
        mp = self.model_panel
        mp.addMaterial.connect(self.add_material)
        mp.addSection.connect(self.add_section)
        mp.addGridX.connect(lambda n, v: self._act(lambda: self.project.add_grid("x", n, v)))
        mp.addGridY.connect(lambda n, v: self._act(lambda: self.project.add_grid("y", n, v)))
        mp.addLevel.connect(lambda n, v: self._act(lambda: self.project.add_level(n, v)))
        lp = self.load_panel
        lp.addCase.connect(lambda n: self._act(lambda: self.project.add_load_case(n)))
        lp.addNodal.connect(self._add_nodal)
        lp.addUdl.connect(lambda c, m, qx, qy, qz: self._act(
            lambda: self.project.add_member_udl(c, m, qx=qx, qy=qy, qz=qz)))
        lp.addPoint.connect(lambda c, m, a, px, py, pz: self._act(
            lambda: self.project.add_member_point(c, m, a, px=px, py=py, pz=pz)))
        lp.caseChanged.connect(lambda _n: self._refresh_scene())
        self.combo_panel.addCombination.connect(self._add_combination)
        rp = self.results_panel
        rp.selectionChanged.connect(lambda *_: self._refresh_scene())
        rp.diagramChanged.connect(self._refresh_diagrams)
        rp.memberRequested.connect(lambda m: self.viewport.select(None, m))
        rp.nodeRequested.connect(lambda n: self.viewport.select(n, None))
        rp.envelopeMemberChanged.connect(lambda _m: self._refresh_envelope())
        sp = self.steel_panel
        sp.saveRecord.connect(self._save_steel)
        sp.removeRecord.connect(self._remove_steel)
        sp.exportReport.connect(self._export_steel_member_report)
        sp.memberChanged.connect(lambda _m: self._refresh_steel())
        cp = self.concrete_panel
        cp.saveSection.connect(self._save_concrete_section)
        cp.removeSection.connect(self._remove_concrete_section)
        cp.analyzeSection.connect(self._analyze_concrete_section)
        cp.exportReport.connect(self._export_concrete_section_report)
        cp.sectionChanged.connect(lambda _name: self._refresh_concrete_panel())
        kp = self.steel_connection_panel
        kp.saveConnection.connect(self._save_steel_connection)
        kp.removeConnection.connect(self._remove_steel_connection)
        kp.analyzeConnection.connect(self._analyze_steel_connection)
        kp.exportReport.connect(self._export_steel_connection_report)
        kp.connectionChanged.connect(lambda _name: self._refresh_steel_connection_panel())

    # ---------- کمک‌ها ----------

    def _act(self, fn):
        """اجرای یک کنش مدل. خطا = پیام و بدون تغییر مدل (در صورت شکست قبل از تغییر)."""
        try:
            fn()
        except (SpaceProjectError, ValueError) as exc:
            QMessageBox.warning(self, "ورودی نادرست", str(exc))
            return False
        self._changed()
        return True

    def _changed(self):
        self.dirty = True
        self.history.record(self.project.to_dict())
        self.refresh_all()

    def _reset_history(self):
        self.history.reset(self.project.to_dict())
        self.viewport.select(None, None)
        self._update_history_actions()

    def undo_edit(self):
        """واگرد آخرین تغییر تعریف مدل. نتایج هم با همان وضعیت بازمی‌گردند."""
        if not self.history.can_undo:
            self.statusBar().showMessage("گامی برای واگرد وجود ندارد")
            return
        state = self.history.undo()
        self.project = SpaceProject.from_dict(state)
        self.dirty = True
        self.viewport.select(None, None)
        self.refresh_all()

    def redo_edit(self):
        if not self.history.can_redo:
            self.statusBar().showMessage("گامی برای بازگرد وجود ندارد")
            return
        state = self.history.redo()
        self.project = SpaceProject.from_dict(state)
        self.dirty = True
        self.viewport.select(None, None)
        self.refresh_all()

    def _update_history_actions(self):
        if not hasattr(self, "undo_action"):
            return
        self.undo_action.setEnabled(self.history.can_undo)
        self.redo_action.setEnabled(self.history.can_redo)

    def _next_id(self, prefix, existing, counter_attr):
        n = getattr(self, counter_attr)
        while True:
            n += 1
            candidate = f"{prefix}{n}"
            if candidate not in existing:
                setattr(self, counter_attr, n)
                return candidate

    def _stale_names(self):
        return [n for n in self.project.targets() if self.project.result_status(n) == "stale"]

    # ---------- بازآوری نمایش ----------

    def refresh_all(self):
        self._refresh_panels()
        self._refresh_scene()
        self._refresh_summary()
        self._update_history_actions()
        title = os.path.basename(self.path) if self.path else "بدون نام"
        self.setWindowTitle(f"STRUCTPIN — {title}{' *' if self.dirty else ''}")

    def _refresh_panels(self):
        p = self.project
        sel_node = self.viewport.selected_node
        sel_member = self.viewport.selected_member
        self.model_panel.load(p)
        self.property_panel.load(p, sel_node, sel_member) if (sel_node or sel_member) else \
            self.property_panel.show_none()
        self.load_panel.load(p, sel_node)
        self.combo_panel.load(p)
        self.results_panel.load(p, self.results_panel.target.currentData())
        self._refresh_envelope()
        self._refresh_steel()
        self._refresh_concrete_panel()
        self._refresh_steel_connection_panel()

    def _refresh_scene(self):
        p = self.project
        selected = self.results_panel.target.currentData()
        deformed_for = None
        scale = self.results_panel.scale.value()
        stale = self._stale_names()
        if self.results_panel.show_deformed.isChecked() and selected:
            if p.result_status(selected) == "verified":
                deformed_for = selected
            else:
                self.results_panel.show_deformed.blockSignals(True)
                self.results_panel.show_deformed.setChecked(False)
                self.results_panel.show_deformed.blockSignals(False)
        try:
            data = scene.scene_data(p, case=self.load_panel.current_case(),
                                    deformed_for=deformed_for, scale=scale)
        except SpaceProjectError:
            data = None
        if data is not None:
            self.viewport.set_project(p, data)
        else:
            self.viewport.clear_scene()
        if stale:
            self.statusBar().showMessage("نتیجه‌های قدیمی (stale): " + "، ".join(stale) +
                                         " — تحلیل را دوباره اجرا کنید.")
        self.viewport.set_add_plane(self._current_level_z())
        self._refresh_diagrams()

    ENVELOPE_LABELS = (
        ("N_max", "N (کشش بیشینه)", "N"),
        ("N_min", "N (فشار بیشینه؛ مقدار جبری)", "N"),
        ("Vy_max_abs", "|V| صفحهٔ xy (Vy)", "N"),
        ("Vz_max_abs", "|V| صفحهٔ xz (Vz)", "N"),
        ("M_xy_max_abs", "|M| صفحهٔ xy", "N·m"),
        ("M_xz_max_abs", "|M| صفحهٔ xz", "N·m"),
    )

    def _refresh_envelope(self):
        """پوشش نیاز: فقط وقتی همهٔ نتیجه‌ها verified باشند مقدار نشان داده می‌شود. در غیر این صورت دلیل رد."""
        rp = self.results_panel
        members = list(self.project.members)
        remembered = rp.env_member.currentData()
        mid = remembered if remembered in members else (
            self.viewport.selected_member if self.viewport.selected_member in members else
            (members[0] if members else None))
        if mid is None:
            rp.set_envelope([], None, "مدل عضو ندارد؛ پوشش نیاز ساخته نمی‌شود.", [])
            return
        env = member_envelope(self.project, mid)
        if not env.complete:
            pairs = "، ".join(f"{n} ({status_text(s)})" for n, s in env.not_verified) or "نتیجه‌ای تحلیل نشده"
            rp.set_envelope(members, mid, f"پوشش نیاز ساخته نشد؛ نتیجه‌های غیرمعتبر: {pairs}.", [])
            return
        rows = []
        for key, label, unit in self.ENVELOPE_LABELS:
            e = env.values.get(key)
            if e is None:
                rows.append((label, "—", unit, "—", "—", "—"))
                continue
            rows.append((label, f"{e['value']:.6g}", unit, e["case"], f"{e['x']:.4g}", e["side"]))
        rp.set_envelope(members, mid,
                        f"پوشش نیاز {mid} از همهٔ نتیجه‌های verified ({len(self.project.targets())} مورد). "
                        "علامت N: کشش مثبت؛ مقادیر |V| و |M| قدر مطلق‌اند. ظرفیت‌ها در تب «فولاد».",
                        rows)

    def _steel_member(self):
        """عضو فعال تب فولاد. شناسهٔ حذف‌شده هرگز برنمی‌گردد (ممکن است در فهرست قدیمی مانده باشد)."""
        members = self.project.members
        remembered = self.steel_panel.current_member()
        if remembered in members:
            return remembered
        if self.viewport.selected_member in members:
            return self.viewport.selected_member
        return next(iter(members), None)

    def _refresh_steel(self):
        mid = self._steel_member()
        if mid is None:
            self.steel_panel.load(self.project, None)
            return
        length = self.project.member_length(mid)
        self.steel_panel.load(self.project, mid, member_length=length)
        report = design_member(self.project, mid)
        issues = [i for i in self.project.steel_member_issues() if i.obj == mid]
        text = "رکورد ذخیره شده است" if mid in self.project.steel_members else "رکوردی ذخیره نشده است"
        if issues:
            text += "؛ " + "؛ ".join(i.message for i in issues)
        self.steel_panel.show_report(report, text)

    def _save_steel(self, mid, data):
        self._act(lambda: self.project.set_steel_member(mid, **data))

    def _remove_steel(self, mid):
        self._act(lambda: self.project.remove_steel_member(mid))

    def _export_steel_member_report(self, payload):
        report, issues_text = payload
        default_name = f"{report.member}-steel-member.pdf"
        path, selected_filter = QFileDialog.getSaveFileName(
            self, "ذخیرهٔ گزارش عضو فولادی", default_name, REPORT_FILTER,
        )
        if not path:
            return
        try:
            if selected_filter.startswith("گزارش PDF") or path.lower().endswith(".pdf"):
                if not path.lower().endswith(".pdf"):
                    path += ".pdf"
                render_steel_member_pdf(report, path, issues_text)
            else:
                if not path.lower().endswith(".md"):
                    path += ".md"
                content = steel_member_report_text(report, issues_text)
                with open(path, "w", encoding="utf-8") as handle:
                    handle.write(content)
        except (OSError, TypeError, ValueError, RuntimeError) as exc:
            QMessageBox.critical(self, "خطای ذخیرهٔ گزارش عضو فولادی", str(exc))
            return
        self.statusBar().showMessage(f"گزارش عضو فولادی ذخیره شد: {path}")

    def _export_concrete_section_report(self, report):
        default_name = f"{report.section_name}-concrete-section.pdf"
        path, selected_filter = QFileDialog.getSaveFileName(
            self, "ذخیرهٔ گزارش مقطع بتن", default_name, REPORT_FILTER,
        )
        if not path:
            return
        try:
            if selected_filter.startswith("گزارش PDF") or path.lower().endswith(".pdf"):
                if not path.lower().endswith(".pdf"):
                    path += ".pdf"
                render_concrete_section_pdf(report, path)
            else:
                if not path.lower().endswith(".md"):
                    path += ".md"
                with open(path, "w", encoding="utf-8") as handle:
                    handle.write(concrete_section_report_text(report))
        except (OSError, TypeError, ValueError, RuntimeError) as exc:
            QMessageBox.critical(self, "خطای ذخیرهٔ گزارش مقطع بتن", str(exc))
            return
        self.statusBar().showMessage(f"گزارش مکانیکی مقطع بتن ذخیره شد: {path}")

    def _save_concrete_section(self, name, data):
        vertices = tuple(
            (REGISTRY.convert(x, "mm", "m"), REGISTRY.convert(y, "mm", "m"))
            for x, y in data["vertices"]
        )
        bars = tuple(
            (REGISTRY.convert(x, "mm", "m"), REGISTRY.convert(y, "mm", "m"),
             REGISTRY.convert(diameter, "mm", "m"))
            for x, y, diameter in data["bars"]
        )
        concrete_law = tuple(
            (strain, REGISTRY.convert(stress, "MPa", "Pa"))
            for strain, stress in data["concrete_law"]
        )
        steel_law = None if data["steel_law"] is None else tuple(
            (strain, REGISTRY.convert(stress, "MPa", "Pa"))
            for strain, stress in data["steel_law"]
        )
        saved = self._act(lambda: self.project.add_concrete_section(
            name, vertices, bars=bars,
            concrete_law_points=concrete_law,
            steel_law_points=steel_law,
            replace=True,
        ))
        if saved:
            self.concrete_panel.load(self.project, name)

    def _remove_concrete_section(self, name):
        self._act(lambda: self.project.remove_concrete_section(name))

    def _analyze_concrete_section(self, name, options):
        try:
            report = analyze_concrete_section(self.project, name, **options)
        except (SpaceProjectError, ValueError) as exc:
            QMessageBox.warning(self, "تحلیل مقطع بتن", str(exc))
            return
        self.concrete_panel.show_report(report)
        self.statusBar().showMessage(
            f"تحلیل مکانیکی مقطع {name} انجام شد؛ ظرفیت آیین‌نامه‌ای NOT_VERIFIABLE است."
        )

    def _refresh_concrete_panel(self):
        if hasattr(self, "concrete_panel"):
            self.concrete_panel.load(self.project, self.concrete_panel.current_section())

    def _save_steel_connection(self, name, data):
        try:
            holes = tuple(
                make_hole(hole_id, x=(x, "mm"), y=(y, "mm"), diameter=(diameter, "mm"))
                for hole_id, x, y, diameter in data["holes"]
            )
            dimensions = {
                dimension: (value, "mm")
                for dimension, value in data["dimensions"].items()
            }
            geometry = build_connection_geometry(
                member_id=data["member_id"],
                section_id=data["section_id"],
                catalogue_ref=data["catalogue_ref"],
                connection_type=data["connection_type"],
                load_axis=data["load_axis"],
                load_sense=data["load_sense"],
                holes=holes,
                dimensions=dimensions,
                source=make_source("user_input", data["source_label"]),
            )
        except (KeyError, TypeError, ValueError) as exc:
            QMessageBox.warning(self, "ذخیرهٔ اتصال فولادی", str(exc))
            return
        saved = self._act(lambda: self.project.add_steel_connection(name, geometry, replace=True))
        if saved:
            self.steel_connection_panel.load(self.project, name)

    def _remove_steel_connection(self, name):
        self._act(lambda: self.project.remove_steel_connection(name))

    def _analyze_steel_connection(self, name, options):
        try:
            report = analyze_steel_connection(self.project, name, **options)
        except (SpaceProjectError, ValueError) as exc:
            QMessageBox.warning(self, "تحلیل اتصال فولادی", str(exc))
            return
        self.steel_connection_panel.show_report(report)
        self.statusBar().showMessage(
            f"تحلیل مکانیکی اتصال {name} انجام شد؛ ظرفیت آیین‌نامه‌ای NOT_VERIFIABLE است."
        )

    def _export_steel_connection_report(self, report):
        default_name = f"{report.connection_name}-steel-connection.pdf"
        path, selected_filter = QFileDialog.getSaveFileName(
            self, "ذخیرهٔ گزارش اتصال فولادی", default_name, REPORT_FILTER,
        )
        if not path:
            return
        try:
            if selected_filter.startswith("گزارش PDF") or path.lower().endswith(".pdf"):
                if not path.lower().endswith(".pdf"):
                    path += ".pdf"
                render_steel_connection_pdf(report, path)
            else:
                if not path.lower().endswith(".md"):
                    path += ".md"
                content = steel_connection_report_text(report)
                with open(path, "w", encoding="utf-8") as handle:
                    handle.write(content)
        except (OSError, TypeError, ValueError) as exc:
            QMessageBox.critical(self, "خطای ذخیرهٔ گزارش اتصال", str(exc))
            return
        self.statusBar().showMessage(f"گزارش مکانیکی اتصال ذخیره شد: {path}")

    def _refresh_steel_connection_panel(self):
        if hasattr(self, "steel_connection_panel"):
            self.steel_connection_panel.load(
                self.project, self.steel_connection_panel.current_connection(),
            )

    def _refresh_diagrams(self):
        """نمودار برش و لنگر فقط برای نتیجهٔ verified. هر خطا به‌صورت متن وضعیت گزارش می‌شود؛ نمودار ساختگی رسم نمی‌شود."""
        from structpin.gui import scene as scn
        rp = self.results_panel
        name = rp.target.currentData()
        if not rp.diag_show.isChecked():
            self.viewport.set_diagrams([])
            rp.set_diagram_info("")
            return
        if not name:
            self.viewport.set_diagrams([])
            rp.set_diagram_info("نمودار: هیچ الگو یا ترکیبی انتخاب نشده است.")
            return
        status = self.project.result_status(name)
        if status != "verified":
            self.viewport.set_diagrams([])
            rp.set_diagram_info(f"نمودار نمایش داده نمی‌شود: نتیجهٔ {name} {status_text(status)} است.")
            return
        plane = rp.diag_plane.currentData()
        quantity = rp.diag_quantity.currentData()
        only = rp.diagram_member_choice()
        members = [only] if only else list(self.project.members)
        if not members:
            self.viewport.set_diagrams([])
            rp.set_diagram_info("مدلی عضو ندارد.")
            return
        loaded, notes = [], []
        for mid in members:
            try:
                d = self.project.member_diagram(name, mid, n_points=24)
            except SpaceProjectError as exc:
                notes.append(f"{mid}: {exc}")
                continue
            loaded.append((mid, d, plane_series(d["stations"], plane)))
        if not loaded:
            self.viewport.set_diagrams([])
            rp.set_diagram_info("\n".join(notes) or "نمودار قابل رسم نیست.")
            return
        key = "max_abs_shear" if quantity == "V" else "max_abs_moment"
        peak = max(governing(series)[key] for _m, _d, series in loaded)
        nodes = self.project.nodes
        extent = self._model_extent()
        try:
            scale = scn.diagram_scale(peak, extent, rp.diag_mult.value())
        except ValueError as exc:
            self.viewport.set_diagrams([])
            rp.set_diagram_info(str(exc))
            return
        unit = "N" if quantity == "V" else "N·m"
        items, lines = [], []
        for mid, d, series in loaded:
            member = self.project.members[mid]
            points, baseline = scn.diagram_points(nodes[member["i"]], nodes[member["j"]], series,
                                                  plane, quantity, scale)
            index = max(range(len(series)), key=lambda k: abs(series[k][2 if quantity == "V" else 3]))
            value = series[index][2 if quantity == "V" else 3]
            x_at, side = series[index][0], series[index][1]
            items.append({"member": mid, "points": points, "baseline": baseline,
                          "color": "#1565c0" if quantity == "V" else "#2e7d32",
                          "label": f"{mid}: {value:.4g} {unit}", "label_point": points[index]})
            lines.append(f"{mid}: {quantity}max = {abs(value):.6g} {unit} عند x = {x_at:.4g} m ({side})")
        self.viewport.set_diagrams(items)
        rp.set_diagram_info(
            f"نتیجه: {name}؛ {governing_text(plane)}؛ واحد: m، N، N·m؛ "
            f"مقیاس نمایش: ۱ = {scn.DIAGRAM_EXTENT_FRACTION:.0%} ابعاد مدل برای بیشینه.\n" +
            "\n".join(lines) + ("\n" + "\n".join(notes) if notes else "")
        )

    def _model_extent(self):
        import math as _math
        coords = list(self.project.nodes.values())
        if not coords:
            return 1.0
        lo = [min(p[k] for p in coords) for k in range(3)]
        hi = [max(p[k] for p in coords) for k in range(3)]
        diag = _math.sqrt(sum((hi[k] - lo[k]) ** 2 for k in range(3)))
        return diag if diag > 0.0 else 1.0

    def _current_level_z(self):
        levels = self.project.levels
        return min(levels.values()) if levels else 0.0

    def _refresh_summary(self):
        s = scene.project_summary(self.project)
        self.summary_label.setText(
            f"پروژه: {s['name']}\n"
            f"گره: {s['nodes']}  عضو: {s['members']}  تکیه‌گاه: {s['supports']}\n"
            f"مصالح: {s['materials']}  مقطع: {s['sections']}\n"
            f"الگوی بار: {s['cases']}  ترکیب: {s['combinations']}\n"
            f"خطا: {len(s['errors'])}  هشدار: {len(s['warnings'])}"
        )
        self.issue_list.clear()
        for issue in s["errors"] + s["warnings"]:
            item = QListWidgetItem(f"[{issue.severity}] {issue.message}")
            item.setForeground(Qt.red if issue.severity == "error" else Qt.darkYellow)
            self.issue_list.addItem(item)

    # ---------- انتخاب و حالت ----------

    def set_mode(self, mode):
        self.viewport.set_mode(mode)
        for m, act in self.mode_actions.items():
            act.setChecked(m == mode)
        self._pending_member_node = None
        if mode != MODE_ADD_MEMBER:
            self.statusBar().clearMessage()
        else:
            self.statusBar().showMessage("گره ابتدایی عضو را انتخاب کنید")

    def _on_selection(self, node_id, member_id):
        self.property_panel.load(self.project, node_id, member_id) if (node_id or member_id) else \
            self.property_panel.show_none()
        self.load_panel.load(self.project, node_id)

    # ---------- کنش‌های مدل ----------

    def new_project(self):
        if not self._confirm_discard():
            return
        self.project = SpaceProject("Untitled")
        self._reset_history()
        self.path = None
        self.dirty = False
        self.viewport.select(None, None)
        self.refresh_all()

    def open_project(self):
        if not self._confirm_discard():
            return
        path, _ = QFileDialog.getOpenFileName(self, "باز کردن پروژه", "", PROJECT_FILTER)
        if not path:
            return
        try:
            loaded = load_space_project(path)
        except (SpaceProjectError, OSError, ValueError) as exc:
            QMessageBox.critical(self, "خطا در باز کردن پروژه", str(exc))
            return
        self.project = loaded
        self._reset_history()
        self.path = path
        self.dirty = False
        self.viewport.select(None, None)
        self.refresh_all()
        self.viewport.fit_view()

    def save_project(self):
        if self.path is None:
            return self.save_project_as()
        return self._write_project(self.path)

    def save_project_as(self):
        path, _ = QFileDialog.getSaveFileName(self, "ذخیرهٔ پروژه", "project.spj.json", PROJECT_FILTER)
        if not path:
            return False
        return self._write_project(path)

    def _write_project(self, path):
        try:
            save_space_project(self.project, path)
        except (OSError, ValueError) as exc:
            QMessageBox.critical(self, "خطا در ذخیره", str(exc))
            return False
        self.path = path
        self.dirty = False
        self.refresh_all()
        self.statusBar().showMessage(f"ذخیره شد: {path}")
        return True

    def _confirm_discard(self):
        if not self.dirty:
            return True
        answer = QMessageBox.question(self, "تغییرات ذخیره‌نشده",
                                      "تغییرات ذخیره‌نشده وجود دارد. ادامه داده شود؟")
        return answer == QMessageBox.Yes

    def add_material(self, name, E, nu, alpha, rho):
        self._act(lambda: self.project.add_material(name, E, nu, alpha, rho))

    def add_section(self, name, A, Iy, Iz, J):
        self._act(lambda: self.project.add_section(name, A, Iy, Iz, J))

    def add_node_at(self, x, y, z):
        def do():
            nid = self._next_id("N", self.project.nodes, "_node_counter")
            self.project.add_node(nid, x, y, z)
            self.viewport.select(nid, None)
        self._act(do)

    def _on_member_node(self, node):
        if self._pending_member_node is None:
            self._pending_member_node = node
            self.statusBar().showMessage(f"گره ابتدایی {node} — گره انتهایی را انتخاب کنید")
            return
        first, self._pending_member_node = self._pending_member_node, None
        if first == node:
            self.statusBar().showMessage("گره انتهایی باید متفاوت باشد")
            return

        def do():
            mid = self._next_id("M", self.project.members, "_member_counter")
            material = next(iter(self.project.materials), None)
            section = next(iter(self.project.sections), None)
            self.project.add_member(mid, first, node, material=material, section=section)
            self.viewport.select(None, mid)
        self._act(do)

    def apply_node(self, node_id, x, y, z):
        self._act(lambda: self.project.move_node(node_id, x, y, z))

    def apply_restraint(self, node_id, flags):
        self._act(lambda: self.project.set_restraint(node_id, **flags))

    def apply_member(self, member_id, material, section):
        self._act(lambda: self.project.assign_member(member_id, material=material, section=section))

    def _delete_entity(self, kind, entity_id):
        try:
            if kind == "node":
                self.project.remove_node(entity_id)
            else:
                self.project.remove_member(entity_id)
        except SpaceProjectError as exc:
            answer = QMessageBox.question(self, "حذف با وابستگی",
                                          f"{exc}\n\nعناصر وابسته نیز حذف شوند؟")
            if answer != QMessageBox.Yes:
                return
            try:
                if kind == "node":
                    self.project.remove_node(entity_id, cascade=True)
                else:
                    self.project.remove_member(entity_id, cascade=True)
            except SpaceProjectError as exc2:
                QMessageBox.warning(self, "حذف ناموفق", str(exc2))
                return
        self.viewport.select(None, None)
        self._changed()

    def delete_selection(self):
        if self.viewport.selected_node:
            self._delete_entity("node", self.viewport.selected_node)
        elif self.viewport.selected_member:
            self._delete_entity("member", self.viewport.selected_member)

    def _add_nodal(self, case, node, components):
        self._act(lambda: self.project.add_nodal_load(case, node, **components))

    def _add_combination(self, name, text):
        def do():
            self.project.add_combination(name, parse_factors(text))
        self._act(do)

    # ---------- تحلیل و گزارش ----------

    def validate_model(self):
        self.refresh_all()
        errors = [i for i in self.project.validate() if i.severity == "error"]
        if errors:
            QMessageBox.warning(self, "اعتبارسنجی", f"{len(errors)} خطا: مدل برای تحلیل آماده نیست.")
        else:
            QMessageBox.information(self, "اعتبارسنجی", "مدل از نظر ساختاری معتبر است.")

    def analyze(self):
        try:
            statuses = self.project.analyze()
        except AnalysisRefused as exc:
            self.refresh_all()
            QMessageBox.warning(self, "تحلیل اجرا نشد",
                                "مدل خطاهایی دارد. فهرست خطاها را در پنل «مدل» ببینید:\n\n" +
                                "\n".join(f"• {i.message}" for i in exc.issues))
            return
        # نتیجه‌ها تغییر کرده‌اند ولی تعریف مدل نه؛ وضعیت تاریخچه باید نتیجه‌ها را هم داشته باشد
        # تا واگرد یک ویرایش بعدی، نتیجهٔ معتبر همان مدل را بازگرداند.
        self.history.record(self.project.to_dict())
        ok = [n for n, s in statuses.items() if s == "verified"]
        failed = [n for n, s in statuses.items() if s == "failed"]
        msg = f"تحلیل: {len(ok)} معتبر"
        if failed:
            msg += f"؛ {len(failed)} ناموفق: " + "، ".join(failed)
        self.statusBar().showMessage(msg)
        if ok:
            self.results_panel.load(self.project, ok[0])
        self.refresh_all()

    def save_report(self):
        path, _ = QFileDialog.getSaveFileName(self, "ذخیرهٔ گزارش", "report.md", REPORT_FILTER)
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(report_text(self.project))
        except OSError as exc:
            QMessageBox.critical(self, "خطا در ذخیرهٔ گزارش", str(exc))
            return
        self.statusBar().showMessage(f"گزارش ذخیره شد: {path}")

    # ---------- تبادل مدل و گزارش ----------

    def _apply_imported(self, project, source):
        """جایگزینی پروژهٔ فعال فقط پس از موفقیت کامل واردسازی. این متد فقط با پروژهٔ کاملاً ساخته‌شده صدا زده می‌شود."""
        if not self._confirm_discard():
            return False
        self.project = project
        self._reset_history()
        self.path = None
        self.dirty = True
        self.viewport.select(None, None)
        self.refresh_all()
        self.statusBar().showMessage(f"مدل از {source} وارد شد؛ پروژه هنوز ذخیره نشده است.")
        return True

    def _import_error(self, exc):
        QMessageBox.critical(self, "واردسازی رد شد",
                             "\n".join(getattr(exc, "errors", ()) or [str(exc)]) +
                             "\n\nهیچ تغییری در پروژهٔ فعال ایجاد نشد.")

    def import_json_dialog(self):
        from structpin.services.model_exchange import ExchangeError, import_json
        path, _ = QFileDialog.getOpenFileName(self, "وارد کردن JSON کامل", "", PROJECT_FILTER)
        if not path:
            return
        try:
            project = import_json(path)
        except ExchangeError as exc:
            return self._import_error(exc)
        self._apply_imported(project, "JSON")

    def import_csv_dialog(self):
        from structpin.services.model_exchange import ExchangeError, import_csv
        directory = QFileDialog.getExistingDirectory(self, "پوشهٔ جداول CSV")
        if not directory:
            return
        try:
            project = import_csv(directory)
        except ExchangeError as exc:
            return self._import_error(exc)
        self._apply_imported(project, "CSV")

    def export_json_dialog(self):
        from structpin.services.model_exchange import export_json
        path, _ = QFileDialog.getSaveFileName(self, "صادر کردن JSON کامل", "model.spj.json", PROJECT_FILTER)
        if not path:
            return
        try:
            export_json(self.project, path)
        except (OSError, ValueError) as exc:
            QMessageBox.critical(self, "خطای صادرات", str(exc))

    def export_csv_dialog(self):
        from structpin.services.model_exchange import export_csv
        directory = QFileDialog.getExistingDirectory(self, "پوشهٔ مقصد CSV")
        if not directory:
            return
        try:
            report = export_csv(self.project, directory)
        except (OSError, ValueError) as exc:
            QMessageBox.critical(self, "خطای صادرات", str(exc))
            return
        QMessageBox.information(self, "صادرات CSV",
                                "صادر شد. موارد زیر در CSV نمایش داده نمی‌شوند:\n• " +
                                "\n• ".join(report.not_represented))

    def export_pdf_report(self):
        from structpin.reporting.pdf_report import ReportRenderError, render_pdf
        from structpin.services.engineering_report import build_report
        path, _ = QFileDialog.getSaveFileName(self, "ذخیرهٔ گزارش PDF", "report.pdf", "PDF (*.pdf)")
        if not path:
            return
        try:
            render_pdf(build_report(self.project), path)
        except (ReportRenderError, OSError, ValueError) as exc:
            QMessageBox.critical(self, "خطای گزارش", str(exc))
            return
        self.statusBar().showMessage(f"گزارش PDF ذخیره شد: {path}")

    def closeEvent(self, event):
        if self._confirm_discard():
            event.accept()
        else:
            event.ignore()

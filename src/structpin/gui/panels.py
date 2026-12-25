"""پنل‌های ورودی و بازرسی (PySide6). هر پنل فقط درخواست‌های ساده را منتشر می‌کند؛ منطق مهندسی در سرویس است."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDoubleSpinBox, QFormLayout, QGridLayout, QGroupBox, QHBoxLayout, QLabel,
    QLineEdit, QPlainTextEdit, QPushButton, QSpinBox, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from structpin.services.space_project import NODAL_FIELDS, RESTRAINT_FIELDS
from structpin.units import REGISTRY

RANGE = 1e12


def _spin(value=0.0, decimals=6, minimum=-RANGE, maximum=RANGE):
    box = QDoubleSpinBox()
    box.setDecimals(decimals)
    box.setRange(minimum, maximum)
    box.setValue(value)
    return box


def _table(headers):
    table = QTableWidget(0, len(headers))
    table.setHorizontalHeaderLabels(headers)
    table.setEditTriggers(QTableWidget.NoEditTriggers)
    table.setSelectionBehavior(QTableWidget.SelectRows)
    return table


def _fill(table, rows):
    table.setRowCount(len(rows))
    for r, row in enumerate(rows):
        for c, value in enumerate(row):
            text = f"{value:.6g}" if isinstance(value, float) else str(value)
            table.setItem(r, c, QTableWidgetItem(text))
    table.resizeColumnsToContents()


class PropertyPanel(QWidget):
    applyNode = Signal(str, float, float, float)
    applyRestraint = Signal(str, dict)
    applyMember = Signal(str, object, object)
    deleteRequested = Signal(str, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._node = None
        self._member = None
        layout = QVBoxLayout(self)
        self.title = QLabel("هیچ عضو یا گره‌ای انتخاب نشده است")
        self.title.setWordWrap(True)
        layout.addWidget(self.title)

        self.node_box = QGroupBox("گره")
        f = QFormLayout(self.node_box)
        self.x = _spin()
        self.y = _spin()
        self.z = _spin()
        f.addRow("X (m)", self.x)
        f.addRow("Y (m)", self.y)
        f.addRow("Z (m)", self.z)
        self.apply_node_btn = QPushButton("اعمال مختصات")
        self.apply_node_btn.clicked.connect(self._on_apply_node)
        f.addRow(self.apply_node_btn)
        self.restraint_checks = {}
        grid = QGridLayout()
        for k, name in enumerate(RESTRAINT_FIELDS):
            cb = QCheckBox(name)
            self.restraint_checks[name] = cb
            grid.addWidget(cb, k // 3, k % 3)
        f.addRow(QLabel("قیدها (تکیه‌گاه):"))
        f.addRow(grid)
        self.apply_restraint_btn = QPushButton("اعمال قیدها")
        self.apply_restraint_btn.clicked.connect(self._on_apply_restraint)
        f.addRow(self.apply_restraint_btn)
        self.delete_node_btn = QPushButton("حذف گره")
        self.delete_node_btn.clicked.connect(lambda: self._request_delete("node"))
        f.addRow(self.delete_node_btn)
        layout.addWidget(self.node_box)

        self.member_box = QGroupBox("عضو")
        mf = QFormLayout(self.member_box)
        self.mat_combo = QComboBox()
        self.sec_combo = QComboBox()
        mf.addRow("مصالح", self.mat_combo)
        mf.addRow("مقطع", self.sec_combo)
        self.apply_member_btn = QPushButton("اعمال مصالح و مقطع")
        self.apply_member_btn.clicked.connect(self._on_apply_member)
        mf.addRow(self.apply_member_btn)
        self.delete_member_btn = QPushButton("حذف عضو")
        self.delete_member_btn.clicked.connect(lambda: self._request_delete("member"))
        mf.addRow(self.delete_member_btn)
        layout.addWidget(self.member_box)
        layout.addStretch(1)
        self.show_none()

    def show_none(self):
        self._node = None
        self._member = None
        self.title.setText("هیچ عضو یا گره‌ای انتخاب نشده است")
        self.node_box.setEnabled(False)
        self.member_box.setEnabled(False)

    def load(self, project, node_id, member_id):
        self._node, self._member = node_id, member_id
        self.mat_combo.clear()
        self.mat_combo.addItem("—", None)
        for name in project.materials:
            self.mat_combo.addItem(name, name)
        self.sec_combo.clear()
        self.sec_combo.addItem("—", None)
        for name in project.sections:
            self.sec_combo.addItem(name, name)
        if node_id is not None:
            self.title.setText(f"گره {node_id}")
            x, y, z = project.nodes[node_id]
            for box, v in ((self.x, x), (self.y, y), (self.z, z)):
                box.setValue(v)
            flags = project.restraints.get(node_id, (False,) * len(RESTRAINT_FIELDS))
            for name, value in zip(RESTRAINT_FIELDS, flags):
                self.restraint_checks[name].setChecked(bool(value))
            self.node_box.setEnabled(True)
            self.member_box.setEnabled(False)
        elif member_id is not None:
            d = project.members[member_id]
            self.title.setText(f"عضو {member_id}: {d['i']} → {d['j']}")
            self.mat_combo.setCurrentIndex(max(0, self.mat_combo.findData(d["material"])))
            self.sec_combo.setCurrentIndex(max(0, self.sec_combo.findData(d["section"])))
            self.node_box.setEnabled(False)
            self.member_box.setEnabled(True)
        else:
            self.show_none()

    def _on_apply_node(self):
        if self._node is not None:
            self.applyNode.emit(self._node, self.x.value(), self.y.value(), self.z.value())

    def _on_apply_restraint(self):
        if self._node is not None:
            self.applyRestraint.emit(self._node, {n: cb.isChecked() for n, cb in self.restraint_checks.items()})

    def _on_apply_member(self):
        if self._member is not None:
            self.applyMember.emit(self._member, self.mat_combo.currentData(), self.sec_combo.currentData())

    def _request_delete(self, kind):
        target = self._node if kind == "node" else self._member
        if target is not None:
            self.deleteRequested.emit(kind, target)


class ModelPanel(QWidget):
    addMaterial = Signal(str, float, float, float, float)
    addSection = Signal(str, float, float, float, float)
    addGridX = Signal(str, float)
    addGridY = Signal(str, float)
    addLevel = Signal(str, float)
    levelChosen = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)

        mat_box = QGroupBox("مصالح (ورودی کاربر)")
        ml = QVBoxLayout(mat_box)
        self.mat_table = _table(["نام", "E (Pa)", "ν", "α", "ρ"])
        ml.addWidget(self.mat_table)
        mrow = QHBoxLayout()
        self.mat_name = QLineEdit("MAT1")
        self.mat_e = _spin(200e9, 0, 0, 1e13)
        self.mat_nu = _spin(0.3, 4, -0.99, 0.49)
        self.mat_alpha = _spin(0.0, 8, -1, 1)
        self.mat_rho = _spin(0.0, 3, 0, 1e7)
        for w in (self.mat_name, self.mat_e, self.mat_nu, self.mat_alpha, self.mat_rho):
            mrow.addWidget(w)
        btn = QPushButton("افزودن مصالح")
        btn.clicked.connect(lambda: self.addMaterial.emit(self.mat_name.text(), self.mat_e.value(),
                                                          self.mat_nu.value(), self.mat_alpha.value(),
                                                          self.mat_rho.value()))
        mrow.addWidget(btn)
        ml.addLayout(mrow)
        layout.addWidget(mat_box)

        sec_box = QGroupBox("مقاطع (ورودی کاربر، SI؛ مقادیر را از مدرک مهندسی خود وارد کنید)")
        sl = QVBoxLayout(sec_box)
        self.sec_table = _table(["نام", "A (m²)", "Iy (m⁴)", "Iz (m⁴)", "J (m⁴)"])
        sl.addWidget(self.sec_table)
        srow = QHBoxLayout()
        self.sec_name = QLineEdit("SEC1")
        self.sec_a = _spin(0.0, 8, 0, 1)
        self.sec_iy = _spin(0.0, 10, 0, 1)
        self.sec_iz = _spin(0.0, 10, 0, 1)
        self.sec_j = _spin(0.0, 10, 0, 1)
        for w in (self.sec_name, self.sec_a, self.sec_iy, self.sec_iz, self.sec_j):
            srow.addWidget(w)
        sbtn = QPushButton("افزودن مقطع")
        sbtn.clicked.connect(lambda: self.addSection.emit(self.sec_name.text(), self.sec_a.value(),
                                                          self.sec_iy.value(), self.sec_iz.value(),
                                                          self.sec_j.value()))
        srow.addWidget(sbtn)
        sl.addLayout(srow)
        layout.addWidget(sec_box)

        grid_box = QGroupBox("شبکه و ترازها")
        gl = QGridLayout(grid_box)
        self.gx_name = QLineEdit("G1")
        self.gx_val = _spin(0.0, 4, -1e6, 1e6)
        bx = QPushButton("افزودن خط X")
        bx.clicked.connect(lambda: self.addGridX.emit(self.gx_name.text(), self.gx_val.value()))
        self.gy_name = QLineEdit("A")
        self.gy_val = _spin(0.0, 4, -1e6, 1e6)
        by = QPushButton("افزودن خط Y")
        by.clicked.connect(lambda: self.addGridY.emit(self.gy_name.text(), self.gy_val.value()))
        self.lv_name = QLineEdit("L1")
        self.lv_val = _spin(3.0, 4, -1e6, 1e6)
        bl = QPushButton("افزودن تراز")
        bl.clicked.connect(lambda: self.addLevel.emit(self.lv_name.text(), self.lv_val.value()))
        gl.addWidget(QLabel("X:"), 0, 0)
        gl.addWidget(self.gx_name, 0, 1)
        gl.addWidget(self.gx_val, 0, 2)
        gl.addWidget(bx, 0, 3)
        gl.addWidget(QLabel("Y:"), 1, 0)
        gl.addWidget(self.gy_name, 1, 1)
        gl.addWidget(self.gy_val, 1, 2)
        gl.addWidget(by, 1, 3)
        gl.addWidget(QLabel("تراز:"), 2, 0)
        gl.addWidget(self.lv_name, 2, 1)
        gl.addWidget(self.lv_val, 2, 2)
        gl.addWidget(bl, 2, 3)
        self.grid_list = QLabel("")
        self.grid_list.setWordWrap(True)
        gl.addWidget(self.grid_list, 3, 0, 1, 4)
        layout.addWidget(grid_box)
        layout.addStretch(1)

    def load(self, project):
        _fill(self.mat_table, [(n, m["E"], m["nu"], m["alpha"], m["rho"]) for n, m in project.materials.items()])
        _fill(self.sec_table, [(n, s["A"], s["Iy"], s["Iz"], s["J"]) for n, s in project.sections.items()])
        grids = ", ".join(f"{k}={v:g}" for k, v in project.grids_x.items())
        gys = ", ".join(f"{k}={v:g}" for k, v in project.grids_y.items())
        lvs = ", ".join(f"{k}={v:g} m" for k, v in project.levels.items())
        self.grid_list.setText(f"X: {grids or '—'}\nY: {gys or '—'}\nتراز: {lvs or '—'}")


class LoadPanel(QWidget):
    addCase = Signal(str)
    addNodal = Signal(str, str, object)
    addUdl = Signal(str, str, float, float, float)
    addPoint = Signal(str, str, float, float, float, float)
    caseChanged = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        top = QHBoxLayout()
        self.case_combo = QComboBox()
        self.case_combo.currentTextChanged.connect(self._on_case)
        top.addWidget(QLabel("الگوی بار:"))
        top.addWidget(self.case_combo, 1)
        self.new_case = QLineEdit("LC1")
        top.addWidget(self.new_case)
        bc = QPushButton("افزودن الگو")
        bc.clicked.connect(lambda: self.addCase.emit(self.new_case.text()))
        top.addWidget(bc)
        layout.addLayout(top)

        nbox = QGroupBox("بار گرهی (گره انتخاب‌شده یا انتخاب در فهرست)")
        nl = QFormLayout(nbox)
        self.node_combo = QComboBox()
        nl.addRow("گره", self.node_combo)
        self.nodal = {name: _spin(0.0, 3) for name in NODAL_FIELDS}
        row = QHBoxLayout()
        for name in NODAL_FIELDS:
            row.addWidget(QLabel(name))
            row.addWidget(self.nodal[name])
        nl.addRow(row)
        bn = QPushButton("افزودن بار گرهی")
        bn.clicked.connect(self._on_add_nodal)
        nl.addRow(bn)
        layout.addWidget(nbox)

        ubox = QGroupBox("بار گسترده عضو (N/m)")
        ul = QFormLayout(ubox)
        self.member_combo = QComboBox()
        ul.addRow("عضو", self.member_combo)
        urow = QHBoxLayout()
        self.udl = {k: _spin(0.0, 3) for k in ("qx", "qy", "qz")}
        for k in ("qx", "qy", "qz"):
            urow.addWidget(QLabel(k))
            urow.addWidget(self.udl[k])
        ul.addRow(urow)
        bu = QPushButton("افزودن بار گسترده")
        bu.clicked.connect(self._on_add_udl)
        ul.addRow(bu)
        layout.addWidget(ubox)

        pbox = QGroupBox("بار متمرکز عضو (N؛ موقعیت از گره i، m)")
        pl = QFormLayout(pbox)
        self.point_member = QComboBox()
        pl.addRow("عضو", self.point_member)
        self.point_a = _spin(0.0, 4, 0.0, 1e6)
        pl.addRow("موقعیت a (m)", self.point_a)
        prow = QHBoxLayout()
        self.point = {k: _spin(0.0, 3) for k in ("px", "py", "pz")}
        for k in ("px", "py", "pz"):
            prow.addWidget(QLabel(k))
            prow.addWidget(self.point[k])
        pl.addRow(prow)
        bp = QPushButton("افزودن بار متمرکز")
        bp.clicked.connect(self._on_add_point)
        pl.addRow(bp)
        layout.addWidget(pbox)

        self.summary = QLabel("")
        self.summary.setWordWrap(True)
        layout.addWidget(self.summary)
        layout.addStretch(1)

    def load(self, project, selected_node=None):
        current = self.case_combo.currentText()
        self.case_combo.blockSignals(True)
        self.case_combo.clear()
        self.case_combo.addItems(list(project.cases))
        if current and self.case_combo.findText(current) >= 0:
            self.case_combo.setCurrentText(current)
        self.case_combo.blockSignals(False)
        self.node_combo.clear()
        self.node_combo.addItems(list(project.nodes))
        if selected_node is not None and self.node_combo.findText(selected_node) >= 0:
            self.node_combo.setCurrentText(selected_node)
        self.member_combo.clear()
        self.member_combo.addItems(list(project.members))
        self.point_member.clear()
        self.point_member.addItems(list(project.members))
        case = self.case_combo.currentText()
        if case:
            data = project.cases[case]
            self.summary.setText(f"{case}: {len(data['nodal'])} بار گرهی، {len(data['udl'])} بار گسترده")
        else:
            self.summary.setText("هنوز الگوی بار تعریف نشده است")

    def current_case(self):
        return self.case_combo.currentText() or None

    def _on_case(self, name):
        self.caseChanged.emit(name)

    def _on_add_nodal(self):
        case = self.current_case()
        node = self.node_combo.currentText()
        if case and node:
            self.addNodal.emit(case, node, {k: box.value() for k, box in self.nodal.items()})

    def _on_add_point(self):
        case = self.current_case()
        member = self.point_member.currentText()
        if case and member:
            self.addPoint.emit(case, member, self.point_a.value(), self.point["px"].value(),
                               self.point["py"].value(), self.point["pz"].value())

    def _on_add_udl(self):
        case = self.current_case()
        member = self.member_combo.currentText()
        if case and member:
            self.addUdl.emit(case, member, self.udl["qx"].value(), self.udl["qy"].value(), self.udl["qz"].value())


class CombinationPanel(QWidget):
    addCombination = Signal(str, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        self.table = _table(["ترکیب", "ضرایب"])
        layout.addWidget(self.table)
        form = QFormLayout()
        self.name = QLineEdit("C1")
        self.factors = QLineEdit("LC1=1.0")
        self.factors.setPlaceholderText("مثال: LC1=1.35; LC2=1.5 (فقط ضرایب عددی کاربر)")
        form.addRow("نام", self.name)
        form.addRow("ضرایب", self.factors)
        btn = QPushButton("افزودن ترکیب")
        btn.clicked.connect(lambda: self.addCombination.emit(self.name.text(), self.factors.text()))
        form.addRow(btn)
        layout.addLayout(form)
        layout.addStretch(1)

    def load(self, project):
        rows = [(n, "; ".join(f"{c}={f:g}" for c, f in fs)) for n, fs in project.combinations.items()]
        _fill(self.table, rows)


def parse_factors(text):
    """'LC1=1.35; LC2=1.5' → {'LC1': 1.35, 'LC2': 1.5}. خطای قالب ValueError با پیام فارسی."""
    out = {}
    for part in text.split(";"):
        part = part.strip()
        if not part:
            continue
        if "=" not in part:
            raise ValueError(f"قالب ضریب نادرست است: {part!r}")
        name, _, value = part.partition("=")
        try:
            out[name.strip()] = float(value.strip())
        except ValueError as exc:
            raise ValueError(f"ضریب عددی نیست: {value.strip()!r}") from exc
    if not out:
        raise ValueError("ضریبی وارد نشده است")
    return out


class ResultsPanel(QWidget):
    selectionChanged = Signal(object, bool, float)
    diagramChanged = Signal()
    envelopeMemberChanged = Signal(str)
    memberRequested = Signal(str)
    nodeRequested = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        top = QHBoxLayout()
        self.target = QComboBox()
        self.target.currentTextChanged.connect(self._emit)
        top.addWidget(QLabel("الگو یا ترکیب:"))
        top.addWidget(self.target, 1)
        layout.addLayout(top)
        self.status = QLabel("")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        dr = QHBoxLayout()
        self.show_deformed = QCheckBox("نمایش تغییرشکل")
        self.show_deformed.toggled.connect(self._emit)
        self.scale = _spin(100.0, 1, 1e-6, 1e9)
        self.scale.valueChanged.connect(self._emit)
        dr.addWidget(self.show_deformed)
        dr.addWidget(QLabel("مقیاس:"))
        dr.addWidget(self.scale)
        layout.addLayout(dr)
        from structpin.services.result_view import DISPLACEMENT_HEADERS, GLOBAL_HEADERS, LOCAL_HEADERS
        from structpin.unit_names import FORCE, MOMENT
        self.conventions = QLabel("")
        self.conventions.setWordWrap(True)
        self.disp = _table(["گره"] + [f"{c} ({'m' if i < 3 else 'rad'})"
                                     for i, c in enumerate(DISPLACEMENT_HEADERS)])
        self.reac = _table(["گره"] + [f"{h} ({FORCE if i < 3 else MOMENT})"
                                     for i, h in enumerate(GLOBAL_HEADERS)])
        local_units = {"N": FORCE, "Vy": FORCE, "Vz": FORCE, "T": MOMENT, "My": MOMENT, "Mz": MOMENT}
        self.forces_local = _table(["عضو", "انتها", "گره"] + [f"{h} ({local_units[h]})" for h in LOCAL_HEADERS])
        self.forces_global = _table(["عضو", "انتها", "گره"] + [
            f"{h} ({FORCE if i < 3 else MOMENT})" for i, h in enumerate(GLOBAL_HEADERS)])
        self.forces = self.forces_local      # نام قدیمی برای سازگاری
        for t in (self.disp, self.reac, self.forces_local, self.forces_global):
            t.itemSelectionChanged.connect(lambda t=t: self._on_row_selected(t))
        layout.addWidget(self.conventions)
        layout.addWidget(QLabel("تغییرمکان گره‌ها (m و rad)"))
        layout.addWidget(self.disp)
        layout.addWidget(QLabel("واکنش تکیه‌گاهی (در دستگاه سراسری؛ کلیک = انتخاب گره)"))
        layout.addWidget(self.reac)
        layout.addWidget(QLabel("نیروهای انتهای اعضا — دستگاه محلی عضو (کلیک = انتخاب عضو)"))
        layout.addWidget(self.forces_local)
        layout.addWidget(QLabel("نیروهای انتهای اعضا — دستگاه سراسری"))
        layout.addWidget(self.forces_global)
        self.warnings = QLabel("")
        self.warnings.setWordWrap(True)
        layout.addWidget(self.warnings)

        dg = QGroupBox("نمودار نیروهای داخلی (برش و لنگر)")
        dl = QFormLayout(dg)
        self.diag_show = QCheckBox("نمایش نمودار در نما")
        self.diag_show.toggled.connect(self._diagram_changed)
        dl.addRow(self.diag_show)
        self.diag_plane = QComboBox()
        self.diag_plane.addItem("صفحهٔ xy: V = Vy، M = +Mz", "xy")
        self.diag_plane.addItem("صفحهٔ xz: V = Vz، M = −My", "xz")
        self.diag_plane.currentIndexChanged.connect(self._diagram_changed)
        dl.addRow("صفحه", self.diag_plane)
        self.diag_quantity = QComboBox()
        self.diag_quantity.addItem("برش V (N)", "V")
        self.diag_quantity.addItem("لنگر خمشی M (N·m، کشش پایین مثبت)", "M")
        self.diag_quantity.currentIndexChanged.connect(self._diagram_changed)
        dl.addRow("کمیت", self.diag_quantity)
        self.diag_member = QComboBox()
        self.diag_member.currentIndexChanged.connect(self._diagram_changed)
        dl.addRow("عضو", self.diag_member)
        self.diag_mult = _spin(1.0, 2, 0.05, 20.0)
        self.diag_mult.valueChanged.connect(self._diagram_changed)
        dl.addRow("ضریب مقیاس (۱ = پرکردن ۱۸٪ ابعاد)", self.diag_mult)
        self.diag_info = QLabel("")
        self.diag_info.setWordWrap(True)
        dl.addRow(self.diag_info)
        layout.addWidget(dg)

        eg = QGroupBox("پوشش نیاز عضو (Demand Envelope)")
        el = QVBoxLayout(eg)
        erow = QHBoxLayout()
        erow.addWidget(QLabel("عضو:"))
        self.env_member = QComboBox()
        self.env_member.currentIndexChanged.connect(lambda _i: self.envelopeMemberChanged.emit(self.env_member.currentData() or ""))
        erow.addWidget(self.env_member, 1)
        el.addLayout(erow)
        self.env_status = QLabel("")
        self.env_status.setWordWrap(True)
        el.addWidget(self.env_status)
        self.env_table = _table(["کمیت", "مقدار", "واحد", "حالت بار / ترکیب", "x (m)", "حد"])
        el.addWidget(self.env_table)
        layout.addWidget(eg)

    def set_envelope(self, members, member, status_text, rows):
        self.env_member.blockSignals(True)
        self.env_member.clear()
        for mid in members:
            self.env_member.addItem(mid, mid)
        if member is not None and self.env_member.findData(member) >= 0:
            self.env_member.setCurrentIndex(self.env_member.findData(member))
        self.env_member.blockSignals(False)
        self.env_status.setText(status_text)
        _fill(self.env_table, rows)

    def _diagram_changed(self, *_):
        self.diagramChanged.emit()

    def set_diagram_info(self, text):
        self.diag_info.setText(text)

    def diagram_member_choice(self):
        return self.diag_member.currentData()

    def load(self, project, preferred=None):
        current = self.target.currentText()
        self.target.blockSignals(True)
        self.target.clear()
        for name, status in scene_choices(project):
            self.target.addItem(f"{name}  [{status}]", name)
        idx = self.target.findData(preferred or current)
        if idx >= 0:
            self.target.setCurrentIndex(idx)
        self.target.blockSignals(False)
        previous = self.diag_member.currentData()
        self.diag_member.blockSignals(True)
        self.diag_member.clear()
        self.diag_member.addItem("همهٔ اعضا", None)
        for mid in project.members:
            self.diag_member.addItem(mid, mid)
        idx = self.diag_member.findData(previous)
        self.diag_member.setCurrentIndex(max(0, idx))
        self.diag_member.blockSignals(False)
        self._refresh_tables(project)

    def _refresh_tables(self, project):
        from structpin.services.result_view import CONVENTIONS, result_view
        name = self.target.currentData()
        for t in (self.disp, self.reac, self.forces_local, self.forces_global):
            t.setRowCount(0)
        if not name:
            self.status.setText("هیچ الگو یا ترکیبی تعریف نشده است")
            self.warnings.setText("")
            self.conventions.setText("")
            return
        view = result_view(project, name)
        self.status.setText(f"وضعیت {name}: {status_text(view['status'])}")
        self.conventions.setText("علامت‌ها و واحدها:\n" + "\n".join("• " + c for c in CONVENTIONS))
        if view["status"] != "verified":
            # هیچ عددی برای نتیجهٔ غیرمعتبر نمایش داده نمی‌شود؛ فقط وضعیت و علت
            self.warnings.setText(view["message"])
            return
        _fill(self.disp, view["displacements"])
        _fill(self.reac, view["reactions"])
        _fill(self.forces_local, [(e["member"], e["end"], e["node"], *e["local"]) for e in view["member_ends"]])
        _fill(self.forces_global, [(e["member"], e["end"], e["node"], *e["global"]) for e in view["member_ends"]])
        self.warnings.setText("\n".join(view["warnings"]) or "هشداری از موتور تحلیل گزارش نشده است.")

    def _on_row_selected(self, table):
        row = table.currentRow()
        if row < 0:
            return
        first = table.item(row, 0)
        if table in (self.forces_local, self.forces_global):
            if first is not None:
                self.memberRequested.emit(first.text())
        elif first is not None:
            self.nodeRequested.emit(first.text())

    def _emit(self, *_):
        name = self.target.currentData()
        self.selectionChanged.emit(name, self.show_deformed.isChecked(), self.scale.value())


def scene_choices(project):
    from structpin.gui import scene as scn
    return scn.result_choices(project)


def status_text(status):
    return {"verified": "معتبر (verified)", "stale": "قدیمی (stale)", "failed": "ناموفق (failed)",
            "missing": "تحلیل نشده (missing)"}.get(status, status)


class SteelPanel(QWidget):
    """رکورد عضو فولادی و گزارش تقاضا-ظرفیت. ظرفیت‌های بدون منبع رسمی NOT_VERIFIABLE نمایش داده می‌شوند."""

    saveRecord = Signal(str, object)
    removeRecord = Signal(str)
    exportReport = Signal(object)
    memberChanged = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        top = QHBoxLayout()
        self.member = QComboBox()
        self.member.currentIndexChanged.connect(lambda _i: self.memberChanged.emit(self.member.currentData() or ""))
        top.addWidget(QLabel("عضو:"))
        top.addWidget(self.member, 1)
        layout.addLayout(top)

        rec = QGroupBox("رکورد فولاد عضو (ورودی کاربر)")
        f = QFormLayout(rec)
        self.section = QComboBox()
        self.material = QComboBox()
        f.addRow("مقطع", self.section)
        f.addRow("مصالح", self.material)
        self.ly = _spin(0.0, 4, 0.0, 1e6)
        self.lz = _spin(0.0, 4, 0.0, 1e6)
        f.addRow("طول مؤثر حول y (m)", self.ly)
        f.addRow("طول مؤثر حول z (m)", self.lz)
        self.section_modulus_y = _spin(0.0, 9, 0.0, 1e6)
        self.section_modulus_z = _spin(0.0, 9, 0.0, 1e6)
        f.addRow("مدول مقطع الاستیک حول y (m³؛ اختیاری)", self.section_modulus_y)
        f.addRow("مدول مقطع الاستیک حول z (m³؛ اختیاری)", self.section_modulus_z)
        self.brace_y = QCheckBox("مهار جانبی در جهت y")
        self.brace_z = QCheckBox("مهار جانبی در جهت z")
        self.torsion = QCheckBox("مهار پیچشی در دو انتها")
        f.addRow(self.brace_y)
        f.addRow(self.brace_z)
        f.addRow(self.torsion)
        self.axes_label = QLabel("محور محلی: default_Z (از هندسهٔ عضو محاسبه می‌شود)")
        f.addRow(self.axes_label)
        row = QHBoxLayout()
        btn_save = QPushButton("ذخیرهٔ رکورد")
        btn_save.clicked.connect(self._on_save)
        btn_remove = QPushButton("حذف رکورد")
        btn_remove.clicked.connect(self._on_remove)
        row.addWidget(btn_save)
        row.addWidget(btn_remove)
        f.addRow(row)
        self.record_status = QLabel("")
        self.record_status.setWordWrap(True)
        f.addRow(self.record_status)
        layout.addWidget(rec)

        self.verdict = QLabel("")
        self.verdict.setWordWrap(True)
        layout.addWidget(self.verdict)
        self.table = _table(["حالت حدی", "تقاضا", "واحد", "حالت بار", "ظرفیت", "وضعیت", "دلیل"])
        layout.addWidget(self.table)
        self.reasons = QLabel("")
        self.reasons.setWordWrap(True)
        layout.addWidget(self.reasons)
        self.mechanics_table = _table([
            "نتیجه", "x (m)", "حد", "N/A (MPa)", "|My|/Sy (MPa)",
            "|Mz|/Sz (MPa)", "کران تنش نرمال (MPa)", "برش میانگین (MPa)", "نرخ پیچش (rad/m)",
        ])
        layout.addWidget(self.mechanics_table)
        self.export_report_button = QPushButton("ذخیرهٔ گزارش عضو فولادی (PDF / Markdown)")
        self.export_report_button.setEnabled(False)
        self.export_report_button.clicked.connect(self._on_export_report)
        layout.addWidget(self.export_report_button)
        self._last_report = None
        self._last_issues_text = ""
        self._loading = False
        for control in (self.section, self.material):
            control.currentIndexChanged.connect(self._invalidate_report)
        for control in (self.ly, self.lz, self.section_modulus_y, self.section_modulus_z):
            control.valueChanged.connect(self._invalidate_report)
        for control in (self.brace_y, self.brace_z, self.torsion):
            control.toggled.connect(self._invalidate_report)
        layout.addStretch(1)

    def _invalidate_report(self, *_args):
        if self._loading:
            return
        self._last_report = None
        self.export_report_button.setEnabled(False)
        _fill(self.mechanics_table, [])
        self.record_status.setText("ورودی رکورد فولاد تغییر کرده است؛ گزارش قبلی باطل شد. ابتدا رکورد را ذخیره و دوباره تحلیل کنید.")

    def current_member(self):
        return self.member.currentData()

    def load(self, project, member_id, member_length=None):
        self._loading = True
        self._last_report = None
        self.export_report_button.setEnabled(False)
        _fill(self.mechanics_table, [])
        self.member.blockSignals(True)
        self.member.clear()
        for mid in project.members:
            self.member.addItem(mid, mid)
        if member_id is not None and self.member.findData(member_id) >= 0:
            self.member.setCurrentIndex(self.member.findData(member_id))
        self.member.blockSignals(False)
        self.section.clear()
        self.section.addItems(list(project.sections))
        self.material.clear()
        self.material.addItems(list(project.materials))
        mid = self.current_member()
        if mid is None:
            self.record_status.setText("هیچ عضوی در مدل نیست")
            self._loading = False
            return
        rec = project.steel_members.get(mid)
        member = project.members[mid]
        self.section.setCurrentIndex(max(0, self.section.findText(
            rec["section"] if rec else member["section"] or "")))
        self.material.setCurrentIndex(max(0, self.material.findText(
            rec["material"] if rec else member["material"] or "")))
        default_length = member_length if member_length else 0.0
        self.ly.setValue(rec["effective_length_y"] if rec else default_length)
        self.lz.setValue(rec["effective_length_z"] if rec else default_length)
        self.section_modulus_y.setValue(rec.get("section_modulus_y", 0.0) if rec else 0.0)
        self.section_modulus_z.setValue(rec.get("section_modulus_z", 0.0) if rec else 0.0)
        self.brace_y.setChecked(bool(rec and rec["lateral_brace_y"]))
        self.brace_z.setChecked(bool(rec and rec["lateral_brace_z"]))
        self.torsion.setChecked(bool(rec and rec["end_torsion_restraint"]))
        self.record_status.setText("رکورد ذخیره شده است" if rec else
                                   "رکوردی ذخیره نشده است؛ طول‌ها را وارد و ذخیره کنید")
        self._loading = False

    def _on_save(self):
        mid = self.current_member()
        if mid is None:
            return
        self.saveRecord.emit(mid, {
            "section": self.section.currentText(),
            "material": self.material.currentText(),
            "effective_length_y": self.ly.value(),
            "effective_length_z": self.lz.value(),
            "section_modulus_y": self.section_modulus_y.value() or None,
            "section_modulus_z": self.section_modulus_z.value() or None,
            "lateral_brace_y": self.brace_y.isChecked(),
            "lateral_brace_z": self.brace_z.isChecked(),
            "end_torsion_restraint": self.torsion.isChecked(),
        })

    def _on_remove(self):
        mid = self.current_member()
        if mid is not None:
            self.removeRecord.emit(mid)

    def _on_export_report(self):
        if self._last_report is not None:
            self.exportReport.emit((self._last_report, self._last_issues_text))

    def show_report(self, report, issues_text):
        self._last_report = report
        self._last_issues_text = issues_text
        self.export_report_button.setEnabled(True)
        self.record_status.setText(issues_text)
        self.verdict.setText(
            f"حکم کلی: {report.verdict}"
            + ("" if report.verdict != "NOT_VERIFIABLE" else
               " — ظرفیت‌های رسمی در پروژه پین نشده‌اند؛ هیچ حکم PASS یا FAIL داده نمی‌شود.")
        )
        rows = []
        for r in report.rows:
            rows.append((r.title, "—" if r.demand is None else f"{r.demand:.6g}", r.demand_unit,
                         "—" if r.demand_case is None else r.demand_case,
                         "NOT_VERIFIABLE" if r.capacity is None else f"{r.capacity:.6g} {r.capacity_unit}",
                         r.status, r.reason))
        _fill(self.table, rows)
        lines = ["• " + x for x in report.reasons]
        if getattr(report, "slenderness", None):
            for axis, v in report.slenderness.items():
                lines.append(f"• نسبت لاغری محور {axis}: L_eff/r = {v['slenderness']:.6g} "
                             f"(r = {v['radius_of_gyration_m']:.6g} m؛ حد مجاز: NOT_VERIFIABLE)")
        axial = getattr(report, "nominal_axial_stress", None)
        if axial:
            lines.append(
                f"• تنش میانگین محوری: کشش {REGISTRY.convert(axial.tensile_stress_Pa, 'Pa', 'MPa'):.6g} MPa؛ "
                f"فشار {REGISTRY.convert(axial.compressive_stress_Pa, 'Pa', 'MPa'):.6g} MPa "
                "(N/A؛ ظرفیت طراحی نیست)"
            )
        shear = getattr(report, "nominal_shear_stress", None)
        if shear:
            lines.append(
                f"• تنش برشی میانگین V/A: صفحه xy {REGISTRY.convert(shear.average_shear_xy_Pa, 'Pa', 'MPa'):.6g} MPa؛ "
                f"صفحه xz {REGISTRY.convert(shear.average_shear_xz_Pa, 'Pa', 'MPa'):.6g} MPa "
                "(سطح ناخالص؛ توزیع/ظرفیت نیست)"
            )
        flexure = getattr(report, "nominal_flexural_stress", None)
        if flexure:
            fy = ("NOT_PROVIDED" if flexure.elastic_stress_about_y_Pa is None else
                  f"{REGISTRY.convert(flexure.elastic_stress_about_y_Pa, 'Pa', 'MPa'):.6g} MPa")
            fz = ("NOT_PROVIDED" if flexure.elastic_stress_about_z_Pa is None else
                  f"{REGISTRY.convert(flexure.elastic_stress_about_z_Pa, 'Pa', 'MPa'):.6g} MPa")
            lines.append(f"• تنش خمشی الاستیک M/S: حول y {fy}؛ حول z {fz} (مرجع مکانیکی، نه ظرفیت)")
        buckling = getattr(report, "elastic_buckling", None)
        if buckling:
            for axis in buckling["axes"]:
                lines.append(
                    f"• بار بحرانی ایده‌آل اویلر محور {axis['axis']}: "
                    f"{REGISTRY.convert(axis['ideal_critical_load_N'], 'N', 'kN'):.6g} kN "
                    "(مرجع مکانیکی؛ ظرفیت طراحی نیست)"
                )
        self.reasons.setText("\n".join(lines))
        mechanics_rows = []
        for state in getattr(report, "correlated_mechanics_states", ()):
            fmt = lambda value: ("NOT_PROVIDED" if value is None else
                                 f"{REGISTRY.convert(value, 'Pa', 'MPa'):.6g}")
            mechanics_rows.append((
                state["result"], f"{state['x']:.6g}", state["side"],
                fmt(state["axial_average_Pa"]), fmt(state["flexural_y_abs_Pa"]),
                fmt(state["flexural_z_abs_Pa"]), fmt(state["normal_abs_upper_bound_Pa"]),
                fmt(state["average_resultant_shear_Pa"]), f"{state['twist_rate_rad_per_m']:.6g}",
            ))
        _fill(self.mechanics_table, mechanics_rows)


class ConcretePanel(QWidget):
    """ویرایش مقطع بتن‌آرمه و اجرای تحلیل مکانیکی مقطع؛ بدون حکم ظرفیت آیین‌نامه‌ای."""

    saveSection = Signal(str, object)
    removeSection = Signal(str)
    analyzeSection = Signal(str, object)
    exportReport = Signal(object)
    sectionChanged = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        top = QHBoxLayout()
        self.section = QComboBox()
        self.section.currentIndexChanged.connect(
            lambda _i: self.sectionChanged.emit(self.current_section() or "")
        )
        top.addWidget(QLabel("مقطع:"))
        top.addWidget(self.section, 1)
        layout.addLayout(top)

        form_box = QGroupBox("هندسه و قوانین مصالح — ورودی کاربر")
        form = QFormLayout(form_box)
        self.name = QLineEdit()
        form.addRow("نام مقطع", self.name)

        self.vertices = QPlainTextEdit()
        self.vertices.setMaximumHeight(90)
        self.vertices.setPlaceholderText("هر خط: x,y بر حسب میلی‌متر؛ رأس‌ها به ترتیب پیرامون مقطع")
        form.addRow("رؤوس چندضلعی (mm)", self.vertices)

        self.bars = QPlainTextEdit()
        self.bars.setMaximumHeight(75)
        self.bars.setPlaceholderText("هر خط: x,y,diameter بر حسب میلی‌متر؛ اختیاری")
        form.addRow("میلگردها (mm)", self.bars)

        self.concrete_law = QPlainTextEdit()
        self.concrete_law.setMaximumHeight(90)
        self.concrete_law.setPlaceholderText("هر خط: strain,stress(MPa)؛ کرنش صعودی، بدون برون‌یابی")
        form.addRow("قانون تنش-کرنش بتن", self.concrete_law)

        self.steel_law = QPlainTextEdit()
        self.steel_law.setMaximumHeight(75)
        self.steel_law.setPlaceholderText("هر خط: strain,stress(MPa)؛ برای مقطع دارای میلگرد الزامی")
        form.addRow("قانون تنش-کرنش فولاد", self.steel_law)

        actions = QHBoxLayout()
        save = QPushButton("ذخیره / به‌روزرسانی مقطع")
        save.clicked.connect(self._on_save)
        remove = QPushButton("حذف مقطع")
        remove.clicked.connect(self._on_remove)
        actions.addWidget(save)
        actions.addWidget(remove)
        form.addRow(actions)
        self.record_status = QLabel(
            "قوانین مصالح باید از دادهٔ آزمایشگاهی/ورودی کاربر تهیه شوند؛ هیچ مقدار آیین‌نامه‌ای پیش‌فرض نیست."
        )
        self.record_status.setWordWrap(True)
        form.addRow(self.record_status)
        layout.addWidget(form_box)

        load_box = QGroupBox("تحلیل تعادل مقطع — مکانیک، نه ظرفیت طراحی")
        load_form = QFormLayout(load_box)
        self.axial = _spin(0.0, 3)
        self.moment_x = _spin(0.0, 3)
        self.moment_y = _spin(0.0, 3)
        self.subdivisions = QSpinBox()
        self.subdivisions.setRange(0, 6)
        self.subdivisions.setValue(2)
        self.moment_curvatures = QLineEdit()
        self.moment_curvatures.setPlaceholderText("اختیاری؛ فهرست انحناها با کاما، واحد 1/m")
        self.moment_curvature_axis = QComboBox()
        self.moment_curvature_axis.addItem("x", "x")
        self.moment_curvature_axis.addItem("y", "y")
        self.moment_curvature_axis.addItem("دومحوره", "biaxial")
        self.moment_curvature_angle = _spin(0.0, 6, -6.283185307, 6.283185307)
        load_form.addRow("انحناهای منحنی لنگر–انحنا (1/m)", self.moment_curvatures)
        load_form.addRow("محور منحنی", self.moment_curvature_axis)
        load_form.addRow("زاویهٔ انحنای دومحوره (rad)", self.moment_curvature_angle)
        load_form.addRow("N هدف (N)", self.axial)
        load_form.addRow("Mx هدف (N·m)", self.moment_x)
        load_form.addRow("My هدف (N·m)", self.moment_y)
        load_form.addRow("سطح ریزسازی مش", self.subdivisions)
        analyze = QPushButton("تحلیل مقطع")
        analyze.clicked.connect(self._on_analyze)
        load_form.addRow(analyze)
        layout.addWidget(load_box)

        self.report = QLabel("گزارش مکانیکی مقطع هنوز محاسبه نشده است.")
        self.report.setWordWrap(True)
        layout.addWidget(self.report)
        self.export_report_button = QPushButton("ذخیرهٔ گزارش مقطع بتن (PDF / Markdown)")
        self.export_report_button.setEnabled(False)
        self.export_report_button.clicked.connect(self._on_export_report)
        layout.addWidget(self.export_report_button)
        self._last_report = None
        self._loading = False
        self.form_dirty = False
        for editor in (self.name, self.vertices, self.bars, self.concrete_law, self.steel_law):
            editor.textChanged.connect(self._mark_form_dirty)
        for control in (self.axial, self.moment_x, self.moment_y, self.subdivisions,
                        self.moment_curvatures, self.moment_curvature_axis, self.moment_curvature_angle):
            if isinstance(control, QComboBox):
                control.currentIndexChanged.connect(self._invalidate_report)
            else:
                signal = control.textChanged if isinstance(control, QLineEdit) else control.valueChanged
                signal.connect(self._invalidate_report)
        layout.addStretch(1)

    @staticmethod
    def _parse_rows(text, columns, label, *, required):
        rows = []
        for line_number, line in enumerate(text.splitlines(), start=1):
            line = line.strip()
            if not line:
                continue
            parts = [part.strip() for part in line.replace(";", ",").split(",")]
            if len(parts) != columns:
                raise ValueError(f"{label}، خط {line_number}: باید {columns} عدد جداشده با کاما داشته باشد")
            try:
                rows.append(tuple(float(part) for part in parts))
            except ValueError as exc:
                raise ValueError(f"{label}، خط {line_number}: مقدار عددی معتبر نیست") from exc
        if required and not rows:
            raise ValueError(f"{label}: دست‌کم یک ردیف لازم است")
        return tuple(rows)

    def current_section(self):
        return self.section.currentData()

    def _invalidate_report(self, *_args):
        if self._loading:
            return
        self._last_report = None
        self.export_report_button.setEnabled(False)
        if not self.form_dirty:
            self.report.setText("تنظیمات تحلیل تغییر کرده‌اند؛ برای گزارش تازه دوباره تحلیل را اجرا کنید.")

    def _mark_form_dirty(self):
        if not self._loading:
            self.form_dirty = True
            self._invalidate_report()
            self.report.setText("ورودی‌های مقطع تغییر کرده‌اند؛ ابتدا ذخیره/به‌روزرسانی و سپس تحلیل را اجرا کنید.")

    def load(self, project, section_name=None):
        self._loading = True
        self._last_report = None
        self.export_report_button.setEnabled(False)
        selected = section_name or self.current_section()
        self.section.blockSignals(True)
        self.section.clear()
        for name in sorted(project.concrete_sections):
            self.section.addItem(name, name)
        if selected and self.section.findData(selected) >= 0:
            self.section.setCurrentIndex(self.section.findData(selected))
        elif self.section.count():
            self.section.setCurrentIndex(0)
        self.section.blockSignals(False)

        current = self.current_section()
        if current is None:
            self.name.clear()
            self.vertices.clear()
            self.bars.clear()
            self.concrete_law.clear()
            self.steel_law.clear()
            self.record_status.setText(
                "مقطعی ذخیره نشده است. هندسه و قوانین تنش-کرنش را وارد کنید؛ مقادیر پیش‌فرض آیین‌نامه‌ای وجود ندارد."
            )
            self.report.setText("گزارش مکانیکی مقطع هنوز محاسبه نشده است.")
            self.form_dirty = False
            self._loading = False
            return
        record = project.concrete_sections[current]
        self.name.setText(current)
        self.vertices.setPlainText("\n".join(
            f"{REGISTRY.convert(x, 'm', 'mm'):.12g},{REGISTRY.convert(y, 'm', 'mm'):.12g}"
            for x, y in record["vertices"]
        ))
        self.bars.setPlainText("\n".join(
            f"{REGISTRY.convert(x, 'm', 'mm'):.12g},{REGISTRY.convert(y, 'm', 'mm'):.12g},"
            f"{REGISTRY.convert(d, 'm', 'mm'):.12g}" for x, y, d in record["bars"]
        ))
        self.concrete_law.setPlainText("\n".join(
            f"{strain:.12g},{REGISTRY.convert(stress, 'Pa', 'MPa'):.12g}"
            for strain, stress in record["concrete_law"]
        ))
        self.steel_law.setPlainText("" if record["steel_law"] is None else "\n".join(
            f"{strain:.12g},{REGISTRY.convert(stress, 'Pa', 'MPa'):.12g}"
            for strain, stress in record["steel_law"]
        ))
        self.record_status.setText(
            "مقطع ذخیره شده است؛ قوانین مصالح ورودی کاربرند و ظرفیت آیین‌نامه‌ای از این پنل محاسبه نمی‌شود."
        )
        self.report.setText("مقطع انتخاب‌شده بارگذاری شد؛ برای مشاهدهٔ پاسخ، تحلیل را اجرا کنید.")
        self.form_dirty = False
        self._loading = False

    def _on_save(self):
        name = self.name.text().strip()
        if not name:
            self.record_status.setText("نام مقطع الزامی است.")
            return
        try:
            data = {
                "vertices": self._parse_rows(self.vertices.toPlainText(), 2, "رؤوس", required=True),
                "bars": self._parse_rows(self.bars.toPlainText(), 3, "میلگردها", required=False),
                "concrete_law": self._parse_rows(
                    self.concrete_law.toPlainText(), 2, "قانون بتن", required=True,
                ),
                "steel_law": self._parse_rows(
                    self.steel_law.toPlainText(), 2, "قانون فولاد", required=False,
                ) or None,
            }
        except ValueError as exc:
            self.record_status.setText(str(exc))
            return
        self.saveSection.emit(name, data)

    def _on_remove(self):
        name = self.current_section()
        if name:
            self.removeSection.emit(name)

    def _on_analyze(self):
        if self.form_dirty:
            self.report.setText("ورودی‌ها ذخیره نشده‌اند؛ ابتدا «ذخیره / به‌روزرسانی مقطع» را بزنید.")
            return
        name = self.current_section()
        if not name:
            self.report.setText("ابتدا یک مقطع را ذخیره کنید.")
            return
        options = {
            "target_axial_force_N": self.axial.value(),
            "target_moment_x_Nm": self.moment_x.value(),
            "target_moment_y_Nm": self.moment_y.value(),
            "subdivisions": self.subdivisions.value(),
        }
        raw_curvatures = self.moment_curvatures.text().strip()
        if raw_curvatures:
            try:
                curvatures = tuple(float(item.strip()) for item in raw_curvatures.split(","))
            except ValueError:
                self.report.setText("فهرست انحناها باید فقط شامل اعداد معتبر جداشده با کاما باشد.")
                return
            if not curvatures:
                self.report.setText("برای منحنی لنگر–انحنا دست‌کم یک انحنا وارد کنید.")
                return
            options["moment_curvatures"] = curvatures
            options["moment_curvature_axis"] = self.moment_curvature_axis.currentData()
            if options["moment_curvature_axis"] == "biaxial":
                options["moment_curvature_angle_rad"] = self.moment_curvature_angle.value()
        self._last_report = None
        self.export_report_button.setEnabled(False)
        self.analyzeSection.emit(name, options)

    def _on_export_report(self):
        if self._last_report is not None:
            self.exportReport.emit(self._last_report)

    def show_report(self, report):
        self._last_report = report
        self.export_report_button.setEnabled(True)
        solution = report.solution
        response = solution.response
        envelope = getattr(report, "fiber_envelope", None)
        lines = [
            f"وضعیت: {report.status}",
            "ظرفیت طراحی: NOT_VERIFIABLE — هیچ PASS/FAIL آیین‌نامه‌ای صادر نشده است.",
            f"N = {REGISTRY.convert(response.axial_force, 'N', 'kN'):.6g} kN",
            f"Mx = {REGISTRY.convert(response.moment_x, 'N.m', 'kN.m'):.6g} kN·m",
            f"My = {REGISTRY.convert(response.moment_y, 'N.m', 'kN.m'):.6g} kN·m",
            f"ε0 = {solution.axial_strain:.6g}; κx = {solution.curvature_x:.6g} 1/m; "
            f"κy = {solution.curvature_y:.6g} 1/m",
            f"تعداد تکرار حل تعادل: {solution.iterations}",
            f"الیاف/سهم‌ها: {len(response.fiber_states)}",
        ]
        if envelope is not None:
            lines.extend((
                f"پوش تنش الیاف: {REGISTRY.convert(envelope.minimum_stress_Pa, 'Pa', 'MPa'):.6g} تا "
                f"{REGISTRY.convert(envelope.maximum_stress_Pa, 'Pa', 'MPa'):.6g} MPa",
                f"بازه کرنش الیاف: {envelope.minimum_strain:.6g} تا {envelope.maximum_strain:.6g}; "
                f"بیشینه |ε| = {envelope.maximum_absolute_strain:.6g}",
                "پوش نمونه‌برداری‌شده مکانیکی است و حد مقاومت نیست.",
            ))
        axis = report.neutral_axis
        if axis is None:
            lines.append("محور خنثی یکتا ندارد (انحنای صفر).")
        else:
            lines.append(
                f"محور خنثی از نقطهٔ ({REGISTRY.convert(axis.point_x, 'm', 'mm'):.6g}, "
                f"{REGISTRY.convert(axis.point_y, 'm', 'mm'):.6g}) mm "
                f"با زاویهٔ {axis.direction_angle_rad:.6g} rad عبور می‌کند."
            )
        mesh = report.mesh_convergence
        error = mesh.relative_errors[-1]
        lines.append(
            f"حساسیت مش: خطای نسبی آخرین ریزسازی = {error:.6g}; "
            f"عبور از تلورانس = {'بله' if mesh.converged else 'خیر'}"
        )
        if report.moment_curvature is not None:
            curve = report.moment_curvature
            label = (f"دومحوره با زاویه {curve.angle_rad:.6g} rad"
                     if hasattr(curve, "angle_rad") else f"محور {curve.axis}")
            lines.append(f"منحنی لنگر–انحنا ({label}): {len(curve.points)} نقطه؛ مکانیکی، نه ظرفیت نهایی.")
        elif report.moment_curvature_error:
            lines.append(f"منحنی لنگر–انحنا محاسبه نشد: {report.moment_curvature_error}")
        lines.extend(f"{item.title}: {item.status}" for item in report.limit_states)
        self.report.setText("\n".join(lines))


class SteelConnectionPanel(QWidget):
    """تعریف اتصال پیچی و نمایش توزیع مکانیکی نیرو بین پیچ‌ها."""

    saveConnection = Signal(str, object)
    removeConnection = Signal(str)
    analyzeConnection = Signal(str, object)
    exportReport = Signal(object)
    connectionChanged = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        top = QHBoxLayout()
        self.connection = QComboBox()
        self.connection.currentIndexChanged.connect(
            lambda _i: self.connectionChanged.emit(self.current_connection() or "")
        )
        top.addWidget(QLabel("اتصال:"))
        top.addWidget(self.connection, 1)
        layout.addLayout(top)

        geometry_box = QGroupBox("هندسهٔ اتصال پیچی — ورودی کاربر")
        form = QFormLayout(geometry_box)
        self.name = QLineEdit()
        self.member = QComboBox()
        self.section = QComboBox()
        self.catalogue_ref = QLineEdit("USER_DEFINED")
        self.load_axis = QComboBox()
        self.load_axis.addItems(("x", "y", "unspecified"))
        self.load_sense = QComboBox()
        self.load_sense.addItems(("-1", "0", "1"))
        self.load_sense.setCurrentText("0")
        form.addRow("نام اتصال", self.name)
        form.addRow("عضو", self.member)
        form.addRow("مقطع", self.section)
        form.addRow("مرجع مقطع/کاتالوگ", self.catalogue_ref)
        form.addRow("نوع اتصال", QLabel("پیچی (سایر انواع هنوز در این پنل تحلیل نمی‌شوند)"))
        form.addRow("محور بار", self.load_axis)
        form.addRow("علامت جهت بار", self.load_sense)

        self.holes = QPlainTextEdit()
        self.holes.setMaximumHeight(100)
        self.holes.setPlaceholderText("هر خط: hole_id,x,y,diameter بر حسب میلی‌متر")
        form.addRow("مختصات و قطر سوراخ‌ها (mm)", self.holes)
        self.dimensions = QPlainTextEdit()
        self.dimensions.setMaximumHeight(90)
        self.dimensions.setPlaceholderText(
            "هر خط: نام_بعد,مقدار بر حسب میلی‌متر؛ end_distance، hole_pitch و connected_thickness الزامی‌اند"
        )
        form.addRow("ابعاد اتصال (mm)", self.dimensions)
        self.source_label = QLineEdit("ورودی کاربر")
        form.addRow("شرح منبع هندسه", self.source_label)

        actions = QHBoxLayout()
        save = QPushButton("ذخیره / به‌روزرسانی اتصال")
        save.clicked.connect(self._on_save)
        remove = QPushButton("حذف اتصال")
        remove.clicked.connect(self._on_remove)
        actions.addWidget(save)
        actions.addWidget(remove)
        form.addRow(actions)
        self.record_status = QLabel(
            "هندسهٔ ذخیره‌شده فقط دادهٔ خام است؛ کنترل سطح خالص و ظرفیت اتصال آیین‌نامه‌ای فعال نیست."
        )
        self.record_status.setWordWrap(True)
        form.addRow(self.record_status)
        layout.addWidget(geometry_box)

        loads = QGroupBox("بارهای وارد بر گروه پیچ")
        load_form = QFormLayout(loads)
        self.axial = _spin(0.0, 3)
        self.moment_x = _spin(0.0, 3)
        self.moment_y = _spin(0.0, 3)
        self.shear_x = _spin(0.0, 3)
        self.shear_y = _spin(0.0, 3)
        self.moment_z = _spin(0.0, 3)
        load_form.addRow("N (N)", self.axial)
        load_form.addRow("Mx (N·m)", self.moment_x)
        load_form.addRow("My (N·m)", self.moment_y)
        load_form.addRow("Vx (N)", self.shear_x)
        load_form.addRow("Vy (N)", self.shear_y)
        load_form.addRow("Mz (N·m)", self.moment_z)
        analyze = QPushButton("تحلیل مکانیکی گروه پیچ")
        analyze.clicked.connect(self._on_analyze)
        load_form.addRow(analyze)
        layout.addWidget(loads)

        self.report = QLabel("گزارش اتصال هنوز محاسبه نشده است.")
        self.report.setWordWrap(True)
        layout.addWidget(self.report)
        self.export_report_button = QPushButton("ذخیرهٔ گزارش اتصال (PDF / Markdown)")
        self.export_report_button.setEnabled(False)
        self.export_report_button.clicked.connect(self._on_export_report)
        layout.addWidget(self.export_report_button)
        self._last_report = None
        self._loading = False
        self.form_dirty = False
        for editor in (
            self.name, self.catalogue_ref, self.holes, self.dimensions, self.source_label,
        ):
            editor.textChanged.connect(self._mark_form_dirty)
        self.member.currentTextChanged.connect(self._mark_form_dirty)
        self.section.currentTextChanged.connect(self._mark_form_dirty)
        self.load_axis.currentTextChanged.connect(self._mark_form_dirty)
        self.load_sense.currentTextChanged.connect(self._mark_form_dirty)
        for control in (self.axial, self.moment_x, self.moment_y, self.shear_x, self.shear_y, self.moment_z):
            control.valueChanged.connect(self._invalidate_analysis_report)
        layout.addStretch(1)

    @staticmethod
    def _parse_holes(text):
        rows = []
        for line_number, line in enumerate(text.splitlines(), start=1):
            line = line.strip()
            if not line:
                continue
            parts = [part.strip() for part in line.split(",")]
            if len(parts) != 4 or not parts[0]:
                raise ValueError(f"سوراخ، خط {line_number}: hole_id,x,y,diameter لازم است")
            try:
                rows.append((parts[0], float(parts[1]), float(parts[2]), float(parts[3])))
            except ValueError as exc:
                raise ValueError(f"سوراخ، خط {line_number}: مختصات/قطر نامعتبر است") from exc
        if not rows:
            raise ValueError("دست‌کم یک سوراخ برای تحلیل گروه پیچ لازم است")
        return tuple(rows)

    @staticmethod
    def _parse_dimensions(text):
        rows = {}
        for line_number, line in enumerate(text.splitlines(), start=1):
            line = line.strip()
            if not line:
                continue
            parts = [part.strip() for part in line.split(",")]
            if len(parts) != 2 or not parts[0]:
                raise ValueError(f"بعد، خط {line_number}: نام_بعد,مقدار لازم است")
            if parts[0] in rows:
                raise ValueError(f"بعد {parts[0]!r} تکراری است")
            try:
                rows[parts[0]] = float(parts[1])
            except ValueError as exc:
                raise ValueError(f"بعد، خط {line_number}: مقدار نامعتبر است") from exc
        if not rows:
            raise ValueError("ابعاد اتصال لازم است")
        return rows

    def current_connection(self):
        return self.connection.currentData()

    def _mark_form_dirty(self, *_args):
        if not self._loading:
            self.form_dirty = True
            self._last_report = None
            self.export_report_button.setEnabled(False)
            self.report.setText("هندسهٔ اتصال تغییر کرده است؛ ابتدا ذخیره و سپس تحلیل را اجرا کنید.")

    def _invalidate_analysis_report(self, *_args):
        if self._loading:
            return
        self._last_report = None
        self.export_report_button.setEnabled(False)
        if not self.form_dirty:
            self.report.setText("بارهای تحلیل تغییر کرده‌اند؛ برای گزارش تازه تحلیل را دوباره اجرا کنید.")

    def load(self, project, connection_name=None):
        self._loading = True
        self._last_report = None
        self.export_report_button.setEnabled(False)
        selected = connection_name or self.current_connection()
        self.connection.blockSignals(True)
        self.connection.clear()
        for name in sorted(project.steel_connections):
            self.connection.addItem(name, name)
        if selected and self.connection.findData(selected) >= 0:
            self.connection.setCurrentIndex(self.connection.findData(selected))
        elif self.connection.count():
            self.connection.setCurrentIndex(0)
        self.connection.blockSignals(False)

        self.member.blockSignals(True)
        self.member.clear()
        for name in sorted(project.members):
            self.member.addItem(name, name)
        self.member.blockSignals(False)
        self.section.blockSignals(True)
        self.section.clear()
        for name in sorted(project.sections):
            self.section.addItem(name, name)
        self.section.blockSignals(False)

        current = self.current_connection()
        if current is None:
            self.name.clear()
            self.catalogue_ref.setText("USER_DEFINED")
            self.load_axis.setCurrentText("unspecified")
            self.load_sense.setCurrentText("0")
            self.holes.clear()
            self.dimensions.clear()
            self.source_label.setText("ورودی کاربر")
            if self.member.count():
                self.member.setCurrentIndex(0)
            if self.section.count():
                self.section.setCurrentIndex(0)
            self.record_status.setText("اتصال ذخیره نشده است؛ هندسه و ابعاد را وارد کنید.")
            self.report.setText("گزارش اتصال هنوز محاسبه نشده است.")
            self.form_dirty = False
            self._loading = False
            return
        from structpin.design.steel.connection_geometry import geometry_from_dict
        geometry = geometry_from_dict(project.steel_connections[current])
        self.name.setText(current)
        self.member.setCurrentIndex(max(0, self.member.findData(geometry.member_id)))
        self.section.setCurrentIndex(max(0, self.section.findData(geometry.section_id)))
        self.catalogue_ref.setText(geometry.catalogue_ref)
        self.load_axis.setCurrentText(geometry.load_axis)
        self.load_sense.setCurrentText(str(geometry.load_sense))
        self.holes.setPlainText("\n".join(
            f"{hole.hole_id},{REGISTRY.convert(hole.x.value_m, 'm', 'mm'):.12g},"
            f"{REGISTRY.convert(hole.y.value_m, 'm', 'mm'):.12g},"
            f"{REGISTRY.convert(hole.diameter.value_m, 'm', 'mm'):.12g}"
            for hole in geometry.holes
        ))
        self.dimensions.setPlainText("\n".join(
            f"{name},{REGISTRY.convert(length.value_m, 'm', 'mm'):.12g}"
            for name, length in geometry.dimensions
        ))
        self.source_label.setText(geometry.source.label)
        self.record_status.setText(
            "هندسهٔ ذخیره‌شده از نظر ساختاری اعتبارسنجی شده است؛ ظرفیت اتصال هنوز NOT_VERIFIABLE است."
        )
        self.report.setText("اتصال بارگذاری شد؛ برای مشاهدهٔ توزیع نیرو تحلیل را اجرا کنید.")
        self.form_dirty = False
        self._loading = False

    def _on_save(self):
        name = self.name.text().strip()
        member_id = self.member.currentData()
        section_id = self.section.currentData()
        if not name or not member_id or not section_id:
            self.record_status.setText("نام اتصال، عضو و مقطع الزامی‌اند.")
            return
        try:
            dimensions = self._parse_dimensions(self.dimensions.toPlainText())
            required = {"end_distance", "hole_pitch", "connected_thickness"}
            missing = required - set(dimensions)
            if missing:
                raise ValueError("ابعاد لازم برای ثبت اتصال ناقص است: " + ", ".join(sorted(missing)))
            data = {
                "member_id": member_id,
                "section_id": section_id,
                "catalogue_ref": self.catalogue_ref.text().strip(),
                "connection_type": "bolted",
                "load_axis": self.load_axis.currentText(),
                "load_sense": int(self.load_sense.currentText()),
                "holes": self._parse_holes(self.holes.toPlainText()),
                "dimensions": dimensions,
                "source_label": self.source_label.text().strip(),
            }
        except ValueError as exc:
            self.record_status.setText(str(exc))
            return
        self.saveConnection.emit(name, data)

    def _on_remove(self):
        name = self.current_connection()
        if name:
            self.removeConnection.emit(name)

    def _on_analyze(self):
        if self.form_dirty:
            self.report.setText("هندسه ذخیره نشده است؛ ابتدا «ذخیره / به‌روزرسانی اتصال» را بزنید.")
            return
        name = self.current_connection()
        if not name:
            self.report.setText("ابتدا اتصال را ذخیره کنید.")
            return
        self._last_report = None
        self.export_report_button.setEnabled(False)
        self.analyzeConnection.emit(name, {
            "axial_force_N": self.axial.value(),
            "moment_x_Nm": self.moment_x.value(),
            "moment_y_Nm": self.moment_y.value(),
            "shear_x_N": self.shear_x.value(),
            "shear_y_N": self.shear_y.value(),
            "moment_z_Nm": self.moment_z.value(),
        })

    def _on_export_report(self):
        if self._last_report is not None:
            self.exportReport.emit(self._last_report)

    def show_report(self, report):
        self._last_report = report
        self.export_report_button.setEnabled(True)
        lines = [
            f"وضعیت: {report.status}",
            "ظرفیت اتصال: NOT_VERIFIABLE — هیچ PASS/FAIL آیین‌نامه‌ای صادر نشده است.",
            f"وضعیت هندسه: {report.geometry_report.status}",
            f"تعداد پیچ‌ها: {len(report.response.bolt_forces)}",
        ]
        lines.extend(f"مانع: {item}" for item in report.geometry_report.blockers)
        lines.extend(
            f"{bolt.hole_id}: N={bolt.axial_force_N:.6g} N; "
            f"Vx={bolt.shear_x_N:.6g} N; Vy={bolt.shear_y_N:.6g} N; "
            f"|V|={bolt.resultant_shear_N:.6g} N; |R|={bolt.resultant_force_N:.6g} N"
            for bolt in report.response.bolt_forces
        )
        lines.extend(f"{item.title}: {item.status}" for item in report.limit_states)
        self.report.setText("\n".join(lines))

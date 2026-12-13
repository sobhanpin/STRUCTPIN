"""نمای سه‌بعدی تعاملی (PySide6). ترسیم با QPainter و تصویر متعامد از viewport3d.

هیچ محاسبهٔ مهندسی اینجا نیست. داده‌های ترسیم از scene.py می‌آیند و هندسهٔ دوربین از viewport3d.py.
کنترل‌ها:
- کشیدن با دکمهٔ چپ: چرخش مداری دوربین
- کشیدن با دکمهٔ راست یا میانی: جابه‌جایی دید (پن)
- چرخ ماوس: بزرگ‌نمایی
- کلیک در حالت انتخاب: گره یا عضو
- کلیک در حالت افزودن گره: نقطه روی تراز فعال
- کلیک در حالت افزودن عضو: دو گره به ترتیب
"""

import math

from PySide6.QtCore import QPointF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QWidget

from structpin import viewport3d as vp
from structpin.gui import scene

MODE_SELECT = "select"
MODE_ADD_NODE = "add_node"
MODE_ADD_MEMBER = "add_member"
DRAG_THRESHOLD_PX = 4
PICK_RADIUS_PX = 9
LOAD_ARROW_PX = 46
SUPPORT_PX = 9
ZOOM_STEP = 1.12
PAN_SENSITIVITY = 1.0

COLOR_BG = QColor("#f7f8fa")
COLOR_GRID = QColor("#c9d1dc")
COLOR_LEVEL = QColor("#9fb4cc")
COLOR_MEMBER = QColor("#1f3b57")
COLOR_NODE = QColor("#1f3b57")
COLOR_SELECTED = QColor("#e0701a")
COLOR_SUPPORT = QColor("#2e7d32")
COLOR_LOAD = QColor("#b3261e")
COLOR_UDL = QColor("#8e2a7b")
COLOR_GHOST = QColor("#9aa5b1")
COLOR_DEFORMED = QColor("#0b6e99")
AXIS_COLORS = {"X": QColor("#c62828"), "Y": QColor("#2e7d32"), "Z": QColor("#1565c0")}


class Viewport(QWidget):
    selectionChanged = Signal(object, object)   # (node_id|None, member_id|None)
    nodeCreateRequested = Signal(float, float, float)
    memberNodeChosen = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(520, 380)
        self.setFocusPolicy(Qt.StrongFocus)
        self._project = None
        self._scene = None
        self._ghost = None
        self._diagrams = []
        self._camera = vp.OrbitCamera((0.0, 0.0, 0.0), -60.0, 30.0, 10.0)
        self._ppu = 40.0
        self._mode = MODE_SELECT
        self._add_plane_z = 0.0
        self.selected_node = None
        self.selected_member = None
        self._press = None
        self._press_button = None
        self._last = None
        self._dragging = False
        self.setAutoFillBackground(False)

    # ---------- وضعیت ----------

    def mode(self):
        return self._mode

    def set_mode(self, mode):
        if mode not in (MODE_SELECT, MODE_ADD_NODE, MODE_ADD_MEMBER):
            raise ValueError(f"حالت ناشناخته: {mode!r}")
        self._mode = mode
        self.setCursor(Qt.CrossCursor if mode != MODE_SELECT else Qt.ArrowCursor)

    def set_add_plane(self, z):
        self._add_plane_z = float(z)

    def set_project(self, project, scene_data):
        """داده‌های صحنه و پروژه را تنظیم می‌کند. نقاط شبح (تغییرشکل‌نیافته) برای مقایسه نمایش داده می‌شوند."""
        self._project = project
        self._scene = scene_data
        if scene_data.deformed_for is not None:
            self._ghost = dict(project.nodes)
        else:
            self._ghost = None
        self.update()

    def set_diagrams(self, items):
        """items: فهرست dict با کلیدهای member، points (فهرست (x,y,z))، baseline، color، label، label_point."""
        self._diagrams = list(items)
        self.update()

    def diagrams(self):
        return list(self._diagrams)

    def clear_scene(self):
        self._diagrams = []
        self._project = None
        self._scene = None
        self._ghost = None
        self.selected_node = None
        self.selected_member = None
        self.update()

    def select(self, node_id=None, member_id=None):
        self.selected_node = node_id
        self.selected_member = member_id
        self.selectionChanged.emit(node_id, member_id)
        self.update()

    def fit_view(self):
        if self._scene is None:
            return
        lo, hi = self._scene.bounds
        target = tuple((lo[k] + hi[k]) / 2 for k in range(3))
        self._camera = vp.OrbitCamera(target, self._camera.azimuth_deg, self._camera.elevation_deg, 1.0)
        corners = [(lo[0], lo[1], lo[2]), (hi[0], hi[1], hi[2]),
                   (lo[0], hi[1], lo[2]), (hi[0], lo[1], lo[2])]
        self._ppu = vp.pixels_for_fit(self._camera, corners, max(self.width(), 1), max(self.height(), 1)) * 0.8
        self.update()

    def camera(self):
        return self._camera

    def pixels_per_unit(self):
        return self._ppu

    # ---------- تبدیل‌ها ----------

    def _screen(self, point):
        return vp.project(point, self._camera, self.width(), self.height(), self._ppu)

    def _node_screen(self):
        if self._scene is None:
            return {}
        return {nid: self._screen(xyz) for nid, xyz in self._scene.nodes}

    # ---------- ترسیم ----------

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.fillRect(self.rect(), COLOR_BG)
        if self._scene is None:
            painter.setPen(QColor("#555"))
            painter.drawText(self.rect(), Qt.AlignCenter, "مدلی باز نشده است")
            painter.end()
            return
        self._draw_grids(painter)
        self._draw_axes(painter)
        if self._ghost:
            self._draw_ghost(painter)
        self._draw_members(painter)
        self._draw_supports(painter)
        self._draw_node_loads(painter)
        self._draw_member_loads(painter)
        self._draw_diagrams(painter)
        self._draw_nodes(painter)
        painter.end()

    def _line(self, painter, a, b, pen):
        pa = self._screen(a)
        pb = self._screen(b)
        painter.setPen(pen)
        painter.drawLine(QPointF(*pa), QPointF(*pb))

    def _draw_grids(self, painter):
        pen = QPen(COLOR_GRID, 1, Qt.DashLine)
        for p1, p2 in self._scene.grid_lines:
            self._line(painter, p1, p2, pen)
        for name, z, corners in self._scene.level_frames:
            pen_level = QPen(COLOR_LEVEL, 1, Qt.DotLine)
            for k in range(4):
                self._line(painter, corners[k], corners[(k + 1) % 4], pen_level)
            painter.setPen(COLOR_LEVEL)
            x, y = self._screen(corners[0])
            painter.drawText(QPointF(x + 4, y - 4), f"{name} (z={z:g} m)")

    def _axis_origin_and_len(self):
        lo, hi = self._scene.bounds
        diag = math.sqrt(sum((hi[k] - lo[k]) ** 2 for k in range(3))) or 1.0
        return lo, 0.18 * diag

    def _draw_axes(self, painter):
        origin, length = self._axis_origin_and_len()
        for label, vec in (("X", (1, 0, 0)), ("Y", (0, 1, 0)), ("Z", (0, 0, 1))):
            tip = tuple(origin[k] + length * vec[k] for k in range(3))
            self._line(painter, origin, tip, QPen(AXIS_COLORS[label], 2))
            x, y = self._screen(tip)
            painter.setPen(AXIS_COLORS[label])
            painter.drawText(QPointF(x + 3, y), label)

    def _draw_ghost(self, painter):
        pen = QPen(COLOR_GHOST, 1, Qt.DashLine)
        for mid, i, j in self._scene.members:
            if i in self._ghost and j in self._ghost:
                self._line(painter, self._ghost[i], self._ghost[j], pen)

    def _draw_members(self, painter):
        coords = dict(self._scene.nodes)
        color = COLOR_DEFORMED if self._scene.deformed_for else COLOR_MEMBER
        for mid, i, j in self._scene.members:
            width = 4 if mid == self.selected_member else 2
            pen = QPen(COLOR_SELECTED if mid == self.selected_member else color, width)
            self._line(painter, coords[i], coords[j], pen)

    def _draw_diagrams(self, painter):
        """نمودار نیروهای داخلی: خط بسته از دو سر عضو و منحنی مقدار؛ برچسب در محل مقدار بیشینه."""
        for item in self._diagrams:
            color = QColor(item["color"])
            pts = [self._screen(p) for p in item["points"]]
            if len(pts) < 2:
                continue
            painter.setPen(QPen(color, 2))
            for k in range(len(pts) - 1):
                painter.drawLine(QPointF(*pts[k]), QPointF(*pts[k + 1]))
            base_a, base_b = item["baseline"]
            painter.setPen(QPen(color, 1, Qt.DashLine))
            painter.drawLine(QPointF(*self._screen(base_a)), QPointF(*self._screen(item["points"][0])))
            painter.drawLine(QPointF(*self._screen(base_b)), QPointF(*self._screen(item["points"][-1])))
            if item.get("label_point") is not None:
                lx, ly = self._screen(item["label_point"])
                painter.setPen(color)
                painter.drawText(QPointF(lx + 5, ly - 5), item["label"])

    def _draw_nodes(self, painter):
        screen = self._node_screen()
        for nid, (x, y) in screen.items():
            selected = nid == self.selected_node
            painter.setPen(QPen(COLOR_SELECTED if selected else COLOR_NODE, 2))
            painter.setBrush(QBrush(QColor("white")))
            radius = 5 if selected else 3.5
            painter.drawEllipse(QPointF(x, y), radius, radius)
            painter.setPen(COLOR_NODE)
            painter.drawText(QPointF(x + 6, y - 6), nid)

    def _draw_supports(self, painter):
        coords = dict(self._scene.nodes)
        painter.setPen(QPen(COLOR_SUPPORT, 2))
        for nid, flags in self._scene.supports:
            x, y = self._screen(coords[nid])
            painter.setBrush(QBrush(COLOR_SUPPORT))
            painter.drawRect(int(x - SUPPORT_PX / 2), int(y + 4), SUPPORT_PX, SUPPORT_PX)

    def _unit_screen_direction(self, origin, vec):
        norm = math.sqrt(sum(v * v for v in vec))
        if norm == 0.0:
            return None
        unit = tuple(v / norm for v in vec)
        p0 = self._screen(origin)
        probe = tuple(origin[k] + unit[k] for k in range(3))   # orthographic projection is linear: any probe length gives the same direction
        p1 = self._screen(probe)
        dx, dy = p1[0] - p0[0], p1[1] - p0[1]
        length = math.hypot(dx, dy)
        if length == 0.0:
            return None
        return dx / length, dy / length

    def _draw_arrow(self, painter, tail_point, vec, color, label):
        direction = self._unit_screen_direction(tail_point, vec)
        if direction is None:
            return
        head = self._screen(tail_point)
        dx, dy = direction
        start = QPointF(head[0] - dx * LOAD_ARROW_PX, head[1] - dy * LOAD_ARROW_PX)
        end = QPointF(head[0], head[1])
        painter.setPen(QPen(color, 2))
        painter.drawLine(start, end)
        ang = math.atan2(dy, dx)
        for s in (+0.45, -0.45):
            hx = end.x() - 9 * math.cos(ang + s)
            hy = end.y() - 9 * math.sin(ang + s)
            painter.drawLine(end, QPointF(hx, hy))
        painter.setPen(color)
        painter.drawText(QPointF(start.x() + 4, start.y() - 3), label)

    def _draw_node_loads(self, painter):
        coords = dict(self._scene.nodes)
        for nid, (fx, fy, fz) in self._scene.node_loads:
            vec = (fx, fy, fz)
            if math.sqrt(sum(v * v for v in vec)) == 0.0:
                continue
            label = f"F={math.sqrt(sum(v * v for v in vec)):.4g}"
            self._draw_arrow(painter, coords[nid], vec, COLOR_LOAD, label)

    def _draw_member_loads(self, painter):
        coords = dict(self._scene.nodes)
        for mid, q in self._scene.member_loads:
            mem = next(((i, j) for m, i, j in self._scene.members if m == mid), None)
            if mem is None:
                continue
            a, b = coords[mem[0]], coords[mem[1]]
            mid_pt = tuple((a[k] + b[k]) / 2 for k in range(3))
            if math.sqrt(sum(v * v for v in q)) == 0.0:
                continue
            self._draw_arrow(painter, mid_pt, q, COLOR_UDL, f"q={math.sqrt(sum(v * v for v in q)):.4g}")

    # ---------- ماوس و چرخ ----------

    def mousePressEvent(self, event):
        self._press = (event.position().x(), event.position().y())
        self._last = self._press
        self._press_button = event.button()
        self._dragging = False

    def mouseMoveEvent(self, event):
        if self._press is None:
            return
        x, y = event.position().x(), event.position().y()
        if not self._dragging and math.hypot(x - self._press[0], y - self._press[1]) > DRAG_THRESHOLD_PX:
            self._dragging = True
        if not self._dragging:
            return
        dx, dy = x - self._last[0], y - self._last[1]
        self._last = (x, y)
        if self._press_button == Qt.LeftButton:
            az = self._camera.azimuth_deg - dx * 0.4
            el = max(-vp.MAX_ELEVATION_DEG, min(vp.MAX_ELEVATION_DEG, self._camera.elevation_deg + dy * 0.4))
            self._camera = vp.OrbitCamera(self._camera.target, az, el, self._camera.distance)
        elif self._press_button in (Qt.RightButton, Qt.MiddleButton):
            right, up, _fwd, _eye = self._camera.basis()
            step = PAN_SENSITIVITY / self._ppu
            target = tuple(self._camera.target[k] - dx * right[k] * step + dy * up[k] * step for k in range(3))
            self._camera = vp.OrbitCamera(target, self._camera.azimuth_deg,
                                          self._camera.elevation_deg, self._camera.distance)
        self.update()

    def mouseReleaseEvent(self, event):
        if self._press is not None and not self._dragging and event.button() == Qt.LeftButton:
            self._click(event.position().x(), event.position().y())
        self._press = None
        self._dragging = False

    def wheelEvent(self, event):
        steps = event.angleDelta().y()
        if steps == 0:
            return
        factor = ZOOM_STEP if steps > 0 else 1 / ZOOM_STEP
        self._ppu = max(1e-6, self._ppu * factor)
        self.update()

    def _click(self, x, y):
        if self._mode == MODE_ADD_NODE:
            # افزودن نخستین گره در مدل خالی هم باید کار کند، پس به صحنه نیازی نیست.
            pt = scene.pick_point_on_plane(self._camera, x, y, self.width(), self.height(), self._ppu,
                                           self._add_plane_z)
            if pt is not None:
                self.nodeCreateRequested.emit(*pt)
            return
        if self._scene is None:
            return
        screen = self._node_screen()
        if self._mode == MODE_SELECT:
            node = scene.nearest_node(screen, (x, y), PICK_RADIUS_PX)
            if node is not None:
                self.select(node_id=node, member_id=None)
                return
            member = scene.nearest_member(screen, self._scene.members, (x, y), PICK_RADIUS_PX)
            self.select(node_id=None, member_id=member)
        elif self._mode == MODE_ADD_MEMBER:
            node = scene.nearest_node(screen, (x, y), PICK_RADIUS_PX)
            if node is not None:
                self.memberNodeChosen.emit(node)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Escape,):
            self.select(None, None)
            self.set_mode(MODE_SELECT)
            return
        super().keyPressEvent(event)

"""پروژهٔ قاب سه‌بعدی: ورودی ساختاری، اعتبارسنجی، تحلیل با موتور Frame3D، ذخیره و گزارش.

قراردادها (قابل حسابرسی):
- واحد ثابت: N، m، Pa. همهٔ مقادیر ورودی باید در همین واحدها باشند.
- دستگاه مختصات سراسری: X و Y افقی، Z قائم به بالا، راست‌گرد.
- هیچ ضریب آیین‌نامه‌ای در این سرویس وجود ندارد. ترکیب بار فقط ضرایب عددی کاربر است.
  ترکیب آیین‌نامه‌ای (origin="code") نیازمند دروازهٔ رسمی است و اینجا پذیرفته نمی‌شود.
- مقطع و مصالح ورودی کاربرند و برچسب «ورودی کاربر» می‌گیرند؛ هیچ داده‌ای از کاتالوگ رسمی نیست.
- نتیجه فقط وقتی «verified» است که fingerprint آن با دیجست فعلی تعریف پروژه برابر باشد. در غیر این صورت
  «stale» است و شکل تغییریافته نمایش داده نمی‌شود. شکست تحلیل وضعیت «failed» با پیام اصلی دارد؛ نتیجهٔ
  ساختگی تولید نمی‌شود.
- رهایی اعضا (member releases) و بار حرارتی در این سرویس پشتیبانی نمی‌شوند؛ تابع ترکیب بار رهایی‌ها را
  کپی نمی‌کند، بنابراین رهایی وارد پروژه نمی‌شود تا حذف بی‌صدا رخ ندهد.
- بارهای گسترده و متمرکز عضو از موتور پشتیبانی می‌شوند؛ موقعیت بار متمرکز فاصلهٔ متری از گره i است.
"""

import copy
import json
import math
import os
from dataclasses import dataclass
from types import SimpleNamespace

from structpin.canonical_json import sha256_text, strict_json
from structpin.fem.linalg import SingularSystemError
from structpin.fem.frame3d import solve_space_frame
from structpin.model.space_model import SpaceModel
from structpin.model.structural_model import ModelError
from structpin.services.load_combinations_3d import (
    LoadCase, LoadCombination, build_combination_model,
)

SCHEMA = "structpin.space_project/2"
LEGACY_SCHEMAS = frozenset({"structpin.space_project/1"})
from structpin.unit_names import LENGTH, FORCE, STRESS  # noqa: E402
UNITS = {"length": LENGTH, "force": FORCE, "stress": STRESS}
MIN_LENGTH = 1e-9
DOF_COUNT = 6
NODAL_FIELDS = ("fx", "fy", "fz", "mx", "my", "mz")
RESTRAINT_FIELDS = ("ux", "uy", "uz", "rx", "ry", "rz")
MEMBER_RESULT_LABELS = ("N", "Vy", "Vz", "T", "My", "Mz")


class SpaceProjectError(ValueError):
    """خطای ورودی یا وضعیت پروژه؛ پیام انسانی‌خوان است."""


class AnalysisRefused(SpaceProjectError):
    """تحلیل به‌دلیل خطاهای اعتبارسنجی اجرا نشد. فهرست خطاها در ``issues`` است."""

    def __init__(self, issues):
        self.issues = tuple(issues)
        lines = "؛ ".join(f"[{i.code}] {i.message}" for i in self.issues)
        super().__init__(f"تحلیل اجرا نشد: {lines}")


@dataclass(frozen=True)
class Issue:
    severity: str    # "error" یا "warning"
    code: str
    obj: str
    message: str

    def as_dict(self):
        return {"severity": self.severity, "code": self.code, "object": self.obj, "message": self.message}


def _name(value, kind):
    if not isinstance(value, str) or not value.strip() or len(value) > 64:
        raise SpaceProjectError(f"نام {kind} باید متن غیرخالی تا ۶۴ نویسه باشد")
    return value


def _finite(value, where):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise SpaceProjectError(f"{where} باید عدد متناهی باشد (مقدار: {value!r})")
    try:
        converted = float(value)
    except (OverflowError, TypeError, ValueError) as exc:
        raise SpaceProjectError(f"{where} باید عدد متناهی باشد (مقدار: {value!r})") from exc
    if not math.isfinite(converted):
        raise SpaceProjectError(f"{where} باید عدد متناهی باشد (مقدار: {value!r})")
    return converted


def _positive(value, where):
    v = _finite(value, where)
    if not v > 0.0:
        raise SpaceProjectError(f"{where} باید مثبت باشد (مقدار: {v})")
    return v


class SpaceProject:
    """حالت کامل ورودی یک قاب سه‌بعدی به‌همراه نتیجه‌های ذخیره‌شده."""

    def __init__(self, name="Untitled"):
        self.name = _name(name, "پروژه")
        self.grids_x = {}
        self.grids_y = {}
        self.levels = {}
        self.nodes = {}
        self.members = {}
        self.materials = {}
        self.sections = {}
        self.restraints = {}
        self.cases = {}
        self.combinations = {}
        self.steel_members = {}
        self.concrete_sections = {}
        self.steel_connections = {}
        self.steel_weld_groups = {}
        self.results = {}

    # ---------- اتصالات فولادی ----------

    def add_steel_connection(self, name, geometry, *, replace=False):
        """Persist a validated, non-test connection geometry tied to project member/section."""
        _name(name, "اتصال فولادی")
        if not isinstance(replace, bool):
            raise SpaceProjectError("پرچم replace باید بولی باشد")
        if name in self.steel_connections and not replace:
            raise SpaceProjectError(f"اتصال فولادی {name!r} وجود دارد؛ برای ویرایش از replace=True استفاده کنید")
        from structpin.design.steel.connection_geometry import (
            geometry_from_dict, validate_connection_geometry,
        )
        try:
            data = geometry.to_dict() if hasattr(geometry, "to_dict") else geometry
            validated = geometry_from_dict(data)
            if validated.member_id not in self.members:
                raise ValueError(f"عضو {validated.member_id!r} در پروژه وجود ندارد")
            if validated.section_id not in self.sections:
                raise ValueError(f"مقطع {validated.section_id!r} در پروژه وجود ندارد")
            assigned_section = self.members[validated.member_id].get("section")
            if assigned_section and assigned_section != validated.section_id:
                raise ValueError("مقطع اتصال با مقطع تخصیص‌یافته به عضو یکسان نیست")
            if validated.source.is_test_data:
                raise ValueError("هندسهٔ آزمایشی/مصنوعی قابل ذخیره در پروژهٔ واقعی نیست")
            validate_connection_geometry(validated)
        except (TypeError, KeyError, ValueError, OverflowError) as exc:
            raise SpaceProjectError(f"تعریف اتصال فولادی {name!r} معتبر نیست: {exc}") from exc
        self.steel_connections[name] = validated.to_dict()

    def remove_steel_connection(self, name):
        if name not in self.steel_connections:
            raise SpaceProjectError(f"اتصال فولادی {name!r} وجود ندارد")
        del self.steel_connections[name]

    def add_steel_weld_group(self, name, member_id, section_id, segments, *, replace=False):
        """Persist raw weld-line geometry tied to a project member and section."""
        _name(name, "گروه جوش فولادی")
        if not isinstance(replace, bool):
            raise SpaceProjectError("پرچم replace باید بولی باشد")
        if name in self.steel_weld_groups and not replace:
            raise SpaceProjectError(f"گروه جوش {name!r} وجود دارد؛ برای ویرایش از replace=True استفاده کنید")
        from structpin.design.steel.weld_group_out_of_plane import weld_group_geometry_dict
        try:
            if member_id not in self.members:
                raise ValueError(f"عضو {member_id!r} در پروژه وجود ندارد")
            if section_id not in self.sections:
                raise ValueError(f"مقطع {section_id!r} در پروژه وجود ندارد")
            if self.members[member_id].get("section") != section_id:
                raise ValueError("مقطع گروه جوش با مقطع تخصیص‌یافته به عضو یکسان نیست")
            record = weld_group_geometry_dict(member_id, section_id, segments)
        except (TypeError, KeyError, ValueError, OverflowError) as exc:
            raise SpaceProjectError(f"هندسه گروه جوش {name!r} معتبر نیست: {exc}") from exc
        self.steel_weld_groups[name] = record

    def remove_steel_weld_group(self, name):
        if name not in self.steel_weld_groups:
            raise SpaceProjectError(f"گروه جوش {name!r} وجود ندارد")
        del self.steel_weld_groups[name]

    # ---------- مقاطع بتن و قوانین مصالح کاربر ----------

    def add_concrete_section(
        self, name, vertices, *, bars=(), concrete_law_points, steel_law_points=None, replace=False,
    ):
        """Store a user-defined polygonal concrete section and stress-strain laws.

        Values use project base units: m for coordinates/diameters and Pa for stress.
        This is a mechanics model only; it does not identify a code grade or design
        resistance.
        """
        _name(name, "مقطع بتن")
        if not isinstance(replace, bool):
            raise SpaceProjectError("پرچم replace باید بولی باشد")
        if name in self.concrete_sections and not replace:
            raise SpaceProjectError(f"مقطع بتن {name!r} وجود دارد؛ برای ویرایش از replace=True استفاده کنید")
        from structpin.design.concrete import PolygonConcreteSection, ReinforcingBar, StressStrainLaw

        try:
            raw_vertices = tuple(vertices)
            raw_bars = tuple(bars)
            raw_concrete_points = tuple(concrete_law_points)
            raw_steel_points = None if steel_law_points is None else tuple(steel_law_points)
            normalized_vertices = tuple(
                tuple(_finite(value, "مختصات رأس مقطع بتن") for value in point)
                for point in raw_vertices
            )
            if any(len(point) != 2 for point in normalized_vertices):
                raise ValueError("هر رأس مقطع باید دقیقاً دو مختصات داشته باشد")
            normalized_bars = tuple(
                ReinforcingBar(
                    _finite(row[0], "مختصات میلگرد x"),
                    _finite(row[1], "مختصات میلگرد y"),
                    _positive(row[2], "قطر میلگرد"),
                )
                for row in raw_bars
                if len(row) == 3
            )
            if len(normalized_bars) != len(raw_bars):
                raise ValueError("هر میلگرد باید دقیقاً x، y و قطر داشته باشد")
            concrete_points = tuple(
                (_finite(point[0], "کرنش قانون بتن"),
                 _finite(point[1], "تنش قانون بتن"))
                for point in raw_concrete_points
                if len(point) == 2
            )
            if len(concrete_points) != len(raw_concrete_points):
                raise ValueError("هر نقطهٔ قانون بتن باید کرنش و تنش داشته باشد")
            concrete_law = StressStrainLaw(concrete_points)
            if normalized_bars and steel_law_points is None:
                raise ValueError("برای مقطع دارای میلگرد، قانون تنش-کرنش فولاد الزامی است")
            steel_points = None
            if raw_steel_points is not None:
                steel_points = tuple(
                    (_finite(point[0], "کرنش قانون فولاد"),
                     _finite(point[1], "تنش قانون فولاد"))
                    for point in raw_steel_points
                    if len(point) == 2
                )
                if len(steel_points) != len(raw_steel_points):
                    raise ValueError("هر نقطهٔ قانون فولاد باید کرنش و تنش داشته باشد")
                StressStrainLaw(steel_points)
            PolygonConcreteSection(normalized_vertices, normalized_bars)
        except (TypeError, IndexError, ValueError, OverflowError, SpaceProjectError) as exc:
            if isinstance(exc, SpaceProjectError):
                raise
            raise SpaceProjectError(f"تعریف مقطع بتن {name!r} معتبر نیست: {exc}") from exc

        self.concrete_sections[name] = {
            "vertices": [list(point) for point in normalized_vertices],
            "bars": [[bar.x, bar.y, bar.diameter] for bar in normalized_bars],
            "concrete_law": [list(point) for point in concrete_points],
            "steel_law": None if steel_points is None else [list(point) for point in steel_points],
        }

    def remove_concrete_section(self, name):
        if name not in self.concrete_sections:
            raise SpaceProjectError(f"مقطع بتن {name!r} وجود ندارد")
        del self.concrete_sections[name]

    # ---------- شبکه و ترازها ----------

    def add_grid(self, axis, name, coordinate):
        if axis not in ("x", "y"):
            raise SpaceProjectError("محور شبکه باید x یا y باشد")
        store = self.grids_x if axis == "x" else self.grids_y
        _name(name, "خط شبکه")
        if name in store:
            raise SpaceProjectError(f"خط شبکهٔ {axis} با نام {name!r} وجود دارد")
        store[name] = _finite(coordinate, f"مختصات خط شبکهٔ {name}")

    def add_level(self, name, z):
        _name(name, "تراز")
        if name in self.levels:
            raise SpaceProjectError(f"تراز {name!r} وجود دارد")
        self.levels[name] = _finite(z, f"ارتفاع تراز {name}")

    # ---------- گره و عضو ----------

    def add_node(self, node_id, x, y, z):
        _name(node_id, "گره")
        if node_id in self.nodes:
            raise SpaceProjectError(f"گره {node_id!r} وجود دارد")
        self.nodes[node_id] = (_finite(x, "x گره"), _finite(y, "y گره"), _finite(z, "z گره"))

    def add_node_at_grid(self, node_id, grid_x, grid_y, level):
        if grid_x not in self.grids_x or grid_y not in self.grids_y or level not in self.levels:
            raise SpaceProjectError("خط شبکه یا تراز ناموجود است")
        self.add_node(node_id, self.grids_x[grid_x], self.grids_y[grid_y], self.levels[level])

    def move_node(self, node_id, x, y, z):
        if node_id not in self.nodes:
            raise SpaceProjectError(f"گره {node_id!r} وجود ندارد")
        self.nodes[node_id] = (_finite(x, "x گره"), _finite(y, "y گره"), _finite(z, "z گره"))

    def remove_node(self, node_id, *, cascade=False):
        if node_id not in self.nodes:
            raise SpaceProjectError(f"گره {node_id!r} وجود ندارد")
        using = [m for m, d in self.members.items() if node_id in (d["i"], d["j"])]
        if using and not cascade:
            raise SpaceProjectError(f"گره {node_id!r} در اعضای {', '.join(sorted(using))} استفاده شده است")
        # Cascading node removal also removes every member-level design record;
        # otherwise a persisted connection or weld group could reference a deleted member.
        for m in using:
            self.steel_members.pop(m, None)
            for connection_name, record in tuple(self.steel_connections.items()):
                if isinstance(record, dict) and record.get("member_id") == m:
                    self.steel_connections.pop(connection_name, None)
            for group_name, record in tuple(self.steel_weld_groups.items()):
                if isinstance(record, dict) and record.get("member_id") == m:
                    self.steel_weld_groups.pop(group_name, None)
            del self.members[m]
        for case in self.cases.values():
            case["nodal"] = [r for r in case["nodal"] if r[0] != node_id]
            case["udl"] = [r for r in case["udl"] if r[0] not in using]
            case["points"] = [r for r in case["points"] if r[0] not in using]
        self.restraints.pop(node_id, None)
        del self.nodes[node_id]

    def add_member(self, member_id, node_i, node_j, material=None, section=None):
        _name(member_id, "عضو")
        if member_id in self.members:
            raise SpaceProjectError(f"عضو {member_id!r} وجود دارد")
        for n in (node_i, node_j):
            if n not in self.nodes:
                raise SpaceProjectError(f"گره {n!r} برای عضو {member_id!r} وجود ندارد")
        if node_i == node_j:
            raise SpaceProjectError(f"عضو {member_id!r} دو انتهای یکسان دارد")
        if self._length(node_i, node_j) < MIN_LENGTH:
            raise SpaceProjectError(f"طول عضو {member_id!r} صفر است")
        for other, d in self.members.items():
            if {d["i"], d["j"]} == {node_i, node_j}:
                raise SpaceProjectError(f"عضو {other!r} قبلاً بین دو گرهٔ {node_i} و {node_j} است؛ عضو تکراری مجاز نیست")
        self.members[member_id] = {"i": node_i, "j": node_j, "material": None, "section": None}
        self.assign_member(member_id, material=material, section=section)

    def assign_member(self, member_id, *, material=None, section=None):
        if member_id not in self.members:
            raise SpaceProjectError(f"عضو {member_id!r} وجود ندارد")
        if material is not None:
            if material not in self.materials:
                raise SpaceProjectError(f"مصالح {material!r} تعریف نشده است")
            self.members[member_id]["material"] = material
        if section is not None:
            if section not in self.sections:
                raise SpaceProjectError(f"مقطع {section!r} تعریف نشده است")
            self.members[member_id]["section"] = section

    def remove_member(self, member_id, *, cascade=False):
        if member_id not in self.members:
            raise SpaceProjectError(f"عضو {member_id!r} وجود ندارد")
        if member_id in self.steel_members and not cascade:
            raise SpaceProjectError(f"عضو {member_id!r} رکورد فولاد دارد؛ ابتدا رکورد را حذف کنید یا حذف آبشاری را بپذیرید")
        connections = [
            name for name, record in self.steel_connections.items()
            if isinstance(record, dict) and record.get("member_id") == member_id
        ]
        weld_groups = [
            name for name, record in self.steel_weld_groups.items()
            if isinstance(record, dict) and record.get("member_id") == member_id
        ]
        if (connections or weld_groups) and not cascade:
            dependencies = sorted(connections + weld_groups)
            raise SpaceProjectError(
                f"عضو {member_id!r} اتصال فولادی دارد ({', '.join(dependencies)})؛ "
                "ابتدا اتصال را حذف کنید یا حذف آبشاری را بپذیرید"
            )
        used = [c for c, data in self.cases.items()
                if any(r[0] == member_id for r in data["udl"] + data["points"])]
        if used and not cascade:
            raise SpaceProjectError(f"عضو {member_id!r} در الگوهای بار {', '.join(sorted(used))} استفاده شده است")
        # All dependency checks precede mutation, so a refused removal is atomic.
        self.steel_members.pop(member_id, None)
        for name in connections:
            self.steel_connections.pop(name, None)
        for name in weld_groups:
            self.steel_weld_groups.pop(name, None)
        for c in used:
            self.cases[c]["udl"] = [r for r in self.cases[c]["udl"] if r[0] != member_id]
            self.cases[c]["points"] = [r for r in self.cases[c]["points"] if r[0] != member_id]
        del self.members[member_id]

    def _length(self, node_i, node_j):
        a, b = self.nodes[node_i], self.nodes[node_j]
        return math.sqrt(sum((b[k] - a[k]) ** 2 for k in range(3)))

    def member_length(self, member_id):
        d = self.members[member_id]
        return self._length(d["i"], d["j"])

    # ---------- مصالح، مقطع، قید ----------

    def add_material(self, name, E, nu, alpha=0.0, rho=0.0):
        _name(name, "مصالح")
        if name in self.materials:
            raise SpaceProjectError(f"مصالح {name!r} وجود دارد")
        E = _positive(E, "مدول الاستیسیته E")
        nu = _finite(nu, "ضریب پواسون")
        if not -1.0 < nu < 0.5:
            raise SpaceProjectError("ضریب پواسون باید در بازهٔ (-1, 0.5) باشد")
        alpha = _finite(alpha, "ضریب انبساط حرارتی")
        rho = _finite(rho, "چگالی")
        if rho < 0.0:
            raise SpaceProjectError("چگالی نمی‌تواند منفی باشد")
        self.materials[name] = {"E": E, "nu": nu, "alpha": alpha, "rho": rho}

    def add_section(self, name, A, Iy, Iz, J):
        _name(name, "مقطع")
        if name in self.sections:
            raise SpaceProjectError(f"مقطع {name!r} وجود دارد")
        self.sections[name] = {"A": _positive(A, "سطح مقطع A"), "Iy": _positive(Iy, "لنگر اینرسی Iy"),
                               "Iz": _positive(Iz, "لنگر اینرسی Iz"), "J": _positive(J, "ثابت پیچشی J")}

    def set_restraint(self, node_id, **flags):
        if node_id not in self.nodes:
            raise SpaceProjectError(f"گره {node_id!r} وجود ندارد")
        unknown = set(flags) - set(RESTRAINT_FIELDS)
        if unknown:
            raise SpaceProjectError(f"قید ناشناخته: {sorted(unknown)}")
        values = tuple(bool(flags.get(f, False)) for f in RESTRAINT_FIELDS)
        if any(values):
            self.restraints[node_id] = values
        else:
            self.restraints.pop(node_id, None)

    # ---------- بار و ترکیب ----------

    def add_load_case(self, name):
        _name(name, "الگوی بار")
        if name in self.cases or name in self.combinations:
            raise SpaceProjectError(f"نام {name!r} قبلاً استفاده شده است")
        self.cases[name] = {"nodal": [], "udl": [], "points": []}

    def remove_load_case(self, name):
        if name not in self.cases:
            raise SpaceProjectError(f"الگوی بار {name!r} وجود ندارد")
        used = [c for c, factors in self.combinations.items() if any(f[0] == name for f in factors)]
        if used:
            raise SpaceProjectError(f"الگوی {name!r} در ترکیب‌های {', '.join(sorted(used))} استفاده شده است")
        del self.cases[name]

    def _case(self, name):
        if name not in self.cases:
            raise SpaceProjectError(f"الگوی بار {name!r} وجود ندارد")
        return self.cases[name]

    def add_nodal_load(self, case, node_id, **components):
        data = self._case(case)
        if node_id not in self.nodes:
            raise SpaceProjectError(f"گره {node_id!r} وجود ندارد")
        unknown = set(components) - set(NODAL_FIELDS)
        if unknown:
            raise SpaceProjectError(f"مؤلفهٔ بار گرهی ناشناخته: {sorted(unknown)}")
        row = [node_id] + [_finite(components.get(f, 0.0), f"{f} گره {node_id}") for f in NODAL_FIELDS]
        data["nodal"].append(row)

    def add_member_udl(self, case, member_id, qx=0.0, qy=0.0, qz=0.0):
        data = self._case(case)
        if member_id not in self.members:
            raise SpaceProjectError(f"عضو {member_id!r} وجود ندارد")
        data["udl"].append([member_id, _finite(qx, "qx"), _finite(qy, "qy"), _finite(qz, "qz")])

    def add_member_point(self, case, member_id, a, px=0.0, py=0.0, pz=0.0):
        data = self._case(case)
        if member_id not in self.members:
            raise SpaceProjectError(f"عضو {member_id!r} وجود ندارد")
        L = self.member_length(member_id)
        pos = _finite(a, "موقعیت بار متمرکز")
        if not 0.0 < pos < L:
            raise SpaceProjectError(f"موقعیت بار متمرکز باید بین ۰ و طول عضو ({L:g} m) باشد")
        data["points"].append([member_id, pos, _finite(px, "px"), _finite(py, "py"), _finite(pz, "pz")])

    def add_combination(self, name, factors):
        """factors: نگاشت الگوی بار به ضریب عددی کاربر."""
        _name(name, "ترکیب بار")
        if name in self.cases or name in self.combinations:
            raise SpaceProjectError(f"نام {name!r} قبلاً استفاده شده است")
        if not factors:
            raise SpaceProjectError(f"ترکیب {name!r} خالی است")
        rows = []
        for case_name in sorted(factors):
            if case_name not in self.cases:
                raise SpaceProjectError(f"ترکیب {name!r} به الگوی ناموجود {case_name!r} ارجاع می‌دهد")
            factor = factors[case_name]
            if isinstance(factor, bool) or not isinstance(factor, (int, float)):
                raise SpaceProjectError("ضریب ترکیب باید عدد باشد؛ ضرایب آیین‌نامه‌ای در این سرویس پذیرفته نمی‌شوند")
            rows.append([case_name, _finite(factor, f"ضریب {case_name}")])
        self.combinations[name] = rows

    # ---------- اعتبارسنجی ----------

    def validate(self):
        issues = []

        def err(code, obj, msg):
            issues.append(Issue("error", code, obj, msg))

        def warn(code, obj, msg):
            issues.append(Issue("warning", code, obj, msg))

        if not self.nodes:
            err("no_nodes", "-", "مدل گره ندارد")
        if not self.members:
            err("no_members", "-", "مدل عضو ندارد")
        seen_pairs = {}
        for mid, d in self.members.items():
            pair = frozenset((d["i"], d["j"]))
            if pair in seen_pairs:
                err("duplicate_member", mid,
                    f"عضو {mid} با {seen_pairs[pair]} بین دو گرهٔ یکسان است؛ یکی را حذف کنید")
            else:
                seen_pairs[pair] = mid
        for mid, d in self.members.items():
            if d["material"] is None:
                err("member_no_material", mid, f"عضو {mid} مصالح ندارد")
            if d["section"] is None:
                err("member_no_section", mid, f"عضو {mid} مقطع ندارد")
            if self._length(d["i"], d["j"]) < MIN_LENGTH:
                err("zero_length", mid, f"طول عضو {mid} صفر است")
        used_nodes = set()
        for d in self.members.values():
            used_nodes.update((d["i"], d["j"]))
        for nid in self.nodes:
            if nid not in used_nodes and nid not in self.restraints:
                warn("isolated_node", nid, f"گره {nid} به هیچ عضوی متصل نیست")
        if self.nodes and not self.restraints:
            err("no_supports", "-", "هیچ تکیه‌گاهی تعریف نشده است؛ سازه ناپایدار است")
        for cname, data in self.cases.items():
            if not (data["nodal"] or data["udl"] or data["points"]):
                warn("empty_case", cname, f"الگوی بار {cname} بدون بار است")
            for row in data["nodal"]:
                if row[0] not in self.nodes:
                    err("load_bad_node", cname, f"بار گرهی در {cname} به گره ناموجود {row[0]} ارجاع دارد")
            for row in data["udl"] + data["points"]:
                if row[0] not in self.members:
                    err("load_bad_member", cname, f"بار عضوی در {cname} به عضو ناموجود {row[0]} ارجاع دارد")
        # رکورد فولاد داده طراحی است؛ ناهمخوانی آن تحلیل سازه را متوقف نمی‌کند.
        # در فهرست اعتبارسنجی تحلیل به‌صورت هشدار می‌آید؛ گیت طراحی آن را خطا می‌بیند (steel_member_issues).
        issues.extend(Issue("warning", i.code, i.obj, i.message) for i in self.steel_member_issues())
        if not isinstance(self.steel_connections, dict):
            err("steel_connections_invalid_container", "-",
                "مجموعهٔ اتصالات فولادی پروژه باید یک نگاشت باشد")
        else:
            for connection_name, record in self.steel_connections.items():
                if not isinstance(record, dict):
                    err("steel_connection_invalid_record", connection_name,
                        f"رکورد اتصال {connection_name!r} باید یک سند هندسهٔ نگاشت‌پذیر باشد")
                    continue
                try:
                    from structpin.domain_errors import NotVerified
                    from structpin.design.steel.connection_geometry import (
                        geometry_from_dict, validate_connection_geometry,
                    )
                    geometry = geometry_from_dict(record)
                    validate_connection_geometry(geometry)
                except (NotVerified, TypeError, KeyError, ValueError, OverflowError) as exc:
                    err("steel_connection_invalid_record", connection_name,
                        f"سند هندسهٔ اتصال {connection_name!r} نامعتبر یا دستکاری‌شده است: {exc}")
                    continue
                member_id = geometry.member_id
                section_id = geometry.section_id
                if member_id not in self.members:
                    err("steel_connection_missing_member", connection_name,
                        f"اتصال {connection_name} به عضو ناموجود {member_id!r} ارجاع دارد")
                elif section_id not in self.sections:
                    err("steel_connection_missing_section", connection_name,
                        f"اتصال {connection_name} به مقطع ناموجود {section_id!r} ارجاع دارد")
                else:
                    assigned = self.members[member_id].get("section")
                    if assigned and assigned != section_id:
                        warn("steel_connection_section_conflict", connection_name,
                             f"مقطع اتصال {section_id!r} با مقطع تخصیص‌یافتهٔ عضو {assigned!r} متفاوت است")
        if not isinstance(self.steel_weld_groups, dict):
            err("steel_weld_groups_invalid_container", "-",
                "مجموعه گروه‌های جوش فولادی پروژه باید یک نگاشت باشد")
        else:
            for group_name, record in self.steel_weld_groups.items():
                try:
                    from structpin.design.steel.weld_group_out_of_plane import weld_group_geometry_from_dict
                    _, member_id, section_id = weld_group_geometry_from_dict(record)
                    if member_id not in self.members:
                        err("steel_weld_group_missing_member", group_name,
                            f"گروه جوش به عضو ناموجود {member_id!r} ارجاع دارد")
                    elif section_id not in self.sections:
                        err("steel_weld_group_missing_section", group_name,
                            f"گروه جوش به مقطع ناموجود {section_id!r} ارجاع دارد")
                    elif self.members[member_id].get("section") != section_id:
                        err("steel_weld_group_section_conflict", group_name,
                            "مقطع گروه جوش با مقطع تخصیص‌یافته به عضو یکسان نیست")
                except (TypeError, KeyError, ValueError, OverflowError) as exc:
                    err("steel_weld_group_invalid_record", group_name,
                        f"سند هندسه گروه جوش نامعتبر یا دستکاری‌شده است: {exc}")
        clash = set(self.cases) & set(self.combinations)
        for n in sorted(clash):
            err("name_clash", n, f"نام {n!r} هم الگوی بار و هم ترکیب است")
        return issues

    # ---------- مدل و تحلیل ----------

    def digest(self):
        """دیجست کامل تعریف (شامل رکوردهای فولادی): یکپارچگی فایل."""
        return sha256_text(strict_json(self._definition()))

    def analysis_digest(self):
        """دیجست ورودی‌های تحلیل (بدون رکوردهای طراحی): fingerprint نتیجه‌ها.

        رکورد فولاد داده طراحی است و بر تحلیل اثر ندارد؛ ذخیرهٔ آن نباید نتیجه‌ها را قدیمی کند.
        برای پرونده‌های بدون رکورد، این دیجست با digest() برابر است (سازگاری با پرونده‌های قدیمی).
        """
        return sha256_text(strict_json(self._core_definition()))

    def _base_model(self):
        m = SpaceModel(self.name)
        for name, mat in self.materials.items():
            m.add_material(name, mat["E"], mat["nu"], mat["alpha"], mat["rho"])
        for name, sec in self.sections.items():
            m.add_section(name, sec["A"], sec["Iy"], sec["Iz"], sec["J"])
        for nid, (x, y, z) in self.nodes.items():
            m.add_node(nid, x, y, z)
        for mid, d in self.members.items():
            m.add_member(mid, d["i"], d["j"], d["material"], d["section"])
        for nid, flags in self.restraints.items():
            m.add_restraint(nid, **dict(zip(RESTRAINT_FIELDS, flags)))
        return m

    def _case_objects(self):
        out = []
        for name, data in self.cases.items():
            out.append(LoadCase(name=name,
                                nodal=tuple(tuple(r) for r in data["nodal"]),
                                udl=tuple(tuple(r) for r in data["udl"]),
                                points=tuple(tuple(r) for r in data["points"])))
        return out

    def _target(self, name):
        if name in self.cases:
            return "case", LoadCombination(name=name, factors=((name, 1.0),), origin="user")
        if name in self.combinations:
            factors = tuple((c, f) for c, f in self.combinations[name])
            return "combination", LoadCombination(name=name, factors=factors, origin="user")
        raise SpaceProjectError(f"الگو یا ترکیب {name!r} وجود ندارد")

    def targets(self):
        return tuple(self.cases) + tuple(self.combinations)

    def analyze(self, names=None):
        """تحلیل الگوها و ترکیب‌ها. خطای اعتبارسنجی تحلیل را متوقف می‌کند."""
        errors = [i for i in self.validate() if i.severity == "error"]
        if errors:
            raise AnalysisRefused(errors)
        names = tuple(names) if names is not None else self.targets()
        digest = self.analysis_digest()
        base = self._base_model()
        cases = self._case_objects()
        for name in names:
            kind, combo = self._target(name)
            try:
                model = build_combination_model(base, cases, combo)
                res = solve_space_frame(model)
            except (ModelError, SingularSystemError) as exc:
                self.results[name] = {"fingerprint": digest, "kind": kind, "failed": str(exc)}
                continue
            self.results[name] = {
                "fingerprint": digest,
                "kind": kind,
                "displacements": {n: tuple(v) for n, v in res.displacements.items()},
                "reactions": {n: tuple(v) for n, v in res.reactions.items()},
                "member_end_actions": {m: (tuple(a[0]), tuple(a[1])) for m, a in res.member_end_actions.items()},
                "warnings": tuple(res.warnings),
            }
        return {n: self.result_status(n) for n in names}

    def result_status(self, name):
        """verified، stale، failed، یا missing. تنها verified برای نمایش یا گزارش معتبر است."""
        if name not in self.results:
            return "missing"
        entry = self.results[name]
        if entry["fingerprint"] != self.analysis_digest():
            return "stale"
        return "failed" if "failed" in entry else "verified"

    def verified_result(self, name):
        status = self.result_status(name)
        if status != "verified":
            raise SpaceProjectError(f"نتیجهٔ {name!r} معتبر نیست (وضعیت: {status})")
        return copy.deepcopy(self.results[name])

    def deformed_coordinates(self, name, scale):
        """مختصات تغییرشکل‌یافته برای نمایش؛ فقط از نتیجهٔ verified و با مقیاس متناهی."""
        if not _finite(scale, "مقیاس نمایش") > 0.0:
            raise SpaceProjectError("مقیاس نمایش باید مثبت باشد")
        result = self.verified_result(name)
        out = {}
        for nid, (x, y, z) in self.nodes.items():
            u = result["displacements"].get(nid, (0.0,) * DOF_COUNT)
            out[nid] = (x + scale * u[0], y + scale * u[1], z + scale * u[2])
        return out

    # ---------- رکورد عضو فولادی ----------

    STEEL_REFERENCE = "default_Z"

    def set_steel_member(self, member_id, *, section, material, effective_length_y, effective_length_z,
                         lateral_brace_y=False, lateral_brace_z=False, end_torsion_restraint=False,
                         section_modulus_y=None, section_modulus_z=None, reference=STEEL_REFERENCE):
        """ثبت یا جایگزینی رکورد فولادی عضو. طول‌ها طول مؤثر کاربر (m) هستند؛ هیچ ضریب K ساخته نمی‌شود."""
        member_id = _name(member_id, "عضو")
        section = _name(section, "مقطع")
        material = _name(material, "مصالح")
        if member_id not in self.members:
            raise SpaceProjectError(f"عضو {member_id!r} وجود ندارد")
        if section not in self.sections:
            raise SpaceProjectError(f"مقطع {section!r} در پروژه تعریف نشده است")
        if material not in self.materials:
            raise SpaceProjectError(f"مصالح {material!r} در پروژه تعریف نشده است")
        if reference != self.STEEL_REFERENCE:
            raise SpaceProjectError("محور مرجع پشتیبانی‌شده فقط default_Z است")
        ly = _positive(effective_length_y, "طول مؤثر حول محور y")
        lz = _positive(effective_length_z, "طول مؤثر حول محور z")
        sy = None if section_modulus_y is None else _positive(
            section_modulus_y, "مدول مقطع الاستیک حول y",
        )
        sz = None if section_modulus_z is None else _positive(
            section_modulus_z, "مدول مقطع الاستیک حول z",
        )
        for flag_name, flag_value in (
            ("مهار جانبی حول y", lateral_brace_y),
            ("مهار جانبی حول z", lateral_brace_z),
            ("قید پیچشی انتهایی", end_torsion_restraint),
        ):
            if not isinstance(flag_value, bool):
                raise SpaceProjectError(f"{flag_name} باید مقدار بولی صریح باشد")
        candidate = {
            "section": section,
            "material": material,
            "reference": reference,
            "effective_length_y": ly,
            "effective_length_z": lz,
            "lateral_brace_y": bool(lateral_brace_y),
            "lateral_brace_z": bool(lateral_brace_z),
            "end_torsion_restraint": bool(end_torsion_restraint),
        }
        if sy is not None:
            candidate["section_modulus_y"] = sy
        if sz is not None:
            candidate["section_modulus_z"] = sz
        self.steel_members[member_id] = candidate

    def remove_steel_member(self, member_id):
        if member_id not in self.steel_members:
            raise SpaceProjectError(f"رکوردی برای عضو {member_id!r} وجود ندارد")
        del self.steel_members[member_id]

    def steel_member_issues(self):
        """ناهمخوانی‌ها و ارجاعات نامعتبر رکوردهای فولادی؛ دادهٔ دست‌کاری‌شده هرگز مبنای گزارش طراحی نیست."""
        issues = []
        required = (
            "section", "material", "reference", "effective_length_y", "effective_length_z",
            "lateral_brace_y", "lateral_brace_z", "end_torsion_restraint",
        )
        for mid, rec in sorted(self.steel_members.items()):
            if mid not in self.members:
                issues.append(Issue("error", "steel_stale", mid, f"رکورد فولاد {mid} به عضو ناموجود ارجاع دارد"))
                continue
            if not isinstance(rec, dict):
                issues.append(Issue("error", "steel_bad_record", mid, "ساختار رکورد فولاد باید دیکشنری باشد"))
                continue

            missing = [key for key in required if key not in rec]
            if missing:
                issues.append(Issue(
                    "error", "steel_incomplete_record", mid,
                    "کلیدهای ضروری رکورد فولاد موجود نیستند: " + "، ".join(missing),
                ))

            member = self.members[mid]
            section_id = rec.get("section")
            material_id = rec.get("material")
            section_valid = isinstance(section_id, str) and bool(section_id.strip())
            material_valid = isinstance(material_id, str) and bool(material_id.strip())

            if not section_valid:
                issues.append(Issue("error", "steel_bad_section_reference", mid,
                                    "شناسهٔ مقطع رکورد فولاد باید متن غیرخالی باشد"))
            elif section_id not in self.sections:
                issues.append(Issue("error", "steel_bad_section", mid,
                                    f"مقطع {section_id} در پروژه نیست"))
            else:
                if member.get("section") != section_id:
                    issues.append(Issue("error", "steel_section_conflict", mid,
                                        f"مقطع رکورد ({section_id}) با مقطع عضو ({member.get('section')}) یکی نیست"))
                else:
                    issues.append(Issue("warning", "steel_unverified_section", mid,
                                        f"مقطع {section_id} داده ورودی کاربر است و منبع رسمی ندارد"))
                section_data = self.sections[section_id]
                if not isinstance(section_data, dict):
                    issues.append(Issue("error", "steel_bad_section_properties", mid,
                                        "داده‌های مقطع فولادی باید دیکشنری باشند"))
                else:
                    for property_name in ("A", "Iy", "Iz", "J"):
                        try:
                            _positive(section_data.get(property_name), f"خاصیت هندسی {property_name} مقطع")
                        except SpaceProjectError as exc:
                            issues.append(Issue("error", "steel_bad_section_properties", mid, str(exc)))

            if not material_valid:
                issues.append(Issue("error", "steel_bad_material_reference", mid,
                                    "شناسهٔ مصالح رکورد فولاد باید متن غیرخالی باشد"))
            elif material_id not in self.materials:
                issues.append(Issue("error", "steel_bad_material", mid,
                                    f"مصالح {material_id} در پروژه نیست"))
            else:
                if member.get("material") != material_id:
                    issues.append(Issue("error", "steel_material_conflict", mid,
                                        f"مصالح رکورد ({material_id}) با مصالح عضو ({member.get('material')}) یکی نیست"))
                else:
                    issues.append(Issue("warning", "steel_unverified_material", mid,
                                        f"مصالح {material_id} داده ورودی کاربر است و منبع رسمی ندارد"))
                material_data = self.materials[material_id]
                if not isinstance(material_data, dict):
                    issues.append(Issue("error", "steel_bad_material_properties", mid,
                                        "داده‌های مصالح فولادی باید دیکشنری باشند"))
                else:
                    try:
                        _positive(material_data.get("E"), "مدول الاستیسیتهٔ مصالح فولاد")
                    except SpaceProjectError as exc:
                        issues.append(Issue("error", "steel_bad_material_properties", mid, str(exc)))
                    try:
                        poisson = _finite(material_data.get("nu"), "ضریب پواسون مصالح فولاد")
                        if not (-1.0 < poisson < 0.5):
                            raise SpaceProjectError("ضریب پواسون مصالح فولاد باید در بازهٔ باز (۱-، ۰٫۵) باشد")
                    except SpaceProjectError as exc:
                        issues.append(Issue("error", "steel_bad_material_properties", mid, str(exc)))

            if rec.get("reference") != self.STEEL_REFERENCE:
                issues.append(Issue("error", "steel_bad_reference", mid,
                                    "محور مرجع رکورد فولاد پشتیبانی نمی‌شود یا تغییر کرده است"))

            for key, label in (("effective_length_y", "طول مؤثر حول محور y"),
                               ("effective_length_z", "طول مؤثر حول محور z")):
                try:
                    _positive(rec.get(key), label)
                except SpaceProjectError as exc:
                    issues.append(Issue("error", "steel_bad_effective_length", mid, str(exc)))

            for key, label in (("lateral_brace_y", "مهار جانبی حول y"),
                               ("lateral_brace_z", "مهار جانبی حول z"),
                               ("end_torsion_restraint", "قید پیچشی انتهایی")):
                if not isinstance(rec.get(key), bool):
                    issues.append(Issue("error", "steel_bad_restraint_flag", mid,
                                        f"{label} باید مقدار بولی صریح باشد"))

            for key, label in (("section_modulus_y", "مدول مقطع الاستیک حول y"),
                               ("section_modulus_z", "مدول مقطع الاستیک حول z")):
                if key in rec and rec[key] is not None:
                    try:
                        _positive(rec[key], label)
                    except SpaceProjectError as exc:
                        issues.append(Issue("error", "steel_bad_section_modulus", mid, str(exc)))
        return issues

    # ---------- نمودار نیروهای داخلی ----------

    def analysis_model(self, name):
        """مدل تحلیل همان الگو یا ترکیب. فقط برای نتیجهٔ verified؛ برای بقیه خطا."""
        if self.result_status(name) != "verified":
            raise SpaceProjectError(f"مدل تحلیل {name!r} برای نمودار معتبر نیست (وضعیت: {self.result_status(name)})")
        _kind, combo = self._target(name)
        return build_combination_model(self._base_model(), self._case_objects(), combo)

    def member_diagram(self, name, member_id, n_points=16):
        """ایستگاه‌های نیروی داخلی یک عضو از نتیجهٔ verified و بارهای واقعی همان مدل."""
        from structpin.fem.internal_forces_3d import member_forces_at
        from structpin.services.member_diagrams import (
            UNITS, PLANE_INFO, governing, plane_series, shear_zero_stations, station_plan,
        )

        model = self.analysis_model(name)
        if member_id not in model.members:
            raise SpaceProjectError(f"عضو {member_id!r} در مدل نیست")
        if model.member_release_totals().get(member_id):
            raise SpaceProjectError(f"نمودار برای عضو {member_id} با رهایی انتها پشتیبانی نمی‌شود")
        result = self.verified_result(name)
        length = model.member_length(member_id)
        points = [row[0] for row in model.member_point_totals().get(member_id, [])]
        plan = station_plan(length, n_points, points)
        end_view = SimpleNamespace(member_end_actions=result["member_end_actions"])
        stations = member_forces_at(model, end_view, member_id, plan)
        # Within each point-load-free interval, Vy/Vz are linear under constant UDL.
        # Their exact zeros locate the interior extrema of Mz/My; include them in
        # both the plotted diagram and the member demand envelope.
        roots = shear_zero_stations(stations)
        if roots:
            expanded_plan = sorted(set(plan).union(roots), key=lambda row: (row[0], 0 if row[1] == "left" else 1))
            stations = member_forces_at(model, end_view, member_id, expanded_plan)
        series = {pl: plane_series(stations, pl) for pl in PLANE_INFO}
        return {
            "result": name,
            "member": member_id,
            "length": length,
            "units": dict(UNITS),
            "stations": stations,
            "planes": {pl: {"series": series[pl], "governing": governing(series[pl]),
                            "label": PLANE_INFO[pl]["label"]} for pl in PLANE_INFO},
            "point_load_positions": sorted(set(points)),
            "loads_in_member": {
                "udl": [r for r in self.cases.get(name, {}).get("udl", []) if r[0] == member_id],
            },
        }

    # ---------- تعریف، سریال‌سازی ----------

    def _definition(self):
        definition = self._core_definition()
        if self.steel_members:
            definition["steel_members"] = {m: dict(sorted(r.items())) for m, r in sorted(self.steel_members.items())}
        if self.concrete_sections:
            definition["concrete_sections"] = {
                name: {
                    "vertices": [list(point) for point in record["vertices"]],
                    "bars": [list(bar) for bar in record["bars"]],
                    "concrete_law": [list(point) for point in record["concrete_law"]],
                    "steel_law": None if record["steel_law"] is None
                    else [list(point) for point in record["steel_law"]],
                }
                for name, record in sorted(self.concrete_sections.items())
            }
        if self.steel_connections:
            definition["steel_connections"] = {
                name: dict(record) for name, record in sorted(self.steel_connections.items())
            }
        if self.steel_weld_groups:
            definition["steel_weld_groups"] = {
                name: dict(record) for name, record in sorted(self.steel_weld_groups.items())
            }
        return definition

    def _core_definition(self):
        return {
            "name": self.name,
            "units": dict(UNITS),
            "grids_x": dict(sorted(self.grids_x.items())),
            "grids_y": dict(sorted(self.grids_y.items())),
            "levels": dict(sorted(self.levels.items())),
            "nodes": {n: list(v) for n, v in sorted(self.nodes.items())},
            "members": {m: dict(sorted(d.items())) for m, d in sorted(self.members.items())},
            "materials": {k: dict(sorted(v.items())) for k, v in sorted(self.materials.items())},
            "sections": {k: dict(sorted(v.items())) for k, v in sorted(self.sections.items())},
            "restraints": {n: [bool(b) for b in f] for n, f in sorted(self.restraints.items())},
            "cases": {c: {"nodal": d["nodal"], "udl": d["udl"], "points": d["points"]}
                      for c, d in sorted(self.cases.items())},
            "combinations": {c: [list(f) for f in fs] for c, fs in sorted(self.combinations.items())},
        }

    def to_dict(self):
        definition = self._definition()
        digest = sha256_text(strict_json(definition))
        results = {}
        for name, entry in sorted(self.results.items()):
            if "failed" in entry:
                results[name] = {"fingerprint": entry["fingerprint"], "kind": entry["kind"],
                                 "failed": entry["failed"]}
            else:
                results[name] = {
                    "fingerprint": entry["fingerprint"],
                    "kind": entry["kind"],
                    "displacements": [[n] + list(v) for n, v in sorted(entry["displacements"].items())],
                    "reactions": [[n] + list(v) for n, v in sorted(entry["reactions"].items())],
                    "member_end_actions": [[m, list(a[0]), list(a[1])]
                                           for m, a in sorted(entry["member_end_actions"].items())],
                    "warnings": list(entry["warnings"]),
                }
        return {"schema": SCHEMA, "definition": definition, "digest": digest, "results": results}

    @classmethod
    def from_dict(cls, data):
        if not isinstance(data, dict) or data.get("schema") not in ({SCHEMA} | LEGACY_SCHEMAS):
            raise SpaceProjectError("نسخهٔ فایل پروژهٔ سه‌بعدی پشتیبانی نمی‌شود")
        definition = data.get("definition")
        if not isinstance(definition, dict):
            raise SpaceProjectError("بخش تعریف پروژه ناقص است")
        if definition.get("units", UNITS) != UNITS:
            raise SpaceProjectError(f"واحدهای پرونده {definition.get('units')} با واحدهای برنامه {UNITS} یکی نیست؛ تبدیل واحد پشتیبانی نمی‌شود")
        if sha256_text(strict_json(definition)) != data.get("digest"):
            raise SpaceProjectError("دیجست تعریف پروژه با محتوای فایل همخوان نیست (فایل دستکاری یا خراب است)")
        project = cls(definition["name"])
        for axis, store in (("x", definition["grids_x"]), ("y", definition["grids_y"])):
            for name, value in store.items():
                project.add_grid(axis, name, value)
        for name, value in definition["levels"].items():
            project.add_level(name, value)
        for name, mat in definition["materials"].items():
            project.add_material(name, mat["E"], mat["nu"], mat["alpha"], mat["rho"])
        for name, sec in definition["sections"].items():
            project.add_section(name, sec["A"], sec["Iy"], sec["Iz"], sec["J"])
        for nid, xyz in definition["nodes"].items():
            project.add_node(nid, *xyz)
        for mid, d in definition["members"].items():
            project.add_member(mid, d["i"], d["j"], d["material"], d["section"])
        for nid, flags in definition["restraints"].items():
            project.set_restraint(nid, **dict(zip(RESTRAINT_FIELDS, flags)))
        for cname in definition["cases"]:
            project.add_load_case(cname)
        for cname, data_case in definition["cases"].items():
            for row in data_case["nodal"]:
                project.add_nodal_load(cname, row[0], **dict(zip(NODAL_FIELDS, row[1:])))
            for row in data_case["udl"]:
                project.add_member_udl(cname, row[0], *row[1:])
            for row in data_case["points"]:
                project.add_member_point(cname, row[0], row[1], *row[2:])
        for cname, factors in definition["combinations"].items():
            project.add_combination(cname, {c: f for c, f in factors})
        steel_records = definition.get("steel_members", {})
        if not isinstance(steel_records, dict):
            raise SpaceProjectError("بخش رکوردهای فولادی در فایل پروژه معتبر نیست")
        steel_required = {
            "section", "material", "effective_length_y", "effective_length_z",
            "lateral_brace_y", "lateral_brace_z", "end_torsion_restraint", "reference",
        }
        for mid, rec in steel_records.items():
            if not isinstance(rec, dict):
                raise SpaceProjectError(f"رکورد فولاد عضو {mid!r} باید دیکشنری باشد")
            missing = steel_required - set(rec)
            if missing:
                raise SpaceProjectError(
                    f"رکورد فولاد عضو {mid!r} ناقص است: " + "، ".join(sorted(missing))
                )
            try:
                project.set_steel_member(mid, section=rec["section"], material=rec["material"],
                                         effective_length_y=rec["effective_length_y"],
                                         effective_length_z=rec["effective_length_z"],
                                         lateral_brace_y=rec["lateral_brace_y"],
                                         lateral_brace_z=rec["lateral_brace_z"],
                                         end_torsion_restraint=rec["end_torsion_restraint"],
                                         section_modulus_y=rec.get("section_modulus_y"),
                                         section_modulus_z=rec.get("section_modulus_z"),
                                         reference=rec["reference"])
            except (KeyError, TypeError, ValueError) as exc:
                raise SpaceProjectError(f"رکورد فولاد عضو {mid!r} معتبر نیست: {exc}") from exc
        concrete_definitions = definition.get("concrete_sections", {})
        if not isinstance(concrete_definitions, dict):
            raise SpaceProjectError("بخش مقاطع بتن در فایل پروژه معتبر نیست")
        for name, record in concrete_definitions.items():
            if not isinstance(record, dict) or "vertices" not in record or "concrete_law" not in record:
                raise SpaceProjectError(f"تعریف مقطع بتن {name!r} ناقص است")
            project.add_concrete_section(
                name, record["vertices"], bars=record.get("bars", ()),
                concrete_law_points=record["concrete_law"],
                steel_law_points=record.get("steel_law"),
            )
        steel_weld_definitions = definition.get("steel_weld_groups", {})
        if not isinstance(steel_weld_definitions, dict):
            raise SpaceProjectError("بخش گروه‌های جوش فولادی در فایل پروژه معتبر نیست")
        for name, record in steel_weld_definitions.items():
            try:
                from structpin.design.steel.weld_group_out_of_plane import weld_group_geometry_from_dict
                segments, member_id, section_id = weld_group_geometry_from_dict(record)
                project.add_steel_weld_group(name, member_id, section_id, segments)
            except (TypeError, KeyError, ValueError, OverflowError) as exc:
                raise SpaceProjectError(f"گروه جوش {name!r} معتبر نیست: {exc}") from exc
        steel_connection_definitions = definition.get("steel_connections", {})
        if not isinstance(steel_connection_definitions, dict):
            raise SpaceProjectError("بخش اتصالات فولادی در فایل پروژه معتبر نیست")
        for name, record in steel_connection_definitions.items():
            project.add_steel_connection(name, record)
        if project.digest() != data["digest"]:
            normalized_definition = dict(definition)
            for optional in ("concrete_sections", "steel_connections", "steel_weld_groups"):
                if normalized_definition.get(optional) == {}:
                    normalized_definition.pop(optional)
            if sha256_text(strict_json(normalized_definition)) != project.digest():
                raise SpaceProjectError("بازسازی تعریف پروژه با دیجست ذخیره‌شده همخوان نیست")
        for name, entry in data.get("results", {}).items():
            project.results[name] = _result_from_dict(entry)
        return project


def _result_from_dict(entry):
    if "failed" in entry:
        return {"fingerprint": entry["fingerprint"], "kind": entry["kind"], "failed": entry["failed"]}
    return {
        "fingerprint": entry["fingerprint"],
        "kind": entry["kind"],
        "displacements": {row[0]: tuple(row[1:]) for row in entry["displacements"]},
        "reactions": {row[0]: tuple(row[1:]) for row in entry["reactions"]},
        "member_end_actions": {row[0]: (tuple(row[1]), tuple(row[2])) for row in entry["member_end_actions"]},
        "warnings": tuple(entry["warnings"]),
    }


def save_space_project(project, path):
    """ذخیرهٔ اتمیک: ابتدا فایل موقت نوشته و سپس جایگزین می‌شود."""
    data = project.to_dict()
    text = json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(text)
    os.replace(tmp, path)


def load_space_project(path):
    with open(path, "r", encoding="utf-8") as fh:
        data = json.loads(fh.read())
    return SpaceProject.from_dict(data)


def report_text(project):
    """گزارش Markdown: فقط نتیجه‌های verified نمایش داده می‌شوند؛ stale و failed صریحاً اعلام می‌شوند."""
    lines = [f"# گزارش تحلیل قاب سه‌بعدی: {project.name}", ""]
    lines.append(f"- دیجست تعریف: `{project.digest()}`")
    lines.append(f"- واحدها: نیرو {UNITS['force']}، طول {UNITS['length']}، تنش {UNITS['stress']}")
    lines.append(f"- گره‌ها: {len(project.nodes)}؛ اعضا: {len(project.members)}؛ تکیه‌گاه‌ها: {len(project.restraints)}")
    lines.append("- ضوابط آیین‌نامه‌ای: هیچ کنترل آیین‌نامه‌ای در این گزارش انجام نشده است (NOT_VERIFIABLE).")
    lines.append("- مقطع و مصالح: ورودی کاربر؛ داده‌های رسمی کاتالوگ به کار نرفته‌اند.")
    issues = project.validate()
    lines.append(f"- اعتبارسنجی: {sum(i.severity == 'error' for i in issues)} خطا، "
                 f"{sum(i.severity == 'warning' for i in issues)} هشدار")
    lines.append("")
    lines.append("## وضعیت نتایج")
    for name in project.targets():
        lines.append(f"- {name}: {project.result_status(name)}")
    for name in project.targets():
        status = project.result_status(name)
        lines.append("")
        lines.append(f"## {name}")
        if status != "verified":
            lines.append(f"نتیجهٔ معتبر موجود نیست (وضعیت: {status}).")
            if status == "failed":
                lines.append(f"علت: {project.results[name]['failed']}")
            continue
        result = project.verified_result(name)
        lines.append("### واکنش‌ها")
        lines.append("| گره | Fx | Fy | Fz | Mx | My | Mz |")
        lines.append("|---|---|---|---|---|---|---|")
        for nid, v in sorted(result["reactions"].items()):
            lines.append(f"| {nid} | " + " | ".join(f"{c:.6g}" for c in v) + " |")
        lines.append("### تغییرمکان گره‌ها")
        lines.append("| گره | ux | uy | uz | rx | ry | rz |")
        lines.append("|---|---|---|---|---|---|---|")
        for nid, v in sorted(result["displacements"].items()):
            lines.append(f"| {nid} | " + " | ".join(f"{c:.6g}" for c in v) + " |")
        if result["warnings"]:
            lines.append("### هشدارهای موتور")
            lines.extend(f"- {w}" for w in result["warnings"])
    return "\n".join(lines) + "\n"

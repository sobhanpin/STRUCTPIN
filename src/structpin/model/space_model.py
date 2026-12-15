"""مدل داده‌ای قاب فضایی سه‌بعدی STRUCTPIN (شش درجه آزادی در هر گره).

این ماژول مستقل از مدل دوبعدی (structural_model.py) است و آن را تغییر نمی‌دهد.
هیچ محاسبه‌ای در این ماژول انجام نمی‌شود و واحدها اعمال نمی‌شوند؛ کاربر باید
یک دستگاه واحد ثابت را در تمام ورودی‌ها به کار ببرد (مثلاً N، m، Pa).

قرارداد درجات آزادی گره (سراسری):
    ux, uy, uz: انتقال در امتداد محورهای سراسری X، Y، Z.
    rx, ry, rz: دوران حول محورهای سراسری X، Y، Z (مثبت طبق قاعدهٔ دست راست).

قاعدهٔ اعتبارسنجی:
    SpaceModel.validate() تمام مقادیر عددی را پیش از هر محاسبه بررسی می‌کند:
    مختصات گره‌ها، مشخصات مصالح و مقاطع، بردار مرجع اعضا و تمام مؤلفه‌های بارهای گره‌ای
    باید متناهی (بدون NaN و بی‌نهایت) باشند. solve_space_frame قبل از هر مونتاژ
    این اعتبارسنجی را اجرا می‌کند.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from structpin.model.structural_model import ModelError

_LOAD_COMPONENTS = ("fx", "fy", "fz", "mx", "my", "mz")
_RESTRAINT_FLAGS = ("ux", "uy", "uz", "rx", "ry", "rz")


def _span(ni, nj):
    """اختلاف مختصات دو گره (ممکن است در float64 سرریز کند؛ بررسی در validate)."""
    return (nj.x - ni.x, nj.y - ni.y, nj.z - ni.z)


@dataclass(frozen=True)
class SpaceMaterial:
    name: str
    E: float      # مدول الاستیسیته
    nu: float     # ضریب پواسون؛ مدول برشی G = E / (2 (1 + nu))
    alpha: float = 0.0  # ضریب انبساط حرارتی خطی (بر واحد دما)
    rho: float = 0.0    # چگالی جرمی (برای تحلیل مودال)


@dataclass(frozen=True)
class SpaceSection:
    name: str
    A: float   # سطح مقطع
    Iy: float  # ممان اینرسی حول محور محلی y (خمش در صفحهٔ xz)
    Iz: float  # ممان اینرسی حول محور محلی z (خمش در صفحهٔ xy)
    J: float   # ثابت پیچشی


@dataclass(frozen=True)
class SpaceNode:
    id: int
    x: float
    y: float
    z: float


@dataclass(frozen=True)
class SpaceMember:
    id: int
    node_i: int
    node_j: int
    material: str
    section: str
    ref_vector: tuple | None = None  # بردار مرجع برای محور محلی z؛ پیش‌فرض در frame3d_element


@dataclass(frozen=True)
class SpaceRestraint:
    node: int
    ux: bool = False
    uy: bool = False
    uz: bool = False
    rx: bool = False
    ry: bool = False
    rz: bool = False


@dataclass(frozen=True)
class SpaceNodalLoad:
    node: int
    fx: float = 0.0
    fy: float = 0.0
    fz: float = 0.0
    mx: float = 0.0
    my: float = 0.0
    mz: float = 0.0


@dataclass(frozen=True)
class SpaceMemberUDL:
    """بار گسترده‌ی یکنواخت روی تمام طول عضو، در مؤلفه‌های محلی (x، y، z) عضو.

    qx در امتداد محور محلی عضو (محوری)، qy و qz عرضی. بار جزئی یا متغیر پشتیبانی نمی‌شود.
    """
    member: int
    qx: float = 0.0
    qy: float = 0.0
    qz: float = 0.0


@dataclass(frozen=True)
class SpaceMemberPoint:
    """بار متمرکز داخل عضو: مؤلفه‌های محلی (px, py, pz) در فاصلهٔ a از گره i (0 < a < L)."""
    member: int
    a: float
    px: float = 0.0
    py: float = 0.0
    pz: float = 0.0


@dataclass(frozen=True)
class SpaceMemberRelease:
    """آزادسازی DOFهای محلی یک انتهای عضو (end = 'i' یا 'j'؛ dofs از u، v، w، tx، ty، tz)."""
    member: int
    end: str
    dofs: tuple


@dataclass(frozen=True)
class SpaceMemberThermal:
    """بار حرارتی عضو: تغییر دمای میانگین dT_mean و گرادیان‌های دما در جهت محلی y و z.

    dT_mean: تغییر دمای میانگین مقطع (K)؛ gy = dT/dy و gz = dT/dz (K/m) در مختصات محلی.
    علامت‌ها: dT مثبت یعنی گرم شدن؛ gz = (T_بالا − T_پایین)/h برای وجه‌های z = ±h/2.
    """
    member: int
    dT_mean: float = 0.0
    gy: float = 0.0
    gz: float = 0.0


def _all_finite(values):
    return all(math.isfinite(v) for v in values)


class SpaceModel:
    """ظرف مدل قاب فضایی سه‌بعدی."""

    def __init__(self, name="Untitled"):
        self.name = name
        self.materials = {}
        self.sections = {}
        self.nodes = {}
        self.members = {}
        self.restraints = []
        self.nodal_loads = []
        self.member_udls = []
        self.member_points = []
        self.member_thermals = []
        self.member_releases = []

    @staticmethod
    def _add_unique(store, key, obj, kind):
        if key in store:
            raise ModelError(f"duplicate {kind} id {key!r}")
        store[key] = obj

    def add_material(self, name, E, nu, alpha=0.0, rho=0.0):
        self._add_unique(
            self.materials, name,
            SpaceMaterial(name, float(E), float(nu), float(alpha), float(rho)), "material",
        )

    def add_section(self, name, A, Iy, Iz, J):
        self._add_unique(
            self.sections,
            name,
            SpaceSection(name, float(A), float(Iy), float(Iz), float(J)),
            "section",
        )

    def add_node(self, node_id, x, y, z):
        self._add_unique(
            self.nodes, node_id, SpaceNode(node_id, float(x), float(y), float(z)), "node"
        )

    def add_member(self, member_id, node_i, node_j, material, section, ref_vector=None):
        ref = None if ref_vector is None else tuple(float(v) for v in ref_vector)
        self._add_unique(
            self.members,
            member_id,
            SpaceMember(member_id, node_i, node_j, material, section, ref),
            "member",
        )

    def add_restraint(self, node, ux=False, uy=False, uz=False, rx=False, ry=False, rz=False):
        self.restraints.append(SpaceRestraint(node, ux, uy, uz, rx, ry, rz))

    def add_nodal_load(self, node, fx=0.0, fy=0.0, fz=0.0, mx=0.0, my=0.0, mz=0.0):
        self.nodal_loads.append(
            SpaceNodalLoad(node, float(fx), float(fy), float(fz), float(mx), float(my), float(mz))
        )

    def add_member_udl(self, member, qx=0.0, qy=0.0, qz=0.0):
        self.member_udls.append(SpaceMemberUDL(member, float(qx), float(qy), float(qz)))

    def add_member_release(self, member, end, dofs):
        """آزادسازی DOFهای محلی در انتهای 'i' یا 'j' (مثلاً ('tz',) برای مفصل خمشی در صفحهٔ xy)."""
        self.member_releases.append(SpaceMemberRelease(member, end, tuple(dofs)))

    def member_release_totals(self):
        """آزادسازی‌ها به تفکیک عضو: {member_id: frozenset((end, dof), ...)}."""
        out = {}
        for r in self.member_releases:
            out.setdefault(r.member, set()).update((r.end, d) for d in r.dofs)
        return {k: frozenset(v) for k, v in out.items()}

    def add_member_thermal(self, member, dT_mean=0.0, gy=0.0, gz=0.0):
        self.member_thermals.append(
            SpaceMemberThermal(member, float(dT_mean), float(gy), float(gz))
        )

    def member_thermal_totals(self):
        """بار حرارتی به تفکیک عضو: {member_id: (dT_mean, gy, gz)} (جمع آثار حرارتی)."""
        totals = {}
        for t in self.member_thermals:
            dT, gy, gz = totals.get(t.member, (0.0, 0.0, 0.0))
            totals[t.member] = (dT + t.dT_mean, gy + t.gy, gz + t.gz)
        return totals

    def add_member_point(self, member, a, px=0.0, py=0.0, pz=0.0):
        self.member_points.append(SpaceMemberPoint(member, float(a), float(px), float(py), float(pz)))

    def member_point_totals(self):
        """بارهای متمرکز به تفکیک عضو: {member_id: [(a, px, py, pz), ...]} با ترتیب ورود."""
        out = {}
        for p in self.member_points:
            out.setdefault(p.member, []).append((p.a, p.px, p.py, p.pz))
        return out

    def member_load_totals(self):
        """مجموع بارهای گسترده به تفکیک عضو: {member_id: (qx, qy, qz)}."""
        totals = {}
        for u in self.member_udls:
            qx, qy, qz = totals.get(u.member, (0.0, 0.0, 0.0))
            totals[u.member] = (qx + u.qx, qy + u.qy, qz + u.qz)
        return totals

    def member_length(self, member_id):
        m = self.members[member_id]
        ni = self.nodes[m.node_i]
        nj = self.nodes[m.node_j]
        return math.hypot(*_span(ni, nj))

    def validate(self, min_length=1e-9):
        """فهرست پیام‌های خطای انسانی‌خوان؛ لیست خالی یعنی ورودی‌ها برای حل معتبرند.

        تشخیص ناپایداری (قیود ناکافی) در solve_space_frame انجام می‌شود، نه اینجا.
        """
        errors = []
        if not self.nodes:
            errors.append("model has no nodes")
        if not self.members:
            errors.append("model has no members")

        for node in self.nodes.values():
            if not _all_finite((node.x, node.y, node.z)):
                errors.append(
                    f"node {node.id}: coordinates must be finite "
                    f"(x={node.x}, y={node.y}, z={node.z})"
                )

        for mat in self.materials.values():
            if not math.isfinite(mat.alpha):
                errors.append(f"material {mat.name!r}: alpha must be finite (got {mat.alpha})")
            if not (math.isfinite(mat.rho) and mat.rho >= 0.0):
                errors.append(f"material {mat.name!r}: rho must be finite and non-negative (got {mat.rho})")
            if not (math.isfinite(mat.E) and mat.E > 0.0):
                errors.append(f"material {mat.name!r}: E must be positive and finite (got {mat.E})")
            if not (math.isfinite(mat.nu) and -1.0 < mat.nu < 0.5):
                errors.append(
                    f"material {mat.name!r}: nu must be finite and satisfy -1 < nu < 0.5 (got {mat.nu})"
                )

        for sec in self.sections.values():
            for label, value in (("A", sec.A), ("Iy", sec.Iy), ("Iz", sec.Iz), ("J", sec.J)):
                if not (math.isfinite(value) and value > 0.0):
                    errors.append(
                        f"section {sec.name!r}: {label} must be positive and finite (got {value})"
                    )

        used_nodes = set()
        pairs = set()
        for m in self.members.values():
            missing = [n for n in (m.node_i, m.node_j) if n not in self.nodes]
            if missing:
                errors.append(f"member {m.id}: missing node(s) {missing}")
                continue
            if m.node_i == m.node_j:
                errors.append(f"member {m.id}: both ends on node {m.node_i}")
                continue
            used_nodes.update((m.node_i, m.node_j))
            if m.material not in self.materials:
                errors.append(f"member {m.id}: unknown material {m.material!r}")
            if m.section not in self.sections:
                errors.append(f"member {m.id}: unknown section {m.section!r}")
            ni, nj = self.nodes[m.node_i], self.nodes[m.node_j]
            span = _span(ni, nj)
            if not _all_finite(span):
                errors.append(f"member {m.id}: coordinate difference overflows float64")
            elif not math.isfinite(math.hypot(*span)):
                errors.append(f"member {m.id}: member length overflows float64")
            elif math.hypot(*span) < min_length:
                errors.append(f"member {m.id}: zero length")
            if m.ref_vector is not None:
                ref = m.ref_vector
                if len(ref) != 3:
                    errors.append(f"member {m.id}: ref_vector must have exactly three components")
                elif not _all_finite(ref):
                    errors.append(f"member {m.id}: ref_vector components must be finite (got {ref})")
                elif math.hypot(*ref) == 0.0:
                    errors.append(f"member {m.id}: ref_vector must not be the zero vector")
            pair = frozenset((m.node_i, m.node_j))
            if pair in pairs:
                errors.append(
                    f"member {m.id}: duplicate element between nodes {m.node_i} and {m.node_j}"
                )
            pairs.add(pair)

        for nid in sorted(self.nodes):
            if nid not in used_nodes:
                errors.append(f"node {nid} is disconnected")

        for r in self.restraints:
            if r.node not in self.nodes:
                errors.append(f"restraint references missing node {r.node}")
            for name in _RESTRAINT_FLAGS:
                flag = getattr(r, name)
                if not isinstance(flag, bool):
                    errors.append(
                        f"restraint on node {r.node}: flag {name} must be a bool "
                        f"(got {flag!r} of type {type(flag).__name__})"
                    )

        for u in self.member_udls:
            if u.member not in self.members:
                errors.append(f"member load references missing member {u.member}")
            if not _all_finite((u.qx, u.qy, u.qz)):
                errors.append(f"member load on member {u.member}: components must be finite")

        valid_dofs = ("u", "v", "w", "tx", "ty", "tz")
        for rel in self.member_releases:
            if rel.member not in self.members:
                errors.append(f"release references missing member {rel.member}")
            if rel.end not in ("i", "j"):
                errors.append(f"release on member {rel.member}: end must be 'i' or 'j' (got {rel.end!r})")
            if not rel.dofs:
                errors.append(f"release on member {rel.member}: no DOF listed")
            for name in rel.dofs:
                if name not in valid_dofs:
                    errors.append(f"release on member {rel.member}: unknown DOF {name!r}")

        for t in self.member_thermals:
            if t.member not in self.members:
                errors.append(f"thermal load references missing member {t.member}")
            elif not _all_finite((t.dT_mean, t.gy, t.gz)):
                errors.append(f"thermal load on member {t.member}: values must be finite")

        for p in self.member_points:
            if p.member not in self.members:
                errors.append(f"point load references missing member {p.member}")
                continue
            if not _all_finite((p.a, p.px, p.py, p.pz)):
                errors.append(f"point load on member {p.member}: values must be finite")
                continue
            mem = self.members[p.member]
            if mem.node_i in self.nodes and mem.node_j in self.nodes:
                L = self.member_length(p.member)
                if not (0.0 < p.a < L):
                    errors.append(
                        f"point load on member {p.member}: position a={p.a} must satisfy 0 < a < L={L}"
                    )

        for ld in self.nodal_loads:
            if ld.node not in self.nodes:
                errors.append(f"nodal load references missing node {ld.node}")
            for name in _LOAD_COMPONENTS:
                value = getattr(ld, name)
                if not math.isfinite(value):
                    errors.append(
                        f"nodal load on node {ld.node}: component {name} must be finite (got {value})"
                    )

        return errors

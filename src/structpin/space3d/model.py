"""مدل داده‌ای قاب فضایی سه‌بعدی STRUCTPIN (۶ درجه آزادی در هر گره).

این مدل مستقل از model/structural_model.py (مدل دوبعدی) است تا کد موجود بدون تغییر بماند.
هیچ محاسبهٔ مهندسی در این ماژول انجام نمی‌شود؛ فقط داده و اعتبارسنجی ساختاری.

واحدها اجباری نیستند؛ کاربر باید یک دستگاه یکدست (مثلاً N، m، Pa) به کار ببرد.
ترتیب درجات آزادی هر گره: ux، uy، uz، rx، ry، rz.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from structpin.model.structural_model import ModelError
from structpin.space3d.element import local_axes

DOF_NAMES = ("ux", "uy", "uz", "rx", "ry", "rz")
DOF_PER_NODE = len(DOF_NAMES)
_MIN_LENGTH = 1e-9


class ModelError3D(ModelError):
    """مدل قاب سه‌بعدی نامعتبر است."""


@dataclass(frozen=True)
class Material3D:
    name: str
    E: float
    nu: float

    @property
    def G(self) -> float:
        return self.E / (2.0 * (1.0 + self.nu))


@dataclass(frozen=True)
class Section3D:
    name: str
    A: float
    Iy: float
    Iz: float
    J: float


@dataclass(frozen=True)
class Node3D:
    id: int
    x: float
    y: float
    z: float


@dataclass(frozen=True)
class Member3D:
    id: int
    node_i: int
    node_j: int
    material: str
    section: str
    ref: tuple | None = None


@dataclass(frozen=True)
class Restraint3D:
    node: int
    ux: bool = False
    uy: bool = False
    uz: bool = False
    rx: bool = False
    ry: bool = False
    rz: bool = False


@dataclass(frozen=True)
class NodalLoad3D:
    node: int
    fx: float = 0.0
    fy: float = 0.0
    fz: float = 0.0
    mx: float = 0.0
    my: float = 0.0
    mz: float = 0.0


def _add_unique(store, key, obj, kind):
    if key in store:
        raise ModelError3D(f"شناسهٔ تکراری {kind} {key!r}")
    store[key] = obj


class SpaceModel:
    """ظرف مدل قاب سه‌بعدی."""

    def __init__(self, name="Untitled"):
        self.name = name
        self.materials = {}
        self.sections = {}
        self.nodes = {}
        self.members = {}
        self.restraints = []
        self.nodal_loads = []

    def add_material(self, name, E, nu):
        _add_unique(self.materials, name, Material3D(name, float(E), float(nu)), "مصالح")

    def add_section(self, name, A, Iy, Iz, J):
        _add_unique(
            self.sections,
            name,
            Section3D(name, float(A), float(Iy), float(Iz), float(J)),
            "مقطع",
        )

    def add_node(self, node_id, x, y, z):
        _add_unique(self.nodes, node_id, Node3D(node_id, float(x), float(y), float(z)), "گره")

    def add_member(self, member_id, node_i, node_j, material, section, ref=None):
        ref_t = None
        if ref is not None:
            ref_t = tuple(float(c) for c in ref)
            if len(ref_t) != 3:
                raise ModelError3D("بردار مرجع عضو باید سه مؤلفه داشته باشد")
        _add_unique(
            self.members,
            member_id,
            Member3D(member_id, node_i, node_j, material, section, ref_t),
            "عضو",
        )

    def add_restraint(self, node, ux=False, uy=False, uz=False, rx=False, ry=False, rz=False):
        self.restraints.append(Restraint3D(node, ux, uy, uz, rx, ry, rz))

    def add_nodal_load(self, node, fx=0.0, fy=0.0, fz=0.0, mx=0.0, my=0.0, mz=0.0):
        self.nodal_loads.append(
            NodalLoad3D(node, float(fx), float(fy), float(fz), float(mx), float(my), float(mz))
        )

    def coords(self, node_id):
        n = self.nodes[node_id]
        return (n.x, n.y, n.z)

    def member_length(self, member_id):
        m = self.members[member_id]
        pi, pj = self.coords(m.node_i), self.coords(m.node_j)
        return math.sqrt(sum((b - a) ** 2 for a, b in zip(pi, pj)))

    def validate(self, min_length=_MIN_LENGTH):
        """فهرست پیام‌های خطا (خالی یعنی مدل از نظر ساختاری معتبر است)."""
        errors = []
        if not self.nodes:
            errors.append("مدل گره ندارد")
        if not self.members:
            errors.append("مدل عضو ندارد")

        for mat in self.materials.values():
            if not (math.isfinite(mat.E) and mat.E > 0.0):
                errors.append(f"مصالح {mat.name!r}: E باید مثبت و متناهی باشد")
            if not (math.isfinite(mat.nu) and -1.0 < mat.nu < 0.5):
                errors.append(f"مصالح {mat.name!r}: نسبت پواسون باید در بازهٔ (-1، 0.5) باشد")

        for sec in self.sections.values():
            for label, value in (("A", sec.A), ("Iy", sec.Iy), ("Iz", sec.Iz), ("J", sec.J)):
                if not (math.isfinite(value) and value > 0.0):
                    errors.append(f"مقطع {sec.name!r}: {label} باید مثبت و متناهی باشد")

        for node in self.nodes.values():
            if not all(math.isfinite(c) for c in (node.x, node.y, node.z)):
                errors.append(f"گره {node.id}: مختصات باید متناهی باشد")

        used = set()
        pairs = set()
        for mem in self.members.values():
            missing = [n for n in (mem.node_i, mem.node_j) if n not in self.nodes]
            if missing:
                errors.append(f"عضو {mem.id}: گره‌های ناموجود {missing}")
                continue
            if mem.node_i == mem.node_j:
                errors.append(f"عضو {mem.id}: هر دو انتها روی گره {mem.node_i} هستند")
                continue
            if mem.material not in self.materials:
                errors.append(f"عضو {mem.id}: مصالح ناموجود {mem.material!r}")
            if mem.section not in self.sections:
                errors.append(f"عضو {mem.id}: مقطع ناموجود {mem.section!r}")
            if self.member_length(mem.id) < min_length:
                errors.append(f"عضو {mem.id}: طول صفر")
                continue
            pair = frozenset((mem.node_i, mem.node_j))
            if pair in pairs:
                errors.append(f"عضو {mem.id}: المان تکراری بین گره‌های {mem.node_i} و {mem.node_j}")
            pairs.add(pair)
            used.update((mem.node_i, mem.node_j))
            try:
                local_axes(self.coords(mem.node_i), self.coords(mem.node_j), mem.ref)
            except ValueError as exc:
                errors.append(f"عضو {mem.id}: {exc}")

        for nid in sorted(self.nodes):
            if nid not in used:
                errors.append(f"گره {nid} بی‌اتصال است")

        for r in self.restraints:
            if r.node not in self.nodes:
                errors.append(f"تکیه‌گاه: گره {r.node} ناموجود است")
            if not all(isinstance(getattr(r, name), bool) for name in DOF_NAMES):
                errors.append(f"تکیه‌گاه گره {r.node}: پرچم‌های قید باید bool باشند")

        for ld in self.nodal_loads:
            if ld.node not in self.nodes:
                errors.append(f"بار گره‌ای: گره {ld.node} ناموجود است")
            values = (ld.fx, ld.fy, ld.fz, ld.mx, ld.my, ld.mz)
            if not all(math.isfinite(v) for v in values):
                errors.append(f"بار گره‌ای گره {ld.node}: مقادیر باید متناهی باشند")

        return errors

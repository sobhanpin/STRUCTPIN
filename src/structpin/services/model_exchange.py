"""تبادل مدل: JSON (کامل) و CSV (پوشهٔ جداول مستند). واردسازی اتمیک و اعتبارسنجی‌شده.

اصول:
- واردسازی هرگز پروژهٔ فعال را تغییر نمی‌دهد. مدل جدید ساخته می‌شود و فقط در صورت نبود هیچ خطایی برگردانده
  می‌شود؛ در غیر این صورت ExchangeError با فهرست کامل خطاها (نه فقط اولین خطا) پرتاب می‌شود.
- JSON همان قالب پروژه است (structpin.space_project/1) و کامل است: تعریف، رکوردهای فولادی و نتیجه‌ها با fingerprint.
- CSV فقط مدل تعریف‌شده را نگه می‌دارد؛ نتیجه‌ها، دیجست‌ها و سابقهٔ تحلیل صادر نمی‌شوند و گزارش صادرات این را صریح
  اعلام می‌کند.
- واحدها ثابت‌اند: طول m، نیرو N، تنش Pa، ممان N·m. فایل با واحد دیگر رد می‌شود (تبدیل ضمنی وجود ندارد).
"""

import csv
import os
from dataclasses import dataclass, field

from structpin.services.space_project import (
    UNITS, SpaceProject, SpaceProjectError, load_space_project, save_space_project,
)

CSV_SCHEMA_VERSION = "structpin.model_exchange.csv/1"

# هر جدول: ترتیب و نام ستون‌ها (اجباری و دقیق). همین ساختار در docs/CSV_SCHEMA.md مستند است.
CSV_TABLES = {
    "metadata": ("key", "value"),
    "grids": ("axis", "name", "coordinate_m"),
    "levels": ("name", "z_m"),
    "materials": ("name", "E_Pa", "nu", "alpha_per_K", "rho_kg_m3"),
    "sections": ("name", "A_m2", "Iy_m4", "Iz_m4", "J_m4"),
    "nodes": ("id", "x_m", "y_m", "z_m"),
    "members": ("id", "node_i", "node_j", "material", "section"),
    "restraints": ("node", "ux", "uy", "uz", "rx", "ry", "rz"),
    "load_cases": ("name",),
    "nodal_loads": ("case", "node", "fx_N", "fy_N", "fz_N", "mx_Nm", "my_Nm", "mz_Nm"),
    "member_udl": ("case", "member", "qx_N_per_m", "qy_N_per_m", "qz_N_per_m"),
    "member_points": ("case", "member", "a_m", "px_N", "py_N", "pz_N"),
    "combinations": ("name", "case", "factor"),
    "steel_records": ("member", "section", "material", "effective_length_y_m", "effective_length_z_m",
                      "lateral_brace_y", "lateral_brace_z", "end_torsion_restraint", "reference"),
}
REQUIRED_METADATA_KEYS = ("schema", "project_name", "length_unit", "force_unit", "stress_unit")
from structpin.unit_names import FORCE as _FORCE, LENGTH as _LENGTH, STRESS as _STRESS  # noqa: E402
UNIT_KEYS = {"length_unit": _LENGTH, "force_unit": _FORCE, "stress_unit": _STRESS}
RESTRAINT_COLUMNS = ("ux", "uy", "uz", "rx", "ry", "rz")
NODAL_COLUMNS = ("fx_N", "fy_N", "fz_N", "mx_Nm", "my_Nm", "mz_Nm")
NODAL_FIELDS = ("fx", "fy", "fz", "mx", "my", "mz")
NOT_REPRESENTED_IN_CSV = (
    "نتیجه‌های تحلیل (جابه‌جایی، واکنش، نیروهای انتهایی) و وضعیت آن‌ها",
    "دیجست و سابقهٔ تحلیل (fingerprint)",
    "نقشهٔ مختصات طراحی (در صورت وجود، فقط با JSON منتقل می‌شود)",
)


class ExchangeError(SpaceProjectError):
    """خطای واردسازی؛ ``errors`` فهرست کامل پیام‌ها (هر پیام شامل جدول، ردیف و علت) است."""

    def __init__(self, errors):
        self.errors = tuple(errors)
        super().__init__("واردسازی رد شد؛ هیچ تغییری در پروژهٔ فعال ایجاد نشد:\n" + "\n".join(self.errors))


@dataclass(frozen=True)
class ExportReport:
    path: str
    format: str
    tables: tuple
    not_represented: tuple


@dataclass
class _Collector:
    errors: list = field(default_factory=list)

    def add(self, table, row_no, message):
        where = f"{table} ردیف {row_no}" if row_no else table
        self.errors.append(f"[{where}] {message}")


# ---------------------------------------------------------------- JSON

def export_json(project, path):
    """JSON کامل: تعریف، رکوردهای فولادی و نتیجه‌ها با fingerprint. کاملاً قابل بازخوانی."""
    save_space_project(project, path)
    return ExportReport(path=path, format="json", tables=("project",), not_represented=())


def import_json(path):
    """بازخوانی JSON. اعتبارسنجی کامل در from_dict؛ یک پروژهٔ جدید یا خطا. هیچ حالت نیمه‌کاره‌ای وجود ندارد."""
    try:
        project = load_space_project(path)
    except SpaceProjectError as exc:
        raise ExchangeError([f"[json] {exc}"]) from exc
    except (OSError, ValueError) as exc:
        raise ExchangeError([f"[json] فایل خوانده یا تجزیه نشد: {exc}"]) from exc
    return project


# ---------------------------------------------------------------- CSV: export

def _fmt(value):
    if isinstance(value, bool):
        return "1" if value else "0"
    return repr(float(value)) if isinstance(value, float) else str(value)


def _write(path, header, rows):
    with open(path, "w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(header)
        for row in rows:
            writer.writerow(row)


def export_csv(project, directory):
    """پوشهٔ CSV با یک جدول برای هر نوع موجودیت. خروجی قطعی (ترتیب مرتب)."""
    os.makedirs(directory, exist_ok=True)
    tables = {}
    tables["metadata"] = [("schema", CSV_SCHEMA_VERSION), ("project_name", project.name),
                          ("length_unit", UNITS["length"]), ("force_unit", UNITS["force"]),
                          ("stress_unit", UNITS["stress"])]
    tables["grids"] = ([("x", n, _fmt(v)) for n, v in sorted(project.grids_x.items())]
                       + [("y", n, _fmt(v)) for n, v in sorted(project.grids_y.items())])
    tables["levels"] = [(n, _fmt(v)) for n, v in sorted(project.levels.items())]
    tables["materials"] = [(n, _fmt(m["E"]), _fmt(m["nu"]), _fmt(m["alpha"]), _fmt(m["rho"]))
                           for n, m in sorted(project.materials.items())]
    tables["sections"] = [(n, _fmt(s["A"]), _fmt(s["Iy"]), _fmt(s["Iz"]), _fmt(s["J"]))
                          for n, s in sorted(project.sections.items())]
    tables["nodes"] = [(n, _fmt(x), _fmt(y), _fmt(z)) for n, (x, y, z) in sorted(project.nodes.items())]
    tables["members"] = [(m, d["i"], d["j"], d["material"] or "", d["section"] or "")
                         for m, d in sorted(project.members.items())]
    tables["restraints"] = [(n, *[_fmt(b) for b in flags]) for n, flags in sorted(project.restraints.items())]
    tables["load_cases"] = [(n,) for n in sorted(project.cases)]
    nodal, udl, points = [], [], []
    for cname in sorted(project.cases):
        data = project.cases[cname]
        for row in sorted(data["nodal"], key=lambda r: r[0]):
            nodal.append((cname, row[0], *[_fmt(v) for v in row[1:]]))
        for row in sorted(data["udl"], key=lambda r: r[0]):
            udl.append((cname, row[0], *[_fmt(v) for v in row[1:]]))
        for row in sorted(data["points"], key=lambda r: (r[0], r[1])):
            points.append((cname, row[0], *[_fmt(v) for v in row[1:]]))
    tables["nodal_loads"] = nodal
    tables["member_udl"] = udl
    tables["member_points"] = points
    combos = []
    for cname in sorted(project.combinations):
        for case, factor in project.combinations[cname]:
            combos.append((cname, case, _fmt(factor)))
    tables["combinations"] = combos
    tables["steel_records"] = [
        (m, r["section"], r["material"], _fmt(r["effective_length_y"]), _fmt(r["effective_length_z"]),
         _fmt(r["lateral_brace_y"]), _fmt(r["lateral_brace_z"]), _fmt(r["end_torsion_restraint"]), r["reference"])
        for m, r in sorted(project.steel_members.items())]
    for name, rows in tables.items():
        header = CSV_TABLES[name]
        _write(os.path.join(directory, f"{name}.csv"), header, rows)
    return ExportReport(path=directory, format="csv", tables=tuple(CSV_TABLES),
                        not_represented=NOT_REPRESENTED_IN_CSV)


# ---------------------------------------------------------------- CSV: import

def _read(directory, name, errors):
    path = os.path.join(directory, f"{name}.csv")
    if not os.path.isfile(path):
        if name in ("metadata", "nodes", "members", "materials", "sections"):
            errors.add(name, 0, "فایل جدول اجباری نیست")
        return None
    with open(path, "r", encoding="utf-8", newline="") as fh:
        reader = csv.reader(fh)
        try:
            header = tuple(next(reader))
        except StopIteration:
            errors.add(name, 0, "جدول خالی است (سرستون ندارد)")
            return None
        expected = CSV_TABLES[name]
        if header != expected:
            errors.add(name, 0, f"سرستون‌ها باید دقیقاً {list(expected)} باشند؛ دریافت شد {list(header)}")
            return None
        rows = []
        for line_no, row in enumerate(reader, start=2):
            if not any(cell.strip() for cell in row):
                continue
            if len(row) != len(expected):
                errors.add(name, line_no, f"تعداد ستون‌ها {len(row)} است؛ باید {len(expected)} باشد")
                continue
            rows.append((line_no, [c.strip() for c in row]))
        return rows


def _float(errors, name, line, text, col):
    try:
        value = float(text)
    except ValueError:
        errors.add(name, line, f"ستون {col}: عدد نیست ({text!r})")
        return None
    if value != value or value in (float("inf"), float("-inf")):
        errors.add(name, line, f"ستون {col}: مقدار متناهی نیست")
        return None
    return value


def _bool(errors, name, line, text, col):
    if text in ("1", "true", "TRUE", "True"):
        return True
    if text in ("0", "false", "FALSE", "False"):
        return False
    errors.add(name, line, f"ستون {col}: مقدار منطقی باید 0/1 یا true/false باشد ({text!r})")
    return None


def import_csv(directory):
    """واردسازی پوشهٔ CSV. همهٔ جدول‌ها و ارجاع‌ها بررسی می‌شوند؛ هر خطا جمع می‌شود. موفقیت فقط با هیچ خطا."""
    errors = _Collector()
    if not os.path.isdir(directory):
        raise ExchangeError([f"[csv] پوشه وجود ندارد: {directory}"])
    raw = {name: _read(directory, name, errors) for name in CSV_TABLES}

    meta = {}
    for line, row in raw["metadata"] or []:
        meta[row[0]] = row[1]
    for key in REQUIRED_METADATA_KEYS:
        if key not in meta:
            errors.add("metadata", 0, f"کلید اجباری {key!r} وجود ندارد")
    if meta.get("schema") and meta["schema"] != CSV_SCHEMA_VERSION:
        errors.add("metadata", 0, f"نسخهٔ طرح {meta['schema']!r} پشتیبانی نمی‌شود")
    for key, expected in UNIT_KEYS.items():
        if key in meta and meta[key] != expected:
            errors.add("metadata", 0, f"واحد {key} باید {expected!r} باشد؛ دریافت شد {meta[key]!r} (تبدیل واحد پشتیبانی نمی‌شود)")
    unit_problem = any("واحد" in e or "schema" in e or "کلید اجباری" in e or "نسخهٔ طرح" in e
                       for e in errors.errors)
    if unit_problem:
        # مقادیر در واحد نادرست نمی‌توانند ساخته شوند؛ همهٔ خطاهای دیگر (خواندن) هم گزارش می‌شوند.
        raise ExchangeError(errors.errors)

    try:
        project = SpaceProject(meta.get("project_name", "Imported"))
    except SpaceProjectError as exc:
        raise ExchangeError([f"[metadata] {exc}"]) from exc

    def run(table, fn):
        for line, row in raw[table] or []:
            try:
                fn(line, row)
            except (SpaceProjectError, ValueError) as exc:
                errors.add(table, line, str(exc))

    def f(table, line, row, i):
        return _float(errors, table, line, row[i], CSV_TABLES[table][i])

    def add_material(line, row):
        vals = [f("materials", line, row, i) for i in range(1, 5)]
        if None in vals:
            return
        project.add_material(row[0], vals[0], vals[1], vals[2], vals[3])

    def add_section(line, row):
        vals = [f("sections", line, row, i) for i in range(1, 5)]
        if None in vals:
            return
        project.add_section(row[0], *vals)

    def add_grid(line, row):
        if row[0] not in ("x", "y"):
            raise SpaceProjectError(f"محور باید x یا y باشد ({row[0]!r})")
        v = f("grids", line, row, 2)
        if v is not None:
            project.add_grid(row[0], row[1], v)

    def add_level(line, row):
        v = f("levels", line, row, 1)
        if v is not None:
            project.add_level(row[0], v)

    def add_node(line, row):
        vals = [f("nodes", line, row, i) for i in (1, 2, 3)]
        if None in vals:
            return
        project.add_node(row[0], *vals)

    def add_member(line, row):
        project.add_member(row[0], row[1], row[2], material=row[3] or None, section=row[4] or None)

    def add_restraint(line, row):
        flags = [_bool(errors, "restraints", line, row[i], RESTRAINT_COLUMNS[i - 1]) for i in range(1, 7)]
        if None in flags:
            return
        project.set_restraint(row[0], **dict(zip(RESTRAINT_COLUMNS, flags)))

    def add_case(line, row):
        project.add_load_case(row[0])

    def add_nodal(line, row):
        vals = [f("nodal_loads", line, row, i) for i in range(2, 8)]
        if None in vals:
            return
        project.add_nodal_load(row[0], row[1], **dict(zip(NODAL_FIELDS, vals)))

    def add_udl(line, row):
        vals = [f("member_udl", line, row, i) for i in (2, 3, 4)]
        if None in vals:
            return
        project.add_member_udl(row[0], row[1], qx=vals[0], qy=vals[1], qz=vals[2])

    def add_point(line, row):
        vals = [f("member_points", line, row, i) for i in (2, 3, 4, 5)]
        if None in vals:
            return
        project.add_member_point(row[0], row[1], vals[0], px=vals[1], py=vals[2], pz=vals[3])

    # ترتیب ساخت: موجودیت‌های پایه، سپس وابسته‌ها
    run("grids", add_grid)
    run("levels", add_level)
    run("materials", add_material)
    run("sections", add_section)
    run("nodes", add_node)
    run("members", add_member)
    run("restraints", add_restraint)
    run("load_cases", add_case)
    run("nodal_loads", add_nodal)
    run("member_udl", add_udl)
    run("member_points", add_point)

    combos = {}
    for line, row in raw["combinations"] or []:
        factor = f("combinations", line, row, 2)
        if factor is None:
            continue
        combos.setdefault(row[0], {})
        if row[1] in combos[row[0]]:
            errors.add("combinations", line, f"ضریب تکراری برای الگوی {row[1]!r} در ترکیب {row[0]!r}")
            continue
        combos[row[0]][row[1]] = factor
    for cname, factors in combos.items():
        try:
            project.add_combination(cname, factors)
        except SpaceProjectError as exc:
            errors.add("combinations", 0, f"ترکیب {cname!r}: {exc}")

    for line, row in raw["steel_records"] or []:
        vals = [f("steel_records", line, row, i) for i in (3, 4)]
        flags = [_bool(errors, "steel_records", line, row[i], CSV_TABLES["steel_records"][i]) for i in (5, 6, 7)]
        if None in vals or None in flags:
            continue
        try:
            project.set_steel_member(row[0], section=row[1], material=row[2], effective_length_y=vals[0],
                                     effective_length_z=vals[1], lateral_brace_y=flags[0],
                                     lateral_brace_z=flags[1], end_torsion_restraint=flags[2], reference=row[8])
        except SpaceProjectError as exc:
            errors.add("steel_records", line, str(exc))

    if errors.errors:
        raise ExchangeError(errors.errors)
    # اعتبارسنجی نهایی مدل: ارجاع‌های شکسته (مثل بار روی عضو ناموجود) پیش از تحویل خطا می‌شوند
    blocking = [i for i in project.validate() if i.severity == "error" and i.code in
                ("load_bad_node", "load_bad_member", "duplicate_member", "name_clash",
                 "steel_stale", "steel_bad_section", "steel_bad_material")]
    if blocking:
        raise ExchangeError([f"[{i.code}] {i.message}" for i in blocking])
    return project

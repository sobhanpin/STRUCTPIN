"""گردش کار تقاضا در برابر ظرفیت برای عضو فولادی.

اصول:
- تقاضا فقط از پوشش نیاز (member_envelope) و از نتیجه‌های verified می‌آید. هیچ ضریب بار آیین‌نامه‌ای ندارد.
- ظرفیت فقط از منبع رسمی احراز‌شده می‌آید. این پروژه هنوز هیچ ویرایش آیین‌نامه‌ای رسمی پین نکرده است؛ پس
  ظرفیت برای همهٔ حالت‌های حدی NOT_VERIFIABLE است.
- نسبت تقاضا به ظرفیت و PASS/FAIL فقط وقتی تعریف می‌شوند که ظرفیت رسمی صریحاً داده شده باشد. در مسیر تولیدی
  این ظرفیت هرگز داده نمی‌شود؛ تابع evaluate_check این منطق را جدا از مسیر تولیدی نگه می‌دارد.
- هیچ ضریب مقاومت، فرمول کمانش، یا مشخصات مقطع ساخته نمی‌شود.
"""

import math

from structpin.units import REGISTRY
import sys
from dataclasses import dataclass

from structpin.unit_names import FORCE, MOMENT

from structpin.services.member_envelope import member_envelope
from structpin.services.space_project import SpaceProjectError

NOT_VERIFIABLE = "NOT_VERIFIABLE"
PASS = "PASS"
FAIL = "FAIL"

# (کد، عنوان، کمیت تقاضا، واحد)
LIMIT_STATES = (
    ("tension_yielding", "کشش: تسلیم سطح ناخالص", "tension", FORCE),
    ("tension_rupture", "کشش: پارگی سطح خالص", "tension", FORCE),
    ("compression_buckling", "فشار: کمانش", "compression", FORCE),
    ("lateral_torsional_buckling", "خمش: کمانش جانبی-پیچشی", "moment_xy", MOMENT),
    ("flexure_xy", "خمش: حالت حدی لنگر (صفحهٔ xy)", "moment_xy", MOMENT),
    ("flexure_xz", "خمش: حالت حدی لنگر (صفحهٔ xz)", "moment_xz", MOMENT),
    ("shear_xy", "برش: صفحهٔ xy (Vy)", "shear_xy", FORCE),
    ("shear_xz", "برش: صفحهٔ xz (Vz)", "shear_xz", FORCE),
    ("torsion", "پیچش: گشتاور پیچشی حول محور عضو", "torsion", MOMENT),
    ("interaction", "اندرکنش نیرو و لنگر", "interaction", "—"),
)
DEMAND_UNITS = {"tension": FORCE, "compression": FORCE, "shear_xy": FORCE, "shear_xz": FORCE,
                "moment_xy": MOMENT, "moment_xz": MOMENT, "torsion": MOMENT, "interaction": "—"}


@dataclass(frozen=True)
class CheckRow:
    code: str
    title: str
    demand: object              # float یا None
    demand_unit: str
    demand_case: object
    capacity: object            # float یا None (فقط از منبع رسمی)
    capacity_unit: str
    status: str                 # NOT_VERIFIABLE | PASS | FAIL
    reason: str
    trace: object = None        # ردیابی تقاضا: نتیجه، اثر انگشت تحلیل، ایستگاه و حد؛ None بدون تقاضا


def _finite_number(value, label):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label} باید عدد متناهی باشد")
    try:
        converted = float(value)
    except (OverflowError, TypeError, ValueError) as exc:
        raise ValueError(f"{label} باید عدد متناهی باشد") from exc
    if not math.isfinite(converted):
        raise ValueError(f"{label} باید عدد متناهی باشد")
    return converted


def evaluate_check(demand, capacity):
    """منطق نسبت تقاضا به ظرفیت. بدون ظرفیت رسمی هرگز PASS یا FAIL نمی‌دهد.

    تقاضا باید عدد غیرمنفی باشد. ظرفیت None یعنی منبع رسمی در دسترس نیست.
    """
    if demand is None:
        return NOT_VERIFIABLE, None
    demand = _finite_number(demand, "تقاضا")
    if demand < 0.0:
        raise ValueError("تقاضا باید عدد متناهی و غیرمنفی باشد")
    if capacity is None:
        return NOT_VERIFIABLE, None
    capacity = _finite_number(capacity, "ظرفیت رسمی")
    if capacity <= 0.0:
        raise ValueError("ظرفیت رسمی باید عدد متناهی و مثبت باشد")
    ratio = _finite_number(demand / capacity, "نسبت تقاضا به ظرفیت")
    return (PASS if ratio <= 1.0 else FAIL), ratio


def _missing_source_reason(code, title):
    return (f"منبع رسمی و Verified برای «{title}» در پروژه پین نشده است؛ "
            f"ظرفیت محاسبه نشد (کد {code}؛ وابسته به G-21 و G-29)")


def _demand_values(env):
    v = env.values
    tension = v.get("N_max")
    compression = v.get("N_min")
    t = max(tension["value"], 0.0) if tension else 0.0
    c = max(-compression["value"], 0.0) if compression else 0.0
    out = {
        "tension": (t, tension["case"] if tension and tension["value"] > 0 else None,
                    tension["x"] if tension else None, tension["side"] if tension else None),
        "compression": (c, compression["case"] if compression and compression["value"] < 0 else None,
                        compression["x"] if compression else None,
                        compression["side"] if compression else None),
    }
    for key, name in (("Vy_max_abs", "shear_xy"), ("Vz_max_abs", "shear_xz"),
                      ("M_xy_max_abs", "moment_xy"), ("M_xz_max_abs", "moment_xz")):
        e = v.get(key)
        out[name] = (e["value"] if e else None, e["case"] if e else None, e["x"] if e else None,
                     e["side"] if e else None)
    torsion = v.get("T_max_abs")
    out["torsion"] = (abs(torsion["value"]) if torsion else None,
                      torsion["case"] if torsion else None,
                      torsion["x"] if torsion else None,
                      torsion["side"] if torsion else None)
    out["interaction"] = (None, None, None, None)
    return out


# ---------- وضعیت مدارک رسمی (بدون ادعای انطباق) ----------

# نام‌گذاری شناسه‌های رجیستری برای حالت‌های حدی کشش. این فقط کلید رجیستری است؛ هیچ عبارتی نیست.
# آزمون‌ها تطابق این شناسه‌ها را با design.steel.tension.TENSION_FORMULA_IDS می‌سنجند.
REGISTERED_FORMULA_IDS = {
    "tension_yielding": "steel.tension.gross_yielding",
    "tension_rupture": "steel.tension.net_rupture",
}
NOT_CONNECTED_NOTE = "مسیر ارزیابی ظرفیت این حالت حدی از سرویس طراحی فولاد هنوز متصل نیست"


def provision_status(limit_code, registry=None, code_id=None, edition_id=None):
    """وضعیت مدرک رسمی یک حالت حدی در رجیستری. هرگز PASS/FAIL یا عدد ظرفیت برنمی‌گرداند.

    خروجی: (وضعیت، دلیل). وضعیت همیشه NOT_VERIFIABLE است؛ دلیل نشان می‌دهد کدام شکاف باقی است.
    """
    if registry is None or code_id is None or edition_id is None:
        return NOT_VERIFIABLE, "هیچ ویرایش آیین‌نامه‌ای به پروژه پین نشده است؛ منبع رسمی برای این حالت حدی وجود ندارد (G-21، G-29)"
    from structpin.domain_errors import RegistryError
    try:
        ed = registry.get_edition(code_id, edition_id)
    except RegistryError as exc:
        return NOT_VERIFIABLE, f"ویرایش قابل خواندن نیست: {exc} (G-21)"
    fid = REGISTERED_FORMULA_IDS.get(limit_code)
    if fid is None:
        return NOT_VERIFIABLE, "برای این حالت حدی هنوز شناسه‌ای در رجیستری تعریف نشده است (G-29)"
    if fid not in ed.formulas:
        return NOT_VERIFIABLE, f"فرمول {fid!r} در ویرایش ثبت نشده است (G-29)"
    problems = registry.formula_problems(code_id, edition_id, fid)
    if problems:
        return NOT_VERIFIABLE, "فرمول آماده نیست: " + "؛ ".join(problems) + " (G-21)"
    return NOT_VERIFIABLE, f"فرمول {fid!r} معتبر و بازبینی‌شده است، اما {NOT_CONNECTED_NOTE} (G-29)"


def _finite_positive_calculation(value, label):
    """Convert and validate a positive finite mechanics input without leaking OverflowError."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise SpaceProjectError(f"{label} خارج از محدودهٔ عددی متناهی و مثبت است")
    try:
        converted = float(value)
    except (OverflowError, TypeError, ValueError) as exc:
        raise SpaceProjectError(f"{label} خارج از محدودهٔ عددی متناهی و مثبت است") from exc
    if not math.isfinite(converted) or converted <= 0.0:
        raise SpaceProjectError(f"{label} خارج از محدودهٔ عددی متناهی و مثبت است")
    return converted


def slenderness(project, member_id):
    """ابعاد هندسی مشتق‌شده: شعاع ژیراسیون r = √(I/A) و نسبت L_eff/r برای هر محور.

    این کمیت‌ها مکانیک محض‌اند و به هیچ آیین‌نامه‌ای وابسته نیستند. حد مجاز هر نسبت از مدرک رسمی است و
    در این سرویس NOT_VERIFIABLE می‌ماند. بدون رکورد فولاد مقداری محاسبه نمی‌شود.
    """
    rec = project.steel_members.get(member_id)
    if rec is None or member_id not in project.members:
        return None
    # A mechanics reference must never be calculated from a stale or conflicting
    # steel record. design_member reports these issues separately; suppressing the
    # derived value keeps the report from presenting invalid geometry as usable.
    errors = [i for i in project.steel_member_issues()
              if i.obj == member_id and i.severity == "error"]
    if errors:
        return None
    section_id = rec.get("section")
    sec = project.sections.get(section_id)
    if sec is None:
        return None
    try:
        area_value = sec["A"]
        axis_values = (("y", "Iy", "effective_length_y"),
                       ("z", "Iz", "effective_length_z"))
        for _axis, inertia_key, length_key in axis_values:
            if inertia_key not in sec or length_key not in rec:
                return None
    except (KeyError, TypeError):
        return None
    A = _finite_positive_calculation(area_value, "مساحت مقطع")
    out = {}
    for axis, inertia_key, length_key in (("y", "Iy", "effective_length_y"),
                                           ("z", "Iz", "effective_length_z")):
        inertia = _finite_positive_calculation(sec[inertia_key], f"ممان اینرسی حول محور {axis}")
        length = _finite_positive_calculation(rec[length_key], f"طول مؤثر حول محور {axis}")
        ratio = _finite_positive_calculation(inertia / A, f"نسبت I/A حول محور {axis}")
        r = _finite_positive_calculation(math.sqrt(ratio), f"شعاع ژیراسیون حول محور {axis}")
        slenderness_value = _finite_positive_calculation(length / r, f"نسبت لاغری حول محور {axis}")
        out[axis] = {"radius_of_gyration_m": r, "effective_length_m": length,
                     "slenderness": slenderness_value, "limit": NOT_VERIFIABLE,
                     "limit_reason": "حد مجاز نسبت لاغری از مدرک رسمی تأییدنشده است (G-29)"}
    return out



@dataclass(frozen=True)
class ElasticBucklingAxisReference:
    """بار بحرانی ایده‌آل اویلر؛ مرجع مکانیکی، نه مقاومت طراحی آیین‌نامه‌ای."""
    axis: str
    inertia_m4: float
    effective_length_m: float
    radius_of_gyration_m: float
    slenderness: float
    ideal_critical_load_N: float


@dataclass(frozen=True)
class ElasticBucklingReference:
    """خروجی تشخیصی اویلر با طول مؤثر صریح کاربر؛ فاقد ضرایب مقاومت و کنترل آیین‌نامه‌ای."""
    member_id: str
    elastic_modulus_Pa: float
    axes: tuple
    status: str = "MECHANICS_ONLY_NOT_DESIGN_CAPACITY"
    design_capacity_N: object = None
    limitations: tuple = (
        "مدل کمانش الاستیک ایده‌آل اویلر است و مقاومت طراحی محسوب نمی‌شود",
        "ناخطی‌شدن مصالح، تنش پسماند، نقص اولیه و کمانش موضعی در آن لحاظ نشده‌اند",
        "طول مؤثر ورودی کاربر است؛ ضریب طول مؤثر یا شرایط تکیه‌گاهی حدس زده نمی‌شود",
        "ضریب مقاومت، حد مجاز و حکم PASS/FAIL آیین‌نامه‌ای اعمال نشده است",
    )

    def as_dict(self):
        return {
            "member_id": self.member_id, "elastic_modulus_Pa": self.elastic_modulus_Pa,
            "status": self.status, "design_capacity_N": self.design_capacity_N,
            "axes": [
                {"axis": a.axis, "inertia_m4": a.inertia_m4,
                 "effective_length_m": a.effective_length_m,
                 "radius_of_gyration_m": a.radius_of_gyration_m,
                 "slenderness": a.slenderness,
                 "ideal_critical_load_N": a.ideal_critical_load_N}
                for a in self.axes
            ],
            "limitations": list(self.limitations),
        }


def elastic_buckling_reference(project, member_id):
    """مرجع مکانیکی Pcr=π²EI/L_eff²؛ هرگز ظرفیت طراحی تولید نمی‌کند."""
    if member_id not in project.members:
        raise SpaceProjectError(f"عضو {member_id!r} در مدل نیست")
    record = project.steel_members.get(member_id)
    if record is None:
        raise SpaceProjectError(f"رکورد فولاد برای عضو {member_id!r} تعریف نشده است")
    if not isinstance(record, dict):
        raise SpaceProjectError("ساختار رکورد فولاد برای مرجع کمانش اویلر نامعتبر است")
    required = ("section", "material", "reference", "effective_length_y", "effective_length_z")
    missing = [key for key in required if key not in record]
    if missing:
        raise SpaceProjectError(
            "کلیدهای لازم برای مرجع کمانش اویلر موجود نیستند: " + "، ".join(missing)
        )
    if record["reference"] != project.STEEL_REFERENCE:
        raise SpaceProjectError("محور مرجع رکورد فولاد برای کمانش اویلر پشتیبانی نمی‌شود")
    section_id, material_id = record["section"], record["material"]
    if (not isinstance(section_id, str) or not section_id.strip()
            or not isinstance(material_id, str) or not material_id.strip()):
        raise SpaceProjectError("شناسهٔ مقطع و مصالح برای کمانش اویلر باید متن غیرخالی باشند")
    member = project.members[member_id]
    if member.get("section") != section_id or member.get("material") != material_id:
        raise SpaceProjectError("ارجاع مقطع یا مصالح رکورد فولاد با عضو سازه‌ای همخوان نیست")
    material = project.materials.get(material_id)
    section = project.sections.get(section_id)
    if not isinstance(material, dict) or not isinstance(section, dict):
        raise SpaceProjectError("دادهٔ مصالح یا مقطع لازم برای کمانش اویلر موجود یا معتبر نیست")
    # Euler's ideal elastic reference depends on E, A, Iy, Iz and the two
    # effective lengths only. Do not let unrelated optional properties such
    # as nu, J, or restraint flags suppress an otherwise valid reference.
    try:
        E_value, area_value = material["E"], section["A"]
        axis_inputs = tuple(
            (axis, section[inertia_key], record[length_key])
            for axis, inertia_key, length_key in (
                ("y", "Iy", "effective_length_y"),
                ("z", "Iz", "effective_length_z"),
            )
        )
    except (KeyError, TypeError) as exc:
        raise SpaceProjectError("دادهٔ هندسی لازم برای مرجع کمانش اویلر ناقص است") from exc
    E = _finite_positive_calculation(E_value, "مدول الاستیسیته")
    area = _finite_positive_calculation(area_value, "مساحت مقطع")
    axes = []
    for axis, inertia_value, length_value in axis_inputs:
        inertia = _finite_positive_calculation(inertia_value, f"ممان اینرسی حول محور {axis}")
        length = _finite_positive_calculation(length_value, f"طول مؤثر حول محور {axis}")
        ratio = _finite_positive_calculation(inertia / area, f"نسبت I/A حول محور {axis}")
        radius = _finite_positive_calculation(math.sqrt(ratio), f"شعاع ژیراسیون حول محور {axis}")
        slenderness_value = _finite_positive_calculation(length / radius, f"نسبت لاغری حول محور {axis}")
        # Guard the square before multiplication so the overflow boundary is explicit.
        if length > math.sqrt(sys.float_info.max):
            raise SpaceProjectError(f"مربع طول مؤثر حول محور {axis} خارج از محدودهٔ عددی است")
        length_squared = _finite_positive_calculation(length * length, f"مربع طول مؤثر حول محور {axis}")
        numerator = _finite_positive_calculation(math.pi ** 2 * E * inertia,
                                                 f"صورت بار بحرانی حول محور {axis}")
        critical = _finite_positive_calculation(numerator / length_squared,
                                                f"بار بحرانی ایده‌آل حول محور {axis}")
        axes.append(ElasticBucklingAxisReference(
            axis, inertia, length, radius, slenderness_value, critical))
    return ElasticBucklingReference(member_id, float(E), tuple(axes))


@dataclass(frozen=True)
class NominalAxialStressReference:
    """میانگین تنش محوری N/A؛ مرجع مکانیکی بدون تمرکز تنش یا ظرفیت طراحی."""
    tensile_force_N: float
    compressive_force_N: float
    tensile_stress_Pa: float
    compressive_stress_Pa: float
    area_m2: float
    status: str = "MECHANICS_ONLY_NOT_DESIGN_CAPACITY"
    limitations: tuple = (
        "تنش میانگین N/A است و توزیع تنش خمشی یا تمرکز تنش را شامل نمی‌شود",
        "هیچ حد تسلیم، ضریب مقاومت یا حکم PASS/FAIL اعمال نشده است",
    )


@dataclass(frozen=True)
class NominalShearStressReference:
    """Average gross-area shear stress V/A; not the web or section shear distribution."""
    shear_xy_force_N: float
    shear_xz_force_N: float
    average_shear_xy_Pa: float
    average_shear_xz_Pa: float
    area_m2: float
    status: str = "MECHANICS_ONLY_NOT_DESIGN_CAPACITY"
    limitations: tuple = (
        "V/A میانگین روی سطح ناخالص است و توزیع واقعی برش در جان/بال را نشان نمی‌دهد",
        "سطح برشی مؤثر، کمانش برشی، ظرفیت یا حکم PASS/FAIL محاسبه نمی‌شود",
    )


@dataclass(frozen=True)
class NominalFlexuralStressReference:
    """Elastic extreme-fiber stress estimates from user-supplied section moduli and member demand."""
    bending_about_y_Nm: float
    bending_about_z_Nm: float
    section_modulus_y_m3: object
    section_modulus_z_m3: object
    elastic_stress_about_y_Pa: object
    elastic_stress_about_z_Pa: object
    status: str = "MECHANICS_ONLY_NOT_DESIGN_CAPACITY"
    limitations: tuple = (
        "مدول‌های مقطع ورودی کاربرند و باید با محورهای محلی/مرجع مقطع تطبیق داده شوند",
        "بیشینه‌های دو صفحه ممکن است از ایستگاه یا حالت بار متفاوت باشند و اندرکنش هم‌زمان نیستند",
        "تنش الاستیک، ظرفیت خمشی، کمانش جانبی-پیچشی یا حکم PASS/FAIL محاسبه نمی‌شود",
    )


@dataclass(frozen=True)
class DesignReport:
    member: str
    complete: bool
    verdict: str                # NOT_VERIFIABLE | PASS | FAIL؛ PASS/FAIL فقط با ظرفیت رسمی کامل
    reasons: tuple
    record: object              # dict یا None
    record_issues: tuple
    demand: dict                # نام تقاضا -> (مقدار، حالت، x، حد)
    rows: tuple                 # CheckRow ها
    slenderness: object = None  # ابعاد هندسی مشتق‌شده؛ حد مجاز NOT_VERIFIABLE است
    elastic_buckling: object = None  # مرجع اویلر مکانیکی؛ هرگز ظرفیت طراحی نیست
    nominal_axial_stress: object = None  # تنش میانگین N/A؛ مرجع مکانیکی، نه کنترل مقاومت
    nominal_shear_stress: object = None  # میانگین V/A روی سطح ناخالص؛ نه توزیع یا ظرفیت برش
    nominal_flexural_stress: object = None  # M/S با مدول ورودی کاربر؛ مرجع مکانیکی غیرآیین‌نامه‌ای
    correlated_force_states: tuple = ()     # بردار نیروهای هم‌زمان در هر ایستگاه؛ بدون فرمول اندرکنش
    correlated_mechanics_states: tuple = ()  # مراجع تنش مکانیکی هم‌زمان در هر ایستگاه

    @property
    def capacity_complete(self):
        """True only when every required limit state has a real, evaluated capacity."""
        return bool(self.rows) and all(
            row.capacity is not None and row.status in (PASS, FAIL)
            for row in self.rows
        )


def nominal_axial_stress_reference(project, member_id, demand):
    """تنش میانگین محوری از N/A، بدون تفسیر ظرفیت یا مقاومت."""
    record = project.steel_members.get(member_id)
    if record is None or not demand:
        return None
    member = project.members[member_id]
    if record["section"] != member["section"]:
        return None
    section = project.sections.get(record["section"])
    if section is None:
        return None
    area = _finite_positive_calculation(section.get("A"), "مساحت مقطع برای تنش محوری")
    tensile = _finite_number(demand.get("tension", (0.0, None, None, None))[0], "نیروی کششی")
    compressive = _finite_number(demand.get("compression", (0.0, None, None, None))[0], "نیروی فشاری")
    if tensile < 0.0 or compressive < 0.0:
        raise SpaceProjectError("تقاضای محوری برای تنش میانگین باید نامنفی باشد")
    tensile_stress = _finite_number(tensile / area, "تنش میانگین کششی")
    compressive_stress = _finite_number(compressive / area, "تنش میانگین فشاری")
    return NominalAxialStressReference(
        tensile, compressive, tensile_stress, compressive_stress, area,
    )


def nominal_shear_stress_reference(project, member_id, demand):
    """Average shear stresses V/A on gross area, kept separate by analysis plane."""
    record = project.steel_members.get(member_id)
    if record is None or not demand:
        return None
    member = project.members[member_id]
    if record["section"] != member["section"]:
        return None
    section = project.sections.get(record["section"])
    if section is None:
        return None
    area = _finite_positive_calculation(section.get("A"), "مساحت مقطع برای تنش برشی میانگین")
    shear_xy = _finite_number(demand.get("shear_xy", (0.0, None, None, None))[0] or 0.0,
                              "نیروی برشی صفحه xy")
    shear_xz = _finite_number(demand.get("shear_xz", (0.0, None, None, None))[0] or 0.0,
                              "نیروی برشی صفحه xz")
    if shear_xy < 0.0 or shear_xz < 0.0:
        raise SpaceProjectError("تقاضای برشی برای تنش میانگین باید نامنفی باشد")
    return NominalShearStressReference(
        shear_xy, shear_xz,
        _finite_number(shear_xy / area, "تنش برشی میانگین صفحه xy"),
        _finite_number(shear_xz / area, "تنش برشی میانگین صفحه xz"),
        area,
    )


def nominal_flexural_stress_reference(project, member_id, demand):
    """Elastic extreme-fiber stress magnitudes M/S using explicit user-supplied section moduli."""
    record = project.steel_members.get(member_id)
    if record is None or not demand:
        return None
    member = project.members[member_id]
    if record["section"] != member["section"]:
        return None
    sy = record.get("section_modulus_y")
    sz = record.get("section_modulus_z")
    if sy is None and sz is None:
        return None
    my = _finite_number(demand.get("moment_xz", (0.0, None, None, None))[0] or 0.0,
                        "لنگر خمشی حول y")
    mz = _finite_number(demand.get("moment_xy", (0.0, None, None, None))[0] or 0.0,
                        "لنگر خمشی حول z")
    if my < 0.0 or mz < 0.0:
        raise SpaceProjectError("لنگرهای خمشی برای مرجع تنش باید نامنفی باشند")
    sy_value = None if sy is None else _finite_positive_calculation(sy, "مدول مقطع حول y")
    sz_value = None if sz is None else _finite_positive_calculation(sz, "مدول مقطع حول z")
    return NominalFlexuralStressReference(
        my, mz, sy_value, sz_value,
        None if sy_value is None else _finite_number(my / sy_value, "تنش خمشی الاستیک حول y"),
        None if sz_value is None else _finite_number(mz / sz_value, "تنش خمشی الاستیک حول z"),
    )


def correlated_mechanics_reference(project, member_id, force_states):
    """Same-station elastic stress references; not a code interaction or capacity check."""
    if not isinstance(force_states, (tuple, list)):
        raise SpaceProjectError("حالت‌های نیروی هم‌زمان باید دنباله‌ای از رکوردها باشند")
    if member_id not in project.members:
        raise SpaceProjectError(f"عضو {member_id!r} در مدل نیست")
    record = project.steel_members.get(member_id)
    if record is None:
        return ()
    member = project.members[member_id]
    if record["section"] != member["section"]:
        return ()
    section = project.sections.get(record["section"])
    if section is None:
        return ()
    area = _finite_positive_calculation(section.get("A"), "مساحت مقطع برای مرجع تنش هم‌زمان")
    torsion_constant = _finite_positive_calculation(section.get("J"), "ثابت پیچشی مقطع")
    material = project.materials.get(record["material"])
    if material is None:
        raise SpaceProjectError("مصالح عضو برای مرجع پیچش موجود نیست")
    elastic_modulus = _finite_positive_calculation(material.get("E"), "مدول الاستیسیته برای پیچش")
    poisson = _finite_number(material.get("nu"), "ضریب پواسون برای پیچش")
    if not (-1.0 < poisson < 0.5):
        raise SpaceProjectError(
            "ضریب پواسون برای مادهٔ همسانگرد الاستیک باید در بازهٔ باز (۱-، ۰٫۵) باشد"
        )
    shear_modulus = _finite_positive_calculation(
        elastic_modulus / (2.0 * (1.0 + poisson)), "مدول برشی الاستیک"
    )
    torsional_rigidity = _finite_positive_calculation(
        shear_modulus * torsion_constant, "سختی پیچشی GJ"
    )
    sy = record.get("section_modulus_y")
    sz = record.get("section_modulus_z")
    sy = None if sy is None else _finite_positive_calculation(sy, "مدول مقطع حول y")
    sz = None if sz is None else _finite_positive_calculation(sz, "مدول مقطع حول z")
    if not force_states:
        return ()
    output = []
    for index, state in enumerate(force_states):
        if not isinstance(state, dict):
            raise SpaceProjectError(f"حالت نیروی هم‌زمان شمارهٔ {index + 1} رکورد معتبر نیست")
        result_name = state.get("result")
        side = state.get("side")
        if not isinstance(result_name, str) or not result_name.strip():
            raise SpaceProjectError(f"شناسهٔ نتیجه در حالت نیروی شمارهٔ {index + 1} معتبر نیست")
        if side not in ("left", "right"):
            raise SpaceProjectError(f"سمت ایستگاه در حالت نیروی شمارهٔ {index + 1} معتبر نیست")
        try:
            station = _finite_number(state.get("x"), "ایستگاه عضو")
            member_length = _finite_positive_calculation(
                project.member_length(member_id), "طول عضو برای ایستگاه نیرو"
            )
            if station < 0.0 or station > member_length:
                raise SpaceProjectError(
                    f"ایستگاه حالت نیروی هم‌زمان باید در بازهٔ [0, {member_length:g}] متر باشد"
                )
            values = {key: _finite_number(state[key], f"نیروی هم‌زمان {key}")
                      for key in ("N", "Vy", "Vz", "T", "My", "Mz")}
        except (KeyError, TypeError, ValueError) as exc:
            raise SpaceProjectError(
                f"حالت نیروی هم‌زمان شمارهٔ {index + 1} ناقص است"
            ) from exc
        axial = _finite_number(abs(values["N"]) / area, "تنش محوری هم‌زمان")
        flex_y = None if sy is None else _finite_number(abs(values["My"]) / sy, "تنش خمشی هم‌زمان حول y")
        flex_z = None if sz is None else _finite_number(abs(values["Mz"]) / sz, "تنش خمشی هم‌زمان حول z")
        normal_bound = None
        if flex_y is not None and flex_z is not None:
            normal_bound = _finite_number(axial + flex_y + flex_z, "کران بالای تنش نرمال هم‌زمان")
        shear = _finite_number(math.hypot(values["Vy"], values["Vz"]) / area,
                               "تنش برشی میانگین هم‌زمان")
        twist_rate = _finite_number(values["T"] / torsional_rigidity,
                                    "نرخ پیچش الاستیک موضعی")
        output.append({
            "result": result_name, "x": station,
            "side": side, "axial_average_Pa": axial,
            "flexural_y_abs_Pa": flex_y, "flexural_z_abs_Pa": flex_z,
            "normal_abs_upper_bound_Pa": normal_bound,
            "average_resultant_shear_Pa": shear, "twist_rate_rad_per_m": twist_rate,
            "shear_modulus_Pa": shear_modulus, "torsion_constant_m4": torsion_constant,
            "status": "MECHANICS_ONLY_NOT_DESIGN_CAPACITY",
        })
    return tuple(output)


def design_member(project, member_id, names=None, capacity_source=None, registry=None,
                  code_id=None, edition_id=None):
    """گزارش تقاضا-ظرفیت عضو.

    ظرفیت مستقیم از فراخواننده پذیرفته نمی‌شود. این پارامتر فقط برای سازگاری امضای قدیمی نگه داشته شده
    و هر مقدار غیر None را رد می‌کند؛ ظرفیت آینده باید از رجیستری و گیت Verified به‌دست آید.
    """
    if member_id not in project.members:
        raise SpaceProjectError(f"عضو {member_id!r} در مدل نیست")
    if capacity_source is not None:
        raise SpaceProjectError(
            "تزریق مستقیم ظرفیت غیرفعال است؛ ظرفیت فقط از فرمول Verified و مسیر گیت آیین‌نامه‌ای مجاز است"
        )
    record = project.steel_members.get(member_id)
    record_issues = tuple(i for i in project.steel_member_issues() if i.obj == member_id)
    reasons = []
    if record is None:
        reasons.append("رکورد فولاد برای این عضو تعریف نشده است")
    conflicts = [i for i in record_issues if i.severity == "error"]
    for issue in conflicts:
        reasons.append(f"رکورد ناهمخوان یا شکسته: {issue.message}")
    env = member_envelope(project, member_id, names)
    if not env.complete:
        pairs = ", ".join(f"{n} ({s})" for n, s in env.not_verified) or "نتیجه‌ای تحلیل نشده"
        reasons.append(f"پوشش نیاز کامل نیست: {pairs}")
        demand = {}
    else:
        demand = _demand_values(env)
    fingerprint = project.analysis_digest()[:16] if env.complete else None
    rows = []
    for code, title, dkey, unit in LIMIT_STATES:
        if demand:
            value, case, x, side = demand.get(dkey, (None, None, None, None))
        else:
            value, case, x, side = None, None, None, None
        capacity = None
        status, _ratio = evaluate_check(value, capacity)
        trace = None
        if value is not None and case is not None:
            trace = {"result": case, "analysis_fingerprint": fingerprint, "x_m": x, "side": side,
                     "sign_convention": "کشش مثبت N؛ |V| و |M| قدر مطلق (قرارداد گزارش)"}
        _pstatus, preason = provision_status(code, registry, code_id, edition_id)
        reason = f"{_missing_source_reason(code, title)}؛ وضعیت مدرک: {preason}"
        if value is None:
            reason = "تقاضا محاسبه نشد؛ " + reason
        rows.append(CheckRow(code, title, value, DEMAND_UNITS.get(dkey, unit), case, capacity,
                             unit, status, reason, trace))
    verdict = NOT_VERIFIABLE
    if rows and all(r.status in (PASS, FAIL) for r in rows):
        verdict = PASS if all(r.status == PASS for r in rows) else FAIL
    elastic_buckling = None
    slenderness_reference = None
    axial_reference = shear_reference = flexural_reference = None
    correlated_reference = ()
    record_fatal_codes = {
        "steel_bad_record", "steel_bad_effective_length", "steel_bad_restraint_flag",
        "steel_bad_section_modulus", "steel_bad_reference", "steel_bad_section_reference",
        "steel_section_conflict",
    }
    record_is_invalid = any(issue.code in record_fatal_codes for issue in record_issues)
    if record is not None and not record_is_invalid:
        # Keep independent mechanics references available when a section/material
        # property is independently invalid; malformed member records remain gated.
        diagnostics = (
            ("مرجع لاغری", lambda: slenderness(project, member_id)),
            ("مرجع کمانش", lambda: elastic_buckling_reference(project, member_id).as_dict()),
            ("مرجع تنش محوری", lambda: nominal_axial_stress_reference(project, member_id, demand)),
            ("مرجع تنش برشی", lambda: nominal_shear_stress_reference(project, member_id, demand)),
            ("مرجع تنش خمشی", lambda: nominal_flexural_stress_reference(project, member_id, demand)),
            ("مراجع نیروهای هم‌زمان", lambda: correlated_mechanics_reference(
                project, member_id, env.force_states)),
        )
        values = {}
        for label, calculate in diagnostics:
            try:
                values[label] = calculate()
            except (SpaceProjectError, ValueError, TypeError, KeyError, OverflowError) as exc:
                # Optional mechanics references must not abort the member report
                # when stored or user-supplied diagnostic inputs are malformed.
                values[label] = None
                reasons.append(f"{label} محاسبه نشد: {exc}")
        slenderness_reference = values["مرجع لاغری"]
        elastic_buckling = values["مرجع کمانش"]
        axial_reference = values["مرجع تنش محوری"]
        shear_reference = values["مرجع تنش برشی"]
        flexural_reference = values["مرجع تنش خمشی"]
        correlated_reference = values["مراجع نیروهای هم‌زمان"] or ()
    return DesignReport(
        member=member_id,
        complete=env.complete and record is not None and not conflicts,
        verdict=verdict,
        reasons=tuple(reasons),
        record=dict(record) if record else None,
        record_issues=record_issues,
        demand=demand,
        rows=tuple(rows),
        slenderness=slenderness_reference,
        elastic_buckling=elastic_buckling,
        nominal_axial_stress=axial_reference,
        nominal_shear_stress=shear_reference,
        nominal_flexural_stress=flexural_reference,
        correlated_force_states=env.force_states if env.complete else (),
        correlated_mechanics_states=correlated_reference,
    )


def steel_member_report_text(report, issues_text=""):
    """Markdown report for a steel member; NOT_VERIFIABLE remains explicit."""
    lines = [
        f"# گزارش طراحی/مکانیک عضو فولادی: {report.member}",
        f"Member ID: {report.member}",
        "",
        f"- کامل بودن داده‌های عضو و پوشش تقاضا: {report.complete}",
        f"- کامل بودن کنترل ظرفیت همهٔ حالت‌های حدی: {report.capacity_complete}",
        f"- حکم کلی: **{report.verdict}**",
        "- ظرفیت‌های فاقد منبع رسمی Verified، NOT_VERIFIABLE باقی می‌مانند.",
        "",
        "## کنترل‌های عضو",
        "",
        "| کنترل | تقاضا | واحد تقاضا | حالت بار | ظرفیت | وضعیت | دلیل |",
        "|---|---:|---|---|---:|---|---|",
    ]
    for row in report.rows:
        demand = "—" if row.demand is None else f"{row.demand:.9g}"
        capacity = "NOT_VERIFIABLE" if row.capacity is None else f"{row.capacity:.9g} {row.capacity_unit}"
        case = "—" if row.demand_case is None else str(row.demand_case)
        lines.append(
            f"| {row.title} | {demand} | {row.demand_unit} | {case} | "
            f"{capacity} | {row.status} | {row.reason} |"
        )
    if report.correlated_force_states:
        lines.extend([
            "",
            "## بردار نیروهای هم‌زمان در ایستگاه‌ها (بدون کنترل اندرکنش)",
            "",
            "| نتیجه | x (m) | حد | N (N) | Vy (N) | Vz (N) | T (N·m) | My (N·m) | Mz (N·m) |",
            "|---|---:|---|---:|---:|---:|---:|---:|---:|",
        ])
        for state in report.correlated_force_states:
            lines.append(
                f"| {state['result']} | {state['x']:.9g} | {state['side']} | "
                f"{state['N']:.9g} | {state['Vy']:.9g} | {state['Vz']:.9g} | "
                f"{state['T']:.9g} | {state['My']:.9g} | {state['Mz']:.9g} |"
            )
        lines.append("- مؤلفه‌ها از یک نتیجهٔ تحلیل و یک ایستگاه‌اند؛ بیشینه‌های مستقل با هم ترکیب نشده‌اند. "
                     "هیچ رابطهٔ اندرکنش یا ظرفیت آیین‌نامه‌ای از این جدول استنتاج نمی‌شود.")
    if report.nominal_axial_stress is not None:
        axial = report.nominal_axial_stress
        lines.extend([
            "",
            "## تنش میانگین محوری (مرجع مکانیکی)",
            "",
            f"- سطح مقطع: {axial.area_m2:.9g} m²",
            f"- تنش میانگین کششی N/A: {axial.tensile_stress_Pa:.9g} Pa",
            f"- تنش میانگین فشاری N/A: {axial.compressive_stress_Pa:.9g} Pa",
            "- این مقادیر تنش میانگین‌اند؛ ظرفیت یا کنترل مقاومت نیستند.",
        ])
    lines.extend(["", "## تنش برشی میانگین روی سطح ناخالص (مرجع مکانیکی)", ""])
    if report.nominal_shear_stress is not None:
        shear = report.nominal_shear_stress
        lines.extend([
            f"- صفحهٔ xy، V/A: {REGISTRY.convert(shear.average_shear_xy_Pa, 'Pa', 'MPa'):.9g} MPa",
            f"- صفحهٔ xz، V/A: {REGISTRY.convert(shear.average_shear_xz_Pa, 'Pa', 'MPa'):.9g} MPa",
        ])
    else:
        lines.append("- تقاضای معتبر یا سطح مقطع لازم برای مرجع مکانیکی برش در دسترس نیست: NOT_PROVIDED.")
    lines.append("- این مقدار میانگین روی سطح ناخالص است؛ توزیع واقعی برش جان/بال یا ظرفیت برشی نیست.")
    if report.correlated_mechanics_states:
        lines.extend([
            "",
            "## مراجع تنش مکانیکی از نیروهای هم‌زمان هر ایستگاه",
            "",
            "| نتیجه | x (m) | حد | N/A (MPa) | \\|My\\|/Sy (MPa) | \\|Mz\\|/Sz (MPa) | کران بالای تنش نرمال (MPa) | برش میانگین برآیند (MPa) | نرخ پیچش (rad/m) |",
            "|---|---:|---|---:|---:|---:|---:|---:|---:|",
        ])
        for state in report.correlated_mechanics_states:
            fmt = lambda value: "NOT_PROVIDED" if value is None else f"{REGISTRY.convert(value, 'Pa', 'MPa'):.9g}"
            lines.append(
                f"| {state['result']} | {state['x']:.9g} | {state['side']} | "
                f"{fmt(state['axial_average_Pa'])} | {fmt(state['flexural_y_abs_Pa'])} | "
                f"{fmt(state['flexural_z_abs_Pa'])} | {fmt(state['normal_abs_upper_bound_Pa'])} | "
                f"{fmt(state['average_resultant_shear_Pa'])} | {state['twist_rate_rad_per_m']:.9g} |"
            )
        lines.append(
            "- هر ردیف از N، Vy، Vz، T، My و Mz همان نتیجه و همان ایستگاه ساخته شده است. "
            "کران تنش نرمال فقط با هر دو مدول مقطع ورودی محاسبه می‌شود؛ مقدار نقطه‌ای امضادار نیست. "
            "برش V/A میانگین روی سطح ناخالص است؛ نرخ پیچش T/(GJ) موضعی است و تنش پیچشی/وارپینگ را نمی‌دهد. "
            "این جدول کنترل اندرکنش یا طراحی آیین‌نامه‌ای نیست."
        )
    if report.nominal_flexural_stress is not None:
        flexure = report.nominal_flexural_stress
        lines.extend([
            "",
            "## تنش خمشی الاستیک M/S (مرجع مکانیکی)",
            "",
            f"- حول محور y: {'NOT_PROVIDED' if flexure.elastic_stress_about_y_Pa is None else format(REGISTRY.convert(flexure.elastic_stress_about_y_Pa, 'Pa', 'MPa'), '.9g') + ' MPa'}",
            f"- حول محور z: {'NOT_PROVIDED' if flexure.elastic_stress_about_z_Pa is None else format(REGISTRY.convert(flexure.elastic_stress_about_z_Pa, 'Pa', 'MPa'), '.9g') + ' MPa'}",
            "- این مقادیر با مدول مقطع ورودی کاربر محاسبه شده‌اند؛ ظرفیت خمشی یا اندرکنش هم‌زمان نیستند.",
        ])
    lines.extend(["", "## نسبت لاغری"])
    for axis, value in (report.slenderness or {}).items():
        lines.append(
            f"- محور {axis}: L_eff/r = {value['slenderness']:.9g}; "
            f"r = {value['radius_of_gyration_m']:.9g} m؛ حد مجاز NOT_VERIFIABLE"
        )
    buckling = report.elastic_buckling or {}
    lines.extend(["", "## کمانش الاستیک ایده‌آل اویلر (Pcr)",
                  "Pcr",
                  "- Pcr فقط مرجع مکانیکی الاستیک است و ظرفیت طراحی/مقاومت عضو محسوب نمی‌شود."])
    if buckling:
        for axis in buckling.get("axes", ()):
            lines.append(
                f"- محور {axis['axis']}: Pcr = "
                f"{REGISTRY.convert(axis['ideal_critical_load_N'], 'N', 'kN'):.9g} kN؛ "
                "مرجع مکانیکی است، نه ظرفیت طراحی."
            )
    else:
        lines.append("- Pcr: NOT_PROVIDED؛ اطلاعات لازم برای محاسبهٔ مرجع اویلر موجود یا معتبر نیست.")
    lines.extend(["", "## دلایل و موانع"])
    lines.extend(f"- {reason}" for reason in report.reasons)
    lines.extend(f"- {issue.message}" for issue in report.record_issues)
    if issues_text:
        lines.extend(["", "## وضعیت داده‌های پروژه", issues_text])
    lines.extend(["", "## محدودیت"])
    lines.append("این گزارش جایگزین کنترل آیین‌نامه‌ای کامل و Verified نیست و حکم ایمنی صادر نمی‌کند.")
    lines.append("")
    return "\n".join(lines)

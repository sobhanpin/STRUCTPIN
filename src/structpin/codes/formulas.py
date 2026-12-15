"""زیرساخت فرمول‌های آیین‌نامه (G-21): ثبت، اعتبارسنجی ساختاری، بعد، و ارزیابی محدود.

هیچ فرمول رسمی در این ماژول وجود ندارد. هیچ ضریب یا بندی درج نشده است. فقط جدول واحدهای SI
(تعریف واحد، نه مقررهٔ آیین‌نامه) و ساختار داده و موتور ارزیابی محدود.

اصول:
- ارزیابی با تفسیرگر محدود انجام می‌شود؛ هیچ eval، exec، یا اجرای پویای کد وجود ندارد. فقط
  عملگرهای صریح (const، var، add، sub، mul، div، neg، pow با توان صحیح) پذیرفته می‌شوند.
- بعد‌ها با بردار توان روی M، L، T بررسی می‌شوند؛ جمع و تفریق فقط روی ابعاد برابر.
- فرمول با شناسهٔ خانواده، ویرایش، بند، و منبع ثبت می‌شود. بند باید در فهرست بندهای همان
  ویرایش باشد. هش منبع باید با منبع ویرایش یکی باشد.
- فرمول‌های آزمایشی فقط با پیشوند «synthetic.» و علامت داده آزمایشی پذیرفته می‌شوند و هرگز
  قابل بازبینی یا استفاده نیستند.
- «ساختار معتبر» با «تأیید رسمی» یکی نیست. استفاده از فرمول فقط با بازبینی امضاشدهٔ فعلی،
  ویرایش لازم‌الاجرا و معتبر، و نبود لغو ممکن است (در registry بررسی می‌شود).
"""

import json
import math
import re
from dataclasses import dataclass, fields, replace
from structpin.codes.errors import RegistryError
from structpin.codes.records import sha256_text, strict_json

SYNTHETIC_PREFIX = "synthetic."
# واحد‌ها و بعد‌ها فقط از ثبت مرکزی structpin.units خوانده می‌شوند (هیچ جدول تکراری نیست).
from structpin.units import BASE_DIMENSIONS, REGISTRY, Dimension, UnitError  # noqa: E402


def _known_unit(text):
    try:
        REGISTRY.resolve(text)
        return True
    except UnitError:
        return False


SUPPORTED_OPS = frozenset({"const", "var", "add", "sub", "mul", "div", "neg", "pow"})
CONDITION_OPS = frozenset({">=", "<=", ">", "<"})
BINDINGS = frozenset({"input", "parameter"})
_DIGEST_WIDTH = len(sha256_text(""))
MAX_DEPTH = _DIGEST_WIDTH // len("ab")
MAX_NODES = MAX_DEPTH * MAX_DEPTH
_CLAUSE_RE = re.compile(r"^\S(?:.*\S)?$")


class FormulaError(RegistryError):
    """فرمول ساختاری نامعتبر، بعد ناسازگار، واحد ناشناخته، یا عملگر پشتیبانی‌نشده."""


def _dim(unit):
    try:
        return REGISTRY.dimension(unit)
    except UnitError as exc:
        raise FormulaError(str(exc)) from exc


def _linear_dim(unit):
    """بعد واحدی که در محاسبهٔ خطی فرمول به کار می‌رود. واحد آفین و ناشناخته همان‌جا رد می‌شوند که
    ارزیاب هم رد می‌کند (هیچ فرمولی نباید معتبر باشد و بعد ناکارآمد بماند)."""
    _factor(unit)
    return _dim(unit)


def _factor(unit):
    """ضریب خطی به واحد متعارف. واحد آفین (دمای مطلق) در محاسبهٔ خطی فرمول مجاز نیست."""
    try:
        record = REGISTRY.unit(unit)
    except UnitError as exc:
        raise FormulaError(str(exc)) from exc
    if record.offset != 0:
        raise FormulaError(f"واحد آفین {unit!r} در فرمول‌های خطی مجاز نیست؛ اختلاف دما به‌جای آن")
    return float(record.factor)


@dataclass(frozen=True)
class Variable:
    name: str
    unit: str
    binding: str          # "input" یا "parameter"
    param_id: str = ""    # برای binding="parameter": شناسهٔ پارامتر ویرایش

    def as_dict(self):
        return {"name": self.name, "unit": self.unit, "binding": self.binding, "param_id": self.param_id}


@dataclass(frozen=True)
class Condition:
    variable: str
    op: str
    value: float          # در واحد همان متغیر

    def as_dict(self):
        return {"variable": self.variable, "op": self.op, "value": self.value}


@dataclass(frozen=True)
class FormulaRecord:
    formula_id: str
    code_id: str
    edition_id: str
    clause_ref: str
    output_name: str
    output_unit: str
    variables: tuple
    expression_json: str          # درخت عبارت به‌صورت JSON قطعی
    conditions: tuple             # محدوده‌های کاربرد
    assumptions: tuple            # فرض‌های صریح (رشته)
    source_sha256: str
    is_test_data: bool = False

    def expression(self):
        return json.loads(self.expression_json)

    def as_dict(self):
        return {
            "formula_id": self.formula_id, "code_id": self.code_id, "edition_id": self.edition_id,
            "clause_ref": self.clause_ref, "output_name": self.output_name, "output_unit": self.output_unit,
            "variables": [v.as_dict() for v in self.variables],
            "expression_json": self.expression_json,
            "conditions": [c.as_dict() for c in self.conditions],
            "assumptions": list(self.assumptions), "source_sha256": self.source_sha256,
            "is_test_data": self.is_test_data,
        }

    @classmethod
    def from_dict(cls, data):
        if not isinstance(data, dict) or set(data) != {f.name for f in fields(cls)}:
            raise FormulaError("ساختار فرمول ناقص یا اضافی است")
        try:
            record = cls(
                formula_id=data["formula_id"], code_id=data["code_id"], edition_id=data["edition_id"],
                clause_ref=data["clause_ref"], output_name=data["output_name"], output_unit=data["output_unit"],
                variables=tuple(Variable(**v) for v in data["variables"]),
                expression_json=data["expression_json"],
                conditions=tuple(Condition(**c) for c in data["conditions"]),
                assumptions=tuple(data["assumptions"]), source_sha256=data["source_sha256"],
                is_test_data=data["is_test_data"],
            )
        except (KeyError, TypeError) as exc:
            raise FormulaError("فیلد فرمول ناقص یا نادرست است") from exc
        # مهاجرت: داده‌های قدیمی با واحد ناشناخته پذیرفته نمی‌شوند؛ نام جایگزین معتبر همان معنای ثبت‌شده را دارد
        # و متن ذخیره‌شده تغییر نمی‌کند.
        for unit_text in [record.output_unit] + [v.unit for v in record.variables]:
            _linear_dim(unit_text)
        return record


def formula_digest(formula):
    return sha256_text(strict_json(formula.as_dict()))


@dataclass(frozen=True)
class FormulaReview:
    """بازبینی امضاشده: این فرمول با این متن و این منبع توسط این کلید بازبینی شده است."""
    formula_id: str
    formula_digest: str
    source_sha256: str
    verified_at: str
    source_page: str
    reviewer_principal: str
    signature: str
    signed_payload: str


def formula_review_payload(code_id, edition_id, formula_id, formula_digest, source_sha256, verified_at,
                           source_page, principal_id):
    return strict_json({
        "kind": "formula_review", "code_id": code_id, "edition_id": edition_id, "formula_id": formula_id,
        "formula_digest": formula_digest, "source_sha256": source_sha256, "verified_at": verified_at,
        "source_page": source_page, "principal_id": principal_id,
    })


def formula_withdrawal_payload(code_id, edition_id, formula_id, formula_digest, withdrawn_at, reason, approver):
    return strict_json({
        "kind": "formula_withdrawal", "code_id": code_id, "edition_id": edition_id, "formula_id": formula_id,
        "formula_digest": formula_digest, "withdrawn_at": withdrawn_at, "reason": reason, "approver": approver,
    })


# ---------- اعتبارسنجی ساختاری ----------

def _validate_tree(node, names, depth, counter):
    counter[0] = counter[0] + 1
    if counter[0] > MAX_NODES:
        raise FormulaError("عبارت بیش از حد بزرگ است")
    if depth > MAX_DEPTH:
        raise FormulaError("عمق عبارت بیش از حد است")
    if not isinstance(node, dict) or "op" not in node:
        raise FormulaError("گرهٔ عبارت نامعتبر است")
    op = node["op"]
    if op not in SUPPORTED_OPS:
        raise FormulaError(f"عملگر پشتیبانی‌نشده: {op!r}")
    if op == "const":
        if set(node) - {"op", "value", "unit"}:
            raise FormulaError("فیلد اضافی در const")
        value = node.get("value")
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise FormulaError("مقدار ثابت باید عدد متناهی باشد")
        unit = node.get("unit", "-")
        return _linear_dim(unit)
    if op == "var":
        if set(node) != {"op", "name"}:
            raise FormulaError("ساختار var نادرست است")
        if node["name"] not in names:
            raise FormulaError(f"متغیر تعریف‌نشده: {node['name']!r}")
        return names[node["name"]]
    if op == "neg":
        if set(node) != {"op", "arg"}:
            raise FormulaError("ساختار neg نادرست است")
        return _validate_tree(node["arg"], names, depth + 1, counter)
    if op == "pow":
        if set(node) != {"op", "base", "exponent"}:
            raise FormulaError("ساختار pow نادرست است")
        exp = node["exponent"]
        if isinstance(exp, bool) or not isinstance(exp, int):
            raise FormulaError("توان باید عدد صحیح باشد")
        return _validate_tree(node["base"], names, depth + 1, counter) ** exp
    if set(node) != {"op", "left", "right"}:
        raise FormulaError(f"ساختار {op} نادرست است")
    left = _validate_tree(node["left"], names, depth + 1, counter)
    right = _validate_tree(node["right"], names, depth + 1, counter)
    if op in ("add", "sub"):
        if left != right:
            raise FormulaError("جمع یا تفریق فقط روی ابعاد یکسان مجاز است")
        return left
    if op == "mul":
        return left * right
    return left / right


def _same_unit(a, b):
    try:
        return REGISTRY.resolve(a) == REGISTRY.resolve(b)
    except UnitError as exc:
        raise FormulaError(str(exc)) from exc


def normalise_formula_units(formula):
    """شکل متعارف یک فرمول: هر نام جایگزین واحد به شناسهٔ ثبت تبدیل می‌شود (هویت قطعی).

    فرمول‌های ذخیره‌شدهٔ قبلی دست‌نخورده می‌مانند؛ ثبت جدید همیشه شکل متعارف را ذخیره می‌کند."""
    variables = tuple(Variable(name=v.name, unit=REGISTRY.resolve(v.unit), binding=v.binding,
                               param_id=v.param_id) for v in formula.variables)
    return replace(formula, output_unit=REGISTRY.resolve(formula.output_unit), variables=variables)


def _check_expression_text(expression_json, names):
    try:
        tree = json.loads(expression_json)
    except ValueError as exc:
        raise FormulaError("عبارت JSON معتبر نیست") from exc
    return _validate_tree(tree, names, 0, [0])


def validate_formula(formula, *, edition_clauses, edition_parameters, edition_source_sha256):
    """اعتبارسنجی ساختاری کامل. هیچ ادعای رسمی بودن ندارد."""
    if not isinstance(formula, FormulaRecord):
        raise FormulaError("فرمول باید FormulaRecord باشد")
    if not isinstance(formula.formula_id, str) or not formula.formula_id.strip():
        raise FormulaError("شناسهٔ فرمول لازم است")
    if formula.is_test_data != formula.formula_id.startswith(SYNTHETIC_PREFIX):
        raise FormulaError("فرمول آزمایشی باید با پیشوند synthetic. و علامت داده آزمایشی ثبت شود، و برعکس")
    if not formula.code_id or not formula.edition_id:
        raise FormulaError("خانواده و ویرایش فرمول لازم است")
    if not formula.clause_ref or formula.clause_ref not in edition_clauses:
        raise FormulaError(f"بند {formula.clause_ref!r} در فهرست بندهای ویرایش نیست")
    if not formula.source_sha256 or formula.source_sha256 != edition_source_sha256:
        raise FormulaError("هش منبع فرمول با منبع ویرایش همخوان نیست")
    if not formula.output_name or not _known_unit(formula.output_unit):
        raise FormulaError("خروجی یا واحد خروجی نامعتبر است")
    names = {}
    seen = set()
    for v in formula.variables:
        if not isinstance(v, Variable) or not v.name or v.name in seen:
            raise FormulaError("متغیر نامعتبر یا تکراری")
        seen.add(v.name)
        if v.binding not in BINDINGS:
            raise FormulaError(f"نوع اتصال نامعتبر برای {v.name}")
        names[v.name] = _linear_dim(v.unit)
        if v.binding == "parameter":
            param = edition_parameters.get(v.param_id)
            if param is None:
                raise FormulaError(f"پارامتر {v.param_id!r} در ویرایش نیست")
            if not _same_unit(param.unit, v.unit):
                raise FormulaError(f"واحد متغیر {v.name} با واحد پارامتر {v.param_id} یکی نیست")
            if isinstance(param.value, bool) or not isinstance(param.value, (int, float)):
                raise FormulaError(f"پارامتر {v.param_id} عددی نیست")
        elif v.param_id:
            raise FormulaError("متغیر ورودی نباید پارامتر ارجاع کند")
    dim = _check_expression_text(formula.expression_json, names)
    if dim != _linear_dim(formula.output_unit):
        raise FormulaError("بعد عبارت با بعد واحد خروجی همخوان نیست")
    for c in formula.conditions:
        if c.variable not in names or c.op not in CONDITION_OPS:
            raise FormulaError("شرط کاربرد نامعتبر است")
        if isinstance(c.value, bool) or not isinstance(c.value, (int, float)) or not math.isfinite(c.value):
            raise FormulaError("مقدار شرط کاربرد باید عدد متناهی باشد")
    for a in formula.assumptions:
        if not isinstance(a, str) or not a.strip():
            raise FormulaError("فرض باید رشتهٔ غیرخالی باشد")
    return True


# ---------- ارزیابی محدود ----------

def _eval_node(node, values, si):
    op = node["op"]
    if op == "const":
        unit = node.get("unit", "-")
        return float(node["value"]) * _factor(unit)
    if op == "var":
        return si[node["name"]]
    if op == "neg":
        return -_eval_node(node["arg"], values, si)
    if op == "pow":
        return _eval_node(node["base"], values, si) ** node["exponent"]
    left = _eval_node(node["left"], values, si)
    right = _eval_node(node["right"], values, si)
    if op == "add":
        return left + right
    if op == "sub":
        return left - right
    if op == "mul":
        return left * right
    if right == 0:
        raise FormulaError("تقسیم بر صفر در ارزیابی فرمول")
    return left / right


def _evaluate_formula_unchecked(formula, values):
    """ارزیابی قطعی بدون هیچ بررسی اعتماد. فقط برای دروازهٔ محاسبه (design.steel.gate) و آزمون‌های ساختاری.

    هیچ فراخوانی دیگری نباید این تابع را مستقیم صدا بزند؛ هر محاسبه باید از دروازه بگذرد.

    شرط‌های کاربرد پیش از محاسبه بررسی می‌شوند؛ خارج از محدوده خطا است. هیچ نتیجه‌ای
    به‌عنوان معتبر یا رسمی برچسب نمی‌خورد.
    """
    if not isinstance(values, dict):
        raise FormulaError("مقادیر ورودی باید نگاشت باشند")
    names = {v.name: v for v in formula.variables}
    for name in names:
        if name not in values:
            raise FormulaError(f"مقدار متغیر {name!r} داده نشده است")
    si = {}
    for name, var in names.items():
        raw = values[name]
        if isinstance(raw, bool) or not isinstance(raw, (int, float)) or not math.isfinite(raw):
            raise FormulaError(f"مقدار {name} باید عدد متناهی باشد")
        si[name] = float(raw) * _factor(var.unit)
    for c in formula.conditions:
        threshold = float(c.value) * _factor(names[c.variable].unit)
        actual = si[c.variable]
        ok = {">=": actual >= threshold, "<=": actual <= threshold,
              ">": actual > threshold, "<": actual < threshold}[c.op]
        if not ok:
            raise FormulaError(f"خارج از محدودهٔ کاربرد: {c.variable} {c.op} {c.value}")
    result_si = _eval_node(json.loads(formula.expression_json), values, si)
    if not math.isfinite(result_si):
        raise FormulaError("نتیجه متناهی نیست")
    return result_si / _factor(formula.output_unit)

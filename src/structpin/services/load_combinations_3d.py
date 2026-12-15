"""سیستم ترکیب بار برای قاب سه‌بعدی STRUCTPIN.

اصول معماری:
    - SpaceModel (هندسه، مصالح، مقاطع، قیود) مدل پایه است و بار ندارد. بارها فقط داخل
      LoadCase تعریف می‌شوند؛ ورود بار مستقیم به مدل پایه برای ترکیب خطا است (جلوگیری از
      جمع شدن ناخواسته).
    - LoadCombination فهرستی از (نام الگو، ضریب) است. تحلیل هر ترکیب روی یک SpaceModel
      تازه با بارهای مقیاس‌شده انجام می‌شود؛ مدل پایه و الگوها هرگز تغییر نمی‌کنند.
    - نتایج هر ترکیب جداگانه و با کپی عمیق ذخیره می‌شوند و با نام قابل بازیابی‌اند.
    - این ماژول هیچ ضریب یا ترکیب آیین‌نامه‌ای ندارد. ترکیب‌های آیین‌نامه‌ای (ایران،
      بین‌المللی) داده‌های ورودی هستند که باید از منبع تأیید شوند و می‌توانند به‌صورت
      LoadCombination تعریف شوند، بدون تغییر این ماژول.

محدودیت تحلیل (مستند):
    - ترکیب بار فقط برای تحلیل خطی‌ِ استاتیکی معتبر است: جمع آثار (superposition) برای مدل خطی برقرار است.
    - تحلیل غیرخطی (هندسی P-Delta، مصالح، بزرگ‌تغییرشکل) و تحلیل دینامیکی پشتیبانی نمی‌شوند؛
      ضرایب ترکیب نباید برای این تحلیل‌ها به‌کار رود.
    - ترکیب‌های آیین‌نامه‌ای خارج از این ماژول تعریف و تأیید می‌شوند؛ هیچ بند آیین‌نامه‌ای در کد نیست.

جزئیات بار هر الگو:
    nodal:  ((node, fx, fy, fz, mx, my, mz), ...)
    udl:    ((member, qx, qy, qz), ...)                    بار گسترده‌ی یکنواخت تمام طول
    points: ((member, a, px, py, pz), ...)                 بار متمرکز در فاصلهٔ a از گرهٔ i
"""

import copy
import math
from dataclasses import dataclass

from structpin.fem.frame3d import solve_space_frame
from structpin.fem.frame3d_pdelta import solve_space_frame_second_order
from structpin.model.space_model import SpaceModel
from structpin.model.structural_model import ModelError

__all__ = [
    "LoadCase",
    "LoadCombination",
    "CombinationResults",
    "build_combination_model",
    "analyze_combinations",
]


@dataclass(frozen=True)
class LoadCase:
    name: str
    nodal: tuple = ()
    udl: tuple = ()
    points: tuple = ()
    thermal: tuple = ()  # ((member, dT_mean, gy, gz), ...)


@dataclass(frozen=True)
class LoadCombination:
    """ترکیب بار. origin="user": ضرایب عددی ورودی کاربر (غیرآیین‌نامه‌ای).
    origin="code": ضرایب باید BoundValue رسمی از ویرایش pin شده باشند و بدون دروازه پذیرفته نمی‌شوند (G-09).
    """
    name: str
    factors: tuple  # ((case_name, factor), ...) factor: عدد (user) یا BoundValue رسمی (code)
    origin: str = "user"


def _resolve_combination(combo, code_gate):
    """تبدیل ضرایب به عدد. ترکیب آیین‌نامه‌ای فقط از دروازهٔ محاسبه عبور می‌کند."""
    from structpin.design.steel.gate import BoundValue, PropertyOrigin, resolve_value
    if combo.origin == "user":
        for case_name, factor in combo.factors:
            if isinstance(factor, BoundValue):
                raise ValueError(f"ترکیب کاربر {combo.name!r} ضریب آیین‌نامه‌ای {case_name!r} نمی‌پذیرد؛ "
                                 "ترکیب آیین‌نامه‌ای با origin='code' لازم است")
            if isinstance(factor, bool) or not isinstance(factor, (int, float)):
                raise ValueError(f"ضریب کاربر {combo.name!r} برای {case_name!r} باید عدد باشد")
        return combo
    if combo.origin != "code":
        raise ValueError(f"مبدأ ترکیب بار نامعتبر: {combo.origin!r}")
    if code_gate is None:
        raise ValueError(f"ترکیب بار {combo.name!r} آیین‌نامه‌ای است؛ دروازهٔ محاسبه لازم است")
    context, registry, policy = code_gate
    resolved = []
    for case_name, factor in combo.factors:
        if not isinstance(factor, BoundValue) or factor.origin is not PropertyOrigin.OFFICIAL:
            raise ValueError(f"ضریب ترکیب آیین‌نامه‌ای {combo.name!r} برای {case_name!r} باید رسمی باشد")
        resolved.append((case_name, resolve_value(factor, context, registry, policy)))
    return LoadCombination(name=combo.name, factors=tuple(resolved), origin="code")


def _check_name(name, kind):
    if not isinstance(name, str) or not name.strip():
        raise ModelError(f"نام {kind} باید متن غیرخالی باشد")
    return name


def _finite(values, where):
    for v in values:
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
            raise ModelError(f"{where}: مقدار باید عدد متناهی باشد؛ مقدار داده‌شده: {v!r}")


def _normalize_case(case):
    if not isinstance(case, LoadCase):
        raise ModelError("الگوی بار باید از نوع LoadCase باشد")
    _check_name(case.name, "الگوی بار")
    for row in case.nodal:
        if len(row) != 7:
            raise ModelError(f"الگوی {case.name}: بار گرهی باید هفت مقدار داشته باشد")
        _finite(row[1:], f"الگوی {case.name}، بار گرهی گره {row[0]}")
    for row in case.udl:
        if len(row) != 4:
            raise ModelError(f"الگوی {case.name}: بار گسترده باید چهار مقدار داشته باشد")
        _finite(row[1:], f"الگوی {case.name}، بار گسترده عضو {row[0]}")
    for row in case.points:
        if len(row) != 5:
            raise ModelError(f"الگوی {case.name}: بار متمرکز باید پنج مقدار داشته باشد")
        _finite(row[1:], f"الگوی {case.name}، بار متمرکز عضو {row[0]}")
    for row in case.thermal:
        if len(row) != 4:
            raise ModelError(f"الگوی {case.name}: بار حرارتی باید چهار مقدار داشته باشد")
        _finite(row[1:], f"الگوی {case.name}، بار حرارتی عضو {row[0]}")
    return case


def _validate_definitions(base, cases, combinations):
    if base.nodal_loads or base.member_udls or base.member_points:
        raise ModelError(
            "مدل پایه بار مستقیم دارد؛ بارها باید داخل LoadCase تعریف شوند تا از جمع شدن ناخواسته جلوگیری شود"
        )
    names = set()
    for case in cases:
        _normalize_case(case)
        if case.name in names:
            raise ModelError(f"نام الگوی بار تکراری است: {case.name!r}")
        names.add(case.name)
    cmap = {c.name: c for c in cases}
    combo_names = set()
    for combo in combinations:
        _check_name(combo.name, "ترکیب بار")
        if combo.name in combo_names:
            raise ModelError(f"نام ترکیب بار تکراری است: {combo.name!r}")
        combo_names.add(combo.name)
        if not combo.factors:
            raise ModelError(f"ترکیب {combo.name!r} خالی است")
        for case_name, factor in combo.factors:
            if case_name not in cmap:
                raise ModelError(f"ترکیب {combo.name!r} به الگوی ناموجود {case_name!r} ارجاع می‌دهد")
            _finite([factor], f"ضریب الگوی {case_name!r} در ترکیب {combo.name!r}")
    return cmap


def build_combination_model(base, cases, combination):
    """مدل تازه‌ای با هندسه و قیود مدل پایه و بارهای مقیاس‌شدهٔ یک ترکیب می‌سازد."""
    cmap = _validate_definitions(base, cases, [combination])
    m = SpaceModel(f"{base.name}:{combination.name}")
    m.materials = dict(base.materials)
    m.sections = dict(base.sections)
    m.nodes = dict(base.nodes)
    m.members = dict(base.members)
    m.restraints = list(base.restraints)
    for case_name, f in combination.factors:
        case = cmap[case_name]
        for node, fx, fy, fz, mx, my, mz in case.nodal:
            m.add_nodal_load(node, f * fx, f * fy, f * fz, f * mx, f * my, f * mz)
        for member, qx, qy, qz in case.udl:
            m.add_member_udl(member, f * qx, f * qy, f * qz)
        for member, a, px, py, pz in case.points:
            m.add_member_point(member, a, f * px, f * py, f * pz)
        for member, dT, gy, gz in case.thermal:
            m.add_member_thermal(member, f * dT, f * gy, f * gz)
    return m


class CombinationResults:
    """نتایج ذخیره‌شدهٔ ترکیب‌ها با نام قابل بازیابی (کپی عمیق؛ تغییر نتیجه‌ها بر ذخیره اثر ندارد)."""

    def __init__(self):
        self._results = {}

    def _store(self, name, result):
        self._results[name] = copy.deepcopy(result)

    def names(self):
        return tuple(self._results)

    def __contains__(self, name):
        return name in self._results

    def __getitem__(self, name):
        if name not in self._results:
            raise KeyError(f"ترکیب بار {name!r} تحلیل نشده است")
        return copy.deepcopy(self._results[name])


def analyze_combinations(base, cases, combinations, second_order=False, *, code_gate=None):
    """تحلیل مستقل هر ترکیب و بازگرداندن CombinationResults.

    هر ترکیب روی مدل تازه‌ای تحلیل می‌شود؛ خطای یک ترکیب بدون پنهان‌کاری به فراخواننده منتقل می‌شود.
    second_order=False (پیش‌فرض): تحلیل خطی. True: تحلیل P-Delta هر ترکیب (مستقل و با همان ورودی).
    """
    cases = list(cases)
    combinations = [_resolve_combination(c, code_gate) for c in combinations]
    _validate_definitions(base, cases, combinations)
    results = CombinationResults()
    for combo in combinations:
        model = build_combination_model(base, cases, combo)
        if second_order:
            result, _info = solve_space_frame_second_order(model)
        else:
            result = solve_space_frame(model)
        results._store(combo.name, result)
    return results

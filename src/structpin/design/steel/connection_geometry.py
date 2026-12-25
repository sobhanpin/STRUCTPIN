"""هندسهٔ اتصال عضو فولادی (Stage 3): واقعیت‌های هندسی خام، جدا از خواص مقطع و از هر فرمول.

اصول قابل حسابرسی:
1. مدل مستقل است. هیچ خاصیت مقطع کاتالوگی، طرح P1-4، یا ``quantities.PROPERTIES`` تغییر نمی‌کند.
2. فقط واقعیت‌های هندسی ثبت می‌شوند: شناسهٔ عضو، مرجع مقطع ناخالص، نوع اتصال، سوراخ‌ها (قطر و مختصات)،
   ابعاد اتصال، جهت بار، واحد و قاب مختصات، و منبع. هر طول به واحد متعارف متر و با مقدار ورودی حسابرسی ثبت می‌شود.
3. هیچ سطح خالص، کاهش سوراخ، ضریب تأخیر برشی، فاصلهٔ زیگزاگ یا مقاومت پارگی محاسبه نمی‌شود. فاصلهٔ مرکز
   سوراخ‌ها تنها مشتق هندسی محض است و جدا از داده‌های خام گزارش می‌شود.
4. تناقض فیزیکی یا ساختاری (شناسهٔ تکراری، هم‌پوشانی سوراخ‌ها، سوراخ در اتصال جوشی، منبع دستکاری‌شده) خطای ساخت است.
   نبود داده یا ابهام (نوع یا جهت نامشخص، بدون سوراخ، ابعاد لازم ناقص) گزارش NOT_VERIFIABLE است و هرگز حدس زده نمی‌شود.
5. هیچ ادعای آماده‌بودن برای محاسبهٔ پارگی وجود ندارد: ``rupture_ready`` همیشه False است و موانع صریح فهرست می‌شوند.
6. فهرست ابعاد لازم برای هر نوع اتصال یک **طرح ورودی موقت** است، نه ضابطه؛ مالک باید آن را تأیید کند.
"""

import hashlib
import math
from dataclasses import dataclass, field

from structpin.codes.records import sha256_text, strict_json
from structpin.codes.states import NotVerified
from structpin.units import REGISTRY, UnitError

GEOMETRY_SCHEMA = "structpin.steel.connection_geometry/1"
COORDINATE_FRAME = "member_local_xy_origin_at_connection"
CONNECTION_TYPES = ("bolted", "welded", "unspecified")
LOAD_AXES = ("x", "y", "unspecified")
DIMENSION_NAMES = ("connection_length", "end_distance", "edge_distance", "hole_pitch", "gauge",
                   "connected_thickness")
# طرح ورودی موقت برای کامل بودن داده (نه ضابطهٔ آیین‌نامه). مالک باید تأیید کند؛ تا آن زمان NOT_VERIFIABLE می‌ماند.
REQUIRED_DIMENSIONS = {
    "bolted": ("end_distance", "hole_pitch", "connected_thickness"),
    "welded": ("connection_length", "connected_thickness"),
}
SOURCE_ORIGINS = ("user_input", "drawing", "synthetic_test")
STATUS_CONSISTENT = "raw_consistent"
STATUS_NOT_VERIFIABLE = "not_verifiable"
RUPTURE_BLOCKERS = (
    "مقطع ناخالص: خواص رسمی ابعاد مقطع هنوز از طریق دروازه به این هندسه متصل نشده‌اند",
    "سطح خالص و قاعدهٔ کاهش سوراخ: فرمول رسمی تأیید نشده است (G-29)",
    "ضریب تأخیر برشی: فرمول رسمی تأیید نشده است (G-29)",
    "فاصلهٔ زیگزاگ و تصحیح آرایش سوراخ‌ها: فرمول رسمی تأیید نشده است (G-29)",
    "مقاومت پارگی: فرمول رسمی تأیید نشده است (G-29)",
)

_SHA_LENGTH = len(hashlib.sha256(b"").hexdigest())
_SHA_CHARS = frozenset("0123456789abcdef")
_TOKEN = object()


def _text(value, where):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{where} باید رشتهٔ غیرخالی باشد")
    return value


def _finite(value, where):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{where} باید عدد متناهی باشد")
    try:
        converted = float(value)
    except (OverflowError, TypeError, ValueError) as exc:
        raise ValueError(f"{where} باید عدد متناهی باشد") from exc
    if not math.isfinite(converted):
        raise ValueError(f"{where} باید عدد متناهی باشد")
    return converted


def _is_sha(text):
    return isinstance(text, str) and len(text) == _SHA_LENGTH and set(text) <= _SHA_CHARS


@dataclass(frozen=True)
class Length:
    """طول با مقدار متعارف (متر) و مقدار ورودی حسابرسی. فقط ``make_length`` از بیرون ساخته می‌شود؛ ساختار دوباره بررسی می‌شود."""
    value_m: float
    input_value: float
    input_unit: str

    def as_dict(self):
        return {"value_m": self.value_m, "input_value": self.input_value, "input_unit": self.input_unit}


def make_length(value, unit):
    value = _finite(value, "طول")
    _text(unit, "واحد طول")
    if REGISTRY.quantity_of(unit).name != "length":
        raise UnitError(f"واحد {unit!r} طول نیست")
    canonical, canon_unit = REGISTRY.to_canonical(value, unit)
    if canon_unit != "m":
        raise UnitError("واحد متعارف طول باید متر باشد")
    return Length(canonical, value, unit)


def _check_length(length):
    """بازبینی طول حتی اگر شیء دستکاری شده باشد: مقدار متعارف باید از ورودی و واحد ثبت‌شده بیاید."""
    if not isinstance(length, Length):
        raise ValueError("طول باید Length باشد")
    if REGISTRY.quantity_of(length.input_unit).name != "length":
        raise UnitError(f"واحد {length.input_unit!r} طول نیست")
    canonical, canon_unit = REGISTRY.to_canonical(length.input_value, length.input_unit)
    if canon_unit != "m" or canonical != length.value_m:
        raise UnitError("طول با مقدار ورودی و واحد ثبت‌شده همخوان نیست")
    return length


@dataclass(frozen=True)
class Hole:
    hole_id: str
    x: Length
    y: Length
    diameter: Length

    def as_dict(self):
        return {"hole_id": self.hole_id, "x": self.x.as_dict(), "y": self.y.as_dict(),
                "diameter": self.diameter.as_dict()}


def make_hole(hole_id, *, x, y, diameter):
    """x، y و diameter هر کدام جفت (مقدار، واحد) هستند."""
    _text(hole_id, "شناسهٔ سوراخ")
    lx = make_length(*x)
    ly = make_length(*y)
    ld = make_length(*diameter)
    if not ld.value_m > 0:
        raise ValueError(f"قطر سوراخ {hole_id!r} باید مثبت باشد")
    return Hole(hole_id, lx, ly, ld)


@dataclass(frozen=True)
class GeometrySource:
    origin: str
    label: str
    document_sha256: str
    is_test_data: bool

    def as_dict(self):
        return {"origin": self.origin, "label": self.label, "document_sha256": self.document_sha256,
                "is_test_data": self.is_test_data}


def make_source(origin, label, document_sha256=""):
    if origin not in SOURCE_ORIGINS:
        raise ValueError(f"مبدأ هندسه نامعتبر: {origin!r}")
    _text(label, "برچسب منبع")
    if origin == "drawing":
        if not _is_sha(document_sha256):
            raise ValueError("نقشهٔ منبع باید هش SHA-256 معتبر داشته باشد")
    elif document_sha256:
        raise ValueError("فقط منبع نقشه هش سند دارد")
    if origin == "synthetic_test":
        if not label.startswith("synthetic."):
            raise ValueError("داده آزمایشی باید برچسب synthetic. داشته باشد")
    elif label.startswith("synthetic."):
        raise ValueError("برچسب synthetic. فقط برای داده آزمایشی است")
    return GeometrySource(origin, label, document_sha256, origin == "synthetic_test")


@dataclass(frozen=True)
class ConnectionGeometry:
    """هندسهٔ خام اتصال. فقط ``build_connection_geometry`` آن را می‌سازد."""
    member_id: str
    section_id: str
    catalogue_ref: str
    connection_type: str
    load_axis: str
    load_sense: int
    coordinate_frame: str
    holes: tuple
    dimensions: tuple
    source: GeometrySource
    _origin_token: object = field(default=None, init=False, repr=False, compare=False)

    def __post_init__(self):
        if self._origin_token is not _TOKEN:
            raise TypeError("ConnectionGeometry فقط از طریق build_connection_geometry ساخته می‌شود")

    def __reduce_ex__(self, protocol):
        raise TypeError("هندسهٔ اتصال قابل کپی یا سریال‌سازی شیء نیست؛ از to_dict و geometry_from_dict استفاده کنید")

    def payload(self):
        return {
            "member_id": self.member_id,
            "section_id": self.section_id,
            "catalogue_ref": self.catalogue_ref,
            "connection_type": self.connection_type,
            "load_axis": self.load_axis,
            "load_sense": self.load_sense,
            "coordinate_frame": self.coordinate_frame,
            "holes": [h.as_dict() for h in self.holes],
            "dimensions": {name: length.as_dict() for name, length in self.dimensions},
            "source": self.source.as_dict(),
            "unit_registry_sha256": REGISTRY.digest(),
        }

    def digest(self):
        return sha256_text(strict_json(self.payload()))

    def to_dict(self):
        data = self.payload()
        data["schema"] = GEOMETRY_SCHEMA
        data["geometry_sha256"] = self.digest()
        return data


def _pair_distance(a, b):
    return math.hypot(b.x.value_m - a.x.value_m, b.y.value_m - a.y.value_m)


def build_connection_geometry(*, member_id, section_id, catalogue_ref, connection_type, load_axis, load_sense,
                              holes, dimensions, source, coordinate_frame=COORDINATE_FRAME):
    """سازندهٔ مجاز. تناقض‌ها خطا می‌دهند؛ ابهام‌ها در ``validate_connection_geometry`` گزارش می‌شوند."""
    _text(member_id, "شناسهٔ عضو")
    _text(section_id, "شناسهٔ مقطع ناخالص")
    _text(catalogue_ref, "مرجع کاتالوگ مقطع")
    if connection_type not in CONNECTION_TYPES:
        raise ValueError(f"نوع اتصال نامعتبر: {connection_type!r}")
    if load_axis not in LOAD_AXES:
        raise ValueError(f"محور بار نامعتبر: {load_axis!r}")
    if isinstance(load_sense, bool) or not isinstance(load_sense, int) or load_sense not in (-1, 0, 1):
        raise ValueError("علامت جهت بار باید ۱، ۰ یا ۱- باشد")
    if load_axis == "unspecified" and load_sense != 0:
        raise ValueError("جهت بار نامشخص نمی‌تواند علامت داشته باشد")
    if coordinate_frame != COORDINATE_FRAME:
        raise ValueError(f"قاب مختصات پشتیبانی نمی‌شود: {coordinate_frame!r}")
    if not isinstance(source, GeometrySource):
        raise ValueError("منبع هندسه باید GeometrySource باشد")
    if make_source(source.origin, source.label, source.document_sha256) != source:
        raise ValueError("منبع هندسه با قواعد منبع همخوان نیست (احتمال دستکاری)")

    holes = list(holes)
    for h in holes:
        if not isinstance(h, Hole):
            raise ValueError("سوراخ باید Hole باشد")
        _text(h.hole_id, "شناسهٔ سوراخ")
        _check_length(h.x)
        _check_length(h.y)
        _check_length(h.diameter)
        if not h.diameter.value_m > 0:
            raise ValueError(f"قطر سوراخ {h.hole_id!r} باید مثبت باشد")
    ids = [h.hole_id for h in holes]
    if len(set(ids)) != len(ids):
        raise ValueError("شناسهٔ سوراخ تکراری است")
    if connection_type == "welded" and holes:
        raise ValueError("اتصال جوشی نباید سوراخ داشته باشد")
    holes.sort(key=lambda h: h.hole_id)
    for i, a in enumerate(holes):
        for b in holes[i + 1:]:
            minimum_center_distance = a.diameter.value_m / 2.0 + b.diameter.value_m / 2.0
            if _pair_distance(a, b) < minimum_center_distance:
                raise ValueError(f"سوراخ‌های {a.hole_id!r} و {b.hole_id!r} هم‌پوشانی دارند")

    if not isinstance(dimensions, dict):
        raise ValueError("ابعاد اتصال باید نگاشت نام به (مقدار، واحد) باشد")
    dims = []
    for name in sorted(dimensions):
        if name not in DIMENSION_NAMES:
            raise ValueError(f"نام بعد ناشناخته: {name!r}")
        pair = dimensions[name]
        if not isinstance(pair, tuple):
            raise ValueError(f"بعد {name!r} باید جفت (مقدار، واحد) باشد")
        try:
            value, unit = pair
        except ValueError as exc:
            raise ValueError(f"بعد {name!r} باید جفت (مقدار، واحد) باشد") from exc
        length = make_length(value, unit)
        if not length.value_m > 0:
            raise ValueError(f"بعد {name!r} باید مثبت باشد")
        dims.append((name, length))

    return _make_geometry(
        member_id=member_id, section_id=section_id, catalogue_ref=catalogue_ref,
        connection_type=connection_type, load_axis=load_axis, load_sense=load_sense,
        coordinate_frame=coordinate_frame, holes=tuple(holes), dimensions=tuple(dims), source=source,
    )


def _make_geometry(**fields):
    geometry = object.__new__(ConnectionGeometry)
    for name, value in fields.items():
        object.__setattr__(geometry, name, value)
    object.__setattr__(geometry, "_origin_token", _TOKEN)
    geometry.__post_init__()
    return geometry


@dataclass(frozen=True)
class GeometryReport:
    member_id: str
    section_id: str
    status: str
    rupture_ready: bool
    reasons: tuple
    blockers: tuple
    derived: tuple
    geometry_sha256: str
    unit_registry_sha256: str
    source: dict

    def as_dict(self):
        return {
            "schema": "structpin.steel.connection_geometry.report/1",
            "member_id": self.member_id,
            "section_id": self.section_id,
            "status": self.status,
            "rupture_ready": self.rupture_ready,
            "reasons": list(self.reasons),
            "blockers": list(self.blockers),
            "derived_geometric_facts": [dict(d) for d in self.derived],
            "geometry_sha256": self.geometry_sha256,
            "unit_registry_sha256": self.unit_registry_sha256,
            "source": dict(self.source),
        }

    def digest(self):
        return sha256_text(strict_json(self.as_dict()))


def validate_connection_geometry(geometry):
    """گزارش هندسه: وضعیت، ابهام‌ها، موانع پارگی، و فاصلهٔ مراکز سوراخ‌ها به‌عنوان مشتق هندسی جدا."""
    if not isinstance(geometry, ConnectionGeometry):
        raise ValueError("هندسهٔ معتبر لازم است")
    reasons = []
    if geometry.connection_type == "unspecified":
        reasons.append("نوع اتصال مشخص نیست؛ الزامات داده ارزیابی نشد")
    if geometry.load_axis == "unspecified":
        reasons.append("جهت بار مشخص نیست")
    elif geometry.load_sense == 0:
        reasons.append("علامت جهت بار مشخص نیست")
    if geometry.connection_type == "bolted" and not geometry.holes:
        reasons.append("اتصال پیچی بدون سوراخ ثبت شده است")
    present = {name for name, _ in geometry.dimensions}
    missing = [n for n in REQUIRED_DIMENSIONS.get(geometry.connection_type, ()) if n not in present]
    if missing:
        reasons.append("ابعاد لازم ثبت نشده‌اند: " + "، ".join(missing))

    derived = []
    for i, a in enumerate(geometry.holes):
        for b in geometry.holes[i + 1:]:
            derived.append({"kind": "geometric_distance", "hole_a": a.hole_id, "hole_b": b.hole_id,
                            "distance_m": _pair_distance(a, b)})
    return GeometryReport(
        member_id=geometry.member_id,
        section_id=geometry.section_id,
        status=STATUS_NOT_VERIFIABLE if reasons else STATUS_CONSISTENT,
        rupture_ready=False,
        reasons=tuple(reasons),
        blockers=RUPTURE_BLOCKERS,
        derived=tuple(derived),
        geometry_sha256=geometry.digest(),
        unit_registry_sha256=REGISTRY.digest(),
        source=geometry.source.as_dict(),
    )


def check_geometry_for_section(geometry, section):
    """اتصال هندسه به مقطع. فقط شناسه و پرچم آزمایشی مقطع خوانده می‌شود (بدون وارد کردن ماژول مقطع)."""
    if not isinstance(geometry, ConnectionGeometry):
        raise ValueError("هندسهٔ معتبر لازم است")
    section_id = getattr(section, "section_id", None)
    is_test = getattr(section, "is_test_data", None)
    if section_id is None or is_test is None:
        raise ValueError("مقطع معتبر نیست")
    if section_id != geometry.section_id:
        raise ValueError(f"شناسهٔ مقطع {section_id!r} با هندسه {geometry.section_id!r} یکی نیست")
    if bool(is_test) != geometry.source.is_test_data:
        raise NotVerified("داده آزمایشی و معتبر نباید در یک هندسه و یک مقطع مخلوط شوند")
    return True


_DICT_KEYS = frozenset({"schema", "member_id", "section_id", "catalogue_ref", "connection_type", "load_axis",
                        "load_sense", "coordinate_frame", "holes", "dimensions", "source",
                        "unit_registry_sha256", "geometry_sha256"})
_LENGTH_KEYS = frozenset({"value_m", "input_value", "input_unit"})


def _length_pair(data):
    if not isinstance(data, dict) or set(data) != _LENGTH_KEYS:
        raise ValueError("ساختار طول ناقص یا اضافی است")
    return (data["input_value"], data["input_unit"])


def geometry_from_dict(data):
    """بازسازی هندسه از سند سریال‌شده. هر دستکاری، تغییر واحد ثبت، یا ناهمخوانی دیجست خطای NotVerified/ValueError است."""
    if not isinstance(data, dict):
        raise ValueError("سند هندسه باید نگاشت باشد")
    if set(data) != _DICT_KEYS:
        raise ValueError("کلیدهای سند هندسه ناقص یا اضافی‌اند")
    if data["schema"] != GEOMETRY_SCHEMA:
        raise ValueError("نسخهٔ سند هندسه پشتیبانی نمی‌شود")
    if data["unit_registry_sha256"] != REGISTRY.digest():
        raise NotVerified("ثبت واحد پس از ذخیرهٔ هندسه تغییر کرده است")
    if not isinstance(data["holes"], list) or not isinstance(data["dimensions"], dict):
        raise ValueError("ساختار سوراخ‌ها یا ابعاد نادرست است")
    holes = []
    for h in data["holes"]:
        if not isinstance(h, dict) or set(h) != {"hole_id", "x", "y", "diameter"}:
            raise ValueError("ساختار سوراخ ناقص یا اضافی است")
        holes.append(make_hole(h["hole_id"], x=_length_pair(h["x"]), y=_length_pair(h["y"]),
                               diameter=_length_pair(h["diameter"])))
    dims = {name: _length_pair(v) for name, v in data["dimensions"].items()}
    src = data["source"]
    if not isinstance(src, dict) or set(src) != {"origin", "label", "document_sha256", "is_test_data"}:
        raise ValueError("ساختار منبع ناقص یا اضافی است")
    source = make_source(src["origin"], src["label"], src["document_sha256"])
    if source.is_test_data != src["is_test_data"]:
        raise NotVerified("پرچم داده آزمایشی منبع با مبدأ آن همخوان نیست")
    geometry = build_connection_geometry(
        member_id=data["member_id"], section_id=data["section_id"], catalogue_ref=data["catalogue_ref"],
        connection_type=data["connection_type"], load_axis=data["load_axis"], load_sense=data["load_sense"],
        holes=holes, dimensions=dims, source=source, coordinate_frame=data["coordinate_frame"],
    )
    if geometry.digest() != data["geometry_sha256"]:
        raise NotVerified("سابقهٔ هندسه با دیجست آن همخوان نیست")
    if geometry.to_dict() != data:
        raise NotVerified("سند هندسه با بازتولید کانونی آن همخوان نیست")
    return geometry

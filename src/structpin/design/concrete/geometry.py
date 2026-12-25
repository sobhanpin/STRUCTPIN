"""هندسهٔ مقطع مستطیلی بتن‌آرمه؛ صرفاً هندسه، نه کنترل آیین‌نامه‌ای.

تمام طول‌ها بر حسب متر هستند. این ماژول فقط مساحت‌ها، مرکز سطح و ممان‌های هندسی
مستقل بتن و فولاد را محاسبه می‌کند. هیچ ظرفیت، مقاومت، ضریب یا حکم کفایت تولید نمی‌شود.
"""
from dataclasses import dataclass
import math

# ثابت‌های ریاضیِ صرفاً هندسی؛ هیچ‌کدام ضریب یا حکم آیین‌نامه‌ای نیستند.
_TWO = 2.0
_THREE = 3.0
_FOUR = 4.0
_TWELVE = 12.0
_SIXTY_FOUR = 64.0


def _positive(value, name):
    value = _finite(value, name)
    if value <= 0.0:
        raise ValueError(f"{name} باید عدد متناهی و مثبت بر حسب متر باشد")
    return value


def _finite(value, name):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} باید عدد متناهی باشد")
    try:
        converted = float(value)
    except (OverflowError, TypeError, ValueError) as exc:
        raise ValueError(f"{name} باید عدد متناهی باشد") from exc
    if not math.isfinite(converted):
        raise ValueError(f"{name} باید عدد متناهی باشد")
    return converted


@dataclass(frozen=True)
class ReinforcingBar:
    """یک میلگرد با مختصات مرکز در دستگاه محلی مقطع و قطر بر حسب متر."""
    x: float
    y: float
    diameter: float

    def __post_init__(self):
        object.__setattr__(self, "x", _finite(self.x, "مختصات x"))
        object.__setattr__(self, "y", _finite(self.y, "مختصات y"))
        object.__setattr__(self, "diameter", _positive(self.diameter, "قطر میلگرد"))

    @property
    def area(self):
        squared = _finite(self.diameter * self.diameter, "مربع قطر میلگرد")
        return _finite((math.pi / _FOUR) * squared, "مساحت میلگرد")

    @property
    def centroidal_inertia(self):
        squared = _finite(self.diameter * self.diameter, "مربع قطر میلگرد")
        fourth_power = _finite(squared * squared, "توان چهارم قطر میلگرد")
        value = _finite((math.pi / _SIXTY_FOUR) * fourth_power, "ممان اینرسی مرکزی میلگرد")
        return value, value


@dataclass(frozen=True)
class SectionGeometry:
    """خواص هندسی بتن خالص و گروه فولاد؛ واحدها m، m² و m⁴ هستند."""
    concrete_area: float
    concrete_centroid_x: float
    concrete_centroid_y: float
    concrete_ixx: float
    concrete_iyy: float
    concrete_ixy: float
    steel_area: float
    steel_centroid_x: float
    steel_centroid_y: float
    steel_ixx: float
    steel_iyy: float
    steel_ixy: float


@dataclass(frozen=True)
class RectangularConcreteSection:
    """مقطع مستطیلی بتن‌آرمه با مختصات میلگرد از گوشهٔ پایین-چپ.

    سطح میلگردها از سطح بتن کسر می‌شود؛ خواص فولاد جداگانه گزارش می‌شوند.
    تماس میلگرد با مرز مقطع مجاز است، ولی خروج از مقطع و هم‌پوشانی میلگردها مجاز نیست.
    """
    width: float
    height: float
    bars: tuple = ()

    def __post_init__(self):
        width = _positive(self.width, "عرض مقطع")
        height = _positive(self.height, "ارتفاع مقطع")
        bars = tuple(self.bars)
        if any(not isinstance(bar, ReinforcingBar) for bar in bars):
            raise TypeError("تمام اعضای bars باید ReinforcingBar باشند")
        for index, bar in enumerate(bars):
            radius = bar.diameter / _TWO
            if bar.x < radius or bar.x > width - radius or bar.y < radius or bar.y > height - radius:
                raise ValueError(f"میلگرد {index} خارج از محدودهٔ بتن است")
            for other_index, other in enumerate(bars[:index]):
                dx = bar.x - other.x
                dy = bar.y - other.y
                minimum = _finite(radius + other.diameter / _TWO, "فاصلهٔ حداقل میلگردها")
                # hypot avoids squaring large but finite coordinate differences (inf < inf is false).
                center_distance = math.hypot(dx, dy)
                if center_distance < minimum:
                    raise ValueError(f"میلگردهای {other_index} و {index} هم‌پوشانی دارند")
        object.__setattr__(self, "width", width)
        object.__setattr__(self, "height", height)
        object.__setattr__(self, "bars", bars)

    def geometry(self):
        gross_area = _finite(self.width * self.height, "مساحت ناخالص مقطع")
        gross_x = self.width / _TWO
        gross_y = self.height / _TWO
        steel_area = sum(bar.area for bar in self.bars)
        if steel_area >= gross_area:
            raise ValueError("مساحت فولاد باید از مساحت ناخالص مقطع کمتر باشد")

        steel_x = sum(bar.area * bar.x for bar in self.bars) / steel_area if steel_area else gross_x
        steel_y = sum(bar.area * bar.y for bar in self.bars) / steel_area if steel_area else gross_y
        concrete_area = gross_area - steel_area
        concrete_x = (gross_area * gross_x - sum(bar.area * bar.x for bar in self.bars)) / concrete_area
        concrete_y = (gross_area * gross_y - sum(bar.area * bar.y for bar in self.bars)) / concrete_area

        height_squared = _finite(self.height * self.height, "مربع ارتفاع مقطع")
        height_cubed = _finite(height_squared * self.height, "توان سوم ارتفاع مقطع")
        width_squared = _finite(self.width * self.width, "مربع عرض مقطع")
        width_cubed = _finite(width_squared * self.width, "توان سوم عرض مقطع")
        ixx = _finite((self.width / _TWELVE) * height_cubed, "ممان ناخالص حول x")
        iyy = _finite((self.height / _TWELVE) * width_cubed, "ممان ناخالص حول y")
        ixy = 0.0
        steel_ixx = steel_iyy = steel_ixy = 0.0
        for bar in self.bars:
            area = bar.area
            own_ixx, own_iyy = bar.centroidal_inertia
            dx = bar.x - gross_x
            dy = bar.y - gross_y
            dy_squared = _finite(dy * dy, "مربع فاصلهٔ میلگرد از مرکز y")
            dx_squared = _finite(dx * dx, "مربع فاصلهٔ میلگرد از مرکز x")
            concrete_bar_ixx = _finite(area * dy_squared, "سهم انتقالی میلگرد حول x")
            concrete_bar_iyy = _finite(area * dx_squared, "سهم انتقالی میلگرد حول y")
            ixx = _finite(ixx - _finite(own_ixx + concrete_bar_ixx, "سهم اینرسی میلگرد حول x"),
                          "ممان بتن حول x")
            iyy = _finite(iyy - _finite(own_iyy + concrete_bar_iyy, "سهم اینرسی میلگرد حول y"),
                          "ممان بتن حول y")
            ixy = _finite(ixy - _finite(area * _finite(dx * dy, "حاصل‌ضرب فاصله‌های میلگرد"),
                                        "سهم حاصل‌ضرب میلگرد"), "ممان حاصل‌ضرب بتن")

            steel_dx = _finite(bar.x - steel_x, "فاصلهٔ میلگرد از مرکز فولاد x")
            steel_dy = _finite(bar.y - steel_y, "فاصلهٔ میلگرد از مرکز فولاد y")
            steel_dx_squared = _finite(steel_dx * steel_dx, "مربع فاصلهٔ فولاد x")
            steel_dy_squared = _finite(steel_dy * steel_dy, "مربع فاصلهٔ فولاد y")
            steel_ixx = _finite(steel_ixx + _finite(own_ixx + _finite(area * steel_dy_squared,
                                      "سهم انتقالی فولاد حول x"), "اینرسی میلگرد حول x"),
                                "ممان اینرسی فولاد حول x")
            steel_iyy = _finite(steel_iyy + _finite(own_iyy + _finite(area * steel_dx_squared,
                                      "سهم انتقالی فولاد حول y"), "اینرسی میلگرد حول y"),
                                "ممان اینرسی فولاد حول y")
            steel_product = _finite(steel_dx * steel_dy, "حاصل‌ضرب فاصله‌های فولاد")
            steel_ixy = _finite(steel_ixy + _finite(area * steel_product, "سهم حاصل‌ضرب فولاد"),
                                "ممان حاصل‌ضرب فولاد")

        concrete_dy = _finite(concrete_y - gross_y, "فاصلهٔ مرکز بتن از مرکز ناخالص y")
        concrete_dx = _finite(concrete_x - gross_x, "فاصلهٔ مرکز بتن از مرکز ناخالص x")
        concrete_dy_squared = _finite(concrete_dy * concrete_dy, "مربع فاصلهٔ مرکز بتن y")
        concrete_dx_squared = _finite(concrete_dx * concrete_dx, "مربع فاصلهٔ مرکز بتن x")
        ixx = _finite(ixx - _finite(concrete_area * concrete_dy_squared,
                                    "سهم انتقالی مرکز بتن حول x"), "ممان مرکزی بتن حول x")
        iyy = _finite(iyy - _finite(concrete_area * concrete_dx_squared,
                                    "سهم انتقالی مرکز بتن حول y"), "ممان مرکزی بتن حول y")
        concrete_product = _finite(concrete_dx * concrete_dy, "حاصل‌ضرب فاصلهٔ مرکز بتن")
        ixy = _finite(ixy - _finite(concrete_area * concrete_product,
                                    "سهم حاصل‌ضرب مرکز بتن"), "ممان حاصل‌ضرب مرکزی بتن")
        values = (
            concrete_area, concrete_x, concrete_y, ixx, iyy, ixy,
            steel_area, steel_x, steel_y, steel_ixx, steel_iyy, steel_ixy,
        )
        names = (
            "مساحت بتن", "مختصات مرکز بتن x", "مختصات مرکز بتن y",
            "ممان اینرسی بتن حول x", "ممان اینرسی بتن حول y", "ممان حاصل‌ضرب بتن",
            "مساحت فولاد", "مختصات مرکز فولاد x", "مختصات مرکز فولاد y",
            "ممان اینرسی فولاد حول x", "ممان اینرسی فولاد حول y", "ممان حاصل‌ضرب فولاد",
        )
        checked = tuple(_finite(value, name) for value, name in zip(values, names))
        return SectionGeometry(*checked)


def _polygon_sum(values, name):
    try:
        return _finite(math.fsum(values), name)
    except (OverflowError, ValueError) as exc:
        raise ValueError(f"{name} خارج از محدودهٔ عددی است") from exc


def _orientation(a, b, c):
    return _finite(
        _finite(b[0] - a[0], "اختلاف مختصات x")
        * _finite(c[1] - a[1], "اختلاف مختصات y")
        - _finite(b[1] - a[1], "اختلاف مختصات y")
        * _finite(c[0] - a[0], "اختلاف مختصات x"),
        "جهت‌گیری هندسی رأس‌ها",
    )


def _on_segment(a, b, point):
    return (
        min(a[0], b[0]) <= point[0] <= max(a[0], b[0])
        and min(a[1], b[1]) <= point[1] <= max(a[1], b[1])
    )


def _segments_intersect(a, b, c, d):
    o1, o2 = _orientation(a, b, c), _orientation(a, b, d)
    o3, o4 = _orientation(c, d, a), _orientation(c, d, b)
    if o1 == 0.0 and _on_segment(a, b, c):
        return True
    if o2 == 0.0 and _on_segment(a, b, d):
        return True
    if o3 == 0.0 and _on_segment(c, d, a):
        return True
    if o4 == 0.0 and _on_segment(c, d, b):
        return True
    return (o1 > 0.0) != (o2 > 0.0) and (o3 > 0.0) != (o4 > 0.0)


def _polygon_contains_point(vertices, point):
    winding = 0
    for index, a in enumerate(vertices):
        b = vertices[(index + 1) % len(vertices)]
        orientation = _orientation(a, b, point)
        if a[1] <= point[1] < b[1] and orientation > 0.0:
            winding += 1
        elif b[1] <= point[1] < a[1] and orientation < 0.0:
            winding -= 1
    return winding != 0


def _distance_to_segment(point, a, b):
    dx = _finite(b[0] - a[0], "طول ضلع چندضلعی x")
    dy = _finite(b[1] - a[1], "طول ضلع چندضلعی y")
    length_squared = _finite(dx * dx + dy * dy, "مربع طول ضلع چندضلعی")
    if length_squared <= 0.0:
        raise ValueError("ضلع چندضلعی نمی‌تواند طول صفر داشته باشد")
    px = _finite(point[0] - a[0], "فاصلهٔ نقطه از ضلع x")
    py = _finite(point[1] - a[1], "فاصلهٔ نقطه از ضلع y")
    projection = _finite((px * dx + py * dy) / length_squared, "پارامتر تصویر روی ضلع")
    projection = min(1.0, max(0.0, projection))
    closest_x = _finite(a[0] + projection * dx, "نقطهٔ نزدیک روی ضلع x")
    closest_y = _finite(a[1] + projection * dy, "نقطهٔ نزدیک روی ضلع y")
    return _finite(math.hypot(point[0] - closest_x, point[1] - closest_y),
                   "فاصلهٔ نقطه تا ضلع")


@dataclass(frozen=True)
class PolygonConcreteSection:
    """مقطع بتن‌آرمه با مرز خارجی چندضلعی ساده و میلگردهای دایره‌ای.

    رأس‌ها به‌ترتیب دور مرز، در دستگاه محلی متر، داده می‌شوند. چندضلعی خودتقاطع
    و حفره‌های داخلی پشتیبانی نمی‌شوند. تمام خواص صرفاً هندسی‌اند.
    """
    vertices: tuple
    bars: tuple = ()

    def __post_init__(self):
        try:
            raw_vertices = tuple(self.vertices)
            if any(not isinstance(point, (tuple, list)) or len(point) != 2
                   for point in raw_vertices):
                raise ValueError("هر رأس باید دقیقاً جفت مختصات x و y باشد")
            vertices = tuple(
                (_finite(point[0], "مختصات رأس x"), _finite(point[1], "مختصات رأس y"))
                for point in raw_vertices
            )
        except (TypeError, IndexError) as exc:
            raise ValueError("هر رأس باید جفت مختصات x و y باشد") from exc
        if len(vertices) > 1 and vertices[0] == vertices[-1]:
            vertices = vertices[:-1]
        if len(vertices) < 3 or len(set(vertices)) != len(vertices):
            raise ValueError("چندضلعی باید دست‌کم سه رأس متمایز داشته باشد")
        for index, a in enumerate(vertices):
            b = vertices[(index + 1) % len(vertices)]
            if a == b:
                raise ValueError("رأس‌های متوالی چندضلعی نمی‌توانند یکسان باشند")
            previous = vertices[index - 1]
            if _orientation(previous, a, b) == 0.0 and not _on_segment(previous, b, a):
                raise ValueError("لبه‌های مجاور چندضلعی نباید روی هم برگردند")
        edge_count = len(vertices)
        for i in range(edge_count):
            a, b = vertices[i], vertices[(i + 1) % edge_count]
            for j in range(i + 1, edge_count):
                if j == i or j == (i + 1) % edge_count or (j + 1) % edge_count == i:
                    continue
                c, d = vertices[j], vertices[(j + 1) % edge_count]
                if _segments_intersect(a, b, c, d):
                    raise ValueError("مرز چندضلعی نباید خودتقاطع یا تماس غیرمجاور داشته باشد")
        origin_x, origin_y = vertices[0]
        local_vertices = tuple(
            (_finite(x - origin_x, "مختصات محلی رأس x"),
             _finite(y - origin_y, "مختصات محلی رأس y"))
            for x, y in vertices
        )
        twice_area = _polygon_sum([
            _finite(a[0] * b[1] - b[0] * a[1], "حاصل‌ضرب برداری ضلع")
            for a, b in zip(local_vertices, local_vertices[1:] + local_vertices[:1])
        ], "دوبرابر مساحت چندضلعی")
        if twice_area == 0.0:
            raise ValueError("مساحت چندضلعی باید مثبت باشد")
        if twice_area < 0.0:
            vertices = tuple(reversed(vertices))
        bars = tuple(self.bars)
        if any(not isinstance(bar, ReinforcingBar) for bar in bars):
            raise TypeError("تمام اعضای bars باید ReinforcingBar باشند")
        for index, bar in enumerate(bars):
            center = (bar.x, bar.y)
            radius = bar.diameter / _TWO
            if not _polygon_contains_point(vertices, center):
                raise ValueError(f"مرکز میلگرد {index} داخل چندضلعی بتن نیست")
            edge_clearance = min(
                _distance_to_segment(center, a, vertices[(i + 1) % len(vertices)])
                for i, a in enumerate(vertices)
            )
            if edge_clearance < radius:
                raise ValueError(f"میلگرد {index} از مرز چندضلعی خارج می‌شود")
            for other_index, other in enumerate(bars[:index]):
                minimum = _finite(radius + other.diameter / _TWO, "فاصلهٔ حداقل میلگردها")
                if math.hypot(bar.x - other.x, bar.y - other.y) < minimum:
                    raise ValueError(f"میلگردهای {other_index} و {index} هم‌پوشانی دارند")
        object.__setattr__(self, "vertices", vertices)
        object.__setattr__(self, "bars", bars)

    def geometry(self):
        origin_x, origin_y = self.vertices[0]
        local_vertices = tuple(
            (_finite(x - origin_x, "مختصات محلی رأس x"),
             _finite(y - origin_y, "مختصات محلی رأس y"))
            for x, y in self.vertices
        )
        edges = tuple(zip(local_vertices, local_vertices[1:] + local_vertices[:1]))
        crosses = tuple(
            _finite(a[0] * b[1] - b[0] * a[1], "حاصل‌ضرب برداری ضلع")
            for a, b in edges
        )
        twice_area = _polygon_sum(crosses, "دوبرابر مساحت چندضلعی")
        gross_area = _finite(twice_area / _TWO, "مساحت ناخالص چندضلعی")
        gross_x_local = _finite(_polygon_sum([
            _finite((a[0] + b[0]) * cross, "صورت مرکز سطح x")
            for (a, b), cross in zip(edges, crosses)
        ], "صورت مرکز سطح x") / (3.0 * twice_area), "مرکز سطح محلی x")
        gross_y_local = _finite(_polygon_sum([
            _finite((a[1] + b[1]) * cross, "صورت مرکز سطح y")
            for (a, b), cross in zip(edges, crosses)
        ], "صورت مرکز سطح y") / (3.0 * twice_area), "مرکز سطح محلی y")
        gross_x = _finite(origin_x + gross_x_local, "مرکز سطح x")
        gross_y = _finite(origin_y + gross_y_local, "مرکز سطح y")
        ixx_origin = _finite(_polygon_sum([
            _finite((a[1] * a[1] + a[1] * b[1] + b[1] * b[1]) * cross,
                    "صورت ممان اینرسی x")
            for (a, b), cross in zip(edges, crosses)
        ], "ممان اینرسی چندضلعی x") / 12.0, "ممان اینرسی ناخالص x")
        iyy_origin = _finite(_polygon_sum([
            _finite((a[0] * a[0] + a[0] * b[0] + b[0] * b[0]) * cross,
                    "صورت ممان اینرسی y")
            for (a, b), cross in zip(edges, crosses)
        ], "ممان اینرسی چندضلعی y") / 12.0, "ممان اینرسی ناخالص y")
        ixy_origin = _finite(_polygon_sum([
            _finite((2.0 * a[0] * a[1] + a[0] * b[1]
                     + b[0] * a[1] + 2.0 * b[0] * b[1]) * cross,
                    "صورت ممان حاصل‌ضرب")
            for (a, b), cross in zip(edges, crosses)
        ], "ممان حاصل‌ضرب چندضلعی") / 24.0, "ممان حاصل‌ضرب ناخالص")
        gross_ixx = _finite(ixx_origin - gross_area * gross_y_local * gross_y_local,
                            "ممان مرکزی ناخالص x")
        gross_iyy = _finite(iyy_origin - gross_area * gross_x_local * gross_x_local,
                            "ممان مرکزی ناخالص y")
        gross_ixy = _finite(ixy_origin - gross_area * gross_x_local * gross_y_local,
                            "ممان حاصل‌ضرب مرکزی ناخالص")

        steel_area = _polygon_sum((bar.area for bar in self.bars), "مساحت فولاد")
        if steel_area >= gross_area:
            raise ValueError("مساحت فولاد باید از مساحت ناخالص مقطع کمتر باشد")
        if steel_area:
            steel_origin_x, steel_origin_y = self.bars[0].x, self.bars[0].y
            steel_x = _finite(
                steel_origin_x + _polygon_sum(
                    (bar.area * (bar.x - steel_origin_x) for bar in self.bars),
                    "گشتاور نسبی فولاد x",
                ) / steel_area,
                "مرکز فولاد x",
            )
            steel_y = _finite(
                steel_origin_y + _polygon_sum(
                    (bar.area * (bar.y - steel_origin_y) for bar in self.bars),
                    "گشتاور نسبی فولاد y",
                ) / steel_area,
                "مرکز فولاد y",
            )
        else:
            steel_x, steel_y = gross_x, gross_y
        concrete_area = _finite(gross_area - steel_area, "مساحت بتن")
        concrete_x = _finite(
            gross_x - _polygon_sum(
                (bar.area * (bar.x - gross_x) for bar in self.bars),
                "گشتاور نسبی فولاد x",
            ) / concrete_area,
            "مرکز سطح بتن x",
        )
        concrete_y = _finite(
            gross_y - _polygon_sum(
                (bar.area * (bar.y - gross_y) for bar in self.bars),
                "گشتاور نسبی فولاد y",
            ) / concrete_area,
            "مرکز سطح بتن y",
        )

        steel_ixx = steel_iyy = steel_ixy = 0.0
        concrete_ixx, concrete_iyy, concrete_ixy = gross_ixx, gross_iyy, gross_ixy
        for bar in self.bars:
            area = bar.area
            own_ixx, own_iyy = bar.centroidal_inertia
            dx, dy = bar.x - gross_x, bar.y - gross_y
            concrete_ixx = _finite(concrete_ixx - own_ixx - area * dy * dy,
                                   "ممان بتن حول x پس از کسر میلگرد")
            concrete_iyy = _finite(concrete_iyy - own_iyy - area * dx * dx,
                                   "ممان بتن حول y پس از کسر میلگرد")
            concrete_ixy = _finite(concrete_ixy - area * dx * dy,
                                   "ممان حاصل‌ضرب بتن پس از کسر میلگرد")
            sx, sy = bar.x - steel_x, bar.y - steel_y
            steel_ixx = _finite(steel_ixx + own_ixx + area * sy * sy, "ممان فولاد حول x")
            steel_iyy = _finite(steel_iyy + own_iyy + area * sx * sx, "ممان فولاد حول y")
            steel_ixy = _finite(steel_ixy + area * sx * sy, "ممان حاصل‌ضرب فولاد")

        cx, cy = concrete_x - gross_x, concrete_y - gross_y
        concrete_ixx = _finite(concrete_ixx - concrete_area * cy * cy,
                               "ممان مرکزی بتن حول x")
        concrete_iyy = _finite(concrete_iyy - concrete_area * cx * cx,
                               "ممان مرکزی بتن حول y")
        concrete_ixy = _finite(concrete_ixy - concrete_area * cx * cy,
                               "ممان حاصل‌ضرب مرکزی بتن")
        values = (
            concrete_area, concrete_x, concrete_y, concrete_ixx, concrete_iyy, concrete_ixy,
            steel_area, steel_x, steel_y, steel_ixx, steel_iyy, steel_ixy,
        )
        return SectionGeometry(*(
            _finite(value, "خاصیت هندسی چندضلعی") for value in values
        ))

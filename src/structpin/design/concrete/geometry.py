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

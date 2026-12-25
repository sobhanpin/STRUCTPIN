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
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
        raise ValueError(f"{name} باید عدد متناهی و مثبت بر حسب متر باشد")
    return float(value)


def _finite(value, name):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"{name} باید عدد متناهی باشد")
    return float(value)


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
        return _finite(math.pi * squared / _FOUR, "مساحت میلگرد")

    @property
    def centroidal_inertia(self):
        squared = _finite(self.diameter * self.diameter, "مربع قطر میلگرد")
        fourth_power = _finite(squared * squared, "توان چهارم قطر میلگرد")
        value = _finite(math.pi * fourth_power / _SIXTY_FOUR, "ممان اینرسی مرکزی میلگرد")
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
                minimum = radius + other.diameter / _TWO
                if dx * dx + dy * dy < minimum * minimum:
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

        ixx = self.width * self.height ** _THREE / _TWELVE
        iyy = self.height * self.width ** _THREE / _TWELVE
        ixy = 0.0
        steel_ixx = steel_iyy = steel_ixy = 0.0
        for bar in self.bars:
            area = bar.area
            own_ixx, own_iyy = bar.centroidal_inertia
            dx = bar.x - gross_x
            dy = bar.y - gross_y
            ixx -= own_ixx + area * dy * dy
            iyy -= own_iyy + area * dx * dx
            ixy -= area * dx * dy
            steel_ixx += own_ixx + area * (bar.y - steel_y) ** _TWO
            steel_iyy += own_iyy + area * (bar.x - steel_x) ** _TWO
            steel_ixy += area * (bar.x - steel_x) * (bar.y - steel_y)

        ixx -= concrete_area * (concrete_y - gross_y) ** _TWO
        iyy -= concrete_area * (concrete_x - gross_x) ** _TWO
        ixy -= concrete_area * (concrete_x - gross_x) * (concrete_y - gross_y)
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

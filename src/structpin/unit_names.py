"""نام‌های واحد نمایشی، مشتق‌شده از ثبت واحد (REGISTRY). هیچ نگاشت کمیت به واحد در این ماژول تعریف نمی‌شود."""

from structpin.units import REGISTRY

LENGTH = REGISTRY.canonical("length")
FORCE = REGISTRY.canonical("force")
STRESS = REGISTRY.canonical("stress")
MOMENT = f"{FORCE}·{LENGTH}"

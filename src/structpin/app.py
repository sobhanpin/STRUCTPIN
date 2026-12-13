"""نقطهٔ ورود رسمی برنامهٔ دسکتاپ STRUCTPIN.

این ماژول هنگام import هیچ پنجره‌ای نمی‌سازد و هیچ حلقهٔ رویدادی را اجرا نمی‌کند.
اجرای واقعی تنها از طریق تابع main() انجام می‌شود.
"""

from __future__ import annotations

import sys

__all__ = ["main"]


def main(argv=None) -> None:
    """اجرای STRUCTPIN.

    پیش‌فرض: رابط سه‌بعدی PySide6 (structpin.gui).
    --legacy-2d: رابط قدیمی دوبعدی Tkinter (structpin.ui).
    خطاهای نمایشگر یا وابستگی‌ها پنهان نمی‌شوند.
    """
    args = list(sys.argv[1:] if argv is None else argv)
    if "--selftest" in args:
        from structpin.selftest import main as _selftest_main

        sys.exit(_selftest_main(args))
    if "--legacy-2d" in args:
        from structpin.ui.main_window import main as _run_main_window

        _run_main_window()
        return
    from structpin.gui.app import run as _run_gui

    sys.exit(_run_gui([sys.argv[0]]))


if __name__ == "__main__":
    main()

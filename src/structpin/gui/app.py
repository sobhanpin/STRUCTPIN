"""اجرای برنامهٔ دسکتاپ PySide6 (نقطهٔ ورود رابط جدید). فقط هنگام اجرا Qt را وارد می‌کند."""

import sys


def run(argv=None):
    from PySide6.QtWidgets import QApplication

    from structpin.gui.main_window import MainWindow

    app = QApplication.instance() or QApplication(list(sys.argv if argv is None else argv))
    window = MainWindow()
    window.show()
    return app.exec()

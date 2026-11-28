"""تهيئة تطبيق Qt وتحميل الثيم الموحّد."""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from .config.settings import APPLICATION, ORGANIZATION, SettingsStore
from .ui.main_window import MainWindow

THEME_PATH = Path(__file__).resolve().parent / "resources" / "theme.qss"


class AwadounApplication(QApplication):
    """تطبيق عربي RTL بواجهة داكنة مشتقة من مرجع التصميم."""

    def __init__(self, argv: list[str]) -> None:
        super().__init__(argv)
        self.setApplicationName(APPLICATION)
        self.setOrganizationName(ORGANIZATION)
        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.setStyleSheet(THEME_PATH.read_text(encoding="utf-8"))
        self.window = MainWindow(SettingsStore())
        self.aboutToQuit.connect(self.window.shutdown)


def run(argv: list[str] | None = None) -> int:
    app = AwadounApplication(list(argv or sys.argv))
    app.window.show()
    return app.exec()

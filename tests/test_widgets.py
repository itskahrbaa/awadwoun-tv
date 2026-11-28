"""اختبارات مساعدات الواجهة: البحث في القوائم، RTL، والأيقونات المحلية."""

from __future__ import annotations

import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QComboBox  # noqa: E402

from awadoun_tv_viewer.ui.widgets import (  # noqa: E402
    ICON_DIR,
    find_combo_index,
    header_row,
    mono_label,
    player_icon,
)

app = QApplication.instance() or QApplication([])


class ComboLookupTests(unittest.TestCase):
    def test_tuple_user_data_is_found(self) -> None:
        combo = QComboBox()
        combo.addItem("1920 × 1080", userData=(1920, 1080))
        combo.addItem("1280 × 720", userData=(1280, 720))
        self.assertEqual(find_combo_index(combo, (1920, 1080)), 0)
        self.assertEqual(find_combo_index(combo, (1280, 720)), 1)

    def test_missing_value_returns_minus_one(self) -> None:
        combo = QComboBox()
        combo.addItem("30 FPS", userData=30.0)
        self.assertEqual(find_combo_index(combo, 60.0), -1)
        self.assertEqual(find_combo_index(combo, "30 FPS"), -1)


class RTLAndIconTests(unittest.TestCase):
    def test_mono_values_follow_rtl(self) -> None:
        label = mono_label("1920 × 1080")
        self.assertEqual(label.layoutDirection(), Qt.LayoutDirection.RightToLeft)
        self.assertTrue(label.alignment() & Qt.AlignmentFlag.AlignRight)

    def test_every_local_icon_loads(self) -> None:
        icons = sorted(ICON_DIR.glob("*.svg"))
        self.assertGreater(len(icons), 20)
        for path in icons:
            pixmap = player_icon(path.stem, 18).pixmap(18, 18)
            self.assertFalse(pixmap.isNull(), path.name)

    def test_header_rows_carry_an_icon(self) -> None:
        row, title = header_row("camera", "مصدر الفيديو")
        self.assertEqual(title.text(), "مصدر الفيديو")
        first = row.itemAt(0).widget()
        self.assertIsNotNone(first)
        self.assertFalse(first.pixmap().isNull())  # type: ignore[union-attr]


if __name__ == "__main__":
    unittest.main()

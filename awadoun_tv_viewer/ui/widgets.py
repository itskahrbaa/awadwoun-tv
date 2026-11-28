"""مساعدات صغيرة موحّدة لبناء عناصر الواجهة حسب الثيم المعتمد."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QByteArray, QSize, Qt
from PySide6.QtGui import QIcon, QImage, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QComboBox, QFrame, QHBoxLayout, QLabel

MONO_FAMILY = '"Source Code Pro", "DejaVu Sans Mono", monospace'
ICON_DIR = Path(__file__).resolve().parent.parent / "resources" / "icons"
ICON_COLOR = "#D7DEFF"
ICON_COLOR_ON_ACCENT = "#FFFFFF"


@lru_cache(maxsize=96)
def player_icon(name: str, size: int = 18, color: str = ICON_COLOR) -> QIcon:
    """تحميل أيقونة SVG محلية وتلوينها، مع إعادة فارغة إن كانت غير موجودة."""
    path = ICON_DIR / f"{name}.svg"
    try:
        svg = path.read_text(encoding="utf-8").replace("#FFFFFF", color)
        renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
        if not renderer.isValid():
            return QIcon()
        image = QImage(QSize(size, size), QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(Qt.GlobalColor.transparent)
        painter = QPainter(image)
        renderer.render(painter)
        painter.end()
        return QIcon(QPixmap.fromImage(image))
    except OSError:
        return QIcon()


def icon_label(name: str, size: int = 20, color: str = ICON_COLOR) -> QLabel:
    """تسمية تعرض أيقونة مشغّل بجانب عنوان البطاقة."""
    label = QLabel()
    label.setPixmap(player_icon(name, size, color).pixmap(QSize(size, size)))
    label.setFixedSize(size + 4, size + 4)
    label.setAlignment(Qt.AlignmentFlag.AlignCenter)
    return label


def find_combo_index(combo: QComboBox, value: object) -> int:
    """العثور على صفّ مطابق للقيمة حتى لو كانت ``tuple``.

    ``QComboBox.findData`` لا يطابق صفوف Python المخزّنة كـ userData في PySide6،
    لذلك نقارن القيم مباشرة لتفادي إظهار خيار «غير مدعوم» لقيمة مدعومة فعليًا.
    """
    direct = combo.findData(value)
    if direct >= 0:
        return direct
    for index in range(combo.count()):
        item = combo.itemData(index)
        if item == value:
            return index
        if isinstance(value, (tuple, list)) and isinstance(item, (tuple, list)):
            if tuple(item) == tuple(value):
                return index
    return -1


def mono_label(text: str = "") -> QLabel:
    """تسمية تقنية تحترم اتجاه الواجهة RTL مع بقاء الخط أحادي المسافة."""
    label = QLabel(text)
    label.setProperty("role", "mono")
    label.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
    label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    return label


def title_label(text: str, role: str = "title") -> QLabel:
    label = QLabel(text)
    label.setProperty("role", role)
    return label


def glyph_label(glyph: str, color: str = "#B3C5FF", size: int = 18) -> QLabel:
    label = QLabel(glyph)
    label.setStyleSheet(f"color: {color}; font-size: {size}px; font-weight: 600;")
    label.setFixedWidth(24)
    label.setAlignment(Qt.AlignmentFlag.AlignCenter)
    return label


def status_badge(text: str, kind: str = "idle") -> QLabel:
    label = QLabel(text)
    label.setProperty("badge", kind)
    return label


def card(role: str = "card") -> tuple[QFrame, "QVBoxLayout"]:
    """بطاقة بالحدود والخلفية والتقريب المعتمدة في التصميم."""
    from PySide6.QtWidgets import QVBoxLayout

    frame = QFrame()
    frame.setProperty("role", role)
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(16, 16, 16, 16)
    layout.setSpacing(12)
    return frame, layout


def header_row(icon_name: str, title: str) -> tuple[QHBoxLayout, QLabel]:
    row = QHBoxLayout()
    row.setSpacing(8)
    row.addWidget(icon_label(icon_name))
    label = title_label(title)
    row.addWidget(label)
    row.addStretch(1)
    return row, label

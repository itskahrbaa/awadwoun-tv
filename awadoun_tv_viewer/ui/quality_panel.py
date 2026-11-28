"""لوحة جودة العرض: إعدادات جاهزة واختيارات مترابطة مدعومة من الجهاز."""

from __future__ import annotations

from typing import Sequence

from PySide6.QtCore import Qt, QSignalBlocker, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QGridLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..core.video_capabilities import (
    QualityPreset,
    VideoMode,
    formats_of,
    fps_for,
    format_fps,
    resolutions_for,
)
from .widgets import card, find_combo_index, header_row, mono_label, player_icon, title_label

_PRESET_BUTTONS = (
    ("fullhd30", "Full HD\n30 FPS"),
    ("hd60", "HD\n60 FPS"),
    ("fullhd60", "Full HD\n60 FPS"),
    ("balanced", "Balanced\n30 FPS"),
    ("compatibility", "YUYV\nمتوافق"),
    ("custom", "⚙\nمخصص"),
)


class QualityPanel(QWidget):
    """لا تُدرج سوى القيم المدعومة، وتبقي اختيار المستخدم غير المدعوم ظاهرًا."""

    selectionChanged = Signal()
    presetSelected = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._modes: list[VideoMode] = []
        self._active_preset = "fullhd30"

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(12)
        self.card_frame, layout = card()
        header, _ = header_row("quality", "جودة العرض")
        header.addWidget(title_label("قيم مدعومة من الجهاز", "muted"))
        layout.addLayout(header)

        self.preset_grid = QGridLayout()
        self.preset_grid.setSpacing(8)
        self.preset_buttons: dict[str, QPushButton] = {}
        for index, (key, label) in enumerate(_PRESET_BUTTONS):
            button = QPushButton(label.replace("⚙\n", ""))
            if key == "custom":
                button.setIcon(player_icon("settings", 16))
            button.setProperty("variant", "preset")
            button.setToolTip("يُطبّق عند بدء التشغيل")
            button.clicked.connect(lambda _checked=False, k=key: self.apply_preset(k))
            self.preset_buttons[key] = button
            self.preset_grid.addWidget(button, index // 3, index % 3)
        layout.addLayout(self.preset_grid)

        selectors = QGridLayout()
        selectors.setSpacing(8)
        self.format_combo = QComboBox()
        self.resolution_combo = QComboBox()
        self.fps_combo = QComboBox()
        for combo in (self.format_combo, self.resolution_combo, self.fps_combo):
            combo.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
            combo.setProperty("role", "mono")
            combo.currentIndexChanged.connect(self._on_selector_changed)
        selectors.addWidget(title_label("الصيغة", "small"), 0, 0)
        selectors.addWidget(self.format_combo, 0, 1, 1, 2)
        selectors.addWidget(title_label("الدقة", "small"), 1, 0)
        selectors.addWidget(self.resolution_combo, 1, 1, 1, 2)
        selectors.addWidget(title_label("معدل الإطارات", "small"), 2, 0)
        selectors.addWidget(self.fps_combo, 2, 1, 1, 2)
        layout.addLayout(selectors)

        self.notice = QLabel("")
        self.notice.setProperty("role", "small")
        self.notice.setWordWrap(True)
        self.notice.hide()
        layout.addWidget(self.notice)

        root.addWidget(self.card_frame)
        root.addStretch(1)

    # ---------- data ----------
    def set_modes(self, modes: Sequence[VideoMode], selection: tuple[str, int, int, float]) -> None:
        """إعادة بناء القوائم من إمكانيات الجهاز فقط مع الحفاظ على الاختيار."""
        self._modes = list(modes)
        fmt, width, height, fps = selection
        with QSignalBlocker(self.format_combo):
            self.format_combo.clear()
            for value in formats_of(self._modes):
                self.format_combo.addItem(value, userData=value)
            if find_combo_index(self.format_combo, fmt) < 0 and fmt:
                self.format_combo.addItem(f"غير مدعوم: {fmt}", userData=fmt)
            self.format_combo.setCurrentIndex(max(0, find_combo_index(self.format_combo, fmt)))
        self._fill_resolutions(width, height)
        self._fill_fps(fps)

    def set_presets(self, presets: Sequence[QualityPreset]) -> None:
        """إخفاء الإعدادات غير المدعومة تمامًا، وإلغاء تنشيط المحدد إن زال."""
        supported = {preset.key for preset in presets if preset.supported}
        for key, button in self.preset_buttons.items():
            visible = key == "custom" or key in supported
            button.setVisible(visible)
            if key in supported:
                button.setProperty("variant", "preset-active" if key == self._active_preset else "preset")
                QualityPanel._repolish(button)

    def apply_preset(self, key: str) -> None:
        preset_map = {
            "fullhd30": ("MJPG", 1920, 1080, 30.0),
            "hd60": ("MJPG", 1280, 720, 60.0),
            "fullhd60": ("MJPG", 1920, 1080, 60.0),
            "balanced": ("MJPG", 1280, 720, 30.0),
        }
        if key == "custom":
            self._active_preset = "custom"
        elif key in preset_map:
            fmt, width, height, fps = preset_map[key]
            self.set_selection(fmt, width, height, fps)
            self._active_preset = key
        else:
            # Compatibility يُبنى من أول وضع YUYV مدعوم.
            yuyv = [mode for mode in self._modes if mode.pixel_format.upper() == "YUYV"]
            if not yuyv:
                return
            mode = min(yuyv, key=lambda m: m.width * m.height)
            self.set_selection(mode.pixel_format, mode.width, mode.height, min(mode.fps))
            self._active_preset = "compatibility"
        self._highlight_preset()
        self.presetSelected.emit(self._active_preset)
        self.selectionChanged.emit()

    def set_selection(self, fmt: str, width: int, height: int, fps: float) -> None:
        with QSignalBlocker(self.format_combo):
            index = find_combo_index(self.format_combo, fmt)
            if index >= 0:
                self.format_combo.setCurrentIndex(index)
        self._fill_resolutions(width, height)
        self._fill_fps(fps)

    def selection(self) -> tuple[str, int, int, float]:
        fmt = str(self.format_combo.currentData() or "MJPG")
        resolution = self.resolution_combo.currentData() or (1920, 1080)
        width, height = resolution
        fps = float(self.fps_combo.currentData() or 30.0)
        return fmt, int(width), int(height), fps

    def set_notice(self, text: str) -> None:
        self.notice.setText(text)
        self.notice.setVisible(bool(text))

    def mark_custom(self) -> None:
        if self._active_preset != "custom":
            self._active_preset = "custom"
            self._highlight_preset()

    @property
    def active_preset(self) -> str:
        return self._active_preset

    # ---------- internal ----------
    def _fill_resolutions(self, width: int, height: int) -> None:
        fmt = str(self.format_combo.currentData() or "")
        with QSignalBlocker(self.resolution_combo):
            self.resolution_combo.clear()
            for resolution in resolutions_for(self._modes, fmt):
                self.resolution_combo.addItem(
                    f"{resolution[0]} × {resolution[1]}", userData=resolution
                )
            target = (width, height)
            if find_combo_index(self.resolution_combo, target) < 0 and target != (0, 0):
                self.resolution_combo.addItem(
                    f"غير مدعوم: {width} × {height}", userData=target
                )
            self.resolution_combo.setCurrentIndex(
                max(0, find_combo_index(self.resolution_combo, target))
            )

    def _fill_fps(self, fps: float) -> None:
        fmt = str(self.format_combo.currentData() or "")
        resolution = self.resolution_combo.currentData() or (0, 0)
        with QSignalBlocker(self.fps_combo):
            self.fps_combo.clear()
            for value in fps_for(self._modes, fmt, resolution):
                self.fps_combo.addItem(format_fps(value), userData=value)
            if find_combo_index(self.fps_combo, fps) < 0:
                self.fps_combo.addItem(f"غير مدعوم: {format_fps(fps)}", userData=fps)
            self.fps_combo.setCurrentIndex(max(0, find_combo_index(self.fps_combo, fps)))

    def _on_selector_changed(self, _index: int) -> None:
        if self.format_combo.signalsBlocked() and self.resolution_combo.signalsBlocked():
            return
        self._fill_resolutions(*self.selection()[1:3])
        self._fill_fps(self.selection()[3])
        self.mark_custom()
        self.selectionChanged.emit()

    def _highlight_preset(self) -> None:
        for key, button in self.preset_buttons.items():
            if button.isVisible():
                button.setProperty(
                    "variant", "preset-active" if key == self._active_preset else "preset"
                )
                self._repolish(button)

    @staticmethod
    def _repolish(widget: QWidget) -> None:
        style = widget.style()
        style.unpolish(widget)
        style.polish(widget)
        widget.update()




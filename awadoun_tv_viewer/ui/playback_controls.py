"""أزرار التشغيل الأساسية وشريط المعلومات التقنية للبث."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QPushButton, QVBoxLayout, QWidget

from .widgets import (
    ICON_COLOR_ON_ACCENT,
    card,
    icon_label,
    mono_label,
    player_icon,
    title_label,
)


class StreamInfoStrip(QWidget):
    """ست خانات معلومات كما في شاشة المشاهدة، كلها من قيم حقيقية."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        frame, layout = card()
        grid = QGridLayout()
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(12)
        fields = (
            ("resolution", "resolution", "الدقة"),
            ("fps", "speed", "معدل الإطارات"),
            ("format", "quality", "صيغة الفيديو"),
            ("audio", "volume", "الصوت"),
            ("video_device", "camera", "مدخل الفيديو"),
            ("audio_device", "mic", "مدخل الصوت"),
        )
        self._labels: dict[str, object] = {}
        for index, (key, icon_name, caption) in enumerate(fields):
            cell = QHBoxLayout()
            cell.setSpacing(8)
            cell.addWidget(icon_label(icon_name))
            column = QVBoxLayout()
            column.setSpacing(2)
            column.addWidget(title_label(caption, "small"))
            value = mono_label("—")
            column.addWidget(value)
            cell.addLayout(column, 1)
            grid.addLayout(cell, index // 3, index % 3)
            self._labels[key] = value
        layout.addLayout(grid)
        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(frame)

    def set_info(
        self,
        *,
        resolution: str,
        fps: str,
        video_format: str,
        audio: str,
        video_device: str,
        audio_device: str,
    ) -> None:
        values = {
            "resolution": resolution,
            "fps": fps,
            "format": video_format,
            "audio": audio,
            "video_device": video_device,
            "audio_device": audio_device,
        }
        for key, value in values.items():
            label = self._labels[key]
            label.setText(value or "—")  # type: ignore[union-attr]


class PlaybackControls(QWidget):
    """أزرار البدء والإيقاف والعرض الكامل والكتم والاختبار والتشخيص."""

    startClicked = Signal()
    startFullscreenClicked = Signal()
    stopClicked = Signal()
    fullscreenClicked = Signal()
    muteClicked = Signal()
    audioTestClicked = Signal()
    diagnosticsClicked = Signal()
    refreshClicked = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QGridLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setHorizontalSpacing(8)
        layout.setVerticalSpacing(8)

        self.start_button = QPushButton("  بدء التشغيل")
        self.start_button.setIcon(player_icon("play", 18, ICON_COLOR_ON_ACCENT))
        self.start_button.setProperty("variant", "primary")
        self.start_button.clicked.connect(self.startClicked.emit)

        self.fullscreen_play_button = QPushButton("  تشغيل بملء الشاشة")
        self.fullscreen_play_button.setIcon(player_icon("play-fullscreen", 18))
        self.fullscreen_play_button.setProperty("variant", "fullscreen")
        self.fullscreen_play_button.setToolTip("عرض الفيديو وحده بكامل الشاشة داخل التطبيق")
        self.fullscreen_play_button.clicked.connect(self.startFullscreenClicked.emit)

        self.stop_button = QPushButton("  إيقاف")
        self.stop_button.setIcon(player_icon("stop", 18))
        self.stop_button.clicked.connect(self.stopClicked.emit)
        self.stop_button.setEnabled(False)

        self.fullscreen_button = QPushButton("  تكبير النافذة")
        self.fullscreen_button.setIcon(player_icon("fullscreen", 18))
        self.fullscreen_button.setToolTip("جعل نافذة التطبيق كلها ملء الشاشة")
        self.fullscreen_button.clicked.connect(self.fullscreenClicked.emit)

        self.mute_button = QPushButton("  كتم الصوت")
        self.mute_button.setIcon(player_icon("volume", 18))
        self.mute_button.clicked.connect(self.muteClicked.emit)
        self.muted = False

        self.test_audio_button = QPushButton("  اختبار الصوت")
        self.test_audio_button.setIcon(player_icon("audio-test", 18))
        self.test_audio_button.clicked.connect(self.audioTestClicked.emit)

        self.diagnostics_button = QPushButton("  التشخيص")
        self.diagnostics_button.setIcon(player_icon("diagnostics", 18))
        self.diagnostics_button.clicked.connect(self.diagnosticsClicked.emit)

        self.refresh_button = QPushButton("  تحديث الأجهزة")
        self.refresh_button.setIcon(player_icon("refresh", 18))
        self.refresh_button.clicked.connect(self.refreshClicked.emit)

        buttons = (
            self.start_button,
            self.fullscreen_play_button,
            self.stop_button,
            self.fullscreen_button,
            self.mute_button,
            self.test_audio_button,
            self.diagnostics_button,
            self.refresh_button,
        )
        for index, button in enumerate(buttons):
            button.setMinimumHeight(44)
            layout.addWidget(button, index // 4, index % 4)
        for column in range(4):
            layout.setColumnStretch(column, 1)

    def set_running(self, running: bool) -> None:
        """حالة الأزرار أثناء التشغيل/البدء."""
        self.start_button.setEnabled(not running)
        self.fullscreen_play_button.setEnabled(not running)
        self.stop_button.setEnabled(running)

    def set_muted(self, muted: bool) -> None:
        """ضبط نص وأيقونة زر الكتم من حالة صريحة بدل تبديل ضمني."""
        self.muted = muted
        self.mute_button.setText("  تشغيل الصوت" if muted else "  كتم الصوت")
        self.mute_button.setIcon(
            player_icon("volume-muted" if muted else "volume", 18)
        )

    def toggle_mute_label(self) -> bool:
        self.set_muted(not self.muted)
        return self.muted

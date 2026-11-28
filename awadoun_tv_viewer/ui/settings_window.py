"""شاشة الإعدادات الثلاثية من مرجع التصميم، موصولة بـ QSettings."""

from __future__ import annotations

from typing import Sequence

from PySide6.QtCore import Qt, QSignalBlocker, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QGridLayout,
    QHBoxLayout,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..config.settings import AppSettings
from ..core.audio_capabilities import AudioCapabilities
from ..core.device_scanner import AudioDevice, VideoDevice
from ..core.video_capabilities import (
    VideoMode,
    formats_of,
    fps_for,
    format_fps,
    resolutions_for,
)
from .widgets import (
    ICON_COLOR_ON_ACCENT,
    card,
    find_combo_index,
    header_row,
    player_icon,
    title_label,
)


class SettingsPage(QWidget):
    """الأجهزة الافتراضية، تفضيلات البث، وزمن الاستجابة."""

    saved = Signal(object)
    defaultsRequested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 24, 24, 24)
        root.setSpacing(16)

        heading = QHBoxLayout()
        heading.addWidget(title_label("إعدادات الالتقاط والتشغيل", "headline"))
        self.toast = title_label("", "small")
        self.toast.setStyleSheet("color: #22C55E;")
        heading.addStretch(1)
        heading.addWidget(self.toast)
        root.addLayout(heading)
        root.addWidget(
            title_label(
                "ضبط أجهزة الإدخال الافتراضية وتفضيلات البث لبطاقات التقاط HDMI على لينكس.",
                "body",
            )
        )

        # 1) الأجهزة الافتراضية
        devices_frame, devices_layout = card()
        devices_header, _ = header_row("monitor", "الأجهزة الافتراضية")
        devices_layout.addLayout(devices_header)
        device_grid = QGridLayout()
        device_grid.setSpacing(16)
        self.video_combo = QComboBox()
        self.audio_combo = QComboBox()
        self._prepare_combo(self.video_combo)
        self._prepare_combo(self.audio_combo)
        device_grid.addWidget(title_label("جهاز الفيديو الافتراضي", "small"), 0, 0)
        device_grid.addWidget(self.video_combo, 1, 0)
        device_grid.addWidget(title_label("جهاز الصوت الافتراضي", "small"), 0, 1)
        device_grid.addWidget(self.audio_combo, 1, 1)
        devices_layout.addLayout(device_grid)
        root.addWidget(devices_frame)

        # 2) تفضيلات الفيديو والصوت
        prefs_frame, prefs_layout = card()
        prefs_header, _ = header_row("quality", "تفضيلات الفيديو والصوت")
        prefs_layout.addLayout(prefs_header)
        prefs_layout.addWidget(
            title_label("تُطبّق التفضيلات فقط عند دعمها من بطاقة الالتقاط المتصلة.", "small")
        )
        prefs_grid = QGridLayout()
        prefs_grid.setSpacing(16)
        self.format_combo = QComboBox()
        self.resolution_combo = QComboBox()
        self.fps_combo = QComboBox()
        self.audio_combo_pref = QComboBox()
        for combo in (self.format_combo, self.resolution_combo, self.fps_combo, self.audio_combo_pref):
            self._prepare_combo(combo)
        self.resolution_combo.currentIndexChanged.connect(self._on_resolution_changed)
        self.format_combo.currentIndexChanged.connect(self._on_format_changed)
        labels = (
            ("صيغة الفيديو المفضلة", self.format_combo),
            ("الدقة المفضلة", self.resolution_combo),
            ("معدل الإطارات المفضل", self.fps_combo),
            ("تردد وقنوات الصوت", self.audio_combo_pref),
        )
        for index, (label_text, combo) in enumerate(labels):
            prefs_grid.addWidget(title_label(label_text, "small"), 0, index)
            prefs_grid.addWidget(combo, 1, index)
        prefs_layout.addLayout(prefs_grid)
        root.addWidget(prefs_frame)

        # 3) زمن الاستجابة والتخزين المؤقت
        latency_frame, latency_layout = card()
        latency_header, _ = header_row("speed", "زمن الاستجابة المنخفض والتخزين المؤقت")
        latency_layout.addLayout(latency_header)
        self.low_latency_check = QCheckBox("وضع زمن الاستجابة المنخفض (Low-Latency)")
        self.framedrop_check = QCheckBox("إسقاط الإطارات المتأخرة تلقائياً")
        latency_layout.addWidget(self.low_latency_check)
        latency_layout.addWidget(self.framedrop_check)
        buffer_row = QHBoxLayout()
        buffer_row.addWidget(title_label("حجم المخزن المؤقت", "small"))
        self.buffer_combo = QComboBox()
        self.buffer_combo.addItem("منخفض جداً — بدون تخزين مؤقت", userData="minimal")
        self.buffer_combo.addItem("متوازن (16 ms)", userData="balanced")
        self.buffer_combo.addItem("مستقر (32 ms)", userData="stable")
        buffer_row.addWidget(self.buffer_combo, 1)
        latency_layout.addLayout(buffer_row)
        root.addWidget(latency_frame)

        actions = QHBoxLayout()
        restore = QPushButton("  استعادة الافتراضي")
        restore.setIcon(player_icon("restore", 16))
        restore.clicked.connect(self.defaultsRequested.emit)
        restore.clicked.connect(self.show_defaults)
        save = QPushButton("  حفظ الإعدادات")
        save.setIcon(player_icon("save", 16, ICON_COLOR_ON_ACCENT))
        save.setProperty("variant", "primary")
        save.clicked.connect(self._emit_save)
        actions.addStretch(1)
        actions.addWidget(restore)
        actions.addWidget(save)
        root.addLayout(actions)
        root.addStretch(1)

    # ---------- populate ----------
    def set_video_devices(self, devices: Sequence[VideoDevice], selected: str) -> None:
        self._fill_devices(self.video_combo, [(d.path, d.display_name) for d in devices], selected)

    def set_audio_devices(self, devices: Sequence[AudioDevice], selected: str) -> None:
        self._fill_devices(self.audio_combo, [(d.id, d.display_name) for d in devices], selected)

    def set_quality_options(
        self,
        modes: Sequence[VideoMode],
        capabilities: AudioCapabilities | None,
        selection: tuple[str, int, int, float],
    ) -> None:
        self._modes = list(modes)
        fmt, width, height, fps = selection
        with QSignalBlocker(self.format_combo):
            self.format_combo.clear()
            for value in formats_of(modes):
                self.format_combo.addItem(value, userData=value)
            if fmt and find_combo_index(self.format_combo, fmt) < 0:
                self.format_combo.addItem(f"غير مدعوم: {fmt}", userData=fmt)
            self.format_combo.setCurrentIndex(max(0, find_combo_index(self.format_combo, fmt)))
        self._fill_resolutions(width, height)
        self._fill_fps(fps)

        rates = capabilities.sample_rates if capabilities else (48000, 44100)
        channels = capabilities.channels if capabilities else (2, 1)
        with QSignalBlocker(self.audio_combo_pref):
            self.audio_combo_pref.clear()
            for rate in rates:
                for channel in channels:
                    label = f"{rate // 1000} kHz · {self._channel_name(channel)}"
                    self.audio_combo_pref.addItem(label, userData=(rate, channel))

    def set_values(self, settings: AppSettings) -> None:
        """ملء الحقول من الإعدادات المحفوظة (بعد التحقق من توفرها)."""
        self._select(self.video_combo, settings.video_device)
        self._select(self.audio_combo, settings.audio_device)
        self._select(self.format_combo, settings.pixel_format)
        self._select(self.resolution_combo, (settings.width, settings.height))
        self._select(self.fps_combo, settings.fps)
        self._select(self.audio_combo_pref, (settings.sample_rate, settings.channels))
        self._select(self.buffer_combo, settings.buffer_mode)
        self.low_latency_check.setChecked(settings.low_latency)
        self.framedrop_check.setChecked(settings.framedrop)

    def values(self) -> AppSettings:
        resolution = self.resolution_combo.currentData() or (1920, 1080)
        audio = self.audio_combo_pref.currentData() or (48000, 2)
        return AppSettings(
            video_device=str(self.video_combo.currentData() or ""),
            audio_device=str(self.audio_combo.currentData() or ""),
            pixel_format=str(self.format_combo.currentData() or "MJPG"),
            width=int(resolution[0]),
            height=int(resolution[1]),
            fps=float(self.fps_combo.currentData() or 30.0),
            sample_rate=int(audio[0]),
            channels=int(audio[1]),
            audio_enabled=True,
            low_latency=self.low_latency_check.isChecked(),
            framedrop=self.framedrop_check.isChecked(),
            buffer_mode=str(self.buffer_combo.currentData() or "minimal"),
        )

    def show_saved(self) -> None:
        self.toast.setText("تم حفظ الإعدادات بنجاح")

    def show_defaults(self) -> None:
        self.toast.setText("تمت استعادة القيم الافتراضية — اضغط حفظ لتثبيتها")

    # ---------- internal ----------
    @staticmethod
    def _prepare_combo(combo: QComboBox) -> None:
        combo.setProperty("role", "mono")
        combo.setLayoutDirection(Qt.LayoutDirection.RightToLeft)

    @staticmethod
    def _fill_devices(combo: QComboBox, items: list[tuple[str, str]], selected: str) -> None:
        with QSignalBlocker(combo):
            combo.clear()
            for value, label in items:
                combo.addItem(f"{label} — {value}", userData=value)
            if selected and find_combo_index(combo, selected) < 0:
                combo.addItem(f"غير متوفر: {selected}", userData=selected)
            SettingsPage._select(combo, selected)

    @staticmethod
    def _select(combo: QComboBox, value: object) -> None:
        index = find_combo_index(combo, value)
        if index >= 0:
            combo.setCurrentIndex(index)

    def _fill_resolutions(self, width: int, height: int) -> None:
        fmt = str(self.format_combo.currentData() or "")
        with QSignalBlocker(self.resolution_combo):
            self.resolution_combo.clear()
            for resolution in resolutions_for(self._modes_cache, fmt):
                self.resolution_combo.addItem(
                    f"{resolution[0]} × {resolution[1]}", userData=resolution
                )
            target = (width, height)
            if find_combo_index(self.resolution_combo, target) < 0:
                self.resolution_combo.addItem(f"غير مدعوم: {width} × {height}", userData=target)
            self._select(self.resolution_combo, target)

    def _fill_fps(self, fps: float) -> None:
        fmt = str(self.format_combo.currentData() or "")
        resolution = self.resolution_combo.currentData() or (0, 0)
        with QSignalBlocker(self.fps_combo):
            self.fps_combo.clear()
            for value in fps_for(self._modes_cache, fmt, resolution):
                self.fps_combo.addItem(format_fps(value), userData=value)
            if find_combo_index(self.fps_combo, fps) < 0:
                self.fps_combo.addItem(f"غير مدعوم: {format_fps(fps)}", userData=fps)
            self._select(self.fps_combo, fps)

    @property
    def _modes_cache(self) -> list[VideoMode]:
        return getattr(self, "_modes", [])

    def _on_format_changed(self) -> None:
        resolution = self.resolution_combo.currentData() or (1920, 1080)
        self._fill_resolutions(resolution[0], resolution[1])
        self._fill_fps(float(self.fps_combo.currentData() or 30.0))

    def _on_resolution_changed(self) -> None:
        self._fill_fps(float(self.fps_combo.currentData() or 30.0))

    def _emit_save(self) -> None:
        values = self.values()
        self.saved.emit(values)
        self.show_saved()

    @staticmethod
    def _channel_name(channels: int) -> str:
        return {1: "Mono", 2: "Stereo"}.get(channels, f"{channels} ch")

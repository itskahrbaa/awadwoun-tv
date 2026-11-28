"""بطاقتا مصدر الفيديو ومصدر الصوت من شاشة المشاهدة الرئيسية."""

from __future__ import annotations

from PySide6.QtCore import Qt, QSignalBlocker, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..core.device_scanner import AudioDevice, VideoDevice
from .widgets import (
    card,
    find_combo_index,
    header_row,
    mono_label,
    player_icon,
    status_badge,
    title_label,
)


class DevicePanel(QWidget):
    """عرض الأجهزة المكتشفة واختيار المستخدم، دون أرقام ثابتة."""

    videoChanged = Signal(str)
    audioChanged = Signal(str)
    audioEnabledChanged = Signal(bool)
    refreshRequested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(12)

        self.video_card, video_layout = card()
        video_header, _ = header_row("camera", "مصدر الفيديو")
        self.video_status = status_badge("لم يُفحص", "idle")
        video_header.addWidget(self.video_status)
        video_layout.addLayout(video_header)

        video_row = QHBoxLayout()
        video_row.setSpacing(8)
        self.video_combo = QComboBox()
        self.video_combo.setProperty("role", "mono")
        self.video_combo.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.video_combo.currentIndexChanged.connect(self._on_video_changed)
        video_row.addWidget(self.video_combo, 1)
        video_refresh = QPushButton("  تحديث")
        video_refresh.setIcon(player_icon("refresh", 16))
        video_refresh.clicked.connect(self.refreshRequested.emit)
        video_row.addWidget(video_refresh)
        video_layout.addLayout(video_row)

        video_path_row = QHBoxLayout()
        video_path_row.addWidget(title_label("مسار الجهاز", "small"))
        video_path_row.addStretch(1)
        self.video_path = mono_label("—")
        video_path_row.addWidget(self.video_path)
        video_layout.addLayout(video_path_row)
        root.addWidget(self.video_card)

        self.audio_card, audio_layout = card()
        audio_header, _ = header_row("mic", "مصدر الصوت")
        audio_header.addWidget(title_label("تفعيل الصوت", "small"))
        self.audio_switch = QPushButton("●")
        self.audio_switch.setCheckable(True)
        self.audio_switch.setChecked(True)
        self.audio_switch.setFixedSize(44, 24)
        self.audio_switch.setToolTip("تفعيل التقاط الصوت مع الفيديو")
        self.audio_switch.toggled.connect(self._on_switch_toggled)
        audio_header.addWidget(self.audio_switch)
        self.audio_status = status_badge("لم يُفحص", "idle")
        audio_header.addWidget(self.audio_status)
        audio_layout.addLayout(audio_header)

        audio_row = QHBoxLayout()
        audio_row.setSpacing(8)
        self.audio_combo = QComboBox()
        self.audio_combo.setProperty("role", "mono")
        self.audio_combo.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.audio_combo.currentIndexChanged.connect(self._on_audio_changed)
        audio_row.addWidget(self.audio_combo, 1)
        audio_refresh = QPushButton("  تحديث")
        audio_refresh.setIcon(player_icon("refresh", 16))
        audio_refresh.clicked.connect(self.refreshRequested.emit)
        audio_row.addWidget(audio_refresh)
        audio_layout.addLayout(audio_row)

        audio_path_row = QHBoxLayout()
        audio_path_row.addWidget(title_label("معرّف ALSA", "small"))
        audio_path_row.addStretch(1)
        self.audio_path = mono_label("—")
        audio_path_row.addWidget(self.audio_path)
        audio_layout.addLayout(audio_path_row)
        root.addWidget(self.audio_card)
        root.addStretch(1)
        self._update_switch_style()

    # ---------- populate ----------
    def set_video_devices(
        self, devices: list[VideoDevice], selected_path: str
    ) -> None:
        """عرض أجهزة الالتقاط فقط، وإظهار الجهاز المحفوظ إن اختفى دون استبداله."""
        with QSignalBlocker(self.video_combo):
            self.video_combo.clear()
            for device in devices:
                label = f"{device.display_name} — {device.path}"
                if not device.is_capture:
                    label = f"⚠ {label} (يتعذر فتحه)"
                self.video_combo.addItem(label, userData=device.path)
                if device.note:
                    self.video_combo.setItemData(
                        self.video_combo.count() - 1,
                        device.note,
                        int(Qt.ItemDataRole.ToolTipRole),
                    )
            if selected_path and find_combo_index(self.video_combo, selected_path) < 0:
                self.video_combo.addItem(
                    f"غير متوفر: {selected_path}", userData=selected_path
                )
                self.video_combo.setCurrentIndex(self.video_combo.count() - 1)
                self.video_status.setText("الجهاز المحفوظ غير متوفر")
                self.video_status.setProperty("badge", "warn")
            elif selected_path:
                self.video_combo.setCurrentIndex(
                    find_combo_index(self.video_combo, selected_path)
                )
            self.video_path.setText(self.video_combo.currentData() or "—")
        self._repolish(self.video_status)

    def set_audio_devices(
        self, devices: list[AudioDevice], selected_id: str
    ) -> None:
        with QSignalBlocker(self.audio_combo):
            self.audio_combo.clear()
            for device in devices:
                self.audio_combo.addItem(
                    f"{device.display_name} — {device.id}", userData=device.id
                )
            if selected_id and find_combo_index(self.audio_combo, selected_id) < 0:
                self.audio_combo.addItem(
                    f"غير متوفر: {selected_id}", userData=selected_id
                )
                self.audio_combo.setCurrentIndex(self.audio_combo.count() - 1)
                self.audio_status.setText("المدخل المحفوظ غير متوفر")
                self.audio_status.setProperty("badge", "warn")
            elif selected_id:
                self.audio_combo.setCurrentIndex(
                    find_combo_index(self.audio_combo, selected_id)
                )
            self.audio_path.setText(self.audio_combo.currentData() or "—")
        self._repolish(self.audio_status)

    # ---------- state ----------
    def set_video_status(self, text: str, kind: str = "idle") -> None:
        self.video_status.setText(text)
        self.video_status.setProperty("badge", kind)
        self._repolish(self.video_status)

    def set_audio_status(self, text: str, kind: str = "idle") -> None:
        self.audio_status.setText(text)
        self.audio_status.setProperty("badge", kind)
        self._repolish(self.audio_status)

    def set_audio_enabled(self, enabled: bool) -> None:
        with QSignalBlocker(self.audio_switch):
            self.audio_switch.setChecked(enabled)
        self._update_switch_style()

    @property
    def video_device(self) -> str:
        return str(self.video_combo.currentData() or "")

    @property
    def audio_device(self) -> str:
        return str(self.audio_combo.currentData() or "")

    @property
    def audio_enabled(self) -> bool:
        return self.audio_switch.isChecked()

    # ---------- internal ----------
    def _on_video_changed(self, _index: int) -> None:
        self.video_path.setText(self.video_device or "—")
        self.videoChanged.emit(self.video_device)

    def _on_audio_changed(self, _index: int) -> None:
        self.audio_path.setText(self.audio_device or "—")
        self.audioChanged.emit(self.audio_device)

    def _on_switch_toggled(self, checked: bool) -> None:
        self._update_switch_style()
        self.audioEnabledChanged.emit(checked)

    def _update_switch_style(self) -> None:
        self.audio_switch.setProperty("switch", "true" if self.audio_switch.isChecked() else "false")
        self._repolish(self.audio_switch)

    @staticmethod
    def _repolish(widget: QWidget) -> None:
        style = widget.style()
        style.unpolish(widget)
        style.polish(widget)
        widget.update()

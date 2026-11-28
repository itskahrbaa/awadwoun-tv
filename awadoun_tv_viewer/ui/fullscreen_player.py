"""عرض الفيديو وحده بكامل الشاشة داخل التطبيق، بنافذة Qt داخلية."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal, Slot
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QStackedLayout,
    QVBoxLayout,
    QWidget,
)

from .video_surface import VideoSurface
from .widgets import ICON_COLOR_ON_ACCENT, player_icon, title_label


class FullscreenPlayer(QWidget):
    """عرض كامل الشاشة يعرض نفس إطارات البث دون أي نافذة FFplay خارجية."""

    backRequested = Signal()
    stopRequested = Signal()
    muteRequested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Awadoun TV Viewer — ملء الشاشة")
        self.setWindowFlags(
            Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint
        )
        self.setStyleSheet("background: #000000;")

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self.video_surface = VideoSurface(self)
        self.video_surface.setMinimumSize(1, 1)
        self.video_surface.setStyleSheet("background: #000000;")

        self.waiting = title_label(
            "في انتظار إطارات الفيديو الفعلية...", "muted"
        )
        self.waiting.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.stack = QStackedLayout()
        self.stack.addWidget(self.waiting)
        self.stack.addWidget(self.video_surface)
        self.stack.setCurrentWidget(self.waiting)
        root.addLayout(self.stack, 1)

        bar = QWidget(self)
        bar.setStyleSheet(
            "background: rgba(12, 15, 24, 220);"
            "border-top: 1px solid #424655;"
        )
        bar_layout = QHBoxLayout(bar)
        bar_layout.setContentsMargins(16, 8, 16, 8)
        bar_layout.setSpacing(10)

        self.back_button = QPushButton("  رجوع")
        self.back_button.setIcon(
            player_icon("fullscreen-exit", 20, ICON_COLOR_ON_ACCENT)
        )
        self.back_button.clicked.connect(self.backRequested.emit)
        self.back_button.setToolTip("الرجوع للنافذة مع استمرار البث (Esc)")

        self.stop_button = QPushButton("  إيقاف البث")
        self.stop_button.setIcon(player_icon("stop", 20, ICON_COLOR_ON_ACCENT))
        self.stop_button.clicked.connect(self.stopRequested.emit)

        self.mute_button = QPushButton("  كتم الصوت")
        self.mute_button.setIcon(player_icon("volume", 20, ICON_COLOR_ON_ACCENT))
        self.mute_button.clicked.connect(self.muteRequested.emit)

        hint = title_label("Esc للرجوع", "muted")
        bar_layout.addWidget(self.back_button)
        bar_layout.addWidget(self.stop_button)
        bar_layout.addWidget(self.mute_button)
        bar_layout.addStretch(1)
        bar_layout.addWidget(hint)
        root.addWidget(bar)

    @Slot()
    def showPlayer(self) -> None:  # noqa: N802 - Qt naming
        self.stack.setCurrentWidget(
            self.video_surface if self.video_surface.has_frame else self.waiting
        )
        self.showFullScreen()
        self.raise_()
        self.activateWindow()

    @Slot()
    def hidePlayer(self) -> None:  # noqa: N802 - Qt naming
        self.hide()
        self.stack.setCurrentWidget(self.waiting)
        self.video_surface.clearFrame()

    @Slot()
    def mark_frame(self) -> None:
        """إظهار مساحة الفيديو فور وصول أول إطار أثناء العرض الكامل."""
        if self.isVisible() and self.stack.currentWidget() is not self.video_surface:
            self.stack.setCurrentWidget(self.video_surface)

    def set_muted(self, muted: bool) -> None:
        self.mute_button.setText("  تشغيل الصوت" if muted else "  كتم الصوت")
        self.mute_button.setIcon(
            player_icon("volume-muted" if muted else "volume", 20, ICON_COLOR_ON_ACCENT)
        )

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802 - Qt API
        if event.key() == Qt.Key.Key_Escape:
            self.backRequested.emit()
            event.accept()
            return
        super().keyPressEvent(event)

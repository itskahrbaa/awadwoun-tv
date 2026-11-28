"""مساحة عرض الفيديو داخل نافذة التطبيق (لا نافذة FFplay خارجية)."""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt, Slot
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import QLabel, QWidget


class VideoSurface(QLabel):
    """يعرض إطارات QImage القادمة من عامل الالتقاط بمقياس يناسب المساحة."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("videoSurface")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setScaledContents(False)
        self.setMinimumSize(QSize(640, 360))
        self.setStyleSheet("background: #05070D; border-radius: 8px;")
        self._pixmap = QPixmap()
        self._has_frame = False

    @Slot(QImage)
    def setFrame(self, image: QImage) -> None:  # noqa: N802 - Qt slot naming
        if image.isNull():
            return
        self._pixmap = QPixmap.fromImage(image)
        self._has_frame = True
        self._scale_pixmap()

    @Slot()
    def clearFrame(self) -> None:  # noqa: N802 - Qt slot naming
        self._pixmap = QPixmap()
        self.clear()
        self._has_frame = False

    @property
    def has_frame(self) -> bool:
        return self._has_frame

    def resizeEvent(self, event: object) -> None:  # noqa: N802 - Qt API
        super().resizeEvent(event)  # type: ignore[arg-type]
        self._scale_pixmap()

    def _scale_pixmap(self) -> None:
        if self._pixmap.isNull() or self.width() < 2 or self.height() < 2:
            return
        scaled = self._pixmap.scaled(
            self.size(),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        self.setPixmap(scaled)

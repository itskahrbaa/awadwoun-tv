"""تخزين واستعادة إعدادات المستخدم عبر QSettings."""

from __future__ import annotations

from dataclasses import dataclass, replace

from PySide6.QtCore import QSettings

ORGANIZATION = "Awadoun"
APPLICATION = "Awadoun TV Viewer"


@dataclass(frozen=True)
class AppSettings:
    """القيم التي يحتفظ بها التطبيق بين التشغيلات."""

    video_device: str = ""
    audio_device: str = ""
    pixel_format: str = "MJPG"
    width: int = 1920
    height: int = 1080
    fps: float = 30.0
    sample_rate: int = 48000
    channels: int = 2
    audio_enabled: bool = True
    low_latency: bool = True
    framedrop: bool = True
    buffer_mode: str = "minimal"
    fullscreen: bool = False
    volume: int = 85
    preset: str = "fullhd30"


class SettingsStore:
    """غلاف رقيق حول QSettings مع قيم افتراضية صريحة."""

    def __init__(self, settings: QSettings | None = None) -> None:
        self._q = settings or QSettings(ORGANIZATION, APPLICATION)

    def load(self) -> AppSettings:
        q = self._q
        return AppSettings(
            video_device=str(q.value("video_device", "")),
            audio_device=str(q.value("audio_device", "")),
            pixel_format=str(q.value("pixel_format", "MJPG")),
            width=int(q.value("width", 1920)),
            height=int(q.value("height", 1080)),
            fps=float(q.value("fps", 30.0)),
            sample_rate=int(q.value("sample_rate", 48000)),
            channels=int(q.value("channels", 2)),
            audio_enabled=bool(q.value("audio_enabled", True, type=bool)),
            low_latency=bool(q.value("low_latency", True, type=bool)),
            framedrop=bool(q.value("framedrop", True, type=bool)),
            buffer_mode=str(q.value("buffer_mode", "minimal")),
            fullscreen=bool(q.value("fullscreen", False, type=bool)),
            volume=int(q.value("volume", 85)),
            preset=str(q.value("preset", "fullhd30")),
        )

    def save(self, settings: AppSettings) -> None:
        q = self._q
        for key, value in settings.__dict__.items():
            q.setValue(key, value)
        q.sync()

    def update(self, **changes: object) -> AppSettings:
        """تحديد حقول ثم حفظها، مع إرجاع النسخة الجديدة."""
        updated = replace(self.load(), **changes)  # type: ignore[arg-type]
        self.save(updated)
        return updated

"""مهايئات Qt للوحدات الحظرية: الفحص والتشخيص يعملان خارج مسار الواجهة."""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from typing import Sequence

from PySide6.QtCore import QObject, Signal, Slot

from ..core.audio_capabilities import AudioCapabilities, read_audio_capabilities
from ..core.device_scanner import (
    AudioDevice,
    VideoDevice,
    scan_audio_inputs,
    scan_video_devices,
)
from ..core.diagnostics import ToolStatus, check_tools
from ..core.video_capabilities import VideoMode, read_video_modes


@dataclass
class ScanResult:
    """نتيجة فحص شامل تُرسل إلى الواجهة دفعة واحدة."""

    video_devices: list[VideoDevice] = field(default_factory=list)
    audio_devices: list[AudioDevice] = field(default_factory=list)
    modes: list[VideoMode] = field(default_factory=list)
    audio_capabilities: AudioCapabilities | None = None
    tools: list[ToolStatus] = field(default_factory=list)
    selected_video: str = ""
    selected_audio: str = ""
    notes: list[str] = field(default_factory=list)


class ScanWorker(QObject):
    """Execute device scanning and capability reads in a QThread."""

    finished = Signal(object)
    failed = Signal(str)
    operation_finished = Signal()

    def __init__(self, selected_video: str = "", selected_audio: str = "") -> None:
        super().__init__()
        self._selected_video = selected_video
        self._selected_audio = selected_audio
        self._stop_event = threading.Event()

    @Slot()
    def stop(self) -> None:
        """طلب إيقاف تعاوني عند إغلاق التطبيق."""
        self._stop_event.set()

    @Slot()
    def run(self) -> None:
        try:
            if self._stop_event.is_set():
                return
            video_devices = scan_video_devices()
            audio_devices = scan_audio_inputs()
            video_paths = {device.path for device in video_devices}
            audio_ids = {device.id for device in audio_devices}
            audio_ids.update(device.fallback_id for device in audio_devices)
            # عند التشغيل الأول لا يوجد جهاز محفوظ؛ نقرأ إمكانيات أول عقدة صالحة
            # للعرض فقط، دون اختيارها صراحةً للمستخدم.
            probe_video = self._selected_video or next(
                (device.path for device in video_devices if device.is_capture), ""
            )
            probe_audio = self._selected_audio or next(iter(audio_ids), "")
            modes = read_video_modes(probe_video) if probe_video in video_paths else []
            capabilities = (
                read_audio_capabilities(probe_audio) if probe_audio in audio_ids else None
            )
            notes: list[str] = []
            if self._selected_video and self._selected_video not in video_paths:
                notes.append(f"الجهاز المحفوظ {self._selected_video} غير متوفر الآن.")
            if self._selected_audio and self._selected_audio not in audio_ids:
                notes.append(f"مدخل الصوت المحفوظ {self._selected_audio} غير متوفر الآن.")
            self.finished.emit(
                ScanResult(
                    video_devices=video_devices,
                    audio_devices=audio_devices,
                    modes=modes,
                    audio_capabilities=capabilities,
                    tools=check_tools(),
                    selected_video=self._selected_video,
                    selected_audio=self._selected_audio,
                    notes=notes,
                )
            )
        except Exception as exc:  # الواجهة يجب أن تبقى حية عند أي فشل في الفحص
            self.failed.emit(str(exc))
        finally:
            self.operation_finished.emit()


def run_scan_in_thread(
    parent: QObject,
    selected_video: str,
    selected_audio: str,
    on_finished: object,
    on_failed: object,
) -> tuple[QObject, object]:
    """إنشاء خيط فحص لمرة واحدة وربط إشاراته؛ يُعيد (worker, thread)."""
    from PySide6.QtCore import QThread

    worker = ScanWorker(selected_video, selected_audio)
    thread = QThread(parent)
    worker.moveToThread(thread)
    thread.started.connect(worker.run)
    worker.finished.connect(on_finished)  # type: ignore[arg-type]
    worker.failed.connect(on_failed)  # type: ignore[arg-type]
    worker.operation_finished.connect(thread.quit)
    worker.operation_finished.connect(worker.deleteLater)
    thread.finished.connect(thread.deleteLater)
    thread.start()
    return worker, thread


def collect_errors(recent: Sequence[str]) -> list[str]:
    """نسخة قابلة للعرض من رسائل الخطأ الأخيرة."""
    return [line for line in recent if line.strip()]

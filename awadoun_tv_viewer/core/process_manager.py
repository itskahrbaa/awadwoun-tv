"""إدارة الالتقاط والعرض والصوت داخل التطبيق دون نوافذ خارجية.

مسار الفيديو: FFmpeg يقرأ MJPEG من V4L2 ويكتب إطارات JPEG متتالية على stdout،
فيفكّها Qt ويعرضها داخل مساحة المشاهدة.
مسار الصوت: FFmpeg يقرأ ALSA ويكتب PCM خامًا، فيشغّله QAudioSink مباشرة،
مما يسمح بتغيير المستوى والكتم أثناء البث دون إعادة تشغيل أي عملية.
"""

from __future__ import annotations

import os
import select
import subprocess
import threading
import time
from collections import deque
from typing import Sequence

from PySide6.QtCore import QObject, QThread, Signal, Slot
from PySide6.QtGui import QImage
from PySide6.QtMultimedia import QAudioFormat, QAudioSink

from .ffmpeg_builder import (
    StreamSettings,
    build_audio_capture_command,
    build_audio_test_command,
    build_video_capture_command,
)

_SOI = b"\xff\xd8"
_EOI = b"\xff\xd9"
State = str  # "stopped" | "starting" | "running" | "error"


def friendly_error(text: str) -> str:
    """تحويل رسائل FFmpeg/ALSA التقنية إلى رسالة عربية مفهومة."""
    lower = text.lower()
    if "device or resource busy" in lower or "device busy" in lower:
        return "مدخل الصوت مشغول من تطبيق آخر. أغلق التطبيق الآخر أو اختر مدخلًا آخر."
    if "permission denied" in lower:
        return "رفض الوصول للجهاز؛ تحقق من صلاحيات المستخدم أو عضوية مجموعة video."
    if "no such file or directory" in lower:
        return "أحد الأجهزة المختارة غير موجود الآن؛ حدّث قائمة الأجهزة."
    if "invalid argument" in lower and "alsa" in lower:
        return "معرّف مدخل الصوت غير صالح لهذا الجهاز."
    if "could not open video device" in lower or "cannot open device" in lower:
        return "تعذّر فتح جهاز الفيديو؛ قد يكون مقطوعًا أو يستخدمه تطبيق آخر."
    if "mjpeg" in lower and ("unsupported" in lower or "invalid" in lower):
        return "الصيغة المختارة غير مدعومة من المصدر؛ جرّب إعدادًا مدعومًا من القائمة."
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    detail = lines[-1][:180] if lines else "لا توجد تفاصيل إضافية."
    return f"تعذّر التشغيل: {detail}"


def extract_jpeg_frames(buffer: bytearray) -> list[bytes]:
    """استخراج إطارات JPEG كاملة من تدفق image2pipe مع تحمّل البيانات الناقصة.

    إذا ظهر ``SOI`` جديد قبل نهاية الإطار الحالي نعتبر القسم السابق بيانات تالفة
    ونبدأ من البداية الجديدة؛ هذا يمنع تحذير «two SOI markers» في Qt.
    """
    frames: list[bytes] = []
    while True:
        start = buffer.find(_SOI)
        if start < 0:
            if len(buffer) > 65536:
                del buffer[:-1]  # الإبقاء على بايت واحد احتمالًا لبداية MARKER
            break
        if start:
            del buffer[:start]
        end = buffer.find(_EOI, 2)
        next_start = buffer.find(_SOI, 2)
        if next_start >= 0 and (end < 0 or next_start < end):
            del buffer[:next_start]
            continue
        if end < 0:
            if len(buffer) > 8 * 1024 * 1024:
                last = buffer.rfind(_SOI, 2)
                del buffer[: last if last > 0 else len(buffer) - 1]
            break
        end += 2
        frames.append(bytes(buffer[:end]))
        del buffer[:end]
    return frames


class PlaybackWorker(QObject):
    """Runs capture processes, decodes frames, and feeds Qt audio output."""

    log_line = Signal(str)
    frames_received = Signal(int)
    frame_ready = Signal(QImage)
    player_pid = Signal(int)
    failed = Signal(str)
    operation_finished = Signal()

    def __init__(
        self,
        settings: StreamSettings,
        video_command: Sequence[str],
        audio_command: Sequence[str],
        video_path: str,
    ) -> None:
        super().__init__()
        self._settings = settings
        self._video_command = list(video_command)
        self._audio_command = list(audio_command)
        self._video_path = video_path
        self._stop_event = threading.Event()
        self._video: subprocess.Popen[bytes] | None = None
        self._audio: subprocess.Popen[bytes] | None = None
        self._sink: QAudioSink | None = None
        self._audio_io = None
        self._volume = max(0, min(100, settings.volume)) / 100.0
        self._volume_lock = threading.Lock()
        self._pending_volume: int | None = None
        self._errors: deque[str] = deque(maxlen=20)

    def recent_errors(self) -> str:
        return "\n".join(self._errors)

    def request_stop(self) -> None:
        """إيقاف تعاوني مباشر من أي خيط، دون انتظار حلقة أحداث Qt.

        لا تُستخدم إشارة Qt هنا لأن خيط العامل مشغول داخل حلقة المراقبة؛
        الإشارة المُدرجة في الطابور لا تُنفّذ قبل خروج ``run``.
        """
        self._stop_event.set()

    def request_volume(self, volume: int) -> None:
        """تسجيل مستوى جديد ليطبّقه العامل في خيطه بأمان."""
        with self._volume_lock:
            self._pending_volume = max(0, min(100, int(volume)))

    def _apply_pending_volume(self) -> None:
        with self._volume_lock:
            pending = self._pending_volume
            self._pending_volume = None
        if pending is None:
            return
        self._volume = pending / 100.0
        if self._sink is not None:
            self._sink.setVolume(self._volume)

    @Slot()
    def stop(self) -> None:
        """متوافق مع الاستدعاء عبر إشارة Qt إن لزم."""
        self.request_stop()

    @Slot(int)
    def set_volume(self, volume: int) -> None:
        """متوافق مع الاستدعاء عبر إشارة Qt إن لزم."""
        self.request_volume(volume)

    @Slot()
    def run(self) -> None:
        """نقطة دخول الخيط: بدء العمليات، مراقبتها، ثم التنظيف دائمًا."""
        try:
            self._start_processes()
            self._monitor()
        except Exception as exc:  # لا نترك استثناء يخرج الخيط دون تنظيف
            self.failed.emit(friendly_error(f"{exc}\n{self.recent_errors()}"))
        finally:
            self._cleanup()
            self.operation_finished.emit()

    def _start_processes(self) -> None:
        if self._stop_event.is_set():
            return
        self._video = subprocess.Popen(
            self._video_command,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            bufsize=0,
        )
        if self._stop_event.is_set():
            return
        if self._audio_command:
            self._audio = subprocess.Popen(
                self._audio_command,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                bufsize=0,
            )
        self.player_pid.emit(self._video.pid)

        for proc, label in ((self._video, "FFmpeg · فيديو"), (self._audio, "FFmpeg · صوت")):
            if proc is not None and proc.stderr is not None:
                threading.Thread(
                    target=self._read_stderr, args=(proc, label), daemon=True
                ).start()

        if self._audio is not None:
            fmt = QAudioFormat()
            fmt.setSampleRate(self._settings.audio.sample_rate)
            fmt.setChannelCount(self._settings.audio.channels)
            fmt.setSampleFormat(QAudioFormat.SampleFormat.Int16)
            self._sink = QAudioSink(fmt)
            self._sink.setVolume(self._volume)
            self._audio_io = self._sink.start()
            error = self._sink.error()
            if self._audio_io is None or error.value != 0:
                raise RuntimeError(f"تعذّر فتح مخرج الصوت في النظام ({error.name})")

    def _read_stderr(self, proc: subprocess.Popen[bytes], label: str) -> None:
        if proc.stderr is None:
            return
        for raw in iter(proc.stderr.readline, b""):
            if self._stop_event.is_set():
                break
            text = raw.decode("utf-8", errors="replace").rstrip("\r\n")
            if not text:
                continue
            self.log_line.emit(f"{label}: {text}")
            if self._is_error_line(text):
                self._errors.append(text)

    @staticmethod
    def _is_error_line(text: str) -> bool:
        lower = text.lower()
        return any(
            word in lower
            for word in ("error", "invalid", "failed", "busy", "denied", "cannot", "could not")
        )

    def _monitor(self) -> None:
        if self._video is None or self._video.stdout is None:
            return
        video_fd = self._video.stdout.fileno()
        audio_fd = (
            self._audio.stdout.fileno()
            if self._audio is not None and self._audio.stdout is not None
            else None
        )
        fds = [video_fd] + ([audio_fd] if audio_fd is not None else [])
        video_buffer = bytearray()
        frame_count = 0

        while not self._stop_event.is_set():
            self._apply_pending_volume()
            if self._video.poll() is not None or (
                self._audio is not None and self._audio.poll() is not None
            ):
                time.sleep(0.3)  # السماح لقارئ stderr بإخراج آخر رسالة
                if self._video.returncode not in (None, 0):
                    self.failed.emit(friendly_error(self.recent_errors()))
                elif self._audio is not None and self._audio.returncode not in (None, 0):
                    self.failed.emit(friendly_error(self.recent_errors()))
                return
            if not os.path.exists(self._video_path):
                self.failed.emit("فُصل جهاز الفيديو أثناء المشاهدة. توقف التشغيل؛ حدّث الأجهزة.")
                return
            try:
                ready, _, _ = select.select(fds, [], [], 0.2)
            except (OSError, ValueError):
                break
            for fd in ready:
                if self._stop_event.is_set():
                    break
                if fd == video_fd:
                    chunk = os.read(video_fd, 262144)
                    if not chunk:
                        return
                    video_buffer.extend(chunk)
                    for jpeg in extract_jpeg_frames(video_buffer):
                        image = QImage.fromData(jpeg)
                        if image.isNull():
                            continue
                        frame_count += 1
                        self.frame_ready.emit(image)
                        self.frames_received.emit(frame_count)
                elif fd == audio_fd:
                    chunk = os.read(audio_fd, 32768)  # type: ignore[arg-type]
                    if not chunk:
                        return
                    self._write_audio(chunk)

    def _write_audio(self, data: bytes) -> None:
        io = self._audio_io
        if io is None:
            return
        while data and not self._stop_event.is_set():
            written = io.write(data)
            if written <= 0:
                io.waitForBytesWritten(20)
                continue
            data = data[written:]

    def _cleanup(self) -> None:
        self._stop_event.set()
        if self._sink is not None:
            try:
                self._sink.stop()
            except Exception:
                pass
            self._sink = None
            self._audio_io = None
        for proc in (self._audio, self._video):
            if proc is not None and proc.poll() is None:
                try:
                    proc.terminate()
                except OSError:
                    pass
        deadline = time.monotonic() + 2.5
        for proc in (self._audio, self._video):
            if proc is None:
                continue
            remaining = max(0.0, deadline - time.monotonic())
            try:
                proc.wait(timeout=remaining)
            except subprocess.TimeoutExpired:
                try:
                    proc.kill()
                    proc.wait(timeout=1.0)
                except OSError:
                    pass
        for stream in (
            self._audio.stderr if self._audio else None,
            self._audio.stdout if self._audio else None,
            self._video.stderr if self._video else None,
            self._video.stdout if self._video else None,
        ):
            if stream is not None:
                try:
                    stream.close()
                except OSError:
                    pass
        self._audio = None
        self._video = None


class AudioTestWorker(QObject):
    """تشغيل عيّنة قصيرة من مدخل الصوت عبر FFmpeg → FFplay بلا نافذة."""

    log_line = Signal(str)
    finished_with_message = Signal(str, bool)
    operation_finished = Signal()

    def __init__(self, capture: Sequence[str], playback: Sequence[str]) -> None:
        super().__init__()
        self._capture_command = list(capture)
        self._playback_command = list(playback)
        self._stop_event = threading.Event()
        self._processes: list[subprocess.Popen[bytes]] = []

    def request_stop(self) -> None:
        self._stop_event.set()

    @Slot()
    def stop(self) -> None:
        """متوافق مع الاستدعاء عبر إشارة Qt إن لزم."""
        self.request_stop()

    @Slot()
    def run(self) -> None:
        message = ""
        ok = True
        try:
            ffmpeg = subprocess.Popen(
                self._capture_command,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                bufsize=0,
            )
            self._processes.append(ffmpeg)
            ffplay = subprocess.Popen(
                self._playback_command,
                stdin=ffmpeg.stdout,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                bufsize=0,
            )
            self._processes.append(ffplay)
            if ffmpeg.stdout is not None:
                ffmpeg.stdout.close()
            for proc, label in ((ffmpeg, "FFmpeg"), (ffplay, "FFplay")):
                if proc.stderr:
                    threading.Thread(
                        target=self._read, args=(proc.stderr, label), daemon=True
                    ).start()
            try:
                code = ffmpeg.wait(timeout=12)
            except subprocess.TimeoutExpired:
                code = None
                ok = False
                message = "لم يستجب مدخل الصوت خلال 12 ثانية."
            if code not in (None, 0) and not message:
                ok = False
                message = "تعذّر فتح مدخل الصوت؛ قد يكون مشغولًا أو غير متصل."
            if ok and not message:
                message = "اكتمل اختبار الصوت؛ استمعت لعيّنة من المدخل المحدد."
        except Exception as exc:
            ok = False
            message = friendly_error(str(exc))
        finally:
            self._cleanup()
            self.finished_with_message.emit(message, ok)
            self.operation_finished.emit()

    def _read(self, stream: object, label: str) -> None:
        try:
            for raw in iter(stream.readline, b""):  # type: ignore[attr-defined]
                if self._stop_event.is_set():
                    break
                text = raw.decode("utf-8", errors="replace").rstrip("\r\n")
                if text:
                    self.log_line.emit(f"{label}: {text}")
        except (OSError, ValueError):
            pass

    def _cleanup(self) -> None:
        self._stop_event.set()
        for proc in self._processes:
            if proc.poll() is None:
                try:
                    proc.terminate()
                    proc.wait(timeout=1.5)
                except (OSError, subprocess.TimeoutExpired):
                    try:
                        proc.kill()
                    except OSError:
                        pass
            for stream in (proc.stdout, proc.stderr):
                if stream is not None:
                    try:
                        stream.close()
                    except OSError:
                        pass
        self._processes.clear()


class PlaybackManager(QObject):
    """واجهة Qt لإدارة التشغيل؛ كل الحظر يحدث داخل خيوط العمل."""

    state_changed = Signal(str)
    log_line = Signal(str)
    frames_received = Signal(int)
    frame_ready = Signal(QImage)
    error_occurred = Signal(str)
    player_pid = Signal(int)
    audio_test_finished = Signal(str, bool)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._state: State = "stopped"
        self._thread: QThread | None = None
        self._worker: PlaybackWorker | None = None
        self._audio_thread: QThread | None = None
        self._audio_worker: AudioTestWorker | None = None
        self._pid = 0

    @property
    def state(self) -> State:
        return self._state

    @property
    def is_running(self) -> bool:
        return self._state in ("starting", "running")

    @property
    def pid(self) -> int:
        """معرّف عملية التقاط الفيديو الحالية (0 عند التوقف)."""
        return self._pid

    def _set_state(self, state: State) -> None:
        self._state = state
        self.state_changed.emit(state)

    def start(self, settings: StreamSettings) -> bool:
        """بدء التشغيل؛ يمنع الضغط مرتين أثناء بدء التشغيل أو التشغيل."""
        if self.is_running:
            self.error_occurred.emit("التشغيل يعمل بالفعل؛ أوقفه أولًا قبل إعادة البدء.")
            return False
        if self._thread is not None and self._thread.isRunning():
            # حالة الإيقاف قد تسبق انتهاء خيط العامل بجزء من الثانية.
            if self._worker is not None:
                self._worker.request_stop()
            self._thread.wait(5000)
        try:
            video_command = build_video_capture_command(settings.video)
            audio_command = (
                build_audio_capture_command(settings.audio) if settings.audio.enabled else []
            )
        except ValueError as exc:
            self.error_occurred.emit(str(exc))
            self._set_state("error")
            return False

        worker = PlaybackWorker(
            settings, video_command, audio_command, settings.video.device_path
        )
        thread = QThread(self)
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.log_line.connect(self.log_line)
        worker.frames_received.connect(self.frames_received)
        worker.frame_ready.connect(self.frame_ready)
        worker.failed.connect(self.error_occurred)
        worker.player_pid.connect(self._on_player_pid)
        worker.operation_finished.connect(thread.quit)
        worker.operation_finished.connect(worker.deleteLater)
        thread.finished.connect(thread.deleteLater)
        thread.finished.connect(self._on_playback_thread_finished)

        self._worker = worker
        self._thread = thread
        self._set_state("starting")
        thread.start()
        return True

    @Slot(int)
    def _on_player_pid(self, pid: int) -> None:
        self._pid = pid
        self.player_pid.emit(pid)
        self._set_state("running")

    @Slot()
    def _on_playback_thread_finished(self) -> None:
        if self._state != "stopped":
            self._set_state("stopped")
        self._worker = None
        self._thread = None
        self._pid = 0

    @Slot()
    def stop(self) -> None:
        """إيقاف آمن حتى لو طُلب أثناء بدء التشغيل."""
        if self._worker is not None:
            self._worker.request_stop()
        if self._thread is not None and self._thread.isRunning():
            self._thread.quit()
            if not self._thread.wait(5000) and self._worker is not None:
                self._worker.request_stop()
        self._set_state("stopped")

    @Slot(int)
    def set_volume(self, volume: int) -> None:
        """تغيير مستوى صوت الإخراج الحالي (0 يعني كتمًا)."""
        if self._worker is not None:
            self._worker.request_volume(volume)

    def stop_audio_test(self) -> None:
        """إيقاف اختبار الصوت عند إغلاق التطبيق إن كان ما زال يعمل."""
        if self._audio_worker is not None:
            self._audio_worker.request_stop()
        if self._audio_thread is not None and self._audio_thread.isRunning():
            self._audio_thread.quit()
            self._audio_thread.wait(3000)

    @Slot(object)
    def test_audio(self, audio_selection: object, volume: int = 85) -> None:
        """تشغيل اختبار صوت قصير في خيط منفصل."""
        if self._audio_thread is not None and self._audio_thread.isRunning():
            self.error_occurred.emit("اختبار الصوت يعمل بالفعل.")
            return
        try:
            capture, playback = build_audio_test_command(
                audio_selection, volume=volume  # type: ignore[arg-type]
            )
        except ValueError as exc:
            self.error_occurred.emit(str(exc))
            return
        worker = AudioTestWorker(capture, playback)
        thread = QThread(self)
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.log_line.connect(self.log_line)
        worker.finished_with_message.connect(self._on_audio_test_finished)
        worker.finished_with_message.connect(
            lambda message, ok: self.audio_test_finished.emit(message, ok)
        )
        worker.operation_finished.connect(thread.quit)
        worker.operation_finished.connect(worker.deleteLater)
        thread.finished.connect(thread.deleteLater)
        thread.finished.connect(self._on_audio_thread_finished)
        self._audio_worker = worker
        self._audio_thread = thread
        thread.start()

    @Slot(str, bool)
    def _on_audio_test_finished(self, message: str, ok: bool) -> None:
        if not ok:
            self.error_occurred.emit(message)

    @Slot()
    def _on_audio_thread_finished(self) -> None:
        self._audio_worker = None
        self._audio_thread = None

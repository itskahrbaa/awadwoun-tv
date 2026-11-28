"""بناء جميع أوامر FFmpeg/FFplay في مكان واحد قابل للاختبار.

لا تُبنى أوامر Shell، ولا تُستخدم ``shell=True``. كل قيمة تمرّ بالتحقق
قبل إدراجها في قائمة المعاملات.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .video_capabilities import ffmpeg_input_format

FFMPEG = "ffmpeg"
FFPLAY = "ffplay"
_VIDEO_DEVICE_RE = re.compile(r"^/dev/video\d+$")
_ALSA_ID_RE = re.compile(
    r"^(?:hw:\d+,\d+|hw:CARD=[A-Za-z0-9_.-]+,DEV=\d+|plughw:CARD=[A-Za-z0-9_.-]+,DEV=\d+)$"
)
_ALLOWED_RATES = (8000, 11025, 16000, 22050, 32000, 44100, 48000, 96000)


@dataclass(frozen=True)
class VideoSelection:
    """اختيار المستخدم لصيغة الفيديو والدقة والإطارات."""

    pixel_format: str
    width: int
    height: int
    fps: float
    device_path: str


@dataclass(frozen=True)
class AudioSelection:
    """اختيار المستخدم للصوت؛ ``enabled=False`` يعني تشغيل الفيديو فقط."""

    device_id: str
    sample_rate: int
    channels: int
    enabled: bool = True


@dataclass(frozen=True)
class StreamSettings:
    """كل ما يلزم لبناء خط التشغيل."""

    video: VideoSelection
    audio: AudioSelection
    thread_queue_size: int = 512
    fullscreen: bool = False
    low_latency: bool = True
    framedrop: bool = True
    volume: int = 85


def validate_video_selection(video: VideoSelection) -> None:
    """رفع ValueError على أي قيمة غير مقبولة قبل بناء الأمر."""
    if not _VIDEO_DEVICE_RE.match(video.device_path):
        raise ValueError(f"مسار جهاز فيديو غير صالح: {video.device_path!r}")
    if not video.pixel_format or not re.fullmatch(r"[A-Za-z0-9]{2,8}", video.pixel_format):
        raise ValueError(f"صيغة فيديو غير صالحة: {video.pixel_format!r}")
    if not (16 <= video.width <= 4096 and 16 <= video.height <= 4096):
        raise ValueError(f"دقة غير صالحة: {video.width}x{video.height}")
    if not (1.0 <= video.fps <= 240.0):
        raise ValueError(f"معدل إطارات غير صالح: {video.fps}")


def validate_audio_selection(audio: AudioSelection) -> None:
    if not _ALSA_ID_RE.match(audio.device_id):
        raise ValueError(f"معرّف ALSA غير صالح: {audio.device_id!r}")
    if audio.sample_rate not in _ALLOWED_RATES:
        raise ValueError(f"معدل عينة غير صالح: {audio.sample_rate}")
    if audio.channels not in (1, 2, 4, 6, 8):
        raise ValueError(f"عدد قنوات غير صالح: {audio.channels}")


def _number(value: float) -> str:
    return str(int(value)) if abs(value - round(value)) < 1e-6 else f"{value:.3f}".rstrip("0")


def build_ffmpeg_command(settings: StreamSettings) -> list[str]:
    """بناء أمر FFmpeg الذي يمرّر MJPEG كما هو ويُخرج Nut إلى stdout.

    مُحتفظ به للتوافق والاختبارات؛ التشغيل الفعلي يستخدم
    :func:`build_video_capture_command` و:func:`build_audio_capture_command`
    لعرض الفيديو داخل التطبيق.

    ``-progress pipe:2`` يوفّر عدّاد إطارات منتظمًا على stderr دون إحصاءات إضافية،
    حتى نتمكن من تمييز الاستلام الفعلي للإطارات عن مجرد فتح الجهاز.
    """
    video = settings.video
    audio = settings.audio
    validate_video_selection(video)
    if settings.thread_queue_size < 32:
        raise ValueError("حجم طابورة الخيوط صغير جدًا")
    if audio.enabled:
        validate_audio_selection(audio)

    command: list[str] = [
        FFMPEG,
        "-hide_banner",
        "-loglevel",
        "warning",
        "-nostats",
        "-progress",
        "pipe:2",
        "-thread_queue_size",
        str(settings.thread_queue_size),
        "-f",
        "v4l2",
        "-input_format",
        ffmpeg_input_format(video.pixel_format),
        "-video_size",
        f"{video.width}x{video.height}",
        "-framerate",
        _number(video.fps),
        "-i",
        video.device_path,
    ]
    # يجب إعلان كل المدخلات قبل خيارات الإخراج؛ وجود -map قبل المدخل الثاني
    # يجعل FFmpeg يفسّر خيارات ALSA التالية كخيارات إخراج ويفشل فتح الصوت.
    if audio.enabled:
        command += [
            "-thread_queue_size",
            str(settings.thread_queue_size),
            "-f",
            "alsa",
            "-ac",
            str(audio.channels),
            "-ar",
            str(audio.sample_rate),
            "-i",
            audio.device_id,
        ]
    command += ["-map", "0:v:0"]
    if audio.enabled:
        command += ["-map", "1:a:0"]
    command += ["-c:v", "copy"]
    if audio.enabled:
        command += ["-c:a", "pcm_s16le"]
    command += ["-f", "nut", "-"]
    return command


def build_ffplay_command(
    *,
    fullscreen: bool = False,
    low_latency: bool = True,
    framedrop: bool = True,
    volume: int = 85,
) -> list[str]:
    """بناء أمر FFplay منخفض التأخير الذي يقرأ Nut من stdin.

    مُحتفظ به للتوافق؛ لم يعد مستخدمًا في مسار التشغيل لأن الفيديو
    يُعرض داخل نافذة Qt والصوت يُشغّل عبر QAudioSink.
    """
    if not 0 <= volume <= 100:
        raise ValueError(f"مستوى صوت غير صالح: {volume}")
    command = [FFPLAY, "-hide_banner", "-autoexit"]
    if low_latency:
        command += ["-fflags", "nobuffer", "-flags", "low_delay"]
    if framedrop:
        command.append("-framedrop")
    if fullscreen:
        command.append("-fs")
    command += ["-volume", str(volume), "-window_title", "Awadoun TV Viewer — مباشر", "-i", "-"]
    return command


def build_video_capture_command(video: VideoSelection) -> list[str]:
    """أمر FFmpeg الذي يُخرج إطارات MJPEG متتالية على stdout لعرضها داخل Qt.

    لا تُنشأ أي نافذة خارجية: الإطارات تُمرّر كما هي (copy) بصيغة JPEG،
    ثم يفكّها Qt ويعرضها داخل مساحة المشاهدة.
    """
    validate_video_selection(video)
    return [
        FFMPEG,
        "-hide_banner",
        "-loglevel",
        "warning",
        "-nostats",
        "-f",
        "v4l2",
        "-input_format",
        ffmpeg_input_format(video.pixel_format),
        "-video_size",
        f"{video.width}x{video.height}",
        "-framerate",
        _number(video.fps),
        "-i",
        video.device_path,
        "-map",
        "0:v:0",
        "-c:v",
        "copy",
        "-f",
        "image2pipe",
        "-",
    ]


def build_audio_capture_command(audio: AudioSelection) -> list[str]:
    """أمر FFmpeg الذي يقرأ ALSA ويُخرج PCM خامًا على stdout لتشغيله في Qt."""
    validate_audio_selection(audio)
    return [
        FFMPEG,
        "-hide_banner",
        "-loglevel",
        "warning",
        "-nostats",
        "-f",
        "alsa",
        "-ac",
        str(audio.channels),
        "-ar",
        str(audio.sample_rate),
        "-i",
        audio.device_id,
        "-map",
        "0:a:0",
        "-c:a",
        "pcm_s16le",
        "-f",
        "s16le",
        "-",
    ]


def build_audio_test_command(
    audio: AudioSelection, duration: int = 2, volume: int = 85
) -> tuple[list[str], list[str]]:
    """أمران للتقاط عيّنة قصيرة من المدخل وإعادة تشغيلها بلا نافذة فيديو."""
    validate_audio_selection(audio)
    if not 0 <= volume <= 100:
        raise ValueError(f"مستوى صوت غير صالح: {volume}")
    capture = [
        FFMPEG,
        "-hide_banner",
        "-loglevel",
        "error",
        "-f",
        "alsa",
        "-ac",
        str(audio.channels),
        "-ar",
        str(audio.sample_rate),
        "-t",
        str(duration),
        "-i",
        audio.device_id,
        "-f",
        "s16le",
        "-",
    ]
    playback = [
        FFPLAY,
        "-hide_banner",
        "-autoexit",
        "-nodisp",
        "-volume",
        str(volume),
        "-f",
        "s16le",
        "-ar",
        str(audio.sample_rate),
        "-ac",
        str(audio.channels),
        "-i",
        "-",
    ]
    return capture, playback


def build_player_key_command(pid: int) -> list[str]:
    """بناء أمر إرسال مفتاح إلى نافذة FFplay إن وُجدت أداة X11 مناسبة."""
    if pid <= 0:
        raise ValueError("معرّف عملية FFplay غير صالح")
    return ["xdotool", "search", "--pid", str(pid), "key", "--window", "%@", "f"]

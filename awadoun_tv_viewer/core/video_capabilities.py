"""قراءة صيغ V4L2 ودقاته ومعدلات الإطارات وتحليلها إلى خيارات واجهة.

المحللات لا تحتاج جهازًا حقيقيًا؛ تُختبر بنصوص ``v4l2-ctl`` وهمية.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable, Sequence

from .device_scanner import V4L2_CTL, run_command

_FMT_RE = re.compile(r"^\s*\[\d+\]:\s*'([^']+)'")
_SIZE_RE = re.compile(r"^\s*Size:\s*Discrete\s+(\d+)\s*[x×]\s*(\d+)")
_INTERVAL_RE = re.compile(r"\(\s*([\d.]+)\s*fps\s*\)")
_RANGE_FPS_RE = re.compile(r"\(\s*([\d.]+)\s*-\s*([\d.]+)\s*fps\s*\)")

# تحويل FourCC إلى اسم صيغة يفهمه FFmpeg.
FOURCC_TO_FFMPEG: dict[str, str] = {
    "MJPG": "mjpeg",
    "YUYV": "yuyv422",
    "NV12": "nv12",
    "YV12": "yv12",
    "I420": "yuv420p",
    "YU12": "yuv420p",
    "RGB3": "rgb24",
    "BGR3": "bgr24",
}


@dataclass(frozen=True)
class VideoMode:
    """صيغة + دقة + قائمة معدلات إطارات مدعومة فعليًا."""

    pixel_format: str
    width: int
    height: int
    fps: tuple[float, ...]

    @property
    def resolution(self) -> tuple[int, int]:
        return (self.width, self.height)

    @property
    def resolution_text(self) -> str:
        return f"{self.width} × {self.height}"

    @property
    def label(self) -> str:
        return f"{self.pixel_format} · {self.resolution_text} · {format_fps(self.fps[0]) if self.fps else '—'}"


@dataclass(frozen=True)
class QualityPreset:
    """إعداد جاهز، يظهر في الواجهة فقط إذا كان مدعومًا من الجهاز."""

    key: str
    label: str
    pixel_format: str
    width: int
    height: int
    fps: float
    supported: bool = True


@dataclass(frozen=True)
class SelectionValidation:
    """نتيجة التحقق من اختيار المستخدم قبل تمريره إلى FFmpeg."""

    ok: bool
    message: str = ""
    suggestions: tuple[VideoMode, ...] = ()


def format_fps(value: float) -> str:
    """صياغة FPS للعرض دون أصفار زائدة."""
    return f"{int(value)} FPS" if abs(value - round(value)) < 1e-6 else f"{value:.2f} FPS"


def ffmpeg_input_format(pixel_format: str) -> str:
    """إرجاع اسم الصيغة كما يتوقعها ``-input_format`` في FFmpeg."""
    return FOURCC_TO_FFMPEG.get(pixel_format.upper(), pixel_format.lower())


def parse_list_formats_ext(text: str) -> list[VideoMode]:
    """تحليل مخرج ``v4l2-ctl --list-formats-ext`` إلى قائمةVideoMode."""
    modes: dict[tuple[str, int, int], set[float]] = {}
    current_format: str | None = None
    current_size: tuple[int, int] | None = None

    for line in text.splitlines():
        fmt_match = _FMT_RE.match(line)
        if fmt_match:
            current_format = fmt_match.group(1).upper()
            current_size = None
            modes.setdefault((current_format, 0, 0), set())  # صيغة بلا دقات بعد
            continue
        size_match = _SIZE_RE.match(line)
        if size_match and current_format:
            current_size = (int(size_match.group(1)), int(size_match.group(2)))
            modes.setdefault((current_format, *current_size), set())
            continue
        if not current_format or not current_size:
            continue
        range_match = _RANGE_FPS_RE.search(line)
        if range_match:
            low, high = float(range_match.group(1)), float(range_match.group(2))
            if high >= low:
                modes[(current_format, *current_size)].update((low, high))
            continue
        interval_match = _INTERVAL_RE.search(line)
        if interval_match:
            modes[(current_format, *current_size)].add(float(interval_match.group(1)))

    result = [
        VideoMode(fmt, width, height, tuple(sorted(fps_set, reverse=True)))
        for (fmt, width, height), fps_set in modes.items()
        if width > 0 and height > 0 and fps_set
    ]
    # ترتيب ثابت: MJPG أولًا، ثم الدقة الأكبر، ثم أعلى FPS.
    return sorted(
        result,
        key=lambda m: (m.pixel_format != "MJPG", -(m.width * m.height), -max(m.fps)),
    )


def read_video_modes(device_path: str, v4l2_ctl: str = V4L2_CTL) -> list[VideoMode]:
    """Read the supported modes of a device through ``v4l2-ctl``."""
    result = run_command([v4l2_ctl, "-d", device_path, "--list-formats-ext"])
    if not result.ok and not result.stdout:
        return []
    return parse_list_formats_ext(result.stdout)


def formats_of(modes: Iterable[VideoMode]) -> list[str]:
    return sorted({mode.pixel_format for mode in modes}, key=lambda f: (f != "MJPG", f))


def resolutions_for(modes: Iterable[VideoMode], pixel_format: str) -> list[tuple[int, int]]:
    seen: list[tuple[int, int]] = []
    for mode in modes:
        if mode.pixel_format.upper() == pixel_format.upper() and mode.resolution not in seen:
            seen.append(mode.resolution)
    return sorted(seen, key=lambda r: -(r[0] * r[1]))


def fps_for(
    modes: Iterable[VideoMode], pixel_format: str, resolution: tuple[int, int]
) -> list[float]:
    for mode in modes:
        if (
            mode.pixel_format.upper() == pixel_format.upper()
            and mode.resolution == resolution
        ):
            return list(mode.fps)
    return []


def find_mode(
    modes: Iterable[VideoMode], pixel_format: str, width: int, height: int
) -> VideoMode | None:
    for mode in modes:
        if (
            mode.pixel_format.upper() == pixel_format.upper()
            and mode.width == width
            and mode.height == height
        ):
            return mode
    return None


def validate_selection(
    modes: Sequence[VideoMode], pixel_format: str, width: int, height: int, fps: float
) -> SelectionValidation:
    """التحقق من أن الاختيار مدعوم، مع بدائل مدعومة عند الفشل."""
    if not modes:
        return SelectionValidation(False, "لم تُقرأ إمكانيات جهاز الفيديو المحدد.")

    if not any(m.pixel_format.upper() == pixel_format.upper() for m in modes):
        return SelectionValidation(
            False,
            f"الصيغة {pixel_format} غير مدعومة من هذا الجهاز.",
            tuple(m for m in modes if m.pixel_format.upper() != pixel_format.upper()),
        )
    mode = find_mode(modes, pixel_format, width, height)
    if mode is None:
        return SelectionValidation(
            False,
            f"الدقة {width} × {height} غير مدعومة مع {pixel_format}.",
            tuple(m for m in modes if m.pixel_format.upper() == pixel_format.upper()),
        )
    if not any(abs(available - fps) < 0.05 for available in mode.fps):
        return SelectionValidation(
            False,
            f"معدل {format_fps(fps)} غير مدعوم على {mode.resolution_text}.",
            (mode,),
        )
    return SelectionValidation(True, "الإعداد مدعوم من الجهاز.")


def build_presets(modes: Sequence[VideoMode]) -> list[QualityPreset]:
    """إعدادات جودة جاهزة، مع إظهار المدعوم منها فقط في الواجهة."""
    candidates = [
        ("fullhd30", "Full HD · 30 FPS", "MJPG", 1920, 1080, 30.0),
        ("hd60", "HD · 60 FPS", "MJPG", 1280, 720, 60.0),
        ("fullhd60", "Full HD · 60 FPS", "MJPG", 1920, 1080, 60.0),
        ("balanced", "Balanced · 30 FPS", "MJPG", 1280, 720, 30.0),
    ]
    presets = [
        QualityPreset(
            key, label, fmt, width, height, fps, validate_selection(modes, fmt, width, height, fps).ok
        )
        for key, label, fmt, width, height, fps in candidates
    ]
    yuyv = [m for m in modes if m.pixel_format.upper() == "YUYV"]
    if yuyv:
        choice = min(yuyv, key=lambda m: (m.width * m.height, min(m.fps)))
        presets.append(
            QualityPreset(
                "compatibility",
                "Compatibility · YUYV",
                choice.pixel_format,
                choice.width,
                choice.height,
                min(choice.fps),
                True,
            )
        )
    return presets

"""جمع تقرير تشخيصي من الأدوات والأجهزة والحالة الحالية."

لا يُظهر التقرير حالة «HDMI متصل» اعتمادًا على ظهور USB أو عقدة V4L2؛
استلام الإطارات يُؤخذ من عدّاد FFmpeg الفعلي في واجهة التشغيل.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .audio_capabilities import AudioCapabilities
from .device_scanner import AudioDevice, VideoDevice, run_command
from .video_capabilities import VideoMode


@dataclass(frozen=True)
class ToolStatus:
    name: str
    version: str
    available: bool


@dataclass
class DiagnosticReport:
    tools: list[ToolStatus] = field(default_factory=list)
    video_devices: list[VideoDevice] = field(default_factory=list)
    audio_devices: list[AudioDevice] = field(default_factory=list)
    video_modes: list[VideoMode] = field(default_factory=list)
    selected: dict[str, str] = field(default_factory=dict)
    process_state: str = "متوقف"
    frames_received: int = 0
    errors: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def check_tools() -> list[ToolStatus]:
    """التحقق من توفر FFmpeg وFFplay وv4l2-ctl وarecord وإصداراتها."""
    tools: list[ToolStatus] = []
    version_args = {
        "ffmpeg": ("-version",),
        "ffplay": ("-version",),
        "v4l2-ctl": ("--version",),
        "arecord": ("--version",),
    }
    for name, args in version_args.items():
        result = run_command([name, *args], timeout=5.0)
        text = f"{result.stdout}\n{result.stderr}"
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        version = lines[0] if lines else "غير متوفر"
        available = bool(lines) and (
            result.ok
            or "version" in version.lower()
            or bool(re.match(r"^[\w.-]+\s+\d", version))
        )
        tools.append(ToolStatus(name, version, available))
    return tools


def collect_report(
    video_devices: list[VideoDevice],
    audio_devices: list[AudioDevice],
    video_modes: list[VideoMode],
    selected: dict[str, str],
    process_state: str,
    frames_received: int,
    audio_capabilities: AudioCapabilities | None = None,
    errors: list[str] | None = None,
) -> DiagnosticReport:
    """تجميع كل ما تعرفه الواجهة في تقرير واحد."""
    notes: list[str] = []
    if not video_devices:
        notes.append("لم يُكتشف أي جهاز V4L2 صالح للالتقاط.")
    if not audio_devices:
        notes.append("لم يُكتشف أي مدخل ALSA؛ يمكن التشغيل بالفيديو فقط.")
    if audio_capabilities is not None and not audio_capabilities.verified:
        notes.append(
            f"لم يعلن مدخل الصوت معاملاته؛ القيم المرجعية المستخدمة: "
            f"{audio_capabilities.rates_text} Hz، {audio_capabilities.channels_text} قناة."
        )
    if frames_received == 0:
        notes.append("لم تُستلم إطارات متحقق منها بعد؛ لا يُعرض مؤشر مباشر.")
    return DiagnosticReport(
        tools=check_tools(),
        video_devices=video_devices,
        audio_devices=audio_devices,
        video_modes=video_modes,
        selected=dict(selected),
        process_state=process_state,
        frames_received=frames_received,
        errors=list(errors or []),
        notes=notes,
    )

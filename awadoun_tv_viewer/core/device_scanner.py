"""اكتشاف أجهزة V4L2 ومداخل ALSA دون افتراض أرقام ثابتة.

كل الأوامر تُنفَّذ بقوائم معاملات (لا ``shell=True``)، وتُقرأ مخرجاتها
كنصوص مع تحمّل صالح للأخطاء وغياب الأدوات أو فصل الأجهزة.
"""

from __future__ import annotations

import glob
import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

V4L2_CTL = "v4l2-ctl"
ARECORD = "arecord"
DEFAULT_TIMEOUT = 8.0

_CARD_LINE = re.compile(
    r"^card\s+(\d+):\s+([^\[]+?)\s+\[([^\]]*)\],\s+"
    r"device\s+(\d+):\s+([^\[]+?)\s+\[([^\]]*)\]"
)
_HW_LINE = re.compile(r"^(hw:CARD=[^,]+,DEV=\d+)\s*$")


@dataclass(frozen=True)
class CommandResult:
    """نتيجة تنفيذ أمر مساعد، صالحة للاختبار دون أجهزة حقيقية."""

    argv: tuple[str, ...]
    stdout: str = ""
    stderr: str = ""
    returncode: int = -1

    @property
    def ok(self) -> bool:
        return self.returncode == 0


def run_command(argv: Sequence[str], timeout: float = DEFAULT_TIMEOUT) -> CommandResult:
    """Execute *argv* safely and capture its output; never uses a shell."""
    args = tuple(str(part) for part in argv)
    try:
        proc = subprocess.run(
            args,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=timeout,
            check=False,
        )
        return CommandResult(args, proc.stdout, proc.stderr, proc.returncode)
    except FileNotFoundError:
        return CommandResult(args, "", f"الأمر غير موجود: {args[0]}", 127)
    except subprocess.TimeoutExpired:
        return CommandResult(args, "", "انتهت مهلة تنفيذ الأمر", 124)
    except OSError as exc:  # صلاحيات، جهاز مقطوع، ...
        return CommandResult(args, "", str(exc), 1)


def parse_list_devices(text: str) -> dict[str, str]:
    """Map ``/dev/videoX`` paths to their human-readable V4L2 names."""
    devices: dict[str, str] = {}
    current: str | None = None
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if not line[:1].isspace() and stripped.endswith(":"):
            current = stripped[:-1].strip()
        elif current and line[:1].isspace() and stripped.startswith("/dev/video"):
            devices[stripped] = current
    return devices


def parse_video_node_info(text: str) -> dict[str, str]:
    """استخراج حقول Driver name / Card type / Bus info من ``v4l2-ctl --all``."""
    keys = {"Driver name": "driver", "Card type": "card_type", "Bus info": "bus_info"}
    info: dict[str, str] = {}
    for line in text.splitlines():
        for label, key in keys.items():
            if label in line and ":" in line:
                value = line.split(":", 1)[1].strip()
                if value:
                    info[key] = value
    return info


@dataclass(frozen=True)
class VideoDevice:
    """عقدة فيديو قابلة للالتقاط فعليًا (ليست عقدة بيانات وصفية)."""

    path: str
    name: str
    driver: str = ""
    bus_info: str = ""
    is_capture: bool = True
    note: str = ""

    @property
    def display_name(self) -> str:
        suffix = f" ({self.driver})" if self.driver else ""
        return f"{self.name}{suffix}"


def _has_capture_formats(path: str, v4l2_ctl: str) -> tuple[bool, str]:
    """التقاط حقيقي = وجود صيغ مع دقات، لا مجرد ظهور العقدة في القائمة."""
    result = run_command([v4l2_ctl, "-d", path, "--list-formats-ext"])
    from .video_capabilities import parse_list_formats_ext  # استيراد محلي لتجنب الدورة

    if parse_list_formats_ext(result.stdout):
        return True, ""
    if result.ok:
        # عقدة V4L2 بدون صيغ (مثل عقد البيانات الوصفية) ليست عقدة التقاط صالحة.
        return False, ""
    if result.stderr:
        # فشل الأمر: قد يكون الجهاز مشغولًا؛ نحتفظ بالسبب لعرضه في التشخيص.
        all_result = run_command([v4l2_ctl, "-d", path, "--all"])
        if "Video Capture" in all_result.stdout and "Streaming" in all_result.stdout:
            return True, ""
        return False, (all_result.stderr or result.stderr).strip()
    return False, ""


def scan_video_devices(v4l2_ctl: str = V4L2_CTL) -> list[VideoDevice]:
    """Discover usable V4L2 capture nodes, sorted by device number."""
    listed = parse_list_devices(run_command([v4l2_ctl, "--list-devices"]).stdout)
    paths = sorted(
        glob.glob("/dev/video*"),
        key=lambda p: int(re.search(r"\d+$", p).group()) if re.search(r"\d+$", p) else -1,
    )
    devices: list[VideoDevice] = []
    for path in paths:
        if not os.path.exists(path):
            continue
        capture, note = _has_capture_formats(path, v4l2_ctl)
        if not capture and not note:
            continue  # عقدة بيانات وصفية، لا عقدة التقاط
        info = parse_video_node_info(run_command([v4l2_ctl, "-d", path, "--all"]).stdout)
        devices.append(
            VideoDevice(
                path=path,
                name=listed.get(path, Path(path).name),
                driver=info.get("driver", ""),
                bus_info=info.get("bus_info", ""),
                is_capture=capture,
                note=note,
            )
        )
    return devices


def parse_audio_inputs(list_text: str, list_long_text: str) -> list["AudioDevice"]:
    """تحليل مخرج ``arecord -l`` و``arecord -L`` إلى مداخل صوت قابلة للعرض."""
    stable_ids: dict[tuple[str, int], str] = {}
    for line in list_long_text.splitlines():
        match = _HW_LINE.match(line.strip())
        if match:
            stable = match.group(1)
            card = stable.split("CARD=", 1)[1].split(",", 1)[0]
            dev = int(stable.rsplit("DEV=", 1)[1])
            stable_ids[(card, dev)] = stable

    devices: list[AudioDevice] = []
    for line in list_text.splitlines():
        match = _CARD_LINE.match(line.strip())
        if not match:
            continue
        card_index, card_short, card_long, dev_index, dev_short, dev_long = match.groups()
        short_card = card_short.strip()
        long_card = card_long.strip() or short_card
        short_dev = dev_short.strip().rstrip("()* ").strip()
        long_dev = dev_long.strip() or short_dev
        stable = stable_ids.get((short_card, int(dev_index)), f"hw:{card_index},{dev_index}")
        devices.append(
            AudioDevice(
                id=stable,
                card_index=int(card_index),
                device_index=int(dev_index),
                card_name=long_card,
                device_name=long_dev or short_dev,
                fallback_id=f"hw:{card_index},{dev_index}",
            )
        )
    return devices


@dataclass(frozen=True)
class AudioDevice:
    """مدخل ALSA مع معرّف ثابت مفضّل وبديل رقمي عند الحاجة."""

    id: str
    card_index: int
    device_index: int
    card_name: str
    device_name: str
    fallback_id: str = ""

    @property
    def display_name(self) -> str:
        return f"{self.card_name} — {self.device_name}"


def scan_audio_inputs(arecord: str = ARECORD) -> list[AudioDevice]:
    """Discover ALSA capture inputs with stable IDs where available."""
    listing = run_command([arecord, "-l"])
    long_listing = run_command([arecord, "-L"])
    devices = parse_audio_inputs(listing.stdout, long_listing.stdout)
    if not devices and listing.stderr:
        # يُعرض الخطأ في التشخيص بدل إخفائه؛ القائمة قد تكون فارغة لغياب الصوت.
        return []
    return devices


def find_audio_device(devices: Sequence[AudioDevice], device_id: str) -> AudioDevice | None:
    """إيجاد جهاز محفوظ بدون استبداله بصمت إذا اختفى."""
    for device in devices:
        if device.id == device_id or device.fallback_id == device_id:
            return device
    return None

"""فحص مداخل ALSA وقراءة معاملاتها المتاحة، دون افتراض ثبات الأرقام."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .device_scanner import ARECORD, run_command

_RATE_RE = re.compile(r"^\s*RATE\s*:\s*(.+)$", re.MULTILINE)
_CHANNELS_RE = re.compile(r"^\s*CHANNELS\s*:\s*(.+)$", re.MULTILINE)
_DEFAULT_RATES = (48000, 44100)
_DEFAULT_CHANNELS = (2, 1)


@dataclass(frozen=True)
class AudioCapabilities:
    """ما أعلنه المدخل فعليًا، مع تمييز القيم المرجعية غير المؤكدة."""

    device_id: str
    sample_rates: tuple[int, ...]
    channels: tuple[int, ...]
    verified: bool
    message: str = ""

    @property
    def rates_text(self) -> str:
        return ", ".join(str(rate) for rate in self.sample_rates)

    @property
    def channels_text(self) -> str:
        return ", ".join(str(ch) for ch in self.channels)


def _parse_numbers(raw: str) -> tuple[int, ...]:
    numbers: list[int] = []
    for token in re.findall(r"\d+", raw):
        value = int(token)
        if value not in numbers:
            numbers.append(value)
    return tuple(numbers)


def parse_hw_params(text: str) -> tuple[tuple[int, ...], tuple[int, ...]]:
    """استخراج RATE وCHANNELS من مخرج ``arecord --dump-hw-params``."""
    rates: tuple[int, ...] = ()
    channels: tuple[int, ...] = ()
    rate_match = _RATE_RE.search(text)
    if rate_match:
        rates = tuple(value for value in _parse_numbers(rate_match.group(1)) if value >= 8000)
    channels_match = _CHANNELS_RE.search(text)
    if channels_match:
        channels = tuple(value for value in _parse_numbers(channels_match.group(1)) if 1 <= value <= 32)
    return rates, channels


def read_audio_capabilities(device_id: str, arecord: str = ARECORD) -> AudioCapabilities:
    """Read rates/channels if the device reports them; otherwise mark defaults as unverified."""
    result = run_command(
        [arecord, "-D", device_id, "--dump-hw-params", "-f", "S16_LE", "/dev/null"],
        timeout=6.0,
    )
    rates, channels = parse_hw_params(result.stdout)
    if rates and channels:
        return AudioCapabilities(device_id, rates, channels, True)
    return AudioCapabilities(
        device_id,
        _DEFAULT_RATES,
        _DEFAULT_CHANNELS,
        False,
        result.stderr.strip() or "لم يعلن الجهاز معاملاته؛ القيم المعروضة مرجعية.",
    )


def validate_audio_selection(
    capabilities: AudioCapabilities, sample_rate: int, channels: int
) -> tuple[bool, str]:
    """التحقق من اختيار الصوت مقابل ما يدعمه الجهاز أو القيم المرجعية."""
    if sample_rate not in capabilities.sample_rates:
        return (
            False,
            f"معدل {sample_rate} Hz غير مدعوم. المدعوم: {capabilities.rates_text or 'غير معروف'}",
        )
    if channels not in capabilities.channels:
        return (
            False,
            f"عدد القنوات {channels} غير مدعوم. المدعوم: {capabilities.channels_text or 'غير معروف'}",
        )
    return True, ""

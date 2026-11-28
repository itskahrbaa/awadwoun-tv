"""نقطة دخول Awadoun TV Viewer.

``python main.py`` يشغّل الواجهة، و``python main.py --check`` يطبع فحصًا
نصيًا للأدوات والأجهزة والإمكانيات دون فتح نافذة (للتحقق النهائي).
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence

from awadoun_tv_viewer import __version__
from awadoun_tv_viewer.core.audio_capabilities import read_audio_capabilities
from awadoun_tv_viewer.core.device_scanner import scan_audio_inputs, scan_video_devices
from awadoun_tv_viewer.core.diagnostics import check_tools
from awadoun_tv_viewer.core.video_capabilities import read_video_modes


def environment_check() -> int:
    """فحص نصي كامل للأدوات والأجهزة؛ لا يفتح واجهة ولا يبدأ بثًا."""
    print(f"Awadoun TV Viewer {__version__} — environment check")
    print("\n[1] Tools")
    for tool in check_tools():
        marker = "OK" if tool.available else "MISSING"
        print(f"  {marker:7} {tool.name}: {tool.version}")

    print("\n[2] Video capture devices")
    videos = scan_video_devices()
    for device in videos:
        print(f"  {device.path}: {device.display_name}")
        modes = read_video_modes(device.path)
        for mode in modes:
            fps = ", ".join(str(int(value)) for value in mode.fps)
            print(f"    {mode.pixel_format:6} {mode.resolution_text:14} fps: {fps}")
    if not videos:
        print("  لا توجد أجهزة V4L2 صالحة للالتقاط.")

    print("\n[3] ALSA capture inputs")
    audios = scan_audio_inputs()
    for device in audios:
        print(f"  {device.id}: {device.display_name}")
        caps = read_audio_capabilities(device.id)
        status = "verified" if caps.verified else "reference values"
        print(f"    rates: {caps.rates_text or '—'} | channels: {caps.channels_text or '—'} ({status})")
    if not audios:
        print("  لا توجد مداخل صوت.")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="awadoun-tv-viewer")
    parser.add_argument(
        "--check", action="store_true", help="فحص نصي للأدوات والأجهزة بدون واجهة"
    )
    args = parser.parse_args(list(argv) if argv is not None else None)
    if args.check:
        return environment_check()
    from awadoun_tv_viewer.app import run

    return run()


if __name__ == "__main__":
    raise SystemExit(main())

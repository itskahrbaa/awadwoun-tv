"""اختبارات محللات الاكتشاف بنصوص وهمية (لا تحتاج جهازًا)."""

from __future__ import annotations

import sys
import unittest

from awadoun_tv_viewer.core.device_scanner import (
    find_audio_device,
    parse_audio_inputs,
    parse_list_devices,
    run_command,
)

LIST_DEVICES = """\
UVC Camera (345f:2109): USB Vid (usb-0000:00:14.0-1):
\t/dev/video2
\t/dev/video3
\t/dev/media1

ACER HD User Facing: ACER HD Us (usb-0000:00:14.0-6):
\t/dev/video0
\t/dev/video1
"""

ARECORD_L = """\
**** List of CAPTURE Hardware Devices ****
card 1: sofhdadsp [sof-hda-dsp], device 0: HDA Analog (*) []
card 2: U0x345f0x2109 [USB Device 0x345f:0x2109], device 0: USB Audio [USB Audio]
"""

ARECORD_L_LONG = """\
hw:CARD=sofhdadsp,DEV=0
    sof-hda-dsp,
hw:CARD=U0x345f0x2109,DEV=0
    USB Device 0x345f:0x2109, USB Audio
"""


class ParseListDevicesTests(unittest.TestCase):
    def test_maps_only_device_nodes_to_names(self) -> None:
        parsed = parse_list_devices(LIST_DEVICES)
        self.assertEqual(parsed["/dev/video2"], "UVC Camera (345f:2109): USB Vid (usb-0000:00:14.0-1)")
        self.assertEqual(parsed["/dev/video0"], "ACER HD User Facing: ACER HD Us (usb-0000:00:14.0-6)")
        self.assertNotIn("/dev/media1", parsed)


class ParseAudioInputsTests(unittest.TestCase):
    def test_prefers_stable_alsa_id(self) -> None:
        devices = parse_audio_inputs(ARECORD_L, ARECORD_L_LONG)
        self.assertEqual(len(devices), 2)
        capture = devices[1]
        self.assertEqual(capture.id, "hw:CARD=U0x345f0x2109,DEV=0")
        self.assertEqual(capture.fallback_id, "hw:2,0")
        self.assertIn("USB Device", capture.display_name)

    def test_saved_device_missing_is_not_replaced(self) -> None:
        devices = parse_audio_inputs(ARECORD_L, ARECORD_L_LONG)
        missing = find_audio_device(devices, "hw:9,0")
        self.assertIsNone(missing)
        present = find_audio_device(devices, "hw:CARD=U0x345f0x2109,DEV=0")
        self.assertIsNotNone(present)


class RunCommandTests(unittest.TestCase):
    def test_runs_argument_list_without_shell(self) -> None:
        result = run_command([sys.executable, "-c", "print('ok')"])
        self.assertTrue(result.ok)
        self.assertEqual(result.stdout.strip(), "ok")

    def test_missing_command_is_reported_not_raised(self) -> None:
        result = run_command(["definitely-not-a-real-command-xyz"])
        self.assertEqual(result.returncode, 127)
        self.assertIn("غير موجود", result.stderr)


if __name__ == "__main__":
    unittest.main()

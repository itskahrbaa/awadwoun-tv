"""اختبارات قراءة الإمكانيات والتحقق من الاختيارات."""

from __future__ import annotations

import unittest

from awadoun_tv_viewer.core.video_capabilities import (
    build_presets,
    ffmpeg_input_format,
    fps_for,
    formats_of,
    parse_list_formats_ext,
    resolutions_for,
    validate_selection,
)

FORMATS_EXT = """\
ioctl: VIDIOC_ENUM_FMT
\tType: Video Capture

\t[0]: 'MJPG' (Motion-JPEG, compressed)
\t\tSize: Discrete 1920x1080
\t\t\tInterval: Discrete 0.017s (60.000 fps)
\t\t\tInterval: Discrete 0.033s (30.000 fps)
\t\tSize: Discrete 1280x720
\t\t\tInterval: Discrete 0.017s (60.000 fps)
\t\t\tInterval: Discrete 0.033s (30.000 fps)
\t[1]: 'YUYV' (YUYV 4:2:2)
\t\tSize: Discrete 1920x1080
\t\t\tInterval: Discrete 0.100s (10.000 fps)
"""


class ParseFormatsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.modes = parse_list_formats_ext(FORMATS_EXT)

    def test_parses_formats_resolutions_and_fps(self) -> None:
        self.assertEqual(formats_of(self.modes), ["MJPG", "YUYV"])
        self.assertEqual(resolutions_for(self.modes, "MJPG"), [(1920, 1080), (1280, 720)])
        self.assertEqual(fps_for(self.modes, "MJPG", (1920, 1080)), [60.0, 30.0])
        self.assertEqual(fps_for(self.modes, "YUYV", (1920, 1080)), [10.0])

    def test_mjpeg_is_first_for_display(self) -> None:
        self.assertEqual(self.modes[0].pixel_format, "MJPG")
        self.assertEqual(self.modes[0].resolution_text, "1920 × 1080")

    def test_ffmpeg_input_format_mapping(self) -> None:
        self.assertEqual(ffmpeg_input_format("MJPG"), "mjpeg")
        self.assertEqual(ffmpeg_input_format("YUYV"), "yuyv422")


class ValidateSelectionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.modes = parse_list_formats_ext(FORMATS_EXT)

    def test_supported_selection(self) -> None:
        result = validate_selection(self.modes, "MJPG", 1920, 1080, 30.0)
        self.assertTrue(result.ok)

    def test_unsupported_fps_has_suggestion(self) -> None:
        result = validate_selection(self.modes, "MJPG", 1920, 1080, 120.0)
        self.assertFalse(result.ok)
        self.assertEqual(len(result.suggestions), 1)
        self.assertIn("120 FPS", result.message)

    def test_unsupported_resolution_has_alternatives(self) -> None:
        result = validate_selection(self.modes, "MJPG", 3840, 2160, 30.0)
        self.assertFalse(result.ok)
        self.assertTrue(result.suggestions)

    def test_presets_only_mark_supported_modes(self) -> None:
        presets = {preset.key: preset for preset in build_presets(self.modes)}
        self.assertTrue(presets["fullhd30"].supported)
        self.assertTrue(presets["fullhd60"].supported)
        self.assertTrue(presets["hd60"].supported)
        self.assertTrue(presets["balanced"].supported)
        self.assertTrue(presets["compatibility"].supported)
        limited = parse_list_formats_ext(
            FORMATS_EXT.replace("Interval: Discrete 0.017s (60.000 fps)", "")
        )
        limited_presets = {preset.key: preset for preset in build_presets(limited)}
        self.assertFalse(limited_presets["fullhd60"].supported)


if __name__ == "__main__":
    unittest.main()

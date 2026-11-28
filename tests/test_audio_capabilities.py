"""اختبارات محلل معاملات ALSA والاختيار المرجعي."""

from __future__ import annotations

import unittest

from awadoun_tv_viewer.core.audio_capabilities import (
    AudioCapabilities,
    parse_hw_params,
    validate_audio_selection,
)

HW_PARAMS = """\
Hardware params for device hw:CARD=U0x345f0x2109,DEV=0
    ACCESS:  RW_INTERLEAVED
    FORMAT:  S16_LE S32_LE
    SUBFORMAT:  STD
    RATE: 8000 16000 32000 44100 48000
    CHANNELS: 2
"""


class AudioCapabilitiesTests(unittest.TestCase):
    def test_parses_rates_and_channels(self) -> None:
        rates, channels = parse_hw_params(HW_PARAMS)
        self.assertEqual(rates, (8000, 16000, 32000, 44100, 48000))
        self.assertEqual(channels, (2,))

    def test_validates_against_reported_values(self) -> None:
        caps = AudioCapabilities("hw:2,0", (48000, 44100), (2,), True)
        self.assertTrue(validate_audio_selection(caps, 48000, 2)[0])
        ok, message = validate_audio_selection(caps, 48000, 6)
        self.assertFalse(ok)
        self.assertIn("6", message)

    def test_reference_values_are_marked_unverified(self) -> None:
        caps = AudioCapabilities("hw:0,0", (48000, 44100), (2, 1), False)
        self.assertFalse(caps.verified)
        self.assertIn("48000", caps.rates_text)


if __name__ == "__main__":
    unittest.main()

"""اختبارات بناء أوامر FFmpeg/FFplay دون تشغيل أي عملية."""

from __future__ import annotations

import unittest

from awadoun_tv_viewer.core.ffmpeg_builder import (
    AudioSelection,
    StreamSettings,
    VideoSelection,
    build_audio_capture_command,
    build_audio_test_command,
    build_ffmpeg_command,
    build_ffplay_command,
    build_player_key_command,
    build_video_capture_command,
)

VIDEO = VideoSelection("MJPG", 1920, 1080, 30.0, "/dev/video2")
AUDIO = AudioSelection("hw:CARD=U0x345f0x2109,DEV=0", 48000, 2, True)


class FFmpegCommandTests(unittest.TestCase):
    def test_video_and_audio_command(self) -> None:
        command = build_ffmpeg_command(StreamSettings(VIDEO, AUDIO))
        self.assertEqual(command[0], "ffmpeg")
        self.assertIn("-progress", command)
        self.assertIn("mjpeg", command)
        self.assertIn("1920x1080", command)
        self.assertIn("/dev/video2", command)
        self.assertIn("hw:CARD=U0x345f0x2109,DEV=0", command)
        self.assertIn("pcm_s16le", command)
        self.assertEqual(command[-3:], ["-f", "nut", "-"])
        self.assertLess(command.index("0:v:0"), command.index("1:a:0"))
        self.assertGreater(command.index("-map"), command.index(AUDIO.device_id))
        self.assertLess(command.index("-c:v"), command.index("copy"))

    def test_video_only_command_has_no_alsa_input(self) -> None:
        command = build_ffmpeg_command(
            StreamSettings(VIDEO, AudioSelection("hw:0,0", 48000, 2, False))
        )
        self.assertNotIn("alsa", command)
        self.assertNotIn("1:a:0", command)
        self.assertNotIn("pcm_s16le", command)

    def test_invalid_device_or_value_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            build_ffmpeg_command(
                StreamSettings(
                    VideoSelection("MJPG", 1920, 1080, 30, "/dev/video; rm -rf /"), AUDIO
                )
            )
        with self.assertRaises(ValueError):
            build_ffmpeg_command(
                StreamSettings(
                    VIDEO, AudioSelection("hw:2,0; echo bad", 48000, 2, True)
                )
            )
        with self.assertRaises(ValueError):
            build_ffmpeg_command(StreamSettings(VIDEO, AudioSelection("hw:2,0", 12345, 2)))

    def test_no_shell_string_is_built(self) -> None:
        command = build_ffmpeg_command(StreamSettings(VIDEO, AUDIO))
        self.assertIsInstance(command, list)
        self.assertTrue(all(isinstance(part, str) for part in command))
        self.assertFalse(any(";" in part for part in command))


class InAppPlaybackCommandTests(unittest.TestCase):
    def test_video_frames_go_to_stdout_as_mjpeg(self) -> None:
        command = build_video_capture_command(VIDEO)
        self.assertEqual(command[0], "ffmpeg")
        self.assertIn("image2pipe", command)
        self.assertEqual(command[-3:], ["-f", "image2pipe", "-"])
        self.assertEqual(command[command.index("-c:v") + 1], "copy")
        self.assertNotIn("ffplay", command)
        self.assertNotIn("-window_title", command)

    def test_audio_pcm_goes_to_stdout_without_window(self) -> None:
        command = build_audio_capture_command(AUDIO)
        self.assertEqual(command[0], "ffmpeg")
        self.assertIn("alsa", command)
        self.assertEqual(command[-3:], ["-f", "s16le", "-"])
        self.assertEqual(command[command.index("-c:a") + 1], "pcm_s16le")
        self.assertNotIn("ffplay", command)

    def test_audio_test_has_no_video_window(self) -> None:
        _capture, playback = build_audio_test_command(AUDIO, volume=0)
        self.assertIn("-nodisp", playback)
        self.assertIn("0", playback)
        self.assertNotIn("-window_title", playback)


class FFplayCommandTests(unittest.TestCase):
    def test_low_latency_flags(self) -> None:
        command = build_ffplay_command()
        self.assertIn("nobuffer", command)
        self.assertIn("low_delay", command)
        self.assertIn("-framedrop", command)
        self.assertIn("-fs", build_ffplay_command(fullscreen=True))
        self.assertIn("85", command)

    def test_audio_test_commands_are_structured(self) -> None:
        capture, playback = build_audio_test_command(AUDIO, duration=2)
        self.assertEqual(capture[0], "ffmpeg")
        self.assertIn("alsa", capture)
        self.assertEqual(playback[0], "ffplay")
        self.assertIn("s16le", playback)

    def test_player_key_command(self) -> None:
        command = build_player_key_command(4321)
        self.assertEqual(command[-1], "f")
        self.assertIn("4321", command)


if __name__ == "__main__":
    unittest.main()

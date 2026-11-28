"""اختبارات مسار العرض المدمج دون تشغيل أجهزة حقيقية."""

from __future__ import annotations

import unittest

from awadoun_tv_viewer.core.ffmpeg_builder import (
    AudioSelection,
    StreamSettings,
    VideoSelection,
)
from awadoun_tv_viewer.core.process_manager import (
    PlaybackWorker,
    extract_jpeg_frames,
)

SETTINGS = StreamSettings(
    video=VideoSelection("MJPG", 640, 480, 30, "/dev/video2"),
    audio=AudioSelection("hw:2,0", 48000, 2, True),
    volume=85,
)


class FrameExtractionTests(unittest.TestCase):
    def test_extracts_complete_frames_and_keeps_partial_data(self) -> None:
        first = b"\xff\xd8" + b"aaa" + b"\xff\xd9"
        second = b"\xff\xd8" + b"bbb" + b"\xff\xd9"
        partial = b"\xff\xd8" + b"ccc"
        buffer = bytearray(b"junk" + first + second + partial)
        frames = extract_jpeg_frames(buffer)
        self.assertEqual(frames, [first, second])
        self.assertEqual(bytes(buffer), partial)

    def test_ignores_noise_before_first_frame(self) -> None:
        frame = b"\xff\xd8body\xff\xd9"
        buffer = bytearray(b"\x00\x01" + frame)
        self.assertEqual(extract_jpeg_frames(buffer), [frame])
        self.assertEqual(buffer, bytearray())

    def test_restarts_on_duplicate_soi_inside_a_frame(self) -> None:
        junk_start = b"\xff\xd8aaa"
        valid = b"\xff\xd8bbb\xff\xd9"
        partial = b"\xff\xd8ccc"
        buffer = bytearray(junk_start + valid + partial)
        self.assertEqual(extract_jpeg_frames(buffer), [valid])
        self.assertEqual(bytes(buffer), partial)

    def test_keeps_partial_frame_without_eoi(self) -> None:
        partial = b"\xff\xd8ccc"
        buffer = bytearray(b"junk" + partial)
        self.assertEqual(extract_jpeg_frames(buffer), [])
        self.assertEqual(bytes(buffer), partial)


class WorkerControlTests(unittest.TestCase):
    def _worker(self) -> PlaybackWorker:
        return PlaybackWorker(SETTINGS, ["ffmpeg"], ["ffmpeg"], "/dev/video2")

    def test_request_stop_is_immediate_and_not_queued(self) -> None:
        worker = self._worker()
        self.assertFalse(worker._stop_event.is_set())
        worker.request_stop()
        self.assertTrue(worker._stop_event.is_set())

    def test_request_volume_is_clamped_for_later_application(self) -> None:
        worker = self._worker()
        worker.request_volume(150)
        self.assertEqual(worker._pending_volume, 100)
        worker.request_volume(-5)
        self.assertEqual(worker._pending_volume, 0)
        worker._apply_pending_volume()
        self.assertIsNone(worker._pending_volume)
        self.assertEqual(worker._volume, 0.0)


if __name__ == "__main__":
    unittest.main()

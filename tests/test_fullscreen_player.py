"""اختبارات زر التشغيل بملء الشاشة وعرض الإطارات داخله."""

from __future__ import annotations

import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, Qt  # noqa: E402
from PySide6.QtGui import QColor, QImage, QKeyEvent  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from awadoun_tv_viewer.ui.fullscreen_player import FullscreenPlayer  # noqa: E402
from awadoun_tv_viewer.ui.playback_controls import PlaybackControls  # noqa: E402

app = QApplication.instance() or QApplication([])


class PlaybackControlsTests(unittest.TestCase):
    def test_fullscreen_start_button_emits_its_own_signal(self) -> None:
        controls = PlaybackControls()
        fired: list[bool] = []
        controls.startFullscreenClicked.connect(lambda: fired.append(True))
        controls.fullscreen_play_button.click()
        self.assertEqual(fired, [True])

    def test_running_state_controls_both_start_buttons(self) -> None:
        controls = PlaybackControls()
        controls.set_running(True)
        self.assertFalse(controls.start_button.isEnabled())
        self.assertFalse(controls.fullscreen_play_button.isEnabled())
        self.assertTrue(controls.stop_button.isEnabled())

    def test_mute_button_updates_text_and_icon(self) -> None:
        controls = PlaybackControls()
        controls.set_muted(True)
        self.assertEqual(controls.mute_button.text().strip(), "تشغيل الصوت")
        self.assertFalse(controls.mute_button.icon().isNull())


class FullscreenPlayerTests(unittest.TestCase):
    def test_frame_is_displayed_in_the_overlay_surface(self) -> None:
        player = FullscreenPlayer()
        self.assertIs(player.stack.currentWidget(), player.waiting)
        image = QImage(4, 4, QImage.Format.Format_RGB32)
        image.fill(QColor("#22C55E"))
        player.video_surface.setFrame(image)
        player.mark_frame()
        # mark_frame يعرض السطح فقط أثناء الظهور؛ محاكاة الظهور بجعل الـ widget مرئيًا.
        player.show()
        player.mark_frame()
        self.assertTrue(player.video_surface.has_frame)
        self.assertIs(player.stack.currentWidget(), player.video_surface)
        player.hide()

    def test_escape_requests_back(self) -> None:
        player = FullscreenPlayer()
        fired: list[bool] = []
        player.backRequested.connect(lambda: fired.append(True))
        event = QKeyEvent(
            QEvent.Type.KeyPress, Qt.Key.Key_Escape, Qt.KeyboardModifier.NoModifier
        )
        QApplication.sendEvent(player, event)
        self.assertEqual(fired, [True])


if __name__ == "__main__":
    unittest.main()

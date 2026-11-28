"""النافذة الرئيسية: شريط تنقل ثابت، ثلاث شاشات، وشريط حالة حيّ."""

from __future__ import annotations

import os
from dataclasses import replace

from PySide6.QtCore import QSize, Qt, QTimer, Slot
from PySide6.QtWidgets import (
    QDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QScrollArea,
    QSlider,
    QStackedLayout,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .. import __version__
from ..config.settings import AppSettings, SettingsStore
from ..core.audio_capabilities import validate_audio_selection
from ..core.diagnostics import collect_report
from ..core.ffmpeg_builder import AudioSelection, StreamSettings, VideoSelection
from ..core.process_manager import PlaybackManager, friendly_error
from ..core.video_capabilities import (
    build_presets,
    format_fps,
    validate_selection,
)
from .device_panel import DevicePanel
from .diagnostics_window import DiagnosticsPage
from .fullscreen_player import FullscreenPlayer
from .playback_controls import PlaybackControls, StreamInfoStrip
from .quality_panel import QualityPanel
from .settings_window import SettingsPage
from .video_surface import VideoSurface
from .widgets import (
    ICON_COLOR_ON_ACCENT,
    card,
    icon_label,
    mono_label,
    player_icon,
    status_badge,
    title_label,
)
from .workers import ScanResult, run_scan_in_thread


class MainWindow(QMainWindow):
    """واجهة RTL عربية مبنية من مرجع Stitch، بلا متصفح مدمج."""

    def __init__(self, store: SettingsStore, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.store = store
        self.settings: AppSettings = store.load()
        self._muted = False
        self._pre_mute_volume = self.settings.volume
        self.video_devices: list = []
        self.audio_devices: list = []
        self.modes: list = []
        self.audio_capabilities = None
        self.tools: list = []
        self.frames_received = 0
        self.errors: list[str] = []
        self._scan_thread = None
        self._scan_worker = None
        self.manager = PlaybackManager(self)
        self.setWindowTitle("Awadoun TV Viewer")
        self.setMinimumSize(1080, 720)
        self._build_ui()
        self._connect_signals()
        self._update_info_strip()
        self.start_scan()
        self._hotplug_timer = QTimer(self)
        self._hotplug_timer.setInterval(5000)
        self._hotplug_timer.timeout.connect(self._check_hotplug)
        self._hotplug_timer.start()
        self._report_timer = QTimer(self)
        self._report_timer.setSingleShot(True)
        self._report_timer.timeout.connect(self._refresh_report)

    # ---------- construction ----------
    def _build_ui(self) -> None:
        root = QWidget()
        root.setObjectName("root")
        root.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        outer.addWidget(self._build_header())
        self.stack = QStackedWidget()
        self.viewer_page = self._build_viewer_page()
        self.settings_page = SettingsPage()
        self.diagnostics_page = DiagnosticsPage()
        self.stack.addWidget(self.viewer_page)
        self.stack.addWidget(self.settings_page)
        self.stack.addWidget(self.diagnostics_page)
        outer.addWidget(self.stack, 1)
        outer.addWidget(self._build_footer())
        self.setCentralWidget(root)
        self.fullscreen_player = FullscreenPlayer(self)

    def _brand_widget(self) -> QWidget:
        widget = QWidget()
        layout = QHBoxLayout(widget)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(12)
        icon = QLabel()
        icon.setPixmap(player_icon("play", 20, ICON_COLOR_ON_ACCENT).pixmap(QSize(20, 20)))
        icon.setFixedSize(36, 36)
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon.setStyleSheet(
            "background: #0A66FF; color: #FFFFFF; border-radius: 12px;"
        )
        layout.addWidget(icon)
        names = QVBoxLayout()
        names.setSpacing(0)
        title = title_label("Awadoun TV Viewer", "brand")
        title.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        subtitle = title_label("HDMI Capture Player for Linux", "brand-sub")
        subtitle.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        names.addWidget(title)
        names.addWidget(subtitle)
        layout.addLayout(names)
        return widget

    def _build_header(self) -> QWidget:
        header = QWidget()
        header.setProperty("role", "header")
        layout = QHBoxLayout(header)
        layout.setContentsMargins(8, 4, 16, 4)
        layout.setSpacing(8)
        layout.addWidget(self._brand_widget())
        layout.addStretch(1)
        self.nav_buttons: dict[int, QPushButton] = {}
        self._nav_icon_names = ("monitor", "settings", "diagnostics")
        for index, (icon_name, text) in enumerate(
            (
                ("monitor", "مشاهدة"),
                ("settings", "الإعدادات"),
                ("diagnostics", "التشخيص"),
            )
        ):
            active = index == 0
            button = QPushButton(f"  {text}")
            button.setIcon(
                player_icon(
                    icon_name,
                    18,
                    ICON_COLOR_ON_ACCENT if active else "#C2C6D8",
                )
            )
            button.setProperty("variant", "nav-active" if active else "nav")
            button.clicked.connect(lambda _checked=False, i=index: self._show_page(i))
            self.nav_buttons[index] = button
            layout.addWidget(button)
        about = QPushButton("  حول")
        about.setIcon(player_icon("info", 18, "#C2C6D8"))
        about.clicked.connect(self._show_about)
        layout.addWidget(about)
        return header

    def _build_viewer_page(self) -> QWidget:
        page = QWidget()
        page_layout = QVBoxLayout(page)
        page_layout.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        content = QWidget()
        grid = QGridLayout(content)
        grid.setContentsMargins(16, 16, 16, 16)
        grid.setSpacing(16)

        left = QVBoxLayout()
        left.setSpacing(12)
        self.device_panel = DevicePanel()
        self.quality_panel = QualityPanel()
        left.addWidget(self.device_panel)
        left.addWidget(self.quality_panel)
        left.addStretch(1)

        right = QVBoxLayout()
        right.setSpacing(12)
        viewport, viewport_layout = card("viewport")
        viewport.setMinimumHeight(260)
        self.live_badge = status_badge("LIVE · مباشر", "live")
        self.live_badge.hide()
        self.viewport_notice = title_label(
            "سيظهر البث المباشر داخل هذه المساحة عند بدء التشغيل.\n"
            "لا تُعرض صورة ثابتة على أنها بث حي.",
            "muted",
        )
        self.viewport_notice.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.viewport_notice.setWordWrap(True)
        self.video_surface = VideoSurface()

        self.video_stack = QStackedLayout()
        self.video_stack.addWidget(self.viewport_notice)
        self.video_stack.addWidget(self.video_surface)
        self.video_stack.setCurrentWidget(self.viewport_notice)

        viewport_layout.addWidget(self.live_badge, 0, Qt.AlignmentFlag.AlignLeft)
        viewport_layout.addLayout(self.video_stack, 1)
        right.addWidget(viewport)

        self.info_strip = StreamInfoStrip()
        right.addWidget(self.info_strip)
        self.controls = PlaybackControls()
        right.addWidget(self.controls)
        right.addStretch(1)

        grid.addLayout(left, 0, 0)
        grid.addLayout(right, 0, 1)
        grid.setColumnStretch(0, 4)
        grid.setColumnStretch(1, 8)
        scroll.setWidget(content)
        page_layout.addWidget(scroll)
        return page

    def _build_footer(self) -> QWidget:
        footer = QWidget()
        footer.setProperty("role", "footer")
        layout = QHBoxLayout(footer)
        layout.setContentsMargins(16, 8, 16, 8)
        layout.setSpacing(16)
        self.status_dot = QLabel("●")
        self.status_dot.setFixedWidth(14)
        self.status_dot.setStyleSheet("color: #22C55E; font-size: 14px;")
        self.status_text = title_label("جارٍ فحص الأجهزة...", "small")
        layout.addWidget(self.status_dot)
        layout.addWidget(self.status_text, 1)
        self.stream_summary = mono_label("—")
        layout.addWidget(self.stream_summary)
        self.volume_icon = icon_label("volume", 18)
        layout.addWidget(self.volume_icon)
        self.volume_slider = QSlider(Qt.Orientation.Horizontal)
        self.volume_slider.setRange(0, 100)
        self.volume_slider.setValue(self.settings.volume)
        self.volume_slider.setFixedWidth(110)
        self.volume_value = mono_label(f"{self.settings.volume}%")
        self.volume_value.setFixedWidth(42)
        layout.addWidget(self.volume_slider)
        layout.addWidget(self.volume_value)
        return footer

    # ---------- signals ----------
    def _connect_signals(self) -> None:
        self.device_panel.refreshRequested.connect(self.start_scan)
        self.device_panel.videoChanged.connect(self._on_video_selected)
        self.device_panel.audioChanged.connect(self._on_audio_selected)
        self.device_panel.audioEnabledChanged.connect(self._on_audio_toggle)
        self.quality_panel.selectionChanged.connect(self._on_quality_changed)
        self.quality_panel.presetSelected.connect(self._on_preset_selected)
        self.controls.startClicked.connect(self._start_playback)
        self.controls.startFullscreenClicked.connect(self._start_fullscreen_playback)
        self.controls.stopClicked.connect(self._stop_playback)
        self.controls.fullscreenClicked.connect(self._toggle_fullscreen)
        self.controls.muteClicked.connect(self._toggle_mute)
        self.fullscreen_player.backRequested.connect(self._exit_video_fullscreen)
        self.fullscreen_player.stopRequested.connect(self._stop_playback)
        self.fullscreen_player.muteRequested.connect(self._toggle_mute)
        self.controls.audioTestClicked.connect(self._test_audio)
        self.controls.diagnosticsClicked.connect(lambda: self._show_page(2))
        self.controls.refreshClicked.connect(self.start_scan)
        self.diagnostics_page.recheckRequested.connect(self.start_scan)
        self.diagnostics_page.backRequested.connect(lambda: self._show_page(0))
        self.settings_page.saved.connect(self._save_settings)
        self.settings_page.defaultsRequested.connect(self._restore_defaults)
        self.volume_slider.valueChanged.connect(self._on_volume_slider_changed)
        self.volume_slider.sliderReleased.connect(self._on_volume_changed)

        self.manager.state_changed.connect(self._on_state_changed)
        self.manager.log_line.connect(self.diagnostics_page.append_log)
        self.manager.log_line.connect(self._on_log)
        self.manager.frames_received.connect(self._on_frames)
        self.manager.frame_ready.connect(self.video_surface.setFrame)
        self.manager.frame_ready.connect(self.fullscreen_player.video_surface.setFrame)
        self.manager.error_occurred.connect(self._on_error)
        self.manager.audio_test_finished.connect(self._set_status)

    # ---------- navigation ----------
    @Slot()
    def _show_page(self, index: int) -> None:
        self.stack.setCurrentIndex(index)
        for key, button in self.nav_buttons.items():
            active = key == index
            button.setProperty("variant", "nav-active" if active else "nav")
            button.setIcon(
                player_icon(
                    self._nav_icon_names[key],
                    18,
                    ICON_COLOR_ON_ACCENT if active else "#C2C6D8",
                )
            )
            style = button.style()
            style.unpolish(button)
            style.polish(button)
            button.update()
        if index == 2:
            self.diagnostics_page.set_report(self._current_report())

    @Slot()
    def _show_about(self) -> None:
        dialog = QDialog(self)
        dialog.setWindowTitle("حول — Awadoun TV Viewer")
        dialog.setMinimumWidth(420)
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(12)
        layout.addWidget(title_label("Awadoun TV Viewer", "headline"))
        layout.addWidget(
            title_label(
                "مشغّل التقاط HDMI مباشر لنظام لينكس (V4L2 / ALSA / FFmpeg + Qt) "
                "لعرض إشارة الكاميرات والهواتف وأجهزة الألعاب بأقل تأخير ممكن.",
                "body",
            )
        )
        version = mono_label(f"الإصدار: {__version__} (Linux x86_64)")
        backend = mono_label("الخلفية: V4L2 + ALSA + FFmpeg + Qt")
        layout.addWidget(version)
        layout.addWidget(backend)
        close = QPushButton("إغلاق")
        close.clicked.connect(dialog.accept)
        layout.addWidget(close)
        dialog.exec()

    # ---------- scanning ----------
    @Slot()
    def start_scan(self) -> None:
        if self._scan_thread is not None and self._scan_thread.isRunning():
            return
        self.settings = self.store.load()
        self._set_status("جارٍ فحص الأجهزة وإمكانياتها...")
        worker, thread = run_scan_in_thread(
            self,
            self.device_panel.video_device or self.settings.video_device,
            self.device_panel.audio_device or self.settings.audio_device,
            self._on_scan_finished,
            self._on_scan_failed,
        )
        # يجب الإبقاء على مرجع Python للعامل مع الخيط؛ وإلا يُجمع العامل
        # ويفقد started slotه، فيبقى الخيط يعمل بلا نهاية.
        self._scan_worker = worker
        self._scan_thread = thread

    @Slot(object)
    def _on_scan_finished(self, result: ScanResult) -> None:
        self.video_devices = result.video_devices
        self.audio_devices = result.audio_devices
        self.modes = result.modes
        self.audio_capabilities = result.audio_capabilities
        self.tools = result.tools
        self.settings = self.store.load()

        self.device_panel.set_video_devices(self.video_devices, self.settings.video_device)
        self.device_panel.set_audio_devices(self.audio_devices, self.settings.audio_device)
        self.device_panel.set_video_status(
            "مكتشف" if self.video_devices else "غير مكتشف",
            "ok" if self.video_devices else "error",
        )
        self.device_panel.set_audio_status(
            "مكتشف" if self.audio_devices else "غير متوفر",
            "ok" if self.audio_devices else "warn",
        )

        selection = (
            self.settings.pixel_format,
            self.settings.width,
            self.settings.height,
            self.settings.fps,
        )
        fmt, width, height, fps = self.quality_panel.selection()
        if fmt and width and height:
            selection = (fmt, width, height, fps)
        self.quality_panel.set_modes(self.modes, selection)
        self.quality_panel.set_presets(build_presets(self.modes))
        checked = validate_selection(self.modes, *selection)
        suggestion = ""
        if not checked.ok and self.modes:
            first = self.modes[0]
            suggestion = f" البديل المدعوم: {first.label}."
        self.quality_panel.set_notice(checked.message + suggestion)

        self.settings_page.set_video_devices(self.video_devices, self.settings.video_device)
        self.settings_page.set_audio_devices(self.audio_devices, self.settings.audio_device)
        self.settings_page.set_quality_options(self.modes, self.audio_capabilities, selection)
        self.settings_page.set_values(self.settings)

        notes = list(result.notes)
        if notes:
            self._set_status(notes[0], "warn")
        else:
            self._set_status(
                f"جاهز — {len(self.video_devices)} جهاز فيديو، "
                f"{len(self.audio_devices)} مدخل صوت مكتشف."
            )
        self._update_info_strip()
        self.diagnostics_page.set_report(self._current_report())
        self._scan_worker = None
        self._scan_thread = None

    @Slot(str)
    def _on_scan_failed(self, message: str) -> None:
        self._on_error(f"فشل فحص الأجهزة: {message}")
        self._scan_worker = None
        self._scan_thread = None

    @Slot()
    def _check_hotplug(self) -> None:
        if self.manager.is_running:
            return  # عامل التشغيل يراقب اختفاء عقدة الفيديو بنفسه
        if any(not os.path.exists(device.path) for device in self.video_devices):
            self.start_scan()

    # ---------- settings/selection ----------
    @Slot(str)
    def _on_video_selected(self, path: str) -> None:
        if not path:
            return
        self.settings = self.store.update(video_device=path)
        self.start_scan()

    @Slot(str)
    def _on_audio_selected(self, device_id: str) -> None:
        if not device_id:
            return
        self.settings = self.store.update(audio_device=device_id)
        self.start_scan()

    @Slot(bool)
    def _on_audio_toggle(self, enabled: bool) -> None:
        self.settings = self.store.update(audio_enabled=enabled)
        self._set_status("تم تفعيل التقاط الصوت." if enabled else "سيُشغّل الفيديو دون صوت.")
        self._update_info_strip()

    @Slot()
    def _on_quality_changed(self) -> None:
        fmt, width, height, fps = self.quality_panel.selection()
        checked = validate_selection(self.modes, fmt, width, height, fps)
        if not checked.ok:
            self.quality_panel.set_notice(checked.message)
        self._update_info_strip()

    @Slot(str)
    def _on_preset_selected(self, preset: str) -> None:
        self.settings = self.store.update(preset=preset)

    @Slot(object)
    def _save_settings(self, values: AppSettings) -> None:
        self.settings = replace(
            values,
            audio_enabled=self.settings.audio_enabled,
            volume=self.settings.volume,
            fullscreen=self.settings.fullscreen,
            preset=self.settings.preset,
        )
        self.store.save(self.settings)
        self.device_panel.set_audio_enabled(self.settings.audio_enabled)
        self.settings_page.set_values(self.settings)
        self.quality_panel.set_selection(
            self.settings.pixel_format,
            self.settings.width,
            self.settings.height,
            self.settings.fps,
        )
        self._update_info_strip()
        self._set_status("تم حفظ الإعدادات.")

    @Slot()
    def _restore_defaults(self) -> None:
        defaults = replace(
            AppSettings(),
            video_device=self.settings.video_device,
            audio_device=self.settings.audio_device,
        )
        self.settings_page.set_values(defaults)
        self._set_status("تمت استعادة القيم الافتراضية في النموذج؛ اضغط حفظ لتثبيتها.")

    @Slot(int)
    def _on_volume_slider_changed(self, value: int) -> None:
        self.volume_value.setText(f"{value}%")
        if value > 0 and self._muted:
            self._muted = False
            self.controls.set_muted(False)
            self.fullscreen_player.set_muted(False)
            self.volume_icon.setPixmap(player_icon("volume", 18).pixmap(QSize(18, 18)))
        if value > 0:
            self._pre_mute_volume = value
        if self.manager.is_running:
            self.manager.set_volume(0 if self._muted else value)

    @Slot()
    def _on_volume_changed(self) -> None:
        value = self.volume_slider.value()
        self.settings = self.store.update(volume=value)
        if value > 0:
            self._pre_mute_volume = value
        self._set_status(f"مستوى الصوت {value}% — يُطبّق فورًا أثناء البث.")

    def _update_info_strip(self) -> None:
        fmt, width, height, fps = self.quality_panel.selection()
        audio_text = "Stereo · 48 kHz"
        if self.settings.audio_enabled:
            audio_text = (
                f"{self.settings.channels} ch · {self.settings.sample_rate // 1000} kHz"
            )
        else:
            audio_text = "معطّل"
        self.info_strip.set_info(
            resolution=f"{width} × {height}",
            fps=format_fps(fps),
            video_format=fmt,
            audio=audio_text,
            video_device=self.device_panel.video_device or "—",
            audio_device=self.device_panel.audio_device if self.settings.audio_enabled else "—",
        )
        self.stream_summary.setText(
            f"{width}x{height} | {format_fps(fps)} | {fmt} | {audio_text}"
        )

    # ---------- playback ----------
    @Slot()
    def _start_fullscreen_playback(self) -> None:
        """تشغيل الفيديو بملء الشاشة داخل التطبيق من الضغطة الأولى."""
        self._start_playback(fullscreen=True)

    @Slot()
    def _start_playback(self, fullscreen: bool = False) -> None:
        fmt, width, height, fps = self.quality_panel.selection()
        checked = validate_selection(self.modes, fmt, width, height, fps)
        if not checked.ok:
            self._on_error(checked.message)
            self.quality_panel.set_notice(checked.message)
            return
        video_path = self.device_panel.video_device
        if not video_path:
            self._on_error("لا يوجد جهاز فيديو محدد؛ حدّث الأجهزة أولًا.")
            return
        audio_id = self.device_panel.audio_device
        audio_enabled = self.device_panel.audio_enabled
        if audio_enabled and not audio_id:
            self._on_error("لا يوجد مدخل صوت محدد؛ يمكن التشغيل بالفيديو فقط.")
            return

        settings = replace(
            self.store.load(),
            video_device=video_path,
            audio_device=audio_id,
            audio_enabled=audio_enabled,
            pixel_format=fmt,
            width=width,
            height=height,
            fps=fps,
            preset=self.quality_panel.active_preset,
        )
        if audio_enabled and self.audio_capabilities is not None:
            ok, message = validate_audio_selection(
                self.audio_capabilities, settings.sample_rate, settings.channels
            )
            if not ok:
                self._on_error(message)
                return
        self.store.save(settings)
        self.settings = settings
        stream = StreamSettings(
            video=VideoSelection(fmt, width, height, fps, video_path),
            audio=AudioSelection(audio_id, settings.sample_rate, settings.channels, audio_enabled),
            fullscreen=settings.fullscreen,
            low_latency=settings.low_latency,
            framedrop=settings.framedrop,
            volume=0 if self._muted else settings.volume,
        )
        if self.manager.start(stream):
            self.frames_received = 0
            self.live_badge.hide()
            self.video_surface.clearFrame()
            self.video_stack.setCurrentWidget(self.viewport_notice)
            self.device_panel.set_video_status("جارٍ البدء", "warn")
            self.fullscreen_player.set_muted(self._muted)
            if fullscreen:
                self.fullscreen_player.showPlayer()
            self._set_status("جارٍ بدء الالتقاط وعرض الإطارات داخل التطبيق...")

    @Slot()
    def _stop_playback(self) -> None:
        self.manager.stop()
        self.fullscreen_player.hidePlayer()
        self.live_badge.hide()
        self.video_surface.clearFrame()
        self.video_stack.setCurrentWidget(self.viewport_notice)
        self.device_panel.set_video_status("متوقف", "warn")
        self._set_status("توقف التشغيل؛ العمليات الفرعية أُغلقت.")

    @Slot()
    def _toggle_fullscreen(self) -> None:
        """ملء الشاشة للتطبيق نفسه مع بقاء الفيديو داخل الواجهة."""
        if self.isFullScreen():
            self.showNormal()
        else:
            self.showFullScreen()

    @Slot()
    def _exit_video_fullscreen(self) -> None:
        """الخروج من عرض الفيديو الكامل مع إبقاء البث والصوت شغالين."""
        self.fullscreen_player.hidePlayer()
        self._set_status("تم الرجوع للنافذة؛ البث مستمر.")

    @Slot()
    def _toggle_mute(self) -> None:
        """كتم/تشغيل صوت QAudioSink فورًا دون لمس إعداد الحفظ."""
        self._muted = not self._muted
        self.controls.set_muted(self._muted)
        self.fullscreen_player.set_muted(self._muted)
        self.volume_icon.setPixmap(
            player_icon(
                "volume-muted" if self._muted else "volume", 18
            ).pixmap(QSize(18, 18))
        )
        self.manager.set_volume(0 if self._muted else self.settings.volume)
        self._set_status("الصوت مكتوم." if self._muted else "تمت استعادة الصوت.")

    @Slot()
    def _test_audio(self) -> None:
        audio_id = self.device_panel.audio_device
        if not audio_id:
            self._on_error("لا يوجد مدخل صوت لاختباره.")
            return
        settings = self.store.load()
        self._set_status("جارٍ اختبار الصوت...")
        self.manager.test_audio(
            AudioSelection(audio_id, settings.sample_rate, settings.channels, True),
            volume=0 if self._muted else settings.volume,
        )

    # ---------- playback feedback ----------
    @Slot(str)
    def _on_state_changed(self, state: str) -> None:
        self.controls.set_running(state in ("starting", "running"))
        if state == "running":
            self.device_panel.set_video_status("عملية التشغيل نشطة", "ok")
        elif state == "stopped":
            self.fullscreen_player.hidePlayer()
            self.live_badge.hide()
            self.video_surface.clearFrame()
            self.video_stack.setCurrentWidget(self.viewport_notice)

    @Slot(int)
    def _on_frames(self, count: int) -> None:
        self.frames_received = max(self.frames_received, count)
        if count > 0:
            self.fullscreen_player.mark_frame()
            if self.video_stack.currentWidget() is not self.video_surface:
                self.video_stack.setCurrentWidget(self.video_surface)
            if self.live_badge.isHidden():
                self.live_badge.show()
                self.device_panel.set_video_status("تُستلم إطارات فعلية", "ok")
                self._set_status("تُستلم إطارات الفيديو الفعلية؛ الصورة داخل مساحة المشاهدة.")
        if self.stack.currentIndex() == 2 and not self._report_timer.isActive():
            self._report_timer.start(1000)

    @Slot(str)
    def _on_error(self, message: str) -> None:
        self.errors.append(message)
        self.errors = self.errors[-20:]
        self.fullscreen_player.hidePlayer()
        self._set_status(message, "error")
        self.diagnostics_page.append_log(f"[ERROR] {message}")
        self.status_dot.setStyleSheet("color: #FFB4AB; font-size: 14px;")

    @Slot(str)
    def _on_log(self, line: str) -> None:
        if "error" in line.lower() and self.status_text.text() == "جارٍ فحص الأجهزة...":
            self._set_status(friendly_error(line), "error")

    @Slot(str)
    def _set_status(self, text: str, kind: str = "ok") -> None:
        self.status_text.setText(text)
        colors = {"ok": "#22C55E", "warn": "#F59E0B", "error": "#FFB4AB"}
        self.status_dot.setStyleSheet(
            f"color: {colors.get(kind, '#22C55E')}; font-size: 14px;"
        )

    @Slot()
    def _refresh_report(self) -> None:
        if self.stack.currentIndex() == 2:
            self.diagnostics_page.set_report(self._current_report())

    def _current_report(self) -> object:
        return collect_report(
            self.video_devices,
            self.audio_devices,
            self.modes,
            {
                "quality": f"{self.quality_panel.selection()[0]} "
                f"{self.quality_panel.selection()[1]}x{self.quality_panel.selection()[2]} "
                f"@ {format_fps(self.quality_panel.selection()[3])}",
                "video": self.device_panel.video_device,
                "audio": self.device_panel.audio_device,
            },
            {  # type: ignore[arg-type]
                "stopped": "متوقف",
                "starting": "جارٍ البدء",
                "running": f"تعمل (PID {self.manager.pid})",
                "error": "خطأ",
            }[self.manager.state],
            self.frames_received,
            self.audio_capabilities,
            self.errors,
        )

    def shutdown(self) -> None:
        """إيقاف آمن لكل خيوط العملية قبل خروج Qt."""
        if self._scan_worker is not None:
            self._scan_worker.stop()
        if self._scan_thread is not None and self._scan_thread.isRunning():
            self._scan_thread.quit()
            if not self._scan_thread.wait(3000):
                self._scan_thread.wait(3000)
        self.manager.stop()
        self.manager.stop_audio_test()
        self.fullscreen_player.hidePlayer()
        self._hotplug_timer.stop()
        self._report_timer.stop()

    def closeEvent(self, event: object) -> None:  # noqa: N802 - Qt API
        self.shutdown()
        self.store.update(
            video_device=self.device_panel.video_device,
            audio_device=self.device_panel.audio_device,
            audio_enabled=self.device_panel.audio_enabled,
        )
        super().closeEvent(event)  # type: ignore[arg-type]

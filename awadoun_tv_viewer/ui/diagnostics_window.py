"""صفحة التشخيص: تحقّق منفصل لكل مرحلة من مراحل وصول الإشارة."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..core.diagnostics import DiagnosticReport, ToolStatus
from .widgets import (
    ICON_COLOR_ON_ACCENT,
    card,
    header_row,
    mono_label,
    player_icon,
    status_badge,
    title_label,
)


class DiagnosticsPage(QWidget):
    """عرض تقرير حقيقي من الأدوات والأجهزة وعدّاد الإطارات."""

    recheckRequested = Signal()
    backRequested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 24, 24, 24)
        root.setSpacing(16)

        header = QHBoxLayout()
        text = QVBoxLayout()
        text.setSpacing(4)
        text.addWidget(title_label("تشخيص النظام وأجهزة الالتقاط", "headline"))
        text.addWidget(
            title_label(
                "فحص منفصل لاتصال بطاقة USB، وفتح أجهزة V4L2 و ALSA، وإطارات HDMI الفعلية.",
                "body",
            )
        )
        header.addLayout(text, 1)
        recheck = QPushButton("  إعادة الفحص")
        recheck.setIcon(player_icon("refresh", 16, ICON_COLOR_ON_ACCENT))
        recheck.setProperty("variant", "primary")
        recheck.clicked.connect(self.recheckRequested.emit)
        header.addWidget(recheck)
        back = QPushButton("  العودة للمشاهدة")
        back.setIcon(player_icon("back", 16))
        back.clicked.connect(self.backRequested.emit)
        header.addWidget(back)
        root.addLayout(header)

        self.check_cards: dict[str, tuple[QLabel, QLabel]] = {}
        checks = (
            ("usb", "usb", "1. بطاقة التقاط USB"),
            ("v4l2", "camera", "2. جهاز فيديو V4L2"),
            ("frames", "video-file", "3. إطارات HDMI الواردة"),
            ("alsa", "mic", "4. التقاط الصوت ALSA"),
        )
        check_grid = QGridLayout()
        check_grid.setSpacing(12)
        for index, (key, icon_name, label) in enumerate(checks):
            frame, layout = card()
            row, _ = header_row(icon_name, label)
            badge = status_badge("لم يُفحص", "idle")
            row.addWidget(badge)
            layout.addLayout(row)
            detail = mono_label("—")
            detail.setWordWrap(True)
            layout.addWidget(detail)
            self.check_cards[key] = (badge, detail)
            check_grid.addWidget(frame, 0, index)
        root.addLayout(check_grid)

        columns = QGridLayout()
        columns.setSpacing(16)

        self.tools_frame, tools_layout = card()
        tools_header, _ = header_row("tools", "حالة الأدوات والأجهزة المكتشفة")
        tools_layout.addLayout(tools_header)
        self.tools_rows = QVBoxLayout()
        self.tools_rows.setSpacing(6)
        tools_layout.addLayout(self.tools_rows)
        columns.addWidget(self.tools_frame, 0, 0)

        self.modes_frame, modes_layout = card()
        modes_header, _ = header_row("list", "الدقات ومعدلات الإطارات المدعومة")
        modes_layout.addLayout(modes_header)
        self.modes_table = QTableWidget(0, 3)
        self.modes_table.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.modes_table.setHorizontalHeaderLabels(
            ["الصيغة", "الدقة", "معدلات الإطارات المدعومة"]
        )
        self.modes_table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Stretch
        )
        self.modes_table.verticalHeader().setVisible(False)
        self.modes_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.modes_table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        modes_layout.addWidget(self.modes_table)
        self.notes = title_label("", "small")
        self.notes.setWordWrap(True)
        modes_layout.addWidget(self.notes)
        columns.addWidget(self.modes_frame, 0, 1)
        root.addLayout(columns)

        log_frame, log_layout = card()
        log_header, _ = header_row("document", "سجل الأحداث والأخطاء الأخيرة")
        log_layout.addLayout(log_header)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumHeight(180)
        log_layout.addWidget(self.log)
        root.addWidget(log_frame)
        root.addStretch(1)

    # ---------- report ----------
    def set_report(self, report: DiagnosticReport) -> None:
        video_count = len(report.video_devices)
        audio_count = len(report.audio_devices)
        usb_badge, usb_detail = self.check_cards["usb"]
        self._set_badge(usb_badge, "مكتشفة" if video_count else "غير مكتشفة", "ok" if video_count else "error")
        usb_detail.setText(
            ", ".join(device.bus_info or device.path for device in report.video_devices[:3])
            or "لا يوجد جهاز التقاط"
        )

        v4l2_badge, v4l2_detail = self.check_cards["v4l2"]
        self._set_badge(v4l2_badge, "قابل للالتقاط" if video_count else "غير متاح", "ok" if video_count else "error")
        blocked = [device.note for device in report.video_devices if device.note]
        v4l2_detail.setText(
            ", ".join(device.path for device in report.video_devices[:3]) or "—"
        )
        if blocked:
            v4l2_detail.setText(f"{v4l2_detail.text()}\n{blocked[0]}")

        frames_badge, frames_detail = self.check_cards["frames"]
        has_frames = report.frames_received > 0
        self._set_badge(
            frames_badge,
            "تُستلم فعلياً" if has_frames else "لم تُستلم بعد",
            "ok" if has_frames else "warn",
        )
        frames_detail.setText(
            f"{report.frames_received} إطار" if has_frames else "لا يُعرض مؤشر مباشر دون إطارات"
        )

        alsa_badge, alsa_detail = self.check_cards["alsa"]
        self._set_badge(alsa_badge, "مكتشف" if audio_count else "غير متوفر", "ok" if audio_count else "warn")
        alsa_detail.setText(
            ", ".join(f"{device.id}" for device in report.audio_devices[:3]) or "—"
        )

        while self.tools_rows.count():
            item = self.tools_rows.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        rows: list[tuple[str, str, ToolStatus | None]] = [
            (tool.name, tool.version, tool) for tool in report.tools
        ]
        rows += [
            ("حالة عملية التشغيل", report.process_state, None),
            ("الجودة المختارة", report.selected.get("quality", "—"), None),
            ("مدخل الفيديو", report.selected.get("video", "—"), None),
            ("مدخل الصوت", report.selected.get("audio", "—"), None),
        ]
        for label_text, value_text, tool in rows:
            row = QHBoxLayout()
            row.addWidget(title_label(label_text, "small"))
            row.addStretch(1)
            value = mono_label(value_text[:120])
            value.setWordWrap(True)
            row.addWidget(value, 1)
            if tool is not None:
                value.setStyleSheet(
                    "color: #22C55E;" if tool.available else "color: #FFB4AB;"
                )
            self.tools_rows.addLayout(row)

        self.modes_table.setRowCount(0)
        for mode in report.video_modes:
            row = self.modes_table.rowCount()
            self.modes_table.insertRow(row)
            values = (
                mode.pixel_format,
                mode.resolution_text,
                ", ".join(str(int(f)) for f in mode.fps),
            )
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setTextAlignment(
                    Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
                )
                self.modes_table.setItem(row, column, item)

        notes = list(report.notes) + list(report.errors)
        self.notes.setText("\n".join(f"• {note}" for note in notes))
        self.notes.setStyleSheet("color: #F59E0B;" if notes else "color: #8C90A1;")

    def append_log(self, line: str) -> None:
        self.log.appendPlainText(line)
        if self.log.document().blockCount() > 300:
            cursor = self.log.textCursor()
            cursor.movePosition(cursor.MoveOperation.Start)
            cursor.select(cursor.SelectionType.BlockUnderCursor)
            cursor.removeSelectedText()

    @staticmethod
    def _set_badge(label: QLabel, text: str, kind: str) -> None:
        label.setText(text)
        label.setProperty("badge", kind)
        style = label.style()
        style.unpolish(label)
        style.polish(label)
        label.update()

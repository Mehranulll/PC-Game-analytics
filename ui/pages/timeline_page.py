"""Chronological Activity Timeline page with date picker and session type filters."""

from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import QDate
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDateEdit,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core.models import CATEGORY_COLORS, format_duration
from core.session_manager import SessionManager
from storage.data_manager import DataManager
from ui.components.cards import SectionCard
from ui.components.charts import TimelineBarWidget


class TimelinePage(QWidget):
    """Inspect chronological foreground switches, game launches, and idle periods by date."""

    def __init__(
        self,
        data_manager: DataManager,
        session_manager: SessionManager,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.data_manager = data_manager
        self.session_manager = session_manager
        self._sessions_cache: list[dict] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 24)
        root.setSpacing(16)

        header = QHBoxLayout()
        tcol = QVBoxLayout()
        tcol.setSpacing(2)
        title = QLabel("Activity Timeline")
        title.setObjectName("PageTitle")
        sub = QLabel("Chronological log of foreground changes, gaming sessions, and idle periods")
        sub.setObjectName("PageSubtitle")
        tcol.addWidget(title)
        tcol.addWidget(sub)
        header.addLayout(tcol)
        header.addStretch()

        prev_btn = QPushButton("‹ Prev")
        prev_btn.clicked.connect(lambda: self._shift_day(-1))
        header.addWidget(prev_btn)

        self.date_edit = QDateEdit(QDate.currentDate())
        self.date_edit.setCalendarPopup(True)
        self.date_edit.setDisplayFormat("yyyy-MM-dd")
        self.date_edit.dateChanged.connect(lambda _: self.refresh())
        header.addWidget(self.date_edit)

        next_btn = QPushButton("Next ›")
        next_btn.clicked.connect(lambda: self._shift_day(1))
        header.addWidget(next_btn)

        self.type_filter = QComboBox()
        self.type_filter.addItem("All Events", "")
        self.type_filter.addItem("Foreground", "foreground")
        self.type_filter.addItem("Games", "game")
        self.type_filter.addItem("Idle", "idle")
        self.type_filter.currentIndexChanged.connect(self._render_table)
        header.addWidget(self.type_filter)
        root.addLayout(header)

        self._summary_lbl = QLabel("")
        self._summary_lbl.setObjectName("MutedText")
        root.addWidget(self._summary_lbl)

        bar_card = SectionCard("24-Hour Visual Timeline")
        self.timeline_bar = TimelineBarWidget(height=50)
        bar_card.body_layout.addWidget(self.timeline_bar)
        root.addWidget(bar_card)

        list_card = SectionCard("Session Log")
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Start", "End", "Type", "Application / Event", "Duration"])
        self.table.setAlternatingRowColors(True)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.verticalHeader().setVisible(False)
        hdr = self.table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        list_card.body_layout.addWidget(self.table)
        root.addWidget(list_card, 1)

    def apply_theme(self, theme: str) -> None:
        self.timeline_bar.apply_theme(theme)

    def _shift_day(self, days: int) -> None:
        self.date_edit.setDate(self.date_edit.date().addDays(days))

    def refresh(self) -> None:
        ds = self.date_edit.date().toString("yyyy-MM-dd")
        if ds == self.session_manager.current_date:
            rec = self.session_manager.current_record
            sessions = list(rec.get("sessions", []))
            if self.session_manager.active_foreground:
                sessions.append(self.session_manager.active_foreground)
            sessions.extend(self.session_manager.active_games)
        else:
            rec = self.data_manager.load_daily(ds)
            sessions = list(rec.get("sessions", [])) if rec else []

        if rec is None:
            self._summary_lbl.setText(f"{ds}: Data unavailable (tracking was not recorded on this date).")
        else:
            tr_s = float(rec.get("tracking_seconds", 0.0))
            gm_s = float(rec.get("gaming_seconds", 0.0))
            self._summary_lbl.setText(
                f"{ds}  •  Tracked: {format_duration(tr_s)}  •  "
                f"Foreground: {format_duration(rec.get('foreground_seconds', 0))}  •  "
                f"Idle: {format_duration(max(0.0, tr_s - gm_s))}  •  "
                f"Gaming: {format_duration(gm_s)}"
            )

        only_listed = bool(self.data_manager.settings.get("only_track_listed_apps", True))
        if only_listed:
            sessions = [
                s for s in sessions
                if s.get("type") in ("game", "idle") or s.get("is_game")
            ]
        sessions.sort(key=lambda x: x.get("start", ""), reverse=True)
        self._sessions_cache = sessions
        self.timeline_bar.set_sessions(sessions)
        self._render_table()

    def _render_table(self) -> None:
        ftype = self.type_filter.currentData()
        filtered = [s for s in self._sessions_cache if not ftype or s.get("type") == ftype]
        self.table.setRowCount(len(filtered))

        for i, s in enumerate(filtered):
            stype = s.get("type", "")
            start_s = self._fmt_time(s.get("start", ""))
            end_s = self._fmt_time(s.get("end", ""))
            if stype == "idle":
                type_label, color, name = "Idle", "#F59E0B", "User inactive"
            elif stype == "game":
                type_label, color, name = "Game", "#F43F5E", s.get("display_name", s.get("exe", "Game"))
            else:
                cat = s.get("category", "Other")
                type_label = cat
                color = CATEGORY_COLORS.get(cat, "#5B7CFA")
                name = s.get("display_name", s.get("exe", "App"))

            t_item = QTableWidgetItem(type_label)
            t_item.setForeground(QColor(color))
            self.table.setItem(i, 0, QTableWidgetItem(start_s))
            self.table.setItem(i, 1, QTableWidgetItem(end_s))
            self.table.setItem(i, 2, t_item)
            self.table.setItem(i, 3, QTableWidgetItem(name))
            self.table.setItem(i, 4, QTableWidgetItem(format_duration(float(s.get("duration", 0.0)))))

    @staticmethod
    def _fmt_time(iso: str) -> str:
        if not iso:
            return "—"
        try:
            return datetime.fromisoformat(iso).strftime("%H:%M:%S")
        except ValueError:
            return iso

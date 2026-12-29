"""Reports page: browse saved 30-day reports, inspect details, compare cycles, and export JSON."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core.models import CATEGORY_COLORS, format_duration, now_local
from core.report_generator import ReportGenerator
from storage.report_manager import ReportManager
from ui.components.cards import SectionCard, StatCard
from ui.components.charts import HorizontalBarsWidget


def _fmt_delta(pct: float | None) -> str:
    if pct is None:
        return "No previous baseline"
    sign = "+" if pct > 0 else ""
    return f"{sign}{pct:.1f}% vs previous cycle"


class ReportsPage(QWidget):
    """Browse permanent 30-day JSON reports and compare consecutive reporting cycles."""

    def __init__(
        self,
        report_manager: ReportManager,
        report_generator: ReportGenerator,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.report_manager = report_manager
        self.report_generator = report_generator
        self._selected_report: dict | None = None

        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 24)
        root.setSpacing(16)

        header = QHBoxLayout()
        tcol = QVBoxLayout()
        tcol.setSpacing(2)
        title = QLabel("30-Day Reports")
        title.setObjectName("PageTitle")
        self._cycle_sub = QLabel("Permanent local JSON reports generated after each 30-day cycle")
        self._cycle_sub.setObjectName("PageSubtitle")
        tcol.addWidget(title)
        tcol.addWidget(self._cycle_sub)
        header.addLayout(tcol)
        header.addStretch()

        preview_btn = QPushButton("Preview Current Cycle")
        preview_btn.clicked.connect(self._preview_current_cycle)
        header.addWidget(preview_btn)

        self.export_btn = QPushButton("Export Report JSON")
        self.export_btn.setObjectName("PrimaryButton")
        self.export_btn.clicked.connect(self._export_selected)
        header.addWidget(self.export_btn)
        root.addLayout(header)

        body = QHBoxLayout()
        body.setSpacing(16)

        # Left list of saved reports
        list_card = SectionCard("Saved Reports")
        list_card.setFixedWidth(250)
        self.reports_list = QListWidget()
        self.reports_list.currentItemChanged.connect(self._on_report_selected)
        list_card.body_layout.addWidget(self.reports_list)
        body.addWidget(list_card)

        # Right detail scroll view
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        detail = QWidget()
        self._detail_layout = QVBoxLayout(detail)
        self._detail_layout.setContentsMargins(0, 0, 4, 0)
        self._detail_layout.setSpacing(14)
        scroll.setWidget(detail)
        body.addWidget(scroll, 1)

        self.detail_title = QLabel("Select a report or preview the active cycle")
        self.detail_title.setObjectName("SectionTitle")
        self._detail_layout.addWidget(self.detail_title)

        self.detail_meta = QLabel("")
        self.detail_meta.setObjectName("MutedText")
        self._detail_layout.addWidget(self.detail_meta)

        kpis = QGridLayout()
        kpis.setSpacing(12)
        self.r_total = StatCard("Tracked Time", "—", "", "#5B7CFA")
        self.r_fg = StatCard("Foreground Time", "—", "", "#22C55E")
        self.r_idle = StatCard("Idle Time", "—", "", "#F59E0B")
        self.r_gaming = StatCard("Gaming Time", "—", "", "#F43F5E")
        kpis.addWidget(self.r_total, 0, 0)
        kpis.addWidget(self.r_fg, 0, 1)
        kpis.addWidget(self.r_idle, 0, 2)
        kpis.addWidget(self.r_gaming, 0, 3)
        self._detail_layout.addLayout(kpis)

        # Daily averages strip
        avg_card = SectionCard("Daily Averages (Tracked Days Only)")
        self.avg_label = QLabel("—")
        self.avg_label.setObjectName("MutedText")
        avg_card.body_layout.addWidget(self.avg_label)
        self._detail_layout.addWidget(avg_card)

        # Split: top apps + categories
        mid = QHBoxLayout()
        mid.setSpacing(12)
        apps_card = SectionCard("Most-Used Applications")
        self.apps_bars = HorizontalBarsWidget()
        apps_card.body_layout.addWidget(self.apps_bars)
        mid.addWidget(apps_card, 1)

        cat_card = SectionCard("Category Distribution")
        self.cat_bars = HorizontalBarsWidget()
        cat_card.body_layout.addWidget(self.cat_bars)
        mid.addWidget(cat_card, 1)
        self._detail_layout.addLayout(mid)

        # Games & longest sessions table
        games_card = SectionCard("Most-Used Games")
        self.games_table = QTableWidget(0, 4)
        self.games_table.setHorizontalHeaderLabels(["Game", "Total Time", "Sessions", "Longest"])
        self.games_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.games_table.verticalHeader().setVisible(False)
        self.games_table.setMinimumHeight(140)
        self.games_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        games_card.body_layout.addWidget(self.games_table)
        self._detail_layout.addWidget(games_card)

        sess_card = SectionCard("Longest Application Sessions")
        self.sess_table = QTableWidget(0, 4)
        self.sess_table.setHorizontalHeaderLabels(["Application", "Category", "Date", "Duration"])
        self.sess_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.sess_table.verticalHeader().setVisible(False)
        self.sess_table.setMinimumHeight(140)
        self.sess_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        sess_card.body_layout.addWidget(self.sess_table)
        self._detail_layout.addWidget(sess_card)

        self._detail_layout.addStretch()
        root.addLayout(body, 1)

    def refresh(self) -> None:
        cycle = self.report_generator.get_cycle_status(now_local().date())
        self._cycle_sub.setText(
            f"Active Cycle #{cycle['cycle_number']:03d} ({cycle['start_date']} to {cycle['end_date']}) "
            f"• Day {cycle['current_day']}/{cycle['cycle_length_days']} • {cycle['days_remaining']} day(s) remaining"
        )

        self.reports_list.clear()
        reports = self.report_manager.list_reports()
        for r in reversed(reports):
            item = QListWidgetItem(f"Report #{int(r['cycle_number']):03d}\n{r['start_date']} → {r['end_date']}")
            item.setData(Qt.ItemDataRole.UserRole, r)
            self.reports_list.addItem(item)

        if reports:
            self.reports_list.setCurrentRow(0)
        else:
            self._preview_current_cycle()

    def _preview_current_cycle(self) -> None:
        today = now_local().date()
        cycle = self.report_generator.get_cycle_status(today)
        prev = self.report_manager.load_report(cycle["cycle_number"] - 1) if cycle["cycle_number"] > 1 else None
        preview = self.report_generator.build_report(
            cycle_number=cycle["cycle_number"],
            start_date=cycle["start_date"],
            end_date=today.isoformat(),
            previous_report=prev,
        )
        preview["_is_preview"] = True
        self._selected_report = preview
        self._render_report(preview)

    def _on_report_selected(self, current: QListWidgetItem | None, previous) -> None:
        if current is None:
            return
        rep = current.data(Qt.ItemDataRole.UserRole)
        if rep:
            self._selected_report = rep
            self._render_report(rep)

    def _render_report(self, r: dict) -> None:
        prefix = "[In-Progress Preview] " if r.get("_is_preview") else ""
        self.detail_title.setText(f"{prefix}Cycle #{int(r['cycle_number']):03d}: {r['start_date']} to {r['end_date']}")
        self.detail_meta.setText(
            f"Days tracked: {r.get('days_with_data', 0)}  •  "
            f"Days unavailable (no data fabricated): {r.get('days_unavailable', 0)}"
        )

        comp = r.get("comparison_with_previous") or {}
        self.r_total.set_value(format_duration(r.get("total_tracking_seconds", 0)), _fmt_delta(comp.get("tracking_change_pct")))
        self.r_fg.set_value(format_duration(r.get("total_foreground_seconds", 0)), _fmt_delta(comp.get("foreground_change_pct")))
        self.r_idle.set_value(format_duration(r.get("total_idle_seconds", 0)), _fmt_delta(comp.get("idle_change_pct")))
        self.r_gaming.set_value(format_duration(r.get("total_gaming_seconds", 0)), _fmt_delta(comp.get("gaming_change_pct")))

        avgs = r.get("daily_averages", {})
        if r.get("days_with_data", 0) > 0:
            self.avg_label.setText(
                f"Tracked: {format_duration(avgs.get('tracking_seconds') or 0)}/day   •   "
                f"Foreground: {format_duration(avgs.get('foreground_seconds') or 0)}/day   •   "
                f"Idle: {format_duration(avgs.get('idle_seconds') or 0)}/day   •   "
                f"Gaming: {format_duration(avgs.get('gaming_seconds') or 0)}/day"
            )
        else:
            self.avg_label.setText("No tracked days available yet in this cycle.")

        app_items = [
            (
                a.get("display_name", a.get("exe", "App")),
                float(a.get("foreground_seconds", 0)),
                format_duration(float(a.get("foreground_seconds", 0))),
                CATEGORY_COLORS.get(a.get("category", "Other"), "#5B7CFA"),
            )
            for a in r.get("most_used_apps", [])[:8]
            if float(a.get("foreground_seconds", 0)) > 0
        ]
        self.apps_bars.set_items(app_items)

        cat_items = [
            (cat, float(secs), format_duration(float(secs)), CATEGORY_COLORS.get(cat, "#64748B"))
            for cat, secs in r.get("category_distribution", {}).items()
            if float(secs) > 0
        ]
        self.cat_bars.set_items(cat_items)

        games = r.get("most_used_games", [])
        self.games_table.setRowCount(len(games))
        for i, g in enumerate(games):
            self.games_table.setItem(i, 0, QTableWidgetItem(g.get("display_name", g.get("exe", "Game"))))
            self.games_table.setItem(i, 1, QTableWidgetItem(format_duration(g.get("total_seconds", 0))))
            self.games_table.setItem(i, 2, QTableWidgetItem(str(g.get("sessions", 0))))
            self.games_table.setItem(i, 3, QTableWidgetItem(format_duration(g.get("longest_session", 0))))

        sessions = r.get("longest_sessions", [])
        self.sess_table.setRowCount(len(sessions))
        for i, s in enumerate(sessions):
            self.sess_table.setItem(i, 0, QTableWidgetItem(s.get("display_name", s.get("exe", "App"))))
            self.sess_table.setItem(i, 1, QTableWidgetItem(s.get("category", "Other")))
            self.sess_table.setItem(i, 2, QTableWidgetItem(s.get("date", "—")))
            self.sess_table.setItem(i, 3, QTableWidgetItem(format_duration(s.get("duration", 0))))

    def _export_selected(self) -> None:
        if not self._selected_report:
            return
        num = int(self._selected_report["cycle_number"])
        default_name = f"pc_analytics_report_{num:03d}.json"
        dest, _ = QFileDialog.getSaveFileName(self, "Export Report JSON", default_name, "JSON Files (*.json)")
        if not dest:
            return
        from storage.json_manager import JsonManager
        clean = {k: v for k, v in self._selected_report.items() if not k.startswith("_")}
        JsonManager.write_atomic(Path(dest), clean, backup=False)
        QMessageBox.information(self, "Exported", f"Report exported to:\n{dest}")

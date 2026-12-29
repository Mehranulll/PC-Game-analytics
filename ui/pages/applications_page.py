"""Applications page: search, category filter, sort, running status, historical usage, and classification."""

from __future__ import annotations

from collections import defaultdict

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core.application_manager import ApplicationManager
from core.game_detector import GameDetector
from core.models import CATEGORIES, CATEGORY_COLORS, format_duration
from core.process_monitor import is_ignored_exe
from core.session_manager import SessionManager
from storage.data_manager import DataManager
from ui.components.cards import SectionCard
from ui.components.widgets import make_search_bar
from ui.dialogs.app_edit_dialog import AppEditDialog


class ApplicationsPage(QWidget):
    """Displays all detected applications with running status, separate durations, and editing."""

    classification_changed = Signal()

    def __init__(
        self,
        data_manager: DataManager,
        app_manager: ApplicationManager,
        game_detector: GameDetector,
        session_manager: SessionManager,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.data_manager = data_manager
        self.app_manager = app_manager
        self.game_detector = game_detector
        self.session_manager = session_manager
        self._running_set: set[str] = set()
        self._rows_cache: list[dict] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 24)
        root.setSpacing(16)

        header = QHBoxLayout()
        tcol = QVBoxLayout()
        tcol.setSpacing(2)
        title = QLabel("Applications")
        title.setObjectName("PageTitle")
        sub = QLabel("Foreground and running durations are tracked separately for every executable")
        sub.setObjectName("PageSubtitle")
        tcol.addWidget(title)
        tcol.addWidget(sub)
        header.addLayout(tcol)
        header.addStretch()

        self._count_label = QLabel("0 applications")
        self._count_label.setObjectName("MutedText")
        header.addWidget(self._count_label)
        root.addLayout(header)

        # Filters bar
        controls = QHBoxLayout()
        controls.setSpacing(10)

        self.search_input = make_search_bar("Search app or executable...")
        self.search_input.textChanged.connect(self._render_table)
        controls.addWidget(self.search_input, 2)

        self.category_filter = QComboBox()
        self.category_filter.addItem("All Categories", "")
        for cat in CATEGORIES:
            self.category_filter.addItem(cat, cat)
        self.category_filter.currentIndexChanged.connect(self._render_table)
        controls.addWidget(self.category_filter)

        self.scope_combo = QComboBox()
        self.scope_combo.addItem("Today", "today")
        self.scope_combo.addItem("All Recorded History", "all")
        self.scope_combo.currentIndexChanged.connect(self.refresh)
        controls.addWidget(self.scope_combo)

        self.sort_combo = QComboBox()
        self.sort_combo.addItem("Sort: Foreground", "foreground")
        self.sort_combo.addItem("Sort: Running", "running")
        self.sort_combo.addItem("Sort: Name", "name")
        self.sort_combo.currentIndexChanged.connect(self._render_table)
        controls.addWidget(self.sort_combo)

        self.edit_btn = QPushButton("Edit Selected")
        self.edit_btn.setObjectName("PrimaryButton")
        self.edit_btn.clicked.connect(self._edit_selected)
        controls.addWidget(self.edit_btn)

        self.ignore_btn = QPushButton("Ignore Selected")
        self.ignore_btn.clicked.connect(self._ignore_selected)
        controls.addWidget(self.ignore_btn)

        root.addLayout(controls)

        card = SectionCard()
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels([
            "Application",
            "Executable",
            "Category",
            "Status",
            "Foreground",
            "Running",
        ])
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        hdr = self.table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
        self.table.cellDoubleClicked.connect(lambda r, c: self._edit_selected())
        card.body_layout.addWidget(self.table)
        root.addWidget(card, 1)

    def set_running_apps(self, running_exes: set[str]) -> None:
        self._running_set = {self.app_manager.resolve_canonical(e) for e in running_exes}

    def refresh(self) -> None:
        scope = self.scope_combo.currentData()
        totals: dict[str, dict[str, float]] = defaultdict(lambda: {"fg": 0.0, "run": 0.0})

        if scope == "today":
            rec = self.session_manager.current_record
            for exe, adata in rec.get("apps", {}).items():
                totals[exe]["fg"] += float(adata.get("foreground_seconds", 0.0))
                totals[exe]["run"] += float(adata.get("running_seconds", 0.0))
        else:
            today_str = self.session_manager.current_date
            for ds in self.data_manager.list_daily_dates():
                rec = self.session_manager.current_record if ds == today_str else self.data_manager.load_daily(ds)
                if not rec:
                    continue
                for exe, adata in rec.get("apps", {}).items():
                    totals[exe]["fg"] += float(adata.get("foreground_seconds", 0.0))
                    totals[exe]["run"] += float(adata.get("running_seconds", 0.0))

        # Include catalogued apps that may currently be running, hiding system/ignored/unlisted noise
        ignore_sys = bool(self.data_manager.settings.get("ignore_system_processes", True))
        only_listed = bool(self.data_manager.settings.get("only_track_listed_apps", True))
        user_ignored = {str(x).lower().strip() for x in self.data_manager.settings.get("ignored_exes", [])}
        all_exes = set(totals.keys()) | set(self._running_set)
        rows = []
        for exe in all_exes:
            if is_ignored_exe(exe, ignore_system=ignore_sys, user_ignored=user_ignored):
                continue
            info = self.app_manager.get_info(exe)
            if only_listed and not info.get("is_game"):
                continue
            rows.append({
                "exe": info["exe"],
                "display_name": info["display_name"],
                "category": info["category"],
                "running": info["exe"] in self._running_set,
                "foreground": totals[exe]["fg"],
                "running_secs": totals[exe]["run"],
            })
        self._rows_cache = rows
        self._render_table()

    def _render_table(self) -> None:
        query = self.search_input.text().strip().lower()
        cat_filter = self.category_filter.currentData()
        sort_by = self.sort_combo.currentData()

        filtered = []
        for r in self._rows_cache:
            if cat_filter and r["category"] != cat_filter:
                continue
            if query and query not in r["display_name"].lower() and query not in r["exe"].lower():
                continue
            filtered.append(r)

        if sort_by == "running":
            filtered.sort(key=lambda x: x["running_secs"], reverse=True)
        elif sort_by == "name":
            filtered.sort(key=lambda x: x["display_name"].lower())
        else:
            filtered.sort(key=lambda x: (x["foreground"], x["running_secs"]), reverse=True)

        self.table.setRowCount(len(filtered))
        for i, r in enumerate(filtered):
            name_item = QTableWidgetItem(r["display_name"])
            name_item.setData(Qt.ItemDataRole.UserRole, r["exe"])
            exe_item = QTableWidgetItem(r["exe"])
            cat_item = QTableWidgetItem(r["category"])
            cat_item.setForeground(QColor(CATEGORY_COLORS.get(r["category"], "#94A3B8")))
            status_item = QTableWidgetItem("● Running" if r["running"] else "Closed")
            status_item.setForeground(QColor("#22C55E" if r["running"] else "#64748B"))
            fg_item = QTableWidgetItem(format_duration(r["foreground"]))
            run_item = QTableWidgetItem(format_duration(r["running_secs"]))

            self.table.setItem(i, 0, name_item)
            self.table.setItem(i, 1, exe_item)
            self.table.setItem(i, 2, cat_item)
            self.table.setItem(i, 3, status_item)
            self.table.setItem(i, 4, fg_item)
            self.table.setItem(i, 5, run_item)

        self._count_label.setText(f"{len(filtered)} applications")

    def _edit_selected(self) -> None:
        row = self.table.currentRow()
        if row < 0:
            return
        item = self.table.item(row, 0)
        if not item:
            return
        exe = item.data(Qt.ItemDataRole.UserRole)
        info = self.app_manager.get_info(exe)
        dlg = AppEditDialog(info, self)
        if dlg.exec():
            vals = dlg.get_values()
            self.app_manager.update_app(
                exe,
                custom_name=vals["custom_name"],
                custom_category=vals["custom_category"],
                aliases=vals["aliases"],
            )
            if vals["custom_category"] == "Games":
                self.game_detector.add_or_update_game(
                    exe, vals["custom_name"] or info["display_name"], platform="Custom"
                )
            self.refresh()
            self.classification_changed.emit()

    def _ignore_selected(self) -> None:
        row = self.table.currentRow()
        if row < 0:
            return
        item = self.table.item(row, 0)
        if not item:
            return
        exe = str(item.data(Qt.ItemDataRole.UserRole)).lower().strip()
        ignored = {str(x).lower().strip() for x in self.data_manager.settings.get("ignored_exes", []) if str(x).strip()}
        ignored.add(exe)
        self.data_manager.settings["ignored_exes"] = sorted(ignored)
        self.data_manager.save_settings(self.data_manager.settings)
        self.refresh()
        self.classification_changed.emit()

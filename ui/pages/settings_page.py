"""Settings page: startup, tracking, idle threshold, theme, data dir, game catalogue, export & delete."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core.application_manager import ApplicationManager
from core.game_detector import GameDetector
from services.startup_manager import StartupManager
from storage.data_manager import DataManager
from ui.components.cards import SectionCard
from ui.dialogs.game_add_dialog import GameAddDialog


class SettingsPage(QWidget):
    """Full settings & privacy control panel."""

    theme_changed = Signal(str)
    settings_saved = Signal()
    tracking_toggled = Signal(bool)
    data_reset = Signal()
    catalogue_changed = Signal()

    def __init__(
        self,
        data_manager: DataManager,
        app_manager: ApplicationManager,
        game_detector: GameDetector,
        startup_manager: StartupManager,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.data_manager = data_manager
        self.app_manager = app_manager
        self.game_detector = game_detector
        self.startup_manager = startup_manager

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        outer.addWidget(scroll)

        container = QWidget()
        root = QVBoxLayout(container)
        root.setContentsMargins(28, 24, 28, 28)
        root.setSpacing(18)
        scroll.setWidget(container)

        title = QLabel("Settings")
        title.setObjectName("PageTitle")
        sub = QLabel("All data stays strictly on this PC — zero accounts, telemetry, or cloud sync")
        sub.setObjectName("PageSubtitle")
        root.addWidget(title)
        root.addWidget(sub)

        # General & Tracking
        gen_card = SectionCard("Tracking & Behavior")
        form = QFormLayout()
        form.setSpacing(12)

        self.tracking_chk = QCheckBox("Enable background usage tracking")
        form.addRow("Tracking:", self.tracking_chk)

        self.idle_spin = QSpinBox()
        self.idle_spin.setRange(30, 3600)
        self.idle_spin.setSuffix(" seconds")
        form.addRow("Idle Threshold:", self.idle_spin)

        self.poll_spin = QSpinBox()
        self.poll_spin.setRange(1, 10)
        self.poll_spin.setSuffix(" seconds")
        form.addRow("Poll Interval:", self.poll_spin)

        self.ignore_sys_chk = QCheckBox("Ignore Windows system, shell, driver, and helper processes")
        form.addRow("System Filtering:", self.ignore_sys_chk)

        self.only_listed_chk = QCheckBox("Only track executables from my Game Catalogue (ignore all other apps)")
        form.addRow("Allowlist Mode:", self.only_listed_chk)

        self.ignored_exes_edit = QLineEdit()
        self.ignored_exes_edit.setPlaceholderText("e.g. brave.exe, msedge.exe, utorrent.exe")
        form.addRow("Ignored Exes:", self.ignored_exes_edit)

        self.tray_chk = QCheckBox("Minimize to system tray when closing the window")
        form.addRow("Close Behavior:", self.tray_chk)

        self.start_min_chk = QCheckBox("Start minimized to the system tray")
        form.addRow("Launch Mode:", self.start_min_chk)

        self.startup_chk = QCheckBox("Launch PC Analytics automatically at Windows login")
        form.addRow("Windows Startup:", self.startup_chk)

        self.theme_combo = QComboBox()
        self.theme_combo.addItem("Dark Mode", "dark")
        self.theme_combo.addItem("Light Mode", "light")
        self.theme_combo.currentIndexChanged.connect(self._on_theme_preview)
        form.addRow("Theme:", self.theme_combo)

        gen_card.body_layout.addLayout(form)

        save_row = QHBoxLayout()
        save_row.addStretch()
        save_btn = QPushButton("Save Settings")
        save_btn.setObjectName("PrimaryButton")
        save_btn.clicked.connect(self._save_settings)
        save_row.addWidget(save_btn)
        gen_card.body_layout.addLayout(save_row)
        root.addWidget(gen_card)

        # Data directory & Privacy
        data_card = SectionCard("Local Storage & Privacy")
        dir_row = QHBoxLayout()
        self.data_dir_edit = QLineEdit()
        self.data_dir_edit.setReadOnly(True)
        browse_btn = QPushButton("Change Folder...")
        browse_btn.clicked.connect(self._change_data_dir)
        dir_row.addWidget(self.data_dir_edit, 1)
        dir_row.addWidget(browse_btn)
        data_card.body_layout.addLayout(dir_row)

        btn_row = QHBoxLayout()
        export_btn = QPushButton("Export All Data (JSON)")
        export_btn.clicked.connect(self._export_all)
        btn_row.addWidget(export_btn)
        btn_row.addStretch()
        delete_btn = QPushButton("Delete All Stored Data")
        delete_btn.setObjectName("DangerButton")
        delete_btn.clicked.connect(self._delete_all)
        btn_row.addWidget(delete_btn)
        data_card.body_layout.addLayout(btn_row)

        privacy = QLabel(
            "Privacy guarantee: PC Analytics collects only executable names, foreground/idle state, "
            "and session timestamps. It never reads passwords, keystrokes, clipboard, messages, "
            "screenshots, browser history, file contents, or process memory."
        )
        privacy.setObjectName("MutedText")
        privacy.setWordWrap(True)
        data_card.body_layout.addWidget(privacy)
        root.addWidget(data_card)

        # Game catalogue management
        game_card = SectionCard("Game Catalogue", "Add or remove custom executable mappings (launchers are always excluded)")
        g_btns = QHBoxLayout()
        self.game_search = QLineEdit()
        self.game_search.setPlaceholderText("Filter games...")
        self.game_search.textChanged.connect(self._render_games)
        g_btns.addWidget(self.game_search, 1)
        add_g = QPushButton("+ Add Game")
        add_g.clicked.connect(self._add_game)
        rm_g = QPushButton("Remove Selected")
        rm_g.clicked.connect(self._remove_game)
        g_btns.addWidget(add_g)
        g_btns.addWidget(rm_g)
        game_card.body_layout.addLayout(g_btns)

        self.game_table = QTableWidget(0, 3)
        self.game_table.setHorizontalHeaderLabels(["Executable", "Game Title", "Platform"])
        self.game_table.setAlternatingRowColors(True)
        self.game_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.game_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.game_table.verticalHeader().setVisible(False)
        self.game_table.setMinimumHeight(210)
        self.game_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        game_card.body_layout.addWidget(self.game_table)
        root.addWidget(game_card)

        root.addStretch()
        self.refresh()

    def refresh(self) -> None:
        s = self.data_manager.settings
        self.tracking_chk.setChecked(bool(s.get("tracking_enabled", True)))
        self.idle_spin.setValue(int(s.get("idle_threshold_seconds", 300)))
        self.poll_spin.setValue(int(s.get("poll_interval_seconds", 2)))
        self.ignore_sys_chk.setChecked(bool(s.get("ignore_system_processes", True)))
        self.only_listed_chk.setChecked(bool(s.get("only_track_listed_apps", True)))
        self.ignored_exes_edit.setText(", ".join(s.get("ignored_exes", [])))
        self.tray_chk.setChecked(bool(s.get("minimize_to_tray", True)))
        self.start_min_chk.setChecked(bool(s.get("start_minimized", False)))
        self.startup_chk.setChecked(self.startup_manager.is_enabled())
        self.theme_combo.blockSignals(True)
        idx = self.theme_combo.findData(s.get("theme", "dark"))
        self.theme_combo.setCurrentIndex(max(0, idx))
        self.theme_combo.blockSignals(False)
        self.data_dir_edit.setText(str(self.data_manager.data_dir))
        self._render_games()

    def _on_theme_preview(self) -> None:
        theme = self.theme_combo.currentData()
        if theme:
            self.theme_changed.emit(theme)

    def _save_settings(self) -> None:
        s = dict(self.data_manager.settings)
        was_tracking = bool(s.get("tracking_enabled", True))
        now_tracking = self.tracking_chk.isChecked()
        s["tracking_enabled"] = now_tracking
        s["idle_threshold_seconds"] = int(self.idle_spin.value())
        s["poll_interval_seconds"] = float(self.poll_spin.value())
        s["ignore_system_processes"] = self.ignore_sys_chk.isChecked()
        s["only_track_listed_apps"] = self.only_listed_chk.isChecked()
        s["ignored_exes"] = sorted(
            {x.strip().lower() for x in self.ignored_exes_edit.text().split(",") if x.strip()}
        )
        s["minimize_to_tray"] = self.tray_chk.isChecked()
        s["start_minimized"] = self.start_min_chk.isChecked()
        s["theme"] = self.theme_combo.currentData() or "dark"
        want_startup = self.startup_chk.isChecked()
        s["launch_on_startup"] = want_startup
        self.data_manager.save_settings(s)

        if self.startup_manager.is_supported():
            if want_startup:
                self.startup_manager.enable(start_minimized=s["start_minimized"])
            else:
                self.startup_manager.disable()

        self.settings_saved.emit()
        if was_tracking != now_tracking:
            self.tracking_toggled.emit(now_tracking)
        QMessageBox.information(self, "Settings Saved", "Your settings have been applied and saved locally.")

    def _change_data_dir(self) -> None:
        chosen = QFileDialog.getExistingDirectory(
            self, "Select Data Directory", str(self.data_manager.data_dir)
        )
        if not chosen:
            return
        self.data_manager.set_data_dir(Path(chosen), persist=True)
        self.data_dir_edit.setText(chosen)
        self.data_reset.emit()
        QMessageBox.information(
            self, "Data Directory Updated", f"PC Analytics will now store local JSON files in:\n{chosen}"
        )

    def _export_all(self) -> None:
        dest, _ = QFileDialog.getSaveFileName(
            self, "Export All PC Analytics Data", "pc_analytics_export.json", "JSON Files (*.json)"
        )
        if not dest:
            return
        self.data_manager.export_all_data(Path(dest))
        QMessageBox.information(self, "Export Complete", f"All local data exported to:\n{dest}")

    def _delete_all(self) -> None:
        reply = QMessageBox.question(
            self,
            "Delete All Stored Data",
            "This permanently deletes all daily usage logs, applications, and saved 30-day reports.\n\n"
            "Your settings and game catalogue will be kept. Continue?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        self.data_manager.delete_all_data()
        self.data_reset.emit()
        QMessageBox.information(self, "Data Deleted", "All stored activity and report files have been removed.")

    def _render_games(self) -> None:
        q = self.game_search.text().strip().lower()
        games = sorted(self.game_detector.get_all_games().items(), key=lambda kv: kv[1].get("name", kv[0]).lower())
        filtered = [
            (exe, meta) for exe, meta in games
            if not q or q in exe or q in meta.get("name", "").lower() or q in meta.get("platform", "").lower()
        ]
        self.game_table.setRowCount(len(filtered))
        for i, (exe, meta) in enumerate(filtered):
            self.game_table.setItem(i, 0, QTableWidgetItem(exe))
            self.game_table.setItem(i, 1, QTableWidgetItem(meta.get("name", exe)))
            self.game_table.setItem(i, 2, QTableWidgetItem(meta.get("platform", "Standalone")))

    def _add_game(self) -> None:
        dlg = GameAddDialog(parent=self)
        if dlg.exec():
            vals = dlg.get_values()
            self.game_detector.add_or_update_game(vals["exe"], vals["name"], vals["platform"])
            self._render_games()
            self.catalogue_changed.emit()

    def _remove_game(self) -> None:
        row = self.game_table.currentRow()
        if row < 0:
            return
        exe_item = self.game_table.item(row, 0)
        if not exe_item:
            return
        exe = exe_item.text()
        self.game_detector.remove_game(exe)
        self._render_games()
        self.catalogue_changed.emit()

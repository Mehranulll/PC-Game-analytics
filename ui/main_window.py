"""Main application window connecting sidebar, 7 pages, live tracking, tray, and themes."""

from __future__ import annotations

import os
import subprocess
import sys

from PySide6.QtCore import Qt, QStringListModel, QTimer
from PySide6.QtGui import QCloseEvent, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QCompleter,
    QHBoxLayout,
    QLineEdit,
    QMainWindow,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from core.application_manager import ApplicationManager
from core.game_detector import GameDetector
from core.report_generator import ReportGenerator
from core.session_manager import SessionManager
from services.service_manager import ServiceManager
from services.startup_manager import StartupManager
from services.tray_manager import TrayManager, create_app_icon
from storage.data_manager import DataManager
from storage.report_manager import ReportManager
from ui.pages.applications_page import ApplicationsPage
from ui.pages.gaming_page import GamingPage
from ui.pages.overview_page import OverviewPage
from ui.pages.reports_page import ReportsPage
from ui.pages.settings_page import SettingsPage
from ui.pages.timeline_page import TimelinePage
from ui.pages.trends_page import TrendsPage
from ui.sidebar import Sidebar
from ui.styles.themes import build_stylesheet


class MainWindow(QMainWindow):
    """Primary desktop window for PC Analytics."""

    def __init__(
        self,
        data_manager: DataManager,
        app_manager: ApplicationManager,
        game_detector: GameDetector,
        session_manager: SessionManager,
        report_manager: ReportManager,
        report_generator: ReportGenerator,
        service_manager: ServiceManager,
        startup_manager: StartupManager,
        tray_manager: TrayManager,
    ) -> None:
        super().__init__()
        self.data_manager = data_manager
        self.app_manager = app_manager
        self.game_detector = game_detector
        self.session_manager = session_manager
        self.report_manager = report_manager
        self.report_generator = report_generator
        self.service_manager = service_manager
        self.startup_manager = startup_manager
        self.tray_manager = tray_manager
        self._force_quit = False

        self.setWindowTitle("PC Analytics")
        self.setWindowIcon(create_app_icon(64, "none"))
        self.resize(1220, 780)
        self.setMinimumSize(940, 620)

        # Layout shell
        central = QWidget()
        central.setObjectName("ContentArea")
        layout = QHBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.setCentralWidget(central)

        self.sidebar = Sidebar()
        layout.addWidget(self.sidebar)

        # Right column: compact global search bar + stacked pages
        right_col = QWidget()
        right_layout = QVBoxLayout(right_col)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(0)

        search_bar_wrap = QWidget()
        search_bar_wrap.setStyleSheet("padding: 10px 28px 0px 28px;")
        sb_row = QHBoxLayout(search_bar_wrap)
        sb_row.setContentsMargins(0, 0, 0, 0)
        self.global_search = QLineEdit()
        self.global_search.setPlaceholderText("Search games, apps, reports, or pages...  (Ctrl+K)")
        self.global_search.setClearButtonEnabled(True)
        self.global_search.setMinimumHeight(34)
        self._search_targets: dict[str, tuple[str, str]] = {}
        self._search_model = QStringListModel()
        self._search_completer = QCompleter(self._search_model, self)
        self._search_completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self._search_completer.setFilterMode(Qt.MatchFlag.MatchContains)
        self._search_completer.setMaxVisibleItems(10)
        self._search_completer.activated.connect(self._on_search_selected)
        self.global_search.setCompleter(self._search_completer)
        self.global_search.returnPressed.connect(self._on_search_enter)
        sb_row.addWidget(self.global_search, 1)
        right_layout.addWidget(search_bar_wrap)

        self.stack = QStackedWidget()
        right_layout.addWidget(self.stack, 1)
        layout.addWidget(right_col, 1)

        shortcut = QShortcut(QKeySequence("Ctrl+K"), self)
        shortcut.activated.connect(self.global_search.setFocus)

        # Instantiate all 7 pages
        self.overview_page = OverviewPage(data_manager, session_manager, report_generator)
        self.apps_page = ApplicationsPage(data_manager, app_manager, game_detector, session_manager)
        self.gaming_page = GamingPage(data_manager, game_detector, session_manager)
        self.timeline_page = TimelinePage(data_manager, session_manager)
        self.trends_page = TrendsPage(data_manager, session_manager, report_manager)
        self.reports_page = ReportsPage(report_manager, report_generator)
        self.settings_page = SettingsPage(data_manager, app_manager, game_detector, startup_manager)

        self._pages: dict[str, QWidget] = {
            "overview": self.overview_page,
            "applications": self.apps_page,
            "gaming": self.gaming_page,
            "timeline": self.timeline_page,
            "trends": self.trends_page,
            "reports": self.reports_page,
            "settings": self.settings_page,
        }
        for page in self._pages.values():
            self.stack.addWidget(page)

        # Wire navigation & signals
        self.sidebar.page_selected.connect(self.navigate)
        self.sidebar.toggle_tracking_requested.connect(self._toggle_tracking)

        self.service_manager.snapshot_ready.connect(self._on_snapshot)
        self.service_manager.status_changed.connect(self._on_status_changed)
        self.service_manager.report_generated.connect(self._on_report_generated)

        self.apps_page.classification_changed.connect(self.service_manager.apply_settings)
        self.apps_page.classification_changed.connect(self.settings_page.refresh)
        self.apps_page.classification_changed.connect(self._refresh_all_data_views)
        self.gaming_page.catalogue_changed.connect(self.settings_page.refresh)
        self.settings_page.theme_changed.connect(self.apply_theme)
        self.settings_page.settings_saved.connect(self.service_manager.apply_settings)
        self.settings_page.tracking_toggled.connect(
            lambda enabled: self.service_manager.resume() if enabled else self.service_manager.pause()
        )
        self.settings_page.data_reset.connect(self._on_data_reset)
        self.settings_page.catalogue_changed.connect(self._refresh_all_data_views)

        # Tray actions
        self.tray_manager.open_dashboard_requested.connect(self.show_and_raise)
        self.tray_manager.pause_requested.connect(self.service_manager.pause)
        self.tray_manager.resume_requested.connect(self.service_manager.resume)
        self.tray_manager.restart_service_requested.connect(self.service_manager.restart)
        self.tray_manager.open_data_folder_requested.connect(self._open_data_folder)
        self.tray_manager.exit_requested.connect(self.exit_application)

        # Periodic slower refresh for charts/tables on the active page (keeps CPU low)
        self._refresh_timer = QTimer(self)
        self._refresh_timer.setInterval(8000)
        self._refresh_timer.timeout.connect(self._refresh_current_page)
        self._refresh_timer.start()

        # Apply saved theme & show initial view
        self.apply_theme(data_manager.settings.get("theme", "dark"))
        self._rebuild_search_index()
        self.navigate("overview")
        self._refresh_all_data_views()

    def _rebuild_search_index(self) -> None:
        targets: dict[str, tuple[str, str]] = {}
        for key, title in (
            ("overview", "Overview"),
            ("applications", "Applications"),
            ("gaming", "Gaming"),
            ("timeline", "Activity Timeline"),
            ("trends", "Trends"),
            ("reports", "Reports"),
            ("settings", "Settings"),
        ):
            targets[f"Page: {title}"] = (key, "")

        for exe, meta in sorted(self.game_detector.get_all_games().items()):
            label = f"Game: {meta.get('name', exe)} ({meta.get('platform', 'Standalone')}) — {exe}"
            targets[label] = ("settings", exe)

        for app_info in self.app_manager.get_all_apps():
            exe = app_info["exe"]
            if app_info.get("is_game"):
                continue
            label = f"App: {app_info.get('display_name', exe)} ({app_info.get('category', 'Other')}) — {exe}"
            targets[label] = ("applications", exe)

        for rep in self.report_manager.list_reports():
            num = int(rep["cycle_number"])
            label = f"Report #{num:03d}: {rep['start_date']} to {rep['end_date']}"
            targets[label] = ("reports", "")

        self._search_targets = targets
        self._search_model.setStringList(list(targets.keys()))

    def _on_search_selected(self, label: str) -> None:
        target = self._search_targets.get(label)
        if not target:
            return
        page_key, query = target
        self.navigate(page_key)
        if page_key == "settings" and query:
            self.settings_page.game_search.setText(query)
        elif page_key == "applications" and query:
            self.apps_page.search_input.setText(query)
        self.global_search.clear()

    def _on_search_enter(self) -> None:
        text = self.global_search.text().strip().lower()
        if not text:
            return
        for label in self._search_targets:
            if text in label.lower():
                self._on_search_selected(label)
                return
        # Fallback: filter Game Catalogue in Settings
        self.navigate("settings")
        self.settings_page.game_search.setText(text)
        self.global_search.clear()

    def apply_theme(self, theme: str) -> None:
        self.setStyleSheet(build_stylesheet(theme))
        self.overview_page.apply_theme(theme)
        self.gaming_page.apply_theme(theme)
        self.timeline_page.apply_theme(theme)
        self.trends_page.apply_theme(theme)

    def navigate(self, key: str) -> None:
        page = self._pages.get(key)
        if page is None:
            return
        self.sidebar.set_active(key)
        self.stack.setCurrentWidget(page)
        self._refresh_current_page()

    def _refresh_current_page(self) -> None:
        cur = self.stack.currentWidget()
        if cur is self.apps_page:
            self.apps_page.set_running_apps(self.service_manager.running_apps_set)
        if hasattr(cur, "refresh"):
            cur.refresh()

    def _refresh_all_data_views(self) -> None:
        self._rebuild_search_index()
        self.apps_page.set_running_apps(self.service_manager.running_apps_set)
        for page in (
            self.overview_page,
            self.apps_page,
            self.gaming_page,
            self.timeline_page,
            self.trends_page,
            self.reports_page,
        ):
            page.refresh()

    def _on_snapshot(self, snap: dict) -> None:
        self.overview_page.update_live(snap)
        if self.stack.currentWidget() is self.apps_page:
            self.apps_page.set_running_apps(set(snap.get("running_exes", [])))

    def _on_status_changed(self, status: str) -> None:
        active = status == "active"
        self.sidebar.set_tracking_status(active)
        self.tray_manager.set_status(status)

    def _on_report_generated(self, report: dict) -> None:
        self.tray_manager.notify(
            "PC Analytics — Report Ready",
            f"30-day cycle #{int(report['cycle_number']):03d} report has been saved locally.",
        )
        self.reports_page.refresh()

    def _on_data_reset(self) -> None:
        self.session_manager.reload_today()
        self.app_manager.reload()
        self._refresh_all_data_views()

    def _toggle_tracking(self) -> None:
        if self.service_manager.is_paused:
            self.service_manager.resume()
        else:
            self.service_manager.pause()

    def _open_data_folder(self) -> None:
        folder = str(self.data_manager.data_dir)
        os.makedirs(folder, exist_ok=True)
        if sys.platform == "win32":
            os.startfile(folder)
        else:
            subprocess.Popen(["xdg-open", folder])

    def show_and_raise(self) -> None:
        self.showNormal()
        self.activateWindow()
        self.raise_()

    def exit_application(self) -> None:
        self._force_quit = True
        self.close()

    def closeEvent(self, event: QCloseEvent) -> None:
        if not self._force_quit and self.data_manager.settings.get("minimize_to_tray", True):
            event.ignore()
            self.hide()
            self.tray_manager.notify(
                "PC Analytics",
                "Still running in the system tray. Right-click the tray icon to pause or exit.",
            )
            return
        self._refresh_timer.stop()
        self.service_manager.stop()
        self.tray_manager.hide()
        event.accept()

"""Unit and integration tests for PC Analytics core, storage, reporting, services, and UI."""

from __future__ import annotations

import ctypes
import json
import os
import shutil
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.application_manager import ApplicationManager
from core.foreground_monitor import ForegroundMonitor
from core.game_detector import GameDetector
from core.idle_monitor import IdleMonitor
from core.models import format_duration
from core.process_monitor import ProcessMonitor
from core.report_generator import ReportGenerator
from core.session_manager import SessionManager
from core.tracker import TrackerWorker
from services.startup_manager import StartupManager
from storage.data_manager import DataManager
from storage.json_manager import JsonManager
from storage.report_manager import ReportManager


class _TempWorkspaceTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="pca_test_"))
        self.cfg_dir = self.tmp / "config"
        self.data_dir = self.tmp / "data"
        self.cfg_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / "config" / "settings.json", self.cfg_dir / "settings.json")
        shutil.copy2(ROOT / "config" / "game_catalogue.json", self.cfg_dir / "game_catalogue.json")
        self.dm = DataManager(data_dir=self.data_dir, config_dir=self.cfg_dir)
        self.gd = GameDetector(self.dm)
        self.am = ApplicationManager(self.dm, self.gd)
        self.rm = ReportManager(self.dm.dirs["reports"])
        self.rg = ReportGenerator(self.dm, self.rm)
        self.sm = SessionManager(self.dm, self.am)

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)


class TestJsonStorage(_TempWorkspaceTestCase):
    def test_atomic_write_backup_and_recovery(self) -> None:
        target = self.tmp / "sample.json"
        JsonManager.write_atomic(target, {"a": 1, "b": "ok"}, backup=True)
        # Second write creates .bak with {"a": 1, "b": "ok"}
        JsonManager.write_atomic(target, {"a": 2, "b": "updated"}, backup=True)
        self.assertTrue(target.with_suffix(".json.bak").exists())

        # Corrupt primary file
        target.write_text("{corrupt json!!!", encoding="utf-8")
        data, recovered = JsonManager.read_safe(target, default={}, validator=lambda d: isinstance(d, dict))
        self.assertTrue(recovered)
        self.assertEqual(data["a"], 1)
        # Corrupt copy was preserved
        corrupt_copies = list(self.tmp.glob("sample.corrupt.*.json"))
        self.assertEqual(len(corrupt_copies), 1)

    def test_data_export_and_delete(self) -> None:
        self.dm.save_daily({
            "schema_version": 1,
            "date": "2026-12-01",
            "timezone": "+06:00",
            "has_data": True,
            "tracking_seconds": 100.0,
            "foreground_seconds": 80.0,
            "idle_seconds": 20.0,
            "gaming_seconds": 0.0,
            "apps": {},
            "sessions": [],
        })
        export_path = self.tmp / "export.json"
        self.dm.export_all_data(export_path)
        bundle = json.loads(export_path.read_text(encoding="utf-8"))
        self.assertIn("2026-12-01", bundle["daily"])

        self.dm.delete_all_data()
        self.assertEqual(self.dm.list_daily_dates(), [])


class TestMonitors(unittest.TestCase):
    def test_process_monitor_groups_multiprocess_and_filters_system(self) -> None:
        fake_procs = [
            SimpleNamespace(info={"pid": 10, "name": "chrome.exe"}),
            SimpleNamespace(info={"pid": 11, "name": "Chrome.exe"}),
            SimpleNamespace(info={"pid": 12, "name": "svchost.exe"}),
            SimpleNamespace(info={"pid": 13, "name": "Code.exe"}),
            SimpleNamespace(info={"pid": 14, "name": "explorer.exe"}),
            SimpleNamespace(info={"pid": 15, "name": "bravecrashhandler.exe"}),
            SimpleNamespace(info={"pid": 16, "name": "amdfendrsr.exe"}),
            SimpleNamespace(info={"pid": 17, "name": "msedgewebview2.exe"}),
            SimpleNamespace(info={"pid": 18, "name": "shellhost.exe"}),
            SimpleNamespace(info={"pid": 19, "name": "PC-Analytics.exe"}),
            SimpleNamespace(info={"pid": 20, "name": "brave.exe"}),
            SimpleNamespace(info={"pid": 21, "name": "steamwebhelper.exe"}),
            SimpleNamespace(info={"pid": 22, "name": "gameoverlayui.exe"}),
            SimpleNamespace(info={"pid": 23, "name": "epicwebhelper.exe"}),
        ]
        pm = ProcessMonitor(ignore_system=True, ignored_exes={"brave.exe"})
        with patch("psutil.process_iter", return_value=fake_procs):
            apps = pm.get_running_apps()
        self.assertIn("chrome.exe", apps)
        self.assertEqual(apps["chrome.exe"].pid_count, 2)
        self.assertIn("code.exe", apps)
        for noise in (
            "svchost.exe",
            "explorer.exe",
            "bravecrashhandler.exe",
            "amdfendrsr.exe",
            "msedgewebview2.exe",
            "shellhost.exe",
            "pc-analytics.exe",
            "brave.exe",
            "steamwebhelper.exe",
            "gameoverlayui.exe",
            "epicwebhelper.exe",
        ):
            self.assertNotIn(noise, apps)

    def test_foreground_monitor_mocked_win32(self) -> None:
        fm = ForegroundMonitor()
        fake_user32 = MagicMock()
        fake_user32.GetForegroundWindow.return_value = 999

        def fake_get_pid(hwnd, pid_ptr):
            ctypes.cast(pid_ptr, ctypes.POINTER(ctypes.c_ulong)).contents.value = 4242
            return 1

        fake_user32.GetWindowThreadProcessId.side_effect = fake_get_pid
        fm._user32 = fake_user32

        fake_proc = MagicMock()
        fake_proc.name.return_value = "Code.exe"
        with patch("psutil.Process", return_value=fake_proc):
            exe, raw = fm.get_foreground_exe()
        self.assertEqual(exe, "code.exe")
        self.assertEqual(raw, "Code.exe")

    def test_idle_monitor_tick_wraparound(self) -> None:
        im = IdleMonitor(idle_threshold_seconds=60)
        fake_user32 = MagicMock()
        fake_kernel32 = MagicMock()

        # Simulate tick counter wrapped past 0xFFFFFFFF (dwTime = 0xFFFF0000, tick = 0x00010000 -> delta = 0x20000 = 131.072s)
        def fake_get_last_input(ptr):
            info = ctypes.cast(ptr, ctypes.POINTER(ctypes.c_uint * 2)).contents
            info[1] = 0xFFFF0000
            return 1

        fake_user32.GetLastInputInfo.side_effect = fake_get_last_input
        fake_kernel32.GetTickCount.return_value = 0x00010000
        im._user32 = fake_user32
        im._kernel32 = fake_kernel32

        is_idle, secs = im.is_idle()
        self.assertTrue(is_idle)
        self.assertAlmostEqual(secs, 131.072, places=2)


class TestGameAndAppClassification(_TempWorkspaceTestCase):
    def test_launchers_never_detected_as_games(self) -> None:
        for launcher in ("steam.exe", "epicgameslauncher.exe", "riotclientservices.exe", "battle.net.exe", "eadesktop.exe"):
            self.assertFalse(self.gd.is_game(launcher), f"{launcher} must NOT count as a game")

    def test_catalogue_games_detected_across_platforms(self) -> None:
        self.assertEqual(self.gd.detect_game("cs2.exe")["name"], "Counter-Strike 2")
        self.assertEqual(self.gd.detect_game("fortniteclient-win64-shipping.exe")["platform"], "Epic Games")
        self.assertEqual(self.gd.detect_game("valorant-win64-shipping.exe")["platform"], "Riot Games")
        self.assertEqual(self.gd.detect_game("overwatch.exe")["platform"], "Battle.net")
        self.assertEqual(self.gd.detect_game("pcsx2-qt.exe")["platform"], "Emulator")

    def test_user_override_and_aliases(self) -> None:
        self.am.update_app("mytool.exe", custom_name="My Game Tool", custom_category="Games", aliases=["mytool_dx12.exe"])
        self.assertEqual(self.am.resolve_canonical("mytool_dx12.exe"), "mytool.exe")
        info = self.am.get_info("mytool_dx12.exe")
        self.assertEqual(info["display_name"], "My Game Tool")
        self.assertTrue(info["is_game"])

        # Reclassify a known game to non-game
        self.am.update_app("cs2.exe", custom_category="Utilities")
        self.assertFalse(self.am.get_info("cs2.exe")["is_game"])


class TestSessionAndReporting(_TempWorkspaceTestCase):
    def test_metrics_separated_and_sleep_gap_ignored(self) -> None:
        self.dm.settings["only_track_listed_apps"] = False
        tz = timezone(timedelta(hours=6))
        t0 = datetime(2026, 12, 20, 10, 0, 0, tzinfo=tz)
        running = {"code.exe": "Code.exe", "steam.exe": "steam.exe"}

        # 5 ticks of active coding (10s total)
        for i in range(5):
            self.sm.process_tick(2.0, running, "code.exe", is_idle=False, timestamp=t0 + timedelta(seconds=i * 2))

        # Sleep gap of 600s MUST be ignored
        self.sm.process_tick(600.0, running, "code.exe", is_idle=False, timestamp=t0 + timedelta(seconds=610))

        # 3 ticks idle (6s) — foreground must NOT increase
        for i in range(3):
            self.sm.process_tick(2.0, running, "code.exe", is_idle=True, timestamp=t0 + timedelta(seconds=612 + i * 2))

        # 4 ticks playing CS2 while Steam is also open (8s gaming)
        gaming_running = {"code.exe": "Code.exe", "steam.exe": "steam.exe", "cs2.exe": "cs2.exe"}
        for i in range(4):
            self.sm.process_tick(2.0, gaming_running, "cs2.exe", is_idle=False, timestamp=t0 + timedelta(seconds=620 + i * 2))

        self.sm.close_all_sessions(t0 + timedelta(seconds=630))
        rec = self.sm.current_record

        self.assertAlmostEqual(rec["tracking_seconds"], 24.0)
        self.assertAlmostEqual(rec["foreground_seconds"], 18.0)
        self.assertAlmostEqual(rec["gaming_seconds"], 8.0)
        # Idle time = total online (tracking) time - gaming time = 24 - 8 = 16
        self.assertAlmostEqual(rec["idle_seconds"], 16.0)
        # Keyboard/mouse inactivity is still kept separately
        self.assertAlmostEqual(rec["input_idle_seconds"], 6.0)
        # Running duration for code.exe covers all 24s; foreground covers only 10s
        self.assertAlmostEqual(rec["apps"]["code.exe"]["running_seconds"], 24.0)
        self.assertAlmostEqual(rec["apps"]["code.exe"]["foreground_seconds"], 10.0)
        # Steam launcher did NOT create a game session
        game_sessions = [s for s in rec["sessions"] if s["type"] == "game"]
        self.assertEqual(len(game_sessions), 1)
        self.assertEqual(game_sessions[0]["exe"], "cs2.exe")

    def test_day_rollover_rotates_record(self) -> None:
        self.dm.settings["only_track_listed_apps"] = False
        tz = timezone(timedelta(hours=6))
        d1 = datetime(2026, 12, 20, 23, 59, 50, tzinfo=tz)
        d2 = datetime(2026, 12, 21, 0, 0, 2, tzinfo=tz)
        self.sm.process_tick(2.0, {"code.exe": "Code.exe"}, "code.exe", False, timestamp=d1)
        self.assertEqual(self.sm.current_date, "2026-12-20")
        self.sm.process_tick(2.0, {"code.exe": "Code.exe"}, "code.exe", False, timestamp=d2)
        self.assertEqual(self.sm.current_date, "2026-12-21")
        self.assertIsNotNone(self.dm.load_daily("2026-12-20"))

    def test_thirty_day_reporting_cycles_and_unavailable_days(self) -> None:
        start = date(2026, 10, 1)
        self.dm.save_cycle_state({
            "schema_version": 1,
            "cycle_number": 1,
            "cycle_start_date": start.isoformat(),
            "last_completed_end_date": None,
        })
        # Write only 2 tracked days out of 30 (28 unavailable — must NOT be faked!)
        for offset, fg, gm in ((0, 3600.0, 1800.0), (5, 7200.0, 0.0)):
            ds = (start + timedelta(days=offset)).isoformat()
            self.dm.save_daily({
                "schema_version": 1,
                "date": ds,
                "timezone": "+06:00",
                "has_data": True,
                "tracking_seconds": fg + 600.0,
                "foreground_seconds": fg,
                "idle_seconds": 600.0,
                "gaming_seconds": gm,
                "apps": {
                    "code.exe": {"running_seconds": fg + 600.0, "foreground_seconds": fg, "display_name": "VS Code", "category": "Development", "is_game": False}
                },
                "sessions": [
                    {"type": "foreground", "exe": "code.exe", "display_name": "VS Code", "category": "Development", "is_game": False, "start": f"{ds}T10:00:00+06:00", "end": f"{ds}T11:00:00+06:00", "duration": fg}
                ],
            })

        # On day 30, cycle is NOT finished yet
        self.assertEqual(self.rg.check_and_finalize_completed_cycles(start + timedelta(days=29)), [])

        # On day 31, cycle #1 finalizes cleanly and cycle #2 begins
        generated = self.rg.check_and_finalize_completed_cycles(start + timedelta(days=30))
        self.assertEqual(len(generated), 1)
        rep = generated[0]
        self.assertEqual(rep["cycle_number"], 1)
        self.assertEqual(rep["days_with_data"], 2)
        self.assertEqual(rep["days_unavailable"], 28)
        # Average strictly over 2 tracked days: (3600+7200)/2 = 5400
        self.assertAlmostEqual(rep["daily_averages"]["foreground_seconds"], 5400.0)
        self.assertTrue((self.dm.dirs["reports"] / "report_001.json").exists())

        # Cycle 2 compares against cycle 1
        state = self.dm.load_cycle_state("")
        self.assertEqual(state["cycle_number"], 2)
        self.assertEqual(state["cycle_start_date"], "2026-10-31")

    def test_tracker_pause_and_resume(self) -> None:
        worker = TrackerWorker(self.dm, self.sm, self.rg)
        self.assertFalse(worker.is_paused)
        worker.pause()
        self.assertTrue(worker.is_paused)
        worker.resume()
        self.assertFalse(worker.is_paused)

    def test_only_track_listed_apps_mode(self) -> None:
        self.dm.settings["only_track_listed_apps"] = True
        tz = timezone(timedelta(hours=6))
        t0 = datetime(2026, 12, 24, 12, 0, 0, tzinfo=tz)
        running = {"brave.exe": "brave.exe", "cs2.exe": "cs2.exe"}
        self.sm.process_tick(4.0, running, "brave.exe", is_idle=False, timestamp=t0)
        self.sm.process_tick(4.0, running, "cs2.exe", is_idle=False, timestamp=t0 + timedelta(seconds=4))
        rec = self.sm.current_record
        self.assertNotIn("brave.exe", rec["apps"])
        self.assertIn("cs2.exe", rec["apps"])
        self.assertAlmostEqual(rec["gaming_seconds"], 8.0)
        self.assertAlmostEqual(rec["foreground_seconds"], 4.0)
        self.assertAlmostEqual(rec["idle_seconds"], 0.0)


class TestStartupManager(unittest.TestCase):
    def test_startup_enable_check_disable_mocked_winreg(self) -> None:
        store: dict[str, str] = {}

        class _FakeKey:
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False

        fake_winreg = MagicMock()
        fake_winreg.HKEY_CURRENT_USER = 1
        fake_winreg.KEY_READ = 1
        fake_winreg.KEY_SET_VALUE = 2
        fake_winreg.REG_SZ = 1
        fake_winreg.CreateKeyEx.return_value = _FakeKey()
        fake_winreg.OpenKey.return_value = _FakeKey()
        fake_winreg.SetValueEx.side_effect = lambda k, n, r, t, v: store.__setitem__(n, v)

        def fake_query(k, n):
            if n not in store:
                raise FileNotFoundError()
            return store[n], 1

        def fake_delete(k, n):
            if n not in store:
                raise FileNotFoundError()
            del store[n]

        fake_winreg.QueryValueEx.side_effect = fake_query
        fake_winreg.DeleteValue.side_effect = fake_delete

        mgr = StartupManager(reg_module=fake_winreg)
        self.assertFalse(mgr.is_enabled())
        self.assertTrue(mgr.enable(command='"C:\\PC-Analytics.exe" --minimized'))
        self.assertTrue(mgr.is_enabled())
        self.assertIn("PC-Analytics.exe", mgr.get_command() or "")
        self.assertTrue(mgr.disable())
        self.assertFalse(mgr.is_enabled())


class TestUISmoke(_TempWorkspaceTestCase):
    def test_main_window_pages_and_themes(self) -> None:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication
        from services.service_manager import ServiceManager
        from services.tray_manager import TrayManager
        from ui.main_window import MainWindow

        app = QApplication.instance() or QApplication(sys.argv)
        svc = ServiceManager(self.dm, self.sm, self.rg)
        tray = TrayManager()
        startup = StartupManager(reg_module=None)
        startup._winreg = None

        win = MainWindow(self.dm, self.am, self.gd, self.sm, self.rm, self.rg, svc, startup, tray)
        for key in ("overview", "applications", "gaming", "timeline", "trends", "reports", "settings"):
            win.navigate(key)
        # Global search finds games in catalogue and jumps cleanly
        self.assertGreater(len(win._search_targets), 300)
        win.global_search.setText("forza")
        win._on_search_enter()
        self.assertEqual(win.stack.currentWidget(), win.settings_page)
        win.apply_theme("light")
        win.apply_theme("dark")
        self.assertEqual(format_duration(3665), "1h 01m")
        win.exit_application()
        app.processEvents()


if __name__ == "__main__":
    unittest.main(verbosity=2)

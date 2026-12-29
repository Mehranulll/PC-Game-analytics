"""Native PySide6 setup wizard that installs PC Analytics, configures AppData, shortcuts & startup."""

from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWizard,
    QWizardPage,
)

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from services.startup_manager import RUN_KEY_PATH, APP_VALUE_NAME
from services.tray_manager import create_app_icon
from ui.styles.themes import build_stylesheet

APP_VERSION = "1.0.0"
UNINSTALL_KEY_PATH = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\PCAnalytics"


def _bundle_dir() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)
    return ROOT


def _default_install_dir() -> str:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return str(Path(base) / "Programs" / "PC-Analytics")


def _default_data_dir() -> str:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return str(Path(base) / "PC-Analytics" / "data")


def _create_shortcut(lnk_path: Path, target_exe: Path, work_dir: Path, desc: str) -> bool:
    try:
        import win32com.client
        shell = win32com.client.Dispatch("WScript.Shell")
        shortcut = shell.CreateShortCut(str(lnk_path))
        shortcut.Targetpath = str(target_exe)
        shortcut.WorkingDirectory = str(work_dir)
        shortcut.Description = desc
        shortcut.IconLocation = f"{target_exe},0"
        shortcut.save()
        return True
    except Exception:
        return False


def _register_startup(exe_path: Path, start_minimized: bool = True) -> bool:
    if sys.platform != "win32":
        return False
    import winreg
    flag = " --minimized" if start_minimized else ""
    cmd = f'"{exe_path}"{flag}'
    try:
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, RUN_KEY_PATH, 0, winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, APP_VALUE_NAME, 0, winreg.REG_SZ, cmd)
        return True
    except OSError:
        return False


def _write_uninstaller(install_dir: Path, config_dir: Path, exe_path: Path) -> Path:
    uninst_bat = install_dir / "Uninstall-PC-Analytics.bat"
    desktop = Path.home() / "Desktop" / "PC Analytics.lnk"
    start_menu = Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "PC Analytics.lnk"
    script = f"""@echo off
title Uninstall PC Analytics
echo Stopping PC Analytics...
taskkill /IM PC-Analytics.exe /F >nul 2>&1
echo Removing startup entry and uninstall registration...
reg delete "HKCU\\{RUN_KEY_PATH}" /v "{APP_VALUE_NAME}" /f >nul 2>&1
reg delete "HKCU\\{UNINSTALL_KEY_PATH}" /f >nul 2>&1
echo Removing shortcuts...
del /q "{desktop}" >nul 2>&1
del /q "{start_menu}" >nul 2>&1
echo Removing installed files...
del /q "{exe_path}" >nul 2>&1
echo.
echo PC Analytics has been uninstalled.
echo Your saved activity data in AppData was kept for safety ({config_dir.parent}).
pause
"""
    uninst_bat.write_text(script, encoding="utf-8")

    if sys.platform == "win32":
        import winreg
        try:
            with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY_PATH, 0, winreg.KEY_SET_VALUE) as key:
                winreg.SetValueEx(key, "DisplayName", 0, winreg.REG_SZ, "PC Analytics")
                winreg.SetValueEx(key, "DisplayVersion", 0, winreg.REG_SZ, APP_VERSION)
                winreg.SetValueEx(key, "Publisher", 0, winreg.REG_SZ, "PC Analytics")
                winreg.SetValueEx(key, "InstallLocation", 0, winreg.REG_SZ, str(install_dir))
                winreg.SetValueEx(key, "DisplayIcon", 0, winreg.REG_SZ, f"{exe_path},0")
                winreg.SetValueEx(key, "UninstallString", 0, winreg.REG_SZ, f'"{uninst_bat}"')
                winreg.SetValueEx(key, "NoModify", 0, winreg.REG_DWORD, 1)
                winreg.SetValueEx(key, "NoRepair", 0, winreg.REG_DWORD, 1)
        except OSError:
            pass
    return uninst_bat


class WelcomePage(QWizardPage):
    def __init__(self) -> None:
        super().__init__()
        self.setTitle("Welcome to PC Analytics Setup")
        self.setSubTitle(f"Version {APP_VERSION} • 100% Offline • Privacy-First")
        layout = QVBoxLayout(self)
        layout.setSpacing(14)

        desc = QLabel(
            "This wizard will install PC Analytics on your computer, set up your permanent "
            "AppData storage folder, create optional shortcuts, and add PC Analytics to "
            "Windows Startup Apps.\n\n"
            "• Zero cloud sync, zero telemetry, zero accounts\n"
            "• Tracks only configured games and usage timestamps\n"
            "• Stores everything locally in clean JSON files"
        )
        desc.setWordWrap(True)
        layout.addWidget(desc)
        layout.addStretch()


class PathsPage(QWizardPage):
    def __init__(self) -> None:
        super().__init__()
        self.setTitle("Choose Install & Data Folders")
        self.setSubTitle("Select permanent locations for the app and its local JSON history")
        form = QFormLayout(self)
        form.setSpacing(14)

        self.install_edit = QLineEdit(_default_install_dir())
        ibtn = QPushButton("Browse...")
        ibtn.clicked.connect(lambda: self._browse(self.install_edit))
        irow = QHBoxLayout()
        irow.addWidget(self.install_edit, 1)
        irow.addWidget(ibtn)
        form.addRow("Install Folder:", irow)

        self.data_edit = QLineEdit(_default_data_dir())
        dbtn = QPushButton("Browse...")
        dbtn.clicked.connect(lambda: self._browse(self.data_edit))
        drow = QHBoxLayout()
        drow.addWidget(self.data_edit, 1)
        drow.addWidget(dbtn)
        form.addRow("AppData Folder:", drow)

        self.registerField("install_dir*", self.install_edit)
        self.registerField("data_dir*", self.data_edit)

    def _browse(self, target: QLineEdit) -> None:
        chosen = QFileDialog.getExistingDirectory(self, "Select Folder", target.text())
        if chosen:
            target.setText(chosen)


class OptionsPage(QWizardPage):
    def __init__(self) -> None:
        super().__init__()
        self.setTitle("Installation Options")
        self.setSubTitle("Configure Windows Startup, shortcuts, and initial launch")
        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        self.startup_chk = QCheckBox("Add PC Analytics to Windows Startup Apps (starts minimized in tray)")
        self.startup_chk.setChecked(True)
        self.desktop_chk = QCheckBox("Create Desktop shortcut")
        self.desktop_chk.setChecked(True)
        self.menu_chk = QCheckBox("Create Start Menu shortcut")
        self.menu_chk.setChecked(True)
        self.allowlist_chk = QCheckBox("Enable Allowlist Mode (only track games in the catalogue)")
        self.allowlist_chk.setChecked(True)
        self.launch_chk = QCheckBox("Launch PC Analytics when setup finishes")
        self.launch_chk.setChecked(True)

        for chk in (self.startup_chk, self.desktop_chk, self.menu_chk, self.allowlist_chk, self.launch_chk):
            layout.addWidget(chk)
        layout.addStretch()

        self.registerField("opt_startup", self.startup_chk)
        self.registerField("opt_desktop", self.desktop_chk)
        self.registerField("opt_menu", self.menu_chk)
        self.registerField("opt_allowlist", self.allowlist_chk)
        self.registerField("opt_launch", self.launch_chk)


class InstallPage(QWizardPage):
    def __init__(self) -> None:
        super().__init__()
        self.setTitle("Installing PC Analytics")
        self.setSubTitle("Setting up permanent folders and Windows integration...")
        self._installed = False
        self._exe_path: Path | None = None
        self._summary = ""

        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        self.status_lbl = QLabel("Ready to install.")
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.log_lbl = QLabel("")
        self.log_lbl.setWordWrap(True)
        self.log_lbl.setObjectName("MutedText")
        layout.addWidget(self.status_lbl)
        layout.addWidget(self.progress)
        layout.addWidget(self.log_lbl)
        layout.addStretch()

    def isComplete(self) -> bool:
        return self._installed

    def initializePage(self) -> None:
        if self._installed:
            return
        try:
            self._perform_install()
            self._installed = True
            self.setTitle("Installation Complete")
            self.setSubTitle("PC Analytics is ready to use.")
            self.completeChanged.emit()
        except Exception as exc:
            self.status_lbl.setText("Installation failed.")
            QMessageBox.critical(self, "Install Error", str(exc))

    def _perform_install(self) -> None:
        install_dir = Path(self.field("install_dir"))
        data_dir = Path(self.field("data_dir"))
        local_root = Path(os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")) / "PC-Analytics"
        config_dir = local_root / "config"

        # 1. Locate bundled PC-Analytics.exe
        bundle = _bundle_dir()
        src_exe = bundle / "payload" / "PC-Analytics.exe"
        if not src_exe.exists():
            src_exe = ROOT / "dist" / "PC-Analytics.exe"
        if not src_exe.exists():
            raise FileNotFoundError(f"Could not locate PC-Analytics.exe (checked {src_exe}).")

        self.status_lbl.setText("Creating permanent directories...")
        self.progress.setValue(20)
        QApplication.processEvents()
        install_dir.mkdir(parents=True, exist_ok=True)
        config_dir.mkdir(parents=True, exist_ok=True)
        for sub in ("daily", "applications", "reports"):
            (data_dir / sub).mkdir(parents=True, exist_ok=True)

        # 2. Copy executable
        self.status_lbl.setText("Copying PC-Analytics.exe...")
        self.progress.setValue(45)
        QApplication.processEvents()
        dest_exe = install_dir / "PC-Analytics.exe"
        shutil.copy2(src_exe, dest_exe)
        self._exe_path = dest_exe

        # 3. Write AppData config files
        self.status_lbl.setText("Configuring AppData and game catalogue...")
        self.progress.setValue(65)
        QApplication.processEvents()
        src_cfg_dir = bundle / "config"
        if not src_cfg_dir.exists():
            src_cfg_dir = ROOT / "config"

        src_cat = src_cfg_dir / "game_catalogue.json"
        dest_cat = config_dir / "game_catalogue.json"
        if src_cat.exists():
            if not dest_cat.exists():
                shutil.copy2(src_cat, dest_cat)
            else:
                b_cat = json.loads(src_cat.read_text(encoding="utf-8"))
                u_cat = json.loads(dest_cat.read_text(encoding="utf-8"))
                u_games = u_cat.setdefault("games", {})
                for k, v in b_cat.get("games", {}).items():
                    u_games.setdefault(k, v)
                u_cat["schema_version"] = max(int(u_cat.get("schema_version", 1)), int(b_cat.get("schema_version", 1)))
                dest_cat.write_text(json.dumps(u_cat, indent=2, ensure_ascii=False), encoding="utf-8")

        settings_path = config_dir / "settings.json"
        settings = json.loads((src_cfg_dir / "settings.json").read_text(encoding="utf-8")) if (src_cfg_dir / "settings.json").exists() else {}
        if settings_path.exists():
            try:
                settings.update(json.loads(settings_path.read_text(encoding="utf-8")))
            except Exception:
                pass
        settings["data_dir"] = str(data_dir)
        settings["only_track_listed_apps"] = bool(self.field("opt_allowlist"))
        settings["launch_on_startup"] = bool(self.field("opt_startup"))
        settings_path.write_text(json.dumps(settings, indent=2, ensure_ascii=False), encoding="utf-8")

        # 4. Startup, shortcuts, uninstaller
        notes = [f"• Installed to: {dest_exe}", f"• AppData folder: {data_dir}"]
        self.status_lbl.setText("Registering shortcuts and startup entry...")
        self.progress.setValue(85)
        QApplication.processEvents()

        if self.field("opt_startup") and _register_startup(dest_exe, start_minimized=True):
            notes.append("• Added to Windows Startup Apps")
        if self.field("opt_desktop"):
            lnk = Path.home() / "Desktop" / "PC Analytics.lnk"
            if _create_shortcut(lnk, dest_exe, install_dir, "PC Analytics — Local Usage Tracker"):
                notes.append("• Created Desktop shortcut")
        if self.field("opt_menu"):
            menu_dir = Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs"
            menu_dir.mkdir(parents=True, exist_ok=True)
            if _create_shortcut(menu_dir / "PC Analytics.lnk", dest_exe, install_dir, "PC Analytics — Local Usage Tracker"):
                notes.append("• Created Start Menu shortcut")

        uninst = _write_uninstaller(install_dir, config_dir, dest_exe)
        notes.append(f"• Uninstaller: {uninst.name}")

        self.progress.setValue(100)
        self.status_lbl.setText("Setup finished successfully!")
        self.log_lbl.setText("\n".join(notes))


class SetupWizard(QWizard):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(f"PC Analytics Setup v{APP_VERSION}")
        self.setWindowIcon(create_app_icon(64, "none"))
        self.setWizardStyle(QWizard.WizardStyle.ModernStyle)
        self.setMinimumSize(620, 440)
        self.setStyleSheet(build_stylesheet("dark"))

        self.addPage(WelcomePage())
        self.addPage(PathsPage())
        self.addPage(OptionsPage())
        self.install_page = InstallPage()
        self.addPage(self.install_page)

        self.setButtonText(QWizard.WizardButton.FinishButton, "Finish")

    def accept(self) -> None:
        if self.field("opt_launch") and self.install_page._exe_path and self.install_page._exe_path.exists():
            import subprocess
            subprocess.Popen([str(self.install_page._exe_path)], cwd=str(self.install_page._exe_path.parent))
        super().accept()


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("PC Analytics Setup")
    wiz = SetupWizard()
    wiz.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())

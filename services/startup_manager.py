"""Transparent, user-removable Windows login startup via HKCU Run registry key."""

from __future__ import annotations

import logging
import sys
from pathlib import Path

from core.paths import is_frozen

logger = logging.getLogger(__name__)

RUN_KEY_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
APP_VALUE_NAME = "PCAnalytics"


def _build_launch_command(start_minimized: bool = True) -> str:
    if is_frozen():
        exe_path = str(Path(sys.executable).resolve())
        flag = " --minimized" if start_minimized else ""
        return f'"{exe_path}"{flag}'
    # Source mode: launch main.py with pythonw.exe when available to avoid console popup
    py_exe = Path(sys.executable).resolve()
    pythonw = py_exe.with_name("pythonw.exe")
    runner = str(pythonw if pythonw.exists() else py_exe)
    main_script = str(Path(__file__).resolve().parent.parent / "main.py")
    flag = " --minimized" if start_minimized else ""
    return f'"{runner}" "{main_script}"{flag}'


class StartupManager:
    """Installs, checks, and removes the Windows HKCU Run startup entry."""

    def __init__(self, value_name: str = APP_VALUE_NAME, reg_module=None) -> None:
        self.value_name = value_name
        self._winreg = reg_module
        if self._winreg is None and sys.platform == "win32":
            import winreg
            self._winreg = winreg

    def is_supported(self) -> bool:
        return self._winreg is not None

    def is_enabled(self) -> bool:
        if not self._winreg:
            return False
        try:
            with self._winreg.OpenKey(
                self._winreg.HKEY_CURRENT_USER, RUN_KEY_PATH, 0, self._winreg.KEY_READ
            ) as key:
                val, _ = self._winreg.QueryValueEx(key, self.value_name)
                return bool(val)
        except FileNotFoundError:
            return False
        except OSError as exc:
            logger.debug("Could not read startup registry key: %s", exc)
            return False

    def get_command(self) -> str | None:
        if not self._winreg:
            return None
        try:
            with self._winreg.OpenKey(
                self._winreg.HKEY_CURRENT_USER, RUN_KEY_PATH, 0, self._winreg.KEY_READ
            ) as key:
                val, _ = self._winreg.QueryValueEx(key, self.value_name)
                return str(val)
        except (FileNotFoundError, OSError):
            return None

    def enable(self, command: str | None = None, start_minimized: bool = True) -> bool:
        if not self._winreg:
            return False
        cmd = command or _build_launch_command(start_minimized=start_minimized)
        try:
            with self._winreg.CreateKeyEx(
                self._winreg.HKEY_CURRENT_USER, RUN_KEY_PATH, 0, self._winreg.KEY_SET_VALUE
            ) as key:
                self._winreg.SetValueEx(key, self.value_name, 0, self._winreg.REG_SZ, cmd)
            logger.info("Enabled Windows startup entry: %s -> %s", self.value_name, cmd)
            return True
        except OSError as exc:
            logger.error("Failed to enable startup entry: %s", exc)
            return False

    def disable(self) -> bool:
        if not self._winreg:
            return False
        try:
            with self._winreg.OpenKey(
                self._winreg.HKEY_CURRENT_USER, RUN_KEY_PATH, 0, self._winreg.KEY_SET_VALUE
            ) as key:
                self._winreg.DeleteValue(key, self.value_name)
            logger.info("Removed Windows startup entry: %s", self.value_name)
            return True
        except FileNotFoundError:
            return True
        except OSError as exc:
            logger.error("Failed to disable startup entry: %s", exc)
            return False

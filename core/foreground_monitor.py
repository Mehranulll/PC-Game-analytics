"""Windows foreground window identification via ctypes (only executable name, never window titles)."""

from __future__ import annotations

import ctypes
import logging
import sys
from ctypes import wintypes

import psutil

logger = logging.getLogger(__name__)


class ForegroundMonitor:
    """Identifies the executable owning the active Windows foreground window."""

    def __init__(self) -> None:
        self._is_windows = sys.platform == "win32"
        self._user32 = None
        if self._is_windows:
            try:
                self._user32 = ctypes.windll.user32
                self._user32.GetForegroundWindow.restype = wintypes.HWND
                self._user32.GetWindowThreadProcessId.argtypes = [
                    wintypes.HWND,
                    ctypes.POINTER(wintypes.DWORD),
                ]
                self._user32.GetWindowThreadProcessId.restype = wintypes.DWORD
            except Exception as exc:
                logger.error("Failed initializing Win32 foreground APIs: %s", exc)
                self._user32 = None

    def get_foreground_pid(self) -> int | None:
        if not self._user32:
            return None
        try:
            hwnd = self._user32.GetForegroundWindow()
            if not hwnd:
                return None
            pid = wintypes.DWORD(0)
            self._user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            return int(pid.value) if pid.value else None
        except Exception as exc:
            logger.debug("GetForegroundWindow failed: %s", exc)
            return None

    def get_foreground_exe(self) -> tuple[str | None, str | None]:
        """Return (lowercase_exe, original_exe) for the active foreground window, or (None, None)."""
        pid = self.get_foreground_pid()
        if not pid:
            return None, None
        try:
            name = psutil.Process(pid).name()
            if not name:
                return None, None
            return name.lower(), name
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            return None, None
        except Exception as exc:
            logger.debug("Could not resolve foreground PID %s: %s", pid, exc)
            return None, None

"""Windows idle time detection using GetLastInputInfo (never logs keystrokes or input content)."""

from __future__ import annotations

import ctypes
import logging
import sys
from ctypes import wintypes

logger = logging.getLogger(__name__)


class _LASTINPUTINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.UINT),
        ("dwTime", wintypes.DWORD),
    ]


class IdleMonitor:
    """Computes seconds since the last user input event on Windows."""

    def __init__(self, idle_threshold_seconds: int = 300) -> None:
        self.idle_threshold_seconds = max(10, int(idle_threshold_seconds))
        self._is_windows = sys.platform == "win32"
        self._user32 = None
        self._kernel32 = None
        if self._is_windows:
            try:
                self._user32 = ctypes.windll.user32
                self._kernel32 = ctypes.windll.kernel32
                self._user32.GetLastInputInfo.argtypes = [ctypes.POINTER(_LASTINPUTINFO)]
                self._user32.GetLastInputInfo.restype = wintypes.BOOL
                self._kernel32.GetTickCount.restype = wintypes.DWORD
            except Exception as exc:
                logger.error("Failed initializing Win32 idle APIs: %s", exc)
                self._user32 = None
                self._kernel32 = None

    def get_idle_seconds(self) -> float:
        if not self._user32 or not self._kernel32:
            return 0.0
        try:
            lii = _LASTINPUTINFO()
            lii.cbSize = ctypes.sizeof(_LASTINPUTINFO)
            if not self._user32.GetLastInputInfo(ctypes.byref(lii)):
                return 0.0
            tick = self._kernel32.GetTickCount()
            # Handle 32-bit GetTickCount wrap-around cleanly (~49.7 days)
            elapsed_ms = (tick - lii.dwTime) & 0xFFFFFFFF
            return elapsed_ms / 1000.0
        except Exception as exc:
            logger.debug("GetLastInputInfo failed: %s", exc)
            return 0.0

    def is_idle(self) -> tuple[bool, float]:
        idle_secs = self.get_idle_seconds()
        return idle_secs >= self.idle_threshold_seconds, idle_secs

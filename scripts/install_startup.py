"""Register PC Analytics to launch automatically at Windows login (HKCU Run key)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from services.startup_manager import StartupManager


def main() -> None:
    mgr = StartupManager()
    if not mgr.is_supported():
        print("Windows registry startup is only supported on Windows.")
        sys.exit(1)
    ok = mgr.enable(start_minimized=True)
    if ok:
        print(f"Startup enabled: {mgr.get_command()}")
    else:
        print("Failed to enable Windows startup entry.")
        sys.exit(1)


if __name__ == "__main__":
    main()

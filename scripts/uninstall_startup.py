"""Remove PC Analytics Windows login startup entry (HKCU Run key)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from services.startup_manager import StartupManager


def main() -> None:
    mgr = StartupManager()
    if not mgr.is_supported():
        print("Windows registry startup is only supported on Windows.")
        sys.exit(1)
    ok = mgr.disable()
    if ok:
        print("Startup entry removed.")
    else:
        print("Failed to remove Windows startup entry.")
        sys.exit(1)


if __name__ == "__main__":
    main()

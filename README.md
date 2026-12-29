# PC Analytics

> A privacy-first, 100% offline native Windows desktop application that tracks PC gaming sessions, online time, and 30-day usage trends using **JSON-only local storage**.

![Platform](https://img.shields.io/badge/platform-Windows%2010%20%2F%2011-0078D6?logo=windows)
![Python](https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white)
![GUI](https://img.shields.io/badge/GUI-PySide6%20%2B%20PyQtGraph-41CD52)
![Storage](https://img.shields.io/badge/storage-JSON%20Only-F59E0B)
![Privacy](https://img.shields.io/badge/telemetry-None%20(100%25%20Offline)-22C55E)

---

## Features

- **Native Windows Desktop Dashboard** — Built with PySide6, custom QSS Dark & Light themes, PyQtGraph charts, and a custom-painted 24-hour activity timeline. Zero web frontend, zero Electron, zero browser runtime.
- **Background Tracking Engine** — Runs in a dedicated `QThread` so the UI never freezes:
  - **Total Online Time** (`tracking_seconds`) — Wall time tracked (sleep/resume gaps are ignored, never fabricated).
  - **Gaming Time** (`gaming_seconds`) — Counted when an executable from your tracked game list is running (equivalent to checking the active process list via `psutil`). Launchers alone never count as gaming.
  - **Idle Time** (`idle_seconds`) — Computed as `total_online_time − gaming_time`. Windows `GetLastInputInfo` keyboard/mouse inactivity is also recorded separately as `input_idle_seconds`.
  - **Foreground Time** (`foreground_seconds`) — Active window tracking via Windows `ctypes` (`GetForegroundWindow` + `GetWindowThreadProcessId`), storing executable names only — never window titles.
- **Smart Filtering & Allowlist Mode** — Excludes Windows system/shell processes, File Explorer, driver helpers, crash handlers, anti-cheat services, and launcher web helpers (`steamwebhelper.exe`, `epicwebhelper.exe`, etc.). **Allowlist Mode** is enabled by default so browsers (e.g., Brave) and background apps are ignored unless you want them tracked.
- **385 Built-in Games** — Offline catalogue covering Steam, Epic Games, Riot Games, Xbox / Microsoft Store, EA, Ubisoft, Battle.net, Standalone, Emulators, **Racing**, and **Indie** titles — fully editable in-app with automatic schema-version merging on updates.
- **Global Instant Search (`Ctrl+K`)** — Search across all 385 games, detected applications, saved 30-day reports, and dashboard pages from the top bar.
- **JSON-Only Safe Storage** — Atomic writes (`fsync` + `os.replace`), `.bak` backups, schema validation, and corrupted file recovery (preserving `.corrupt.*` copies). No SQLite or external databases.
- **Automatic 30-Day Reporting Cycles** — Generates permanent `report_001.json`, `report_002.json`, ... with cycle-over-cycle comparisons, daily averages over tracked days only, and clear separation between zero usage and unavailable days.
- **System Tray & Single Instance** — Tray menu with Open Dashboard, Tracking status, Pause/Resume, Restart Service, Open Data Folder, and Exit. Prevents duplicate instances with a Windows named mutex.
- **Installer Wizard (`PC-Analytics-Setup.exe`)** — Native PySide6 setup wizard that installs to a permanent folder (`%LOCALAPPDATA%\Programs\PC-Analytics`), sets up `%LOCALAPPDATA%\PC-Analytics\data`, registers Windows Startup Apps (`HKCU\...\Run`), creates Desktop & Start Menu shortcuts, and adds a clean uninstaller.

---

## Privacy Guarantee

PC Analytics operates **100% offline** with no accounts, no cloud sync, no telemetry, and no external network requests.

It **never** collects:
- Passwords or keystrokes
- Clipboard contents
- Private messages or window titles
- Screenshots or browser history
- File contents or process memory

---

## Project Structure

```text
PC-Analytics/
├── main.py                  # App entry point (mutex, tray, QThread tracker)
├── requirements.txt         # Python dependencies
├── pc_analytics.spec        # PyInstaller spec for PC-Analytics.exe
├── installer.spec           # PyInstaller spec for PC-Analytics-Setup.exe
├── config/
│   ├── settings.json        # Default settings template
│   └── game_catalogue.json  # 385 offline game catalogue (auto-merged)
├── core/
│   ├── process_monitor.py   # psutil enumeration + noise/webhelper filters
│   ├── foreground_monitor.py# Win32 GetForegroundWindow (exe name only)
│   ├── idle_monitor.py      # Win32 GetLastInputInfo (wrap-around safe)
│   ├── game_detector.py     # Catalogue lookup + launcher exclusion
│   ├── application_manager.py
│   ├── session_manager.py   # Separated metrics, sleep gap guard, rollover
│   ├── report_generator.py  # 30-day cycle engine
│   ├── tracker.py           # Background QThread worker
│   ├── models.py
│   └── paths.py             # Source & frozen-build path resolution
├── storage/
│   ├── json_manager.py      # Atomic writes, backups, corruption recovery
│   ├── data_manager.py      # Daily/app/settings/cycle persistence & export
│   └── report_manager.py    # report_NNN.json storage & export
├── services/
│   ├── service_manager.py   # SingleInstanceLock + QThread lifecycle
│   ├── tray_manager.py      # PySide6 system tray icon & menu
│   └── startup_manager.py   # HKCU\...\Run startup management
├── ui/
│   ├── main_window.py       # Shell + global Ctrl+K search bar
│   ├── sidebar.py
│   ├── components/          # StatCard, SectionCard, PyQtGraph charts, TimelineBar
│   ├── dialogs/             # AppEditDialog, GameAddDialog
│   ├── pages/               # Overview, Applications, Gaming, Timeline, Trends, Reports, Settings
│   └── styles/themes.py     # Dark & Light QSS editorial themes
├── installer/
│   └── setup_wizard.py      # Native PySide6 installer wizard
├── scripts/
│   ├── install_startup.py
│   └── uninstall_startup.py
├── assets/icons/
│   └── generate_icon.py     # Generates .png & .ico with QPainter
└── tests/
    └── test_pc_analytics.py # 15 unit & integration tests
```

---

## Quick Start (End Users)

1. Download or build `PC-Analytics-Setup.exe`.
2. Run the wizard to choose your permanent install folder and AppData folder.
3. Optionally enable **Add to Windows Startup Apps** and shortcuts.
4. Manage games, themes, allowlist mode, data exports, or deletion anytime in **Settings**.

---

## Running from Source

```powershell
pip install -r requirements.txt
python assets/icons/generate_icon.py
python main.py
```

## Running Tests

```powershell
python -m unittest discover -s tests -v
```

## Building the Executables

```powershell
# 1. Generate icons
python assets/icons/generate_icon.py

# 2. Build PC-Analytics.exe
pyinstaller pc_analytics.spec --distpath dist --noconfirm

# 3. Build PC-Analytics-Setup.exe (embeds dist/PC-Analytics.exe)
pyinstaller installer.spec --distpath dist --noconfirm
```

---

## Startup Scripts (Optional CLI)

```powershell
python scripts/install_startup.py
python scripts/uninstall_startup.py
```

---

## Contact, Reviews & Contributing

Have feedback, a review, or a missing game executable you'd like added to the catalogue? Contributions and suggestions are welcome!

- **Email:** [ahmed.mehran2011.16@gmail.com](mailto:ahmed.mehran2011.16@gmail.com)
- **Game List Updates:** Feel free to email the game's **title**, **executable name** (e.g., `mygame.exe`), and **platform**, or open a pull request updating [`config/game_catalogue.json`](config/game_catalogue.json).

---

## Credits

Built with ❤️ by **Antigravity** (Google DeepMind) for privacy-first, offline Windows desktop analytics.

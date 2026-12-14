# 🔋 Battery Guardian v1.0.0

> **Battery Guardian** — A modern, smart, and lightweight Windows laptop battery monitor with intelligent notifications, health insights, and a beautiful PyQt6 interface.

**حارس البطارية** — برنامج سطح مكتب احترافي لمراقبة بطارية الكمبيوتر المحمول، بواجهة حديثة (Dark/Light)، ونظام تنبيهات ذكي قابل للتخصيص بالكامل، ودعم كامل للغة العربية (RTL) والإنجليزية (LTR).

---

## ✨ Features / المميزات

### Core Monitoring / المراقبة
- Live battery percentage, charging state, time remaining, and time-to-full.
- Charging / Discharging / Fully Charged / Plugged In / Unknown status detection.
- AC vs. Battery power source detection with instant plug/unplug events.
- Battery health estimation via WMI (`DesignCapacity` vs `FullChargedCapacity`).
- Configurable polling interval (2s → 300s), tuned to keep CPU/RAM usage minimal.
- Graceful behavior on desktops without a battery (no crashes, clear messaging).

### Smart Notifications / التنبيهات الذكية
- **Low / Very Low / Critical** battery alerts with separate thresholds.
- **Target charge reached** (e.g. 80%) and **Fully charged** (100%) alerts.
- **Charger connected** and **charger disconnected** alerts.
- Anti-spam engine: each alert fires once per crossing, with hysteresis (+3%) and a configurable cooldown.
- **Repeating alerts**: keep re-alerting at a configurable interval until you plug the charger (low-battery alerts) or unplug it (charge-complete alerts) — toggle it from *Settings → Notifications*, with an optional repetition cap so a long-lasting condition never spams you forever.
- **Quiet Hours** (Do Not Disturb) with optional critical-alert bypass.
- Native Windows toast notifications with fallback to QSystemTrayIcon balloons (the tray balloon is only used when the native toast is unavailable, so alerts are never shown twice).
- **In-app alert banner**: battery alerts are also mirrored inside the window (amber for low, red for critical), so an alert Windows suppressed — Do Not Disturb, notifications switched off for the app — is still visible. Warnings fade out on their own, critical alerts wait until you dismiss them. Toggle it from *Settings → Notifications → "Also show alerts inside the app window"*.
- The toast is created through PowerShell with its output captured, so a failed/blocked toast is detected, logged, and answered with a tray balloon instead of silently disappearing.
- Toast display + sound run on a background worker thread, so the UI never freezes while an alert is shown.
- Notification history stored in SQLite and viewable from the UI.

#### Repeating alerts / تكرار التنبيه
| Setting | Arabic | Behavior |
| --- | --- | --- |
| `repeat_alerts_enabled` | تكرار التنبيه حتى توصيل أو فصل الشاحن | When enabled, the active alert is re-sent every interval until the condition is resolved. |
| `repeat_alert_interval` | الفاصل الزمني بين تكرار التنبيه | Delay between repetitions (1 → 60 minutes, default 5). |
| `repeat_alert_max_count` | أقصى عدد لمرات التكرار | Repetitions allowed per alert condition (0 = unlimited, default 12). Once the budget is used, repetitions stop until the condition clears; a new crossing starts a fresh budget. |

Resolution rules: low-battery alerts (low / very low / critical) repeat until the charger is **plugged in** (or the level recovers above the threshold + 3%); charge alerts (target reached / fully charged) repeat until the charger is **unplugged**. Turning off a notification type (or *Battery protection reminder* for charge alerts, or all notifications) stops any pending repetition instead of retrying it silently.

### Interface / الواجهة
- Modern Windows 11-style design: sidebar navigation, cards, rounded corners, smooth ring gauge.
- Light / Dark / System-follow themes with dynamic accent color and state-based colors.
- Animated battery ring that changes color (normal / warning / danger / charging / full).
- Splash screen (`Monitoring your battery smarter`) that can be disabled.
- Full RTL support for Arabic, full LTR for English — all text lives in JSON translation files.
- Custom history chart with hover tooltips, data table, and notification log.
- Responsive by design: page switching never runs database queries on the UI thread, the history page is cached and refreshed only when new telemetry arrives, long ranges are capped (newest 300 rows in the table, ~300 chart points), and telemetry inserts are batched into a single idle-time commit.

### System Integration / التكامل مع النظام
- Windows System Tray with dynamic percentage badge icon and quick controls.
- Start with Windows (per-user `HKCU\...\Run`, no admin rights required).
- Start minimized / minimize to tray / close to tray behavior.
- Single-instance enforcement (prevents a second copy from launching).
- CSV export of the full battery history.
- Diagnostics page with plain-language recommendations.

---

## 📋 Requirements / المتطلبات

- **Windows 10 / 11** (x64). Linux is planned; the architecture already isolates OS-specific code.
- **Python 3.11+** (developed and tested on Python 3.14).
- Dependencies (see `requirements.txt`):
  - `PyQt6` — GUI framework
  - `psutil` — battery + system telemetry
  - `winotify` — native Windows toast notifications (optional; falls back to tray balloons)
  - `Pillow` — icon generation utility
  - `pytest` — test runner
  - `pyinstaller` — EXE packaging

---

## 🚀 Installation / التثبيت

```bat
:: 1) Clone or extract the project, then open a terminal in the project folder
cd "Battery Guardian"

:: 2) (Recommended) create a virtual environment
python -m venv .venv
.venv\Scripts\activate

:: 3) Install dependencies
pip install -r requirements.txt
```

---

## ▶️ Running / التشغيل

```bat
python main.py
```

or simply double-click **`run.bat`**.

**First-run experience:** the app opens in Arabic by default. Go to **الإعدادات / Settings → المظهر واللغة** to switch to English, pick your theme, set thresholds, and optionally enable *Start with Windows*. All settings persist automatically.

**Data locations** (per-user, no admin rights needed):
- Settings: `%LOCALAPPDATA%\BatteryGuardian\settings.json`
- Database: `%LOCALAPPDATA%\BatteryGuardian\battery_guardian.db`
- Logs: `%LOCALAPPDATA%\BatteryGuardian\logs\battery_guardian.log`

---

## 🧪 Tests / الاختبارات

```bat
python -m pytest
```

Covered components: Settings Manager, Localization Manager, Database Manager (history, notifications, CSV export), the Notification threshold/cooldown/repetition engine, the in-app alert banner, the toast-script builder/diagnostics, and the UI responsiveness guarantees (pages load off the GUI thread, long ranges are capped, cached pages are reused, telemetry writes are batched).

---

## 📦 Build EXE / إنشاء ملف تنفيذي

```bat
build.bat
```

or directly:

```bat
python build_exe.py
```

PyInstaller produces `dist\BatteryGuardian\BatteryGuardian.exe` (onedir, windowed, custom icon, with `assets` and `localization` bundled). The output runs on Windows machines **without Python installed**. To ship a single portable file instead, change `--onedir` to `--onefile` in `build_exe.py`.

---

## 🧰 Build Installer (Setup.exe) / إنشاء المُثبِّت

After the EXE exists in `dist\BatteryGuardian`, build a distributable installer with [Inno Setup 6](https://jrsoftware.org/isdl.php):

```bat
build_installer.bat
```

or directly:

```bat
"C:\Program Files (x86)\Inno Setup 6\ISCC.exe" BatteryGuardian.iss
```

Result: `Output\BatteryGuardian-1.0.0-Setup.exe`.

`build_installer.bat` searches for `ISCC.exe` in your `PATH`, under `Program Files` / `Program Files (x86)`, and in `%LOCALAPPDATA%\Programs\Inno Setup 6` — so a portable, non-admin Inno Setup copy works without installing anything system-wide.

What the installer does عربي/إنجليزي:

- **Per-user install by default** (no UAC) into `%LOCALAPPDATA%\Programs\Battery Guardian`; the wizard offers an all-users install into `Program Files` when elevated.
- Start Menu entry (+ optional desktop shortcut), uninstall entry with the app icon, and an optional "run now" step after install.
- **Optional** "start with Windows" registration, written to `HKCU\...\CurrentVersion\Run\BatteryGuardian` — the exact same value name the app manages from **Settings → General**.
- Closes a running copy (tray instance) before replacing files, and removes the auto-start entry on uninstall.
- **Optional** cleanup task that also deletes settings, battery history and logs (`%LOCALAPPDATA%\BatteryGuardian`) on uninstall — unchecked by default.
- Wizard language: Arabic when your Inno Setup ships `Languages\Arabic.isl` (official since Inno Setup 6.5.0), otherwise English. Set `#define IncludeArabicWizard 0` in `BatteryGuardian.iss` to always build an English-only wizard.
- Requires recompiling after changing `APP_VERSION` in `utils/constants.py`: update `#define AppVersion` in `BatteryGuardian.iss` to match.

---

## 🗂 Project Structure / بنية المشروع

```
Battery Guardian/
├── main.py                      # Entry point (single instance, splash, wiring)
├── requirements.txt
├── README.md
├── pytest.ini
├── run.bat                      # Quick launcher
├── build.bat / build_exe.py     # PyInstaller packaging
├── BatteryGuardian.iss          # Inno Setup installer script (Setup.exe)
├── build_installer.bat          # Locates ISCC.exe and compiles the installer
├── assets/
│   ├── icons/                   # app_icon.png / app_icon.ico (window, tray, EXE)
│   └── sounds/                  # notify.wav fallback alert sound
├── config/                      # Reserved for shipped default config presets
├── core/
│   ├── battery_monitor.py       # QTimer polling, snapshots, change signals
│   ├── notification_manager.py  # Thresholds, cooldown, quiet hours, toasts
│   ├── settings_manager.py      # JSON persistence + settings_changed signal
│   ├── localization_manager.py  # JSON translation loading + RTL/LTR helper
│   ├── startup_manager.py       # HKCU Run registry integration
│   └── logger.py                # Rotating file + console logging
├── ui/
│   ├── main_window.py           # Sidebar shell + view stack + close-to-tray
│   ├── dashboard.py             # Ring gauge + info cards
│   ├── history_view.py          # Chart, table, notification log, CSV export
│   ├── diagnostics_view.py      # Plain-language health checks
│   ├── settings_view.py         # All settings sections
│   ├── about_view.py            # Version, credits, GitHub release update check
│   ├── tray_manager.py          # System tray menu + dynamic badge icon
│   ├── splash_screen.py         # Branded splash screen
│   ├── theme.py                 # Dynamic QSS (dark/light + accent + RTL)
│   └── widgets/
│       ├── battery_ring.py      # Anti-aliased circular gauge
│       ├── cards.py             # Reusable InfoCard
│       ├── rows.py              # FieldPairRow: caption + value in one soft frame
│       ├── alert_banner.py      # In-window alert strip (warning / critical)
│       └── chart_widget.py      # Custom line chart with tooltips
├── localization/
│   ├── ar.json                  # Arabic strings (RTL)
│   └── en.json                  # English strings (LTR)
├── database/
│   └── database_manager.py      # SQLite: battery history + notification log
├── utils/
│   ├── constants.py             # App metadata, Enums, DEFAULT_SETTINGS, paths
│   └── helpers.py               # Time/percent formatting, theme + WMI health
└── tests/
    └── test_battery_guardian.py # pytest suite
```

---

## 🛠 Troubleshooting / حل المشكلات

| Problem | Solution |
|---|---|
| `No module named 'PyQt6'` | Run `pip install -r requirements.txt` in the active environment. |
| No notifications appear | Windows **Settings → System → Notifications** must allow the app; also check *Notifications: ON* in the app and that Quiet Hours are not active. |
| "Battery information is currently unavailable" | Expected on desktops / VMs without a battery. The app keeps running and logs the condition instead of crashing. |
| Toast notifications not showing | Install `winotify` (`pip install winotify`). Without it, alerts fall back to tray balloons + system beeps. When a toast is blocked (Do Not Disturb, notifications disabled for PowerShell/the app, restricted `ExecutionPolicy`), the log records `Native Windows toast could not be shown (...)` and a tray balloon is used instead. |
| An alert was missed completely | Battery alerts are also shown as a colored banner inside the window (*Settings → Notifications → "Also show alerts inside the app window"*), so keep the window open if Windows keeps hiding toasts. Check the log for the toast result and confirm Windows **Settings → System → Notifications → Battery Guardian** is ON. |
| Battery health shows 100% / N/A | `BatteryStaticData` WMI data is not exposed by all firmware; the app hides unsupported fields rather than showing errors. |
| Window closes but app keeps running | That's *Close to tray*. Disable it in **Settings → General → Close button minimizes to System Tray**, or use **Exit** from the tray menu. |
| Second launch does nothing | Fixed — a new launch now brings the running window to the front through a local activation channel. If the running copy is an older build without the channel, a dialog explains that the app is already running in the tray. |
| Logs | Inspect `%LOCALAPPDATA%\BatteryGuardian\logs\battery_guardian.log` and enable **Debug mode** for verbose output. |

---

## 🔐 Privacy & Security / الخصوصية

- 100% offline: no telemetry, no network calls (the updater is a UI stub only).
- No sensitive data is written to logs.
- Startup registration is per-user (`HKCU`) — never requests Administrator rights.
- No feature attempts to control battery charging hardware.

---

## 🗺 Roadmap / خطط مستقبلية

- Automatic update system (the `Check for Updates` entry point already exists).
- Linux / macOS backends behind the existing `BatteryMonitor` abstraction.
- Daily battery statistics dashboard and charging-session tracking.
- Per-level custom notification messages (infrastructure already supports N thresholds).
- Full color customization panel beyond the accent color.

---

## 📄 License

Released under the **MIT License** — free to use, modify, and distribute with attribution.

---

**Battery Guardian** — *Monitoring your battery smarter.*


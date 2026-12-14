"""
Application Constants for Battery Guardian.
"""
from enum import Enum
from pathlib import Path
import os
import sys

APP_NAME = "Battery Guardian"
APP_NAME_AR = "حارس البطارية"
APP_VERSION = "1.0.0"
APP_AUTHOR = "Battery Guardian Team"
APP_DESCRIPTION = "A modern, intelligent battery monitor for Windows with smart notifications and health insights."
APP_DESCRIPTION_AR = "برنامج حديث وذكي لمراقبة بطارية الكمبيوتر المحمول مع إشعارات ذكية وإحصائيات متقدمة."
GITHUB_URL = "https://github.com/abukhalomaa-ops/Battery-Guardian"
GITHUB_API_URL = "https://api.github.com/repos/abukhalomaa-ops/Battery-Guardian"

# Paths
# When frozen by PyInstaller, bundled resources live in sys._MEIPASS,
# while source runs resolve relative to the project root.
if getattr(sys, "frozen", False):
    BASE_DIR = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
else:
    BASE_DIR = Path(__file__).resolve().parent.parent

CONFIG_DIR = BASE_DIR / "config"
ASSETS_DIR = BASE_DIR / "assets"
ICONS_DIR = ASSETS_DIR / "icons"
SOUNDS_DIR = ASSETS_DIR / "sounds"
LOCALIZATION_DIR = BASE_DIR / "localization"
DATA_DIR = Path(os.environ.get("LOCALAPPDATA", str(BASE_DIR))) / "BatteryGuardian"
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "battery_guardian.db"
LOG_DIR = DATA_DIR / "logs"
LOG_DIR.mkdir(parents=True, exist_ok=True)

class BatteryStatusEnum(str, Enum):
    CHARGING = "charging"
    DISCHARGING = "discharging"
    FULLY_CHARGED = "fully_charged"
    PLUGGED_IN = "plugged_in"
    UNKNOWN = "unknown"

class NotificationType(str, Enum):
    LOW_BATTERY = "low_battery"
    VERY_LOW_BATTERY = "very_low_battery"
    CRITICAL_BATTERY = "critical_battery"
    CHARGING_REACHED = "charging_reached"
    FULLY_CHARGED = "fully_charged"
    CHARGER_CONNECTED = "charger_connected"
    CHARGER_DISCONNECTED = "charger_disconnected"
    STARTUP = "startup"
    GENERAL = "general"

# Alert types that must be handled as critical: long toast duration, quiet-hours
# bypass (when allowed) and a warning icon in the tray-balloon fallback.
CRITICAL_ALERT_TYPES = frozenset({
    NotificationType.VERY_LOW_BATTERY.value,
    NotificationType.CRITICAL_BATTERY.value,
})

# Percent the battery must recover above a threshold before that alert can fire again.
HYSTERESIS_PERCENT = 3

class ThemeMode(str, Enum):
    LIGHT = "light"
    DARK = "dark"
    SYSTEM = "system"

class Language(str, Enum):
    AR = "ar"
    EN = "en"

# Fixed percent choices shown in Settings threshold dropdowns.
# Order is preserved in the UI; values stay strictly layered:
# low > very-low > critical, and charging <= full.
LOW_BATTERY_OPTIONS = (35, 30, 25, 20)
VERY_LOW_OPTIONS = (15, 12, 10, 8)
CRITICAL_OPTIONS = (7, 5, 3)
CHARGING_OPTIONS = (80, 85, 90)
FULL_CHARGE_OPTIONS = (95, 100)

# Default configuration values
DEFAULT_SETTINGS = {
    # General
    "start_with_windows": False,
    "start_minimized": False,
    "minimize_to_tray": True,
    "close_to_tray": True,
    "monitoring_interval": 10,  # seconds; 0 means automatic
    "auto_interval": True,
    "show_splash": True,
    "language": "ar",
    "theme": "system",
    "accent_color": "#3B82F6",  # modern blue
    
    # Battery Thresholds
    "low_battery_threshold": 20,
    "very_low_threshold": 10,
    "critical_threshold": 5,
    "charging_threshold": 80,
    "full_charge_threshold": 100,
    
    # Notifications
    "notifications_enabled": True,
    "sound_enabled": True,
    "sound_path": "",
    "notification_duration": 5,  # seconds
    "cooldown_period": 300,  # 5 minutes min interval for repeated same notification
    # Mirror battery alerts inside the app window as well, so a toast that the
    # system suppressed (Do Not Disturb / notifications off) can never hide it.
    "show_in_app_alerts": True,

    # Floating popup alerts & center overlay configuration
    "popup_notifications_enabled": True,  # Floating popup alerts master toggle
    "alert_display_mode": "side_popup",   # "side_popup", "center_overlay", "both"
    "popup_duration": 5,                  # seconds (2 to 30)
    "notification_delivery_mode": "both",  # "custom_window", "windows_native", "both"

    # Repeating alerts: keep re-alerting until the user plugs / unplugs the charger
    "repeat_alerts_enabled": False,  # disabled by default
    "repeat_charging_alert": True,   # repeat target charge alert until charger is unplugged
    "repeat_discharging_alert": True,# repeat low battery alert until charger is plugged in
    "repeat_alert_interval": 300,  # seconds between two repetitions (default 5 minutes)
    "repeat_alert_max_count": 12,  # repetitions per alert condition (0 = unlimited, never spams)
    "quiet_hours_enabled": False,
    "quiet_hours_start": "22:00",
    "quiet_hours_end": "07:00",
    "allow_critical_in_quiet_hours": True,
    "allow_low_battery_in_quiet_hours": False,
    "always_show_tray_notifications": False,
    
    # Notification Type Toggles
    "notify_low_battery": True,
    "notify_very_low_battery": True,
    "notify_critical_battery": True,
    "notify_charging_reached": True,
    "notify_fully_charged": True,
    "notify_charger_connected": True,
    "notify_charger_disconnected": True,
    "notify_startup": False,
    
    # Advanced
    "debug_mode": False,
    "logging_enabled": True,
    "battery_protection_reminder": True,  # Remind unplugging at 80% to protect battery health
}

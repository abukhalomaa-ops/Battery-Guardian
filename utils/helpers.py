"""
Helper utilities for formatting, time calculations, and system checks.
"""
import sys
import platform
import subprocess
from datetime import datetime
from typing import Tuple, Optional

from core.logger import get_logger

logger = get_logger()

# Windows signals "the remaining time is not known yet" through conditional
# values: `GetSystemPowerStatus.BatteryLifeTime` / `Win32_Battery.EstimatedRunTime`
# return 0xFFFFFFFF (-1) for a few seconds right after every AC/battery switch.
# psutil hands that value over as an *unsigned* 4294967295 (≈ 136 years) and WMI
# reports 71582788 minutes for the very same state, so neither may ever be turned
# into a number for the user.
UNKNOWN_TIME_SENTINELS = frozenset({-1, 0xFFFFFFFF, 0x7FFFFFFF, 71582788})
WMI_RUN_TIME_UNKNOWN_MINUTES = 71582788
MAX_REASONABLE_SECONDS = 48 * 60 * 60   # 48 h: longer than any real laptop runtime

# Keeps the PowerShell helper processes from flashing a console window in the
# windowed EXE build, and runs background subprocesses at below-normal priority
# so they never starve the UI thread or cause system freezes.
CREATE_NO_WINDOW = 0x08000000
BELOW_NORMAL_PRIORITY_CLASS = 0x00004000



def sanitize_time_remaining(seconds: Optional[int]) -> Optional[int]:
    """Return a trustworthy remaining time in seconds, or None when unknown.

    Windows reports conditional/sentinel values while it is still computing the
    estimate (the normal state for a few seconds after an AC/battery switch), so
    -1, 0xFFFFFFFF, 71582788 and anything above 48 hours are all rejected.
    """
    try:
        value = int(seconds)
    except (TypeError, ValueError):
        return None
    if value in UNKNOWN_TIME_SENTINELS:      # -1 / 0xFFFFFFFF / WMI minutes sentinel
        return None
    if value <= 0:                           # 0 or POWER_TIME_UNLIMITED (-2)
        return None
    if value > MAX_REASONABLE_SECONDS:       # e.g. the unsigned 4294967295
        return None
    return value


def sanitize_time_remaining_minutes(minutes: Optional[int]) -> Optional[int]:
    """Convert a WMI `EstimatedRunTime` value (minutes) into safe seconds."""
    try:
        value = int(minutes)
    except (TypeError, ValueError):
        return None
    if value == WMI_RUN_TIME_UNKNOWN_MINUTES:
        return None
    return sanitize_time_remaining(value * 60)


def format_time_remaining(seconds: Optional[int], lang: str = "ar") -> str:
    """Format seconds into hours and minutes.

    Sentinel/implausible values (e.g. the raw 4294967295) are reported as
    unavailable instead of being printed as "1193046 h 28 m".
    """
    value = sanitize_time_remaining(seconds)
    if value is None:
        return "غير متوفر" if lang == "ar" else "Unavailable"

    hours = value // 3600
    minutes = (value % 3600) // 60
    
    if hours > 0:
        if lang == "ar":
            return f"{hours} س و {minutes} د"
        return f"{hours}h {minutes}m"
    else:
        if lang == "ar":
            return f"{minutes} دقيقة"
        return f"{minutes} mins"


def format_percentage(val: Optional[float]) -> str:
    """Format percentage value."""
    if val is None:
        return "N/A"
    return f"{int(round(val))}%"


def nearest_preset(value, options, default: int) -> int:
    """Snap a saved percent onto the closest value from a fixed dropdown list."""
    choices = tuple(options)
    if not choices:
        return default
    parsed = to_int(value, default)
    return min(choices, key=lambda option: (abs(option - parsed), option))


def to_int(value, default: int = 0) -> int:
    """Safely convert a settings/JSON value into an int without ever raising.

    Settings files can be edited by hand, so a missing or malformed numeric
    value (None, "", "abc") must fall back to `default` instead of crashing.
    """
    if isinstance(value, bool) or value is None:
        return default
    try:
        return int(value)
    except (TypeError, ValueError):
        try:
            return int(float(value))
        except (TypeError, ValueError):
            return default


def get_computer_name() -> str:
    """Get the current machine's hostname."""
    return platform.node() or "My Computer"


def is_windows() -> bool:
    """Check if the operating system is Windows."""
    return sys.platform.startswith("win")


def get_windows_system_theme() -> str:
    """
    Detect if Windows is currently in Dark or Light mode.
    Returns 'dark' or 'light'.
    """
    if not is_windows():
        return "dark"
    try:
        import winreg
        key = winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
        )
        val, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
        winreg.CloseKey(key)
        return "light" if val == 1 else "dark"
    except Exception:
        return "dark"


def _run_hidden(command: str, timeout: float = 5) -> Optional[str]:
    """Run a Windows helper command invisibly and return its stdout (or None).

    Never call this from the GUI thread: spawning PowerShell takes hundreds of
    milliseconds and would freeze the interface.
    """
    try:
        creationflags = (CREATE_NO_WINDOW | BELOW_NORMAL_PRIORITY_CLASS) if is_windows() else 0
        result = subprocess.run(
            command, shell=True, capture_output=True, text=True,
            timeout=timeout, creationflags=creationflags
        )
        if result.returncode != 0:
            logger.warning(
                f"System query exited with {result.returncode}: {result.stderr.strip()}")
            return None
        return result.stdout
    except subprocess.TimeoutExpired:
        logger.error(f"System query timed out after {timeout}s: {command}")
    except Exception as e:
        logger.error(f"System query failed: {e}", exc_info=True)
    return None


def get_battery_health_wmi() -> Tuple[Optional[int], Optional[int], Optional[float]]:
    """
    Query Windows WMI for battery design capacity, full charge capacity, and health %.
    Returns: (design_capacity, full_charge_capacity, health_percentage)

    Blocking call (it spawns PowerShell) - run it on a worker thread.
    """
    if not is_windows():
        return None, None, None
    stdout = _run_hidden(
        'powershell -NoProfile -Command "Get-CimInstance -ClassName BatteryStaticData '
        '-Namespace root/wmi | Select-Object -First 1 -ExpandProperty DesignedCapacity; '
        'Get-CimInstance -ClassName BatteryFullChargedCapacity -Namespace root/wmi | '
        'Select-Object -First 1 -ExpandProperty FullChargedCapacity"',
        timeout=5
    )
    if stdout:
        lines = [line.strip() for line in stdout.strip().splitlines() if line.strip().isdigit()]
        if len(lines) >= 2:
            designed = int(lines[0])
            full = int(lines[1])
            if designed > 0:
                health = min(100.0, round((full / designed) * 100.0, 1))
                return designed, full, health
    return None, None, None


def get_estimated_run_time_wmi() -> Optional[int]:
    """Remaining battery runtime in seconds, straight from Windows WMI.

    `Win32_Battery.EstimatedRunTime` is expressed in *minutes* and returns the
    71582788 sentinel while Windows is still estimating the value; both map to
    None so the UI can show "calculating..." instead of a nonsense number.
    Blocking call (it spawns PowerShell) - run it on a worker thread.
    """
    if not is_windows():
        return None
    stdout = _run_hidden(
        'powershell -NoProfile -Command "(Get-CimInstance -ClassName Win32_Battery '
        '| Select-Object -First 1 -ExpandProperty EstimatedRunTime)"',
        timeout=4
    )
    if not stdout:
        return None
    for line in stdout.splitlines():
        token = line.strip()
        if token.isdigit():
            return sanitize_time_remaining_minutes(int(token))
    return None

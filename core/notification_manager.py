"""
Notification Manager for Battery Guardian.
Handles threshold logic, cooldown, quiet hours, sound playback,
Windows native toast notifications and a Qt system tray fallback.

Toast display is dispatched to a background daemon thread so that heavy Windows
APIs (PowerShell/WinRT toast creation) never block the Qt event loop and freeze
the UI. The alert sound is played by the app itself (`winsound` on a worker
thread, assets/sounds/notify.wav or the `sound_path` setting), because the audio
of a Windows toast is muted in many setups and used to leave alerts silent.

The toast is created through PowerShell with its output *captured*: the plain
winotify call discards stdout/stderr and never tells the caller whether Windows
really accepted the notification, which is why a blocked/unavailable toast could
leave the user with no visible alert at all. Every failure is now detected,
logged, and answered with a tray balloon instead.
"""
import time
import threading
import subprocess
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Optional, Dict, Any, Tuple
from PyQt6.QtCore import QObject, pyqtSignal, QTimer

from utils.constants import (
    BatteryStatusEnum, NotificationType, CRITICAL_ALERT_TYPES, HYSTERESIS_PERCENT,
    BASE_DIR, SOUNDS_DIR,
)
from utils.helpers import to_int, CREATE_NO_WINDOW, BELOW_NORMAL_PRIORITY_CLASS, is_windows
from core.settings_manager import SettingsManager
from core.localization_manager import LocalizationManager
from database.database_manager import DatabaseManager
from core.logger import get_logger

logger = get_logger()

TOAST_APP_ID = "Battery Guardian"

# Alert sound that ships with the app. It is played by the app itself (winsound)
# instead of being left to the toast, because Windows keeps the toast audio muted
# in many setups (Do Not Disturb, per-app notifications/sound switched off, a
# toast that PowerShell could not show at all) - which is exactly how an alert
# used to arrive silently.
DEFAULT_SOUND_FILE = SOUNDS_DIR / "notify.wav"

try:
    from winotify import audio  # only used for the sound names
    WINOTIFY_AVAILABLE = True
    _DEFAULT_SOUND = str(getattr(audio, "Default", "ms-winsoundevent:Notification.Default"))
except ImportError:
    WINOTIFY_AVAILABLE = False
    _DEFAULT_SOUND = "ms-winsoundevent:Notification.Default"
    logger.warning("winotify not found, using tray notification fallback.")

try:
    import winsound
    WINSOUND_AVAILABLE = True
except ImportError:
    winsound = None
    WINSOUND_AVAILABLE = False
    logger.debug("winsound not available; alert sound playback is disabled on this OS.")

# Only the sound id is taken from winotify; the toast itself is built and
# executed below so that its result can be verified.
# PowerShell cold start plus the toast call; generous so a busy machine is fine.
TOAST_TIMEOUT_S = 20.0

# The toast XML is a *non*-interpolating here-string (@' ... '@) and the text is
# XML-escaped before it is inserted, so a title containing $, ` or & can never
# break the script or be swallowed by PowerShell.
_TOAST_SCRIPT = r"""
[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] > $null
[Windows.UI.Notifications.ToastNotification, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null
[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] | Out-Null
$Template = @'
<toast duration="__DURATION__">
    <visual>
        <binding template="ToastText02">
            <text id="1">__TITLE__</text>
            <text id="2">__MESSAGE__</text>
        </binding>
    </visual>
    __AUDIO__
</toast>
'@
$SerializedXml = New-Object Windows.Data.Xml.Dom.XmlDocument
$SerializedXml.LoadXml($Template)
$Toast = [Windows.UI.Notifications.ToastNotification]::new($SerializedXml)
$Notifier = [Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier("__APP_ID__")
$Notifier.Show($Toast);
"""


def _xml_escape(text: str) -> str:
    """Escape text for the toast XML (the fragment is used inside elements)."""
    return (str(text or "")
            .replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;"))


@dataclass
class _ToastRequest:
    """Everything the worker thread needs to build one toast."""

    title: str
    message: str
    duration: str = "short"
    sound: bool = True
    app_id: str = TOAST_APP_ID


def build_toast_script(request: _ToastRequest) -> str:
    """Render the PowerShell that shows one Windows toast."""
    sound_xml = ('<audio src="%s" loop="false" />' % _DEFAULT_SOUND) if request.sound \
        else '<audio silent="true" />'
    return (_TOAST_SCRIPT
            .replace("__DURATION__", "long" if request.duration == "long" else "short")
            .replace("__TITLE__", _xml_escape(request.title))
            .replace("__MESSAGE__", _xml_escape(request.message))
            .replace("__AUDIO__", sound_xml)
            .replace("__APP_ID__", request.app_id))


def run_toast_script(script: str) -> Tuple[bool, str]:
    """Execute the toast PowerShell hidden and report whether it succeeded.

    Returns (ok, detail): `detail` carries the error text when it failed, which
    is what makes a missing toast diagnosable in the log file.
    """
    try:
        flags = (CREATE_NO_WINDOW | BELOW_NORMAL_PRIORITY_CLASS) if is_windows() else 0
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script],
            capture_output=True, text=True, timeout=TOAST_TIMEOUT_S,
            creationflags=flags,
        )
    except subprocess.TimeoutExpired:
        return False, f"PowerShell timed out after {TOAST_TIMEOUT_S:.0f}s"
    except Exception as e:
        return False, f"Could not start PowerShell: {e}"

    stderr = (result.stderr or "").strip()
    if result.returncode != 0:
        return False, f"PowerShell exited with {result.returncode}: {stderr[:400]}"
    if stderr:
        return False, f"PowerShell reported: {stderr[:400]}"
    return True, ""


class NotificationManager(QObject):
    notification_triggered = pyqtSignal(str, str, str)  # notif_type, title, message
    toast_failed = pyqtSignal(str, str, str, bool)      # fallback: type, title, message, critical

    def __init__(self, settings: SettingsManager, loc: LocalizationManager, db: DatabaseManager):
        super().__init__()
        self.settings = settings
        self.loc = loc
        self.db = db

        self._last_sent_time: Dict[str, float] = {}
        self._low_notified = False
        self._very_low_notified = False
        self._critical_notified = False
        self._charging_reached_notified = False
        self._full_notified = False
        self._last_battery_percent: Optional[int] = None
        self._last_power_plugged: Optional[bool] = None
        self._last_status = None

        # Repeating alert state: keeps re-sending the same alert until the user
        # plugs / unplugs the charger (or the battery recovers).
        self._repeat_pending: Optional[Dict[str, Any]] = None
        self._repeat_counts: Dict[str, int] = {}   # notif_type -> repetitions sent
        self._repeat_exhausted: set = set()        # types that consumed their budget
        self._repeat_timer = QTimer(self)
        self._repeat_timer.timeout.connect(self._check_repeat_alert)
        self.settings.settings_changed.connect(self._on_settings_changed)
        # The repetition timer is started on demand by _set_repeat_pending(), so
        # the process stays idle while no alert waits to be repeated.

    # ------------------------------------------------------------------
    # Repeating alerts (repeat until charger is plugged / unplugged)
    # ------------------------------------------------------------------
    # Maps a notification-type toggle to the alert it controls, so switching a
    # type off also stops its pending repetitions instead of retrying silently.
    _TOGGLE_TO_ALERT = {
        "notify_low_battery": NotificationType.LOW_BATTERY.value,
        "notify_very_low_battery": NotificationType.VERY_LOW_BATTERY.value,
        "notify_critical_battery": NotificationType.CRITICAL_BATTERY.value,
        "notify_charging_reached": NotificationType.CHARGING_REACHED.value,
        "notify_fully_charged": NotificationType.FULLY_CHARGED.value,
    }

    def _start_repeat_timer(self):
        """(Re)start the repetition timer with the configured interval."""
        seconds = to_int(self.settings.get("repeat_alert_interval", 300), 300)
        self._repeat_timer.start(max(2, seconds) * 1000)

    def _max_repeat_count(self) -> int:
        """Repetitions allowed per alert condition (0 means unlimited)."""
        return max(0, to_int(self.settings.get("repeat_alert_max_count", 12), 12))

    def _on_settings_changed(self, key: str, value):
        """React to repeat-alert settings changed from the Settings view."""
        if key == "repeat_alerts_enabled":
            if value:
                # Repetitions are re-armed by the next threshold evaluation; the
                # timer itself only starts on demand (see _set_repeat_pending).
                logger.info("Repeating alerts enabled.")
            else:
                self._clear_repeat_pending()
        elif key == "repeat_alert_interval" and self._repeat_timer.isActive():
            self._start_repeat_timer()
        elif key == "notifications_enabled" and not value:
            # Repeating silently while every notification is muted is pointless
            self._clear_repeat_pending()
        elif key == "battery_protection_reminder" and not value:
            self._clear_repeat_pending(NotificationType.CHARGING_REACHED.value)
            self._clear_repeat_pending(NotificationType.FULLY_CHARGED.value)
        elif key in self._TOGGLE_TO_ALERT and not value:
            self._clear_repeat_pending(self._TOGGLE_TO_ALERT[key])
        elif key == "repeat_charging_alert" and not value:
            self._clear_repeat_pending(NotificationType.CHARGING_REACHED.value)
            self._clear_repeat_pending(NotificationType.FULLY_CHARGED.value)
        elif key == "repeat_discharging_alert" and not value:
            self._clear_repeat_pending(NotificationType.LOW_BATTERY.value)
            self._clear_repeat_pending(NotificationType.VERY_LOW_BATTERY.value)
            self._clear_repeat_pending(NotificationType.CRITICAL_BATTERY.value)
        elif key in ("low_battery_threshold", "very_low_threshold", "critical_threshold"):
            self._low_notified = False
            self._very_low_notified = False
            self._critical_notified = False
            for dtype in (NotificationType.LOW_BATTERY.value, NotificationType.VERY_LOW_BATTERY.value, NotificationType.CRITICAL_BATTERY.value):
                self._last_sent_time.pop(dtype, None)
                self._clear_repeat_pending(dtype)
            if self._last_battery_percent is not None and self._last_power_plugged is not None:
                self.check_battery_thresholds(
                    self._last_battery_percent,
                    self._last_power_plugged,
                    status=self._last_status,
                    bypass_quiet_hours=True,
                )
        elif key in ("charging_threshold", "full_charge_threshold"):
            self._charging_reached_notified = False
            self._full_notified = False
            for dtype in (NotificationType.CHARGING_REACHED.value, NotificationType.FULLY_CHARGED.value):
                self._last_sent_time.pop(dtype, None)
                self._clear_repeat_pending(dtype)
            if self._last_battery_percent is not None and self._last_power_plugged is not None:
                self.check_battery_thresholds(
                    self._last_battery_percent,
                    self._last_power_plugged,
                    status=self._last_status,
                    bypass_quiet_hours=True,
                )
        elif key in ("allow_low_battery_in_quiet_hours", "allow_critical_in_quiet_hours", "quiet_hours_enabled"):
            # Only re-evaluate when quiet-hours restrictions are relaxed; enabling
            # quiet hours must never bypass them or fire a spurious alert.
            relaxed = (
                (key == "quiet_hours_enabled" and not value)
                or (key in ("allow_low_battery_in_quiet_hours", "allow_critical_in_quiet_hours") and bool(value))
            )
            if relaxed:
                self._low_notified = False
                self._very_low_notified = False
                self._critical_notified = False
                self._charging_reached_notified = False
                self._full_notified = False
                if self._last_battery_percent is not None and self._last_power_plugged is not None:
                    self.check_battery_thresholds(
                        self._last_battery_percent,
                        self._last_power_plugged,
                        status=self._last_status,
                        bypass_quiet_hours=False,
                    )

    def _set_repeat_pending(self, notif_type: str, title_key: str, msg_key: str, is_critical: bool = False):
        """Remember an alert that must keep repeating until the condition clears."""
        if not self.settings.get("repeat_alerts_enabled", False):
            return
        # Check specific category repeat toggles
        if notif_type in (NotificationType.CHARGING_REACHED.value, NotificationType.FULLY_CHARGED.value):
            if not self.settings.get("repeat_charging_alert", True):
                return
        if notif_type in (NotificationType.LOW_BATTERY.value, NotificationType.VERY_LOW_BATTERY.value, NotificationType.CRITICAL_BATTERY.value):
            if not self.settings.get("repeat_discharging_alert", True):
                return
        if notif_type in self._repeat_exhausted:
            # The condition never cleared, so its repetitions stay stopped.
            logger.debug(f"Repeating alert for {notif_type} already reached its limit.")
            return
        self._repeat_pending = {
            "type": notif_type,
            "title_key": title_key,
            "msg_key": msg_key,
            "is_critical": is_critical,
        }
        if not self._repeat_timer.isActive():
            self._start_repeat_timer()

    def _clear_repeat_pending(self, notif_type: Optional[str] = None):
        """Stop repeating the pending alert (all alerts when notif_type is None).

        The repetition budget of the affected alert is always reset here: this
        method is called when the condition is over, so a later crossing is
        allowed to repeat again.
        """
        if self._repeat_pending is not None and (
                notif_type is None or self._repeat_pending.get("type") == notif_type):
            cleared = self._repeat_pending.get("type")
            logger.info(f"Repeating alert stopped: {cleared}")
            self._repeat_pending = None
            self._repeat_timer.stop()

        if notif_type is None:
            self._repeat_counts.clear()
            self._repeat_exhausted.clear()
        else:
            self._repeat_counts.pop(notif_type, None)
            self._repeat_exhausted.discard(notif_type)

    def _check_repeat_alert(self):
        """Timer callback: re-send the pending alert while the condition lasts."""
        if not self.settings.get("repeat_alerts_enabled", False):
            notif_type = (self._repeat_pending or {}).get("type")
            self._repeat_timer.stop()
            self._repeat_pending = None
            if notif_type:
                self._repeat_counts.pop(notif_type, None)
                self._repeat_exhausted.discard(notif_type)
            return
        if self._repeat_pending is None:
            self._repeat_timer.stop()          # nothing left to repeat -> idle
            return

        notif_type = self._repeat_pending["type"]
        max_count = self._max_repeat_count()
        if max_count and self._repeat_counts.get(notif_type, 0) >= max_count:
            logger.info(f"Repeating alert limit reached ({max_count}) for {notif_type}.")
            # Clear first (it resets the budget), then remember that this
            # condition already used up its repetitions.
            self._clear_repeat_pending(notif_type)
            self._repeat_exhausted.add(notif_type)
            return

        percent = self._last_battery_percent if self._last_battery_percent is not None else 0
        title = self.loc.tr(self._repeat_pending["title_key"])
        message = self.loc.tr(self._repeat_pending["msg_key"], percent=percent)
        if self.send_notification(
            notif_type,
            title,
            message,
            percent=percent,
            is_critical=self._repeat_pending["is_critical"],
            bypass_cooldown=True
        ):
            # Only alerts that were really delivered consume the repetition budget.
            self._repeat_counts[notif_type] = self._repeat_counts.get(notif_type, 0) + 1

    def _is_in_quiet_hours(self) -> bool:
        """Check if current time is within configured quiet hours."""
        if not self.settings.get("quiet_hours_enabled", False):
            return False
        try:
            start_str = self.settings.get("quiet_hours_start", "22:00")
            end_str = self.settings.get("quiet_hours_end", "07:00")
            t_start = datetime.strptime(start_str, "%H:%M").time()
            t_end = datetime.strptime(end_str, "%H:%M").time()
            now = datetime.now().time()
            if t_start <= t_end:
                return t_start <= now <= t_end
            else:
                return now >= t_start or now <= t_end
        except Exception as e:
            logger.error(f"Error checking quiet hours: {e}")
            return False

    def can_send(
        self,
        notif_type: str,
        is_critical: bool = False,
        bypass_cooldown: bool = False,
        bypass_quiet_hours: bool = False
    ) -> bool:
        """Check whether notification is allowed based on global toggle, cooldown, and quiet hours."""
        if not self.settings.get("notifications_enabled", True):
            return False

        toggle_map = {
            NotificationType.LOW_BATTERY.value: "notify_low_battery",
            NotificationType.VERY_LOW_BATTERY.value: "notify_very_low_battery",
            NotificationType.CRITICAL_BATTERY.value: "notify_critical_battery",
            NotificationType.CHARGING_REACHED.value: "notify_charging_reached",
            NotificationType.FULLY_CHARGED.value: "notify_fully_charged",
            NotificationType.CHARGER_CONNECTED.value: "notify_charger_connected",
            NotificationType.CHARGER_DISCONNECTED.value: "notify_charger_disconnected",
            NotificationType.STARTUP.value: "notify_startup",
        }
        setting_key = toggle_map.get(notif_type)
        if setting_key and not self.settings.get(setting_key, True):
            return False

        # The "battery protection reminder" (avoid overcharging) owns the
        # charge-complete alerts, so switching it off silences them for real.
        if (notif_type in (NotificationType.CHARGING_REACHED.value,
                           NotificationType.FULLY_CHARGED.value)
                and not self.settings.get("battery_protection_reminder", True)):
            return False

        if not bypass_quiet_hours and self._is_in_quiet_hours():
            allow_crit = self.settings.get("allow_critical_in_quiet_hours", True)
            allow_low = self.settings.get("allow_low_battery_in_quiet_hours", False)
            is_low_battery = (notif_type == NotificationType.LOW_BATTERY.value)
            if not ((is_critical and allow_crit) or (is_low_battery and allow_low)):
                start = self.settings.get("quiet_hours_start", "22:00")
                end = self.settings.get("quiet_hours_end", "07:00")
                logger.info(
                    f"Notification {notif_type} suppressed due to Quiet Hours ({start} - {end})."
                )
                return False

        cooldown_sec = max(0, to_int(self.settings.get("cooldown_period", 300), 300))
        last_time = self._last_sent_time.get(notif_type, 0)
        if not bypass_cooldown and time.time() - last_time < cooldown_sec:
            logger.info(f"Notification {notif_type} suppressed due to cooldown ({cooldown_sec}s).")
            return False

        return True

    def preview_threshold_alert(self, notif_type: str, threshold_percent: int) -> bool:
        """Preview / test a specific threshold alert directly on user adjustment.

        Bypasses quiet hours, cooldown, and charger power states so the user sees
        and hears the alert immediately to confirm their configuration.
        """
        is_critical = notif_type in CRITICAL_ALERT_TYPES
        prefix = self.loc.tr("preview_alert_title_prefix")

        title_map = {
            NotificationType.LOW_BATTERY.value: "notif_low_title",
            NotificationType.VERY_LOW_BATTERY.value: "notif_very_low_title",
            NotificationType.CRITICAL_BATTERY.value: "notif_critical_title",
            NotificationType.CHARGING_REACHED.value: "notif_charged_title",
            NotificationType.FULLY_CHARGED.value: "notif_full_title",
        }
        msg_map = {
            NotificationType.LOW_BATTERY.value: "notif_low_msg",
            NotificationType.VERY_LOW_BATTERY.value: "notif_very_low_msg",
            NotificationType.CRITICAL_BATTERY.value: "notif_critical_msg",
            NotificationType.CHARGING_REACHED.value: "notif_charged_msg",
            NotificationType.FULLY_CHARGED.value: "notif_full_msg",
        }

        title_key = title_map.get(notif_type, "test_notif_title")
        msg_key = msg_map.get(notif_type, "test_notif_body")

        title = prefix + self.loc.tr(title_key)
        message = self.loc.tr(msg_key, percent=threshold_percent)

        return self.send_notification(
            notif_type=notif_type,
            title=title,
            message=message,
            percent=threshold_percent,
            is_critical=is_critical,
            force=True,
            bypass_cooldown=True,
            bypass_quiet_hours=True,
            record_cooldown=False,
        )

    def send_notification(self, notif_type: str, title: str, message: str, percent: Optional[int] = None,
                          is_critical: bool = False, force: bool = False,
                          bypass_cooldown: bool = False,
                          bypass_quiet_hours: bool = False,
                          record_cooldown: bool = True) -> bool:
        """Send a notification via Windows native toast or system tray.

        The alert sound is played by the app itself (winsound, on a worker thread),
        and the toast is created through PowerShell on another worker thread, so
        neither the audio device nor a heavy WinRT call can freeze the UI.

        Returns True when the alert was accepted for delivery, and False when it
        was suppressed (global toggle, type toggle, quiet hours or cooldown).
        """
        if not force and not self.can_send(notif_type, is_critical, bypass_cooldown=bypass_cooldown, bypass_quiet_hours=bypass_quiet_hours):
            return False

        if record_cooldown:
            self._last_sent_time[notif_type] = time.time()
        self.notification_triggered.emit(notif_type, title, message)
        self.db.log_notification(notif_type, title, message, percent)
        logger.info(f"Notification sent: [{notif_type}] {title} - {message}")

        play_sound = bool(self.settings.get("sound_enabled", True))
        # The bundled/custom WAV is played by the app itself, so the alert is
        # audible even when Windows mutes the toast audio. When our WAV can play,
        # the toast is asked to stay silent: the alert must be heard exactly once.
        sound_file = self._resolve_sound_file() if play_sound else None
        toast_sound = play_sound and sound_file is None
        if sound_file:
            threading.Thread(
                target=self._play_sound, args=(sound_file, is_critical), daemon=True
            ).start()

        delivery_mode = self.settings.get("notification_delivery_mode", "both")
        show_windows_toast = delivery_mode in ("windows_native", "both")

        if WINOTIFY_AVAILABLE and show_windows_toast:
            request = _ToastRequest(
                title=title,
                message=message,
                duration="short" if not is_critical else "long",
                sound=toast_sound,
            )
            try:
                threading.Thread(
                    target=self._toast_worker,
                    args=(request, notif_type, title, message, is_critical, toast_sound),
                    daemon=True
                ).start()
                return True
            except Exception as e:
                logger.warning(f"Could not start the toast worker: {e}")

        if toast_sound and show_windows_toast:
            threading.Thread(target=self._play_beep, args=(is_critical,), daemon=True).start()
        return True


    def _toast_worker(self, toast, notif_type: str, title: str, message: str,
                      is_critical: bool, play_sound: bool):
        """Show a toast off the GUI thread and request a tray fallback on failure."""
        if not self._deliver_toast(toast, is_critical, play_sound):
            self.toast_failed.emit(notif_type, title, message, is_critical)

    @staticmethod
    def _deliver_toast(toast, is_critical: bool, play_sound: bool) -> bool:
        """Show one Windows toast off the GUI thread. Returns False when it failed.

        `toast` is a `_ToastRequest`; the caller only ever cares about the bool,
        so the tray balloon can take over whenever Windows refuses the toast.
        """
        ok, detail = run_toast_script(build_toast_script(toast))
        if ok:
            logger.info("Native Windows toast displayed.")
            return True

        logger.warning(
            f"Native Windows toast could not be shown ({detail}) - "
            f"falling back to the tray balloon.")
        if play_sound:
            NotificationManager._play_beep(is_critical)
        return False

    def _resolve_sound_file(self) -> Optional[str]:
        """Absolute path of the alert WAV to play, or None when there is none.

        A file chosen by the user (the `sound_path` setting) wins over the bundled
        assets/sounds/notify.wav. A stale or misspelled entry falls back to the
        bundled file instead of leaving the alert silent.
        """
        configured = str(self.settings.get("sound_path", "") or "").strip()
        candidates = []
        if configured:
            path = Path(configured)
            candidates.append(path if path.is_absolute() else BASE_DIR / path)
        candidates.append(DEFAULT_SOUND_FILE)

        for candidate in candidates:
            try:
                if candidate.is_file():
                    return str(candidate)
            except OSError as e:            # unreadable path / bad drive letter
                logger.warning(f"Could not check the alert sound {candidate}: {e}")
        logger.warning("No alert sound file found (checked sound_path and the bundled WAV).")
        return None

    @staticmethod
    def _play_sound(sound_file: str, is_critical: bool = False) -> bool:
        """Play the alert WAV (worker thread). Falls back to the system beep.

        `winsound` plays the file asynchronously, so the worker returns at once and
        the GUI thread never waits for the audio device.
        """
        if not WINSOUND_AVAILABLE or winsound is None:
            return False
        try:
            winsound.PlaySound(
                str(sound_file),
                winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT,
            )
            logger.debug(f"Alert sound played: {sound_file}")
            return True
        except Exception as e:
            logger.warning(f"Could not play the alert sound '{sound_file}' ({e}) - "
                           f"using the system beep instead.")
            NotificationManager._play_beep(is_critical)
            return False

    @staticmethod
    def _play_beep(is_critical: bool):
        """Play the fallback system beep on a worker thread."""
        if not WINSOUND_AVAILABLE or winsound is None:
            return
        try:
            winsound.MessageBeep(winsound.MB_ICONEXCLAMATION if is_critical else winsound.MB_OK)
        except Exception:
            pass

    def check_battery_thresholds(self, percent: Optional[int], power_plugged: Optional[bool],
                                 status=None, bypass_quiet_hours: bool = False):
        """Evaluate battery thresholds and trigger notifications.

        `status` is optional (a BatteryStatusEnum or its string value). When the
        charger is connected but the battery keeps draining - weak charger or a
        battery-care limiter - the reading is treated as "on battery" so that
        low-battery alerts and their repetitions are not skipped.
        """
        if percent is None or power_plugged is None:
            return

        percent = to_int(percent, 0)
        status_value = getattr(status, "value", status)
        discharging = (not power_plugged) or (status_value == BatteryStatusEnum.DISCHARGING.value)

        low_t = to_int(self.settings.get("low_battery_threshold", 20), 20)
        very_low_t = to_int(self.settings.get("very_low_threshold", 10), 10)
        crit_t = to_int(self.settings.get("critical_threshold", 5), 5)
        charge_t = to_int(self.settings.get("charging_threshold", 80), 80)
        full_t = to_int(self.settings.get("full_charge_threshold", 100), 100)

        # Charger Connect / Disconnect Detection
        if self._last_power_plugged is not None and self._last_power_plugged != power_plugged:
            if power_plugged:
                self.send_notification(
                    NotificationType.CHARGER_CONNECTED.value,
                    self.loc.tr("notif_plugged_title"),
                    self.loc.tr("notif_plugged_msg"),
                    percent=percent
                )
                self._low_notified = False
                self._very_low_notified = False
                self._critical_notified = False
                # Charger plugged in -> low-battery repetitions and cooldowns are resolved
                for dtype in (
                    NotificationType.LOW_BATTERY.value,
                    NotificationType.VERY_LOW_BATTERY.value,
                    NotificationType.CRITICAL_BATTERY.value,
                ):
                    self._last_sent_time.pop(dtype, None)
                    self._clear_repeat_pending(dtype)
            else:
                self.send_notification(
                    NotificationType.CHARGER_DISCONNECTED.value,
                    self.loc.tr("notif_unplugged_title"),
                    self.loc.tr("notif_unplugged_msg"),
                    percent=percent
                )
                self._low_notified = False
                self._very_low_notified = False
                self._critical_notified = False
                self._charging_reached_notified = False
                self._full_notified = False
                # Charger unplugged -> clear cooldowns for low-battery alerts and stop charging repetitions
                for dtype in (
                    NotificationType.LOW_BATTERY.value,
                    NotificationType.VERY_LOW_BATTERY.value,
                    NotificationType.CRITICAL_BATTERY.value,
                    NotificationType.CHARGING_REACHED.value,
                    NotificationType.FULLY_CHARGED.value,
                ):
                    self._last_sent_time.pop(dtype, None)
                self._clear_repeat_pending(NotificationType.CHARGING_REACHED.value)
                self._clear_repeat_pending(NotificationType.FULLY_CHARGED.value)

        self._last_power_plugged = power_plugged
        self._last_status = status

        # While Discharging
        if discharging:
            self._clear_repeat_pending(NotificationType.CHARGING_REACHED.value)
            self._clear_repeat_pending(NotificationType.FULLY_CHARGED.value)
            if percent <= crit_t:
                if not self._critical_notified:
                    # A suppressed alert (quiet hours / cooldown) is retried on the
                    # next reading instead of being silently swallowed.
                    self._critical_notified = self.send_notification(
                        NotificationType.CRITICAL_BATTERY.value,
                        self.loc.tr("notif_critical_title"),
                        self.loc.tr("notif_critical_msg", percent=percent),
                        percent=percent,
                        is_critical=True,
                        bypass_quiet_hours=bypass_quiet_hours
                    )
                if self._critical_notified:
                    # Keep repeating until the charger is plugged in
                    self._set_repeat_pending(
                        NotificationType.CRITICAL_BATTERY.value,
                        "notif_critical_title",
                        "notif_critical_msg",
                        is_critical=True
                    )
            elif percent <= very_low_t:
                if not self._very_low_notified:
                    self._very_low_notified = self.send_notification(
                        NotificationType.VERY_LOW_BATTERY.value,
                        self.loc.tr("notif_very_low_title"),
                        self.loc.tr("notif_very_low_msg", percent=percent),
                        percent=percent,
                        is_critical=True,
                        bypass_quiet_hours=bypass_quiet_hours
                    )
                if self._very_low_notified:
                    self._set_repeat_pending(
                        NotificationType.VERY_LOW_BATTERY.value,
                        "notif_very_low_title",
                        "notif_very_low_msg",
                        is_critical=True
                    )
            elif percent <= low_t:
                if not self._low_notified:
                    self._low_notified = self.send_notification(
                        NotificationType.LOW_BATTERY.value,
                        self.loc.tr("notif_low_title"),
                        self.loc.tr("notif_low_msg", percent=percent),
                        percent=percent,
                        bypass_quiet_hours=bypass_quiet_hours
                    )
                if self._low_notified:
                    self._set_repeat_pending(
                        NotificationType.LOW_BATTERY.value,
                        "notif_low_title",
                        "notif_low_msg"
                    )
            
            if percent > crit_t + HYSTERESIS_PERCENT:
                self._critical_notified = False
                self._clear_repeat_pending(NotificationType.CRITICAL_BATTERY.value)
            if percent > very_low_t + HYSTERESIS_PERCENT:
                self._very_low_notified = False
                self._clear_repeat_pending(NotificationType.VERY_LOW_BATTERY.value)
            if percent > low_t + HYSTERESIS_PERCENT:
                self._low_notified = False
                self._clear_repeat_pending(NotificationType.LOW_BATTERY.value)

        # While Charging
        else:
            self._clear_repeat_pending(NotificationType.LOW_BATTERY.value)
            self._clear_repeat_pending(NotificationType.VERY_LOW_BATTERY.value)
            self._clear_repeat_pending(NotificationType.CRITICAL_BATTERY.value)
            if percent >= full_t:
                if not self._full_notified:
                    self._full_notified = self.send_notification(
                        NotificationType.FULLY_CHARGED.value,
                        self.loc.tr("notif_full_title"),
                        self.loc.tr("notif_full_msg", percent=percent),
                        percent=percent,
                        bypass_quiet_hours=bypass_quiet_hours
                    )
                if self._full_notified:
                    # Keep repeating until the charger is unplugged
                    self._set_repeat_pending(
                        NotificationType.FULLY_CHARGED.value,
                        "notif_full_title",
                        "notif_full_msg"
                    )
            elif percent >= charge_t:
                if not self._charging_reached_notified:
                    self._charging_reached_notified = self.send_notification(
                        NotificationType.CHARGING_REACHED.value,
                        self.loc.tr("notif_charged_title"),
                        self.loc.tr("notif_charged_msg", percent=percent),
                        percent=percent,
                        bypass_quiet_hours=bypass_quiet_hours
                    )
                if self._charging_reached_notified:
                    # Keep repeating until the charger is unplugged
                    self._set_repeat_pending(
                        NotificationType.CHARGING_REACHED.value,
                        "notif_charged_title",
                        "notif_charged_msg"
                    )

            if percent < full_t - HYSTERESIS_PERCENT:
                self._full_notified = False
                self._clear_repeat_pending(NotificationType.FULLY_CHARGED.value)
            if percent < charge_t - HYSTERESIS_PERCENT:
                self._charging_reached_notified = False
                self._clear_repeat_pending(NotificationType.CHARGING_REACHED.value)

        self._last_battery_percent = percent


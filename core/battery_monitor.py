"""
Battery Data Model and Continuous Monitor.
Queries system battery statistics using psutil and WMI on Windows.

Every hardware/OS read is blocking (psutil goes through GetSystemPowerStatus and
the health query spawns PowerShell), so all sampling runs on a worker thread of a
dedicated QThreadPool. The GUI thread only ever receives ready-made snapshots
through Qt's queued signals, which keeps the interface responsive while the power
source changes. Bursts of Windows power notifications are collapsed by a debounce
timer, and the "remaining time" is retried a few times because Windows needs a
couple of seconds to recompute it after each AC/battery switch.
"""
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional
from datetime import datetime
import ctypes

import psutil
from PyQt6.QtCore import (
    QAbstractNativeEventFilter, QCoreApplication, QObject, QRunnable, QThreadPool,
    QTimer, pyqtSignal,
)

from utils.constants import BatteryStatusEnum
from utils.helpers import (
    get_battery_health_wmi, get_computer_name, get_estimated_run_time_wmi,
    is_windows, sanitize_time_remaining, to_int,
)
from core.logger import get_logger

logger = get_logger()

# Windows posts WM_POWERBROADCAST / PBT_APMPOWERSTATUSCHANGE as soon as the power
# source changes, so reacting to it gives an instant update without busy polling.
WM_POWERBROADCAST = 0x0218
PBT_APMPOWERSTATUSCHANGE = 0x000A


class _WindowsMessage(ctypes.Structure):
    """Minimal Win32 MSG layout - only `message` is read from it."""

    _fields_ = [
        ("hwnd", ctypes.c_void_p),
        ("message", ctypes.c_uint32),
        ("wParam", ctypes.c_size_t),
        ("lParam", ctypes.c_ssize_t),
        ("time", ctypes.c_uint32),
        ("pt_x", ctypes.c_long),
        ("pt_y", ctypes.c_long),
    ]


class _PowerBroadcastFilter(QAbstractNativeEventFilter):
    """Turns Windows power notifications into a debounced, non-blocking re-poll."""

    def __init__(self, on_power_change: Callable[[], None]):
        super().__init__()
        self._on_power_change = on_power_change

    def nativeEventFilter(self, event_type, message):  # noqa: N802 - Qt API name
        try:
            name = event_type if isinstance(event_type, bytes) else bytes(event_type)
            if name in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
                msg = ctypes.cast(int(message), ctypes.POINTER(_WindowsMessage)).contents
                if msg.message == WM_POWERBROADCAST:
                    # Only the signal is triggered here: the actual OS query is
                    # queued behind the debounce timer and runs off the GUI thread.
                    self._on_power_change()
        except Exception as e:
            logger.debug(f"Power-broadcast event ignored: {e}")
        return False, 0

@dataclass
class BatterySnapshot:
    has_battery: bool
    percent: Optional[int]
    power_plugged: Optional[bool]
    secs_left: Optional[int]
    status: BatteryStatusEnum
    device_name: str
    design_capacity: Optional[int] = None
    full_capacity: Optional[int] = None
    health_percent: Optional[float] = None
    timestamp: datetime = None
    # True while Windows is still computing the remaining time (the normal state
    # for a few seconds after an AC/battery switch). The UI shows "calculating..."
    # instead of a number while this flag is set.
    estimating_time: bool = False

    def __post_init__(self):
        if self.timestamp is None:
            self.timestamp = datetime.now()


class _SampleSignals(QObject):
    """Carries a worker result back to the GUI thread (queued connection)."""

    finished = pyqtSignal(object, int)


class _SampleTask(QRunnable):
    """Runs one blocking hardware read on the monitor's private thread pool."""

    def __init__(self, job: Callable[[], Optional[BatterySnapshot]], signals: _SampleSignals, generation: int = 0):
        super().__init__()
        self._job = job
        self._signals = signals
        self._generation = generation
        # The monitor keeps a reference until the result arrives, so the runnable
        # can never be garbage collected while it is still queued.
        self.setAutoDelete(False)

    def run(self):
        snapshot = None
        try:
            snapshot = self._job()
        except Exception as e:              # a worker must never die silently
            logger.error(f"Battery sampling failed: {e}", exc_info=True)
        try:
            self._signals.finished.emit(snapshot, self._generation)
        except RuntimeError:
            pass                             # application is shutting down


class BatteryMonitor(QObject):
    data_updated = pyqtSignal(BatterySnapshot)
    charger_state_changed = pyqtSignal(bool)  # plugged: bool
    level_changed = pyqtSignal(int)          # new percent

    # Bursts of Windows power notifications are collapsed into a single sample.
    DEBOUNCE_MS = 400
    # After an AC/battery switch the remaining time is re-asked every 3-5 s.
    TIME_RETRY_INTERVAL_MS = 4000
    MAX_TIME_RETRIES = 5
    # WMI (PowerShell) is only a second source - keep it rate limited.
    WMI_TIME_MIN_INTERVAL_S = 3.0

    def __init__(self, interval_seconds: int = 10):
        super().__init__()
        self.interval_seconds = max(2, to_int(interval_seconds, 10))

        # Periodic polling (never blocks: it only schedules a worker sample)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll_battery)

        # Debounce for the Windows power notifications
        self._debounce_timer = QTimer(self)
        self._debounce_timer.setSingleShot(True)
        self._debounce_timer.timeout.connect(
            lambda: self._start_sample(deep_time_probe=True))

        # Retry chain that waits for Windows to compute the remaining time
        self._retry_timer = QTimer(self)
        self._retry_timer.setSingleShot(True)
        self._retry_timer.timeout.connect(
            lambda: self._start_sample(deep_time_probe=True))

        # Dedicated single-thread pool: hardware reads never overlap
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(1)
        self._signals = _SampleSignals(self)
        self._signals.finished.connect(self._on_sample_finished)
        self._active_task: Optional[_SampleTask] = None
        self._tasks_by_gen: Dict[int, List[_SampleTask]] = {}
        self._sample_in_flight = False
        self._generation = 0
        self._power_filter: Optional[_PowerBroadcastFilter] = None

        self.last_snapshot: Optional[BatterySnapshot] = None
        self.last_plugged: Optional[bool] = None
        self.last_percent: Optional[int] = None
        self.device_name = get_computer_name()

        # Remaining-time budget: while it lasts the UI shows "calculating...",
        # once it is used up the value is reported as unavailable.
        self._time_retries_left = self.MAX_TIME_RETRIES

        # Cache WMI health stats (updates rarely)
        self._cached_health: Optional[float] = None
        self._cached_design: Optional[int] = None
        self._cached_full: Optional[int] = None
        self._last_health_check = 0.0
        self._last_wmi_time_check = 0.0

    def start(self, interval_sec: Optional[int] = None):
        """Start periodic polling (the first sample runs right away)."""
        if interval_sec is not None:
            self.interval_seconds = max(2, to_int(interval_sec, 10))
        interval_ms = max(2, to_int(self.interval_seconds, 10)) * 1000
        self.timer.start(interval_ms)
        self._install_power_listener()
        logger.info(f"Battery monitoring started with interval: {self.interval_seconds}s")
        self.poll_battery()

    def stop(self):
        """Stop polling, cancel pending samples and detach from the OS events."""
        self._generation += 1
        self.timer.stop()
        self._debounce_timer.stop()
        self._retry_timer.stop()
        self._remove_power_listener()
        self._pool.clear()                  # drop samples that have not started yet
        self._active_task = None
        self._sample_in_flight = False
        logger.info("Battery monitoring stopped.")

    def set_interval(self, seconds: int):
        self.interval_seconds = max(2, to_int(seconds, 10))
        if self.timer.isActive():
            self.timer.start(self.interval_seconds * 1000)
            logger.info(f"Battery monitoring interval updated to {self.interval_seconds}s")

    def request_poll(self, *_ignored):
        """Ask for a refresh; rapid repeats collapse into a single sample.

        Safe to call from a Windows power-event handler: nothing blocking happens
        here, the OS query is queued 400 ms later on a worker thread.
        """
        self._debounce_timer.start(self.DEBOUNCE_MS)

    def poll_battery(self) -> Optional[BatterySnapshot]:
        """Schedule a sample and return the last known snapshot.

        Non-blocking: the fresh data arrives asynchronously through `data_updated`.
        """
        self._start_sample()
        return self.last_snapshot

    # ------------------------------------------------------------------
    # Sampling (worker thread) & snapshot handling (GUI thread)
    # ------------------------------------------------------------------
    def _start_sample(self, deep_time_probe: bool = False):
        """Queue one hardware sample on the worker pool (never blocks the caller)."""
        if self._sample_in_flight:
            return                          # coalesce: only one sample at a time
        self._sample_in_flight = True
        gen = self._generation
        task = _SampleTask(
            lambda: self._collect_hardware_state(deep_time_probe), self._signals, gen)
        self._active_task = task
        self._tasks_by_gen.setdefault(gen, []).append(task)
        try:
            self._pool.start(task)
        except Exception as e:
            logger.error(f"Could not start the battery sampling task: {e}", exc_info=True)
            tasks = self._tasks_by_gen.get(gen)
            if tasks and task in tasks:
                tasks.remove(task)
                if not tasks:
                    self._tasks_by_gen.pop(gen, None)
            self._active_task = None
            self._sample_in_flight = False

    def _collect_hardware_state(self, deep_time_probe: bool = False) -> BatterySnapshot:
        """Blocking hardware read - executed on the worker thread only."""
        try:
            battery_info = psutil.sensors_battery()
        except Exception as e:
            logger.error(f"Error querying battery sensors: {e}", exc_info=True)
            battery_info = None

        if battery_info is None:
            # Desktop PC, unsupported hardware or a transient API failure
            return BatterySnapshot(
                has_battery=False,
                percent=None,
                power_plugged=True,
                secs_left=None,
                status=BatteryStatusEnum.UNKNOWN,
                device_name=self.device_name,
            )

        try:
            percent = int(round(float(battery_info.percent)))
        except (TypeError, ValueError) as e:
            logger.error(f"Unusable battery percentage from the OS: {e}")
            percent = 0
        power_plugged = bool(getattr(battery_info, "power_plugged", False))

        # `secsleft` is a Windows sentinel (-1 / 0xFFFFFFFF) while the estimate is
        # still being computed - those values must never reach the UI as a number.
        secs_left = sanitize_time_remaining(getattr(battery_info, "secsleft", None))
        if secs_left is None and deep_time_probe and not power_plugged:
            secs_left = self._query_wmi_time_remaining()

        if power_plugged:
            status = (BatteryStatusEnum.FULLY_CHARGED if percent >= 99
                      else BatteryStatusEnum.CHARGING)
        else:
            status = BatteryStatusEnum.DISCHARGING

        self._query_wmi_health()

        return BatterySnapshot(
            has_battery=True,
            percent=percent,
            power_plugged=power_plugged,
            secs_left=secs_left,
            status=status,
            device_name=self.device_name,
            design_capacity=self._cached_design,
            full_capacity=self._cached_full,
            health_percent=self._cached_health,
        )

    def _query_wmi_time_remaining(self) -> Optional[int]:
        """Second source for the remaining time (rate limited, worker thread)."""
        now = datetime.now().timestamp()
        if now - self._last_wmi_time_check < self.WMI_TIME_MIN_INTERVAL_S:
            return None
        self._last_wmi_time_check = now
        try:
            return get_estimated_run_time_wmi()    # already guarded + sanitized
        except Exception as e:
            logger.error(f"WMI remaining-time query failed: {e}", exc_info=True)
            return None

    def _query_wmi_health(self):
        """Query WMI battery health periodically (at most once every 5 minutes).

        Rate limited by time alone: many laptops expose no capacity data through
        Win32_Battery at all, and without this guard every sample would spawn a
        ~1 s PowerShell process for a permanently unavailable value.
        """
        now = datetime.now().timestamp()
        if now - self._last_health_check <= 300:
            return
        self._last_health_check = now
        try:
            d, f, h = get_battery_health_wmi()
        except Exception as e:
            logger.error(f"Battery health query failed: {e}", exc_info=True)
            return
        if h is not None:
            self._cached_design, self._cached_full, self._cached_health = d, f, h

    def _on_sample_finished(self, snapshot: Optional[BatterySnapshot], generation: Optional[int] = None):
        """Apply a freshly sampled snapshot - always runs on the GUI thread."""
        if generation is not None:
            tasks = self._tasks_by_gen.get(generation)
            if tasks:
                tasks.pop(0)
                if not tasks:
                    self._tasks_by_gen.pop(generation, None)
            if generation != self._generation:
                return
        self._sample_in_flight = False
        self._active_task = None
        if snapshot is None:
            return
        try:
            self._apply_snapshot(snapshot)
        except Exception as e:
            logger.error(f"Could not apply the battery snapshot: {e}", exc_info=True)

    def _apply_snapshot(self, snapshot: BatterySnapshot):
        """Emit the change signals for a new snapshot (GUI thread)."""
        if snapshot.has_battery:
            # Detect charger connect/disconnect
            if self.last_plugged is not None and self.last_plugged != snapshot.power_plugged:
                logger.info(f"Charger state changed: plugged={snapshot.power_plugged}")
                # Fresh AC/battery transition: Windows needs a moment to recompute
                # the remaining time, so grant a new retry budget.
                self._time_retries_left = self.MAX_TIME_RETRIES
                self.charger_state_changed.emit(snapshot.power_plugged)
            self.last_plugged = snapshot.power_plugged

            # Detect percentage change
            if self.last_percent is not None and self.last_percent != snapshot.percent:
                self.level_changed.emit(snapshot.percent)
            self.last_percent = snapshot.percent

        self._update_time_estimate_state(snapshot)
        self.last_snapshot = snapshot
        self.data_updated.emit(snapshot)

    def _update_time_estimate_state(self, snapshot: BatterySnapshot):
        """Decide between "calculating..." (retries left) and "unavailable".

        Windows reports a sentinel instead of a remaining time for a few seconds
        after every AC/battery switch, so the value is re-asked every 4 s until it
        becomes usable - at most `MAX_TIME_RETRIES` attempts. An unknown time is
        perfectly normal while the charger is connected (the time to full charge
        is not reported), so no retry budget is burned in that case.
        """
        if snapshot.secs_left is not None:
            snapshot.estimating_time = False
            self._time_retries_left = self.MAX_TIME_RETRIES
            self._retry_timer.stop()
            return
        if not snapshot.has_battery or snapshot.power_plugged:
            # No battery, or charging: an unknown remaining time is expected.
            snapshot.estimating_time = False
            self._retry_timer.stop()
            return
        if self._time_retries_left > 0:
            snapshot.estimating_time = True
            self._time_retries_left -= 1
            if not self._retry_timer.isActive():
                self._retry_timer.start(self.TIME_RETRY_INTERVAL_MS)
        else:
            snapshot.estimating_time = False
            self._retry_timer.stop()

    # ------------------------------------------------------------------
    # Windows power notifications (WM_POWERBROADCAST)
    # ------------------------------------------------------------------
    def _install_power_listener(self) -> bool:
        """Listen for power-source changes so plug/unplug is noticed instantly."""
        if not is_windows() or self._power_filter is not None:
            return False
        app = QCoreApplication.instance()
        if app is None:
            return False
        try:
            self._power_filter = _PowerBroadcastFilter(self.request_poll)
            app.installNativeEventFilter(self._power_filter)
            logger.info("Windows power-event listener installed (debounced re-poll).")
            return True
        except Exception as e:
            logger.warning(f"Could not install the power-event listener: {e}")
            self._power_filter = None
            return False

    def _remove_power_listener(self):
        """Detach the native event filter (no-op when it was never installed)."""
        if self._power_filter is None:
            return
        app = QCoreApplication.instance()
        try:
            if app is not None:
                app.removeNativeEventFilter(self._power_filter)
        except Exception as e:
            logger.warning(f"Could not remove the power-event listener: {e}")
        self._power_filter = None

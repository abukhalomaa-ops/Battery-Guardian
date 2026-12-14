"""
Unit and Integration Tests for Battery Guardian.
"""
import gc
import os
import time
import pytest
import tempfile
from pathlib import Path
from PyQt6.QtCore import QCoreApplication, QEvent, Qt, QThread, QTimer
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QApplication
from utils.constants import (BatteryStatusEnum, CRITICAL_ALERT_TYPES, ICONS_DIR,
                             NotificationType)
from core.settings_manager import SettingsManager
from core.localization_manager import LocalizationManager
from database.database_manager import DatabaseManager
from core.battery_monitor import BatteryMonitor
from core.notification_manager import NotificationManager
from ui.main_window import MainWindow

_REAL_PLAY_SOUND = NotificationManager._play_sound
_REAL_PLAY_BEEP = NotificationManager._play_beep

@pytest.fixture(scope="session", autouse=True)
def qt_app():
    """Provide a widget-capable Qt application (offscreen) for the whole session."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QCoreApplication.instance() or QApplication([])
    yield app


@pytest.fixture(autouse=True)
def silent_notifications(monkeypatch):
    """Never pop real Windows toasts / play real sounds while the suite runs.

    The delivery channels are the only thing replaced: every state-machine
    behaviour (signals, database logging, repetition budget) stays untouched.
    """
    monkeypatch.setattr(NotificationManager, "_deliver_toast",
                        staticmethod(lambda *args, **kwargs: True))
    monkeypatch.setattr(NotificationManager, "_play_beep",
                        staticmethod(lambda *args, **kwargs: None))
    monkeypatch.setattr(NotificationManager, "_play_sound",
                        staticmethod(lambda *args, **kwargs: None))


@pytest.fixture(autouse=True)
def cleanup_qt_widgets():
    """Ensure tests never leak live windows/pools into later tests during cyclic GC."""
    yield
    app = QCoreApplication.instance()
    if app is not None and hasattr(app, "topLevelWidgets"):
        for widget in list(app.topLevelWidgets()):
            try:
                if hasattr(widget, "monitor") and getattr(widget, "monitor") is not None:
                    widget.monitor.stop()
                if hasattr(widget, "tray_manager") and getattr(widget, "tray_manager") is not None:
                    widget.tray_manager.tray.hide()
                if hasattr(widget, "view_history") and hasattr(widget.view_history, "_pool"):
                    widget.view_history._pool.waitForDone(1000)
                if hasattr(widget, "db") and getattr(widget, "db") is not None:
                    widget.db.shutdown()
                widget.hide()
                widget.close()
                widget.deleteLater()
            except RuntimeError:
                pass
        for _ in range(2):
            QApplication.processEvents()
            QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    gc.collect()

@pytest.fixture
def temp_dir():
    with tempfile.TemporaryDirectory() as tmp:
        yield Path(tmp)

def test_settings_manager(temp_dir):
    cfg_file = temp_dir / "test_settings.json"
    settings = SettingsManager(config_file=cfg_file)
    
    assert settings.get("monitoring_interval") == 10
    settings.set("monitoring_interval", 15)
    assert settings.get("monitoring_interval") == 15

    # Reload from file
    settings_new = SettingsManager(config_file=cfg_file)
    assert settings_new.get("monitoring_interval") == 15

def test_localization_manager():
    loc = LocalizationManager(current_lang="ar")
    assert loc.is_rtl() is True
    assert loc.tr("app_name") == "حارس البطارية"

    loc.set_language("en")
    assert loc.is_rtl() is False
    assert loc.tr("app_name") == "Battery Guardian"

def test_database_manager(temp_dir):
    db_file = temp_dir / "test.db"
    db = DatabaseManager(db_path=db_file)
    
    # Log reading
    db.log_battery_reading(percent=85, power_plugged=True, status="charging", secs_left=1200)
    history = db.get_history(filter_range="today")
    assert len(history) == 1
    assert history[0]["percent"] == 85
    assert history[0]["power_plugged"] == 1

    # Log notification
    db.log_notification("low_battery", "Low Battery", "Plug in charger", 15)
    notifs = db.get_notification_history(10)
    assert len(notifs) == 1
    assert notifs[0]["title"] == "Low Battery"

    # Export to CSV
    csv_file = temp_dir / "export.csv"
    ok = db.export_to_csv(str(csv_file))
    assert ok is True
    assert csv_file.exists()

def test_notification_threshold_logic(temp_dir):
    cfg_file = temp_dir / "test_settings.json"
    settings = SettingsManager(config_file=cfg_file)
    loc = LocalizationManager(current_lang="en")
    db = DatabaseManager(db_path=temp_dir / "test.db")
    notif_mgr = NotificationManager(settings, loc, db)

    received_notifs = []
    notif_mgr.notification_triggered.connect(lambda t, title, msg: received_notifs.append(t))

    # Initial state: establish baseline as unplugged
    notif_mgr.check_battery_thresholds(50, False)
    received_notifs.clear()

    # Test Charger plugged in
    notif_mgr.check_battery_thresholds(50, True)
    assert NotificationType.CHARGER_CONNECTED.value in received_notifs

    # Test Charger unplugged
    received_notifs.clear()
    notif_mgr.check_battery_thresholds(50, False)
    assert NotificationType.CHARGER_DISCONNECTED.value in received_notifs

    # Test Low battery trigger
    received_notifs.clear()
    notif_mgr.check_battery_thresholds(18, False)
    assert NotificationType.LOW_BATTERY.value in received_notifs

    # Test Critical battery trigger
    received_notifs.clear()
    notif_mgr.check_battery_thresholds(4, False)
    assert NotificationType.CRITICAL_BATTERY.value in received_notifs


def test_repeat_alert_until_charger_action(temp_dir):
    """Alerts must keep repeating until the charger is plugged / unplugged."""
    cfg_file = temp_dir / "test_settings.json"
    settings = SettingsManager(config_file=cfg_file)
    settings.set("repeat_alerts_enabled", True)
    settings.set("repeat_alert_interval", 30)
    loc = LocalizationManager(current_lang="en")
    db = DatabaseManager(db_path=temp_dir / "test.db")
    notif_mgr = NotificationManager(settings, loc, db)

    received_notifs = []
    notif_mgr.notification_triggered.connect(lambda t, title, msg: received_notifs.append(t))

    # Baseline while discharging
    notif_mgr.check_battery_thresholds(50, False)
    received_notifs.clear()

    # Low battery -> repetition pending until charger is plugged
    notif_mgr.check_battery_thresholds(18, False)
    assert NotificationType.LOW_BATTERY.value in received_notifs
    assert notif_mgr._repeat_pending is not None
    assert notif_mgr._repeat_pending["type"] == NotificationType.LOW_BATTERY.value
    assert notif_mgr._repeat_timer.isActive() is True

    # Timer callback re-sends the same alert (cooldown bypassed)
    received_notifs.clear()
    notif_mgr._check_repeat_alert()
    assert NotificationType.LOW_BATTERY.value in received_notifs

    # Plugging in the charger resolves the repetition
    notif_mgr.check_battery_thresholds(60, True)
    assert notif_mgr._repeat_pending is None

    # Charging to target -> repetition pending until charger is unplugged
    received_notifs.clear()
    notif_mgr.check_battery_thresholds(85, True)
    assert NotificationType.CHARGING_REACHED.value in received_notifs
    assert notif_mgr._repeat_pending is not None
    assert notif_mgr._repeat_pending["type"] == NotificationType.CHARGING_REACHED.value

    # Unplugging the charger resolves the repetition
    notif_mgr.check_battery_thresholds(85, False)
    assert notif_mgr._repeat_pending is None


def test_repeat_alerts_disabled_by_default(temp_dir):
    """No repetition is scheduled when the option is disabled."""
    cfg_file = temp_dir / "test_settings.json"
    settings = SettingsManager(config_file=cfg_file)
    loc = LocalizationManager(current_lang="en")
    db = DatabaseManager(db_path=temp_dir / "test.db")
    notif_mgr = NotificationManager(settings, loc, db)

    assert settings.get("repeat_alerts_enabled") is False
    notif_mgr.check_battery_thresholds(50, False)
    notif_mgr.check_battery_thresholds(18, False)
    assert notif_mgr._repeat_pending is None

    # Disabling the option while an alert is pending clears it
    settings.set("repeat_alerts_enabled", True)
    notif_mgr.check_battery_thresholds(18, False)
    assert notif_mgr._repeat_pending is not None
    settings.set("repeat_alerts_enabled", False)
    assert notif_mgr._repeat_pending is None
    assert notif_mgr._repeat_timer.isActive() is False


def test_cooldown_bypass_for_repeated_alerts(temp_dir):
    """Repeated alerts bypass the cooldown window while normal ones do not."""
    cfg_file = temp_dir / "test_settings.json"
    settings = SettingsManager(config_file=cfg_file)
    loc = LocalizationManager(current_lang="en")
    db = DatabaseManager(db_path=temp_dir / "test.db")
    notif_mgr = NotificationManager(settings, loc, db)

    received_notifs = []
    notif_mgr.notification_triggered.connect(lambda t, title, msg: received_notifs.append(t))

    notif_mgr.send_notification("general", "Title", "Message")
    assert len(received_notifs) == 1

    # Suppressed by the cooldown window
    notif_mgr.send_notification("general", "Title", "Message")
    assert len(received_notifs) == 1

    # Bypassed explicitly (used by the repetition timer)
    notif_mgr.send_notification("general", "Title", "Message", bypass_cooldown=True)
    assert len(received_notifs) == 2


def _build_main_window(tmp_dir, lang: str):
    """Build a real MainWindow wired to temporary settings/database files."""
    settings = SettingsManager(config_file=tmp_dir / "ui_settings.json")
    settings.set("language", lang)
    loc = LocalizationManager(current_lang=lang)
    db = DatabaseManager(db_path=tmp_dir / "ui_test.db")
    notif_mgr = NotificationManager(settings, loc, db)
    monitor = BatteryMonitor(interval_seconds=600)

    # Mirror the boot sequence of main.py (direction is chosen before the UI exists)
    QApplication.setLayoutDirection(
        Qt.LayoutDirection.RightToLeft if loc.is_rtl() else Qt.LayoutDirection.LeftToRight)

    window = MainWindow(monitor, settings, loc, notif_mgr, db,
                        QIcon(str(ICONS_DIR / "app_icon.png")))
    window.resize(900, 600)
    window.show()
    QApplication.processEvents()
    return window, loc, monitor


def _label_side_gaps(widget):
    """Measure the gap between the painted label and both widget edges."""
    image = widget.grab().toImage()
    width, height = image.width(), image.height()
    background = image.pixelColor(width // 2, 3)
    xs = []
    for y in range(7, height - 7):
        for x in range(7, width - 7):
            pixel = image.pixelColor(x, y)
            if pixel.alpha() == 0:
                continue
            if (abs(pixel.red() - background.red())
                    + abs(pixel.green() - background.green())
                    + abs(pixel.blue() - background.blue())) > 130:
                xs.append(x)
    if not xs:
        return None
    return min(xs), width - 1 - max(xs)


def _measure_label_gaps(widget):
    """Left/right gaps of a short probe label (font-size independent check)."""
    original = widget.text()
    widget.setText("MM")                       # short text: never fills the widget
    QApplication.processEvents()
    try:
        gaps = _label_side_gaps(widget)
    finally:
        widget.setText(original)
        QApplication.processEvents()
    return gaps


def test_sidebar_labels_hug_leading_edge(temp_dir):
    """Labels must hug the right edge in Arabic and the left edge in English."""
    window, loc, monitor = _build_main_window(temp_dir, "ar")
    try:
        for lang, expect_right in (("ar", True), ("en", False)):
            if lang != loc.current_lang:
                loc.set_language(lang)
                QApplication.processEvents()

            widgets = [(window.brand_title, "brand title")]
            widgets += [(btn, f"nav button {i}") for i, btn in enumerate(window.nav_buttons)]

            for widget, name in widgets:
                gaps = _measure_label_gaps(widget)
                assert gaps is not None, f"{name}: nothing was painted"
                left_gap, right_gap = gaps
                if expect_right:
                    assert right_gap < left_gap, (
                        f"{name} must hug the RIGHT edge for {lang} "
                        f"(left gap={left_gap}, right gap={right_gap})")
                else:
                    assert left_gap < right_gap, (
                        f"{name} must hug the LEFT edge for {lang} "
                        f"(left gap={left_gap}, right gap={right_gap})")
    finally:
        monitor.stop()
        window.hide()
        window.deleteLater()
        QApplication.setLayoutDirection(Qt.LayoutDirection.LeftToRight)


def test_sidebar_side_follows_language(temp_dir):
    """Arabic (RTL) keeps the sidebar on the right; English (LTR) moves it left."""
    window, loc, monitor = _build_main_window(temp_dir, "ar")
    try:
        assert loc.is_rtl() is True
        assert window.sidebar.x() > window.stack.x(), "Arabic must show the sidebar on the right"

        # Live language switch (Settings page): Arabic -> English
        loc.set_language("en")
        QApplication.processEvents()
        assert window.sidebar.x() < window.stack.x(), "English must show the sidebar on the left"

        # ...and back to Arabic
        loc.set_language("ar")
        QApplication.processEvents()
        assert loc.is_rtl() is True
        assert window.sidebar.x() > window.stack.x(), "Arabic must restore the sidebar on the right"
    finally:
        monitor.stop()
        window.hide()
        window.deleteLater()
        QApplication.setLayoutDirection(Qt.LayoutDirection.LeftToRight)


def test_sidebar_collapse_shows_icons_only_and_restores(temp_dir):
    """Collapsing hides labels, follows the language, and restores the original layout."""
    window, loc, monitor = _build_main_window(temp_dir, "en")
    try:
        original_texts = [btn.text() for btn in window.nav_buttons]
        assert window.sidebar.width() == window.SIDEBAR_EXPANDED_WIDTH
        assert window.brand_title.isHidden() is False
        assert window.btn_sidebar_toggle.toolTip() == loc.tr("collapse_sidebar")

        window.btn_sidebar_toggle.click()
        QApplication.processEvents()

        assert window.sidebar.width() == window.SIDEBAR_COLLAPSED_WIDTH
        assert window.brand_title.isHidden() is True
        for index, btn in enumerate(window.nav_buttons):
            assert btn.text() == window._NAV_ITEMS[index][0]
            assert btn.toolTip() == loc.tr(window._NAV_ITEMS[index][1])
        assert window.btn_sidebar_toggle.toolTip() == loc.tr("expand_sidebar")

        # Navigation keeps working and the active page survives the round trip.
        window.btn_settings.click()
        QApplication.processEvents()
        assert window.stack.currentIndex() == 3

        window.btn_sidebar_toggle.click()
        QApplication.processEvents()

        assert window.sidebar.width() == window.SIDEBAR_EXPANDED_WIDTH
        assert window.brand_title.isHidden() is False
        assert [btn.text() for btn in window.nav_buttons] == original_texts
        assert window.stack.currentIndex() == 3
        assert window.btn_sidebar_toggle.toolTip() == loc.tr("collapse_sidebar")

        # A language switch while collapsed keeps the rail icon-only and the
        # sidebar on the language-appropriate side.
        loc.set_language("ar")
        QApplication.processEvents()
        assert window.sidebar.x() > window.stack.x()
        window.set_sidebar_collapsed(True)
        QApplication.processEvents()
        assert window.btn_dashboard.toolTip() == "لوحة التحكم"

        loc.set_language("en")
        QApplication.processEvents()
        assert window.sidebar.x() < window.stack.x()
        assert window.sidebar.width() == window.SIDEBAR_COLLAPSED_WIDTH
        assert window.brand_title.isHidden() is True
        assert window.btn_dashboard.text() == "📊"
        assert window.btn_dashboard.toolTip() == "Dashboard"
        assert window.btn_sidebar_toggle.toolTip() == "Expand sidebar"

        window.set_sidebar_collapsed(False)
        QApplication.processEvents()
        assert window.btn_dashboard.text() == "📊  Dashboard"
        assert window.btn_sidebar_toggle.toolTip() == "Collapse sidebar"
    finally:
        monitor.stop()
        window.hide()
        window.deleteLater()
        for _ in range(2):
            QApplication.processEvents()
            QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        QApplication.setLayoutDirection(Qt.LayoutDirection.LeftToRight)


# ----------------------------------------------------------------------
# Repeating alerts (repeat until the charger is plugged / unplugged)
# ----------------------------------------------------------------------

def _make_notification_manager(tmp_dir, **overrides):
    """NotificationManager on temporary files, with the given settings applied."""
    settings = SettingsManager(config_file=tmp_dir / "repeat_settings.json")
    for key, value in overrides.items():
        settings.set(key, value)
    loc = LocalizationManager(current_lang="en")
    db = DatabaseManager(db_path=tmp_dir / "repeat.db")
    manager = NotificationManager(settings, loc, db)
    received = []
    manager.notification_triggered.connect(lambda t, title, msg: received.append(t))
    return manager, settings, received


def test_repeat_timer_starts_on_demand_only(temp_dir):
    """The repetition timer idles while nothing is waiting to be repeated."""
    manager, settings, received = _make_notification_manager(
        temp_dir, repeat_alerts_enabled=True, repeat_alert_interval=30, cooldown_period=0)

    assert manager._repeat_timer.isActive() is False     # enabled, but nothing pending
    manager.check_battery_thresholds(50, False)
    assert manager._repeat_timer.isActive() is False

    manager.check_battery_thresholds(18, False)
    assert manager._repeat_pending is not None
    assert manager._repeat_timer.isActive() is True      # pending -> running

    manager.check_battery_thresholds(60, True)           # charger plugged -> resolved
    assert manager._repeat_pending is None
    assert manager._repeat_timer.isActive() is False     # idle again


def test_repeat_alert_cap_stops_repetitions(temp_dir):
    """A long-lasting condition stops repeating once its budget is used up."""
    manager, settings, received = _make_notification_manager(
        temp_dir, repeat_alerts_enabled=True, repeat_alert_interval=30,
        cooldown_period=0, repeat_alert_max_count=2)
    low = NotificationType.LOW_BATTERY.value

    manager.check_battery_thresholds(50, False)
    received.clear()
    manager.check_battery_thresholds(18, False)
    assert low in received
    assert manager._repeat_pending is not None

    for _ in range(2):                                   # the whole budget
        received.clear()
        manager._check_repeat_alert()
        assert low in received

    received.clear()                                     # budget exhausted
    manager._check_repeat_alert()
    assert received == []
    assert manager._repeat_pending is None
    assert manager._repeat_timer.isActive() is False

    # The battery stays low: the repetition must not be re-armed
    manager.check_battery_thresholds(18, False)
    received.clear()
    manager._check_repeat_alert()
    assert received == []
    assert manager._repeat_pending is None

    # The condition clears, so a new crossing repeats again
    manager.check_battery_thresholds(40, False)
    manager.check_battery_thresholds(18, False)
    assert manager._repeat_pending is not None
    assert manager._repeat_timer.isActive() is True


def test_repeat_max_count_zero_means_unlimited(temp_dir):
    """0 keeps the previous unlimited behaviour available."""
    manager, settings, received = _make_notification_manager(
        temp_dir, repeat_alerts_enabled=True, repeat_alert_interval=30,
        cooldown_period=0, repeat_alert_max_count=0)
    low = NotificationType.LOW_BATTERY.value

    manager.check_battery_thresholds(50, False)
    manager.check_battery_thresholds(18, False)
    for _ in range(20):
        received.clear()
        manager._check_repeat_alert()
        assert low in received
    assert manager._repeat_pending is not None


def test_repeat_interval_invalid_value_is_guarded(temp_dir):
    """A hand-edited settings file must never crash the app (or the timer)."""
    manager, settings, received = _make_notification_manager(
        temp_dir, repeat_alerts_enabled=True, repeat_alert_interval=30)

    manager._start_repeat_timer()
    assert manager._repeat_timer.isActive() is True

    for broken in (None, "", "abc", -5):                 # must not raise
        settings.set("repeat_alert_interval", broken)
        assert manager._repeat_timer.isActive() is True

    settings.set("repeat_alert_interval", 60)
    assert manager._repeat_timer.interval() == 60 * 1000


def test_suppressed_first_alert_is_retried_later(temp_dir):
    """An alert blocked by the cooldown must not count as delivered."""
    manager, settings, received = _make_notification_manager(
        temp_dir, repeat_alerts_enabled=True, repeat_alert_interval=30,
        cooldown_period=3600)
    low = NotificationType.LOW_BATTERY.value

    manager.check_battery_thresholds(50, False)
    assert manager.send_notification(low, "Title", "Message") is True   # prime the cooldown
    received.clear()

    manager.check_battery_thresholds(18, False)
    assert received == []                          # suppressed by the cooldown
    assert manager._low_notified is False          # ...and not marked as delivered
    assert manager._repeat_pending is None         # ...so nothing repeats silently

    settings.set("cooldown_period", 0)             # cooldown over -> retried
    manager.check_battery_thresholds(18, False)
    assert low in received
    assert manager._repeat_pending is not None


def test_disabling_notification_type_clears_pending_repeat(temp_dir):
    """Switching a type off stops its repetition instead of retrying silently."""
    manager, settings, received = _make_notification_manager(
        temp_dir, repeat_alerts_enabled=True, repeat_alert_interval=30, cooldown_period=0)

    manager.check_battery_thresholds(50, False)
    manager.check_battery_thresholds(18, False)
    assert manager._repeat_pending is not None
    assert manager._repeat_timer.isActive() is True

    settings.set("notify_low_battery", False)
    assert manager._repeat_pending is None
    assert manager._repeat_timer.isActive() is False

    settings.set("notify_low_battery", True)
    manager.check_battery_thresholds(18, False)    # next reading re-arms it
    assert manager._repeat_pending is not None


def test_muting_all_notifications_clears_pending_repeat(temp_dir):
    """Turning every notification off also stops pending repetitions."""
    manager, settings, received = _make_notification_manager(
        temp_dir, repeat_alerts_enabled=True, repeat_alert_interval=30, cooldown_period=0)

    manager.check_battery_thresholds(50, False)
    manager.check_battery_thresholds(18, False)
    assert manager._repeat_pending is not None

    settings.set("notifications_enabled", False)
    assert manager._repeat_pending is None
    assert manager._repeat_timer.isActive() is False
    assert manager.send_notification(NotificationType.LOW_BATTERY.value, "T", "M") is False


def test_plugged_but_discharging_still_alerts(temp_dir):
    """A charger that cannot keep up must not silence low-battery alerts."""
    manager, settings, received = _make_notification_manager(
        temp_dir, repeat_alerts_enabled=True, repeat_alert_interval=30, cooldown_period=0)
    low = NotificationType.LOW_BATTERY.value

    manager.check_battery_thresholds(50, True, BatteryStatusEnum.DISCHARGING)
    received.clear()

    manager.check_battery_thresholds(18, True, BatteryStatusEnum.DISCHARGING)
    assert low in received                        # still warned while draining
    assert manager._repeat_pending is not None

    manager.check_battery_thresholds(85, True, BatteryStatusEnum.DISCHARGING)
    assert NotificationType.CHARGING_REACHED.value not in received

    received.clear()                              # real charging still reports the target
    manager.check_battery_thresholds(85, True, BatteryStatusEnum.CHARGING)
    assert NotificationType.CHARGING_REACHED.value in received


def test_battery_protection_reminder_gates_charge_alerts(temp_dir):
    """The protection reminder checkbox now really controls charge alerts."""
    manager, settings, received = _make_notification_manager(
        temp_dir, repeat_alerts_enabled=True, repeat_alert_interval=30,
        cooldown_period=0, battery_protection_reminder=False)

    manager.check_battery_thresholds(50, True)
    received.clear()
    manager.check_battery_thresholds(85, True)
    assert received == []                          # charge reminder disabled
    assert manager._repeat_pending is None

    manager.check_battery_thresholds(50, False)    # low-battery alerts unaffected
    received.clear()
    manager.check_battery_thresholds(18, False)
    assert NotificationType.LOW_BATTERY.value in received

    settings.set("battery_protection_reminder", True)
    manager.check_battery_thresholds(85, True)
    assert NotificationType.CHARGING_REACHED.value in received
    assert manager._repeat_pending is not None

    settings.set("battery_protection_reminder", False)
    assert manager._repeat_pending is None         # pending repetition cleared


def test_toast_failure_requests_tray_fallback(temp_dir, monkeypatch):
    """A native toast that fails must ask the UI for a tray balloon."""
    manager, settings, received = _make_notification_manager(temp_dir)
    fallbacks = []
    manager.toast_failed.connect(lambda t, title, msg, crit: fallbacks.append((t, crit)))

    monkeypatch.setattr(NotificationManager, "_deliver_toast",
                        staticmethod(lambda *args, **kwargs: False))
    manager._toast_worker(None, NotificationType.LOW_BATTERY.value, "Title", "Message", True, False)

    assert fallbacks == [(NotificationType.LOW_BATTERY.value, True)]


def test_critical_alert_types_match_the_manager(temp_dir):
    """The tray-fallback classification must match the manager's critical flag."""
    assert NotificationType.VERY_LOW_BATTERY.value in CRITICAL_ALERT_TYPES
    assert NotificationType.CRITICAL_BATTERY.value in CRITICAL_ALERT_TYPES
    assert NotificationType.LOW_BATTERY.value not in CRITICAL_ALERT_TYPES

    manager, settings, received = _make_notification_manager(
        temp_dir, repeat_alerts_enabled=True, repeat_alert_interval=30, cooldown_period=0)
    manager.check_battery_thresholds(50, False)
    manager.check_battery_thresholds(8, False)     # very low -> critical handling
    assert manager._repeat_pending is not None
    assert manager._repeat_pending["is_critical"] is True


def test_tray_balloon_is_a_fallback_only_and_close_uses_themed_popup(temp_dir, monkeypatch):
    """Alerts must never be duplicated; closing to tray must not show a "Python" balloon."""
    window, loc, monitor = _build_main_window(temp_dir, "ar")
    try:
        balloons = []
        monkeypatch.setattr(
            window.tray_manager, "show_message",
            lambda title, message, is_critical=False: balloons.append((title, is_critical)))

        monkeypatch.setattr("ui.main_window.WINOTIFY_AVAILABLE", True)
        window.on_notification_triggered(NotificationType.LOW_BATTERY.value, "t1", "m1")
        assert balloons == []                      # the native toast already covered it

        monkeypatch.setattr("ui.main_window.WINOTIFY_AVAILABLE", False)
        window.on_notification_triggered(NotificationType.LOW_BATTERY.value, "t2", "m2")
        assert balloons == [("t2", False)]         # fallback, information icon

        window.on_notification_triggered(NotificationType.CRITICAL_BATTERY.value, "t3", "m3")
        assert balloons[-1] == ("t3", True)        # critical alerts keep the warning icon

        window.on_toast_failed(NotificationType.VERY_LOW_BATTERY.value, "t4", "m4", True)
        assert balloons[-1] == ("t4", True)        # failure fallback preserves the flag

        # on_toast_failed must NOT show a tray balloon when custom_window is selected,
        # even if a stale in-flight toast signal arrives after the mode was changed.
        window.settings.set("notification_delivery_mode", "custom_window")
        prev_len = len(balloons)
        window.on_toast_failed(NotificationType.LOW_BATTERY.value, "t5", "m5", False)
        assert len(balloons) == prev_len, (
            "on_toast_failed must not show a tray balloon in custom_window mode"
        )

        # Closing to tray must use the app's themed popup, never the shell
        # balloon that Windows labels with the host executable ("Python").
        window.notification_popup.hide_popup()
        QApplication.processEvents()
        assert window.notification_popup.isVisible() is False

        window.close()
        QApplication.processEvents()

        assert window.isHidden() is True
        assert len(balloons) == prev_len
        assert window.notification_popup.isVisible() is True
        assert window.notification_popup.title_label.text() == loc.tr("app_name")
        assert window.notification_popup.message_label.text() == loc.tr("tray_background_msg")
        assert window.notification_popup.card.property("severity") == "info"

        # An active battery alert must never be replaced by the status note.
        window.notification_popup.hide_popup()
        window.show()
        QApplication.processEvents()
        window.notification_popup.show_notification(
            "Active alert", "Battery is low", severity="warning", duration_ms=5000)
        window.close()
        QApplication.processEvents()
        assert window.notification_popup.title_label.text() == "Active alert"
        assert window.notification_popup.message_label.text() == "Battery is low"

        # Disabled floating popups / notifications must silence the close note.
        window.notification_popup.hide_popup()
        window.show()
        QApplication.processEvents()
        window.settings.set("popup_notifications_enabled", False)
        window.close()
        QApplication.processEvents()
        assert window.notification_popup.isVisible() is False
        assert len(balloons) == prev_len

        window.notification_popup.hide_popup()
        window.show()
        QApplication.processEvents()
        window.settings.set("popup_notifications_enabled", True)
        window.settings.set("notifications_enabled", False)
        window.close()
        QApplication.processEvents()
        assert window.notification_popup.isVisible() is False
        assert len(balloons) == prev_len
    finally:
        window.notification_popup.hide_popup()
        monitor.stop()
        window.hide()
        window.deleteLater()
        for _ in range(2):
            QApplication.processEvents()
            QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        QApplication.setLayoutDirection(Qt.LayoutDirection.LeftToRight)



# ----------------------------------------------------------------------
# Remaining-time sentinels, async sampling and the AC/battery transition
# ----------------------------------------------------------------------

def _fake_battery(percent=37, secsleft=1586, power_plugged=False):
    """Stand-in for `psutil.sensors_battery()` (only the used fields)."""
    from types import SimpleNamespace
    return SimpleNamespace(percent=percent, secsleft=secsleft, power_plugged=power_plugged)


def _spin_until(predicate, timeout_s=5.0):
    """Run the Qt event loop until `predicate()` is true (or the timeout hits)."""
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        QApplication.processEvents()
        if predicate():
            return True
        time.sleep(0.01)
    QApplication.processEvents()
    return predicate()


def _stub_os_queries(monkeypatch, runtime=None):
    """Keep PowerShell out of the test run (the WMI calls are blocked instead)."""
    monkeypatch.setattr("core.battery_monitor.get_battery_health_wmi",
                        lambda: (None, None, None))
    monkeypatch.setattr("core.battery_monitor.get_estimated_run_time_wmi",
                        lambda: runtime)


def test_time_remaining_sentinels_never_reach_the_ui():
    """0xFFFFFFFF / -1 / 71582788 / >48h mean "unknown", not 136 years."""
    from utils.helpers import (MAX_REASONABLE_SECONDS, UNKNOWN_TIME_SENTINELS,
                               format_time_remaining, sanitize_time_remaining,
                               sanitize_time_remaining_minutes)

    # 4294967295 s is exactly what Windows reports after an AC/battery switch
    # (unsigned 0xFFFFFFFF) and what used to be printed as "1193046 h 28 m".
    assert sanitize_time_remaining(4294967295) is None
    assert sanitize_time_remaining(-1) is None
    assert sanitize_time_remaining(0) is None
    assert sanitize_time_remaining(-2) is None              # POWER_TIME_UNLIMITED
    assert sanitize_time_remaining(MAX_REASONABLE_SECONDS + 1) is None
    assert sanitize_time_remaining(None) is None
    assert sanitize_time_remaining("nonsense") is None
    assert sanitize_time_remaining(5400) == 5400            # real value is kept

    # WMI repeats the same sentinel in minutes.
    assert 71582788 in UNKNOWN_TIME_SENTINELS
    assert sanitize_time_remaining_minutes(71582788) is None
    assert sanitize_time_remaining_minutes(120) == 7200

    assert "1193046" not in format_time_remaining(4294967295, "en")
    assert format_time_remaining(4294967295, "ar") == "غير متوفر"
    assert format_time_remaining(4294967295, "en") == "Unavailable"
    assert format_time_remaining(5400, "en") == "1h 30m"


def test_wmi_runtime_parsing_ignores_the_unknown_sentinel(monkeypatch):
    """The WMI fallback must reject its own sentinel and survive failures."""
    from utils import helpers

    monkeypatch.setattr(helpers, "is_windows", lambda: True)
    monkeypatch.setattr(helpers, "_run_hidden", lambda *a, **k: "71582788\n")
    assert helpers.get_estimated_run_time_wmi() is None      # still estimating

    monkeypatch.setattr(helpers, "_run_hidden", lambda *a, **k: "90\n")
    assert helpers.get_estimated_run_time_wmi() == 5400      # 90 minutes

    monkeypatch.setattr(helpers, "_run_hidden", lambda *a, **k: None)
    assert helpers.get_estimated_run_time_wmi() is None      # timeout / failure


def test_dashboard_time_card_uses_localized_placeholders(temp_dir):
    """The time card shows "calculating…"/"unavailable" - never a raw value."""
    from core.battery_monitor import BatterySnapshot

    window, loc, monitor = _build_main_window(temp_dir, "ar")
    try:
        dashboard = window.view_dashboard

        def snapshot(secs_left, estimating_time=False):
            return BatterySnapshot(
                has_battery=True, percent=40, power_plugged=False, secs_left=secs_left,
                status=BatteryStatusEnum.DISCHARGING, device_name="Test PC",
                estimating_time=estimating_time)

        dashboard.update_snapshot(snapshot(None, estimating_time=True))
        assert dashboard.card_time.value_label.text() == loc.tr("calculating")

        dashboard.update_snapshot(snapshot(None))
        assert dashboard.card_time.value_label.text() == loc.tr("unavailable")

        dashboard.update_snapshot(snapshot(5400))
        assert dashboard.card_time.value_label.text() == "1 س و 30 د"
    finally:
        monitor.stop()
        window.hide()
        window.deleteLater()
        QApplication.setLayoutDirection(Qt.LayoutDirection.LeftToRight)



def test_os_queries_never_block_the_gui_thread(monkeypatch):
    """Unplugging must not freeze the UI: the OS read happens on a worker thread."""
    monitor = BatteryMonitor(interval_seconds=600)
    try:
        def slow_query():
            time.sleep(0.6)                 # stands in for the slow PowerShell probe
            return _fake_battery(secsleft=1586, power_plugged=False)

        monkeypatch.setattr("core.battery_monitor.psutil.sensors_battery", slow_query)
        _stub_os_queries(monkeypatch)

        snapshots = []
        monitor.data_updated.connect(snapshots.append)

        started = time.perf_counter()
        monitor.request_poll()               # what the WM_POWERBROADCAST handler does
        assert time.perf_counter() - started < 0.2
        assert snapshots == []               # nothing was sampled on this thread

        monitor.poll_battery()               # periodic timer path
        assert time.perf_counter() - started < 0.2

        # A 100 ms GUI timer still fires while the 600 ms OS read is in flight
        ticks = []
        QTimer.singleShot(100, lambda: ticks.append(1))
        assert _spin_until(lambda: len(snapshots) == 1)
        assert ticks == [1]
        assert snapshots[0].secs_left == 1586
    finally:
        monitor.stop()


def test_unplug_shows_calculating_then_a_real_value(monkeypatch):
    """After unplugging: sentinel -> "calculating…" -> real number, automatically."""
    monitor = BatteryMonitor(interval_seconds=600)
    try:
        _stub_os_queries(monkeypatch)
        monitor.TIME_RETRY_INTERVAL_MS = 40      # keep the retry chain testable
        monitor.WMI_TIME_MIN_INTERVAL_S = 0.0

        snapshots = []
        monitor.data_updated.connect(snapshots.append)

        # Baseline: charging, remaining time still unknown while on AC
        monkeypatch.setattr("core.battery_monitor.psutil.sensors_battery",
                            lambda: _fake_battery(secsleft=0xFFFFFFFF, power_plugged=True))
        monitor.poll_battery()
        assert _spin_until(lambda: len(snapshots) >= 1, timeout_s=2.0)
        assert snapshots[-1].secs_left is None
        # Unknown remaining time is normal while charging: "unavailable",
        # and no retry budget is burned (unlike right after an unplug).
        assert snapshots[-1].estimating_time is False
        assert monitor._retry_timer.isActive() is False
        assert monitor._time_retries_left == monitor.MAX_TIME_RETRIES

        # Unplug: Windows sends the 0xFFFFFFFF sentinel for a few seconds
        monkeypatch.setattr("core.battery_monitor.psutil.sensors_battery",
                            lambda: _fake_battery(secsleft=0xFFFFFFFF, power_plugged=False))
        monitor.request_poll()
        assert _spin_until(lambda: len(snapshots) >= 2, timeout_s=2.0)
        assert snapshots[-1].power_plugged is False
        assert snapshots[-1].secs_left is None
        assert snapshots[-1].estimating_time is True         # -> "قيد الحساب…"
        assert monitor._retry_timer.isActive() is True

        # Windows finishes the estimate on its own; the UI switches automatically
        monkeypatch.setattr("core.battery_monitor.psutil.sensors_battery",
                            lambda: _fake_battery(secsleft=5400, power_plugged=False))
        assert _spin_until(lambda: snapshots[-1].secs_left == 5400, timeout_s=2.0)
        assert snapshots[-1].estimating_time is False
        assert monitor._retry_timer.isActive() is False
    finally:
        monitor.stop()


def test_time_retry_budget_ends_as_unavailable(monkeypatch):
    """A value Windows never computes falls back to "unavailable", not a number."""
    monitor = BatteryMonitor(interval_seconds=600)
    try:
        _stub_os_queries(monkeypatch)            # the WMI fallback knows nothing either
        monitor.TIME_RETRY_INTERVAL_MS = 20

        snapshots = []
        monitor.data_updated.connect(snapshots.append)

        monkeypatch.setattr("core.battery_monitor.psutil.sensors_battery",
                            lambda: _fake_battery(secsleft=0xFFFFFFFF, power_plugged=False))

        attempts = monitor.MAX_TIME_RETRIES
        for _ in range(attempts):
            monitor.poll_battery()
            assert _spin_until(lambda: len(snapshots) >= 1, timeout_s=2.0)
            assert snapshots[-1].estimating_time is True
            assert snapshots[-1].secs_left is None

        # Budget for this transition is used up -> "unavailable" from now on
        monitor.poll_battery()
        assert _spin_until(lambda: snapshots[-1].estimating_time is False, timeout_s=2.0)
        assert snapshots[-1].secs_left is None
        assert monitor._retry_timer.isActive() is False

        # ...until a usable value finally appears
        monkeypatch.setattr("core.battery_monitor.psutil.sensors_battery",
                            lambda: _fake_battery(secsleft=1800, power_plugged=False))
        monitor.poll_battery()
        assert _spin_until(lambda: snapshots[-1].secs_left == 1800, timeout_s=2.0)
        assert snapshots[-1].estimating_time is False
    finally:
        monitor.stop()




def test_power_broadcast_filter_reacts_to_power_messages_only():
    """The native filter fires for WM_POWERBROADCAST and survives junk input."""
    import ctypes
    from core.battery_monitor import (WM_POWERBROADCAST, _PowerBroadcastFilter,
                                      _WindowsMessage)

    calls = []
    keep_alive = []
    event_filter = _PowerBroadcastFilter(lambda: calls.append(1))

    def message(message_id):
        msg = _WindowsMessage()
        msg.message = message_id
        keep_alive.append(msg)                   # the struct must outlive the call
        return ctypes.cast(ctypes.pointer(msg), ctypes.c_void_p).value

    assert event_filter.nativeEventFilter(b"windows_generic_MSG",
                                          message(WM_POWERBROADCAST)) == (False, 0)
    assert calls == [1]

    assert event_filter.nativeEventFilter(b"windows_generic_MSG", message(0x0113)) == (False, 0)
    assert calls == [1]                          # WM_TIMER is not a power event

    assert event_filter.nativeEventFilter(b"xcb_generic_event_t", message(WM_POWERBROADCAST)) \
        == (False, 0)
    assert calls == [1]                          # other platforms are ignored

    # Broken pointers must never raise inside the event loop
    assert event_filter.nativeEventFilter(b"windows_generic_MSG", 0) == (False, 0)
    assert event_filter.nativeEventFilter(b"windows_generic_MSG", "not-a-pointer") == (False, 0)
    assert calls == [1]


# ----------------------------------------------------------------------
# View switching performance / alert visibility (regression tests)
# ----------------------------------------------------------------------

def test_database_writes_are_coalesced_and_drained(temp_dir):
    """Telemetry inserts are buffered and land in one transaction, never in a click."""
    db = DatabaseManager(db_path=temp_dir / "coalesced.db")

    for percent in (40, 39, 38, 37):
        db.log_battery_reading(percent, False, "discharging", 3600)

    # Still buffered: nothing was written while the GUI work was in progress.
    assert db.pending_write_count() == 4

    assert db.flush_pending() is True
    assert db.pending_write_count() == 0

    rows = db.get_history("today")
    assert [row["percent"] for row in rows] == [40, 39, 38, 37]


def test_history_page_loads_off_the_gui_thread_and_caps_rows(temp_dir, monkeypatch):
    """Opening the history page must not block, and long ranges must stay small."""
    window, loc, monitor = _build_main_window(temp_dir, "en")
    try:
        # A long history for the window's own database (the default filter is "today").
        for index in range(650):
            window.db.log_battery_reading(60 - (index % 40), index % 2 == 0, "discharging", None)
        window.db.flush_pending()

        view = window.view_history
        assert view.MAX_TABLE_ROWS < 650          # the fixture really exercises the cap

        # Record which thread every query runs on.
        threads = []
        original = view.db.get_history
        monkeypatch.setattr(view.db, "get_history",
                            lambda *a, **kw: (threads.append(QThread.currentThread()),
                                              original(*a, **kw))[1])

        view.mark_dirty()                         # force a refresh on this visit
        t0 = time.perf_counter()
        window.switch_view(1)
        elapsed_ms = (time.perf_counter() - t0) * 1000
        assert elapsed_ms < 100, f"switching to the history page blocked for {elapsed_ms:.0f} ms"

        assert _spin_until(lambda: not view._loading, timeout_s=5.0)
        gui_thread = QApplication.instance().thread()
        assert threads, "the history query never ran"
        assert all(thread is not gui_thread for thread in threads), "the query ran on the GUI thread"

        assert view.table.rowCount() == view.MAX_TABLE_ROWS
        assert len(view.chart.data_points) <= view.MAX_CHART_POINTS
    finally:
        monitor.stop()


def test_history_page_reuses_its_cache_between_visits(temp_dir, monkeypatch):
    """A cached page must not query the database again until new data arrives."""
    window, loc, monitor = _build_main_window(temp_dir, "en")
    try:
        view = window.view_history
        window.switch_view(1)
        assert _spin_until(lambda: not view._loading, timeout_s=5.0)

        queries = []
        original = view.db.get_history
        monkeypatch.setattr(view.db, "get_history",
                            lambda *a, **kw: (queries.append(1), original(*a, **kw))[1])

        window.switch_view(0)
        window.switch_view(1)                     # fresh + clean -> served from cache
        assert queries == []

        view.mark_dirty()                         # a new sample arrived
        window.switch_view(0)
        window.switch_view(1)
        # Wait for the query *and* for the worker to release the database file.
        assert _spin_until(lambda: len(queries) == 1 and not view._loading, timeout_s=5.0)
    finally:
        monitor.stop()


def test_downsampled_chart_keeps_peaks_and_dips(temp_dir):
    """Reducing the series must not hide a drop or a spike."""
    window, loc, monitor = _build_main_window(temp_dir, "en")
    try:
        points = [{"percent": 50, "timestamp": str(i)} for i in range(100)]
        points[10]["percent"] = 12
        points[70]["percent"] = 97
        reduced = window.view_history._downsample_for_chart(points)

        assert len(reduced) <= window.view_history.MAX_CHART_POINTS
        assert min(p["percent"] for p in reduced) == 12
        assert max(p["percent"] for p in reduced) == 97
    finally:
        monitor.stop()


def test_low_battery_alert_is_mirrored_inside_the_window(temp_dir):
    """The 25% alert must be visible in the app even if Windows hides the toast."""
    window, loc, monitor = _build_main_window(temp_dir, "ar")
    try:
        window.settings.set("low_battery_threshold", 25)
        assert window.alert_banner.isVisible() is False

        window.notif_mgr.check_battery_thresholds(25, False, None)

        assert window.alert_banner.isVisible() is True
        assert window.alert_banner.title_label.text() == loc.tr("notif_low_title")
        assert window.alert_banner.property("severity") == "warning"
        # A warning may fade out on its own...
        assert window.alert_banner._auto_hide.isActive() is True

        window.notif_mgr.check_battery_thresholds(4, False, None)
        assert window.alert_banner.property("severity") == "critical"
        # ...while a critical alert waits for the user.
        assert window.alert_banner._auto_hide.isActive() is False

        window.alert_banner.hide_alert()
        assert window.alert_banner.isVisible() is False
    finally:
        monitor.stop()


def test_in_app_alerts_follow_their_setting(temp_dir):
    """Switching the in-app mirror off keeps the window silent."""
    window, loc, monitor = _build_main_window(temp_dir, "en")
    try:
        window.settings.set("show_in_app_alerts", False)
        window.notif_mgr.send_notification(
            NotificationType.VERY_LOW_BATTERY.value, "t", "m", is_critical=True)
        assert window.alert_banner.isVisible() is False

        window.settings.set("show_in_app_alerts", True)
        window.notif_mgr.send_notification(
            NotificationType.CRITICAL_BATTERY.value, "t2", "m2", is_critical=True)
        assert window.alert_banner.isVisible() is True
    finally:
        monitor.stop()


def test_toast_script_is_escaped_and_its_result_is_checked(monkeypatch):
    """The toast PowerShell must be well formed and its outcome must be known."""
    from types import SimpleNamespace
    import subprocess as real_subprocess
    from core.notification_manager import (_ToastRequest, build_toast_script,
                                           run_toast_script)

    script = build_toast_script(_ToastRequest(
        title="Low & <Battery>", message='25% "now"', sound=True))
    assert "Low &amp; &lt;Battery&gt;" in script
    assert '25% "now"' in script                 # a non-interpolating here-string
    assert "ToastText02" in script
    assert 'src="ms-winsoundevent:Notification.Default"' in script

    silent = build_toast_script(_ToastRequest(title="t", message="m", sound=False))
    assert '<audio silent="true" />' in silent

    # A failing PowerShell run must be reported instead of silently swallowed.
    monkeypatch.setattr("core.notification_manager.subprocess", SimpleNamespace(
        run=lambda *a, **kw: SimpleNamespace(returncode=1, stdout="", stderr="boom"),
        TimeoutExpired=real_subprocess.TimeoutExpired))
    ok, detail = run_toast_script("ignored")
    assert ok is False and "boom" in detail

    monkeypatch.setattr("core.notification_manager.subprocess", SimpleNamespace(
        run=lambda *a, **kw: SimpleNamespace(returncode=0, stdout="", stderr=""),
        TimeoutExpired=real_subprocess.TimeoutExpired))
    assert run_toast_script("ignored") == (True, "")


# ----------------------------------------------------------------------
# Themed combo box caret, alert sound and the side popup
# ----------------------------------------------------------------------

def test_combo_caret_uses_a_real_themed_asset():
    """Qt paints a CSS "border triangle" as a filled rectangle: use an asset.

    The caret is a themed SVG (its stroke carries text_secondary), it sits on the
    trailing physical edge - left in Arabic, right in English - and the space it
    needs is reserved by the padding on that same side.
    """
    from ui.theme import get_stylesheet
    from utils.constants import ICONS_DIR

    for theme, icon_name in (("dark", "chevron-down-dark.svg"),
                             ("light", "chevron-down-light.svg")):
        icon_path = ICONS_DIR / icon_name
        assert icon_path.is_file(), f"{icon_name} is missing from assets/icons"

        for is_rtl in (True, False):
            sheet = get_stylesheet(theme, "#2563EB", is_rtl)

            arrow_rule = sheet[sheet.index("QComboBox::down-arrow"):]
            arrow_rule = arrow_rule[:arrow_rule.index("}")]
            assert f'image: url("{icon_path.as_posix()}")' in arrow_rule
            assert "width: 16px;" in arrow_rule and "height: 16px;" in arrow_rule

            # The old hack that Qt rendered as a filled block must be gone.
            assert "border-left: 5px solid transparent" not in sheet
            assert "border-top: 6px solid" not in sheet

            # Qt mirrors the position keywords for RTL widgets, so the logical
            # keyword is the same in both languages (measured behaviour).
            assert "subcontrol-position: center right;" in sheet

            combo_rule = sheet[sheet.index("QComboBox {"):]
            combo_rule = combo_rule[:combo_rule.index("QComboBox::drop-down")]
            if is_rtl:
                assert "padding-left: 26px;" in combo_rule      # room for the caret
                assert "padding-right: 10px;" in combo_rule
            else:
                assert "padding-right: 26px;" in combo_rule
                assert "padding-left: 10px;" in combo_rule


def test_alert_sound_plays_the_wav_and_silences_the_toast(temp_dir, monkeypatch):
    """An alert must be audible even when Windows mutes the toast audio."""
    from core.notification_manager import DEFAULT_SOUND_FILE

    manager, settings, received = _make_notification_manager(temp_dir)
    played, toasts = [], []

    monkeypatch.setattr(NotificationManager, "_play_sound",
                        staticmethod(lambda path, is_critical=False: played.append(path)))

    def capture_toast(manager_self, toast, *args):
        """Stand-in for NotificationManager._toast_worker (bound, hence `self`)."""
        toasts.append(toast)

    monkeypatch.setattr(NotificationManager, "_toast_worker", capture_toast)
    monkeypatch.setattr("core.notification_manager.WINOTIFY_AVAILABLE", True)

    bundled = DEFAULT_SOUND_FILE
    assert bundled.is_file(), "assets/sounds/notify.wav is missing"
    assert manager._resolve_sound_file() == str(bundled)

    manager.send_notification("general", "Title", "Message", force=True)
    assert _spin_until(lambda: played == [str(bundled)])
    assert _spin_until(lambda: len(toasts) == 1)
    assert toasts[0].sound is False
    assert "general" in received

    # A WAV chosen by the user wins over the bundled one.
    custom = temp_dir / "custom.wav"
    custom.write_bytes(bundled.read_bytes())
    settings.set("sound_path", str(custom))
    played.clear()
    manager.send_notification("general", "Title", "Message", force=True)
    assert _spin_until(lambda: played == [str(custom)])

    # A stale setting falls back to the bundled file instead of going silent.
    settings.set("sound_path", str(temp_dir / "gone.wav"))
    assert manager._resolve_sound_file() == str(bundled)

    # Relative paths are resolved against the project root.
    settings.set("sound_path", "assets/sounds/notify.wav")
    assert manager._resolve_sound_file() == str(bundled)

    # With the sound switched off the alert stays silent everywhere: nothing is
    # played and the toast keeps its "silent" audio, exactly like before.
    settings.set("sound_enabled", False)
    played.clear()
    toasts.clear()
    manager.send_notification("general", "Title", "Message", force=True)
    assert played == []
    assert _spin_until(lambda: len(toasts) == 1)
    assert toasts[0].sound is False


def test_side_popup_shows_alerts_next_to_the_tray(temp_dir):
    """The corner card announces alerts and follows the in-app alert setting.

    It is the channel that works while the window sits in the tray, so it must be
    themed on its own (a top level window inherits nothing), docked to the corner
    Windows uses for toasts (left in Arabic, right in English) and it must let a
    critical alert wait until the user dismisses it.
    """
    window, loc, monitor = _build_main_window(temp_dir, "ar")
    try:
        popup = window.notification_popup
        assert popup.isVisible() is False
        # It lives outside the main window's layout, so it carries the sheet itself.
        assert "#notificationPopup" in popup.styleSheet()

        window.notif_mgr.send_notification(
            NotificationType.LOW_BATTERY.value, "t", "m", force=True)
        assert popup.windowFlags() & Qt.WindowType.Tool
        assert popup.windowFlags() & Qt.WindowType.WindowStaysOnTopHint
        assert popup.isVisible() is True
        assert popup.title_label.text() == "t"
        assert popup.message_label.text() == "m"
        assert popup.card.property("severity") == "warning"
        assert popup.accent.property("severity") == "warning"
        assert popup._auto_hide.isActive() is True          # a warning fades out
        assert popup.close_btn.toolTip() == loc.tr("dismiss_alert")

        # Arabic (RTL): the card is docked to the bottom LEFT corner, like a toast.
        screen = popup.screen() or QApplication.primaryScreen()
        area = screen.availableGeometry()
        assert abs((popup.geometry().bottom() - popup._SHADOW + 1)
                   - (area.bottom() - popup._MARGIN + 1)) <= 2
        assert abs((popup.geometry().left() + popup._SHADOW)
                   - (area.left() + popup._MARGIN)) <= 2

        window.notif_mgr.send_notification(
            NotificationType.VERY_LOW_BATTERY.value, "t2", "m2",
            is_critical=True, force=True)
        assert popup.card.property("severity") == "critical"
        assert popup.accent.property("severity") == "critical"
        assert popup._auto_hide.isActive() is False         # waits for the user

        popup.hide_popup()
        window.alert_banner.hide_alert()
        assert popup.isVisible() is False
        assert popup._auto_hide.isActive() is False

        # Switching the in-app banner off must not hide the floating popup.
        window.settings.set("show_in_app_alerts", False)
        window.notif_mgr.send_notification(
            NotificationType.CRITICAL_BATTERY.value, "t3", "m3",
            is_critical=True, force=True)
        assert popup.isVisible() is True
        assert window.alert_banner.isVisible() is False
    finally:
        monitor.stop()
        window.db.shutdown()
        window.hide()
        window.deleteLater()
        QApplication.setLayoutDirection(Qt.LayoutDirection.LeftToRight)


def _build_env(temp_dir):
    cfg_file = temp_dir / "test_settings.json"
    settings = SettingsManager(config_file=cfg_file)
    loc = LocalizationManager(current_lang="ar")
    db = DatabaseManager(db_path=temp_dir / "test.db")
    notif_mgr = NotificationManager(settings, loc, db)
    return settings, loc, db, notif_mgr


def test_low_battery_triggers_at_25_percent(temp_dir):
    """When low_battery_threshold is configured to 25%, battery at 25% must trigger an alert."""
    settings, loc, db, notif_mgr = _build_env(temp_dir)
    settings.set("low_battery_threshold", 25)
    settings.set("quiet_hours_enabled", False)

    received = []
    notif_mgr.notification_triggered.connect(lambda ntype, t, m: received.append(ntype))

    notif_mgr.check_battery_thresholds(25, False)
    assert NotificationType.LOW_BATTERY.value in received
    assert notif_mgr._low_notified is True


def test_charger_disconnect_resets_low_battery_notified(temp_dir):
    """Disconnecting charger resets low battery notified state so redischarge triggers cleanly."""
    settings, loc, db, notif_mgr = _build_env(temp_dir)
    settings.set("low_battery_threshold", 25)
    settings.set("quiet_hours_enabled", False)

    received = []
    notif_mgr.notification_triggered.connect(lambda ntype, t, m: received.append(ntype))

    # First discharge below 25
    notif_mgr.check_battery_thresholds(25, False)
    assert received == [NotificationType.LOW_BATTERY.value]
    assert notif_mgr._low_notified is True

    # Connect charger
    notif_mgr.check_battery_thresholds(26, True)
    assert NotificationType.CHARGER_CONNECTED.value in received
    assert notif_mgr._low_notified is False

    # Mark as notified to simulate edge condition
    notif_mgr._low_notified = True

    # Disconnect charger -> must reset _low_notified
    notif_mgr.check_battery_thresholds(25, False)
    assert notif_mgr._low_notified is True  # re-triggered upon redischarge!
    assert received.count(NotificationType.LOW_BATTERY.value) == 2


def test_settings_threshold_change_resets_notified_state(temp_dir):
    """Changing threshold settings resets notification flags so the new threshold takes effect immediately."""
    settings, loc, db, notif_mgr = _build_env(temp_dir)
    settings.set("quiet_hours_enabled", False)
    settings.set("low_battery_threshold", 20)

    received = []
    notif_mgr.notification_triggered.connect(lambda ntype, t, m: received.append(ntype))

    # Battery at 25% while threshold is 20% -> no alert
    notif_mgr.check_battery_thresholds(25, False)
    assert NotificationType.LOW_BATTERY.value not in received

    # User changes threshold to 25% in Settings
    settings.set("low_battery_threshold", 25)

    # Next reading at 25% must trigger immediately!
    notif_mgr.check_battery_thresholds(25, False)
    assert NotificationType.LOW_BATTERY.value in received


def test_ui_async_threshold_check(temp_dir):
    """MainWindow.on_battery_data_updated updates UI first and schedules threshold check asynchronously."""
    window, loc, monitor = _build_main_window(temp_dir, "ar")
    try:
        from core.battery_monitor import BatterySnapshot, BatteryStatusEnum
        snapshot = BatterySnapshot(
            has_battery=True,
            percent=85,
            power_plugged=True,
            secs_left=None,
            status=BatteryStatusEnum.CHARGING,
            device_name="TestPC",
        )
        window.settings.set("charging_threshold", 85)
        window.settings.set("quiet_hours_enabled", False)

        received = []
        window.notif_mgr.notification_triggered.connect(lambda ntype, t, m: received.append(ntype))

        window.on_battery_data_updated(snapshot)
        # Dashboard UI values are updated immediately
        assert window.view_dashboard.ring.value == 85
        assert "85%" in window.view_dashboard.status_display.text()

        # Let the deferred event loop tick run
        QApplication.processEvents()
        assert NotificationType.CHARGING_REACHED.value in received
    finally:
        monitor.stop()
        window.db.shutdown()
        window.hide()
        window.deleteLater()


def test_repeat_alert_lifecycle_plug_and_unplug(temp_dir):
    """Repeat alerts must arm when condition holds and stop immediately when charger state transitions."""
    settings, loc, db, notif_mgr = _build_env(temp_dir)
    settings.set("repeat_alerts_enabled", True)
    settings.set("quiet_hours_enabled", False)
    settings.set("low_battery_threshold", 25)
    settings.set("charging_threshold", 85)

    # Discharging below low threshold -> arms repeat alert
    notif_mgr.check_battery_thresholds(24, False)
    assert notif_mgr._repeat_pending is not None
    assert notif_mgr._repeat_pending["type"] == NotificationType.LOW_BATTERY.value
    assert notif_mgr._repeat_timer.isActive() is True

    # Plugging in charger -> immediately stops low battery repeat alert!
    notif_mgr.check_battery_thresholds(25, True)
    assert notif_mgr._repeat_pending is None
    assert notif_mgr._repeat_timer.isActive() is False

    # Charging reaches target threshold -> arms charge-reached repeat alert
    notif_mgr.check_battery_thresholds(85, True)
    assert notif_mgr._repeat_pending is not None
    assert notif_mgr._repeat_pending["type"] == NotificationType.CHARGING_REACHED.value
    assert notif_mgr._repeat_timer.isActive() is True

    # Unplugging charger -> immediately stops charge-reached repeat alert!
    notif_mgr.check_battery_thresholds(85, False)
    assert notif_mgr._repeat_pending is None
    assert notif_mgr._repeat_timer.isActive() is False


def test_low_battery_threshold_change_triggers_immediately(temp_dir):
    """Changing low battery threshold in settings must immediately re-evaluate and trigger if battery matches."""
    settings, loc, db, notif_mgr = _build_env(temp_dir)
    settings.set("quiet_hours_enabled", False)
    settings.set("low_battery_threshold", 20)

    received = []
    notif_mgr.notification_triggered.connect(lambda t, title, msg: received.append(t))

    # Battery is at 25% discharging: at threshold 20%, no alert
    notif_mgr.check_battery_thresholds(25, False)
    assert received == []

    # User changes threshold to 25% in Settings -> must immediately fire!
    settings.set("low_battery_threshold", 25)
    assert NotificationType.LOW_BATTERY.value in received


def test_quiet_hours_allow_low_battery_option(temp_dir):
    """Low battery alert (25%) during quiet hours is suppressed by default, but allowed when option is True."""
    settings, loc, db, notif_mgr = _build_env(temp_dir)
    settings.set("quiet_hours_enabled", True)
    settings.set("quiet_hours_start", "00:00")
    settings.set("quiet_hours_end", "23:59")
    settings.set("allow_critical_in_quiet_hours", True)
    settings.set("allow_low_battery_in_quiet_hours", False)
    settings.set("low_battery_threshold", 25)

    received = []
    notif_mgr.notification_triggered.connect(lambda t, title, msg: received.append(t))

    # Suppressed because allow_low_battery_in_quiet_hours is False
    notif_mgr.check_battery_thresholds(25, False)
    assert NotificationType.LOW_BATTERY.value not in received

    # Now allow low battery during quiet hours
    settings.set("allow_low_battery_in_quiet_hours", True)
    assert NotificationType.LOW_BATTERY.value in received


def test_repeat_alert_separate_charging_and_discharging(temp_dir):
    """Charging and discharging repetitions can be toggled independently."""
    settings, loc, db, notif_mgr = _build_env(temp_dir)
    settings.set("repeat_alerts_enabled", True)
    settings.set("quiet_hours_enabled", False)
    settings.set("repeat_charging_alert", False)   # charging repeat disabled
    settings.set("repeat_discharging_alert", True)  # discharging repeat enabled
    settings.set("charging_threshold", 80)
    settings.set("low_battery_threshold", 25)

    # Reaching 80% charging -> alert fires, but repeating is NOT armed
    notif_mgr.check_battery_thresholds(80, True)
    assert notif_mgr._repeat_pending is None
    assert notif_mgr._repeat_timer.isActive() is False

    # Discharging at 24% -> alert fires AND repeating is armed
    notif_mgr.check_battery_thresholds(24, False)
    assert notif_mgr._repeat_pending is not None
    assert notif_mgr._repeat_pending["type"] == NotificationType.LOW_BATTERY.value
    assert notif_mgr._repeat_timer.isActive() is True

    # Switching discharging repeat off disarms pending repeat
    settings.set("repeat_discharging_alert", False)
    assert notif_mgr._repeat_pending is None
    assert notif_mgr._repeat_timer.isActive() is False


def test_repeat_alert_interval_in_seconds(temp_dir):
    """Repeat alert interval in seconds (e.g. 30s) configures timer correctly."""
    settings, loc, db, notif_mgr = _build_env(temp_dir)
    settings.set("repeat_alerts_enabled", True)
    settings.set("repeat_alert_interval", 30)  # 30 seconds
    settings.set("quiet_hours_enabled", False)
    settings.set("low_battery_threshold", 25)

    notif_mgr.check_battery_thresholds(20, False)
    assert notif_mgr._repeat_timer.isActive() is True
    assert notif_mgr._repeat_timer.interval() == 30000  # 30,000 ms = 30 s


def test_hysteresis_and_charger_state_clear_cooldown(temp_dir):
    """Hysteresis resets alert state when battery rises above threshold, and charger events clear cooldowns."""
    settings, loc, db, notif_mgr = _build_env(temp_dir)
    settings.set("quiet_hours_enabled", False)
    settings.set("low_battery_threshold", 25)

    received = []
    notif_mgr.notification_triggered.connect(lambda t, title, msg: received.append(t))

    notif_mgr.check_battery_thresholds(25, False)
    assert NotificationType.LOW_BATTERY.value in received
    assert notif_mgr._low_notified is True

    # +1% is still inside the +3% hysteresis band
    notif_mgr.check_battery_thresholds(26, False)
    assert notif_mgr._low_notified is True

    # Crossing threshold + 3% re-arms the alert
    notif_mgr.check_battery_thresholds(29, False)
    assert notif_mgr._low_notified is False

    # Plugging in charger -> resets all flags and clears cooldowns
    notif_mgr.check_battery_thresholds(29, True)
    assert notif_mgr._low_notified is False
    assert NotificationType.LOW_BATTERY.value not in notif_mgr._last_sent_time


def test_settings_view_repeat_unit_and_quiet_controls(temp_dir):
    """SettingsView properly handles unit conversions between seconds and minutes, and controls."""
    from ui.settings_view import SettingsView
    cfg_file = temp_dir / "test_settings.json"
    settings = SettingsManager(config_file=cfg_file)
    settings.set("repeat_alert_interval", 30)  # seconds
    loc = LocalizationManager(current_lang="ar")
    view = SettingsView(loc, settings)

    try:
        # 30 seconds -> unit combo should be 'sec' and spin value 30
        assert view.combo_repeat_unit.currentData() == "sec"
        assert view.spin_repeat_interval.value() == 30

        # Change unit to 'min' -> spin value becomes 1, setting becomes 60s
        view.combo_repeat_unit.setCurrentIndex(0)  # 'min'
        assert view.combo_repeat_unit.currentData() == "min"
        assert settings.get("repeat_alert_interval") == 60

        # Test sub-toggles
        assert view.chk_repeat_charging.isChecked() is True
        assert view.chk_repeat_discharging.isChecked() is True
        view.chk_repeat_charging.setChecked(False)
        assert settings.get("repeat_charging_alert") is False

        # Test quiet hours low battery
        assert view.chk_low_quiet.isChecked() is False
        view.chk_low_quiet.setChecked(True)
        assert settings.get("allow_low_battery_in_quiet_hours") is True
    finally:
        view.deleteLater()


def test_preview_threshold_alert_bypasses_quiet_hours_and_cooldown(temp_dir):
    """preview_threshold_alert must fire immediately even when quiet hours and cooldown are active."""
    settings, loc, db, notif_mgr = _build_env(temp_dir)
    settings.set("quiet_hours_enabled", True)
    settings.set("quiet_hours_start", "00:00")
    settings.set("quiet_hours_end", "23:59")
    settings.set("allow_critical_in_quiet_hours", False)
    settings.set("allow_low_battery_in_quiet_hours", False)
    settings.set("cooldown_period", 3600)

    received = []
    notif_mgr.notification_triggered.connect(lambda t, title, msg: received.append((t, title, msg)))

    # Normal alert would be completely blocked by quiet hours
    res = notif_mgr.send_notification(NotificationType.LOW_BATTERY.value, "title", "msg", percent=30)
    assert res is False
    assert len(received) == 0

    # preview_threshold_alert must bypass quiet hours, cooldown, and fire with full details
    ok = notif_mgr.preview_threshold_alert(NotificationType.LOW_BATTERY.value, 30)
    assert ok is True
    assert len(received) == 1
    t, title, msg = received[0]
    assert t == NotificationType.LOW_BATTERY.value
    assert "30%" in msg

    # Also test critical and charging previews
    ok_crit = notif_mgr.preview_threshold_alert(NotificationType.CRITICAL_BATTERY.value, 5)
    assert ok_crit is True
    assert len(received) == 2
    assert "5%" in received[1][2]

    ok_charge = notif_mgr.preview_threshold_alert(NotificationType.CHARGING_REACHED.value, 85)
    assert ok_charge is True
    assert len(received) == 3
    assert "85%" in received[2][2]


def test_threshold_change_in_quiet_hours_fires_immediately(temp_dir):
    """When user manually updates a threshold in settings, check_battery_thresholds must bypass quiet hours."""
    settings, loc, db, notif_mgr = _build_env(temp_dir)
    settings.set("quiet_hours_enabled", True)
    settings.set("quiet_hours_start", "00:00")
    settings.set("quiet_hours_end", "23:59")
    settings.set("allow_critical_in_quiet_hours", False)
    settings.set("allow_low_battery_in_quiet_hours", False)
    settings.set("low_battery_threshold", 20)

    received = []
    notif_mgr.notification_triggered.connect(lambda t, title, msg: received.append(t))

    # Battery is at 25% discharging: threshold is 20, no alert
    notif_mgr.check_battery_thresholds(25, False)
    assert received == []

    # User adjusts threshold to 25% in settings: must bypass quiet hours and fire immediately!
    settings.set("low_battery_threshold", 25)
    assert NotificationType.LOW_BATTERY.value in received


def test_settings_view_threshold_spinbox_ranges_and_preview_buttons(temp_dir):
    """Threshold rows use preset dropdowns, keep preview buttons, and trigger previews."""
    from ui.settings_view import SettingsView
    from utils.constants import (
        CHARGING_OPTIONS, CRITICAL_OPTIONS, FULL_CHARGE_OPTIONS,
        LOW_BATTERY_OPTIONS, VERY_LOW_OPTIONS,
    )
    cfg_file = temp_dir / "test_settings_ranges.json"
    settings = SettingsManager(config_file=cfg_file)
    loc = LocalizationManager(current_lang="ar")
    db = DatabaseManager(db_path=temp_dir / "test.db")
    notif_mgr = NotificationManager(settings, loc, db)

    view = SettingsView(loc, settings, notif_mgr=notif_mgr)
    try:
        assert tuple(view.spin_low.preset_values()) == LOW_BATTERY_OPTIONS
        assert tuple(view.spin_very_low.preset_values()) == VERY_LOW_OPTIONS
        assert tuple(view.spin_crit.preset_values()) == CRITICAL_OPTIONS
        assert tuple(view.spin_charge_thresh.preset_values()) == CHARGING_OPTIONS
        assert tuple(view.spin_full_thresh.preset_values()) == FULL_CHARGE_OPTIONS

        # Check preview buttons exist on rows
        assert hasattr(view, "btn_preview_low")
        assert hasattr(view, "btn_preview_very_low")
        assert hasattr(view, "btn_preview_crit")
        assert hasattr(view, "btn_preview_charge")
        assert hasattr(view, "btn_preview_full")

        received = []
        notif_mgr.notification_triggered.connect(lambda t, title, msg: received.append((t, title, msg)))

        # Click preview button for low battery
        view.btn_preview_low.click()
        assert len(received) == 1
        assert received[0][0] == NotificationType.LOW_BATTERY.value

        # Click preview button for custom charge
        view.btn_preview_charge.click()
        assert len(received) == 2
        assert received[1][0] == NotificationType.CHARGING_REACHED.value

        # Test valueChanged debounced auto-preview
        view.spin_low.setValue(35)
        # Force timeout of debounce timer
        view._preview_timer.timeout.emit()
        assert len(received) == 3
        assert received[2][0] == NotificationType.LOW_BATTERY.value
        assert "35%" in received[2][2]
    finally:
        view.deleteLater()
        db.shutdown()


def test_segmented_control(qt_app):
    """Test SegmentedControl functionality and signals."""
    from ui.widgets.segmented_control import SegmentedControl
    items = [("opt1", "Option 1"), ("opt2", "Option 2"), ("opt3", "Option 3")]
    ctrl = SegmentedControl(items)
    try:
        assert ctrl.current_key() == "opt1"

        received = []
        ctrl.selection_changed.connect(lambda k: received.append(k))

        ctrl.set_current_key("opt2", emit_signal=True)
        assert ctrl.current_key() == "opt2"
        assert received == ["opt2"]

        ctrl.set_item_text("opt2", "New Option 2")
        assert ctrl._buttons["opt2"].text() == "New Option 2"
    finally:
        ctrl.deleteLater()


def test_center_alert_overlay(qt_app):
    """Test CenterAlertOverlay display, severity styling, pause on hover, and dismiss."""
    from ui.widgets.center_alert_overlay import CenterAlertOverlay
    overlay = CenterAlertOverlay()
    try:
        overlay.show_alert("Alert Title", "Battery is low", severity="warning", duration_ms=3000)
        assert overlay.windowFlags() & Qt.WindowType.FramelessWindowHint
        assert overlay.windowFlags() & Qt.WindowType.WindowStaysOnTopHint
        assert overlay.title_label.text() == "Alert Title"
        assert overlay.message_label.text() == "Battery is low"
        assert overlay.card.property("severity") == "warning"
        assert overlay.progress_bar.isVisible() is True
        assert overlay._tick_timer.isActive() is True

        # Enter event pauses countdown
        overlay.enterEvent(None)
        assert overlay._is_paused is True

        # Leave event resumes countdown
        overlay.leaveEvent(None)
        assert overlay._is_paused is False

        # Hide alert
        overlay.hide_alert()
        assert overlay._tick_timer.isActive() is False
    finally:
        overlay.deleteLater()


def test_settings_view_repeat_and_popup_cards(temp_dir, qt_app):
    """Test SettingsView repeat card and popup delivery card interactions."""
    from ui.settings_view import SettingsView
    cfg_file = temp_dir / "test_settings_custom.json"
    settings = SettingsManager(config_file=cfg_file)
    loc = LocalizationManager(current_lang="ar")
    view = SettingsView(loc, settings)

    try:
        # Default state
        assert view.seg_repeat_mode.current_key() == "once"
        assert view.sub_card_repeat.isHidden() is True

        # Switch to periodic repeat
        view.seg_repeat_mode.set_current_key("repeat", emit_signal=True)
        assert settings.get("repeat_alerts_enabled") is True
        assert view.sub_card_repeat.isHidden() is False

        # Select interval
        idx_15s = view.combo_repeat_interval.findData(15)
        assert idx_15s >= 0
        view.combo_repeat_interval.setCurrentIndex(idx_15s)
        assert settings.get("repeat_alert_interval") == 15

        # Select max count
        idx_5 = view.combo_repeat_max.findData(5)
        assert idx_5 >= 0
        view.combo_repeat_max.setCurrentIndex(idx_5)
        assert settings.get("repeat_alert_max_count") == 5

        # Popup delivery card
        assert view.seg_delivery_mode.current_key() == "both"
        view.seg_delivery_mode.set_current_key("custom_window", emit_signal=True)
        assert settings.get("notification_delivery_mode") == "custom_window"

        # Alert display mode combo
        idx_center = view.combo_alert_mode.findData("center_overlay")
        assert idx_center >= 0
        view.combo_alert_mode.setCurrentIndex(idx_center)
        assert settings.get("alert_display_mode") == "center_overlay"

        # Popup duration
        view.spin_popup_duration.setValue(8)
        assert settings.get("popup_duration") == 8
    finally:
        view.deleteLater()


def test_main_window_alert_routing(temp_dir, qt_app):
    """Test MainWindow routing to side popup and center alert overlay."""
    window, loc, monitor = _build_main_window(temp_dir, "ar")
    try:
        window.settings.set("show_in_app_alerts", True)
        window.settings.set("notification_delivery_mode", "custom_window")
        window.settings.set("popup_notifications_enabled", True)

        # 1. side_popup mode
        window.settings.set("alert_display_mode", "side_popup")
        window.on_notification_triggered(NotificationType.LOW_BATTERY.value, "Title 1", "Msg 1")
        assert window.notification_popup.isVisible() is True
        assert window.center_alert.isVisible() is False
        window.notification_popup.hide()

        # 2. center_overlay mode
        window.settings.set("alert_display_mode", "center_overlay")
        window.on_notification_triggered(NotificationType.LOW_BATTERY.value, "Title 2", "Msg 2")
        assert window.notification_popup.isVisible() is False
        assert window.center_alert.isVisible() is True
        window.center_alert.hide()

        # 3. both mode
        window.settings.set("alert_display_mode", "both")
        window.on_notification_triggered(NotificationType.LOW_BATTERY.value, "Title 3", "Msg 3")
        assert window.notification_popup.isVisible() is True
        assert window.center_alert.isVisible() is True
        window.notification_popup.hide()
        window.center_alert.hide()

        # 4. popup disabled
        window.settings.set("popup_notifications_enabled", False)
        window.on_notification_triggered(NotificationType.LOW_BATTERY.value, "Title 4", "Msg 4")
        assert window.notification_popup.isVisible() is False
        assert window.center_alert.isVisible() is False

        # 5. preview_alert_style helper
        window.settings.set("alert_display_mode", "center_overlay")
        window.preview_alert_style()
        assert window.center_alert.isVisible() is True
        window.center_alert.hide()
    finally:
        monitor.stop()
        window.db.shutdown()
        window.hide()
        window.deleteLater()


def test_harmonized_notification_routing_and_no_duplicate_tray(temp_dir, monkeypatch):
    """Ensure switching alert modes hides the opposite window, and custom_window does not trigger tray duplicate."""
    window, loc, monitor = _build_main_window(temp_dir, "ar")
    try:
        balloons = []
        monkeypatch.setattr(
            window.tray_manager, "show_message",
            lambda title, message, is_critical=False: balloons.append((title, is_critical)))

        # When hidden in tray with custom_window mode: tray balloon should NOT appear
        window.hide()
        assert window.isHidden() is True
        window.settings.set("notification_delivery_mode", "custom_window")
        window.settings.set("popup_notifications_enabled", True)
        window.settings.set("alert_display_mode", "center_overlay")
        window.settings.set("always_show_tray_notifications", False)

        window.on_notification_triggered(NotificationType.LOW_BATTERY.value, "Harmonized", "Overlay test")
        assert balloons == []  # No tray balloon spam!
        assert window.center_alert.isVisible() is True
        assert window.notification_popup.isVisible() is False

        # Switch to side_popup: center_alert must hide, popup must show
        window.settings.set("alert_display_mode", "side_popup")
        window.on_notification_triggered(NotificationType.LOW_BATTERY.value, "Harmonized 2", "Side test")
        assert window.center_alert.isVisible() is False
        assert window.notification_popup.isVisible() is True
        window.notification_popup.hide()

        # When delivery_mode is windows_native with winotify available: no duplicate tray balloon
        monkeypatch.setattr("ui.main_window.WINOTIFY_AVAILABLE", True)
        window.settings.set("notification_delivery_mode", "windows_native")
        window.on_notification_triggered(NotificationType.LOW_BATTERY.value, "Native", "Msg")
        assert balloons == []

        # If always_show_tray_notifications is enabled: tray balloon is shown
        window.settings.set("always_show_tray_notifications", True)
        window.on_notification_triggered(NotificationType.LOW_BATTERY.value, "Tray", "Msg")
        assert len(balloons) == 1
    finally:
        monitor.stop()
        window.db.shutdown()
        window.hide()
        window.deleteLater()


def test_settings_popup_card_sync(temp_dir, qt_app):
    """Test that delivery mode and popup options synchronize and do not conflict."""
    from ui.settings_view import SettingsView
    cfg_file = temp_dir / "test_settings_sync.json"
    settings = SettingsManager(config_file=cfg_file)
    loc = LocalizationManager(current_lang="ar")
    view = SettingsView(loc, settings)

    try:
        # Initial delivery is both -> sub_card_popup is not hidden
        assert view.sub_card_popup.isHidden() is False
        assert view.chk_popup_enabled.isEnabled() is True
        assert view.combo_alert_mode.isEnabled() is True

        # Switch to windows_native -> sub_card_popup is hidden and custom controls disabled
        view.seg_delivery_mode.set_current_key("windows_native", emit_signal=True)
        assert settings.get("notification_delivery_mode") == "windows_native"
        assert view.sub_card_popup.isHidden() is True

        # Switch back to custom_window -> sub_card_popup is visible again
        view.seg_delivery_mode.set_current_key("custom_window", emit_signal=True)
        assert settings.get("notification_delivery_mode") == "custom_window"
        assert view.sub_card_popup.isHidden() is False

        # Toggling popup off disables sub-controls
        view.chk_popup_enabled.setChecked(False)
        assert view.combo_alert_mode.isEnabled() is False
        assert view.spin_popup_duration.isEnabled() is False
        assert view.btn_preview_alert_style.isEnabled() is False
    finally:
        view.deleteLater()


def test_winsound_is_optional_and_playback_is_safe(monkeypatch):
    """Sound helpers must not raise when winsound is missing (Linux/macOS)."""
    import core.notification_manager as nm

    assert hasattr(nm, "WINSOUND_AVAILABLE")
    monkeypatch.setattr(nm, "WINSOUND_AVAILABLE", False)
    monkeypatch.setattr(nm, "winsound", None)
    assert _REAL_PLAY_SOUND("/missing.wav", False) is False
    _REAL_PLAY_BEEP(True)


def test_dashboard_health_is_unavailable_when_wmi_missing(temp_dir):
    """Missing WMI capacity data must never be shown as 100% health."""
    from core.battery_monitor import BatterySnapshot

    window, loc, monitor = _build_main_window(temp_dir, "en")
    try:
        snap = BatterySnapshot(
            has_battery=True, percent=80, power_plugged=True, secs_left=None,
            status=BatteryStatusEnum.CHARGING, device_name="PC",
            health_percent=None)
        window.view_dashboard.update_snapshot(snap)
        text = window.view_dashboard.card_health.value_label.text()
        assert "100%" not in text
        assert text == loc.tr("unavailable")
    finally:
        monitor.stop()
        window.hide()
        window.deleteLater()
        QApplication.setLayoutDirection(Qt.LayoutDirection.LeftToRight)


def test_floating_alerts_are_independent_windows(temp_dir):
    """Popups must not be parented to MainWindow or they vanish with hide-to-tray."""
    window, loc, monitor = _build_main_window(temp_dir, "en")
    try:
        assert window.notification_popup.parent() is None
        assert window.center_alert.parent() is None
    finally:
        monitor.stop()
        window.hide()
        window.deleteLater()
        QApplication.setLayoutDirection(Qt.LayoutDirection.LeftToRight)


def test_floating_alert_windows_stay_hidden_until_an_alert(temp_dir, qt_app):
    """Creating MainWindow must not flash a popup or overlay before any alert."""
    window, loc, monitor = _build_main_window(temp_dir, "en")
    try:
        QApplication.processEvents()
        assert window.notification_popup.isVisible() is False
        assert window.center_alert.isVisible() is False
        assert window.notification_popup.testAttribute(
            Qt.WidgetAttribute.WA_DontShowOnScreen) is True
        assert window.center_alert.testAttribute(
            Qt.WidgetAttribute.WA_DontShowOnScreen) is True
        # A native HWND created at init is what flashes a blank popup on Windows
        # for one frame, then hide() makes it vanish before the app is ready.
        assert window.notification_popup.windowHandle() is None
        assert window.center_alert.windowHandle() is None

        window.notif_mgr.send_notification(
            NotificationType.LOW_BATTERY.value, "t", "m", force=True)
        assert window.notification_popup.testAttribute(
            Qt.WidgetAttribute.WA_DontShowOnScreen) is False
        assert window.notification_popup.isVisible() is True
    finally:
        monitor.stop()
        window.db.shutdown()
        window.hide()
        window.deleteLater()
        QApplication.setLayoutDirection(Qt.LayoutDirection.LeftToRight)


def test_alert_widgets_do_not_realize_native_windows_on_init(qt_app):
    """Alert widgets must be born frameless and unrealized (no startup title-bar flash)."""
    from ui.widgets.center_alert_overlay import CenterAlertOverlay
    from ui.widgets.notification_popup import NotificationPopup

    popup = NotificationPopup()
    overlay = CenterAlertOverlay()
    try:
        QApplication.processEvents()
        assert popup.isVisible() is False
        assert overlay.isVisible() is False
        assert popup.windowHandle() is None
        assert overlay.windowHandle() is None
        assert popup.testAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen) is True
        assert overlay.testAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen) is True
        # Flags must be set in QWidget.__init__, not via a later setWindowFlags().
        # A later setWindowFlags() recreates the HWND: first a titled Window at
        # top-left ("Battery Guardian"), then the frameless overlay — the flash.
        for widget in (popup, overlay):
            flags = widget.windowFlags()
            assert flags & Qt.WindowType.FramelessWindowHint
            assert flags & Qt.WindowType.Tool
            assert flags & Qt.WindowType.WindowStaysOnTopHint
            assert not (flags & Qt.WindowType.WindowTitleHint)

        popup_flags = int(popup.windowFlags())
        overlay_flags = int(overlay.windowFlags())
        popup.show_notification("t", "m", duration_ms=0)
        overlay.show_alert("t", "m", duration_ms=0)
        assert int(popup.windowFlags()) == popup_flags
        assert int(overlay.windowFlags()) == overlay_flags
        assert popup.isVisible() is True
        assert overlay.isVisible() is True
    finally:
        popup.hide_popup()
        overlay.hide_alert()
        popup.deleteLater()
        overlay.deleteLater()


def test_in_app_banner_does_not_gate_floating_popups(temp_dir):
    """show_in_app_alerts only controls the banner, not side/center popups."""
    window, loc, monitor = _build_main_window(temp_dir, "en")
    try:
        window.settings.set("show_in_app_alerts", False)
        window.settings.set("popup_notifications_enabled", True)
        window.settings.set("notification_delivery_mode", "custom_window")
        window.settings.set("alert_display_mode", "side_popup")
        window.notif_mgr.send_notification(
            NotificationType.LOW_BATTERY.value, "t", "m", force=True)
        assert window.alert_banner.isVisible() is False
        assert window.notification_popup.isVisible() is True
    finally:
        monitor.stop()
        window.db.shutdown()
        window.hide()
        window.deleteLater()
        QApplication.setLayoutDirection(Qt.LayoutDirection.LeftToRight)


def test_logging_settings_change_logger_level():
    """debug_mode / logging_enabled must actually change the logger."""
    import logging
    from core.logger import apply_logging_settings, get_logger

    logger = get_logger()
    apply_logging_settings(debug=True, enabled=True)
    assert logger.level == logging.DEBUG
    apply_logging_settings(debug=False, enabled=True)
    assert logger.level == logging.INFO
    apply_logging_settings(debug=False, enabled=False)
    assert logger.level > logging.CRITICAL
    apply_logging_settings(debug=False, enabled=True)


def test_spec_file_has_no_hardcoded_user_path():
    """The PyInstaller spec must be portable (no machine-specific absolute paths)."""
    text = Path("BatteryGuardian.spec").read_text(encoding="utf-8")
    assert "C:/Users/" not in text
    assert "Android Studio" not in text


def test_preview_alert_does_not_consume_cooldown(temp_dir):
    """Preview/test alerts must not delay the next real threshold alert."""
    settings, loc, db, notif_mgr = _build_env(temp_dir)
    settings.set("cooldown_period", 3600)
    settings.set("quiet_hours_enabled", False)

    received = []
    notif_mgr.notification_triggered.connect(lambda t, title, msg: received.append(t))

    assert notif_mgr.preview_threshold_alert(NotificationType.LOW_BATTERY.value, 20) is True
    received.clear()

    notif_mgr.check_battery_thresholds(18, False)
    assert NotificationType.LOW_BATTERY.value in received


def test_nearest_threshold_preset_picks_closest_option():
    """Saved percents that are no longer in the dropdown snap to the closest preset."""
    from utils.helpers import nearest_preset
    from utils.constants import CHARGING_OPTIONS, LOW_BATTERY_OPTIONS

    assert nearest_preset(35, LOW_BATTERY_OPTIONS, 20) == 35
    assert nearest_preset(22, LOW_BATTERY_OPTIONS, 20) == 20
    assert nearest_preset("30", LOW_BATTERY_OPTIONS, 20) == 30
    assert nearest_preset("abc", LOW_BATTERY_OPTIONS, 20) == 20
    assert nearest_preset(82, CHARGING_OPTIONS, 80) == 80
    assert nearest_preset(88, CHARGING_OPTIONS, 80) == 90


def test_to_int_rejects_bool_and_malformed_values():
    """Hand-edited settings must never crash numeric conversions."""
    from utils.helpers import to_int

    assert to_int(None, 10) == 10
    assert to_int("", 10) == 10
    assert to_int("abc", 10) == 10
    assert to_int("15", 10) == 15
    assert to_int("15.9", 10) == 15
    assert to_int(True, 10) == 10
    assert to_int(False, 10) == 10
    assert to_int(7, 10) == 7


def test_cooldown_period_malformed_value_does_not_crash(temp_dir):
    """A non-numeric cooldown in settings.json must not raise during can_send."""
    settings, loc, db, notif_mgr = _build_env(temp_dir)
    settings.set("cooldown_period", "abc")
    assert notif_mgr.can_send("general") is True


def test_diagnostics_health_unavailable_and_retranslate(temp_dir):
    """Unknown health must not be labelled as good, and language switch refreshes values."""
    from core.battery_monitor import BatterySnapshot

    window, loc, monitor = _build_main_window(temp_dir, "en")
    try:
        snap = BatterySnapshot(
            has_battery=True, percent=80, power_plugged=True, secs_left=None,
            status=BatteryStatusEnum.CHARGING, device_name="PC",
            health_percent=None)
        window.view_diagnostics.update_snapshot(snap)
        assert window.view_diagnostics.item_health["value"].text() == loc.tr("unavailable")
        loc.set_language("ar")
        QApplication.processEvents()
        assert window.view_diagnostics.item_health["value"].text() == loc.tr("unavailable")
        assert window.view_diagnostics.title_label.text() == loc.tr("diag_title")
    finally:
        monitor.stop()
        window.hide()
        window.deleteLater()
        QApplication.setLayoutDirection(Qt.LayoutDirection.LeftToRight)


def test_threshold_spinboxes_keep_ordered_values(temp_dir, qt_app):
    """Low / very-low / critical and charge / full stay in a valid order."""
    from ui.settings_view import SettingsView

    cfg_file = temp_dir / "test_settings_order.json"
    settings = SettingsManager(config_file=cfg_file)
    loc = LocalizationManager(current_lang="en")
    view = SettingsView(loc, settings)
    try:
        view.spin_low.setValue(20)
        view.spin_very_low.setValue(25)
        assert view.spin_very_low.value() < view.spin_low.value()
        assert settings.get("very_low_threshold") < settings.get("low_battery_threshold")

        view.spin_crit.setValue(view.spin_very_low.value() + 5)
        assert view.spin_crit.value() < view.spin_very_low.value()

        view.spin_full_thresh.setValue(90)
        view.spin_charge_thresh.setValue(95)
        assert view.spin_charge_thresh.value() <= view.spin_full_thresh.value()
        assert settings.get("charging_threshold") <= settings.get("full_charge_threshold")
    finally:
        view.deleteLater()


def test_threshold_dropdowns_snap_unknown_values_and_save_presets(temp_dir, qt_app):
    """Threshold dropdowns expose fixed percents and snap unknown values to a preset."""
    from ui.settings_view import SettingsView
    from utils.constants import CHARGING_OPTIONS, LOW_BATTERY_OPTIONS

    cfg_file = temp_dir / "test_settings_dropdowns.json"
    settings = SettingsManager(config_file=cfg_file)
    loc = LocalizationManager(current_lang="ar")
    view = SettingsView(loc, settings)
    try:
        assert view.spin_low.value() == 20
        assert view.spin_charge_thresh.value() == 80
        assert 35 in view.spin_low.preset_values()
        assert 90 in view.spin_charge_thresh.preset_values()

        view.spin_low.setValue(30)
        assert settings.get("low_battery_threshold") == 30
        view.spin_charge_thresh.setValue(85)
        assert settings.get("charging_threshold") == 85

        view.spin_low.setValue(22)
        assert view.spin_low.value() in LOW_BATTERY_OPTIONS
        view.spin_charge_thresh.setValue(82)
        assert view.spin_charge_thresh.value() in CHARGING_OPTIONS
    finally:
        view.deleteLater()


def test_quiet_hours_time_widgets_follow_toggle(temp_dir, qt_app):
    """Quiet-hours time edits stay disabled until the feature is turned on."""
    from ui.settings_view import SettingsView

    cfg_file = temp_dir / "test_settings_quiet.json"
    settings = SettingsManager(config_file=cfg_file)
    loc = LocalizationManager(current_lang="en")
    view = SettingsView(loc, settings)
    try:
        assert settings.get("quiet_hours_enabled") is False
        assert view.time_quiet_start.isEnabled() is False
        assert view.time_quiet_end.isEnabled() is False
        view.chk_quiet.setChecked(True)
        assert view.time_quiet_start.isEnabled() is True
        assert view.time_quiet_end.isEnabled() is True
    finally:
        view.deleteLater()


def test_settings_reset_syncs_popup_card(temp_dir, qt_app):
    """Reset-to-defaults must restore popup-card visibility from delivery mode."""
    from ui.settings_view import SettingsView

    cfg_file = temp_dir / "test_settings_reset_sync.json"
    settings = SettingsManager(config_file=cfg_file)
    loc = LocalizationManager(current_lang="en")
    settings.set("notification_delivery_mode", "windows_native")
    view = SettingsView(loc, settings)
    try:
        assert view.sub_card_popup.isHidden() is True
        settings.reset_to_defaults()
        view.sync_from_settings()
        assert view.sub_card_popup.isHidden() is False
        assert view.combo_alert_mode.isEnabled() is True
    finally:
        view.deleteLater()


def test_settings_view_survives_malformed_numeric_thresholds(temp_dir, qt_app):
    """Hand-edited string thresholds must not crash SettingsView construction."""
    from ui.settings_view import SettingsView

    cfg_file = temp_dir / "test_settings_malformed.json"
    settings = SettingsManager(config_file=cfg_file)
    loc = LocalizationManager(current_lang="en")
    settings.set("low_battery_threshold", "20")
    settings.set("very_low_threshold", "10")
    settings.set("critical_threshold", "5")
    settings.set("charging_threshold", "80")
    settings.set("full_charge_threshold", "100")
    view = SettingsView(loc, settings)
    try:
        assert view.spin_low.value() == 20
        assert view.spin_very_low.value() == 10
        assert view.spin_crit.value() == 5
        assert view.spin_charge_thresh.value() == 80
        assert view.spin_full_thresh.value() == 100
    finally:
        view.deleteLater()


def test_tray_balloon_duration_survives_malformed_setting(temp_dir, qt_app):
    """A non-numeric notification_duration must not crash the tray balloon."""
    window, loc, monitor = _build_main_window(temp_dir, "en")
    try:
        window.settings.set("notification_duration", "abc")
        window.tray_manager.show_message("Title", "Message", is_critical=False)
    finally:
        monitor.stop()
        window.hide()
        window.deleteLater()
        QApplication.setLayoutDirection(Qt.LayoutDirection.LeftToRight)


def test_delivery_mode_channels_are_exclusive(temp_dir, monkeypatch):
    """Custom-window and Windows-native delivery must never mix on a threshold alert."""
    window, loc, monitor = _build_main_window(temp_dir, "ar")
    try:
        toasts = []
        balloons = []

        def capture_toast(manager_self, toast, *args):
            toasts.append(toast)

        monkeypatch.setattr(NotificationManager, "_toast_worker", capture_toast)
        monkeypatch.setattr("core.notification_manager.WINOTIFY_AVAILABLE", True)
        monkeypatch.setattr("ui.main_window.WINOTIFY_AVAILABLE", True)
        monkeypatch.setattr(
            window.tray_manager, "show_message",
            lambda title, message, is_critical=False: balloons.append(title))

        window.settings.set("popup_notifications_enabled", True)
        window.settings.set("alert_display_mode", "side_popup")
        window.settings.set("always_show_tray_notifications", True)
        window.settings.set("show_in_app_alerts", False)

        window.settings.set("notification_delivery_mode", "custom_window")
        window.notif_mgr.send_notification(
            NotificationType.LOW_BATTERY.value, "Custom", "Only popup", force=True)
        assert window.notification_popup.isVisible() is True
        assert window.center_alert.isVisible() is False
        assert toasts == []
        assert balloons == []

        window.notification_popup.hide()
        window.center_alert.hide()

        window.settings.set("notification_delivery_mode", "windows_native")
        window.notif_mgr.send_notification(
            NotificationType.CHARGING_REACHED.value, "Native", "Only toast", force=True)
        assert window.notification_popup.isVisible() is False
        assert window.center_alert.isVisible() is False
        assert len(toasts) == 1
    finally:
        monitor.stop()
        window.db.shutdown()
        window.hide()
        window.deleteLater()
        QApplication.setLayoutDirection(Qt.LayoutDirection.LeftToRight)


class _TopLevelShowFilter:
    """Record Show/WinIdChange events for widgets that are currently top-level windows."""

    def __init__(self):
        from PyQt6.QtCore import QEvent, QObject
        self.QEvent = QEvent
        self.shown = []

        class _Filter(QObject):
            def eventFilter(inner_self, obj, event):
                if event.type() in (QEvent.Type.Show, QEvent.Type.WinIdChange):
                    is_window = bool(getattr(obj, "isWindow", lambda: False)())
                    name = obj.objectName() if hasattr(obj, "objectName") else ""
                    if is_window:
                        self.shown.append((event.type(), name, obj))
                return False

        self._filter = _Filter()

    def install(self, app):
        app.installEventFilter(self._filter)

    def remove(self, app):
        app.removeEventFilter(self._filter)


def test_sub_card_repeat_not_top_level_window_on_startup(temp_dir, qt_app):
    """repeatSubCard must be parented before setVisible so it never flashes as a window."""
    from ui.settings_view import SettingsView
    cfg_file = temp_dir / "test_repeat_toplevel.json"
    settings = SettingsManager(config_file=cfg_file)
    settings.set("repeat_alerts_enabled", True)
    loc = LocalizationManager(current_lang="en")

    probe = _TopLevelShowFilter()
    probe.install(qt_app)
    try:
        view = SettingsView(loc, settings)
        QApplication.processEvents()
        assert view.sub_card_repeat.isWindow() is False
        assert view.sub_card_repeat.parent() is not None
        assert view.sub_card_popup.isWindow() is False
        assert view.sub_card_popup.parent() is not None
        leaked = [name for _etype, name, _obj in probe.shown
                  if name in ("repeatSubCard", "popupSubCard")]
        assert leaked == []
    finally:
        probe.remove(qt_app)
        view.deleteLater()


def test_center_alert_overlay_setup_order(qt_app):
    """Overlay flags, transparency, and size must be set before the widget is shown."""
    from ui.widgets.center_alert_overlay import CenterAlertOverlay
    overlay = CenterAlertOverlay()
    try:
        flags = overlay.windowFlags()
        assert flags & Qt.WindowType.FramelessWindowHint
        assert flags & Qt.WindowType.WindowStaysOnTopHint
        assert flags & Qt.WindowType.Tool
        assert overlay.testAttribute(Qt.WidgetAttribute.WA_TranslucentBackground) is True
        assert overlay.isVisible() is False
        assert overlay.windowHandle() is None

        overlay.show_alert("Centered", "Body", duration_ms=0)
        QApplication.processEvents()
        assert overlay.isVisible() is True
        assert overlay.windowFlags() & Qt.WindowType.FramelessWindowHint
        assert not (overlay.windowFlags() & Qt.WindowType.WindowTitleHint)
        geo = overlay.geometry()
        screen = QApplication.primaryScreen()
        if screen is not None:
            available = screen.availableGeometry()
            center_x = available.center().x()
            assert abs((geo.x() + geo.width() // 2) - center_x) <= available.width() // 4
    finally:
        overlay.hide_alert()
        overlay.deleteLater()


def test_scrollbar_and_theme_rules():
    """Theme stylesheet styles vertical/horizontal scrollbars, checkmarks, and accent combos safely."""
    from ui.theme import get_stylesheet
    from utils.constants import ICONS_DIR

    assert (ICONS_DIR / "check-white.svg").is_file()
    assert (ICONS_DIR / "chevron-down-white.svg").is_file()

    for theme in ("dark", "light"):
        for is_rtl in (True, False):
            sheet = get_stylesheet(theme, "#3B82F6", is_rtl)
            assert "QScrollBar:vertical" in sheet
            assert "QScrollBar:horizontal" in sheet
            assert "QScrollBar::handle:vertical:pressed" in sheet
            assert "QScrollBar::handle:horizontal:pressed" in sheet
            assert "QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical" in sheet
            assert "QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal" in sheet
            assert "QAbstractScrollArea::corner" in sheet
            assert "check-white.svg" in sheet
            assert "chevron-down-white.svg" in sheet
            assert "QComboBox#accentComboBox:disabled" in sheet
            assert "QCheckBox:disabled" in sheet
            assert "QCheckBox::indicator:checked:disabled" in sheet

    # Malformed accent colors must fall back safely without raising
    bad_sheet = get_stylesheet("dark", "not-a-color", False)
    assert "#2563EB" in bad_sheet


def test_enabling_quiet_hours_does_not_fire_spurious_alert(temp_dir):
    """Turning Quiet Hours ON must never bypass quiet hours or fire an alert."""
    settings, loc, db, notif_mgr = _build_env(temp_dir)
    settings.set("cooldown_period", 0)
    settings.set("quiet_hours_enabled", False)
    settings.set("quiet_hours_start", "00:00")
    settings.set("quiet_hours_end", "23:59")
    settings.set("allow_low_battery_in_quiet_hours", False)
    settings.set("low_battery_threshold", 25)

    received = []
    notif_mgr.notification_triggered.connect(lambda t, title, msg: received.append(t))

    # First low-battery reading triggers normally while quiet hours are off
    notif_mgr.check_battery_thresholds(20, False)
    assert received == [NotificationType.LOW_BATTERY.value]
    received.clear()

    # Enabling quiet hours must NOT re-trigger or bypass quiet hours
    settings.set("quiet_hours_enabled", True)
    assert received == []

    # While quiet hours are active, a fresh threshold crossing is suppressed
    notif_mgr._low_notified = False
    notif_mgr.check_battery_thresholds(20, False)
    assert received == []

    # Disabling quiet hours relaxes restriction -> suppressed alert fires immediately
    settings.set("quiet_hours_enabled", False)
    assert received == [NotificationType.LOW_BATTERY.value]


def test_battery_monitor_stop_ignores_stale_worker_result(qt_app):
    """A sample finishing after stop() must not emit updates or restart retry timers."""
    monitor = BatteryMonitor(interval_seconds=600)
    snapshots = []
    monitor.data_updated.connect(snapshots.append)

    stale_gen = monitor._generation
    monitor.stop()
    assert monitor._generation > stale_gen

    from core.battery_monitor import BatterySnapshot
    stale_snap = BatterySnapshot(
        has_battery=True, percent=50, power_plugged=False, secs_left=None,
        status=BatteryStatusEnum.DISCHARGING, device_name="TestPC",
    )
    monitor._on_sample_finished(stale_snap, stale_gen)
    assert snapshots == []
    assert monitor._retry_timer.isActive() is False


def test_settings_manager_ignores_non_dict_json(temp_dir):
    """A valid JSON array/null in settings.json must fall back to defaults cleanly."""
    cfg = temp_dir / "bad_settings.json"
    cfg.write_text("[1, 2, 3]", encoding="utf-8")
    settings = SettingsManager(config_file=cfg)
    assert settings.get("monitoring_interval") == 10


def test_chart_widget_handles_none_percent(qt_app):
    """BatteryChartWidget must paint safely even if a point has percent=None."""
    from ui.widgets.chart_widget import BatteryChartWidget
    chart = BatteryChartWidget()
    try:
        chart.resize(400, 240)
        chart.set_data([
            {"timestamp": "2026-01-01 10:00:00", "percent": None, "status": "unknown"},
            {"timestamp": "2026-01-01 10:01:00", "percent": 75, "status": "charging"},
        ])
        chart.repaint()
    finally:
        chart.deleteLater()


def test_spec_file_has_no_hardcoded_drive_paths():
    """The PyInstaller spec must use relative paths instead of machine-specific drive letters."""
    text = Path("BatteryGuardian.spec").read_text(encoding="utf-8")
    assert "E:/" not in text
    assert "D:/" not in text


def test_about_version_comparison_helpers():
    """Release tags compare numerically, so v1.10.0 is newer than v1.9.9."""
    from ui.about_view import is_newer_version, parse_version

    assert parse_version("v1.2.3") == (1, 2, 3)
    assert parse_version("2.0") == (2, 0)
    assert parse_version("1.0.0-beta.2") == (1, 0, 0)
    assert parse_version("not-a-version") == ()

    assert is_newer_version("v1.0.1", "1.0.0") is True
    assert is_newer_version("v1.10.0", "1.9.9") is True
    assert is_newer_version("v1.0.0", "1.0.0") is False
    assert is_newer_version("v1.0.0-beta.2", "1.0.0") is False
    assert is_newer_version("", "1.0.0") is False


def test_about_github_button_opens_project_repository(monkeypatch, qt_app):
    """The GitHub button must open the real repository, not the old placeholder."""
    import ui.about_view as about_module
    from utils.constants import GITHUB_API_URL, GITHUB_URL

    # The old placeholder repository must never come back, and the API
    # endpoint must stay derived from the web URL.
    assert GITHUB_URL.startswith("https://github.com/")
    assert "battery-guardian/battery-guardian" not in GITHUB_URL
    assert GITHUB_API_URL == GITHUB_URL.replace(
        "https://github.com/", "https://api.github.com/repos/"
    )

    opened = []

    class FakeDesktopServices:
        @staticmethod
        def openUrl(url):
            opened.append(url.toString())
            return True

    monkeypatch.setattr(about_module, "QDesktopServices", FakeDesktopServices)

    loc = LocalizationManager(current_lang="en")
    view = about_module.AboutView(loc)
    try:
        view.btn_github.click()
        assert opened == [GITHUB_URL]
    finally:
        view.deleteLater()


def test_about_update_check_flow_without_network(monkeypatch, qt_app):
    """The update checker reports newer tags and treats equal tags as up to date."""
    import ui.about_view as about_module
    from utils.constants import APP_VERSION

    # Derive the compared tags from the running version so a version bump never
    # breaks this test: bump the last component for a strictly newer release tag.
    parts = [int(part) for part in APP_VERSION.split(".")]
    parts[-1] += 1
    newer_tag = "v" + ".".join(str(part) for part in parts)
    current_tag = f"v{APP_VERSION}"

    loc = LocalizationManager(current_lang="en")
    view = about_module.AboutView(loc)
    updates = []
    infos = []

    class FakeMessageBox:
        """No-op stand-in so the test never opens a modal dialog."""

        @staticmethod
        def information(*args, **kwargs):
            infos.append(args)

        @staticmethod
        def warning(*args, **kwargs):
            infos.append(args)

    monkeypatch.setattr(about_module, "QMessageBox", FakeMessageBox)
    monkeypatch.setattr(
        view, "_show_update_available",
        lambda tag, url: updates.append((tag, url)),
    )
    try:
        view._set_checking(True)
        view._finish_check(newer_tag, "https://example.test/releases")
        assert updates == [(newer_tag, "https://example.test/releases")]
        assert view.btn_check_update.isEnabled() is True

        view._finish_check(current_tag, "https://example.test/releases")
        assert len(infos) == 1
        assert updates == [(newer_tag, "https://example.test/releases")]
    finally:
        view.deleteLater()


def test_about_check_updates_starts_a_single_request(monkeypatch, qt_app):
    """Double-clicking the button must not launch parallel GitHub requests."""
    import ui.about_view as about_module
    from utils.constants import GITHUB_API_URL

    loc = LocalizationManager(current_lang="en")
    view = about_module.AboutView(loc)
    requested = []
    try:
        monkeypatch.setattr(
            view, "_start_request",
            lambda url, handler: requested.append(url),
        )
        view._check_updates()
        view._check_updates()
        assert requested == [f"{GITHUB_API_URL}/releases/latest"]
        assert view.btn_check_update.isEnabled() is False
    finally:
        view._set_checking(False)
        view.deleteLater()


def test_about_non_dict_release_payload_is_handled_safely(monkeypatch, qt_app):
    """A non-object JSON payload from GitHub /releases/latest must fail gracefully."""
    import ui.about_view as about_module
    from PyQt6.QtNetwork import QNetworkReply, QNetworkRequest

    loc = LocalizationManager(current_lang="en")
    view = about_module.AboutView(loc)
    warnings = []

    class FakeMessageBox:
        @staticmethod
        def warning(*args, **kwargs):
            warnings.append(args)

    class FakeReply:
        def attribute(self, attr):
            if attr == QNetworkRequest.Attribute.HttpStatusCodeAttribute:
                return 200
            return None

        def error(self):
            return QNetworkReply.NetworkError.NoError

        def readAll(self):
            return b'["unexpected-list"]'

        def deleteLater(self):
            pass

    monkeypatch.setattr(about_module, "QMessageBox", FakeMessageBox)
    try:
        view._set_checking(True)
        view._on_latest_release(FakeReply())
        assert len(warnings) == 1
        assert view._checking is False
    finally:
        view.deleteLater()


def test_battery_monitor_retains_in_flight_task_across_stop(qt_app):
    """stop() must keep the running task reference alive until _on_sample_finished drops it."""
    monitor = BatteryMonitor(interval_seconds=600)
    from core.battery_monitor import _SampleTask
    task = _SampleTask(lambda: None, monitor._signals, generation=0)
    monitor._tasks_by_gen[0] = [task]
    monitor.stop()
    assert 0 in monitor._tasks_by_gen
    monitor._on_sample_finished(None, 0)
    assert 0 not in monitor._tasks_by_gen








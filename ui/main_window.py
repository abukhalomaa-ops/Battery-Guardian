"""
Main Window for Battery Guardian.
Houses Sidebar Navigation, View Stacks, and System Tray integration.
"""
from PyQt6 import sip
from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QHBoxLayout, QVBoxLayout, QPushButton,
    QStackedWidget, QLabel, QFrame, QApplication
)
from PyQt6.QtCore import Qt, QSize, QTimer
from PyQt6.QtGui import QIcon, QCloseEvent

from core.localization_manager import LocalizationManager
from core.logger import apply_logging_settings
from core.settings_manager import SettingsManager
from core.battery_monitor import BatteryMonitor, BatterySnapshot
from core.notification_manager import NotificationManager, WINOTIFY_AVAILABLE
from database.database_manager import DatabaseManager
from ui.dashboard import DashboardView
from ui.history_view import HistoryView
from ui.diagnostics_view import DiagnosticsView
from ui.settings_view import SettingsView
from ui.about_view import AboutView
from ui.tray_manager import SystemTrayManager
from ui.theme import get_stylesheet
from ui.widgets.alert_banner import AlertBanner
from ui.widgets.notification_popup import NotificationPopup
from ui.widgets.center_alert_overlay import CenterAlertOverlay
from utils.constants import CRITICAL_ALERT_TYPES, NotificationType
from utils.helpers import get_windows_system_theme, to_int

class MainWindow(QMainWindow):
    # Alert types that are mirrored inside the window (see on_notification_triggered).
    _BATTERY_ALERT_TYPES = frozenset({
        NotificationType.LOW_BATTERY.value,
        NotificationType.VERY_LOW_BATTERY.value,
        NotificationType.CRITICAL_BATTERY.value,
        NotificationType.CHARGING_REACHED.value,
        NotificationType.FULLY_CHARGED.value,
    })

    def __init__(
        self,
        monitor: BatteryMonitor,
        settings: SettingsManager,
        loc: LocalizationManager,
        notif_mgr: NotificationManager,
        db: DatabaseManager,
        icon: QIcon
    ):
        super().__init__()
        self.monitor = monitor
        self.settings = settings
        self.loc = loc
        self.notif_mgr = notif_mgr
        self.db = db
        self.app_icon = icon

        self.setWindowTitle(self.loc.tr("app_name"))
        self.setWindowIcon(self.app_icon)
        self.resize(920, 640)
        self.setMinimumSize(800, 550)

        # Build UI
        self.init_ui()
        self.apply_theme()

        # Connect Signals
        self.monitor.data_updated.connect(self.on_battery_data_updated)
        self.settings.settings_changed.connect(self.on_setting_changed)
        self.loc.language_changed.connect(self.on_language_changed)
        self.notif_mgr.notification_triggered.connect(self.on_notification_triggered)
        self.notif_mgr.toast_failed.connect(self.on_toast_failed)

        # Tray Manager
        self.tray_manager = SystemTrayManager(self.loc, self.settings, self.app_icon, self)
        self.tray_manager.show_window_requested.connect(self.show_and_activate)
        self.tray_manager.settings_requested.connect(lambda: self.switch_view(3))
        self.tray_manager.exit_requested.connect(self.force_exit)

        # The tray menu was created after the first theme pass, so give it the
        # active stylesheet now as well.
        self.apply_theme()

    def init_ui(self):
        central = QWidget()
        central.setObjectName("centralWidget")
        self.setCentralWidget(central)

        self.root_layout = QHBoxLayout(central)
        self.root_layout.setContentsMargins(0, 0, 0, 0)
        self.root_layout.setSpacing(0)

        # Sidebar
        self.sidebar = QFrame()
        self.sidebar.setObjectName("sidebar")
        self.sidebar.setFixedWidth(220)
        sidebar_layout = QVBoxLayout(self.sidebar)
        sidebar_layout.setContentsMargins(16, 24, 16, 24)
        sidebar_layout.setSpacing(8)

        # App Brand in Sidebar
        brand_layout = QHBoxLayout()
        self.brand_title = QLabel(self.loc.tr("app_name"))
        self.brand_title.setStyleSheet("font-size: 17px; font-weight: 700; color: #3B82F6;")
        brand_layout.addWidget(self.brand_title)
        sidebar_layout.addLayout(brand_layout)
        sidebar_layout.addSpacing(20)

        # Nav Buttons
        self.nav_buttons = []
        self.btn_dashboard = self._add_nav_btn(sidebar_layout, "📊  " + self.loc.tr("dashboard"), 0)
        self.btn_history = self._add_nav_btn(sidebar_layout, "📈  " + self.loc.tr("history"), 1)
        self.btn_diagnostics = self._add_nav_btn(sidebar_layout, "🔍  " + self.loc.tr("diagnostics"), 2)
        self.btn_settings = self._add_nav_btn(sidebar_layout, "⚙️  " + self.loc.tr("settings"), 3)
        self.btn_about = self._add_nav_btn(sidebar_layout, "ℹ️  " + self.loc.tr("about"), 4)

        sidebar_layout.addStretch()

        # Content Stack
        self.stack = QStackedWidget()
        self.view_dashboard = DashboardView(self.loc, self.settings, self)
        self.view_history = HistoryView(self.loc, self.settings, self.db, self)
        self.view_diagnostics = DiagnosticsView(self.loc, self.settings, self)
        self.view_settings = SettingsView(self.loc, self.settings, self, notif_mgr=self.notif_mgr)
        self.view_about = AboutView(self.loc, self)

        # Wire settings test notification button
        self.view_settings.btn_test_notif.clicked.connect(self._test_notification)

        # Register every view inside the stack (order matches nav indices)
        self.stack.addWidget(self.view_dashboard)      # index 0
        self.stack.addWidget(self.view_history)        # index 1
        self.stack.addWidget(self.view_diagnostics)    # index 2
        self.stack.addWidget(self.view_settings)       # index 3
        self.stack.addWidget(self.view_about)          # index 4

        # Assemble the shell: the sidebar is always the leading (first) item.
        # Qt mirrors a horizontal layout by itself when the text direction is
        # RightToLeft, so the sidebar ends up on the RIGHT for Arabic and on the
        # LEFT for English without swapping the widgets manually.
        self.root_layout.addWidget(self.sidebar)

        # Content column: an alert strip sits above the pages so a battery alert
        # is visible even when Windows suppresses (Do Not Disturb) the toast.
        self.content_column = QVBoxLayout()
        self.content_column.setContentsMargins(0, 0, 0, 0)
        self.content_column.setSpacing(0)
        self.alert_banner = AlertBanner(self)
        self.alert_banner.hide()
        self.content_column.addWidget(self.alert_banner)
        self.content_column.addWidget(self.stack, stretch=1)
        self.root_layout.addLayout(self.content_column)

        # Side popup: the same alert announced in the screen corner next to the
        # tray icons, so it is noticed even while the window sits in the tray.
        self.notification_popup = NotificationPopup(None)
        self.notification_popup.activated.connect(self.show_and_activate)

        # Frameless Center Alert Overlay: centered on-screen alert overlay
        self.center_alert = CenterAlertOverlay(None)
        self.center_alert.activated.connect(self.show_and_activate)

        from PyQt6 import sip

        popup = self.notification_popup
        overlay = self.center_alert

        def _cleanup_floaters(*_args, popup=popup, overlay=overlay):
            for widget in (popup, overlay):
                if sip.isdeleted(widget):
                    continue
                try:
                    tick = getattr(widget, "_tick_timer", None)
                    if tick is not None:
                        tick.stop()
                    anim = getattr(widget, "_anim", None)
                    if anim is not None:
                        anim.stop()
                    auto_hide = getattr(widget, "_auto_hide", None)
                    if auto_hide is not None:
                        auto_hide.stop()
                    widget.hide()
                    widget.close()
                    widget.deleteLater()
                except RuntimeError:
                    pass

        self.destroyed.connect(_cleanup_floaters)

        self._apply_layout_direction()
        self.switch_view(0)

    def _add_nav_btn(self, layout, text: str, index: int) -> QPushButton:
        btn = QPushButton(text)
        btn.setCheckable(True)
        btn.clicked.connect(lambda: self.switch_view(index))
        layout.addWidget(btn)
        self.nav_buttons.append(btn)
        return btn

    def switch_view(self, index: int):
        """Show a page and keep the sidebar in sync (cheap on repeated clicks)."""
        changed = self.stack.currentIndex() != index
        if changed:
            self.stack.setCurrentIndex(index)

        # Only the two buttons whose state really changed are re-polished: a full
        # loop over the sidebar was measurable on every click.
        for i, btn in enumerate(self.nav_buttons):
            active = (i == index)
            state_changed = btn.isChecked() != active or btn.property("active") != ("true" if active else "false")
            if not state_changed:
                continue
            btn.setChecked(active)
            btn.setProperty("active", "true" if active else "false")
            btn.style().unpolish(btn)
            btn.style().polish(btn)

        if index == 1:
            # Loads on a worker thread and reuses cached rows when nothing changed.
            self.view_history.refresh_if_stale()

    def apply_theme(self):
        theme_cfg = self.settings.get("theme", "system")
        if theme_cfg == "system":
            theme_mode = get_windows_system_theme()
        else:
            theme_mode = theme_cfg

        accent = self.settings.get("accent_color", "#2563EB")
        is_rtl = self.loc.is_rtl()

        sheet = get_stylesheet(theme=theme_mode, accent_color=accent, is_rtl=is_rtl)
        self.setStyleSheet(sheet)

        # The tray menu lives outside this window's widget tree, so it needs its
        # own copy of the sheet to stay readable in the dark mode.
        tray_manager = getattr(self, "tray_manager", None)
        if tray_manager is not None:
            tray_manager.apply_theme_stylesheet(sheet)

        # The side popup is a top level window as well and must carry the sheet.
        popup = getattr(self, "notification_popup", None)
        if popup is not None:
            popup.set_theme_stylesheet(sheet)

        # Center alert overlay is also a top level window and must carry the sheet.
        center_alert = getattr(self, "center_alert", None)
        if center_alert is not None:
            center_alert.set_theme_stylesheet(sheet)

    def on_battery_data_updated(self, snapshot: BatterySnapshot):
        """Handle background polling update."""
        self.view_dashboard.update_snapshot(snapshot)
        self.view_diagnostics.update_snapshot(snapshot)
        self.tray_manager.update_snapshot(snapshot)

        # Force immediate visual repaint when visible so the UI ring gauge and
        # status update on screen immediately before any notification dispatch.
        if self.isVisible():
            self.view_dashboard.repaint()

        # Periodically log snapshot to database (queued to a background writer,
        # so a slow disk can never stall the interface)
        if snapshot.has_battery and snapshot.percent is not None:
            self.db.log_battery_reading(
                percent=snapshot.percent,
                power_plugged=bool(snapshot.power_plugged),
                status=snapshot.status.value,
                secs_left=snapshot.secs_left
            )
            # The history page must not serve a cached snapshot as "up to date".
            self.view_history.mark_dirty()

        # Trigger notification threshold checks asynchronously on the next event loop tick,
        # ensuring the visual repaint done above is fully displayed on screen first.
        def _deferred_check(s=snapshot):
            if not sip.isdeleted(self):
                self.notif_mgr.check_battery_thresholds(s.percent, s.power_plugged, s.status)

        QTimer.singleShot(0, _deferred_check)

    def on_setting_changed(self, key: str, value):
        if key in ["theme", "accent_color"]:
            if key == "accent_color":
                # The ring gauge and the history chart follow the new accent
                self.view_dashboard.set_accent_color(value)
                self.view_history.set_accent_color(value)
            self.apply_theme()
        elif key == "monitoring_interval":
            self.monitor.set_interval(to_int(value, 10))
        elif key in ("debug_mode", "logging_enabled"):
            apply_logging_settings(
                debug=bool(self.settings.get("debug_mode", False)),
                enabled=bool(self.settings.get("logging_enabled", True)),
            )

    def on_language_changed(self, lang_code: str):
        # Update window title
        self.setWindowTitle(self.loc.tr("app_name"))
        self.brand_title.setText(self.loc.tr("app_name"))

        # Nav labels
        self.btn_dashboard.setText("📊  " + self.loc.tr("dashboard"))
        self.btn_history.setText("📈  " + self.loc.tr("history"))
        self.btn_diagnostics.setText("🔍  " + self.loc.tr("diagnostics"))
        self.btn_settings.setText("⚙️  " + self.loc.tr("settings"))
        self.btn_about.setText("ℹ️  " + self.loc.tr("about"))

        # Views
        self.view_dashboard.retranslate_ui()
        self.view_history.retranslate_ui()
        self.view_diagnostics.retranslate_ui()
        self.view_settings.retranslate_ui()
        self.view_about.retranslate_ui()
        self.tray_manager.retranslate_ui()
        self.alert_banner.retranslate_ui(self.loc.tr("dismiss_alert"))
        self.notification_popup.retranslate_ui(self.loc.tr("dismiss_alert"))
        if hasattr(self, "center_alert"):
            self.center_alert.retranslate_ui(self.loc.tr("dismiss_alert"))

        # Flip the whole shell (sidebar side) to match the new language
        self._apply_layout_direction()
        self.apply_theme()

    def _apply_layout_direction(self):
        """Place the sidebar on the right for Arabic and on the left for English.

        The sidebar is the leading item of the horizontal shell layout, so all it
        takes is switching the layout direction: Qt mirrors the order of a
        horizontal layout for RightToLeft, which moves the sidebar to the right.
        """
        rtl = self.loc.is_rtl()
        direction = (Qt.LayoutDirection.RightToLeft if rtl
                     else Qt.LayoutDirection.LeftToRight)

        # Application-wide direction (also inherited by every view/dialog).
        QApplication.setLayoutDirection(direction)

        # Apply it explicitly to the shell so the swap also works when the
        # language is changed while the window is already alive.
        central = self.centralWidget()
        if central is not None:
            central.setLayoutDirection(direction)
        self.root_layout.invalidate()

        # Keep the sidebar border on the edge facing the content area.
        self.sidebar.setProperty("rtl", "true" if rtl else "false")
        self.sidebar.style().unpolish(self.sidebar)
        self.sidebar.style().polish(self.sidebar)

        # Brand title hugs the same edge as the nav labels (right in Arabic,
        # left in English). AlignAbsolute keeps it physical, so it never flips
        # twice when the text direction changes.
        self.brand_title.setAlignment(
            (Qt.AlignmentFlag.AlignRight if rtl else Qt.AlignmentFlag.AlignLeft)
            | Qt.AlignmentFlag.AlignVCenter
            | Qt.AlignmentFlag.AlignAbsolute
        )

    def on_notification_triggered(self, notif_type: str, title: str, message: str):
        """Route a battery alert to the channel the user selected.

        custom_window shows only the in-app popup/overlay.
        windows_native shows only the Windows toast (tray balloon as fallback).
        both shows the custom window and the Windows channel together.
        The in-app banner follows its own setting and is independent of delivery.
        """
        is_battery_alert = notif_type in self._BATTERY_ALERT_TYPES
        is_critical = notif_type in CRITICAL_ALERT_TYPES
        in_app_enabled = bool(self.settings.get("show_in_app_alerts", True))

        if in_app_enabled and is_battery_alert:
            self.alert_banner.show_alert(
                title,
                message,
                critical=is_critical,
                dismiss_tooltip=self.loc.tr("dismiss_alert"),
            )

        delivery_mode = self.settings.get("notification_delivery_mode", "both")
        popup_enabled = bool(self.settings.get("popup_notifications_enabled", True))
        alert_mode = self.settings.get("alert_display_mode", "side_popup")

        show_custom_window = (delivery_mode in ("custom_window", "both")) and popup_enabled
        if show_custom_window:
            duration_ms = 0 if is_critical else self._popup_duration_ms()
            severity = "critical" if is_critical else "warning" if is_battery_alert else "info"
            dismiss_tip = self.loc.tr("dismiss_alert")

            if alert_mode == "side_popup":
                if hasattr(self, "center_alert"):
                    self.center_alert.hide()
                self.notification_popup.show_notification(
                    title,
                    message,
                    severity=severity,
                    duration_ms=duration_ms,
                    dismiss_tooltip=dismiss_tip,
                )
            elif alert_mode == "center_overlay":
                self.notification_popup.hide()
                self.center_alert.show_alert(
                    title,
                    message,
                    severity=severity,
                    duration_ms=duration_ms,
                    dismiss_tooltip=dismiss_tip,
                )
            elif alert_mode == "both":
                self.notification_popup.show_notification(
                    title,
                    message,
                    severity=severity,
                    duration_ms=duration_ms,
                    dismiss_tooltip=dismiss_tip,
                )
                self.center_alert.show_alert(
                    title,
                    message,
                    severity=severity,
                    duration_ms=duration_ms,
                    dismiss_tooltip=dismiss_tip,
                )
        else:
            self.notification_popup.hide()
            if hasattr(self, "center_alert"):
                self.center_alert.hide()

        # Tray balloon is part of the Windows-native channel only.
        # custom_window must never mix with toast/tray; windows_native falls
        # back to the tray when the toast is unavailable or the user asked
        # to always show a tray balloon.
        show_windows_toast = delivery_mode in ("windows_native", "both")
        always_tray = bool(self.settings.get("always_show_tray_notifications", False))
        show_tray = show_windows_toast and (always_tray or not WINOTIFY_AVAILABLE)
        if show_tray:
            self.tray_manager.show_message(title, message, is_critical=is_critical)

    def _popup_duration_ms(self) -> int:
        """How long a non-critical popup stays on screen (seconds -> ms)."""
        duration = self.settings.get("popup_duration", self.settings.get("notification_duration", 5))
        return max(2, to_int(duration, 5)) * 1000

    def preview_alert_style(self):
        """Preview the currently selected alert display mode (side popup, center overlay, or both)."""
        mode = self.settings.get("alert_display_mode", "side_popup")
        duration_ms = self._popup_duration_ms()
        title = self.loc.tr("preview_alert_style_title")
        message = self.loc.tr("preview_alert_style_msg")
        severity = "info"
        dismiss_tip = self.loc.tr("dismiss_alert")

        if mode == "side_popup":
            if hasattr(self, "center_alert"):
                self.center_alert.hide()
            self.notification_popup.show_notification(
                title=title,
                message=message,
                severity=severity,
                duration_ms=duration_ms,
                dismiss_tooltip=dismiss_tip,
            )
        elif mode == "center_overlay":
            self.notification_popup.hide()
            self.center_alert.show_alert(
                title=title,
                message=message,
                severity=severity,
                duration_ms=duration_ms,
                dismiss_tooltip=dismiss_tip,
            )
        elif mode == "both":
            self.notification_popup.show_notification(
                title=title,
                message=message,
                severity=severity,
                duration_ms=duration_ms,
                dismiss_tooltip=dismiss_tip,
            )
            self.center_alert.show_alert(
                title=title,
                message=message,
                severity=severity,
                duration_ms=duration_ms,
                dismiss_tooltip=dismiss_tip,
            )

    def on_toast_failed(self, notif_type: str, title: str, message: str, is_critical: bool):
        """Fall back to a tray balloon when the native toast could not be shown.

        Only shown when the user has actually requested a Windows native toast
        (delivery mode 'windows_native' or 'both'). When 'custom_window' is
        selected the toast worker is never started, so this handler should never
        fire – but guard anyway to prevent a stale in-flight signal from a
        previous delivery mode from popping up an unexpected tray balloon.
        """
        delivery_mode = self.settings.get("notification_delivery_mode", "both")
        if delivery_mode not in ("windows_native", "both"):
            return
        self.tray_manager.show_message(title, message, is_critical=is_critical)

    def _test_notification(self):
        self.notif_mgr.send_notification(
            "general",
            self.loc.tr("test_notif_title"),
            self.loc.tr("test_notif_body"),
            force=True
        )

    def show_and_activate(self):
        self.show()
        self.setWindowState(self.windowState() & ~Qt.WindowState.WindowMinimized | Qt.WindowState.WindowActive)
        self.activateWindow()
        self.raise_()

    def closeEvent(self, event: QCloseEvent):
        """Handle window close: minimize to tray or terminate."""
        if self.settings.get("close_to_tray", True):
            event.ignore()
            self.hide()
            self.tray_manager.show_message(
                self.loc.tr("app_name"), self.loc.tr("tray_background_msg"))
        else:
            event.accept()
            self.force_exit()

    def changeEvent(self, event):
        """Handle window minimize."""
        if event.type() == event.Type.WindowStateChange:
            if self.isMinimized() and self.settings.get("minimize_to_tray", True):
                self.hide()
                event.ignore()
                return
        super().changeEvent(event)

    def force_exit(self):
        self.monitor.stop()
        self.notification_popup.hide_popup()
        self.notification_popup.close()
        if hasattr(self, "center_alert"):
            self.center_alert.hide_alert()
            self.center_alert.close()
        if hasattr(self, "tray_manager"):
            self.tray_manager.tray.hide()
        if hasattr(self, "view_history") and hasattr(self.view_history, "_pool"):
            self.view_history._pool.waitForDone(1000)
        self.db.shutdown()
        QApplication.quit()


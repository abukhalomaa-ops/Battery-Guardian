"""
System Tray Manager for Battery Guardian.
Manages tray icon, contextual menu, background execution, and tooltips.
"""
from PyQt6.QtWidgets import QSystemTrayIcon, QMenu
from PyQt6.QtGui import QIcon, QPixmap, QPainter, QColor, QFont
from PyQt6.QtCore import QObject, pyqtSignal, Qt

from core.localization_manager import LocalizationManager
from core.settings_manager import SettingsManager
from core.battery_monitor import BatterySnapshot
from core.logger import get_logger
from utils.helpers import to_int

logger = get_logger()

class SystemTrayManager(QObject):
    show_window_requested = pyqtSignal()
    settings_requested = pyqtSignal()
    exit_requested = pyqtSignal()
    toggle_monitoring_requested = pyqtSignal()

    def __init__(self, loc: LocalizationManager, settings: SettingsManager, icon: QIcon, parent=None):
        super().__init__(parent)
        self.loc = loc
        self.settings = settings
        self.base_icon = icon
        # Last (percent, plugged) pair shown in the tray, so an unchanged state
        # does not redraw the badge or talk to the shell again.
        self._last_badge_key = None

        self.tray = QSystemTrayIcon(self.base_icon, parent)
        self.tray.setToolTip(self.loc.tr("app_name"))
        
        self.create_menu()
        self.tray.activated.connect(self._on_tray_activated)
        self.tray.show()

    def create_menu(self):
        self.menu = QMenu()
        
        # Dashboard action
        self.act_dashboard = self.menu.addAction(self.loc.tr("tray_open"))
        self.act_dashboard.triggered.connect(self.show_window_requested.emit)

        # Status text action (disabled, informational)
        self.act_status = self.menu.addAction("Battery: -")
        self.act_status.setEnabled(False)

        self.menu.addSeparator()

        # Settings
        self.act_settings = self.menu.addAction(self.loc.tr("tray_settings"))
        self.act_settings.triggered.connect(self.settings_requested.emit)

        # Toggle Notifications
        notif_enabled = self.settings.get("notifications_enabled", True)
        self.act_notif = self.menu.addAction(
            self.loc.tr("tray_disable_notif") if notif_enabled else self.loc.tr("tray_enable_notif")
        )
        self.act_notif.triggered.connect(self._toggle_notifications)

        self.menu.addSeparator()

        # Exit
        self.act_exit = self.menu.addAction(self.loc.tr("tray_exit"))
        self.act_exit.triggered.connect(self.exit_requested.emit)

        self.tray.setContextMenu(self.menu)

    def apply_theme_stylesheet(self, sheet: str):
        """Style the tray menu, which is a popup outside the window tree.

        Without this the menu keeps the native light palette while the app font
        color is themed, which is unreadable in dark mode.
        """
        self.menu.setStyleSheet(sheet)

    def _toggle_notifications(self):
        curr = self.settings.get("notifications_enabled", True)
        new_val = not curr
        self.settings.set("notifications_enabled", new_val)
        self.act_notif.setText(
            self.loc.tr("tray_disable_notif") if new_val else self.loc.tr("tray_enable_notif")
        )

    def _on_tray_activated(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self.show_window_requested.emit()

    def update_snapshot(self, snapshot: BatterySnapshot):
        """Update tray menu text and generate dynamic badge icon.

        Windows' Shell_NotifyIcon round-trip and the badge repaint are only done
        when the visible state really changed: this is called on every polling
        cycle, and redrawing a 64x64 icon plus a shell call each time was pure
        overhead (and a source of UI jitter).
        """
        app_name = self.loc.tr("app_name")
        if not snapshot.has_battery:
            if self._last_badge_key == ("none",):
                return
            self._last_badge_key = ("none",)
            self.act_status.setText(f"{self.loc.tr('battery_level')}: {self.loc.tr('no_battery_short')}")
            self.tray.setToolTip(f"{app_name} - {self.loc.tr('no_battery_detected')}")
            return

        perc = snapshot.percent or 0
        plugged = bool(snapshot.power_plugged)
        badge_key = (perc, plugged)
        if badge_key == self._last_badge_key:
            return
        self._last_badge_key = badge_key

        status_str = f"⚡ {self.loc.tr('charging')}" if plugged else f"🔋 {self.loc.tr('discharging')}"
        self.act_status.setText(f"{status_str} ({perc}%)")
        self.tray.setToolTip(f"{app_name}: {perc}% ({status_str})")

        # Create dynamic badge icon with percentage
        pixmap = QPixmap(64, 64)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        # Background circle
        if plugged:
            bg_color = QColor("#10B981")
        elif perc <= 15:
            bg_color = QColor("#EF4444")
        elif perc <= 25:
            bg_color = QColor("#F59E0B")
        else:
            bg_color = QColor("#3B82F6")

        painter.setBrush(bg_color)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(2, 2, 60, 60, 16, 16)

        # Text
        painter.setPen(Qt.GlobalColor.white)
        font = QFont("Segoe UI", 24, QFont.Weight.Bold)
        painter.setFont(font)
        painter.drawText(pixmap.rect(), Qt.AlignmentFlag.AlignCenter, str(perc))
        painter.end()

        self.tray.setIcon(QIcon(pixmap))

    def show_message(self, title: str, message: str, is_critical: bool = False):
        """Fallback message via tray icon."""
        icon_type = QSystemTrayIcon.MessageIcon.Warning if is_critical else QSystemTrayIcon.MessageIcon.Information
        duration_ms = max(2, to_int(self.settings.get("notification_duration", 5), 5)) * 1000
        self.tray.showMessage(title, message, icon_type, duration_ms)

    def retranslate_ui(self):
        self.act_dashboard.setText(self.loc.tr("tray_open"))
        self.act_settings.setText(self.loc.tr("tray_settings"))
        notif_enabled = self.settings.get("notifications_enabled", True)
        self.act_notif.setText(
            self.loc.tr("tray_disable_notif") if notif_enabled else self.loc.tr("tray_enable_notif")
        )
        self.act_exit.setText(self.loc.tr("tray_exit"))
        # The cached status text/tooltip are localized too: force a refresh.
        self._last_badge_key = None

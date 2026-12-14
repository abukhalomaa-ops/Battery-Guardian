"""
Dashboard View for Battery Guardian.
Displays the battery ring gauge, status cards, power source, and diagnostics.
"""
from datetime import datetime
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QGridLayout, QScrollArea, QFrame
)
from PyQt6.QtCore import Qt

from core.battery_monitor import BatterySnapshot
from core.localization_manager import LocalizationManager
from core.settings_manager import SettingsManager
from utils.constants import BatteryStatusEnum
from utils.helpers import format_time_remaining
from ui.widgets.battery_ring import BatteryRingWidget
from ui.widgets.cards import InfoCard

class DashboardView(QWidget):
    def __init__(self, loc: LocalizationManager, settings: SettingsManager, parent=None):
        super().__init__(parent)
        self.loc = loc
        self.settings = settings
        self._last_snapshot: BatterySnapshot = None
        self.init_ui()

    def init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(28, 24, 28, 24)
        main_layout.setSpacing(20)

        # Header Title
        header_layout = QVBoxLayout()
        self.title_label = QLabel(self.loc.tr("dashboard"))
        self.title_label.setObjectName("sectionHeader")
        self.title_label.setStyleSheet("font-size: 24px; font-weight: 700;")
        header_layout.addWidget(self.title_label)

        self.subtitle_label = QLabel(self.loc.tr("app_tagline"))
        self.subtitle_label.setObjectName("subText")
        header_layout.addWidget(self.subtitle_label)
        main_layout.addLayout(header_layout)

        # Main Showcase Section: Ring Gauge on one side, Status summary on the other
        showcase_card = QFrame()
        showcase_card.setProperty("class", "CardWidget")
        showcase_layout = QHBoxLayout(showcase_card)
        showcase_layout.setContentsMargins(20, 20, 20, 20)
        showcase_layout.setSpacing(30)

        # Gauge Ring
        self.ring = BatteryRingWidget(self)
        self.ring.set_accent_color(self.settings.get("accent_color", "#3B82F6"))
        showcase_layout.addWidget(self.ring, alignment=Qt.AlignmentFlag.AlignCenter)

        # Quick Overview Beside Ring
        quick_info_layout = QVBoxLayout()
        quick_info_layout.setSpacing(12)
        quick_info_layout.setAlignment(Qt.AlignmentFlag.AlignVCenter)

        self.status_heading = QLabel(self.loc.tr("battery_status"))
        self.status_heading.setObjectName("subText")
        quick_info_layout.addWidget(self.status_heading)

        self.status_display = QLabel("-")
        self.status_display.setStyleSheet("font-size: 26px; font-weight: 700;")
        quick_info_layout.addWidget(self.status_display)

        self.condition_label = QLabel("-")
        self.condition_label.setStyleSheet("font-size: 14px; font-weight: 600; padding: 4px 10px; border-radius: 6px; background: rgba(59,130,246,0.15);")
        quick_info_layout.addWidget(self.condition_label)

        self.last_update_label = QLabel(f"{self.loc.tr('last_updated')}: -")
        self.last_update_label.setObjectName("subText")
        quick_info_layout.addWidget(self.last_update_label)

        showcase_layout.addLayout(quick_info_layout)
        showcase_layout.addStretch()
        main_layout.addWidget(showcase_card)

        # Grid of Detailed Info Cards
        grid_layout = QGridLayout()
        grid_layout.setSpacing(16)

        self.card_time = InfoCard(self.loc.tr("time_remaining"), "-", "⏳")
        grid_layout.addWidget(self.card_time, 0, 0)

        self.card_power = InfoCard(self.loc.tr("power_source"), "-", "🔌")
        grid_layout.addWidget(self.card_power, 0, 1)

        self.card_health = InfoCard(self.loc.tr("battery_health"), "-", "❤️")
        grid_layout.addWidget(self.card_health, 1, 0)

        self.card_device = InfoCard(self.loc.tr("device_name"), "-", "💻")
        grid_layout.addWidget(self.card_device, 1, 1)

        main_layout.addLayout(grid_layout)
        main_layout.addStretch()

    def set_accent_color(self, hex_color: str):
        """Keep the ring gauge in sync when the accent color changes."""
        self.ring.set_accent_color(hex_color)

    def update_snapshot(self, snapshot: BatterySnapshot):
        """Update dashboard with new battery telemetry."""
        self._last_snapshot = snapshot
        if not snapshot.has_battery:
            self.ring.value = 0
            self.ring.set_charging(False)
            self.status_display.setText(self.loc.tr("no_battery_detected"))
            self.condition_label.setText(self.loc.tr("unknown"))
            self.card_time.update_data(self.loc.tr("unknown"))
            self.card_power.update_data(self.loc.tr("power_adapter"))
            self.card_health.update_data("N/A")
            self.card_device.update_data(snapshot.device_name)
            return

        percent = snapshot.percent or 0
        self.ring.value = percent
        self.ring.set_charging(bool(snapshot.power_plugged))

        status_text = self.loc.tr(snapshot.status.value)
        self.status_display.setText(f"{status_text} ({percent}%)")

        if percent <= 10:
            cond_text = self.loc.tr("status_critical")
            cond_style = "color: #EF4444; background: rgba(239,68,68,0.15);"
        elif percent <= 20:
            cond_text = self.loc.tr("status_warning")
            cond_style = "color: #F59E0B; background: rgba(245,158,11,0.15);"
        elif percent >= 90:
            cond_text = self.loc.tr("status_excellent")
            cond_style = "color: #10B981; background: rgba(16,185,129,0.15);"
        else:
            cond_text = self.loc.tr("status_good")
            cond_style = "color: #3B82F6; background: rgba(59,130,246,0.15);"

        self.condition_label.setText(cond_text)
        self._apply_condition_style(cond_style)

        now_str = datetime.now().strftime("%I:%M:%S %p")
        self.last_update_label.setText(f"{self.loc.tr('last_updated')}: {now_str}")

        if snapshot.secs_left is None:
            # Windows has not computed the estimate yet (the normal state right
            # after an AC/battery switch) - or it never will. Show a localized
            # placeholder instead of a raw sentinel such as 4294967295 seconds.
            time_key = "calculating" if snapshot.estimating_time else "unavailable"
            formatted_time = self.loc.tr(time_key)
        else:
            formatted_time = format_time_remaining(snapshot.secs_left, self.loc.current_lang)
        self.card_time.update_data(formatted_time)

        src_text = self.loc.tr("power_adapter") if snapshot.power_plugged else self.loc.tr("battery_power")
        self.card_power.update_data(src_text)

        if snapshot.health_percent is not None:
            self.card_health.update_data(f"{snapshot.health_percent}%")
        else:
            self.card_health.update_data(self.loc.tr("unavailable"))

        self.card_device.update_data(snapshot.device_name)

    def _apply_condition_style(self, style_body: str):
        """Restyle the condition badge only when the colors really changed.

        Setting a stylesheet repolishes the widget (and its children) in Qt and
        the dashboard refreshes on every polling cycle, so re-applying the same
        sheet used to cost a visible slice of time for nothing.
        """
        if getattr(self, "_condition_style", None) == style_body:
            return
        self._condition_style = style_body
        self.condition_label.setStyleSheet(
            f"font-size: 14px; font-weight: 600; padding: 4px 10px; border-radius: 6px; {style_body}")

    def retranslate_ui(self):
        """Retranslate texts when language changes."""
        self.title_label.setText(self.loc.tr("dashboard"))
        self.subtitle_label.setText(self.loc.tr("app_tagline"))
        self.status_heading.setText(self.loc.tr("battery_status"))
        self.card_time.title_label.setText(self.loc.tr("time_remaining"))
        self.card_power.title_label.setText(self.loc.tr("power_source"))
        self.card_health.title_label.setText(self.loc.tr("battery_health"))
        self.card_device.title_label.setText(self.loc.tr("device_name"))
        # Re-render dynamic values (ring caption, condition badge, source text)
        if self._last_snapshot is not None:
            self.update_snapshot(self._last_snapshot)

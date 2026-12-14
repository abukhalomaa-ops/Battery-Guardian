"""
Diagnostics View for Battery Guardian.
Checks charger integrity, health anomalies, and status conditions.
"""
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QLabel, QFrame
)
from PyQt6.QtCore import Qt

from core.battery_monitor import BatterySnapshot
from core.localization_manager import LocalizationManager
from core.settings_manager import SettingsManager
from ui.widgets.rows import FieldPairRow

class DiagnosticsView(QWidget):
    def __init__(self, loc: LocalizationManager, settings: SettingsManager, parent=None):
        super().__init__(parent)
        self.loc = loc
        self.settings = settings
        self._last_snapshot = None
        self.init_ui()

    def init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(28, 24, 28, 24)
        main_layout.setSpacing(16)

        # Title
        self.title_label = QLabel(self.loc.tr("diag_title"))
        self.title_label.setObjectName("sectionHeader")
        self.title_label.setStyleSheet("font-size: 22px; font-weight: 700;")
        main_layout.addWidget(self.title_label)

        # Diagnostics cards container
        self.diag_card = QFrame()
        self.diag_card.setProperty("class", "CardWidget")
        self.diag_layout = QVBoxLayout(self.diag_card)
        self.diag_layout.setSpacing(12)

        self.item_ac = self._create_diag_row("🔌", self.loc.tr("power_source"), "-")
        self.item_level = self._create_diag_row("🔋", self.loc.tr("battery_level"), "-")
        self.item_health = self._create_diag_row("❤️", self.loc.tr("battery_health"), "-")
        self.item_conclusion = self._create_diag_row("💡", self.loc.tr("diag_recommendation"), "-")

        self.diag_layout.addWidget(self.item_ac["row"])
        self.diag_layout.addWidget(self.item_level["row"])
        self.diag_layout.addWidget(self.item_health["row"])
        self.diag_layout.addWidget(self.item_conclusion["row"])

        main_layout.addWidget(self.diag_card)
        main_layout.addStretch()

    def _create_diag_row(self, icon: str, label_text: str, status_text: str):
        lbl = QLabel(label_text)
        lbl.setStyleSheet("font-weight: 600; font-size: 14px;")
        val_lbl = QLabel(status_text)
        val_lbl.setObjectName("subText")
        val_lbl.setStyleSheet("font-size: 13px;")

        # Icon, caption and value share one soft frame (themed for both modes)
        row = FieldPairRow(lbl, val_lbl, icon_text=icon)
        return {"row": row, "label": lbl, "value": val_lbl}

    def update_snapshot(self, snapshot: BatterySnapshot):
        self._last_snapshot = snapshot
        if not snapshot.has_battery:
            self.item_ac["value"].setText(self.loc.tr("power_adapter"))
            self.item_level["value"].setText(self.loc.tr("no_battery_detected"))
            self.item_health["value"].setText(self.loc.tr("unavailable"))
            self.item_conclusion["value"].setText(self.loc.tr("diag_no_battery"))
            return

        # AC State
        if snapshot.power_plugged:
            self.item_ac["value"].setText(self.loc.tr("diag_ac"))
            self._set_value_style("ac", "color: #10B981; font-weight: 600; font-size: 13px;")
        else:
            self.item_ac["value"].setText(self.loc.tr("diag_ac_disconnected"))
            self._set_value_style("ac", "color: #F59E0B; font-weight: 600; font-size: 13px;")

        # Level
        perc = snapshot.percent or 0
        self.item_level["value"].setText(f"{perc}%")

        # Health
        if snapshot.health_percent is not None:
            self.item_health["value"].setText(f"{snapshot.health_percent}%")
        else:
            self.item_health["value"].setText(self.loc.tr("unavailable"))

        # Conclusion & recommendations
        if perc <= 15 and not snapshot.power_plugged:
            self.item_conclusion["value"].setText(self.loc.tr("diag_low"))
            self._set_value_style("conclusion", "color: #EF4444; font-weight: 600; font-size: 13px;")
        elif perc >= 98 and snapshot.power_plugged:
            self.item_conclusion["value"].setText(self.loc.tr("diag_full"))
            self._set_value_style("conclusion", "color: #10B981; font-weight: 600; font-size: 13px;")
        else:
            self.item_conclusion["value"].setText(self.loc.tr("diag_normal"))
            self._set_value_style("conclusion", "color: #3B82F6; font-weight: 600; font-size: 13px;")

    def _set_value_style(self, key: str, style: str):
        """Apply a value color only when it changed (styling repolishes the label).

        This page is refreshed on every polling cycle, so re-setting an identical
        stylesheet is pure overhead.
        """
        cache = getattr(self, "_style_cache", None)
        if cache is None:
            cache = self._style_cache = {}
        if cache.get(key) == style:
            return
        cache[key] = style
        target = self.item_conclusion["value"] if key == "conclusion" else self.item_ac["value"]
        target.setStyleSheet(style)

    def retranslate_ui(self):
        self.title_label.setText(self.loc.tr("diag_title"))
        self.item_ac["label"].setText(self.loc.tr("power_source"))
        self.item_level["label"].setText(self.loc.tr("battery_level"))
        self.item_health["label"].setText(self.loc.tr("battery_health"))
        self.item_conclusion["label"].setText(self.loc.tr("diag_recommendation"))
        snapshot = getattr(self, "_last_snapshot", None)
        if snapshot is not None:
            self.update_snapshot(snapshot)

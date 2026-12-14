"""
Settings View for Battery Guardian.
Sections: General, Battery Thresholds, Notifications, Quiet Hours,
Appearance & Language, and Advanced maintenance options.
"""
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QCheckBox, QSpinBox,
    QComboBox, QPushButton, QScrollArea, QFrame, QMessageBox, QTimeEdit,
    QColorDialog, QGridLayout
)
from PyQt6.QtCore import Qt, QTime, QTimer
from PyQt6.QtGui import QColor

from core.settings_manager import SettingsManager
from core.localization_manager import LocalizationManager
from core.startup_manager import StartupManager
from utils.constants import (
    CHARGING_OPTIONS, CRITICAL_OPTIONS, FULL_CHARGE_OPTIONS,
    LOW_BATTERY_OPTIONS, NotificationType, VERY_LOW_OPTIONS,
)
from utils.helpers import to_int
from ui.widgets.percent_combo import PercentCombo
from ui.widgets.rows import FieldPairRow
from ui.widgets.segmented_control import SegmentedControl

class SettingsView(QWidget):
    def __init__(self, loc: LocalizationManager, settings: SettingsManager, parent=None, notif_mgr=None):
        super().__init__(parent)
        self.loc = loc
        self.settings = settings
        self.notif_mgr = notif_mgr
        self.type_checkboxes = {}

        self._preview_timer = QTimer(self)
        self._preview_timer.setSingleShot(True)
        self._preview_timer.timeout.connect(self._fire_pending_preview)
        self._pending_preview = None

        self.init_ui()

    def _get_notif_mgr(self):
        if self.notif_mgr is not None:
            return self.notif_mgr
        parent = self.parent()
        if parent is not None:
            return getattr(parent, "notif_mgr", None)
        return None

    def _schedule_preview(self, notif_type: str, value: int):
        self._pending_preview = (notif_type, value)
        self._preview_timer.start(450)

    def _fire_pending_preview(self):
        if self._pending_preview is None:
            return
        notif_type, value = self._pending_preview
        self._pending_preview = None
        self._trigger_preview(notif_type, value)

    def _trigger_preview(self, notif_type: str, value: int):
        self._preview_timer.stop()
        self._pending_preview = None
        mgr = self._get_notif_mgr()
        if mgr is not None and hasattr(mgr, "preview_threshold_alert"):
            mgr.preview_threshold_alert(notif_type, value)

    def init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        content = QWidget()
        self.content_layout = QVBoxLayout(content)
        self.content_layout.setContentsMargins(28, 24, 28, 24)
        self.content_layout.setSpacing(20)

        self.title_label = QLabel(self.loc.tr("settings"))
        self.title_label.setObjectName("sectionHeader")
        self.title_label.setStyleSheet("font-size: 22px; font-weight: 700;")
        self.content_layout.addWidget(self.title_label)

        self._build_general_card()
        self._build_thresholds_card()
        self._build_repeat_card()
        self._build_popup_display_card()
        self._build_notifications_card()
        self._build_appearance_card()
        self._build_advanced_card()

        self.content_layout.addStretch()
        scroll.setWidget(content)
        main_layout.addWidget(scroll)

    def _build_general_card(self):
        card = QFrame()
        card.setProperty("class", "CardWidget")
        layout = QVBoxLayout(card)
        layout.setSpacing(12)

        self.lbl_sec_general = QLabel(self.loc.tr("general_settings"))
        self.lbl_sec_general.setObjectName("sectionHeader")
        layout.addWidget(self.lbl_sec_general)

        self.chk_startup = QCheckBox(self.loc.tr("start_with_windows"))
        self.chk_startup.setChecked(StartupManager.is_startup_enabled())
        self.chk_startup.toggled.connect(self._on_startup_toggled)
        layout.addWidget(self.chk_startup)

        self.chk_start_min = QCheckBox(self.loc.tr("start_minimized"))
        self.chk_start_min.setChecked(self.settings.get("start_minimized", False))
        self.chk_start_min.toggled.connect(lambda v: self.settings.set("start_minimized", v))
        layout.addWidget(self.chk_start_min)

        self.chk_min_tray = QCheckBox(self.loc.tr("minimize_to_tray"))
        self.chk_min_tray.setChecked(self.settings.get("minimize_to_tray", True))
        self.chk_min_tray.toggled.connect(lambda v: self.settings.set("minimize_to_tray", v))
        layout.addWidget(self.chk_min_tray)

        self.chk_close_tray = QCheckBox(self.loc.tr("close_to_tray"))
        self.chk_close_tray.setChecked(self.settings.get("close_to_tray", True))
        self.chk_close_tray.toggled.connect(lambda v: self.settings.set("close_to_tray", v))
        layout.addWidget(self.chk_close_tray)

        self.chk_splash = QCheckBox(self.loc.tr("show_splash"))
        self.chk_splash.setChecked(self.settings.get("show_splash", True))
        self.chk_splash.toggled.connect(lambda v: self.settings.set("show_splash", v))
        layout.addWidget(self.chk_splash)

        self.lbl_interval = QLabel(self.loc.tr("monitoring_interval"))
        self.spin_interval = QSpinBox()
        self.spin_interval.setRange(2, 300)
        self.spin_interval.setSuffix(f" {self.loc.tr('seconds')}")
        self.spin_interval.setValue(to_int(self.settings.get("monitoring_interval", 10), 10))
        self.spin_interval.valueChanged.connect(lambda v: self.settings.set("monitoring_interval", v))
        layout.addWidget(FieldPairRow(self.lbl_interval, self.spin_interval))

        self.content_layout.addWidget(card)

    def _build_thresholds_card(self):
        card = QFrame()
        card.setProperty("class", "CardWidget")
        layout = QVBoxLayout(card)
        layout.setSpacing(12)

        self.lbl_sec_thresh = QLabel(self.loc.tr("threshold_settings"))
        self.lbl_sec_thresh.setObjectName("sectionHeader")
        layout.addWidget(self.lbl_sec_thresh)

        btn_style = (
            "QPushButton { "
            "  font-size: 12px; font-weight: 600; padding: 4px 10px; border-radius: 6px; "
            "  background-color: rgba(59, 130, 246, 0.15); color: #3B82F6; border: 1px solid rgba(59, 130, 246, 0.3); "
            "} "
            "QPushButton:hover { "
            "  background-color: rgba(59, 130, 246, 0.28); color: #60A5FA; border-color: rgba(59, 130, 246, 0.5); "
            "} "
            "QPushButton:pressed { "
            "  background-color: rgba(59, 130, 246, 0.4); "
            "}"
        )

        preview_tip = self.loc.tr("preview_alert_tooltip")
        preview_txt = f"🔔 {self.loc.tr('preview_alert')}"

        # Low battery threshold
        self.lbl_low = QLabel(self.loc.tr("low_threshold"))
        self.spin_low = PercentCombo(
            LOW_BATTERY_OPTIONS,
            current=self.settings.get("low_battery_threshold", 20),
            default=20,
        )
        self.spin_low.valueChanged.connect(self._on_low_changed)
        self.btn_preview_low = QPushButton(preview_txt)
        self.btn_preview_low.setStyleSheet(btn_style)
        self.btn_preview_low.setToolTip(preview_tip)
        self.btn_preview_low.clicked.connect(lambda: self._trigger_preview(NotificationType.LOW_BATTERY.value, self.spin_low.value()))
        layout.addWidget(FieldPairRow(self.lbl_low, self.spin_low, extra_widget=self.btn_preview_low))

        # Very low threshold
        self.lbl_very_low = QLabel(self.loc.tr("very_low_threshold"))
        self.spin_very_low = PercentCombo(
            VERY_LOW_OPTIONS,
            current=self.settings.get("very_low_threshold", 10),
            default=10,
        )
        self.spin_very_low.valueChanged.connect(self._on_very_low_changed)
        self.btn_preview_very_low = QPushButton(preview_txt)
        self.btn_preview_very_low.setStyleSheet(btn_style)
        self.btn_preview_very_low.setToolTip(preview_tip)
        self.btn_preview_very_low.clicked.connect(lambda: self._trigger_preview(NotificationType.VERY_LOW_BATTERY.value, self.spin_very_low.value()))
        layout.addWidget(FieldPairRow(self.lbl_very_low, self.spin_very_low, extra_widget=self.btn_preview_very_low))

        # Critical threshold
        self.lbl_crit = QLabel(self.loc.tr("critical_threshold"))
        self.spin_crit = PercentCombo(
            CRITICAL_OPTIONS,
            current=self.settings.get("critical_threshold", 5),
            default=5,
        )
        self.spin_crit.valueChanged.connect(self._on_crit_changed)
        self.btn_preview_crit = QPushButton(preview_txt)
        self.btn_preview_crit.setStyleSheet(btn_style)
        self.btn_preview_crit.setToolTip(preview_tip)
        self.btn_preview_crit.clicked.connect(lambda: self._trigger_preview(NotificationType.CRITICAL_BATTERY.value, self.spin_crit.value()))
        layout.addWidget(FieldPairRow(self.lbl_crit, self.spin_crit, extra_widget=self.btn_preview_crit))

        # Target charge threshold (charge reminder, e.g. 80%)
        self.lbl_charge_thresh = QLabel(self.loc.tr("charging_threshold"))
        self.spin_charge_thresh = PercentCombo(
            CHARGING_OPTIONS,
            current=self.settings.get("charging_threshold", 80),
            default=80,
        )
        self.spin_charge_thresh.valueChanged.connect(self._on_charge_thresh_changed)
        self.btn_preview_charge = QPushButton(preview_txt)
        self.btn_preview_charge.setStyleSheet(btn_style)
        self.btn_preview_charge.setToolTip(preview_tip)
        self.btn_preview_charge.clicked.connect(lambda: self._trigger_preview(NotificationType.CHARGING_REACHED.value, self.spin_charge_thresh.value()))
        layout.addWidget(FieldPairRow(self.lbl_charge_thresh, self.spin_charge_thresh, extra_widget=self.btn_preview_charge))

        # Full charge threshold
        self.lbl_full_thresh = QLabel(self.loc.tr("full_charge_threshold"))
        self.spin_full_thresh = PercentCombo(
            FULL_CHARGE_OPTIONS,
            current=self.settings.get("full_charge_threshold", 100),
            default=100,
        )
        self.spin_full_thresh.valueChanged.connect(self._on_full_thresh_changed)
        self.btn_preview_full = QPushButton(preview_txt)
        self.btn_preview_full.setStyleSheet(btn_style)
        self.btn_preview_full.setToolTip(preview_tip)
        self.btn_preview_full.clicked.connect(lambda: self._trigger_preview(NotificationType.FULLY_CHARGED.value, self.spin_full_thresh.value()))
        layout.addWidget(FieldPairRow(self.lbl_full_thresh, self.spin_full_thresh, extra_widget=self.btn_preview_full))

        self._persist_snapped_thresholds()
        self.content_layout.addWidget(card)

    def _persist_snapped_thresholds(self):
        """Keep stored percents aligned with the nearest visible preset."""
        mapping = (
            (self.spin_low, "low_battery_threshold"),
            (self.spin_very_low, "very_low_threshold"),
            (self.spin_crit, "critical_threshold"),
            (self.spin_charge_thresh, "charging_threshold"),
            (self.spin_full_thresh, "full_charge_threshold"),
        )
        for combo, key in mapping:
            snapped = combo.value()
            if to_int(self.settings.get(key), snapped) != snapped:
                self.settings.set(key, snapped)

    def _highest_preset_below(self, combo: PercentCombo, ceiling: int):
        """Largest preset strictly below `ceiling`, or None when none exist."""
        below = [option for option in combo.preset_values() if option < ceiling]
        return max(below) if below else None

    def _lowest_preset_at_or_above(self, combo: PercentCombo, floor: int):
        """Smallest preset at or above `floor`, or None when none exist."""
        above = [option for option in combo.preset_values() if option >= floor]
        return min(above) if above else None

    def _on_low_changed(self, value: int):
        """Low threshold must stay above the very-low and critical thresholds."""
        self.settings.set("low_battery_threshold", value)
        if value <= self.spin_very_low.value():
            next_very_low = self._highest_preset_below(self.spin_very_low, value)
            if next_very_low is not None:
                self.spin_very_low.setValue(next_very_low)
        if value <= self.spin_crit.value():
            next_crit = self._highest_preset_below(self.spin_crit, value)
            if next_crit is not None:
                self.spin_crit.setValue(next_crit)
        self._schedule_preview(NotificationType.LOW_BATTERY.value, value)

    def _on_very_low_changed(self, value: int):
        """Very-low stays between critical and low."""
        low = self.spin_low.value()
        crit = self.spin_crit.value()
        if value >= low or value <= crit:
            candidates = [
                option for option in self.spin_very_low.preset_values()
                if crit < option < low
            ]
            if candidates:
                clamped = min(candidates, key=lambda option: abs(option - value))
                if clamped != value:
                    self.spin_very_low.setValue(clamped)
                    return
            return
        self.settings.set("very_low_threshold", value)
        self._schedule_preview(NotificationType.VERY_LOW_BATTERY.value, value)

    def _on_crit_changed(self, value: int):
        """Critical threshold must stay below very-low and low."""
        ceiling = min(self.spin_very_low.value(), self.spin_low.value())
        if value >= ceiling:
            next_crit = self._highest_preset_below(self.spin_crit, ceiling)
            if next_crit is None or next_crit == value:
                return
            self.spin_crit.setValue(next_crit)
            return
        self.settings.set("critical_threshold", value)
        self._schedule_preview(NotificationType.CRITICAL_BATTERY.value, value)

    def _on_charge_thresh_changed(self, value: int):
        full = self.spin_full_thresh.value()
        if value > full:
            next_charge = self._highest_preset_below(self.spin_charge_thresh, full + 1)
            if next_charge is None or next_charge == value:
                return
            self.spin_charge_thresh.setValue(next_charge)
            return
        self.settings.set("charging_threshold", value)
        self._schedule_preview(NotificationType.CHARGING_REACHED.value, value)

    def _on_full_thresh_changed(self, value: int):
        charge = self.spin_charge_thresh.value()
        if value < charge:
            next_full = self._lowest_preset_at_or_above(self.spin_full_thresh, charge)
            if next_full is None or next_full == value:
                return
            self.spin_full_thresh.setValue(next_full)
            return
        self.settings.set("full_charge_threshold", value)
        self._schedule_preview(NotificationType.FULLY_CHARGED.value, value)


    _INTERVAL_MAP = [
        (5, "interval_5s"),
        (10, "interval_10s"),
        (15, "interval_15s"),
        (30, "interval_30s"),
        (60, "interval_1m"),
        (120, "interval_2m"),
        (300, "interval_5m"),
        (600, "interval_10m"),
    ]

    _COUNT_MAP = [
        (0, "count_unlimited"),
        (1, "count_1"),
        (2, "count_2"),
        (3, "count_3"),
        (5, "count_5"),
        (10, "count_10"),
        (12, "count_12"),
        (20, "count_20"),
    ]

    def _build_repeat_card(self):
        """Card for Alert Pattern & Repetition (Image 1)."""
        card = QFrame()
        card.setProperty("class", "CardWidget")
        layout = QVBoxLayout(card)
        layout.setSpacing(12)

        self.lbl_sec_repeat = QLabel(self.loc.tr("alert_repeat_section_title"))
        self.lbl_sec_repeat.setObjectName("sectionHeader")
        layout.addWidget(self.lbl_sec_repeat)

        # Trigger mode segmented toggle
        self.lbl_trigger_mode = QLabel(self.loc.tr("alert_trigger_mode_label"))
        self.seg_repeat_mode = SegmentedControl([
            ("once", self.loc.tr("alert_trigger_once")),
            ("repeat", self.loc.tr("alert_trigger_repeat")),
        ])
        initial_repeat = "repeat" if self.settings.get("repeat_alerts_enabled", False) else "once"
        self.seg_repeat_mode.set_current_key(initial_repeat)
        self.seg_repeat_mode.selection_changed.connect(self._on_repeat_mode_changed)
        layout.addWidget(FieldPairRow(self.lbl_trigger_mode, self.seg_repeat_mode))

        # Hidden QCheckBox for backwards compatibility with tests and signals
        self.chk_repeat = QCheckBox(self.loc.tr("repeat_alerts_enabled"))
        self.chk_repeat.setChecked(self.settings.get("repeat_alerts_enabled", False))
        self.chk_repeat.setVisible(False)
        self.chk_repeat.toggled.connect(self._on_repeat_alerts_toggled)
        layout.addWidget(self.chk_repeat)

        # Sub-Card for intervals and limits
        self.sub_card_repeat = QFrame(card)
        self.sub_card_repeat.setObjectName("repeatSubCard")
        sub_layout = QVBoxLayout(self.sub_card_repeat)
        sub_layout.setSpacing(10)
        sub_layout.setContentsMargins(14, 12, 14, 12)

        # Repeat interval row
        self.lbl_repeat_interval = QLabel(self.loc.tr("repeat_interval_label"))
        self.combo_repeat_interval = QComboBox()
        self.combo_repeat_interval.setObjectName("accentComboBox")
        self._populate_repeat_intervals()
        self.combo_repeat_interval.currentIndexChanged.connect(self._on_repeat_interval_combo_changed)

        # Legacy widgets kept for unit conversion tests & backward compatibility
        self.spin_repeat_interval = QSpinBox()
        self.spin_repeat_interval.setVisible(False)
        self.combo_repeat_unit = QComboBox()
        self.combo_repeat_unit.setVisible(False)
        self.combo_repeat_unit.addItem(self.loc.tr("unit_minutes"), "min")
        self.combo_repeat_unit.addItem(self.loc.tr("unit_seconds"), "sec")
        cur_interval = to_int(self.settings.get("repeat_alert_interval", 300), 300)
        self._update_repeat_interval_ui(cur_interval)
        self.spin_repeat_interval.valueChanged.connect(self._on_repeat_interval_changed)
        self.combo_repeat_unit.currentIndexChanged.connect(self._on_repeat_unit_changed)

        sub_layout.addWidget(FieldPairRow(self.lbl_repeat_interval, self.combo_repeat_interval))

        # Repeat limit row
        self.lbl_repeat_max = QLabel(self.loc.tr("repeat_count_limit_label"))
        self.combo_repeat_max = QComboBox()
        self.combo_repeat_max.setObjectName("accentComboBox")
        self._populate_repeat_max_counts()
        self.combo_repeat_max.currentIndexChanged.connect(self._on_repeat_max_combo_changed)

        self.spin_repeat_max = QSpinBox()
        self.spin_repeat_max.setVisible(False)
        self.spin_repeat_max.setRange(0, 99)
        self.spin_repeat_max.setValue(self._repeat_max_value())
        self.spin_repeat_max.valueChanged.connect(lambda v: self.settings.set("repeat_alert_max_count", v))

        sub_layout.addWidget(FieldPairRow(self.lbl_repeat_max, self.combo_repeat_max))

        # Separate options for charging and discharging repetitions
        sub_indent = 8
        self.chk_repeat_charging = QCheckBox(self.loc.tr("repeat_charging_alert"))
        self.chk_repeat_charging.setChecked(self.settings.get("repeat_charging_alert", True))
        self.chk_repeat_charging.toggled.connect(lambda v: self.settings.set("repeat_charging_alert", v))
        self.chk_repeat_charging.setStyleSheet(f"margin-left: {sub_indent}px; margin-right: {sub_indent}px;")
        sub_layout.addWidget(self.chk_repeat_charging)

        self.chk_repeat_discharging = QCheckBox(self.loc.tr("repeat_discharging_alert"))
        self.chk_repeat_discharging.setChecked(self.settings.get("repeat_discharging_alert", True))
        self.chk_repeat_discharging.toggled.connect(lambda v: self.settings.set("repeat_discharging_alert", v))
        self.chk_repeat_discharging.setStyleSheet(f"margin-left: {sub_indent}px; margin-right: {sub_indent}px;")
        sub_layout.addWidget(self.chk_repeat_discharging)

        layout.addWidget(self.sub_card_repeat)
        self.sub_card_repeat.setVisible(self.settings.get("repeat_alerts_enabled", False))

        self.content_layout.addWidget(card)

    def _build_popup_display_card(self):
        """Card for Popup Notification Delivery Mode & Center Overlay (Image 2 + Plan)."""
        card = QFrame()
        card.setProperty("class", "CardWidget")
        layout = QVBoxLayout(card)
        layout.setSpacing(12)

        self.lbl_sec_popup = QLabel(self.loc.tr("popup_notification_type_title"))
        self.lbl_sec_popup.setObjectName("sectionHeader")
        layout.addWidget(self.lbl_sec_popup)

        self.lbl_popup_sub = QLabel(self.loc.tr("popup_notification_type_subtitle"))
        self.lbl_popup_sub.setObjectName("subText")
        self.lbl_popup_sub.setWordWrap(True)
        layout.addWidget(self.lbl_popup_sub)

        # Delivery mode segmented control
        self.lbl_delivery_method = QLabel(self.loc.tr("popup_display_method_label"))
        self.seg_delivery_mode = SegmentedControl([
            ("custom_window", self.loc.tr("delivery_custom_window")),
            ("windows_native", self.loc.tr("delivery_windows_native")),
            ("both", self.loc.tr("delivery_both")),
        ])
        initial_delivery = self.settings.get("notification_delivery_mode", "both")
        self.seg_delivery_mode.set_current_key(initial_delivery)
        self.seg_delivery_mode.selection_changed.connect(self._on_delivery_mode_changed)
        layout.addWidget(FieldPairRow(self.lbl_delivery_method, self.seg_delivery_mode))

        # Sub-Card for Custom Floating Popup Window Options
        self.sub_card_popup = QFrame(card)
        self.sub_card_popup.setObjectName("popupSubCard")
        popup_sub_layout = QVBoxLayout(self.sub_card_popup)
        popup_sub_layout.setSpacing(10)
        popup_sub_layout.setContentsMargins(14, 12, 14, 12)

        # Floating popup alerts master toggle
        self.chk_popup_enabled = QCheckBox(self.loc.tr("enable_popup_alerts"))
        self.chk_popup_enabled.setChecked(self.settings.get("popup_notifications_enabled", True))
        self.chk_popup_enabled.toggled.connect(self._on_popup_enabled_toggled)
        popup_sub_layout.addWidget(self.chk_popup_enabled)

        # Alert Display Style dropdown (side_popup, center_overlay, both)
        self.lbl_alert_mode = QLabel(self.loc.tr("alert_display_mode"))
        self.combo_alert_mode = QComboBox()
        self.combo_alert_mode.setObjectName("accentComboBox")
        self.combo_alert_mode.addItem(self.loc.tr("alert_mode_side"), "side_popup")
        self.combo_alert_mode.addItem(self.loc.tr("alert_mode_center"), "center_overlay")
        self.combo_alert_mode.addItem(self.loc.tr("alert_mode_both"), "both")
        curr_mode = self.settings.get("alert_display_mode", "side_popup")
        idx = self.combo_alert_mode.findData(curr_mode)
        if idx >= 0:
            self.combo_alert_mode.setCurrentIndex(idx)
        self.combo_alert_mode.currentIndexChanged.connect(
            lambda: self.settings.set("alert_display_mode", self.combo_alert_mode.currentData())
        )
        popup_sub_layout.addWidget(FieldPairRow(self.lbl_alert_mode, self.combo_alert_mode))

        # Popup Duration spinbox
        self.lbl_popup_duration = QLabel(self.loc.tr("popup_duration"))
        self.spin_popup_duration = QSpinBox()
        self.spin_popup_duration.setRange(2, 30)
        self.spin_popup_duration.setSuffix(f" {self.loc.tr('unit_seconds')}")
        self.spin_popup_duration.setValue(to_int(self.settings.get("popup_duration", 5), 5))
        self.spin_popup_duration.valueChanged.connect(self._on_popup_duration_changed)

        # Legacy alias for test compatibility
        self.spin_duration = self.spin_popup_duration

        # Preview alert style button
        btn_style = (
            "QPushButton { "
            "  font-size: 12px; font-weight: 600; padding: 5px 14px; border-radius: 6px; "
            "  background-color: rgba(59, 130, 246, 0.15); color: #3B82F6; border: 1px solid rgba(59, 130, 246, 0.3); "
            "} "
            "QPushButton:hover { "
            "  background-color: rgba(59, 130, 246, 0.25); "
            "}"
        )
        self.btn_preview_alert_style = QPushButton(f"🔔 {self.loc.tr('preview_popup_btn')}")
        self.btn_preview_alert_style.setStyleSheet(btn_style)
        self.btn_preview_alert_style.clicked.connect(self._preview_selected_alert_style)
        popup_sub_layout.addWidget(FieldPairRow(self.lbl_popup_duration, self.spin_popup_duration, extra_widget=self.btn_preview_alert_style))

        layout.addWidget(self.sub_card_popup)
        self._sync_popup_controls_state()

        self.content_layout.addWidget(card)

    def _build_notifications_card(self):
        card = QFrame()
        card.setProperty("class", "CardWidget")
        layout = QVBoxLayout(card)
        layout.setSpacing(12)

        self.lbl_sec_notif = QLabel(self.loc.tr("notification_settings"))
        self.lbl_sec_notif.setObjectName("sectionHeader")
        layout.addWidget(self.lbl_sec_notif)

        self.chk_notif_global = QCheckBox(self.loc.tr("enable_notifications"))
        self.chk_notif_global.setChecked(self.settings.get("notifications_enabled", True))
        self.chk_notif_global.toggled.connect(self._on_global_notifications_toggled)
        layout.addWidget(self.chk_notif_global)

        self.chk_sound = QCheckBox(self.loc.tr("enable_sound"))
        self.chk_sound.setChecked(self.settings.get("sound_enabled", True))
        self.chk_sound.toggled.connect(lambda v: self.settings.set("sound_enabled", v))
        layout.addWidget(self.chk_sound)

        # In-app alert banner
        self.chk_in_app = QCheckBox(self.loc.tr("show_in_app_alerts"))
        self.chk_in_app.setChecked(self.settings.get("show_in_app_alerts", True))
        self.chk_in_app.toggled.connect(lambda v: self.settings.set("show_in_app_alerts", v))
        layout.addWidget(self.chk_in_app)

        self.lbl_cooldown = QLabel(self.loc.tr("cooldown_period"))
        self.spin_cooldown = QSpinBox()
        self.spin_cooldown.setRange(1, 120)
        self.spin_cooldown.setSuffix(f" {self.loc.tr('minutes')}")
        self.spin_cooldown.setValue(max(1, to_int(self.settings.get("cooldown_period", 300), 300) // 60))
        self.spin_cooldown.valueChanged.connect(lambda v: self.settings.set("cooldown_period", v * 60))
        layout.addWidget(FieldPairRow(self.lbl_cooldown, self.spin_cooldown))

        # Always show tray notification
        self.chk_always_tray = QCheckBox(self.loc.tr("always_show_tray_notifications"))
        self.chk_always_tray.setChecked(self.settings.get("always_show_tray_notifications", False))
        self.chk_always_tray.toggled.connect(lambda v: self.settings.set("always_show_tray_notifications", v))
        layout.addWidget(self.chk_always_tray)

        # Per-type toggles
        self.lbl_types = QLabel(self.loc.tr("notification_types"))
        self.lbl_types.setObjectName("subText")
        layout.addWidget(self.lbl_types)

        types_grid = QGridLayout()
        types_grid.setSpacing(8)
        type_defs = [
            ("notify_low_battery", "notify_low_battery"),
            ("notify_very_low_battery", "notify_very_low_battery"),
            ("notify_critical_battery", "notify_critical_battery"),
            ("notify_charging_reached", "notify_charging_reached"),
            ("notify_fully_charged", "notify_fully_charged"),
            ("notify_charger_connected", "notify_charger_connected"),
            ("notify_charger_disconnected", "notify_charger_disconnected"),
            ("notify_startup", "notify_startup"),
        ]
        for index, (setting_key, label_key) in enumerate(type_defs):
            chk = QCheckBox(self.loc.tr(label_key))
            chk.setChecked(self.settings.get(setting_key, True))
            chk.toggled.connect(lambda v, k=setting_key: self.settings.set(k, v))
            self.type_checkboxes[label_key] = chk
            types_grid.addWidget(chk, index // 2, index % 2)
        layout.addLayout(types_grid)

        # Quiet hours
        self.chk_quiet = QCheckBox(self.loc.tr("enable_quiet_hours"))
        self.chk_quiet.setChecked(self.settings.get("quiet_hours_enabled", False))
        self.chk_quiet.toggled.connect(self._on_quiet_hours_toggled)
        layout.addWidget(self.chk_quiet)

        # Quiet hours: each "from / to" pair keeps its own soft frame
        self.lbl_quiet_from = QLabel(self.loc.tr("quiet_hours_from"))
        self.time_quiet_start = QTimeEdit()
        self.time_quiet_start.setDisplayFormat("HH:mm")
        self.time_quiet_start.setTime(self._parse_time(self.settings.get("quiet_hours_start", "22:00")))
        self.time_quiet_start.timeChanged.connect(
            lambda t: self.settings.set("quiet_hours_start", t.toString("HH:mm"))
        )
        self.lbl_quiet_to = QLabel(self.loc.tr("quiet_hours_to"))
        self.time_quiet_end = QTimeEdit()
        self.time_quiet_end.setDisplayFormat("HH:mm")
        self.time_quiet_end.setTime(self._parse_time(self.settings.get("quiet_hours_end", "07:00")))
        self.time_quiet_end.timeChanged.connect(
            lambda t: self.settings.set("quiet_hours_end", t.toString("HH:mm"))
        )
        layout.addWidget(FieldPairRow(self.lbl_quiet_from, self.time_quiet_start))
        layout.addWidget(FieldPairRow(self.lbl_quiet_to, self.time_quiet_end))

        self.chk_critical_quiet = QCheckBox(self.loc.tr("allow_critical_quiet"))
        self.chk_critical_quiet.setChecked(self.settings.get("allow_critical_in_quiet_hours", True))
        self.chk_critical_quiet.toggled.connect(
            lambda v: self.settings.set("allow_critical_in_quiet_hours", v)
        )
        self.chk_critical_quiet.setEnabled(self.chk_quiet.isChecked())
        layout.addWidget(self.chk_critical_quiet)

        self.chk_low_quiet = QCheckBox(self.loc.tr("allow_low_battery_in_quiet_hours"))
        self.chk_low_quiet.setChecked(self.settings.get("allow_low_battery_in_quiet_hours", False))
        self.chk_low_quiet.toggled.connect(
            lambda v: self.settings.set("allow_low_battery_in_quiet_hours", v)
        )
        quiet_on = self.chk_quiet.isChecked()
        self.time_quiet_start.setEnabled(quiet_on)
        self.time_quiet_end.setEnabled(quiet_on)
        self.chk_low_quiet.setEnabled(quiet_on)
        layout.addWidget(self.chk_low_quiet)

        self.btn_test_notif = QPushButton(self.loc.tr("test_notification"))
        self.btn_test_notif.setProperty("class", "secondary-btn")
        layout.addWidget(self.btn_test_notif)

        self.content_layout.addWidget(card)

    def _populate_repeat_intervals(self):
        self.combo_repeat_interval.blockSignals(True)
        self.combo_repeat_interval.clear()
        for secs, key in self._INTERVAL_MAP:
            self.combo_repeat_interval.addItem(self.loc.tr(key), secs)
        cur = to_int(self.settings.get("repeat_alert_interval", 300), 300)
        idx = self.combo_repeat_interval.findData(cur)
        if idx >= 0:
            self.combo_repeat_interval.setCurrentIndex(idx)
        else:
            closest_idx = 0
            min_diff = float("inf")
            for i, (secs, _) in enumerate(self._INTERVAL_MAP):
                diff = abs(secs - cur)
                if diff < min_diff:
                    min_diff = diff
                    closest_idx = i
            self.combo_repeat_interval.setCurrentIndex(closest_idx)
        self.combo_repeat_interval.blockSignals(False)

    def _populate_repeat_max_counts(self):
        self.combo_repeat_max.blockSignals(True)
        self.combo_repeat_max.clear()
        for count, key in self._COUNT_MAP:
            self.combo_repeat_max.addItem(self.loc.tr(key), count)
        cur = to_int(self.settings.get("repeat_alert_max_count", 12), 12)
        idx = self.combo_repeat_max.findData(cur)
        if idx >= 0:
            self.combo_repeat_max.setCurrentIndex(idx)
        else:
            closest_idx = 0
            min_diff = float("inf")
            for i, (count, _) in enumerate(self._COUNT_MAP):
                diff = abs(count - cur)
                if diff < min_diff:
                    min_diff = diff
                    closest_idx = i
            self.combo_repeat_max.setCurrentIndex(closest_idx)
        self.combo_repeat_max.blockSignals(False)

    def _on_repeat_mode_changed(self, key: str):
        is_repeat = (key == "repeat")
        self.settings.set("repeat_alerts_enabled", is_repeat)
        self.chk_repeat.blockSignals(True)
        self.chk_repeat.setChecked(is_repeat)
        self.chk_repeat.blockSignals(False)
        self.sub_card_repeat.setVisible(is_repeat)
        self.chk_repeat_charging.setEnabled(is_repeat)
        self.chk_repeat_discharging.setEnabled(is_repeat)
        self.spin_repeat_interval.setEnabled(is_repeat)
        self.combo_repeat_unit.setEnabled(is_repeat)
        self.spin_repeat_max.setEnabled(is_repeat)

    def _on_repeat_interval_combo_changed(self):
        secs = self.combo_repeat_interval.currentData()
        if secs is not None:
            self.settings.set("repeat_alert_interval", int(secs))
            self._update_repeat_interval_ui(int(secs))

    def _on_repeat_max_combo_changed(self):
        count = self.combo_repeat_max.currentData()
        if count is not None:
            self.settings.set("repeat_alert_max_count", int(count))
            self.spin_repeat_max.setValue(int(count))

    def _sync_popup_controls_state(self):
        """Keep popup controls in visual and operational harmony with delivery mode."""
        delivery_key = self.seg_delivery_mode.current_key()
        has_custom = delivery_key in ("custom_window", "both")
        popup_enabled = bool(self.settings.get("popup_notifications_enabled", True))

        self.sub_card_popup.setVisible(has_custom)
        self.chk_popup_enabled.setEnabled(has_custom)

        # Sub-controls are enabled only when custom window delivery is active AND popup is enabled
        sub_enabled = has_custom and popup_enabled
        self.lbl_alert_mode.setEnabled(sub_enabled)
        self.combo_alert_mode.setEnabled(sub_enabled)
        self.lbl_popup_duration.setEnabled(sub_enabled)
        self.spin_popup_duration.setEnabled(sub_enabled)
        self.btn_preview_alert_style.setEnabled(sub_enabled)

    def _on_delivery_mode_changed(self, key: str):
        self.settings.set("notification_delivery_mode", key)
        if key in ("custom_window", "both"):
            if not self.settings.get("popup_notifications_enabled", False):
                self.settings.set("popup_notifications_enabled", True)
                self.chk_popup_enabled.blockSignals(True)
                self.chk_popup_enabled.setChecked(True)
                self.chk_popup_enabled.blockSignals(False)
        self._sync_popup_controls_state()

    def _on_popup_enabled_toggled(self, checked: bool):
        self.settings.set("popup_notifications_enabled", checked)
        self._sync_popup_controls_state()

    def _on_popup_duration_changed(self, value: int):
        self.settings.set("popup_duration", value)
        self.settings.set("notification_duration", value)

    def _preview_selected_alert_style(self):
        curr = self
        while curr is not None and not hasattr(curr, "preview_alert_style"):
            curr = curr.parent()
        if curr is not None and hasattr(curr, "preview_alert_style"):
            curr.preview_alert_style()
        else:
            mgr = self._get_notif_mgr()
            if mgr is not None:
                mgr.preview_threshold_alert(NotificationType.LOW_BATTERY.value, 20)

    def _update_repeat_interval_ui(self, seconds: int):
        self.spin_repeat_interval.blockSignals(True)
        self.combo_repeat_unit.blockSignals(True)
        if seconds < 60 or seconds % 60 != 0:
            self.combo_repeat_unit.setCurrentIndex(1)  # sec
            self.spin_repeat_interval.setRange(5, 3600)
            self.spin_repeat_interval.setValue(max(5, seconds))
        else:
            self.combo_repeat_unit.setCurrentIndex(0)  # min
            self.spin_repeat_interval.setRange(1, 60)
            self.spin_repeat_interval.setValue(max(1, seconds // 60))
        self.spin_repeat_interval.blockSignals(False)
        self.combo_repeat_unit.blockSignals(False)

    def _on_repeat_interval_changed(self, value: int):
        unit = self.combo_repeat_unit.currentData()
        seconds = value * 60 if unit == "min" else value
        self.settings.set("repeat_alert_interval", max(5, seconds))
        idx = self.combo_repeat_interval.findData(seconds)
        if idx >= 0:
            self.combo_repeat_interval.blockSignals(True)
            self.combo_repeat_interval.setCurrentIndex(idx)
            self.combo_repeat_interval.blockSignals(False)

    def _on_repeat_unit_changed(self):
        unit = self.combo_repeat_unit.currentData()
        current_val = self.spin_repeat_interval.value()
        self.spin_repeat_interval.blockSignals(True)
        if unit == "min":
            self.spin_repeat_interval.setRange(1, 60)
            self.spin_repeat_interval.setValue(max(1, current_val // 60 if current_val >= 60 else 1))
        else:
            self.spin_repeat_interval.setRange(5, 3600)
            self.spin_repeat_interval.setValue(max(5, current_val * 60 if current_val < 60 else current_val))
        self.spin_repeat_interval.blockSignals(False)
        self._on_repeat_interval_changed(self.spin_repeat_interval.value())

    @staticmethod
    def _parse_time(value: str) -> QTime:
        """Safely parse a 'HH:MM' setting into a QTime."""
        t = QTime.fromString(str(value), "HH:mm")
        return t if t.isValid() else QTime(22, 0)

    def _repeat_max_value(self) -> int:
        """Current repetition budget, clamped to the spin-box range."""
        return min(99, max(0, to_int(self.settings.get("repeat_alert_max_count", 12), 12)))

    def _on_global_notifications_toggled(self, checked: bool):
        self.settings.set("notifications_enabled", checked)

    def _on_quiet_hours_toggled(self, checked: bool):
        self.settings.set("quiet_hours_enabled", checked)
        self.time_quiet_start.setEnabled(checked)
        self.time_quiet_end.setEnabled(checked)
        self.chk_critical_quiet.setEnabled(checked)
        self.chk_low_quiet.setEnabled(checked)

    def _on_repeat_alerts_toggled(self, checked: bool):
        """Enable/disable repeating alerts until the charger state changes."""
        self.settings.set("repeat_alerts_enabled", checked)
        self.seg_repeat_mode.set_current_key("repeat" if checked else "once")
        self.sub_card_repeat.setVisible(checked)
        self.chk_repeat_charging.setEnabled(checked)
        self.chk_repeat_discharging.setEnabled(checked)
        self.spin_repeat_interval.setEnabled(checked)
        self.combo_repeat_unit.setEnabled(checked)
        self.spin_repeat_max.setEnabled(checked)



    def _build_appearance_card(self):
        card = QFrame()
        card.setProperty("class", "CardWidget")
        layout = QVBoxLayout(card)
        layout.setSpacing(12)

        self.lbl_sec_appear = QLabel(self.loc.tr("appearance_settings"))
        self.lbl_sec_appear.setObjectName("sectionHeader")
        layout.addWidget(self.lbl_sec_appear)

        self.lbl_theme = QLabel(self.loc.tr("theme"))
        self.combo_theme = QComboBox()
        self.combo_theme.addItem(self.loc.tr("theme_system"), "system")
        self.combo_theme.addItem(self.loc.tr("theme_dark"), "dark")
        self.combo_theme.addItem(self.loc.tr("theme_light"), "light")
        idx = self.combo_theme.findData(self.settings.get("theme", "system"))
        if idx >= 0:
            self.combo_theme.setCurrentIndex(idx)
        self.combo_theme.currentIndexChanged.connect(
            lambda: self.settings.set("theme", self.combo_theme.currentData())
        )
        layout.addWidget(FieldPairRow(self.lbl_theme, self.combo_theme))

        self.lbl_accent = QLabel(self.loc.tr("accent_color"))
        self.btn_accent = QPushButton(self.settings.get("accent_color", "#2563EB"))
        self.btn_accent.setFixedWidth(110)
        self._apply_accent_preview()
        self.btn_accent.clicked.connect(self._on_choose_accent)
        layout.addWidget(FieldPairRow(self.lbl_accent, self.btn_accent))

        self.lbl_lang = QLabel(self.loc.tr("language"))
        self.combo_lang = QComboBox()
        self.combo_lang.addItem("العربية", "ar")
        self.combo_lang.addItem("English", "en")
        l_idx = self.combo_lang.findData(self.settings.get("language", "ar"))
        if l_idx >= 0:
            self.combo_lang.setCurrentIndex(l_idx)
        self.combo_lang.currentIndexChanged.connect(self._on_language_changed)
        layout.addWidget(FieldPairRow(self.lbl_lang, self.combo_lang))

        self.content_layout.addWidget(card)

    def _apply_accent_preview(self):
        raw = str(self.settings.get("accent_color") or "#2563EB").strip()
        color = raw.upper() if QColor(raw).isValid() else "#2563EB"
        self.btn_accent.setStyleSheet(
            f"background-color: {color}; color: #FFFFFF; border: none; "
            f"border-radius: 6px; padding: 6px 10px; font-weight: 600;"
        )
        self.btn_accent.setText(color)

    def _on_choose_accent(self):
        current = QColor(self.settings.get("accent_color", "#2563EB"))
        chosen = QColorDialog.getColor(current, self, self.loc.tr("accent_color"))
        if chosen.isValid():
            self.settings.set("accent_color", chosen.name().upper())
            self._apply_accent_preview()

    def _on_language_changed(self):
        new_lang = self.combo_lang.currentData()
        self.settings.set("language", new_lang)
        self.loc.set_language(new_lang)


    def _build_advanced_card(self):
        card = QFrame()
        card.setProperty("class", "CardWidget")
        layout = QVBoxLayout(card)
        layout.setSpacing(12)

        self.lbl_sec_adv = QLabel(self.loc.tr("advanced_settings"))
        self.lbl_sec_adv.setObjectName("sectionHeader")
        layout.addWidget(self.lbl_sec_adv)

        self.chk_logging = QCheckBox(self.loc.tr("logging_enabled"))
        self.chk_logging.setChecked(self.settings.get("logging_enabled", True))
        self.chk_logging.toggled.connect(lambda v: self.settings.set("logging_enabled", v))
        layout.addWidget(self.chk_logging)

        self.chk_debug = QCheckBox(self.loc.tr("debug_mode"))
        self.chk_debug.setChecked(self.settings.get("debug_mode", False))
        self.chk_debug.toggled.connect(lambda v: self.settings.set("debug_mode", v))
        layout.addWidget(self.chk_debug)

        self.chk_protection = QCheckBox(self.loc.tr("battery_protection_reminder"))
        self.chk_protection.setChecked(self.settings.get("battery_protection_reminder", True))
        self.chk_protection.toggled.connect(
            lambda v: self.settings.set("battery_protection_reminder", v)
        )
        layout.addWidget(self.chk_protection)

        self.btn_reset = QPushButton(self.loc.tr("reset_settings"))
        self.btn_reset.setProperty("class", "secondary-btn")
        self.btn_reset.clicked.connect(self._on_reset_settings)
        layout.addWidget(self.btn_reset)

        self.content_layout.addWidget(card)

    def _on_startup_toggled(self, checked: bool):
        if checked:
            StartupManager.enable_startup()
        else:
            StartupManager.disable_startup()
        self.settings.set("start_with_windows", checked)

    def _on_reset_settings(self):
        reply = QMessageBox.question(
            self,
            self.loc.tr("reset_settings"),
            self.loc.tr("confirm_reset"),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.settings.reset_to_defaults()
            self.sync_from_settings()
            QMessageBox.information(self, self.loc.tr("reset_settings"), self.loc.tr("reset_done"))

    def sync_from_settings(self):
        """Refresh all widgets after external setting changes (e.g. reset)."""
        self._preview_timer.stop()
        self._pending_preview = None
        spins = (
            self.spin_interval, self.spin_low, self.spin_very_low, self.spin_crit,
            self.spin_charge_thresh, self.spin_full_thresh, self.spin_popup_duration,
            self.spin_cooldown,
        )
        for spin in spins:
            spin.blockSignals(True)
        self.spin_interval.setValue(to_int(self.settings.get("monitoring_interval", 10), 10))
        self.spin_low.setValue(to_int(self.settings.get("low_battery_threshold", 20), 20))
        self.spin_very_low.setValue(to_int(self.settings.get("very_low_threshold", 10), 10))
        self.spin_crit.setValue(to_int(self.settings.get("critical_threshold", 5), 5))
        self.spin_charge_thresh.setValue(to_int(self.settings.get("charging_threshold", 80), 80))
        self.spin_full_thresh.setValue(to_int(self.settings.get("full_charge_threshold", 100), 100))

        # Repeat settings (Image 1)
        repeat_enabled = bool(self.settings.get("repeat_alerts_enabled", False))
        self.chk_repeat.setChecked(repeat_enabled)
        self.seg_repeat_mode.set_current_key("repeat" if repeat_enabled else "once")
        self.sub_card_repeat.setVisible(repeat_enabled)
        self._populate_repeat_intervals()
        self._populate_repeat_max_counts()
        self.chk_repeat_charging.setChecked(self.settings.get("repeat_charging_alert", True))
        self.chk_repeat_charging.setEnabled(repeat_enabled)
        self.chk_repeat_discharging.setChecked(self.settings.get("repeat_discharging_alert", True))
        self.chk_repeat_discharging.setEnabled(repeat_enabled)
        self._update_repeat_interval_ui(to_int(self.settings.get("repeat_alert_interval", 300), 300))
        self.spin_repeat_interval.setEnabled(repeat_enabled)
        self.combo_repeat_unit.setEnabled(repeat_enabled)
        self.spin_repeat_max.setValue(self._repeat_max_value())
        self.spin_repeat_max.setEnabled(repeat_enabled)

        # Popup display settings (Image 2 + Plan)
        delivery_mode = self.settings.get("notification_delivery_mode", "both")
        self.seg_delivery_mode.set_current_key(delivery_mode)
        popup_enabled = bool(self.settings.get("popup_notifications_enabled", True))
        self.chk_popup_enabled.blockSignals(True)
        self.chk_popup_enabled.setChecked(popup_enabled)
        self.chk_popup_enabled.blockSignals(False)

        alert_mode = self.settings.get("alert_display_mode", "side_popup")
        idx_alert = self.combo_alert_mode.findData(alert_mode)
        if idx_alert >= 0:
            self.combo_alert_mode.setCurrentIndex(idx_alert)
        self.spin_popup_duration.setValue(to_int(self.settings.get("popup_duration", 5), 5))
        self._sync_popup_controls_state()

        # Notifications card
        self.chk_notif_global.setChecked(self.settings.get("notifications_enabled", True))
        self.chk_sound.setChecked(self.settings.get("sound_enabled", True))
        self.chk_in_app.setChecked(self.settings.get("show_in_app_alerts", True))
        self.spin_cooldown.setValue(max(1, to_int(self.settings.get("cooldown_period", 300), 300) // 60))
        self.chk_always_tray.setChecked(self.settings.get("always_show_tray_notifications", False))
        quiet_on = bool(self.settings.get("quiet_hours_enabled", False))
        self.chk_quiet.setChecked(quiet_on)
        self.time_quiet_start.setTime(self._parse_time(self.settings.get("quiet_hours_start", "22:00")))
        self.time_quiet_end.setTime(self._parse_time(self.settings.get("quiet_hours_end", "07:00")))
        self.time_quiet_start.setEnabled(quiet_on)
        self.time_quiet_end.setEnabled(quiet_on)
        self.chk_close_tray.setChecked(self.settings.get("close_to_tray", True))
        self.chk_min_tray.setChecked(self.settings.get("minimize_to_tray", True))
        self.chk_start_min.setChecked(self.settings.get("start_minimized", False))
        self.chk_splash.setChecked(self.settings.get("show_splash", True))
        self.chk_critical_quiet.setChecked(self.settings.get("allow_critical_in_quiet_hours", True))
        self.chk_critical_quiet.setEnabled(quiet_on)
        self.chk_low_quiet.setChecked(self.settings.get("allow_low_battery_in_quiet_hours", False))
        self.chk_low_quiet.setEnabled(quiet_on)
        self.chk_logging.setChecked(self.settings.get("logging_enabled", True))
        self.chk_debug.setChecked(self.settings.get("debug_mode", False))
        self.chk_protection.setChecked(self.settings.get("battery_protection_reminder", True))
        for label_key, chk in self.type_checkboxes.items():
            chk.setChecked(self.settings.get(label_key, True))
        # Keep the "start with Windows" checkbox aligned with the stored value
        # (toggling the box is what keeps the registry entry in sync).
        startup_enabled = bool(self.settings.get("start_with_windows", False))
        if self.chk_startup.isChecked() != startup_enabled:
            self.chk_startup.setChecked(startup_enabled)
        # Dropdowns were skipped before, so a reset left them on the old value.
        theme_idx = self.combo_theme.findData(self.settings.get("theme", "system"))
        if theme_idx >= 0:
            self.combo_theme.setCurrentIndex(theme_idx)
        lang_idx = self.combo_lang.findData(self.settings.get("language", "ar"))
        if lang_idx >= 0:
            self.combo_lang.setCurrentIndex(lang_idx)
        self._apply_accent_preview()
        for spin in spins:
            spin.blockSignals(False)


    def retranslate_ui(self):
        """Retranslate all visible labels after a language change."""
        self.title_label.setText(self.loc.tr("settings"))
        self.lbl_sec_general.setText(self.loc.tr("general_settings"))
        self.chk_startup.setText(self.loc.tr("start_with_windows"))
        self.chk_start_min.setText(self.loc.tr("start_minimized"))
        self.chk_min_tray.setText(self.loc.tr("minimize_to_tray"))
        self.chk_close_tray.setText(self.loc.tr("close_to_tray"))
        self.chk_splash.setText(self.loc.tr("show_splash"))
        self.lbl_interval.setText(self.loc.tr("monitoring_interval"))
        self.spin_interval.setSuffix(f" {self.loc.tr('seconds')}")

        self.lbl_sec_thresh.setText(self.loc.tr("threshold_settings"))
        self.lbl_low.setText(self.loc.tr("low_threshold"))
        self.lbl_very_low.setText(self.loc.tr("very_low_threshold"))
        self.lbl_crit.setText(self.loc.tr("critical_threshold"))
        self.lbl_charge_thresh.setText(self.loc.tr("charging_threshold"))
        self.lbl_full_thresh.setText(self.loc.tr("full_charge_threshold"))

        preview_txt = f"🔔 {self.loc.tr('preview_alert')}"
        preview_tip = self.loc.tr("preview_alert_tooltip")
        for btn in (
            getattr(self, "btn_preview_low", None),
            getattr(self, "btn_preview_very_low", None),
            getattr(self, "btn_preview_crit", None),
            getattr(self, "btn_preview_charge", None),
            getattr(self, "btn_preview_full", None),
        ):
            if btn is not None:
                btn.setText(preview_txt)
                btn.setToolTip(preview_tip)

        # Image 1 Repeat Card
        self.lbl_sec_repeat.setText(self.loc.tr("alert_repeat_section_title"))
        self.lbl_trigger_mode.setText(self.loc.tr("alert_trigger_mode_label"))
        self.seg_repeat_mode.set_item_text("once", self.loc.tr("alert_trigger_once"))
        self.seg_repeat_mode.set_item_text("repeat", self.loc.tr("alert_trigger_repeat"))
        self.lbl_repeat_interval.setText(self.loc.tr("repeat_interval_label"))
        self.lbl_repeat_max.setText(self.loc.tr("repeat_count_limit_label"))
        self.chk_repeat.setText(self.loc.tr("repeat_alerts_enabled"))
        self.chk_repeat_charging.setText(self.loc.tr("repeat_charging_alert"))
        self.chk_repeat_discharging.setText(self.loc.tr("repeat_discharging_alert"))
        self.combo_repeat_unit.setItemText(0, self.loc.tr("unit_minutes"))
        self.combo_repeat_unit.setItemText(1, self.loc.tr("unit_seconds"))
        self.spin_repeat_max.setSpecialValueText(self.loc.tr("unlimited"))
        self._populate_repeat_intervals()
        self._populate_repeat_max_counts()

        # Image 2 Popup Card
        self.lbl_sec_popup.setText(self.loc.tr("popup_notification_type_title"))
        self.lbl_popup_sub.setText(self.loc.tr("popup_notification_type_subtitle"))
        self.lbl_delivery_method.setText(self.loc.tr("popup_display_method_label"))
        self.seg_delivery_mode.set_item_text("custom_window", self.loc.tr("delivery_custom_window"))
        self.seg_delivery_mode.set_item_text("windows_native", self.loc.tr("delivery_windows_native"))
        self.seg_delivery_mode.set_item_text("both", self.loc.tr("delivery_both"))
        self.chk_popup_enabled.setText(self.loc.tr("enable_popup_alerts"))
        self.lbl_alert_mode.setText(self.loc.tr("alert_display_mode"))
        self.combo_alert_mode.setItemText(0, self.loc.tr("alert_mode_side"))
        self.combo_alert_mode.setItemText(1, self.loc.tr("alert_mode_center"))
        self.combo_alert_mode.setItemText(2, self.loc.tr("alert_mode_both"))
        self.lbl_popup_duration.setText(self.loc.tr("popup_duration"))
        self.spin_popup_duration.setSuffix(f" {self.loc.tr('unit_seconds')}")
        self.btn_preview_alert_style.setText(f"🔔 {self.loc.tr('preview_popup_btn')}")
        self._sync_popup_controls_state()

        # Notifications card
        self.lbl_sec_notif.setText(self.loc.tr("notification_settings"))
        self.chk_notif_global.setText(self.loc.tr("enable_notifications"))
        self.chk_sound.setText(self.loc.tr("enable_sound"))
        self.chk_in_app.setText(self.loc.tr("show_in_app_alerts"))
        self.lbl_cooldown.setText(self.loc.tr("cooldown_period"))
        self.spin_cooldown.setSuffix(f" {self.loc.tr('minutes')}")
        self.chk_always_tray.setText(self.loc.tr("always_show_tray_notifications"))
        self.lbl_types.setText(self.loc.tr("notification_types"))
        for label_key, chk in self.type_checkboxes.items():
            chk.setText(self.loc.tr(label_key))
        self.chk_quiet.setText(self.loc.tr("enable_quiet_hours"))
        self.lbl_quiet_from.setText(self.loc.tr("quiet_hours_from"))
        self.lbl_quiet_to.setText(self.loc.tr("quiet_hours_to"))
        self.chk_critical_quiet.setText(self.loc.tr("allow_critical_quiet"))
        self.chk_low_quiet.setText(self.loc.tr("allow_low_battery_in_quiet_hours"))
        self.btn_test_notif.setText(self.loc.tr("test_notification"))

        self.lbl_sec_appear.setText(self.loc.tr("appearance_settings"))
        self.lbl_theme.setText(self.loc.tr("theme"))
        # Dropdown entries are localized text too, so they must follow the language
        self.combo_theme.setItemText(0, self.loc.tr("theme_system"))
        self.combo_theme.setItemText(1, self.loc.tr("theme_dark"))
        self.combo_theme.setItemText(2, self.loc.tr("theme_light"))
        self.lbl_accent.setText(self.loc.tr("accent_color"))
        self.lbl_lang.setText(self.loc.tr("language"))

        self.lbl_sec_adv.setText(self.loc.tr("advanced_settings"))
        self.chk_logging.setText(self.loc.tr("logging_enabled"))
        self.chk_debug.setText(self.loc.tr("debug_mode"))
        self.chk_protection.setText(self.loc.tr("battery_protection_reminder"))
        self.btn_reset.setText(self.loc.tr("reset_settings"))



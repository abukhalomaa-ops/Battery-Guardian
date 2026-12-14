"""
Battery History and Notification Logs View.
Includes history charts, telemetry table, and CSV export.

The database is never queried on the GUI thread: every refresh runs on a small
worker pool and only the finished result is applied to the widgets. Long ranges
are capped (newest rows for the table, an evenly spread envelope for the chart)
so that switching to this page stays instant even after months of logging.
"""
import time
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QComboBox,
    QTableWidget, QTableWidgetItem, QHeaderView, QFileDialog, QMessageBox,
    QTabWidget, QFrame, QAbstractItemView
)
from PyQt6.QtCore import Qt, QObject, QRunnable, QThreadPool, pyqtSignal

from core.localization_manager import LocalizationManager
from core.settings_manager import SettingsManager
from core.logger import get_logger
from database.database_manager import DatabaseManager
from ui.widgets.chart_widget import BatteryChartWidget

logger = get_logger()


class _HistorySignals(QObject):
    """Carries a worker result back to the GUI thread (queued connection)."""

    loaded = pyqtSignal(str, object, object, bool)   # filter, rows, notifs, ok


class _HistoryTask(QRunnable):
    """Runs the two history queries on the view's private thread pool."""

    def __init__(self, db: DatabaseManager, filter_range: str, row_limit: int,
                 signals: _HistorySignals):
        super().__init__()
        self._db = db
        self._filter_range = filter_range
        self._row_limit = row_limit
        self._signals = signals
        # The view keeps a reference until the result arrives, so the runnable
        # can never be garbage collected while it is still queued.
        self.setAutoDelete(False)

    def run(self):
        rows, notifs, ok = [], [], False
        try:
            rows = self._db.get_history(self._filter_range, limit=self._row_limit)
            notifs = self._db.get_notification_history(50)
            ok = True
        except Exception as e:              # a worker must never die silently
            logger.error(f"History query failed: {e}", exc_info=True)
        try:
            self._signals.loaded.emit(self._filter_range, rows, notifs, ok)
        except RuntimeError:
            pass                            # application is shutting down


class HistoryView(QWidget):
    # Rows fetched from the database per refresh (the newest ones).
    MAX_SOURCE_ROWS = 2000
    # Rows shown in the table and points drawn on the chart.
    MAX_TABLE_ROWS = 300
    MAX_CHART_POINTS = 300
    # A page that has been left untouched for this long is refreshed on entry.
    STALE_AFTER_S = 30.0

    def __init__(self, loc: LocalizationManager, settings: SettingsManager, db: DatabaseManager, parent=None):
        super().__init__(parent)
        self.loc = loc
        self.settings = settings
        self.db = db

        # Async loading state (results are applied on the GUI thread).
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(1)
        self._signals = _HistorySignals(self)
        self._signals.loaded.connect(self._on_history_loaded)
        self._active_tasks = []
        self._loading = False
        self._reload_when_done = False
        self._dirty = True
        self._last_load = 0.0

        self.init_ui()

    def init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(28, 24, 28, 24)
        main_layout.setSpacing(16)

        # Top Bar: Title & Controls
        top_bar = QHBoxLayout()
        self.title_label = QLabel(self.loc.tr("history_title"))
        self.title_label.setObjectName("sectionHeader")
        self.title_label.setStyleSheet("font-size: 22px; font-weight: 700;")
        top_bar.addWidget(self.title_label)
        top_bar.addStretch()

        # Filter combo
        self.filter_combo = QComboBox()
        self.filter_combo.addItem(self.loc.tr("filter_today"), "today")
        self.filter_combo.addItem(self.loc.tr("filter_24h"), "24h")
        self.filter_combo.addItem(self.loc.tr("filter_7d"), "7d")
        self.filter_combo.addItem(self.loc.tr("filter_30d"), "30d")
        self.filter_combo.currentIndexChanged.connect(self._on_filter_changed)
        top_bar.addWidget(self.filter_combo)

        # Export CSV Button
        self.export_btn = QPushButton(self.loc.tr("export_csv"))
        self.export_btn.setProperty("class", "secondary-btn")
        self.export_btn.clicked.connect(self.export_csv)
        top_bar.addWidget(self.export_btn)

        # Clear History Button
        self.clear_btn = QPushButton(self.loc.tr("clear"))
        self.clear_btn.setProperty("class", "secondary-btn")
        self.clear_btn.clicked.connect(self.clear_history)
        top_bar.addWidget(self.clear_btn)

        main_layout.addLayout(top_bar)

        # Tab widget for Chart/Table and Notifications
        self.tabs = QTabWidget()
        
        # Tab 1: Battery History (Chart + Table)
        tab_battery = QWidget()
        tab_battery_layout = QVBoxLayout(tab_battery)
        tab_battery_layout.setContentsMargins(0, 10, 0, 0)
        tab_battery_layout.setSpacing(12)

        # Chart frame
        chart_card = QFrame()
        chart_card.setProperty("class", "CardWidget")
        chart_layout = QVBoxLayout(chart_card)
        self.chart = BatteryChartWidget(self)
        self.chart.set_accent_color(self.settings.get("accent_color", "#3B82F6"))
        self.chart.set_placeholder_text(self.loc.tr("no_data"))
        chart_layout.addWidget(self.chart)
        tab_battery_layout.addWidget(chart_card)

        # Table
        self.table = QTableWidget()
        self.table.setColumnCount(4)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setHorizontalHeaderLabels([
            self.loc.tr("last_updated"),
            self.loc.tr("battery_level"),
            self.loc.tr("power_source"),
            self.loc.tr("battery_status")
        ])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        tab_battery_layout.addWidget(self.table)
        self.tabs.addTab(tab_battery, self.loc.tr("history"))

        # Tab 2: Notification Logs
        tab_notifs = QWidget()
        tab_notifs_layout = QVBoxLayout(tab_notifs)
        tab_notifs_layout.setContentsMargins(0, 10, 0, 0)
        self.notif_table = QTableWidget()
        self.notif_table.setColumnCount(4)
        self.notif_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.notif_table.setHorizontalHeaderLabels([
            self.loc.tr("last_updated"),
            self.loc.tr("battery_status"),
            self.loc.tr("col_title"),
            self.loc.tr("col_message")
        ])
        self.notif_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        tab_notifs_layout.addWidget(self.notif_table)
        self.tabs.addTab(tab_notifs, self.loc.tr("notifications_history"))

        main_layout.addWidget(self.tabs, stretch=1)
        self.load_data()

    # ------------------------------------------------------------------
    # Data loading (never blocks the GUI thread)
    # ------------------------------------------------------------------
    def _on_filter_changed(self, _index: int = 0):
        self.load_data()

    def load_data(self):
        """Request a fresh snapshot of the history (returns immediately).

        The queries run on a worker thread; the widgets are filled when the
        result arrives (see _on_history_loaded).
        """
        if self._loading:
            # A newer request always wins, so the page never shows stale rows.
            self._reload_when_done = True
            return

        filter_val = self.filter_combo.currentData() or "today"
        self._loading = True
        self._reload_when_done = False
        task = _HistoryTask(self.db, filter_val, self.MAX_SOURCE_ROWS, self._signals)
        self._active_tasks.append(task)
        self._pool.start(task)

    def mark_dirty(self):
        """New telemetry arrived: the next visit must reload instead of caching."""
        self._dirty = True

    def refresh_if_stale(self):
        """Reload only when something changed or the loaded data got old."""
        if self._dirty or (time.monotonic() - self._last_load) > self.STALE_AFTER_S:
            self.load_data()

    def _on_history_loaded(self, filter_range: str, rows, notifs, ok: bool):
        self._loading = False
        # The runnable is done: drop the reference that kept it alive.
        self._active_tasks = [t for t in self._active_tasks
                              if getattr(t, "_filter_range", None) != filter_range]

        current = self.filter_combo.currentData() or "today"
        if filter_range != current:
            # The filter changed while the query was running: ask again.
            self.load_data()
            return

        if ok:
            self._apply_rows(rows, notifs)
            self._last_load = time.monotonic()
            self._dirty = False

        if self._reload_when_done:
            self._reload_when_done = False
            self.load_data()

    def _apply_rows(self, rows, notifs):
        """Fill chart and tables from ready-made (plain) row dictionaries."""
        self.chart.set_data(self._downsample_for_chart(rows))

        # Battery history table: newest first, capped so the widget stays light.
        visible = rows[-self.MAX_TABLE_ROWS:] if len(rows) > self.MAX_TABLE_ROWS else rows
        self.table.setUpdatesEnabled(False)
        try:
            self.table.setRowCount(len(visible))
            for i, row in enumerate(reversed(visible)):  # Show newest on top
                self.table.setItem(i, 0, QTableWidgetItem(str(row["timestamp"])))
                self.table.setItem(i, 1, QTableWidgetItem(f"{row['percent']}%"))
                plugged_text = self.loc.tr("power_adapter") if row["power_plugged"] else self.loc.tr("battery_power")
                self.table.setItem(i, 2, QTableWidgetItem(plugged_text))
                self.table.setItem(i, 3, QTableWidgetItem(str(row["status"])))

            self.notif_table.setUpdatesEnabled(False)
            self.notif_table.setRowCount(len(notifs))
            for j, n in enumerate(notifs):
                self.notif_table.setItem(j, 0, QTableWidgetItem(str(n["timestamp"])))
                self.notif_table.setItem(j, 1, QTableWidgetItem(str(n["notification_type"])))
                self.notif_table.setItem(j, 2, QTableWidgetItem(str(n["title"])))
                self.notif_table.setItem(j, 3, QTableWidgetItem(str(n["message"])))
        finally:
            self.table.setUpdatesEnabled(True)
            self.notif_table.setUpdatesEnabled(True)

    def _downsample_for_chart(self, rows):
        """Reduce a long series to a small envelope that keeps every peak/dip.

        Each bucket contributes its lowest and highest sample (in time order),
        so a sudden drop or spike survives the reduction instead of being
        averaged away - while the painter only ever handles ~300 points.
        """
        total = len(rows)
        if total <= self.MAX_CHART_POINTS:
            return rows

        buckets = max(1, self.MAX_CHART_POINTS // 2)
        bucket_size = total / buckets
        reduced = []
        for index in range(buckets):
            start = int(index * bucket_size)
            end = total if index == buckets - 1 else max(start + 1, int((index + 1) * bucket_size))
            chunk = rows[start:end]
            if not chunk:
                continue
            values = [(row.get("percent") or 0) for row in chunk]
            lowest = values.index(min(values))
            highest = values.index(max(values))
            for position in sorted({lowest, highest}):
                reduced.append(chunk[position])
        logger.debug(f"History chart reduced from {total} to {len(reduced)} points.")
        return reduced

    def set_accent_color(self, hex_color: str):
        """Keep the chart line in sync when the accent color changes."""
        self.chart.set_accent_color(hex_color)

    def export_csv(self):
        """Export history to CSV file chosen by user."""
        file_path, _ = QFileDialog.getSaveFileName(
            self,
            self.loc.tr("export_dialog_title"),
            "battery_history.csv",
            self.loc.tr("csv_filter")
        )
        if file_path:
            ok = self.db.export_to_csv(file_path)
            if ok:
                QMessageBox.information(
                    self, self.loc.tr("export_csv"), self.loc.tr("msg_export_success"))
            else:
                QMessageBox.warning(
                    self, self.loc.tr("export_csv"), self.loc.tr("msg_export_failed"))

    def clear_history(self):
        """Confirm and clear records."""
        ret = QMessageBox.question(
            self,
            self.loc.tr("clear_history"),
            self.loc.tr("msg_confirm_clear"),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if ret == QMessageBox.StandardButton.Yes:
            self.db.clear_battery_history()
            self.db.clear_notification_history()
            self.load_data()

    def retranslate_ui(self):
        """Retranslate texts when language changes."""
        self.title_label.setText(self.loc.tr("history_title"))
        self.export_btn.setText(self.loc.tr("export_csv"))
        self.clear_btn.setText(self.loc.tr("clear"))
        self.tabs.setTabText(0, self.loc.tr("history"))
        self.tabs.setTabText(1, self.loc.tr("notifications_history"))
        self.table.setHorizontalHeaderLabels([
            self.loc.tr("last_updated"),
            self.loc.tr("battery_level"),
            self.loc.tr("power_source"),
            self.loc.tr("battery_status")
        ])
        self.notif_table.setHorizontalHeaderLabels([
            self.loc.tr("last_updated"),
            self.loc.tr("battery_status"),
            self.loc.tr("col_title"),
            self.loc.tr("col_message")
        ])
        self.filter_combo.setItemText(0, self.loc.tr("filter_today"))
        self.filter_combo.setItemText(1, self.loc.tr("filter_24h"))
        self.filter_combo.setItemText(2, self.loc.tr("filter_7d"))
        self.filter_combo.setItemText(3, self.loc.tr("filter_30d"))
        self.chart.set_placeholder_text(self.loc.tr("no_data"))
        self.mark_dirty()
        self.load_data()

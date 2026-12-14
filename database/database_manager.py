"""
Database manager for Battery Guardian.
Stores battery snapshots, statistics, and notification logs using SQLite.

Writes are coalesced and executed once the current GUI work is finished (a
zero-delay single-shot timer), so a SQLite commit - which costs tens of
milliseconds on a laptop disk - never lands in the middle of a click or a
repaint. Readers, exporters and "clear" actions flush the buffer first, so
"write then read" always sees the complete data set.
"""
import sqlite3
import csv
import threading
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple
from PyQt6.QtCore import QCoreApplication, QThread, QTimer
from utils.constants import DB_PATH
from core.logger import get_logger

logger = get_logger()

class DatabaseManager:
    # Columns every query relies on. Database files written by older versions may
    # miss some of them, and a missing column used to abort the whole init step.
    _BATTERY_COLUMNS = (
        ("timestamp", "DATETIME"),
        ("percent", "INTEGER"),
        ("power_plugged", "INTEGER"),
        ("status", "TEXT"),
        ("secs_left", "INTEGER"),
    )
    _NOTIFICATION_COLUMNS = (
        ("timestamp", "DATETIME"),
        ("notification_type", "TEXT"),
        ("title", "TEXT"),
        ("message", "TEXT"),
        ("percent", "INTEGER"),
    )

    # A concurrent write must never fail a query instantly.
    BUSY_TIMEOUT_MS = 5000
    # Delay before a queued insert is written (0 = as soon as the event loop is
    # free again, which is what merges a burst of samples into one commit).
    WRITE_DELAY_MS = 0

    def __init__(self, db_path: Path = DB_PATH):
        self.db_path = db_path
        # Inserts waiting to be written, guarded by a lock because a worker
        # thread may flush them while the GUI thread queues a new one.
        self._pending: List[Tuple[str, tuple]] = []
        self._pending_lock = threading.Lock()
        self._write_timer: Optional[QTimer] = None
        self._closed = False
        self._init_db()

    @contextmanager
    def _get_connection(self):
        if str(self.db_path) != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            # Wait a moment for a concurrent write instead of failing the query.
            conn.execute(f"PRAGMA busy_timeout = {self.BUSY_TIMEOUT_MS}")
            yield conn
        finally:
            conn.close()

    # ------------------------------------------------------------------
    # Coalesced writing (never inside the current click / repaint)
    # ------------------------------------------------------------------
    def _queue_write(self, sql: str, params: tuple):
        """Buffer one insert and make sure it is written on the next idle turn."""
        if self._closed:
            return
        with self._pending_lock:
            self._pending.append((sql, params))

        app = QCoreApplication.instance()
        if app is None:
            # No event loop at all (pure logic usage): write it right away.
            self.flush_pending()
            return

        if QThread.currentThread() != app.thread():
            # Called from a worker thread: the deferring timer belongs to the GUI
            # thread and must not be started from here, so write immediately.
            self.flush_pending()
            return

        if self._write_timer is None:
            self._write_timer = QTimer()
            self._write_timer.setSingleShot(True)
            self._write_timer.timeout.connect(self.flush_pending)
        if not self._write_timer.isActive():
            self._write_timer.start(self.WRITE_DELAY_MS)

    def flush_pending(self, timeout: Optional[float] = None) -> bool:
        """Write every buffered insert inside one transaction.

        Used by readers/exports (and on exit) so that a row logged a moment ago
        is always part of the result; a whole burst therefore costs a single
        connection and a single commit. Safe to call from any thread.
        """
        timer = self._write_timer
        app = QCoreApplication.instance()
        if (timer is not None and timer.isActive()
                and app is not None and QThread.currentThread() == app.thread()):
            timer.stop()

        with self._pending_lock:
            batch, self._pending = self._pending, []
        if not batch:
            return True

        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                for sql, params in batch:
                    cursor.execute(sql, params)
                conn.commit()
            return True
        except Exception as e:
            # The records are dropped rather than retried: telemetry must never
            # pile up (or block) because a disk/database is temporarily unusable,
            # and the failure itself is what belongs in the log.
            logger.error(f"Error writing {len(batch)} database record(s): {e}")
            return False

    def pending_write_count(self) -> int:
        """Number of inserts waiting for the next idle turn (diagnostics/tests)."""
        with self._pending_lock:
            return len(self._pending)

    def shutdown(self, timeout: float = 2.0):
        """Flush everything that is still buffered (safe to call twice)."""
        self.flush_pending(timeout)
        self._closed = True
        timer = self._write_timer
        self._write_timer = None
        if timer is not None:
            app = QCoreApplication.instance()
            if app is not None and QThread.currentThread() == app.thread():
                timer.stop()
                timer.deleteLater()

    @staticmethod
    def _migrate_legacy_tables_if_needed(cursor) -> None:
        """Migrate legacy tables that have obsolete NOT NULL columns such as 'ts'."""
        # 1. battery_history
        cursor.execute("PRAGMA table_info(battery_history)")
        b_cols = {row[1]: bool(row[3]) for row in cursor.fetchall()}
        if any(b_cols.get(c, False) for c in ("ts", "plugged", "state")):
            logger.info("Migrating legacy battery_history table...")
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS battery_history_new (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                    percent INTEGER NOT NULL,
                    power_plugged INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    secs_left INTEGER
                )
            """)
            has_ts = "ts" in b_cols
            has_plugged = "plugged" in b_cols
            has_state = "state" in b_cols
            has_power_plugged = "power_plugged" in b_cols
            has_status = "status" in b_cols
            has_timestamp = "timestamp" in b_cols

            ts_expr = "COALESCE(timestamp, datetime(ts, 'unixepoch'), CURRENT_TIMESTAMP)" if (has_timestamp and has_ts) else ("datetime(ts, 'unixepoch')" if has_ts else "CURRENT_TIMESTAMP")
            plugged_expr = "COALESCE(power_plugged, plugged, 0)" if (has_power_plugged and has_plugged) else ("plugged" if has_plugged else "power_plugged")
            status_expr = "COALESCE(status, state, 'unknown')" if (has_status and has_state) else ("state" if has_state else "status")

            cursor.execute(f"""
                INSERT INTO battery_history_new (id, timestamp, percent, power_plugged, status, secs_left)
                SELECT id, {ts_expr}, CAST(percent AS INTEGER), {plugged_expr}, {status_expr}, secs_left
                FROM battery_history
            """)
            cursor.execute("DROP TABLE battery_history")
            cursor.execute("ALTER TABLE battery_history_new RENAME TO battery_history")
            logger.info("battery_history table migration completed.")

        # 2. notification_history
        cursor.execute("PRAGMA table_info(notification_history)")
        n_cols = {row[1]: bool(row[3]) for row in cursor.fetchall()}
        if any(n_cols.get(c, False) for c in ("ts", "type")):
            logger.info("Migrating legacy notification_history table...")
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS notification_history_new (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                    notification_type TEXT NOT NULL,
                    title TEXT NOT NULL,
                    message TEXT NOT NULL,
                    percent INTEGER
                )
            """)
            has_ts = "ts" in n_cols
            has_type = "type" in n_cols
            has_notif_type = "notification_type" in n_cols
            has_timestamp = "timestamp" in n_cols

            ts_expr = "COALESCE(timestamp, datetime(ts, 'unixepoch'), CURRENT_TIMESTAMP)" if (has_timestamp and has_ts) else ("datetime(ts, 'unixepoch')" if has_ts else "CURRENT_TIMESTAMP")
            type_expr = "COALESCE(notification_type, type, 'general')" if (has_notif_type and has_type) else ("type" if has_type else "notification_type")

            cursor.execute(f"""
                INSERT INTO notification_history_new (id, timestamp, notification_type, title, message, percent)
                SELECT id, {ts_expr}, {type_expr}, title, message, CAST(percent AS INTEGER)
                FROM notification_history
            """)
            cursor.execute("DROP TABLE notification_history")
            cursor.execute("ALTER TABLE notification_history_new RENAME TO notification_history")
            logger.info("notification_history table migration completed.")

    @staticmethod
    def _ensure_columns(cursor, table: str, columns) -> None:
        """Add columns an older database file is missing (lossless upgrade).

        SQLite can only append columns, which is enough here: every column we may
        add is nullable, and old rows simply keep a NULL value.
        """
        cursor.execute(f"PRAGMA table_info({table})")
        existing = {row[1] for row in cursor.fetchall()}
        for name, column_type in columns:
            if name in existing:
                continue
            logger.warning(f"Upgrading '{table}': adding the missing column '{name}'.")
            cursor.execute(f"ALTER TABLE {table} ADD COLUMN {name} {column_type}")
            if name == "timestamp":
                # Rows written before the column existed have no timestamp at all,
                # so give them the current one instead of a NULL that breaks filters.
                cursor.execute(
                    f"UPDATE {table} SET timestamp = CURRENT_TIMESTAMP WHERE timestamp IS NULL"
                )

    def _init_db(self):
        """Create necessary tables if they do not exist."""
        try:
            if str(self.db_path) != ":memory:":
                Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(self.db_path, isolation_level=None)
            try:
                cursor = conn.cursor()
                cursor.execute("""
                    CREATE TABLE IF NOT EXISTS battery_history (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                        percent INTEGER NOT NULL,
                        power_plugged INTEGER NOT NULL,
                        status TEXT NOT NULL,
                        secs_left INTEGER
                    )
                """)
                cursor.execute("""
                    CREATE TABLE IF NOT EXISTS notification_history (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                        notification_type TEXT NOT NULL,
                        title TEXT NOT NULL,
                        message TEXT NOT NULL,
                        percent INTEGER
                    )
                """)
                # Migrate any legacy tables with incompatible NOT NULL constraints
                self._migrate_legacy_tables_if_needed(cursor)

                # Bring legacy files up to date before the indexes are created.
                self._ensure_columns(cursor, "battery_history", self._BATTERY_COLUMNS)
                self._ensure_columns(cursor, "notification_history", self._NOTIFICATION_COLUMNS)

                cursor.execute("CREATE INDEX IF NOT EXISTS idx_battery_ts ON battery_history(timestamp)")
                cursor.execute("CREATE INDEX IF NOT EXISTS idx_notif_ts ON notification_history(timestamp)")
                # WAL lets the UI read while the background writer commits.
                try:
                    cursor.execute("PRAGMA journal_mode=WAL")
                except sqlite3.Error as e:
                    logger.debug(f"WAL mode unavailable, using the default journal: {e}")
                logger.info("Database initialized successfully.")
            finally:
                conn.close()
        except Exception as e:
            logger.error(f"Failed to initialize database: {e}", exc_info=True)

    @staticmethod
    def _now_str() -> str:
        """Current time in the same layout as SQLite's CURRENT_TIMESTAMP."""
        return datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    _INSERT_BATTERY_SQL = (
        "INSERT INTO battery_history (timestamp, percent, power_plugged, status, secs_left) "
        "VALUES (?, ?, ?, ?, ?)"
    )
    _INSERT_NOTIFICATION_SQL = (
        "INSERT INTO notification_history (timestamp, notification_type, title, message, percent) "
        "VALUES (?, ?, ?, ?, ?)"
    )

    def log_battery_reading(self, percent: int, power_plugged: bool, status: str, secs_left: Optional[int] = None):
        """Queue one battery snapshot (written on the next idle event-loop turn)."""
        self._queue_write(
            self._INSERT_BATTERY_SQL,
            (self._now_str(), percent, 1 if power_plugged else 0, status, secs_left)
        )

    def log_notification(self, notif_type: str, title: str, message: str, percent: Optional[int]):
        """Queue one sent notification (written on the next idle event-loop turn)."""
        self._queue_write(
            self._INSERT_NOTIFICATION_SQL,
            (self._now_str(), notif_type, title, message, percent)
        )

    def get_history(self, filter_range: str = "24h",
                    limit: Optional[int] = None) -> List[Dict[str, Any]]:
        """Fetch battery history records filtered by range: today, 24h, 7d, 30d, all.

        `limit` keeps only the newest N records (still returned oldest first), so
        the history view never has to build a table out of a year of samples.
        """
        self.flush_pending()
        try:
            now = datetime.now()
            if filter_range == "today":
                start_time = now.replace(hour=0, minute=0, second=0, microsecond=0)
            elif filter_range == "24h":
                start_time = now - timedelta(hours=24)
            elif filter_range == "7d":
                start_time = now - timedelta(days=7)
            elif filter_range == "30d":
                start_time = now - timedelta(days=30)
            else:
                start_time = None

            columns = "id, timestamp, percent, power_plugged, status, secs_left"
            where = ""
            params: List[Any] = []
            if start_time:
                where = " WHERE timestamp >= ?"
                params.append(start_time.strftime("%Y-%m-%d %H:%M:%S"))

            with self._get_connection() as conn:
                cursor = conn.cursor()
                if limit is not None and int(limit) > 0:
                    # Newest rows first in the sub-query, oldest first in the result.
                    cursor.execute(
                        f"SELECT {columns} FROM ("
                        f"SELECT {columns} FROM battery_history{where}"
                        f" ORDER BY timestamp DESC LIMIT ?) ORDER BY timestamp ASC",
                        params + [int(limit)]
                    )
                else:
                    cursor.execute(
                        f"SELECT {columns} FROM battery_history{where} ORDER BY timestamp ASC",
                        params
                    )
                rows = cursor.fetchall()
                return [dict(row) for row in rows]
        except Exception as e:
            logger.error(f"Error fetching battery history: {e}")
            return []

    def get_notification_history(self, limit: int = 100) -> List[Dict[str, Any]]:
        """Fetch latest notification records."""
        self.flush_pending()
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    SELECT id, timestamp, notification_type, title, message, percent
                    FROM notification_history
                    ORDER BY timestamp DESC
                    LIMIT ?
                """, (limit,))
                rows = cursor.fetchall()
                return [dict(row) for row in rows]
        except Exception as e:
            logger.error(f"Error fetching notification history: {e}")
            return []

    def clear_battery_history(self):
        """Clear all battery history data."""
        self.flush_pending()
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("DELETE FROM battery_history")
                conn.commit()
                logger.info("Battery history cleared.")
        except Exception as e:
            logger.error(f"Error clearing battery history: {e}")

    def clear_notification_history(self):
        """Clear all notification history."""
        self.flush_pending()
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("DELETE FROM notification_history")
                conn.commit()
                logger.info("Notification history cleared.")
        except Exception as e:
            logger.error(f"Error clearing notification history: {e}")

    def export_to_csv(self, file_path: str) -> bool:
        """Export all battery history entries to a CSV file."""
        self.flush_pending()
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT timestamp, percent, power_plugged, status, secs_left FROM battery_history ORDER BY timestamp ASC")
                rows = cursor.fetchall()

            with open(file_path, "w", newline="", encoding="utf-8-sig") as csv_file:
                writer = csv.writer(csv_file)
                writer.writerow(["Timestamp", "Percentage", "Power Plugged", "Status", "Seconds Left"])
                for r in rows:
                    writer.writerow([r["timestamp"], r["percent"], "Yes" if r["power_plugged"] else "No", r["status"], r["secs_left"] or ""])
            logger.info(f"Battery data exported to {file_path}")
            return True
        except Exception as e:
            logger.error(f"Failed to export CSV: {e}")
            return False

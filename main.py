"""
Battery Guardian - Main Application Entry Point.
"""
import sys
import os
from pathlib import Path

# Ensure root directory is in sys.path
BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from PyQt6.QtWidgets import QApplication, QMessageBox
from PyQt6.QtGui import QIcon
from PyQt6.QtCore import Qt, QTimer, QSharedMemory
from PyQt6.QtNetwork import QLocalServer, QLocalSocket

from core.logger import setup_logger, get_logger, apply_logging_settings
from core.settings_manager import SettingsManager
from core.localization_manager import LocalizationManager
from core.battery_monitor import BatteryMonitor
from core.notification_manager import NotificationManager
from database.database_manager import DatabaseManager
from ui.main_window import MainWindow
from ui.splash_screen import ModernSplashScreen
from utils.constants import APP_NAME, ICONS_DIR, NotificationType
from utils.helpers import to_int

SINGLE_INSTANCE_KEY = "BatteryGuardian_SingleInstance_Mutex_Key"
IPC_SERVER_NAME = "BatteryGuardian_ActivationChannel"


def request_existing_instance_activation(timeout_ms: int = 1500) -> bool:
    """Ask the already-running instance to show its window.

    Returns True when the running instance acknowledged the request, so the new
    process can exit quietly instead of looking like a broken launcher.
    """
    socket = QLocalSocket()
    socket.connectToServer(IPC_SERVER_NAME)
    if not socket.waitForConnected(timeout_ms):
        return False

    socket.write(b"SHOW_WINDOW")
    socket.flush()
    socket.waitForBytesWritten(timeout_ms)
    socket.disconnectFromServer()
    if socket.state() != QLocalSocket.LocalSocketState.UnconnectedState:
        socket.waitForDisconnected(timeout_ms)
    return True


def create_activation_server(window: MainWindow, logger):
    """Listen for activation requests sent by newly launched instances."""
    # Remove a stale pipe left behind by a crashed run (no other instance owns it here).
    QLocalServer.removeServer(IPC_SERVER_NAME)
    server = QLocalServer()
    if not server.listen(IPC_SERVER_NAME):
        logger.warning(f"Could not start the activation channel: {server.errorString()}")
        return server

    def _on_new_connection():
        while server.hasPendingConnections():
            conn = server.nextPendingConnection()
            if conn is None:
                continue

            conn.setProperty("handled", False)

            def _activate(c=conn):
                if c.property("handled"):
                    return
                c.setProperty("handled", True)
                c.readAll()
                logger.info("Activation request received from a new instance.")
                window.show_and_activate()
                c.disconnectFromServer()

            conn.readyRead.connect(_activate)
            conn.disconnected.connect(_activate)
            conn.disconnected.connect(conn.deleteLater)

    server.newConnection.connect(_on_new_connection)
    return server


def main():
    logger = setup_logger()
    logger.info("Starting Battery Guardian...")

    # Enable High DPI scaling
    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setQuitOnLastWindowClosed(False)

    # Initialize Core Subsystems (settings first so messages respect the language)
    settings = SettingsManager()
    apply_logging_settings(
        debug=bool(settings.get("debug_mode", False)),
        enabled=bool(settings.get("logging_enabled", True)),
    )
    current_lang = settings.get("language", "ar")
    loc = LocalizationManager(current_lang=current_lang)

    # Set Layout direction
    if loc.is_rtl():
        app.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
    else:
        app.setLayoutDirection(Qt.LayoutDirection.LeftToRight)

    # Single Instance check: never fail silently - either wake the running window
    # or explain the situation to the user.
    shared_memory = QSharedMemory(SINGLE_INSTANCE_KEY)
    if not shared_memory.create(1):
        # A crashed previous run can leave a stale segment that blocks relaunch.
        # Only treat it as a live instance when the activation channel answers.
        if request_existing_instance_activation():
            logger.info("The already-running instance has been brought to the front.")
            sys.exit(0)
        logger.warning("Stale single-instance lock detected; attempting recovery.")
        if shared_memory.attach():
            shared_memory.detach()
        if not shared_memory.create(1):
            logger.warning("Another instance of Battery Guardian is already running.")
            QMessageBox.information(
                None,
                loc.tr("already_running_title"),
                loc.tr("already_running_msg")
            )
            sys.exit(0)

    # Load App Icon
    icon_path = ICONS_DIR / "app_icon.png"
    if not icon_path.exists():
        icon_path = ICONS_DIR / "app_icon.ico"
    app_icon = QIcon(str(icon_path))
    app.setWindowIcon(app_icon)

    # Notification history / startup alert
    # Databases and Managers
    db = DatabaseManager()
    notif_mgr = NotificationManager(settings, loc, db)

    monitor_interval = max(2, to_int(settings.get("monitoring_interval", 10), 10))
    monitor = BatteryMonitor(interval_seconds=monitor_interval)

    # Main Window
    window = MainWindow(monitor, settings, loc, notif_mgr, db, app_icon)

    # Activation channel: lets a new launch bring this running window to the front
    activation_server = create_activation_server(window, logger)

    def send_startup_notification():
        startup_msg_map = {
            "ar": ("تم تشغيل حارس البطارية", "البرنامج يعمل الآن في الخلفية ويراقب البطارية."),
            "en": ("Battery Guardian Started", "The app is now running in the background."),
        }
        startup_title, startup_body = startup_msg_map.get(current_lang, startup_msg_map["en"])
        notif_mgr.send_notification(
            NotificationType.STARTUP.value,
            startup_title,
            startup_body
        )

    # Splash Screen display if configured
    show_splash = settings.get("show_splash", True)
    start_minimized = settings.get("start_minimized", False)

    if show_splash and not start_minimized:
        splash = ModernSplashScreen()
        splash.show()
        app.processEvents()

        def on_splash_finish():
            splash.finish(window)
            window.show()
            send_startup_notification()
            monitor.start()

        QTimer.singleShot(1400, on_splash_finish)
    else:
        if not start_minimized:
            window.show()
        send_startup_notification()
        monitor.start()

    exit_code = app.exec()
    activation_server.close()
    # Anything the idle database writer still holds is written before leaving.
    db.shutdown()
    logger.info(f"Battery Guardian exiting with code {exit_code}")
    sys.exit(exit_code)

if __name__ == "__main__":
    main()

"""
Startup Manager for Battery Guardian.
Registers / unregisters application to run at Windows user logon via registry.
"""
import sys
from pathlib import Path
from utils.helpers import is_windows
from core.logger import get_logger

logger = get_logger()

APP_REG_KEY = "BatteryGuardian"

class StartupManager:
    @staticmethod
    def is_startup_enabled() -> bool:
        """Check if application is registered in Windows CurrentUser Run key."""
        if not is_windows():
            return False
        try:
            import winreg
            key = winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Run",
                0,
                winreg.KEY_READ
            )
            val, _ = winreg.QueryValueEx(key, APP_REG_KEY)
            winreg.CloseKey(key)
            return bool(val)
        except FileNotFoundError:
            return False
        except Exception as e:
            logger.error(f"Error checking startup registry: {e}")
            return False

    @staticmethod
    def enable_startup(executable_path: str = None) -> bool:
        """Add application to Windows CurrentUser Run key."""
        if not is_windows():
            return False
        try:
            import winreg
            if not executable_path:
                if getattr(sys, 'frozen', False):
                    executable_path = f'"{sys.executable}"'
                else:
                    main_py = Path(__file__).resolve().parent.parent / "main.py"
                    executable_path = f'"{sys.executable}" "{main_py}"'

            key = winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Run",
                0,
                winreg.KEY_WRITE
            )
            winreg.SetValueEx(key, APP_REG_KEY, 0, winreg.REG_SZ, executable_path)
            winreg.CloseKey(key)
            logger.info("Startup registered successfully.")
            return True
        except Exception as e:
            logger.error(f"Failed to enable startup: {e}")
            return False

    @staticmethod
    def disable_startup() -> bool:
        """Remove application from Windows CurrentUser Run key."""
        if not is_windows():
            return False
        try:
            import winreg
            key = winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Run",
                0,
                winreg.KEY_WRITE
            )
            try:
                winreg.DeleteValue(key, APP_REG_KEY)
            except FileNotFoundError:
                pass
            winreg.CloseKey(key)
            logger.info("Startup unregistered successfully.")
            return True
        except Exception as e:
            logger.error(f"Failed to disable startup: {e}")
            return False

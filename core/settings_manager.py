"""
Settings Manager for Battery Guardian.
Saves and loads user preferences from JSON and/or QSettings.
"""
import json
from pathlib import Path
from typing import Any, Dict
from PyQt6.QtCore import QObject, pyqtSignal
from utils.constants import DATA_DIR, DEFAULT_SETTINGS
from core.logger import get_logger

logger = get_logger()

class SettingsManager(QObject):
    settings_changed = pyqtSignal(str, object)  # key, new_value

    def __init__(self, config_file: Path = None):
        super().__init__()
        self.config_file = config_file or (DATA_DIR / "settings.json")
        self._settings: Dict[str, Any] = {}
        self.load_settings()

    def load_settings(self):
        """Load settings from JSON file, merging with default settings."""
        self._settings = DEFAULT_SETTINGS.copy()
        if self.config_file.exists():
            try:
                with open(self.config_file, "r", encoding="utf-8") as f:
                    saved = json.load(f)
                    if isinstance(saved, dict):
                        self._settings.update(saved)
                    else:
                        logger.warning("Settings file did not contain a JSON object; using defaults.")
                logger.info("Settings loaded successfully from file.")
            except Exception as e:
                logger.error(f"Error loading settings file: {e}")
        else:
            self.save_settings()

    def save_settings(self):
        """Save settings to disk."""
        try:
            self.config_file.parent.mkdir(parents=True, exist_ok=True)
            with open(self.config_file, "w", encoding="utf-8") as f:
                json.dump(self._settings, f, indent=4, ensure_ascii=False)
            logger.info("Settings saved successfully.")
        except Exception as e:
            logger.error(f"Error saving settings: {e}")

    def get(self, key: str, default: Any = None) -> Any:
        """Get setting value."""
        return self._settings.get(key, default if default is not None else DEFAULT_SETTINGS.get(key))

    def set(self, key: str, value: Any):
        """Set setting value and emit signal."""
        if self._settings.get(key) != value:
            self._settings[key] = value
            self.save_settings()
            self.settings_changed.emit(key, value)
            logger.debug(f"Setting updated: {key} = {value}")

    def reset_to_defaults(self):
        """Reset all settings to default values."""
        self._settings = DEFAULT_SETTINGS.copy()
        self.save_settings()
        for k, v in self._settings.items():
            self.settings_changed.emit(k, v)
        logger.info("Settings reset to defaults.")

    def all_settings(self) -> Dict[str, Any]:
        return self._settings.copy()

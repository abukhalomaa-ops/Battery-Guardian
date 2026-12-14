"""
Localization / Translation Manager for Battery Guardian.
"""
import json
from pathlib import Path
from typing import Dict, Any
from PyQt6.QtCore import QObject, pyqtSignal
from utils.constants import LOCALIZATION_DIR
from core.logger import get_logger

logger = get_logger()

class LocalizationManager(QObject):
    language_changed = pyqtSignal(str)

    def __init__(self, current_lang: str = "ar"):
        super().__init__()
        self.current_lang = current_lang
        self.translations: Dict[str, Dict[str, str]] = {}
        self.load_translations()

    def load_translations(self):
        """Load JSON language dictionaries."""
        for lang_code in ["ar", "en"]:
            lang_path = LOCALIZATION_DIR / f"{lang_code}.json"
            if lang_path.exists():
                try:
                    with open(lang_path, "r", encoding="utf-8") as f:
                        self.translations[lang_code] = json.load(f)
                    logger.debug(f"Loaded translation for {lang_code}")
                except Exception as e:
                    logger.error(f"Failed to load translation for {lang_code}: {e}")
            else:
                self.translations[lang_code] = {}

    def set_language(self, lang_code: str):
        """Switch current language."""
        if lang_code in ["ar", "en"] and lang_code != self.current_lang:
            self.current_lang = lang_code
            self.language_changed.emit(self.current_lang)
            logger.info(f"Language changed to {lang_code}")

    def tr(self, key: str, default: str = None, **kwargs) -> str:
        """Translate a string key with optional template formatting."""
        lang_dict = self.translations.get(self.current_lang, {})
        text = lang_dict.get(key)
        if text is None:
            # Fallback to English
            text = self.translations.get("en", {}).get(key, default or key)
        if kwargs and isinstance(text, str):
            try:
                text = text.format(**kwargs)
            except Exception:
                pass
        return text

    def is_rtl(self) -> bool:
        """Check if current active language is right-to-left."""
        return self.current_lang == "ar"

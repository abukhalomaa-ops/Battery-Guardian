"""
Logger configuration for Battery Guardian.
"""
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
from utils.constants import LOG_DIR

_logger = None

def setup_logger(name: str = "BatteryGuardian", debug: bool = False) -> logging.Logger:
    global _logger
    if _logger is not None:
        return _logger

    LOG_DIR.mkdir(parents=True, exist_ok=True)
    log_file = LOG_DIR / "battery_guardian.log"

    logger = logging.getLogger(name)
    logger.setLevel(logging.DEBUG if debug else logging.INFO)

    # Format
    formatter = logging.Formatter(
        "[%(asctime)s] [%(levelname)s] [%(name)s:%(module)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S"
    )

    # Rotating file handler (5 MB max per file, 3 backups)
    file_handler = RotatingFileHandler(
        log_file, maxBytes=5 * 1024 * 1024, backupCount=3, encoding="utf-8"
    )
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)

    # Stream/console handler
    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

    _logger = logger
    return logger

def get_logger() -> logging.Logger:
    global _logger
    if _logger is None:
        return setup_logger()
    return _logger


def apply_logging_settings(debug: bool = False, enabled: bool = True) -> None:
    """Apply user settings for debug_mode and logging_enabled to the live logger."""
    logger = get_logger()
    if not enabled:
        logger.setLevel(logging.CRITICAL + 1)
        return
    logger.setLevel(logging.DEBUG if debug else logging.INFO)

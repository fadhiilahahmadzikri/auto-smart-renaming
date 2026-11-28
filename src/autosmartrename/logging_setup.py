"""Rotating file logging configuration backed by platformdirs."""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import TYPE_CHECKING

from platformdirs import user_log_dir

from autosmartrename.config.constants import LOG_BACKUP_COUNT, LOG_FILENAME, LOG_MAX_BYTES

if TYPE_CHECKING:
    from autosmartrename.meta import AppIdentity


def configure_logging(identity: AppIdentity, *, level: int = logging.INFO) -> Path:
    """Configure rotating file logging under the user local log directory."""
    log_dir = Path(user_log_dir(appname=identity.app_key, appauthor=False))
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / LOG_FILENAME

    root_logger = logging.getLogger(identity.app_id)
    root_logger.setLevel(level)

    if not any(
        isinstance(handler, RotatingFileHandler) and Path(handler.baseFilename) == log_path
        for handler in root_logger.handlers
    ):
        handler = RotatingFileHandler(
            log_path,
            maxBytes=LOG_MAX_BYTES,
            backupCount=LOG_BACKUP_COUNT,
            encoding="utf-8",
        )
        formatter = logging.Formatter(
            "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
            datefmt="%Y-%m-%dT%H:%M:%S",
        )
        handler.setFormatter(formatter)
        root_logger.addHandler(handler)

    return log_path

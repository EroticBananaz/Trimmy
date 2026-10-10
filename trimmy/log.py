"""The log file in %APPDATA%\\Trimmy, so a problem leaves a trace even when
Trimmy runs without a console (Trimmy.pyw)."""
from __future__ import annotations

import logging
import sys
import threading
from logging.handlers import RotatingFileHandler
from pathlib import Path

from .settings import settings_path

log = logging.getLogger("trimmy")
log.addHandler(logging.NullHandler())     # silent until setup() is called


def log_path() -> Path:
    return settings_path().with_name("trimmy.log")


def setup() -> None:
    """Start writing to the log file and record any uncaught error in it."""
    try:
        path = log_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(path, maxBytes=500_000, backupCount=1,
                                      encoding="utf-8")
    except OSError:
        return                            # no log is better than no app
    handler.setFormatter(logging.Formatter("%(asctime)s  %(levelname)-7s  %(message)s",
                                           "%Y-%m-%d %H:%M:%S"))
    log.addHandler(handler)
    log.setLevel(logging.INFO)

    def on_error(exc_type, exc, tb):
        if not issubclass(exc_type, KeyboardInterrupt):
            log.error("Uncaught error", exc_info=(exc_type, exc, tb))
        sys.__excepthook__(exc_type, exc, tb)

    sys.excepthook = on_error
    threading.excepthook = lambda a: on_error(a.exc_type, a.exc_value, a.exc_traceback)


def read_log() -> str:
    try:
        return log_path().read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""

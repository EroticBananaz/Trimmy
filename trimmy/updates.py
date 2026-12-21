"""Asking GitHub whether a newer Trimmy has been released.

Only GitHub's public "latest release" address is asked; nothing about the user or
their clips is sent. The title bar does this at most once a day (see TitleBar).

The request goes through Qt with Windows' own TLS (schannel). Python's ssl module,
with the certificates it reads from Windows, can't always complete the chain some
of GitHub's servers send, so it failed now and then.
"""
from __future__ import annotations

import json
import re
from typing import Callable

from PySide6.QtCore import QUrl
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest, QSslSocket

from . import __version__
from .log import log

LATEST_API = "https://api.github.com/repos/EroticBananaz/Trimmy/releases/latest"
RELEASES_PAGE = "https://github.com/EroticBananaz/Trimmy/releases/latest"
CHECK_EVERY = 24 * 3600          # seconds between automatic checks
TIMEOUT_MS = 10_000

_nam: QNetworkAccessManager | None = None


def parse_version(text: str) -> tuple[int, ...] | None:
    """'v1.3' or '1.3.1' -> (1, 3) / (1, 3, 1). None if it isn't a version."""
    m = re.fullmatch(r"v?(\d+(?:\.\d+)*)", (text or "").strip())
    return tuple(int(p) for p in m.group(1).split(".")) if m else None


def is_newer(latest: str, current: str = __version__) -> bool:
    a, b = parse_version(latest), parse_version(current)
    if not a or not b:
        return False
    n = max(len(a), len(b))
    return a + (0,) * (n - len(a)) > b + (0,) * (n - len(b))


def check(on_done: Callable[[str | None], None]) -> None:
    """Ask GitHub for the latest release, without blocking. on_done gets its version
    (e.g. '1.4'), or None if GitHub couldn't be asked. Needs a running QApplication."""
    global _nam
    if _nam is None:
        if "schannel" in QSslSocket.availableBackends():
            QSslSocket.setActiveBackend("schannel")
        _nam = QNetworkAccessManager()
    req = QNetworkRequest(QUrl(LATEST_API))
    req.setRawHeader(b"Accept", b"application/vnd.github+json")
    req.setRawHeader(b"User-Agent", f"Trimmy/{__version__}".encode())
    req.setTransferTimeout(TIMEOUT_MS)
    reply = _nam.get(req)

    def finished():
        reply.deleteLater()
        if reply.error() != QNetworkReply.NetworkError.NoError:
            log.info("Update check failed: %s", reply.errorString())
            return on_done(None)
        try:
            tag = json.loads(bytes(reply.readAll()).decode("utf-8")).get("tag_name", "")
        except (ValueError, AttributeError):
            tag = ""
        version = parse_version(tag)
        if not version:
            log.info("Update check: latest release has no version tag (%r)", tag)
            return on_done(None)
        latest = ".".join(map(str, version))
        log.info("Update check: latest release is %s (this is %s)", latest, __version__)
        on_done(latest)

    reply.finished.connect(finished)

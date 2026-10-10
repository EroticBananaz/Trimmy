"""Screen 1: choose a folder and pick from the newest clips."""
from __future__ import annotations

import hashlib
import os
import subprocess
import time
from pathlib import Path

from PySide6.QtCore import QObject, QRunnable, QSize, Qt, QThreadPool, QTimer, Signal
from PySide6.QtGui import QImage, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import (QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit,
                               QPushButton, QScrollArea, QVBoxLayout, QWidget)

from ..exporter import is_temp_file, remove_stale_temp_files
from ..probe import MediaInfo, probe
from ..settings import Settings, settings_path
from ..tools import NO_WINDOW, find_ffmpeg
from ..util import fmt_size, fmt_time, fmt_when
from . import icons, theme

THUMB_W, THUMB_H = 128, 72
THUMB_KEEP_DAYS = 30


def thumbs_dir() -> Path:
    return settings_path().parent / "thumbs"


def prune_thumbs(keep_days: float = THUMB_KEEP_DAYS) -> None:
    """Delete cached thumbnails that no list has shown for keep_days."""
    cutoff = time.time() - keep_days * 86400
    try:
        old = [f for f in thumbs_dir().glob("*.jpg") if f.stat().st_mtime < cutoff]
    except OSError:
        return
    for f in old:
        try:
            f.unlink()
        except OSError:
            pass


def _rounded(px: QPixmap, radius: int = 8) -> QPixmap:
    out = QPixmap(px.size())
    out.setDevicePixelRatio(px.devicePixelRatio())
    out.fill(Qt.transparent)
    p = QPainter(out)
    p.setRenderHint(QPainter.Antialiasing)
    path = QPainterPath()
    path.addRoundedRect(0, 0, px.width() / px.devicePixelRatio(),
                        px.height() / px.devicePixelRatio(), radius, radius)
    p.setClipPath(path)
    p.drawPixmap(0, 0, px)
    p.end()
    return out


class _Signals(QObject):
    done = Signal(int, str, object, object)   # generation, path, QImage|None, MediaInfo|None


class _ThumbJob(QRunnable):
    def __init__(self, gen: int, path: str, signals: _Signals):
        super().__init__()
        self.gen, self.path, self.signals = gen, path, signals

    def run(self):
        info, img = None, None
        try:
            info = probe(self.path)
            st = os.stat(self.path)
            key = hashlib.sha1(f"{self.path}|{st.st_mtime_ns}|{st.st_size}".encode()).hexdigest()[:20]
            cache = thumbs_dir()
            cache.mkdir(parents=True, exist_ok=True)
            jpg = cache / f"{key}.jpg"
            ffmpeg = find_ffmpeg()
            if jpg.exists():
                os.utime(jpg)             # mark as still in use, see prune_thumbs
            elif ffmpeg:
                at = min(info.duration * 0.25, 5.0)
                subprocess.run(
                    [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{at:.2f}",
                     "-i", self.path, "-frames:v", "1", "-vf", f"scale={THUMB_W * 2}:-2",
                     "-q:v", "4", str(jpg)],
                    capture_output=True, timeout=30, creationflags=NO_WINDOW)
            if jpg.exists():
                img = QImage(str(jpg))
        except Exception:  # noqa: BLE001  (a bad file shouldn't break the list)
            pass
        self.signals.done.emit(self.gen, self.path, img, info)


class ClipRow(QFrame):
    clicked = Signal(str)

    def __init__(self, path: str):
        super().__init__()
        self.path = path
        self.setObjectName("clipRow")
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(92)
        st = os.stat(path)
        self._base = f"{fmt_size(st.st_size)}  ·  {fmt_when(st.st_mtime)}"

        lay = QHBoxLayout(self)
        lay.setContentsMargins(10, 10, 18, 10)
        lay.setSpacing(16)
        self.thumb = QLabel()
        self.thumb.setFixedSize(THUMB_W, THUMB_H)
        self.thumb.setAlignment(Qt.AlignCenter)
        self.thumb.setPixmap(icons.pixmap("film", "#46464d", 28))
        self.thumb.setStyleSheet("background: #0e0e10; border-radius: 8px;")
        lay.addWidget(self.thumb)

        col = QVBoxLayout()
        col.setSpacing(4)
        col.addStretch()
        self.name = QLabel(Path(path).name)
        self.name.setObjectName("title")
        self.meta = QLabel(self._base)
        self.meta.setObjectName("muted")
        col.addWidget(self.name)
        col.addWidget(self.meta)
        col.addStretch()
        lay.addLayout(col, 1)

        self.length = QLabel("")
        self.length.setStyleSheet("font-weight: 600;")
        lay.addWidget(self.length)
        for w in (self.thumb, self.name, self.meta, self.length):
            w.setAttribute(Qt.WA_TransparentForMouseEvents)

    def set_loaded(self, img: QImage | None, info: MediaInfo | None):
        if img is not None and not img.isNull():
            px = QPixmap.fromImage(img).scaled(
                QSize(THUMB_W * 2, THUMB_H * 2), Qt.KeepAspectRatioByExpanding,
                Qt.SmoothTransformation)
            x, y = (px.width() - THUMB_W * 2) // 2, (px.height() - THUMB_H * 2) // 2
            px = px.copy(x, y, THUMB_W * 2, THUMB_H * 2)
            px.setDevicePixelRatio(2.0)
            self.thumb.setPixmap(_rounded(px))
        if info:
            self.length.setText(fmt_time(info.duration))
            self.meta.setText(f"{self._base}  ·  {info.width}×{info.height}  ·  {info.fps:.0f} fps")

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.rect().contains(e.position().toPoint()):
            self.clicked.emit(self.path)


class PickerView(QWidget):
    clipChosen = Signal(str)

    def __init__(self, settings: Settings):
        super().__init__()
        self.settings = settings
        self._gen = 0
        self._rows: dict[str, ClipRow] = {}
        self._signals = _Signals()
        self._signals.done.connect(self._on_thumb)
        self._pool = QThreadPool()
        self._pool.setMaxThreadCount(3)

        root = QVBoxLayout(self)
        root.setContentsMargins(40, 14, 40, 18)
        root.setSpacing(14)

        bar = QFrame()
        bar.setObjectName("bar")
        bl = QHBoxLayout(bar)
        bl.setContentsMargins(14, 4, 8, 4)
        bl.setSpacing(8)
        glyph = QLabel()
        glyph.setPixmap(icons.pixmap("folder", theme.MUTED, 20))
        self.path_edit = QLineEdit(settings.last_folder)
        self.path_edit.setPlaceholderText("Choose the folder your clips are saved in…")
        self.path_edit.returnPressed.connect(self._path_entered)
        browse = QPushButton("Browse")
        browse.setObjectName("pill")
        browse.setCursor(Qt.PointingHandCursor)
        browse.clicked.connect(self.browse)
        refresh = QPushButton()
        refresh.setObjectName("icon")
        refresh.setIcon(icons.icon("refresh", theme.MUTED, 20))
        refresh.setIconSize(QSize(20, 20))
        refresh.setToolTip("Refresh")
        refresh.setCursor(Qt.PointingHandCursor)
        refresh.clicked.connect(self.refresh)
        for w in (glyph, self.path_edit, browse, refresh):
            bl.addWidget(w)
        bl.setStretch(1, 1)
        root.addWidget(bar)

        head = QHBoxLayout()
        self.heading = QLabel("Recent clips")
        self.heading.setObjectName("muted")
        self.toast = QLabel("")
        self.toast.setObjectName("toast")
        head.addWidget(self.heading)
        head.addStretch()
        head.addWidget(self.toast)
        root.addLayout(head)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.list_host = QWidget()
        self.list_lay = QVBoxLayout(self.list_host)
        self.list_lay.setContentsMargins(0, 0, 6, 0)
        self.list_lay.setSpacing(10)
        self.list_lay.addStretch()
        self.scroll.setWidget(self.list_host)
        root.addWidget(self.scroll, 1)

        self.empty = QLabel("")
        self.empty.setObjectName("muted")
        self.empty.setAlignment(Qt.AlignCenter)
        self.list_lay.insertWidget(0, self.empty)
        prune_thumbs()
        self.refresh()

    # ---- actions -------------------------------------------------------
    def show_toast(self, text: str):
        self.toast.setText(text)
        QTimer.singleShot(8000, lambda: self.toast.setText("") if self.toast.text() == text else None)

    def browse(self):
        start = self.path_edit.text() or str(Path.home())
        folder = QFileDialog.getExistingDirectory(self, "Choose clips folder", start)
        if folder:
            self.path_edit.setText(os.path.normpath(folder))
            self._path_entered()

    def _path_entered(self):
        self.settings.last_folder = self.path_edit.text().strip().strip('"')
        self.settings.save()
        self.refresh()

    def refresh(self):
        self._gen += 1
        for row in self._rows.values():
            row.setParent(None)
            row.deleteLater()
        self._rows.clear()

        folder = Path(self.path_edit.text().strip().strip('"')) if self.path_edit.text().strip() else None
        if folder is None:
            self._show_empty("Choose a folder above to see your newest clips.")
            return
        if not folder.is_dir():
            self._show_empty("That folder doesn't exist.")
            return
        exts = tuple(self.settings.video_extensions)
        remove_stale_temp_files(folder)
        files = []
        for f in folder.iterdir():
            if f.is_file() and f.suffix.lower() in exts and not is_temp_file(f):
                try:
                    files.append((f.stat().st_mtime, f))
                except OSError:
                    pass
        files.sort(reverse=True)
        files = files[: self.settings.max_recent]
        if not files:
            self._show_empty("No video files found in this folder.")
            return

        self.empty.hide()
        self.heading.setText(f"Recent clips  ·  newest {len(files)}")
        for i, (_, f) in enumerate(files):
            row = ClipRow(str(f))
            row.clicked.connect(self.clipChosen)
            self._rows[str(f)] = row
            self.list_lay.insertWidget(i, row)
            self._pool.start(_ThumbJob(self._gen, str(f), self._signals))

    def _show_empty(self, text: str):
        self.heading.setText("Recent clips")
        self.empty.setText(text)
        self.empty.setMinimumHeight(200)
        self.empty.show()

    def _on_thumb(self, gen: int, path: str, img, info):
        if gen != self._gen:
            return
        row = self._rows.get(path)
        if row is not None:
            row.set_loaded(img, info)

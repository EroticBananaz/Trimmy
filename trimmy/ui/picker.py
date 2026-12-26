"""Screen 1: choose a folder and pick from the newest clips."""
from __future__ import annotations

import hashlib
import os
import subprocess
import time
from datetime import date
from pathlib import Path

from PySide6.QtCore import (QMimeData, QObject, QRunnable, QSize, Qt, QThreadPool, QTimer, QUrl,
                            Signal)
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import (QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit,
                               QPushButton, QScrollArea, QStyle, QStyleOption, QVBoxLayout,
                               QWidget)

from ..exporter import is_temp_file, remove_stale_temp_files
from ..log import log
from ..probe import MediaInfo, probe
from ..settings import Settings, settings_path
from ..tools import NO_WINDOW, find_ffmpeg
from ..util import fmt_size, fmt_time, fmt_when
from . import icons, theme
from .widgets import ElidedLabel, popup_menu

THUMB_W, THUMB_H = 128, 72
THUMB_KEEP_DAYS = 30
COUNTS = (10, 25, 50, 100)        # choices for how many clips the list shows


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


def show_in_folder(path: str) -> None:
    """Open File Explorer with the file selected."""
    # one string: Explorer needs the quotes around the path only, not the whole argument
    subprocess.Popen(f'explorer /select,"{os.path.normpath(path)}"')


def copy_file(path: str) -> None:
    """Put the file itself on the clipboard, as Ctrl+C in File Explorer does."""
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(path)])
    QGuiApplication.clipboard().setMimeData(mime)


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


def _is_today(key: tuple) -> bool:
    """Modified today: the same date the rows show (so a clip trimmed today counts)."""
    return date.fromtimestamp(key[1] / 1e9) == date.today()


def _added_today(files: list[tuple]) -> str:
    n = sum(map(_is_today, files))
    return f"·  {n} added today" if n else ""


class _ListHost(QWidget):
    """Holds the rows, and draws a thin line under the last of today's clips."""

    def __init__(self):
        super().__init__()
        self.edge_row: QWidget | None = None   # the oldest of today's clips, if one is drawn

    def paintEvent(self, e):
        p = QPainter(self)
        opt = QStyleOption()
        opt.initFrom(self)
        self.style().drawPrimitive(QStyle.PE_Widget, opt, p, self)   # the stylesheet background
        row = self.edge_row
        if row is not None and row.parent() is self:
            g = row.geometry()
            gap = self.layout().spacing() if self.layout() else 10
            y = g.bottom() + 1 + (gap - 2) // 2
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(theme.ACCENT))
            p.drawRoundedRect(g.left() + 12, y, g.width() - 24, 2, 1, 1)


def _file_key(path: str | Path) -> tuple[str, int, int]:
    """Identifies one version of a file: it changes when the file does."""
    st = os.stat(path)
    return (str(path), st.st_mtime_ns, st.st_size)


class _Signals(QObject):
    done = Signal(object, object, object)     # file key, QImage|None, MediaInfo|None


class _ThumbJob(QRunnable):
    def __init__(self, key: tuple, signals: _Signals):
        super().__init__()
        self.key, self.path, self.signals = key, key[0], signals

    def run(self):
        info, img = None, None
        try:
            info = probe(self.path)
            name = hashlib.sha1("|".join(map(str, self.key)).encode()).hexdigest()[:20]
            cache = thumbs_dir()
            cache.mkdir(parents=True, exist_ok=True)
            jpg = cache / f"{name}.jpg"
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
        self.signals.done.emit(self.key, img, info)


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
        self.thumb.setObjectName("thumb")
        icons.put(self.thumb, "film", "GROOVE_HI", 28)
        lay.addWidget(self.thumb)

        col = QVBoxLayout()
        col.setSpacing(4)
        col.addStretch()
        self.name = ElidedLabel(Path(path).name)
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
            self.thumb.setProperty("glyph", None)      # no longer an icon to recolor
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
        self._rows: dict[str, ClipRow] = {}
        self._keys: dict[str, tuple] = {}      # path -> file key of the listed version
        # what a finished job found, by file key, so coming back to the list
        # doesn't run ffprobe again for clips that haven't changed
        self._loaded: dict[tuple, tuple] = {}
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
        icons.put(glyph, "folder", "MUTED")
        self.path_edit = QLineEdit(settings.last_folder)
        self.path_edit.setPlaceholderText("Choose the folder your clips are saved in…")
        self.path_edit.setAcceptDrops(False)       # dropped files go to the main window
        self.path_edit.returnPressed.connect(self._path_entered)
        browse = QPushButton("Browse")
        browse.setObjectName("pill")
        browse.setCursor(Qt.PointingHandCursor)
        browse.clicked.connect(self.browse)
        refresh = QPushButton()
        refresh.setObjectName("icon")
        icons.put(refresh, "refresh", "MUTED")
        refresh.setToolTip("Refresh")
        refresh.setCursor(Qt.PointingHandCursor)
        refresh.clicked.connect(self.refresh)
        for w in (glyph, self.path_edit, browse, refresh):
            bl.addWidget(w)
        bl.setStretch(1, 1)
        root.addWidget(bar)

        head = QHBoxLayout()
        head.setSpacing(4)
        self.heading = QLabel("Recent clips")
        self.heading.setObjectName("muted")
        # "newest 25 ⌄", drawn like a drop-down box: click to choose how many clips to show
        self.count_btn = QPushButton()
        self.count_btn.setObjectName("count")
        icons.put(self.count_btn, "chevron-down", "MUTED", 16)
        self.count_btn.setLayoutDirection(Qt.RightToLeft)       # the arrow after the text
        self.count_btn.setCursor(Qt.PointingHandCursor)
        self.count_btn.setFocusPolicy(Qt.NoFocus)
        self.count_btn.setToolTip("How many clips to show")
        self.count_btn.clicked.connect(self._count_menu)
        self.count_btn.hide()
        self.today = QLabel("")
        self.today.setObjectName("muted")
        self.toast = ElidedLabel(color="ACCENT")
        self.toast.setObjectName("toast")
        head.addWidget(self.heading)
        head.addWidget(self.count_btn)
        head.addWidget(self.today)
        head.addStretch()
        head.addWidget(self.toast)
        self.copy_btn = QPushButton("Copy file")
        self.copy_btn.setObjectName("ghost")
        self.copy_btn.setToolTip("Copy the clip, to paste it into Discord or a folder")
        self.copy_btn.setCursor(Qt.PointingHandCursor)
        self.copy_btn.clicked.connect(self._copy_saved)
        self.copy_btn.hide()
        self.show_btn = QPushButton("Show in folder")
        self.show_btn.setObjectName("ghost")
        self.show_btn.setCursor(Qt.PointingHandCursor)
        self.show_btn.clicked.connect(lambda: show_in_folder(self._toast_path))
        self.show_btn.hide()
        self._toast_path = ""
        self._toast_timer = QTimer(self)
        self._toast_timer.setSingleShot(True)
        self._toast_timer.setInterval(8000)
        self._toast_timer.timeout.connect(lambda: self.show_toast(""))
        head.addWidget(self.copy_btn)
        head.addWidget(self.show_btn)
        root.addLayout(head)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.list_host = _ListHost()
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
    def show_toast(self, text: str, path: str = ""):
        """A short message; with a path, also buttons to copy that file or show it in Explorer."""
        self.toast.setText(text)
        self._toast_path = path
        self.copy_btn.setVisible(bool(path))
        self.show_btn.setVisible(bool(path))
        if text:
            self._toast_timer.start()

    def _copy_saved(self):
        path = self._toast_path
        try:
            size = fmt_size(os.stat(path).st_size)    # Discord has a size limit
        except OSError:
            self.show_toast("That file is gone")
            return
        copy_file(path)
        self.show_toast(f"Copied ({size}). Paste it with Ctrl+V", path)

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

    def heading_text(self) -> str:
        """The heading as it reads on screen, e.g. 'Recent clips · newest 25 · 2 added today'."""
        parts = [self.heading.text()]
        if not self.count_btn.isHidden():
            parts.append(self.count_btn.text())
        if self.today.text():
            parts.append(self.today.text())
        return "  ".join(parts)

    def _count_menu(self):
        menu = popup_menu(self)
        for n in sorted(set(COUNTS) | {self.settings.max_recent}):
            a = menu.addAction(f"{n} clips")
            a.setCheckable(True)
            a.setChecked(n == self.settings.max_recent)
            a.triggered.connect(lambda _=False, n=n: self.set_count(n))
        menu.exec(self.count_btn.mapToGlobal(self.count_btn.rect().bottomLeft()))

    def set_count(self, n: int):
        """Show the newest n clips from now on."""
        if n != self.settings.max_recent:
            self.settings.max_recent = n
            self.settings.save()
            self.refresh()

    def info_for(self, path: str) -> MediaInfo | None:
        """What the list already knows about a clip, if the file hasn't changed since."""
        try:
            return self._loaded.get(_file_key(path), (None, None))[1]
        except OSError:
            return None

    def clip_after(self, path: str) -> str | None:
        """The clip listed below this one, if any is still there."""
        listed = list(self._rows)
        here = [i for i, p in enumerate(listed) if os.path.normcase(p) == os.path.normcase(path)]
        return next((p for p in listed[here[0] + 1:] if os.path.isfile(p)), None) if here else None

    def stop_loading(self):
        """Forget the clips still waiting to be read; quitting would wait for them all."""
        self._pool.clear()

    def refresh(self):
        self._pool.clear()                     # jobs still queued are for the old list
        for row in self._rows.values():
            row.setParent(None)
            row.deleteLater()
        self._rows.clear()
        self._keys.clear()
        self.list_host.edge_row = None
        self.list_host.update()
        self.count_btn.hide()
        self.today.setText("")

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
        try:
            # scandir already knows each file's date and size, so a big folder is read fast
            with os.scandir(folder) as entries:
                for f in entries:
                    if f.name.lower().endswith(exts) and not is_temp_file(f.name) and f.is_file():
                        st = f.stat()
                        files.append((f.path, st.st_mtime_ns, st.st_size))
        except OSError as e:
            log.warning("Can't read %s: %s", folder, e)
            self._show_empty("Windows won't let Trimmy read that folder.")
            return
        files.sort(key=lambda k: k[1], reverse=True)
        today = _added_today(files)            # of the whole folder, not just the newest
        files = files[: self.settings.max_recent]
        self._loaded = {k: v for k, v in self._loaded.items() if k in files}
        if not files:
            self._show_empty("No video files found in this folder.")
            return

        self.empty.hide()
        self.heading.setText("Recent clips  ·")
        self.count_btn.setText(f"newest {len(files)}")
        self.count_btn.show()
        self.today.setText(today)
        # A line under the last of today's clips, if older ones follow it in the list
        todays = [i for i, k in enumerate(files) if _is_today(k)]
        edge = files[todays[-1]][0] if todays and todays[-1] < len(files) - 1 else None
        for i, key in enumerate(files):
            row = ClipRow(key[0])
            row.clicked.connect(self.clipChosen)
            self._rows[key[0]] = row
            self._keys[key[0]] = key
            self.list_lay.insertWidget(i, row)
            if key[0] == edge:
                self.list_host.edge_row = row
            if key in self._loaded:
                row.set_loaded(*self._loaded[key])
            else:
                self._pool.start(_ThumbJob(key, self._signals))

    def _show_empty(self, text: str):
        self.heading.setText("Recent clips")
        self.empty.setText(text)
        self.empty.setMinimumHeight(200)
        self.empty.show()

    def _on_thumb(self, key: tuple, img, info):
        if self._keys.get(key[0]) != key:      # from an old list, or the file has changed
            return
        if info is not None and img is not None:   # anything missing is tried again next time
            self._loaded[key] = (img, info)
        self._rows[key[0]].set_loaded(img, info)

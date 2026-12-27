"""Screen 2: preview, timeline, and save."""
from __future__ import annotations

import os
import time
from pathlib import Path

from PySide6.QtCore import QEvent, QPointF, QSize, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QColor, QImage, QKeySequence, QPainter, QPainterPath, QPen, QShortcut
from PySide6.QtWidgets import (QApplication, QCheckBox, QFrame, QHBoxLayout, QLabel, QLineEdit,
                               QMessageBox, QProgressBar, QPushButton, QSizePolicy, QSlider,
                               QStyle, QVBoxLayout, QWidget)

from ..exporter import (ExportCancelled, ExportError, Exporter, can_overwrite, clean_stem,
                        delete_file, name_taken, output_suffix, renamed_path,
                        screenshot_path)
from ..log import log
from ..models import EditList
from ..player import MpvPlayer, PlayerUnavailable
from ..probe import MediaInfo, probe
from ..settings import Settings
from ..util import fmt_size, fmt_time, fmt_when
from ..waveform import WaveReader
from . import icons, taskbar, theme
from .timeline import Timeline
from .widgets import ElidedLabel


LONG_STEP = 0.5         # seconds, for Shift with a step key
SEEK_TIMEOUT = 1.0      # seconds to wait for the player to reach a seek target


class CheckBox(QCheckBox):
    """A checkbox drawn in the app's own style."""

    def __init__(self, text: str):
        super().__init__(text)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)

    def sizeHint(self):
        return QSize(self.fontMetrics().horizontalAdvance(self.text()) + 32, 28)

    def hitButton(self, pos):
        return self.rect().contains(pos)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        box = self.rect().adjusted(2, (self.height() - 18) // 2, 0, 0)
        box.setSize(QSize(18, 18))
        path = QPainterPath()
        path.addRoundedRect(box, 5, 5)
        if self.isChecked():
            p.fillPath(path, QColor(theme.ACCENT))
            p.setPen(QPen(QColor(theme.ON_ACCENT), 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            c = box.center()
            p.drawPolyline([QPointF(c.x() - 4.5, c.y()), QPointF(c.x() - 1.2, c.y() + 3.5),
                            QPointF(c.x() + 4.8, c.y() - 3.5)])
        else:
            p.setPen(QPen(QColor(theme.MUTED), 1.5))
            p.drawPath(path)
        p.setPen(QColor(theme.TEXT))
        p.drawText(self.rect().adjusted(30, 0, 0, 0), Qt.AlignVCenter | Qt.AlignLeft, self.text())


class ClickSlider(QSlider):
    """A slider whose handle jumps to wherever you click."""

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.setValue(QStyle.sliderValueFromPosition(
                self.minimum(), self.maximum(), int(e.position().x()), self.width()))
        super().mousePressEvent(e)


class NameEdit(QLineEdit):
    """The file name box. While it has the focus, keys type instead of being editor
    shortcuts; Enter, Esc or a click anywhere else gives the shortcuts back."""

    def __init__(self):
        super().__init__()
        self.setObjectName("name")
        self.setFocusPolicy(Qt.ClickFocus)        # never by itself, or Space would type
        self.setMaxLength(255)

    def event(self, e):
        if e.type() == QEvent.ShortcutOverride and not e.matches(QKeySequence.Save):
            e.accept()
            return True
        return super().event(e)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Escape):
            self.clearFocus()
        else:
            super().keyPressEvent(e)

    def focusInEvent(self, e):
        super().focusInEvent(e)
        QApplication.instance().installEventFilter(self)

    def focusOutEvent(self, e):
        super().focusOutEvent(e)
        QApplication.instance().removeEventFilter(self)

    def eventFilter(self, obj, e):
        if e.type() == QEvent.MouseButtonPress and isinstance(obj, QWidget) and obj is not self:
            self.clearFocus()
        return False


def confirm_delete(parent: QWidget, path: str) -> bool:
    """Asks the way Windows does before a permanent delete."""
    try:
        st = os.stat(path)
        details = f"\n{fmt_size(st.st_size)}  ·  {fmt_when(st.st_mtime)}"
    except OSError:
        details = ""
    box = QMessageBox(QMessageBox.Warning, "Delete File",
                      "Are you sure you want to permanently delete this file?\n\n"
                      f"{Path(path).name}{details}", parent=parent)
    return _answer(box, box.addButton(QMessageBox.Yes), box.addButton(QMessageBox.No))


def confirm_cancel_save(parent: QWidget) -> bool:
    """Asks before closing the window stops a save."""
    box = QMessageBox(QMessageBox.Warning, "Still saving",
                      "Your clip is still being saved.\n\nIf you close Trimmy now, the save is "
                      "cancelled and your trim is lost.", parent=parent)
    return _answer(box, box.addButton("Cancel save and close", QMessageBox.YesRole),
                   box.addButton("Keep saving", QMessageBox.NoRole))


def _answer(box: QMessageBox, yes: QPushButton, no: QPushButton) -> bool:
    """Show a box whose yes button destroys something. True if that one was clicked."""
    for b, name in ((yes, "danger"), (no, "pill")):
        b.setObjectName(name)
        b.style().unpolish(b)                 # named after Qt styled it, so style again
        b.style().polish(b)
    box.setDefaultButton(no)                  # so Enter or Esc never destroys
    box.setEscapeButton(no)
    box.exec()
    return box.clickedButton() is yes


class VideoArea(QWidget):
    """Where the player draws. mpv's own window on top of it is disabled, so
    Windows sends the clicks here."""
    clicked = Signal()

    def __init__(self):
        super().__init__()
        self.setAttribute(Qt.WA_NativeWindow)
        self.setAttribute(Qt.WA_StyledBackground)

    def mousePressEvent(self, e):
        e.accept()                        # otherwise the release goes to the window

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.rect().contains(e.position().toPoint()):
            self.clicked.emit()


class _ExportThread(QThread):
    progress = Signal(float)
    succeeded = Signal(str)
    failed = Signal(str)
    cancelled = Signal()

    def __init__(self, exporter, src, edit, info, settings, overwrite, new_stem=None,
                 no_audio=False):
        super().__init__()
        self.new_stem, self.no_audio = new_stem, no_audio
        self.exporter, self.args = exporter, (src, edit, info, settings, overwrite)

    def run(self):
        started = time.monotonic()
        try:
            res = self.exporter.run(*self.args, on_progress=self.progress.emit,
                                    new_stem=self.new_stem, no_audio=self.no_audio)
            log.info("Saved %s in %.1fs", res.output_path, time.monotonic() - started)
            self.succeeded.emit(res.output_path)
        except ExportCancelled:
            log.info("Export cancelled")
            self.cancelled.emit()
        except ExportError as e:
            log.error("Export failed: %s", e)
            self.failed.emit(str(e))
        except Exception as e:  # noqa: BLE001
            log.exception("Export failed unexpectedly")
            self.failed.emit(f"Unexpected error: {e}")


class _WaveThread(QThread):
    ready = Signal(object, object)            # this thread, its loudness values

    def __init__(self, path: str, duration: float):
        super().__init__()
        self.reader, self.args = WaveReader(), (path, duration)

    def run(self):
        try:
            self.ready.emit(self, self.reader.run(*self.args))
        except Exception:  # noqa: BLE001  (only a decoration is missing then)
            log.exception("Couldn't read the sound of %s", self.args[0])

    def stop(self):
        self.reader.cancel()
        self.wait()


class EditorView(QWidget):
    backRequested = Signal()
    saved = Signal(str)                   # path of the saved file
    deleted = Signal(str)                 # path of the file that is gone

    def __init__(self, settings: Settings):
        super().__init__()
        self.settings = settings
        self.player: MpvPlayer | None = None
        self.path = ""
        self.info: MediaInfo | None = None
        self.edit = EditList(1.0)
        self.cuts: list[float] = []
        self._drag_base = None
        self._undo: list = []
        self._redo: list = []
        self._playhead = 0.0
        self._reset_sync()
        self._exporting = False
        self._thread: _ExportThread | None = None
        self._exporter: Exporter | None = None
        self._wave: _WaveThread | None = None

        root = QVBoxLayout(self)
        root.setContentsMargins(28, 6, 28, 16)
        root.setSpacing(10)

        # top row
        top = QHBoxLayout()
        self.back_btn = QPushButton("  Clips")
        self.back_btn.setObjectName("ghost")
        icons.put(self.back_btn, "back", "MUTED", 18)
        self.back_btn.setCursor(Qt.PointingHandCursor)
        self.back_btn.clicked.connect(self.go_back)
        self.title = ElidedLabel()
        self.title.setObjectName("title")
        self.details = QLabel("")
        self.details.setObjectName("muted")
        top.addWidget(self.back_btn)
        top.addSpacing(8)
        top.addWidget(self.title)
        top.addStretch()
        top.addWidget(self.details)
        top.addSpacing(8)
        self.delete_btn = self._icon_btn("trash", "Delete this file", self.delete_clip)
        top.addWidget(self.delete_btn)
        root.addLayout(top)

        # video
        self.video = VideoArea()
        self.video.clicked.connect(self.toggle_play)
        self.video.setStyleSheet("background: #0a0a0b;")
        self.video.setMinimumHeight(280)
        vl = QVBoxLayout(self.video)
        self.video_msg = QLabel("")
        self.video_msg.setAlignment(Qt.AlignCenter)
        self.video_msg.setWordWrap(True)
        self.video_msg.setStyleSheet("color: #9a9aa2;")      # on black in every theme
        vl.addWidget(self.video_msg)
        root.addWidget(self.video, 1)

        # timeline
        self.timeline = Timeline()
        self.timeline.seekRequested.connect(self._on_seek)
        self.timeline.trimInRequested.connect(lambda t: self._drag_trim(self.edit.set_in, t))
        self.timeline.trimOutRequested.connect(lambda t: self._drag_trim(self.edit.set_out, t))
        self.timeline.sectionToggleRequested.connect(self.toggle_at)
        self.timeline.dragStarted.connect(self._drag_started)
        root.addWidget(self.timeline)

        # transport
        tr = QHBoxLayout()
        tr.setSpacing(6)
        self.step_back = self._icon_btn("step-back", "-0.05 (A)", lambda: self.step(False))
        self.play_btn = QPushButton()
        self.play_btn.setObjectName("play")
        self.play_btn.setFixedSize(38, 38)
        self.play_btn.setCursor(Qt.PointingHandCursor)
        self.play_btn.setFocusPolicy(Qt.NoFocus)
        self.play_btn.setToolTip("Play / pause (Space, or click the video)\n"
                                 "Play from the start handle (Shift+Space)")
        self.play_btn.clicked.connect(self.toggle_play)
        self.step_fwd = self._icon_btn("step-fwd", "+0.05 (D)", lambda: self.step(True))
        self.time_lbl = QLabel("0:00.00 / 0:00")
        self.time_lbl.setStyleSheet("font-weight: 600; padding-left: 10px;")
        self.keep_lbl = QLabel("")
        self.keep_lbl.setObjectName("muted")
        for w in (self.step_back, self.play_btn, self.step_fwd, self.time_lbl):
            tr.addWidget(w)
        tr.addStretch()
        tr.addWidget(self.keep_lbl)
        tr.addSpacing(18)
        self.shot_btn = self._icon_btn("camera", "Save this frame as a picture next to the clip, and copy it",
                                       self.screenshot)
        tr.addWidget(self.shot_btn)
        self.mute_btn = self._icon_btn("volume-2", "Mute (M)", self.toggle_mute)
        self.volume = ClickSlider(Qt.Horizontal)
        self.volume.setRange(0, 100)
        self.volume.setValue(max(0, min(100, int(settings.volume))))
        self.volume.setFixedWidth(110)
        self.volume.setFocusPolicy(Qt.NoFocus)
        self.volume.setCursor(Qt.PointingHandCursor)
        self.volume.setToolTip("Volume (↑ / ↓)")
        self.volume.valueChanged.connect(self._volume_changed)
        self._muted = bool(settings.muted)
        self._prefs_timer = QTimer(self)
        self._prefs_timer.setSingleShot(True)
        self._prefs_timer.setInterval(500)
        self._prefs_timer.timeout.connect(self._save_audio_prefs)
        tr.addWidget(self.mute_btn)
        tr.addWidget(self.volume)
        self._update_mute_icon()
        root.addLayout(tr)
        self._set_play_icon(False)

        line = QFrame()
        line.setObjectName("line")
        root.addWidget(line)

        # bottom bar
        bottom = QHBoxLayout()
        self.hint = QLabel("Space play  ·  A / D step  ·  Q / E trim  ·  S split  ·  X cut")
        self.hint.setObjectName("muted")
        self.hint.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)   # gives way first
        self.progress = QProgressBar()
        self.progress.setRange(0, 1000)
        self.progress.setTextVisible(False)
        self.progress.hide()
        self.status = ElidedLabel(color="MUTED")
        self.status.hide()
        self._status_timer = QTimer(self)
        self._status_timer.setSingleShot(True)
        self._status_timer.setInterval(3000)
        self._status_timer.timeout.connect(self.status.hide)
        self.name_edit = NameEdit()
        self.name_edit.setFixedWidth(210)
        self.name_edit.setToolTip("Type another name to rename the file when you save.\n"
                                  "Overwrite checked: the original is deleted.\n"
                                  "Overwrite unchecked: the original is kept.")
        self.name_suffix = QLabel("")
        self.name_suffix.setObjectName("muted")
        self.no_audio = CheckBox("No audio")
        self.no_audio.setToolTip("Checked: the saved clip has no sound.\n"
                                 "Unchecked again for every clip you open.")
        self.overwrite = CheckBox("Overwrite?")
        self.overwrite.setChecked(settings.overwrite)
        self.save_btn = QPushButton("  Save")
        self.save_btn.setObjectName("primary")
        self.save_btn.setToolTip("Save (Ctrl+S)")
        icons.put(self.save_btn, "save", "ON_ACCENT", 18)
        self.save_btn.setCursor(Qt.PointingHandCursor)
        self.save_btn.setFocusPolicy(Qt.NoFocus)
        self.save_btn.clicked.connect(self.save)
        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.setObjectName("pill")
        self.cancel_btn.setCursor(Qt.PointingHandCursor)
        self.cancel_btn.clicked.connect(self._cancel_export)
        self.cancel_btn.hide()
        bottom.addWidget(self.hint, 1)
        bottom.addWidget(self.progress, 1)
        bottom.addWidget(self.status)
        bottom.addSpacing(14)
        bottom.addWidget(self.name_edit)
        bottom.addWidget(self.name_suffix)
        bottom.addSpacing(14)
        bottom.addWidget(self.no_audio)
        bottom.addSpacing(14)
        bottom.addWidget(self.overwrite)
        bottom.addSpacing(14)
        bottom.addWidget(self.cancel_btn)
        bottom.addWidget(self.save_btn)
        root.addLayout(bottom)

        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._tick)

        # A, D, Q, E and X are there so everything can be done with the left hand
        for keys, fn in (("Space", self.toggle_play), ("Shift+Space", self.play_from_start),
                         ("A", lambda: self.step(False)), ("D", lambda: self.step(True)),
                         ("Shift+A", lambda: self.nudge(-LONG_STEP)), ("Shift+D", lambda: self.nudge(LONG_STEP)),
                         ("Q", self.mark_in), ("E", self.mark_out),
                         ("X", lambda: self.toggle_at(self._playhead)), ("Left", lambda: self.step(False)),
                         ("Right", lambda: self.step(True)),
                         ("Shift+Left", lambda: self.nudge(-LONG_STEP)), ("Shift+Right", lambda: self.nudge(LONG_STEP)),
                         ("I", self.mark_in), ("O", self.mark_out), ("S", self.split),
                         ("Shift+S", self.clear_splits),
                         ("Delete", lambda: self.toggle_at(self._playhead)),
                         ("Ctrl+Z", self.undo), ("Ctrl+Y", self.redo), ("Ctrl+Shift+Z", self.redo),
                         ("M", self.toggle_mute), ("Up", lambda: self._bump_volume(5)),
                         ("Down", lambda: self._bump_volume(-5)), ("Ctrl+S", self.save), ("Escape", self.go_back)):
            # holding a key repeats a step, but mustn't flip play or a cut on and off
            QShortcut(QKeySequence(keys), self, activated=fn,
                      autoRepeat=keys not in ("Space", "Shift+Space", "S", "X", "Delete", "M", "Shift+S", "Ctrl+S"))

    def _icon_btn(self, name, tip, slot):
        b = QPushButton()
        b.setObjectName("icon")
        icons.put(b, name)
        b.setToolTip(tip)
        b.setCursor(Qt.PointingHandCursor)
        b.setFocusPolicy(Qt.NoFocus)
        b.clicked.connect(slot)
        return b

    # ---- volume --------------------------------------------------------
    def _apply_audio(self):
        if self.player:
            self.player.set_volume(self.volume.value())
            self.player.set_mute(self._muted)

    def _update_mute_icon(self):
        v = self.volume.value()
        name = "volume-x" if (self._muted or v == 0) else ("volume-1" if v < 50 else "volume-2")
        icons.put(self.mute_btn, name, "MUTED" if self._muted else "TEXT")
        self.mute_btn.setToolTip("Unmute (M)" if self._muted else "Mute (M)")

    def _volume_changed(self, value: int):
        if self._muted and value > 0:
            self._muted = False            # moving the slider un-mutes
        self._apply_audio()
        self._update_mute_icon()
        self._prefs_timer.start()

    def toggle_mute(self):
        self._muted = not self._muted
        if not self._muted and self.volume.value() == 0:
            self.volume.setValue(50)
        self._apply_audio()
        self._update_mute_icon()
        self._prefs_timer.start()

    def _bump_volume(self, delta: int):
        self.volume.setValue(max(0, min(100, self.volume.value() + delta)))

    def _save_audio_prefs(self):
        self.settings.volume = self.volume.value()
        self.settings.muted = self._muted
        self.settings.save()

    def _set_play_icon(self, playing: bool):
        self._shown_playing = playing
        icons.put(self.play_btn, "pause" if playing else "play", "ACCENT", 18)

    @property
    def exporting(self) -> bool:
        return self._exporting

    # ---- opening / closing --------------------------------------------
    def open(self, path: str, info: MediaInfo | None = None):
        """info: what the picker already read about this file, to skip a second ffprobe."""
        self.path = path
        self.title.setText(Path(path).name)
        self.name_edit.setText(Path(path).stem)
        self.name_edit.setCursorPosition(0)
        self.name_edit.setPlaceholderText(Path(path).stem)
        self.name_suffix.setText(output_suffix(path))
        self.status.hide()
        self._sync_overwrite()
        try:
            self.info = info or probe(path)
        except Exception as e:  # noqa: BLE001
            log.error("Can't open %s: %s", path, e)
            self.go_back()                 # also stops the clip that was open before
            QMessageBox.warning(self, "Can't open this clip",
                                f"{Path(path).name} can't be read. It may be damaged, or still "
                                f"being recorded.\n\n{e}")
            return
        self.details.setText(f"{self.info.width}×{self.info.height}  ·  {self.info.fps:.0f} fps")
        log.info("Opened %s (%dx%d, %.2f fps, %.1fs, %d audio)", path, self.info.width,
                 self.info.height, self.info.fps, self.info.duration, self.info.audio_streams)
        self.no_audio.setChecked(False)
        self.no_audio.setEnabled(bool(self.info.audio_streams))
        self.edit = EditList(self.info.duration)
        self.cuts, self._undo, self._redo = [], [], []
        self._playhead = 0.0
        self._reset_sync()
        self._refresh()

        if self.player is None:
            try:
                self.player = MpvPlayer(self.video)
                self.video_msg.hide()
            except PlayerUnavailable as e:
                log.error("Video player unavailable: %s", e)
                self.video_msg.setText(str(e))
            self._apply_audio()
        if self.player:
            self.player.load(path)
        self._start_wave()
        self._timer.start()
        self.setFocus()

    # Reading the sound keeps the file open, so it has to stop wherever the player lets go.
    def _start_wave(self):
        self._stop_wave()
        self.timeline.set_wave([])
        if self.info.audio_streams:
            self._wave = _WaveThread(self.path, self.info.duration)
            self._wave.ready.connect(self._wave_ready)
            self._wave.start()

    def _stop_wave(self):
        if self._wave:
            self._wave.stop()
            self._wave = None

    def _wave_ready(self, thread: _WaveThread, levels: list[float]):
        if thread is self._wave:              # not one from a clip that was open before
            self.timeline.set_wave(levels)

    def _let_go(self):
        """Close the open file, so it can be replaced or deleted."""
        self._stop_wave()
        if self.player:
            self.player.unload()

    def _sync_overwrite(self):
        """.webm clips are saved as .mp4, so they can't replace the original."""
        allowed = can_overwrite(self.path)
        self.overwrite.setChecked(allowed and self.settings.overwrite)
        self.overwrite.setEnabled(allowed and not self._exporting)
        if allowed:
            self.overwrite.setToolTip("Unchecked: saves a copy next to the original.\n"
                                      "Checked: replaces the original file.")
        else:
            self.overwrite.setToolTip(".webm clips are saved as an .mp4 copy;\n"
                                      "the original is kept.")

    def go_back(self):
        if self._exporting:
            return
        self._timer.stop()
        self._let_go()
        self.backRequested.emit()

    def shutdown(self):
        self._timer.stop()
        if self._prefs_timer.isActive():
            self._prefs_timer.stop()
            self._save_audio_prefs()
        if self._exporter:
            self._exporter.cancel()
        if self._thread:
            # No time limit: quitting with the thread alive would crash, and a
            # cancelled export ends as soon as ffmpeg (or the encoder check) does.
            self._thread.wait()
        self._stop_wave()
        if self.player:
            self.player.shutdown()

    # ---- editing state -------------------------------------------------
    def _state(self):
        return (self.edit.snapshot(), list(self.cuts))

    def _push_undo(self, state=None):
        self._undo.append(state or self._state())
        self._undo = self._undo[-100:]
        self._redo.clear()

    def _restore(self, state):
        self.edit.load(state[0])
        self.cuts = list(state[1])
        self._refresh()

    def undo(self):
        if self._undo and not self._exporting:
            self._redo.append(self._state())
            self._restore(self._undo.pop())

    def redo(self):
        if self._redo and not self._exporting:
            self._undo.append(self._state())
            self._restore(self._redo.pop())

    def _drag_started(self):
        self._push_undo()
        self._drag_base = self.edit.snapshot()

    def _drag_trim(self, fn, t):
        # Each step starts again from the edit as it was when the drag began, so
        # passing over a middle cut and coming back doesn't erase the cut.
        if not self._exporting:
            self.edit.load(self._drag_base)
            fn(t)
            self._refresh()

    def _mark(self, fn):
        if not self._exporting:
            before = self._state()
            fn(self._playhead)
            if self._state() != before:          # it may already be there
                self._push_undo(before)
                self._refresh()

    def mark_in(self):
        self._mark(self.edit.start_at)

    def mark_out(self):
        self._mark(self.edit.end_at)

    def split(self):
        t = self._playhead
        if self._exporting or t < 0.2 or t > self.edit.duration - 0.2:
            return
        if any(abs(c - t) < 0.1 for c in self.cuts):
            return
        self._push_undo()
        self.cuts = sorted(self.cuts + [t])
        self._refresh()

    def clear_splits(self):
        """Remove every split, which brings back the sections cut between them.
        The start and end trim stay."""
        if self._exporting or not self.cuts:
            return
        self._push_undo()
        self.cuts = []
        self.edit.restore_within_trim(0.0, self.edit.duration)
        self._refresh()

    def _bounds(self):
        return [0.0] + self.cuts + [self.edit.duration]

    def toggle_at(self, t: float):
        if self._exporting:
            return
        b = self._bounds()
        for a, z in zip(b, b[1:]):
            if a <= t < z or (t >= z and z == b[-1]):
                before = self._state()
                # go by what's under the cursor: the section may be partly trimmed away
                if self.edit.is_kept(min(max(t, a), z - 1e-6)):
                    self.edit.remove(a, z)
                else:
                    self.edit.restore_within_trim(a, z)
                if self._state() != before:      # nothing to bring back outside the handles
                    self._push_undo(before)
                    self._refresh()
                return

    def _refresh(self):
        kept = [(r.start, r.end) for r in self.edit.kept]
        self.timeline.set_state(self.edit.duration, self.cuts, kept, self._playhead)
        total = self.edit.duration
        self.keep_lbl.setText(f"Keeping {fmt_time(self.edit.kept_duration)} of {fmt_time(total)}")
        self.save_btn.setEnabled(bool(kept) and not self._exporting)
        self._update_time()

    def _update_time(self):
        self.time_lbl.setText(f"{fmt_time(self._playhead, ms=True)}  /  {fmt_time(self.edit.duration)}")

    # ---- playback ------------------------------------------------------
    # Seeks take the player a moment, and until then it still reports the old
    # position. So while paused the playhead is the editor's own, and while playing
    # the player's position only counts once it has reached the last seek target.
    def _reset_sync(self):
        self._target: float | None = None    # where the last seek goes, until it gets there
        self._target_at = 0.0                # when that seek was sent
        self._unsent = False                 # the player refused the seek (file still loading)
        self._was_playing = False

    def _arrived(self, t: float) -> bool:
        if self._target is not None and not -0.1 <= t - self._target <= 0.5 \
                and time.monotonic() - self._target_at < SEEK_TIMEOUT:
            return False
        self._target = None
        return True

    def _show_playhead(self, t: float):
        self._playhead = t
        self.timeline.set_playhead(t)
        self._update_time()

    def _stopped(self):
        """Playback has just stopped: put the playhead where the player stopped."""
        if self._was_playing:
            self._was_playing = False
            t = self.player.position()
            if t is not None and self._arrived(t):
                self._show_playhead(t)

    def _pause(self):
        self.player.set_playing(False)
        self._stopped()
        self._set_play_icon(False)

    def toggle_play(self):
        if not self.player or self._exporting:
            return
        if not self.player.playing:
            if self.edit.kept and (self.player.at_end or not self.edit.is_kept(self._playhead)):
                nxt = next((r.start for r in self.edit.kept if r.start > self._playhead),
                           self.edit.kept[0].start)
                self._seek(nxt)
            self._play()
        else:
            self._pause()

    def play_from_start(self):
        if self.player and not self._exporting and self.edit.kept:
            self._seek(self.edit.kept[0].start)
            self._play()

    def _play(self):
        self.player.set_playing(True)
        self._was_playing = True
        self._set_play_icon(True)

    def step(self, forward: bool):
        if self.player and not self._exporting:
            self._pause()
            self._seek(min(max(self._playhead + (0.05 if forward else -0.05), 0), self.edit.duration))

    def nudge(self, seconds: float):
        if self._exporting:
            return
        self._seek(min(max(self._playhead + seconds, 0), self.edit.duration))

    def _seek(self, t: float):
        self._show_playhead(t)
        if self.player:
            self._target, self._target_at = t, time.monotonic()
            self._unsent = self.player.seek(t) is False

    def _on_seek(self, t: float):
        if not self._exporting:
            self._seek(t)

    def _tick(self):
        if not self.player or self.timeline.dragging or self._exporting:
            return
        t = self.player.position()
        if t is None:
            return
        if self._unsent:
            self._seek(self._playhead)
        playing = self.player.playing
        if playing != self._shown_playing:
            self._set_play_icon(playing)
        if not playing:
            self._stopped()                       # the player stops itself at the end of the file
            return
        self._was_playing = True
        if not self._arrived(t):
            return
        if self.edit.kept and not self.edit.is_kept(t):
            nxt = next((r.start for r in self.edit.kept if r.start > t), None)
            if nxt is None:                       # ran past the last kept section
                self._pause()
                self._seek(self.edit.kept[-1].end)
                return
            # preview skips cut sections; a seek can land a hair early, so don't repeat it
            if nxt - t > 0.1:
                self._seek(nxt)
                return
        if abs(t - self._playhead) > 1e-3:
            self._show_playhead(t)

    def screenshot(self):
        if not self.player or self._exporting:
            return
        path = screenshot_path(self.path, self._playhead)
        try:
            self.player.screenshot(path)
        except Exception as e:  # noqa: BLE001
            log.error("Couldn't save the picture %s: %s", path, e)
            self.flash("The picture couldn't be saved")
            return
        log.info("Saved picture %s", path)
        image = QImage(path)
        if not image.isNull():
            QApplication.clipboard().setImage(image)
        self.flash(f"{'Saved' if image.isNull() else 'Saved and copied'} {Path(path).name}")

    # ---- deleting ------------------------------------------------------
    def delete_clip(self):
        """Delete the open file for good, after asking."""
        if self._exporting or not self.path:
            return
        if self.player:
            self._pause()
        path = self.path
        if not confirm_delete(self, path) or self.path != path:
            return
        self._let_go()
        try:
            delete_file(path)
        except OSError as e:
            log.error("Couldn't delete %s: %s", path, e)
            self._restore_player()
            QMessageBox.warning(self, "Couldn't delete", f"{Path(path).name} couldn't be deleted "
                                f"(is it open in another program?):\n{e}")
            return
        self._timer.stop()
        self.deleted.emit(path)

    # ---- saving --------------------------------------------------------
    def _new_stem(self) -> str | None:
        """The name typed in the box, or None if it's still the file's own.
        Raises ValueError if it can't be used."""
        own = Path(self.path).stem
        if self.name_edit.text() == own:       # as it is, even if it couldn't be typed
            return None
        stem = clean_stem(self.name_edit.text(), output_suffix(self.path))
        return stem if stem and stem != own else None

    def save(self):
        if self._exporting or not self.info or not self.edit.kept:
            return
        overwrite = self.overwrite.isChecked()
        try:
            new_stem = self._new_stem()
        except ValueError as e:
            self.flash(str(e))
            return
        no_audio = self.no_audio.isChecked()
        if self.edit.is_untouched and not new_stem and not no_audio:
            self.flash("Nothing trimmed yet")
            return
        if new_stem and name_taken(self.path, new_stem, overwrite):
            self.flash(f"{Path(renamed_path(self.path, new_stem)).name} already exists")
            return
        if can_overwrite(self.path):     # a .webm clip mustn't reset the preference
            self.settings.overwrite = overwrite
            self.settings.save()
        if self.player:
            self._pause()
        if overwrite:
            self._let_go()
        self._set_exporting(True)
        self._exporter = Exporter()
        self._thread = _ExportThread(self._exporter, self.path, self.edit, self.info,
                                     self.settings, overwrite, new_stem, no_audio)
        self._thread.progress.connect(self._show_progress)
        self._thread.succeeded.connect(self._export_done)
        self._thread.failed.connect(self._export_failed)
        self._thread.cancelled.connect(self._export_cancelled)
        self._thread.start()

    def _show_progress(self, fraction: float):
        self.progress.setValue(int(fraction * 1000))
        taskbar.show_progress(int(self.window().winId()), fraction)

    def _cancel_export(self):
        if self._exporter:
            self.cancel_btn.setEnabled(False)
            self._exporter.cancel()

    def _set_exporting(self, on: bool):
        self._exporting = on
        self.hint.setVisible(not on)
        self.progress.setVisible(on)
        self.cancel_btn.setVisible(on)
        self.cancel_btn.setEnabled(True)
        self.save_btn.setVisible(not on)
        self.overwrite.setEnabled(not on and can_overwrite(self.path))
        self.no_audio.setEnabled(not on and bool(self.info.audio_streams))
        self.shot_btn.setEnabled(not on)
        self.timeline.setEnabled(not on)
        self.name_edit.setEnabled(not on)
        self.delete_btn.setEnabled(not on)
        if on:
            self._show_progress(0.0)
            self.status.hide()
        else:
            taskbar.show_progress(int(self.window().winId()), None)
        self._refresh()

    def _export_done(self, out_path: str):
        self._set_exporting(False)
        self._timer.stop()
        self._let_go()
        self.saved.emit(out_path)

    def _restore_player(self):
        if not Path(self.path).exists():
            return
        if self.player:
            self._reset_sync()
            self.player.load(self.path, at=self._playhead)
        if not self._wave:                    # it was stopped to let go of the file
            self._start_wave()

    def _export_failed(self, msg: str):
        self._set_exporting(False)
        self._restore_player()
        QMessageBox.warning(self, "Couldn't save", msg)

    def _export_cancelled(self):
        self._set_exporting(False)
        self._restore_player()
        self.flash("Save cancelled")

    def flash(self, text: str):
        self.status.setText(text)
        self.status.show()
        self._status_timer.start()             # again from 0 if a message was still showing

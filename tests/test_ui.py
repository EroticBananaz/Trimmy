"""Offscreen UI smoke test (no libmpv needed). Saves screenshots to a
"trimmy-shots" folder in the system temp directory (the path is printed at the end).
Run:  python -m tests.test_ui"""
import os, subprocess, sys, tempfile, time
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from pathlib import Path

from PySide6.QtCore import QCoreApplication, QEventLoop, QMimeData, QPoint, QPointF, Qt, QTimer, QUrl
from PySide6.QtGui import QDragEnterEvent, QDropEvent, QImage, QKeySequence
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from tests.test_engine import make_clip, check
from trimmy import log as trimmy_log, updates, __version__
from trimmy.settings import THEMES, Settings
from trimmy.ui.mainwindow import MainWindow
from trimmy.ui.picker import prune_thumbs, thumbs_dir
import trimmy.ui.editor as editor_mod
import trimmy.ui.mainwindow as mainwindow_mod
import trimmy.ui.picker as picker_mod
import trimmy.ui.titlebar as titlebar_mod
from trimmy.ui import icons, theme
from trimmy.probe import probe


def wait(ms):
    loop = QEventLoop(); QTimer.singleShot(ms, loop.quit); loop.exec()


def drop(win, *paths):
    """Drag files onto the window as Explorer does. True if the window takes them."""
    mime = QMimeData(); mime.setUrls([QUrl.fromLocalFile(p) for p in paths])
    args = (Qt.CopyAction | Qt.MoveAction, mime, Qt.LeftButton, Qt.NoModifier)
    enter = QDragEnterEvent(QPoint(400, 300), *args)
    QCoreApplication.sendEvent(win, enter)
    if not enter.isAccepted():
        return False
    e = QDropEvent(QPointF(400, 300), *args)
    QCoreApplication.sendEvent(win, e); wait(300)
    return e.isAccepted() and e.dropAction() == Qt.CopyAction


class LagPlayer:
    """Like the real player, it keeps reporting the old position for a moment after a seek."""
    LAG = 0.12

    def __init__(self, pos=0.0, end=60.0):
        self.end, self.playing, self.loaded_at, self.unloaded = end, False, None, False
        self._pos, self._at, self._pending = pos, time.monotonic(), None

    @property
    def at_end(self): return self.position() >= self.end

    def _advance(self):
        now = time.monotonic()
        if self.playing:
            self._pos = min(self._pos + now - self._at, self.end)
        self._at = now
        if self._pending and now >= self._pending[1]:
            self._pos, self._pending = self._pending[0], None

    def position(self): self._advance(); return self._pos
    def seek(self, t, exact=True): self._advance(); self._pending = (t, time.monotonic() + self.LAG); return True
    def set_playing(self, v): self._advance(); self.playing = v
    def load(self, path, at=0.0): self.__init__(0.0, self.end); self.loaded_at = at; self.seek(at)
    def unload(self): self.playing, self.unloaded = False, True
    def set_volume(self, v): pass
    def set_mute(self, m): pass
    def screenshot(self, path): img = QImage(64, 36, QImage.Format_RGB32); img.fill(Qt.red); img.save(path)
    def shutdown(self): pass


def main():
    shots = Path(tempfile.gettempdir()) / "trimmy-shots"; shots.mkdir(parents=True, exist_ok=True)
    latest, asked = [""], []                 # the update check never goes online in tests
    updates.check = lambda on_done: (asked.append(1),
                                     QTimer.singleShot(50, lambda: on_done(latest[0] or None)))
    app = QApplication([])
    with tempfile.TemporaryDirectory() as d:
        os.environ["APPDATA"] = d
        clips = []
        for i, n in enumerate(["2108.26.mp4", "2054.11.mp4", "1932.03.mp4"]):
            p = os.path.join(d, n); make_clip(p, seconds=60 + i * 30); clips.append(p)
            os.utime(p, (time.time() - i * 5000, time.time() - i * 5000))
        s = Settings(last_folder=d, encoder="x264")
        theme.apply(s)
        w = MainWindow(s); w.show(); wait(2500)
        w.grab().save(str(shots / "picker.png"))
        check("picker lists 3 clips", len(w.picker._rows) == 3)
        check("picker newest first", list(w.picker._rows)[0].endswith("2108.26.mp4"))

        # resize cursor at the window edge doesn't stick once the pointer moves inside
        QTest.mouseMove(w, QPoint(2, 300)); wait(50)
        check("window edge shows a resize cursor", w.cursor().shape() == Qt.SizeHorCursor)
        QTest.mouseMove(w, QPoint(300, 20)); wait(50)
        check("resize cursor is gone over the title bar",
              w.childAt(300, 20).cursor().shape() == Qt.ArrowCursor)
        QTest.mouseMove(w, QPoint(2, 300)); wait(50)
        host = w.picker.list_host                    # the empty part of the list, below the rows
        spot = host.mapTo(w, QPoint(host.width() // 2, host.height() - 20))
        QTest.mouseMove(w, spot); wait(50)
        check("resize cursor is gone over the clip list",
              w.childAt(spot) is host and host.cursor().shape() == Qt.ArrowCursor)

        # thumbnail cache: thumbnails still in use are kept, old unused ones go
        month_ago = time.time() - 40 * 86400
        thumbs = sorted(thumbs_dir().glob("*.jpg"))
        check("thumbnails are cached", len(thumbs) == 3)
        for f in thumbs:
            os.utime(f, (month_ago, month_ago))
        w.picker._loaded.clear()                 # as on a new launch: thumbnails come from disk
        w.picker.refresh(); wait(1500)
        unused = thumbs_dir() / "unused.jpg"; unused.write_bytes(b"old thumbnail")
        os.utime(unused, (month_ago, month_ago))
        (thumbs_dir() / "notes.txt").write_text("not a thumbnail")
        os.utime(thumbs_dir() / "notes.txt", (month_ago, month_ago))
        prune_thumbs()
        check("old unused thumbnail is deleted, ones in use are kept",
              sorted(p.name for p in thumbs_dir().iterdir())
              == sorted([f.name for f in thumbs] + ["notes.txt"]))

        # coming back to the list doesn't read unchanged clips again
        probed = []
        real_probe = picker_mod.probe
        def counting_probe(path):
            probed.append(os.path.basename(path)); return real_probe(path)
        picker_mod.probe = editor_mod.probe = counting_probe
        w.picker.refresh()
        check("unchanged clips are shown at once, without ffprobe",
              all(r.length.text() for r in w.picker._rows.values()) and not probed)
        make_clip(os.path.join(d, "added.mp4"), seconds=5)
        os.utime(clips[1])                           # counts as changed
        w.picker.refresh(); wait(1500)
        check("only new and changed clips are read",
              sorted(probed) == ["2054.11.mp4", "added.mp4"] and len(w.picker._rows) == 4
              and all(r.length.text() for r in w.picker._rows.values()))
        os.remove(os.path.join(d, "added.mp4")); probed.clear()
        for _ in range(6):
            w.picker._loaded.clear(); w.picker.refresh()
        wait(1500)
        check("jobs queued for an old list are dropped", len(probed) < 18
              and all(r.length.text() for r in w.picker._rows.values()))
        probed.clear()

        w.picker.clipChosen.emit(clips[0]); wait(300)
        ed = w.editor
        check("the editor reuses what the list read", not probed)
        picker_mod.probe, editor_mod.probe = real_probe, real_probe
        check("editor opened", ed.info is not None and abs(ed.info.duration - 60) < 1)
        tl = ed.timeline
        W = tl.width()
        x = lambda t: int(16 + t / 60 * (W - 32))
        # drag in-handle to 5s, out-handle to 50s
        QTest.mousePress(tl, Qt.LeftButton, Qt.NoModifier, QPoint(x(0) - 5, 40)); 
        QTest.mouseMove(tl, QPoint(x(5) - 5, 40)); QTest.mouseRelease(tl, Qt.LeftButton, Qt.NoModifier, QPoint(x(5) - 5, 40))
        check("in-handle drag trims start", abs(ed.edit.kept[0].start - 5) < 0.2)
        QTest.mousePress(tl, Qt.LeftButton, Qt.NoModifier, QPoint(x(60) + 5, 40))
        QTest.mouseMove(tl, QPoint(x(50) + 5, 40)); QTest.mouseRelease(tl, Qt.LeftButton, Qt.NoModifier, QPoint(x(50) + 5, 40))
        check("out-handle drag trims end", abs(ed.edit.kept[-1].end - 50) < 0.2)
        check("each handle drag is one undo step", len(ed._undo) == 2)
        # clicking a handle without dragging leaves the trim and the undo history alone
        before = ed._state()
        for hx in (int(tl._x(ed.edit.kept[0].start)) - 5, int(tl._x(ed.edit.kept[-1].end)) + 5):
            QTest.mouseClick(tl, Qt.LeftButton, Qt.NoModifier, QPoint(hx, 40))
        check("clicking a handle doesn't move it", ed._state() == before and len(ed._undo) == 2)
        # split at 20 and 30, cut the middle
        for t in (20, 30):
            ed._seek(t); ed.split()
        QTest.mouseDClick(tl, Qt.LeftButton, Qt.NoModifier, QPoint(x(25), 40))
        check("double-click cuts middle section", len(ed.edit.kept) == 2)
        ed.undo(); check("undo restores section", len(ed.edit.kept) == 1)
        ed.redo(); check("redo re-cuts", len(ed.edit.kept) == 2)
        # start trimmed past the first section's midpoint: double-click still cuts what's kept
        state = ed._state()
        ed.edit.set_in(14); ed._refresh()
        QTest.mouseDClick(tl, Qt.LeftButton, Qt.NoModifier, QPoint(x(17), 40))
        check("double-click cuts a partly trimmed section", abs(ed.edit.kept[0].start - 30) < 0.01)
        QTest.mouseDClick(tl, Qt.LeftButton, Qt.NoModifier, QPoint(x(10), 40))
        check("double-click on a removed part brings the section back, up to the trim",
              abs(ed.edit.kept[0].start - 14) < 0.01 and abs(ed.edit.kept[0].end - 20) < 0.01)
        n = len(ed._undo)
        QTest.mouseDClick(tl, Qt.LeftButton, Qt.NoModifier, QPoint(x(10), 40))
        check("double-click on the trimmed-away start does nothing",
              abs(ed.edit.kept[0].start - 14) < 0.01 and len(ed._undo) == n)
        ed.undo(); ed.undo()
        check("undo brings back the trim point too",
              abs(ed.edit.kept[0].start - 14) < 0.01 and abs(ed.edit.trim_in - 14) < 0.01)
        ed._restore(state)
        # cut the first section and bring it back: the start trim survives
        QTest.mouseDClick(tl, Qt.LeftButton, Qt.NoModifier, QPoint(x(12), 40))
        QTest.mouseDClick(tl, Qt.LeftButton, Qt.NoModifier, QPoint(x(12), 40))
        check("cut then restore keeps the start trim", abs(ed.edit.kept[0].start - 5) < 0.6)
        ed._seek(40); ed.split()
        QTest.mouseDClick(tl, Qt.LeftButton, Qt.NoModifier, QPoint(x(45), 40))
        QTest.mouseDClick(tl, Qt.LeftButton, Qt.NoModifier, QPoint(x(45), 40))
        check("cut then restore keeps the end trim", abs(ed.edit.kept[-1].end - 50) < 0.6)
        ed._restore(state)
        # drag a handle past the middle cut and back, in one drag: the cut survives
        want, n = ed.edit.kept, len(ed._undo)
        for grab, far in ((x(5) - 5, x(35) - 5), (x(50) + 5, x(25) + 5)):
            QTest.mousePress(tl, Qt.LeftButton, Qt.NoModifier, QPoint(grab, 40))
            QTest.mouseMove(tl, QPoint(far, 40))
            passed = len(ed.edit.kept) == 1
            QTest.mouseMove(tl, QPoint(grab, 40))
            QTest.mouseRelease(tl, Qt.LeftButton, Qt.NoModifier, QPoint(grab, 40))
            got = ed.edit.kept
            check("dragging a handle past a middle cut and back keeps the cut",
                  passed and len(got) == 2 and all(abs(g.start - k.start) < 0.2 and
                  abs(g.end - k.end) < 0.2 for g, k in zip(got, want)))
        check("each of those drags is one undo step", len(ed._undo) == n + 2)
        ed._restore(state)
        ed._seek(12.5); wait(100)
        w.grab().save(str(shots / "editor.png"))

        # marking the start where it already is adds no undo step
        n = len(ed._undo); ed.mark_in(); once = len(ed._undo); ed.mark_in()
        check("setting the start twice is one undo step", once == n + 1 and len(ed._undo) == once)
        ed.undo()

        # Q past the end handle, as one undo step
        ed.edit.keep_only(5, 10); ed._refresh(); ed._seek(20); n = len(ed._undo); ed.mark_in()
        check("Q past the end handle keeps from there to the end", len(ed._undo) == n + 1
              and [(r.start, r.end) for r in ed.edit.kept] == [(20, ed.edit.duration)])
        ed._restore(state); ed._undo.clear(); ed._seek(12.5); wait(100)

        check("the waveform is on the timeline", len(ed.timeline._wave) > 1000)

        # themes: switching repaints everything at once and is remembered
        check("the theme list matches the settings", THEMES == tuple(theme.NAMES) == tuple(theme._COLORS))
        def contrast(a, b):
            hi, lo = sorted((theme.luminance(a), theme.luminance(b)), reverse=True)
            return (hi + 0.05) / (lo + 0.05)
        thumb = next(iter(w.picker._rows.values())).thumb
        picture = thumb.pixmap().toImage()
        for name in THEMES:
            w.set_theme(name); wait(50)
            shot = w.grab().toImage()
            check(f"theme {name}: window, icons and thumbnails", shot.pixelColor(2, 2).name() == theme.BG
                  and shot.pixelColor(w.width() // 2, 25).name() == theme.BG
                  and Settings.load().theme == name and thumb.pixmap().toImage() == picture)
            worst = min(contrast(theme.TEXT, theme.PANEL_HI), contrast(theme.MUTED, theme.BG),
                        contrast(theme.MUTED, theme.PANEL), contrast(theme.ACCENT, theme.PANEL),
                        contrast(theme.ACCENT, theme.BG), contrast(theme.ON_ACCENT, theme.ACCENT))
            check(f"theme {name}: text is easy to read ({worst:.1f}:1)", worst >= 4.5)
        w.set_theme("green")

        # volume + mute (fake player records what it's told)
        class Fake:
            playing = False
            def __init__(self): self.calls = []
            def set_volume(self, v): self.calls.append(("vol", v))
            def set_mute(self, m): self.calls.append(("mute", m))
            def position(self): return None
            def seek(self, *a, **k): pass
            def unload(self): pass
            def set_playing(self, v): pass
        fake = ed.player = Fake()
        ed.volume.setValue(35)
        check("slider sends volume to player", ("vol", 35) in fake.calls)
        ed.toggle_mute()
        check("mute button mutes", ed._muted and fake.calls[-1] == ("mute", True))
        ed.volume.setValue(60)
        check("moving slider unmutes", not ed._muted and fake.calls[-1] == ("mute", False))
        ed.toggle_mute(); ed.toggle_mute()
        ed._bump_volume(-5); check("down key lowers volume", ed.volume.value() == 55)
        ed.toggle_mute(); ed._save_audio_prefs()
        saved = Settings.load()
        check("volume and mute persist", saved.volume == 55 and saved.muted is True)
        ed.toggle_mute()
        w.grab().save(str(shots / "editor_volume.png"))
        ed.player = None

        # the playhead keeps its place while the player is still catching up with a seek
        state, seen = ed._state(), []
        real_set = ed.timeline.set_playhead
        def record(t):
            seen.append(t); real_set(t)
        ed.timeline.set_playhead = record
        backwards = lambda: any(b < a - 1e-3 for a, b in zip(seen, seen[1:]))
        ed.edit.reset(); ed.cuts = []; ed._refresh()
        ed.player = LagPlayer(10)
        ed._seek(10); wait(200); seen.clear()
        for _ in range(20):
            ed.step(True); wait(30)
        wait(250)
        check("20 quick steps move exactly one second", abs(ed._playhead - 11) < 1e-6 and not backwards())
        ed._seek(10); wait(200); seen.clear()
        for _ in range(5):
            ed.nudge(1.0); wait(60)
        wait(250)
        check("5 quick one-second jumps move 5 seconds", abs(ed._playhead - 15) < 1e-6 and not backwards())
        ed.toggle_play(); wait(200); seen.clear()
        ed.nudge(1.0); wait(60); ed.nudge(1.0); wait(400)
        check("jumping ahead while playing never goes backwards",
              ed._playhead > 17 and not backwards())
        ed.toggle_play(); wait(100)
        check("pausing leaves the playhead where the player stopped",
              not ed.player.playing and abs(ed._playhead - ed.player.position()) < 1e-6)
        QTest.mouseClick(ed.video, Qt.LeftButton); playing = ed.player.playing
        QTest.mouseClick(ed.video, Qt.LeftButton)
        check("clicking the video plays and pauses", playing and not ed.player.playing)
        QTest.mouseClick(ed.video, Qt.RightButton)
        check("a right click on the video does nothing", not ed.player.playing)
        ed.edit.remove(20, 30); ed._refresh(); ed._seek(19.8); wait(200); seen.clear()
        ed.toggle_play(); wait(700); ed.toggle_play()
        check("the preview jumps over a cut once", ed._playhead > 30 and not backwards()
              and not any(20.1 < t < 30 for t in seen))
        ed.edit.reset(); ed.edit.set_out(40); ed._refresh(); ed._seek(40); wait(200)
        ed.toggle_play(); wait(400)
        check("play at the end starts over", ed.player.playing and 0 < ed._playhead < 2)
        ed._seek(39.8); wait(700)
        check("playback stops at the end of the kept part",
              not ed.player.playing and abs(ed._playhead - 40) < 1e-6)
        # play at the very end of the file: the player stops again before the editor looks
        ed.edit.reset(); ed._refresh(); ed._seek(59.99); wait(200)
        icons_set, real_put = [], icons.put
        def record_icon(w, name, *a):
            icons_set.append(name); real_put(w, name, *a)
        icons.put = record_icon
        ed.toggle_play(); ed.player.set_playing(False); wait(150)
        icons.put = real_put
        check("the play button doesn't get stuck on pause", icons_set == ["pause", "play"])
        ed.edit.set_out(40); ed._refresh()
        # nothing trimmed and played to the last frame, where mpv ignores "play": start over
        ed.edit.reset(); ed._refresh(); ed._seek(59.8); wait(200); ed.toggle_play(); wait(500)
        stopped = not ed.player.playing; ed.player.end -= 0.02        # just short of the length
        ed.toggle_play(); wait(300)
        check("Space at the end of an untrimmed clip plays from the start",
              stopped and ed.player.playing and ed._playhead < 2)
        ed._pause(); ed.edit.set_out(40); ed._refresh()
        # Shift+Space: from the start handle, paused or playing
        ed.edit.set_in(10); ed._refresh(); ed._seek(30); wait(200)
        ed.play_from_start(); wait(400)
        paused = ed.player.playing and 10 < ed._playhead < 11
        ed._seek(30); wait(300); ed.play_from_start(); wait(400)
        check("Shift+Space plays from the start handle",
              paused and ed.player.playing and 10 < ed._playhead < 11)
        ed._pause(); ed.edit.set_in(0); ed._refresh()
        ed._seek(12.5); ed.shot_btn.click()
        shot = Path(d) / "2108.26_0m12.50s.png"
        copied = QApplication.clipboard().image()
        check("the camera button saves and copies a picture and says so", shot.exists()
              and (copied.width(), copied.height()) == (64, 36)
              and ed.status.text() == f"Saved and copied {shot.name}")
        # a cancelled save that had to close the file opens it again at the same place
        ed._seek(25); wait(200)
        ed.overwrite.setChecked(True); ed.save(); ed._cancel_export()
        for _ in range(100):
            wait(50)
            if not ed._exporting: break
        wait(300)
        check("a cancelled save keeps the playhead", not ed._exporting and ed.player.loaded_at == 25
              and ed._playhead == 25 and os.path.exists(clips[0]))
        ed.player = None
        ed.timeline.set_playhead = real_set
        ed.overwrite.setChecked(False); ed._restore(state); ed._undo.clear()

        # log button in the title bar
        trimmy_log.setup(); trimmy_log.log.info("hello from the test")
        w.titlebar.log_btn.click(); wait(200)
        lv = w._log_view
        check("log button opens the log window", lv is not None and lv.isVisible())
        check("log window shows the log file", "hello from the test" in lv.text.toPlainText())
        trimmy_log.log.info("a later line"); wait(1300)
        check("log window follows new lines", "a later line" in lv.text.toPlainText())
        try:
            raise RuntimeError("boom in a handler")
        except RuntimeError:
            stderr, sys.stderr = sys.stderr, None      # as under Trimmy.pyw
            sys.excepthook(*sys.exc_info())
            sys.stderr = stderr
        check("uncaught errors land in the log", "Uncaught error" in trimmy_log.read_log()
              and "boom in a handler" in trimmy_log.read_log())
        wait(1300); lv.grab().save(str(shots / "log.png"))
        w.grab().save(str(shots / "titlebar_log.png"))
        lv.close()

        # save as copy
        got = []
        w.editor.saved.connect(got.append)
        w.editor.overwrite.setChecked(False)
        ed.no_audio.setChecked(True)
        ed.save();
        check("No audio can't be changed while saving", not ed.no_audio.isEnabled())
        at = ed._playhead; ed.nudge(1.0)
        check("nudge is ignored while saving", ed._exporting and ed._playhead == at)
        check("a file dropped while saving is refused", not drop(w, clips[1]) and ed.path == clips[0])
        asked, real_ask = [], mainwindow_mod.confirm_cancel_save
        mainwindow_mod.confirm_cancel_save = lambda parent: bool(asked.append(1))
        check("closing during a save asks, and can keep saving",
              not w.close() and asked == [1] and w.isVisible() and ed._exporting)
        for _ in range(100):
            wait(100)
            if got: break
        check("save finished", bool(got))
        out = Path(d) / "2108.26_trimmed.mp4"
        check("copy exists in same folder", out.exists())
        if out.exists():
            check("copy length ~35s", abs(probe(str(out)).duration - 35) < 0.8)
            check("No audio saves without sound", probe(str(out)).audio_streams == 0)
        check("returned to picker", w.stack.currentWidget() is w.picker)
        logged = trimmy_log.read_log()
        check("the save is logged with its ffmpeg command",
              "Export (x264, copy):" in logged and "Saved " in logged and "2108.26_trimmed.mp4" in logged)
        shown = []
        real_show, picker_mod.show_in_folder = picker_mod.show_in_folder, shown.append
        check("the saved message has a Show in folder button",
              w.picker.toast.text() == "Saved 2108.26_trimmed.mp4" and w.picker.show_btn.isVisible())
        w.picker.show_btn.click()
        check("Show in folder points at the saved file",
              len(shown) == 1 and os.path.samefile(shown[0], out))
        picker_mod.show_in_folder = real_show
        w.picker.copy_btn.click()
        urls = QApplication.clipboard().mimeData().urls()
        check("Copy file puts the saved file on the clipboard and says so", len(urls) == 1
              and os.path.samefile(urls[0].toLocalFile(), out)
              and w.picker.toast.text().startswith("Copied (") and w.picker.show_btn.isVisible())
        launched = []
        real_popen, picker_mod.subprocess.Popen = picker_mod.subprocess.Popen, launched.append
        picker_mod.show_in_folder("C:/my clips/a, b.mp4")
        picker_mod.subprocess.Popen = real_popen
        check("Explorer gets the quoted path", launched == ['explorer /select,"C:\\my clips\\a, b.mp4"'])
        w.picker._toast_timer.timeout.emit()
        check("the button goes away with the message",
              not w.picker.toast.text() and not w.picker.show_btn.isVisible()
              and not w.picker.copy_btn.isVisible())
        w.picker.show_toast("Saved 2108.26_trimmed.mp4", str(out))
        wait(2500); w.grab().save(str(shots / "picker_after.png"))
        # remembered window size
        w.resize(1010, 700)
        w.close()
        saved = Settings.load()
        check("closing without a save doesn't ask", asked == [1])
        mainwindow_mod.confirm_cancel_save = real_ask
        check("window size saved on close", (saved.win_w, saved.win_h) == (1010, 700))
        w2 = MainWindow(saved); w2.show_with_saved_state(); wait(200)
        check("window size restored", (w2.width(), w2.height()) == (1010, 700))
        check("off-screen position is rejected", not w2._title_visible_at(99999, 99999, 800))
        check("on-screen position is accepted", w2._title_visible_at(10, 10, 800))
        # a file passed on the command line ("Edit with Trimmy") opens in the editor
        check("starts on the clip list", w2.stack.currentWidget() is w2.picker)
        w2.open_file(clips[1]); wait(300)
        check("a given file opens straight in the editor", w2.stack.currentWidget() is w2.editor
              and w2.editor.path == clips[1] and abs(w2.editor.info.duration - 90) < 1)
        # files dropped on the window
        notes = os.path.join(d, "notes.txt"); Path(notes).write_text("x")
        check("dropping something else is refused", not drop(w2, notes) and w2.editor.path == clips[1])
        check("dropping a video on an open clip switches to it", drop(w2, notes, clips[2], clips[0])
              and w2.editor.path == clips[2] and abs(w2.editor.info.duration - 120) < 1)
        w2.editor.go_back()
        check("dropping a video on the clip list opens it", drop(w2, clips[0])
              and w2.stack.currentWidget() is w2.editor and w2.editor.path == clips[0])
        check("the folder box leaves drops to the window", not w2.picker.path_edit.acceptDrops())
        # the file name box
        e2, box = w2.editor, w2.editor.name_edit
        check("the name box holds the file's name", box.text() == "2108.26"
              and e2.name_suffix.text() == ".mp4" and not box.hasFocus())
        QApplication.setActiveWindow(w2)
        QTest.mouseClick(box, Qt.LeftButton); box.selectAll()
        before = e2._state()
        QTest.keyClicks(box, "so it is xaqed")       # nearly all of these are editor shortcuts
        QTest.keyClick(box, Qt.Key_Left); QTest.keyClick(box, Qt.Key_Delete)
        check("typing a name doesn't trigger shortcuts",
              box.text() == "so it is xaqe" and e2._state() == before and e2._playhead == 0)
        QTest.keyClick(box, Qt.Key_Escape)
        check("Esc leaves the box, not the clip", not box.hasFocus()
              and w2.stack.currentWidget() is e2)
        QTest.mouseClick(box, Qt.LeftButton)
        QTest.mouseClick(e2.timeline, Qt.LeftButton, Qt.NoModifier, QPoint(300, 40))
        check("a click elsewhere leaves the box too", not box.hasFocus())
        # a very long name is shortened instead of pushing the buttons out of the window
        full = e2.title.text(); width = e2.minimumSizeHint().width()
        e2.title.setText("long name " * 25)
        check("a long name doesn't widen the window", e2.minimumSizeHint().width() == width)
        e2.title.setText(full)
        # a name that couldn't be typed is no problem as long as it's left alone
        path = e2.path
        for own in ("clip..mp4", " lead.mp4", "video.mp4.mp4"):
            e2.path = os.path.join(d, own); box.setText(Path(own).stem)
            check(f"the file name {own!r} can stay as it is", e2._new_stem() is None)
        e2.path = path; box.setText(Path(path).stem)
        # a file that can't be read, dropped while another clip is playing
        e2.player, keep = LagPlayer(), e2.player
        e2.player.set_playing(True)
        bad_clip = os.path.join(d, "broken.mp4"); Path(bad_clip).write_bytes(b"not a video")
        real_warning, warned = editor_mod.QMessageBox.warning, []
        editor_mod.QMessageBox.warning = lambda *a: warned.append(a[2])
        drop(w2, bad_clip)
        editor_mod.QMessageBox.warning = real_warning; os.remove(bad_clip)
        check("an unreadable file is explained, and the old clip stops", len(warned) == 1
              and "still being recorded" in warned[0] and e2.player.unloaded
              and w2.stack.currentWidget() is w2.picker)
        e2.player = keep; w2.open_file(path); wait(200); QApplication.setActiveWindow(w2)
        # every edit can be done with the left hand, and the old keys still work
        real_player, e2.player = e2.player, LagPlayer()
        def press(*keys):
            for k in keys:
                combo = QKeySequence(k)[0]
                QTest.keyClick(e2, combo.key(), combo.keyboardModifiers())
        near = lambda a, b: abs(a - b) < 1e-6
        for back, fwd, start, end, cut in (("A", "D", "Q", "E", "X"),
                                           ("Left", "Right", "I", "O", "Delete")):
            e2.edit.reset(); e2.cuts = []; e2._refresh(); e2._seek(10)
            press(fwd, fwd, back); moved = near(e2._playhead, 10.05)
            press(f"Shift+{fwd}", f"Shift+{fwd}", f"Shift+{back}")
            moved = moved and near(e2._playhead, 10.55)
            press(start); e2._seek(40); press(end)
            e2._seek(20); press("S"); e2._seek(30); press("S")
            e2._seek(25); press(cut)
            kept = [(r.start, r.end) for r in e2.edit.kept]
            press(cut)
            check(f"keys {back} {fwd} {start} {end} {cut} edit the clip", moved
                  and [round(t, 2) for r in kept for t in r] == [10.55, 20, 30, 40]
                  and len(e2.edit.kept) == 1)
        # Shift+S takes out every split at once, but not the start / end trim
        press("X"); before, n = e2._state(), len(e2._undo)
        press("Shift+S")
        check("Shift+S removes all splits and keeps the trim", not e2.cuts
              and [(round(r.start, 2), r.end) for r in e2.edit.kept] == [(10.55, 40)])
        press("Shift+S"); once = len(e2._undo) == n + 1
        press("Ctrl+Z")
        check("one undo brings the splits and cuts back", once and e2._state() == before)
        press("S", "Shift+S", "S")
        check("S still splits after that", len(e2.cuts) == 1)
        e2.player = real_player
        e2.edit.reset(); e2.cuts = []; e2._undo.clear(); e2._redo.clear(); e2._seek(0)
        for bad, why in (("a/b", "can't contain"), ("nul", "doesn't allow"),
                         ("2054.11.MP4", "already exists"), ("2108.26", "Nothing trimmed"),
                         ("  ", "Nothing trimmed")):
            box.setText(bad); e2.overwrite.setChecked(True); e2.save()
            check(f"saving as {bad!r} is refused", why in e2.status.text() and not e2.exporting)
        def save_as(name, overwrite):
            got.clear(); box.setText(name); e2.overwrite.setChecked(overwrite); e2.save()
            for _ in range(100):
                if got: break
                wait(50)
            return os.path.basename(got[0]) if got else None
        e2.saved.connect(got.append)
        size = os.path.getsize(clips[0])
        check("renaming without a trim keeps the file as it is",
              save_as("renamed clip", True) == "renamed clip.mp4" and not os.path.exists(clips[0])
              and os.path.getsize(os.path.join(d, "renamed clip.mp4")) == size)
        check("the list shows the new name", w2.stack.currentWidget() is w2.picker
              and os.path.join(d, "renamed clip.mp4") in w2.picker._rows)

        # the delete button
        asked, answer = [], [False]
        real_confirm = editor_mod.confirm_delete
        editor_mod.confirm_delete = lambda parent, path: asked.append(path) or answer[0]
        order = list(w2.picker._rows)
        w2.picker.clipChosen.emit(order[-2]); wait(300)
        e2.delete_btn.click()
        check("delete asks first, and does nothing on Cancel",
              asked == [order[-2]] and os.path.exists(order[-2])
              and e2.path == order[-2])
        answer[0] = True; e2.delete_btn.click(); wait(300)
        check("delete removes the file and opens the next clip", not os.path.exists(order[-2])
              and w2.stack.currentWidget() is e2 and e2.path == order[-1]
              and e2.status.text() == f"Deleted {os.path.basename(order[-2])}")
        with open(order[-1], "rb"):                  # in use by another program
            real_warning, warned = editor_mod.QMessageBox.warning, []
            editor_mod.QMessageBox.warning = lambda *a: warned.append(a[1])
            e2.delete_btn.click()
            editor_mod.QMessageBox.warning = real_warning
        check("a file in use can't be deleted, and stays open", warned == ["Couldn't delete"]
              and os.path.exists(order[-1]) and e2.path == order[-1])
        e2.delete_btn.click(); wait(300)
        check("after the last clip, delete goes back to the list", not os.path.exists(order[-1])
              and w2.stack.currentWidget() is w2.picker
              and w2.picker.toast.text() == f"Deleted {os.path.basename(order[-1])}"
              and not w2.picker.show_btn.isVisible())
        editor_mod.confirm_delete = real_confirm

        # a folder Windows won't open
        real_scan = picker_mod.os.scandir
        def denied(_folder): raise PermissionError("access denied")
        picker_mod.os.scandir = denied
        w2.picker.refresh(); picker_mod.os.scandir = real_scan
        check("a folder that can't be read is explained", "won't let" in w2.picker.empty.text()
              and not w2.picker._rows)

        # today's clips are counted over the whole folder, also past the newest few
        days = Path(d) / "days"; days.mkdir()
        noon = time.mktime(time.localtime()[:3] + (12, 0, 0, 0, 0, -1))
        def dated(*times):
            for i, t in enumerate(times):
                f = days / f"{i}.mp4"; f.write_bytes(b""); os.utime(f, (t, t))
            w2.picker.refresh()
            return w2.picker.heading.text()
        w2.picker.path_edit.setText(str(days)); saved.max_recent = 1
        pk = w2.picker
        def heading(*times):
            dated(*times); return pk.heading_text()
        check("heading counts the clips added today", heading(noon, noon - 60, noon - 86400)
              == "Recent clips  ·  newest 1  ·  2 added today")
        check("heading leaves it out when none were added today",
              heading(*[noon - 86400] * 3) == "Recent clips  ·  newest 1")
        dated(noon, noon - 60, noon - 86400)          # 2 from today, but only 1 is listed
        check("no line when today's clips go past the end of the list", pk.list_host.edge_row is None)

        # choosing how many clips to show
        pk.set_count(10)
        check("choosing a count shows that many and remembers it", saved.max_recent == 10
              and Settings.load().max_recent == 10 and pk.count_btn.text() == "newest 3")

        # a line under the last of today's clips
        def edge(*times):
            dated(*times); e = pk.list_host.edge_row
            return None if e is None else Path(e.path).name
        check("line under the last of today's clips", edge(noon, noon - 60, noon - 86400) == "1.mp4")
        check("no line when no clip is from today", edge(*[noon - 86400] * 3) is None)
        check("no line when every clip is from today", edge(noon, noon - 1, noon - 2) is None)
        dated(noon, noon - 86400, noon - 2 * 86400); wait(100)
        w2.resize(1000, 700); w2.picker.grab().save(str(shots / "picker_today_line.png"))

        # update check: the version in the title bar
        tb = w2.titlebar
        def check_now(found):
            latest[0] = found; asked.clear(); tb.check_for_updates(manual=True); wait(300)
            return tb.version_btn.text()
        check("update check: up to date", check_now(__version__) == f"v{__version__}  ·  up to date"
              and len(asked) == 1)
        check("update check: offline says so", check_now("").endswith("couldn't check")
              and saved.update_latest == __version__)
        check("update check: a newer version is shown", check_now("99.0")
              == f"v{__version__}  ·  Update available" and Settings.load().update_latest == "99.0")
        opened = []
        real_open = titlebar_mod.QDesktopServices.openUrl
        titlebar_mod.QDesktopServices.openUrl = lambda url: opened.append(url.toString())
        asked.clear(); tb.version_btn.click(); wait(100)
        titlebar_mod.QDesktopServices.openUrl = real_open
        check("clicking 'Update available' opens the download page",
              opened == [updates.RELEASES_PAGE] and not asked)
        tb.grab().save(str(shots / "titlebar_update.png"))
        # at startup: at most once a day, and never when turned off
        latest[0] = "99.0"; asked.clear()
        wins = [MainWindow(Settings(update_checked=time.time() - 3600)),
                MainWindow(Settings(check_updates=False)), MainWindow(Settings())]
        wait(3500)
        check("startup checks only if a day has passed and it's turned on", len(asked) == 1
              and wins[2].titlebar.update_available and not wins[1].titlebar.update_available)
        for x in wins:
            x.close()
        w2.picker._pool.waitForDone()
        w2.close()
        for h in list(trimmy_log.log.handlers):      # release trimmy.log before cleanup
            h.close(); trimmy_log.log.removeHandler(h)
        sys.excepthook = sys.__excepthook__
    QApplication.clipboard().clear()             # the offscreen one crashes if it outlives Qt
    print(f"Screenshots: {shots}")
    sys.exit(1 if check.failed else 0)


if __name__ == "__main__":
    main()

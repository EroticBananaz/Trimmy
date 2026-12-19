"""Video preview using libmpv, embedded in a Qt widget."""
from __future__ import annotations

import time


class PlayerUnavailable(Exception):
    pass


class MpvPlayer:
    def __init__(self, widget):
        try:
            import mpv
        except (ImportError, OSError) as e:
            raise PlayerUnavailable(f"The video player (libmpv) could not be loaded: {e}")
        try:
            self._mpv = mpv.MPV(
                wid=str(int(widget.winId())), vo="gpu", hwdec="auto-safe",
                keep_open="yes", hr_seek="yes", pause=True, idle="yes",
                osc=False, osd_level=0, input_default_bindings=False,
                input_vo_keyboard=False, cursor_autohide="no",
                drag_and_drop="no")     # the main window takes dropped files
        except Exception as e:  # noqa: BLE001
            raise PlayerUnavailable(f"The video player could not start: {e}")

    def load(self, path: str, at: float = 0.0):
        """Open a file, paused, at the given time."""
        self._mpv.pause = True
        self._mpv.command("loadfile", path, "replace", -1, f"start={max(at, 0):.3f}")

    def unload(self):
        """Stop and release the file (Windows can't replace, rename or delete it before)."""
        try:
            self._mpv.command("stop")
            end = time.monotonic() + 1.0          # the file is closed a moment later
            while not self._mpv.idle_active and time.monotonic() < end:
                time.sleep(0.005)
        except Exception:  # noqa: BLE001
            pass

    def position(self) -> float | None:
        try:
            return self._mpv.time_pos
        except Exception:  # noqa: BLE001
            return None

    @property
    def playing(self) -> bool:
        try:
            return not self._mpv.pause
        except Exception:  # noqa: BLE001
            return False

    def set_playing(self, playing: bool):
        self._mpv.pause = not playing

    def set_volume(self, percent: int):
        try:
            self._mpv.volume = max(0, min(100, int(percent)))
        except Exception:  # noqa: BLE001
            pass

    def set_mute(self, muted: bool):
        try:
            self._mpv.mute = bool(muted)
        except Exception:  # noqa: BLE001
            pass

    def seek(self, t: float, exact: bool = True) -> bool:
        """False if mpv refused, which it does until the file has loaded."""
        flags = "absolute+exact" if exact else "absolute+keyframes"
        try:
            self._mpv.command("seek", f"{max(t, 0):.3f}", flags)
            return True
        except Exception:  # noqa: BLE001
            return False

    def step(self, forward: bool):
        try:
            self._mpv.command("frame-step" if forward else "frame-back-step")
        except Exception:  # noqa: BLE001
            pass

    def shutdown(self):
        try:
            self._mpv.terminate()
        except Exception:  # noqa: BLE001
            pass

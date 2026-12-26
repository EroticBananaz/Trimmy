"""How loud a clip is over time, for the shape drawn on the timeline."""
from __future__ import annotations

import subprocess
import threading
from array import array

from .tools import NO_WINDOW, find_ffmpeg

RATE = 8000          # samples per second; plenty for a rough shape
POINTS = 2000        # loudness values per clip, however long it is


class WaveReader:
    """Reads one clip. Call cancel() from another thread to stop it: while ffmpeg has the
    file open, Windows won't let it be replaced or deleted."""

    def __init__(self):
        self._proc: subprocess.Popen | None = None
        self._cancel = threading.Event()

    def cancel(self) -> None:
        self._cancel.set()
        if self._proc and self._proc.poll() is None:
            self._proc.kill()

    def run(self, path: str, duration: float) -> list[float]:
        """Loudness of the first audio track from start to end, 0 to 1 (1 is the loudest
        moment of this clip). Empty if it can't be read or was cancelled."""
        ffmpeg = find_ffmpeg()
        if not ffmpeg or self._cancel.is_set():
            return []
        per_point = max(1, round(RATE * duration / POINTS))
        proc = self._proc = subprocess.Popen(
            [ffmpeg, "-hide_banner", "-loglevel", "quiet", "-nostdin", "-vn", "-i", path,
             "-map", "0:a:0", "-ac", "1", "-af", f"aresample={RATE}:async=1:first_pts=0",
             "-f", "s16le", "pipe:1"],
            stdout=subprocess.PIPE, stdin=subprocess.DEVNULL, creationflags=NO_WINDOW)
        if self._cancel.is_set():       # cancel() ran just before ffmpeg existed
            proc.kill()
        levels = []
        with proc:                      # closes the pipe and waits for ffmpeg to end
            while data := proc.stdout.read(per_point * 2):
                part = array("h", data[:len(data) & ~1])
                if part:
                    levels.append(sum(map(abs, part)) / len(part))
        if self._cancel.is_set():
            return []
        # sound that ends before the picture leaves the rest silent, not stretched
        levels = (levels + [0.0] * POINTS)[:max(1, round(RATE * duration / per_point))]
        loudest = max(levels)
        # the square root is closer to how loud it sounds; without it game sound is nearly flat
        return [(v / loudest) ** 0.5 for v in levels] if loudest else []

"""The edit model: which parts of the clip are KEPT.

An edit is stored as a sorted list of non-overlapping (start, end) ranges in
seconds. The UI shows two simple handles by default, but everything else
(middle cuts, undo/redo, future ideas) builds on this same list.
"""
from __future__ import annotations

from dataclasses import dataclass

MIN_RANGE = 0.05  # ranges shorter than this (seconds) are dropped
MIN_TRIM = 0.1    # the start and end handles stay this far apart (seconds)


@dataclass(frozen=True)
class Range:
    start: float
    end: float

    @property
    def length(self) -> float:
        return self.end - self.start


class EditList:
    def __init__(self, duration: float):
        self.duration = float(duration)
        self._ranges: list[Range] = [Range(0.0, self.duration)]
        # where the start/end handles were last put; kept apart from the ranges
        # so a cut section can come back without undoing the trim
        self.trim_in, self.trim_out = 0.0, self.duration

    # ---- reading -------------------------------------------------------
    @property
    def kept(self) -> list[Range]:
        return list(self._ranges)

    @property
    def kept_duration(self) -> float:
        return sum(r.length for r in self._ranges)

    @property
    def is_untouched(self) -> bool:
        return len(self._ranges) == 1 and self._ranges[0] == Range(0.0, self.duration)

    def is_kept(self, t: float) -> bool:
        return any(r.start <= t < r.end for r in self._ranges)

    # ---- editing -------------------------------------------------------
    def keep_only(self, start: float, end: float) -> None:
        """Classic trim: keep just [start, end], dropping everything else."""
        start, end = self._clamp(start), self._clamp(end)
        self.trim_in, self.trim_out = start, end
        out = []
        for r in self._ranges:
            s, e = max(r.start, start), min(r.end, end)
            if e - s >= MIN_RANGE:
                out.append(Range(s, e))
        self._ranges = out

    def remove(self, start: float, end: float) -> None:
        """Cut a section out (works anywhere, including the middle)."""
        start, end = self._clamp(start), self._clamp(end)
        if end <= start:
            return
        out = []
        for r in self._ranges:
            if r.end <= start or r.start >= end:
                out.append(r)
                continue
            if r.start < start:
                out.append(Range(r.start, start))
            if r.end > end:
                out.append(Range(end, r.end))
        self._ranges = [r for r in out if r.length >= MIN_RANGE]

    def restore(self, start: float, end: float) -> None:
        """Bring a removed section back (undo a cut)."""
        start, end = self._clamp(start), self._clamp(end)
        if end - start < MIN_RANGE:
            return
        merged: list[Range] = []
        for r in sorted(self._ranges + [Range(start, end)], key=lambda x: x.start):
            if merged and r.start <= merged[-1].end:
                merged[-1] = Range(merged[-1].start, max(merged[-1].end, r.end))
            else:
                merged.append(r)
        self._ranges = merged

    def restore_within_trim(self, start: float, end: float) -> None:
        """Bring a removed section back, but only the part between the handles."""
        self.restore(max(start, self.trim_in), min(end, self.trim_out))

    def set_in(self, t: float) -> None:
        """Move the start handle. Everything before it is removed."""
        t = self._clamp(t)
        if not self._ranges:
            self._ranges = [Range(t, self.duration)] if self.duration - t >= MIN_RANGE else []
            self.trim_in, self.trim_out = t, self.duration
            return
        start, end = self._ranges[0].start, self._ranges[-1].end
        t = min(t, end - MIN_TRIM)
        self.trim_in = t
        if t < start:
            self.restore(t, start)
        else:
            self.remove(0.0, t)

    def set_out(self, t: float) -> None:
        """Move the end handle. Everything after it is removed."""
        t = self._clamp(t)
        if not self._ranges:
            self._ranges = [Range(0.0, t)] if t >= MIN_RANGE else []
            self.trim_in, self.trim_out = 0.0, t
            return
        start, end = self._ranges[0].start, self._ranges[-1].end
        t = max(t, start + MIN_TRIM)
        self.trim_out = t
        if t > end:
            self.restore(end, t)
        else:
            self.remove(t, self.duration)

    def start_at(self, t: float) -> None:
        """Start the clip here. Unlike set_in, a point past the end handle moves that
        handle to the end of the clip. Does nothing if no clip would be left."""
        if self.duration - t >= MIN_TRIM:
            if self._ranges and t > self._ranges[-1].end - MIN_TRIM:
                self.set_out(self.duration)
            self.set_in(t)

    def end_at(self, t: float) -> None:
        """End the clip here; the mirror image of start_at."""
        if t >= MIN_TRIM:
            if self._ranges and t < self._ranges[0].start + MIN_TRIM:
                self.set_in(0.0)
            self.set_out(t)

    def reset(self) -> None:
        self._ranges = [Range(0.0, self.duration)]
        self.trim_in, self.trim_out = 0.0, self.duration

    # ---- undo/redo support --------------------------------------------
    def snapshot(self) -> tuple[list[Range], float, float]:
        return (list(self._ranges), self.trim_in, self.trim_out)

    def load(self, state: tuple[list[Range], float, float]) -> None:
        ranges, self.trim_in, self.trim_out = state
        self._ranges = list(ranges)

    def _clamp(self, t: float) -> float:
        return min(max(float(t), 0.0), self.duration)

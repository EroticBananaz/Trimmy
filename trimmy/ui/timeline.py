"""The timeline: kept sections in accent color, removed sections striped.

Drag the two handles to trim the start/end. Click or drag anywhere else to
scrub. Press S to split at the playhead, then double-click a section (or press
Delete) to cut it out / bring it back.
"""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import QWidget

from ..util import fmt_time
from . import theme

PAD = 16
HANDLE_W = 11
TRACK_TOP, TRACK_H = 22, 56
_STEPS = [1, 2, 5, 10, 15, 30, 60, 120, 300, 600, 900, 1800, 3600, 7200]


class Timeline(QWidget):
    seekRequested = Signal(float)
    trimInRequested = Signal(float)
    trimOutRequested = Signal(float)
    sectionToggleRequested = Signal(float)   # a time inside the double-clicked section
    dragStarted = Signal()                   # lets the editor take an undo snapshot

    def __init__(self):
        super().__init__()
        self._dur = 0.0
        self._cuts: list[float] = []
        self._kept: list[tuple[float, float]] = []
        self._wave: list[float] = []
        self._playhead = 0.0
        self._drag: str | None = None
        self._grab = self._press_x = 0.0
        self._moved = False
        self.setMinimumHeight(116)
        self.setMouseTracking(True)
        self.setAttribute(Qt.WA_OpaquePaintEvent, False)

    @property
    def dragging(self) -> bool:
        return self._drag is not None

    # ---- state ---------------------------------------------------------
    def set_state(self, duration, cuts, kept, playhead=None):
        self._dur, self._cuts, self._kept = float(duration), list(cuts), list(kept)
        if playhead is not None:
            self._playhead = playhead
        self.update()

    def set_wave(self, levels: list[float]):
        """Loudness from start to end, 0 to 1; empty for none."""
        self._wave = levels
        self.update()

    def set_playhead(self, t: float):
        self._playhead = t
        self.update()

    # ---- geometry ------------------------------------------------------
    def _span(self) -> float:
        return max(self.width() - 2 * PAD, 1)

    def _x(self, t: float) -> float:
        return PAD + (t / self._dur) * self._span() if self._dur else PAD

    def _t(self, x: float) -> float:
        return min(max((x - PAD) / self._span(), 0.0), 1.0) * self._dur

    def _handles(self):
        if not self._kept:
            return None
        return self._x(self._kept[0][0]), self._x(self._kept[-1][1])

    # ---- painting ------------------------------------------------------
    def paintEvent(self, _ev):
        if self._dur <= 0:
            return
        accent, on_accent = QColor(theme.ACCENT), QColor(theme.ON_ACCENT)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        track = QRectF(PAD, TRACK_TOP, self._span(), TRACK_H)
        shape = QPainterPath()
        shape.addRoundedRect(track, 7, 7)
        p.fillPath(shape, QColor(theme.PANEL_HI))

        p.save()
        p.setClipPath(shape)
        p.fillRect(track, QBrush(QColor(theme.GROOVE), Qt.BDiagPattern))
        tint = QColor(accent)
        tint.setAlpha(70)
        for s, e in self._kept:
            r = QRectF(self._x(s), track.top(), self._x(e) - self._x(s), track.height())
            p.fillRect(r, QColor(theme.PANEL_HI))       # stripes are for the cut parts only
            p.fillRect(r, tint)
            p.fillRect(QRectF(r.left(), r.top(), r.width(), 3), accent)
            p.fillRect(QRectF(r.left(), r.bottom() - 3, r.width(), 3), accent)
        if self._wave:
            self._paint_wave(p, track)
        p.restore()

        # split markers
        mark = QColor(theme.TEXT)
        mark.setAlpha(150)
        p.setPen(QPen(mark, 1.5))
        for c in self._cuts:
            x = self._x(c)
            p.drawLine(QPointF(x, track.top() - 5), QPointF(x, track.bottom() + 5))

        # time ticks
        p.setPen(QColor(theme.MUTED))
        step = next((s for s in _STEPS if s / self._dur * self._span() >= 90), _STEPS[-1])
        t = 0.0
        while t <= self._dur + 1e-6:
            x = self._x(t)
            p.drawLine(QPointF(x, track.bottom() + 6), QPointF(x, track.bottom() + 10))
            p.drawText(QRectF(x - 40, track.bottom() + 11, 80, 20), Qt.AlignCenter, fmt_time(t))
            t += step

        # trim handles
        h = self._handles()
        if h:
            for x, left in ((h[0], True), (h[1], False)):
                r = QRectF(x - HANDLE_W if left else x, track.top() - 6, HANDLE_W, TRACK_H + 12)
                hp = QPainterPath()
                hp.addRoundedRect(r, 4, 4)
                p.fillPath(hp, accent)
                p.setPen(QPen(on_accent, 1.5))
                cx = r.center().x()
                p.drawLine(QPointF(cx, r.center().y() - 6), QPointF(cx, r.center().y() + 6))

        # playhead
        x = self._x(self._playhead)
        p.setPen(QPen(QColor(theme.TEXT), 2))
        p.drawLine(QPointF(x, 10), QPointF(x, track.bottom() + 6))
        p.setBrush(QColor(theme.TEXT))
        p.setPen(Qt.NoPen)
        p.drawPolygon(QPolygonF([QPointF(x - 6, 4), QPointF(x + 6, 4), QPointF(x, 13)]))

    def _paint_wave(self, p: QPainter, track: QRectF):
        """A faint shape along the middle of the track, higher where it's louder."""
        n = min(len(self._wave), max(2, int(track.width() / 3)))       # a point every 3 pixels
        size = len(self._wave) / n
        mid, half = track.center().y(), track.height() / 2 - 7
        top = []
        for i in range(n):
            part = self._wave[int(i * size):max(int((i + 1) * size), int(i * size) + 1)]
            top.append(QPointF(track.left() + (i + 0.5) / n * track.width(),
                               mid - 0.5 - half * sum(part) / len(part)))
        color = QColor(theme.TEXT)
        color.setAlpha(60)
        p.setPen(Qt.NoPen)
        p.setBrush(color)
        p.drawPolygon(QPolygonF(top + [QPointF(q.x(), 2 * mid - q.y()) for q in reversed(top)]))

    # ---- mouse ---------------------------------------------------------
    def _hit(self, x: float) -> str:
        h = self._handles()
        if h:
            if h[0] - HANDLE_W - 3 <= x <= h[0] + 3:
                return "in"
            if h[1] - 3 <= x <= h[1] + HANDLE_W + 3:
                return "out"
        return "scrub"

    def mousePressEvent(self, e):
        if e.button() != Qt.LeftButton or self._dur <= 0:
            return
        x = e.position().x()
        self._drag = self._hit(x)
        if self._drag in ("in", "out"):
            # remember where on the handle it was grabbed, so a click alone moves nothing
            h = self._handles()
            self._grab = x - (h[0] if self._drag == "in" else h[1])
            self._press_x, self._moved = x, False
        self._apply(x)

    def mouseMoveEvent(self, e):
        x = e.position().x()
        if self._drag:
            self._apply(x)
        else:
            self.setCursor(Qt.SizeHorCursor if self._hit(x) != "scrub" else Qt.PointingHandCursor)

    def mouseReleaseEvent(self, e):
        if self._drag:
            self._apply(e.position().x())
            self._drag = None

    def mouseDoubleClickEvent(self, e):
        if e.button() == Qt.LeftButton and self._hit(e.position().x()) == "scrub":
            self.sectionToggleRequested.emit(self._t(e.position().x()))

    def _apply(self, x: float):
        if self._drag in ("in", "out"):
            if not self._moved and x != self._press_x:
                self._moved = True
                self.dragStarted.emit()
            t = self._t(x - self._grab)
            if self._moved:
                (self.trimInRequested if self._drag == "in" else self.trimOutRequested).emit(t)
        else:
            t = self._t(x)
        self.seekRequested.emit(t)

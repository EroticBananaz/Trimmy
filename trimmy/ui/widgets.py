"""Small widgets that more than one screen uses."""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QLabel, QMenu, QWidget

from . import theme


class ElidedLabel(QLabel):
    """One line of text that is shortened in the middle ("a long…name.mp4") when there
    isn't room for it. A plain QLabel would push its neighbours out of the window."""

    def __init__(self, text: str = "", color: str = "TEXT"):
        super().__init__(text)
        self._color = color                    # the name of a color in theme.py

    def minimumSizeHint(self):
        return QSize(0, super().minimumSizeHint().height())

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setPen(QColor(getattr(theme, self._color)))
        text = self.fontMetrics().elidedText(self.text(), Qt.ElideMiddle, self.width())
        p.drawText(self.rect(), Qt.AlignVCenter | Qt.AlignLeft, text)


def popup_menu(parent: QWidget) -> QMenu:
    """An empty menu whose rounded corners don't show black behind them."""
    menu = QMenu(parent)
    menu.setWindowFlags(menu.windowFlags() | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
    menu.setAttribute(Qt.WA_TranslucentBackground)
    return menu

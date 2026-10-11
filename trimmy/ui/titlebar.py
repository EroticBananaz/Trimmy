from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QWidget

from .. import __version__
from . import icons, theme


class TitleBar(QWidget):
    """Our own title bar, so the window matches the dark theme."""

    def __init__(self, window: QWidget, accent: str):
        super().__init__()
        self._win = window
        self.setFixedHeight(42)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 0, 0, 0)
        lay.setSpacing(0)

        mark = QLabel()
        mark.setPixmap(icons.pixmap("scissors", accent, 18))
        name = QLabel("Trimmy")
        name.setStyleSheet("font-weight: 600; padding-left: 8px;")
        version = QLabel(f"v{__version__}")
        version.setStyleSheet(f"color: {theme.MUTED}; font-size: 9pt; padding-left: 8px;")
        lay.addWidget(mark)
        lay.addWidget(name)
        lay.addWidget(version)
        lay.addStretch()

        self.log_btn = self._btn("log", "winbtn", window.show_log)
        self.log_btn.setToolTip("Show the log")
        self._max = self._btn("maximize", "winbtn", window.toggle_maximized)
        for b in (self.log_btn, self._btn("minimize", "winbtn", window.showMinimized), self._max,
                  self._btn("close", "closebtn", window.close)):
            lay.addWidget(b)

    def _btn(self, name, obj, slot):
        b = QPushButton()
        b.setObjectName(obj)
        b.setIcon(icons.icon(name, theme.MUTED, 16))
        b.setIconSize(QSize(16, 16))
        b.setFixedSize(46, 42)
        b.setFocusPolicy(Qt.NoFocus)
        b.clicked.connect(slot)
        return b

    def set_maximized(self, maximized: bool):
        self._max.setIcon(icons.icon("restore" if maximized else "maximize", theme.MUTED, 16))

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and self._win.windowHandle():
            self._win.windowHandle().startSystemMove()

    def mouseDoubleClickEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._win.toggle_maximized()

import time

from PySide6.QtCore import QSize, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QWidget

from .. import __version__, updates
from ..settings import Settings
from . import icons, theme


class TitleBar(QWidget):
    """Our own title bar, so the window matches the dark theme."""

    def __init__(self, window: QWidget, settings: Settings):
        super().__init__()
        self._win = window
        self._settings = settings
        accent = settings.accent_color
        self.setFixedHeight(42)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 0, 0, 0)
        lay.setSpacing(0)

        mark = QLabel()
        mark.setPixmap(icons.pixmap("scissors", accent, 18))
        name = QLabel("Trimmy")
        name.setStyleSheet("font-weight: 600; padding-left: 8px;")
        # The version; click it to check for updates, or to download one that was found.
        self.version_btn = QPushButton()
        self.version_btn.setObjectName("version")
        self.version_btn.setCursor(Qt.PointingHandCursor)
        self.version_btn.setFocusPolicy(Qt.NoFocus)
        self.version_btn.clicked.connect(self._version_clicked)
        self._accent = accent
        self._checking = False
        self._clear = QTimer(self)
        self._clear.setSingleShot(True)
        self._clear.setInterval(5000)
        self._clear.timeout.connect(self._show_version)
        lay.addWidget(mark)
        lay.addWidget(name)
        lay.addWidget(self.version_btn)
        lay.addStretch()
        self._show_version()
        if settings.check_updates and \
                time.time() - settings.update_checked >= updates.CHECK_EVERY:
            QTimer.singleShot(3000, self.check_for_updates)    # once the window is up

        self.log_btn = self._btn("log", "winbtn", window.show_log)
        self.log_btn.setToolTip("Show the log")
        self._max = self._btn("maximize", "winbtn", window.toggle_maximized)
        for b in (self.log_btn, self._btn("minimize", "winbtn", window.showMinimized), self._max,
                  self._btn("close", "closebtn", window.close)):
            lay.addWidget(b)

    # ---- updates -------------------------------------------------------
    @property
    def update_available(self) -> bool:
        return updates.is_newer(self._settings.update_latest)

    def _show_version(self, note: str = ""):
        b = self.version_btn
        if self.update_available and not note:
            b.setText(f"v{__version__}  ·  Update available")
            b.setStyleSheet(f"color: {self._accent}; font-weight: 600;")
            b.setToolTip(f"Version {self._settings.update_latest} is out. "
                         f"Click to open the download page.")
        else:
            b.setText(f"v{__version__}" + (f"  ·  {note}" if note else ""))
            b.setStyleSheet("")
            b.setToolTip("Check for updates")

    def _version_clicked(self):
        if self.update_available:
            QDesktopServices.openUrl(QUrl(updates.RELEASES_PAGE))
        else:
            self.check_for_updates(manual=True)

    def check_for_updates(self, manual: bool = False):
        """Ask GitHub without blocking; the answer arrives in _on_checked."""
        if self._checking:
            return
        self._checking, self._manual = True, manual
        if manual:
            self._clear.stop()
            self._show_version("checking…")
        updates.check(self._on_checked)

    def _on_checked(self, latest: str | None):
        self._checking = False
        s = self._settings
        if latest:
            s.update_checked, s.update_latest = time.time(), latest
            s.save()
        if self._manual and not self.update_available:
            self._show_version("up to date" if latest else "couldn't check")
            self._clear.start()
        else:
            self._show_version()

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

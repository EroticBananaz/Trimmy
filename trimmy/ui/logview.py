"""The log window, opened from the title bar."""
import os

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton,
                               QVBoxLayout, QWidget)

from ..log import log_path, read_log


class LogView(QDialog):
    """Shows the log file and follows it while the window is open."""

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setWindowTitle("Trimmy log")
        self.resize(860, 520)
        self._shown = None

        self.text = QPlainTextEdit()
        self.text.setObjectName("log")
        self.text.setReadOnly(True)

        path = QLabel(str(log_path()))
        path.setObjectName("muted")
        path.setTextInteractionFlags(Qt.TextSelectableByMouse)
        folder = QPushButton("Open folder")
        folder.setObjectName("ghost")
        folder.setCursor(Qt.PointingHandCursor)
        folder.clicked.connect(self._open_folder)
        self.copy_btn = QPushButton("Copy")
        self.copy_btn.setObjectName("pill")
        self.copy_btn.setCursor(Qt.PointingHandCursor)
        self.copy_btn.clicked.connect(self._copy)

        bottom = QHBoxLayout()
        bottom.addWidget(path, 1)
        bottom.addWidget(folder)
        bottom.addSpacing(8)
        bottom.addWidget(self.copy_btn)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 14, 14, 12)
        lay.setSpacing(10)
        lay.addWidget(self.text, 1)
        lay.addLayout(bottom)

        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self.reload)

    def reload(self):
        content = read_log()
        if content == self._shown:
            return
        bar = self.text.verticalScrollBar()
        at_end = self._shown is None or bar.value() >= bar.maximum() - 4
        self._shown = content
        self.text.setPlainText(content or "The log is empty.")
        if at_end:                         # keep following unless you scrolled up
            bar.setValue(bar.maximum())

    def showEvent(self, e):
        super().showEvent(e)
        self._shown = None
        self.reload()
        self._timer.start()

    def hideEvent(self, e):
        self._timer.stop()
        super().hideEvent(e)

    def _copy(self):
        QGuiApplication.clipboard().setText(self._shown or "")
        self.copy_btn.setText("Copied")
        QTimer.singleShot(1500, lambda: self.copy_btn.setText("Copy"))

    def _open_folder(self):
        try:
            os.startfile(log_path().parent)
        except OSError:
            pass

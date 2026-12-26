import os

from PySide6.QtCore import QRect, Qt, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QStackedWidget, QVBoxLayout, QWidget

from ..settings import Settings
from . import icons, theme, winframe
from .editor import EditorView, confirm_cancel_save
from .logview import LogView
from .picker import PickerView
from .titlebar import TitleBar

GRIP = 6


class MainWindow(QWidget):
    def __init__(self, settings: Settings):
        super().__init__()
        self.settings = settings
        self.setWindowFlags(Qt.Window | Qt.FramelessWindowHint)
        self.setWindowTitle("Trimmy")
        self.setMinimumSize(900, 620)
        self.resize(1120, 760)
        self.setMouseTracking(True)
        self.setAcceptDrops(True)
        self.setAttribute(Qt.WA_StyledBackground)      # the stylesheet's, also at the edges

        self._outer = QVBoxLayout(self)
        self._outer.setContentsMargins(GRIP, GRIP, GRIP, GRIP)
        self._outer.setSpacing(0)
        self._log_view: LogView | None = None
        self.titlebar = TitleBar(self, settings)
        self.stack = QStackedWidget()
        self.picker = PickerView(settings)
        self.editor = EditorView(settings)
        self.stack.addWidget(self.picker)
        self.stack.addWidget(self.editor)
        self._outer.addWidget(self.titlebar)
        self._outer.addWidget(self.stack, 1)
        # Children would inherit the window's resize cursor, and not every child
        # passes mouse moves up to clear it; their own cursor stops it sticking.
        self.titlebar.setCursor(Qt.ArrowCursor)
        self.stack.setCursor(Qt.ArrowCursor)

        self.picker.clipChosen.connect(self._open_clip)
        self.editor.backRequested.connect(self._show_picker)
        self.editor.saved.connect(self._after_save)
        self.editor.deleted.connect(self._after_delete)

    # ---- remembered window size / position ----------------------------
    def _title_visible_at(self, x: int, y: int, w: int) -> bool:
        """True if the title bar would be reachable on some connected screen."""
        bar = QRect(x, y, w, 42)
        for screen in QGuiApplication.screens():
            inter = screen.availableGeometry().intersected(bar)
            if inter.width() >= 120 and inter.height() >= 20:
                return True
        return False

    def show_with_saved_state(self):
        s = self.settings
        if s.win_w >= self.minimumWidth() and s.win_h >= self.minimumHeight():
            self.resize(s.win_w, s.win_h)
        if s.win_x is not None and s.win_y is not None \
                and self._title_visible_at(s.win_x, s.win_y, self.width()):
            self.move(s.win_x, s.win_y)
        self.showMaximized() if s.win_maximized else self.show()

    def _remember_geometry(self):
        g = self.geometry()
        if self.isMaximized():
            # Qt leaves out the frame that winframe.py adds, though it takes no space
            g = self.normalGeometry().marginsAdded(self.windowHandle().frameMargins())
        s = self.settings
        s.win_w, s.win_h, s.win_x, s.win_y = g.width(), g.height(), g.x(), g.y()
        s.win_maximized = self.isMaximized()
        s.save()

    def set_theme(self, name: str):
        """Switch to another color theme, now and from now on."""
        s = self.settings
        s.theme, s.accent_color = name, ""       # with the theme's own highlight color
        s.save()
        theme.apply(s)
        icons.recolor(self)

    # ---- navigation ----------------------------------------------------
    def open_file(self, path: str):
        """Go straight to the editor with a file that isn't from the clip list."""
        self._open_clip(path)

    def _open_clip(self, path: str):
        self.stack.setCurrentWidget(self.editor)
        self.editor.open(path, self.picker.info_for(path))

    def _show_picker(self):
        self.stack.setCurrentWidget(self.picker)
        self.picker.refresh()

    def _after_save(self, path: str):
        self._show_picker()
        self.picker.show_toast(f"Saved {os.path.basename(path)}", path)

    def _after_delete(self, path: str):
        """Go on to the next clip in the list, if there is one."""
        message = f"Deleted {os.path.basename(path)}"
        clip = self.picker.clip_after(path)
        if clip is None:
            self._show_picker()
            self.picker.show_toast(message)
            return
        self.picker.refresh()
        self._open_clip(clip)
        self.editor.flash(message)

    def show_log(self):
        if self._log_view is None:
            self._log_view = LogView(self)
        self._log_view.show()
        self._log_view.raise_()
        self._log_view.activateWindow()

    def closeEvent(self, e):
        if self.editor.exporting and not confirm_cancel_save(self):
            e.ignore()
            return
        self.editor.shutdown()
        self.picker.stop_loading()
        self._remember_geometry()
        super().closeEvent(e)

    # ---- dropping a file on the window --------------------------------
    def _dropped_video(self, mime) -> str | None:
        """The first video among the dragged files; None during a save."""
        if self.editor.exporting:
            return None
        for url in mime.urls():
            path = os.path.normpath(url.toLocalFile()) if url.isLocalFile() else ""
            if path.lower().endswith(tuple(self.settings.video_extensions)) and os.path.isfile(path):
                return path
        return None

    def dragEnterEvent(self, e):
        if self._dropped_video(e.mimeData()):
            e.setDropAction(Qt.CopyAction)       # never a move: the file stays where it is
            e.accept()
        else:
            e.ignore()

    def dropEvent(self, e):
        path = self._dropped_video(e.mimeData())
        if path:
            e.setDropAction(Qt.CopyAction)
            e.accept()
            self.activateWindow()
            # afterwards, so Explorer isn't kept waiting while the clip opens
            QTimer.singleShot(0, lambda: self.open_file(path))
        else:
            e.ignore()

    # ---- frameless window behaviour -----------------------------------
    def showEvent(self, e):
        super().showEvent(e)
        winframe.allow_snapping(int(self.winId()))

    def nativeEvent(self, kind, message):
        if kind == b"windows_generic_MSG" and winframe.handle_native(int(message)):
            return True, 0
        return super().nativeEvent(kind, message)

    def toggle_maximized(self):
        self.showNormal() if self.isMaximized() else self.showMaximized()

    def changeEvent(self, e):
        super().changeEvent(e)
        if not hasattr(self, "titlebar"):      # events can fire before setup finishes
            return
        m = 0 if self.isMaximized() else GRIP
        self._outer.setContentsMargins(m, m, m, m)
        self.titlebar.set_maximized(self.isMaximized())

    def _edges(self, pos):
        if self.isMaximized():
            return Qt.Edges()
        edges = Qt.Edges()
        if pos.x() <= GRIP:
            edges |= Qt.LeftEdge
        if pos.x() >= self.width() - GRIP:
            edges |= Qt.RightEdge
        if pos.y() <= GRIP:
            edges |= Qt.TopEdge
        if pos.y() >= self.height() - GRIP:
            edges |= Qt.BottomEdge
        return edges

    def mouseMoveEvent(self, e):
        ed = self._edges(e.position().toPoint())
        horiz, vert = bool(ed & (Qt.LeftEdge | Qt.RightEdge)), bool(ed & (Qt.TopEdge | Qt.BottomEdge))
        if horiz and vert:
            diag = (ed & Qt.LeftEdge and ed & Qt.TopEdge) or (ed & Qt.RightEdge and ed & Qt.BottomEdge)
            self.setCursor(Qt.SizeFDiagCursor if diag else Qt.SizeBDiagCursor)
        elif horiz:
            self.setCursor(Qt.SizeHorCursor)
        elif vert:
            self.setCursor(Qt.SizeVerCursor)
        else:
            self.unsetCursor()

    def mousePressEvent(self, e):
        ed = self._edges(e.position().toPoint())
        if e.button() == Qt.LeftButton and ed and self.windowHandle():
            self.windowHandle().startSystemResize(ed)

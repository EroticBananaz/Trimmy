import os
import sys
from pathlib import Path


def _prepare_dll_search():
    """Let Python find libmpv-2.dll when it sits next to the app."""
    root = str(Path(__file__).resolve().parent.parent)
    os.environ["PATH"] = root + os.pathsep + os.environ.get("PATH", "")
    if hasattr(os, "add_dll_directory"):
        try:
            os.add_dll_directory(root)
        except OSError:
            pass


def main():
    _prepare_dll_search()
    from PySide6.QtWidgets import QApplication
    from .settings import Settings
    from .ui.mainwindow import MainWindow
    from .ui.theme import stylesheet

    settings = Settings.load()
    if not settings.last_folder:
        videos = Path.home() / "Videos"
        if videos.is_dir():
            settings.last_folder = str(videos)
    app = QApplication(sys.argv)
    app.setApplicationName("Trimmy")
    app.setStyleSheet(stylesheet(settings.accent_color))
    from PySide6.QtGui import QIcon
    icon = Path(__file__).resolve().parent.parent / "assets" / "trimmy.png"
    if icon.exists():
        app.setWindowIcon(QIcon(str(icon)))
    win = MainWindow(settings)
    win.show_with_saved_state()
    sys.exit(app.exec())

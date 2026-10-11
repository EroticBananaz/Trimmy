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


def _clip_from_args(args: list[str]) -> str | None:
    """The file Trimmy was asked to open (Explorer's "Edit with Trimmy"), if any."""
    for arg in args:
        if Path(arg).is_file():
            return str(Path(arg).resolve())
    return None


def main():
    _prepare_dll_search()
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication
    from .log import log, setup as setup_log
    from .settings import Settings
    from .tools import find_ffmpeg, find_ffprobe
    from .ui.mainwindow import MainWindow
    from .ui.theme import stylesheet

    setup_log()
    log.info("Trimmy started (Python %s)", sys.version.split()[0])
    log.info("ffmpeg: %s   ffprobe: %s", find_ffmpeg() or "not found",
             find_ffprobe() or "not found")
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
    clip = _clip_from_args(sys.argv[1:])
    if clip:
        QTimer.singleShot(0, lambda: win.open_file(clip))    # once the window is up
    elif sys.argv[1:]:
        log.warning("Not a file, showing the clip list instead: %s", sys.argv[1:])
    code = app.exec()
    log.info("Trimmy closed")
    sys.exit(code)

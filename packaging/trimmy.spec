# PyInstaller recipe for the installed app. Run through packaging/build.py, not directly.
# Output: build/dist/Trimmy/ (Trimmy.exe plus an _internal folder with Python, Qt and
# libmpv-2.dll). build.py then adds ffmpeg as _internal/ffmpeg/ (added here, its DLLs
# would be copied twice).
from pathlib import Path

ROOT = Path(SPECPATH).parent
VENDOR = ROOT / "build" / "vendor"

datas = [
    (str(VENDOR / "mpv" / "libmpv-2.dll"), "."),
    (str(ROOT / "assets" / "trimmy.png"), "assets"),
    (str(ROOT / "assets" / "trimmy.ico"), "assets"),
]

a = Analysis(
    [str(ROOT / "Trimmy.pyw")],
    pathex=[str(ROOT)],
    datas=datas,
    # python-mpv can use PIL (and so numpy) for screenshots; Trimmy doesn't.
    excludes=["tkinter", "unittest", "pydoc", "PIL", "numpy", "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtPdf", "PySide6.QtWebEngineCore"],
)
# Parts of Qt that Qt's plugins pull in but Trimmy never uses: software OpenGL,
# PDF and QML support, Qt's own translations (Trimmy is English only), and the TLS
# backends other than Windows' own (the update check uses schannel).
UNUSED = ("opengl32sw.dll", "Qt6Pdf", "qpdf", "Qt6Qml", "Qt6Quick", "translations",
          "qopensslbackend", "qcertonlybackend")
a.binaries = [b for b in a.binaries if not any(u in b[0] for u in UNUSED)]
a.datas = [d for d in a.datas if not any(u in d[0] for u in UNUSED)]
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="Trimmy",
    icon=str(ROOT / "assets" / "trimmy.ico"),
    console=False,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="Trimmy", upx=False)

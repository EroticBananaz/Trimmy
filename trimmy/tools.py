"""Finding ffmpeg/ffprobe (bundled or on PATH) and checking whether NVENC works on this PC."""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0


# The installed app carries its own ffmpeg in this folder; otherwise it's on PATH.
BUNDLED = Path(__file__).resolve().parent.parent / "ffmpeg"


def _find(name: str) -> str | None:
    bundled = BUNDLED / f"{name}.exe"
    return str(bundled) if bundled.is_file() else shutil.which(name)


def find_ffmpeg() -> str | None:
    return _find("ffmpeg")


def find_ffprobe() -> str | None:
    return _find("ffprobe")


_nvenc_ok: set[str] = set()      # ffmpeg paths whose NVENC test encode has passed


def forget_nvenc() -> None:
    """Check NVENC again next time (call when an NVENC encode has failed)."""
    _nvenc_ok.clear()


def nvenc_works(ffmpeg: str | None = None) -> bool:
    """Try a tiny real encode; listing the encoder isn't proof a GPU is usable.
    A pass is remembered until the app closes; a fail is checked again next time."""
    ffmpeg = ffmpeg or find_ffmpeg()
    if not ffmpeg:
        return False
    if ffmpeg in _nvenc_ok:
        return True
    cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-f", "lavfi",
           "-i", "color=c=black:s=256x256:d=0.2", "-c:v", "h264_nvenc",
           "-f", "null", "-"]
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=20, creationflags=NO_WINDOW)
        if r.returncode == 0:
            _nvenc_ok.add(ffmpeg)
        return r.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False

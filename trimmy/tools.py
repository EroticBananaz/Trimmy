"""Finding ffmpeg/ffprobe and checking whether NVENC works on this PC."""
from __future__ import annotations

import shutil
import subprocess
import sys

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0


def find_ffmpeg() -> str | None:
    return shutil.which("ffmpeg")


def find_ffprobe() -> str | None:
    return shutil.which("ffprobe")


def nvenc_works(ffmpeg: str | None = None) -> bool:
    """Try a tiny real encode; listing the encoder isn't proof a GPU is usable."""
    ffmpeg = ffmpeg or find_ffmpeg()
    if not ffmpeg:
        return False
    cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-f", "lavfi",
           "-i", "color=c=black:s=256x256:d=0.2", "-c:v", "h264_nvenc",
           "-f", "null", "-"]
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=20, creationflags=NO_WINDOW)
        return r.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False

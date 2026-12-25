"""Reading basic facts about a video file with ffprobe."""
from __future__ import annotations

import json
import os
import subprocess
from dataclasses import dataclass

from .tools import NO_WINDOW, find_ffprobe


@dataclass
class MediaInfo:
    duration: float
    width: int
    height: int
    fps: float
    video_bitrate: int      # bits/second (estimated if the stream doesn't say)
    audio_streams: int


def _fps(text: str) -> float:
    try:
        n, d = text.split("/")
        return float(n) / float(d) if float(d) else 0.0
    except (ValueError, AttributeError):
        return 0.0


def _measure(ffprobe: str, path: str, fps: float) -> float:
    """The length of a file that doesn't state it (a recording cut off by a crash),
    from the time of its last picture. Reads the whole file; 0 if that takes too long."""
    try:
        r = subprocess.run(
            [ffprobe, "-v", "error", "-select_streams", "v:0",
             "-show_entries", "packet=pts_time", "-of", "csv=p=0", path],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=20, creationflags=NO_WINDOW)
    except subprocess.TimeoutExpired:
        return 0.0
    times = [float(t) for t in r.stdout.replace(",", " ").split() if t != "N/A"]
    return max(times) + (1 / fps if fps else 0) if times else 0.0


def probe(path: str) -> MediaInfo:
    ffprobe = find_ffprobe()
    if not ffprobe:
        raise RuntimeError("ffprobe was not found on PATH.")
    r = subprocess.run(
        [ffprobe, "-v", "error", "-print_format", "json",
         "-show_streams", "-show_format", path],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        creationflags=NO_WINDOW)
    if r.returncode != 0:
        raise RuntimeError(f"Could not read video: {r.stderr.strip()}")
    data = json.loads(r.stdout)
    streams = data.get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    if video is None:
        raise RuntimeError("No video stream found in this file.")
    audio = [s for s in streams if s.get("codec_type") == "audio"]
    fmt = data.get("format", {})
    fps = _fps(video.get("avg_frame_rate", "0/1"))
    duration = float(fmt.get("duration") or video.get("duration") or 0) \
        or _measure(ffprobe, path, fps)
    if duration <= 0:
        raise RuntimeError("The length of this video can't be read.")

    vbr = int(video.get("bit_rate") or 0)
    if not vbr:  # estimate: whole-file bitrate minus audio guess
        total = int(fmt.get("bit_rate") or os.path.getsize(path) * 8 / duration)
        vbr = max(total - 192_000 * len(audio), 1_000_000)

    return MediaInfo(
        duration=duration,
        width=int(video.get("width", 0)),
        height=int(video.get("height", 0)),
        fps=fps,
        video_bitrate=vbr,
        audio_streams=len(audio),
    )

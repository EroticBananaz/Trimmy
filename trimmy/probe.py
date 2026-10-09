"""Reading basic facts about a video file with ffprobe."""
from __future__ import annotations

import json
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
    duration = float(fmt.get("duration") or video.get("duration") or 0)

    vbr = int(video.get("bit_rate") or 0)
    if not vbr:  # estimate: whole-file bitrate minus audio guess
        total = int(fmt.get("bit_rate") or 0)
        vbr = max(total - 192_000 * len(audio), 1_000_000) if total else 15_000_000

    return MediaInfo(
        duration=duration,
        width=int(video.get("width", 0)),
        height=int(video.get("height", 0)),
        fps=_fps(video.get("avg_frame_rate", "0/1")),
        video_bitrate=vbr,
        audio_streams=len(audio),
    )

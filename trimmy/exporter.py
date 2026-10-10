"""Export: re-encode the kept parts of a clip with ffmpeg.

- Video is re-encoded (NVENC on the GPU when available, else x264).
- Single kept range -> audio is copied untouched.
- .webm clips are saved as .mp4 (WebM can't hold H.264), always as a copy,
  with the audio re-encoded.
- Several kept ranges (middle cuts) -> pieces are joined in one ffmpeg pass,
  each read with its own seek, and audio is re-encoded at a high bitrate so
  the joins are clean.
- All audio tracks are preserved.
- Overwrite: writes a temp file first and replaces the original only on success.
"""
from __future__ import annotations

import os
import subprocess
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .log import log
from .models import EditList
from .probe import MediaInfo
from .settings import Settings
from .tools import NO_WINDOW, find_ffmpeg, forget_nvenc, nvenc_works


class ExportError(Exception):
    pass


class ExportCancelled(Exception):
    pass


@dataclass
class ExportResult:
    output_path: str
    overwrote: bool


TEMP_MARK = ".trimmy-tmp"       # clip.mp4 is encoded to clip.trimmy-tmp.mp4 first


# ---------------------------------------------------------------- helpers
def choose_encoder(settings: Settings, ffmpeg: str) -> str:
    if settings.encoder == "nvenc":
        return "nvenc"
    if settings.encoder == "x264":
        return "x264"
    return "nvenc" if nvenc_works(ffmpeg) else "x264"


def output_suffix(src: str) -> str:
    """Extension the export is written with. WebM can't hold H.264, so those
    clips are saved as .mp4; everything else keeps its own container."""
    suffix = Path(src).suffix
    return ".mp4" if suffix.lower() == ".webm" else suffix


def can_overwrite(src: str) -> bool:
    """False when the export has a different extension than the original."""
    return output_suffix(src) == Path(src).suffix


def unique_copy_path(src: str) -> str:
    p = Path(src)
    suffix = output_suffix(src)
    candidate = p.with_name(f"{p.stem}_trimmed{suffix}")
    n = 2
    while candidate.exists():
        candidate = p.with_name(f"{p.stem}_trimmed ({n}){suffix}")
        n += 1
    return str(candidate)


def _video_args(encoder: str, info: MediaInfo, settings: Settings) -> list[str]:
    target = int(info.video_bitrate * settings.bitrate_factor)
    if encoder == "nvenc":
        return ["-c:v", "h264_nvenc", "-preset", "p5", "-tune", "hq",
                "-rc", "vbr", "-b:v", str(target), "-maxrate", str(int(target * 1.6)),
                "-bufsize", str(target * 2), "-profile:v", "high", "-pix_fmt", "yuv420p"]
    return ["-c:v", "libx264", "-preset", "medium", "-b:v", str(target),
            "-maxrate", str(int(target * 1.6)), "-bufsize", str(target * 2),
            "-profile:v", "high", "-pix_fmt", "yuv420p"]


def build_command(ffmpeg: str, src: str, dst: str, edit: EditList,
                  info: MediaInfo, settings: Settings, encoder: str) -> list[str]:
    ranges = edit.kept
    if not ranges:
        raise ExportError("Nothing is selected to keep.")

    cmd = [ffmpeg, "-hide_banner", "-y", "-loglevel", "error",
           "-progress", "pipe:1", "-nostats"]
    video = _video_args(encoder, info, settings)

    if len(ranges) == 1:
        r = ranges[0]
        # -ss before -i is frame-accurate when re-encoding.
        cmd += ["-ss", f"{r.start:.3f}", "-t", f"{r.length:.3f}", "-i", src,
                "-map", "0:v:0", "-map", "0:a?"]
        if can_overwrite(src):
            cmd += video + ["-c:a", "copy"]
        else:
            # Container changed (.webm -> .mp4): its Opus/Vorbis audio doesn't
            # play reliably from an .mp4, so re-encode it.
            cmd += video + ["-c:a", "aac", "-b:a", "256k"]
    else:
        # The file is opened once per kept piece, each seeking straight to its
        # start, so nothing before or between the pieces is decoded.
        labels = []
        for i, r in enumerate(ranges):
            cmd += ["-ss", f"{r.start:.3f}", "-t", f"{r.length:.3f}", "-i", src]
            labels.append(f"[{i}:v:0]")
            labels += [f"[{i}:a:{j}]" for j in range(info.audio_streams)]
        outs = "[outv]" + "".join(f"[outa{j}]" for j in range(info.audio_streams))
        graph = "".join(labels) + f"concat=n={len(ranges)}:v=1:a={info.audio_streams}{outs}"
        cmd += ["-filter_complex", graph, "-map", "[outv]"]
        for j in range(info.audio_streams):
            cmd += ["-map", f"[outa{j}]"]
        cmd += video
        if info.audio_streams:
            cmd += ["-c:a", "aac", "-b:a", "256k"]

    if Path(dst).suffix.lower() in (".mp4", ".mov", ".m4v"):
        cmd += ["-movflags", "+faststart"]
    cmd.append(dst)
    return cmd


# ----------------------------------------------------------------- export
class Exporter:
    """Run one export. Call cancel() from another thread to stop it."""

    def __init__(self):
        self._proc: subprocess.Popen | None = None
        self._cancel = threading.Event()

    def cancel(self) -> None:
        self._cancel.set()
        if self._proc and self._proc.poll() is None:
            self._proc.terminate()

    def run(self, src: str, edit: EditList, info: MediaInfo, settings: Settings,
            overwrite: bool, on_progress: Callable[[float], None] | None = None
            ) -> ExportResult:
        ffmpeg = find_ffmpeg()
        if not ffmpeg:
            raise ExportError("ffmpeg was not found on PATH.")
        encoder = choose_encoder(settings, ffmpeg)
        if self._cancel.is_set():       # cancelled while the encoder was being checked
            raise ExportCancelled()

        srcp = Path(src)
        overwrite = overwrite and can_overwrite(src)
        if overwrite:
            dst = str(srcp.with_name(f"{srcp.stem}{TEMP_MARK}{srcp.suffix}"))
        else:
            dst = unique_copy_path(src)

        cmd = build_command(ffmpeg, src, dst, edit, info, settings, encoder)
        log.info("Export (%s, %s): %s", encoder, "overwrite" if overwrite else "copy",
                 subprocess.list2cmdline(cmd))
        total = max(edit.kept_duration, 0.001)
        stderr_lines: list[str] = []

        try:
            self._proc = subprocess.Popen(
                cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                encoding="utf-8", errors="replace", creationflags=NO_WINDOW)
            if self._cancel.is_set():   # cancel() ran just before ffmpeg existed
                self._proc.terminate()
            # Drain stderr on a thread so ffmpeg never blocks on a full pipe.
            t = threading.Thread(
                target=lambda: stderr_lines.extend(self._proc.stderr), daemon=True)
            t.start()
            for line in self._proc.stdout:
                if line.startswith("out_time_us=") or line.startswith("out_time_ms="):
                    try:
                        secs = int(line.split("=", 1)[1]) / 1_000_000
                    except ValueError:
                        continue
                    if on_progress:
                        on_progress(min(secs / total, 1.0))
            self._proc.wait()
            t.join(timeout=2)

            if self._cancel.is_set():
                raise ExportCancelled()
            if self._proc.returncode != 0:
                if encoder == "nvenc":
                    forget_nvenc()      # the GPU may have gone away; check again next save
                raise ExportError("ffmpeg failed:\n" + "".join(stderr_lines[-15:]))
            if not Path(dst).exists() or Path(dst).stat().st_size == 0:
                raise ExportError("ffmpeg finished but produced no file.")
        except BaseException:
            _silent_remove(dst)
            raise

        if on_progress:
            on_progress(1.0)
        if overwrite:
            try:
                os.replace(dst, src)
            except OSError as e:
                # Don't throw the finished encode away: keep it as a copy.
                copy = unique_copy_path(src)
                try:
                    os.replace(dst, copy)
                except OSError:
                    _silent_remove(dst)
                    raise ExportError(
                        f"Export succeeded but the original couldn't be replaced "
                        f"(is it open in another program?): {e}")
                raise ExportError(
                    f"The original couldn't be replaced (is it open in another "
                    f"program?), so the trim was saved as a copy instead:\n"
                    f"{Path(copy).name}")
            return ExportResult(src, True)
        return ExportResult(dst, False)


def is_temp_file(path: str | Path) -> bool:
    return Path(path).stem.endswith(TEMP_MARK)


def remove_stale_temp_files(folder: str | Path) -> None:
    """Delete temp files a crashed or killed export left behind. One that is
    still being written is locked by ffmpeg, so the delete fails harmlessly."""
    try:
        leftovers = [f for f in Path(folder).iterdir() if f.is_file() and is_temp_file(f)]
    except OSError:
        return
    for f in leftovers:
        _silent_remove(str(f))


def _silent_remove(path: str) -> None:
    try:
        os.remove(path)
    except OSError:
        pass

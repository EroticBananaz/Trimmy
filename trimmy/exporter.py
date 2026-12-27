"""Export: re-encode the kept parts of a clip with ffmpeg.

- Video is re-encoded (NVENC on the GPU when available, else x264). If the GPU
  refuses a clip (e.g. wider than 4096 pixels), it is saved with x264 instead.
- Single kept range -> audio is copied untouched.
- .webm clips are saved as .mp4 (WebM can't hold H.264), always as a copy,
  with the audio re-encoded.
- Several kept ranges (middle cuts) -> pieces are joined in one ffmpeg pass,
  each read with its own seek, and audio is re-encoded at a high bitrate so
  the joins are clean.
- All audio tracks are preserved, or none with no_audio. If removing the audio is
  the only change, the video is copied without re-encoding.
- Every save writes a temp file first, which gets its real name (or replaces the
  original) only on success.
- A new name: the result gets that name. With overwrite, the original is deleted
  once the new file is in place. If nothing was trimmed the file is simply renamed
  (or copied), without re-encoding.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import threading
import time
from dataclasses import dataclass, replace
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


TEMP_MARK = ".trimmy-tmp"       # clips are written to <process id>.trimmy-tmp.mp4 first
TEMP_KEEP = 60                  # seconds a finished temp file may wait for its real name


# ---------------------------------------------------------------- helpers
NVENC_MAX_SIDE = 4096     # NVIDIA's H.264 encoder refuses wider or taller video
MP4_FAMILY = (".mp4", ".mov", ".m4v")     # these can tell players to start part-way in


def choose_encoder(settings: Settings, ffmpeg: str, info: MediaInfo | None = None) -> str:
    if settings.encoder == "nvenc":
        return "nvenc"
    if settings.encoder == "x264":
        return "x264"
    if info and max(info.width, info.height) > NVENC_MAX_SIDE:
        return "x264"         # e.g. a 5120x1440 super-ultrawide clip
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
    return _unique_path(src, "_trimmed", output_suffix(src))


def screenshot_path(src: str, t: float) -> str:
    """A free name next to the clip, with the time in it: clip_1m05.20s.png"""
    minutes, hundredths = divmod(round(t * 100), 6000)
    return _unique_path(src, f"_{minutes}m{hundredths / 100:05.2f}s", ".png")


def _unique_path(src: str, tag: str, suffix: str) -> str:
    p = Path(src)
    candidate = p.with_name(f"{p.stem}{tag}{suffix}")
    n = 2
    while candidate.exists():
        candidate = p.with_name(f"{p.stem}{tag} ({n}){suffix}")
        n += 1
    return str(candidate)


def clean_stem(text: str, suffix: str) -> str:
    """A typed file name without its extension. Raises ValueError, with a message
    for the user, if Windows (or Trimmy) can't use it."""
    stem = text.strip()
    if suffix and stem.lower().endswith(suffix.lower()):
        stem = stem[:-len(suffix)].rstrip()
    if re.search(r'[<>:"/\\|?*\x00-\x1f]', stem):
        raise ValueError('A file name can\'t contain  < > : " / \\ | ? *')
    if stem.endswith("."):
        raise ValueError("A file name can't end with a dot")
    if re.fullmatch(r"(con|prn|aux|nul|com\d|lpt\d)(\..*)?", stem, re.IGNORECASE):
        raise ValueError(f"Windows doesn't allow the name {stem}")
    if stem.endswith(TEMP_MARK):              # the clip list would delete it as a leftover
        raise ValueError(f"A file name can't end with {TEMP_MARK}")
    if len(stem + suffix) > 255:
        raise ValueError("That name is too long")
    return stem


def _temp_path(src: str) -> str:
    """Short, so a long clip name can't push it past Windows' limit, and different
    for each Trimmy window."""
    return str(Path(src).with_name(f"{os.getpid()}{TEMP_MARK}{output_suffix(src)}"))


def renamed_path(src: str, stem: str) -> str:
    return str(Path(src).with_name(stem + output_suffix(src)))


def name_taken(src: str, stem: str, overwrite: bool) -> bool:
    """True if saving under this name would hit an existing file. When overwriting,
    the original itself doesn't count (a change of upper/lower case)."""
    dst = renamed_path(src, stem)
    return os.path.exists(dst) and not (overwrite and os.path.samefile(src, dst))


def _when_released(action: Callable[[], None], seconds: float = 2.0) -> None:
    """Run a file operation, trying again for a moment if the file is still in use."""
    end = time.monotonic() + seconds
    while True:
        try:
            return action()
        except PermissionError:
            if time.monotonic() > end:
                raise
            time.sleep(0.05)


def delete_file(path: str) -> None:
    """Delete for good (no Recycle Bin). Raises OSError if it can't be."""
    try:
        _when_released(lambda: os.remove(path))
    except FileNotFoundError:
        pass                                  # already gone
    log.info("Deleted %s", path)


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
    # x264 can't encode an odd width or height, so those lose one row of pixels
    even = "crop=trunc(iw/2)*2:trunc(ih/2)*2" if info.width % 2 or info.height % 2 else ""

    if edit.is_untouched and not info.audio_streams and can_overwrite(src):
        cmd += ["-i", src, "-map", "0:v:0", "-c", "copy"]     # only the audio is removed
    elif len(ranges) == 1:
        r = ranges[0]
        # -ss before -i is frame-accurate when re-encoding.
        cmd += ["-ss", f"{r.start:.3f}", "-t", f"{r.length:.3f}", "-i", src,
                "-map", "0:v:0"]
        if info.audio_streams:
            cmd += ["-map", "0:a"]
        if even:
            cmd += ["-vf", even]
        if can_overwrite(src):
            cmd += video + ["-c:a", "copy"]
            if Path(dst).suffix.lower() not in MP4_FAMILY:
                # Copied audio begins at the keyframe before the cut. An .mp4 hides
                # the extra from players; .mkv and .avi can't, so drop it.
                cmd += ["-copypriorss", "0"]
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
        if even:
            graph = graph.replace("[outv]", "[joined]") + f";[joined]{even}[outv]"
        cmd += ["-filter_complex", graph, "-map", "[outv]"]
        for j in range(info.audio_streams):
            # the filter drops the track's name ("Mic"), so take it from the source
            cmd += ["-map", f"[outa{j}]", f"-map_metadata:s:a:{j}", f"0:s:a:{j}"]
        cmd += video
        if info.audio_streams:
            cmd += ["-c:a", "aac", "-b:a", "256k"]

    if Path(dst).suffix.lower() in MP4_FAMILY:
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
            overwrite: bool, on_progress: Callable[[float], None] | None = None,
            new_stem: str | None = None, no_audio: bool = False) -> ExportResult:
        """new_stem: save under this name instead (no extension, see clean_stem)."""
        if no_audio:
            info = replace(info, audio_streams=0)
        overwrite = overwrite and can_overwrite(src)
        final = renamed_path(src, new_stem) if new_stem else None
        if final and name_taken(src, new_stem, overwrite):
            raise ExportError(f"{Path(final).name} already exists.")
        if final and edit.is_untouched and can_overwrite(src) and not no_audio:
            return self._rename_only(src, final, overwrite, on_progress)

        ffmpeg = find_ffmpeg()
        if not ffmpeg:
            raise ExportError("ffmpeg was not found on PATH.")
        encoder = choose_encoder(settings, ffmpeg, info)
        if self._cancel.is_set():       # cancelled while the encoder was being checked
            raise ExportCancelled()

        dst = _temp_path(src)

        def encode(enc: str) -> tuple[int, list[str]]:
            cmd = build_command(ffmpeg, src, dst, edit, info, settings, enc)
            log.info("Export (%s, %s): %s", enc, "overwrite" if overwrite else "copy",
                     subprocess.list2cmdline(cmd))
            return self._encode(cmd, max(edit.kept_duration, 0.001), on_progress)

        try:
            code, errors = encode(encoder)
            if code != 0 and encoder == "nvenc":
                forget_nvenc()          # the GPU may have gone away; check again next save
                if settings.encoder == "auto":
                    # The GPU refused this clip: save it on the CPU instead.
                    log.warning("NVENC failed, trying x264:\n%s", "".join(errors[-15:]))
                    if on_progress:
                        on_progress(0.0)
                    code, errors = encode("x264")
            if code != 0:
                raise ExportError("ffmpeg failed:\n" + "".join(errors[-15:]))
            if not Path(dst).exists() or Path(dst).stat().st_size == 0:
                raise ExportError("ffmpeg finished but produced no file.")
        except BaseException:
            _silent_remove(dst)
            raise

        if on_progress:
            on_progress(1.0)
        if not overwrite or (final and not os.path.exists(final)):
            out = final or unique_copy_path(src)
            try:
                _when_released(lambda: os.rename(dst, out))
            except OSError as e:
                _silent_remove(dst)
                raise ExportError(f"Export succeeded but {Path(out).name} "
                                  f"couldn't be written: {e}")
            if not overwrite:
                return ExportResult(out, False)
            try:
                delete_file(src)
            except OSError:
                raise ExportError(
                    f"The trim was saved as {Path(final).name}, but the original couldn't "
                    f"be deleted (is it open in another program?).")
            return ExportResult(final, True)
        try:
            _when_released(lambda: os.replace(dst, src))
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
        if final:                         # only upper/lower case changes
            _when_released(lambda: os.rename(src, final))
        return ExportResult(final or src, True)

    def _encode(self, cmd: list[str], total: float, on_progress) -> tuple[int, list[str]]:
        """Run one ffmpeg command. Returns its exit code and its error output."""
        stderr_lines: list[str] = []
        proc = self._proc = subprocess.Popen(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL,
            text=True, encoding="utf-8", errors="replace", creationflags=NO_WINDOW)
        if self._cancel.is_set():       # cancel() ran just before ffmpeg existed
            proc.terminate()
        # Drain stderr on a thread so ffmpeg never blocks on a full pipe.
        t = threading.Thread(target=lambda: stderr_lines.extend(proc.stderr), daemon=True)
        t.start()
        for line in proc.stdout:
            if line.startswith("out_time_us=") or line.startswith("out_time_ms="):
                try:
                    secs = int(line.split("=", 1)[1]) / 1_000_000
                except ValueError:
                    continue
                if on_progress:
                    on_progress(min(secs / total, 1.0))
        proc.wait()
        t.join(timeout=2)
        if self._cancel.is_set():
            raise ExportCancelled()
        return proc.returncode, stderr_lines

    def _rename_only(self, src: str, final: str, overwrite: bool, on_progress) -> ExportResult:
        """Nothing was trimmed: rename the file, or copy it as it is."""
        log.info("%s without re-encoding: %s -> %s", "Rename" if overwrite else "Copy", src, final)
        if overwrite:
            try:
                _when_released(lambda: os.rename(src, final))
            except OSError as e:
                raise ExportError(f"The file couldn't be renamed (is it open in another "
                                  f"program?): {e}")
            return ExportResult(final, True)
        tmp = _temp_path(src)
        try:
            total, done = max(os.path.getsize(src), 1), 0
            with open(src, "rb") as a, open(tmp, "wb") as b:
                while chunk := a.read(8 << 20):
                    if self._cancel.is_set():
                        raise ExportCancelled()
                    b.write(chunk)
                    done += len(chunk)
                    if on_progress:
                        on_progress(done / total)
            shutil.copystat(src, tmp)
            _when_released(lambda: os.rename(tmp, final))
        except OSError as e:
            _silent_remove(tmp)
            raise ExportError(f"The file couldn't be copied: {e}")
        except BaseException:
            _silent_remove(tmp)
            raise
        return ExportResult(final, False)


def is_temp_file(path: str | Path) -> bool:
    return Path(path).stem.endswith(TEMP_MARK)


def remove_stale_temp_files(folder: str | Path) -> None:
    """Delete temp files a crashed or killed export left behind. One that is still
    being written is locked by ffmpeg, so the delete fails harmlessly; one that was
    just finished may be about to get its real name in another Trimmy window."""
    old = time.time() - TEMP_KEEP
    try:
        leftovers = [f for f in Path(folder).iterdir()
                     if is_temp_file(f) and f.is_file() and f.stat().st_mtime < old]
    except OSError:
        return
    for f in leftovers:
        _silent_remove(str(f))


def _silent_remove(path: str) -> None:
    try:
        os.remove(path)
    except OSError:
        pass

"""Engine tests: build a small synthetic clip and export it several ways.
Run from the project folder:  python -m tests.test_engine
Uses the x264 encoder so it works on any machine (including without a GPU)."""
import json, os, subprocess, sys, tempfile, threading, time
from dataclasses import replace
from pathlib import Path

from trimmy import exporter
from trimmy.exporter import (ExportCancelled, ExportError, Exporter, build_command, choose_encoder,
                             clean_stem, remove_stale_temp_files, screenshot_path,
                             unique_copy_path)
from trimmy.waveform import WaveReader
from trimmy.models import EditList, Range
from trimmy.probe import MediaInfo, probe
from trimmy.settings import Settings
from trimmy import tools
from trimmy.util import fmt_time, fmt_when


def make_clip(path: str, seconds=10, audio_tracks=2):
    cmd = ["ffmpeg", "-y", "-loglevel", "error",
           "-f", "lavfi", "-i", f"testsrc=size=640x360:rate=30:duration={seconds}"]
    for i in range(audio_tracks):
        cmd += ["-f", "lavfi", "-i", f"sine=frequency={440 * (i + 1)}:duration={seconds}"]
    cmd += ["-map", "0:v"] + sum([["-map", f"{i + 1}:a"] for i in range(audio_tracks)], [])
    if path.lower().endswith(".webm"):
        cmd += ["-c:v", "libvpx-vp9", "-deadline", "realtime", "-cpu-used", "8",
                "-b:v", "2M", "-c:a", "libopus", path]
    else:
        cmd += ["-c:v", "libx264", "-b:v", "2M", "-c:a", "aac", path]
    subprocess.run(cmd, check=True)


def check(label, cond):
    print(("PASS " if cond else "FAIL ") + label)
    if not cond:
        check.failed = True
check.failed = False


def settings_checks():
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "Trimmy" / "settings.json"
        s = Settings(last_folder=r"D:\Clips", volume=35, overwrite=True, win_x=-40,
                     video_extensions=(".mp4", ".mkv"))
        s.save(f)
        check("settings round-trip", Settings.load(f) == s)
        check("settings save leaves no temp file", os.listdir(f.parent) == ["settings.json"])

        # a save that fails part-way keeps the old file
        good = f.read_text(encoding="utf-8")
        real_replace = os.replace
        def fail(*a):
            raise OSError("disk full")
        os.replace = fail
        try:
            Settings(volume=1).save(f)
            check("a failed settings save doesn't crash", True)
        except OSError:
            check("a failed settings save doesn't crash", False)
        finally:
            os.replace = real_replace
        check("a failed settings save keeps the old file",
              f.read_text(encoding="utf-8") == good and os.listdir(f.parent) == ["settings.json"])

        # bad values fall back to the default; good ones next to them are kept
        f.write_text(json.dumps({
            "accent_color": "green", "volume": "loud", "win_w": "wide", "win_x": 1.5,
            "max_recent": 0, "video_extensions": ".mp4", "last_folder": 5, "muted": 1,
            "encoder": "vp9", "bitrate_factor": "high", "overwrite": True, "win_h": 700,
            "no_such_setting": 1}), encoding="utf-8")
        got, base = Settings.load(f), Settings()
        bad = ("accent_color", "volume", "win_w", "win_x", "max_recent", "video_extensions",
               "last_folder", "muted", "encoder", "bitrate_factor")
        check("bad settings fall back to defaults",
              all(getattr(got, k) == getattr(base, k) for k in bad))
        check("good settings next to bad ones are kept", got.overwrite is True and got.win_h == 700)
        f.write_text(json.dumps({"volume": 250, "bitrate_factor": 2,
                                 "video_extensions": [".MP4", ".mkv"]}), encoding="utf-8")
        got = Settings.load(f)
        check("settings are tidied on load", got.volume == 100 and got.bitrate_factor == 2.0
              and isinstance(got.bitrate_factor, float) and got.video_extensions == (".mp4", ".mkv"))
        for label, text in (("not an object", "[1, 2]"), ("cut short", '{"volume": 4'), ("empty", "")):
            f.write_text(text, encoding="utf-8")
            check(f"settings file that is {label} gives defaults", Settings.load(f) == Settings())


        # up to 1.3 every file held the green accent; now that means "the theme's own"
        f.write_text(json.dumps({"accent_color": "#22C55E", "theme": "pink"}), encoding="utf-8")
        got = Settings.load(f)
        check("the old default accent and a bad theme give the default look",
              got.accent_color == "" and got.theme == "green")
        f.write_text(json.dumps({"accent_color": "#ff8800", "theme": "red"}), encoding="utf-8")
        got = Settings.load(f)
        check("a chosen accent and theme are kept", got.accent_color == "#ff8800" and got.theme == "red")

        # two windows: each saves only what was changed in it
        a, b = Settings.load(f), Settings.load(f)
        a.theme = "blue"; a.save(f)
        b.volume = 12; b.save(f); b.max_recent = 50; b.save(f)
        a.overwrite = True; a.save(f)
        got = Settings.load(f)
        check("two windows don't undo each other's settings", (got.theme, got.volume, got.max_recent,
              got.overwrite) == ("blue", 12, 50, True))


def nvenc_checks():
    """The NVENC test encode: a pass is remembered, a fail is tried again."""
    runs, result = [], [0]
    class Done:
        def __init__(self, code): self.returncode = code
    real_run = tools.subprocess.run
    tools.subprocess.run = lambda cmd, **kw: (runs.append(cmd), Done(result[0]))[1]
    try:
        tools.forget_nvenc()
        ok = tools.nvenc_works("ffmpeg") and tools.nvenc_works("ffmpeg")
        check("a working NVENC check runs once per session", ok and len(runs) == 1)
        tools.forget_nvenc(); tools.nvenc_works("ffmpeg")
        check("NVENC is checked again after a failed encode", len(runs) == 2)
        tools.forget_nvenc(); result[0] = 1; runs.clear()
        bad = tools.nvenc_works("ffmpeg") or tools.nvenc_works("ffmpeg")
        check("a failing NVENC check is tried again each time", not bad and len(runs) == 2)
    finally:
        tools.subprocess.run = real_run
        tools.forget_nvenc()


def update_checks():
    """Comparing the version GitHub reports with this one."""
    from trimmy.updates import is_newer, parse_version
    check("versions are read with or without a v", parse_version("v1.3") == (1, 3)
          and parse_version("1.3.1") == (1, 3, 1) and parse_version("beta") is None)
    check("newer versions are spotted", is_newer("1.4", "1.3") and is_newer("v1.10", "1.9")
          and is_newer("1.3.1", "1.3"))
    check("the same or older versions aren't", not is_newer("1.3", "1.3")
          and not is_newer("1.3.0", "1.3") and not is_newer("1.2", "1.3")
          and not is_newer("", "1.3") and not is_newer("nightly", "1.3"))
    s = Settings.load(Path(tempfile.mkdtemp()) / "none.json")
    check("update settings default to checking", s.check_updates and s.update_checked == 0.0)


def odd_file_checks(d, s):
    """Files that state no length, have an odd size, or have named audio tracks."""
    ff = ["ffmpeg", "-y", "-loglevel", "error"]
    # as a crash leaves it: written to a pipe, so no length is filled in, and cut short
    raw = subprocess.run(ff + ["-f", "lavfi", "-i", "testsrc=size=320x180:rate=30:duration=20",
                               "-f", "lavfi", "-i", "sine=duration=20", "-c:v", "libx264", "-c:a", "aac",
                               "-f", "matroska", "-"], check=True, stdout=subprocess.PIPE).stdout
    crash = os.path.join(d, "crash.mkv"); Path(crash).write_bytes(raw[:len(raw) * 3 // 4])
    info = probe(crash)
    check(f"a recording cut off by a crash gets a length ({info.duration:.1f}s)", 10 < info.duration < 20)
    e = EditList(info.duration); e.keep_only(2, 7)
    check("and can be trimmed", abs(probe(Exporter().run(crash, e, info, s, False).output_path).duration - 5) < 0.3)

    odd = os.path.join(d, "odd.webm")
    subprocess.run(ff + ["-f", "lavfi", "-i", "testsrc=size=321x181:rate=30:duration=4", "-c:v", "libvpx-vp9",
                         "-deadline", "realtime", "-cpu-used", "8", odd], check=True)
    info = probe(odd)
    for cut in (False, True):
        e = EditList(info.duration); e.keep_only(1, 3)
        if cut:
            e.remove(1.5, 2)
        out = probe(Exporter().run(odd, e, info, s, False).output_path)
        check(f"an odd-sized video can be saved on the CPU ({'cut' if cut else 'trim'})",
              (out.width, out.height) == (320, 180))

    named = os.path.join(d, "named.mkv")
    subprocess.run(ff + ["-i", crash, "-map", "0:v", "-map", "0:a", "-map", "0:a", "-c", "copy", "-t", "8",
                         "-metadata:s:a:0", "title=Game", "-metadata:s:a:1", "title=Mic", named], check=True)
    info = probe(named); e = EditList(info.duration); e.remove(3, 5)
    out = Exporter().run(named, e, info, s, False).output_path
    titles = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries",
                             "stream_tags=title", "-of", "csv=p=0", out], capture_output=True, text=True)
    check("a middle cut keeps the audio track names", titles.stdout.split() == ["Game", "Mic"])


def main():
    s = Settings(encoder="x264")
    check("times round up to the next minute", fmt_time(59.999, ms=True) == "1:00.00"
          and fmt_time(3599.999, ms=True) == "1:00:00.00" and fmt_time(59.99, ms=True) == "0:59.99")
    check("dates from another year say so", "2001" in fmt_when(1_000_000_000)
          and str(time.localtime().tm_year) not in fmt_when(time.time()))
    with tempfile.TemporaryDirectory() as d:
        src = os.path.join(d, "clip.mp4")
        make_clip(src)
        info = probe(src)
        check("probe duration ~10s", abs(info.duration - 10) < 0.3)
        check("probe sees 2 audio tracks", info.audio_streams == 2)

        # --- edit model
        e = EditList(10)
        e.keep_only(2, 8)
        check("keep_only -> one range", e.kept == [Range(2, 8)])
        e.remove(4, 5)
        check("middle cut -> two ranges", e.kept == [Range(2, 4), Range(5, 8)])
        e.restore(4, 5)
        check("restore merges back", e.kept == [Range(2, 8)])
        e = EditList(10); e.set_in(1); e.set_out(9)
        e.remove(0, 4); e.restore_within_trim(0, 4)
        e.remove(6, 10); e.restore_within_trim(6, 10)
        check("cut then restore keeps the trim", e.kept == [Range(1, 9)])
        snap = e.snapshot(); e.set_in(3); e.load(snap); e.remove(0, 4); e.restore_within_trim(0, 4)
        check("snapshot carries the trim", e.kept == [Range(1, 9)])

        e = EditList(10); e.keep_only(2, 4); e.start_at(6)
        check("start past the end handle moves that handle to the end", e.kept == [Range(6, 10)])
        e = EditList(10); e.keep_only(6, 8); e.end_at(3)
        check("end before the start handle moves that handle to the start", e.kept == [Range(0, 3)])
        e = EditList(10); e.keep_only(2, 4); e.start_at(4)
        check("start exactly on the end handle counts as past it", e.kept == [Range(4, 10)])
        e = EditList(10); e.start_at(10); e.end_at(0)
        check("no start at the very end, no end at the very start", e.is_untouched)
        e = EditList(10); e.remove(4, 5); e.start_at(2); e.end_at(8)
        check("start and end inside the clip keep a middle cut", e.kept == [Range(2, 4), Range(5, 8)])

        # --- waveform: silent, loud, then no sound for the last part
        wave = os.path.join(d, "wave.mkv")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "color=s=64x64:d=8",
                        "-f", "lavfi", "-i", "aevalsrc='0.5*sin(2*PI*440*t)*gte(t,2)':d=6", wave],
                       check=True, stdin=subprocess.DEVNULL)
        lv = WaveReader().run(wave, 8.0)
        def mean(a, b):
            part = lv[int(len(lv) * a / 8):int(len(lv) * b / 8)]
            return sum(part) / len(part)
        check("the waveform follows the sound", len(lv) == 2000 and mean(0, 1.9) < 0.02
              and mean(2.1, 5.9) > 0.8 and mean(6.1, 8) == 0)
        check("an unreadable file has no waveform", WaveReader().run(os.path.join(d, "no.mp4"), 5) == [])
        wr = WaveReader(); wr.cancel()
        check("a cancelled waveform is empty", wr.run(wave, 8.0) == [])
        os.remove(wave)

        # --- single trim, copy (not overwrite)
        e = EditList(info.duration); e.keep_only(2, 7)
        prog, early = [], []
        def progress(f):
            prog.append(f); early.append(os.path.exists(os.path.join(d, "clip_trimmed.mp4")))
        res = Exporter().run(src, e, info, s, overwrite=False, on_progress=progress)
        check("a copy gets its name only once it's complete", not any(early))
        out = probe(res.output_path)
        check("single trim saves a copy", res.output_path.endswith("clip_trimmed.mp4")
              and Path(src).exists())
        check("single trim length ~5s", abs(out.duration - 5) < 0.3)
        check("single trim keeps 2 audio tracks", out.audio_streams == 2)
        check("progress reported and reaches 1.0", prog and prog[-1] == 1.0)

        # --- without audio
        res = Exporter().run(src, e, info, s, overwrite=False, new_stem="quiet", no_audio=True)
        out = probe(res.output_path)
        check("no audio: a trim has no sound", out.audio_streams == 0 and abs(out.duration - 5) < 0.3)
        cuts = EditList(info.duration); cuts.keep_only(1, 9); cuts.remove(4, 6)
        res = Exporter().run(src, cuts, info, s, overwrite=False, new_stem="quiet cut", no_audio=True)
        out = probe(res.output_path)
        check("no audio: a middle cut has no sound",
              out.audio_streams == 0 and abs(out.duration - 6) < 0.4)
        full = EditList(info.duration)
        res = Exporter().run(src, full, info, s, overwrite=False, new_stem="quiet full", no_audio=True)
        out = probe(res.output_path)
        cmd = build_command("ffmpeg", src, "out.mp4", full, replace(info, audio_streams=0), s, "x264")
        check("no audio: an untrimmed clip only loses its sound", out.audio_streams == 0
              and abs(out.duration - info.duration) < 0.1 and "libx264" not in cmd)
        shot = screenshot_path(src, 65.2)
        check("a picture is named after the clip and the time", shot.endswith("clip_1m05.20s.png"))
        Path(shot).touch()
        check("a picture never replaces another one",
              screenshot_path(src, 65.2).endswith("clip_1m05.20s (2).png"))

        # --- second copy doesn't clobber the first
        res2 = Exporter().run(src, e, info, s, overwrite=False)
        check("second copy gets a unique name", res2.output_path != res.output_path)

        # --- middle cut
        e = EditList(info.duration); e.keep_only(1, 9); e.remove(4, 6)
        res3 = Exporter().run(src, e, info, s, overwrite=False)
        out3 = probe(res3.output_path)
        check("middle cut length ~6s", abs(out3.duration - 6) < 0.4)
        check("middle cut keeps 2 audio tracks", out3.audio_streams == 2)
        cmd = build_command("ffmpeg", src, "out.mp4", e, info, s, "x264")
        seeks = [cmd[i + 1] for i, a in enumerate(cmd) if a == "-ss"]
        check("middle cut seeks to each piece instead of decoding from 0",
              seeks == ["1.000", "6.000"] and cmd.count("-i") == 2
              and "trim=" not in " ".join(cmd))

        # --- overwrite
        e = EditList(info.duration); e.keep_only(0, 4)
        res4 = Exporter().run(src, e, info, s, overwrite=True)
        new = probe(src)
        check("overwrite replaces original", res4.overwrote and abs(new.duration - 4) < 0.3)
        check("overwrite leaves no temp file",
              not any("trimmy-tmp" in n for n in os.listdir(d)))

        # --- failure leaves original alone
        bad = EditList(info.duration); bad._ranges = []
        try:
            Exporter().run(src, bad, info, s, overwrite=True)
            check("empty selection is rejected", False)
        except Exception:
            check("empty selection is rejected", True)
        check("original intact after failure", abs(probe(src).duration - 4) < 0.3)

        # --- overwrite while another program holds the original: keep the encode as a copy
        held = os.path.join(d, "held.mp4")
        make_clip(held)
        e = EditList(info.duration); e.keep_only(2, 7)
        with open(held, "rb"):
            try:
                Exporter().run(held, e, info, s, overwrite=True)
                check("blocked overwrite is reported", False)
            except ExportError as ex:
                check("blocked overwrite is reported", "held_trimmed.mp4" in str(ex))
        kept = os.path.join(d, "held_trimmed.mp4")
        check("blocked overwrite keeps the encode as a copy",
              Path(kept).exists() and abs(probe(kept).duration - 5) < 0.3)
        check("blocked overwrite leaves the original and no temp file",
              abs(probe(held).duration - 10) < 0.3
              and not any("trimmy-tmp" in n for n in os.listdir(d)))

        # --- the original is busy for a moment only (a virus scan, a thumbnail being made)
        f = open(held, "rb")
        def let_go(done):
            if done == 1.0:
                threading.Timer(0.5, f.close).start()
        res = Exporter().run(held, e, info, s, overwrite=True, on_progress=let_go)
        check("overwriting waits for a briefly busy original", res.overwrote
              and abs(probe(held).duration - 5) < 0.3)

        # --- saving under a new name
        r = os.path.join(d, "renames"); os.mkdir(r)
        base = os.path.join(r, "clip.mp4"); make_clip(base)
        rinfo = probe(base); whole = EditList(rinfo.duration)
        e = EditList(rinfo.duration); e.keep_only(2, 7)
        ls = lambda: sorted(os.listdir(r))
        res = Exporter().run(base, e, rinfo, s, overwrite=False, new_stem="best")
        check("trim under a new name keeps the original", ls() == ["best.mp4", "clip.mp4"]
              and not res.overwrote and abs(probe(res.output_path).duration - 5) < 0.3
              and abs(probe(base).duration - 10) < 0.3)
        for over in (False, True):
            try:
                Exporter().run(base, e, rinfo, s, overwrite=over, new_stem="best")
                check("a name that is taken is refused", False)
            except ExportError as ex:
                check("a name that is taken is refused", "already exists" in str(ex)
                      and abs(probe(base).duration - 10) < 0.3)
        data = Path(base).read_bytes()
        seen = []
        res = Exporter().run(base, whole, rinfo, s, overwrite=False, on_progress=seen.append,
                             new_stem="copy")
        check("untrimmed, new name: an exact copy", ls() == ["best.mp4", "clip.mp4", "copy.mp4"]
              and Path(res.output_path).read_bytes() == data and seen[-1] == 1.0)
        ex = Exporter(); ex.cancel()
        try:
            ex.run(base, whole, rinfo, s, overwrite=False, new_stem="never")
            check("a cancelled copy leaves nothing behind", False)
        except ExportCancelled:
            check("a cancelled copy leaves nothing behind",
                  ls() == ["best.mp4", "clip.mp4", "copy.mp4"])
        with open(base, "rb"):
            try:
                Exporter().run(base, e, rinfo, s, overwrite=True, new_stem="held")
                check("original in use: reported, and both files are kept", False)
            except ExportError as ex:
                check("original in use: reported, and both files are kept", "held.mp4" in str(ex)
                      and Path(base).read_bytes() == data
                      and abs(probe(os.path.join(r, "held.mp4")).duration - 5) < 0.3)
        os.remove(os.path.join(r, "held.mp4"))
        res = Exporter().run(base, e, rinfo, s, overwrite=True, new_stem="final")
        check("overwrite under a new name deletes the original", res.overwrote
              and ls() == ["best.mp4", "copy.mp4", "final.mp4"]
              and abs(probe(res.output_path).duration - 5) < 0.3)
        copy = os.path.join(r, "copy.mp4")
        Exporter().run(copy, whole, rinfo, s, overwrite=True, new_stem="Copy")
        check("untrimmed, overwrite: just renamed, even if only the case changes",
              ls() == ["Copy.mp4", "best.mp4", "final.mp4"]
              and Path(copy).read_bytes() == data)
        Exporter().run(copy, e, rinfo, s, overwrite=True, new_stem="COPY")
        check("trim with only the case changed replaces the original",
              ls() == ["COPY.mp4", "best.mp4", "final.mp4"] and abs(probe(copy).duration - 5) < 0.3)
        check("a typed extension is dropped", clean_stem(" a b.MP4 ", ".mp4") == "a b"
              and clean_stem("v1.2", ".mp4") == "v1.2")
        for name in ("a:b", "a\\b", "what?", "con", "LPT1.x", "end.", "x.trimmy-tmp", "y" * 252):
            try:
                clean_stem(name, ".mp4"); check(f"name {name[:12]!r} is refused", False)
            except ValueError:
                check(f"name {name[:12]!r} is refused", True)

        # --- temp files left by a crashed export are cleaned up
        stale = os.path.join(d, "gone.trimmy-tmp.mp4")
        busy = os.path.join(d, "busy.trimmy-tmp.mp4")
        Path(stale).write_bytes(b"half an encode"); Path(busy).write_bytes(b"in progress")
        names = set(os.listdir(d))
        remove_stale_temp_files(d)
        check("a temp file from just now is left alone", set(os.listdir(d)) == names)
        for f in (stale, busy):
            os.utime(f, (time.time() - 300,) * 2)
        with open(busy, "rb"):
            remove_stale_temp_files(d)
            check("leftover temp file is removed, one in use is left alone",
                  set(os.listdir(d)) == names - {"gone.trimmy-tmp.mp4"})
        remove_stale_temp_files(d)
        check("cleanup touches nothing but temp files",
              set(os.listdir(d)) == names - {"gone.trimmy-tmp.mp4", "busy.trimmy-tmp.mp4"})

        # --- cancel before ffmpeg has started
        before = set(os.listdir(d))
        ex = Exporter(); ex.cancel()
        started = time.perf_counter()
        try:
            ex.run(src, e, info, s, overwrite=False)
            check("early cancel stops the export", False)
        except ExportCancelled:
            check("early cancel stops the export", ex._proc is None
                  and time.perf_counter() - started < 0.5)
        check("early cancel writes nothing", set(os.listdir(d)) == before)

        # --- names outside the Windows default codepage (curly quotes)
        odd = os.path.join(d, "clip “final”.mp4")
        make_clip(odd)
        try:
            oinfo = probe(odd)
            check("odd filename opens", abs(oinfo.duration - 10) < 0.3)
            e = EditList(oinfo.duration); e.keep_only(2, 7)
            res5 = Exporter().run(odd, e, oinfo, s, overwrite=False)
            check("odd filename exports", abs(probe(res5.output_path).duration - 5) < 0.3)
        except Exception as ex:
            check(f"odd filename opens and exports ({type(ex).__name__})", False)
        broken = os.path.join(d, "broken “clip”.mp4")
        Path(broken).write_bytes(b"not a video")
        try:
            Exporter().run(broken, e, info, s, overwrite=False)
            check("odd filename: ffmpeg's error is reported", False)
        except Exception as ex:
            check("odd filename: ffmpeg's error is reported", "“clip”" in str(ex))

        # --- .webm clips are saved as .mp4 copies (WebM can't hold H.264)
        webm = os.path.join(d, "web.webm")
        make_clip(webm)
        winfo = probe(webm)
        e = EditList(winfo.duration); e.keep_only(2, 7)
        res6 = Exporter().run(webm, e, winfo, s, overwrite=False)
        out6 = probe(res6.output_path)
        check("webm single trim saves an .mp4 copy",
              res6.output_path.endswith("web_trimmed.mp4") and abs(out6.duration - 5) < 0.3)
        check("webm single trim keeps 2 audio tracks", out6.audio_streams == 2)
        e = EditList(winfo.duration); e.keep_only(1, 9); e.remove(4, 6)
        res7 = Exporter().run(webm, e, winfo, s, overwrite=False)
        out7 = probe(res7.output_path)
        check("webm middle cut saves an .mp4 copy", res7.output_path.endswith(".mp4")
              and abs(out7.duration - 6) < 0.4 and out7.audio_streams == 2)
        res8 = Exporter().run(webm, e, winfo, s, overwrite=True)
        check("webm overwrite saves a copy instead", not res8.overwrote
              and res8.output_path.endswith(".mp4") and Path(res8.output_path).exists()
              and abs(probe(webm).duration - 10) < 0.3)
        check("webm export leaves no temp file",
              not any("trimmy-tmp" in n for n in os.listdir(d)))

        # --- .mkv and .avi can't hide copied audio from before the cut, so none may be saved
        for ext in (".mkv", ".avi"):
            other = os.path.join(d, "other" + ext)
            make_clip(other)
            oinfo = probe(other)
            e = EditList(oinfo.duration); e.keep_only(2, 7)
            out = probe(Exporter().run(other, e, oinfo, s, overwrite=False).output_path)
            check(f"{ext} trim has no sound from before the cut ({out.duration:.2f}s, want 5)",
                  abs(out.duration - 5) < 0.3)
            cmd = build_command("ffmpeg", other, "out" + ext, e, oinfo, s, "x264")
            check(f"{ext} trim keeps both audio tracks, copied", out.audio_streams == 2
                  and cmd[cmd.index("-c:a") + 1] == "copy")

        # --- the GPU refuses a clip: auto falls back to the CPU, forced NVENC doesn't
        wide = MediaInfo(10, 5120, 1440, 60, 20_000_000, 1)
        check("auto uses the CPU for clips wider than 4096",
              choose_encoder(Settings(encoder="auto"), "ffmpeg", wide) == "x264"
              and choose_encoder(Settings(encoder="nvenc"), "ffmpeg", wide) == "nvenc")
        real_args, real_works = exporter._video_args, exporter.nvenc_works
        def broken_gpu(enc, *a):
            if enc == "nvenc":                # an option ffmpeg rejects, like a refusing GPU
                return ["-c:v", "libx264", "-preset", "no-such-preset"]
            return real_args(enc, *a)
        exporter._video_args, exporter.nvenc_works = broken_gpu, lambda *a: True
        try:
            src = os.path.join(d, "gpu.mp4")
            make_clip(src)
            info = probe(src)
            e = EditList(info.duration); e.keep_only(2, 7)
            prog = []
            res9 = Exporter().run(src, e, info, Settings(encoder="auto"), overwrite=False,
                                  on_progress=prog.append)
            check("a refused GPU encode is saved on the CPU instead",
                  abs(probe(res9.output_path).duration - 5) < 0.3 and prog[-1] == 1.0)
            before = set(os.listdir(d))
            try:
                Exporter().run(src, e, info, Settings(encoder="nvenc"), overwrite=False)
                check("forced NVENC that fails is reported", False)
            except ExportError:
                check("forced NVENC that fails is reported", True)
            check("a failed encode leaves nothing behind", set(os.listdir(d)) == before)
        finally:
            exporter._video_args, exporter.nvenc_works = real_args, real_works

        odd_file_checks(d, s)

    settings_checks()
    nvenc_checks()
    update_checks()
    sys.exit(1 if check.failed else 0)


if __name__ == "__main__":
    main()

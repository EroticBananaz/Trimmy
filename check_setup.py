"""Checks that this PC has everything Trimmy needs.
Run:  python check_setup.py
"""
import sys

from trimmy.tools import find_ffmpeg, find_ffprobe, nvenc_works


def line(ok, label, hint=""):
    print(("[ OK ] " if ok else "[FAIL] ") + label)
    if not ok and hint:
        print("       -> " + hint)
    return ok


def main():
    results = []
    v = sys.version_info
    results.append(line(v >= (3, 10), f"Python {v.major}.{v.minor}.{v.micro}",
                        "Trimmy needs Python 3.10 or newer."))
    ff = find_ffmpeg()
    results.append(line(bool(ff), f"ffmpeg found ({ff})" if ff else "ffmpeg found",
                        "ffmpeg must be on your PATH."))
    results.append(line(bool(find_ffprobe()), "ffprobe found",
                        "ffprobe comes with ffmpeg; it must be on your PATH too."))
    nv = nvenc_works(ff) if ff else False
    print(("[ OK ] " if nv else "[WARN] ") + "NVENC (GPU encoding) works"
          + ("" if nv else "  -> Trimmy will fall back to slower CPU encoding."))

    try:
        import PySide6
        results.append(line(True, f"PySide6 {PySide6.__version__}"))
    except ImportError:
        results.append(line(False, "PySide6 installed", "Run: pip install -r requirements.txt"))

    try:
        import mpv
        player = mpv.MPV()
        player.terminate()
        results.append(line(True, "libmpv (video player) loads"))
    except ImportError:
        results.append(line(False, "python-mpv installed", "Run: pip install -r requirements.txt"))
    except OSError:
        results.append(line(False, "libmpv-2.dll found",
                            "Download libmpv (mpv-2.dll / libmpv-2.dll) and put it in this folder."))
    except Exception as e:  # noqa: BLE001
        results.append(line(False, f"libmpv loads ({e})"))

    print()
    print("All required checks passed." if all(results)
          else "Some checks failed - fix the [FAIL] lines above and run this again.")


if __name__ == "__main__":
    main()

"""Build the Windows installer: build/out/Trimmy-Setup-<version>.exe

Run from the project folder:  python packaging/build.py

Needs, on the building PC only:
- PyInstaller (pip install pyinstaller) and Inno Setup 6 (winget install JRSoftware.InnoSetup)
- build/vendor/ffmpeg/ffmpeg-*/bin/  a "win64-gpl-shared" build from
  https://github.com/BtbN/FFmpeg-Builds/releases (unzipped)
- build/vendor/mpv/libmpv-2.dll      from an mpv-dev-x86_64-*.7z at
  https://github.com/shinchiro/mpv-winbuild-cmake/releases (unpacked)
The version comes from trimmy/__init__.py. Put the ffmpeg and mpv builds used in
THIRD_PARTY_NOTICES.md before releasing.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUILD = ROOT / "build"
VENDOR = BUILD / "vendor"


def fail(msg: str) -> None:
    print("ERROR: " + msg)
    sys.exit(1)


def find_iscc() -> Path:
    for base in (os.environ.get("LOCALAPPDATA", ""), r"C:\Program Files (x86)", r"C:\Program Files"):
        p = Path(base) / ("Programs" if "AppData" in base else "") / "Inno Setup 6" / "ISCC.exe"
        if p.is_file():
            return p
    fail("Inno Setup 6 not found (winget install JRSoftware.InnoSetup).")


def main() -> None:
    version = re.search(r'__version__ = "(.+?)"',
                        (ROOT / "trimmy" / "__init__.py").read_text()).group(1)
    ffmpeg = next((VENDOR / "ffmpeg").glob("ffmpeg-*/bin/ffmpeg.exe"), None)
    if not ffmpeg:
        fail("No ffmpeg build in build/vendor/ffmpeg (see the top of this file).")
    if not (VENDOR / "mpv" / "libmpv-2.dll").is_file():
        fail("No build/vendor/mpv/libmpv-2.dll (see the top of this file).")
    iscc = find_iscc()

    print(f"Building Trimmy {version}")
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
                    "--distpath", str(BUILD / "dist"), "--workpath", str(BUILD / "work"),
                    str(ROOT / "packaging" / "trimmy.spec")], check=True)

    # ffmpeg, where trimmy/tools.py looks for it (ffplay isn't needed)
    dest = BUILD / "dist" / "Trimmy" / "_internal" / "ffmpeg"
    shutil.copytree(ffmpeg.parent, dest, ignore=shutil.ignore_patterns("ffplay.exe"))

    # Licences of everything inside the installed app
    lic = BUILD / "licenses"
    shutil.rmtree(lic, ignore_errors=True)
    lic.mkdir(parents=True)
    shutil.copy(ROOT / "LICENSE", lic / "Trimmy-LICENSE.txt")
    shutil.copy(ROOT / "THIRD_PARTY_NOTICES.md", lic / "THIRD_PARTY_NOTICES.md")
    shutil.copy(ffmpeg.parent.parent / "LICENSE.txt", lic / "ffmpeg-GPL-3.0.txt")
    shutil.copy(Path(sys.base_prefix) / "LICENSE.txt", lic / "Python-LICENSE.txt")
    for f in (ROOT / "packaging" / "licenses").iterdir():
        shutil.copy(f, lic / f.name)

    subprocess.run([str(iscc), f"/DAppVersion={version}", "/Q",
                    str(ROOT / "packaging" / "trimmy.iss")], check=True)
    out = BUILD / "out" / f"Trimmy-Setup-{version}.exe"
    print(f"Done: {out} ({out.stat().st_size / 1e6:.0f} MB)")


if __name__ == "__main__":
    main()

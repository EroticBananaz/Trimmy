"""Settings stored in a small JSON file so new options are easy to add."""
from __future__ import annotations

import json
import logging
import os
import re
from dataclasses import asdict, dataclass, fields
from pathlib import Path

log = logging.getLogger("trimmy")      # same logger as log.py, which imports this module
ENCODERS = ("auto", "nvenc", "x264")
THEMES = ("green", "dracula", "blue", "red", "light")      # colors are in ui/theme.py
OLD_ACCENT = "#22c55e"     # up to 1.3 every settings file held this, chosen or not


def settings_path() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home())
    return Path(base) / "Trimmy" / "settings.json"


def _clean(name: str, v, default):
    """A value read from the file, in the form the app expects.
    Raises ValueError if it can't be used; the default is kept then."""
    def need(ok: bool):
        if not ok:
            raise ValueError
    is_int = isinstance(v, int) and not isinstance(v, bool)
    if name == "accent_color":
        need(isinstance(v, str) and re.fullmatch(r"(#[0-9a-fA-F]{6})?", v) is not None)
        return "" if v.lower() == OLD_ACCENT else v
    elif name == "theme":
        need(v in THEMES)
    elif name == "encoder":
        need(v in ENCODERS)
    elif name == "bitrate_factor":
        need((is_int or isinstance(v, float)) and 0.1 <= v <= 10)
        return float(v)
    elif name == "volume":
        need(is_int)
        return min(max(v, 0), 100)
    elif name in ("win_x", "win_y"):
        need(v is None or is_int)
    elif name == "max_recent":
        need(is_int and v >= 1)
    elif name == "update_checked":
        need((is_int or isinstance(v, float)) and v >= 0)
        return float(v)
    elif name == "video_extensions":
        need(isinstance(v, (list, tuple)) and v
             and all(isinstance(x, str) and re.fullmatch(r"\.\w+", x) for x in v))
        return tuple(x.lower() for x in v)
    elif isinstance(default, bool):
        need(isinstance(v, bool))
    elif isinstance(default, int):         # win_w, win_h
        need(is_int and v >= 0)
    else:                                  # last_folder, update_latest
        need(isinstance(v, str))
    return v


@dataclass
class Settings:
    last_folder: str = ""
    theme: str = "green"               # one of THEMES
    accent_color: str = ""             # "" = the theme's own highlight color
    overwrite: bool = False            # the "Overwrite?" checkbox
    encoder: str = "auto"              # auto | nvenc | x264
    bitrate_factor: float = 1.15       # target video bitrate vs. the source
    volume: int = 80                   # preview volume, 0-100
    muted: bool = False
    win_w: int = 0                     # remembered window size / position
    win_h: int = 0
    win_x: int | None = None
    win_y: int | None = None
    win_maximized: bool = False
    max_recent: int = 25               # how many newest clips the picker shows
    check_updates: bool = True         # ask GitHub once a day for a newer version
    update_checked: float = 0.0        # when that last happened (time.time())
    update_latest: str = ""            # the newest version it found
    video_extensions: tuple = (".mp4", ".mkv", ".mov", ".webm", ".avi")
    _saved = None      # not a setting: the values as last read from or written to the file

    @classmethod
    def load(cls, path: Path | None = None) -> "Settings":
        path = path or settings_path()
        s = cls()
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return s
        except (OSError, ValueError) as e:
            log.warning("Settings file can't be read, using defaults: %s", e)
            return s
        if not isinstance(data, dict):
            log.warning("Settings file isn't a JSON object, using defaults")
            return s
        for f in fields(cls):
            if f.name in data:
                try:
                    setattr(s, f.name, _clean(f.name, data[f.name], getattr(s, f.name)))
                except ValueError:
                    log.warning("Ignoring bad setting %s = %r", f.name, data[f.name])
        s._saved = asdict(s)
        return s

    def save(self, path: Path | None = None) -> None:
        path = path or settings_path()
        mine = data = asdict(self)
        if self._saved and path.exists():
            # Another Trimmy window may have saved since: keep its value for
            # everything that wasn't changed in this one.
            theirs = Settings.load(path)._saved or mine
            data = {k: theirs[k] if v == self._saved[k] else v for k, v in mine.items()}
        # Write a new file and swap it in, so a crash or a full disk mid-write
        # can't leave a half-written settings file behind.
        tmp = path.with_name(path.name + ".tmp")
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
            os.replace(tmp, path)
            self._saved = mine
        except OSError as e:
            log.warning("Settings couldn't be saved: %s", e)
            try:
                tmp.unlink()
            except OSError:
                pass

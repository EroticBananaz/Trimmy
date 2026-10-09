"""Settings stored in a small JSON file so new options are easy to add."""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, fields
from pathlib import Path


def settings_path() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home())
    return Path(base) / "Trimmy" / "settings.json"


@dataclass
class Settings:
    last_folder: str = ""
    accent_color: str = "#22c55e"      # green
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
    video_extensions: tuple = (".mp4", ".mkv", ".mov", ".webm", ".avi")

    @classmethod
    def load(cls, path: Path | None = None) -> "Settings":
        path = path or settings_path()
        s = cls()
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return s
        known = {f.name for f in fields(cls)}
        for k, v in data.items():
            if k in known:
                setattr(s, k, tuple(v) if k == "video_extensions" else v)
        return s

    def save(self, path: Path | None = None) -> None:
        path = path or settings_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")

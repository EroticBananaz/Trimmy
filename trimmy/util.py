from __future__ import annotations
from datetime import datetime


def fmt_time(s: float, ms: bool = False) -> str:
    s = max(0.0, round(float(s), 2) if ms else float(s))     # 59.999 is 1:00.00, not 0:60.00
    h, m, sec = int(s // 3600), int(s % 3600 // 60), s % 60
    secs = f"{sec:05.2f}" if ms else f"{int(sec):02d}"
    return f"{h}:{m:02d}:{secs}" if h else f"{m}:{secs}"


def fmt_size(n: int) -> str:
    for unit, div in (("GB", 1 << 30), ("MB", 1 << 20)):
        if n >= div:
            return f"{n / div:.1f} {unit}"
    return f"{n / 1024:.0f} KB"


def fmt_when(ts: float) -> str:
    dt, now = datetime.fromtimestamp(ts), datetime.now()
    clock = dt.strftime("%I:%M %p").lstrip("0")
    days = (now.date() - dt.date()).days
    if days == 0:
        return f"Today, {clock}"
    if days == 1:
        return f"Yesterday, {clock}"
    year = f" {dt.year}" if dt.year != now.year else ""
    return f"{dt.strftime('%b')} {dt.day}{year}, {clock}"

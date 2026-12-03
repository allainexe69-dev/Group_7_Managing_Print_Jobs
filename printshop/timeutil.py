"""Clock helpers. All times are minutes since midnight (float), e.g. 09:13 -> 553.0."""

from __future__ import annotations


def parse_time(text: str) -> float:
    """Parse "HH:MM" or "HH:MM:SS" into minutes since midnight."""
    parts = [int(p) for p in text.strip().split(":")]
    if len(parts) == 2:
        hours, minutes, seconds = parts[0], parts[1], 0
    elif len(parts) == 3:
        hours, minutes, seconds = parts
    else:
        raise ValueError(f"Invalid time {text!r}, expected HH:MM or HH:MM:SS")
    if not (0 <= hours < 24 and 0 <= minutes < 60 and 0 <= seconds < 60):
        raise ValueError(f"Invalid time {text!r}")
    return hours * 60 + minutes + seconds / 60


def fmt_time(minutes: float | None, seconds: bool = True) -> str:
    """Format minutes since midnight as "HH:MM:SS" (or "HH:MM")."""
    if minutes is None:
        return "--:--"
    total = int(round(minutes * 60))
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    return f"{h:02d}:{m:02d}:{s:02d}" if seconds else f"{h:02d}:{m:02d}"


def fmt_duration(minutes: float) -> str:
    """Format a duration in minutes as "1m30s"."""
    total = int(round(abs(minutes) * 60))
    m, s = divmod(total, 60)
    sign = "-" if minutes < 0 else ""
    return f"{sign}{m}m{s:02d}s" if m else f"{sign}{s}s"

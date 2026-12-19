"""Unique time-unit conversion for runtime contracts (int64 milliseconds).

Catalog storage keeps ``timestamp_us`` and ``duration_s``. Runtime
``ScheduleInput`` / ``ScheduleOutput`` keep milliseconds. All sec/ms/us
conversion goes through this module.
"""

from __future__ import annotations


def sec_to_ms(sec: float) -> int:
    """Convert seconds to nearest int64 milliseconds."""
    return round(sec * 1000.0)


def ms_to_sec(ms: int) -> float:
    """Convert int64 milliseconds to seconds."""
    return ms / 1000.0


def ms_to_us(ms: int) -> int:
    """Convert int64 milliseconds to microseconds."""
    return ms * 1000


def us_to_ms(timestamp_us: int) -> int:
    """Convert microseconds to nearest int64 milliseconds."""
    return round(timestamp_us / 1000.0)


def duration_s_to_ms(duration_s: int) -> int:
    """Convert catalog ``duration_s`` (int64 seconds) to milliseconds."""
    return duration_s * 1000


def ms_to_duration_s(ms: int) -> int:
    """Convert milliseconds to catalog ``duration_s``, minimum 1 second when ms > 0."""
    if ms <= 0:
        return 0
    return max(1, round(ms / 1000.0))

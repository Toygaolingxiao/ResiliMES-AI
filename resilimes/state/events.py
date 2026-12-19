"""Deterministic discrete event types for the Sans-I/O state kernel."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class EventKind(StrEnum):
    """Seven core event types matching resilimes/smt/simulate.py (DD-STA-02..08)."""

    DONE = "DONE"
    DOWN_START = "DOWN_START"
    DOWN_END = "DOWN_END"
    WAKE = "WAKE"
    ARRIVE = "ARRIVE"
    QDEADLINE = "QDEADLINE"
    TICK = "TICK"


@dataclass(frozen=True, slots=True, order=True)
class SimEvent:
    """Heap-ordered immutable event tuple (moment_ms, seq, kind, slot, gen)."""

    moment_ms: int
    seq: int
    kind: EventKind
    slot: str
    gen: int = 0

"""Evaluation host over the current SMT2020 simulator.

Provides fab clock, calendars, and KPI. Must not grow a second scheduler.
The live ``smt`` / ``dispatch`` path stays in place until 48h parity.
"""

from __future__ import annotations

from resilimes.smt.fab import load_fab

__all__ = ["load_fab"]

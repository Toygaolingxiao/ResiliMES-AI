"""Scheduling kernel. The only module that produces ScheduleOutput."""

from __future__ import annotations

from resilimes.schedule.bootstrap import build_initial_state_and_table
from resilimes.schedule.engine import schedule

__all__ = [
    "build_initial_state_and_table",
    "schedule",
]

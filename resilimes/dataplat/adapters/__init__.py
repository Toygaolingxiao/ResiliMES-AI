"""Upstream adapters bridging read-only raw sources into L1 dataplat (BD-01)."""

from __future__ import annotations

from .smt2020_dataplat import build_smt2020_schedule_input

__all__ = ["build_smt2020_schedule_input"]

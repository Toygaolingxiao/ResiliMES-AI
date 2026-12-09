"""Published-dues facade lock (#105 Phase 0 CI gate).

Re-runs seeds 1-3 at 48 h under ambient plan+hard ResiliMES and compares
core KPIs to ``data/smt2020/benchmark_ci_lock.json``. Marked ``kpi_baseline``
so the dedicated CI job covers it with the HARD_QTIME plan lock.
"""

from __future__ import annotations

import pytest

from resilimes.smt.benchmark_lock import (
    CI_SEEDS,
    assert_rows_match_lock,
    load_lock,
    measure_lock_seeds,
)


@pytest.mark.kpi_baseline
def test_published_dues_resilimes_matches_ci_lock(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("RESILIMES_SCHED_MODE", raising=False)
    monkeypatch.delenv("RESILIMES_HARD_QTIME", raising=False)
    monkeypatch.delenv("RESILIMES_QTIME_FIX1", raising=False)
    monkeypatch.delenv("RESILIMES_FREEZE_LOTS", raising=False)
    monkeypatch.delenv("RESILIMES_FREEZE_MIN", raising=False)
    monkeypatch.delenv("RESILIMES_SCHED_FREEZE", raising=False)
    monkeypatch.delenv("RESILIMES_SCHED_TRACK", raising=False)

    lock = load_lock()
    assert [int(row["seed"]) for row in lock["seeds"]] == list(CI_SEEDS)
    assert lock["provenance"]["horizon_h"] == 48.0
    assert lock["provenance"]["policy"] == "resilimes"

    rows = measure_lock_seeds()
    assert_rows_match_lock(rows, lock)

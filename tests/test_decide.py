"""Dispatch ``decide()`` pure-path regression (#145 / #137 F2)."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

from resilimes.dispatch import (
    Decision,
    RankSnapshot,
    decide,
    decide_from_ranks,
    priority_for_snapshot,
    rank_from_snapshot,
    select_lots,
)
from resilimes.dispatch.params import default_pack
from resilimes.priority import tiered_key


def _fake_sim(**overrides: Any) -> Any:
    """Minimal surface for early exits in ``select_lots``."""
    base = {
        "fab": SimpleNamespace(tool_family=[0]),
        "live": lambda fam: [],
        "eligible": lambda lot, tool, moment: True,
        "fz": None,
        "ready": {},
        "policy": "fifo",
        "depth": [0],
        "threshold": [8],
        "params": default_pack(),
        "samples": [],
        "busy_samples": [],
        "_sample": lambda t0, nonempty: None,
    }
    base.update(overrides)
    sim = SimpleNamespace(**base)

    # bind _sample that mutates samples like the real sim
    def _sample(t0: float, nonempty: bool) -> None:
        sim.samples.append(t0)
        if nonempty:
            sim.busy_samples.append(t0)

    sim._sample = _sample
    return sim


def test_decide_empty_pool_returns_empty_decision() -> None:
    sim = _fake_sim()
    decision = decide(sim, tool=0, moment=0.0)
    assert isinstance(decision, Decision)
    assert decision.lots == ()
    assert decision.wake_at is None
    assert decision.reason == ""
    assert decision.as_tuple() == ([], None, "")


def test_decide_not_ready_wakes_at_earliest_ready() -> None:
    sim = _fake_sim(
        live=lambda fam: [1, 2],
        ready={1: 100.0, 2: 50.0},
    )
    decision = decide(sim, tool=0, moment=0.0)
    assert decision.lots == ()
    assert decision.wake_at == 50.0


def test_rank_snapshot_fifo_edd_and_tiered() -> None:
    fifo = RankSnapshot(
        policy="fifo",
        order_class="normal",
        slack_sec=10.0,
        setup_sec=0.0,
        ped=0.0,
        ready_sec=5.0,
        due_sec=100.0,
        lot=3,
    )
    edd = RankSnapshot(
        policy="edd",
        order_class="normal",
        slack_sec=10.0,
        setup_sec=0.0,
        ped=0.0,
        ready_sec=5.0,
        due_sec=100.0,
        lot=3,
    )
    assert rank_from_snapshot(fifo) == (5.0, 100.0, 3.0)
    assert rank_from_snapshot(edd) == (100.0, 5.0, 3.0)

    res = RankSnapshot(
        policy="resilimes",
        order_class="VIP",
        slack_sec=-1.0,
        setup_sec=20.0,
        ped=1.5,
        ready_sec=0.0,
        due_sec=10.0,
        lot=9,
    )
    key = tiered_key(order_class="VIP", slack_sec=-1.0, setup_sec=20.0, ped=1.5)
    assert rank_from_snapshot(res) == (*key, 0.0, 9.0)
    assert priority_for_snapshot(res).parts["tiered"] == key


def test_decide_from_ranks_picks_smallest_key() -> None:
    decision = decide_from_ranks(
        singles=((10, (2.0, 1.0)), (11, (1.0, 9.0)), (12, (1.0, 0.0))),
    )
    assert decision.lots == (12,)
    assert decide_from_ranks(singles=()).lots == ()


def test_select_lots_matches_decide_as_tuple() -> None:
    sim = _fake_sim()
    assert select_lots(sim, 0, 0.0) == decide(sim, 0, 0.0).as_tuple()

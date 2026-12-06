"""Bit parity for ``resilimes.priority`` vs the old kernel/planning paths (#137 F1)."""

from __future__ import annotations

from resilimes.kernel import score as score_mod
from resilimes.priority import (
    BANDS,
    CLASS_TIER,
    band_of,
    class_tier,
    plan_lot_priority,
    priority,
    tiered_key,
)
from resilimes.smt import planning as planning_mod


def test_tiered_key_matches_kernel_reexport() -> None:
    args = dict(order_class="VIP", slack_sec=-10.0, setup_sec=30.0, ped=2.5)
    assert tiered_key(**args) == score_mod.tiered_key(**args)
    assert class_tier("hot") == score_mod.class_tier("hot") == 1
    assert CLASS_TIER is score_mod.CLASS_TIER


def test_band_of_matches_planning_bands() -> None:
    assert BANDS is planning_mod.BANDS
    assert band_of(-1.0, 0.0) == "critical"
    assert band_of(10.0, -0.5) == "behind"
    assert band_of(10.0, 0.5) == "on_plan"
    assert band_of(10.0, 1.0) == "ahead"


def test_priority_parts_align_with_tiered_key() -> None:
    result = priority(
        order_class="normal",
        slack_sec=100.0,
        setup_sec=15.0,
        ped=0.5,
        ready_sec=5.0,
        lot=7,
    )
    expected = tiered_key(order_class="normal", slack_sec=100.0, setup_sec=15.0, ped=0.5)
    assert result.band == "on_time"
    assert result.rank == (*expected, 5.0, 7.0)
    assert result.parts["tiered"] == expected
    assert result.parts["class_tier"] == 2


def test_plan_lot_priority_rank_is_plan_rank() -> None:
    result = plan_lot_priority(
        order_class="VIP",
        band="critical",
        rank=3,
        score=-0.2,
        raw_slack_sec=-50.0,
    )
    assert result.band == "critical"
    assert result.rank == (3.0,)
    assert result.parts["derived_band"] == "critical"

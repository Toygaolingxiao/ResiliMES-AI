"""Q-time constraint graph: the architecture doc's slack numbers, chains, entry."""

from __future__ import annotations

import math

import pytest

from resilimes.optimize.qtime_graph import (
    LotRoute,
    QWindow,
    StepTime,
    WindowKind,
    chain_entry_blocked,
    contract_route,
    propagate,
    slack_by_id,
    start_opens_broken_hard_window,
    windows_from_cqt,
    with_delay,
)


def test_contract_example_initial_slack() -> None:
    route, windows = contract_route()
    prop = propagate(route, windows)
    slack = slack_by_id(prop)
    assert slack == {"P": 30.0, "C": 15.0, "A": 20.0, "B": 18.0, "OA": 30.0, "OB": 25.0}
    assert prop.binding_window == "C"
    assert prop.binding_kind == "window"
    assert prop.binding_slack == 15.0
    assert prop.earliest == (0.0, 10.0, 20.0, 30.0)
    assert prop.hard_feasible


def test_delay_propagates_through_the_chain() -> None:
    route, windows = contract_route()
    delayed = with_delay(route, 1, 12.0)
    prop = propagate(delayed, windows)
    assert prop.earliest == (0.0, 22.0, 32.0, 42.0)
    slack = slack_by_id(prop)
    assert slack["P"] == 18.0
    assert slack["C"] == 15.0
    assert slack["A"] == 8.0
    assert slack["B"] == 18.0
    assert slack["OA"] == 18.0
    assert slack["OB"] == 25.0
    assert prop.binding_window == "A"

    further = with_delay(delayed, 2, 5.0)
    again = slack_by_id(propagate(further, windows))
    assert again["C"] == 10.0
    assert again["B"] == 13.0
    assert again["P"] == 13.0
    assert again["OA"] == 13.0
    assert again["OB"] == 20.0
    assert again["A"] == 8.0
    assert propagate(further, windows).binding_window == "A"


def test_due_date_binds_when_it_is_tighter_than_every_window() -> None:
    route, windows = contract_route()
    tight = LotRoute(lot=7, ready_sec=0.0, due_finish_sec=25.0, steps=route.steps)
    prop = propagate(tight, windows)
    assert prop.binding_kind == "due"
    assert prop.binding_window is None
    assert prop.due_late
    assert prop.hard_feasible


def test_open_window_is_an_absolute_deadline() -> None:
    route = LotRoute(
        lot=1,
        ready_sec=0.0,
        due_finish_sec=math.inf,
        steps=tuple(StepTime(10.0) for _ in range(3)),
    )
    window = QWindow(
        "open",
        1,
        0,
        2,
        15.0,
        WindowKind.SINGLE,
        hard=True,
        opened_at=0.0,
    )
    prop = propagate(route, (window,))
    assert prop.windows[0].slack_sec == pytest.approx(-5.0)
    assert prop.windows[0].opened
    assert not prop.hard_feasible
    assert not start_opens_broken_hard_window(prop, 0)


def test_future_hard_window_masks_only_its_origin() -> None:
    route = LotRoute(
        lot=1,
        ready_sec=0.0,
        due_finish_sec=math.inf,
        steps=(StepTime(10.0), StepTime(10.0)),
    )
    window = QWindow("H", 1, 0, 1, 0.0, WindowKind.SINGLE, hard=True)
    prop = propagate(with_delay(route, 1, 5.0), (window,))
    assert prop.windows[0].slack_sec == pytest.approx(-5.0)
    assert start_opens_broken_hard_window(prop, 0)
    assert not start_opens_broken_hard_window(prop, 1)


def test_chain_entry_blocks_a_new_lot_and_lets_one_already_inside_leave() -> None:
    windows = (
        QWindow("A", 1, 0, 1, 20.0, WindowKind.CHAINED, chain_id="C1", chain_index=0),
        QWindow("B", 1, 1, 2, 18.0, WindowKind.CHAINED, chain_id="C1", chain_index=1),
    )
    steps = {10: 1, 11: 1, 12: 0}
    assert chain_entry_blocked(windows, steps, lot=12, step=0, cap=2)
    assert not chain_entry_blocked(windows, steps, lot=10, step=1, cap=2)
    assert not chain_entry_blocked(windows, {10: 1, 12: 0}, lot=12, step=0, cap=2)
    assert not chain_entry_blocked(windows, steps, lot=12, step=0, cap=None)


def test_cqt_import_links_consecutive_windows_and_leaves_gaps_single() -> None:
    chained = windows_from_cqt(3, [20.0, 18.0, 0.0], [1, 2, -1])
    assert [window.kind for window in chained] == [WindowKind.CHAINED, WindowKind.CHAINED]
    assert chained[0].chain_id == chained[1].chain_id
    assert [window.chain_index for window in chained] == [0, 1]

    singles = windows_from_cqt(3, [20.0, 0.0, 10.0], [1, -1, 4])
    assert [window.kind for window in singles] == [WindowKind.SINGLE, WindowKind.SINGLE]
    assert all(window.chain_id is None for window in singles)


def test_nested_window_outside_its_parent_is_rejected() -> None:
    route = LotRoute(
        lot=1, ready_sec=0.0, due_finish_sec=100.0, steps=tuple(StepTime(1.0) for _ in range(4))
    )
    parent = QWindow("P", 1, 0, 2, 10.0, WindowKind.SINGLE)
    child = QWindow("C", 1, 1, 3, 5.0, WindowKind.NESTED, parent_id="P")
    with pytest.raises(ValueError, match="not inside"):
        propagate(route, (parent, child))

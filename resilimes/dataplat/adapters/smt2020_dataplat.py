"""SMT2020 raw data -> L1 dataplat ScheduleInput adapter (BD-01, REQ-F-27).

This module is inside ``resilimes/dataplat/adapters/``. It may read
``resilimes.smt.fab`` and never mutates the loaded ``Fab``.
"""

from __future__ import annotations

from resilimes.contracts.common import E10State, Lifecycle
from resilimes.contracts.input import (
    LotCutEntry,
    OpenQTimeCut,
    ScheduleInput,
    SetupEdgeCut,
    ToolCutEntry,
    UnavailableWindowCut,
)
from resilimes.contracts.timebase import sec_to_ms
from resilimes.dataplat.cut.builder import CutConfig, build_schedule_input
from resilimes.smt.fab import Fab, inherited_windows, load_fab, release_at

DEFAULT_LOT_WAFERS = 25


def _sec_to_ms(sec: float) -> int:
    return sec_to_ms(sec)


def build_smt2020_schedule_input(
    fab: Fab | None = None,
    *,
    as_of_ms: int = 0,
    horizon_ms: int = 86_400_000,
    snapshot_id: str = "20180101000000_000",
) -> ScheduleInput:
    """Convert raw SMT2020 ``Fab`` data into a reconciled, hashed ``ScheduleInput``."""
    src = load_fab() if fab is None else fab
    horizon_end_ms = as_of_ms + horizon_ms

    # 1. Expand family-level PM calendars within [as_of_ms, horizon_end_ms) in int64 ms.
    pm_by_family: dict[int, list[UnavailableWindowCut]] = {}
    for pm_idx, (fam_i, first_s, interval_s, dur_s, cal_name) in enumerate(src.pm):
        dur_ms = _sec_to_ms(dur_s)
        interval_ms = _sec_to_ms(interval_s)
        if dur_ms <= 0:
            continue
        start_ms = _sec_to_ms(first_s)
        occ = 0
        while start_ms < horizon_end_ms:
            end_ms = start_ms + dur_ms
            if end_ms > as_of_ms:
                pm_by_family.setdefault(fam_i, []).append(
                    UnavailableWindowCut(
                        instance_id=f"PM-{pm_idx}-{cal_name}-{occ}",
                        starts_at_ms=max(as_of_ms, start_ms),
                        ends_at_ms=min(horizon_end_ms, end_ms),
                        kind="pm",
                        semantics_flag="no_overlap_window",
                    )
                )
            if interval_ms <= 0:
                break
            start_ms += interval_ms
            occ += 1

    # 2. Build tools and family -> sorted candidate tool IDs (L1 candidate list, REQ-F-27).
    tools_by_family: dict[int, list[str]] = {}
    tool_cuts: list[ToolCutEntry] = []
    for tool_i, tname in enumerate(src.tool_name):
        fam_i = src.tool_family[tool_i]
        fam = src.families[fam_i]
        tools_by_family.setdefault(fam_i, []).append(tname)
        wins = tuple(
            sorted(pm_by_family.get(fam_i, ()), key=lambda w: (w.starts_at_ms, w.instance_id))
        )
        tool_cuts.append(
            ToolCutEntry(
                tool_id=tname,
                family_id=fam.name,
                area_id=fam.group,
                e10_state=E10State.SBY,
                unavailable_windows=wins,
            )
        )
    cand_by_family: dict[int, tuple[str, ...]] = {
        fam_i: tuple(sorted(names)) for fam_i, names in tools_by_family.items()
    }

    # 3. Collect inherited open CQT windows at t=0.
    open_qt_by_lot: dict[int, list[OpenQTimeCut]] = {}
    for lot_i, origin, target, limit_s in inherited_windows(src):
        route = src.routes[src.lot_route[lot_i]]
        origin_step_id = f"{route.route_id}:S{origin}"
        target_step_id = f"{route.route_id}:S{target}"
        open_qt_by_lot.setdefault(lot_i, []).append(
            OpenQTimeCut(
                instance_id=f"CQT-INH-{src.lot_id[lot_i]}-{origin}-{target}",
                origin_step_id=origin_step_id,
                target_step_id=target_step_id,
                opened_at_ms=as_of_ms,
                limit_ms=max(1, _sec_to_ms(limit_s)),
                inherited=True,
                anchor_mode="END_TO_START",
            )
        )

    # 4. Build lots with L1-resolved candidate tool lists and int64 ms timings.
    lot_cuts: list[LotCutEntry] = []
    for lot_i, lid in enumerate(src.lot_id):
        route = src.routes[src.lot_route[lot_i]]
        step_idx = src.lot_step[lot_i]
        if step_idx >= len(route.family):
            continue
        fam_i = route.family[step_idx]
        fam = src.families[fam_i]
        recipe_idx = route.recipe[step_idx]
        recipe_name = (
            src.recipe_name[recipe_idx] if recipe_idx < len(src.recipe_name) else f"R{recipe_idx}"
        )
        rel_ms = max(as_of_ms, _sec_to_ms(release_at(src, lot_i)))
        due_s = src.lot_due[lot_i]
        due_ms = _sec_to_ms(due_s) if due_s > 0 else None
        proc_ms = max(1, _sec_to_ms(route.cycle[step_idx]))
        bmin = (
            max(1, route.batch_min[step_idx] // DEFAULT_LOT_WAFERS)
            if route.batch_min[step_idx] > 0
            else 1
        )
        bmax = (
            max(1, route.batch_max[step_idx] // DEFAULT_LOT_WAFERS)
            if route.batch_max[step_idx] > 0
            else 1
        )
        lot_cuts.append(
            LotCutEntry(
                lot_id=lid,
                product_id=src.lot_product[lot_i],
                route_id=route.route_id,
                family_id=fam.name,
                step_id=f"{route.route_id}:S{step_idx}",
                sequence=step_idx,
                logical_recipe_id=recipe_name,
                wafer_count=DEFAULT_LOT_WAFERS,
                lifecycle=Lifecycle.WAITING,
                earliest_ready_at_ms=rel_ms,
                due_at_ms=due_ms,
                value=float(src.lot_value[lot_i]),
                order_class=src.lot_class[lot_i],
                priority_tier=int(src.lot_priority[lot_i]),
                candidate_tool_ids=cand_by_family[fam_i],
                process_time_ms=proc_ms,
                batch_min_lots=bmin,
                batch_max_lots=max(bmin, bmax),
                open_qtime_windows=tuple(open_qt_by_lot.get(lot_i, ())),
            )
        )

    # 5. Extract family setup edges in int64 ms.
    setup_edges = [
        SetupEdgeCut(
            family_id=src.families[fam_i].name,
            from_recipe_id=src.recipe_name[from_r],
            to_recipe_id=src.recipe_name[to_r],
            setup_ms=max(0, _sec_to_ms(dur_s)),
        )
        for (fam_i, from_r, to_r), dur_s in src.setup.items()
    ]

    return build_schedule_input(
        snapshot_id=snapshot_id,
        source_kind="smt2020_synthetic",
        as_of_ms=as_of_ms,
        tools=tool_cuts,
        lots=lot_cuts,
        setup_edges=setup_edges,
        config=CutConfig(horizon_ms=horizon_ms),
        expected_lot_count=len(lot_cuts),
        expected_total_wafers=len(lot_cuts) * DEFAULT_LOT_WAFERS,
        source_timestamps_ms=(as_of_ms,),
    )

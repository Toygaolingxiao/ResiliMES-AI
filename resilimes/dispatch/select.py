"""Lot selection extracted from ``_Sim.choose`` (#137 F2 / #145).

``select_lots(sim, tool, moment)`` is the simulation decision core. It takes the
live ``_Sim`` (or a test double with the same surface, including ``params``)
and returns the same ``(lots, wake_at, reason)`` triple ``choose`` used to
return. No I/O.

All tunable thresholds come from ``sim.params`` (``resilimes.dispatch.params``,
Issue #170 S1); this module reads no module constant and no environment.
"""

from __future__ import annotations

import heapq
import time
from typing import Any

from resilimes.smt.dispatch_log import REASON_PM_AVOIDANCE, REASON_QTIME_GATE


def select_lots(sim: Any, tool: int, moment: float) -> tuple[list[int], float | None, str]:
    t0 = time.perf_counter()
    fam = sim.fab.tool_family[tool]
    pool = [lot for lot in sim.live(fam) if sim.eligible(lot, tool, moment)]
    if sim.fz is not None and sim.fz.enabled:
        pool = [lot for lot in pool if sim.fz.free_for(lot, tool)]
    if not pool:
        sim._sample(t0, False)
        return [], None, ""
    ready_pool = [lot for lot in pool if sim.ready[lot] <= moment + 1e-6]
    if not ready_pool:
        wake = min(sim.ready[lot] for lot in pool)
        sim._sample(t0, False)
        return [], wake, ""
    pool = ready_pool
    whole = pool
    over_cap = sim.policy == "resilimes" and sim.depth[fam] > sim.threshold[fam]
    limit = sim.params.over_cap_limit if over_cap else sim.params.candidate_cap
    if sim.policy == "smt_rule":
        # The dataset cascade ranks the whole queue. The candidate cap is ResiliMES.
        limit = len(pool)
    if len(pool) > limit:
        if sim.policy == "fifo":
            pool = pool[:limit]
        else:

            def _cheap(lot: int) -> tuple[float, ...]:
                return sim.cheap(lot, moment)

            ranked = heapq.nsmallest(limit, pool, key=_cheap)
            if over_cap:
                kept = set(ranked)
                for lot in pool:
                    if (
                        lot not in kept
                        and sim._slack(lot, moment) <= sim.params.slack_candidate_sec
                    ):
                        ranked.append(lot)
            pool = ranked
        if sim.fix1:
            # Q-time r2 shortlist (ResiliMES): every lot inside an open
            # dataset CQT window is a candidate, highest live risk first.
            kept = set(pool)
            windowed = [lot for lot in whole if lot not in kept and sim.in_window(lot)]
            windowed.sort(key=lambda lot: -sim.risk(lot, moment)[0])
            sim.shortlist_added += len(windowed)
            pool = pool + windowed
    # Furnace batching sees the whole same-recipe family queue, not only
    # the shortlist: a lot cut by the candidate cap can still fill a batch.
    # Singles still come from the shortlist. Shared by every policy.
    candidates = pool
    sim.last_recipe_ready = {}
    if sim.batch_family[fam]:
        for lot in whole:
            route = sim.fab.routes[sim.fab.lot_route[lot]]
            index = sim.step[lot]
            if route.batch_max[index] > 0:
                recipe = route.recipe[index]
                sim.last_recipe_ready[recipe] = sim.last_recipe_ready.get(recipe, 0) + 1
        if len(whole) > len(pool):
            kept = set(pool)
            extra = [
                lot
                for lot in whole
                if lot not in kept
                and sim.fab.routes[sim.fab.lot_route[lot]].batch_max[sim.step[lot]] > 0
            ]
            candidates = pool + extra
    if sim.force_start_at:
        # Research-arm gap fill: a forced lot is a candidate even when
        # the candidate cap cut it from the shortlist.
        kept = set(candidates)
        for lot in whole:
            if lot not in kept and sim._gap_forced(lot, moment):
                candidates.append(lot)
    pm_start = sim.next_pm_start(tool, moment)
    feasible: list[int] = []
    skipped = False
    gated = False
    gate_wake: float | None = None
    procs: dict[int, float] = {}
    for lot in candidates:
        proc = sim.piece_seconds(lot, tool)
        if sim.hq is not None:
            procs[lot] = proc
        if pm_start is not None and moment + proc > pm_start:
            skipped = True
            if sim.gap_recorder is not None:
                sim.gap_recorder.record(
                    REASON_PM_AVOIDANCE,
                    lot=lot,
                    lots=(lot,),
                    step=sim.step[lot],
                    tool=tool,
                    family=fam,
                    t=moment,
                    wake=pm_start,
                    evidence={
                        "proc_s": proc,
                        "pm_start_s": pm_start,
                        "overshoot_s": moment + proc - pm_start,
                    },
                )
            continue
        if sim.hq is not None:
            sim.hq.urgent_wake = None
        if (
            sim.hq is not None
            and not sim._gap_forced(lot, moment)
            and not sim.hq.admit(lot, moment, proc)
        ):
            if sim.gap_recorder is not None:
                route = sim.fab.routes[sim.fab.lot_route[lot]]
                index = sim.step[lot]
                sim.gap_recorder.record(
                    REASON_QTIME_GATE,
                    lot=lot,
                    lots=(lot,),
                    step=index,
                    tool=tool,
                    family=fam,
                    t=moment,
                    evidence={
                        "blocked_family": sim.hq.blocked_fam,
                        "target_step": route.cqt_target[index],
                        "cqt_limit_s": route.cqt_limit[index],
                        "proc_s": proc,
                        "deadline_s": sim.deadline[lot],
                    },
                )
            # Woken when the blocking family finishes a step or a tool comes
            # up (``_hq_wake``); the late fallback covers time-only changes.
            gated = True
            sim.hq.wait_on(tool)
            if sim.hq.fallback_at.get(tool, -1.0) <= moment:
                # One pending fallback wake per tool, or wakes multiply.
                when = moment + sim.params.hq_fallback_sec
                sim.hq.fallback_at[tool] = when
                if gate_wake is None or when < gate_wake:
                    gate_wake = when
            urgent_at = sim.hq.urgent_wake
            if urgent_at is not None:
                # An in-window lot refused while its open window has slack:
                # look again when that window turns urgent.
                urgent_at = max(moment + 1.0, urgent_at)
                if gate_wake is None or urgent_at < gate_wake:
                    gate_wake = urgent_at
            continue
        if sim.policy == "resilimes" and not (sim.hq is not None and sim.hq.expedited(lot, moment)):
            opened = sim.downstream_ready(lot, moment, proc)
            if opened is not None and opened > moment + proc + sim._open_limit(lot):
                gated = True
                when = max(moment + 60.0, opened - proc - sim._open_limit(lot))
                if gate_wake is None or when < gate_wake:
                    gate_wake = when
                continue
        feasible.append(lot)
    if gated:
        sim.gated += 1
    if skipped:
        # One refused start per decision. The same lot can be seen again later.
        sim.pm_avoided += 1
    if not feasible:
        sim._sample(t0, True)
        return [], gate_wake if gate_wake is not None else pm_start, ""
    singles: list[int] = []
    batches: list[int] = []
    for lot in feasible:
        route = sim.fab.routes[sim.fab.lot_route[lot]]
        if route.batch_max[sim.step[lot]] > 0:
            batches.append(lot)
        else:
            singles.append(lot)
    chosen: list[int] = []
    reason = ""
    batch_wake: float | None = None
    if batches:
        chosen, reason, batch_wake = sim.pick_batch(batches, tool, moment)
        if (
            sim.hq is not None
            and len(chosen) > 1
            and not any(sim._gap_forced(lot, moment) for lot in chosen)
        ):
            # One run starts every member at once: admit them together.
            admitted = sim.hq.admit_batch(chosen, moment, procs)
            if sim.gap_recorder is not None and len(admitted) < len(chosen):
                kept = set(admitted)
                for lot in chosen:
                    if lot not in kept:
                        sim.gap_recorder.record(
                            REASON_QTIME_GATE,
                            lot=lot,
                            lots=(lot,),
                            step=sim.step[lot],
                            tool=tool,
                            family=fam,
                            t=moment,
                            evidence={
                                "detail": "batch_joint",
                                "blocked_family": sim.hq.blocked_fam,
                                "proc_s": procs.get(lot),
                            },
                        )
            chosen = admitted
    if singles:
        single = min(singles, key=lambda lot: sim.rank(lot, tool, moment))
        if not chosen or sim.rank(single, tool, moment) < sim.rank(chosen[0], tool, moment):
            chosen = [single]
            reason = ""
    wake_at = batch_wake if not chosen else None
    sim.pending_override = None
    if chosen and sim.policy == "resilimes":
        urgent = sim.qtime_urgent(chosen[0], moment)
        if urgent is not None:
            plain = min(feasible, key=lambda lot: sim.plain_rank(lot, tool, moment))
            if plain not in chosen:
                sim.pending_override = (chosen[0], plain, urgent[0], urgent[1])
    sim._sample(t0, True)
    return chosen, wake_at, reason

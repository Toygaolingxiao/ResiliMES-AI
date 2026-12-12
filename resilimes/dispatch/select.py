"""Lot selection extracted from ``_Sim.choose`` (#137 F2 / #145).

``select_lots(sim, tool, moment)`` is the simulation decision core. It takes the
live ``_Sim`` (or a test double with the same surface, including ``params``)
and returns the same ``(lots, wake_at, reason)`` triple ``choose`` used to
return. No I/O.

All tunable thresholds come from ``sim.params`` (``resilimes.dispatch.params``,
Issue #170 S1); this module reads no module constant and no environment.

The pipeline is a named gate sequence (Issue #170 S2, §3.2); the gate order
below is the code order and must not be rearranged without renaming:

* G0 freeze filter — the frozen zone removes lots it holds.
* G1 ready — lots whose ready time is still ahead wait.
* G2 candidate cap — the shortlist cut, net of the slack rescue and the
  fix-1 Q-time shortlist that hand candidates back.
* G3 PM avoidance — a start that would overrun the next PM window.
* G4 hard Q-time gate — ``hq.admit`` refusals, including the joint batch
  admission inside G6.
* G5 downstream — the downstream step is not open in time.
* G6 batch/single arbitration — feasible lots the choice passed over.
* G7 Q-time urgent override — urgency displaces the plain-rank winner.

When ``sim.decision_recorder`` is attached, each call also leaves one
``DecisionRecord`` with the gate counts, the winner's own rank and
priority parts, the gap-reason counts emitted during the call, the
override, and the deviation link (the schedule head at decision time;
``_Sim.deviation`` attaches its reason to the record when the start is
classified). Recording is pure observation: the counts derive from list
lengths and loop-local counters the decision already computes, and the
parts are rebuilt from sim reads after the choice is final (the only
writes are ``risk``'s deterministic memoisation). A failing recorder
never breaks the run: the emit is isolated and the loss is counted in
``DecisionRecorder.dropped``. Scope: one record per ``select_lots``
call — with the freezer enabled, ``Freezer.choose`` starts lots on its
own paths without a record and may supersede a recorded decision.
"""

from __future__ import annotations

import contextlib
import heapq
import time
from typing import Any

from resilimes.priority import priority as build_priority
from resilimes.smt.dispatch_log import (
    GATE_ARBITRATION,
    GATE_CANDIDATE_CAP,
    GATE_DOWNSTREAM,
    GATE_FREEZE,
    GATE_ORDER,
    GATE_PM_AVOIDANCE,
    GATE_QTIME,
    GATE_QTIME_OVERRIDE,
    GATE_READY,
    REASON_PM_AVOIDANCE,
    REASON_QTIME_GATE,
)


def _winner_parts(sim: Any, lot: int, tool: int, moment: float) -> dict[str, Any]:
    """Explanatory parts for the lot a decision chose (S2).

    Starts from ``Priority.parts`` (the ``resilimes.priority`` tiered view
    of the lot) and adds the live-only values that view does not model:
    the plan band/rank when a plan drives the key, and the fix-2 risk
    pair. The parts are NOT a decomposition of the winning rank (the
    expedite prefix and the urgency-band head of the live key have no
    named part); the record carries the rank itself alongside. Values are
    reads of sim state at the decision moment; the only writes are
    ``risk``'s deterministic memoisation of the same values.
    """
    route = sim.fab.routes[sim.fab.lot_route[lot]]
    index = sim.step[lot]
    setup = sim.piece_seconds(lot, tool) - route.cycle[index]
    prio = build_priority(
        order_class=sim.lot_kind(lot),
        slack_sec=sim._slack(lot, moment),
        setup_sec=setup,
        ped=sim.ped(lot, moment),
        ready_sec=sim.ready[lot],
        lot=lot,
    )
    parts: dict[str, Any] = dict(prio.parts)
    if sim.plan is not None:
        parts["plan_band_index"] = sim.plan_band[lot]
        parts["plan_rank"] = sim.plan_rank[lot]
    if sim.fix2:
        risk, least = sim.risk(lot, moment)
        parts["risk"] = risk
        parts["least_slack_sec"] = least
    return parts


def _sched_head(sim: Any, tool: int) -> int | None:
    """The schedule head lot for a tool, read-only (S2).

    The same validity filter ``_Sim.sched_head`` applies (generation,
    step and unfinished), without its stale-row pops: this peek must not
    mutate the schedule. None when no plan is in play; -1 when a
    schedule exists but no head row is currently valid.
    """
    if getattr(sim, "plan", None) is None:
        return None
    rows_all = getattr(sim, "sched", None)
    if not rows_all or tool >= len(rows_all):
        return -1
    for lot, index, gen in rows_all[tool]:
        if sim.start_gen[lot] == gen and sim.step[lot] == index and sim.finished_at[lot] < 0:
            return lot
    return -1


def select_lots(sim: Any, tool: int, moment: float) -> tuple[list[int], float | None, str]:
    chosen, wake_at, reason, _detail, _detail_error = _select_lots_detailed(
        sim, tool, moment, collect_detail=False
    )
    return chosen, wake_at, reason


def _select_lots_detailed(
    sim: Any, tool: int, moment: float, *, collect_detail: bool
) -> tuple[list[int], float | None, str, dict[str, Any] | None, str | None]:
    """``select_lots`` plus the DecisionRecord detail dict (S3 seam).

    The detail is built only when a recorder is attached or the caller
    asks for it (shadow comparison). Building or emitting it is pure
    observation: a failure drops the record/detail, counts a recorder
    drop when a recorder is attached, and never changes the decision.

    ``sim.opt_chooser``, when set, replaces this decision. The attribute is
    absent on every default run, and the branch below is then not taken.
    """
    chooser = getattr(sim, "opt_chooser", None)
    if chooser is not None:
        try:
            picked, wake, reason = chooser(sim, tool, moment)
        except Exception:
            errors = getattr(sim, "opt_errors", None)
            if isinstance(errors, list):
                errors.append("engine_error")
        else:
            return list(picked), wake, reason, None, None
    t0 = time.perf_counter()
    fam = sim.fab.tool_family[tool]
    # S2 decision recording (pure observation; see module docstring). The
    # gate counters below are list lengths and loop-local tallies the
    # decision already computes; nothing here feeds back into a choice.
    recorder = getattr(sim, "decision_recorder", None)
    gap = getattr(sim, "gap_recorder", None) if recorder is not None or collect_detail else None
    gap_before = dict(gap.totals) if gap is not None else None
    gates: dict[str, int] = dict.fromkeys(GATE_ORDER, 0)
    funnel = {"pool": 0, "candidates": 0, "feasible": 0}
    joint_trimmed = 0
    batch_waited = 0
    cut = rescued = shortlisted = extras = fills = 0
    pm_start: float | None = None
    override: tuple[int, int, float, float] | None = None

    def _finish(
        chosen: list[int], wake: float | None, reason: str
    ) -> tuple[list[int], float | None, str, dict[str, Any] | None, str | None]:
        if recorder is None and not collect_detail:
            return chosen, wake, reason, None, None
        # Observation must never break the observed run: any failure in
        # building or appending the record drops the record and counts
        # the loss on the recorder instead of propagating.
        try:
            reasons: dict[str, int] = {}
            if gap is not None and gap_before is not None:
                for name, total in gap.totals.items():
                    emitted = total - gap_before.get(name, 0)
                    if emitted > 0:
                        reasons[name] = emitted
            rank: tuple[float, ...] | None = None
            parts: dict[str, Any] = {}
            step: int | None = None
            sched_head: int | None = None
            sched_follow: bool | None = None
            if chosen:
                rank = sim.rank(chosen[0], tool, moment)
                parts = _winner_parts(sim, chosen[0], tool, moment)
                step = sim.step[chosen[0]]
                sched_head = _sched_head(sim, tool)
                if sched_head is not None:
                    sched_follow = sched_head in chosen
            inactive: list[str] = []
            fz = getattr(sim, "fz", None)
            if fz is None or not getattr(fz, "enabled", False):
                inactive.append(GATE_FREEZE)
            if pm_start is None:
                inactive.append(GATE_PM_AVOIDANCE)
            if getattr(sim, "hq", None) is None:
                inactive.append(GATE_QTIME)
            if sim.policy != "resilimes":
                inactive.append(GATE_DOWNSTREAM)
                inactive.append(GATE_QTIME_OVERRIDE)
            detail: dict[str, Any] = dict(
                tool=tool,
                family=fam,
                t=moment,
                policy=sim.policy,
                chosen=tuple(chosen),
                wake=wake,
                reason=reason,
                rank=rank,
                parts=parts,
                step=step,
                gates=gates,
                gate_detail={
                    GATE_CANDIDATE_CAP: {
                        "cut": cut,
                        "slack_rescue": rescued,
                        "qtime_shortlist": shortlisted,
                        "batch_extras": extras,
                        "force_fill": fills,
                    },
                    GATE_QTIME: {"joint_trimmed": joint_trimmed},
                    GATE_ARBITRATION: {"batch_waited": batch_waited},
                },
                gates_inactive=tuple(inactive),
                reasons=reasons,
                override=override,
                sched_head=sched_head,
                sched_follow=sched_follow,
                pool_size=funnel["pool"],
                candidates_size=funnel["candidates"],
                feasible_size=funnel["feasible"],
            )
        except Exception as exc:
            if recorder is not None:
                with contextlib.suppress(Exception):
                    recorder.dropped += 1
            return chosen, wake, reason, None, type(exc).__name__
        if recorder is not None:
            try:
                recorder.record(**detail)
            except Exception:
                with contextlib.suppress(Exception):
                    recorder.dropped += 1
        return chosen, wake, reason, detail, None

    pool = [lot for lot in sim.live(fam) if sim.eligible(lot, tool, moment)]
    funnel["pool"] = len(pool)
    if sim.fz is not None and sim.fz.enabled:
        pool = [lot for lot in pool if sim.fz.free_for(lot, tool)]
        gates[GATE_FREEZE] = funnel["pool"] - len(pool)
    if not pool:
        sim._sample(t0, False)
        return _finish([], None, "")
    ready_pool = [lot for lot in pool if sim.ready[lot] <= moment + 1e-6]
    gates[GATE_READY] = len(pool) - len(ready_pool)
    if not ready_pool:
        wake = min(sim.ready[lot] for lot in pool)
        sim._sample(t0, False)
        return _finish([], wake, "")
    pool = ready_pool
    whole = pool
    over_cap = sim.policy == "resilimes" and sim.depth[fam] > sim.threshold[fam]
    limit = sim.params.over_cap_limit if over_cap else sim.params.candidate_cap
    if sim.policy == "smt_rule":
        # The dataset cascade ranks the whole queue. The candidate cap is ResiliMES.
        limit = len(pool)
    if len(pool) > limit:
        if sim.policy == "fifo":
            cut = len(pool) - limit
            pool = pool[:limit]
        else:

            def _cheap(lot: int) -> tuple[float, ...]:
                return sim.cheap(lot, moment)

            ranked = heapq.nsmallest(limit, pool, key=_cheap)
            cut = len(pool) - len(ranked)
            shortlist_len = len(ranked)
            if over_cap:
                kept = set(ranked)
                for lot in pool:
                    if (
                        lot not in kept
                        and sim._slack(lot, moment) <= sim.params.slack_candidate_sec
                    ):
                        ranked.append(lot)
                rescued = len(ranked) - shortlist_len
            pool = ranked
        if sim.fix1:
            # Q-time r2 shortlist (ResiliMES): every lot inside an open
            # dataset CQT window is a candidate, highest live risk first.
            kept = set(pool)
            windowed = [lot for lot in whole if lot not in kept and sim.in_window(lot)]
            windowed.sort(key=lambda lot: -sim.risk(lot, moment)[0])
            sim.shortlist_added += len(windowed)
            shortlisted = len(windowed)
            pool = pool + windowed
        gates[GATE_CANDIDATE_CAP] = len(whole) - len(pool)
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
            extras = len(extra)
            candidates = pool + extra
    if sim.force_start_at:
        # Research-arm gap fill: a forced lot is a candidate even when
        # the candidate cap cut it from the shortlist.
        kept = set(candidates)
        for lot in whole:
            if lot not in kept and sim._gap_forced(lot, moment):
                candidates.append(lot)
                fills += 1
    pm_start = sim.next_pm_start(tool, moment)
    funnel["candidates"] = len(candidates)
    feasible: list[int] = []
    skipped = False
    gated = False
    gate_wake: float | None = None
    procs: dict[int, float] = {}
    pm_stopped = qtime_stopped = downstream_stopped = 0
    for lot in candidates:
        proc = sim.piece_seconds(lot, tool)
        if sim.hq is not None:
            procs[lot] = proc
        if pm_start is not None and moment + proc > pm_start:
            skipped = True
            pm_stopped += 1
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
            qtime_stopped += 1
            continue
        if sim.policy == "resilimes" and not (sim.hq is not None and sim.hq.expedited(lot, moment)):
            opened = sim.downstream_ready(lot, moment, proc)
            if opened is not None and opened > moment + proc + sim._open_limit(lot):
                gated = True
                downstream_stopped += 1
                when = max(moment + 60.0, opened - proc - sim._open_limit(lot))
                if gate_wake is None or when < gate_wake:
                    gate_wake = when
                continue
        feasible.append(lot)
    gates[GATE_PM_AVOIDANCE] = pm_stopped
    gates[GATE_QTIME] = qtime_stopped
    gates[GATE_DOWNSTREAM] = downstream_stopped
    funnel["feasible"] = len(feasible)
    # Opt-in only: a chooser that re-ranks copies this list. Default runs
    # leave the attribute unset, so this is a single empty check.
    probe = getattr(sim, "_opt_probe", None)
    if probe is not None:
        probe.extend(feasible)
    if gated:
        sim.gated += 1
    if skipped:
        # One refused start per decision. The same lot can be seen again later.
        sim.pm_avoided += 1
    if not feasible:
        sim._sample(t0, True)
        return _finish([], gate_wake if gate_wake is not None else pm_start, "")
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
            joint_trimmed = len(chosen) - len(admitted)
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
    gates[GATE_QTIME] += joint_trimmed
    if not chosen and batch_wake is not None:
        # The batch is still filling: the decision was to wait, not an
        # arbitration the feasible lots lost, so G6 stays 0 and the
        # feasible lots are accounted as batch_waited in the G6 detail
        # (the wait itself is carried by the wake and the batch_wait
        # gap reason).
        gates[GATE_ARBITRATION] = 0
        batch_waited = len(feasible)
    else:
        gates[GATE_ARBITRATION] = len(feasible) - len(chosen) - joint_trimmed
    wake_at = batch_wake if not chosen else None
    sim.pending_override = None
    if chosen and sim.policy == "resilimes":
        urgent = sim.qtime_urgent(chosen[0], moment)
        if urgent is not None:
            plain = min(feasible, key=lambda lot: sim.plain_rank(lot, tool, moment))
            if plain not in chosen:
                sim.pending_override = (chosen[0], plain, urgent[0], urgent[1])
    override = sim.pending_override
    gates[GATE_QTIME_OVERRIDE] = 1 if override is not None else 0
    sim._sample(t0, True)
    return _finish(chosen, wake_at, reason)

"""Dispatch-time gap reason log (Plan 4 v1.5) + decision records (Issue #170 S2).

The gap classifier in ``resilimes.explain.gaps`` (v1) infers *after* a run
why a tool stood idle. Inference can be wrong, and the explainer has to say
so. This module is the other half: a recorder the simulator feeds *at the
decision moment*, when a start is refused by the hard Q-time gate, held to
fill a batch, or refused because it would overrun the next PM. Those are
the deliberate gaps whose reason is known exactly when they happen.

The ``DecisionRecorder`` (S2) is the per-decision sibling: one
``DecisionRecord`` per ``select_lots`` call, carrying the chosen lot's
own rank and priority parts, the named-gate (G0..G7) stop counts, the
gap-reason counts emitted during that decision, the Q-time urgent
override, and the deviation link (the schedule head at decision time;
the deviation reason itself is attached afterwards by
``_Sim.deviation``, which owns that classification). From the log alone
a reader gets the winner's own key and parts and how many candidates
each gate stopped — not the losing lots' keys, which are not recorded
(per-lot refusal attribution stays with the gap records). Records are
one per ``select_lots`` decision: with the freezer enabled, the
freezer's own start paths leave no record and may supersede one (see
``DecisionRecord``). Volume is the consumer's problem by design: a 6 h
resilimes run leaves ~62k records (~29 MB as JSON); the recorder does
no sampling or aggregation.

Hard constraints (tested in ``tests/test_gap_reason_codes.py`` and
``tests/test_decision_record.py``):

* Pure observation. The recorders only append to their own lists; they
  never return a value a decision can use, and a run with a recorder on
  must be bit-identical to one with it off. A recorder that raises does
  not break the run either: the failed record is dropped and counted
  (``DecisionRecorder.dropped``).
* Off by default. ``make_sim`` creates no recorder unless one is passed in
  or ``RESILIMES_GAP_LOG=1`` is set. Passing a ``DecisionRecorder``
  auto-creates the ``GapRecorder`` (its reason counts feed the decision
  records; it is pure observation itself).
* Repeated evaluations of the same decision coalesce into one record with
  a ``count`` (the gate re-tests a held lot at every wake; that is one
  episode, not hundreds of gaps). Decision records do not coalesce: one
  record per decision call.

Only the reasons the simulator can know at decision time are recorded
here: ``qtime_gate``, ``batch_wait``, ``pm_avoidance``. Plan-band waits,
capacity reserve, setup saving and downstream blocking have no single
decision point in the dispatcher and stay post-hoc inference (v1).
"""

from __future__ import annotations

from typing import Any

# The record types are part of the run record (``resilimes.explain.record``);
# re-exported here for old imports.
from resilimes.explain.record import (
    DISPATCH_REASONS,
    GATE_ARBITRATION,
    GATE_CANDIDATE_CAP,
    GATE_DOWNSTREAM,
    GATE_FREEZE,
    GATE_ORDER,
    GATE_PM_AVOIDANCE,
    GATE_QTIME,
    GATE_QTIME_OVERRIDE,
    GATE_READY,
    REASON_BATCH_WAIT,
    REASON_PM_AVOIDANCE,
    REASON_QTIME_GATE,
    DecisionRecord,
    DecisionRunHeader,
    DispatchRecord,
)

__all__ = [
    "DISPATCH_REASONS",
    "GATE_ARBITRATION",
    "GATE_CANDIDATE_CAP",
    "GATE_DOWNSTREAM",
    "GATE_FREEZE",
    "GATE_ORDER",
    "GATE_PM_AVOIDANCE",
    "GATE_QTIME",
    "GATE_QTIME_OVERRIDE",
    "GATE_READY",
    "REASON_BATCH_WAIT",
    "REASON_PM_AVOIDANCE",
    "REASON_QTIME_GATE",
    "DecisionRecord",
    "DecisionRecorder",
    "DecisionRunHeader",
    "DispatchRecord",
    "GapRecorder",
]


class GapRecorder:
    """Run-level sink for dispatch-time gap records. Append-only, no feedback."""

    def __init__(self) -> None:
        self.records: list[DispatchRecord] = []
        self._index: dict[tuple[Any, ...], DispatchRecord] = {}
        # Running totals per reason, coalesced repeats included: the same
        # numbers as summing ``count`` over ``by_reason`` (the decision
        # recorder diffs these around one decision, S2).
        self.totals: dict[str, int] = {}

    def record(
        self,
        reason: str,
        *,
        lot: int | None,
        lots: tuple[int, ...],
        step: int,
        tool: int,
        family: int,
        t: float,
        wake: float | None = None,
        evidence: dict[str, Any] | None = None,
    ) -> None:
        self.totals[reason] = self.totals.get(reason, 0) + 1
        if reason == REASON_BATCH_WAIT:
            key: tuple[Any, ...] = (reason, tool, step, tuple(sorted(lots)))
        else:
            key = (reason, lot, step, tool)
        existing = self._index.get(key)
        if existing is not None:
            existing.count += 1
            if wake is not None:
                existing.wake = wake
            return
        rec = DispatchRecord(
            reason=reason,
            lot=lot,
            lots=tuple(lots),
            step=step,
            tool=tool,
            family=family,
            t=t,
            wake=wake,
            evidence=dict(evidence or {}),
        )
        self._index[key] = rec
        self.records.append(rec)

    def by_reason(self, reason: str) -> list[DispatchRecord]:
        return [rec for rec in self.records if rec.reason == reason]

    def to_json(self) -> list[dict[str, Any]]:
        return [rec.to_json() for rec in self.records]


class DecisionRecorder:
    """Run-level sink for per-decision records (Issue #170 S2).

    Append-only, no feedback, no coalescing: one ``DecisionRecord`` per
    ``select_lots`` call, in call order. Fed by ``select_lots`` only when
    attached to the sim (``sim.decision_recorder``); the dispatcher reads
    nothing back from it. ``dropped`` counts records whose construction
    or append raised (observation must never break the observed run;
    the emit sites in ``select_lots`` isolate failures and count them
    here instead of propagating).
    """

    def __init__(self) -> None:
        self.records: list[DecisionRecord] = []
        self.dropped: int = 0
        # Run binding (S3), set by make_sim once the effective pack and
        # seed are final; None for a recorder used standalone in tests.
        self.header: DecisionRunHeader | None = None
        self._bound = False
        # Latest record per (tool, lead lot), for the deviation attach:
        # _Sim.deviation classifies a start long after the decision that
        # chose it was recorded.
        self._by_lead: dict[tuple[int, int], DecisionRecord] = {}

    def assert_bindable(self) -> None:
        """Refuse binding when this recorder already carries evidence."""
        if self._bound or self.records or self.dropped:
            raise ValueError("decision recorder already bound to another run header")

    def bind_run(self, header: DecisionRunHeader) -> None:
        """Bind this recorder to one run header (S3), exactly once.

        Any second bind is refused — same header included — as is
        binding a recorder that already holds records or drops from
        standalone use, so two runs' decision logs can never silently
        merge under one header.
        """
        self.assert_bindable()
        self.header = header
        self._bound = True

    def header_json(self) -> dict[str, Any] | None:
        return None if self.header is None else self.header.to_json()

    def record(
        self,
        *,
        tool: int,
        family: int,
        t: float,
        policy: str,
        chosen: tuple[int, ...] = (),
        wake: float | None = None,
        reason: str = "",
        rank: tuple[float, ...] | None = None,
        parts: dict[str, Any] | None = None,
        step: int | None = None,
        gates: dict[str, int] | None = None,
        gate_detail: dict[str, dict[str, int]] | None = None,
        gates_inactive: tuple[str, ...] = (),
        reasons: dict[str, int] | None = None,
        override: tuple[int, int, float, float] | None = None,
        sched_head: int | None = None,
        sched_follow: bool | None = None,
        pool_size: int = 0,
        candidates_size: int = 0,
        feasible_size: int = 0,
    ) -> None:
        rec = DecisionRecord(
            tool=tool,
            family=family,
            t=t,
            policy=policy,
            chosen=tuple(chosen),
            wake=wake,
            reason=reason,
            rank=rank,
            parts=dict(parts or {}),
            step=step,
            gates=dict(gates or {}),
            gate_detail=dict(gate_detail or {}),
            gates_inactive=tuple(gates_inactive),
            reasons=dict(reasons or {}),
            override=override,
            sched_head=sched_head,
            sched_follow=sched_follow,
            pool_size=pool_size,
            candidates_size=candidates_size,
            feasible_size=feasible_size,
        )
        self.records.append(rec)
        if rec.chosen:
            self._by_lead[(rec.tool, rec.chosen[0])] = rec

    def attach_deviation(self, tool: int, started: list[int], cause: str) -> None:
        """Attach ``_Sim.deviation``'s classification to its decision record.

        The match is the latest record on this tool whose lead lot is the
        started lead and whose chosen set covers the started lots. A
        start with no matching record (a freezer direct start, a forced
        start) is left unattached — the deviation event itself remains
        the authoritative record of the classification.
        """
        if not started:
            return
        rec = self._by_lead.get((tool, started[0]))
        if rec is None or rec.deviation_reason is not None:
            return
        if set(started) <= set(rec.chosen):
            rec.deviation_reason = cause

    def chosen_records(self) -> list[DecisionRecord]:
        """The records that chose at least one lot.

        With the freezer off these are exactly the starts; with the
        freezer on, the freezer may supersede a decision (see
        ``DecisionRecord``), so read them as decisions, not starts.
        """
        return [rec for rec in self.records if rec.chosen]

    def to_json(self) -> list[dict[str, Any]]:
        return [rec.to_json() for rec in self.records]

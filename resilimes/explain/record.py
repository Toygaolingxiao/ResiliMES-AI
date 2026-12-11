"""The run record: lot visits and tool states of one recorded run.

This is the read face the explain layer uses. It holds plain data and the
queries on it; it does not import the twin. The twin side fills it in
(``resilimes.evidence.timeline.build_timeline``).

A *visit* is one queue entry of one lot at one step: ready -> start -> leave.
"""

from __future__ import annotations

import bisect
import math
from dataclasses import asdict, dataclass, field
from typing import Any

# The fab description the record refers to. On the twin side this is
# ``resilimes.smt.fab.Fab``; the record only reads ``families``, ``routes``,
# ``lot_route``, ``lot_due``, ``lot_id``, ``lot_product`` and ``lot_class``.
FabView = Any

DOWN, PM, BUSY, RESERVED, IDLE = "down", "pm", "busy", "reserved", "idle"


@dataclass
class Visit:
    lot: int
    step: int
    family: int
    ready: float
    start: float | None = None
    tool: int = -1
    leave: float | None = None
    outcome: str = "open"  # done, rework, qhold, reclean, superseded, open
    setup_sec: float = 0.0
    batch_lots: int = 0
    reason: str = ""
    redo: bool = False  # a step repeated after a Q-time re-clean


@dataclass
class Gap:
    """Time a lot spends between two visits (or before the first one)."""

    lot: int
    start: float
    end: float
    kind: str  # transport, rework_hold, qtime_hold, release_hold


@dataclass
class Displacement:
    """A lot passed over by an explicit decision (rule override or AI)."""

    lot: int
    tool: int
    at: float
    until: float
    source: str  # qtime_override or ai_decision


@dataclass
class Timeline:
    fab: FabView
    horizon: float
    downs: list[list[tuple[float, float]]]
    pm: list[list[tuple[float, float]]]
    visits: dict[int, list[Visit]] = field(default_factory=dict)
    gaps: dict[int, list[Gap]] = field(default_factory=dict)
    busy: list[list[tuple[float, float]]] = field(default_factory=list)
    reserved: list[list[tuple[float, float]]] = field(default_factory=list)
    displaced: dict[int, list[Displacement]] = field(default_factory=dict)
    ai_events: list[dict[str, Any]] = field(default_factory=list)
    completed: dict[int, float] = field(default_factory=dict)
    by_family: dict[int, list[Visit]] = field(default_factory=dict)
    setups: list[tuple[float, int, float]] = field(default_factory=list)  # (t, tool, sec)
    starts: list[tuple[float, int, int]] = field(default_factory=list)  # (t, tool, lots)
    _ready_index: dict[int, list[float]] = field(default_factory=dict)
    _segments: dict[int, tuple[list[float], list[str]]] = field(default_factory=dict)

    # ---- tool state ---------------------------------------------------------------------
    def _segs(self, tool: int) -> tuple[list[float], list[str]]:
        """Disjoint state pieces of one tool: ``edges[i]..edges[i+1]`` is ``states[i]``.

        Down > PM > busy > reserved > idle where they overlap. Covers [0, inf).
        """
        cached = self._segments.get(tool)
        if cached is not None:
            return cached
        layers = (
            (DOWN, _merge(self.downs[tool])),
            (PM, _merge(self.pm[tool])),
            (BUSY, _merge(self.busy[tool])),
            (RESERVED, _merge(self.reserved[tool])),
        )
        cuts = {0.0}
        for _state, spans in layers:
            for left, right in spans:
                cuts.add(max(0.0, left))
                cuts.add(max(0.0, right))
        edges = sorted(cuts)
        states: list[str] = []
        for index, left in enumerate(edges):
            right = edges[index + 1] if index + 1 < len(edges) else left + 1.0
            mid = (left + right) / 2.0
            found = IDLE
            for state, spans in layers:
                if _covers_sorted(spans, mid):
                    found = state
                    break
            states.append(found)
        self._segments[tool] = (edges, states)
        return edges, states

    def tool_state(self, tool: int, moment: float) -> str:
        edges, states = self._segs(tool)
        index = bisect.bisect_right(edges, moment) - 1
        return states[max(0, index)]

    def tool_edges(self, tool: int, start: float, end: float) -> list[float]:
        edges, _states = self._segs(tool)
        return edges[bisect.bisect_right(edges, start) : bisect.bisect_left(edges, end)]

    def state_seconds(self, tool: int, start: float, end: float) -> dict[str, float]:
        """Seconds in each state on [start, end). Down > PM > busy > reserved > idle."""
        out = {DOWN: 0.0, PM: 0.0, BUSY: 0.0, RESERVED: 0.0, IDLE: 0.0}
        if end <= start:
            return out
        edges, states = self._segs(tool)
        index = max(0, bisect.bisect_right(edges, start) - 1)
        cursor = start
        while cursor < end:
            right = edges[index + 1] if index + 1 < len(edges) else end
            right = min(right, end)
            out[states[index]] += right - cursor
            cursor = right
            index += 1
        return out

    def family_tools(self, family: int) -> range:
        fam = self.fab.families[family]
        return range(fam.tool0, fam.tool0 + fam.tools)

    # ---- queue ----------------------------------------------------------------------------
    def waiting_at(self, family: int, moment: float) -> int:
        """Lots in the family queue (ready, not started) at ``moment``."""
        rows = self.by_family.get(family, [])
        readies = self._ready_index.get(family, [])
        upto = bisect.bisect_right(readies, moment)
        count = 0
        for visit in rows[:upto]:
            began = visit.start if visit.start is not None else visit.leave
            if began is None or began > moment:
                count += 1
        return count

    def in_process_at(self, family: int, moment: float) -> int:
        rows = self.by_family.get(family, [])
        readies = self._ready_index.get(family, [])
        upto = bisect.bisect_right(readies, moment)
        count = 0
        for visit in rows[:upto]:
            if visit.start is None or visit.start > moment:
                continue
            end = visit.leave if visit.leave is not None else self.horizon
            if moment < end:
                count += 1
        return count


def _merge(spans: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """Sorted, disjoint union of the spans."""
    merged: list[tuple[float, float]] = []
    for left, right in sorted(spans):
        if right <= left:
            continue
        if merged and left <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], right))
        else:
            merged.append((left, right))
    return merged


def _covers_sorted(spans: list[tuple[float, float]], moment: float) -> bool:
    """``spans`` sorted and disjoint (see ``_merge``)."""
    index = bisect.bisect_right(spans, (moment, float("inf"))) - 1
    return index >= 0 and spans[index][0] <= moment < spans[index][1]


# ---- dispatch-time decision records ---------------------------------------------------
# Written by the simulator at the decision moment (``resilimes.smt.dispatch_log``).
REASON_QTIME_GATE = "qtime_gate"
REASON_BATCH_WAIT = "batch_wait"
REASON_PM_AVOIDANCE = "pm_avoidance"

DISPATCH_REASONS = (REASON_QTIME_GATE, REASON_BATCH_WAIT, REASON_PM_AVOIDANCE)


@dataclass
class DispatchRecord:
    """One deliberate-gap decision, recorded when it was made."""

    reason: str  # one of DISPATCH_REASONS
    lot: int | None  # head / refused lot (index into fab.lot_id)
    lots: tuple[int, ...]  # every lot held by this decision
    step: int  # the step the lot(s) were held at
    tool: int  # the tool whose start was refused / held (-1 if not tool-bound)
    family: int
    t: float  # decision time, seconds after the snapshot
    wake: float | None = None  # when the decision is next re-evaluated, if known
    evidence: dict[str, Any] = field(default_factory=dict)
    count: int = 1  # coalesced re-evaluations of this same decision

    def to_json(self) -> dict[str, Any]:
        out = asdict(self)
        out["lots"] = list(self.lots)
        return out


# ---- dispatch gate pipeline (Issue #170 S2) ---------------------------------------------
# The named gates of ``resilimes.dispatch.select.select_lots``, in code
# order. A gate's count in a DecisionRecord is the number of candidates it
# stopped during that one decision. The order is the pipeline order; the
# names are part of the record format. The gate ids are one dimension of a
# decision; the nine deviation causes of ``_Sim.deviation`` (qtime_urgent,
# batch_ready, setup, not_arrived, ineligible, tool_down, pm, hold,
# schedule_stale) are another, orthogonal one — the two vocabularies are
# never mixed into one enum.
GATE_FREEZE = "G0_freeze"  # frozen-zone filter (fz.free_for)
GATE_READY = "G1_ready"  # lots whose ready time is still ahead
GATE_CANDIDATE_CAP = "G2_candidate_cap"  # cap, net of slack rescue + Q-time shortlist
GATE_PM_AVOIDANCE = "G3_pm_avoidance"  # start would overrun the next PM window
GATE_QTIME = "G4_qtime_gate"  # hard Q-time admission refused (incl. joint batch admission)
GATE_DOWNSTREAM = "G5_downstream"  # downstream step not open in time
GATE_ARBITRATION = "G6_arbitration"  # feasible but not picked (batch/single choice)
GATE_QTIME_OVERRIDE = "G7_qtime_override"  # Q-time urgency displaced the plain winner

GATE_ORDER = (
    GATE_FREEZE,
    GATE_READY,
    GATE_CANDIDATE_CAP,
    GATE_PM_AVOIDANCE,
    GATE_QTIME,
    GATE_DOWNSTREAM,
    GATE_ARBITRATION,
    GATE_QTIME_OVERRIDE,
)


def _json_safe(value: Any) -> Any:
    """Map non-finite floats to None so the payload is strict JSON.

    The live rank and the fix-2 risk use ``math.inf`` as a real value
    (a lot with no slack left); ``Infinity`` literals are not valid JSON,
    so the JSON form writes None where the dataclass holds an infinite
    float. Finite values pass through untouched.
    """
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, dict):
        return {key: _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    return value


@dataclass(frozen=True)
class DecisionRunHeader:
    """Run binding for decision records and shadow comparison (S3).

    ``params_id`` / ``params_hash`` are the actual run's ParameterPack,
    ``seed`` is the run seed, and the ``shadow_*`` pair is the shadow
    pack when a ShadowRun is attached (empty strings otherwise). The
    header is what lets a DecisionRecord log, a ShadowReport and a
    RunResult be stored side by side and still be tied to the same
    pack, seed and run configuration (policy, horizon, plan, hard
    Q-time, freezer). It does not fingerprint downs/PM calendars.
    """

    params_id: str
    params_hash: str
    seed: int
    shadow_params_id: str = ""
    shadow_params_hash: str = ""
    policy: str = ""
    horizon_sec: float = 0.0
    plan_used: bool = False
    hard_qtime: bool = False
    freeze_enabled: bool = False

    def to_json(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class DecisionRecord:
    """One dispatch decision, recorded when it was made (Issue #170 S2).

    Written by ``select_lots`` through ``resilimes.smt.dispatch_log``'s
    ``DecisionRecorder``. Where a ``DispatchRecord`` explains one refused
    start, a ``DecisionRecord`` explains one whole decision — from the
    winner's side. It carries the chosen lot's own rank key (``rank``)
    and explanatory ``parts``, the funnel of candidates through the named
    gates (``gates`` counts plus the ``pool_size`` / ``candidates_size`` /
    ``feasible_size`` checkpoints), the gap-reason counts emitted during
    the decision (``reasons``), and the Q-time urgent override
    (``override``) when it fired. It does NOT carry the losing lots'
    identities or keys: "why the winner won" is answerable only as "the
    winner's own key and parts, and how many candidates each gate
    stopped" — per-lot attribution for a lot that was refused stays with
    ``DispatchRecord``.

    Scope limits, stated plainly:

    * One record per ``select_lots`` call. With the freezer enabled,
      ``Freezer.choose`` also starts lots on its own paths (frozen head,
      rescue) without a ``select_lots`` decision — those starts have no
      record — and it may supersede a recorded decision, so under freeze
      a record is the dispatcher's decision, not a guaranteed start.
    * ``parts`` is NOT a decomposition of ``rank`` and the rank cannot be
      recomputed from it. ``parts`` starts from ``Priority.parts`` (the
      tiered view: order class, slack, setup, PED) and adds live-only
      values the priority view does not model (plan band/rank, the fix-2
      risk pair). Two leading components of the live rank have no named
      part at all: the hard-Q-time expedite prefix and, under resilimes,
      the urgency-band-plus-lead-bias head of the rank key. Read ``rank``
      itself for the key that actually won.
    * ``parts["slack_sec"]`` is the due-date slack of the priority view;
      ``parts["least_slack_sec"]`` is the tightest open Q-time window's
      slack (fix 2) — different quantities that can differ by orders of
      magnitude. ``parts["plan_band_index"]`` is the sim's numeric plan
      band (``_Sim.plan_band``), not the band *name* ``Priority.parts``
      calls ``plan_band`` on its plan path. ``parts["setup_sec"]`` is
      ``piece_seconds - route cycle`` at the decision moment (it includes
      the faults setup extra when faults are on); the setup term inside
      the tiered rank key is ``setup_seconds`` without that extra.
    * The funnel closes exactly: ``candidates_size == pool_size - G0 -
      G1 - G2 + batch_extras + force_fill`` (the last two hand candidates
      back after G2 and live in ``gate_detail[G2]``), and
      ``feasible_size == len(chosen) + joint_trimmed + G6 + batch_waited``
      with ``joint_trimmed`` in ``gate_detail[G4]`` and ``batch_waited``
      in ``gate_detail[G6]`` (a batch still filling: no arbitration
      happens, G6 is 0, and the feasible lots are the waited ones).
    * A gate count of 0 means either "in play, stopped nobody" or "not
      in play in this configuration"; ``gates_inactive`` says which gates
      were not in play for this decision (G0 without an enabled freezer,
      G3 with no PM window ahead on this tool, G4 without the hard
      Q-time layer, G5/G7 outside the resilimes policy).
    * ``reasons`` counts gap-recorder ``record()`` calls per reason code
      during this decision (the same call-count basis as
      ``GapRecorder.totals``), NOT coalesced episodes; the per-lot
      records are the ``DispatchRecord`` list. ``reason`` is the batch
      start reason string, not a ``DISPATCH_REASONS`` code.

    The deviation dimension (Issue #176 §3.6 puts 偏离原因 inside this
    record's contract): ``sched_head`` is the schedule head lot
    ``_Sim.deviation`` would compare this start against, read at decision
    time (None when no plan is in play, -1 when a schedule exists but no
    head is currently valid), and ``sched_follow`` says whether that head
    is among the chosen lots. ``deviation_reason`` is filled in later by
    ``_Sim.deviation`` itself — the classification is made there, from
    the live state at the start, with its nine fixed causes, never from
    the branch that chose (docs/ARCHITECTURE_LAYERS.md §4). It stays None
    when the start followed the head, when the deviation check did not
    run for the start, or when no matching decision record was found.

    Pure observation, like the gap recorder: recording never feeds a
    decision, and a recorder failure never breaks the run (the failed
    record is counted in ``DecisionRecorder.dropped`` instead). Every
    field after ``policy`` has a default so a payload written before a
    field existed still constructs.
    """

    tool: int  # the tool the decision was for
    family: int
    t: float  # decision time, seconds after the snapshot
    policy: str
    chosen: tuple[int, ...] = ()  # lots this decision chose (may be empty)
    wake: float | None = None  # when an empty decision is re-evaluated, if known
    reason: str = ""  # batch start reason ("" for singles / empty decisions)
    rank: tuple[float, ...] | None = None  # winning rank key of chosen[0]
    parts: dict[str, Any] = field(default_factory=dict)  # Priority.parts of chosen[0] + live extras
    step: int | None = None  # route step of chosen[0] at the decision
    gates: dict[str, int] = field(default_factory=dict)  # gate id -> candidates stopped
    gate_detail: dict[str, dict[str, int]] = field(default_factory=dict)  # per-gate sub-counts
    gates_inactive: tuple[str, ...] = ()  # gates not in play for this decision
    reasons: dict[str, int] = field(default_factory=dict)  # DISPATCH_REASONS -> records emitted
    override: tuple[int, int, float, float] | None = None  # (lead, plain, remaining, need)
    sched_head: int | None = None  # ScheduleContract head lot at decision time (-1: none valid)
    sched_follow: bool | None = None  # whether sched_head is among the chosen lots
    deviation_reason: str | None = None  # filled by _Sim.deviation (one of its nine causes)
    pool_size: int = 0  # candidates entering G0
    candidates_size: int = 0  # candidates entering the feasibility loop
    feasible_size: int = 0  # candidates that passed G3/G4/G5

    def to_json(self) -> dict[str, Any]:
        out = asdict(self)
        out["chosen"] = list(self.chosen)
        out["rank"] = list(self.rank) if self.rank is not None else None
        out["override"] = list(self.override) if self.override is not None else None
        out["gates_inactive"] = list(self.gates_inactive)
        parts = dict(self.parts)
        if isinstance(parts.get("tiered"), tuple):
            parts["tiered"] = list(parts["tiered"])
        out["parts"] = parts
        return _json_safe(out)


# ---- one recorded run -------------------------------------------------------------------
@dataclass
class RunRecord:
    """What the explain layer reads about one run. No simulator objects.

    ``class_tiers`` maps an order class to its dispatch tier. The twin side
    fills it from the priority rules (``resilimes.kernel.score``); classes not
    in the map get ``default_class_tier``.
    """

    fab: FabView
    seed: int
    horizon: float
    policy: str
    downs: list[list[tuple[float, float]]]
    pm: list[list[tuple[float, float]]]
    timeline: Timeline
    label: str = "baseline"
    notes: dict[str, Any] = field(default_factory=dict)
    class_tiers: dict[str, int] = field(default_factory=dict)
    default_class_tier: int = 2

    def class_tier(self, order_class: str) -> int:
        return self.class_tiers.get(order_class, self.default_class_tier)

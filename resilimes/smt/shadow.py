"""Decision-level shadow comparison (Issue #170 §3.3, S3).

A ``ShadowRun`` re-evaluates every ``select_lots`` decision of one real
run under a second ``ParameterPack`` — on an isolated copy of the sim
state at that decision moment, before the real decision runs — and
records where the shadow pack would have chosen differently. It is the
governance shell's sensitivity instrument: change a parameter, see which
decisions flip and at which named gate, without changing the run.

Hard constraints (tested in ``tests/test_shadow_run.py``):

* Off by default. Nothing here runs unless a ``ShadowRun`` is passed to
  ``make_sim`` explicitly; there is no env switch (env cannot express a
  whole ParameterPack).
* Pure observation. The shadow evaluation runs on a shallow copy of the
  sim with every container the decision path writes copied (queues,
  samples, risk memos, hard-Q-time waiters/forced/base cache, freezer
  and shift-lead mutable faces), its own gap recorder, and no decision
  recorder or nested shadow. The real decision then runs untouched;
  shadow on/off runs are identical apart from the ``RunResult.shadow``
  summary itself and timing fields.
* Failure isolation. A shadow evaluation or comparison that raises is
  counted in ``errors`` (by exception type) and excluded from the
  flip-rate denominator; the real run never breaks.
* Honest scope. Pairing happens at the ``decide()`` entry only;
  direct ``select_lots`` calls bypass it. Only pack fields that act at the decision instant are
  shadowed: candidate/over-cap limits, slack rescue, HQ fallback, the
  WIP threshold, and r2 fixes 1-2. Fields whose effect is historical or
  future state (freeze zone, replan cadence, r2 fix 3 reservations) or
  not yet consumed (S6 placeholders) are rejected at bind time when
  they differ, never silently ignored. Scope matches S2: one paired
  evaluation per ``select_lots`` call; freezer direct starts have no
  DecisionRecord and no shadow pair either, while speculative freezer
  ``choose`` calls do pair (the report's scope/coverage fields say so
  in the data, not just here). Fields that are supported in general
  but inert in this run's configuration are listed as
  ``inert_differences`` instead of silently reporting zero flips.
  Cost is roughly a second decision evaluation plus a state-view copy
  per decision; stored differences are capped by default.
* Attribution is a difference location, not a causal proof: the first
  named gate (G0..G7 order) whose stop count differs, else
  ``rank_or_arbitration`` for a chosen-lot flip with identical gate
  counts, else ``wake_or_reason``. Parameter differences, gate/detail
  deltas and winner parts deltas are stored with each difference so the
  attribution can be re-checked from the record alone.
"""

from __future__ import annotations

import copy
import math
from dataclasses import asdict, dataclass, field
from typing import Any

from resilimes.dispatch.params import ParameterPack
from resilimes.dispatch.select import _select_lots_detailed
from resilimes.explain.record import GATE_ORDER, DecisionRunHeader
from resilimes.smt.dispatch_log import GapRecorder

__all__ = ["ShadowDecision", "ShadowReport", "ShadowRun"]

# Pack fields a same-state shadow decision cannot honestly evaluate.
_UNSUPPORTED_FIELDS = (
    "freeze_lots",
    "freeze_sec",
    "freeze_enabled",
    "freeze_track",
    "replan_sec",
    "bottleneck_load_threshold",
    "rolling_plan",
    "planned_families",
)


def _json_safe(value: Any) -> Any:
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, dict):
        return {key: _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    return value


@dataclass(frozen=True)
class ShadowDecision:
    """One paired decision where shadow and actual disagree."""

    index: int  # attempted-decision ordinal within the run (0-based)
    tool: int
    family: int
    t: float
    policy: str
    actual_chosen: tuple[int, ...]
    shadow_chosen: tuple[int, ...]
    actual_wake: float | None
    shadow_wake: float | None
    actual_reason: str
    shadow_reason: str
    flipped: bool  # chosen tuples differ (wake-only is not a flip)
    attribution: str  # first differing gate, or rank_or_arbitration / wake_or_reason
    gate_deltas: dict[str, int]  # shadow - actual, nonzero only
    gate_detail_deltas: dict[str, dict[str, int]]
    actual_funnel: dict[str, int]
    shadow_funnel: dict[str, int]
    actual_rank: tuple[float, ...] | None
    shadow_rank: tuple[float, ...] | None
    actual_parts: dict[str, Any]
    shadow_parts: dict[str, Any]
    parts_deltas: dict[str, Any]
    actual_override: tuple[int, int, float, float] | None = None
    shadow_override: tuple[int, int, float, float] | None = None
    actual_reasons: dict[str, int] = field(default_factory=dict)
    shadow_reasons: dict[str, int] = field(default_factory=dict)
    reason_deltas: dict[str, int] = field(default_factory=dict)

    def to_json(self) -> dict[str, Any]:
        return _json_safe(asdict(self))


@dataclass(frozen=True)
class ShadowReport:
    """Run-level shadow summary plus the stored difference records."""

    header: DecisionRunHeader | None
    attempts: int  # paired + failed evaluations
    decisions: int  # successfully paired decisions (flip-rate denominator)
    nonempty_decisions: int  # either side chose a lot
    contested_decisions: int  # pool > 1 and a real alternative existed
    agreements: int
    flips: int
    wake_only_differences: int
    gate_only_differences: int
    override_only_differences: int
    errors: int
    error_types: dict[str, int]
    first_error: dict[str, Any] | None
    flip_rate: float | None  # flips / decisions; None when decisions == 0
    flip_rate_nonempty: float | None
    flip_rate_contested: float | None
    error_rate: float | None  # errors / attempts; None when attempts == 0
    attribution_counts: dict[str, int]
    gate_delta_totals: dict[str, int]  # summed over all paired decisions
    parameter_differences: dict[str, list[Any]]  # field -> [actual, shadow]
    inert_differences: dict[str, str]  # differing field -> why inert here
    differences: list[ShadowDecision] = field(default_factory=list)
    differences_truncated: int = 0

    def summary_json(self) -> dict[str, Any]:
        """The RunResult face: counts and binding, no per-decision rows."""
        return {
            "schema": "shadow/v1",
            "scope": (
                "paired select_lots decisions via decide(); freezer/reserved "
                "direct starts unpaired; speculative freezer choose calls paired"
            ),
            "attribution_basis": (
                "first named gate whose stop count differs (net counts); "
                "not a causal proof; multi-field pack changes need "
                "one-field-at-a-time shadow runs to locate the parameter"
            ),
            "header": None if self.header is None else self.header.to_json(),
            "attempts": self.attempts,
            "decisions": self.decisions,
            "nonempty_decisions": self.nonempty_decisions,
            "contested_decisions": self.contested_decisions,
            "agreements": self.agreements,
            "flips": self.flips,
            "wake_only_differences": self.wake_only_differences,
            "gate_only_differences": self.gate_only_differences,
            "override_only_differences": self.override_only_differences,
            "errors": self.errors,
            "error_types": dict(self.error_types),
            "first_error": self.first_error,
            "flip_rate": self.flip_rate,
            "flip_rate_nonempty": self.flip_rate_nonempty,
            "flip_rate_contested": self.flip_rate_contested,
            "error_rate": self.error_rate,
            "attribution_counts": dict(self.attribution_counts),
            "gate_delta_totals": dict(self.gate_delta_totals),
            "gate_delta_totals_basis": "summed over all paired decisions, agreements included",
            "parameter_differences": _json_safe(self.parameter_differences),
            "inert_differences": dict(self.inert_differences),
            "differences_stored": len(self.differences),
            "differences_truncated": self.differences_truncated,
        }

    def to_json(self) -> dict[str, Any]:
        out = self.summary_json()
        out["differences"] = [row.to_json() for row in self.differences]
        return out


class ShadowRun:
    """Shadow-evaluate one run's decisions under ``shadow_params``.

    One instance binds to exactly one run (``make_sim`` calls ``bind``);
    reusing it for a second run is refused so reports never mix runs.
    ``difference_limit`` caps stored difference records (counts stay
    complete; the excess is reported as ``differences_truncated``);
    pass ``None`` only when unbounded storage is intended.
    """

    def __init__(
        self, shadow_params: ParameterPack, *, difference_limit: int | None = 1000
    ) -> None:
        if not isinstance(shadow_params, ParameterPack):
            raise TypeError(f"shadow_params must be a ParameterPack, got {shadow_params!r}")
        if difference_limit is not None and difference_limit < 0:
            raise ValueError(f"difference_limit must be >= 0, got {difference_limit}")
        self.shadow_params = shadow_params
        self.difference_limit = difference_limit
        self.header: DecisionRunHeader | None = None
        self._bound = False
        self._parameter_differences: dict[str, list[Any]] = {}
        self._inert_differences: dict[str, str] = {}
        self._attempts = 0
        self._decisions = 0
        self._nonempty = 0
        self._contested = 0
        self._agreements = 0
        self._flips = 0
        self._wake_only = 0
        self._gate_only = 0
        self._override_only = 0
        self._errors = 0
        self._error_types: dict[str, int] = {}
        self._first_error: dict[str, Any] | None = None
        self._attribution_counts: dict[str, int] = {}
        self._gate_delta_totals: dict[str, int] = dict.fromkeys(GATE_ORDER, 0)
        self._differences: list[ShadowDecision] = []
        self._differences_truncated = 0

    def bind(self, sim: Any, actual_params: ParameterPack, seed: int) -> DecisionRunHeader:
        """Bind to one run; validate the shadow pack against the actual.

        Raises ``ValueError`` before the run starts when the shadow pack
        differs in a field a same-state decision cannot evaluate, or
        when this ShadowRun was already bound (any second bind is
        refused, so reports can never mix runs). A refused bind leaves
        the ShadowRun unbound and reusable.
        """
        if self._bound:
            raise ValueError("shadow run already bound to another run")
        unsupported = [
            name
            for name in _UNSUPPORTED_FIELDS
            if getattr(actual_params, name) != getattr(self.shadow_params, name)
        ]
        if (3 in actual_params.r2_fixes) != (3 in self.shadow_params.r2_fixes):
            unsupported.append("r2_fixes[3] (tool reservation state)")
        if unsupported:
            raise ValueError(
                "shadow pack differs in field(s) a same-state shadow decision "
                f"cannot evaluate: {', '.join(unsupported)}"
            )
        differences = {
            name: [_plain(getattr(actual_params, name)), _plain(getattr(self.shadow_params, name))]
            for name in actual_params.body()
            if name != "pack_id"
            and getattr(actual_params, name) != getattr(self.shadow_params, name)
        }
        self._parameter_differences = differences
        self._inert_differences = _inert_differences(sim, differences)
        self.header = DecisionRunHeader(
            params_id=actual_params.pack_id,
            params_hash=actual_params.content_hash(),
            seed=seed,
            shadow_params_id=self.shadow_params.pack_id,
            shadow_params_hash=self.shadow_params.content_hash(),
            policy=str(getattr(sim, "policy", "")),
            horizon_sec=float(getattr(sim, "horizon", 0.0)),
            plan_used=getattr(sim, "plan", None) is not None,
            hard_qtime=getattr(sim, "hq", None) is not None,
            freeze_enabled=bool(getattr(getattr(sim, "fz", None), "enabled", False)),
        )
        self._bound = True
        return self.header

    def _evaluate(self, sim: Any, tool: int, moment: float) -> dict[str, Any]:
        """Shadow decision detail on an isolated copy of ``sim`` state."""
        if not self._bound:
            raise RuntimeError("shadow run is not bound (attach via make_sim)")
        clone = _shadow_view(sim, self.shadow_params)
        _chosen, _wake, _reason, detail, detail_error = _select_lots_detailed(
            clone, tool, moment, collect_detail=True
        )
        if detail is None:
            raise RuntimeError(f"shadow detail unavailable: {detail_error}")
        return detail

    def _observe(
        self,
        actual: dict[str, Any] | None,
        shadow: dict[str, Any] | None,
        *,
        actual_error: str | None = None,
        shadow_error: str | None = None,
        tool: int | None = None,
        moment: float | None = None,
    ) -> None:
        """Pair one actual/shadow decision; counts commit atomically.

        Everything is computed into locals first (including the stored
        difference row); only then are counters updated, so a failure
        mid-comparison leaves no partial accounting — the failed
        attempt is counted once, as an error, outside every rate
        denominator.
        """
        index = self._attempts
        error = shadow_error or actual_error
        if error is not None or actual is None or shadow is None:
            self._attempts += 1
            self._errors += 1
            name = error or "MissingDetail"
            self._error_types[name] = self._error_types.get(name, 0) + 1
            if self._first_error is None:
                self._first_error = {
                    "index": index,
                    "tool": tool,
                    "t": moment,
                    "type": name,
                    "side": "shadow" if shadow_error else "actual",
                }
            return
        gate_deltas = {
            gate: shadow["gates"].get(gate, 0) - actual["gates"].get(gate, 0)
            for gate in GATE_ORDER
            if shadow["gates"].get(gate, 0) != actual["gates"].get(gate, 0)
        }
        flipped = tuple(actual["chosen"]) != tuple(shadow["chosen"])
        wake_changed = actual["wake"] != shadow["wake"] or actual["reason"] != shadow["reason"]
        override_changed = actual.get("override") != shadow.get("override")
        nonempty = bool(actual["chosen"] or shadow["chosen"])
        contested = actual["pool_size"] > 1 and (
            actual["feasible_size"] > 1 or shadow["feasible_size"] > 1 or flipped
        )
        if flipped:
            category = "flip"
        elif wake_changed:
            category = "wake_only"
        elif override_changed:
            category = "override_only"
        elif gate_deltas:
            category = "gate_only"
        else:
            category = "agreement"
        row: ShadowDecision | None = None
        attribution: str | None = None
        if category != "agreement":
            attribution = next((gate for gate in GATE_ORDER if gate in gate_deltas), None)
            if attribution is None:
                attribution = {
                    "flip": "rank_or_arbitration",
                    "wake_only": "wake_or_reason",
                    "override_only": "override_only",
                    "gate_only": "gate_only",
                }[category]
            row = ShadowDecision(
                index=index,
                tool=actual["tool"],
                family=actual["family"],
                t=actual["t"],
                policy=actual["policy"],
                actual_chosen=tuple(actual["chosen"]),
                shadow_chosen=tuple(shadow["chosen"]),
                actual_wake=actual["wake"],
                shadow_wake=shadow["wake"],
                actual_reason=actual["reason"],
                shadow_reason=shadow["reason"],
                flipped=flipped,
                attribution=attribution,
                gate_deltas=gate_deltas,
                gate_detail_deltas=_detail_deltas(actual["gate_detail"], shadow["gate_detail"]),
                actual_funnel=_funnel(actual),
                shadow_funnel=_funnel(shadow),
                actual_rank=actual["rank"],
                shadow_rank=shadow["rank"],
                actual_parts=dict(actual["parts"]),
                shadow_parts=dict(shadow["parts"]),
                parts_deltas=_parts_deltas(actual["parts"], shadow["parts"]),
                actual_override=actual.get("override"),
                shadow_override=shadow.get("override"),
                actual_reasons=dict(actual.get("reasons") or {}),
                shadow_reasons=dict(shadow.get("reasons") or {}),
                reason_deltas=_count_deltas(
                    actual.get("reasons") or {}, shadow.get("reasons") or {}
                ),
            )
        # Commit: from here on nothing can raise.
        self._attempts += 1
        self._decisions += 1
        self._nonempty += int(nonempty)
        self._contested += int(contested)
        for gate, delta in gate_deltas.items():
            self._gate_delta_totals[gate] += delta
        if category == "agreement":
            self._agreements += 1
            return
        if category == "flip":
            self._flips += 1
        elif category == "wake_only":
            self._wake_only += 1
        elif category == "override_only":
            self._override_only += 1
        else:
            self._gate_only += 1
        assert attribution is not None and row is not None
        self._attribution_counts[attribution] = self._attribution_counts.get(attribution, 0) + 1
        if self.difference_limit is not None and len(self._differences) >= self.difference_limit:
            self._differences_truncated += 1
        else:
            self._differences.append(row)

    def _note_error(self, exc: BaseException) -> None:
        # Called by decide() when _observe itself raised before its
        # atomic commit; the attempt is counted here, once.
        self._attempts += 1
        self._errors += 1
        name = type(exc).__name__
        self._error_types[name] = self._error_types.get(name, 0) + 1
        if self._first_error is None:
            self._first_error = {"index": self._attempts - 1, "type": name, "side": "compare"}

    def report(self) -> ShadowReport:
        return ShadowReport(
            header=self.header,
            attempts=self._attempts,
            decisions=self._decisions,
            nonempty_decisions=self._nonempty,
            contested_decisions=self._contested,
            agreements=self._agreements,
            flips=self._flips,
            wake_only_differences=self._wake_only,
            gate_only_differences=self._gate_only,
            override_only_differences=self._override_only,
            errors=self._errors,
            error_types=dict(sorted(self._error_types.items())),
            first_error=dict(self._first_error) if self._first_error else None,
            flip_rate=(self._flips / self._decisions) if self._decisions else None,
            flip_rate_nonempty=(self._flips / self._nonempty) if self._nonempty else None,
            flip_rate_contested=(self._flips / self._contested) if self._contested else None,
            error_rate=(self._errors / self._attempts) if self._attempts else None,
            attribution_counts=dict(sorted(self._attribution_counts.items())),
            gate_delta_totals=dict(self._gate_delta_totals),
            parameter_differences={
                name: list(values) for name, values in self._parameter_differences.items()
            },
            inert_differences=dict(self._inert_differences),
            differences=list(self._differences),
            differences_truncated=self._differences_truncated,
        )

    def summary_json(self) -> dict[str, Any]:
        return self.report().summary_json()


def _plain(value: Any) -> Any:
    return list(value) if isinstance(value, tuple) else value


def _funnel(detail: dict[str, Any]) -> dict[str, int]:
    return {
        "pool_size": detail["pool_size"],
        "candidates_size": detail["candidates_size"],
        "feasible_size": detail["feasible_size"],
    }


def _detail_deltas(
    actual: dict[str, dict[str, int]], shadow: dict[str, dict[str, int]]
) -> dict[str, dict[str, int]]:
    out: dict[str, dict[str, int]] = {}
    for gate in GATE_ORDER:
        keys = set(actual.get(gate, {})) | set(shadow.get(gate, {}))
        deltas = {
            key: shadow.get(gate, {}).get(key, 0) - actual.get(gate, {}).get(key, 0)
            for key in sorted(keys)
            if shadow.get(gate, {}).get(key, 0) != actual.get(gate, {}).get(key, 0)
        }
        if deltas:
            out[gate] = deltas
    return out


def _parts_deltas(actual: dict[str, Any], shadow: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key in sorted(set(actual) | set(shadow)):
        before, after = actual.get(key), shadow.get(key)
        if before == after:
            continue
        if (
            isinstance(before, (int, float))
            and isinstance(after, (int, float))
            and not isinstance(before, bool)
            and not isinstance(after, bool)
            and math.isfinite(before)
            and math.isfinite(after)
        ):
            out[key] = after - before
        else:
            out[key] = [_plain(before), _plain(after)]
    return out


def _count_deltas(actual: dict[str, int], shadow: dict[str, int]) -> dict[str, int]:
    return {
        key: shadow.get(key, 0) - actual.get(key, 0)
        for key in sorted(set(actual) | set(shadow))
        if shadow.get(key, 0) != actual.get(key, 0)
    }


def _inert_differences(sim: Any, differences: dict[str, list[Any]]) -> dict[str, str]:
    """Differing fields this run's configuration never consumes.

    A supported field can still be inert here (non-resilimes policy,
    r2 off, hard Q-time off); reporting zero flips without naming them
    would read as "verified, no effect" when nothing was evaluated.
    """
    inert: dict[str, str] = {}
    policy = str(getattr(sim, "policy", ""))
    for name in differences:
        if name == "candidate_cap" and policy == "smt_rule":
            inert[name] = "smt_rule ranks the whole queue; candidate cap not applied"
        elif name in {"over_cap_limit", "slack_candidate_sec", "wip_per_tool", "wip_floor"} and (
            policy != "resilimes"
        ):
            inert[name] = f"over-cap path is resilimes-only (policy={policy})"
        elif name == "r2_fixes" and not getattr(sim, "r2", False):
            inert[name] = "r2 policy off in this run; fix1/fix2 not consumed"
        elif name == "hq_fallback_sec" and getattr(sim, "hq", None) is None:
            inert[name] = "hard Q-time off in this run; fallback wake not consumed"
    return inert


def _shadow_view(sim: Any, shadow_params: ParameterPack) -> Any:
    """An isolated same-state view of ``sim`` under the shadow pack.

    Shallow copy plus copies of every container the decision path
    writes; read-only state (fab, plan, lot arrays) is shared. The
    nested hard-Q-time / freezer / shift-lead objects are copied with
    their ``sim`` back-reference repointed at the view, so their
    decision-time writes (waiters, forced set, base cache) stay inside
    the shadow evaluation.
    """
    clone = copy.copy(sim)
    clone.params = shadow_params
    clone.threshold = [
        max(shadow_params.wip_floor, shadow_params.wip_per_tool * family.tools)
        for family in sim.fab.families
    ]
    r2 = bool(getattr(sim, "r2", False))
    clone.fix1 = r2 and 1 in shadow_params.r2_fixes
    clone.fix2 = r2 and 2 in shadow_params.r2_fixes
    clone.fix3 = r2 and 3 in shadow_params.r2_fixes
    clone.decision_recorder = None
    clone.gap_recorder = GapRecorder()
    clone.shadow_run = None
    clone.pending_override = None
    # Growing run logs are not decision inputs; the shadow view starts
    # them empty instead of copying them per decision (quadratic).
    for attr in ("samples", "busy_samples", "events", "heap"):
        if isinstance(getattr(clone, attr, None), list):
            setattr(clone, attr, [])
    # live() replaces queues[fam] with a fresh row list; copying the
    # outer list is enough — inner rows are never mutated by select.
    if isinstance(getattr(clone, "queues", None), list):
        clone.queues = list(clone.queues)
    # last_recipe_ready is rebound wholesale by select; plan_fallback
    # is a counter set the shadow must not grow on the real sim.
    clone.last_recipe_ready = {}
    clone.plan_fallback = set()
    # risk/place_risk memos are deterministic caches whose values do
    # not depend on the pack (fix2 only decides whether rank reads
    # them); sharing them cannot change a real decision.
    hq = getattr(clone, "hq", None)
    if hq is not None:
        shadow_hq = copy.copy(hq)
        shadow_hq.sim = clone
        shadow_hq.forced = set(hq.forced)
        shadow_hq.base = dict(hq.base)
        shadow_hq.waiters = {fam: set(tools) for fam, tools in hq.waiters.items()}
        shadow_hq.fallback_at = dict(hq.fallback_at)
        # committed/where are read-only on the admit path; shared.
        clone.hq = shadow_hq
    fz = getattr(clone, "fz", None)
    if fz is not None:
        shadow_fz = copy.copy(fz)
        shadow_fz.sim = clone
        clone.fz = shadow_fz
    lead = getattr(clone, "lead", None)
    if lead is not None:
        shadow_lead = copy.copy(lead)
        shadow_lead.sim = clone
        clone.lead = shadow_lead
    return clone

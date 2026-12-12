"""Pre-registration + held-out seed registry (Issue #170 §7 S4 / §8).

The governance shell's evaluation discipline, as data contracts:

* ``Preregistration`` — a claim written down before the experiment
  runs. The comparison is between two named arms (``candidate_arm``
  vs ``reference_arm``; each arm is a policy plus a parameter pack),
  so a same-policy two-pack claim — S5's passthrough vs CONWIP
  release control — is expressible, and the paired difference
  measures the change, not a pre-existing gap to some other policy.
  The strong baselines (fifo / edd / cr / smt_rule, same engine) are
  required in the same table (§8.5) but are not the paired reference
  unless the claim registers one as its reference arm. The record
  carries hypothesis, seed sets, primary / guardrail / reported
  metrics, the minimum effect that would count, compute budget, and
  version binding (code SHA, both arms' pack id + hash, dataset id +
  data hash). It is canonical-JSON hashed, so any later edit to the
  registered claim is detectable against the hash quoted in the
  result record.
* ``SeedRegistry`` — the seed ledger. Dev seeds 1-5 are for tuning.
  Held-out seeds are single-use per claim cycle: ``record_use``
  (called when the claim is registered, before the held-out run, so
  an abandoned claim still leaves its seeds spent and visible)
  refuses, mechanically, any seed that is unregistered, in the dev
  pool, already spent, or previously exposed. Fresh held-out seeds
  are allocated as the next contiguous block above every seed ever
  known to the registry — no cherry-picking seed numbers. Seeds
  9-13 were run and published in aggregate by pre-S4 studies
  (``qtime_study`` / ``freeze_study``; benchmark regeneration also
  publishes per-seed rows), so the shipped registry records them as
  prior exposure, not as fresh held-out seeds. That is a deliberate
  tightening of §8.4's "9-13" division: the cost is losing direct
  comparability with the published held-out aggregates; the gain is
  that a claim's held-out seeds have genuinely never been looked at.
  Seeds 6-8 belong to neither pool and stay unallocated.
* ``ExperimentResult`` + ``evaluate`` — the paired result record and
  the registered verdict rule. Binding is checked, not just recorded:
  pre-registration hash, claim id, code SHA, candidate pack hash,
  data hash, every arm present on every held-out seed, every
  registered metric present in every row; an aborted outcome cannot
  produce a supported verdict. The verdict itself: per-seed paired
  differences candidate minus reference, mean + 95% CI (Student t,
  paired by seed); a CI containing 0 is "not detected", never a win;
  a guardrail metric significantly worse overrides a primary win;
  Q-time violations are a mandatory guardrail and never folded into
  a total score. Negative results use the same record shape and
  archive next to positive ones (§8.10).

Noise floor, stated carefully because it bounds every claim on this
book: the 48h published-dues book has 56 due lots per seed (of which
about 10 are already late at t=0, so the contestable denominator is
smaller). A single arm's on-time rate over five seeds carries a
binomial 95% half-width of about ±5.9 percentage points; the paired
difference CI the verdict actually uses is typically wider, because
it is driven by per-seed difference variance. A registered minimum
effect below 3pp on ``on_time_pct`` at the 48h horizon is
unfalsifiable here and validation rejects it; 3-5.9pp validates
with a warning. Other metrics and horizons are not covered by that
floor and must state their own detectability in the hypothesis.

Scope, stated exactly: contracts and arithmetic only. Nothing here
runs a simulation or changes dispatch behaviour, and the contracts
alone do not prove a registration predates its results — that
ordering is established by the registration record landing on main
before the held-out run (see docs/SCHED_PREREG.md).
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from resilimes.explain.schema import canonical_json, content_hash

__all__ = [
    "CONTEXT_ONLY_METRICS",
    "DEV_SEEDS",
    "HELD_OUT_SEEDS",
    "KNOWN_METRICS",
    "KNOWN_POLICIES",
    "METRIC_DIRECTIONS",
    "STRONG_BASELINES",
    "Arm",
    "ExperimentResult",
    "MetricSpec",
    "Preregistration",
    "SeedRegistry",
    "ValidationReport",
    "evaluate",
    "paired_ci",
]

PREREG_SCHEMA = "prereg/v1"
RESULT_SCHEMA = "prereg-result/v1"
SEED_REGISTRY_SCHEMA = "seed-registry/v1"

DEV_SEEDS = (1, 2, 3, 4, 5)
# The benchmark held-out division (§8.4), exposed by pre-S4 studies;
# see the shipped registry's prior_exposure record.
HELD_OUT_SEEDS = (9, 10, 11, 12, 13)
STRONG_BASELINES = ("fifo", "edd", "cr", "smt_rule")
KNOWN_POLICIES = ("resilimes", *STRONG_BASELINES)
# Scalar RunResult fields a claim may register as metrics. Registering
# a name the engine does not produce is rejected at registration
# time, not discovered after the single-use seeds are spent.
# Canonical direction per metric: a registration cannot redeclare
# qtime_violations as "higher is better" to disarm the guardrail.
METRIC_DIRECTIONS = {
    "on_time_pct": "higher",
    "weighted_tardiness_min": "lower",
    "due_in_horizon": "higher",
    "already_late": "lower",
    "completed_routes": "higher",
    "cycle_time_h": "lower",
    "mean_step_cycle_min": "lower",
    "litho_util_pct": "higher",
    "scanner_util_pct": "higher",
    "qtime_violations": "lower",
    "pm_avoided": "higher",
    "pm_overlaps": "lower",
    "wip_replans": "lower",
    "dispatch_decisions": "higher",
    "focus_queue_max": "lower",
    "sibling_starts": "higher",
    "downstream_queue_max": "lower",
    "hot_steps": "lower",
    "mean_x_factor": "lower",
    "qtime_gates": "lower",
    "recleans": "lower",
}
KNOWN_METRICS = (
    "on_time_pct",
    "weighted_tardiness_min",
    "due_in_horizon",
    "already_late",
    "completed_routes",
    "cycle_time_h",
    "mean_step_cycle_min",
    "litho_util_pct",
    "scanner_util_pct",
    "qtime_violations",
    "pm_avoided",
    "pm_overlaps",
    "wip_replans",
    "dispatch_decisions",
    "focus_queue_max",
    "sibling_starts",
    "downstream_queue_max",
    "hot_steps",
    "mean_x_factor",
    "qtime_gates",
    "recleans",
)
# Context fields describe the book or the amount of dispatch activity;
# they are not intervention outcomes and may only be reported.
CONTEXT_ONLY_METRICS = frozenset(
    {
        "due_in_horizon",
        "already_late",
        "dispatch_decisions",
        "sibling_starts",
        "qtime_gates",
    }
)

DUE_LOTS_PER_SEED = 56
UNFALSIFIABLE_PP = 3.0
SINGLE_ARM_HALF_WIDTH_PP_5SEED = 5.9
MIN_HELD_OUT_SEEDS = 5

_HASH_RE = re.compile(r"^sha256:[0-9a-f]{64}$")
_SHA_RE = re.compile(r"^[0-9a-f]{7,40}$")

# Student t two-sided 97.5% critical values by degrees of freedom.
_T975 = {
    1: 12.706,
    2: 4.303,
    3: 3.182,
    4: 2.776,
    5: 2.571,
    6: 2.447,
    7: 2.365,
    8: 2.306,
    9: 2.262,
    10: 2.228,
    11: 2.201,
    12: 2.179,
    13: 2.160,
    14: 2.145,
    15: 2.131,
    16: 2.120,
    17: 2.110,
    18: 2.101,
    19: 2.093,
    20: 2.086,
    21: 2.080,
    22: 2.074,
    23: 2.069,
    24: 2.064,
    25: 2.060,
    26: 2.056,
    27: 2.052,
    28: 2.048,
    29: 2.045,
    30: 2.042,
}


def _normalize(value: Any) -> Any:
    """Canonical form for hashing: integral floats hash as ints,
    -0.0 as 0, non-finite floats are refused (no strict-JSON hash)."""
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("non-finite float cannot enter a hashed record")
        return int(value) if value == int(value) else value
    if isinstance(value, dict):
        return {k: _normalize(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_normalize(v) for v in value]
    return value


def paired_ci(diffs: list[float]) -> tuple[float, float, float]:
    """Mean and 95% CI of paired per-seed differences (Student t)."""
    n = len(diffs)
    if n < 2:
        raise ValueError("paired CI needs at least 2 paired differences")
    if not all(math.isfinite(d) for d in diffs):
        raise ValueError("paired differences must be finite")
    mean = sum(diffs) / n
    var = sum((d - mean) ** 2 for d in diffs) / (n - 1)
    if var == 0.0:
        return (mean, mean, mean)
    se = math.sqrt(var / n)
    # Beyond the table, keep the df=30 value: conservative
    # (true t only shrinks toward 1.960), never anti-conservative.
    crit = _T975.get(n - 1, _T975[30])
    half = crit * se
    return (mean, mean - half, mean + half)


@dataclass(frozen=True)
class Arm:
    """One side of the comparison: a policy under a parameter pack."""

    name: str
    policy: str
    pack_id: str
    pack_hash: str


@dataclass(frozen=True)
class MetricSpec:
    name: str
    role: str  # "primary" | "guardrail" | "reported"
    direction: str  # "higher" | "lower" (which way is better)
    unit: str


@dataclass(frozen=True)
class ValidationReport:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


@dataclass(frozen=True)
class Preregistration:
    """One registered claim (§8.1-8.2). Immutable; hash-bound."""

    claim_id: str
    title: str
    hypothesis: str
    change_summary: str
    candidate_arm: Arm
    reference_arm: Arm
    baseline_policies: tuple[str, ...]
    code_sha: str
    dataset_id: str
    data_hash: str
    horizon_sec: float
    warmup_sec: float
    lot_set: str
    stat_window: str
    dev_seeds: tuple[int, ...]
    held_out_seeds: tuple[int, ...]
    metrics: tuple[MetricSpec, ...]
    min_effect: float
    compute_budget: str
    reproduction_tolerance: str
    registered_by: str
    approved_by: str
    registered_at: str
    schema: str = PREREG_SCHEMA

    def body(self) -> dict[str, Any]:
        return asdict(self)

    @staticmethod
    def hash_body(body: dict[str, Any]) -> str:
        return content_hash(_normalize(body))

    def content_hash(self) -> str:
        return self.hash_body(self.body())

    def to_json(self) -> str:
        return canonical_json(self.body())

    @classmethod
    def from_json(cls, text: str) -> Preregistration:
        body = json.loads(text)
        for key in ("baseline_policies", "dev_seeds", "held_out_seeds", "metrics"):
            if not isinstance(body.get(key), list):
                raise ValueError(f"{key} must be a JSON array")
        if not all(isinstance(b, str) for b in body["baseline_policies"]):
            raise ValueError("baseline_policies must be an array of strings")
        body["candidate_arm"] = Arm(**body["candidate_arm"])
        body["reference_arm"] = Arm(**body["reference_arm"])
        body["baseline_policies"] = tuple(body["baseline_policies"])
        body["dev_seeds"] = tuple(body["dev_seeds"])
        body["held_out_seeds"] = tuple(body["held_out_seeds"])
        body["metrics"] = tuple(MetricSpec(**m) for m in body["metrics"])
        return cls(**body)

    @property
    def primary_metric(self) -> MetricSpec | None:
        primaries = [m for m in self.metrics if m.role == "primary"]
        return primaries[0] if len(primaries) == 1 else None

    def validate(self) -> ValidationReport:
        errors: list[str] = []
        warnings: list[str] = []
        for name in (
            "claim_id",
            "title",
            "hypothesis",
            "change_summary",
            "dataset_id",
            "lot_set",
            "stat_window",
            "compute_budget",
            "reproduction_tolerance",
            "registered_by",
            "approved_by",
            "registered_at",
        ):
            if not str(getattr(self, name)).strip():
                errors.append(f"{name} must be non-empty")
        if self.schema != PREREG_SCHEMA:
            errors.append(f"schema must be {PREREG_SCHEMA!r}")
        if not _HASH_RE.match(self.data_hash):
            errors.append("data_hash must be 'sha256:<64 hex>'")
        if not _SHA_RE.match(self.code_sha):
            errors.append("code_sha must be a git SHA (7-40 hex)")
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", self.claim_id or ""):
            errors.append("claim_id must match [a-z0-9][a-z0-9-]*")
        try:
            from datetime import datetime

            datetime.fromisoformat(self.registered_at)
        except (ValueError, TypeError):
            errors.append("registered_at must be an ISO-8601 timestamp")
        if not math.isfinite(self.horizon_sec) or self.horizon_sec <= 0:
            errors.append("horizon_sec must be positive")
        if (
            not math.isfinite(self.warmup_sec)
            or self.warmup_sec < 0
            or self.warmup_sec >= self.horizon_sec
        ):
            errors.append("warmup_sec must be in [0, horizon_sec)")

        for label, arm in (
            ("candidate_arm", self.candidate_arm),
            ("reference_arm", self.reference_arm),
        ):
            if not arm.name.strip():
                errors.append(f"{label}.name must be non-empty")
            if arm.policy not in KNOWN_POLICIES:
                errors.append(
                    f"{label}.policy {arm.policy!r} is not a known policy {KNOWN_POLICIES}"
                )
            if not arm.pack_id.strip():
                errors.append(f"{label}.pack_id must be non-empty")
            if not _HASH_RE.match(arm.pack_hash):
                errors.append(f"{label}.pack_hash must be 'sha256:<64 hex>'")
        if self.candidate_arm.name == self.reference_arm.name:
            errors.append("candidate and reference arms need distinct names")
        if self.candidate_arm == self.reference_arm:
            errors.append("candidate and reference arms are identical")
        if (
            self.candidate_arm.policy == self.reference_arm.policy
            and self.candidate_arm.pack_hash == self.reference_arm.pack_hash
        ):
            errors.append(
                "candidate and reference arms have the same policy and pack hash; "
                "an A/A comparison cannot register as a claim"
            )
        if self.candidate_arm.name in self.baseline_policies or (
            self.reference_arm.name in self.baseline_policies
        ):
            errors.append("arm names must not collide with baseline policies")

        missing = [b for b in STRONG_BASELINES if b not in self.baseline_policies]
        if missing:
            errors.append(
                "baseline_policies missing strong baselines: "
                + ", ".join(missing)
                + " (§8.5 same-engine same-table)"
            )
        unknown = [b for b in self.baseline_policies if b not in KNOWN_POLICIES]
        if unknown:
            errors.append(f"unknown baseline policies: {', '.join(unknown)}")
        if len(set(self.baseline_policies)) != len(self.baseline_policies):
            errors.append("baseline_policies must not contain duplicates")

        dev = set(self.dev_seeds)
        held = set(self.held_out_seeds)
        if len(dev) != len(self.dev_seeds) or len(held) != len(self.held_out_seeds):
            errors.append("seed sets must not contain duplicates")
        if not dev:
            errors.append("dev_seeds must not be empty")
        if not dev <= set(DEV_SEEDS):
            errors.append(f"dev_seeds must come from the dev pool {DEV_SEEDS}")
        if len(held) < MIN_HELD_OUT_SEEDS:
            errors.append(
                f"held_out_seeds needs at least {MIN_HELD_OUT_SEEDS} seeds "
                "for a claim-grade paired CI"
            )
        if held & set(DEV_SEEDS):
            errors.append("held_out_seeds must not contain dev-pool seeds")
        if dev & held:
            errors.append("dev_seeds and held_out_seeds must be disjoint")
        if held & set(HELD_OUT_SEEDS):
            errors.append(
                "held_out_seeds include 9-13, exposed by pre-S4 studies; "
                "they cannot serve as fresh held-out seeds"
            )
        for seed in (*self.dev_seeds, *self.held_out_seeds):
            if not isinstance(seed, int) or isinstance(seed, bool):
                errors.append(f"seed {seed!r} is not an int")

        primaries = [m for m in self.metrics if m.role == "primary"]
        if len(primaries) != 1:
            errors.append("exactly one primary metric is required")
        names = [m.name for m in self.metrics]
        if len(set(names)) != len(names):
            errors.append("metric names must not repeat")
        for m in self.metrics:
            if m.name not in KNOWN_METRICS:
                errors.append(f"metric {m.name!r} is not a RunResult field the engine produces")
            if m.role not in ("primary", "guardrail", "reported"):
                errors.append(f"metric {m.name}: unknown role {m.role!r}")
            if m.name in CONTEXT_ONLY_METRICS and m.role in ("primary", "guardrail"):
                errors.append(
                    f"metric {m.name} is a context field, not an intervention "
                    "outcome; it may only be reported"
                )
            if m.direction not in ("higher", "lower"):
                errors.append(f"metric {m.name}: direction must be higher|lower")
            elif m.name in METRIC_DIRECTIONS and m.direction != METRIC_DIRECTIONS[m.name]:
                errors.append(
                    f"metric {m.name}: direction is canonically "
                    f"{METRIC_DIRECTIONS[m.name]!r}, cannot be redeclared"
                )
        if not any(m.name == "qtime_violations" and m.role == "guardrail" for m in self.metrics):
            errors.append(
                "qtime_violations must be a guardrail metric "
                "(§8.6: reported separately, never in a total score)"
            )
        if not math.isfinite(self.min_effect) or self.min_effect <= 0:
            errors.append("min_effect must be positive and finite")
        primary = self.primary_metric
        if (
            primary is not None
            and primary.name == "on_time_pct"
            and self.horizon_sec != 48 * 3600.0
        ):
            warnings.append(
                "min_effect noise floor is calibrated only for the 48h "
                f"book ({DUE_LOTS_PER_SEED} due lots/seed); at "
                f"horizon_sec={self.horizon_sec:g} the due-lot count and "
                "the unfalsifiable threshold are unchecked -- a shorter "
                "horizon has fewer due lots, so the same pp effect is "
                "coarser, not finer"
            )
        if (
            primary is not None
            and primary.name == "on_time_pct"
            and self.horizon_sec == 48 * 3600.0
        ):
            if self.min_effect < UNFALSIFIABLE_PP:
                errors.append(
                    f"min_effect {self.min_effect}pp is unfalsifiable on "
                    f"the 48h book ({DUE_LOTS_PER_SEED} due lots/seed; "
                    f"<{UNFALSIFIABLE_PP}pp cannot be detected)"
                )
            elif self.min_effect < SINGLE_ARM_HALF_WIDTH_PP_5SEED:
                warnings.append(
                    f"min_effect {self.min_effect}pp is inside the "
                    f"single-arm noise half-width "
                    f"(±{SINGLE_ARM_HALF_WIDTH_PP_5SEED}pp at 5 seeds; "
                    "the paired CI is typically wider); the claim may "
                    "come back not_detected even if real"
                )
        return ValidationReport(errors=errors, warnings=warnings)


@dataclass
class SeedRegistry:
    """Held-out seed ledger (§8.4). Single use per claim cycle."""

    dev_seeds: tuple[int, ...] = DEV_SEEDS
    registered_held_out: tuple[int, ...] = ()
    prior_exposure: tuple[dict[str, Any], ...] = ()
    uses: tuple[dict[str, Any], ...] = ()
    schema: str = SEED_REGISTRY_SCHEMA

    @classmethod
    def fresh(cls) -> SeedRegistry:
        """Registry as shipped: 9-13 recorded as prior exposure."""
        return cls(
            prior_exposure=(
                {
                    "seeds": list(HELD_OUT_SEEDS),
                    "source": "pre-S4 studies qtime_study / freeze_study "
                    "ran held-out seeds 9-13 and published aggregates; "
                    "benchmark regeneration publishes per-seed rows",
                    "claim_cycle": None,
                },
            )
        )

    @classmethod
    def load_default(cls) -> SeedRegistry:
        path = Path(__file__).resolve().parents[2] / "data" / "smt2020" / "seed_registry.json"
        return cls.load(path)

    @classmethod
    def load(cls, path: Path) -> SeedRegistry:
        body = json.loads(Path(path).read_text(encoding="utf-8"))
        if body.get("schema") != SEED_REGISTRY_SCHEMA:
            raise ValueError(f"seed registry schema must be {SEED_REGISTRY_SCHEMA!r}")
        if tuple(body["dev_seeds"]) != DEV_SEEDS:
            raise ValueError("registry dev pool must be exactly seeds 1-5")
        exposed: set[int] = set()
        for entry in body["prior_exposure"]:
            exposed.update(entry["seeds"])
        if not set(HELD_OUT_SEEDS) <= exposed:
            raise ValueError(
                "registry prior_exposure must record seeds 9-13; "
                "the exposure record cannot be edited away"
            )
        return cls(
            dev_seeds=tuple(body["dev_seeds"]),
            registered_held_out=tuple(body["registered_held_out"]),
            prior_exposure=tuple(body["prior_exposure"]),
            uses=tuple(body["uses"]),
            schema=body["schema"],
        )

    def save(self, path: Path) -> None:
        body = {
            "schema": self.schema,
            "dev_seeds": list(self.dev_seeds),
            "registered_held_out": list(self.registered_held_out),
            "prior_exposure": list(self.prior_exposure),
            "uses": list(self.uses),
        }
        Path(path).write_text(
            json.dumps(body, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )

    @property
    def exposed_seeds(self) -> set[int]:
        seeds: set[int] = set()
        for entry in self.prior_exposure:
            seeds.update(entry["seeds"])
        return seeds

    @property
    def spent_seeds(self) -> set[int]:
        seeds: set[int] = set()
        for entry in self.uses:
            seeds.update(entry["seeds"])
        return seeds

    def fresh_held_out_seeds(self) -> tuple[int, ...]:
        spent = self.spent_seeds
        return tuple(s for s in self.registered_held_out if s not in spent)

    def next_held_out_block(self, count: int) -> tuple[int, ...]:
        """The next allocatable block: contiguous, above all known seeds."""
        known = (
            set(self.dev_seeds)
            | self.exposed_seeds
            | set(self.registered_held_out)
            | self.spent_seeds
        )
        start = max(known) + 1 if known else 1
        return tuple(range(start, start + count))

    def register_held_out(self, seeds: tuple[int, ...]) -> None:
        expected = self.next_held_out_block(len(seeds))
        if tuple(seeds) != expected:
            raise ValueError(
                f"held-out seeds are allocated as the next contiguous "
                f"block {expected}, not chosen freely (got {tuple(seeds)})"
            )
        self.registered_held_out = (*self.registered_held_out, *seeds)

    def record_use(
        self,
        claim_id: str,
        prereg_hash: str,
        seeds: tuple[int, ...],
        *,
        used_at: str,
    ) -> None:
        """Reserve held-out seeds for a claim, at registration time.

        Called before the held-out run; the seeds stay spent even if
        the claim is later abandoned (``mark_outcome`` records that).
        """
        if not claim_id.strip():
            raise ValueError("claim_id must be non-empty")
        if any(u["claim_id"] == claim_id for u in self.uses):
            raise ValueError(
                f"claim {claim_id!r} already recorded a held-out use; one use per claim cycle"
            )
        if not _HASH_RE.match(prereg_hash):
            raise ValueError("prereg_hash must be 'sha256:<64 hex>'")
        if not seeds:
            raise ValueError("held-out use must reserve at least one seed")
        if not str(used_at).strip():
            raise ValueError("used_at must be non-empty")
        if len(set(seeds)) != len(seeds):
            raise ValueError("duplicate seeds in use record")
        for seed in seeds:
            if seed in self.dev_seeds:
                raise ValueError(f"seed {seed} is in the dev pool")
            if seed in self.exposed_seeds:
                raise ValueError(
                    f"seed {seed} was exposed by prior studies and cannot serve as fresh held-out"
                )
            if seed in self.spent_seeds:
                raise ValueError(f"seed {seed} already used by another claim cycle")
            if seed not in self.registered_held_out:
                raise ValueError(f"seed {seed} is not registered as held-out")
        self.uses = (
            *self.uses,
            {
                "claim_id": claim_id,
                "prereg_hash": prereg_hash,
                "seeds": list(seeds),
                "used_at": used_at,
                "status": "reserved",
            },
        )

    def mark_outcome(self, claim_id: str, status: str) -> None:
        if status not in ("completed", "negative", "abandoned"):
            raise ValueError(f"unknown outcome status {status!r}")
        for entry in self.uses:
            if entry["claim_id"] == claim_id:
                if entry.get("status") != "reserved":
                    raise ValueError(
                        f"held-out use for claim {claim_id!r} is already "
                        f"{entry.get('status')!r}; outcome status is terminal"
                    )
                entry["status"] = status
                return
        raise ValueError(f"no held-out use recorded for claim {claim_id!r}")


@dataclass(frozen=True)
class ExperimentResult:
    """Paired result record bound to a pre-registration (§8.2, §8.6).

    Rows are keyed by arm name: the candidate arm, the reference arm,
    and one row set per baseline policy (arm name = policy name).
    Each row: {seed, arm, metrics{...}, dispatch_p50_ms,
    dispatch_p95_ms, sim_s}.
    """

    claim_id: str
    prereg_hash: str
    code_sha: str
    candidate_pack_hash: str
    reference_pack_hash: str
    data_hash: str
    rows: tuple[dict[str, Any], ...]
    generated_at: str
    environment: str
    outcome: str  # "completed" | "negative" | "aborted"
    schema: str = RESULT_SCHEMA

    def body(self) -> dict[str, Any]:
        return asdict(self)

    def content_hash(self) -> str:
        return content_hash(_normalize(self.body()))

    def to_json(self) -> str:
        return canonical_json(self.body())

    @classmethod
    def from_json(cls, text: str) -> ExperimentResult:
        body = json.loads(text)
        body["rows"] = tuple(body["rows"])
        return cls(**body)


def _paired_diffs(
    prereg: Preregistration,
    by_key: dict[tuple[int, str], dict[str, Any]],
    metric: MetricSpec,
) -> list[float]:
    diffs = []
    for seed in prereg.held_out_seeds:
        cand = by_key[(seed, prereg.candidate_arm.name)]
        ref = by_key[(seed, prereg.reference_arm.name)]
        diffs.append(float(cand["metrics"][metric.name]) - float(ref["metrics"][metric.name]))
    return diffs


def evaluate(
    prereg: Preregistration,
    result: ExperimentResult,
    registry: SeedRegistry | None = None,
) -> dict[str, Any]:
    """Apply the registered verdict rule; refuse unbound results."""
    report = prereg.validate()
    if report.errors:
        raise ValueError("pre-registration does not validate: " + "; ".join(report.errors))
    if result.schema != RESULT_SCHEMA:
        raise ValueError(f"result schema must be {RESULT_SCHEMA!r}")
    if result.prereg_hash != prereg.content_hash():
        raise ValueError(
            "result prereg_hash does not match the pre-registration "
            "record (tampered or wrong claim)"
        )
    if result.claim_id != prereg.claim_id:
        raise ValueError("result claim_id does not match preregistration")
    if result.code_sha != prereg.code_sha:
        raise ValueError("result code_sha does not match preregistration")
    if result.candidate_pack_hash != prereg.candidate_arm.pack_hash:
        raise ValueError("result candidate_pack_hash does not match the arm")
    if result.reference_pack_hash != prereg.reference_arm.pack_hash:
        raise ValueError("result reference_pack_hash does not match the arm")
    if result.data_hash != prereg.data_hash:
        raise ValueError("result data_hash does not match preregistration")
    if result.outcome not in ("completed", "negative", "aborted"):
        raise ValueError(f"unknown outcome {result.outcome!r}")

    if registry is not None:
        uses = [u for u in registry.uses if u["claim_id"] == prereg.claim_id]
        if len(uses) != 1:
            raise ValueError(
                "registry has no held-out use recorded for this claim; "
                "seeds must be reserved at registration time"
            )
        use = uses[0]
        if use["prereg_hash"] != prereg.content_hash():
            raise ValueError("registry use prereg_hash does not match")
        if set(use["seeds"]) != set(prereg.held_out_seeds):
            raise ValueError("registry use seeds do not equal the registered held-out seed set")
        if set(prereg.held_out_seeds) & registry.exposed_seeds:
            raise ValueError("held-out seeds include prior-exposed seeds")

    arms = (
        prereg.candidate_arm.name,
        prereg.reference_arm.name,
        *prereg.baseline_policies,
    )
    by_key: dict[tuple[int, str], dict[str, Any]] = {}
    for row in result.rows:
        if row["arm"] not in arms or row["seed"] not in prereg.held_out_seeds:
            raise ValueError(f"result row for unregistered arm/seed {row['arm']!r}/{row['seed']!r}")
        key = (row["seed"], row["arm"])
        if key in by_key:
            raise ValueError(f"duplicate result row for seed/arm {key}")
        by_key[key] = row
    metric_names = [m.name for m in prereg.metrics]
    for arm in arms:
        for seed in prereg.held_out_seeds:
            found = by_key.get((seed, arm))
            if found is None:
                raise ValueError(
                    f"result is missing row for arm {arm!r} seed {seed} "
                    "(§8.5 same-table, every arm on every held-out seed)"
                )
            for name in metric_names:
                value = found.get("metrics", {}).get(name)
                if (
                    isinstance(value, bool)
                    or not isinstance(value, (int, float))
                    or not math.isfinite(float(value))
                ):
                    raise ValueError(
                        f"row arm {arm!r} seed {seed} lacks a finite numeric metric {name!r}"
                    )
                if name == "on_time_pct" and not 0.0 <= float(value) <= 100.0:
                    raise ValueError(
                        f"row arm {arm!r} seed {seed}: on_time_pct {value} outside [0, 100]"
                    )
                if name.endswith(("_violations", "_routes", "_overlaps")) and (float(value) < 0):
                    raise ValueError(f"row arm {arm!r} seed {seed}: {name} is negative")
            for name in ("dispatch_p50_ms", "dispatch_p95_ms", "sim_s"):
                if name not in found:
                    raise ValueError(
                        f"row arm {arm!r} seed {seed} lacks compute field {name!r} (§8.8)"
                    )

    primary = prereg.primary_metric
    assert primary is not None  # validated above
    mean, lo, hi = paired_ci(_paired_diffs(prereg, by_key, primary))
    # The CI must lie entirely on the favourable side: for a
    # lower-is-better metric that is hi < 0, not lo.
    favourable = lo if primary.direction == "higher" else -hi
    signed_mean = mean if primary.direction == "higher" else -mean
    primary_supported = favourable > 0 and signed_mean >= prereg.min_effect

    guardrails: dict[str, Any] = {}
    guardrail_failed = False
    for metric in prereg.metrics:
        if metric.role != "guardrail":
            continue
        g_mean, g_lo, g_hi = paired_ci(_paired_diffs(prereg, by_key, metric))
        # Entirely on the worse side: higher-is-better hi < 0,
        # lower-is-better lo > 0.
        worse = g_hi < 0 if metric.direction == "higher" else g_lo > 0
        guardrail_failed = guardrail_failed or worse
        guardrails[metric.name] = {
            "mean_diff": g_mean,
            "ci95": [g_lo, g_hi],
            "significantly_worse": worse,
        }

    reported: dict[str, Any] = {}
    for metric in prereg.metrics:
        if metric.role != "reported":
            continue
        r_mean, r_lo, r_hi = paired_ci(_paired_diffs(prereg, by_key, metric))
        reported[metric.name] = {"mean_diff": r_mean, "ci95": [r_lo, r_hi]}

    if result.outcome == "aborted":
        verdict = "aborted"
    elif guardrail_failed:
        verdict = "guardrail_failed"
    elif primary_supported:
        verdict = "supported"
    else:
        verdict = "not_detected"

    compute: dict[str, Any] = {}
    for arm in arms:
        rows = [by_key[(seed, arm)] for seed in prereg.held_out_seeds]
        compute[arm] = {
            "dispatch_p50_ms": [r["dispatch_p50_ms"] for r in rows],
            "dispatch_p95_ms": [r["dispatch_p95_ms"] for r in rows],
            "sim_s": [r["sim_s"] for r in rows],
        }

    return {
        "schema": RESULT_SCHEMA,
        "claim_id": prereg.claim_id,
        "prereg_hash": prereg.content_hash(),
        "outcome": result.outcome,
        "verdict": verdict,
        "primary": {
            "metric": primary.name,
            "mean_diff": mean,
            "ci95": [lo, hi],
            "min_effect": prereg.min_effect,
            "candidate_arm": prereg.candidate_arm.name,
            "reference_arm": prereg.reference_arm.name,
            "seeds": list(prereg.held_out_seeds),
        },
        "arm_primary_means": {
            arm: sum(
                float(by_key[(seed, arm)]["metrics"][primary.name])
                for seed in prereg.held_out_seeds
            )
            / len(prereg.held_out_seeds)
            for arm in arms
        },
        "guardrails": guardrails,
        "reported": reported,
        "compute": compute,
        "warnings": report.warnings,
    }

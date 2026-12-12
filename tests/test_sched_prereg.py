"""Contract tests for S4 pre-registration + held-out seed registry.

Issue #170 §7 S4 / §8 evaluation protocol. These tests pin the contract
before any claim experiment runs: a pre-registration record validates,
hashes and detects tampering; held-out seeds are single-use per claim
cycle and reuse is refused mechanically; paired-difference CIs match
hand-computed values; a result record binds back to its
pre-registration and the verdict follows the registered rule.
"""

from __future__ import annotations

import json
import math
from dataclasses import replace
from pathlib import Path

import pytest

from resilimes.smt.prereg import (
    DEV_SEEDS,
    HELD_OUT_SEEDS,
    Arm,
    ExperimentResult,
    MetricSpec,
    Preregistration,
    SeedRegistry,
    evaluate,
    paired_ci,
)

PACK_HASH = "sha256:" + "a" * 64
CAND_HASH = "sha256:" + "b" * 64


def make_prereg(**overrides) -> Preregistration:
    base = dict(
        claim_id="s5-release-conwip",
        title="CONWIP release cap improves on-time rate",
        hypothesis="Capping releases at the bottleneck buffer raises "
        "48h on-time rate by at least 6pp on held-out seeds.",
        change_summary="release_control: passthrough -> conwip cap 40",
        candidate_arm=Arm("conwip", "resilimes", "params/v1", CAND_HASH),
        reference_arm=Arm("passthrough", "resilimes", "params/v1", PACK_HASH),
        baseline_policies=("fifo", "edd", "cr", "smt_rule"),
        code_sha="b7a5d2354a3864ff860921a737759a91e0809808",
        dataset_id="smt2020",
        data_hash="sha256:" + "9" * 64,
        horizon_sec=48 * 3600.0,
        warmup_sec=0.0,
        lot_set="published dues in 48h window (56 lots/seed)",
        stat_window="dues in (0, 48h], no warmup exclusion",
        dev_seeds=DEV_SEEDS,
        held_out_seeds=(14, 15, 16, 17, 18),
        metrics=(
            MetricSpec("on_time_pct", "primary", "higher", "pp"),
            MetricSpec("qtime_violations", "guardrail", "lower", "count"),
            MetricSpec("weighted_tardiness_min", "reported", "lower", "min"),
            MetricSpec("completed_routes", "reported", "higher", "count"),
            MetricSpec("cycle_time_h", "reported", "lower", "h"),
        ),
        min_effect=6.0,
        compute_budget="5 held-out seeds x 6 arms, same engine, "
        "dispatch p50/p95 + sim wall time reported per arm",
        reproduction_tolerance="per-seed metrics identical on clean "
        "checkout (seed-determined engine)",
        registered_by="delinjiang123",
        approved_by="Toygaolingxiao",
        registered_at="2026-12-12T02:00:00+09:00",
    )
    base.update(overrides)
    return Preregistration(**base)


# --- pre-registration record -------------------------------------------


def test_valid_preregistration_has_no_errors_or_warnings():
    report = make_prereg().validate()
    assert report.errors == []
    assert report.warnings == []


def test_preregistration_hash_is_stable_and_tamper_evident():
    prereg = make_prereg()
    assert prereg.content_hash() == make_prereg().content_hash()
    assert prereg.content_hash().startswith("sha256:")
    tampered = replace(prereg, min_effect=3.0)
    assert tampered.content_hash() != prereg.content_hash()
    body = prereg.body()
    body["min_effect"] = 3.0
    assert Preregistration.hash_body(body) != prereg.content_hash()


def test_preregistration_round_trips_through_json():
    prereg = make_prereg()
    restored = Preregistration.from_json(prereg.to_json())
    assert restored == prereg
    assert restored.content_hash() == prereg.content_hash()


def test_missing_strong_baseline_is_an_error():
    report = make_prereg(baseline_policies=("fifo", "edd")).validate()
    assert any("smt_rule" in e for e in report.errors)


def test_seed_pool_discipline_is_enforced():
    # dev seed outside the dev pool
    report = make_prereg(dev_seeds=(1, 2, 9)).validate()
    assert any("dev" in e for e in report.errors)
    # held-out seed inside the dev pool
    report = make_prereg(held_out_seeds=(5, 14, 15)).validate()
    assert any("held-out" in e or "held_out" in e for e in report.errors)
    # overlap between the two sets
    report = make_prereg(dev_seeds=(1, 2), held_out_seeds=(2, 14)).validate()
    assert report.errors
    # no held-out seeds at all: a claim cannot be registered
    report = make_prereg(held_out_seeds=()).validate()
    assert report.errors


def test_unfalsifiable_min_effect_is_an_error_below_noise_floor():
    # 56 due lots/seed: <3pp is unfalsifiable on this book (error),
    # 3-5.9pp is inside the 5-seed 95% CI half-width (warning).
    report = make_prereg(min_effect=2.0).validate()
    assert any("unfalsifiable" in e for e in report.errors)
    report = make_prereg(min_effect=4.0).validate()
    assert report.errors == []
    assert any("noise" in w for w in report.warnings)


def test_non_48h_on_time_claim_warns_noise_floor_unchecked():
    # The unfalsifiable gate is calibrated for 48h/56 due lots only; a
    # shorter horizon must not silently bypass it (GDPO 24h claim).
    report = make_prereg(horizon_sec=24 * 3600.0, min_effect=6.0).validate()
    assert report.ok, report.errors
    assert any("noise floor is calibrated only" in w for w in report.warnings)
    report48 = make_prereg(min_effect=6.0).validate()
    assert not any("noise floor is calibrated only" in w for w in report48.warnings)


def test_exactly_one_primary_metric_and_qtime_guardrail_required():
    report = make_prereg(
        metrics=(MetricSpec("on_time_pct", "reported", "higher", "pp"),)
    ).validate()
    assert any("primary" in e for e in report.errors)
    report = make_prereg(
        metrics=(
            MetricSpec("on_time_pct", "primary", "higher", "pp"),
            MetricSpec("completed_routes", "guardrail", "higher", "count"),
        )
    ).validate()
    assert any("qtime_violations" in e for e in report.errors)


def test_version_binding_fields_are_checked():
    report = make_prereg(candidate_arm=Arm("conwip", "resilimes", "params/v1", "bad")).validate()
    assert any("candidate_arm.pack_hash" in e for e in report.errors)
    report = make_prereg(code_sha="").validate()
    assert any("code_sha" in e for e in report.errors)


# --- seed registry ------------------------------------------------------


def test_registry_ships_with_prior_exposure_recorded():
    registry = SeedRegistry.load_default()
    assert registry.dev_seeds == DEV_SEEDS
    # 9-13 were run and published by pre-S4 studies; the registry must
    # not present them as fresh.
    assert set(HELD_OUT_SEEDS) <= registry.exposed_seeds
    assert registry.fresh_held_out_seeds() == ()


def test_held_out_reuse_is_refused_mechanically(tmp_path: Path):
    registry = SeedRegistry.fresh()
    registry.register_held_out((14, 15, 16, 17, 18))
    registry.record_use(
        "claim-a", "sha256:" + "c" * 64, (14, 15, 16, 17, 18), used_at="2026-12-20T00:00:00+09:00"
    )
    # another claim cycle cannot reuse any of them
    with pytest.raises(ValueError, match="already used"):
        registry.record_use(
            "claim-b", "sha256:" + "d" * 64, (18, 19), used_at="2026-12-21T00:00:00+09:00"
        )
    # the same claim cannot record twice either
    with pytest.raises(ValueError):
        registry.record_use(
            "claim-a", "sha256:" + "c" * 64, (14,), used_at="2026-12-21T00:00:00+09:00"
        )
    # unregistered / dev / exposed seeds are refused
    with pytest.raises(ValueError):
        registry.record_use(
            "claim-c", "sha256:" + "e" * 64, (99,), used_at="2026-12-21T00:00:00+09:00"
        )
    with pytest.raises(ValueError):
        registry.record_use(
            "claim-c", "sha256:" + "e" * 64, (3,), used_at="2026-12-21T00:00:00+09:00"
        )
    with pytest.raises(ValueError):
        registry.record_use(
            "claim-c", "sha256:" + "e" * 64, (9,), used_at="2026-12-21T00:00:00+09:00"
        )
    # persistence round trip keeps the ledger
    path = tmp_path / "seed_registry.json"
    registry.save(path)
    restored = SeedRegistry.load(path)
    assert restored.spent_seeds == registry.spent_seeds
    assert restored.uses == registry.uses


def test_register_held_out_allocates_next_contiguous_block_only():
    registry = SeedRegistry.fresh()
    assert registry.next_held_out_block(5) == (14, 15, 16, 17, 18)
    with pytest.raises(ValueError):
        registry.register_held_out((3, 20))  # dev pool / cherry-picked
    with pytest.raises(ValueError):
        registry.register_held_out((9, 10, 11, 12, 13))  # prior exposure
    with pytest.raises(ValueError):
        registry.register_held_out((20, 21, 22, 23, 24))  # skipped block
    registry.register_held_out((14, 15, 16, 17, 18))
    assert registry.next_held_out_block(5) == (19, 20, 21, 22, 23)
    with pytest.raises(ValueError):
        registry.register_held_out((15, 16))  # duplicate / wrong block


def test_abandoned_claim_keeps_seeds_spent_and_visible():
    registry = SeedRegistry.fresh()
    registry.register_held_out((14, 15, 16, 17, 18))
    registry.record_use(
        "claim-x",
        "sha256:" + "c" * 64,
        (14, 15, 16, 17, 18),
        used_at="2026-12-20T00:00:00+09:00",
    )
    registry.mark_outcome("claim-x", "abandoned")
    assert registry.spent_seeds == {14, 15, 16, 17, 18}
    assert registry.uses[0]["status"] == "abandoned"
    with pytest.raises(ValueError):
        registry.mark_outcome("nope", "completed")


# --- paired CI ----------------------------------------------------------


def test_paired_ci_matches_hand_computed_values():
    # diffs 1..5: mean 3, sd sqrt(2.5), se sqrt(0.5), t(4, .975)=2.776
    mean, lo, hi = paired_ci([1.0, 2.0, 3.0, 4.0, 5.0])
    half = 2.776 * math.sqrt(0.5)
    assert mean == pytest.approx(3.0)
    assert lo == pytest.approx(3.0 - half, abs=1e-9)
    assert hi == pytest.approx(3.0 + half, abs=1e-9)


def test_paired_ci_degenerate_inputs():
    assert paired_ci([2.0, 2.0, 2.0]) == (2.0, 2.0, 2.0)
    with pytest.raises(ValueError):
        paired_ci([1.0])
    with pytest.raises(ValueError):
        paired_ci([])


# --- result record + verdict -------------------------------------------


def make_result(
    prereg: Preregistration, *, on_time_gain: float, qtime_delta: int = 0
) -> ExperimentResult:
    rows = []
    arms = (
        prereg.candidate_arm.name,
        prereg.reference_arm.name,
        *prereg.baseline_policies,
    )
    for seed in prereg.held_out_seeds:
        for arm in arms:
            gain = on_time_gain if arm == prereg.candidate_arm.name else 0.0
            qdelta = qtime_delta if arm == prereg.candidate_arm.name else 0
            rows.append(
                {
                    "seed": seed,
                    "arm": arm,
                    "metrics": {
                        "on_time_pct": 40.0 + gain,
                        "qtime_violations": 30 + qdelta,
                        "weighted_tardiness_min": 20000.0,
                        "completed_routes": 85,
                        "cycle_time_h": 29.0,
                    },
                    "dispatch_p50_ms": 1.0,
                    "dispatch_p95_ms": 3.0,
                    "sim_s": 12.0,
                }
            )
    return ExperimentResult(
        claim_id=prereg.claim_id,
        prereg_hash=prereg.content_hash(),
        code_sha=prereg.code_sha,
        candidate_pack_hash=prereg.candidate_arm.pack_hash,
        reference_pack_hash=prereg.reference_arm.pack_hash,
        data_hash=prereg.data_hash,
        rows=tuple(rows),
        generated_at="2026-12-20T00:00:00+09:00",
        environment="ci-linux-py312",
        outcome="completed",
    )


def test_verdict_supported_when_ci_clears_zero_and_min_effect():
    prereg = make_prereg()
    verdict = evaluate(prereg, make_result(prereg, on_time_gain=8.0))
    assert verdict["verdict"] == "supported"
    assert verdict["primary"]["mean_diff"] == pytest.approx(8.0)
    assert verdict["primary"]["ci95"][0] > 0


def test_verdict_not_detected_when_ci_contains_zero():
    prereg = make_prereg()
    result = make_result(prereg, on_time_gain=0.0)
    # add per-seed jitter so the CI has width and contains 0
    rows = []
    for row in result.rows:
        row = dict(row)
        if row["arm"] == prereg.candidate_arm.name:
            row["metrics"] = dict(row["metrics"])
            row["metrics"]["on_time_pct"] += (row["seed"] % 3) - 1
        rows.append(row)
    result = replace(result, rows=tuple(rows))
    verdict = evaluate(prereg, result)
    assert verdict["verdict"] == "not_detected"


def test_verdict_guardrail_failure_overrides_primary_win():
    prereg = make_prereg()
    verdict = evaluate(prereg, make_result(prereg, on_time_gain=8.0, qtime_delta=5))
    assert verdict["verdict"] == "guardrail_failed"


def test_result_must_bind_to_preregistration():
    prereg = make_prereg()
    result = replace(make_result(prereg, on_time_gain=8.0), prereg_hash="sha256:" + "f" * 64)
    with pytest.raises(ValueError, match="prereg"):
        evaluate(prereg, result)
    # a missing baseline policy row is a binding failure, not a verdict
    result = make_result(prereg, on_time_gain=8.0)
    rows = tuple(r for r in result.rows if r["arm"] != "fifo")
    with pytest.raises(ValueError, match="fifo"):
        evaluate(prereg, replace(result, rows=rows))


def test_result_round_trips_and_negative_outcome_is_archivable():
    prereg = make_prereg()
    result = replace(make_result(prereg, on_time_gain=-8.0), outcome="negative")
    restored = ExperimentResult.from_json(result.to_json())
    assert restored == result
    verdict = evaluate(prereg, restored)
    assert verdict["verdict"] == "not_detected"
    assert verdict["outcome"] == "negative"
    json.loads(result.to_json())  # strict JSON


def test_evaluate_checks_code_and_pack_binding_and_outcome():
    prereg = make_prereg()
    result = make_result(prereg, on_time_gain=8.0)
    with pytest.raises(ValueError, match="code_sha"):
        evaluate(prereg, replace(result, code_sha="0" * 40))
    with pytest.raises(ValueError, match="candidate_pack_hash"):
        evaluate(prereg, replace(result, candidate_pack_hash=PACK_HASH))
    with pytest.raises(ValueError, match="data_hash"):
        evaluate(prereg, replace(result, data_hash="sha256:" + "8" * 64))
    verdict = evaluate(prereg, replace(result, outcome="aborted"))
    assert verdict["verdict"] == "aborted"


def test_registration_rejects_unknown_metric_policy_and_few_seeds():
    report = make_prereg(
        metrics=(
            MetricSpec("on_time_pct", "primary", "higher", "pp"),
            MetricSpec("qtime_violations", "guardrail", "lower", "count"),
            MetricSpec("cycle_p95_h", "reported", "lower", "h"),
        )
    ).validate()
    assert any("cycle_p95_h" in e for e in report.errors)
    report = make_prereg(candidate_arm=Arm("conwip", "magic", "params/v1", CAND_HASH)).validate()
    assert any("magic" in e for e in report.errors)
    report = make_prereg(held_out_seeds=(14, 15, 16)).validate()
    assert any("at least 5" in e for e in report.errors)


def _jittered_result(prereg, cand_values, metric="on_time_pct"):
    result = make_result(prereg, on_time_gain=0.0)
    rows = []
    seeds = list(prereg.held_out_seeds)
    for row in result.rows:
        row = dict(row)
        row["metrics"] = dict(row["metrics"])
        if row["arm"] == prereg.candidate_arm.name:
            row["metrics"][metric] = cand_values[seeds.index(row["seed"])]
        rows.append(row)
    return replace(result, rows=tuple(rows))


def test_lower_primary_ci_crossing_zero_is_not_supported():
    # Primary is weighted_tardiness (lower). Candidate diffs straddle
    # zero with a favourable mean: must be not_detected, not supported.
    prereg = make_prereg(
        metrics=(
            MetricSpec("weighted_tardiness_min", "primary", "lower", "min"),
            MetricSpec("qtime_violations", "guardrail", "lower", "count"),
        ),
        min_effect=100.0,
    )
    result = _jittered_result(
        prereg,
        [19000.0, 21000.0, 19500.0, 20500.0, 19000.0],
        metric="weighted_tardiness_min",
    )
    assert evaluate(prereg, result)["verdict"] == "not_detected"
    # Entirely below the reference: supported.
    result = _jittered_result(
        prereg,
        [18000.0, 18500.0, 18200.0, 18800.0, 18100.0],
        metric="weighted_tardiness_min",
    )
    assert evaluate(prereg, result)["verdict"] == "supported"


def test_guardrail_jitter_around_zero_does_not_fail():
    # qtime diffs [+1,-1,0,0,0]: no change, CI straddles zero.
    prereg = make_prereg()
    result = _jittered_result(prereg, [31, 29, 30, 30, 30], metric="qtime_violations")
    rows = []
    for row in result.rows:
        row = dict(row)
        row["metrics"] = dict(row["metrics"])
        if row["arm"] == prereg.candidate_arm.name:
            row["metrics"]["on_time_pct"] = 48.0
        rows.append(row)
    verdict = evaluate(prereg, replace(result, rows=tuple(rows)))
    assert verdict["verdict"] == "supported"
    assert verdict["guardrails"]["qtime_violations"]["significantly_worse"] is False


def test_metric_direction_cannot_be_redeclared():
    report = make_prereg(
        metrics=(
            MetricSpec("on_time_pct", "primary", "higher", "pp"),
            MetricSpec("qtime_violations", "guardrail", "higher", "count"),
        )
    ).validate()
    assert any("canonically" in e for e in report.errors)


def test_evaluate_binds_to_seed_registry():
    prereg = make_prereg()
    result = make_result(prereg, on_time_gain=8.0)
    registry = SeedRegistry.fresh()
    with pytest.raises(ValueError, match="registry"):
        evaluate(prereg, result, registry)
    registry.register_held_out((14, 15, 16, 17, 18))
    registry.record_use(
        prereg.claim_id,
        prereg.content_hash(),
        prereg.held_out_seeds,
        used_at="2026-12-12T02:00:00+09:00",
    )
    assert evaluate(prereg, result, registry)["verdict"] == "supported"


def test_registry_load_refuses_edited_away_exposure(tmp_path):
    registry = SeedRegistry.fresh()
    path = tmp_path / "seed_registry.json"
    registry.save(path)
    body = json.loads(path.read_text())
    body["prior_exposure"] = []
    path.write_text(json.dumps(body))
    with pytest.raises(ValueError, match="prior_exposure"):
        SeedRegistry.load(path)
    body = json.loads(path.read_text())
    body["prior_exposure"] = [{"seeds": [9, 10, 11, 12, 13], "source": "x", "claim_cycle": None}]
    body["dev_seeds"] = []
    path.write_text(json.dumps(body))
    with pytest.raises(ValueError, match="dev pool"):
        SeedRegistry.load(path)


def test_result_values_must_be_numeric_and_in_range():
    prereg = make_prereg()
    result = _jittered_result(prereg, [148.0] * 5)
    with pytest.raises(ValueError, match="outside"):
        evaluate(prereg, result)
    result = _jittered_result(prereg, ["48.0"] * 5)
    with pytest.raises(ValueError, match="numeric"):
        evaluate(prereg, result)


def test_aa_arms_cannot_register_as_a_claim():
    report = make_prereg(
        candidate_arm=Arm("candidate", "resilimes", "params/v1", PACK_HASH),
        reference_arm=Arm("reference", "resilimes", "params/v1", PACK_HASH),
    ).validate()
    assert any("A/A" in e for e in report.errors)


def test_context_metrics_cannot_be_primary_or_guardrail():
    report = make_prereg(
        metrics=(
            MetricSpec("due_in_horizon", "primary", "higher", "lots"),
            MetricSpec("qtime_violations", "guardrail", "lower", "count"),
        )
    ).validate()
    assert any("context field" in e for e in report.errors)


def test_registry_use_must_reserve_seeds_and_outcome_is_terminal():
    registry = SeedRegistry.fresh()
    registry.register_held_out((14, 15, 16, 17, 18))
    with pytest.raises(ValueError, match="at least one seed"):
        registry.record_use("claim-a", "sha256:" + "b" * 64, (), used_at="now")
    registry.record_use(
        "claim-a",
        "sha256:" + "b" * 64,
        (14, 15, 16, 17, 18),
        used_at="2026-12-12T02:00:00+09:00",
    )
    registry.mark_outcome("claim-a", "completed")
    with pytest.raises(ValueError, match="terminal"):
        registry.mark_outcome("claim-a", "abandoned")

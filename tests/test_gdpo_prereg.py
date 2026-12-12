"""The GDPO claim is registered before any held-out run."""

from __future__ import annotations

import hashlib
from pathlib import Path

from resilimes.smt.prereg import ExperimentResult, Preregistration, SeedRegistry, evaluate

ROOT = Path(__file__).resolve().parents[1]


def test_gdpo_claim_validates_and_reserves_the_next_block() -> None:
    claim = Preregistration.from_json(
        (ROOT / "docs/prereg/gdpo-dispatch-24h.prereg.json").read_text(encoding="utf-8")
    )
    report = claim.validate()
    assert report.ok, report.errors
    assert claim.held_out_seeds == (14, 15, 16, 17, 18)
    assert claim.dev_seeds == (3, 4, 5)
    registry = SeedRegistry.load_default()
    use = next(item for item in registry.uses if item["claim_id"] == claim.claim_id)
    assert use["status"] == "negative"
    assert use["prereg_hash"] == claim.content_hash()
    assert tuple(use["seeds"]) == claim.held_out_seeds
    result = ExperimentResult.from_json(
        (ROOT / "docs/prereg/gdpo-dispatch-24h.result.json").read_text(encoding="utf-8")
    )
    verdict = evaluate(claim, result, registry)
    assert verdict["verdict"] == "guardrail_failed"
    assert verdict["primary"]["mean_diff"] < 0
    for name in ("gdpo_policy.pt", "ppo_policy.pt"):
        assert (ROOT / "data/optimize" / name).stat().st_size < 5_000_000


def test_gdpo_checkpoint_bytes_match_the_registered_pack_hash() -> None:
    claim = Preregistration.from_json(
        (ROOT / "docs/prereg/gdpo-dispatch-24h.prereg.json").read_text(encoding="utf-8")
    )
    digest = hashlib.sha256((ROOT / "data/optimize/gdpo_policy.pt").read_bytes()).hexdigest()
    assert claim.candidate_arm.pack_hash == f"sha256:{digest}"

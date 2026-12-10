"""ParameterPack v1 contract tests (Issue #170 §3.1 / S1).

Contract first: these tests pin the pack before the implementation lands.
- Default pack fields equal the live module constants, field by field.
- Any field change changes the content hash; same values hash the same.
- Env overrides (FIX1 / FREEZE) land in the effective pack and its hash,
  and only at pack construction: an explicitly passed pack is not re-read
  from env.
- RunResult carries params_id / params_hash; benchmark provenance too.
- Behaviour identity: an explicitly built default pack runs identically to
  the ambient default; a changed candidate_cap visibly drives dispatch.
"""

from __future__ import annotations

from dataclasses import FrozenInstanceError, asdict

import pytest

from resilimes.dispatch.constants import HQ_FALLBACK_SEC, SLACK_CANDIDATE_SEC
from resilimes.smt import benchmark_lock
from resilimes.smt.fab import LOOKAHEAD, WIP_FLOOR, WIP_PER_TOOL, Fab, load_fab
from resilimes.smt.freeze import DEFAULT_FREEZE_LOTS, DEFAULT_FREEZE_SEC, FreezeConfig
from resilimes.smt.simulate import (
    DEFAULT_R2_FIXES,
    REPLAN_SEC,
    RunResult,
    pm_windows,
    run_policy,
    sample_downs,
)

PACK_ENV = (
    "RESILIMES_QTIME_FIX1",
    "RESILIMES_SCHED_FREEZE",
    "RESILIMES_FREEZE_LOTS",
    "RESILIMES_FREEZE_MIN",
    "RESILIMES_SCHED_TRACK",
    "RESILIMES_TICK_LOG",
    # Mode switches are not pack fields, but the pinned digests below are
    # ambient-plan values: they must not silently become strict_qtime values
    # when an earlier test in the process leaks the mode (pre-existing leak:
    # scripts/run_context_eval.py sets RESILIMES_SCHED_MODE at import).
    "RESILIMES_SCHED_MODE",
    "RESILIMES_HARD_QTIME",
    "RESILIMES_FAB_LAYOUT",
    "RESILIMES_GAP_LOG",
)


@pytest.fixture(autouse=True)
def _clean_pack_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in PACK_ENV:
        monkeypatch.delenv(name, raising=False)


@pytest.fixture(scope="module")
def fab() -> Fab:
    return load_fab()


def _small_run(fab: Fab, policy: str = "fifo", hours: float = 1.0, **kwargs: object) -> RunResult:
    horizon = hours * 3600.0
    return run_policy(
        fab,
        policy=policy,
        seed=1,
        horizon=horizon,
        downs=sample_downs(fab, 1, horizon),
        pm=pm_windows(fab, horizon),
        trace=False,
        **kwargs,  # type: ignore[arg-type]
    )


def test_default_pack_matches_live_constants() -> None:
    from resilimes.dispatch.params import default_pack

    pack = default_pack()
    assert pack.pack_id == "params/v1"
    assert pack.candidate_cap == LOOKAHEAD == 24
    assert pack.over_cap_limit == 8
    assert pack.slack_candidate_sec == SLACK_CANDIDATE_SEC == 7200.0
    assert pack.hq_fallback_sec == HQ_FALLBACK_SEC == 1800.0
    assert pack.wip_per_tool == WIP_PER_TOOL == 2
    assert pack.wip_floor == WIP_FLOOR == 8
    assert pack.r2_fixes == DEFAULT_R2_FIXES == (2, 3)
    assert pack.freeze_lots == DEFAULT_FREEZE_LOTS == 2
    assert pack.freeze_sec == DEFAULT_FREEZE_SEC == 1800.0
    assert pack.freeze_enabled is False
    assert pack.freeze_track is False
    assert pack.replan_sec == REPLAN_SEC == 300.0
    # S6 placeholders: registered in v1, not consumed yet.
    assert pack.bottleneck_load_threshold is None
    assert pack.rolling_plan is False
    assert pack.planned_families == ("litho",)


def test_content_hash_changes_on_any_field_and_is_order_free() -> None:
    from resilimes.dispatch.params import default_pack

    pack = default_pack()
    assert pack.content_hash().startswith("sha256:")
    assert len(pack.content_hash()) == len("sha256:") + 64
    # Same values, kwargs in a different order -> same hash.
    rebuilt = type(pack)(**dict(reversed(list(asdict(pack).items()))))
    assert rebuilt.content_hash() == pack.content_hash()
    # Every field moves the hash.
    for field_name, new_value in {
        "candidate_cap": 25,
        "over_cap_limit": 9,
        "slack_candidate_sec": 7201.0,
        "hq_fallback_sec": 1801.0,
        "wip_per_tool": 3,
        "wip_floor": 9,
        "r2_fixes": (1, 2, 3),
        "freeze_lots": 3,
        "freeze_sec": 1801.0,
        "freeze_enabled": True,
        "freeze_track": True,
        "replan_sec": 301.0,
        "bottleneck_load_threshold": 0.9,
        "rolling_plan": True,
        "planned_families": ("etch", "litho"),  # already sorted: normalization keeps it
    }.items():
        changed = pack.with_updates(**{field_name: new_value})
        assert changed.content_hash() != pack.content_hash(), field_name
        assert getattr(changed, field_name) == new_value
        assert getattr(pack, field_name) != new_value  # original untouched


def test_pack_is_frozen_and_with_updates_is_pure() -> None:
    from resilimes.dispatch.params import default_pack

    pack = default_pack()
    with pytest.raises(FrozenInstanceError):
        pack.candidate_cap = 99  # type: ignore[misc]
    same = pack.with_updates(candidate_cap=24)
    assert same.content_hash() == pack.content_hash()
    assert same == pack


def test_env_fix1_and_freeze_land_in_pack_and_hash(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from resilimes.dispatch.params import default_pack, pack_from_env

    monkeypatch.setenv("RESILIMES_QTIME_FIX1", "1")
    monkeypatch.setenv("RESILIMES_FREEZE_LOTS", "3")
    monkeypatch.setenv("RESILIMES_FREEZE_MIN", "45")
    monkeypatch.setenv("RESILIMES_SCHED_FREEZE", "1")
    monkeypatch.setenv("RESILIMES_SCHED_TRACK", "1")
    pack = pack_from_env()
    assert pack.r2_fixes == (1, 2, 3)
    assert pack.freeze_lots == 3
    assert pack.freeze_sec == 45 * 60.0
    assert pack.freeze_enabled is True
    assert pack.freeze_track is True
    assert pack.content_hash() != default_pack().content_hash()
    # FreezeConfig.from_env() still reads the same env the same way.
    cfg = FreezeConfig.from_env()
    assert cfg.max_lots == pack.freeze_lots
    assert cfg.max_sec == pack.freeze_sec
    assert cfg.enabled == pack.freeze_enabled
    assert cfg.track == pack.freeze_track


def test_pack_from_env_accepts_preread_freeze_config(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The single-read seam: make_sim reads the env once and hands it in."""
    from resilimes.dispatch.params import pack_from_env

    monkeypatch.setenv("RESILIMES_FREEZE_LOTS", "7")
    cfg = FreezeConfig(enabled=True, max_lots=7, max_sec=123.0, track=True)
    pack = pack_from_env(freeze_cfg=cfg)
    assert pack.freeze_lots == 7
    assert pack.freeze_sec == 123.0
    assert pack.freeze_enabled is True
    assert pack.freeze_track is True


def test_pack_from_env_fails_fast_on_illegal_freeze_env(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Illegal freeze env fails at pack construction, even for runs that
    never use the frozen zone (direct _Sim goes through pack_from_env)."""
    from resilimes.dispatch.params import pack_from_env

    monkeypatch.setenv("RESILIMES_FREEZE_LOTS", "abc")
    with pytest.raises(ValueError):
        pack_from_env()


def test_explicit_pack_is_not_overridden_by_env(monkeypatch: pytest.MonkeyPatch, fab: Fab) -> None:
    """An explicit pack wins over the environment on every pack field,
    including the freeze switch: SCHED_FREEZE=1 cannot turn the zone on
    under an explicit default pack (red-team probe scenario)."""
    from resilimes.dispatch.params import default_pack
    from resilimes.smt.simulate import make_sim

    monkeypatch.setenv("RESILIMES_FREEZE_LOTS", "9")
    monkeypatch.setenv("RESILIMES_SCHED_FREEZE", "1")
    monkeypatch.setenv("RESILIMES_QTIME_FIX1", "1")
    horizon = 3600.0
    sim = make_sim(
        fab,
        policy="fifo",
        seed=1,
        horizon=horizon,
        downs=sample_downs(fab, 1, horizon),
        pm=pm_windows(fab, horizon),
        params=default_pack(),
    )
    assert sim.params.freeze_lots == 2
    assert sim.params.freeze_sec == 1800.0
    assert sim.params.freeze_enabled is False
    assert sim.params.r2_fixes == (2, 3)
    assert sim.params.content_hash() == default_pack().content_hash()
    assert sim.fz is None


def test_explicit_freeze_derives_a_new_pack(fab: Fab) -> None:
    """An explicit FreezeConfig is a behaviour override like an explicit
    r2_fixes: its limits and switches land in the pack and move the hash."""
    from resilimes.dispatch.params import default_pack
    from resilimes.smt.simulate import make_sim

    horizon = 3600.0
    sim = make_sim(
        fab,
        policy="fifo",
        seed=1,
        horizon=horizon,
        downs=sample_downs(fab, 1, horizon),
        pm=pm_windows(fab, horizon),
        params=default_pack(),
        freeze=FreezeConfig(enabled=True, max_lots=9, max_sec=5400.0),
    )
    assert sim.params.freeze_lots == 9
    assert sim.params.freeze_sec == 5400.0
    assert sim.params.freeze_enabled is True
    assert sim.params.content_hash() != default_pack().content_hash()
    assert sim.fz is not None
    assert sim.fz.cfg.max_lots == 9
    assert sim.fz.cfg.max_sec == 5400.0


def test_explicit_freeze_with_default_values_does_not_derive(fab: Fab) -> None:
    """An explicit FreezeConfig equal to the pack changes nothing."""
    from resilimes.dispatch.params import default_pack
    from resilimes.smt.simulate import make_sim

    horizon = 3600.0
    sim = make_sim(
        fab,
        policy="fifo",
        seed=1,
        horizon=horizon,
        downs=sample_downs(fab, 1, horizon),
        pm=pm_windows(fab, horizon),
        params=default_pack(),
        freeze=FreezeConfig(),
    )
    assert sim.params.content_hash() == default_pack().content_hash()


def test_explicit_replan_sec_derives_a_new_pack(fab: Fab) -> None:
    from resilimes.dispatch.params import default_pack
    from resilimes.smt.simulate import make_sim

    horizon = 3600.0
    sim = make_sim(
        fab,
        policy="fifo",
        seed=1,
        horizon=horizon,
        downs=sample_downs(fab, 1, horizon),
        pm=pm_windows(fab, horizon),
        replan_sec=0.0,
    )
    assert sim.params.replan_sec == 0.0
    assert sim.replan_sec == 0.0
    assert sim.params.content_hash() != default_pack().content_hash()
    assert sim.params.pack_id == "params/v1"


def test_explicit_pack_replan_sec_is_not_overridden_by_default(fab: Fab) -> None:
    """An explicit pack's replan_sec survives when replan_sec is unset.

    Regression: make_sim's old default (REPLAN_SEC) used to be passed
    through and would have derived the pack back to 300 s.
    """
    from resilimes.dispatch.params import default_pack
    from resilimes.smt.simulate import make_sim

    horizon = 3600.0
    sim = make_sim(
        fab,
        policy="fifo",
        seed=1,
        horizon=horizon,
        downs=sample_downs(fab, 1, horizon),
        pm=pm_windows(fab, horizon),
        params=default_pack().with_updates(replan_sec=600.0),
    )
    assert sim.params.replan_sec == 600.0
    assert sim.replan_sec == 600.0


def test_run_result_carries_pack_identity(fab: Fab) -> None:
    from resilimes.dispatch.params import default_pack

    result = _small_run(fab)
    assert result.params_id == "params/v1"
    assert result.params_hash == default_pack().content_hash()


def test_run_result_carries_derived_pack_hash(fab: Fab) -> None:
    from resilimes.dispatch.params import default_pack

    result = _small_run(fab, replan_sec=0.0)
    derived = default_pack().with_updates(replan_sec=0.0)
    assert result.params_id == "params/v1"
    assert result.params_hash == derived.content_hash()
    assert result.params_hash != default_pack().content_hash()


def test_benchmark_provenance_carries_pack_hash() -> None:
    from resilimes.dispatch.params import default_pack

    prov = benchmark_lock.provenance()
    assert prov["params_id"] == "params/v1"
    assert prov["params_hash"] == default_pack().content_hash()


def test_explicit_default_pack_runs_identically_to_ambient(fab: Fab) -> None:
    """Behaviour identity, small-horizon variant of the golden check.

    The full 48 h x seeds 1-3 comparison runs against the archived
    pre-S1 baseline (hidden_files/sched-s1-golden-baseline.json); this
    test pins the same property at 3 h inside the suite.
    """
    from resilimes.dispatch.params import default_pack

    ambient = _small_run(fab, policy="resilimes", hours=3.0)
    explicit = _small_run(fab, policy="resilimes", hours=3.0, params=default_pack())
    keys = (
        "on_time_pct",
        "due_in_horizon",
        "already_late",
        "completed_routes",
        "weighted_tardiness_min",
        "cycle_time_h",
        "qtime_violations",
        "recleans",
    )
    for key in keys:
        assert getattr(ambient, key) == getattr(explicit, key), key
    assert ambient.params_hash == explicit.params_hash


def test_candidate_cap_drives_dispatch(fab: Fab) -> None:
    """A changed pack must change behaviour, not just ride along."""
    from resilimes.dispatch.params import default_pack

    wide = _small_run(fab, policy="fifo", hours=3.0, params=default_pack())
    narrow = _small_run(
        fab,
        policy="fifo",
        hours=3.0,
        params=default_pack().with_updates(candidate_cap=1),
    )
    assert narrow.params_hash != wide.params_hash
    assert (
        narrow.completed_routes,
        narrow.on_time_pct,
        narrow.dispatch_decisions,
    ) != (
        wide.completed_routes,
        wide.on_time_pct,
        wide.dispatch_decisions,
    )


def test_pack_id_is_version_not_identity() -> None:
    """Identity is the (pack_id, content_hash) pair: a derived pack keeps
    pack_id "params/v1" and differs by hash. Same pack_id, different
    behaviour is legal and expected — never judge equivalence by pack_id."""
    from resilimes.dispatch.params import default_pack

    derived = default_pack().with_updates(replan_sec=0.0)
    assert derived.pack_id == "params/v1" == default_pack().pack_id
    assert derived.content_hash() != default_pack().content_hash()


def test_int_float_spelling_does_not_move_the_hash() -> None:
    """300 and 300.0 are the same tick period; the hash tracks the value."""
    from resilimes.dispatch.params import ParameterPack, default_pack

    assert ParameterPack(replan_sec=300).content_hash() == default_pack().content_hash()
    assert isinstance(default_pack().with_updates(replan_sec=300).replan_sec, float)


def test_list_fields_are_coerced_to_tuples_and_normalized() -> None:
    """A list-typed r2_fixes / planned_families cannot smuggle mutability
    into a frozen pack; order and duplicates carry no behaviour."""
    from resilimes.dispatch.params import ParameterPack, default_pack

    pack = ParameterPack(r2_fixes=[3, 2, 2], planned_families=["litho", "etch", "litho"])
    assert pack.r2_fixes == (2, 3)
    assert pack.planned_families == ("etch", "litho")
    assert isinstance(pack.r2_fixes, tuple)
    assert (
        pack.content_hash()
        == default_pack().with_updates(planned_families=("etch", "litho")).content_hash()
    )
    with pytest.raises(AttributeError):
        pack.r2_fixes.append(1)  # type: ignore[attr-defined]


def test_invalid_pack_values_fail_at_construction() -> None:
    """Illegal / degenerate values fail fast in __post_init__, never deep
    inside dispatch with an error that does not point at the pack."""
    import math

    import pytest

    from resilimes.dispatch.params import ParameterPack

    bad = [
        {"candidate_cap": 0},
        {"candidate_cap": -1},
        {"candidate_cap": "24"},
        {"candidate_cap": None},
        {"candidate_cap": 2.5},
        {"over_cap_limit": -1},
        {"wip_per_tool": -1},
        {"wip_floor": -1},
        {"freeze_lots": -1},
        {"freeze_sec": -1.0},
        {"replan_sec": math.nan},
        {"replan_sec": math.inf},
        {"replan_sec": -1.0},
        {"slack_candidate_sec": -1.0},
        {"hq_fallback_sec": -1.0},
        {"r2_fixes": (9,)},
        {"r2_fixes": "23"},
        {"r2_fixes": (2.0,)},
        {"freeze_enabled": 1},
        {"rolling_plan": "yes"},
        {"pack_id": "params/v2"},
        {"bottleneck_load_threshold": -0.5},
        {"planned_families": ("",)},
        {"planned_families": (1,)},
    ]
    for changes in bad:
        with pytest.raises((TypeError, ValueError)):
            ParameterPack(**changes)


def test_int_replan_sec_keeps_default_hash(fab: Fab) -> None:
    """make_sim(replan_sec=300) is the default pack: same hash, and the
    stored tick period is the normalized float from the pack."""
    from resilimes.dispatch.params import default_pack
    from resilimes.smt.simulate import make_sim

    horizon = 3600.0
    sim = make_sim(
        fab,
        policy="fifo",
        seed=1,
        horizon=horizon,
        downs=sample_downs(fab, 1, horizon),
        pm=pm_windows(fab, horizon),
        replan_sec=300,  # type: ignore[arg-type]
    )
    assert sim.params.content_hash() == default_pack().content_hash()
    assert type(sim.params.replan_sec) is float
    assert type(sim.replan_sec) is float


def test_lock_env_cleaning_removes_dispatch_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """_run_published must run in a canonical environment: lock rows are
    default-pack runs, so no caller env may leak into them."""
    from resilimes.smt import benchmark_lock

    for name in (
        "RESILIMES_QTIME_FIX1",
        "RESILIMES_FREEZE_LOTS",
        "RESILIMES_FREEZE_MIN",
        "RESILIMES_SCHED_FREEZE",
        "RESILIMES_SCHED_TRACK",
        "RESILIMES_TICK_LOG",
        "RESILIMES_HARD_QTIME",
        "RESILIMES_FAB_LAYOUT",
        "RESILIMES_GAP_LOG",
        "RESILIMES_SCHED_MODE",
    ):
        monkeypatch.setenv(name, "1")
    benchmark_lock._clean_lock_env()
    for name in (
        "RESILIMES_QTIME_FIX1",
        "RESILIMES_FREEZE_LOTS",
        "RESILIMES_FREEZE_MIN",
        "RESILIMES_SCHED_FREEZE",
        "RESILIMES_SCHED_TRACK",
        "RESILIMES_TICK_LOG",
        "RESILIMES_HARD_QTIME",
        "RESILIMES_FAB_LAYOUT",
        "RESILIMES_GAP_LOG",
        "RESILIMES_SCHED_MODE",
    ):
        assert name not in __import__("os").environ


def test_write_lock_refuses_non_default_pack_rows(
    tmp_path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A lock file can never certify one pack for rows another pack made."""
    from resilimes.dispatch.params import default_pack
    from resilimes.smt import benchmark_lock

    monkeypatch.setattr(benchmark_lock, "LOCK_PATH", tmp_path / "lock.json")
    good = {
        "seed": 1,
        "plan_used": True,
        "hard_qtime": True,
        "params_id": "params/v1",
        "params_hash": default_pack().content_hash(),
        "on_time_pct": 37.5,
    }
    payload = benchmark_lock.write_lock([good])
    assert payload["provenance"]["params_hash"] == default_pack().content_hash()
    assert payload["seeds"] == [good]
    with pytest.raises(ValueError):
        benchmark_lock.write_lock([{**good, "params_hash": "sha256:deadbeef"}])
    with pytest.raises(ValueError):
        benchmark_lock.write_lock([{k: v for k, v in good.items() if k != "params_hash"}])


def test_assert_rows_match_lock_checks_pack_hash() -> None:
    """Live rows must match the lock rows' pack hash, not just the KPIs."""
    from resilimes.dispatch.params import default_pack
    from resilimes.smt import benchmark_lock

    default_hash = default_pack().content_hash()
    lock = {
        "seeds": [
            {
                "seed": seed,
                "plan_used": True,
                "hard_qtime": True,
                "params_hash": default_hash,
                **{key: 0 for key in benchmark_lock.LOCK_KEYS},
            }
            for seed in (1, 2, 3)
        ]
    }
    rows = [
        {
            "seed": seed,
            "plan_used": True,
            "hard_qtime": True,
            "params_hash": default_hash,
            **{key: 0 for key in benchmark_lock.LOCK_KEYS},
        }
        for seed in (1, 2, 3)
    ]
    benchmark_lock.assert_rows_match_lock(rows, lock)
    with pytest.raises(AssertionError):
        benchmark_lock.assert_rows_match_lock(
            [{**rows[0], "params_hash": "sha256:deadbeef"}, *rows[1:]], lock
        )


# Pinned 3 h digests for the two arms the default-pack golden does not cover
# (freeze-on and FIX1=1). Digest = tests/test_sched_freeze.py::_digest plus
# the wall-clock plan-build timings excluded unconditionally (they vary run
# to run under the ambient plan). Values verified identical on the pristine
# pre-S1 tree (2e8dd064) and on this tree — see manifest.
_PINNED_DIGESTS = {
    "freeze_on": "57af761717b6c7bd520ad5d2da56fd845cecd2c2334a6d733aed6df024c65f8b",
    "fix1": "43ab18c82a936c2684a31a0e9c33a3419b0ac2404f936d6adcf5f6bd0e2e30a3",
}
_DIGEST_EXCLUDE = {
    "sim_s",
    "dispatch_p50_ms",
    "dispatch_p95_ms",
    "dispatch_busy_p50_ms",
    "dispatch_busy_p95_ms",
    "replan_tick_p50_ms",
    "replan_tick_p95_ms",
    "replan_tick_total_s",
    "sched_freeze",
    "layout",
    "params_id",
    "params_hash",
    "qtime_causes",
    "hard_qtime",
    "qtime_miss_class",
    "sched_build_p95_ms",
    "sched_build_total_s",
}
_DIGEST_PLAN_FIELDS = {
    "plan_used",
    "plan_due_fallbacks",
    "sched_starts",
    "sched_follow",
    "deviations",
    "sched_stale_detail",
    "sched_build_p95_ms",
    "sched_build_total_s",
}


def _pinned_digest(result: RunResult) -> str:
    import hashlib
    import json

    data = {
        key: value
        for key, value in asdict(result).items()
        if key not in _DIGEST_EXCLUDE
        and not (key == "lot_log" and not value)
        and not (key == "shadow" and not value)
        and not (key in _DIGEST_PLAN_FIELDS and not result.plan_used)
    }
    return hashlib.sha256(json.dumps(data, sort_keys=True, default=str).encode()).hexdigest()


def test_freeze_on_arm_is_pinned(fab: Fab) -> None:
    """Freeze-on 3 h resilimes digest is pinned (verified on pre-S1 main)."""
    from resilimes.dispatch.params import default_pack

    result = _small_run(
        fab,
        policy="resilimes",
        hours=3.0,
        record=True,
        freeze=FreezeConfig(enabled=True),
        params=default_pack().with_updates(freeze_enabled=True),
    )
    assert result.params_id == "params/v1"
    assert result.params_hash == default_pack().with_updates(freeze_enabled=True).content_hash()
    assert _pinned_digest(result) == _PINNED_DIGESTS["freeze_on"]


def test_fix1_arm_is_pinned(monkeypatch: pytest.MonkeyPatch, fab: Fab) -> None:
    """FIX1=1 3 h resilimes digest is pinned (verified on pre-S1 main)."""
    from resilimes.dispatch.params import default_pack, pack_from_env

    monkeypatch.setenv("RESILIMES_QTIME_FIX1", "1")
    result = _small_run(fab, policy="resilimes", hours=3.0, record=True)
    assert result.params_id == "params/v1"
    assert result.params_hash == pack_from_env().content_hash()
    assert pack_from_env().r2_fixes == (1, 2, 3)
    assert result.params_hash != default_pack().content_hash()
    assert _pinned_digest(result) == _PINNED_DIGESTS["fix1"]

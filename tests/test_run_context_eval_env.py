"""run_context_eval must not touch the process environment on import.

Issue #174: ``scripts/run_context_eval.py`` used to run
``os.environ.setdefault("RESILIMES_SCHED_MODE", "strict_qtime")`` at
module top level, so importing it (e.g. via the ``_eval_module`` loader in
``tests/test_context_investigation.py``) silently flipped every later test
in the same pytest process to strict_qtime. The default now lives in
``main()`` only, is set before the kits are built, and is restored on exit.
"""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "scripts" / "run_context_eval.py"


def _load_eval_module():
    spec = importlib.util.spec_from_file_location("run_context_eval", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_import_does_not_set_sched_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("RESILIMES_SCHED_MODE", raising=False)
    _load_eval_module()
    assert "RESILIMES_SCHED_MODE" not in os.environ


def test_import_does_not_overwrite_preset_sched_mode(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Guards against an overwrite-style write (``os.environ[...] = ...``).

    This test is blind to the original ``setdefault`` leak by construction:
    ``setdefault`` is a no-op when the variable is already set, so it would
    have passed on the pre-fix code too. The leak itself is pinned by
    ``test_import_does_not_set_sched_mode`` above.
    """
    monkeypatch.setenv("RESILIMES_SCHED_MODE", "plan")
    _load_eval_module()
    assert os.environ["RESILIMES_SCHED_MODE"] == "plan"


def test_import_does_not_change_default_sched_mode(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Import order must not change what a later test observes."""
    monkeypatch.delenv("RESILIMES_SCHED_MODE", raising=False)
    _load_eval_module()
    from resilimes.smt.simulate import default_sched_mode

    assert default_sched_mode() == "plan"


def _stub_report(fixture: dict) -> dict:
    arm = {
        "fact_check_pass_rate": 0.0,
        "evidence_point_coverage": 0.0,
        "expect_pass_rate": 0.0,
        "tier_distribution": {},
    }
    return {
        "fixture_version": fixture.get("version"),
        "arms": {"template": dict(arm), "full": dict(arm)},
    }


def _run_main_with_spy(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> dict:
    """Call main() with build_kits/evaluate stubbed; return what the spy saw."""
    module = _load_eval_module()
    seen: dict = {}

    def fake_build_kits(run_keys):
        seen["mode_at_build"] = os.environ.get("RESILIMES_SCHED_MODE")
        seen["keys"] = set(run_keys)
        return {}

    def fake_evaluate(fixture, kits, *, limit=None, live_provider=None):
        seen["mode_at_evaluate"] = os.environ.get("RESILIMES_SCHED_MODE")
        return _stub_report(fixture)

    monkeypatch.setattr(module, "build_kits", fake_build_kits)
    monkeypatch.setattr(module, "evaluate", fake_evaluate)
    monkeypatch.setattr(
        sys,
        "argv",
        ["run_context_eval.py", "--limit", "1", "--out-dir", str(tmp_path)],
    )
    seen["rc"] = module.main()
    return seen


def test_main_sets_strict_qtime_before_building_kits(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The CLI default must be in force when the kits are built, not after.

    Moving the setdefault below build_kits would leave this spy reading
    ``None`` while the suite stayed green — the ordering is the fix.
    """
    monkeypatch.delenv("RESILIMES_SCHED_MODE", raising=False)
    seen = _run_main_with_spy(monkeypatch, tmp_path)
    assert seen["rc"] == 0
    assert seen["keys"] == {"smt24"}
    assert seen["mode_at_build"] == "strict_qtime"
    assert seen["mode_at_evaluate"] == "strict_qtime"
    assert "RESILIMES_SCHED_MODE" not in os.environ  # restored on exit
    assert (tmp_path / "report.json").is_file()
    assert (tmp_path / "report.md").is_file()


def test_main_preserves_preset_sched_mode_and_restores_it(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("RESILIMES_SCHED_MODE", "plan")
    seen = _run_main_with_spy(monkeypatch, tmp_path)
    assert seen["rc"] == 0
    assert seen["mode_at_build"] == "plan"
    assert os.environ["RESILIMES_SCHED_MODE"] == "plan"  # restored, not clobbered


_SUBPROCESS_PROBE = """
import importlib.util
import json
import os
import sys
from pathlib import Path

script = Path(sys.argv[1])
out_dir = Path(sys.argv[2])
assert os.environ.get("RESILIMES_SCHED_MODE") is None, "env must start unset"

spec = importlib.util.spec_from_file_location("run_context_eval", script)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
assert "RESILIMES_SCHED_MODE" not in os.environ, "import must not set the env"

from resilimes.smt.simulate import default_sched_mode

assert default_sched_mode() == "plan", "import must not flip the default mode"

sys.argv = ["run_context_eval.py", "--limit", "1", "--out-dir", str(out_dir)]
assert module.main() == 0
assert "RESILIMES_SCHED_MODE" not in os.environ, "main() must restore the env"
report = json.loads((out_dir / "report.json").read_text(encoding="utf-8"))
assert len(report["arms"]["template"]["rows"]) == 1
assert len(report["arms"]["full"]["rows"]) == 1
assert (out_dir / "report.md").is_file()
print(json.dumps({"ok": True}))
"""


def test_script_entry_point_still_defaults_to_strict_qtime(tmp_path: Path) -> None:
    """End to end in a fresh process: import is inert, main() sets the default.

    The one-question run (--limit 1, first question is an smt24 bar) builds a
    single 24 h kit under strict_qtime, then main() restores the env.
    """
    out_dir = tmp_path / "context_eval"
    env = dict(os.environ)
    env.pop("RESILIMES_SCHED_MODE", None)
    proc = subprocess.run(
        [sys.executable, "-c", _SUBPROCESS_PROBE, str(SCRIPT), str(out_dir)],
        capture_output=True,
        text=True,
        cwd=str(REPO_ROOT),
        env=env,
        timeout=300,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert '"ok": true' in proc.stdout


def test_script_invocation_as_main(tmp_path: Path) -> None:
    """The real ``__main__`` entry point (not just a main() call) works."""
    out_dir = tmp_path / "context_eval"
    env = dict(os.environ)
    env.pop("RESILIMES_SCHED_MODE", None)
    proc = subprocess.run(
        [sys.executable, str(SCRIPT), "--limit", "1", "--out-dir", str(out_dir)],
        capture_output=True,
        text=True,
        cwd=str(REPO_ROOT),
        env=env,
        timeout=300,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert (out_dir / "report.json").is_file()
    assert (out_dir / "report.md").is_file()


_SUBPROCESS_ORDER_PROBE = """
import importlib.util
import json
import os
import sys
from pathlib import Path

if os.environ.get("IMPORT_EVAL") == "1":
    spec = importlib.util.spec_from_file_location("run_context_eval", Path(sys.argv[1]))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

from resilimes.smt.fab import load_fab
from resilimes.smt.simulate import pm_windows, run_policy, sample_downs

HORIZON = 3.0 * 3600.0
fab = load_fab()
result = run_policy(
    fab,
    policy="resilimes",
    seed=1,
    horizon=HORIZON,
    downs=sample_downs(fab, 1, HORIZON),
    pm=pm_windows(fab, HORIZON),
    trace=False,
)
print(json.dumps({
    "plan_used": result.plan_used,
    "hard_qtime": result.hard_qtime,
    "completed_routes": result.completed_routes,
}))
"""


def _run_order_probe(with_import: bool) -> dict:
    env = dict(os.environ)
    env.pop("RESILIMES_SCHED_MODE", None)
    env["IMPORT_EVAL"] = "1" if with_import else "0"
    proc = subprocess.run(
        [sys.executable, "-c", _SUBPROCESS_ORDER_PROBE, str(SCRIPT)],
        capture_output=True,
        text=True,
        cwd=str(REPO_ROOT),
        env=env,
        timeout=300,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    return json.loads(proc.stdout.strip().splitlines()[-1])


def test_sched_mode_identical_with_and_without_eval_import() -> None:
    """Issue #174 §4 acceptance: both import orders give the same result.

    A default-mode 3 h resilimes run must be identical whether the eval
    module was imported first in the process or not. On the pre-fix code
    the import-first run came back plan-less (strict_qtime) instead.
    """
    with_import = _run_order_probe(with_import=True)
    without_import = _run_order_probe(with_import=False)
    assert with_import == without_import
    assert with_import["plan_used"] is True
    # hard_qtime is a gate report object, not a bool: truthy means the plan's
    # hard Q-time gating is active (cf. test_sched_mode.py's truthy use).
    assert with_import["hard_qtime"]

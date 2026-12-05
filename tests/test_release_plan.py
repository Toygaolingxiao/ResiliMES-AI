"""Lot-release recompute stays out of the dispatcher."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from resilimes.api.app import create_app
from resilimes.config import HORIZON, ROOT, Settings
from resilimes.smt.planning import Release
from resilimes.smt.release_plan import (
    build_recompute,
    diff_rows,
    list_runs,
    pull_rows,
    read_run,
    record_run,
    rows_from_releases,
)


def _release(lot: str, release_h: float, due_h: float = 48.0) -> Release:
    return Release(
        lot_id=lot,
        route=0,
        release_sec=release_h * 3600.0,
        due_sec=due_h * 3600.0,
        order_class="normal",
        number=1,
        part="PART",
        priority=3,
    )


def test_pull_moves_the_release_and_stops_at_zero() -> None:
    rows = rows_from_releases([_release("A", 10.0), _release("B", 1.0)], horizon_h=24)
    moved = pull_rows(rows, 3)
    by_lot = {row["lot_id"]: row["release_h"] for row in moved}
    assert by_lot == {"A": 7.0, "B": 0.0}
    changed = diff_rows(rows, moved)
    assert {row["lot_id"] for row in changed} == {"A", "B"}
    assert diff_rows(rows, pull_rows(rows, 0)) == []


def test_horizon_drops_later_releases() -> None:
    rows = rows_from_releases([_release("SOON", 2.0), _release("LATER", 30.0)], horizon_h=24)
    assert [row["lot_id"] for row in rows] == ["SOON"]


def test_record_round_trip(tmp_path: Path) -> None:
    saved = record_run(
        tmp_path, {"horizon_h": 24, "pull_h": 0, "changed_total": 0, "changed": []}, actor="planner"
    )
    assert list_runs(tmp_path)[0]["id"] == saved["id"]
    assert read_run(tmp_path, saved["id"])["actor"] == "planner"
    assert read_run(tmp_path, "../secrets") is None


def test_build_reads_dataset_releases_only(monkeypatch) -> None:
    seen: dict[str, float] = {}

    def fake(fab, *, until, after=0.0):
        seen["until"] = until
        seen["after"] = after
        return [_release("L1", 4.0)]

    monkeypatch.setattr("resilimes.smt.release_plan.dataset_releases", fake)
    body = build_recompute(object(), horizon_h=24, pull_h=1)
    assert seen["until"] == 24 * 3600
    assert body["changed_total"] == 1
    assert body["changed"][0]["previous_h"] == 4.0
    assert body["changed"][0]["next_h"] == 3.0


def test_dispatcher_does_not_import_the_recompute() -> None:
    source = (ROOT / "resilimes" / "smt" / "simulate.py").read_text(encoding="utf-8")
    assert "release_plan" not in source


def test_sample_fab_refuses_and_smt_records(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setenv("RESILIMES_RELEASE_DIR", str(tmp_path))
    sample = TestClient(
        create_app(Settings(mode="mock", fab="sample", horizon=HORIZON, scout_signing_secret="x"))
    )
    refused = sample.post(
        "/api/planning/recompute", json={"horizon_h": 24, "pull_h": 2, "actor": "planner"}
    )
    assert refused.status_code == 404

    def fake(fab, *, until, after=0.0):
        return [_release("L1", 5.0)]

    monkeypatch.setattr("resilimes.smt.release_plan.dataset_releases", fake)
    monkeypatch.setattr("resilimes.smt.fab.load_fab", lambda settings: object())
    smt = TestClient(
        create_app(Settings(mode="mock", fab="smt2020", horizon=HORIZON, scout_signing_secret="x"))
    )
    recorded = smt.post(
        "/api/planning/recompute", json={"horizon_h": 24, "pull_h": 2, "actor": "planner"}
    )
    assert recorded.status_code == 200
    body = recorded.json()
    assert body["changed_total"] == 1
    assert body["changed"][0]["next_h"] == 3.0
    listed = smt.get("/api/planning/runs")
    assert listed.json()["runs"][0]["id"] == body["id"]
    assert smt.get(f"/api/planning/runs/{body['id']}").json()["pull_h"] == 2

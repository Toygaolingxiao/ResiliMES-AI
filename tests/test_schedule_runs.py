"""Quality and checks pages keep a reschedule without the demo console."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from resilimes.api.app import create_app
from resilimes.config import HORIZON, ROOT, Settings


def _client(tmp_path: Path, monkeypatch) -> TestClient:
    monkeypatch.setenv("RESILIMES_SCHEDULE_RUN_DIR", str(tmp_path))
    return TestClient(
        create_app(Settings(mode="mock", fab="sample", horizon=HORIZON, scout_signing_secret="x"))
    )


def test_a_page_can_record_and_reload_a_reschedule(monkeypatch, tmp_path: Path) -> None:
    client = _client(tmp_path, monkeypatch)
    assert client.get("/api/schedule-runs/latest").status_code == 404
    before = client.get("/api/scenarios").json()["overview"]["kpis"]
    created = client.post("/api/schedule-runs", json={"scenario": "litho_down"})
    assert created.status_code == 200
    body = created.json()
    assert body["scenario"] == "litho_down"
    assert body["report"]["verdict"]["verdict"] == "accept"
    assert body["report"]["kpis"]
    assert client.get("/api/scenarios").json()["overview"]["kpis"] == before
    assert client.get("/api/schedule-runs").json()["runs"][0]["id"] == body["id"]
    loaded = client.get(f"/api/schedule-runs/{body['id']}")
    assert loaded.status_code == 200
    assert loaded.json()["report"]["verdict"]["verdict"] == "accept"
    assert client.get("/api/schedule-runs/latest").json()["id"] == body["id"]
    assert client.get("/api/schedule-runs/../secrets").status_code == 404
    assert client.post("/api/schedule-runs", json={"scenario": "nope"}).status_code == 404
    quality = client.get("/quality").text
    verify = client.get("/verify").text
    assert 'id="run-bar"' in quality and 'id="run-bar"' in verify
    assert "mountScheduleRuns(paintAnalyze)" in quality
    assert "mountScheduleRuns(paintVerify)" in verify
    source = (ROOT / "resilimes" / "smt" / "simulate.py").read_text(encoding="utf-8")
    assert "schedule_store" not in source

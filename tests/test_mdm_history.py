"""Master-data versions stay off the scheduler's snapshot."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from resilimes.api.app import create_app
from resilimes.config import HORIZON, Settings
from resilimes.mdm.history import list_versions, overlay, record_change, revert


def test_change_then_revert_keeps_both_versions(tmp_path: Path) -> None:
    path = tmp_path / "mdm.json"
    first = record_change(
        path,
        actor="planner",
        entity="material",
        object_id="RESIST-UV",
        field="on_hand",
        before="3",
        after="0",
    )
    assert overlay([first])["material:RESIST-UV:on_hand"] == "0"
    undone = revert(path, first["id"], actor="planner")
    versions = list(reversed(list_versions(path)))
    assert [item["id"] for item in versions] == [first["id"], undone["id"]]
    assert overlay(versions)["material:RESIST-UV:on_hand"] == "3"
    assert undone["before"] == "0" and undone["after"] == "3"


def test_unknown_field_is_rejected(tmp_path: Path) -> None:
    try:
        record_change(
            tmp_path / "mdm.json",
            actor="planner",
            entity="tool",
            object_id="LITHO-01",
            field="recipe",
            before="",
            after="A",
        )
    except ValueError:
        return
    raise AssertionError("recipe is not a versioned field")


def test_api_round_trip_does_not_touch_scenarios(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setenv("RESILIMES_MDM_HISTORY", str(tmp_path / "mdm.json"))
    client = TestClient(
        create_app(Settings(mode="mock", fab="sample", horizon=HORIZON, scout_signing_secret="x"))
    )
    before = client.get("/api/scenarios").json()
    created = client.post(
        "/api/mdm/changes",
        json={
            "actor": "planner",
            "entity": "tool",
            "object_id": "LITHO-02",
            "field": "status",
            "before": "down",
            "after": "idle",
        },
    )
    assert created.status_code == 200
    listed = client.get("/api/mdm/versions").json()
    assert listed["overlay"]["tool:LITHO-02:status"] == "idle"
    reverted = client.post(
        "/api/mdm/revert", json={"actor": "planner", "version_id": created.json()["id"]}
    )
    assert reverted.status_code == 200
    assert client.get("/api/mdm/versions").json()["overlay"]["tool:LITHO-02:status"] == "down"
    assert client.get("/api/scenarios").json() == before
    assert (
        client.post(
            "/api/mdm/changes",
            json={
                "actor": "planner",
                "entity": "lot",
                "object_id": "L",
                "field": "status",
                "before": "a",
                "after": "b",
            },
        ).status_code
        == 422
    )

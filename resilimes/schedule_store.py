"""Stored reschedule reports for the quality and checks pages.

The dispatcher does not read this folder. A page asks for a run, the existing
recover path produces it, and the JSON is kept so the page can open it later
without the demo console.
"""

from __future__ import annotations

import json
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from resilimes.config import ROOT


def schedule_run_dir() -> Path:
    raw = os.environ.get("RESILIMES_SCHEDULE_RUN_DIR", "").strip()
    if raw:
        return Path(raw)
    return ROOT / "data" / "local" / "schedule_runs"


def record_schedule_run(
    folder: Path, report: dict[str, Any], *, actor: str, scenario: str
) -> dict[str, Any]:
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
    record = {
        "id": stamp,
        "at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "actor": actor,
        "scenario": scenario,
        "report": report,
    }
    (folder / f"{stamp}.json").write_text(
        json.dumps(record, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return record


def _safe(run_id: str) -> Path | None:
    if not run_id or "/" in run_id or "\\" in run_id or run_id.startswith("."):
        return None
    return Path(f"{run_id}.json")


def list_schedule_runs(folder: Path) -> list[dict[str, Any]]:
    if not folder.is_dir():
        return []
    found: list[dict[str, Any]] = []
    for path in sorted(folder.glob("*.json"), reverse=True):
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(record, dict):
            continue
        found.append(
            {
                "id": record.get("id", path.stem),
                "at": record.get("at", ""),
                "actor": record.get("actor", ""),
                "scenario": record.get("scenario", ""),
            }
        )
    return found


def read_schedule_run(folder: Path, run_id: str) -> dict[str, Any] | None:
    name = _safe(run_id)
    if name is None:
        return None
    path = folder / name
    if not path.is_file():
        return None
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return loaded if isinstance(loaded, dict) else None

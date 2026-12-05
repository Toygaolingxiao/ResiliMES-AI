"""Opt-in lot-release recompute.

The dispatcher and the default KPI runs never call this module. A planner
asks for a new release book; the previous book is the dataset order, and the
new book pulls each release earlier by a chosen number of hours, never before
the snapshot. The two books and their diff are stored beside the run, not in
the simulator.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from resilimes.smt.planning import Release, dataset_releases

SHOWN = 200


def rows_from_releases(items: list[Release], *, horizon_h: float) -> list[dict[str, Any]]:
    until = horizon_h * 3600.0
    rows: list[dict[str, Any]] = []
    for item in items:
        if item.release_sec < 0.0 or item.release_sec >= until:
            continue
        rows.append(
            {
                "lot_id": item.lot_id,
                "part": item.part,
                "release_h": round(item.release_sec / 3600.0, 4),
                "due_h": round(item.due_sec / 3600.0, 4),
            }
        )
    rows.sort(key=lambda row: (row["release_h"], row["lot_id"]))
    return rows


def pull_rows(rows: list[dict[str, Any]], pull_h: float) -> list[dict[str, Any]]:
    """Same lots, each release pulled earlier by ``pull_h`` hours, floored at 0."""
    shifted: list[dict[str, Any]] = []
    for row in rows:
        release_h = max(0.0, float(row["release_h"]) - pull_h)
        shifted.append({**row, "release_h": round(release_h, 4)})
    shifted.sort(key=lambda row: (row["release_h"], row["lot_id"]))
    return shifted


def diff_rows(previous: list[dict[str, Any]], new: list[dict[str, Any]]) -> list[dict[str, Any]]:
    after = {row["lot_id"]: row for row in new}
    changed: list[dict[str, Any]] = []
    for row in previous:
        nxt = after.get(row["lot_id"])
        if nxt is None or nxt["release_h"] == row["release_h"]:
            continue
        changed.append(
            {
                "lot_id": row["lot_id"],
                "part": row["part"],
                "previous_h": row["release_h"],
                "next_h": nxt["release_h"],
            }
        )
    return changed


def build_recompute(fab: Any, *, horizon_h: float, pull_h: float) -> dict[str, Any]:
    previous = rows_from_releases(
        dataset_releases(fab, until=horizon_h * 3600.0), horizon_h=horizon_h
    )
    new = pull_rows(previous, pull_h)
    changed = diff_rows(previous, new)
    return {
        "horizon_h": horizon_h,
        "pull_h": pull_h,
        "lots": len(previous),
        "changed_total": len(changed),
        "shown": min(SHOWN, len(changed)),
        "changed": changed[:SHOWN],
    }


def record_run(folder: Path, body: dict[str, Any], *, actor: str) -> dict[str, Any]:
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
    record = {
        "id": stamp,
        "at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "actor": actor,
        **body,
    }
    path = folder / f"{stamp}.json"
    path.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return record


def list_runs(folder: Path) -> list[dict[str, Any]]:
    if not folder.is_dir():
        return []
    found: list[dict[str, Any]] = []
    for path in sorted(folder.glob("*.json"), reverse=True):
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        found.append(
            {
                "id": record.get("id", path.stem),
                "at": record.get("at", ""),
                "actor": record.get("actor", ""),
                "horizon_h": record.get("horizon_h"),
                "pull_h": record.get("pull_h"),
                "changed_total": record.get("changed_total", 0),
            }
        )
    return found


def read_run(folder: Path, run_id: str) -> dict[str, Any] | None:
    if "/" in run_id or "\\" in run_id or run_id.startswith("."):
        return None
    path = folder / f"{run_id}.json"
    if not path.is_file():
        return None
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return loaded if isinstance(loaded, dict) else None

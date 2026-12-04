"""Versioned master-data edits.

The scheduler keeps reading the published snapshot. This log is a separate
overlay: each edit stores who, when, and the field diff, and a revert writes
a new version instead of erasing history.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ENTITIES = {"tool", "material"}
FIELDS = {"status", "on_hand", "state"}


def _now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _stamp() -> str:
    return datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")


def _load(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    if not isinstance(loaded, list):
        return []
    return [item for item in loaded if isinstance(item, dict)]


def _save(path: Path, versions: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(versions, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def overlay(versions: list[dict[str, Any]]) -> dict[str, str]:
    """Current value of each entity/id/field, replaying the log in order."""
    current: dict[str, str] = {}
    for item in versions:
        key = f"{item.get('entity')}:{item.get('object_id')}:{item.get('field')}"
        current[key] = str(item.get("after", ""))
    return current


def record_change(
    path: Path,
    *,
    actor: str,
    entity: str,
    object_id: str,
    field: str,
    before: str,
    after: str,
) -> dict[str, Any]:
    if entity not in ENTITIES or field not in FIELDS:
        raise ValueError("Unknown master-data field.")
    if not object_id.strip():
        raise ValueError("Missing object id.")
    versions = _load(path)
    version = {
        "id": _stamp(),
        "at": _now(),
        "actor": actor,
        "entity": entity,
        "object_id": object_id.strip(),
        "field": field,
        "before": before,
        "after": after,
    }
    versions.append(version)
    _save(path, versions)
    return version


def revert(path: Path, version_id: str, *, actor: str) -> dict[str, Any]:
    versions = _load(path)
    target = next((item for item in versions if item.get("id") == version_id), None)
    if target is None:
        raise KeyError(version_id)
    return record_change(
        path,
        actor=actor,
        entity=str(target["entity"]),
        object_id=str(target["object_id"]),
        field=str(target["field"]),
        before=str(target["after"]),
        after=str(target["before"]),
    )


def list_versions(path: Path) -> list[dict[str, Any]]:
    return list(reversed(_load(path)))

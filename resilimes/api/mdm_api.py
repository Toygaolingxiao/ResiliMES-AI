"""Master-data versions. Not read by the dispatcher."""

from __future__ import annotations

import os
from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from resilimes.config import ROOT
from resilimes.mdm.history import list_versions, overlay, record_change, revert

router = APIRouter(prefix="/api/mdm", tags=["mdm"])


class ChangeBody(BaseModel):
    actor: str = Field(default="planner", min_length=1, max_length=40)
    entity: str = Field(min_length=1, max_length=20)
    object_id: str = Field(min_length=1, max_length=80)
    field: str = Field(min_length=1, max_length=20)
    before: str = Field(default="", max_length=80)
    after: str = Field(min_length=0, max_length=80)


class RevertBody(BaseModel):
    actor: str = Field(default="planner", min_length=1, max_length=40)
    version_id: str = Field(min_length=1, max_length=80)


def history_path() -> Path:
    raw = os.environ.get("RESILIMES_MDM_HISTORY", "").strip()
    if raw:
        return Path(raw)
    return ROOT / "data" / "local" / "mdm_history.json"


@router.get("/versions")
def mdm_versions() -> dict[str, object]:
    path = history_path()
    versions = list_versions(path)
    return {"versions": versions, "overlay": overlay(list(reversed(versions)))}


@router.post("/changes")
def mdm_change(body: ChangeBody) -> dict[str, object]:
    try:
        version = record_change(
            history_path(),
            actor=body.actor,
            entity=body.entity,
            object_id=body.object_id,
            field=body.field,
            before=body.before,
            after=body.after,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return version


@router.post("/revert")
def mdm_revert(body: RevertBody) -> dict[str, object]:
    try:
        version = revert(history_path(), body.version_id, actor=body.actor)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Unknown version.") from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return version

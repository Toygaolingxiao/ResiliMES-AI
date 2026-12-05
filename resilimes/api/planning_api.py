"""Read-only plus opt-in release recompute. Does not dispatch."""

from __future__ import annotations

import os
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from resilimes.config import ROOT

router = APIRouter(prefix="/api/planning", tags=["planning"])


class RecomputeBody(BaseModel):
    horizon_h: float = Field(default=24.0, gt=0.0, le=168.0)
    pull_h: float = Field(default=0.0, ge=0.0, le=168.0)
    actor: str = Field(default="planner", min_length=1, max_length=40)


def release_dir() -> Path:
    raw = os.environ.get("RESILIMES_RELEASE_DIR", "").strip()
    if raw:
        return Path(raw)
    return ROOT / "data" / "local" / "release_runs"


@router.get("/runs")
def planning_runs() -> dict[str, object]:
    from resilimes.smt.release_plan import list_runs

    return {"runs": list_runs(release_dir())}


@router.get("/runs/{run_id}")
def planning_run(run_id: str) -> dict[str, object]:
    from resilimes.smt.release_plan import read_run

    record = read_run(release_dir(), run_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Unknown release run.")
    return record


@router.post("/recompute")
def planning_recompute(body: RecomputeBody, request: Request) -> dict[str, object]:
    from resilimes.smt.fab import load_fab
    from resilimes.smt.release_plan import build_recompute, record_run

    settings = request.app.state.settings
    if settings.fab != "smt2020":
        raise HTTPException(status_code=404, detail="Release recompute needs the SMT2020 fab.")
    fab = load_fab(settings)
    built = build_recompute(fab, horizon_h=body.horizon_h, pull_h=body.pull_h)
    return record_run(release_dir(), built, actor=body.actor)

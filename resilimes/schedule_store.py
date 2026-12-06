"""Stored reschedule reports for the quality and checks pages.

The dispatcher does not read this folder. A page asks for a run, the existing
recover path produces it, and the JSON is kept so the page can open it later
without the demo console.

Storage contract (see docs/SCHEDULE_RUNS.md):

- A run's id is a ``uuid4`` hex string; the file name is ``<id>.json`` and
  the stored record carries the same id. The human-readable ``at`` stamp is
  display only and never used as an identity.
- Writes are atomic: a temporary file in the same folder, flushed and
  fsynced, then ``os.replace`` onto the final name. A failed write
  removes its temporary file; if the process is killed mid-write a
  ``.tmp`` file may remain, but it is never read or listed.
- Retention is bounded: at most ``MAX_RUNS`` owned runs and
  ``MAX_TOTAL_BYTES`` of owned runs in total. Pruning runs after every
  successful write, oldest first (by file modification time), and only
  touches files that look like runs (uuid or legacy timestamp names
  whose stored id matches the file name). A foreign file that perfectly
  mimics a run -- run-shaped name and matching id -- is
  indistinguishable from one and can be pruned. Foreign or unreadable
  files that do not look like runs are never deleted, and pruning never
  fails a recorded run. The write response carries a ``pruned`` list of
  the ids deleted by that write.
- ``list``, ``read`` and pruning agree on what counts as a run: a
  run-shaped file name whose stored id equals the file name. Anything
  else in the folder -- a foreign file, a file with no id, a file whose
  id is not a string, a non-UTF-8 file, a deeply nested file, a broken
  file, a non-regular file such as a FIFO -- is invisible to all three.
  Symbolic links are never followed.
- "Latest" and "oldest" mean largest and smallest file modification
  time, not write order. A tampered, restored or copied mtime can
  misdirect ``latest`` and pruning; equal mtimes break ties by file
  name. Under concurrent writes a run that returned 200 may already
  have been pruned by a later write; only the pruning write's response
  names the deleted ids.
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from resilimes.config import ROOT

MAX_RUNS = 100
MAX_TOTAL_BYTES = 50 * 1024 * 1024

_UUID_NAME = re.compile(r"^[0-9a-f]{32}$")
_LEGACY_NAME = re.compile(r"^\d{8}T\d{6}\d{6}Z$")


def schedule_run_dir() -> Path:
    raw = os.environ.get("RESILIMES_SCHEDULE_RUN_DIR", "").strip()
    if raw:
        path = Path(raw).expanduser()
        # A relative value is anchored at the repo root, never at the
        # process working directory: the same value resolves to the same
        # folder no matter where the server was started from.
        return path.resolve() if path.is_absolute() else (ROOT / path).resolve()
    return ROOT / "data" / "local" / "schedule_runs"


def _is_run_name(stem: str) -> bool:
    """True when ``stem`` has a shape this module ever writes."""
    return bool(_UUID_NAME.match(stem) or _LEGACY_NAME.match(stem))


def _is_owned(path: Path) -> bool:
    """True when ``path`` looks like a record this module wrote.

    Same rule as :func:`_is_visible`: run-shaped name, stored id equal
    to the file name. A foreign file, a file with no id, or a file with
    a non-string id is never owned, so pruning can never delete it --
    and ``list``/``read`` never show it either.
    """
    loaded = _load(path)
    return loaded is not None and _is_visible(path, loaded)


def _prune(folder: Path, *, keep: Path) -> list[str]:
    """Drop the oldest owned runs until count and byte limits hold.

    Returns the ids that were deleted. Best effort by design: pruning
    must never fail a recorded run, so every filesystem error is
    swallowed here -- and the caller guards the call as well.
    """
    pruned: list[str] = []
    try:
        entries = []
        for path in folder.glob("*.json"):
            if path == keep or path.is_symlink() or not _is_owned(path):
                continue
            try:
                stat = path.stat()
            except OSError:
                continue
            entries.append((stat.st_mtime_ns, path.stem, path, stat.st_size))
        keep_size = keep.stat().st_size
    except OSError:
        return pruned
    entries.sort()
    count = len(entries) + 1
    total = sum(size for _, _, _, size in entries) + keep_size
    index = 0
    while (count > MAX_RUNS or total > MAX_TOTAL_BYTES) and index < len(entries):
        _, stem, path, size = entries[index]
        index += 1
        try:
            path.unlink()
        except OSError:
            continue
        count -= 1
        total -= size
        pruned.append(stem)
    return pruned


def record_schedule_run(
    folder: Path, report: dict[str, Any], *, actor: str, scenario: str
) -> dict[str, Any]:
    folder.mkdir(parents=True, exist_ok=True)
    run_id = uuid.uuid4().hex
    record = {
        "id": run_id,
        "at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "actor": actor,
        "scenario": scenario,
        "report": report,
    }
    payload = (json.dumps(record, ensure_ascii=False) + "\n").encode("utf-8")
    target = folder / f"{run_id}.json"
    tmp = folder / f".{run_id}.tmp"
    try:
        with open(tmp, "wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, target)
        try:
            dir_fd = os.open(folder, os.O_RDONLY)
            try:
                os.fsync(dir_fd)
            finally:
                os.close(dir_fd)
        except OSError:
            pass
    except BaseException:
        with contextlib.suppress(OSError):
            tmp.unlink(missing_ok=True)
        raise
    try:
        pruned = _prune(folder, keep=target)
    except Exception:
        pruned = []
    return {**record, "pruned": pruned}


def _safe(run_id: str) -> Path | None:
    if not run_id or "/" in run_id or "\\" in run_id or run_id.startswith("."):
        return None
    return Path(f"{run_id}.json")


def _load(path: Path) -> dict[str, Any] | None:
    # ``is_file`` is False for FIFOs, devices and directories: reading one
    # of those would block (FIFO) or fail, so only regular files are read.
    # The symlink check comes first because ``is_file`` follows links.
    if path.is_symlink() or not path.is_file():
        return None
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, RecursionError, json.JSONDecodeError):
        return None
    return loaded if isinstance(loaded, dict) else None


def _is_visible(path: Path, record: dict[str, Any]) -> bool:
    """True when ``record`` is a run this module shows for ``path``.

    Same rule as :func:`_is_owned`: run-shaped name, stored id a string
    equal to the file name. ``list``, ``read`` and pruning therefore
    agree on what counts as a run.
    """
    return _is_run_name(path.stem) and record.get("id") == path.stem


def list_schedule_runs(folder: Path) -> list[dict[str, Any]]:
    if not folder.is_dir():
        return []
    entries: list[tuple[int, str, dict[str, Any]]] = []
    for path in folder.glob("*.json"):
        record = _load(path)
        if record is None or not _is_visible(path, record):
            continue
        try:
            stamp_ns = path.stat().st_mtime_ns
        except OSError:
            continue
        entries.append(
            (
                stamp_ns,
                path.stem,
                {
                    "id": path.stem,
                    "at": record.get("at", ""),
                    "actor": record.get("actor", ""),
                    "scenario": record.get("scenario", ""),
                },
            )
        )
    entries.sort(key=lambda item: (item[0], item[1]), reverse=True)
    return [entry for _, _, entry in entries]


def read_schedule_run(folder: Path, run_id: str) -> dict[str, Any] | None:
    name = _safe(run_id)
    if name is None:
        return None
    loaded = _load(folder / name)
    if loaded is None or not _is_visible(folder / name, loaded):
        return None
    return loaded

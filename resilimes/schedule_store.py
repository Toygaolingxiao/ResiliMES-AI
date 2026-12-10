"""Stored reschedule reports for the quality and checks pages.

The dispatcher does not read this folder. A page asks for a run, the existing
recover path produces it, and the JSON is kept so the page can open it later
without the demo console.

Storage contract (see docs/SCHEDULE_RUNS.md):

- A run's id is a ``uuid4`` hex string; the file name is ``<id>.json`` and
  the stored record carries the same id. The human-readable ``at`` stamp is
  display only and never used as an identity.
- Every stored record carries a monotonically increasing ``seq`` (1, 2, 3,
  ...), assigned at write time as one more than the largest ``seq`` among
  the visible runs in the folder. "Latest" and "oldest" mean largest and
  smallest ``seq``, not write order or file modification time, so a
  tampered, restored or copied mtime can no longer misdirect ``latest``
  or pruning for a sequenced run. Files written before ``seq`` existed
  have none and sort below every sequenced run (among themselves, by
  modification time). A ``seq`` value that is not a JSON integer >= 1
  is treated as absent; a well-formed integer ``seq`` on a perfectly
  mimicking file is accepted (see ``docs/SCHEDULE_RUNS.md``, Writes).
  Sequence assignment is serialised by an exclusive lock on a sibling
  ``<folder>.lock`` file (POSIX ``fcntl.flock``; without ``fcntl``,
  or where the lock file cannot be created or locked, the assignment
  falls back to a best-effort scan, logging a warning once per cause).
- Writes are atomic: a temporary file in the same folder, flushed and
  fsynced, then ``os.replace`` onto the final name. A failed write
  removes its temporary file; if the process is killed mid-write a
  ``.tmp`` file may remain, but it is never read or listed.
- Retention is bounded: at most ``MAX_RUNS`` owned runs and
  ``MAX_TOTAL_BYTES`` of owned runs in total. Pruning runs after every
  successful write, lowest sequence first, and only touches files that
  look like runs (uuid or legacy timestamp names whose stored id matches
  the file name). A foreign file that perfectly mimics a run -- run-shaped
  name and matching id -- is indistinguishable from one and can be
  pruned. Foreign or unreadable files that do not look like runs are
  never deleted, and pruning never fails a recorded run. The write
  response carries a ``pruned`` list of the ids deleted by that write.
- ``list``, ``read`` and pruning agree on what counts as a run: a
  run-shaped file name whose stored id equals the file name. Anything
  else in the folder -- a foreign file, a file with no id, a file whose
  id is not a string, a non-UTF-8 file, a deeply nested file, a broken
  file, a non-regular file such as a FIFO -- is invisible to all three.
  Symbolic links are never followed.
- Under concurrent writes a run that returned 200 may already have
  been pruned by a later write; only the pruning write's response
  names the deleted ids.
"""

from __future__ import annotations

import contextlib
import json
import logging
import os
import re
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from resilimes.config import ROOT

logger = logging.getLogger(__name__)

_lock_fallback_warned: set[str] = set()


def _warn_lock_fallback_once(kind: str, message: str, *args: object) -> None:
    """Log a lock-fallback warning once per process per cause.

    A persistent fallback (e.g. an unwritable parent directory) would
    otherwise warn on every write; one warning per cause is the signal,
    repeats add nothing.
    """
    if kind not in _lock_fallback_warned:
        _lock_fallback_warned.add(kind)
        logger.warning(message, *args)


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


def _read_seq(record: dict[str, Any]) -> int | None:
    """The record's sequence number, or None when it has no usable one.

    Only a JSON integer >= 1 that fits in 63 bits counts; booleans (a
    JSON ``true`` is an ``int`` in Python), strings, floats,
    non-positive values and absurd magnitudes are treated as absent,
    so a foreign file cannot claim an ordering position with a crafted
    ``seq`` of one of those shapes. The magnitude cap matters: a
    4300-digit ``seq`` parses (CPython's limit) but the next sequence
    (max + 1) would have 4301 digits and fail in ``json.dumps``, so
    one such file would block every later write. A well-formed integer
    ``seq`` on a perfectly mimicking file is accepted -- such a file
    is indistinguishable from a run (see ``docs/SCHEDULE_RUNS.md``,
    Writes).
    """
    seq = record.get("seq")
    if isinstance(seq, bool) or not isinstance(seq, int) or seq < 1:
        return None
    if seq.bit_length() > 63:
        return None
    return seq


def _order_key(record: dict[str, Any], stamp_ns: int, stem: str) -> tuple[int, int, int, str]:
    """Oldest-first order for one visible run.

    Sequence dominates: a run without one (written before ``seq``
    existed, or with an unusable value) sorts below every sequenced
    run. Modification time only breaks ties within the same sequence
    (or among unsequenced runs); the file name breaks the rest.
    """
    seq = _read_seq(record)
    return (0 if seq is None else 1, seq if seq is not None else 0, stamp_ns, stem)


def _next_seq(folder: Path) -> int:
    """One more than the largest sequence among the visible runs.

    The folder is the source of truth: no sidecar counter file exists
    to drift from the records, and a fresh folder starts at 1. Must be
    called with the sequence lock held.
    """
    top = 0
    for path in folder.glob("*.json"):
        record = _load(path)
        if record is None or not _is_visible(path, record):
            continue
        seq = _read_seq(record)
        if seq is not None and seq > top:
            top = seq
    return top + 1


@contextlib.contextmanager
def _sequence_lock(folder: Path) -> Iterator[None]:
    """Hold an exclusive lock while a sequence number is assigned.

    The lock file is a sibling of the run folder (``<folder>.lock``),
    so it never appears in the folder listing, is never listed, read
    or pruned, and never breaks the "folder holds only run files"
    invariant. POSIX only: where ``fcntl`` is unavailable, or the lock
    file cannot be created or locked, the assignment falls back to a
    best-effort scan rather than failing a run for bookkeeping -- and
    two writers in separate processes could then assign the same
    number (the order falls back to modification time within the
    shared sequence). The operating system releases an ``flock`` when
    its holder dies, so a crashed writer cannot leave a stale lock
    behind.
    """
    try:
        import fcntl
    except ImportError:  # pragma: no cover - non-POSIX platforms
        _warn_lock_fallback_once(
            "no-fcntl", "schedule_runs: fcntl unavailable; assigning seq unlocked"
        )
        yield
        return
    lock_path = folder.with_name(folder.name + ".lock")
    try:
        # Held across the yield below and closed in the finally;
        # it cannot live in a with statement.
        handle = open(lock_path, "a+b")  # noqa: SIM115
    except OSError:
        # The folder is writable but its parent is not: assign without
        # the lock rather than failing a run for bookkeeping. Log it:
        # without a signal an operator cannot tell "locked" from
        # "silently running unlocked".
        _warn_lock_fallback_once(
            "create",
            "schedule_runs: cannot create lock file %s; assigning seq unlocked",
            lock_path,
        )
        yield
        return
    try:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
    except OSError:
        # Locking unavailable on this filesystem: same fallback.
        _warn_lock_fallback_once(
            "lock", "schedule_runs: cannot lock %s; assigning seq unlocked", lock_path
        )
        with contextlib.suppress(OSError):
            handle.close()
        yield
        return
    try:
        yield
    finally:
        with contextlib.suppress(OSError):
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
        with contextlib.suppress(OSError):
            handle.close()


def _prune(folder: Path, *, keep: Path) -> list[str]:
    """Drop the lowest-sequence owned runs until count and byte limits hold.

    Returns the ids that were deleted. Best effort by design: pruning
    must never fail a recorded run, so every filesystem error is
    swallowed here -- and the caller guards the call as well.
    """
    pruned: list[str] = []
    try:
        entries = []
        for path in folder.glob("*.json"):
            if path == keep or path.is_symlink():
                continue
            record = _load(path)
            if record is None or not _is_visible(path, record):
                continue
            try:
                stat = path.stat()
            except OSError:
                continue
            entries.append((_order_key(record, stat.st_mtime_ns, path.stem), path, stat.st_size))
        keep_size = keep.stat().st_size
    except OSError:
        return pruned
    entries.sort(key=lambda item: item[0])
    count = len(entries) + 1
    total = sum(size for _, _, size in entries) + keep_size
    index = 0
    while (count > MAX_RUNS or total > MAX_TOTAL_BYTES) and index < len(entries):
        _, path, size = entries[index]
        index += 1
        try:
            path.unlink()
        except OSError:
            continue
        count -= 1
        total -= size
        pruned.append(path.stem)
    return pruned


def record_schedule_run(
    folder: Path, report: dict[str, Any], *, actor: str, scenario: str
) -> dict[str, Any]:
    folder.mkdir(parents=True, exist_ok=True)
    run_id = uuid.uuid4().hex
    target = folder / f"{run_id}.json"
    tmp = folder / f".{run_id}.tmp"
    with _sequence_lock(folder):
        record = {
            "id": run_id,
            "seq": _next_seq(folder),
            "at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "actor": actor,
            "scenario": scenario,
            "report": report,
        }
        payload = (json.dumps(record, ensure_ascii=False) + "\n").encode("utf-8")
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
    except (
        OSError,
        UnicodeDecodeError,
        RecursionError,
        # ``ValueError`` covers an integer literal past CPython's
        # 4300-digit conversion limit (``JSONDecodeError`` is a
        # subclass of it): without it one foreign file carrying such
        # a number would make list and record fail outright.
        ValueError,
    ):
        return None
    return loaded if isinstance(loaded, dict) else None


def _is_visible(path: Path, record: dict[str, Any]) -> bool:
    """True when ``record`` is a run this module shows for ``path``.

    Run-shaped name, stored id a string equal to the file name.
    ``list``, ``read`` and pruning therefore agree on what counts as a
    run. A ``seq`` value plays no part in visibility: a run with a
    missing or unusable ``seq`` is still a run, it just sorts below
    every sequenced run.
    """
    return _is_run_name(path.stem) and record.get("id") == path.stem


def list_schedule_runs(folder: Path) -> list[dict[str, Any]]:
    if not folder.is_dir():
        return []
    entries: list[tuple[tuple[int, int, int, str], dict[str, Any]]] = []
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
                _order_key(record, stamp_ns, path.stem),
                {
                    "id": path.stem,
                    "at": record.get("at", ""),
                    "actor": record.get("actor", ""),
                    "scenario": record.get("scenario", ""),
                    "seq": _read_seq(record),
                },
            )
        )
    entries.sort(key=lambda item: item[0], reverse=True)
    return [entry for _, entry in entries]


def read_schedule_run(folder: Path, run_id: str) -> dict[str, Any] | None:
    name = _safe(run_id)
    if name is None:
        return None
    loaded = _load(folder / name)
    if loaded is None or not _is_visible(folder / name, loaded):
        return None
    return loaded

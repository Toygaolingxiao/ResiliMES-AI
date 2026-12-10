# Schedule runs storage (`/api/schedule-runs`)

The quality and checks pages keep a reschedule without the demo console:
`POST /api/schedule-runs` runs the existing recover path and stores the
report as one JSON file; `GET /api/schedule-runs`, `/latest` and `/{id}`
read it back. The dispatcher never reads this folder. Implementation:
`resilimes/schedule_store.py`; tests: `tests/test_schedule_runs.py`.

## Identity

- A run's id is a `uuid4` hex string. The file name is `<id>.json` and the
  stored record carries the same id.
- Every stored record carries a monotonically increasing `seq` (1, 2, 3,
  ...): the write order, independent of the clock. The list order,
  `latest` and pruning all follow `seq`, so a tampered, restored or
  copied file modification time can no longer misdirect them for a
  sequenced run. (Unsequenced legacy files still sort among themselves
  by modification time; see Retention.)
- The human-readable `at` stamp is display only. It is never used as an
  identity or an ordering: two runs created in the same microsecond
  still get distinct ids and (under the lock) distinct sequence
  numbers, and neither overwrites the other.
- What counts as a run is the same on the list, read, `latest` and
  pruning paths: a uuid or legacy timestamp file name whose stored id
  equals the file name. Anything else in the folder -- a foreign file, a
  file with no id, a file whose id is not a string, a non-UTF-8 file, a
  deeply nested file, a broken file, a non-regular file such as a FIFO --
  is invisible to all of them. Files written before this contract
  (microsecond timestamp names, content id equal to the file name) still
  read.
- Symbolic links are never followed by `list` or `read`.

## Writes

- A new run's `seq` is one more than the largest `seq` among the visible
  runs in the folder; a fresh folder starts at 1. The folder is the
  source of truth -- there is no sidecar counter file to drift from the
  records -- and a pruned sequence number is never reused. Sequence
  assignment is serialised by an exclusive lock on a sibling
  `<folder>.lock` file (POSIX `fcntl.flock`; the operating system
  releases it when the holder dies, so a crashed writer leaves no stale
  lock). Where `fcntl` is unavailable, or the lock file cannot be
  created or locked, the assignment falls back to a best-effort scan
  rather than failing a run for bookkeeping.
- Files written before `seq` existed have none. They are still runs:
  they sort below every sequenced run, and among themselves by file
  modification time. A `seq` value that is not a JSON integer >= 1
  that fits in 63 bits (a string, a float, a boolean, zero, a negative
  number, or an absurd magnitude) is treated as absent, so a foreign
  file cannot claim an ordering position with a crafted `seq` of one
  of those shapes. The cap exists because a 4300-digit `seq` parses
  but its successor would fail to serialise, blocking every later
  write. A well-formed integer `seq` on a perfectly mimicking file is
  accepted -- such a file is indistinguishable from a run (see
  Retention). Reads never rewrite a stored record, so legacy files
  keep their shape until they are pruned.
- Writes are atomic: a temporary file in the same folder (`.<id>.tmp`),
  flushed and fsynced, then `os.replace` onto the final name. A reader
  never sees a half-written record. A failed write removes its temporary
  file; if the process is killed mid-write a `.tmp` file may remain, but
  it is never read or listed.
- The write response is the stored record plus a `pruned` list: the ids
  retention deleted during that write (usually empty). The stored file
  itself has no `pruned` key. The list entries carry the same `seq`
  (`null` for unsequenced runs), so the order the API returns is
  checkable from the response itself for sequenced runs; unsequenced
  runs order by file modification time, which the response does not
  carry, so their relative order is not checkable from it.
- The `actor` field is capped at the API boundary: `RecoverBody.actor_id`
  and `IntentBody.actor_id` both have `max_length=64` (the default
  `planner.ops` is 11 characters). `RecoverBody.incident` has
  `max_length=4000`, matching `IntentBody.incident`. Error details that
  echo request input (unknown scenario) are truncated to 300 characters.

## Retention

- At most `MAX_RUNS = 100` owned runs and `MAX_TOTAL_BYTES = 50 MiB` of
  owned runs in total. Pruning runs after every successful write, lowest
  sequence first (unsequenced legacy runs go before any sequenced run;
  equal sequences break ties by file modification time, then file name).
  A restored sequenced copy therefore sorts by its sequence, not its
  restore time -- and a tampered mtime can misdirect the order among
  unsequenced legacy files, and among runs sharing one sequence.
- Pruning only touches files that look like runs (see Identity above).
  A foreign file that perfectly mimics a run -- run-shaped name and
  matching id -- is indistinguishable from one and can be pruned.
  While it survives it occupies `latest` if its `seq` is the largest,
  and the sequence numbers assigned afterwards stay inflated even
  after it is pruned (numbers are never reused). Foreign or unreadable
  files that do not look like runs are never deleted, never counted
  toward the limits, and never listed -- so the limits bound the runs
  the API can show, not the bytes on disk.
- Pruning never fails a recorded run: every error inside pruning is
  swallowed, and the write returns 200 even if pruning did nothing.
  Under concurrent writes a run that returned 200 may already have
  been pruned by a later write; only the pruning write's response
  names the deleted ids.

## Directory

- `RESILIMES_SCHEDULE_RUN_DIR` overrides the default
  `<repo>/data/local/schedule_runs`. The value is expanded (`~`); an
  absolute value is used as-is, a relative value is anchored at the repo
  root, so the same value resolves to the same folder no matter where
  the server was started from. A relative value containing `..` can
  still escape the repo root, and `resolve()` follows a directory
  symlink to its target; the variable is operator-controlled, so both
  are configuration facts rather than guards.
- `POST /api/schedule-runs` checks the directory before running the
  recover: if it cannot be created or is not a directory, the request
  fails fast with 503 instead of running a full reschedule and then
  failing on the write. `GET` on an unavailable directory answers
  with an empty run list.

## Not done

- No authentication on any `/api/schedule-runs` endpoint (see Issue #149);
  the default bind is `0.0.0.0:8000`, so treat the demo server as
  trusted-network only.
- No pagination: `GET /api/schedule-runs` parses every retained file.
  Retention bounds this at 100 owned runs -- but the parse cost still
  grows with every JSON file in the folder, including foreign ones,
  because each file must be read to tell whether it is a run.
- No cleanup of files this module does not own (including orphaned
  `.tmp` files), and no migration of legacy timestamp names to uuid
  names.
- The sequence lock is advisory and local-filesystem scoped: sharing
  the run folder over a network filesystem weakens the guarantee, and
  on a platform without `fcntl` the assignment is best-effort (two
  writers in separate processes could assign the same number; the
  order then falls back to modification time within the shared
  sequence). The lock file itself (`<folder>.lock`) is never listed,
  read or pruned. Deleting or replacing the lock file while a write
  holds it breaks mutual exclusion (`flock` locks the inode, not the
  path), so do not touch `<folder>.lock` while the server runs; a
  lock fallback (file cannot be created or locked) is logged as a
  warning by the `resilimes.schedule_store` logger.

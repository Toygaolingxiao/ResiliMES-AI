"""ResiliTrace case system: one case per late lot that needs follow-up.

New cases are ``cases/v1``. ``cases/v0`` books still load.

The explain layer answers, for one lot, why it is late. It does not answer
what happens next: which lots are still waiting for a human, in what order,
and what was decided about each. That is the case system. A case is the
follow-up record for one lot in one run: severity, status, the lateness
behind it, and a link to the evidence bundle that supports it.

Severity is a four-level scale, defined here and nowhere else in the
explain layer (the scheduler's own ``domain.checks`` severity is a
different scale for a different purpose and is not imported):

* ``critical``: the lateness is large enough that the case needs
  escalation now (suggested at 120 min late or more).
* ``major``: the lot is materially late and needs a decision this shift
  (suggested at 30 min late or more).
* ``minor``: the lot is late but by a margin the shift can absorb
  (suggested at any lateness above 0).
* ``info``: the lot is not late; the case is a watch item, e.g. a near-miss
  a reviewer wants tracked.

The lateness thresholds above are a suggestion heuristic only
(``suggest_severity``). A case's severity is always assigned by a human
with a written reason (``severity_reason``); the suggestion never assigns
itself. When the caller omits the reason, the book fills in the suggestion
as the reason — but only when the assigned severity matches the suggestion.
An assigned severity that differs from the suggestion needs an explicit
reason of its own: a record whose reason names one severity and whose
field names another is a contradiction, not an audit trail. The
thresholds live in one place so a later increment can retune them
without touching the model.

Status is a small state machine:

* ``open`` -> ``investigating`` | ``waiting`` | ``resolved`` | ``dismissed``
* ``investigating`` -> ``open`` | ``waiting`` | ``resolved`` | ``dismissed``
* ``waiting`` -> ``open`` | ``investigating`` | ``resolved`` | ``dismissed``
* ``resolved`` -> ``open`` | ``dismissed``
* ``dismissed`` -> ``open`` | ``investigating`` | ``waiting``

``waiting`` means the next move is outside this case (repair, a PM
window, someone else's decision). It still counts as open work.
``open -> resolved`` is allowed on purpose: triage often resolves a case
outright (duplicate, lot already recovered, no action needed), and
forcing a fake ``investigating`` step would put a lie in the history.
Likewise ``resolved -> dismissed`` (found to be a duplicate after
resolving) and ``dismissed -> investigating`` (new information after a
dismissal) are direct moves. Every transition is recorded in ``history``
with the previous status, the new status, a timestamp and a note, and
creation itself is the first history event (``previous`` is None only
there). ``resolved`` and ``dismissed`` are not terminal: a case can
always be reopened, and the reopening is on the record too.

A ``CaseBook`` is the in-memory collection: it assigns ``case_id`` values
(``case-0001``, ``case-0002``, ... — book-local sequence, not a global
key), enforces the state machine, and answers the lot-first questions a
Cases page needs: which lots have cases, worst open severity first, and
the cases for one lot in severity order. It does not persist anything and
it does not create cases by itself; wiring case creation into ``explain()``
is a later decision, not part of v0.

A case carries ``content_hash`` (SHA-256, same pattern as
``EvidenceBundle`` and the claim ledger). The hash covers the case's
content — id, lot, run, title, severity and its reason, status,
lateness, evidence link, notes, and the status history without
timestamps. ``cases/v1`` also covers ``owner`` (``None`` when
unassigned). ``cases/v0`` seals predate ``owner`` and do not. The hash
does not cover ``created_at`` / ``updated_at`` or the history
timestamps, so re-stamping a case does not change its hash. The hash is
a content self-consistency check, not a signature and not a proof that
the record was never edited: timestamps can be rewritten without
breaking the seal, so an audit that needs trustworthy times must get
them from another source. There is no book-level seal: ``verify_all()``
checks each case, but deleting a case or reordering the book is not
detected. Sealing and verification both run the case validators:
``model_copy`` skips them, so a case assembled that way could otherwise
carry a self-consistent seal over an illegal history chain. History
timestamps must not go backwards along the chain, ``updated_at`` must
not precede ``created_at``, the chain must sit between those two
stamps, a write must not move ``updated_at`` backwards, and a ``-00:00``
offset (RFC 3339 "local offset unknown", not UTC) is rejected wherever
a timestamp is parsed.

Known limits (not hidden, just not built yet):

* No persistence: a book lives in memory; ``to_json`` / ``from_json``
  is the only export. A store with retention policy is a later increment.
* ``owner`` is an optional name on cases/v1. Empty means unassigned.
  cases/v0 seals do not cover owner, so a v0 case cannot carry one.
* ``waiting`` is the blocked state: the case is waiting on repair, a PM
  window, or someone else's decision. It still counts as open work.
  ``investigating`` means somebody is looking; ``waiting`` means the
  next move is outside this case.
* The Cases page reads v0 and v1. It shows the owner, or unassigned,
  and lists ``waiting`` with the other statuses. It does not transition
  a case and it does not store the book.
* ``case_id`` is book-local: the same lot in another book gets another
  id. Do not use it as a cross-book key.
* ``evidence_hash`` links a case to one evidence bundle by hash, but the
  book does not check that the bundle exists; a dangling link is a
  data-entry error, not a validation error. Only lowercase hex is
  accepted, matching what ``EvidenceBundle`` itself produces.
* Severity suggestion uses lateness alone. A case opened for a reason
  other than lateness (a quality hold, a note-only cause) must be
  assigned its severity by hand.
* ``lots()`` and ``cases_for_lot()`` aggregate across runs unless a run
  is passed: the same lot in two runs shares one row. Use ``for_run``
  to look at one run only.
* Case coverage is measured by ``CaseBook.coverage`` (coverage/v0): two
  rates over a caller-supplied denominator of late lots -- triaged (any
  case exists) and open (a case in ``OPEN_STATUSES``: open,
  investigating, or waiting). The
  denominator must come from the explain side (the full ``late_lots``
  list); the book cannot verify it is complete, and no page or API
  consumes the rates yet.

Version rule: new cases are ``cases/v1``. ``cases/v0`` books still
load. Changing a severity definition, a status transition, the
suggestion thresholds or a field is a new version, not an edit.
``owner`` and ``waiting`` are that change.
"""

from __future__ import annotations

import hashlib
import math
import re
from collections.abc import Iterable
from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from resilimes.explain.quality import Rate
from resilimes.explain.schema import RunRef, canonical_json

CasesVersion = Literal["cases/v0", "cases/v1"]
# New cases are cases/v1 (owner + waiting). cases/v0 books still load;
# their seals do not cover owner, so a v0 case cannot carry one.
CASES_VERSION: CasesVersion = "cases/v1"

Severity = Literal["critical", "major", "minor", "info"]
SEVERITIES: tuple[str, ...] = ("critical", "major", "minor", "info")
# Worst first. Used for every severity ordering in this module.
SEVERITY_ORDER: dict[str, int] = {"critical": 0, "major": 1, "minor": 2, "info": 3}

# Suggestion thresholds (lateness minutes). Advisory only; see module docstring.
SUGGEST_CRITICAL_MIN = 120.0
SUGGEST_MAJOR_MIN = 30.0

Status = Literal["open", "investigating", "waiting", "resolved", "dismissed"]
STATUSES: tuple[str, ...] = ("open", "investigating", "waiting", "resolved", "dismissed")
# Still needs a person: open, investigating, or waiting on something else.
OPEN_STATUSES: tuple[str, ...] = ("open", "investigating", "waiting")
TRANSITIONS: dict[str, tuple[str, ...]] = {
    "open": ("investigating", "waiting", "resolved", "dismissed"),
    "investigating": ("open", "waiting", "resolved", "dismissed"),
    "waiting": ("open", "investigating", "resolved", "dismissed"),
    "resolved": ("open", "dismissed"),
    "dismissed": ("open", "investigating", "waiting"),
}

_HASH_RE = re.compile(r"^sha256:[0-9a-f]{64}$")
_CASE_ID_RE = re.compile(r"^case-(\d+)$")
# RFC 3339: a "-00:00" offset means the local offset is unknown, not
# UTC. fromisoformat parses every negative-zero spelling it accepts
# (-00, -0000, -00:00, -000000, -00:00:00, with any fractional-second
# suffix, which it drops) as UTC, silently claiming a zone the writer
# never stated. Match the offset tail structurally: a minus followed
# by all-zero hour/minute/second components. A genuinely non-zero
# component (-00:00:30, -00:30) is a real offset and passes.
_NEGATIVE_ZERO_OFFSET_RE = re.compile(r"-0{2}(?::?0{2}){0,2}(?:\.\d+)?$")


def _now_iso() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def _parse_iso(value: str) -> datetime:
    """Parse an ISO 8601 timestamp. Must carry a timezone; naive and
    date-only values are rejected, because string ordering across offsets
    is not time ordering. A ``-00:00`` offset is rejected too: RFC 3339
    defines it as "local offset unknown", not UTC, and accepting it
    would silently re-interpret the writer's unknown zone as UTC."""
    if _NEGATIVE_ZERO_OFFSET_RE.search(value):
        raise ValueError(
            "timestamp offset -00:00 means the local offset is unknown "
            f"(RFC 3339), not UTC, got {value!r}"
        )
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError(f"timestamp must carry a timezone, got {value!r}")
    return parsed


def _check_iso(value: str, field: str) -> str:
    try:
        _parse_iso(value)
    except ValueError as err:
        raise ValueError(f"{field} is not an acceptable timestamp: {err}") from err
    return value


def _case_id_key(case_id: str) -> tuple[int, Any]:
    """Numeric order for book-assigned ids (case-10000 after case-9999);
    anything else sorts after, by string."""
    match = _CASE_ID_RE.match(case_id)
    if match:
        return (0, int(match.group(1)))
    return (1, case_id)


def suggest_severity(lateness_min: float | None) -> Severity | None:
    """Suggested severity from lateness alone, or None when unknown.

    Advisory: the caller still assigns the severity with a reason.
    """
    if lateness_min is None:
        return None
    if isinstance(lateness_min, bool) or not math.isfinite(lateness_min):
        raise ValueError("lateness_min must be a finite number")
    if lateness_min < 0:
        raise ValueError("lateness_min cannot be negative")
    if lateness_min >= SUGGEST_CRITICAL_MIN:
        return "critical"
    if lateness_min >= SUGGEST_MAJOR_MIN:
        return "major"
    if lateness_min > 0:
        return "minor"
    return "info"


class StatusEvent(BaseModel):
    """One recorded status change. ``previous`` is None only for the
    creation event, which is always the first history entry."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    previous: Status | None = None
    status: Status
    at: str
    note: str = ""

    @model_validator(mode="after")
    def _at_is_iso(self) -> StatusEvent:
        _check_iso(self.at, "at")
        return self


class Case(BaseModel):
    """One lot's follow-up record in one run."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    cases_version: CasesVersion = CASES_VERSION
    case_id: str
    lot: str
    run: RunRef
    title: str
    severity: Severity
    severity_reason: str
    owner: str | None = None
    status: Status = "open"
    lateness_min: float | None = Field(default=None, ge=0.0)
    evidence_hash: str | None = None
    # Display hint for the cases page (Wave H fail-safe). Not part of the
    # content_hash seal; Wave 2 may promote it into the sealed contract.
    tier: Literal["recorded", "attributed", "unknown"] | None = None
    notes: tuple[str, ...] = ()
    history: tuple[StatusEvent, ...] = ()
    created_at: str = ""
    updated_at: str = ""
    content_hash: str = ""

    @model_validator(mode="before")
    @classmethod
    def _strip_text_fields(cls, data: Any) -> Any:
        if isinstance(data, dict):
            for field in ("lot", "title", "severity_reason", "owner"):
                value = data.get(field)
                if isinstance(value, str):
                    data = {**data, field: value.strip()}
        return data

    @model_validator(mode="after")
    def _case_rules(self) -> Case:
        if not self.case_id.strip():
            raise ValueError("case_id must not be empty")
        if not self.lot.strip():
            raise ValueError("lot must not be empty")
        if "\n" in self.title or "\r" in self.title:
            raise ValueError("title must be a single line")
        if not self.title.strip():
            raise ValueError("title must not be empty")
        if not self.severity_reason.strip():
            raise ValueError("severity_reason must not be empty")
        if self.owner is not None and not self.owner.strip():
            raise ValueError("owner must not be empty")
        if self.cases_version == "cases/v0" and self.owner is not None:
            raise ValueError("owner requires cases/v1")
        if self.lateness_min is not None and not math.isfinite(self.lateness_min):
            raise ValueError("lateness_min must be finite")
        if self.evidence_hash is not None and not _HASH_RE.match(self.evidence_hash):
            raise ValueError(
                "evidence_hash must be an evidence content hash "
                "(sha256:<64 lowercase hex chars>), got "
                f"{self.evidence_hash!r}"
            )
        for note in self.notes:
            if not isinstance(note, str) or not note.strip():
                raise ValueError("notes must be non-empty strings")
        if not self.created_at:
            raise ValueError("created_at is required")
        if not self.updated_at:
            raise ValueError("updated_at is required")
        _check_iso(self.created_at, "created_at")
        _check_iso(self.updated_at, "updated_at")
        if _parse_iso(self.updated_at) < _parse_iso(self.created_at):
            raise ValueError(
                f"updated_at {self.updated_at!r} is before created_at {self.created_at!r}"
            )
        self._check_history()
        return self

    def _check_history(self) -> None:
        """History is a chain of legal transitions from the creation event.

        An open case may be stored with no history yet (nothing has moved).
        Any recorded history must start at creation and every later step
        must be one of ``TRANSITIONS``. A chain that is continuous but
        uses a forbidden edge is still rejected. Timestamps must not go
        backwards along the chain (equal instants are allowed: two moves
        can share one stamp), and the chain is anchored to the case
        stamps: the creation event cannot predate ``created_at`` and
        the last event cannot postdate ``updated_at``. The seal does
        not cover timestamps, so this guards relative order only:
        re-dating every timestamp together still passes — trustworthy
        times need another source.
        """
        if not self.history:
            if self.status != "open":
                raise ValueError(f"a case with no history must be open, got status {self.status!r}")
            return
        first = self.history[0]
        if first.previous is not None or first.status != "open":
            raise ValueError("history must start with the creation event (previous None, open)")
        previous: Status | None = None
        previous_at: datetime | None = None
        previous_at_raw = ""
        for event in self.history:
            if event.previous != previous:
                raise ValueError(
                    f"history is not a chain: {event.previous!r} does not follow {previous!r}"
                )
            if previous is not None and event.status not in TRANSITIONS[previous]:
                raise ValueError(
                    f"history contains an illegal transition {previous} -> {event.status}"
                )
            at = _parse_iso(event.at)
            if previous_at is not None and at < previous_at:
                raise ValueError(
                    "history timestamps must not go backwards: "
                    f"{event.at!r} follows {previous_at_raw!r}"
                )
            previous_at = at
            previous_at_raw = event.at
            previous = event.status
        if _parse_iso(first.at) < _parse_iso(self.created_at):
            raise ValueError(
                f"history starts at {first.at!r}, before created_at {self.created_at!r}"
            )
        if _parse_iso(self.history[-1].at) > _parse_iso(self.updated_at):
            raise ValueError(
                f"history ends at {self.history[-1].at!r}, after updated_at {self.updated_at!r}"
            )
        if self.history[-1].status != self.status:
            raise ValueError(
                f"history ends at {self.history[-1].status!r} but status is {self.status!r}"
            )

    def body(self) -> dict[str, Any]:
        """Everything the hash covers: content, not timestamps.

        cases/v0 seals predate ``owner`` and do not cover it. cases/v1 does.
        """
        payload = {
            "cases_version": self.cases_version,
            "case_id": self.case_id,
            "lot": self.lot,
            "run": self.run.model_dump(mode="json"),
            "title": self.title,
            "severity": self.severity,
            "severity_reason": self.severity_reason,
            "status": self.status,
            "lateness_min": self.lateness_min,
            "evidence_hash": self.evidence_hash,
            "notes": list(self.notes),
            "history": [
                {"previous": e.previous, "status": e.status, "note": e.note} for e in self.history
            ],
        }
        if self.cases_version != "cases/v0":
            payload["owner"] = self.owner
        return payload

    def sealed(self) -> Case:
        """Return a copy carrying the content hash of its body.

        The case is re-validated first. ``model_copy`` does not run
        validators, so without this step an object assembled that way
        could be sealed over content the constructor would have
        rejected (an illegal history chain, an empty title), and the
        seal would attest to a record that was never legal.
        """
        validated = Case.model_validate(self.model_dump(mode="json"))
        return validated.model_copy(
            update={
                "content_hash": "sha256:"
                + hashlib.sha256(canonical_json(validated.body()).encode("utf-8")).hexdigest()
            }
        )

    def verify(self) -> bool:
        """True only when the case is well-formed *and* its seal matches.

        The hash alone is not the whole check: an object built with
        ``model_copy`` can carry a self-consistent hash over illegal
        content, because no validator ever ran on it. Validation is
        part of verification, so such an object does not verify even
        when its hash matches its body.
        """
        if not self.content_hash:
            return False
        try:
            validated = Case.model_validate(self.model_dump(mode="json"))
        except ValidationError:
            return False
        # Compare against the validated object's body, as sealed() does:
        # validation normalizes (text fields are stripped), so hashing
        # the unvalidated object would bless seals sealed() never mints.
        return self.content_hash == (
            "sha256:" + hashlib.sha256(canonical_json(validated.body()).encode("utf-8")).hexdigest()
        )


def _check_stamp_not_backwards(case: Case, stamp: str) -> None:
    """A write may not move ``updated_at`` backwards.

    The case validator anchors ``updated_at`` to ``created_at`` and to
    the history chain, but it cannot see the previous ``updated_at``:
    a note stamped after creation yet before the last update would
    still pass it while making the case look older than it is
    (``lots()`` reports ``latest_updated_at``). Equal stamps are
    allowed, matching the history rule.
    """
    _check_iso(stamp, "at")
    if _parse_iso(stamp) < _parse_iso(case.updated_at):
        raise ValueError(
            f"{case.case_id}: at {stamp!r} is before the last update "
            f"{case.updated_at!r}; updated_at must not go backwards "
            "(pass an explicit at at or after the last update, or "
            "check the clock that produced the stamp)"
        )


def _commit_case(case: Case) -> Case:
    """Seal ``case`` and re-run validation.

    ``model_copy`` does not run validators. A transition or note built that
    way would otherwise sit in the book until the next ``from_json``.
    """
    sealed = case.sealed()
    Case.model_validate(sealed.model_dump(mode="json"))
    return sealed


class LotSummary(BaseModel):
    """Lot-first roll-up: one row per lot that has cases."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    lot: str
    total: int = Field(ge=0)
    open_count: int = Field(ge=0)
    worst_severity: Severity
    worst_open_severity: Severity | None = None
    latest_updated_at: str
    case_ids: tuple[str, ...] = ()


class CaseBookSummary(BaseModel):
    """Counts only. Ratios are the quality module's job, with denominators."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    total: int = Field(ge=0)
    lots: int = Field(ge=0)
    open_total: int = Field(ge=0)
    by_status: dict[str, int] = Field(default_factory=dict)
    by_severity: dict[str, int] = Field(default_factory=dict)


COVERAGE_VERSION: Literal["coverage/v0"] = "coverage/v0"


def _coverage_rate(numerator: int, denominator: int) -> Rate:
    """A rate with its denominator attached (mirrors quality._rate)."""
    return Rate(
        numerator=numerator,
        denominator=denominator,
        value=None if denominator == 0 else numerator / denominator,
    )


class CaseCoverage(BaseModel):
    """How many late lots have a case, and how many still have an open one.

    Two rates, because one number lies by omission. ``triaged_coverage``
    counts a lot as covered once any case exists for it -- even one
    already resolved or dismissed. ``open_coverage`` counts only lots
    with at least one case still in ``OPEN_STATUSES`` (open, investigating,
    or waiting). A lot whose
    only case was dismissed is triaged, not handled: the two rates
    together say that, instead of hiding it behind a single "coverage"
    figure. Neither rate means "handled": triaged means a case was filed,
    open means somebody still has to act.

    The denominator is caller-supplied (see ``CaseBook.coverage``). This
    model records the numbers; it cannot verify the denominator was
    complete. The name is ``case_coverage`` in prose to avoid confusion
    with ``report.py``'s evidence time coverage, which is a different
    quantity in the same repository.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    coverage_version: Literal["coverage/v0"] = COVERAGE_VERSION
    run: RunRef | None = None
    denominator_run: RunRef | None = None
    late_total: int = Field(ge=0)
    triaged_total: int = Field(ge=0)
    open_total: int = Field(ge=0)
    triaged_coverage: Rate
    open_coverage: Rate
    uncovered_lots: tuple[str, ...] = ()
    without_open_case_lots: tuple[str, ...] = ()

    @model_validator(mode="after")
    def _counts_match_lists(self) -> CaseCoverage:
        if self.triaged_total > self.late_total:
            raise ValueError("triaged_total cannot exceed late_total")
        if self.open_total > self.triaged_total:
            raise ValueError("open_total cannot exceed triaged_total")
        if len(self.uncovered_lots) != self.late_total - self.triaged_total:
            raise ValueError("uncovered_lots must list exactly the untriaged lots")
        if len(self.without_open_case_lots) != self.late_total - self.open_total:
            raise ValueError("without_open_case_lots must list exactly the lots with no open case")
        if len(set(self.uncovered_lots)) != len(self.uncovered_lots):
            raise ValueError("uncovered_lots must not repeat a lot")
        if len(set(self.without_open_case_lots)) != len(self.without_open_case_lots):
            raise ValueError("without_open_case_lots must not repeat a lot")
        if not set(self.uncovered_lots) <= set(self.without_open_case_lots):
            raise ValueError("a lot with no case at all also has no open case")
        if list(self.uncovered_lots) != sorted(self.uncovered_lots):
            raise ValueError("uncovered_lots must be sorted")
        if list(self.without_open_case_lots) != sorted(self.without_open_case_lots):
            raise ValueError("without_open_case_lots must be sorted")
        if (
            self.triaged_coverage.numerator != self.triaged_total
            or self.triaged_coverage.denominator != self.late_total
        ):
            raise ValueError("triaged_coverage must be triaged_total / late_total")
        if (
            self.open_coverage.numerator != self.open_total
            or self.open_coverage.denominator != self.late_total
        ):
            raise ValueError("open_coverage must be open_total / late_total")
        return self


class CaseBook(BaseModel):
    """In-memory collection of cases. Methods return a new book.

    Keep the returned book: the old one is unchanged, so branching off
    it forks the history. There is no merge; the caller owns the one
    book that is current.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    book_version: CasesVersion = CASES_VERSION
    cases: tuple[Case, ...] = ()
    next_seq: int = Field(default=1, ge=1)

    @model_validator(mode="after")
    def _book_rules(self) -> CaseBook:
        seen: set[str] = set()
        for case in self.cases:
            if case.case_id in seen:
                raise ValueError(f"duplicate case_id in book: {case.case_id!r}")
            seen.add(case.case_id)
        seqs = [int(m.group(1)) for case in self.cases if (m := _CASE_ID_RE.match(case.case_id))]
        if seqs and self.next_seq <= max(seqs):
            raise ValueError(
                f"next_seq {self.next_seq} must be above the highest case number {max(seqs)}"
            )
        return self

    def get(self, case_id: str) -> Case:
        for case in self.cases:
            if case.case_id == case_id:
                return case
        raise KeyError(f"unknown case_id: {case_id!r}")

    def add_case(
        self,
        *,
        lot: str,
        run: RunRef,
        title: str,
        severity: Severity,
        severity_reason: str | None = None,
        owner: str | None = None,
        lateness_min: float | None = None,
        evidence_hash: str | None = None,
        notes: tuple[str, ...] = (),
        created_at: str | None = None,
    ) -> tuple[CaseBook, Case]:
        """Open a case. Returns (new book, the sealed case).

        When ``severity_reason`` is omitted and ``lateness_min`` is known,
        the reason records the suggestion that was followed — but only
        when the assigned severity matches the suggestion. An assigned
        severity that differs from the suggestion needs an explicit
        reason: the record must not claim a suggestion it did not follow.
        """
        if isinstance(notes, str):
            raise TypeError("notes must be a tuple of strings, not a single string")
        if severity_reason is None:
            suggested = suggest_severity(lateness_min)
            if suggested is None:
                raise ValueError(
                    "severity_reason is required when lateness_min is unknown: "
                    "a severity without a stated reason is not recorded"
                )
            if severity != suggested:
                raise ValueError(
                    f"severity {severity!r} differs from the suggestion "
                    f"{suggested!r} for lateness {lateness_min:g} min: "
                    "give an explicit severity_reason"
                )
            severity_reason = f"suggested from lateness {lateness_min:g} min -> {suggested}"
        now = created_at or _now_iso()
        case = Case(
            case_id=f"case-{self.next_seq:04d}",
            lot=lot,
            run=run,
            title=title,
            severity=severity,
            severity_reason=severity_reason,
            owner=owner,
            lateness_min=lateness_min,
            evidence_hash=evidence_hash,
            notes=tuple(notes),
            history=(StatusEvent(previous=None, status="open", at=now, note="created"),),
            created_at=now,
            updated_at=now,
        ).sealed()
        return (
            self.model_copy(update={"cases": (*self.cases, case), "next_seq": self.next_seq + 1}),
            case,
        )

    def transition(
        self,
        case_id: str,
        to: Status,
        note: str = "",
        at: str | None = None,
    ) -> CaseBook:
        """Move a case to a new status. Illegal moves raise ValueError."""
        case = self.get(case_id)
        allowed = TRANSITIONS[case.status]
        if to not in allowed:
            raise ValueError(
                f"{case_id}: cannot move {case.status} -> {to}; "
                f"allowed from {case.status}: {', '.join(allowed) or 'none'}"
            )
        stamp = at or _now_iso()
        _check_stamp_not_backwards(case, stamp)
        # An open case may have no history yet. The first move records the
        # creation event so the stored chain still starts there.
        history = case.history
        if not history:
            history = (
                StatusEvent(previous=None, status="open", at=case.created_at, note="created"),
            )
        event = StatusEvent(previous=case.status, status=to, at=stamp, note=note)
        updated = _commit_case(
            case.model_copy(
                update={
                    "status": to,
                    "history": (*history, event),
                    "updated_at": stamp,
                }
            )
        )
        return self.model_copy(
            update={"cases": tuple(updated if c.case_id == case_id else c for c in self.cases)}
        )

    def add_note(self, case_id: str, note: str, at: str | None = None) -> CaseBook:
        """Append a progress note to a case. No status change."""
        if not note.strip():
            raise ValueError("note must not be empty")
        case = self.get(case_id)
        stamp = at or _now_iso()
        _check_stamp_not_backwards(case, stamp)
        updated = _commit_case(
            case.model_copy(
                update={
                    "notes": (*case.notes, note.strip()),
                    "updated_at": stamp,
                }
            )
        )
        return self.model_copy(
            update={"cases": tuple(updated if c.case_id == case_id else c for c in self.cases)}
        )

    def for_run(self, run: RunRef) -> tuple[Case, ...]:
        """Cases of one run, worst severity first, then oldest first."""
        rows = [c for c in self.cases if c.run == run]
        rows.sort(
            key=lambda c: (
                SEVERITY_ORDER[c.severity],
                _parse_iso(c.created_at),
                _case_id_key(c.case_id),
            )
        )
        return tuple(rows)

    def cases_for_lot(self, lot: str, run: RunRef | None = None) -> tuple[Case, ...]:
        """Cases for one lot, worst severity first, then oldest first.

        Without ``run`` this aggregates across runs; pass a run to look
        at one run only.
        """
        rows = [c for c in self.cases if c.lot == lot and (run is None or c.run == run)]
        rows.sort(
            key=lambda c: (
                SEVERITY_ORDER[c.severity],
                _parse_iso(c.created_at),
                _case_id_key(c.case_id),
            )
        )
        return tuple(rows)

    def lots(self, run: RunRef | None = None) -> tuple[LotSummary, ...]:
        """One row per lot with cases, worst *open* severity first.

        The queue is for work still waiting, so a lot whose only
        critical case is already resolved sorts behind lots with open
        major cases. Lots with no open case at all sort last. Ties break
        by open count (more open first), then lot id, so the list is
        deterministic.
        """
        grouped: dict[str, list[Case]] = {}
        for case in self.cases:
            if run is not None and case.run != run:
                continue
            grouped.setdefault(case.lot, []).append(case)
        rows = []
        for lot, items in grouped.items():
            open_items = [c for c in items if c.status in OPEN_STATUSES]
            rows.append(
                LotSummary(
                    lot=lot,
                    total=len(items),
                    open_count=len(open_items),
                    worst_severity=min(items, key=lambda c: SEVERITY_ORDER[c.severity]).severity,
                    worst_open_severity=(
                        min(open_items, key=lambda c: SEVERITY_ORDER[c.severity]).severity
                        if open_items
                        else None
                    ),
                    latest_updated_at=max(items, key=lambda c: _parse_iso(c.updated_at)).updated_at,
                    case_ids=tuple(
                        c.case_id for c in sorted(items, key=lambda c: _case_id_key(c.case_id))
                    ),
                )
            )
        rows.sort(
            key=lambda r: (
                0 if r.worst_open_severity is not None else 1,
                SEVERITY_ORDER[r.worst_open_severity] if r.worst_open_severity else 99,
                -r.open_count,
                r.lot,
            )
        )
        return tuple(rows)

    def summary(self) -> CaseBookSummary:
        by_status = dict.fromkeys(STATUSES, 0)
        by_severity = dict.fromkeys(SEVERITIES, 0)
        for case in self.cases:
            by_status[case.status] += 1
            by_severity[case.severity] += 1
        return CaseBookSummary(
            total=len(self.cases),
            lots=len({c.lot for c in self.cases}),
            open_total=sum(1 for c in self.cases if c.status in OPEN_STATUSES),
            by_status=by_status,
            by_severity=by_severity,
        )

    def coverage(
        self,
        late_lots: Iterable[str],
        run: RunRef | dict[str, Any] | None = None,
        *,
        denominator_run: RunRef | dict[str, Any] | None = None,
    ) -> CaseCoverage:
        """Case coverage over caller-supplied late lots (coverage/v0).

        ``late_lots`` is the denominator: every lot that was late in the
        run, as lot-id strings. It must be the *full* list -- build it
        from ``explain.lateness.late_lots`` plus ``fab.lot_id``, not from
        ``Toolkit.late_lots`` (whose default ``limit=30`` silently keeps
        only the 30 latest lots, which are also the likeliest to already
        have a case, so both rates would read high). The method cannot
        verify the denominator is complete; a short denominator inflates
        the rates silently, so the caller owns completeness.

        ``run`` scopes the numerator only: only cases of that run count.
        The denominator is used exactly as supplied, never filtered by
        run -- so when ``run`` is given, the denominator must come from
        the same run. Pass that run as ``denominator_run`` to have it
        recorded (and checked: a ``denominator_run`` different from
        ``run`` raises). Without ``run`` the book aggregates across runs,
        like ``lots()``.

        Matching is by lot id after stripping surrounding whitespace, and
        is case-sensitive: ``"lot-1"`` does not match ``"LOT-1"``. Lot ids
        are never checked against the fab: a denominator id with no case
        is reported uncovered even if the id itself is a typo (a false
        uncovered, which triage can see, rather than a false covered).

        The result is a data interface, not a triage UI: ``uncovered_lots``
        and ``without_open_case_lots`` are sorted lot-id lists with no
        cap, and nothing here sorts by lateness. Pure function of the
        book and the denominator: the book is not changed.
        """
        if isinstance(late_lots, str):
            raise TypeError("late_lots must be an iterable of lot ids, not a bare string")
        scope = RunRef.model_validate(run) if run is not None else None
        denom_run = RunRef.model_validate(denominator_run) if denominator_run is not None else None
        if scope is not None and denom_run is not None and scope != denom_run:
            raise ValueError(
                "denominator_run must be the run the denominator came from: "
                f"run is {scope} but denominator_run is {denom_run}"
            )
        lots: set[str] = set()
        for item in late_lots:
            if not isinstance(item, str):
                raise TypeError(f"late lot ids must be strings, got {type(item).__name__}")
            lot = item.strip()
            if not lot:
                raise ValueError("late lot ids must not be empty or blank")
            lots.add(lot)
        in_scope = [c for c in self.cases if scope is None or c.run == scope]
        triaged = {c.lot for c in in_scope}
        open_cases = {c.lot for c in in_scope if c.status in OPEN_STATUSES}
        triaged_total = len(triaged & lots)
        open_total = len(open_cases & lots)
        return CaseCoverage(
            run=scope,
            denominator_run=denom_run,
            late_total=len(lots),
            triaged_total=triaged_total,
            open_total=open_total,
            triaged_coverage=_coverage_rate(triaged_total, len(lots)),
            open_coverage=_coverage_rate(open_total, len(lots)),
            uncovered_lots=tuple(sorted(lots - triaged)),
            without_open_case_lots=tuple(sorted(lots - open_cases)),
        )

    def verify_all(self) -> list[str]:
        """case_ids that fail verification: not well-formed, or the seal
        no longer matches their content."""
        return [c.case_id for c in self.cases if not c.verify()]

    def to_json(self) -> dict[str, Any]:
        return self.model_dump(mode="json")

    @classmethod
    def from_json(cls, payload: dict[str, Any]) -> CaseBook:
        """Load a book. A missing version stays ``cases/v0``.

        ``CaseBook()`` in code is ``cases/v1``. A file that omits
        ``book_version`` was written when the default was v0, and a case
        that omits ``cases_version`` follows its book. That matches
        ``normalizeCaseBook`` on the Cases page.
        """
        if not isinstance(payload, dict):
            return cls.model_validate(payload)
        data = dict(payload)
        data.setdefault("book_version", "cases/v0")
        cases = data.get("cases")
        if isinstance(cases, list):
            filled: list[Any] = []
            for item in cases:
                if isinstance(item, dict) and "cases_version" not in item:
                    filled.append({**item, "cases_version": data["book_version"]})
                else:
                    filled.append(item)
            data["cases"] = filled
        return cls.model_validate(data)

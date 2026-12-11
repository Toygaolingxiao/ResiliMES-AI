"""Candidate-31 timestamp anchoring contracts for cases.

Candidate 1 made history timestamps monotonic along the chain, but
nothing anchored them to the case stamps: ``add_note(at=<past>)``
moved ``updated_at`` before ``created_at`` and the seal still
verified, ``lots()`` then reported the case as older than it is.
These contracts pin the anchors (validator) and the write-path guard
(``updated_at`` never moves backwards, which the validator alone
cannot see because it never sees the previous value).
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from resilimes.explain.cases import Case, CaseBook, StatusEvent
from resilimes.explain.schema import RunRef

RUN = RunRef(seed=1, horizon_sec=172800.0, policy="baseline", label="baseline")
T0 = "2026-11-14T00:00:00Z"
T1 = "2026-11-14T01:00:00Z"
T2 = "2026-11-14T02:00:00Z"
# The same instant as T1, spelled in another offset.
T1_JST = "2026-11-14T10:00:00+09:00"


def _book(created_at: str = T0) -> tuple[CaseBook, Case]:
    return CaseBook().add_case(
        lot="LOT-1",
        run=RUN,
        title="late",
        severity="major",
        severity_reason="reason",
        created_at=created_at,
    )


def _case_kwargs(**overrides):
    kwargs = {
        "case_id": "case-0001",
        "lot": "LOT-1",
        "run": RUN,
        "title": "late",
        "severity": "major",
        "severity_reason": "reason",
        "created_at": T1,
        "updated_at": T1,
    }
    kwargs.update(overrides)
    return kwargs


def test_updated_at_before_created_at_is_rejected():
    with pytest.raises(ValidationError, match="before created_at"):
        Case(**_case_kwargs(updated_at=T0))


def test_history_starting_before_created_at_is_rejected():
    history = (StatusEvent(previous=None, status="open", at=T0),)
    with pytest.raises(ValidationError, match="before created_at"):
        Case(**_case_kwargs(history=history))


def test_history_ending_after_updated_at_is_rejected():
    history = (
        StatusEvent(previous=None, status="open", at=T1),
        StatusEvent(previous="open", status="investigating", at=T2),
    )
    with pytest.raises(ValidationError, match="after updated_at"):
        Case(**_case_kwargs(history=history, status="investigating"))


def test_anchors_compare_instants_not_strings():
    # created/updated spelled in JST, history in UTC, same instants.
    history = (StatusEvent(previous=None, status="open", at=T1),)
    case = Case(**_case_kwargs(created_at=T1_JST, updated_at=T1_JST, history=history))
    assert case.sealed().verify()


def test_add_note_cannot_move_updated_at_before_creation():
    book, case = _book(created_at=T1)
    with pytest.raises(ValueError, match="must not go backwards"):
        book.add_note(case.case_id, "backdated", at=T0)


def test_add_note_cannot_move_updated_at_backwards_after_an_update():
    book, case = _book()
    book = book.add_note(case.case_id, "called the bay", at=T2)
    with pytest.raises(ValueError, match="must not go backwards"):
        book.add_note(case.case_id, "older note", at=T1)


def test_transition_cannot_move_updated_at_backwards_after_a_note():
    # The history chain alone would accept T1 (it follows creation at
    # T0); only the write-path guard sees the note at T2.
    book, case = _book()
    book = book.add_note(case.case_id, "called the bay", at=T2)
    with pytest.raises(ValueError, match="must not go backwards"):
        book.transition(case.case_id, "investigating", at=T1)


def test_equal_stamp_writes_are_allowed():
    book, case = _book(created_at=T1)
    book = book.add_note(case.case_id, "same instant", at=T1_JST)
    book = book.transition(case.case_id, "investigating", at=T1)
    updated = book.get(case.case_id)
    assert updated.updated_at == T1
    assert updated.verify()


def test_forward_writes_still_work_and_verify():
    book, case = _book()
    book = book.transition(case.case_id, "investigating", at=T1)
    book = book.add_note(case.case_id, "progress", at=T2)
    updated = book.get(case.case_id)
    assert updated.updated_at == T2
    assert updated.verify()
    assert book.lots()[0].latest_updated_at == T2


def test_from_json_rejects_a_book_with_backdated_updated_at():
    book, _case = _book(created_at=T1)
    payload = book.to_json()
    payload["cases"][0]["updated_at"] = T0
    with pytest.raises(ValidationError, match="before created_at"):
        CaseBook.from_json(payload)


def test_tampered_updated_at_no_longer_verifies():
    # The original bug: the seal does not cover timestamps, so this
    # used to verify. Validation runs first now.
    book, case = _book(created_at=T1)
    forged = book.get(case.case_id).model_copy(update={"updated_at": T0})
    assert not forged.verify()
    with pytest.raises(ValidationError):
        forged.sealed()


def test_anchors_apply_to_cases_v0_too():
    with pytest.raises(ValidationError, match="before created_at"):
        Case(**_case_kwargs(cases_version="cases/v0", updated_at=T0))


def test_updated_before_created_compares_instants_not_strings():
    # 09:30+09:00 is 00:30Z, before created_at T1 (01:00Z), although
    # the string sorts after it.
    with pytest.raises(ValidationError, match="before created_at"):
        Case(**_case_kwargs(updated_at="2026-11-14T09:30:00+09:00"))

"""Candidate-1 hardening contracts for cases.

Three holes, each reproduced on main before the fix:

1. ``model_copy`` skips validators, so an object assembled that way
   could be sealed over illegal content (a forbidden history chain, an
   empty title) and ``verify()`` returned True on the self-consistent
   hash. ``sealed()`` must refuse, and ``verify()`` must not bless it.
2. ``_check_history`` never compared event timestamps, so a history
   that goes backwards in time loaded and verified. The seal does not
   cover timestamps, so validation is the only guard.
3. ``_parse_iso`` accepted ``-00:00`` (and ``-0000`` / ``-00``), which
   RFC 3339 defines as "local offset unknown", silently reading it as
   UTC.
"""

from __future__ import annotations

import hashlib

import pytest
from pydantic import ValidationError

from resilimes.explain.cases import Case, CaseBook, StatusEvent
from resilimes.explain.schema import RunRef, canonical_json

RUN = RunRef(seed=1, horizon_sec=172800.0, policy="baseline", label="baseline")
T0 = "2026-11-14T00:00:00Z"
T1 = "2026-11-14T01:00:00Z"
T2 = "2026-11-14T02:00:00Z"


def _case_kwargs(**overrides):
    kwargs = {
        "case_id": "case-0001",
        "lot": "LOT-1",
        "run": RUN,
        "title": "late",
        "severity": "major",
        "severity_reason": "reason",
        "created_at": T0,
        "updated_at": T0,
    }
    kwargs.update(overrides)
    return kwargs


def _hand_sealed(case: Case) -> Case:
    """Seal the way the old ``sealed()`` did: hash only, no validation."""
    digest = hashlib.sha256(canonical_json(case.body()).encode("utf-8")).hexdigest()
    return case.model_copy(update={"content_hash": f"sha256:{digest}"})


ILLEGAL_CHAIN = (
    StatusEvent(previous=None, status="open", at=T0),
    StatusEvent(previous="open", status="resolved", at=T1),
    # resolved -> investigating is not in TRANSITIONS.
    StatusEvent(previous="resolved", status="investigating", at=T2),
)


def test_sealed_refuses_an_illegal_history_chain():
    case = Case(**_case_kwargs())
    forged = case.model_copy(update={"history": ILLEGAL_CHAIN, "status": "investigating"})
    with pytest.raises(ValidationError):
        forged.sealed()


def test_sealed_refuses_other_invalid_content():
    case = Case(**_case_kwargs())
    with pytest.raises(ValidationError):
        case.model_copy(update={"title": ""}).sealed()


def test_verify_rejects_a_hand_sealed_illegal_chain():
    case = Case(**_case_kwargs())
    forged = _hand_sealed(
        case.model_copy(update={"history": ILLEGAL_CHAIN, "status": "investigating"})
    )
    assert forged.content_hash  # the hash does match the body
    assert not forged.verify()


def test_verify_rejects_a_hand_sealed_invalid_case():
    case = Case(**_case_kwargs())
    forged = _hand_sealed(case.model_copy(update={"title": ""}))
    assert not forged.verify()


def test_verify_rejects_a_seal_over_unnormalized_content():
    # Validation strips text fields, so a hand seal computed over the
    # unstripped body is not a seal sealed() would ever mint: verify()
    # must compare against the validated body, not the raw one.
    case = Case(**_case_kwargs())
    padded = _hand_sealed(case.model_copy(update={"title": " late "}))
    assert padded.content_hash != case.sealed().content_hash
    assert not padded.verify()


def test_verify_rejects_a_hand_sealed_nan_lateness():
    case = Case(**_case_kwargs())
    forged = _hand_sealed(case.model_copy(update={"lateness_min": float("nan")}))
    assert not forged.verify()


def test_verify_all_flags_the_forged_case():
    book = CaseBook()
    book, good = book.add_case(
        lot="LOT-1",
        run=RUN,
        title="late",
        severity="major",
        severity_reason="reason",
        created_at=T0,
    )
    forged = _hand_sealed(
        good.model_copy(update={"history": ILLEGAL_CHAIN, "status": "investigating"})
    )
    book = book.model_copy(update={"cases": (forged,)})
    assert book.verify_all() == [good.case_id]


def test_normal_book_cases_still_verify():
    book = CaseBook()
    book, case = book.add_case(
        lot="LOT-1",
        run=RUN,
        title="late",
        severity="major",
        severity_reason="reason",
        created_at=T0,
    )
    book = book.transition(case.case_id, "investigating", at=T1)
    book = book.transition(case.case_id, "resolved", at=T2)
    assert book.verify_all() == []
    assert all(c.verify() for c in book.cases)


REVERSED_CHAIN = (
    StatusEvent(previous=None, status="open", at=T2),
    StatusEvent(previous="open", status="investigating", at=T1),
)


def test_history_timestamps_must_not_go_backwards():
    with pytest.raises(ValidationError, match="backwards"):
        Case(
            **_case_kwargs(
                history=REVERSED_CHAIN,
                status="investigating",
                created_at=T2,
                updated_at=T2,
            )
        )


def test_history_equal_timestamps_are_allowed():
    same_instant = (
        StatusEvent(previous=None, status="open", at=T1),
        StatusEvent(previous="open", status="investigating", at=T1),
    )
    case = Case(
        **_case_kwargs(
            history=same_instant,
            status="investigating",
            created_at=T1,
            updated_at=T1,
        )
    )
    assert case.sealed().verify()


def test_history_order_compares_instants_not_strings():
    # 02:00 at +02:00 is 00:00 UTC: earlier than T0 (00:00Z)? Equal, allowed.
    # 03:00 at +02:00 is 01:00 UTC, after T0. A string compare would
    # order these wrongly across offsets.
    chain = (
        StatusEvent(previous=None, status="open", at="2026-11-14T02:00:00+02:00"),
        StatusEvent(previous="open", status="investigating", at="2026-11-14T03:00:00+02:00"),
    )
    # updated_at is the chain end (03:00+02:00 == T1): the anchor rule
    # rejects a chain ending after updated_at.
    case = Case(**_case_kwargs(history=chain, status="investigating", created_at=T0, updated_at=T1))
    assert case.sealed().verify()
    backwards_across_offsets = (
        StatusEvent(previous=None, status="open", at="2026-11-14T03:00:00+02:00"),
        StatusEvent(previous="open", status="investigating", at="2026-11-14T00:30:00Z"),
    )
    with pytest.raises(ValidationError, match="backwards"):
        Case(
            **_case_kwargs(
                history=backwards_across_offsets,
                status="investigating",
                created_at=T0,
                updated_at=T0,
            )
        )


def test_transition_with_an_earlier_at_is_rejected():
    book = CaseBook()
    book, case = book.add_case(
        lot="LOT-1",
        run=RUN,
        title="late",
        severity="major",
        severity_reason="reason",
        created_at=T1,
    )
    # The write-path guard rejects this before validation runs, with
    # the same ValueError an illegal transition raises.
    with pytest.raises(ValueError, match="backwards"):
        book.transition(case.case_id, "investigating", at=T0)


def test_from_json_rejects_a_time_reversed_book():
    book = CaseBook()
    book, _case = book.add_case(
        lot="LOT-1",
        run=RUN,
        title="late",
        severity="major",
        severity_reason="reason",
        created_at=T0,
    )
    payload = book.to_json()
    payload["cases"][0]["history"] = [
        {"previous": None, "status": "open", "at": T2, "note": "created"},
        {"previous": "open", "status": "investigating", "at": T1, "note": ""},
    ]
    payload["cases"][0]["status"] = "investigating"
    with pytest.raises(ValidationError):
        CaseBook.from_json(payload)


@pytest.mark.parametrize(
    "stamp",
    [
        "2026-11-14T00:00:00-00:00",
        "2026-11-14T00:00:00-0000",
        "2026-11-14T00:00:00-00",
        "2026-11-14T00:00:00-000000",
        "2026-11-14T00:00:00-00:00:00",
        "2026-11-14T00:00:00-00:00:00.0",
        "2026-11-14T00:00:00-00:00:00.5",  # fromisoformat drops the fraction -> UTC
        "2026-11-14T00:00:00-0000.0",
        "2026-11-14T00:00:00-00.0",
    ],
)
def test_negative_zero_offset_is_rejected(stamp):
    with pytest.raises(ValidationError, match="unknown"):
        Case(**_case_kwargs(created_at=stamp, updated_at=stamp))


def test_negative_zero_offset_is_rejected_in_history():
    with pytest.raises(ValidationError, match="unknown"):
        StatusEvent(previous=None, status="open", at="2026-11-14T00:00:00-00:00")


@pytest.mark.parametrize(
    "stamp",
    [
        "2026-11-14T00:00:00Z",
        "2026-11-14T00:00:00+00:00",
        "2026-11-14T00:00:00-00:30",  # a real (negative) offset, not -00:00
        "2026-11-14T00:00:00-00:00:30",  # a real -30s offset
        "2026-11-14T09:00:00+09:00",
    ],
)
def test_real_offsets_still_parse(stamp):
    case = Case(**_case_kwargs(created_at=stamp, updated_at=stamp))
    assert case.sealed().verify()

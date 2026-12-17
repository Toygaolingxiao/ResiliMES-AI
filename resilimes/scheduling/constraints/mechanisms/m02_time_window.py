"""M02 Time-window mask: earliest start, no_start_in_window, no_overlap_window."""

from __future__ import annotations

from dataclasses import dataclass

from ..protocol import CandidateAction, Evidence, Mechanism, StateView
from ..table import ConstraintRow


@dataclass(frozen=True, slots=True)
class TimeWindowRecord:
    """Half-open forbidden time window [starts_at_ms, ends_at_ms) with instance_id."""

    instance_id: str
    starts_at_ms: int
    ends_at_ms: int


def check_m02_time_window(
    row: ConstraintRow,
    action: CandidateAction,
    state: StateView,
) -> list[Evidence]:
    params = row.param_dict()
    semantics = params["semantics"]

    if semantics == "earliest_start":
        key = params.get("earliest_key", row.id)
        evidences: list[Evidence] = []
        for member in action.members:
            earliest_ms = state.get_fact(key, member.lot_id)
            if earliest_ms is None:
                evidences.append(
                    Evidence(
                        row_id=row.id,
                        mechanism=Mechanism.M02_TIME_WINDOW,
                        verdict="unknown",
                        instance_id=member.lot_id,
                        expected="earliest_start_ms present",
                        actual="None",
                        legacy_ids=row.legacy_ids,
                    )
                )
            elif action.starts_at_ms < earliest_ms:
                evidences.append(
                    Evidence(
                        row_id=row.id,
                        mechanism=Mechanism.M02_TIME_WINDOW,
                        verdict="denied",
                        instance_id=member.lot_id,
                        expected=f"starts_at_ms >= {earliest_ms}",
                        actual=str(action.starts_at_ms),
                        legacy_ids=row.legacy_ids,
                    )
                )
        return evidences

    source_key = params.get("window_source_key", row.id)
    windows = state.get_fact(source_key, action.tool_id)
    if windows is None:
        return [
            Evidence(
                row_id=row.id,
                mechanism=Mechanism.M02_TIME_WINDOW,
                verdict="unknown",
                instance_id=action.tool_id,
                expected="time windows present",
                actual="None",
                legacy_ids=row.legacy_ids,
            )
        ]

    evidences = []
    for win in windows:
        if semantics == "no_start_in_window":
            if win.starts_at_ms <= action.starts_at_ms < win.ends_at_ms:
                evidences.append(
                    Evidence(
                        row_id=row.id,
                        mechanism=Mechanism.M02_TIME_WINDOW,
                        verdict="denied",
                        instance_id=win.instance_id,
                        expected=f"starts_at_ms not in [{win.starts_at_ms}, {win.ends_at_ms})",
                        actual=str(action.starts_at_ms),
                        legacy_ids=row.legacy_ids,
                    )
                )
        elif (
            semantics == "no_overlap_window"
            and action.starts_at_ms < win.ends_at_ms
            and win.starts_at_ms < action.ends_at_ms
        ):
            # Half-open [a, b) overlaps [c, d) iff a < d and c < b.
            evidences.append(
                Evidence(
                    row_id=row.id,
                    mechanism=Mechanism.M02_TIME_WINDOW,
                    verdict="denied",
                    instance_id=win.instance_id,
                    expected=f"no overlap with [{win.starts_at_ms}, {win.ends_at_ms})",
                    actual=f"[{action.starts_at_ms}, {action.ends_at_ms})",
                    legacy_ids=row.legacy_ids,
                )
            )
    return evidences

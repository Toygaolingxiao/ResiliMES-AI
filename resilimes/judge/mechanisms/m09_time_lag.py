"""M09 Time-lag window (Q-time max lag, min lag, nested instances, open-window shield)."""

from __future__ import annotations

from dataclasses import dataclass

from ..protocol import CandidateAction, Evidence, Mechanism, StateView
from ..table import ConstraintRow


@dataclass(frozen=True, slots=True)
class TimeLagWindowRecord:
    """Single active or upcoming time-lag window instance."""

    instance_id: str
    target_step_id: str
    opened_at_ms: int | None
    limit_ms: int | None
    min_remaining_ms: int = 0
    anchor_mode: str = "END_TO_START"


def check_m09_time_lag(
    row: ConstraintRow,
    action: CandidateAction,
    state: StateView,
) -> list[Evidence]:
    params = row.param_dict()
    direction = params["direction"]
    source_key = params.get("window_source_key", "m09_windows")
    use_shield = bool(params.get("use_shield", True))
    evidences: list[Evidence] = []

    for member in action.members:
        windows = state.get_fact(source_key, member.lot_id)
        if windows is None:
            evidences.append(
                Evidence(
                    row_id=row.id,
                    mechanism=Mechanism.M09_TIME_LAG,
                    verdict="unknown",
                    instance_id=member.lot_id,
                    expected="time-lag windows sequence present (use empty tuple () if none)",
                    actual="None",
                    legacy_ids=row.legacy_ids,
                )
            )
            continue
        for win in windows:
            if win.opened_at_ms is None or win.limit_ms is None:
                evidences.append(
                    Evidence(
                        row_id=row.id,
                        mechanism=Mechanism.M09_TIME_LAG,
                        verdict="unknown",
                        instance_id=win.instance_id,
                        expected="opened_at_ms and limit_ms present",
                        actual=f"opened={win.opened_at_ms}, limit={win.limit_ms}",
                        legacy_ids=row.legacy_ids,
                    )
                )
                continue

            if member.step_id == win.target_step_id:
                anchor = (
                    action.ends_at_ms
                    if win.anchor_mode in ("END_TO_END", "START_TO_END")
                    else action.starts_at_ms
                )
                elapsed = anchor - win.opened_at_ms
                if direction == "max" and elapsed > win.limit_ms:
                    evidences.append(
                        Evidence(
                            row_id=row.id,
                            mechanism=Mechanism.M09_TIME_LAG,
                            verdict="denied",
                            instance_id=win.instance_id,
                            expected=f"elapsed <= {win.limit_ms}",
                            actual=str(elapsed),
                            legacy_ids=row.legacy_ids,
                        )
                    )
                elif direction == "min" and elapsed < win.limit_ms:
                    evidences.append(
                        Evidence(
                            row_id=row.id,
                            mechanism=Mechanism.M09_TIME_LAG,
                            verdict="denied",
                            instance_id=win.instance_id,
                            expected=f"elapsed >= {win.limit_ms}",
                            actual=str(elapsed),
                            legacy_ids=row.legacy_ids,
                        )
                    )
            elif direction == "max" and use_shield:
                deadline = win.opened_at_ms + win.limit_ms
                projected = action.ends_at_ms + win.min_remaining_ms
                if projected > deadline:
                    evidences.append(
                        Evidence(
                            row_id=row.id,
                            mechanism=Mechanism.M09_TIME_LAG,
                            verdict="denied",
                            instance_id=win.instance_id,
                            expected=f"projected_arrival <= {deadline}",
                            actual=str(projected),
                            legacy_ids=row.legacy_ids,
                        )
                    )

    return evidences

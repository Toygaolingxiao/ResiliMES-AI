"""Independent recompute of ScheduleOutput against ScheduleInput.

Does not call schedule internals, workspace indexes, or solver caches.
"""

from __future__ import annotations

from dataclasses import dataclass

from resilimes.contracts.input import ScheduleInput
from resilimes.contracts.output import PRODUCTION_EVENT_KINDS, ScheduleOutput
from resilimes.judge.table import ConstraintTable


@dataclass(frozen=True, slots=True)
class ValidationIssue:
    """One hard violation or dual-view mismatch."""

    code: str
    detail: str


@dataclass(frozen=True, slots=True)
class ValidationReport:
    """Result of validate_output. A plan with issues must not become ACTIVE."""

    issues: tuple[ValidationIssue, ...]
    unknown_count: int = 0

    @property
    def ok(self) -> bool:
        return not self.issues and self.unknown_count == 0


def validate_output(
    inp: ScheduleInput,
    table: ConstraintTable,
    out: ScheduleOutput,
) -> ValidationReport:
    """Recompute hash binding, dual-view bijection, and unscheduled exclusion."""
    _ = table
    issues: list[ValidationIssue] = []

    if out.meta.input_hash != inp.meta.input_hash:
        issues.append(
            ValidationIssue(
                "ERR_VAL_INPUT_HASH",
                f"output input_hash {out.meta.input_hash!r} != cut {inp.meta.input_hash!r}",
            )
        )
    if out.meta.snapshot_id != inp.meta.snapshot_id:
        issues.append(
            ValidationIssue(
                "ERR_VAL_SNAPSHOT",
                f"output snapshot_id {out.meta.snapshot_id!r} != cut {inp.meta.snapshot_id!r}",
            )
        )

    tool_prod: dict[tuple[str, str, int], tuple[str, str | None, str | None, str, int, int]] = {}
    for tool in out.tool_schedules:
        for event in tool.events:
            if event.starts_at_ms >= event.ends_at_ms:
                issues.append(
                    ValidationIssue(
                        "ERR_VAL_INTERVAL",
                        f"tool event {event.event_id} has empty interval",
                    )
                )
            if event.event_kind not in PRODUCTION_EVENT_KINDS:
                continue
            if tuple(m.lot_id for m in event.lot_members) != event.lot_ids:
                issues.append(
                    ValidationIssue(
                        "ERR_VAL_LOT_IDS",
                        f"tool event {event.event_id} lot_ids do not match lot_members",
                    )
                )
            for member in event.lot_members:
                key = (member.lot_id, member.step_id, member.pass_count)
                if key in tool_prod:
                    issues.append(
                        ValidationIssue(
                            "ERR_VAL_DUP_TOOL_INSTANCE",
                            f"duplicate production instance {key}",
                        )
                    )
                tool_prod[key] = (
                    event.load_id or "",
                    event.tool_id,
                    event.unit_id,
                    event.event_kind,
                    event.starts_at_ms,
                    event.ends_at_ms,
                )

    lot_prod: dict[tuple[str, str, int], tuple[str, str | None, str | None, str, int, int]] = {}
    for plan in out.lot_plans:
        for lot_event in plan.events:
            if lot_event.event_kind not in PRODUCTION_EVENT_KINDS:
                continue
            key = (lot_event.lot_id, lot_event.step_id, lot_event.pass_count)
            if key in lot_prod:
                issues.append(
                    ValidationIssue(
                        "ERR_VAL_DUP_LOT_INSTANCE",
                        f"duplicate lot production instance {key}",
                    )
                )
            lot_prod[key] = (
                lot_event.load_id or "",
                lot_event.target_tool_id,
                lot_event.target_unit_id,
                lot_event.event_kind,
                lot_event.starts_at_ms,
                lot_event.ends_at_ms,
            )

    if set(tool_prod) != set(lot_prod):
        issues.append(
            ValidationIssue(
                "ERR_VAL_DUAL_VIEW_SET",
                "what-next and where-next production instance sets differ",
            )
        )
    else:
        for key, tool_fields in tool_prod.items():
            if lot_prod[key] != tool_fields:
                issues.append(
                    ValidationIssue(
                        "ERR_VAL_DUAL_VIEW_FIELDS",
                        f"dual-view fields differ for {key}",
                    )
                )

    placed = set(tool_prod)
    for item in out.unscheduled:
        key = (item.lot_id, item.step_id, item.pass_count)
        if key in placed:
            issues.append(
                ValidationIssue(
                    "ERR_VAL_UNSCHEDULED_PLACED",
                    f"unscheduled instance {key} also appears in production events",
                )
            )

    return ValidationReport(issues=tuple(issues))

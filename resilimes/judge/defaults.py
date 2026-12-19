"""Default Wave-1 constraint table loaded at schedule startup."""

from __future__ import annotations

from resilimes.contracts.common import KVPair
from resilimes.contracts.input import ScheduleInput
from resilimes.judge.protocol import Mechanism, SourceLayer
from resilimes.judge.table import (
    ConstraintRow,
    ConstraintTable,
    PackMeta,
    validate_and_build_table,
)


def default_constraint_table(
    inp: ScheduleInput,
    *,
    pack_id: str = "default-wave1-v1",
) -> ConstraintTable:
    """Build the current Wave-1 default table (M02/M03/M09/M12)."""
    rows = (
        ConstraintRow(
            id="m02.lot_ready",
            mechanism=Mechanism.M02_TIME_WINDOW,
            name="Lot earliest ready bound",
            source_layer=SourceLayer.STANDARD,
            hardness="hard",
            enabled=True,
            params=(
                KVPair("semantics", "earliest_start"),
                KVPair("earliest_key", "earliest_start"),
            ),
        ),
        ConstraintRow(
            id="m02.pm_no_overlap",
            mechanism=Mechanism.M02_TIME_WINDOW,
            name="Planned maintenance no-overlap",
            source_layer=SourceLayer.STANDARD,
            hardness="hard",
            enabled=True,
            params=(
                KVPair("semantics", "no_overlap_window"),
                KVPair("window_source_key", "pm"),
            ),
        ),
        ConstraintRow(
            id="m03.route_precedence",
            mechanism=Mechanism.M03_ROUTE_STACK,
            name="Route precedence and flow stack",
            source_layer=SourceLayer.STANDARD,
            hardness="hard",
            enabled=True,
        ),
        ConstraintRow(
            id="m09.qtime_max",
            mechanism=Mechanism.M09_TIME_LAG,
            name="Maximum time-lag window",
            source_layer=SourceLayer.SEMI_GENERIC,
            hardness="hard",
            enabled=True,
            params=(KVPair("direction", "max"), KVPair("window_source_key", "m09_windows")),
        ),
        ConstraintRow(
            id="m12.due_tardiness",
            mechanism=Mechanism.M12_SOFT_PRIORITY,
            name="Order due tardiness penalty",
            source_layer=SourceLayer.STANDARD,
            hardness="soft",
            enabled=True,
            params=(KVPair("weight", 1.0), KVPair("penalty_kind", "tardiness")),
        ),
    )
    return validate_and_build_table(rows, PackMeta(pack_id=pack_id, source=inp.meta.source_kind))

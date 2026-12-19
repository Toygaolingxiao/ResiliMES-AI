"""Schedule startup: hydrate state from the cut and load the constraint table."""

from __future__ import annotations

from resilimes.contracts.input import ScheduleInput
from resilimes.judge.defaults import default_constraint_table
from resilimes.judge.table import ConstraintTable
from resilimes.state.hydrate import hydrate_from_cut
from resilimes.state.model import SchedulingState


def build_initial_state_and_table(
    inp: ScheduleInput,
    *,
    pack_id: str = "default-wave1-v1",
) -> tuple[SchedulingState, ConstraintTable]:
    """Hydrate L2 state from the cut and load the default constraint table."""
    return hydrate_from_cut(inp), default_constraint_table(inp, pack_id=pack_id)

"""M01 Eligibility mask: set intersection + override priority + generic inhibit table."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from ..protocol import CandidateAction, Evidence, Mechanism, StateView
from ..table import ConstraintRow


@dataclass(frozen=True, slots=True)
class InhibitRuleRecord:
    """Generic wildcard inhibit rule (C15 eight key shapes unified into nullable keys)."""

    rule_id: str
    product_id: str | None = None
    route_id: str | None = None
    step_id: str | None = None
    tool_id: str | None = None
    machine_recipe_id: str | None = None
    process_def_id: str | None = None
    sub_lot_type: str | None = None
    effective_from_ms: int | None = None
    effective_until_ms: int | None = None

    def matches(
        self,
        action: CandidateAction,
        lot_product_id: str | None,
        lot_route_id: str | None,
        step_id: str,
    ) -> bool:
        if self.effective_from_ms is not None and action.starts_at_ms < self.effective_from_ms:
            return False
        if self.effective_until_ms is not None and action.starts_at_ms >= self.effective_until_ms:
            return False
        if self.product_id is not None and self.product_id != lot_product_id:
            return False
        if self.route_id is not None and self.route_id != lot_route_id:
            return False
        if self.step_id is not None and self.step_id != step_id:
            return False
        if self.tool_id is not None and self.tool_id != action.tool_id:
            return False
        if (
            self.machine_recipe_id is not None
            and self.machine_recipe_id != action.machine_recipe_id
        ):
            return False
        if self.process_def_id is not None and self.process_def_id != action.process_def_id:
            return False
        return not (self.sub_lot_type is not None and self.sub_lot_type != action.sub_lot_type)


def evaluate_m01_group(
    rows: Sequence[ConstraintRow],
    action: CandidateAction,
    state: StateView,
) -> list[Evidence]:
    """Evaluate all active M01 rows respecting override priority and intersection semantics."""
    override_rows = [r for r in rows if r.mode == "override"]
    intersect_rows = [r for r in rows if r.mode == "intersect"]

    active_rows: list[ConstraintRow] = []
    if override_rows:
        winner = max(override_rows, key=lambda r: (r.priority, r.id))
        active_rows.append(winner)
    active_rows.extend(intersect_rows)

    evidences: list[Evidence] = []
    for row in active_rows:
        evidences.extend(_check_single_m01_row(row, action, state))
    return evidences


def _check_single_m01_row(
    row: ConstraintRow,
    action: CandidateAction,
    state: StateView,
) -> list[Evidence]:
    params = row.param_dict()
    kind = params["kind"]
    source_key = params.get("source_key", row.id)

    if kind == "allow_tools":
        allowed_tools = params.get("tool_ids")
        if allowed_tools is None:
            allowed_tools = state.get_fact("m01_allow_tools", source_key)
        if allowed_tools is None:
            return [
                Evidence(
                    row_id=row.id,
                    mechanism=Mechanism.M01_ELIGIBILITY,
                    verdict="unknown",
                    instance_id=None,
                    expected="allow_tools set present",
                    actual="None",
                    legacy_ids=row.legacy_ids,
                )
            ]
        allowed_set = set(allowed_tools)
        if not allowed_set or action.tool_id not in allowed_set:
            return [
                Evidence(
                    row_id=row.id,
                    mechanism=Mechanism.M01_ELIGIBILITY,
                    verdict="denied",
                    instance_id=None,
                    expected=f"tool in {sorted(allowed_set)}",
                    actual=action.tool_id,
                    legacy_ids=row.legacy_ids,
                )
            ]
        return []

    if kind == "deny_tools":
        denied_tools = params.get("tool_ids")
        if denied_tools is None:
            denied_tools = state.get_fact("m01_deny_tools", source_key)
        if denied_tools is None:
            return [
                Evidence(
                    row_id=row.id,
                    mechanism=Mechanism.M01_ELIGIBILITY,
                    verdict="unknown",
                    instance_id=None,
                    expected="deny_tools set present",
                    actual="None",
                    legacy_ids=row.legacy_ids,
                )
            ]
        if action.tool_id in set(denied_tools):
            return [
                Evidence(
                    row_id=row.id,
                    mechanism=Mechanism.M01_ELIGIBILITY,
                    verdict="denied",
                    instance_id=None,
                    expected=f"tool not in {sorted(set(denied_tools))}",
                    actual=action.tool_id,
                    legacy_ids=row.legacy_ids,
                )
            ]
        return []

    if kind == "allow_recipes":
        allowed_recipes = params.get("recipe_ids")
        if allowed_recipes is None:
            allowed_recipes = state.get_fact("m01_allow_recipes", source_key)
        if allowed_recipes is None:
            return [
                Evidence(
                    row_id=row.id,
                    mechanism=Mechanism.M01_ELIGIBILITY,
                    verdict="unknown",
                    instance_id=None,
                    expected="allow_recipes set present",
                    actual="None",
                    legacy_ids=row.legacy_ids,
                )
            ]
        allowed_set = set(allowed_recipes)
        if not allowed_set or action.logical_recipe_id not in allowed_set:
            return [
                Evidence(
                    row_id=row.id,
                    mechanism=Mechanism.M01_ELIGIBILITY,
                    verdict="denied",
                    instance_id=None,
                    expected=f"recipe in {sorted(allowed_set)}",
                    actual=action.logical_recipe_id,
                    legacy_ids=row.legacy_ids,
                )
            ]
        return []

    if kind == "location":
        target_loc = params.get("location_id")
        if target_loc is None:
            target_loc = state.get_fact("m01_target_location", source_key)
        tool_loc = state.get_fact("tool_location", action.tool_id)
        if target_loc is None or tool_loc is None:
            return [
                Evidence(
                    row_id=row.id,
                    mechanism=Mechanism.M01_ELIGIBILITY,
                    verdict="unknown",
                    instance_id=None,
                    expected=f"location={target_loc!r}",
                    actual=f"tool_location={tool_loc!r}",
                    legacy_ids=row.legacy_ids,
                )
            ]
        if tool_loc != target_loc:
            return [
                Evidence(
                    row_id=row.id,
                    mechanism=Mechanism.M01_ELIGIBILITY,
                    verdict="denied",
                    instance_id=None,
                    expected=f"tool_location == {target_loc!r}",
                    actual=str(tool_loc),
                    legacy_ids=row.legacy_ids,
                )
            ]
        return []

    if kind == "inhibit_table":
        table_key = params.get("inhibit_table_key", source_key)
        rules = state.get_fact("inhibit_rules", table_key)
        if rules is None:
            return [
                Evidence(
                    row_id=row.id,
                    mechanism=Mechanism.M01_ELIGIBILITY,
                    verdict="unknown",
                    instance_id=None,
                    expected="inhibit_rules table present",
                    actual="None",
                    legacy_ids=row.legacy_ids,
                )
            ]
        exceptions: set[tuple[str, str]] = set(state.get_fact("inhibit_exceptions", table_key, ()))
        hits: list[Evidence] = []
        for idx, member in enumerate(action.members):
            prod = action.product_ids[idx] if idx < len(action.product_ids) else None
            route = action.route_ids[idx] if idx < len(action.route_ids) else None
            for rule in rules:
                if rule.matches(action, prod, route, member.step_id):
                    if (rule.rule_id, member.lot_id) in exceptions:
                        continue
                    hits.append(
                        Evidence(
                            row_id=row.id,
                            mechanism=Mechanism.M01_ELIGIBILITY,
                            verdict="denied",
                            instance_id=rule.rule_id,
                            expected="not inhibited",
                            actual=f"inhibited({member.lot_id}, {action.tool_id})",
                            legacy_ids=row.legacy_ids,
                        )
                    )
        return hits

    return []

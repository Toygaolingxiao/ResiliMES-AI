"""Thin master-data validation checklist (#137 F3 / DEV_ARCHITECTURE §4.3).

Runs on SMT2020 ``Fab`` and the sample ``Plant``. Produces a machine-readable
issue list plus a one-page summary. Does not version master data or sync SAP.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Literal

from resilimes.config import ROOT
from resilimes.domain.models import Plant
from resilimes.domain.plant import load_sample
from resilimes.smt.fab import Fab, load_fab

Severity = Literal["error", "warning"]
Source = Literal["smt2020", "sample"]


@dataclass(frozen=True)
class Issue:
    """One validation finding."""

    code: str
    severity: Severity
    source: Source
    message: str
    entity: str = ""
    detail: dict[str, Any] | None = None

    def public(self) -> dict[str, Any]:
        row = asdict(self)
        if row["detail"] is None:
            del row["detail"]
        return row


@dataclass(frozen=True)
class Report:
    """Issue list plus counts for a one-page summary."""

    source: Source
    issues: tuple[Issue, ...]

    @property
    def errors(self) -> int:
        return sum(1 for item in self.issues if item.severity == "error")

    @property
    def warnings(self) -> int:
        return sum(1 for item in self.issues if item.severity == "warning")

    def summary(self) -> dict[str, Any]:
        by_code: dict[str, int] = {}
        for item in self.issues:
            by_code[item.code] = by_code.get(item.code, 0) + 1
        return {
            "source": self.source,
            "errors": self.errors,
            "warnings": self.warnings,
            "total": len(self.issues),
            "by_code": by_code,
        }

    def public(self) -> dict[str, Any]:
        return {
            "summary": self.summary(),
            "issues": [item.public() for item in self.issues],
        }


def validate_fab(fab: Fab, *, source: Source = "smt2020") -> Report:
    """Checklist on an in-memory SMT fab (routes, Q-time, setup, families)."""
    found: list[Issue] = []
    n_fam = len(fab.families)
    used_recipes: dict[int, set[int]] = {}

    for route in fab.routes:
        steps = len(route.cycle)
        for index in range(steps):
            fam = route.family[index]
            if fam < 0 or fam >= n_fam:
                found.append(
                    Issue(
                        code="route_family_missing",
                        severity="error",
                        source=source,
                        entity=route.route_id,
                        message=f"step {index}: family index {fam} out of range",
                        detail={"step": index, "family": fam},
                    )
                )
            elif fab.families[fam].tools <= 0:
                found.append(
                    Issue(
                        code="family_no_tools",
                        severity="error",
                        source=source,
                        entity=fab.families[fam].name,
                        message=f"route {route.route_id} step {index} has no tools",
                        detail={"route": route.route_id, "step": index},
                    )
                )
            if route.cycle[index] <= 0.0:
                found.append(
                    Issue(
                        code="cycle_time_empty",
                        severity="error",
                        source=source,
                        entity=route.route_id,
                        message=f"step {index}: cycle time is empty or zero",
                        detail={"step": index, "cycle": route.cycle[index]},
                    )
                )
            recipe = route.recipe[index]
            if fam >= 0:
                used_recipes.setdefault(fam, set()).add(recipe)
            limit = route.cqt_limit[index]
            target = route.cqt_target[index]
            if limit > 0.0 and (target < 0 or target >= steps or target <= index):
                found.append(
                    Issue(
                        code="qtime_target_mismatch",
                        severity="error",
                        source=source,
                        entity=route.route_id,
                        message=(
                            f"step {index}: CQT limit {limit}s but target "
                            f"{target} is not a later step on the route"
                        ),
                        detail={"step": index, "target": target, "limit_s": limit},
                    )
                )

    # Setup edges: every non-blank route recipe should have at least one inbound
    # edge on its family (from blank or another recipe).
    for fam, recipes in used_recipes.items():
        for recipe in recipes:
            if recipe == 0:
                continue
            has_edge = any(f == fam and dst == recipe for (f, _src, dst) in fab.setup)
            if not has_edge:
                name = fab.recipe_name[recipe] if recipe < len(fab.recipe_name) else str(recipe)
                fam_name = fab.families[fam].name
                found.append(
                    Issue(
                        code="setup_edge_missing",
                        severity="warning",
                        source=source,
                        entity=fam_name,
                        message=f"no setup edge into recipe {name!r} on {fam_name}",
                        detail={"family": fam_name, "recipe": name, "recipe_id": recipe},
                    )
                )

    return Report(source=source, issues=tuple(found))


def validate_plant(plant: Plant, *, source: Source = "sample") -> Report:
    """Checklist on the sample bay: capability coverage and Q-time endpoints."""
    found: list[Issue] = []
    caps: dict[str, list[str]] = {}
    for tool in plant.equipment:
        for cap in tool.capability:
            caps.setdefault(cap, []).append(tool.equipment_id)

    products = plant.product_map()
    for product in plant.products:
        for step in product.route:
            capability = step.capability
            process = step.process_time_min
            if process <= 0:
                found.append(
                    Issue(
                        code="cycle_time_empty",
                        severity="error",
                        source=source,
                        entity=product.product_id,
                        message=f"step {step.step}: process_time_min empty or zero",
                        detail={"step": step.step, "process_time_min": process},
                    )
                )
            if capability and not caps.get(capability):
                found.append(
                    Issue(
                        code="capability_missing",
                        severity="error",
                        source=source,
                        entity=product.product_id,
                        message=(f"step {step.step}: no equipment with capability {capability!r}"),
                        detail={"step": step.step, "capability": capability},
                    )
                )

    step_names: dict[str, set[str]] = {}
    for product in plant.products:
        step_names[product.product_id] = {step.step for step in product.route}

    for rule in plant.qtime_rules:
        names = step_names.get(rule.product_id, set())
        if rule.product_id not in products:
            found.append(
                Issue(
                    code="qtime_product_missing",
                    severity="error",
                    source=source,
                    entity=rule.rule_id,
                    message=f"Q-time rule references unknown product {rule.product_id}",
                )
            )
            continue
        for endpoint, label in ((rule.from_step, "from_step"), (rule.to_step, "to_step")):
            if endpoint not in names:
                found.append(
                    Issue(
                        code="qtime_target_mismatch",
                        severity="error",
                        source=source,
                        entity=rule.rule_id,
                        message=f"Q-time {label} {endpoint!r} not on product route",
                        detail={"product_id": rule.product_id, label: endpoint},
                    )
                )
        if rule.max_min <= 0:
            found.append(
                Issue(
                    code="qtime_limit_empty",
                    severity="error",
                    source=source,
                    entity=rule.rule_id,
                    message="Q-time max_min is empty or zero",
                )
            )

    for job in plant.jobs:
        for tool_id in job.preferred_equipment:
            if tool_id not in {item.equipment_id for item in plant.equipment}:
                found.append(
                    Issue(
                        code="preferred_tool_missing",
                        severity="warning",
                        source=source,
                        entity=job.job_id,
                        message=f"preferred equipment {tool_id} not in plant",
                    )
                )

    return Report(source=source, issues=tuple(found))


def validate_smt2020() -> Report:
    """Run the checklist on the loaded SMT2020 fab."""
    return validate_fab(load_fab())


def validate_sample() -> Report:
    """Run the checklist on ``data/sample``."""
    from datetime import UTC, datetime

    plant = load_sample(ROOT / "data" / "sample", datetime(2026, 10, 22, tzinfo=UTC))
    return validate_plant(plant)


def validate_all() -> dict[str, Any]:
    """Both datasets: machine-readable reports + combined summary."""
    smt = validate_smt2020()
    sample = validate_sample()
    return {
        "smt2020": smt.public(),
        "sample": sample.public(),
        "summary": {
            "smt2020": smt.summary(),
            "sample": sample.summary(),
            "errors": smt.errors + sample.errors,
            "warnings": smt.warnings + sample.warnings,
        },
    }

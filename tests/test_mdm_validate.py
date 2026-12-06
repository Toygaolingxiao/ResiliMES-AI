"""Master-data validation checklist (#137 F3)."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime

from resilimes.config import ROOT
from resilimes.domain.models import RouteStep
from resilimes.domain.plant import load_sample
from resilimes.mdm.validate import (
    validate_all,
    validate_fab,
    validate_plant,
    validate_sample,
    validate_smt2020,
)
from resilimes.smt.fab import load_fab


def test_smt2020_checklist_runs() -> None:
    report = validate_smt2020()
    assert report.source == "smt2020"
    summary = report.summary()
    assert summary["total"] == len(report.issues)
    assert "by_code" in summary
    # Published extract should not have hard route/Q-time errors.
    hard = {item.code for item in report.issues if item.severity == "error"}
    assert "route_family_missing" not in hard
    assert "qtime_target_mismatch" not in hard


def test_sample_checklist_runs() -> None:
    report = validate_sample()
    assert report.source == "sample"
    assert report.errors == 0


def test_validate_all_combines_summaries() -> None:
    payload = validate_all()
    assert payload["summary"]["errors"] == (
        payload["smt2020"]["summary"]["errors"] + payload["sample"]["summary"]["errors"]
    )


def test_poisoned_fab_cycle_and_qtime_are_caught() -> None:
    fab = load_fab()
    route = fab.routes[0]
    bad_cycle = list(route.cycle)
    bad_cycle[0] = 0.0
    bad_limit = list(route.cqt_limit)
    bad_target = list(route.cqt_target)
    bad_limit[0] = 3600.0
    bad_target[0] = -1
    poisoned = replace(
        route,
        cycle=bad_cycle,
        cqt_limit=bad_limit,
        cqt_target=bad_target,
    )
    routes = list(fab.routes)
    routes[0] = poisoned
    fab_bad = replace(fab, routes=routes)
    codes = {item.code for item in validate_fab(fab_bad).issues}
    assert "cycle_time_empty" in codes
    assert "qtime_target_mismatch" in codes


def test_poisoned_sample_capability_and_qtime_are_caught() -> None:
    plant = load_sample(ROOT / "data" / "sample", datetime(2026, 10, 22, tzinfo=UTC))
    product = plant.products[0]
    bad_steps = [
        RouteStep(
            step=step.step,
            capability="no_such_capability",
            process_time_min=0,
            setup_family=step.setup_family,
            step_no=step.step_no,
        )
        if i == 0
        else step
        for i, step in enumerate(product.route)
    ]
    products = list(plant.products)
    products[0] = product.model_copy(update={"route": bad_steps})
    plant_bad = plant.model_copy(update={"products": products})

    # Break a Q-time endpoint too.
    rules = list(plant_bad.qtime_rules)
    if rules:
        rules[0] = rules[0].model_copy(update={"to_step": "NOT-A-STEP"})
        plant_bad = plant_bad.model_copy(update={"qtime_rules": rules})

    codes = {item.code for item in validate_plant(plant_bad).issues}
    assert "capability_missing" in codes
    assert "cycle_time_empty" in codes
    assert "qtime_target_mismatch" in codes


def test_setup_edge_missing_is_warning() -> None:
    fab = load_fab()
    # Drop every setup edge; recipes that are not blank should warn.
    fab_bad = replace(fab, setup={})
    warnings = [item for item in validate_fab(fab_bad).issues if item.code == "setup_edge_missing"]
    assert warnings
    assert all(item.severity == "warning" for item in warnings)

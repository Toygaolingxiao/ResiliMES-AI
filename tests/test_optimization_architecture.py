"""The fab-wide optimization design stays complete and opt-in.

The document is the contract later implementation PRs follow. This test
locks the section set and the Q-time numbers the propagation code must
match. It does not import the simulator.
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT / "docs" / "design" / "OPTIMIZATION_ARCHITECTURE.md"

REQUIRED_HEADINGS = (
    "## Layers and horizons",
    "## Multi-objective",
    "## Exact optimization",
    "## Heuristic engine",
    "## Q-time",
    "## DRL",
    "## Explainability",
    "## Interfaces, module layout, config, rollout",
)


def test_architecture_doc_covers_the_contract() -> None:
    text = DOC.read_text(encoding="utf-8")
    for heading in REQUIRED_HEADINGS:
        assert heading in text, heading
    # Opt-in, and the default dispatch path is named as unchanged.
    assert "RESILIMES_OPT_ENGINE" in text
    assert "`off`" in text
    assert "select_lots" in text
    assert "kpi-baseline" in text
    # Hybrid pieces the survey and the owner both required.
    for token in (
        "CP-SAT",
        "ALNS",
        "QTCR",
        "nested",
        "chained",
        "overlapping",
        "action_mask",
        "FactRegistry",
        "prior exposure",
        "fallback",
    ):
        assert token in text, token


def test_qtime_contract_example_is_in_the_doc() -> None:
    """Propagation tests lock these slack numbers; the doc must keep them."""
    text = DOC.read_text(encoding="utf-8")
    assert "初始绑定窗口是 C\uff0cslack 15" in text
    assert "ES = [0, 22, 32, 42]" in text
    # After the +12 delay at step 1, chain link A is the one that tightens.
    assert "| A | 8 |" in text
    assert "| C | 15 |" in text
    assert "绑定窗口变成 A" in text

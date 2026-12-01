"""Wave 0: style-violation budgets only go down (#121).

Counts must stay within the budgets in VIOLATION_BUDGET.json, and the
budgets themselves must stay at or below the frozen Wave 0 baseline in
VIOLATION_BUDGET_BASELINE.json. Raising a budget therefore requires
updating the baseline file in the same PR, so the raise is visible in
the diff and must be reviewed; the tests cannot check the reason given
for it.
"""

from __future__ import annotations

from resilimes.config import ROOT
from resilimes.design.violations import (
    _iter_css,
    count_spacing_line,
    count_violations,
    load_baseline,
    load_budget,
)

# Frozen metric set: adding, removing, or renaming a metric requires
# updating this set in the same PR. Without it, a metric could be
# deleted from the counter, the budget file, and the baseline file
# together and every set-equality check would still pass.
EXPECTED_METRICS = frozenset(
    {
        "breakpoints_outside_baseline",
        "css_hex_outside_token_defs",
        "css_rgba_outside_token_defs",
        "font_size_outside_text_tokens",
        "js_hex_literals",
        "js_rgba_literals",
        "spacing_outside_legacy_ladder",
    }
)


def test_style_violations_within_budget() -> None:
    budget = load_budget()
    counts = count_violations()
    metrics = budget["metrics"]
    assert set(counts) == set(metrics) == EXPECTED_METRICS, (
        f"metric keys drifted: counts={sorted(counts)} budget={sorted(metrics)} "
        f"expected={sorted(EXPECTED_METRICS)}"
    )
    over = {
        name: {"count": counts[name], "budget": metrics[name]["budget"]}
        for name in counts
        if counts[name] > metrics[name]["budget"]
    }
    assert not over, f"style violations exceeded budget (ratchet only descends): {over}"


def test_budgets_do_not_exceed_baseline() -> None:
    budget = load_budget()
    baseline = load_baseline()
    base_metrics = baseline["metrics"]
    metrics = budget["metrics"]
    assert set(metrics) == set(base_metrics) == EXPECTED_METRICS, (
        "metric keys drifted from the frozen baseline: "
        f"budget={sorted(metrics)} baseline={sorted(base_metrics)} "
        f"expected={sorted(EXPECTED_METRICS)}"
    )
    # Budgets are counts: non-integer values would compare silently
    # (e.g. a float baseline of 112.5 still caps the count at 112.5).
    assert all(type(v) is int for v in base_metrics.values()), (
        f"baseline values must be integers: {base_metrics}"
    )
    assert all(type(m["budget"]) is int for m in metrics.values()), (
        f"budget values must be integers: { {k: m['budget'] for k, m in metrics.items()} }"
    )
    raised = {
        name: {"budget": metrics[name]["budget"], "baseline": base_metrics[name]}
        for name in metrics
        if metrics[name]["budget"] > base_metrics[name]
    }
    assert not raised, (
        "budgets raised above the frozen Wave 0 baseline "
        "(update VIOLATION_BUDGET_BASELINE.json in the same PR and state "
        f"the reason in the PR body): {raised}"
    )


def test_spacing_counter_counts_shorthand_and_ignores_border() -> None:
    """11(c): the spacing counter's ruler has its own fixtures (G2/G4).

    Border widths are not spacing, and shorthand counts every position.
    Each case is one line as count_violations() sees it; expected values
    are direct counts on the literal strings below. Cases marked
    [live] are verbatim lines from the counted CSS files; the rest are
    synthetic shapes chosen to pin the ruler's edge behaviour
    (calc, negative, !important, decimal, comments).
    """
    cases = [
        # (line, expected off-ladder px count)
        ("border-top: 1px solid var(--line);", 0),
        ("border-bottom: 1px solid var(--line); padding: 5px 8px;", 1),
        ("border: 1px solid var(--line);", 0),
        ("padding: 6px 14px;", 2),
        ("gap: 10px 18px;", 2),
        ("padding: 10px 16px 10px;", 2),
        ("margin: 8px 16px;", 0),
        ("top: 3px;", 1),
        ("padding-top: 5px;", 1),
        ("margin: 0 auto;", 0),
        ("padding: 8px 10px 10px;", 2),
        ("inset: 2px 4px;", 1),
        ("padding: 6px 14px; margin: 2px;", 3),
        ("padding: 0 16px 6px;", 1),  # [live] styles.css:340
        ("margin: 2px 0 0 102px;", 2),  # [live] styles.css:864
        (".tl-filters { padding: 8px 10px 10px; }", 2),  # [live] timeline.css:85
        ("padding: 6px 4px 6px 18px; border-bottom: 1px solid var(--line);", 3),
        (
            "th, td { padding: 6px 8px; border-bottom: 1px solid var(--line); text-align: left; }",
            1,
        ),  # [live] styles.css:983
        ("padding: calc(4px + 6px);", 1),
        ("margin: 0 -16px;", 0),
        ("margin: 0 -2px;", 1),
        ("padding: 6px 14px !important;", 2),
        ("padding: 6.4px;", 1),
        ("margin: 4.0px;", 0),
        ("/* padding: 6px 14px; */", 0),
        ("padding: 6px; /* top: 3px; */", 1),
        # [live] fab.css:17, whole line: margin 0/-16 -> 0, padding 10/16/10 -> 2
        (
            "  margin: 0 -16px; padding: 10px 16px 10px; background: var(--card); border-bottom: 1px solid var(--line);",
            2,
        ),
    ]
    # Pin the case list itself: emptying the cases would otherwise pass.
    assert len(cases) >= 27, f"fixture cases were cut down to {len(cases)}"
    for line, expected in cases:
        assert count_spacing_line(line) == expected, (
            f"{line!r}: expected {expected}, got {count_spacing_line(line)}"
        )


def test_counted_css_file_set_is_exact() -> None:
    """11(c): the counter's wiring is pinned, not just its ruler (G2/G4).

    Dropping a file from _iter_css() would silently undercount while
    every line-level fixture still passed; this test fails if the
    counted file set changes without this test changing too.
    """
    names = sorted(p.name for p in _iter_css())
    assert names == ["fab.css", "report.css", "styles.css", "timeline.css"], (
        f"counted CSS file set drifted: {names}"
    )


def test_text_warning_contrast_clears_aa() -> None:
    from resilimes.design.tokens import text_contrast_rows, text_warning_contrast_rows

    rows = text_warning_contrast_rows()
    assert rows, "expected scripted --text-warning contrast rows"
    fails = [(label, bg, ratio) for label, bg, ratio in rows if ratio < 4.5]
    assert not fails, f"--text-warning fails AA text contrast: {fails}"

    all_rows = text_contrast_rows()
    assert all_rows, "expected semantic contrast rows from tokens.json"
    text_fails = [r for r in all_rows if r["min_ratio"] == 4.5 and r["ratio"] < r["min_ratio"]]
    graphic_groups: dict[tuple[str, str], list[dict]] = {}
    for r in all_rows:
        if r["min_ratio"] != 3.0:
            continue
        graphic_groups.setdefault((r["theme"], r["token"]), []).append(r)
    graphic_fails = [
        (theme, token, rows)
        for (theme, token), rows in graphic_groups.items()
        if not any(row["ratio"] >= row["min_ratio"] for row in rows)
    ]
    assert not text_fails, f"text-* tokens fail AA contrast: {text_fails[:6]}"
    assert not graphic_fails, f"graphic-* tokens fail non-text contrast: {graphic_fails}"


def test_dark_status_aliases_keep_their_role() -> None:
    """Dark overrides must not paint idle as PM, or run pills with the light accent fill."""
    styles = (ROOT / "resilimes" / "demo" / "static" / "styles.css").read_text(encoding="utf-8")
    fab = (ROOT / "resilimes" / "demo" / "static" / "fab.css").read_text(encoding="utf-8")
    assert "--idle-dot: var(--chart-gantt-pm)" not in styles
    assert "--line-strong: var(--muted)" not in styles
    assert 'html[data-theme="dark"] .fx-pill.st-run' not in fab


def test_chart_gantt_keeps_nine_distinct_fills() -> None:
    """Wave 1c: Schedule Viewer states stay nine hues — do not collapse into five."""
    import json

    tokens = json.loads((ROOT / "docs" / "design" / "tokens.json").read_text(encoding="utf-8"))
    states = (
        "gantt-processing",
        "gantt-scheduled",
        "gantt-reserved",
        "gantt-waiting",
        "gantt-transport",
        "gantt-setup",
        "gantt-down",
        "gantt-pm",
        "gantt-idle",
    )
    for theme in ("light", "dark"):
        chart = tokens["chart"][theme]
        fills = [chart[name]["value"].lower() for name in states]
        assert len(fills) == 9
        assert len(set(fills)) == 9, f"{theme} gantt fills collapsed: {fills}"
    css = (ROOT / "resilimes" / "demo" / "static" / "design" / "tokens.css").read_text(
        encoding="utf-8"
    )
    for name in states:
        assert f"--chart-{name}:" in css
    # Workshop tool states use fab-*, not timeline gantt-*
    styles = (ROOT / "resilimes" / "demo" / "static" / "styles.css").read_text(encoding="utf-8")
    assert "var(--chart-fab-down)" in styles or "var(--chart-fab-run)" in styles


_GANTT_STATES = (
    "processing",
    "scheduled",
    "reserved",
    "waiting",
    "transport",
    "setup",
    "down",
    "pm",
    "idle",
)


def _relative_luminance(hex_value: str) -> float:
    h = hex_value.lstrip("#")
    channels = [int(h[i : i + 2], 16) / 255 for i in (0, 2, 4)]

    def linear(c: float) -> float:
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (linear(c) for c in channels)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _contrast(a: str, b: str) -> float:
    la, lb = _relative_luminance(a), _relative_luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def _timeline_js() -> str:
    return (
        ROOT / "resilimes" / "demo" / "static" / "product" / "timeline" / "timeline.js"
    ).read_text(encoding="utf-8")


def _js_object_block(js: str, const_name: str) -> str:
    import re

    match = re.search(rf"const {const_name} = \{{(.*?)\}};", js, re.DOTALL)
    assert match, f"{const_name} not found in timeline.js"
    return match.group(1)


def test_chart_gantt_bar_ink_clears_aa() -> None:
    """Wave 1c fix: bar label ink is chosen per state x theme and clears AA.

    The old binary BAR_INK_LIGHT split left dark-theme idle at 1.91:1,
    scheduled at 2.29:1 and transport at 2.53:1 (12px text needs 4.5:1).
    This recomputes every pair from tokens.json plus the BAR_INK table in
    timeline.js, and pins INK_FALLBACK to the light-theme token values.
    """
    import json
    import re

    tokens = json.loads((ROOT / "docs" / "design" / "tokens.json").read_text(encoding="utf-8"))
    js = _timeline_js()
    # The table must name its picks as (light, dark) tuples per state.
    picks = {
        state: (m.group(1), m.group(2))
        for state in _GANTT_STATES
        for m in [
            re.search(
                rf'{state}: \{{ light: "(light|dark)", dark: "(light|dark)" \}}',
                _js_object_block(js, "BAR_INK"),
            )
        ]
        if m
    }
    assert set(picks) == set(_GANTT_STATES), f"BAR_INK must cover all nine states: {picks}"

    fails = []
    for theme in ("light", "dark"):
        chart = tokens["chart"][theme]
        inks = {
            "light": chart["gantt-ink-light"]["value"],
            "dark": chart["gantt-ink-dark"]["value"],
        }
        for state in _GANTT_STATES:
            fill = chart[f"gantt-{state}"]["value"]
            ink = inks[picks[state][0 if theme == "light" else 1]]
            ratio = _contrast(fill, ink)
            if ratio < 4.5:
                fails.append((theme, state, fill, ink, round(ratio, 2)))
    assert not fails, f"bar ink below AA 4.5:1: {fails}"

    # Fallback parity: with the theme layer gone, barInk uses the
    # light-theme assignment; the hexes must equal the token values.
    consts = dict(re.findall(r'const (INK_\w+_HEX) = "(#[0-9a-fA-F]{6})";', js))
    fallback = dict(re.findall(r"(\w+): (INK_\w+_HEX),", _js_object_block(js, "INK_FALLBACK")))
    assert set(fallback) == set(_GANTT_STATES), f"INK_FALLBACK states: {sorted(fallback)}"
    light_inks = {
        "light": tokens["chart"]["light"]["gantt-ink-light"]["value"].lower(),
        "dark": tokens["chart"]["light"]["gantt-ink-dark"]["value"].lower(),
    }
    for state in _GANTT_STATES:
        expected = light_inks[picks[state][0]]
        actual = consts[fallback[state]].lower()
        assert actual == expected, f"INK_FALLBACK[{state}]={actual} != light token ink {expected}"


def test_timeline_fill_fallback_matches_tokens() -> None:
    """FILL_FALLBACK is a second copy of the palette: pin it to tokens.json."""
    import json
    import re

    tokens = json.loads((ROOT / "docs" / "design" / "tokens.json").read_text(encoding="utf-8"))
    block = _js_object_block(_timeline_js(), "FILL_FALLBACK")
    fallback = dict(re.findall(r'(\w+): "(#[0-9a-fA-F]{6})",', block))
    assert set(fallback) == set(_GANTT_STATES), f"FILL_FALLBACK states: {sorted(fallback)}"
    for state in _GANTT_STATES:
        token_value = tokens["chart"]["light"][f"gantt-{state}"]["value"].lower()
        assert fallback[state].lower() == token_value, (
            f"FILL_FALLBACK[{state}]={fallback[state]} != token {token_value}"
        )

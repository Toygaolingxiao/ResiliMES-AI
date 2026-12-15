"""Wave 0: style-violation budgets only go down (#121).

Counts must stay within the budgets in VIOLATION_BUDGET.json, and the
budgets themselves must stay at or below the frozen Wave 0 baseline in
VIOLATION_BUDGET_BASELINE.json. Raising a budget therefore requires
updating the baseline file in the same PR, so the raise is visible in
the diff and must be reviewed; the tests cannot check the reason given
for it. Since candidate 18 the baseline file's bytes are additionally
hash-pinned (BASELINE_SHA256 below): editing the baseline file without
updating the pinned hash fails CI. The pin is drift detection, not a
lock — a same-PR hash update, deletion of the hash test, or an edit to
the test/loader code still relies on human review of the diff.
"""

from __future__ import annotations

from resilimes.config import ROOT
from resilimes.design.violations import (
    BASELINE_PATH,
    _iter_css,
    count_color_line,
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

# Candidate 18 / M5b — baseline drift detection (not a lock). The SHA-256
# is over the raw bytes of VIOLATION_BUDGET_BASELINE.json as committed;
# recompute it with `sha256sum docs/design/VIOLATION_BUDGET_BASELINE.json`
# AFTER all edits to that file are final, and paste the full 64 hex digits
# here. Changing the baseline file without updating this constant fails CI;
# updating the constant in the same PR is the deliberate, reviewable act
# for a legitimate re-baseline (record it in the baseline file's history
# and state the reason in the PR body). The pin stops silent JSON-only
# edits only: a same-PR constant update, deletion of the hash test, or an
# edit to the test/loader code still passes CI and relies on human review.
BASELINE_SHA256 = "6d5afb2efa41fcd057f923e80a7310bfb7c01702365a3cf8c7fb3af6e8c796bd"


def test_baseline_file_matches_pinned_hash() -> None:
    """Candidate 18 / M5b: the baseline file's bytes must match the pin.

    Reads the raw bytes, independently of load_baseline() (a tampered
    loader must not be able to feed the hash its own values).
    """
    import hashlib

    actual = hashlib.sha256(BASELINE_PATH.read_bytes()).hexdigest()
    assert actual == BASELINE_SHA256, (
        "VIOLATION_BUDGET_BASELINE.json changed without updating "
        "BASELINE_SHA256 in this file "
        f"(actual {actual}); a baseline change is a deliberate, reviewable "
        "act — update the pin in the same PR, record the change in the "
        "baseline file's history, and state the reason in the PR body"
    )


def test_spacing_ladder_sets_are_pinned() -> None:
    """Candidate 18 / 1g: the counter's ladders are literal frozen sets.

    Widening any of these sets silently lowers counts (budgets only check
    count <= budget), and no fixture pins every value — so the sets
    themselves are pinned here. Like the baseline hash pin, this is
    drift detection, not a lock: widening a set and updating this test
    in the same PR still passes CI and relies on human review of the diff.
    """
    from resilimes.design.violations import (
        _ALLOWED_FONT,
        _ALLOWED_SPACE,
        _BASELINE_BP,
    )

    assert {0, 4, 8, 12, 16} == _ALLOWED_SPACE, f"_ALLOWED_SPACE drifted: {_ALLOWED_SPACE}"
    assert {12.0, 13.0, 14.0, 16.0, 28.0, 32.0} == _ALLOWED_FONT, (
        f"_ALLOWED_FONT drifted: {_ALLOWED_FONT}"
    )
    assert {1500, 1440, 1320, 1279, 1023} == _BASELINE_BP, f"_BASELINE_BP drifted: {_BASELINE_BP}"


def test_budget_and_baseline_paths_are_pinned() -> None:
    """Candidate 18 / 1c-1d: the budget/baseline paths are pinned values.

    Pointing a loader at another file (or at the budget file itself) would
    make budget <= baseline trivially true; the paths must be exactly
    these, and both files must be regular files (no symlinks).
    """
    from resilimes.design.violations import BUDGET_PATH

    assert BUDGET_PATH == ROOT / "docs" / "design" / "VIOLATION_BUDGET.json", (
        f"BUDGET_PATH drifted: {BUDGET_PATH}"
    )
    assert BASELINE_PATH == (ROOT / "docs" / "design" / "VIOLATION_BUDGET_BASELINE.json"), (
        f"BASELINE_PATH drifted: {BASELINE_PATH}"
    )
    for path in (BUDGET_PATH, BASELINE_PATH):
        assert path.is_file() and not path.is_symlink(), f"{path} must be a regular file"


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
        "(update VIOLATION_BUDGET_BASELINE.json in the same PR, update the "
        "BASELINE_SHA256 pin to the new file bytes, and state "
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
        # Candidate 18 / M6: newly covered property forms (off-ladder unless noted).
        ("grid-gap: 10px;", 1),
        ("grid-row-gap: 10px;", 1),
        ("grid-column-gap: 10px;", 1),
        ("border-spacing: 2px 6px;", 2),
        ("padding-inline: 6px 14px;", 2),
        ("padding-inline-start: 5px;", 1),
        ("margin-block-end: 5px;", 1),
        ("inset-inline: 2px 4px;", 1),
        ("scroll-padding: 10px 18px;", 2),
        ("scroll-margin: 6px;", 1),
        ("scroll-padding-top: 3px;", 1),
        ("scroll-margin-top: 3px;", 1),
        ("scroll-padding-inline: 6px;", 1),
        ("scroll-margin-block-end: 5px;", 1),
        ("scroll-padding: 4px;", 0),  # on-ladder: proves nothing about the branch
        ("margin-block: 16px;", 0),  # on-ladder: proves nothing about the branch
        ("grid-gap: 8px;", 0),  # on-ladder: proves nothing about the branch
        ("border-inline: 1px solid var(--line);", 0),  # border is not spacing
        ("grid-template-columns: repeat(2, minmax(0, 1fr));", 0),  # template, not spacing
        ("--padding-inline: 6px;", 0),  # custom property, not a declaration
        ("background-clip: padding-box;", 0),  # "padding" without a colon after it
        # Candidate 18 / 1g-iii: pre-existing row-gap/column-gap branches had no case.
        ("row-gap: 10px;", 1),
        ("column-gap: 10px;", 1),
        # Candidate 18 / 1g-i: ladder-boundary values, off-ladder by behaviour.
        ("padding: 1px;", 1),
        ("margin: 24px;", 1),
        # Side-suffix coverage for the new scroll branches (left/right/bottom).
        ("scroll-padding-left: 11px;", 1),
        ("scroll-margin-right: 7px;", 1),
        ("scroll-padding-bottom: 9px;", 1),
        # Logical-suffix coverage (inline-end / block-start / bare block).
        ("margin-inline-end: 7px;", 1),
        ("inset-block-start: 3px;", 1),
        ("inset-block: 10px;", 1),
        # PM re-review (contract): AM must-fix case missed in the first
        # 31 — scroll-margin-inline had no exact-form case.
        ("scroll-margin-inline: 6px;", 1),
        # PM re-review (contract): AM must-fix anti-case missed in the
        # first 31 — "inset" inside a box-shadow value is not an inset:
        # declaration (no colon after the keyword).
        ("box-shadow: inset 0 0 0 1px var(--line);", 0),
    ]
    # Pin the case list itself: emptying the cases would otherwise pass.
    assert len(cases) >= 60, f"fixture cases were cut down to {len(cases)}"
    for line, expected in cases:
        assert count_spacing_line(line) == expected, (
            f"{line!r}: expected {expected}, got {count_spacing_line(line)}"
        )


def test_color_counter_exempts_only_the_token_definition_segment() -> None:
    """Candidate 21 R1: a leading token definition must not hide the
    rest of its line. The old whole-line skip counted every case below
    that starts with "--" as (0, 0)."""
    # The definition's own value is exempt, with or without ";".
    assert count_color_line("  --ink: #0f172a;") == (0, 0)
    assert count_color_line("  --ink: #0f172a") == (0, 0)
    assert count_color_line("  --veil: rgba(15, 23, 42, 0.5);") == (0, 0)
    # Literals after the definition on the same line are counted.
    assert count_color_line("--ink: #0f172a; color: #f00;") == (1, 0)
    assert count_color_line("--ink: #0f172a; background: rgba(1, 2, 3, 0.4);") == (0, 1)
    # Successive definitions are each exempt for their own segment.
    assert count_color_line("--a: #fff; --b: #000; color: #f00;") == (1, 0)
    # A definition closed by "}" (no ";") still exposes what follows.
    assert count_color_line("--ink: #0f172a } .a { color: #f00; }") == (1, 0)
    # Ordinary declaration lines are unchanged.
    assert count_color_line("color: #f00; border-color: rgba(1, 2, 3, 0.4);") == (1, 1)
    # Single-line comments are stripped, as in count_spacing_line.
    assert count_color_line("--ink: #0f172a; /* was #f00 */") == (0, 0)


def test_counted_css_file_set_is_exact() -> None:
    """11(c): the counter's wiring is pinned, not just its ruler (G2/G4).

    Dropping a file from _iter_css() would silently undercount while
    every line-level fixture still passed; this test fails if the
    counted file set changes without this test changing too.
    Candidate 18: paths (not just basenames) are pinned, the counted
    files must be regular files (no symlinks), and static/design/ must
    hold exactly the three known files (the _skip_token_emit exclusion
    would otherwise let a whole file escape all seven metrics).
    Candidate 18 AM review: the inventory below is a full recursive
    listing (files and directories, any suffix), not a *.css glob —
    a subdirectory file (design/sub/evil.css) or a JS file
    (design/evil.js) escaped the earlier glob-only assertion, and
    a symlinked subdirectory escapes rglob descent but still shows
    up as an entry in this listing. The content of the hand-written
    theme-colors.js is pinned separately by
    test_theme_colors_js_matches_pinned_hash below (candidate 21).
    Candidate 18 PM review (H-2b): the name list alone does not stop
    a same-name symlink swap — every entry must also be a regular
    file, and design/ itself must be a real directory, not a symlink.
    """
    from resilimes.design.violations import STATIC

    names = sorted(str(p.relative_to(STATIC)) for p in _iter_css())
    assert names == [
        "fab.css",
        "product/report/report.css",
        "product/timeline/timeline.css",
        "styles.css",
    ], f"counted CSS file set drifted: {names}"
    for path in _iter_css():
        assert path.is_file() and not path.is_symlink(), f"{path} must be a regular file"
    design_dir = STATIC / "design"
    assert design_dir.is_dir() and not design_dir.is_symlink(), (
        "static/design/ must be a real directory"
    )
    design_entries = sorted(p.relative_to(design_dir).as_posix() for p in design_dir.rglob("*"))
    assert design_entries == ["theme-colors.js", "tokens.css", "tokens.js"], (
        f"unexpected entries under static/design/: {design_entries}"
    )
    for entry in design_dir.rglob("*"):
        assert entry.is_file() and not entry.is_symlink(), f"{entry} must be a regular file"


def test_counted_js_file_set_is_exact() -> None:
    """Candidate 18 PM review: _iter_js() was the unpinned twin of _iter_css().

    No test referenced _iter_js at all, so dropping a JS file from the
    enumeration (e.g. skipping console.js) would silently lower js_hex
    below its budget while every other test still passed. This test is
    the JS mirror of test_counted_css_file_set_is_exact: paths (not
    just basenames) are pinned, and every file must be a regular file.
    The unified shell added ``shell.js`` and ``product/boot.js``; both stay
    in the counted set so dropping either would no longer lower js_hex quietly.
    """
    from resilimes.design.violations import STATIC, _iter_js

    names = sorted(str(p.relative_to(STATIC)) for p in _iter_js())
    assert names == [
        "ai.js",
        "motion.js",
        "product/boot.js",
        "product/cases/cases.js",
        "product/evidence/evidence.js",
        "product/explanation/explanation.js",
        "product/import/import.js",
        "product/quality/quality-report.js",
        "product/quality/quality.js",
        "product/quality/runs.js",
        "product/replay/replay.js",
        "product/report/report.js",
        "product/timeline/timeline.js",
        "shell.js",
        "workshop/console/console.js",
        "workshop/overview/overview.js",
    ], f"counted JS file set drifted: {names}"
    for path in _iter_js():
        assert path.is_file() and not path.is_symlink(), f"{path} must be a regular file"


# Candidate 21 — theme-colors.js content pin (drift detection, not a
# lock). The file is hand-written and excluded from the js_hex count
# (it lives under static/design/), so a hex literal added to it used
# to escape every metric while the suite stayed green. The SHA-256 is
# over the raw bytes as committed; recompute it with
# `sha256sum resilimes/demo/static/design/theme-colors.js` AFTER all
# edits to that file are final. Updating the constant in the same PR
# is the deliberate, reviewable act for a legitimate edit — state the
# reason in the PR body. The pin stops silent content edits only: a
# same-PR constant update or deletion of this test still relies on
# human review of the diff.
THEME_COLORS_SHA256 = "d90faf6e302fe6d19a2af0312947a1be158c60c4ddfea25bf48e545f7eb12d58"


def test_theme_colors_js_matches_pinned_hash() -> None:
    """Candidate 21: theme-colors.js bytes must match the pin.

    Reads the raw bytes directly (not through any loader), and the
    file must be a regular file, not a symlink swap.
    """
    import hashlib

    path = ROOT / "resilimes" / "demo" / "static" / "design" / "theme-colors.js"
    assert path.is_file() and not path.is_symlink(), "theme-colors.js must be a regular file"
    actual = hashlib.sha256(path.read_bytes()).hexdigest()
    assert actual == THEME_COLORS_SHA256, (
        "theme-colors.js changed without updating THEME_COLORS_SHA256 "
        f"in this file (actual {actual}); the file is excluded from "
        "the js_hex count, so its content is hash-pinned — before "
        "updating the pin in the same PR, confirm the diff adds no "
        "colour literal, and state the reason in the PR body"
    )


def test_guard_checklist_file_exists() -> None:
    """Candidate 21 / R9b: the guard file must not delete itself away.

    GUARD_CHECKLIST.json entries pointing at test_guard_checklist.py
    are checked by that file's own tests (self-referential), so
    deleting the file used to remove the guard with the suite still
    green. This assertion lives in a different file: deleting
    test_guard_checklist.py now fails here. Residual: deleting this
    file (test_style_budget.py) too, or emptying either test body,
    still relies on human review of the diff.
    """
    path = ROOT / "tests" / "test_guard_checklist.py"
    assert path.is_file() and not path.is_symlink(), (
        "tests/test_guard_checklist.py is missing or not a regular "
        "file; the guard checklist ratchet must not be removable by "
        "deleting its own test file"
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


# Candidate 21 / R7 — inline styles are outside the CSS/JS counters.
# Product HTML currently carries none; pin that, and pin the one JS
# carrier (overview.js el() + its style: call sites) as a ratchet so
# growth is a deliberate, reviewed edit. docs/ (deck, feedback) is out
# of scope by decision recorded in docs/design/KNOWN_LIMITS.md §2.1;
# runtime node.style.* geometry assignments are likewise not banned.
_PRODUCT_HTML = frozenset(
    {
        "index.html",
        "page.html",
        "product/ai/ai.html",
        "product/cases/cases.html",
        "product/import/import.html",
        "product/quality/quality.html",
        "product/report/report.html",
        "product/timeline/timeline.html",
        "product/verify/verify.html",
        "product/workshop/workshop.html",
    }
)


def test_product_html_has_no_inline_styles() -> None:
    """Candidate 21 / R7: no <style> blocks or style= attrs in product HTML."""
    import re

    static = ROOT / "resilimes" / "demo" / "static"
    found = {
        str(path.relative_to(static))
        for path in static.rglob("*")
        if path.is_file() and path.suffix.lower() in {".html", ".htm", ".xhtml"}
    }
    assert found == set(_PRODUCT_HTML), (
        f"product HTML set drifted: added={sorted(found - _PRODUCT_HTML)} "
        f"removed={sorted(_PRODUCT_HTML - found)}; register new pages here "
        "in the same PR so they enter the inline-style scan"
    )
    offenders: list[str] = []
    for rel in sorted(found):
        text = (static / rel).read_text(encoding="utf-8")
        if re.search(r"<\s*style\b", text, flags=re.IGNORECASE):
            offenders.append(f"{rel}: <style> block")
        if re.search(r"(?<![-\w])style\s*=", text, flags=re.IGNORECASE):
            offenders.append(f"{rel}: style= attribute")
    assert not offenders, (
        "inline styles escape the style counters; move them to a counted "
        "stylesheet:\n" + "\n".join(offenders)
    )


def test_overview_inline_style_carrier_is_pinned() -> None:
    """Candidate 21 / R7: the JS inline-style carrier must not grow silently."""
    import re

    static = ROOT / "resilimes" / "demo" / "static"
    carriers = {
        str(path.relative_to(static))
        for path in static.rglob("*")
        if path.is_file()
        and path.suffix.lower() in {".js", ".mjs", ".cjs"}
        and re.search(
            r"setAttribute(?:NS)?\s*(?:/\*.*?\*/\s*)?\([^)]*?[\"'`]style[\"'`]",
            path.read_text(encoding="utf-8"),
            flags=re.IGNORECASE | re.DOTALL,
        )
    }
    assert carriers == {"workshop/overview/overview.js"}, (
        f"setAttribute('style', ...) carriers drifted: {sorted(carriers)}; "
        "a new carrier needs the same ratchet treatment in the same PR"
    )
    overview = (static / "workshop/overview/overview.js").read_text(encoding="utf-8")
    sites = len(re.findall(r"[\"'`]?\bstyle[\"'`]?\s*:", overview, flags=re.IGNORECASE))
    assert sites <= 20, (
        f"overview.js style: call sites grew to {sites} (pinned at 20); "
        "prefer a class in a counted stylesheet, or raise the pin with "
        "the reason stated in the PR body"
    )


def test_js_inline_style_carriers_are_pinned() -> None:
    """Candidate 21 / R7: JS string inline styles must not grow silently.

    Covers innerHTML-style ``style=`` / ``<style`` literals in JS strings
    (pinned per file) and the cssText/setProperty/createElement('style')
    family (currently zero). Runtime node.style.* assignments and
    string-concatenation carriers remain out of scope; see
    docs/design/KNOWN_LIMITS.md section 2.1.
    """
    import re

    static = ROOT / "resilimes" / "demo" / "static"
    symlinks = [str(path.relative_to(static)) for path in static.rglob("*") if path.is_symlink()]
    assert not symlinks, f"symlinks under static/ escape the scan: {symlinks}"
    style_sites: dict[str, int] = {}
    style_blocks: dict[str, int] = {}
    dom_apis: dict[str, int] = {}
    for path in static.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in {".js", ".mjs", ".cjs"}:
            continue
        rel = str(path.relative_to(static))
        text = path.read_text(encoding="utf-8")
        n = len(re.findall(r"(?<![-\w])style\s*=", text, flags=re.IGNORECASE))
        if n:
            style_sites[rel] = n
        n = len(re.findall(r"<\s*style\b", text, flags=re.IGNORECASE))
        if n:
            style_blocks[rel] = n
        n = len(
            re.findall(
                r"cssText|setProperty\s*\(|createElement\s*\(\s*[\"'`]style[\"'`]"
                r"|adoptedStyleSheets|insertRule\s*\(",
                text,
            )
        )
        if n:
            dom_apis[rel] = n
    assert style_sites == {"workshop/console/console.js": 1}, (
        f"JS inline style= sites drifted: {style_sites}; prefer a class in "
        "a counted stylesheet, or update the pin with the reason in the PR body"
    )
    assert not style_blocks, f"<style> literals in JS strings: {style_blocks}"
    assert not dom_apis, (
        f"cssText/setProperty/createElement('style') family appeared: {dom_apis}; "
        "pin it deliberately in the same PR if it is intended"
    )


def test_counter_patterns_are_ascii_case_insensitive() -> None:
    """Candidate 21: uppercase CSS spellings must not escape counting.

    CSS property names, units, function names, at-rules and media
    features are ASCII case-insensitive, so PADDING: 99PX renders
    exactly like padding: 99px. The five counter patterns (_SPACE,
    _PX_VALUE, _FONT, _BP, _RGBA) carry IGNORECASE|ASCII; _FONT/_BP
    have no line-level helper, so they are pinned directly here.
    Counterexamples pin that on-ladder uppercase values stay uncounted,
    the border guard still works in uppercase, and custom properties
    (case-sensitive by spec) stay out of the spacing count.
    """
    from resilimes.design.violations import _BP, _FONT

    spacing_cases = [
        ("PADDING: 99px;", 1),
        ("padding: 99PX;", 1),
        ("PaDdInG: 99Px;", 1),
        ("PADDING-TOP: 99PX;", 1),
        ("PADDING: 16PX;", 0),
        ("BORDER-TOP: 1PX;", 0),
        ("--PADDING: 99px;", 0),
        ("padding/**/: 99px;", 1),
    ]
    for line, expected in spacing_cases:
        assert count_spacing_line(line) == expected, line
    assert count_color_line("color: RGBA(1, 2, 3, 0.4);") == (0, 1)
    assert count_color_line("--INK: RGBA(1, 2, 3, 0.4); color: RGBA(1, 2, 3, 0.4);") == (0, 1)
    assert _FONT.findall("FONT-SIZE: 99PX;") == ["99"]
    assert _BP.findall("@MEDIA (MAX-WIDTH: 999PX) {") == ["999"]

"""Count style violations against the Wave 0 budget file.

The allowed spacing set is still the legacy token ladder {0,4,8,12,16}
for counting; the owner-locked control/row heights 24/32/40/48 land as
lint targets in Wave 1. Raising any metric above its budget fails CI.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from resilimes.config import ROOT

BUDGET_PATH = ROOT / "docs" / "design" / "VIOLATION_BUDGET.json"
BASELINE_PATH = ROOT / "docs" / "design" / "VIOLATION_BUDGET_BASELINE.json"
STATIC = ROOT / "resilimes" / "demo" / "static"
_TOKEN_EMIT = STATIC / "design"

# CSS property names, units, function names, at-rules and media features
# are ASCII case-insensitive, so the five patterns below carry
# IGNORECASE|ASCII (candidate 21: uppercase spellings used to escape
# counting entirely). _HEX already covers both cases; custom property
# names ARE case-sensitive and _TOKEN_DEF is deliberately unchanged.
_HEX = re.compile(r"#[0-9a-fA-F]{3,8}\b")
_RGBA = re.compile(r"rgba?\([^)]+\)", re.IGNORECASE | re.ASCII)
# A spacing declaration: <property>: <value>, where the property is one of
# padding/margin/gap/row-gap/column-gap/inset/border-spacing, a grid gap
# (grid-gap/grid-row-gap/grid-column-gap), a padding-/margin-/scroll- side
# (top/right/bottom/left), a logical form (padding/margin/inset/
# scroll-padding/scroll-margin with -inline/-block/-inline-start/
# -inline-end/-block-start/-block-end), or a bare top/right/bottom/left
# offset. The (?<![\w-]) guard keeps the property name from matching inside
# a longer name: without it, "border-top: 1px" matched as "top: 1px" and the
# border width was counted as a spacing violation (11(c) fix). Group 1 is
# the whole declaration value, so every px value in it is examined;
# shorthand later positions used to be missed ("padding: 6px 14px" counted
# only the 6).
# Calibre note (candidate 18, 2026-12-03): the set above now covers grid-gap
# (all three forms), border-spacing, and the logical/scroll families listed
# above; the counted files contain none of the newly covered properties
# (verified 2026-12-03 by full read of the four counted files), so the 185
# is unaffected. Still NOT counted, by design: width/height (incl. min-/max- forms), line-height,
# letter-spacing, translate, box-shadow offsets, border widths,
# margin-trim / inset-area / scrollbar-gutter (keywords only, no px), and
# multi-line declarations (line-level scan — see count_spacing_line).
# Also NOT counted, pending a candidate-21 ruling (neither in the set above
# nor excluded by design; incorporating any of them requires re-measuring
# the baseline, never a silent addition), among others: vertical-align,
# border-radius, the outline shorthand, and the dormant shape-margin /
# word-spacing / text-indent / background-position / clip-path: inset(...)
# forms. Instance counts and locations live in docs/design/KNOWN_LIMITS.md
# section 2.3; this comment is not the exhaustive exclusion list, and
# "not counted" does not mean "allowed" — new uses of the pending forms
# still need the ruling and a baseline re-measurement.
_COMMENT = re.compile(r"/\*.*?\*/")
_SPACE = re.compile(
    r"(?<![\w-])(?:grid-row-gap|grid-column-gap|grid-gap|border-spacing|"
    r"(?:padding|margin|inset|scroll-padding|scroll-margin)-"
    r"(?:inline-start|inline-end|block-start|block-end)|"
    r"(?:padding|margin|inset|scroll-padding|scroll-margin)-"
    r"(?:inline|block)|"
    r"(?:padding|margin|scroll-padding|scroll-margin)-"
    r"(?:top|right|bottom|left)|"
    r"padding|margin|gap|row-gap|column-gap|inset|"
    r"scroll-padding|scroll-margin|"
    r"top|right|bottom|left)\s*:([^;{}]*)",
    re.IGNORECASE | re.ASCII,
)
_PX_VALUE = re.compile(r"(\d+(?:\.\d+)?)px", re.IGNORECASE | re.ASCII)
_FONT = re.compile(r"font-size:\s*([\d.]+)px", re.IGNORECASE | re.ASCII)
_BP = re.compile(r"@media[^{]*?(?:max|min)-width:\s*(\d+)px", re.IGNORECASE | re.ASCII)
_TOKEN_DEF = re.compile(r"^\s*--[\w-]+\s*:")

_ALLOWED_SPACE = {0, 4, 8, 12, 16}
_ALLOWED_FONT = {12.0, 13.0, 14.0, 16.0, 28.0, 32.0}
_BASELINE_BP = {1500, 1440, 1320, 1279, 1023}


def load_budget() -> dict[str, Any]:
    return json.loads(BUDGET_PATH.read_text(encoding="utf-8"))


def load_baseline() -> dict[str, Any]:
    """Frozen Wave 0 budget values (see VIOLATION_BUDGET_BASELINE.json).

    The baseline is the ratchet's anchor: budgets may only descend from
    it. Raising a budget without also editing that file fails CI; editing
    the baseline file is itself the deliberate, reviewable act, and the
    test cannot check the reason given for it. The file's bytes are
    additionally hash-pinned (BASELINE_SHA256 in tests/test_style_budget.py):
    editing the file without updating the pinned hash fails CI as well.
    The pin stops silent JSON-only edits; a same-PR hash update, test
    deletion, or loader edit still relies on human review of the diff.
    """
    return json.loads(BASELINE_PATH.read_text(encoding="utf-8"))


def count_spacing_line(line: str) -> int:
    """Count off-ladder px values in spacing declarations on one line.

    Border widths are not spacing ("border-top: 1px" contributes 0), and
    shorthand counts every position ("padding: 6px 14px" contributes 2).
    Single-line /* ... */ comments are stripped first, so a commented-out
    declaration contributes 0; a comment opened on an earlier line is NOT
    stripped (line-level scan — known limitation, no such case in the
    counted files). A declaration split across lines is likewise not
    counted as one declaration (the value on the next line has no property
    name on its line) — known limitation, not fixed by candidate 18.
    Decimal px values are compared as floats ("6.4px"
    counts 1, "4.0px" counts 0); negative values count by magnitude
    ("margin: 0 -2px" counts 1, "margin: 0 -16px" counts 0).
    This is the counter's own ruler, pinned by fixture tests in
    tests/test_style_budget.py (11(c) pins the ruler at line level and
    the counted file set; a count==budget equality assertion is not
    pinned, so silent undercounting still relies on review).
    """
    line = _COMMENT.sub("", line)
    n = 0
    for match in _SPACE.finditer(line):
        for value in _PX_VALUE.findall(match.group(1)):
            if float(value) not in _ALLOWED_SPACE:
                n += 1
    return n


def count_color_line(line: str) -> tuple[int, int]:
    """Count (hex, rgba) literals outside token definitions on one line.

    A token definition ("--x: #fff;") is exempt only for its own
    declaration segment: declarations after it on the same line are
    counted ("--x: #fff; color: #f00;" counts 1 hex). The earlier
    whole-line skip let any literal hide behind a leading token
    definition (candidate 21 R1). Successive token definitions on one
    line are each exempt for their segment. A definition with no
    terminating ";" or "}" on the line exempts the rest of the line
    (its value may continue on the next line — line-level scan, same
    known limitation as count_spacing_line). Single-line comments are
    stripped first, matching count_spacing_line.
    """
    rest = _COMMENT.sub("", line)
    while True:
        match = _TOKEN_DEF.match(rest)
        if not match:
            break
        end = len(rest)
        for terminator in (";", "}"):
            idx = rest.find(terminator, match.end())
            if idx != -1:
                end = min(end, idx)
        if end == len(rest):
            return (0, 0)
        rest = rest[end + 1 :]
    return (len(_HEX.findall(rest)), len(_RGBA.findall(rest)))


def _skip_token_emit(path: Path) -> bool:
    """Exclude the whole design/ subtree from hex-literal budgets.

    That subtree holds the generated design/tokens.* (tokens.css /
    tokens.js, whose contents are pinned by generator-comparison
    tests) — and the hand-written design/theme-colors.js, whose
    contents are hash-pinned by test_theme_colors_js_matches_pinned_hash
    in tests/test_style_budget.py (candidate 21).
    """
    try:
        path.relative_to(_TOKEN_EMIT)
    except ValueError:
        return False
    return True


def _iter_css() -> list[Path]:
    return sorted(p for p in STATIC.rglob("*.css") if not _skip_token_emit(p))


def _iter_js() -> list[Path]:
    return sorted(p for p in STATIC.rglob("*.js") if not _skip_token_emit(p))


def count_violations() -> dict[str, int]:
    css_hex = css_rgba = 0
    for path in _iter_css():
        for line in path.read_text(encoding="utf-8").splitlines():
            hex_n, rgba_n = count_color_line(line)
            css_hex += hex_n
            css_rgba += rgba_n

    js_hex = js_rgba = 0
    for path in _iter_js():
        text = path.read_text(encoding="utf-8")
        js_hex += len(_HEX.findall(text))
        js_rgba += len(_RGBA.findall(text))

    spacing = font = bp = 0
    for path in _iter_css():
        for line in path.read_text(encoding="utf-8").splitlines():
            spacing += count_spacing_line(line)
            for match in _FONT.finditer(line):
                if float(match.group(1)) not in _ALLOWED_FONT:
                    font += 1
            for match in _BP.finditer(line):
                if int(match.group(1)) not in _BASELINE_BP:
                    bp += 1

    return {
        "css_hex_outside_token_defs": css_hex,
        "css_rgba_outside_token_defs": css_rgba,
        "js_hex_literals": js_hex,
        "js_rgba_literals": js_rgba,
        "spacing_outside_legacy_ladder": spacing,
        "font_size_outside_text_tokens": font,
        "breakpoints_outside_baseline": bp,
    }

"""GAP_INVENTORY is a pinned snapshot; its stated counts must not drift.

Candidate 38 (#216 documentation-refresh residual).  The inventory
declares itself a 2026-12-12 snapshot whose addenda do not recount the
tables, yet its totals live in three places — the header line, the
overview table, and the item tables — with nothing pinning them
together.  A recount-only check would still pass if a row were deleted
and the header/overview edited to match, silently rewriting the
snapshot; so the totals are pinned absolutely here as well.  Changing
the inventory on purpose means updating the header, the overview, and
PINNED below in the same PR, where review can see the delta.

Scope limits (stated, not hidden): this guards counts, id structure,
and relative-link targets only.  It does not check whether an item is
still open, the 依据 (evidence) cells' plain-text paths/issue numbers,
link anchors, or same-count swaps of priority/class between rows.
"""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT / "docs" / "roadmap" / "GAP_INVENTORY.md"

# (majors, mediums, items, class A, class B, 高, 中, 低) — 2026-12-12
# snapshot as recounted 2026-12-17.  Note mediums == 高 == 32 today;
# the fields are wired separately below so the coincidence cannot mask
# a swap.
PINNED = (10, 32, 92, 65, 27, 32, 45, 15)

_HEADER = re.compile(
    r"^合计：\*\*(\d+) 个大项目\*\*，\*\*(\d+) 个中项目\*\*，"
    r"\*\*(\d+) 个小项目\*\*（A 类 (\d+) 项，B 类 (\d+) 项）。"
    r"按优先级：高 (\d+)，中 (\d+)，低 (\d+)。",
    re.MULTILINE,
)
_MAJOR = re.compile(r"^## (\d+)\. (.+)$")
_MEDIUM = re.compile(r"^### (\d+)\.(\d+) ")
_ITEM_ID = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")
_OVERVIEW_ROW = re.compile(r"^\| (\d+)\. ([^|]+?) \| (\d+) \| (\d+) \| (\d+) \| (\d+) \|$")


def _parse(text: str) -> dict:
    lines = text.splitlines()
    overview_at = next(i for i, line in enumerate(lines) if line == "## 总览")
    body_at = next(i for i, line in enumerate(lines) if _MAJOR.match(line))

    header = _HEADER.findall("\n".join(lines[:overview_at]))
    assert len(header) == 1, "exactly one 合计 totals line before ## 总览"
    stated = tuple(int(value) for value in header[0])

    overview = []
    for line in lines[overview_at:body_at]:
        match = _OVERVIEW_ROW.match(line)
        if match:
            overview.append(
                (
                    int(match.group(1)),
                    match.group(2).strip(),
                    tuple(int(match.group(i)) for i in range(3, 7)),
                )
            )

    # Body sections only: addendum tables or fenced examples before
    # ## 1. are not inventory rows (the absolute pin catches a row
    # moved out of the body).  Inside the body, any table row whose
    # first cell starts with a digit must parse as an item — malformed
    # rows fail loudly instead of vanishing from the count.
    majors: list[tuple[int, str]] = []
    mediums: list[tuple[int, int]] = []
    items: list[tuple[int, int, int, str, str]] = []
    current_major: int | None = None
    current_medium: tuple[int, int] | None = None
    for offset, line in enumerate(lines[body_at:], start=body_at + 1):
        major = _MAJOR.match(line)
        if major:
            current_major = int(major.group(1))
            majors.append((current_major, major.group(2).strip()))
            current_medium = None
            continue
        medium = _MEDIUM.match(line)
        if medium:
            current_medium = (int(medium.group(1)), int(medium.group(2)))
            assert current_medium[0] == current_major, (
                f"line {offset}: medium {current_medium} under major {current_major}"
            )
            mediums.append(current_medium)
            continue
        if line.startswith("|") and re.match(r"\|\s*\d", line):
            cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
            assert len(cells) == 6, (
                f"line {offset}: item row must have 6 cells, got {len(cells)}: {line[:80]}"
            )
            item_id = _ITEM_ID.match(cells[0])
            assert item_id, f"line {offset}: malformed item id {cells[0]!r}"
            assert cells[3] in {"高", "中", "低"}, f"line {offset}: unknown priority {cells[3]!r}"
            assert cells[4] in {"A", "B"}, f"line {offset}: unknown class {cells[4]!r}"
            item = (
                int(item_id.group(1)),
                int(item_id.group(2)),
                int(item_id.group(3)),
                cells[3],
                cells[4],
            )
            assert (item[0], item[1]) == current_medium, (
                f"line {offset}: item {cells[0]} sits under medium {current_medium}"
            )
            items.append(item)
    return {
        "stated": stated,
        "overview": overview,
        "majors": majors,
        "mediums": mediums,
        "items": items,
    }


def test_gap_inventory_counts_match_body() -> None:
    parsed = _parse(DOC.read_text(encoding="utf-8"))
    majors, mediums, items = parsed["majors"], parsed["mediums"], parsed["items"]
    assert items, "no item rows found — parser or document shape changed"

    assert [major for major, _name in majors] == list(range(1, len(majors) + 1)), (
        f"major headings not sequential from 1: {majors}"
    )
    # Mediums sequential within each major, in file order; every medium
    # holds at least one item; item ids sequential within each medium,
    # in file order (no renumbering gaps, duplicates, or reordering).
    for major, _name in majors:
        own = [medium for a, medium in mediums if a == major]
        assert own == list(range(1, len(own) + 1)), (
            f"mediums under major {major} not sequential: {own}"
        )
    for section in mediums:
        indexes = [index for a, b, index, _p, _c in items if (a, b) == section]
        assert indexes == list(range(1, len(indexes) + 1)), (
            f"items in {section} not sequential from 1: {indexes}"
        )

    priorities = Counter(priority for *_rest, priority, _c in items)
    classes = Counter(klass for *_rest, _p, klass in items)
    recount = (
        len(majors),
        len(mediums),
        len(items),
        classes["A"],
        classes["B"],
        priorities["高"],
        priorities["中"],
        priorities["低"],
    )
    fields = "(majors, mediums, items, A, B, 高, 中, 低)"
    assert recount == PINNED, (
        f"GAP_INVENTORY body drifted from the pinned snapshot {fields}: "
        f"recount={recount}, pinned={PINNED}. If this edit is intended, "
        "update the header line, the overview table, and PINNED in "
        "tests/test_gap_inventory_doc.py in the same PR."
    )
    assert parsed["stated"] == recount, (
        f"GAP_INVENTORY header totals {fields}={parsed['stated']} "
        f"!= body recount={recount}; fix the 合计 line"
    )

    overview = parsed["overview"]
    assert [(major, name) for major, name, _cells in overview] == majors, (
        "overview rows (order and names) must match the major headings"
    )
    for major, _name, cells in overview:
        own = [item for item in items if item[0] == major]
        expected = (
            sum(1 for a, _b in mediums if a == major),
            len(own),
            sum(1 for *_rest, priority, _c in own if priority == "高"),
            sum(1 for *_rest, _p, klass in own if klass == "A"),
        )
        assert cells == expected, (
            f"overview row for major {major} (mediums, items, 高, A)="
            f"{cells} != recount={expected}; fix the overview table"
        )


def test_gap_inventory_relative_links_resolve() -> None:
    text = DOC.read_text(encoding="utf-8")
    broken = []
    for target in re.findall(r"\]\(([^)\s]+)\)", text):
        if target.startswith(("http://", "https://", "mailto:", "#")):
            continue
        path = unquote(target.split("#", 1)[0])
        if not path:
            continue
        resolved = (DOC.parent / path).resolve()
        if ROOT not in resolved.parents and resolved != ROOT:
            broken.append(f"{target} (escapes the repository)")
        elif not resolved.exists():
            broken.append(target)
    assert not broken, f"broken relative links in GAP_INVENTORY: {broken}"

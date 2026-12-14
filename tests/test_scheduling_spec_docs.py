"""Guard tests for docs/specs/scheduling/ (Issue #211 Batch 1).

Verifies:
1. No source-system legacy table/column/MES identifiers leak into scheduling specs.
2. Single canonical contract version (scheduling.io/v2) and superseded draft removed.
3. Constraint IDs (C01..C33) in SS03 match docs/design/CONSTRAINT_SEMANTICS.md titles.
4. No stale _sec / valid_until_s / default_setup_ms / ToolSchedule.loads leftovers.
5. All 15 per-table specification sheets exist and schedule_events aligns with catalog.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC_DIR = ROOT / "docs" / "specs" / "scheduling"
CS_DOC = ROOT / "docs" / "design" / "CONSTRAINT_SEMANTICS.md"


def _spec_files() -> list[Path]:
    return sorted(SPEC_DIR.rglob("*.md"))


def test_no_legacy_source_identifiers_in_scheduling_specs() -> None:
    forbidden_patterns = (
        r"\bMT_[A-Z0-9_]+\b",
        r"\bRTS_[A-Za-z0-9_]+\b",
        r"\bT_BAS_[A-Z0-9_]+\b",
        r"\bInhibit_[A-Za-z0-9_*]+\b",
        r"\bS_LOGICAL_RECIPE_ID\b",
        r"\bPM_ACTIVE_FLAG\b",
        r"\bS_SCHED_FLAG\b",
        r"\bRTSScheduleUnionAll\b",
        r"\b(SiView|Camstar|Promis)\b",
    )
    compiled = [re.compile(pat) for pat in forbidden_patterns]
    violations: list[str] = []
    for path in _spec_files():
        text = path.read_text(encoding="utf-8")
        for lineno, line in enumerate(text.splitlines(), 1):
            for rx in compiled:
                if rx.search(line):
                    violations.append(f"{path.relative_to(ROOT).as_posix()}:{lineno}")
    assert not violations, f"Forbidden source-system identifiers found at: {violations}"


def test_single_canonical_contract_version_v2() -> None:
    assert not (ROOT / "docs" / "design" / "SCHEDULING_IO_CONTRACT.md").exists()
    v1_hits: list[str] = []
    v2_hits = 0
    for path in _spec_files():
        text = path.read_text(encoding="utf-8")
        if "scheduling.io/v1" in text:
            v1_hits.append(path.relative_to(ROOT).as_posix())
        if "scheduling.io/v2" in text:
            v2_hits += 1
    assert not v1_hits, f"Stale scheduling.io/v1 references in: {v1_hits}"
    assert v2_hits >= 5


def test_constraint_ids_align_with_constraint_semantics_doc() -> None:
    cs_titles: dict[str, str] = {}
    for line in CS_DOC.read_text(encoding="utf-8").splitlines():
        match = re.match(r"^### (C\d{2})\s+(.+)$", line.strip())
        if match:
            cs_titles[match.group(1)] = match.group(2)
    assert len(cs_titles) == 33

    ss03_text = (SPEC_DIR / "02_system_spec" / "03_CONSTRAINTS_AND_FEASIBILITY.md").read_text(
        encoding="utf-8"
    )
    expected_pairs = (
        ("C01", "Batch size"),
        ("C04", "Equipment memory / dedication"),
        ("C09", "Equipment capability"),
        ("C10", "Excluded equipment"),
        ("C14", "Gas / consumable match"),
        ("C15", "Multi-dimensional inhibit"),
        ("C16", "Setup and interval"),
        ("C17", "WIP freeze / designated occupancy"),
        ("C18", "Lot release time"),
        ("C19", "Planned maintenance window"),
        ("C23", "Parallel processing capacity"),
        ("C26", "Process order and skip"),
        ("C27", "Prohibited transfer route"),
        ("C28", "Q-time zone"),
        ("C29", "Reticle / auxiliary resource"),
        ("C30", "Rework return"),
        ("C33", "Transfer capacity and completion"),
    )
    for cid, title in expected_pairs:
        assert cs_titles[cid] == title
        assert f"`{cid}`\uff08{title}\uff09" in ss03_text


def test_no_stale_units_or_default_allow_leftovers() -> None:
    stale_patterns = (
        r"\b[a-z_]+_sec\b",
        r"\bvalid_until_s\b",
        r"\bToolSchedule\.loads\b",
        r"\bdefault_setup_ms\b",
        r"\bWARN_CUT_SETUP_DEFAULTED\b",
    )
    compiled = [re.compile(pat) for pat in stale_patterns]
    hits: list[str] = []
    for path in _spec_files():
        text = path.read_text(encoding="utf-8")
        for lineno, line in enumerate(text.splitlines(), 1):
            for rx in compiled:
                if rx.search(line):
                    hits.append(f"{path.relative_to(ROOT).as_posix()}:{lineno}")
    assert not hits, f"Stale unit/field leftovers found at: {hits}"


def test_all_23_table_specs_exist_and_cover_all_41_catalog_datasets() -> None:
    from resilimes.schema.catalog import DATASETS

    tables_dir = SPEC_DIR / "02_system_spec" / "tables"
    table_files = sorted(
        p.name for p in tables_dir.glob("[0-9][0-9]_*.md") if p.name != "00_TABLE_INDEX.md"
    )
    assert len(table_files) == 23
    assert "22_output_audit_and_summary.md" in table_files
    assert "23_carry_over_and_targets_cut.md" in table_files
    index_text = (tables_dir / "00_TABLE_INDEX.md").read_text(encoding="utf-8")
    missing = [ds.name for ds in DATASETS if f"`{ds.name}`" not in index_text]
    assert not missing, f"catalog.py datasets missing from 00_TABLE_INDEX.md: {missing}"
    t14 = (tables_dir / "14_schedule_events.md").read_text(encoding="utf-8")
    assert "tool_nonprod_events.parquet" in t14
    assert "仅存储生产事件" in t14

"""Guard tests for docs/specs/scheduling/ (Phase 1 & Phase 2 audit hardening).

Verifies:
1. No legacy source-system identifiers leak into scheduling specs (checked via
   SHA-256 token digests so no plaintext third-party names sit in test source).
2. Single canonical contract version (scheduling.io/v2), superseded draft removed,
   and no deleted branch references.
3. All 33 constraint IDs (C01..C33) and exact English titles in SS03 match
   docs/design/CONSTRAINT_SEMANTICS.md verbatim.
4. No stale unit/field leftovers, contradictions, or broken relative markdown links.
5. No banned writing buzzwords from fab-engineering-writing skill.
6. All 23 per-table spec sheets exist, cover all 41 catalog.py datasets, absorb
   required v1 columns (zero unintentional drops on v1 Must tables), define
   ScheduleFeedback, and keep PlanProvenance.source consistent with explain_bridge.
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC_DIR = ROOT / "docs" / "specs" / "scheduling"
CS_DOC = ROOT / "docs" / "design" / "CONSTRAINT_SEMANTICS.md"

# 16-hex SHA-256 digests of forbidden legacy identifiers and prefixes.
_FORBIDDEN_EXACT_DIGESTS: frozenset[str] = frozenset(
    {
        "09f150f7977761d1",
        "27009259ac0c721e",
        "2f49c23d94fb3a41",
        "32d1791afdacbe53",
        "5fa5be27b495cb42",
        "6410fe33ad3db810",
        "718c859e23cfdb1e",
        "719cdac1064ef4e4",
        "8af8f7687d043e50",
        "abb075746d4f0e56",
        "b0597d3ad590f982",
        "b82f5ea5441484e2",
        "ba6979c32b0b3625",
        "c8c28b49f632fcc4",
        "fb7a9aa06c91397d",
        "ffa40a49b2bd6ec3",
    }
)
_FORBIDDEN_PREFIX_DIGESTS: frozenset[str] = frozenset(
    {
        "449eed52fa5297ca",
        "6a98e00a72afcb6c",
        "783e4df6c90c12c3",
        "da30a0ac9f6f1d0a",
    }
)

_TOKEN_RX = re.compile(r"[A-Za-z][A-Za-z0-9_]*")
_LINK_RX = re.compile(r"\[[^\]]*\]\(([^)#]+)(?:#([^)]+))?\)")


def _spec_files() -> list[Path]:
    return sorted(SPEC_DIR.rglob("*.md"))


def _digest16(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def _extract_table_columns(text: str, section_prefix: str | None = None) -> set[str]:
    if section_prefix is not None:
        lines = text.splitlines()
        start = next((i for i, line in enumerate(lines) if line.startswith(section_prefix)), None)
        assert start is not None, f"Section {section_prefix!r} not found"
        end = next(
            (i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")),
            len(lines),
        )
        text = "\n".join(lines[start:end])

    cols: set[str] = set()
    for line in text.splitlines():
        if line.startswith("| `"):
            first_cell = line.split("|")[1]
            for match in re.finditer(r"`([a-z0-9_]+)`", first_cell):
                cols.add(match.group(1))
        if "**列**" in line or "**字段**" in line:
            for match in re.finditer(r"`([a-z0-9_]+)(?::[^`]+)?`", line):
                cols.add(match.group(1))
    return cols


def test_no_legacy_source_identifiers_in_scheduling_specs() -> None:
    violations: list[str] = []
    for path in _spec_files():
        rel = path.relative_to(ROOT).as_posix()
        for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            for match in _TOKEN_RX.finditer(line):
                tok = match.group(0)
                if _digest16(tok) in _FORBIDDEN_EXACT_DIGESTS:
                    violations.append(f"{rel}:{lineno}")
                    continue
                parts = tok.split("_")
                if (len(parts) >= 2 and _digest16(f"{parts[0]}_") in _FORBIDDEN_PREFIX_DIGESTS) or (
                    len(parts) >= 3
                    and _digest16(f"{parts[0]}_{parts[1]}_") in _FORBIDDEN_PREFIX_DIGESTS
                ):
                    violations.append(f"{rel}:{lineno}")
    assert not violations, f"Forbidden legacy source identifiers found at: {violations}"


def test_single_canonical_contract_version_v2() -> None:
    assert not (ROOT / "docs" / "design" / "SCHEDULING_IO_CONTRACT.md").exists()
    bad_refs: list[str] = []
    v2_hits = 0
    for path in _spec_files():
        text = path.read_text(encoding="utf-8")
        if "scheduling.io/v1" in text or "feat/scheduling-io-contract" in text:
            bad_refs.append(path.relative_to(ROOT).as_posix())
        if "scheduling.io/v2" in text:
            v2_hits += 1
    assert not bad_refs, f"Stale contract version or deleted branch refs in: {bad_refs}"
    assert v2_hits >= 5


def test_all_33_constraint_ids_and_titles_match_constraint_semantics_doc() -> None:
    cs_titles: dict[str, str] = {}
    for line in CS_DOC.read_text(encoding="utf-8").splitlines():
        match = re.match(r"^### (C\d{2})\s+(.+)$", line.strip())
        if match:
            cs_titles[match.group(1)] = match.group(2)
    assert len(cs_titles) == 33

    ss03_text = (SPEC_DIR / "02_system_spec" / "03_CONSTRAINTS_AND_FEASIBILITY.md").read_text(
        encoding="utf-8"
    )
    missing = [
        f"{cid} ({title})"
        for cid, title in sorted(cs_titles.items())
        if f"`{cid}`\uff08{title}\uff09" not in ss03_text
    ]
    assert not missing, f"SS03 missing or mismatched C01..C33 canonical titles: {missing}"


def test_no_stale_units_contradictions_or_broken_links() -> None:
    stale_patterns = (
        r"\b[a-z_]+_sec\b",
        r"\bvalid_until_s\b",
        r"\bToolSchedule\.loads\b",
        r"\bdefault_setup_ms\b",
        r"\bWARN_CUT_SETUP_DEFAULTED\b",
        r"\bsnapshot_hash\b",
        r"\bLotRoutePlan\b",
        r"\bpm_instance_id\b",
        r"\bcounts_as_second_transport\b",
        r"15\s*份",
        r"9\s*类物理约束",
        r"7\s*类原因",
    )
    compiled = [re.compile(pat) for pat in stale_patterns]
    stale_hits: list[str] = []
    broken_links: list[str] = []
    for path in _spec_files():
        rel = path.relative_to(ROOT).as_posix()
        for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            for rx in compiled:
                if rx.search(line):
                    stale_hits.append(f"{rel}:{lineno}")
            for match in _LINK_RX.finditer(line):
                target = match.group(1).strip()
                if target.startswith(("http://", "https://", "mailto:")):
                    continue
                if not (path.parent / target).resolve().exists():
                    broken_links.append(f"{rel}:{lineno} -> {target}")
    assert not stale_hits, f"Stale unit/field/count leftovers found at: {stale_hits}"
    assert not broken_links, f"Broken relative markdown links: {broken_links}"


def test_no_banned_writing_buzzwords_in_scheduling_specs() -> None:
    banned_words = (
        "门禁",
        "过门",
        "卡点",
        "痛点",
        "抓手",
        "闭环",
        "拉齐",
        "对齐",
        "收口",
        "拍平",
        "承接",
        "兜底",
        "安全盾",
        "赋能",
        "沉淀",
        "发力",
        "杠杆",
        "颗粒度",
        "击穿",
        "盲人摸象",
        "降维打击",
        "签字画押",
        "拍板",
        "护栏",
    )
    hits: list[str] = []
    for path in _spec_files():
        rel = path.relative_to(ROOT).as_posix()
        for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            found = [word for word in banned_words if word in line]
            if found:
                hits.append(f"{rel}:{lineno} {found}")
    assert not hits, f"Banned buzzwords found in scheduling specs: {hits}"


def test_all_23_table_specs_cover_41_datasets_and_absorb_v1_columns() -> None:
    from resilimes.optimize.explain_bridge import SOURCES
    from resilimes.schema.catalog import DATASETS, get_dataset

    tables_dir = SPEC_DIR / "02_system_spec" / "tables"
    table_files = sorted(
        p.name for p in tables_dir.glob("[0-9][0-9]_*.md") if p.name != "00_TABLE_INDEX.md"
    )
    assert len(table_files) == 23

    index_text = (tables_dir / "00_TABLE_INDEX.md").read_text(encoding="utf-8")
    missing_ds = [ds.name for ds in DATASETS if f"`{ds.name}`" not in index_text]
    assert not missing_ds, f"catalog.py datasets missing from 00_TABLE_INDEX.md: {missing_ds}"

    # Verify every v1 Must table spec absorbs all required catalog.py v1 columns (zero silent drops).
    absorbed_checks: tuple[tuple[str, str, str | None], ...] = (
        ("tools", "01_tools.md", "## 1."),
        ("tool_groups", "01_tools.md", "## 1."),
        ("tool_recipe_capability", "02_tool_recipe_capability.md", "## 1."),
        ("process_gas_capability", "03_process_gas_capability.md", "## 1."),
        ("route_steps", "04_route_steps.md", "## 1."),
        ("process_time_matrix", "05_process_time_matrix.md", "## 1."),
        ("setup_times", "06_setup_times.md", "## 1."),
        ("inhibit_rules", "07_inhibit_rules.md", "## 1."),
        ("inhibit_exceptions", "07_inhibit_rules.md", "## 2."),
        ("maintenance_windows", "09_maintenance_windows.md", "## 1."),
        ("transfer_routes", "10_transfer_routes_and_aux.md", "## 1."),
        ("aux_resources", "10_transfer_routes_and_aux.md", "## 2."),
        ("schedule_events", "14_schedule_events.md", "## 1."),
        ("aux_resource_events", "14_schedule_events.md", "## 3."),
        ("tool_ports", "17_tool_ports.md", "## 1."),
    )
    column_drops: list[str] = []
    for ds_name, filename, section_prefix in absorbed_checks:
        ds = get_dataset(ds_name)
        spec_cols = _extract_table_columns(
            (tables_dir / filename).read_text(encoding="utf-8"), section_prefix
        )
        dropped = sorted(set(ds.field_names) - spec_cols)
        if dropped:
            column_drops.append(f"{ds_name} ({filename}): missing {dropped}")
    assert not column_drops, f"v1 catalog columns accidentally dropped in v2 specs: {column_drops}"

    # Verify ScheduleFeedback, LIVE_AT_HORIZON, split second-transport & explain_bridge SOURCES.
    t14 = (tables_dir / "14_schedule_events.md").read_text(encoding="utf-8")
    assert "tool_nonprod_events.parquet" in t14
    assert "仅存储生产事件" in t14

    t22 = (tables_dir / "22_output_audit_and_summary.md").read_text(encoding="utf-8")
    assert "## 7. `ScheduleFeedback`" in t22
    assert "LIVE_AT_HORIZON" in t22
    assert "physical_second_transport_count" in t22
    assert "unjustified_retarget_count" in t22
    for src in SOURCES:
        assert f'"{src}"' in t22

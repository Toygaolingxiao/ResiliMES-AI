"""Guard tests for docs/specs/scheduling/ (Phase 1 & Phase 2 audit hardening).

Verifies:
1. No legacy source-system identifiers leak into scheduling specs (checked via
   SHA-256 token digests so no plaintext third-party names sit in test source).
2. Single canonical contract version (scheduling.io/v2), superseded draft removed,
   and no deleted branch references.
3. Constraint semantics baseline is the 12-mechanism constraint table in
   docs/design/CONSTRAINT_MECHANISMS.md; the retired 33-class IDs appear
   nowhere in the system-spec books/tables (legacy mapping lives only in
   the mechanisms doc).
4. No stale unit/field leftovers, contradictions, or broken relative markdown links.
5. No banned writing buzzwords from fab-engineering-writing skill.
6. All 23 per-table spec sheets exist, cover all 41 catalog.py datasets, absorb
   every v1 column of every dataset (zero unintentional drops; declared renames
   and file-level provenance declarations are explicit, never implicit), define
   ScheduleFeedback, and keep PlanProvenance.source consistent with explain_bridge.
   Column-name coverage only: types, nullability, PKs and mapping semantics
   (e.g. lots -> LotStateCut conversions) are not verified by this guard.
"""

from __future__ import annotations

import hashlib
import re
import unicodedata
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
SPEC_DIR = ROOT / "docs" / "specs" / "scheduling"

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
_LINK_RX = re.compile(r"\[[^\]]*\]\(([^)]+)\)")


def _github_anchor(heading: str) -> str:
    """GitHub markdown heading anchor: lowercase, drop punctuation, spaces to hyphens."""
    text = heading.strip().strip("#").strip().lower()
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)  # link text only
    text = text.replace("`", "")
    kept = [ch for ch in text if ch in "-_" or ch.isspace() or unicodedata.category(ch)[0] in "LMN"]
    return re.sub(r"\s+", "-", "".join(kept).strip())


def _heading_anchors(text: str) -> set[str]:
    anchors: set[str] = set()
    seen: dict[str, int] = {}
    in_fence = False
    for line in text.splitlines():
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        match = re.match(r"^#{1,6}\s+(.*)$", line)
        if not match:
            continue
        base = _github_anchor(match.group(1))
        count = seen.get(base, 0)
        seen[base] = count + 1
        anchors.add(base if count == 0 else f"{base}-{count}")
    return anchors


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
    # Pin the digest counts: deleting a forbidden digest must fail loudly,
    # not silently shrink the scan. Adding one is a deliberate edit here.
    assert len(_FORBIDDEN_EXACT_DIGESTS) == 16
    assert len(_FORBIDDEN_PREFIX_DIGESTS) == 4
    # Pin the sets themselves, not just their sizes: swapping a digest for
    # junk at the same count must also fail. Intentional additions update
    # these hashes in the same change. Case/split variants of the forbidden
    # identifiers are NOT covered: variant digests need the plaintext holder.
    assert (
        hashlib.sha256("\n".join(sorted(_FORBIDDEN_EXACT_DIGESTS)).encode()).hexdigest()
        == "c6cd5635e9e4b84c6782e90595bb6e48db1cb351fef7e964c0eba71b9083cbd7"
    )
    assert (
        hashlib.sha256("\n".join(sorted(_FORBIDDEN_PREFIX_DIGESTS)).encode()).hexdigest()
        == "3f2d825909bda045cb8e177cbff73ca4062aa6db0f4d8c9c5fb29e9c4f7ff9e7"
    )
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


def test_constraint_baseline_is_mechanisms_and_no_legacy_ids_in_system_spec() -> None:
    mech_doc = ROOT / "docs" / "design" / "CONSTRAINT_MECHANISMS.md"
    mech_text = mech_doc.read_text(encoding="utf-8")
    # Legacy mapping table keeps all 33 retired IDs traceable in one place.
    legacy_rows = re.findall(r"^\| (C\d{2}) ", mech_text, flags=re.MULTILINE)
    assert len(set(legacy_rows)) == 33, f"legacy mapping rows: {sorted(set(legacy_rows))}"

    ss03_text = (SPEC_DIR / "02_system_spec" / "03_CONSTRAINTS_AND_FEASIBILITY.md").read_text(
        encoding="utf-8"
    )
    assert "CONSTRAINT_MECHANISMS.md" in ss03_text
    assert "CONSTRAINT_SEMANTICS.md" not in ss03_text

    offenders: list[str] = []
    for path in sorted((SPEC_DIR / "02_system_spec").rglob("*.md")):
        for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if re.search(r"\bC\d{2}\b", line):
                offenders.append(f"{path.relative_to(ROOT).as_posix()}:{lineno}")
    assert not offenders, f"retired constraint IDs still referenced at: {offenders}"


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
                if target.startswith("<") and ">" in target:
                    target = target[1 : target.index(">")]
                else:
                    target = target.split()[0] if target.split() else target
                if target.startswith(("http://", "https://", "mailto:")):
                    continue
                file_part, _, anchor = target.partition("#")
                dest = path if not file_part else (path.parent / unquote(file_part)).resolve()
                if not dest.exists():
                    broken_links.append(f"{rel}:{lineno} -> {target}")
                    continue
                if anchor and dest.suffix == ".md":
                    anchors = _heading_anchors(dest.read_text(encoding="utf-8"))
                    if unquote(anchor).lower() not in anchors:
                        broken_links.append(f"{rel}:{lineno} -> {target} (anchor)")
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

    # Verify every catalog.py v1 column is absorbed by its spec section
    # (zero silent drops). The mapping must cover exactly the catalog:
    # a new dataset fails here until its spec section is registered.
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
        ("qtime_zones", "08_qtime_zones.md", "## 1."),
        ("maintenance_windows", "09_maintenance_windows.md", "## 1."),
        ("transfer_routes", "10_transfer_routes_and_aux.md", "## 1."),
        ("aux_resources", "10_transfer_routes_and_aux.md", "## 2."),
        ("lots", "12_lot_state_cut.md", "## 2."),
        ("schedule_events", "14_schedule_events.md", "## 1."),
        ("aux_resource_events", "14_schedule_events.md", "## 3."),
        ("tool_ports", "17_tool_ports.md", "## 1."),
        ("bonding_tools", "18_v2_route_and_bonding.md", "## 1."),
        ("bonding_rules", "18_v2_route_and_bonding.md", "## 2."),
        ("branch_rules", "18_v2_route_and_bonding.md", "## 3."),
        ("rework_rules", "18_v2_route_and_bonding.md", "## 4."),
        ("step_skip_rules", "18_v2_route_and_bonding.md", "## 5."),
        ("manual_instructions", "19_v2_external_instructions.md", "## 1."),
        ("dispatch_reservations", "19_v2_external_instructions.md", "## 2."),
        ("tool_designations", "19_v2_external_instructions.md", "## 3."),
        ("eligible_tool_instructions", "19_v2_external_instructions.md", "## 4."),
        ("upstream_priority_instructions", "19_v2_external_instructions.md", "## 5."),
        ("upstream_location_instructions", "19_v2_external_instructions.md", "## 6."),
        ("remeasurement_instructions", "19_v2_external_instructions.md", "## 7."),
        ("cumulative_counters", "20_v2_counters_dummy_and_alarms.md", "## 1."),
        ("film_counters", "20_v2_counters_dummy_and_alarms.md", "## 2."),
        ("dummy_policies", "20_v2_counters_dummy_and_alarms.md", "## 3."),
        ("conditioning_dummy_policies", "20_v2_counters_dummy_and_alarms.md", "## 4."),
        ("alarm_blocks", "20_v2_counters_dummy_and_alarms.md", "## 5."),
        ("factory_calendar", "20_v2_counters_dummy_and_alarms.md", "## 6."),
        ("tool_parameters", "20_v2_counters_dummy_and_alarms.md", "## 7."),
        ("schedule_parameters", "20_v2_counters_dummy_and_alarms.md", "## 8."),
        ("lot_releases", "21_v2_location_rules_and_releases.md", "## 1."),
        ("lot_location_rules", "21_v2_location_rules_and_releases.md", "## 2."),
        ("step_location_rules", "21_v2_location_rules_and_releases.md", "## 3."),
        ("macro_transfer_rules", "21_v2_location_rules_and_releases.md", "## 4."),
    )
    checked_names = [name for name, _, _ in absorbed_checks]
    assert len(checked_names) == len(set(checked_names)) == 41
    assert set(checked_names) == {ds.name for ds in DATASETS}, (
        "absorbed_checks must register every catalog dataset exactly once: "
        f"unregistered={sorted({ds.name for ds in DATASETS} - set(checked_names))} "
        f"unknown={sorted(set(checked_names) - {ds.name for ds in DATASETS})}"
    )
    assert len(DATASETS) == 41
    # Classification pinned by enumeration (index: 26 zero-change + 14 extended
    # + 1 v1-only = 41 catalog datasets; 6 further v2 tables are new, giving
    # 46 active). Swapping a dataset between classes must fail here, not just
    # keep the "26 / 14 / 46" substrings in the index true. Changing the
    # classification is an owner decision: update this enumeration with it.
    zero_change = {
        "lots",
        "aux_resource_events",
        "bonding_tools",
        "bonding_rules",
        "branch_rules",
        "rework_rules",
        "step_skip_rules",
        "manual_instructions",
        "dispatch_reservations",
        "tool_designations",
        "eligible_tool_instructions",
        "upstream_priority_instructions",
        "upstream_location_instructions",
        "remeasurement_instructions",
        "cumulative_counters",
        "film_counters",
        "dummy_policies",
        "conditioning_dummy_policies",
        "alarm_blocks",
        "factory_calendar",
        "tool_parameters",
        "schedule_parameters",
        "lot_releases",
        "lot_location_rules",
        "step_location_rules",
        "macro_transfer_rules",
    }
    extended = {
        "tools",
        "tool_ports",
        "tool_recipe_capability",
        "process_gas_capability",
        "route_steps",
        "process_time_matrix",
        "setup_times",
        "inhibit_rules",
        "inhibit_exceptions",
        "qtime_zones",
        "maintenance_windows",
        "transfer_routes",
        "aux_resources",
        "schedule_events",
    }
    v1_only = {"tool_groups"}
    new_v2_tables = {
        "locations",
        "tool_nonprod_events",
        "lot_plans",
        "transfer_events",
        "qtime_audit",
        "unscheduled",
    }
    assert (len(zero_change), len(extended), len(v1_only), len(new_v2_tables)) == (26, 14, 1, 6)
    assert not (zero_change & extended) and not (zero_change & v1_only)
    assert not (extended & v1_only) and not (new_v2_tables & {ds.name for ds in DATASETS})
    assert zero_change | extended | v1_only == {ds.name for ds in DATASETS}
    assert len(zero_change) + len(extended) + len(new_v2_tables) == 46
    # Declared v1 -> v2 renames: the old name need not appear as a column row,
    # but the rename must be written in the spec and the new name must be a column.
    renamed_v1_columns: dict[str, dict[str, str]] = {
        "qtime_zones": {
            "start_sequence": "origin_sequence",
            "end_sequence": "target_sequence",
        },
    }
    # Sheets 18-21 declare the two provenance columns once per file
    # ("all tables include snapshot_id and source_row_hash") instead of
    # repeating them as column rows in every section.
    provenance_declared_files = {
        "18_v2_route_and_bonding.md",
        "19_v2_external_instructions.md",
        "20_v2_counters_dummy_and_alarms.md",
        "21_v2_location_rules_and_releases.md",
    }
    provenance_columns = {"snapshot_id", "source_row_hash"}
    column_drops: list[str] = []
    for ds_name, filename, section_prefix in absorbed_checks:
        ds = get_dataset(ds_name)
        spec_text = (tables_dir / filename).read_text(encoding="utf-8")
        # Section identity pin: the numbered heading must name this dataset
        # (single-table sheets use the generic column-spec heading; lots is
        # the mapping section; tool_groups is absorbed into the tools sheet).
        heading = next(
            (line for line in spec_text.splitlines() if line.startswith(section_prefix)),
            "",
        )
        generic_heading = "项目定义\uff08Column Specification\uff09" in heading
        named_heading = (
            f"`{ds_name}`" in heading
            or f"`{ds_name}.parquet`" in heading
            or f"`catalog.py:{ds_name}`" in heading
        )
        if not (named_heading or generic_heading or ds_name == "tool_groups"):
            column_drops.append(f"{ds_name} ({filename}): heading {heading!r} does not name it")
        spec_cols = _extract_table_columns(spec_text, section_prefix)
        absorbed = set(spec_cols)
        for old_name, new_name in renamed_v1_columns.get(ds_name, {}).items():
            if f"`{old_name} \u2192 {new_name}`" in spec_text and new_name in spec_cols:
                absorbed.add(old_name)
        if filename in provenance_declared_files and all(
            f"`{col}" in spec_text for col in provenance_columns
        ):
            absorbed |= provenance_columns
        dropped = sorted(set(ds.field_names) - absorbed)
        if dropped:
            column_drops.append(f"{ds_name} ({filename}): missing {dropped}")
        # Zero-change tables must match exactly: a spec-side column addition
        # is a classification change, not a silent extension.
        if ds_name in zero_change:
            extra = sorted(absorbed - set(ds.field_names))
            if extra:
                column_drops.append(f"{ds_name} ({filename}): zero-change but extra {extra}")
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


def test_cross_book_section_references_resolve() -> None:
    ss_dir = SPEC_DIR / "02_system_spec"
    book_files = {
        "1": ss_dir / "01_CUT_AND_INPUT.md",
        "2": ss_dir / "02_OUTPUT_AND_DUAL_VIEW.md",
        "3": ss_dir / "03_CONSTRAINTS_AND_FEASIBILITY.md",
        "4": ss_dir / "04_LIFECYCLE_AND_CONTROL.md",
        "5": ss_dir / "05_SOLVER_AND_EVAL_IF.md",
    }
    book_sections: dict[str, set[str]] = {}
    for book_num, path in book_files.items():
        secs: set[str] = set()
        for line in path.read_text(encoding="utf-8").splitlines():
            match = re.match(r"^#{2,3}\s+(\d+(?:\.\d+)?)\b", line)
            if match:
                secs.add(match.group(1))
        book_sections[book_num] = secs

    broken_refs: list[str] = []
    # Continuation forms (与/和/、/及 §y, §z) and unknown book numbers are
    # checked too; a reference the pattern cannot see is a silent shrink.
    ref_rx = re.compile(r"第\s*(\d+)\s*册((?:\s*[与和、及]?\s*§\s*\d+(?:\.\d+)*)+)")
    checked_refs = 0
    for path in _spec_files():
        rel = path.relative_to(ROOT).as_posix()
        for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            for match in ref_rx.finditer(line):
                book_num = match.group(1)
                for sec in re.findall(r"§\s*(\d+(?:\.\d+)*)", match.group(2)):
                    checked_refs += 1
                    if book_num not in book_sections or sec not in book_sections[book_num]:
                        broken_refs.append(f"{rel}:{lineno} -> 第 {book_num} 册 §{sec}")
    # Denominator pin: format drift must not silently shrink coverage to zero.
    assert checked_refs >= 11, f"cross-book refs checked: {checked_refs}"
    assert not broken_refs, f"Broken cross-book section references: {broken_refs}"


def test_table_header_pks_match_column_tables() -> None:
    """Every PK declaration on sheets 01-17 must match its column table.

    Candidate 37 residual: the previous guard only checked single-table
    sheets (13 files) and silently skipped the multi-table sheets
    07/10/13/14.  Declarations and column tables are paired in document
    order within each sheet (07 declares both PKs in its header, before
    either table).  For each pair: every declared PK column must have a
    column row, and where the table carries a PK/FK column the marked
    set must equal the declaration exactly.

    Two tables have no PK/FK column at all (13 group_wip, 14
    tool_nonprod_events) and one declaration has no column table (14
    aux_resource_events, field list only); those three are pinned by
    name below so a new unmarked table cannot slip in unnoticed, and
    the field-list declaration must still name every PK column.
    Compact sheets 18-23 declare no header PK and stay out of scope.
    """
    tables_dir = SPEC_DIR / "02_system_spec" / "tables"
    pk_hdr_rx = re.compile(r"^- \*\*\u4e3b\u952e\uff08PK\uff09\*\*\uff1a\s*(.*)$")
    # (sheet, declaration index) -> why it cannot be fully checked.
    no_pk_column = {
        ("13_active_qtime_and_aux_cut.md", 2),
        ("14_schedule_events.md", 1),
    }
    field_list_only = {("14_schedule_events.md", 2)}
    mismatches: list[str] = []
    declarations = 0
    paired = 0
    marked_checked = 0
    for path in sorted(tables_dir.glob("[0-9][0-9]_*.md")):
        if path.name == "00_TABLE_INDEX.md":
            continue
        lines = path.read_text(encoding="utf-8").splitlines()
        decls: list[set[str]] = []
        for i, line in enumerate(lines):
            match = pk_hdr_rx.match(line)
            if not match:
                continue
            tuples = re.findall(r"\(([^)]+)\)", match.group(1))
            if tuples:
                decls.append({c.strip().strip("`") for c in tuples[0].split(",")})
            else:  # header lists one PK per indented bullet (sheet 07)
                j = i + 1
                while j < len(lines) and lines[j].startswith("  - "):
                    bullet = re.findall(r"\(([^)]+)\)", lines[j])
                    if bullet:
                        decls.append({c.strip().strip("`") for c in bullet[0].split(",")})
                    j += 1
        if not decls:
            continue
        # Column tables in document order: (all columns, PK-marked or None).
        tables: list[tuple[set[str], set[str] | None]] = []
        columns: set[str] | None = None
        marked: set[str] | None = None
        pk_col_idx: int | None = None
        for line in lines:
            if line.startswith("| \u7269\u7406\u5217\u540d |"):
                headers = [c.strip() for c in line.strip("|").split("|")]
                pk_col_idx = next((k for k, h in enumerate(headers) if "PK" in h), None)
                columns = set()
                marked = set() if pk_col_idx is not None else None
                tables.append((columns, marked))
                continue
            if columns is not None and line.startswith("| `"):
                cells = [c.strip() for c in line.strip("|").split("|")]
                col_match = re.search(r"`([a-z0-9_]+)`", cells[0])
                if not col_match:
                    continue
                columns.add(col_match.group(1))
                if (
                    marked is not None
                    and pk_col_idx is not None
                    and pk_col_idx < len(cells)
                    and re.search(r"\bPK\b", cells[pk_col_idx])
                ):
                    marked.add(col_match.group(1))
            elif line.startswith("## "):
                columns = None
                marked = None
                pk_col_idx = None
        declarations += len(decls)
        table_iter = iter(tables)
        for idx, header_pks in enumerate(decls):
            key = (path.name, idx)
            if key in field_list_only:
                text = "\n".join(lines)
                missing = {c for c in header_pks if f"`{c}`" not in text}
                if missing:
                    mismatches.append(f"{path.name}[{idx}]: field list misses {sorted(missing)}")
                continue
            pair = next(table_iter, None)
            if pair is None:
                mismatches.append(f"{path.name}[{idx}]: PK declaration has no column table")
                continue
            paired += 1
            columns, marked = pair
            missing_rows = header_pks - columns
            if missing_rows:
                mismatches.append(
                    f"{path.name}[{idx}]: PK columns without a column row: {sorted(missing_rows)}"
                )
            if marked is None:
                if key not in no_pk_column:
                    mismatches.append(f"{path.name}[{idx}]: table has no PK/FK column")
            else:
                marked_checked += 1
                if header_pks != marked:
                    mismatches.append(
                        f"{path.name}[{idx}]: header={sorted(header_pks)} vs table={sorted(marked)}"
                    )
    # Denominator pins: coverage must not silently shrink.  23 PK
    # declarations on sheets 01-17, 22 paired with a column table,
    # 20 of those carrying a PK/FK column that is checked exactly.
    assert declarations == 23, f"PK declarations found: {declarations}"
    assert paired == 22, f"PK declarations paired with a table: {paired}"
    assert marked_checked == 20, f"PK/FK-marked tables checked: {marked_checked}"
    assert not mismatches, f"Header PK vs column-table PK mismatches: {mismatches}"


def test_phase2_second_pass_hardening_invariants() -> None:
    ss01 = (SPEC_DIR / "02_system_spec" / "01_CUT_AND_INPUT.md").read_text(encoding="utf-8")
    ss02 = (SPEC_DIR / "02_system_spec" / "02_OUTPUT_AND_DUAL_VIEW.md").read_text(encoding="utf-8")
    ss03 = (SPEC_DIR / "02_system_spec" / "03_CONSTRAINTS_AND_FEASIBILITY.md").read_text(
        encoding="utf-8"
    )
    tables_dir = SPEC_DIR / "02_system_spec" / "tables"
    t10 = (tables_dir / "10_transfer_routes_and_aux.md").read_text(encoding="utf-8")
    t11 = (tables_dir / "11_tool_state_cut.md").read_text(encoding="utf-8")
    t12 = (tables_dir / "12_lot_state_cut.md").read_text(encoding="utf-8")
    t14 = (tables_dir / "14_schedule_events.md").read_text(encoding="utf-8")
    t23 = (tables_dir / "23_carry_over_and_targets_cut.md").read_text(encoding="utf-8")

    # 1. Cross-product / cross-step batching via lot_members.
    for doc in (ss02, t11, t23):
        assert "lot_members" in doc

    # 2. Setup interval_time_ms modeled with process_interval nonprod block.
    assert "interval_time_ms" in ss03
    assert "process_interval" in ss03
    assert "process_interval" in t14

    # 3. Timed-release HELD enabled in v1 (18 covered rows / rest v1.1-v2).
    assert "hold_release_at_ms < as_of_ms + horizon_ms" in ss01
    assert "hold_release_at_ms < as_of_ms + horizon_ms" in t12
    assert "18 个约束表行" in ss03
    assert "其余约束表行" in ss03

    # 4. Dedication re-pin on tool down rule.
    assert "repin_down_threshold_ms" in ss03

    # 5. Aux-resource MOUNT capacity & SETUP parallelism rule.
    for doc in (ss03, t10, t14):
        assert "MOUNT" in doc
        assert "aux_inventory_capacity" in doc


def test_phase3_basic_design_locks_core_decisions() -> None:
    bd_path = SPEC_DIR / "03_BASIC_DESIGN.md"
    assert bd_path.exists(), "03_BASIC_DESIGN.md must exist for Phase 3"
    bd = bd_path.read_text(encoding="utf-8")
    for token in (
        "SCHED-BD-v1.1",
        "BD-01",
        "BD-02",
        "BD-03",
        "BD-04",
        "resilimes/scheduling/",
        "MasterDataRegistry",
        "PlanningBaselineCache",
        "CutBuilder",
        "ConstraintRegistry",
        "HeuristicScheduler",
        "HybridCpSatScheduler",
        "DrlMaskedScheduler",
        "RollingControllerStateMachine",
        "RollingRunner",
        "LiveDispatchState",
        "OutputValidator",
        "score_schedule",
        "DATASETS_V2",
        "resilimes/schema/io.py",
        "46 张",
        "LockedLotTarget",
        "HardQtime.admit",
        "resilimes_sched_core",
    ):
        assert token in bd, f"03_BASIC_DESIGN.md missing required token: {token}"

    t_idx = (SPEC_DIR / "02_system_spec" / "tables" / "00_TABLE_INDEX.md").read_text(
        encoding="utf-8"
    )
    assert "26 张" in t_idx
    assert "14 张" in t_idx
    assert "46 张" in t_idx


def test_github_anchor_slugification() -> None:
    assert (
        _github_anchor("1. 项目定义\uff08Column Specification\uff09")
        == "1-项目定义column-specification"
    )
    assert (
        _github_anchor("`ScheduleFeedback` 与 LIVE_AT_HORIZON")
        == "schedulefeedback-与-live_at_horizon"
    )
    anchors = _heading_anchors("# Title\n\n## Dup\n\n## Dup\n\n```\n## Not A Heading\n```\n")
    assert anchors == {"title", "dup", "dup-1"}

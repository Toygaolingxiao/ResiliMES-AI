"""Deterministic CutBuilder: reconcile sources and emit ScheduleInput only."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from resilimes.contracts.common import canonical_sha256
from resilimes.contracts.input import (
    CutDiagnostic,
    CutMeta,
    LotCutEntry,
    ScheduleInput,
    SetupEdgeCut,
    SourceKind,
    ToolCutEntry,
)


class CutValidationError(ValueError):
    """Raised on Fatal cut errors or failed three-way reconciliation (REQ-E-04)."""


@dataclass(frozen=True, slots=True)
class CutConfig:
    """Configuration for CutBuilder validation and reconciliation."""

    horizon_ms: int = 86_400_000  # 24h
    exact_window_ms: int = 14_400_000  # 4h
    max_freshness_skew_ms: int = 60_000  # 60s max skew between upstream sources


def build_schedule_input(
    *,
    snapshot_id: str,
    source_kind: SourceKind,
    as_of_ms: int,
    tools: Sequence[ToolCutEntry],
    lots: Sequence[LotCutEntry],
    setup_edges: Sequence[SetupEdgeCut] = (),
    diagnostics: Sequence[CutDiagnostic] = (),
    config: CutConfig | None = None,
    expected_lot_count: int | None = None,
    expected_total_wafers: int | None = None,
    source_timestamps_ms: Sequence[int] = (),
) -> ScheduleInput:
    """Validate, reconcile (count / wafer-sum / freshness), and hash a ScheduleInput."""
    cfg = config or CutConfig()
    if as_of_ms < 0:
        raise CutValidationError(f"ERR_CUT_INVALID_TIMESTAMP: as_of_ms={as_of_ms} < 0")
    if cfg.horizon_ms <= 0:
        raise CutValidationError(f"ERR_CUT_INVALID_TIMESTAMP: horizon_ms={cfg.horizon_ms} <= 0")

    # Freshness reconciliation (SCHED-MA §1.5).
    for ts in source_timestamps_ms:
        if abs(ts - as_of_ms) > cfg.max_freshness_skew_ms:
            raise CutValidationError(
                f"ERR_CUT_FRESHNESS_SKEW: source_ts={ts} deviates from as_of_ms={as_of_ms} "
                f"by more than {cfg.max_freshness_skew_ms} ms"
            )

    # Tool duplicate PK & interval checks.
    seen_tools: set[str] = set()
    families: set[str] = set()
    for tool in tools:
        if tool.tool_id in seen_tools:
            raise CutValidationError(f"ERR_CUT_DUPLICATE_PK: duplicate tool_id {tool.tool_id!r}")
        seen_tools.add(tool.tool_id)
        families.add(tool.family_id)
        for win in tool.unavailable_windows:
            if win.starts_at_ms >= win.ends_at_ms:
                raise CutValidationError(
                    f"ERR_CUT_INVALID_TIMESTAMP: tool {tool.tool_id} window {win.instance_id} "
                    f"has starts_at_ms={win.starts_at_ms} >= ends_at_ms={win.ends_at_ms}"
                )

    # Lot duplicate PK, FK, and wafer checks.
    seen_lots: set[str] = set()
    total_wafers = 0
    for lot in lots:
        if lot.lot_id in seen_lots:
            raise CutValidationError(f"ERR_CUT_DUPLICATE_PK: duplicate lot_id {lot.lot_id!r}")
        seen_lots.add(lot.lot_id)
        if lot.wafer_count < 1:
            raise CutValidationError(f"ERR_CUT_INVALID_WAFER: lot {lot.lot_id} wafer_count < 1")
        total_wafers += lot.wafer_count
        if lot.family_id not in families:
            raise CutValidationError(
                f"ERR_CUT_UNKNOWN_GROUP_REF: lot {lot.lot_id} references unknown family "
                f"{lot.family_id!r}"
            )
        for tid in lot.candidate_tool_ids:
            if tid not in seen_tools:
                raise CutValidationError(
                    f"ERR_CUT_UNKNOWN_TOOL_REF: lot {lot.lot_id} candidate tool {tid!r} missing"
                )

    # Count and wafer-sum reconciliation (SCHED-MA §1.5).
    if expected_lot_count is not None and len(lots) != expected_lot_count:
        raise CutValidationError(
            f"ERR_CUT_RECONCILE_COUNT: expected {expected_lot_count} lots, got {len(lots)}"
        )
    if expected_total_wafers is not None and total_wafers != expected_total_wafers:
        raise CutValidationError(
            f"ERR_CUT_RECONCILE_WAFERS: expected {expected_total_wafers} wafers, got {total_wafers}"
        )

    sorted_tools = tuple(sorted(tools, key=lambda t: t.tool_id))
    sorted_lots = tuple(sorted(lots, key=lambda item: item.lot_id))
    sorted_setups = tuple(
        sorted(setup_edges, key=lambda e: (e.family_id, e.from_recipe_id, e.to_recipe_id))
    )
    sorted_diags = tuple(diagnostics)

    hash_payload = {
        "schema_version": "scheduling.io/v2",
        "snapshot_id": snapshot_id,
        "source_kind": source_kind,
        "as_of_ms": as_of_ms,
        "horizon_ms": cfg.horizon_ms,
        "tools": sorted_tools,
        "lots": sorted_lots,
        "setup_edges": sorted_setups,
    }
    input_hash = canonical_sha256(hash_payload)

    meta = CutMeta(
        schema_version="scheduling.io/v2",
        snapshot_id=snapshot_id,
        source_kind=source_kind,
        as_of_ms=as_of_ms,
        horizon_ms=cfg.horizon_ms,
        exact_window_ms=cfg.exact_window_ms,
        lot_count=len(sorted_lots),
        tool_count=len(sorted_tools),
        family_count=len(families),
        total_wafers=total_wafers,
        input_hash=input_hash,
    )
    return ScheduleInput(
        meta=meta,
        tools=sorted_tools,
        lots=sorted_lots,
        setup_edges=sorted_setups,
        diagnostics=sorted_diags,
    )

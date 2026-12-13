"""Reproducible CSV-vs-Parquet throughput benchmark for schedule events."""

from __future__ import annotations

import csv
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from .arrow import require_pyarrow
from .io import read_parquet, scan_csv_import, table_from_records, write_parquet


def synthetic_schedule_events(rows: int = 200_000) -> Any:
    base = datetime(2027, 1, 1, tzinfo=UTC)
    records: list[dict[str, Any]] = []
    for i in range(rows):
        start = base + timedelta(minutes=i % 10_080)
        records.append(
            {
                "event_id": f"E{i:08d}",
                "lot_id": f"L{i % 5000:05d}",
                "product_id": f"P{i % 50:03d}",
                "route_id": f"R{i % 50:03d}",
                "step_id": f"S{i % 300:04d}",
                "sub_step_id": None,
                "tool_id": f"T{i % 500:04d}",
                "logical_recipe_id": f"LR{i % 1000:04d}",
                "machine_recipe_id": f"MR{i % 1000:04d}",
                "batch_id": f"B{i // 4:07d}",
                "cast_id": None,
                "wafer_count": 25,
                "starts_at": start,
                "ends_at": start + timedelta(minutes=30),
                "processing_duration_s": 1800,
                "schedule_flag": "F",
                "sequence_index": i % 300,
                "lot_location_id": "LOC1",
                "lot_location_group_id": None,
                "tool_location_id": "LOC1",
                "tool_location_group_id": None,
                "aux_resource_ids": [],
                "sub_lot_type": None,
                "snapshot_id": "bench",
                "source_row_hash": None,
            }
        )
    return table_from_records(records, "schedule_events")


def run_benchmark(workdir: str | Path, rows: int = 200_000) -> dict[str, float | int]:
    require_pyarrow()
    root = Path(workdir)
    root.mkdir(parents=True, exist_ok=True)
    table = synthetic_schedule_events(rows)
    parquet_path = root / "schedule_events.parquet"
    csv_path = root / "schedule_events.csv"
    write_parquet(table, parquet_path, "schedule_events")
    cols = [c for c in table.column_names if c != "aux_resource_ids"]
    with csv_path.open("w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=cols)
        writer.writeheader()
        for row in table.select(cols).to_pylist():
            writer.writerow(row)
    projected = ["lot_id", "tool_id", "starts_at", "ends_at", "schedule_flag"]
    t0 = time.perf_counter()
    csv_rows = sum(
        b.num_rows for b in scan_csv_import(csv_path, "schedule_events", columns=projected)
    )
    csv_s = time.perf_counter() - t0
    t0 = time.perf_counter()
    parquet_table = read_parquet(parquet_path, "schedule_events", columns=projected)
    parquet_s = time.perf_counter() - t0
    return {
        "rows": rows,
        "csv_rows": csv_rows,
        "parquet_rows": parquet_table.num_rows,
        "csv_bytes": csv_path.stat().st_size,
        "parquet_bytes": parquet_path.stat().st_size,
        "csv_seconds": csv_s,
        "parquet_seconds": parquet_s,
        "csv_rows_per_second": rows / csv_s if csv_s else 0,
        "parquet_rows_per_second": rows / parquet_s if parquet_s else 0,
        "speedup": csv_s / parquet_s if parquet_s else 0,
    }

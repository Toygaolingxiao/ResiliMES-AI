from datetime import UTC

import pytest

from resilimes.schema import DATASETS, INPUT_DATASETS, OUTPUT_DATASETS, get_dataset


def test_catalog_covers_input_and_output_without_duplicate_names():
    assert len(DATASETS) == len({d.name for d in DATASETS})
    assert len(INPUT_DATASETS) == 39
    assert [d.name for d in OUTPUT_DATASETS] == [
        "schedule_events",
        "aux_resource_events",
    ]
    for ds in DATASETS:
        assert ds.fields
        assert set(ds.primary_key) <= set(ds.field_names)
        assert set(ds.sort_by) <= set(ds.field_names)


def test_wide_matrix_is_normalised_to_long_form():
    ds = get_dataset("process_time_matrix")
    assert "wafer_count" in ds.field_names
    assert "cycle_duration_s" in ds.field_names
    assert "interval_duration_s" in ds.field_names
    assert not any(name.endswith("_25") for name in ds.field_names)


def test_parquet_projection_filter_and_validation(tmp_path):
    pytest.importorskip("pyarrow")
    import pyarrow.dataset as pads

    from resilimes.schema.benchmark import synthetic_schedule_events
    from resilimes.schema.io import read_parquet, write_parquet
    from resilimes.schema.validate import validate_table

    table = synthetic_schedule_events(2_000)
    assert validate_table(table, "schedule_events") == []
    path = write_parquet(table, tmp_path / "events.parquet", "schedule_events")
    projected = read_parquet(
        path,
        "schedule_events",
        columns=["lot_id", "tool_id", "starts_at"],
        filter_expression=pads.field("tool_id") == "T0001",
    )
    assert projected.column_names == ["lot_id", "tool_id", "starts_at"]
    assert projected.num_rows == 4
    assert set(projected.column("tool_id").to_pylist()) == {"T0001"}


def test_validation_rejects_nulls_duplicates_and_bad_intervals():
    pytest.importorskip("pyarrow")
    from resilimes.schema.io import table_from_records
    from resilimes.schema.validate import validate_table

    rows = [
        {
            "lot_id": "L1",
            "release_at": None,
            "wafer_count": 25,
            "snapshot_id": "s1",
            "source_row_hash": None,
        },
        {
            "lot_id": "L1",
            "release_at": None,
            "wafer_count": 25,
            "snapshot_id": "s1",
            "source_row_hash": None,
        },
    ]
    # Arrow itself permits nulls in a non-nullable field; validator must catch them.
    table = table_from_records(rows, "lot_releases")
    codes = {issue.code for issue in validate_table(table, "lot_releases")}
    assert "null_not_allowed" in codes
    assert "duplicate_primary_key" in codes


def test_benchmark_smoke(tmp_path):
    pytest.importorskip("pyarrow")
    from resilimes.schema.benchmark import run_benchmark

    result = run_benchmark(tmp_path, rows=5_000)
    assert result["csv_rows"] == 5_000
    assert result["parquet_rows"] == 5_000
    assert result["parquet_bytes"] > 0
    assert result["csv_bytes"] > 0


def test_write_refuses_non_nullable_nulls(tmp_path):
    """A null in a non-nullable column must not reach Parquet.

    Regression: write_parquet used to cast and write without validating;
    a null timestamp round-tripped as the 1970 epoch and then passed
    validation, silently inventing data.
    """
    pytest.importorskip("pyarrow")
    from resilimes.schema.io import table_from_records, write_dataset, write_parquet

    rows = [
        {
            "lot_id": "L1",
            "release_at": None,
            "wafer_count": 25,
            "snapshot_id": "s1",
            "source_row_hash": None,
        }
    ]
    table = table_from_records(rows, "lot_releases")
    with pytest.raises(ValueError, match="null_not_allowed"):
        write_parquet(table, tmp_path / "x.parquet", "lot_releases")
    assert not (tmp_path / "x.parquet").exists()
    with pytest.raises(ValueError, match="null_not_allowed"):
        write_dataset(table, tmp_path / "ds", "lot_releases")


def test_write_refuses_int_and_bool_nulls(tmp_path):
    """Same gate as the timestamp case, for the other silent corruptions.

    A null int round-trips through Parquet as 0 and a null bool as
    False; both must be refused before the write, not discovered after.
    """
    pytest.importorskip("pyarrow")
    from datetime import date, datetime

    from resilimes.schema.io import table_from_records, write_parquet

    int_null = table_from_records(
        [
            {
                "lot_id": "L1",
                "release_at": datetime(2026, 12, 14, tzinfo=UTC),
                "wafer_count": None,
                "snapshot_id": "s1",
                "source_row_hash": None,
            }
        ],
        "lot_releases",
    )
    with pytest.raises(ValueError, match="null_not_allowed"):
        write_parquet(int_null, tmp_path / "int.parquet", "lot_releases")
    assert not (tmp_path / "int.parquet").exists()

    bool_null = table_from_records(
        [
            {
                "calendar_date": date(2026, 12, 14),
                "is_working_day": None,
                "snapshot_id": "s1",
                "source_row_hash": None,
            }
        ],
        "factory_calendar",
    )
    with pytest.raises(ValueError, match="null_not_allowed"):
        write_parquet(bool_null, tmp_path / "bool.parquet", "factory_calendar")
    assert not (tmp_path / "bool.parquet").exists()


def test_write_validates_before_cast(tmp_path):
    """Extra columns and wrong types must be refused, not cast away.

    Regression: _prepare used to cast to the catalog schema first, so
    extra columns were dropped silently, castable wrong types (int64
    for a declared int32, a naive timestamp for timestamp[us, UTC])
    were converted without a word, and validate_table never saw them.
    """
    pytest.importorskip("pyarrow")
    from datetime import datetime

    import pyarrow as pa

    from resilimes.schema.io import table_from_records, write_parquet

    table = table_from_records(
        [
            {
                "lot_id": "L1",
                "release_at": datetime(2026, 12, 14, tzinfo=UTC),
                "wafer_count": 25,
                "snapshot_id": "s1",
                "source_row_hash": None,
            }
        ],
        "lot_releases",
    )

    extra = table.append_column("junk", pa.array([1]))
    with pytest.raises(ValueError, match="extra_columns"):
        write_parquet(extra, tmp_path / "extra.parquet", "lot_releases")

    wide_int = table.set_column(
        table.schema.get_field_index("wafer_count"),
        "wafer_count",
        pa.array([25], type=pa.int64()),
    )
    with pytest.raises(ValueError, match="type_mismatch"):
        write_parquet(wide_int, tmp_path / "wide.parquet", "lot_releases")

    naive = table.set_column(
        table.schema.get_field_index("release_at"),
        "release_at",
        pa.array([datetime(2026, 12, 14)]),
    )
    with pytest.raises(ValueError, match="type_mismatch"):
        write_parquet(naive, tmp_path / "naive.parquet", "lot_releases")

    # Column order alone is not a defect: it is normalised, not refused.
    reordered = table.select(list(reversed(table.column_names)))
    path = write_parquet(reordered, tmp_path / "ok.parquet", "lot_releases")
    assert path.exists()


def test_write_refuses_duplicate_primary_key(tmp_path):
    """Duplicate primary keys must be refused at write, on both paths.

    validate_table already reports duplicate_primary_key, but until now
    no test pinned that the write gate acts on it: a refactor that only
    refused nulls would have stayed green while duplicate rows landed.
    The rows are otherwise valid, so the duplicate is the sole defect.
    """
    pytest.importorskip("pyarrow")
    from datetime import datetime

    from resilimes.schema.io import table_from_records, write_dataset, write_parquet
    from resilimes.schema.validate import validate_table

    row = {
        "lot_id": "L1",
        "release_at": datetime(2026, 12, 14, tzinfo=UTC),
        "wafer_count": 25,
        "snapshot_id": "s1",
        "source_row_hash": None,
    }
    # Same primary key (snapshot_id, lot_id), different non-key values:
    # a row-dedup implementation must not be able to pass this off.
    twin = {**row, "wafer_count": 13}
    table = table_from_records([row, twin], "lot_releases")
    assert {i.code for i in validate_table(table, "lot_releases")} == {
        "duplicate_primary_key"
    }
    with pytest.raises(ValueError, match="duplicate_primary_key"):
        write_parquet(table, tmp_path / "dup.parquet", "lot_releases")
    assert not (tmp_path / "dup.parquet").exists()
    with pytest.raises(ValueError, match="duplicate_primary_key"):
        write_dataset(table, tmp_path / "ds", "lot_releases")
    assert not list(tmp_path.rglob("*.parquet"))
    # Normal control: one of the rows alone writes fine.
    single = table_from_records([row], "lot_releases")
    assert write_parquet(single, tmp_path / "ok.parquet", "lot_releases").exists()


def test_write_refuses_invalid_interval(tmp_path):
    """An ends_at before starts_at must be refused at write, both paths.

    Same gap as the duplicate-key case: invalid_interval existed in
    validate_table with no write-refusal test. The row is otherwise
    valid, so the inverted interval is the sole defect. A zero-length
    interval (ends_at == starts_at) is not refused: the catalog
    declares [starts_at, ends_at) and validate only flags end < start.
    """
    pytest.importorskip("pyarrow")
    from datetime import datetime, timedelta

    from resilimes.schema.io import table_from_records, write_dataset, write_parquet
    from resilimes.schema.validate import validate_table

    start = datetime(2026, 12, 14, 12, tzinfo=UTC)
    bad = table_from_records(
        [
            {
                "tool_id": "T1",
                "starts_at": start,
                "ends_at": start - timedelta(hours=1),
                "is_active": True,
                "snapshot_id": "s1",
                "source_row_hash": None,
            }
        ],
        "maintenance_windows",
    )
    assert {i.code for i in validate_table(bad, "maintenance_windows")} == {
        "invalid_interval"
    }
    with pytest.raises(ValueError, match="invalid_interval"):
        write_parquet(bad, tmp_path / "bad.parquet", "maintenance_windows")
    assert not (tmp_path / "bad.parquet").exists()
    with pytest.raises(ValueError, match="invalid_interval"):
        write_dataset(bad, tmp_path / "ds", "maintenance_windows")
    assert not list(tmp_path.rglob("*.parquet"))

    ok = table_from_records(
        [
            {
                "tool_id": "T1",
                "starts_at": start,
                "ends_at": start + timedelta(hours=1),
                "is_active": True,
                "snapshot_id": "s1",
                "source_row_hash": None,
            }
        ],
        "maintenance_windows",
    )
    assert write_parquet(ok, tmp_path / "ok.parquet", "maintenance_windows").exists()

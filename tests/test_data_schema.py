import pytest

from resilimes.schema import DATASETS, INPUT_DATASETS, OUTPUT_DATASETS, get_dataset


def test_catalog_covers_input_and_output_without_duplicate_names():
    assert len(DATASETS) == len({d.name for d in DATASETS})
    assert len(INPUT_DATASETS) == 39
    assert [d.name for d in OUTPUT_DATASETS] == ["schedule_events", "aux_resource_events"]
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

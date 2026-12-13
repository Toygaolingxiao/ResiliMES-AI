"""High-throughput Parquet/Arrow IO plus a strict CSV import adapter.

Runtime reads never infer types from CSV and never load a whole schedule as
Python strings. Callers project only needed columns, push filters into the
dataset scanner, and consume record batches.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Sequence
from pathlib import Path
from typing import Any

from .arrow import arrow_schema, require_pyarrow
from .catalog import Dataset, DataType, get_dataset
from .validate import validate_table

DEFAULT_BATCH_SIZE = 65_536
DEFAULT_ROW_GROUP_SIZE = 131_072


def _ds(dataset: Dataset | str) -> Dataset:
    return get_dataset(dataset) if isinstance(dataset, str) else dataset


def _prepare(table: Any, ds: Dataset) -> Any:
    """Validate the caller's table as-is, then cast to the catalog schema.

    Validation must run before any cast. Casting first hides exactly the
    defects the gate exists to catch: extra columns are dropped silently,
    wrong-but-castable types (a naive timestamp, an int64 where int32 is
    declared) are converted without a word, and uncastable types escape
    as raw Arrow exceptions instead of a refusal. Writing without this
    gate also silently corrupts non-nullable nulls: Parquet round-trips
    a null timestamp as the 1970 epoch (and null ints/bools as 0/False),
    after which validate_table reports no issue.

    After validation the cast only normalises column order, field
    nullability flags and schema metadata; the types already match.
    """
    issues = validate_table(table, ds)
    if issues:
        detail = "; ".join(f"{i.code}: {i.message}" for i in issues)
        raise ValueError(f"refusing to write invalid {ds.name} table: {detail}")
    expected = arrow_schema(ds)
    if list(table.column_names) != list(ds.field_names):
        table = table.select(list(ds.field_names))
    if table.schema.remove_metadata() != expected.remove_metadata():
        try:
            table = table.cast(expected)
        except Exception as exc:  # ArrowInvalid and friends
            raise ValueError(
                f"refusing to write invalid {ds.name} table: cast to catalog schema failed: {exc}"
            ) from exc
    return table


def write_parquet(
    table: Any,
    path: str | Path,
    dataset: Dataset | str,
    *,
    row_group_size: int = DEFAULT_ROW_GROUP_SIZE,
    compression: str = "zstd",
    compression_level: int = 3,
) -> Path:
    """Write one typed table with dictionary encoding and row-group statistics."""
    require_pyarrow()
    import pyarrow.parquet as pq

    ds = _ds(dataset)
    table = _prepare(table, ds)
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(
        table,
        out,
        row_group_size=row_group_size,
        compression=compression,
        compression_level=compression_level,
        use_dictionary=True,
        write_statistics=True,
        data_page_size=1024 * 1024,
        store_schema=True,
    )
    return out


def write_dataset(
    table: Any,
    root: str | Path,
    dataset: Dataset | str,
    *,
    row_group_size: int = DEFAULT_ROW_GROUP_SIZE,
) -> Path:
    """Write a partitioned Parquet dataset when the catalog declares partitions."""
    require_pyarrow()
    import pyarrow.dataset as pads

    ds = _ds(dataset)
    table = _prepare(table, ds)
    out = Path(root) / ds.name
    out.mkdir(parents=True, exist_ok=True)
    pads.write_dataset(
        table,
        out,
        format="parquet",
        partitioning=list(ds.partition_by) or None,
        existing_data_behavior="overwrite_or_ignore",
        max_rows_per_group=row_group_size,
        file_options=pads.ParquetFileFormat().make_write_options(
            compression="zstd",
            compression_level=3,
            use_dictionary=True,
            write_statistics=True,
            data_page_size=1024 * 1024,
        ),
    )
    return out


def scan_parquet(
    path: str | Path,
    dataset: Dataset | str,
    *,
    columns: Sequence[str] | None = None,
    filter_expression: Any | None = None,
    batch_size: int = DEFAULT_BATCH_SIZE,
) -> Iterator[Any]:
    """Stream record batches with projection + predicate pushdown.

    `filter_expression` is a pyarrow.dataset expression, e.g.
    `ds.field("tool_id") == "T1"`. It is evaluated against row-group
    statistics before pages are decoded where possible.
    """
    require_pyarrow()
    import pyarrow.dataset as pads

    ds = _ds(dataset)
    selected = list(columns) if columns is not None else list(ds.field_names)
    unknown = set(selected) - set(ds.field_names)
    if unknown:
        raise ValueError(f"unknown columns for {ds.name}: {sorted(unknown)}")
    dataset_obj = pads.dataset(path, format="parquet", schema=arrow_schema(ds))
    scanner = dataset_obj.scanner(
        columns=selected,
        filter=filter_expression,
        batch_size=batch_size,
        use_threads=True,
        fragment_readahead=4,
        batch_readahead=8,
    )
    yield from scanner.to_batches()


def read_parquet(
    path: str | Path,
    dataset: Dataset | str,
    *,
    columns: Sequence[str] | None = None,
    filter_expression: Any | None = None,
    batch_size: int = DEFAULT_BATCH_SIZE,
) -> Any:
    pa = require_pyarrow()
    batches = list(
        scan_parquet(
            path,
            dataset,
            columns=columns,
            filter_expression=filter_expression,
            batch_size=batch_size,
        )
    )
    if batches:
        return pa.Table.from_batches(batches)
    ds = _ds(dataset)
    schema = arrow_schema(ds)
    if columns is not None:
        schema = pa.schema([schema.field(c) for c in columns])
    return schema.empty_table()


def _csv_column_types(ds: Dataset) -> dict[str, Any]:
    pa = require_pyarrow()
    mapping = {
        DataType.ID: pa.string(),
        DataType.STRING: pa.string(),
        DataType.BOOL: pa.bool_(),
        DataType.INT32: pa.int32(),
        DataType.INT64: pa.int64(),
        DataType.FLOAT64: pa.float64(),
        DataType.DATE: pa.date32(),
        DataType.TIMESTAMP: pa.timestamp("us", tz="UTC"),
        DataType.DURATION_S: pa.int64(),
    }
    return {f.name: mapping[f.type] for f in ds.fields if f.name != "aux_resource_ids"}


def scan_csv_import(
    path: str | Path,
    dataset: Dataset | str,
    *,
    columns: Sequence[str] | None = None,
    block_size: int = 8 * 1024 * 1024,
) -> Iterator[Any]:
    """Strict, typed, streaming CSV import. No type inference, no dtype=str."""
    require_pyarrow()
    import pyarrow.csv as pacsv

    ds = _ds(dataset)
    selected = (
        list(columns)
        if columns is not None
        else [c for c in ds.field_names if c != "aux_resource_ids"]
    )
    reader = pacsv.open_csv(
        path,
        read_options=pacsv.ReadOptions(block_size=block_size, use_threads=True),
        parse_options=pacsv.ParseOptions(delimiter=","),
        convert_options=pacsv.ConvertOptions(
            column_types=_csv_column_types(ds),
            include_columns=selected,
            timestamp_parsers=["%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%d %H:%M:%S%z", "%Y%m%d%H%M%S"],
            strings_can_be_null=True,
            quoted_strings_can_be_null=False,
        ),
    )
    yield from reader


def table_from_records(records: Iterable[dict[str, Any]], dataset: Dataset | str) -> Any:
    pa = require_pyarrow()
    return pa.Table.from_pylist(list(records), schema=arrow_schema(_ds(dataset)))

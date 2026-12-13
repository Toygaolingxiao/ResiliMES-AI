"""Arrow schema construction. PyArrow is an optional `data` extra."""

from __future__ import annotations

from typing import Any

from .catalog import Dataset, DataType, Field, get_dataset


def require_pyarrow() -> Any:
    try:
        import pyarrow as pa
    except ImportError as exc:  # pragma: no cover - exercised by message only
        raise RuntimeError("PyArrow is required for columnar IO; install resilimes[data]") from exc
    return pa


def arrow_type(field: Field) -> Any:
    pa = require_pyarrow()
    return {
        DataType.ID: pa.dictionary(index_type=pa.int32(), value_type=pa.string()),
        DataType.STRING: pa.string(),
        DataType.BOOL: pa.bool_(),
        DataType.INT32: pa.int32(),
        DataType.INT64: pa.int64(),
        DataType.FLOAT64: pa.float64(),
        DataType.DATE: pa.date32(),
        DataType.TIMESTAMP: pa.timestamp("us", tz="UTC"),
        DataType.DURATION_S: pa.int64(),
    }[field.type]


def arrow_schema(dataset: Dataset | str) -> Any:
    pa = require_pyarrow()
    ds = get_dataset(dataset) if isinstance(dataset, str) else dataset
    fields = []
    for field in ds.fields:
        # aux_resource_ids is a real list in Arrow; CSV interchange uses JSON.
        typ = pa.list_(pa.string()) if field.name == "aux_resource_ids" else arrow_type(field)
        fields.append(pa.field(field.name, typ, nullable=field.nullable))
    return pa.schema(
        fields,
        metadata={
            b"resilimes.dataset": ds.name.encode(),
            b"resilimes.schema_version": b"1",
            b"resilimes.primary_key": ",".join(ds.primary_key).encode(),
            b"resilimes.sort_by": ",".join(ds.sort_by).encode(),
        },
    )

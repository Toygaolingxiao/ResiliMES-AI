"""Schema validation that fails loudly instead of silently passing bad data."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .arrow import arrow_schema
from .catalog import Dataset, get_dataset


@dataclass(frozen=True)
class ValidationIssue:
    code: str
    message: str


def validate_table(
    table: Any, dataset: Dataset | str, *, allow_extra: bool = False
) -> list[ValidationIssue]:
    ds = get_dataset(dataset) if isinstance(dataset, str) else dataset
    issues: list[ValidationIssue] = []
    expected = arrow_schema(ds)
    names = list(table.column_names)
    missing = [c for c in ds.field_names if c not in names]
    extra = [c for c in names if c not in ds.field_names]
    if missing:
        issues.append(ValidationIssue("missing_columns", f"{ds.name}: missing {missing}"))
    if extra and not allow_extra:
        issues.append(ValidationIssue("extra_columns", f"{ds.name}: extra {extra}"))
    for field in ds.fields:
        if field.name not in names:
            continue
        actual = table.schema.field(field.name)
        wanted = expected.field(field.name)
        if actual.type != wanted.type:
            issues.append(
                ValidationIssue(
                    "type_mismatch", f"{ds.name}.{field.name}: {actual.type} != {wanted.type}"
                )
            )
        if not field.nullable and table.column(field.name).null_count:
            issues.append(
                ValidationIssue(
                    "null_not_allowed",
                    f"{ds.name}.{field.name}: {table.column(field.name).null_count} nulls",
                )
            )
    if ds.primary_key and all(c in names for c in ds.primary_key):
        keys = list(zip(*(table.column(c).to_pylist() for c in ds.primary_key), strict=True))
        if len(keys) != len(set(keys)):
            issues.append(
                ValidationIssue("duplicate_primary_key", f"{ds.name}: duplicate {ds.primary_key}")
            )
    for start, end in (("starts_at", "ends_at"), ("valid_from", "valid_to")):
        if start in names and end in names:
            bad = sum(
                1
                for a, b in zip(
                    table.column(start).to_pylist(), table.column(end).to_pylist(), strict=True
                )
                if a is not None and b is not None and b < a
            )
            if bad:
                issues.append(
                    ValidationIssue(
                        "invalid_interval", f"{ds.name}: {bad} rows with {end} < {start}"
                    )
                )
    return issues

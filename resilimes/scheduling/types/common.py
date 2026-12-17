"""Common immutable primitives and canonical hashing (L0, stdlib only)."""

from __future__ import annotations

import dataclasses
import hashlib
import json
from enum import StrEnum
from typing import Any


class E10State(StrEnum):
    """SEMI E10 six-state equipment model."""

    PRD = "PRD"
    SBY = "SBY"
    SDT = "SDT"
    UDT = "UDT"
    ENG = "ENG"
    NST = "NST"


class Lifecycle(StrEnum):
    """Mutually exclusive physical lot lifecycle states."""

    IN_PROCESS = "IN_PROCESS"
    IN_TRANSIT = "IN_TRANSIT"
    WAITING = "WAITING"
    HELD = "HELD"
    FINISHED = "FINISHED"


@dataclasses.dataclass(frozen=True, slots=True)
class LoadLotMember:
    """Single lot-step-pass member inside a single-lot or cross-step batch Load."""

    lot_id: str
    step_id: str
    sequence: int
    pass_count: int = 1

    def __post_init__(self) -> None:
        if not self.lot_id:
            raise ValueError("lot_id must be non-empty")
        if not self.step_id:
            raise ValueError("step_id must be non-empty")
        if self.sequence < 0:
            raise ValueError("sequence must be >= 0")
        if self.pass_count < 1:
            raise ValueError("pass_count must be >= 1")


@dataclasses.dataclass(frozen=True, slots=True)
class KVPair:
    """Deterministic key-value entry replacing mutable dicts on the Rust boundary (BD-04)."""

    key: str
    value: Any


@dataclasses.dataclass(frozen=True, slots=True)
class LockedLotTarget:
    """Deterministic entry replacing dict[tuple[str, str, int], str] (BD-04)."""

    lot_id: str
    step_id: str
    pass_count: int
    tool_id: str


def _to_canonical_obj(obj: Any) -> Any:
    if dataclasses.is_dataclass(obj) and not isinstance(obj, type):
        return {f.name: _to_canonical_obj(getattr(obj, f.name)) for f in dataclasses.fields(obj)}
    if isinstance(obj, StrEnum):
        return obj.value
    if isinstance(obj, (list, tuple)):
        return [_to_canonical_obj(item) for item in obj]
    if isinstance(obj, (set, frozenset)):
        return sorted(_to_canonical_obj(item) for item in obj)
    if isinstance(obj, dict):
        return {
            str(k): _to_canonical_obj(v) for k, v in sorted(obj.items(), key=lambda kv: str(kv[0]))
        }
    return obj


def canonical_json(obj: Any) -> str:
    """Serialize any scheduling value object to deterministic canonical JSON."""
    return json.dumps(
        _to_canonical_obj(obj),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )


def canonical_sha256(obj: Any) -> str:
    """Compute sha256:<hex> digest over canonical JSON."""
    digest = hashlib.sha256(canonical_json(obj).encode("utf-8")).hexdigest()
    return f"sha256:{digest}"

"""Decision result for the product ``decide()`` entry (#145)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Decision:
    """Lots chosen for an idle tool, optional wake time, and batch reason."""

    lots: tuple[int, ...]
    wake_at: float | None
    reason: str

    def as_tuple(self) -> tuple[list[int], float | None, str]:
        """Legacy ``choose`` shape used inside ``_Sim``."""
        return list(self.lots), self.wake_at, self.reason

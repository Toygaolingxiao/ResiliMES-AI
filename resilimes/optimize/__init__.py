"""Opt-in fab optimization. Importing this package does not change dispatch.

The default simulator never imports this package. Callers opt in through
``EngineConfig`` / ``RESILIMES_OPT_ENGINE``.
"""

from resilimes.optimize.config import EngineConfig, WeightProfile
from resilimes.optimize.engine import DispatchOutcome, dispatch

__all__ = [
    "DispatchOutcome",
    "EngineConfig",
    "WeightProfile",
    "dispatch",
]

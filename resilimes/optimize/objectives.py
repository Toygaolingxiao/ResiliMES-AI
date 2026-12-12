"""Weighted sum, lexicographic order, and a Pareto archive.

Dispatch uses one method per decision. Pareto keeps an archive for what-if;
the line still executes the single best weighted (or lexicographic) plan.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from resilimes.optimize.config import WeightProfile


def weighted_total(raws: Mapping[str, float], profile: WeightProfile) -> float:
    """Sum of weight * raw. Missing weights contribute nothing."""
    return sum(profile.weight_of(name) * value for name, value in raws.items())


def lex_key(raws: Mapping[str, float], profile: WeightProfile) -> tuple[float, ...]:
    """Higher is better, left to right. Names absent from ``raws`` are 0."""
    return tuple(float(raws.get(name, 0.0)) for name in profile.lex_order)


def dominates(left: Mapping[str, float], right: Mapping[str, float]) -> bool:
    """True when every shared key of ``left`` is >= ``right`` and one is >.

    All keys are higher-better. Keys present on only one side are ignored.
    """
    keys = set(left) & set(right)
    if not keys:
        return False
    better = False
    for key in keys:
        if left[key] < right[key]:
            return False
        if left[key] > right[key]:
            better = True
    return better


def pareto_front(points: Sequence[Mapping[str, float]]) -> list[dict[str, float]]:
    """Non-dominated points, input order preserved."""
    kept: list[dict[str, float]] = []
    for point in points:
        if any(dominates(other, point) for other in points if other is not point):
            continue
        kept.append(dict(point))
    return kept

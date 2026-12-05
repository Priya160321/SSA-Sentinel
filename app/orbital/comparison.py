"""
Cross-source comparison engine.

Critical invariant (spec section 15/17): two sources are only ever compared
after being propagated to the *same* observation timestamp. This module
takes already-propagated PropagationResult objects rather than raw TLEs,
so it is structurally impossible to accidentally compare positions taken
at different times -- the caller must propagate both to one timestamp
first (see services/comparison_service.py for that orchestration).
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from app.orbital.propagation import PropagationResult


@dataclass
class SourceComparison:
    source_a: str
    source_b: str
    observation_time: datetime
    position_difference_km: Optional[float]
    velocity_difference_km_s: Optional[float]
    comparable: bool
    reason: Optional[str] = None  # populated when comparable is False

    def to_dict(self) -> dict:
        return {
            "source_a": self.source_a,
            "source_b": self.source_b,
            "observation_time": self.observation_time.isoformat(),
            "position_difference_km": self.position_difference_km,
            "velocity_difference_km_s": self.velocity_difference_km_s,
            "comparable": self.comparable,
            "reason": self.reason,
        }


def _euclidean_distance(a: tuple[float, float, float], b: tuple[float, float, float]) -> float:
    return math.sqrt(sum((a[i] - b[i]) ** 2 for i in range(3)))


def compare_sources(
    source_a_name: str,
    result_a: PropagationResult,
    source_b_name: str,
    result_b: PropagationResult,
    observation_time: datetime,
) -> SourceComparison:
    """
    Compare two already-propagated results for the same satellite at the
    same observation_time. Does NOT fabricate a comparison if either
    source failed to propagate -- that is reported as non-comparable with
    a reason, per spec section 17 ("do not fabricate a comparison").
    """
    if not result_a.success:
        return SourceComparison(
            source_a=source_a_name, source_b=source_b_name,
            observation_time=observation_time,
            position_difference_km=None, velocity_difference_km_s=None,
            comparable=False,
            reason=f"{source_a_name} propagation failed: {result_a.error}",
        )
    if not result_b.success:
        return SourceComparison(
            source_a=source_a_name, source_b=source_b_name,
            observation_time=observation_time,
            position_difference_km=None, velocity_difference_km_s=None,
            comparable=False,
            reason=f"{source_b_name} propagation failed: {result_b.error}",
        )

    pos_diff = _euclidean_distance(result_a.position_km, result_b.position_km)
    vel_diff = _euclidean_distance(result_a.velocity_km_s, result_b.velocity_km_s)

    return SourceComparison(
        source_a=source_a_name, source_b=source_b_name,
        observation_time=observation_time,
        position_difference_km=pos_diff,
        velocity_difference_km_s=vel_diff,
        comparable=True,
    )


def compare_all_available_pairs(
    propagations: dict[str, PropagationResult],
    observation_time: datetime,
) -> list[SourceComparison]:
    """
    Given a dict of {source_name: PropagationResult} for a single satellite
    at a single observation_time, compare every unordered pair of sources
    that are both present. Per spec section 17: if only two providers are
    available, compare those two; if only one, produce no comparisons
    (never fabricate one out of a single source).
    """
    names = sorted(propagations.keys())
    comparisons: list[SourceComparison] = []
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            a, b = names[i], names[j]
            comparisons.append(
                compare_sources(a, propagations[a], b, propagations[b], observation_time)
            )
    return comparisons

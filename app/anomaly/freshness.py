"""
Epoch freshness classification (spec section 20).

current_time - TLE_epoch, evaluated consistently in UTC, classified against
configurable thresholds. Distinguished states: fresh / aging / stale /
critical_stale / future_dated (future-dated should already have been
rejected by validation, but this module reports it independently in case
it's invoked on data that skipped validation).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum

from app.core.thresholds import Thresholds, DEFAULT_THRESHOLDS


class FreshnessState(str, Enum):
    FUTURE_DATED = "future_dated"
    FRESH = "fresh"
    AGING = "aging"
    STALE = "stale"
    CRITICAL_STALE = "critical_stale"


@dataclass
class FreshnessResult:
    state: FreshnessState
    age_hours: float

    def to_dict(self) -> dict:
        return {"state": self.state.value, "age_hours": self.age_hours}


def classify_freshness(
    epoch: datetime,
    now: datetime | None = None,
    thresholds: Thresholds = DEFAULT_THRESHOLDS,
) -> FreshnessResult:
    now = now or datetime.now(timezone.utc)
    if epoch.tzinfo is None:
        epoch = epoch.replace(tzinfo=timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)

    age_seconds = (now - epoch).total_seconds()
    age_hours = age_seconds / 3600.0

    if age_hours < 0:
        return FreshnessResult(state=FreshnessState.FUTURE_DATED, age_hours=age_hours)
    if age_hours >= thresholds.stale_critical_hours:
        return FreshnessResult(state=FreshnessState.CRITICAL_STALE, age_hours=age_hours)
    if age_hours >= thresholds.stale_warning_hours:
        return FreshnessResult(state=FreshnessState.STALE, age_hours=age_hours)
    # "aging" = past half of the warning threshold but not yet stale
    if age_hours >= thresholds.stale_warning_hours / 2:
        return FreshnessResult(state=FreshnessState.AGING, age_hours=age_hours)
    return FreshnessResult(state=FreshnessState.FRESH, age_hours=age_hours)

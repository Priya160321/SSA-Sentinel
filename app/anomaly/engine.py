"""
Anomaly detection engine (spec section 24).

This module does not talk to the database or providers directly -- it is
a pure function of already-computed signals (validation results per
source, freshness per source, cross-source comparisons, drift result,
and which sources are missing/failed). That keeps it independently
testable and reusable by both the live pipeline and the demo scenario
generator (spec section 53: anomaly engine must be real in both paths).
"""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from app.anomaly.types import AnomalyEvent, AnomalyType, AnomalySeverity
from app.anomaly.freshness import FreshnessResult, FreshnessState
from app.anomaly.drift import DriftResult, DriftSeverity
from app.orbital.tle_validation import TLEValidationResult
from app.orbital.comparison import SourceComparison
from app.core.thresholds import Thresholds, DEFAULT_THRESHOLDS


def detect_anomalies(
    *,
    norad_id: int,
    now: datetime,
    validations: dict[str, TLEValidationResult],
    freshness: dict[str, FreshnessResult],
    comparisons: list[SourceComparison],
    drift: Optional[DriftResult] = None,
    unavailable_sources: Optional[dict[str, str]] = None,  # {source: reason}
    thresholds: Thresholds = DEFAULT_THRESHOLDS,
) -> list[AnomalyEvent]:
    events: list[AnomalyEvent] = []
    unavailable_sources = unavailable_sources or {}

    # --- Validation-based anomalies ---
    for source, v in validations.items():
        if not v.checksum_valid:
            events.append(AnomalyEvent(
                type=AnomalyType.CHECKSUM_FAILURE, severity=AnomalySeverity.CRITICAL,
                satellite_norad_id=norad_id, detected_at=now, sources=[source],
                evidence={"errors": v.errors}, message=f"{source}: TLE checksum validation failed",
            ))
        elif not v.valid:
            events.append(AnomalyEvent(
                type=AnomalyType.INVALID_TLE, severity=AnomalySeverity.CRITICAL,
                satellite_norad_id=norad_id, detected_at=now, sources=[source],
                evidence={"errors": v.errors}, message=f"{source}: TLE failed structural/epoch validation",
            ))
        if v.valid and not v.epoch_valid:
            events.append(AnomalyEvent(
                type=AnomalyType.FUTURE_EPOCH, severity=AnomalySeverity.WARNING,
                satellite_norad_id=norad_id, detected_at=now, sources=[source],
                evidence={"epoch": v.epoch.isoformat() if v.epoch else None},
                message=f"{source}: TLE epoch is invalid or future-dated",
            ))

    # --- Freshness-based anomalies ---
    for source, f in freshness.items():
        if f.state == FreshnessState.STALE:
            events.append(AnomalyEvent(
                type=AnomalyType.STALE_EPOCH, severity=AnomalySeverity.WARNING,
                satellite_norad_id=norad_id, detected_at=now, sources=[source],
                evidence={"observed": round(f.age_hours, 2), "threshold": thresholds.stale_warning_hours, "unit": "hours"},
                message=f"{source}: TLE epoch is stale ({f.age_hours:.1f}h old)",
            ))
        elif f.state == FreshnessState.CRITICAL_STALE:
            events.append(AnomalyEvent(
                type=AnomalyType.STALE_EPOCH, severity=AnomalySeverity.CRITICAL,
                satellite_norad_id=norad_id, detected_at=now, sources=[source],
                evidence={"observed": round(f.age_hours, 2), "threshold": thresholds.stale_critical_hours, "unit": "hours"},
                message=f"{source}: TLE epoch is critically stale ({f.age_hours:.1f}h old)",
            ))
        elif f.state == FreshnessState.FUTURE_DATED:
            events.append(AnomalyEvent(
                type=AnomalyType.FUTURE_EPOCH, severity=AnomalySeverity.WARNING,
                satellite_norad_id=norad_id, detected_at=now, sources=[source],
                evidence={"age_hours": round(f.age_hours, 2)},
                message=f"{source}: TLE epoch is future-dated",
            ))

    # --- Cross-source comparison anomalies ---
    for c in comparisons:
        if not c.comparable:
            continue
        if c.position_difference_km is not None and c.position_difference_km >= thresholds.position_warning_km:
            sev = AnomalySeverity.CRITICAL if c.position_difference_km >= thresholds.position_critical_km else AnomalySeverity.WARNING
            threshold = thresholds.position_critical_km if sev == AnomalySeverity.CRITICAL else thresholds.position_warning_km
            events.append(AnomalyEvent(
                type=AnomalyType.POSITION_VARIANCE, severity=sev,
                satellite_norad_id=norad_id, detected_at=now, sources=[c.source_a, c.source_b],
                evidence={"observed": round(c.position_difference_km, 3), "threshold": threshold, "unit": "km"},
                message=f"{c.source_a} vs {c.source_b}: position differs by {c.position_difference_km:.2f} km",
            ))
        if c.velocity_difference_km_s is not None and c.velocity_difference_km_s >= thresholds.velocity_warning_km_s:
            sev = AnomalySeverity.CRITICAL if c.velocity_difference_km_s >= thresholds.velocity_critical_km_s else AnomalySeverity.WARNING
            threshold = thresholds.velocity_critical_km_s if sev == AnomalySeverity.CRITICAL else thresholds.velocity_warning_km_s
            events.append(AnomalyEvent(
                type=AnomalyType.VELOCITY_SHIFT, severity=sev,
                satellite_norad_id=norad_id, detected_at=now, sources=[c.source_a, c.source_b],
                evidence={"observed": round(c.velocity_difference_km_s, 4), "threshold": threshold, "unit": "km/s"},
                message=f"{c.source_a} vs {c.source_b}: velocity differs by {c.velocity_difference_km_s:.4f} km/s",
            ))

    # --- Drift anomaly ---
    if drift is not None and drift.severity != DriftSeverity.NONE:
        sev = AnomalySeverity.CRITICAL if drift.severity == DriftSeverity.CRITICAL else AnomalySeverity.WARNING
        events.append(AnomalyEvent(
            type=AnomalyType.ORBITAL_DRIFT, severity=sev,
            satellite_norad_id=norad_id, detected_at=now, sources=list(validations.keys()),
            evidence=drift.to_dict(),
            message="Orbital elements have drifted from the historical baseline beyond configured threshold",
        ))

    # --- Missing / failed sources ---
    for source, reason in unavailable_sources.items():
        events.append(AnomalyEvent(
            type=AnomalyType.SOURCE_FAILURE, severity=AnomalySeverity.WARNING,
            satellite_norad_id=norad_id, detected_at=now, sources=[source],
            evidence={"reason": reason},
            message=f"{source}: unavailable for this satellite ({reason})",
        ))

    return events

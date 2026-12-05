from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.base import get_db
from app.models.models import Satellite, User, RiskAssessmentRow, AnomalyEventRow
from app.schemas.schemas import SatelliteSummaryOut, SatelliteDetailOut, RiskAssessmentOut, AnomalyEventOut
from app.security.dependencies import get_current_user
from app.services.query_service import (
    latest_risk_for_satellite, active_anomalies_for_satellite, sources_available_for_satellite,
)

router = APIRouter(prefix="/api/satellites", tags=["satellites"])


@router.get("", response_model=list[SatelliteSummaryOut])
def list_satellites(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    satellites = db.scalars(select(Satellite)).all()
    out = []
    for sat in satellites:
        risk = latest_risk_for_satellite(db, sat.id)
        anomalies = active_anomalies_for_satellite(db, sat.id)
        out.append(SatelliteSummaryOut(
            norad_id=sat.norad_id, name=sat.name,
            latest_risk_score=risk.score if risk else None,
            latest_classification=risk.classification if risk else None,
            active_anomaly_count=len(anomalies),
            sources_available=sources_available_for_satellite(db, sat.id),
        ))
    return out


@router.get("/{norad_id}", response_model=SatelliteDetailOut)
def get_satellite(norad_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    sat = db.scalar(select(Satellite).where(Satellite.norad_id == norad_id))
    if sat is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Satellite not found")

    risk_row = latest_risk_for_satellite(db, sat.id)
    latest_risk = None
    if risk_row is not None:
        latest_risk = RiskAssessmentOut(
            score=risk_row.score, classification=risk_row.classification,
            assessed_at=risk_row.assessed_at, contributions=risk_row.contributions,
        )

    anomalies = [
        AnomalyEventOut(
            id=a.id, satellite_norad_id=sat.norad_id, type=a.type, severity=a.severity, sources=a.sources,
            evidence=a.evidence, message=a.message, detected_at=a.detected_at, resolved=a.resolved,
        )
        for a in active_anomalies_for_satellite(db, sat.id)
    ]

    return SatelliteDetailOut(
        norad_id=sat.norad_id, name=sat.name, is_tracked=sat.is_tracked,
        latest_risk=latest_risk, active_anomalies=anomalies,
    )


@router.get("/{norad_id}/history", response_model=list[RiskAssessmentOut])
def get_satellite_risk_history(norad_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Full risk-score history for charting (spec section 39/43)."""
    sat = db.scalar(select(Satellite).where(Satellite.norad_id == norad_id))
    if sat is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Satellite not found")
    rows = db.scalars(
        select(RiskAssessmentRow)
        .where(RiskAssessmentRow.satellite_id == sat.id)
        .order_by(RiskAssessmentRow.assessed_at.asc())
    ).all()
    return [
        RiskAssessmentOut(score=r.score, classification=r.classification, assessed_at=r.assessed_at, contributions=r.contributions)
        for r in rows
    ]


@router.get("/{norad_id}/anomalies", response_model=list[AnomalyEventOut])
def get_satellite_all_anomalies(norad_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Full anomaly history, including resolved ones (spec section 39: 'Historical anomalies' timeline)."""
    sat = db.scalar(select(Satellite).where(Satellite.norad_id == norad_id))
    if sat is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Satellite not found")
    rows = db.scalars(
        select(AnomalyEventRow)
        .where(AnomalyEventRow.satellite_id == sat.id)
        .order_by(AnomalyEventRow.detected_at.desc())
    ).all()
    return [
        AnomalyEventOut(
            id=a.id, satellite_norad_id=sat.norad_id, type=a.type, severity=a.severity, sources=a.sources,
            evidence=a.evidence, message=a.message, detected_at=a.detected_at, resolved=a.resolved,
        )
        for a in rows
    ]


@router.get("/{norad_id}/comparisons")
def get_satellite_comparisons(norad_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Cross-source comparison history (spec section 39)."""
    from app.models.models import SourceComparisonRow
    sat = db.scalar(select(Satellite).where(Satellite.norad_id == norad_id))
    if sat is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Satellite not found")
    rows = db.scalars(
        select(SourceComparisonRow)
        .where(SourceComparisonRow.satellite_id == sat.id)
        .order_by(SourceComparisonRow.observation_time.desc())
        .limit(100)
    ).all()
    return [{
        "source_a": c.source_a, "source_b": c.source_b,
        "observation_time": c.observation_time.isoformat(),
        "position_difference_km": c.position_difference_km,
        "velocity_difference_km_s": c.velocity_difference_km_s,
        "comparable": c.comparable, "reason": c.reason,
    } for c in rows]


@router.get("/{norad_id}/latest-position")
def get_satellite_latest_position(norad_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Most recent successful propagated geodetic position, for the 2D
    map / 3D globe (spec sections 41-42). Real SGP4-derived coordinates
    only -- never hardcoded."""
    from app.models.models import PropagationResultRow, TLERecord
    sat = db.scalar(select(Satellite).where(Satellite.norad_id == norad_id))
    if sat is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Satellite not found")
    row = db.scalar(
        select(PropagationResultRow)
        .join(TLERecord, PropagationResultRow.tle_record_id == TLERecord.id)
        .where(TLERecord.satellite_id == sat.id, PropagationResultRow.success.is_(True))
        .order_by(PropagationResultRow.observation_time.desc())
        .limit(1)
    )
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No successful propagation available for this satellite yet")
    return {
        "observation_time": row.observation_time.isoformat(),
        "latitude_deg": row.latitude_deg, "longitude_deg": row.longitude_deg, "altitude_km": row.altitude_km,
        "position_km": [row.position_x_km, row.position_y_km, row.position_z_km],
        "velocity_km_s": [row.velocity_x_km_s, row.velocity_y_km_s, row.velocity_z_km_s],
    }

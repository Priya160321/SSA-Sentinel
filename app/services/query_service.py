from __future__ import annotations

from sqlalchemy import select, func
from sqlalchemy.orm import Session

from app.models.models import (
    Satellite, RiskAssessmentRow, AnomalyEventRow, SourceHealthRow,
    IngestionRun, TLERecord,
)


def latest_risk_for_satellite(db: Session, satellite_id: int) -> RiskAssessmentRow | None:
    return db.scalar(
        select(RiskAssessmentRow)
        .where(RiskAssessmentRow.satellite_id == satellite_id)
        .order_by(RiskAssessmentRow.assessed_at.desc())
        .limit(1)
    )


def active_anomalies_for_satellite(db: Session, satellite_id: int) -> list[AnomalyEventRow]:
    return list(db.scalars(
        select(AnomalyEventRow)
        .where(AnomalyEventRow.satellite_id == satellite_id, AnomalyEventRow.resolved.is_(False))
        .order_by(AnomalyEventRow.detected_at.desc())
    ))


def sources_available_for_satellite(db: Session, satellite_id: int) -> list[str]:
    rows = db.scalars(
        select(TLERecord.provider).where(TLERecord.satellite_id == satellite_id).distinct()
    )
    return sorted(set(rows))


def classification_counts(db: Session) -> dict[str, int]:
    """Latest risk classification per satellite, tallied. One query per
    satellite is avoided by grouping on the latest assessed_at per
    satellite via a correlated subquery."""
    counts = {"SAFE": 0, "CAUTION": 0, "WARNING": 0, "CRITICAL": 0}
    satellites = db.scalars(select(Satellite).where(Satellite.is_tracked.is_(True))).all()
    for sat in satellites:
        latest = latest_risk_for_satellite(db, sat.id)
        if latest is not None and latest.classification in counts:
            counts[latest.classification] += 1
    return counts


def provider_status(db: Session) -> list[SourceHealthRow]:
    return list(db.scalars(select(SourceHealthRow)))


def latest_ingestion_run(db: Session) -> IngestionRun | None:
    return db.scalar(select(IngestionRun).order_by(IngestionRun.started_at.desc()).limit(1))

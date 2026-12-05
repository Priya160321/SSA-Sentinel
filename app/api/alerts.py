from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.base import get_db
from app.models.models import AnomalyEventRow, Satellite, User
from app.schemas.schemas import AnomalyEventOut
from app.security.dependencies import get_current_user

router = APIRouter(prefix="/api/alerts", tags=["alerts"])


def _to_out(a: AnomalyEventRow, norad_id: int) -> AnomalyEventOut:
    return AnomalyEventOut(
        id=a.id, satellite_norad_id=norad_id, type=a.type, severity=a.severity,
        sources=a.sources, evidence=a.evidence, message=a.message,
        detected_at=a.detected_at, resolved=a.resolved,
    )


@router.get("", response_model=list[AnomalyEventOut])
def list_alerts(
    severity: str | None = Query(None, description="Filter: info|warning|critical"),
    resolved: bool | None = Query(None),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    stmt = (
        select(AnomalyEventRow, Satellite.norad_id)
        .join(Satellite, AnomalyEventRow.satellite_id == Satellite.id)
        .order_by(AnomalyEventRow.detected_at.desc())
        .limit(200)
    )
    if severity:
        stmt = stmt.where(AnomalyEventRow.severity == severity.lower())
    if resolved is not None:
        stmt = stmt.where(AnomalyEventRow.resolved.is_(resolved))
    rows = db.execute(stmt).all()
    return [_to_out(a, norad_id) for a, norad_id in rows]


@router.get("/{alert_id}", response_model=AnomalyEventOut)
def get_alert(alert_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    row = db.execute(
        select(AnomalyEventRow, Satellite.norad_id)
        .join(Satellite, AnomalyEventRow.satellite_id == Satellite.id)
        .where(AnomalyEventRow.id == alert_id)
    ).first()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Alert not found")
    a, norad_id = row
    return _to_out(a, norad_id)

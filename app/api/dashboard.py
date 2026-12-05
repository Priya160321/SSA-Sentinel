from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select, func
from sqlalchemy.orm import Session

from app.db.base import get_db
from app.models.models import Satellite, AnomalyEventRow, User
from app.schemas.schemas import DashboardSummaryOut, ProviderStatusOut, IngestionRunOut
from app.security.dependencies import get_current_user
from app.services.query_service import classification_counts, provider_status, latest_ingestion_run
from app.providers.config import SpaceTrackConfig, N2YOConfig

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("/summary", response_model=DashboardSummaryOut)
def dashboard_summary(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    total_tracked = db.scalar(select(func.count(Satellite.id)).where(Satellite.is_tracked.is_(True))) or 0
    active_anomalies = db.scalar(select(func.count(AnomalyEventRow.id)).where(AnomalyEventRow.resolved.is_(False))) or 0

    health_rows = provider_status(db)
    provider_out = [
        ProviderStatusOut(
            provider=r.provider, enabled=r.enabled, configured=r.configured,
            last_success_at=r.last_success_at, last_failure_at=r.last_failure_at,
            last_error=r.last_error, records_received=r.records_received,
        )
        for r in health_rows
    ]

    run = latest_ingestion_run(db)
    run_out = None
    if run is not None:
        run_out = IngestionRunOut(
            id=run.id, started_at=run.started_at, finished_at=run.finished_at,
            mode=run.mode, status=run.status.value,
            providers_attempted=run.providers_attempted, providers_successful=run.providers_successful,
            providers_failed=run.providers_failed, records_received=run.records_received,
            records_valid=run.records_valid, records_invalid=run.records_invalid,
            anomalies_generated=run.anomalies_generated, error_summary=run.error_summary,
        )

    live_available = SpaceTrackConfig.from_env().is_configured() or N2YOConfig.from_env().is_configured()

    return DashboardSummaryOut(
        mode_available={"live": live_available, "demo": True},
        total_tracked_satellites=total_tracked,
        classification_counts=classification_counts(db),
        active_anomaly_count=active_anomalies,
        provider_status=provider_out,
        latest_ingestion_run=run_out,
    )

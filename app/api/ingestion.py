from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.base import get_db
from app.models.models import IngestionRun, User
from app.schemas.schemas import IngestionRunOut, RunDemoIngestionRequest, RunLiveIngestionRequest
from app.security.dependencies import get_current_user
from app.services.ingestion_service import run_demo_ingestion, run_live_ingestion
from app.services.demo_data import DemoScenario

router = APIRouter(prefix="/api/ingestion", tags=["ingestion"])


def _to_out(run: IngestionRun) -> IngestionRunOut:
    return IngestionRunOut(
        id=run.id, started_at=run.started_at, finished_at=run.finished_at,
        mode=run.mode, status=run.status.value,
        providers_attempted=run.providers_attempted, providers_successful=run.providers_successful,
        providers_failed=run.providers_failed, records_received=run.records_received,
        records_valid=run.records_valid, records_invalid=run.records_invalid,
        anomalies_generated=run.anomalies_generated, error_summary=run.error_summary,
    )


@router.post("/run/demo", response_model=IngestionRunOut)
def trigger_demo_ingestion(body: RunDemoIngestionRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    try:
        scenario = DemoScenario(body.scenario)
    except ValueError:
        valid = [s.value for s in DemoScenario]
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"Unknown scenario '{body.scenario}'. Valid: {valid}")
    run = run_demo_ingestion(db, scenario)
    return _to_out(run)


@router.post("/run/live", response_model=IngestionRunOut)
def trigger_live_ingestion(body: RunLiveIngestionRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if not body.norad_ids:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "norad_ids must not be empty")
    run = run_live_ingestion(db, body.norad_ids)
    return _to_out(run)


@router.get("/runs", response_model=list[IngestionRunOut])
def list_ingestion_runs(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    runs = db.scalars(select(IngestionRun).order_by(IngestionRun.started_at.desc()).limit(50)).all()
    return [_to_out(r) for r in runs]


@router.get("/runs/{run_id}", response_model=IngestionRunOut)
def get_ingestion_run(run_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    run = db.get(IngestionRun, run_id)
    if run is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ingestion run not found")
    return _to_out(run)

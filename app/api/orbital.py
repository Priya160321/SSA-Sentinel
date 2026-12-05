from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field
from sqlalchemy import select, func
from sqlalchemy.orm import Session

from app.db.base import get_db
from app.models.models import GroundStation, OrbitalRecord, PassPrediction, ProviderRequestEvent, RetrievalEvent, User
from app.providers.celestrak import CelesTrakProvider
from app.security.dependencies import get_current_user
from app.services.ingestion_service import _update_source_health
from app.services.orbital_service import predict_passes, store_omm, store_tle

router = APIRouter(prefix="/api/orbital", tags=["orbital records and prediction"])


def _utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


class StationInput(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    latitude_deg: float = Field(ge=-90, le=90)
    longitude_deg: float = Field(ge=-180, le=180)
    altitude_m: float = Field(ge=-500, le=10000)


class PredictionInput(BaseModel):
    record_id: int
    station_id: int
    start: datetime
    end: datetime
    nominal_downlink_hz: float = Field(gt=0)
    transmitter_reference: str = Field(min_length=1, max_length=128)
    minimum_elevation_deg: float = Field(default=10, ge=0, lt=90)
    sample_seconds: int = Field(default=30, ge=1, le=300)


class FetchInput(BaseModel):
    object_ids: list[str] = Field(min_length=1, max_length=10)


def _record_summary(row: OrbitalRecord, db: Session):
    retrievals = db.scalars(select(RetrievalEvent).where(RetrievalEvent.record_id == row.id)
                            .order_by(RetrievalEvent.retrieved_at.asc())).all()
    return {"id": row.id, "object_id": row.object_id, "name": row.name, "provider": row.provider,
            "format": row.format, "epoch": _utc(row.epoch), "retrieved_at": _utc(row.retrieved_at),
            "fingerprint": row.fingerprint, "version": row.version, "valid": not bool(row.validation_errors),
            "validation_errors": row.validation_errors, "raw_response_available": row.raw_response is not None,
            "raw_sha256": row.raw_sha256, "retrievals": [{"retrieved_at": _utc(event.retrieved_at),
                "raw_response_available": event.raw_response_available, "raw_sha256": event.raw_sha256,
                "retrieval_id": event.id} for event in retrievals]}


@router.post("/records/omm", status_code=status.HTTP_201_CREATED)
async def import_omm(request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    try:
        rows = store_omm(db, await request.body())
        db.commit()
    except ValueError as exc:
        db.rollback()
        raise HTTPException(422, str(exc)) from exc
    return [_record_summary(row, db) for row in rows]


@router.post("/records/tle", status_code=status.HTTP_201_CREATED)
async def import_tle(request: Request, provider: str = Query(default="Archive", max_length=32),
                     db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    try:
        row = store_tle(db, await request.body(), provider)
        db.commit()
    except ValueError as exc:
        db.rollback()
        raise HTTPException(422, str(exc)) from exc
    return _record_summary(row, db)


@router.post("/records/fetch/celestrak")
async def fetch_celestrak(data: FetchInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    now = datetime.now(timezone.utc)
    object_ids = list(dict.fromkeys(item.strip() for item in data.object_ids))
    if any(not item or len(item) > 128 for item in object_ids):
        raise HTTPException(422, "Catalogue IDs must be non-empty strings up to 128 characters")
    cached = {}
    missing = []
    for object_id in object_ids:
        row = db.scalar(select(OrbitalRecord).where(OrbitalRecord.object_id == object_id,
            OrbitalRecord.provider == "CelesTrak").order_by(OrbitalRecord.retrieved_at.desc()).limit(1))
        if row and _utc(row.retrieved_at) >= now - timedelta(hours=2):
            cached[object_id] = row
        else:
            missing.append(object_id)
    if missing:
        recent = db.scalar(select(func.count(ProviderRequestEvent.id)).where(
            ProviderRequestEvent.provider == "CelesTrak",
            ProviderRequestEvent.requested_at >= now - timedelta(hours=24))) or 0
        last = db.scalar(select(func.max(ProviderRequestEvent.requested_at)).where(
            ProviderRequestEvent.provider == "CelesTrak"))
        if recent + len(missing) > 10 or (_utc(last) and _utc(last) >= now - timedelta(hours=2)):
            raise HTTPException(429, "CelesTrak retrieval is limited to ten objects per 24 hours and one request per two hours")
        attempts = [ProviderRequestEvent(provider="CelesTrak", object_id=object_id, requested_at=now)
                    for object_id in missing]
        db.add_all(attempts)
        db.commit()
        try:
            fetched = await CelesTrakProvider().fetch_omm(missing)
            for item in fetched:
                rows = store_omm(db, item.payload, provider=item.source, expected_object_id=item.object_id,
                                 retrieved_at=item.retrieved_at)
            if rows:
                cached[item.object_id] = rows[0]
            for attempt in attempts:
                attempt.completed_at = datetime.now(timezone.utc)
                attempt.successful = True
            _update_source_health(db, "CelesTrak", success=True, error=None, records_received=len(fetched))
            db.commit()
        except Exception as exc:
            db.rollback()
            for attempt in attempts:
                attempt = db.get(ProviderRequestEvent, attempt.id)
                attempt.completed_at = datetime.now(timezone.utc)
                attempt.successful = False
                attempt.detail = str(exc)[:512]
            _update_source_health(db, "CelesTrak", success=False, error=str(exc)[:512], records_received=0)
            db.commit()
            raise HTTPException(502, "CelesTrak retrieval failed; no response was stored") from exc
    return [_record_summary(cached[object_id], db) for object_id in object_ids if object_id in cached]


@router.get("/records")
def list_records(object_id: str | None = None, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    query = select(OrbitalRecord).order_by(OrbitalRecord.object_id, OrbitalRecord.version.desc())
    if object_id is not None:
        query = query.where(OrbitalRecord.object_id == object_id)
    return [_record_summary(row, db) for row in db.scalars(query).all()]


@router.get("/records/{record_id}/raw", response_class=PlainTextResponse)
def get_raw_record(record_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    row = db.get(OrbitalRecord, record_id)
    if row is None:
        raise HTTPException(404, "Orbital record not found")
    if row.raw_response is None:
        raise HTTPException(404, "Original provider response is unavailable for this historical record")
    return row.raw_response


@router.get("/retrievals/{retrieval_id}/raw", response_class=PlainTextResponse)
def get_raw_retrieval(retrieval_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    event = db.get(RetrievalEvent, retrieval_id)
    if event is None:
        raise HTTPException(404, "Retrieval event not found")
    if event.raw_response is None:
        raise HTTPException(404, "Original response is unavailable for this historical retrieval")
    return event.raw_response


@router.get("/stations")
def list_stations(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return db.scalars(select(GroundStation).order_by(GroundStation.name)).all()


@router.post("/stations", status_code=status.HTTP_201_CREATED)
def create_station(data: StationInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if db.scalar(select(GroundStation).where(GroundStation.name == data.name)):
        raise HTTPException(409, "A station with this name already exists")
    row = GroundStation(**data.model_dump())
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


@router.post("/predictions", status_code=status.HTTP_201_CREATED)
def create_prediction(data: PredictionInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    record = db.get(OrbitalRecord, data.record_id)
    station = db.get(GroundStation, data.station_id)
    if record is None or station is None:
        raise HTTPException(404, "Orbital record or ground station not found")
    try:
        row = predict_passes(db, record, station, start=data.start, end=data.end,
            nominal_downlink_hz=data.nominal_downlink_hz,
            transmitter_reference=data.transmitter_reference,
            minimum_elevation_deg=data.minimum_elevation_deg, sample_seconds=data.sample_seconds)
        db.commit()
    except ValueError as exc:
        db.rollback()
        raise HTTPException(422, str(exc)) from exc
    return {"id": row.id, "created_at": _utc(row.created_at), "inputs": row.inputs, "results": row.results}


@router.get("/predictions/{prediction_id}")
def get_prediction(prediction_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    row = db.get(PassPrediction, prediction_id)
    if row is None:
        raise HTTPException(404, "Prediction not found")
    return {"id": row.id, "created_at": _utc(row.created_at), "inputs": row.inputs, "results": row.results}

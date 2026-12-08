from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.base import get_db
from app.lab.profiles import build_profile
from app.models.models import LabJob, LabProfile, PassPrediction, User
from app.security.dependencies import get_current_user
from app.services.audit_service import record_audit_event

router = APIRouter(prefix="/api/lab", tags=["lab simulator"])


class CreateProfileInput(BaseModel):
    prediction_id: int
    pass_index: int = Field(default=0, ge=0)
    lab_base_hz: float = Field(gt=0)
    dds_reference_hz: float = Field(gt=0, le=100_000_000)
    scenario: Literal["baseline", "constant_offset", "curve_distortion"]
    offset_hz: float = 0
    distortion_hz: float = 0


class CreateJobInput(BaseModel):
    profile_id: int
    mode: Literal["software_synthetic", "lab_hardware_simulation"]
    gate_ms: int = Field(default=1000, ge=10, le=10_000)
    dds_port: str | None = Field(default=None, min_length=1, max_length=128)
    counter_port: str | None = Field(default=None, min_length=1, max_length=128)


def _profile_out(row: LabProfile):
    return {"id": row.id, "prediction_id": row.prediction_id, "created_at": row.created_at,
        "label": row.label, "scenario": row.scenario, "lab_base_hz": row.lab_base_hz,
        "settings": row.settings, "points": row.points}


def _job_out(row: LabJob):
    return {"id": row.id, "profile_id": row.profile_id, "mode": row.mode, "status": row.status,
        "requested": row.requested, "result": row.result, "error": row.error,
        "created_at": row.created_at, "started_at": row.started_at, "finished_at": row.finished_at}


@router.post("/profiles", status_code=201)
def create_profile(data: CreateProfileInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    prediction = db.get(PassPrediction, data.prediction_id)
    if prediction is None:
        raise HTTPException(404, "Prediction not found")
    try:
        profile = build_profile(prediction, pass_index=data.pass_index, lab_base_hz=data.lab_base_hz,
            dds_reference_hz=data.dds_reference_hz, scenario=data.scenario,
            offset_hz=data.offset_hz, distortion_hz=data.distortion_hz)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    profile["settings"]["prediction_inputs"] = prediction.inputs
    row = LabProfile(prediction_id=prediction.id, created_at=datetime.now(timezone.utc),
        label=profile["label"], scenario=profile["scenario"], lab_base_hz=profile["lab_base_hz"],
        settings=profile["settings"], points=profile["points"])
    db.add(row)
    db.flush()
    record_audit_event(db, user_id=user.id, action="lab_profile_create", resource=str(row.id),
                       metadata={"scenario": row.scenario, "prediction_id": row.prediction_id})
    return _profile_out(row)


@router.get("/profiles")
def list_profiles(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = db.scalars(select(LabProfile).order_by(LabProfile.created_at.desc()).limit(100)).all()
    return [_profile_out(row) for row in rows]


@router.get("/profiles/{profile_id}")
def get_profile(profile_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    row = db.get(LabProfile, profile_id)
    if row is None:
        raise HTTPException(404, "Lab profile not found")
    return _profile_out(row)


@router.post("/jobs", status_code=202)
def create_job(data: CreateJobInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if data.mode == "lab_hardware_simulation":
        if not data.dds_port or not data.counter_port or data.dds_port == data.counter_port:
            raise HTTPException(422, "Hardware mode requires distinct DDS and counter serial ports")
        if data.dds_port.strip() != data.dds_port or data.counter_port.strip() != data.counter_port:
            raise HTTPException(422, "Serial port names must not include surrounding whitespace")
    profile = db.get(LabProfile, data.profile_id)
    if profile is None:
        raise HTTPException(404, "Lab profile not found")
    requested = {"gate_ms": data.gate_ms}
    if data.mode == "lab_hardware_simulation":
        requested.update(dds_port=data.dds_port, counter_port=data.counter_port)
    row = LabJob(profile_id=profile.id, mode=data.mode, status="QUEUED", requested=requested,
        created_at=datetime.now(timezone.utc))
    db.add(row)
    db.flush()
    record_audit_event(db, user_id=user.id, action="lab_job_create", resource=str(row.id),
                       metadata={"mode": row.mode, "profile_id": row.profile_id})
    return _job_out(row)


@router.get("/jobs")
def list_jobs(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = db.scalars(select(LabJob).order_by(LabJob.created_at.desc()).limit(100)).all()
    return [_job_out(row) for row in rows]


@router.get("/jobs/{job_id}")
def get_job(job_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    row = db.get(LabJob, job_id)
    if row is None:
        raise HTTPException(404, "Lab job not found")
    return _job_out(row)

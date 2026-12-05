from __future__ import annotations

import asyncio
from dataclasses import asdict

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.base import get_db
from app.models.models import User, UserRole
from app.schemas.schemas import (
    ThresholdsOut, UserOut, CreateUserRequest, AuditLogOut, TestConnectionResult,
)
from app.security.auth import hash_password
from app.security.dependencies import get_current_user, require_admin
from app.services.config_service import get_thresholds, save_thresholds
from app.services.audit_service import record_audit_event
from app.core.thresholds import Thresholds
from app.providers.celestrak import CelesTrakProvider
from app.providers.spacetrack import SpaceTrackProvider
from app.providers.n2yo import N2YOProvider

router = APIRouter(tags=["admin"])


# ---- Configuration (thresholds) ----

@router.get("/api/config", response_model=ThresholdsOut)
def get_config(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return ThresholdsOut(**asdict(get_thresholds(db)))


@router.put("/api/config", response_model=ThresholdsOut)
def put_config(body: ThresholdsOut, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    thresholds = Thresholds(**body.model_dump())
    errors = save_thresholds(db, thresholds)
    if errors:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, {"errors": errors})
    record_audit_event(db, user_id=user.id, action="config_change", resource="thresholds",
                        metadata={"risk_weights": thresholds.risk_weights})
    return ThresholdsOut(**asdict(thresholds))


# ---- User management (admin only) ----

@router.get("/api/admin/users", response_model=list[UserOut])
def list_users(db: Session = Depends(get_db), user: User = Depends(require_admin)):
    users = db.scalars(select(User)).all()
    return [UserOut(id=u.id, username=u.username, role=u.role.value, is_active=u.is_active, created_at=u.created_at) for u in users]


@router.post("/api/admin/users", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def create_user(body: CreateUserRequest, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    if db.query(User).filter(User.username == body.username).first():
        raise HTTPException(status.HTTP_409_CONFLICT, "Username already exists")
    if len(body.password) < 8:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Password must be at least 8 characters")

    role = UserRole.ADMIN
    new_user = User(username=body.username, password_hash=hash_password(body.password), role=role)
    db.add(new_user)
    db.commit()
    record_audit_event(db, user_id=admin.id, action="user_created", resource=f"user:{body.username}",
                        metadata={"role": role.value})
    return UserOut(id=new_user.id, username=new_user.username, role=new_user.role.value,
                    is_active=new_user.is_active, created_at=new_user.created_at)


# ---- Audit log ----

@router.get("/api/admin/audit-logs", response_model=list[AuditLogOut])
def list_audit_logs(db: Session = Depends(get_db), user: User = Depends(require_admin)):
    from app.models.models import AuditLog
    rows = db.scalars(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(200)).all()
    return [
        AuditLogOut(id=r.id, user_id=r.user_id, action=r.action, resource=r.resource,
                    metadata=r.metadata_json, created_at=r.created_at)
        for r in rows
    ]


# ---- Provider connection test ----

@router.post("/api/admin/providers/{provider_name}/test", response_model=TestConnectionResult)
def test_provider_connection(provider_name: str, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    providers = {
        "CelesTrak": CelesTrakProvider(),
        "SpaceTrack": SpaceTrackProvider(),
        "N2YO": N2YOProvider(),
    }
    provider = providers.get(provider_name)
    if provider is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Unknown provider '{provider_name}'")

    if not provider.is_configured():
        return TestConnectionResult(provider=provider_name, configured=False, reachable=None,
                                     detail="Provider is not configured (missing credentials).")

    # Use a well-known NORAD ID (ISS, 25544) as a lightweight connectivity probe.
    result = asyncio.run(provider.fetch_tles([25544]))
    record_audit_event(db, user_id=admin.id, action="provider_test", resource=provider_name,
                        metadata={"success": result.success})
    return TestConnectionResult(
        provider=provider_name, configured=True, reachable=result.success,
        detail="Connection succeeded." if result.success else f"Connection failed: {result.error}",
    )

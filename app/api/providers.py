from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.base import get_db
from app.models.models import User
from app.schemas.schemas import ProviderStatusOut
from app.security.dependencies import get_current_user
from app.services.query_service import provider_status
from app.providers.config import SpaceTrackConfig, N2YOConfig, CelesTrakConfig

router = APIRouter(prefix="/api/providers", tags=["providers"])


@router.get("", response_model=list[ProviderStatusOut])
def list_providers(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Merge observed health history with current configuration state, so a
    provider that has never run still shows NOT CONFIGURED / DISABLED
    correctly rather than being absent from the list (spec section 71)."""
    configured = {
        "CelesTrak": CelesTrakConfig().is_configured(),
        "SpaceTrack": SpaceTrackConfig.from_env().is_configured(),
        "N2YO": N2YOConfig.from_env().is_configured(),
    }
    rows_by_provider = {r.provider: r for r in provider_status(db)}

    out = []
    for name, is_configured in configured.items():
        row = rows_by_provider.get(name)
        out.append(ProviderStatusOut(
            provider=name,
            enabled=row.enabled if row else True,
            configured=is_configured,
            last_success_at=row.last_success_at if row else None,
            last_failure_at=row.last_failure_at if row else None,
            last_error=row.last_error if row else None,
            records_received=row.records_received if row else 0,
        ))
    return out

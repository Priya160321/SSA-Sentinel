"""
Audit logging (spec section 47). Never logs secrets -- callers must pass
only non-sensitive metadata (e.g. {"changed_fields": [...]}) never raw
credential values.
"""
from __future__ import annotations

from typing import Optional
from sqlalchemy.orm import Session

from app.models.models import AuditLog


def record_audit_event(
    db: Session,
    *,
    user_id: Optional[int],
    action: str,
    resource: Optional[str] = None,
    metadata: Optional[dict] = None,
) -> None:
    db.add(AuditLog(user_id=user_id, action=action, resource=resource, metadata_json=metadata))
    db.commit()

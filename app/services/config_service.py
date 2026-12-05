"""
Runtime threshold configuration service (spec sections 28, 61). Reads/writes
the system_config table's "thresholds" row. Falls back to DEFAULT_THRESHOLDS
if no override has been saved yet, so the app works before any admin has
touched configuration.
"""
from __future__ import annotations

from dataclasses import asdict
from sqlalchemy.orm import Session

from app.models.models import SystemConfig
from app.core.thresholds import Thresholds, DEFAULT_THRESHOLDS

CONFIG_KEY = "thresholds"


def get_thresholds(db: Session) -> Thresholds:
    row = db.query(SystemConfig).filter(SystemConfig.key == CONFIG_KEY).one_or_none()
    if row is None:
        return DEFAULT_THRESHOLDS
    try:
        return Thresholds(**row.value)
    except TypeError:
        # Stored config has stale/unknown fields (e.g. after an upgrade) --
        # fall back safely rather than crashing the whole app.
        return DEFAULT_THRESHOLDS


def save_thresholds(db: Session, thresholds: Thresholds) -> list[str]:
    """Validate and persist. Returns a list of validation errors; if
    non-empty, nothing is saved (spec 61: invalid values must be rejected,
    e.g. warning >= critical)."""
    errors = thresholds.validate()
    if errors:
        return errors

    row = db.query(SystemConfig).filter(SystemConfig.key == CONFIG_KEY).one_or_none()
    if row is None:
        row = SystemConfig(key=CONFIG_KEY, value=asdict(thresholds))
        db.add(row)
    else:
        row.value = asdict(thresholds)
    db.commit()
    return []

"""
TLE storage/versioning service (spec section 12). Ingestion is idempotent:
re-fetching the exact same TLE (same satellite+provider+fingerprint) never
creates a new logical version -- it bumps last_seen_at/retrieval_count on
the existing row. A genuinely new TLE (different fingerprint) becomes a
new version. Historical rows are never overwritten or deleted.
"""
from __future__ import annotations

import hashlib
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.models import Satellite, TLERecord
from app.orbital.tle_validation import validate_tle
from app.providers.base import RawTLERecord


def fingerprint_tle(line1: str, line2: str) -> str:
    return hashlib.sha256((line1.strip() + "|" + line2.strip()).encode("utf-8")).hexdigest()


def get_or_create_satellite(db: Session, norad_id: int, name: str) -> Satellite:
    sat = db.scalar(select(Satellite).where(Satellite.norad_id == norad_id))
    if sat is not None:
        return sat
    sat = Satellite(norad_id=norad_id, name=name)
    db.add(sat)
    db.flush()  # populate sat.id without committing the whole transaction
    return sat


def store_raw_tle(db: Session, raw: RawTLERecord, *, is_demo: bool = False) -> tuple[TLERecord, bool]:
    """
    Store a fetched TLE idempotently. Returns (record, created) where
    created=False means this was a duplicate re-fetch (last_seen_at /
    retrieval_count updated instead of inserting a new version).
    """
    satellite = get_or_create_satellite(db, raw.norad_id, raw.satellite_name)
    fp = fingerprint_tle(raw.line1, raw.line2)

    existing = db.scalar(
        select(TLERecord).where(
            TLERecord.satellite_id == satellite.id,
            TLERecord.provider == raw.source,
            TLERecord.fingerprint == fp,
        )
    )
    if existing is not None:
        existing.last_seen_at = datetime.now(timezone.utc)
        existing.retrieval_count += 1
        db.flush()
        return existing, False

    validation = validate_tle(raw.line1, raw.line2)

    # version = 1 + count of prior distinct versions for this satellite+provider
    existing_versions = db.query(TLERecord).filter(
        TLERecord.satellite_id == satellite.id,
        TLERecord.provider == raw.source,
    ).count()

    record = TLERecord(
        satellite_id=satellite.id,
        provider=raw.source,
        line1=raw.line1,
        line2=raw.line2,
        epoch=validation.epoch or raw.retrieved_at,
        fingerprint=fp,
        version=existing_versions + 1,
        valid=validation.valid,
        validation_errors=validation.errors or None,
        is_demo=is_demo,
        retrieved_at=raw.retrieved_at,
        last_seen_at=raw.retrieved_at,
        retrieval_count=1,
    )
    db.add(record)
    db.flush()
    return record, True

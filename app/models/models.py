"""
Core ORM models (spec section 11). Kept in one module deliberately -- this
is a B.Tech project (spec section 85: "prefer clear engineering over
unnecessary enterprise complexity"); splitting ~11 small tables into 11
files would add navigation overhead without adding clarity. Each table
still gets full PK/FK/unique/index/timestamp treatment.
"""
from __future__ import annotations

import enum
from datetime import datetime, timezone

from sqlalchemy import (
    Column, Integer, BigInteger, String, Float, Boolean, DateTime, ForeignKey,
    UniqueConstraint, Index, JSON, Enum as SAEnum, Text,
)
from sqlalchemy.orm import relationship

from app.db.base import Base


def utcnow():
    return datetime.now(timezone.utc)


class UserRole(str, enum.Enum):
    ADMIN = "ADMIN"


class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True)
    username = Column(String(64), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    role = Column(SAEnum(UserRole), nullable=False, default=UserRole.ADMIN)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)


class Satellite(Base):
    __tablename__ = "satellites"
    id = Column(Integer, primary_key=True)
    norad_id = Column(Integer, unique=True, nullable=False, index=True)
    name = Column(String(128), nullable=False)
    is_tracked = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    tle_records = relationship("TLERecord", back_populates="satellite", cascade="all, delete-orphan")


class TLERecord(Base):
    """Versioned TLE record. Never overwritten (spec section 12) -- a new
    row is created per distinct TLE fingerprint; an identical re-fetch
    only bumps last_seen_at/retrieval_count on the existing row."""
    __tablename__ = "tle_records"
    id = Column(Integer, primary_key=True)
    satellite_id = Column(Integer, ForeignKey("satellites.id"), nullable=False, index=True)
    provider = Column(String(32), nullable=False, index=True)
    line1 = Column(String(80), nullable=False)
    line2 = Column(String(80), nullable=False)
    epoch = Column(DateTime(timezone=True), nullable=False, index=True)
    fingerprint = Column(String(64), nullable=False, index=True)  # sha256 of line1+line2
    version = Column(Integer, nullable=False, default=1)
    valid = Column(Boolean, nullable=False)
    validation_errors = Column(JSON, nullable=True)
    is_demo = Column(Boolean, nullable=False, default=False)
    retrieved_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    last_seen_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    retrieval_count = Column(Integer, nullable=False, default=1)

    satellite = relationship("Satellite", back_populates="tle_records")

    __table_args__ = (
        UniqueConstraint("satellite_id", "provider", "fingerprint", name="uq_tle_identity"),
        Index("ix_tle_satellite_provider_epoch", "satellite_id", "provider", "epoch"),
    )


class OrbitalRecord(Base):
    """Format-neutral record archive. Raw payloads are the exact provider bytes when available."""
    __tablename__ = "orbital_records"
    id = Column(Integer, primary_key=True)
    object_id = Column(String(128), nullable=False, index=True)
    name = Column(String(128), nullable=True)
    provider = Column(String(32), nullable=False, index=True)
    format = Column(String(8), nullable=False)
    epoch = Column(DateTime(timezone=True), nullable=True, index=True)
    retrieved_at = Column(DateTime(timezone=True), nullable=False)
    fingerprint = Column(String(64), nullable=False)
    version = Column(Integer, nullable=False)
    normalized = Column(JSON, nullable=False)
    validation_errors = Column(JSON, nullable=False, default=list)
    raw_response = Column(Text, nullable=True)
    raw_sha256 = Column(String(64), nullable=True)
    legacy_tle_record_id = Column(Integer, ForeignKey("tle_records.id"), nullable=True, unique=True)
    __table_args__ = (UniqueConstraint("object_id", "provider", "fingerprint", name="uq_orbital_record_identity"),)


class RetrievalEvent(Base):
    __tablename__ = "retrieval_events"
    id = Column(Integer, primary_key=True)
    record_id = Column(Integer, ForeignKey("orbital_records.id"), nullable=False, index=True)
    retrieved_at = Column(DateTime(timezone=True), nullable=False)
    raw_response_available = Column(Boolean, nullable=False, default=True)
    raw_response = Column(Text, nullable=True)
    raw_sha256 = Column(String(64), nullable=True)


class ProviderRequestEvent(Base):
    __tablename__ = "provider_request_events"
    id = Column(Integer, primary_key=True)
    provider = Column(String(32), nullable=False, index=True)
    object_id = Column(String(128), nullable=False)
    requested_at = Column(DateTime(timezone=True), nullable=False)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    successful = Column(Boolean, nullable=True)
    detail = Column(Text, nullable=True)


class GroundStation(Base):
    __tablename__ = "ground_stations"
    id = Column(Integer, primary_key=True)
    name = Column(String(128), nullable=False, unique=True)
    latitude_deg = Column(Float, nullable=False)
    longitude_deg = Column(Float, nullable=False)
    altitude_m = Column(Float, nullable=False, default=0)


class PassPrediction(Base):
    __tablename__ = "pass_predictions"
    id = Column(Integer, primary_key=True)
    record_id = Column(Integer, ForeignKey("orbital_records.id"), nullable=False, index=True)
    station_id = Column(Integer, ForeignKey("ground_stations.id"), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False)
    inputs = Column(JSON, nullable=False)
    results = Column(JSON, nullable=False)


class LabProfile(Base):
    __tablename__ = "lab_profiles"
    id = Column(Integer, primary_key=True)
    prediction_id = Column(Integer, ForeignKey("pass_predictions.id"), nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), nullable=False)
    label = Column(String(32), nullable=False)
    scenario = Column(String(32), nullable=False)
    lab_base_hz = Column(Float, nullable=False)
    settings = Column(JSON, nullable=False)
    points = Column(JSON, nullable=False)


class LabJob(Base):
    __tablename__ = "lab_jobs"
    id = Column(Integer, primary_key=True)
    profile_id = Column(Integer, ForeignKey("lab_profiles.id"), nullable=False, index=True)
    mode = Column(String(32), nullable=False)
    status = Column(String(16), nullable=False, default="QUEUED", index=True)
    requested = Column(JSON, nullable=False)
    result = Column(JSON, nullable=True)
    error = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False)
    started_at = Column(DateTime(timezone=True), nullable=True)
    finished_at = Column(DateTime(timezone=True), nullable=True)


class PropagationResultRow(Base):
    __tablename__ = "propagation_results"
    id = Column(Integer, primary_key=True)
    tle_record_id = Column(Integer, ForeignKey("tle_records.id"), nullable=False, index=True)
    observation_time = Column(DateTime(timezone=True), nullable=False, index=True)
    success = Column(Boolean, nullable=False)
    position_x_km = Column(Float, nullable=True)
    position_y_km = Column(Float, nullable=True)
    position_z_km = Column(Float, nullable=True)
    velocity_x_km_s = Column(Float, nullable=True)
    velocity_y_km_s = Column(Float, nullable=True)
    velocity_z_km_s = Column(Float, nullable=True)
    latitude_deg = Column(Float, nullable=True)
    longitude_deg = Column(Float, nullable=True)
    altitude_km = Column(Float, nullable=True)
    error = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class SourceComparisonRow(Base):
    __tablename__ = "source_comparisons"
    id = Column(Integer, primary_key=True)
    satellite_id = Column(Integer, ForeignKey("satellites.id"), nullable=False, index=True)
    source_a = Column(String(32), nullable=False)
    source_b = Column(String(32), nullable=False)
    observation_time = Column(DateTime(timezone=True), nullable=False, index=True)
    position_difference_km = Column(Float, nullable=True)
    velocity_difference_km_s = Column(Float, nullable=True)
    comparable = Column(Boolean, nullable=False)
    reason = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class AnomalyEventRow(Base):
    __tablename__ = "anomaly_events"
    id = Column(Integer, primary_key=True)
    satellite_id = Column(Integer, ForeignKey("satellites.id"), nullable=False, index=True)
    type = Column(String(32), nullable=False, index=True)
    severity = Column(String(16), nullable=False, index=True)
    sources = Column(JSON, nullable=False)
    evidence = Column(JSON, nullable=False)
    message = Column(Text, nullable=False)
    detected_at = Column(DateTime(timezone=True), nullable=False, index=True)
    resolved = Column(Boolean, nullable=False, default=False)
    ingestion_run_id = Column(Integer, ForeignKey("ingestion_runs.id"), nullable=True, index=True)


class RiskAssessmentRow(Base):
    __tablename__ = "risk_assessments"
    id = Column(Integer, primary_key=True)
    satellite_id = Column(Integer, ForeignKey("satellites.id"), nullable=False, index=True)
    score = Column(Float, nullable=False)
    classification = Column(String(16), nullable=False, index=True)
    contributions = Column(JSON, nullable=False)
    assessed_at = Column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    ingestion_run_id = Column(Integer, ForeignKey("ingestion_runs.id"), nullable=True, index=True)


class SourceHealthRow(Base):
    __tablename__ = "source_health"
    id = Column(Integer, primary_key=True)
    provider = Column(String(32), nullable=False, unique=True, index=True)
    enabled = Column(Boolean, nullable=False, default=True)
    configured = Column(Boolean, nullable=False, default=False)
    last_success_at = Column(DateTime(timezone=True), nullable=True)
    last_failure_at = Column(DateTime(timezone=True), nullable=True)
    last_error = Column(Text, nullable=True)
    records_received = Column(Integer, nullable=False, default=0)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class IngestionRunStatus(str, enum.Enum):
    RUNNING = "RUNNING"
    SUCCESS = "SUCCESS"
    PARTIAL_SUCCESS = "PARTIAL_SUCCESS"
    FAILED = "FAILED"


class IngestionRun(Base):
    __tablename__ = "ingestion_runs"
    id = Column(Integer, primary_key=True)
    started_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    finished_at = Column(DateTime(timezone=True), nullable=True)
    mode = Column(String(16), nullable=False)  # "LIVE" or "DEMO"
    status = Column(SAEnum(IngestionRunStatus), nullable=False, default=IngestionRunStatus.RUNNING)
    providers_attempted = Column(JSON, nullable=False, default=list)
    providers_successful = Column(JSON, nullable=False, default=list)
    providers_failed = Column(JSON, nullable=False, default=list)
    records_received = Column(Integer, nullable=False, default=0)
    records_valid = Column(Integer, nullable=False, default=0)
    records_invalid = Column(Integer, nullable=False, default=0)
    anomalies_generated = Column(Integer, nullable=False, default=0)
    error_summary = Column(Text, nullable=True)


class SystemConfig(Base):
    """Single-row (or keyed) table holding the live Thresholds overrides
    (spec 28/61). Stored as JSON so the admin config API can PUT a partial
    or full Thresholds payload without a migration per new field."""
    __tablename__ = "system_config"
    id = Column(Integer, primary_key=True)
    key = Column(String(64), unique=True, nullable=False, index=True)
    value = Column(JSON, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    action = Column(String(64), nullable=False, index=True)
    resource = Column(String(128), nullable=True)
    metadata_json = Column("metadata", JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)

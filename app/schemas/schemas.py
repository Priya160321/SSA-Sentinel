from __future__ import annotations

from datetime import datetime
from typing import Optional, Any, Literal
from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    username: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class MeResponse(BaseModel):
    username: str
    role: str


class RiskContributionOut(BaseModel):
    category: str
    weight: float
    contribution: float
    triggering_events: list[str]


class RiskAssessmentOut(BaseModel):
    score: float
    classification: str
    assessed_at: datetime
    contributions: list[RiskContributionOut]


class AnomalyEventOut(BaseModel):
    id: int
    satellite_norad_id: int
    type: str
    severity: str
    sources: list[str]
    evidence: dict[str, Any]
    message: str
    detected_at: datetime
    resolved: bool


class SatelliteSummaryOut(BaseModel):
    norad_id: int
    name: str
    latest_risk_score: Optional[float] = None
    latest_classification: Optional[str] = None
    active_anomaly_count: int = 0
    sources_available: list[str] = Field(default_factory=list)


class SatelliteDetailOut(BaseModel):
    norad_id: int
    name: str
    is_tracked: bool
    latest_risk: Optional[RiskAssessmentOut] = None
    active_anomalies: list[AnomalyEventOut] = Field(default_factory=list)


class IngestionRunOut(BaseModel):
    id: int
    started_at: datetime
    finished_at: Optional[datetime]
    mode: str
    status: str
    providers_attempted: list[str]
    providers_successful: list[str]
    providers_failed: list[str]
    records_received: int
    records_valid: int
    records_invalid: int
    anomalies_generated: int
    error_summary: Optional[str] = None


class RunDemoIngestionRequest(BaseModel):
    scenario: str


class RunLiveIngestionRequest(BaseModel):
    norad_ids: list[int]


class ProviderStatusOut(BaseModel):
    provider: str
    enabled: bool
    configured: bool
    last_success_at: Optional[datetime] = None
    last_failure_at: Optional[datetime] = None
    last_error: Optional[str] = None
    records_received: int = 0


class DashboardSummaryOut(BaseModel):
    mode_available: dict[str, bool]  # {"live": bool, "demo": True}
    total_tracked_satellites: int
    classification_counts: dict[str, int]
    active_anomaly_count: int
    provider_status: list[ProviderStatusOut]
    latest_ingestion_run: Optional[IngestionRunOut] = None


class ThresholdsOut(BaseModel):
    stale_warning_hours: float
    stale_critical_hours: float
    position_warning_km: float
    position_critical_km: float
    velocity_warning_km_s: float
    velocity_critical_km_s: float
    drift_warning_inclination_deg: float
    drift_critical_inclination_deg: float
    drift_warning_eccentricity: float
    drift_critical_eccentricity: float
    drift_warning_mean_motion: float
    drift_critical_mean_motion: float
    expected_update_interval_hours: float
    missing_update_grace_hours: float
    risk_safe_max: int
    risk_caution_max: int
    risk_warning_max: int
    risk_weights: dict[str, float]


class UserOut(BaseModel):
    id: int
    username: str
    role: str
    is_active: bool
    created_at: datetime


class CreateUserRequest(BaseModel):
    username: str
    password: str
    role: Literal["ADMIN"] = "ADMIN"


class AuditLogOut(BaseModel):
    id: int
    user_id: Optional[int]
    action: str
    resource: Optional[str]
    metadata: Optional[dict[str, Any]] = None
    created_at: datetime


class TestConnectionResult(BaseModel):
    provider: str
    configured: bool
    reachable: Optional[bool] = None
    detail: str

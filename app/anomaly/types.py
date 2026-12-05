"""
Anomaly type catalog and the evidenced AnomalyEvent structure (spec 24).
Every anomaly carries structured evidence (observed value, threshold,
unit, involved sources) -- never a bare label.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum


class AnomalyType(str, Enum):
    INVALID_TLE = "INVALID_TLE"
    CHECKSUM_FAILURE = "CHECKSUM_FAILURE"
    STALE_EPOCH = "STALE_EPOCH"
    FUTURE_EPOCH = "FUTURE_EPOCH"
    MISSING_UPDATE = "MISSING_UPDATE"
    POSITION_VARIANCE = "POSITION_VARIANCE"
    VELOCITY_SHIFT = "VELOCITY_SHIFT"
    ORBITAL_DRIFT = "ORBITAL_DRIFT"
    SOURCE_FAILURE = "SOURCE_FAILURE"
    SOURCE_INCOMPLETE = "SOURCE_INCOMPLETE"


class AnomalySeverity(str, Enum):
    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"


@dataclass
class AnomalyEvent:
    type: AnomalyType
    severity: AnomalySeverity
    satellite_norad_id: int
    detected_at: datetime
    sources: list[str]
    evidence: dict  # e.g. {"observed": 18.4, "threshold": 10, "unit": "km"}
    message: str

    def to_dict(self) -> dict:
        return {
            "type": self.type.value,
            "severity": self.severity.value,
            "satellite_norad_id": self.satellite_norad_id,
            "detected_at": self.detected_at.isoformat(),
            "sources": self.sources,
            "evidence": self.evidence,
            "message": self.message,
        }

"""
Orbital drift detection (spec section 22).

Compares a satellite's current accepted orbital elements against a
historical baseline (e.g. the moving average of the last N accepted TLEs
for that satellite). This is intentionally a transparent statistical
comparison, not a physics-based orbit-determination claim -- see spec
section 22 ("do not claim scientific/operational accuracy beyond the
project's actual validation").
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum

from app.core.thresholds import Thresholds, DEFAULT_THRESHOLDS


class DriftSeverity(str, Enum):
    NONE = "none"
    WARNING = "warning"
    CRITICAL = "critical"


@dataclass
class OrbitalElements:
    inclination_deg: float
    eccentricity: float
    raan_deg: float
    arg_perigee_deg: float
    mean_anomaly_deg: float
    mean_motion_rev_day: float

    @classmethod
    def from_tle_line2(cls, line2: str) -> "OrbitalElements":
        return cls(
            inclination_deg=float(line2[8:16]),
            raan_deg=float(line2[17:25]),
            eccentricity=float("0." + line2[26:33].strip()),
            arg_perigee_deg=float(line2[34:42]),
            mean_anomaly_deg=float(line2[43:51]),
            mean_motion_rev_day=float(line2[52:63]),
        )


@dataclass
class DriftResult:
    severity: DriftSeverity
    inclination_delta_deg: float
    eccentricity_delta: float
    mean_motion_delta: float
    details: dict

    def to_dict(self) -> dict:
        return {
            "severity": self.severity.value,
            "inclination_delta_deg": self.inclination_delta_deg,
            "eccentricity_delta": self.eccentricity_delta,
            "mean_motion_delta": self.mean_motion_delta,
            "details": self.details,
        }


def detect_drift(
    current: OrbitalElements,
    baseline: OrbitalElements,
    thresholds: Thresholds = DEFAULT_THRESHOLDS,
) -> DriftResult:
    """
    Compare current elements against a historical baseline (e.g. average
    of prior accepted records). Reports the worst-case severity across the
    tracked parameters, with each parameter's individual delta as evidence.
    """
    incl_delta = abs(current.inclination_deg - baseline.inclination_deg)
    ecc_delta = abs(current.eccentricity - baseline.eccentricity)
    mm_delta = abs(current.mean_motion_rev_day - baseline.mean_motion_rev_day)

    severities = []

    def classify(delta, warn, crit):
        if delta >= crit:
            return DriftSeverity.CRITICAL
        if delta >= warn:
            return DriftSeverity.WARNING
        return DriftSeverity.NONE

    severities.append(classify(incl_delta, thresholds.drift_warning_inclination_deg, thresholds.drift_critical_inclination_deg))
    severities.append(classify(ecc_delta, thresholds.drift_warning_eccentricity, thresholds.drift_critical_eccentricity))
    severities.append(classify(mm_delta, thresholds.drift_warning_mean_motion, thresholds.drift_critical_mean_motion))

    order = [DriftSeverity.NONE, DriftSeverity.WARNING, DriftSeverity.CRITICAL]
    worst = max(severities, key=order.index)

    return DriftResult(
        severity=worst,
        inclination_delta_deg=incl_delta,
        eccentricity_delta=ecc_delta,
        mean_motion_delta=mm_delta,
        details={
            "current": current.__dict__,
            "baseline": baseline.__dict__,
        },
    )

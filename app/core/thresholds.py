"""
Centralized configurable thresholds (spec section 28).

Every downstream module (freshness, comparison anomaly detection, drift,
risk weights) reads from here rather than hardcoding numbers. This object
is what the admin configuration API (section 61) reads and writes; in the
DB-backed version (system_config table) a row overrides these defaults at
runtime. Kept as a plain dataclass with validation so it's usable
standalone in tests without a database.
"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict


@dataclass
class Thresholds:
    # --- Freshness (hours since TLE epoch) ---
    stale_warning_hours: float = 24.0
    stale_critical_hours: float = 72.0

    # --- Cross-source position difference (km) ---
    position_warning_km: float = 5.0
    position_critical_km: float = 25.0

    # --- Cross-source velocity difference (km/s) ---
    velocity_warning_km_s: float = 0.05
    velocity_critical_km_s: float = 0.25

    # --- Orbital parameter drift (fractional / degree changes) ---
    drift_warning_inclination_deg: float = 0.05
    drift_critical_inclination_deg: float = 0.5
    drift_warning_eccentricity: float = 0.0005
    drift_critical_eccentricity: float = 0.005
    drift_warning_mean_motion: float = 0.0005
    drift_critical_mean_motion: float = 0.005

    # --- Missing update detection ---
    expected_update_interval_hours: float = 24.0
    missing_update_grace_hours: float = 6.0

    # --- Risk classification bands (0-100) ---
    risk_safe_max: int = 25
    risk_caution_max: int = 50
    risk_warning_max: int = 75
    # anything above risk_warning_max -> CRITICAL

    # --- Risk contribution weights (must be documented; see risk/engine.py) ---
    risk_weights: dict = field(default_factory=lambda: {
        "validation": 25,
        "freshness": 20,
        "position_variance": 20,
        "velocity_shift": 15,
        "orbital_drift": 10,
        "missing_update": 10,
        "source_health": 10,
    })

    def validate(self) -> list[str]:
        """Return a list of configuration errors; empty list means valid.
        Enforces warning < critical everywhere, per spec section 61."""
        errors: list[str] = []

        def check_ordering(name: str, warn: float, crit: float):
            if warn >= crit:
                errors.append(f"{name}: warning threshold ({warn}) must be < critical threshold ({crit})")

        check_ordering("stale hours", self.stale_warning_hours, self.stale_critical_hours)
        check_ordering("position km", self.position_warning_km, self.position_critical_km)
        check_ordering("velocity km/s", self.velocity_warning_km_s, self.velocity_critical_km_s)
        check_ordering("drift inclination", self.drift_warning_inclination_deg, self.drift_critical_inclination_deg)
        check_ordering("drift eccentricity", self.drift_warning_eccentricity, self.drift_critical_eccentricity)
        check_ordering("drift mean motion", self.drift_warning_mean_motion, self.drift_critical_mean_motion)

        if not (0 < self.risk_safe_max < self.risk_caution_max < self.risk_warning_max < 100):
            errors.append("risk classification bands must satisfy 0 < safe < caution < warning < 100")

        if any(w < 0 for w in self.risk_weights.values()):
            errors.append("risk weights must be non-negative")

        return errors

    def to_dict(self) -> dict:
        return asdict(self)


DEFAULT_THRESHOLDS = Thresholds()

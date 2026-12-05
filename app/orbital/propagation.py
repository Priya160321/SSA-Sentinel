"""
SGP4 propagation engine.

Coordinate frame contract (documented per spec section 16 — never silently
mixed):
  - sgp4's `Satrec.sgp4()` returns position/velocity in the **TEME**
    (True Equator, Mean Equinox) inertial frame, in kilometers and km/s.
  - We keep TEME as the canonical internal frame for cross-source
    comparison (position_difference / velocity_difference), because both
    sides of any comparison are propagated the same way, so frame choice
    cancels out for *difference* calculations as long as it's consistent.
  - For anything presented as a *geographic* location (sub-satellite
    lat/lon/alt, used by the 2D map / 3D globe), we convert TEME -> ECEF
    -> geodetic using Skyfield, which correctly accounts for Earth
    rotation (GMST) and ellipsoid shape (WGS84). We do NOT do a naive
    TEME=ECEF substitution, which would be wrong by up to Earth's full
    rotational offset.

Units used throughout this module and everything downstream of it:
  position -> km
  velocity -> km/s
  time     -> UTC (Python datetime, tz-aware)
  angles   -> degrees for public-facing geodetic lat/lon
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

from sgp4.api import Satrec, jday, WGS84 as SGP4_WGS84
from skyfield.api import load, wgs84
from skyfield.sgp4lib import EarthSatellite


@dataclass
class PropagationResult:
    success: bool
    position_km: Optional[tuple[float, float, float]] = None   # TEME x,y,z
    velocity_km_s: Optional[tuple[float, float, float]] = None  # TEME vx,vy,vz
    latitude_deg: Optional[float] = None
    longitude_deg: Optional[float] = None
    altitude_km: Optional[float] = None
    error: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "success": self.success,
            "position_km": self.position_km,
            "velocity_km_s": self.velocity_km_s,
            "latitude_deg": self.latitude_deg,
            "longitude_deg": self.longitude_deg,
            "altitude_km": self.altitude_km,
            "error": self.error,
        }


# SGP4 error codes -> human-readable messages (from the sgp4 library spec)
_SGP4_ERROR_MESSAGES = {
    0: "no error",
    1: "mean eccentricity out of range (<0 or >=1)",
    2: "mean motion less than 0.0",
    3: "perturbed eccentricity out of range",
    4: "semi-latus rectum < 0",
    5: "epoch elements are sub-orbital",
    6: "satellite has decayed",
}


def propagate(line1: str, line2: str, when: datetime) -> PropagationResult:
    """
    Propagate a TLE to the given UTC timestamp. Never raises: SGP4 and
    numeric errors are caught and returned as a structured failure so the
    comparison/anomaly pipeline can handle "propagation unavailable" as a
    first-class, non-fatal condition (see spec section 15).
    """
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    when_utc = when.astimezone(timezone.utc)

    try:
        sat = Satrec.twoline2rv(line1, line2, SGP4_WGS84)
    except Exception as exc:  # malformed TLE that slipped past validation
        return PropagationResult(success=False, error=f"Failed to parse TLE: {exc}")

    jd, fr = jday(
        when_utc.year, when_utc.month, when_utc.day,
        when_utc.hour, when_utc.minute,
        when_utc.second + when_utc.microsecond / 1e6,
    )

    try:
        error_code, position, velocity = sat.sgp4(jd, fr)
    except Exception as exc:
        return PropagationResult(success=False, error=f"SGP4 runtime error: {exc}")

    if error_code != 0:
        msg = _SGP4_ERROR_MESSAGES.get(error_code, f"unknown SGP4 error code {error_code}")
        return PropagationResult(success=False, error=f"SGP4 error {error_code}: {msg}")

    # Geodetic conversion via Skyfield (TEME -> ECEF -> WGS84 lat/lon/alt),
    # done with the *same* underlying TLE and timestamp for consistency.
    lat_deg = lon_deg = alt_km = None
    try:
        ts = load.timescale()
        t = ts.utc(when_utc.year, when_utc.month, when_utc.day,
                   when_utc.hour, when_utc.minute,
                   when_utc.second + when_utc.microsecond / 1e6)
        earth_sat = EarthSatellite(line1, line2, "sat", ts)
        geocentric = earth_sat.at(t)
        subpoint = wgs84.subpoint(geocentric)
        lat_deg = subpoint.latitude.degrees
        lon_deg = subpoint.longitude.degrees
        alt_km = subpoint.elevation.km
    except Exception as exc:
        # Geodetic conversion is supplementary (used for map/globe display);
        # its failure should not fail the core TEME propagation result.
        pass

    return PropagationResult(
        success=True,
        position_km=tuple(position),
        velocity_km_s=tuple(velocity),
        latitude_deg=lat_deg,
        longitude_deg=lon_deg,
        altitude_km=alt_km,
    )

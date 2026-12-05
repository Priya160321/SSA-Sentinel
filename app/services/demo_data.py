"""
Demo Mode deterministic scenario generator (spec sections 9, 10, 60).

Builds real, structurally-valid (or deliberately invalid, for the
INVALID_TLE scenario) TLEs by taking a real orbital-elements baseline and
perturbing specific fields, then recomputing the checksum with the same
algorithm the validator uses -- so "valid" demo TLEs are actually valid,
not just plausible-looking strings. All records are clearly marked
is_demo=True at storage time (see tle_storage_service) and the API layer
must label every response built from them SIMULATED (spec section 9).

Every scenario is deterministic: same scenario name -> same output every
time, so it is reproducible for a viva demonstration.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from enum import Enum

from app.orbital.tle_validation import _tle_checksum
from app.providers.base import RawTLERecord

# A real, checksum-correct ISS-shaped baseline (body strings only; the
# checksum digit is always computed, never hand-typed -- see
# tests/test_tle_validation.py for why that matters).
_BASE_L1_BODY = "1 25544U 98067A   {epoch:14s}  .00016717  00000+0  30260-3 0  999"
_BASE_L2_BODY = "2 25544 {incl:8.4f} {raan:8.4f} {ecc:07d} {argp:8.4f} {ma:8.4f} {mm:11.8f}{rev:5d}"

NORAD_ID = 25544
SATELLITE_NAME = "ISS (ZARYA) [DEMO]"


def _epoch_field(dt: datetime) -> str:
    """YYDDD.DDDDDDDD epoch field for a given UTC datetime."""
    yy = dt.year % 100
    day_of_year = dt.timetuple().tm_yday
    frac_of_day = (dt.hour * 3600 + dt.minute * 60 + dt.second) / 86400.0
    return f"{yy:02d}{day_of_year + frac_of_day:012.8f}"


def _build_tle(
    epoch: datetime,
    *,
    inclination: float = 51.6416,
    raan: float = 128.7654,
    eccentricity: float = 0.0006317,
    arg_perigee: float = 47.9159,
    mean_anomaly: float = 105.6478,
    mean_motion: float = 15.49560343,
    rev_number: int = 43623,
    corrupt_checksum: bool = False,
) -> tuple[str, str]:
    l1_body = _BASE_L1_BODY.format(epoch=_epoch_field(epoch))
    ecc_field = int(round(eccentricity * 1e7))
    l2_body = _BASE_L2_BODY.format(
        incl=inclination, raan=raan, ecc=ecc_field, argp=arg_perigee,
        ma=mean_anomaly, mm=mean_motion, rev=rev_number,
    )
    l1 = l1_body + str(_tle_checksum(l1_body + "0"))
    l2 = l2_body + str(_tle_checksum(l2_body + "0"))
    if corrupt_checksum:
        last = l2[-1]
        l2 = l2[:-1] + ("1" if last != "1" else "2")
    return l1, l2


class DemoScenario(str, Enum):
    HEALTHY = "healthy"
    STALE_DATA = "stale_data"
    MISSING_UPDATE = "missing_update"
    INVALID_TLE = "invalid_tle"
    POSITION_VARIANCE = "position_variance"
    VELOCITY_DIFFERENCE = "velocity_difference"
    ORBITAL_DRIFT = "orbital_drift"
    MULTIPLE_INDICATORS = "multiple_indicators"


@dataclass
class DemoScenarioResult:
    scenario: DemoScenario
    description: str
    records: dict[str, RawTLERecord]  # provider name -> record
    unavailable_sources: dict[str, str]  # provider name -> reason


def generate_scenario(scenario: DemoScenario, now: datetime | None = None) -> DemoScenarioResult:
    now = now or datetime.now(timezone.utc)
    fresh_epoch = now - timedelta(hours=1)

    def rec(l1, l2, source):
        return RawTLERecord(
            satellite_name=SATELLITE_NAME, norad_id=NORAD_ID, line1=l1, line2=l2,
            source=source, source_record_id=str(NORAD_ID), retrieved_at=now,
        )

    if scenario == DemoScenario.HEALTHY:
        l1, l2 = _build_tle(fresh_epoch)
        records = {p: rec(l1, l2, p) for p in ("CelesTrak", "SpaceTrack", "N2YO")}
        return DemoScenarioResult(scenario, "All sources agree on a fresh, valid TLE.", records, {})

    if scenario == DemoScenario.STALE_DATA:
        l1_fresh, l2_fresh = _build_tle(fresh_epoch)
        l1_stale, l2_stale = _build_tle(now - timedelta(hours=100))
        records = {
            "CelesTrak": rec(l1_fresh, l2_fresh, "CelesTrak"),
            "SpaceTrack": rec(l1_fresh, l2_fresh, "SpaceTrack"),
            "N2YO": rec(l1_stale, l2_stale, "N2YO"),
        }
        return DemoScenarioResult(scenario, "N2YO's TLE epoch is critically stale (100h old).", records, {})

    if scenario == DemoScenario.MISSING_UPDATE:
        l1, l2 = _build_tle(fresh_epoch)
        records = {
            "CelesTrak": rec(l1, l2, "CelesTrak"),
            "SpaceTrack": rec(l1, l2, "SpaceTrack"),
        }
        return DemoScenarioResult(
            scenario, "N2YO has stopped returning updates for this satellite.",
            records, {"N2YO": "no response for the last 3 scheduled ingestion runs"},
        )

    if scenario == DemoScenario.INVALID_TLE:
        l1, l2 = _build_tle(fresh_epoch)
        l1_bad, l2_bad = _build_tle(fresh_epoch, corrupt_checksum=True)
        records = {
            "CelesTrak": rec(l1, l2, "CelesTrak"),
            "SpaceTrack": rec(l1_bad, l2_bad, "SpaceTrack"),
        }
        return DemoScenarioResult(scenario, "Space-Track's TLE has a corrupted checksum.", records, {})

    if scenario == DemoScenario.POSITION_VARIANCE:
        l1_a, l2_a = _build_tle(fresh_epoch)
        # Shift mean anomaly enough to produce a large along-track position
        # difference at the same epoch/observation time.
        l1_b, l2_b = _build_tle(fresh_epoch, mean_anomaly=105.6478 + 2.0)
        records = {
            "CelesTrak": rec(l1_a, l2_a, "CelesTrak"),
            "N2YO": rec(l1_b, l2_b, "N2YO"),
        }
        return DemoScenarioResult(scenario, "N2YO's propagated position differs significantly from CelesTrak's.", records, {})

    if scenario == DemoScenario.VELOCITY_DIFFERENCE:
        l1_a, l2_a = _build_tle(fresh_epoch)
        l1_b, l2_b = _build_tle(fresh_epoch, mean_motion=15.49560343 + 0.05)
        records = {
            "CelesTrak": rec(l1_a, l2_a, "CelesTrak"),
            "N2YO": rec(l1_b, l2_b, "N2YO"),
        }
        return DemoScenarioResult(scenario, "N2YO's mean motion implies a materially different orbital velocity.", records, {})

    if scenario == DemoScenario.ORBITAL_DRIFT:
        l1, l2 = _build_tle(fresh_epoch, inclination=51.6416 + 1.0)
        records = {"CelesTrak": rec(l1, l2, "CelesTrak")}
        return DemoScenarioResult(scenario, "Current inclination has drifted from the historical baseline.", records, {})

    if scenario == DemoScenario.MULTIPLE_INDICATORS:
        l1_a, l2_a = _build_tle(fresh_epoch)
        l1_b, l2_b = _build_tle(
            now - timedelta(hours=100),  # stale
            mean_anomaly=105.6478 + 2.0,  # position variance
            mean_motion=15.49560343 + 0.05,  # velocity shift
        )
        records = {
            "CelesTrak": rec(l1_a, l2_a, "CelesTrak"),
            "N2YO": rec(l1_b, l2_b, "N2YO"),
        }
        return DemoScenarioResult(
            scenario, "Multiple simultaneous anomalies: stale epoch, position variance, velocity shift, and a missing third source.",
            records, {"SpaceTrack": "HTTP 503 from provider"},
        )

    raise ValueError(f"Unknown demo scenario: {scenario}")

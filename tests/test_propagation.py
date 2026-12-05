import math
from datetime import datetime, timezone

from app.orbital.propagation import propagate
from tests.test_tle_validation import ISS_L1, ISS_L2


def _vec_mag(v):
    return math.sqrt(sum(c * c for c in v))


def test_propagation_succeeds_at_epoch():
    when = datetime(2024, 2, 14, 12, 30, tzinfo=timezone.utc)
    result = propagate(ISS_L1, ISS_L2, when)
    assert result.success, result.error
    assert result.position_km is not None
    assert result.velocity_km_s is not None


def test_propagated_position_is_leo_altitude():
    when = datetime(2024, 2, 14, 12, 30, tzinfo=timezone.utc)
    result = propagate(ISS_L1, ISS_L2, when)
    r = _vec_mag(result.position_km)
    # Earth radius ~6378 km; ISS orbits at ~400-420km altitude -> total
    # radius should sit roughly in [6700, 6900] km. This is a physical
    # sanity bound, not a hardcoded fake answer.
    assert 6600 < r < 7200, f"radius {r} km is not plausible LEO altitude"


def test_propagated_velocity_is_leo_orbital_speed():
    when = datetime(2024, 2, 14, 12, 30, tzinfo=timezone.utc)
    result = propagate(ISS_L1, ISS_L2, when)
    v = _vec_mag(result.velocity_km_s)
    # LEO circular orbital speed is ~7.5-7.8 km/s
    assert 7.0 < v < 8.2, f"speed {v} km/s is not plausible LEO orbital speed"


def test_geodetic_conversion_is_within_valid_ranges():
    when = datetime(2024, 2, 14, 12, 30, tzinfo=timezone.utc)
    result = propagate(ISS_L1, ISS_L2, when)
    assert -90.0 <= result.latitude_deg <= 90.0
    assert -180.0 <= result.longitude_deg <= 180.0
    assert 300 < result.altitude_km < 500  # ISS nominal altitude band


def test_propagation_is_deterministic():
    when = datetime(2024, 2, 15, 3, 0, tzinfo=timezone.utc)
    r1 = propagate(ISS_L1, ISS_L2, when)
    r2 = propagate(ISS_L1, ISS_L2, when)
    assert r1.position_km == r2.position_km
    assert r1.velocity_km_s == r2.velocity_km_s


def test_malformed_tle_fails_gracefully_not_exception():
    result = propagate("garbage", "garbage", datetime.now(timezone.utc))
    assert result.success is False
    assert result.error is not None


def test_different_timestamps_give_different_positions():
    t1 = datetime(2024, 2, 14, 12, 30, tzinfo=timezone.utc)
    t2 = datetime(2024, 2, 14, 13, 30, tzinfo=timezone.utc)  # +1hr, ISS orbital period ~93min
    r1 = propagate(ISS_L1, ISS_L2, t1)
    r2 = propagate(ISS_L1, ISS_L2, t2)
    assert r1.position_km != r2.position_km

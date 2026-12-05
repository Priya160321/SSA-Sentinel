from datetime import datetime, timedelta, timezone

from app.anomaly.engine import detect_anomalies
from app.anomaly.types import AnomalyType
from app.anomaly.freshness import classify_freshness
from app.anomaly.drift import OrbitalElements, detect_drift
from app.orbital.tle_validation import validate_tle
from app.orbital.comparison import compare_sources, SourceComparison
from app.orbital.propagation import PropagationResult
from tests.test_tle_validation import ISS_L1, ISS_L2

NOW = datetime(2024, 3, 1, tzinfo=timezone.utc)


def _healthy_setup():
    # "now" for the healthy scenario must be evaluated shortly after the
    # fixture's real epoch (2024-02-14), not the module-level NOW used by
    # other scenario tests -- otherwise the TLE is genuinely stale and the
    # engine is correct to flag it.
    v = validate_tle(ISS_L1, ISS_L2, now=NOW)
    healthy_now = v.epoch + timedelta(hours=1)
    f = classify_freshness(v.epoch, healthy_now)
    return v, f, healthy_now


def test_scenario_healthy_produces_no_anomalies():
    v, f, healthy_now = _healthy_setup()
    events = detect_anomalies(
        norad_id=25544, now=healthy_now,
        validations={"CelesTrak": v}, freshness={"CelesTrak": f},
        comparisons=[],
    )
    assert events == []


def test_scenario_stale_produces_stale_anomaly():
    v, _, _ = _healthy_setup()
    old_epoch = NOW - timedelta(hours=100)
    f_stale = classify_freshness(old_epoch, NOW)
    events = detect_anomalies(
        norad_id=25544, now=NOW,
        validations={"N2YO": v}, freshness={"N2YO": f_stale},
        comparisons=[],
    )
    assert any(e.type == AnomalyType.STALE_EPOCH for e in events)


def test_scenario_invalid_checksum_produces_checksum_anomaly():
    bad_l2 = ISS_L2[:-1] + ("1" if ISS_L2[-1] != "1" else "2")
    v_bad = validate_tle(ISS_L1, bad_l2, now=NOW)
    f = classify_freshness(NOW - timedelta(hours=1), NOW)
    events = detect_anomalies(
        norad_id=25544, now=NOW,
        validations={"SpaceTrack": v_bad}, freshness={"SpaceTrack": f},
        comparisons=[],
    )
    assert any(e.type == AnomalyType.CHECKSUM_FAILURE for e in events)


def test_scenario_missing_source_produces_source_failure_anomaly():
    v, f, _ = _healthy_setup()
    events = detect_anomalies(
        norad_id=25544, now=NOW,
        validations={"CelesTrak": v}, freshness={"CelesTrak": f},
        comparisons=[],
        unavailable_sources={"N2YO": "request timed out"},
    )
    assert any(e.type == AnomalyType.SOURCE_FAILURE for e in events)


def test_scenario_position_difference_produces_position_variance_anomaly():
    a = PropagationResult(success=True, position_km=(7000, 0, 0), velocity_km_s=(0, 7.5, 0))
    b = PropagationResult(success=True, position_km=(7000, 50, 0), velocity_km_s=(0, 7.5, 0))
    cmp = compare_sources("CelesTrak", a, "N2YO", b, NOW)
    v, f, _ = _healthy_setup()
    events = detect_anomalies(
        norad_id=25544, now=NOW,
        validations={"CelesTrak": v}, freshness={"CelesTrak": f},
        comparisons=[cmp],
    )
    assert any(e.type == AnomalyType.POSITION_VARIANCE for e in events)


def test_scenario_velocity_difference_produces_velocity_shift_anomaly():
    a = PropagationResult(success=True, position_km=(7000, 0, 0), velocity_km_s=(0, 7.5, 0))
    b = PropagationResult(success=True, position_km=(7000, 0, 0), velocity_km_s=(0, 8.0, 0))
    cmp = compare_sources("CelesTrak", a, "N2YO", b, NOW)
    v, f, _ = _healthy_setup()
    events = detect_anomalies(
        norad_id=25544, now=NOW,
        validations={"CelesTrak": v}, freshness={"CelesTrak": f},
        comparisons=[cmp],
    )
    assert any(e.type == AnomalyType.VELOCITY_SHIFT for e in events)


def test_scenario_orbital_drift_produces_drift_anomaly():
    baseline = OrbitalElements.from_tle_line2(ISS_L2)
    current = OrbitalElements(**{**baseline.__dict__, "inclination_deg": baseline.inclination_deg + 1.0})
    drift_result = detect_drift(current, baseline)
    v, f, _ = _healthy_setup()
    events = detect_anomalies(
        norad_id=25544, now=NOW,
        validations={"CelesTrak": v}, freshness={"CelesTrak": f},
        comparisons=[], drift=drift_result,
    )
    assert any(e.type == AnomalyType.ORBITAL_DRIFT for e in events)


def test_scenario_multiple_indicators_produces_multiple_anomalies():
    """Spec 54: multiple simultaneous anomalies -> multiple events (feeds into
    higher risk score in the risk engine)."""
    old_epoch = NOW - timedelta(hours=100)
    f_stale = classify_freshness(old_epoch, NOW)
    a = PropagationResult(success=True, position_km=(7000, 0, 0), velocity_km_s=(0, 7.5, 0))
    b = PropagationResult(success=True, position_km=(7000, 50, 0), velocity_km_s=(0, 8.0, 0))
    cmp = compare_sources("CelesTrak", a, "N2YO", b, NOW)
    v, _, _ = _healthy_setup()
    events = detect_anomalies(
        norad_id=25544, now=NOW,
        validations={"CelesTrak": v}, freshness={"CelesTrak": f_stale},
        comparisons=[cmp],
        unavailable_sources={"SpaceTrack": "HTTP 503"},
    )
    types_found = {e.type for e in events}
    assert AnomalyType.STALE_EPOCH in types_found
    assert AnomalyType.POSITION_VARIANCE in types_found
    assert AnomalyType.VELOCITY_SHIFT in types_found
    assert AnomalyType.SOURCE_FAILURE in types_found
    assert len(events) >= 4

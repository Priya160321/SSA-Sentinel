from app.anomaly.drift import OrbitalElements, detect_drift, DriftSeverity
from app.core.thresholds import Thresholds
from tests.test_tle_validation import ISS_L2


def test_no_drift_when_identical():
    e = OrbitalElements.from_tle_line2(ISS_L2)
    result = detect_drift(e, e)
    assert result.severity == DriftSeverity.NONE
    assert result.inclination_delta_deg == 0.0


def test_warning_level_inclination_drift():
    baseline = OrbitalElements.from_tle_line2(ISS_L2)
    current = OrbitalElements(**{**baseline.__dict__, "inclination_deg": baseline.inclination_deg + 0.1})
    t = Thresholds(drift_warning_inclination_deg=0.05, drift_critical_inclination_deg=0.5)
    result = detect_drift(current, baseline, thresholds=t)
    assert result.severity == DriftSeverity.WARNING


def test_critical_level_inclination_drift():
    baseline = OrbitalElements.from_tle_line2(ISS_L2)
    current = OrbitalElements(**{**baseline.__dict__, "inclination_deg": baseline.inclination_deg + 1.0})
    t = Thresholds(drift_warning_inclination_deg=0.05, drift_critical_inclination_deg=0.5)
    result = detect_drift(current, baseline, thresholds=t)
    assert result.severity == DriftSeverity.CRITICAL


def test_worst_case_across_parameters_wins():
    baseline = OrbitalElements.from_tle_line2(ISS_L2)
    # small inclination change (none), large mean motion change (critical)
    current = OrbitalElements(**{**baseline.__dict__, "mean_motion_rev_day": baseline.mean_motion_rev_day + 1.0})
    result = detect_drift(current, baseline)
    assert result.severity == DriftSeverity.CRITICAL


def test_parse_orbital_elements_from_real_tle_line():
    e = OrbitalElements.from_tle_line2(ISS_L2)
    assert 0 <= e.inclination_deg <= 180
    assert 0 <= e.eccentricity < 1
    assert e.mean_motion_rev_day > 0

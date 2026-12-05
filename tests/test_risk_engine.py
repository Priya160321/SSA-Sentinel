from datetime import datetime, timezone
from app.risk.engine import calculate_risk, RiskClassification
from app.anomaly.types import AnomalyEvent, AnomalyType, AnomalySeverity
from app.core.thresholds import Thresholds

NOW = datetime.now(timezone.utc)


def _event(type_, severity, sources=None):
    return AnomalyEvent(
        type=type_, severity=severity, satellite_norad_id=25544, detected_at=NOW,
        sources=sources or ["CelesTrak"], evidence={}, message=f"{type_.value} test event",
    )


def test_no_events_gives_zero_score_safe():
    result = calculate_risk([])
    assert result.score == 0.0
    assert result.classification == RiskClassification.SAFE


def test_single_critical_checksum_failure_scores_full_validation_weight():
    t = Thresholds()
    events = [_event(AnomalyType.CHECKSUM_FAILURE, AnomalySeverity.CRITICAL)]
    result = calculate_risk(events, thresholds=t)
    assert result.score == t.risk_weights["validation"]


def test_warning_severity_contributes_half_weight():
    t = Thresholds()
    events = [_event(AnomalyType.STALE_EPOCH, AnomalySeverity.WARNING)]
    result = calculate_risk(events, thresholds=t)
    assert result.score == t.risk_weights["freshness"] * 0.5


def test_repeated_events_in_same_category_do_not_stack_past_category_weight():
    """Anti-double-counting (spec 27): five position-variance events from
    correlated source pairs must not exceed the position_variance weight."""
    t = Thresholds()
    events = [_event(AnomalyType.POSITION_VARIANCE, AnomalySeverity.CRITICAL, sources=[f"S{i}", f"S{i+1}"]) for i in range(5)]
    result = calculate_risk(events, thresholds=t)
    assert result.score == t.risk_weights["position_variance"]
    assert len(result.contributions) == 1
    assert len(result.contributions[0].triggering_events) == 5  # evidence preserved


def test_multiple_categories_sum_and_are_bounded_at_100():
    t = Thresholds()
    events = [
        _event(AnomalyType.CHECKSUM_FAILURE, AnomalySeverity.CRITICAL),
        _event(AnomalyType.STALE_EPOCH, AnomalySeverity.CRITICAL),
        _event(AnomalyType.POSITION_VARIANCE, AnomalySeverity.CRITICAL),
        _event(AnomalyType.VELOCITY_SHIFT, AnomalySeverity.CRITICAL),
        _event(AnomalyType.ORBITAL_DRIFT, AnomalySeverity.CRITICAL),
        _event(AnomalyType.MISSING_UPDATE, AnomalySeverity.CRITICAL),
        _event(AnomalyType.SOURCE_FAILURE, AnomalySeverity.CRITICAL),
    ]
    result = calculate_risk(events, thresholds=t)
    assert result.score == 100.0  # sum of all weights == 100, exactly bounded
    assert result.classification == RiskClassification.CRITICAL


def test_classification_bands_are_respected():
    t = Thresholds(risk_safe_max=25, risk_caution_max=50, risk_warning_max=75)
    assert calculate_risk([_event(AnomalyType.STALE_EPOCH, AnomalySeverity.INFO)], t).classification in (RiskClassification.SAFE, RiskClassification.CAUTION)
    high_events = [
        _event(AnomalyType.CHECKSUM_FAILURE, AnomalySeverity.CRITICAL),
        _event(AnomalyType.STALE_EPOCH, AnomalySeverity.CRITICAL),
        _event(AnomalyType.POSITION_VARIANCE, AnomalySeverity.CRITICAL),
    ]
    result = calculate_risk(high_events, t)
    assert result.classification == RiskClassification.WARNING  # 25+20+20=65, within (50,75]


def test_result_is_explainable_not_a_bare_number():
    events = [_event(AnomalyType.CHECKSUM_FAILURE, AnomalySeverity.CRITICAL)]
    result = calculate_risk(events)
    d = result.to_dict()
    assert "contributions" in d
    assert d["contributions"][0]["category"] == "validation"
    assert d["contributions"][0]["weight"] > 0
    assert d["contributions"][0]["triggering_events"]

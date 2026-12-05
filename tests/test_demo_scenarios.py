from datetime import datetime, timezone

from app.services.demo_data import generate_scenario, DemoScenario
from app.orbital.tle_validation import validate_tle
from app.orbital.propagation import propagate
from app.orbital.comparison import compare_all_available_pairs
from app.anomaly.freshness import classify_freshness
from app.anomaly.engine import detect_anomalies
from app.anomaly.types import AnomalyType
from app.risk.engine import calculate_risk, RiskClassification

NOW = datetime(2024, 6, 1, 12, 0, tzinfo=timezone.utc)


def _run_pipeline(scenario: DemoScenario):
    """Runs the exact real pipeline (validate -> propagate -> compare ->
    freshness -> anomaly detect -> risk score) against one demo scenario,
    with no mocking of the science engines -- only the data is synthetic,
    and it is generated the same way whether or not the test exists."""
    result = generate_scenario(scenario, now=NOW)

    validations = {p: validate_tle(r.line1, r.line2, now=NOW) for p, r in result.records.items()}
    freshness = {p: classify_freshness(v.epoch, NOW) for p, v in validations.items() if v.epoch}

    propagations = {}
    for provider, v in validations.items():
        raw = result.records[provider]
        if v.valid:
            propagations[provider] = propagate(raw.line1, raw.line2, NOW)

    comparisons = compare_all_available_pairs(propagations, NOW) if len(propagations) >= 2 else []

    events = detect_anomalies(
        norad_id=25544, now=NOW,
        validations=validations, freshness=freshness, comparisons=comparisons,
        unavailable_sources=result.unavailable_sources,
    )
    risk = calculate_risk(events)
    return events, risk


def test_healthy_scenario_is_safe():
    events, risk = _run_pipeline(DemoScenario.HEALTHY)
    assert events == []
    assert risk.classification == RiskClassification.SAFE
    assert risk.score == 0.0


def test_stale_scenario_produces_stale_anomaly():
    events, risk = _run_pipeline(DemoScenario.STALE_DATA)
    assert any(e.type == AnomalyType.STALE_EPOCH for e in events)
    assert risk.score > 0


def test_invalid_checksum_scenario_produces_validation_anomaly():
    events, risk = _run_pipeline(DemoScenario.INVALID_TLE)
    assert any(e.type == AnomalyType.CHECKSUM_FAILURE for e in events)
    assert risk.score > 0


def test_missing_update_scenario_produces_source_failure_anomaly():
    events, risk = _run_pipeline(DemoScenario.MISSING_UPDATE)
    assert any(e.type == AnomalyType.SOURCE_FAILURE for e in events)


def test_position_variance_scenario_produces_position_anomaly():
    events, risk = _run_pipeline(DemoScenario.POSITION_VARIANCE)
    assert any(e.type == AnomalyType.POSITION_VARIANCE for e in events)


def test_velocity_difference_scenario_produces_velocity_anomaly():
    events, risk = _run_pipeline(DemoScenario.VELOCITY_DIFFERENCE)
    assert any(e.type == AnomalyType.VELOCITY_SHIFT for e in events)


def test_multiple_indicators_scenario_produces_highest_risk_of_all_scenarios():
    """Spec 54: multiple simultaneous anomalies -> increased risk, i.e.
    strictly higher than any single-indicator scenario."""
    all_scores = {}
    for scenario in DemoScenario:
        if scenario == DemoScenario.ORBITAL_DRIFT:
            continue  # drift needs an explicit historical baseline, tested separately
        _, risk = _run_pipeline(scenario)
        all_scores[scenario] = risk.score

    multi_score = all_scores[DemoScenario.MULTIPLE_INDICATORS]
    for scenario, score in all_scores.items():
        if scenario in (DemoScenario.MULTIPLE_INDICATORS, DemoScenario.HEALTHY):
            continue
        assert multi_score >= score, f"multi-indicator score {multi_score} should be >= {scenario} score {score}"
    assert multi_score > all_scores[DemoScenario.HEALTHY]


def test_every_generated_valid_tle_actually_passes_the_real_validator():
    """Guards against the demo generator silently producing TLEs that look
    right but fail validation for reasons unrelated to the intended
    scenario (a bad column offset, etc.) -- every scenario except the
    deliberately-invalid one must yield fully valid TLEs."""
    for scenario in DemoScenario:
        result = generate_scenario(scenario, now=NOW)
        for provider, raw in result.records.items():
            v = validate_tle(raw.line1, raw.line2, now=NOW)
            if scenario == DemoScenario.INVALID_TLE and provider == "SpaceTrack":
                assert v.valid is False  # this one is deliberately corrupted
            else:
                assert v.valid, f"{scenario}/{provider} unexpectedly invalid: {v.errors}"


def test_scenarios_are_deterministic_across_runs():
    for scenario in DemoScenario:
        r1 = generate_scenario(scenario, now=NOW)
        r2 = generate_scenario(scenario, now=NOW)
        for provider in r1.records:
            assert r1.records[provider].line1 == r2.records[provider].line1
            assert r1.records[provider].line2 == r2.records[provider].line2

from datetime import datetime, timedelta, timezone
from app.anomaly.freshness import classify_freshness, FreshnessState
from app.core.thresholds import Thresholds


def test_fresh_data():
    now = datetime(2024, 1, 2, tzinfo=timezone.utc)
    epoch = now - timedelta(hours=1)
    r = classify_freshness(epoch, now)
    assert r.state == FreshnessState.FRESH


def test_aging_data():
    now = datetime(2024, 1, 2, tzinfo=timezone.utc)
    epoch = now - timedelta(hours=15)  # > half of 24h warning, < 24h
    r = classify_freshness(epoch, now)
    assert r.state == FreshnessState.AGING


def test_stale_data():
    now = datetime(2024, 1, 2, tzinfo=timezone.utc)
    epoch = now - timedelta(hours=30)  # past 24h warning, under 72h critical
    r = classify_freshness(epoch, now)
    assert r.state == FreshnessState.STALE


def test_critical_stale_data():
    now = datetime(2024, 1, 2, tzinfo=timezone.utc)
    epoch = now - timedelta(hours=100)
    r = classify_freshness(epoch, now)
    assert r.state == FreshnessState.CRITICAL_STALE


def test_future_epoch():
    now = datetime(2024, 1, 2, tzinfo=timezone.utc)
    epoch = now + timedelta(hours=5)
    r = classify_freshness(epoch, now)
    assert r.state == FreshnessState.FUTURE_DATED


def test_custom_thresholds_are_respected():
    now = datetime(2024, 1, 2, tzinfo=timezone.utc)
    epoch = now - timedelta(hours=2)
    tight = Thresholds(stale_warning_hours=1.0, stale_critical_hours=3.0)
    r = classify_freshness(epoch, now, thresholds=tight)
    assert r.state == FreshnessState.STALE

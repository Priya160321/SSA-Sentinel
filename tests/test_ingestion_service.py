import pytest
from datetime import datetime, timezone
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db.base import Base
from app.models.models import (
    IngestionRun, IngestionRunStatus, TLERecord, AnomalyEventRow,
    RiskAssessmentRow, SourceHealthRow, Satellite,
)
from app.services.ingestion_service import run_demo_ingestion, run_live_ingestion
from app.services.demo_data import DemoScenario
from app.providers.base import ProviderFetchResult, RawTLERecord
from tests.test_tle_validation import ISS_L1, ISS_L2

NOW = datetime(2024, 6, 1, 12, 0, tzinfo=timezone.utc)


@pytest.fixture()
def db_session():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    yield session
    session.close()


def test_demo_healthy_ingestion_end_to_end(db_session):
    run = run_demo_ingestion(db_session, DemoScenario.HEALTHY, now=NOW)
    assert run.status == IngestionRunStatus.SUCCESS
    assert run.records_received == 3
    assert run.records_valid == 3
    assert run.anomalies_generated == 0

    risk_rows = db_session.query(RiskAssessmentRow).all()
    assert len(risk_rows) == 1
    assert risk_rows[0].classification == "SAFE"

    tle_rows = db_session.query(TLERecord).all()
    assert len(tle_rows) == 3
    assert all(r.is_demo for r in tle_rows)


def test_demo_missing_update_ingestion_is_partial_success(db_session):
    run = run_demo_ingestion(db_session, DemoScenario.MISSING_UPDATE, now=NOW)
    assert run.status == IngestionRunStatus.PARTIAL_SUCCESS
    assert "N2YO" in run.providers_failed
    anomalies = db_session.query(AnomalyEventRow).filter(AnomalyEventRow.type == "SOURCE_FAILURE").all()
    assert len(anomalies) == 1


def test_demo_multiple_indicators_ingestion_produces_high_risk_and_many_anomalies(db_session):
    run = run_demo_ingestion(db_session, DemoScenario.MULTIPLE_INDICATORS, now=NOW)
    assert run.anomalies_generated >= 3
    risk_row = db_session.query(RiskAssessmentRow).one()
    assert risk_row.score > 25  # above SAFE band
    assert isinstance(risk_row.contributions, list)
    assert len(risk_row.contributions) >= 2


def test_all_demo_scenarios_run_without_exception(db_session):
    for scenario in DemoScenario:
        run = run_demo_ingestion(db_session, scenario, now=NOW)
        assert run.status in (IngestionRunStatus.SUCCESS, IngestionRunStatus.PARTIAL_SUCCESS)
        assert run.finished_at is not None


def test_reingesting_same_demo_scenario_twice_does_not_duplicate_tle_records(db_session):
    run_demo_ingestion(db_session, DemoScenario.HEALTHY, now=NOW)
    run_demo_ingestion(db_session, DemoScenario.HEALTHY, now=NOW)
    tle_rows = db_session.query(TLERecord).all()
    assert len(tle_rows) == 3  # idempotent: still 3, not 6
    assert all(r.retrieval_count == 2 for r in tle_rows)
    # but two separate ingestion runs and two risk assessments were still recorded
    assert db_session.query(IngestionRun).count() == 2
    assert db_session.query(RiskAssessmentRow).count() == 2


def test_live_ingestion_one_provider_failing_does_not_block_others(db_session, monkeypatch):
    """Spec section 8/48: a provider failure must not roll back or block
    the successful providers' data, and the run is PARTIAL_SUCCESS."""
    async def fake_celestrak(self, norad_ids):
        return ProviderFetchResult(provider="CelesTrak", success=True, records=[
            RawTLERecord(
                satellite_name="ISS (ZARYA)", norad_id=25544, line1=ISS_L1, line2=ISS_L2,
                source="CelesTrak", source_record_id="25544", retrieved_at=NOW,
            )
        ])

    async def fake_spacetrack(self, norad_ids):
        return ProviderFetchResult(provider="SpaceTrack", success=False, records=[], error="credentials not configured")

    async def fake_n2yo(self, norad_ids):
        return ProviderFetchResult(provider="N2YO", success=False, records=[], error="request timed out")

    from app.providers.celestrak import CelesTrakProvider
    from app.providers.spacetrack import SpaceTrackProvider
    from app.providers.n2yo import N2YOProvider
    monkeypatch.setattr(CelesTrakProvider, "fetch_tles", fake_celestrak)
    monkeypatch.setattr(SpaceTrackProvider, "fetch_tles", fake_spacetrack)
    monkeypatch.setattr(N2YOProvider, "fetch_tles", fake_n2yo)

    run = run_live_ingestion(db_session, [25544], now=NOW)

    assert run.status == IngestionRunStatus.PARTIAL_SUCCESS
    assert run.providers_successful == ["CelesTrak"]
    assert set(run.providers_failed) == {"SpaceTrack", "N2YO"}

    tle_rows = db_session.query(TLERecord).all()
    assert len(tle_rows) == 1  # CelesTrak's data preserved despite others failing
    assert tle_rows[0].is_demo is False

    health_rows = {h.provider: h for h in db_session.query(SourceHealthRow).all()}
    assert health_rows["CelesTrak"].last_success_at is not None
    assert health_rows["SpaceTrack"].last_failure_at is not None
    assert health_rows["N2YO"].last_failure_at is not None


def test_live_ingestion_all_providers_failing_marks_run_failed(db_session, monkeypatch):
    async def fake_fail(self, norad_ids):
        return ProviderFetchResult(provider=self.name, success=False, records=[], error="down")

    from app.providers.celestrak import CelesTrakProvider
    from app.providers.spacetrack import SpaceTrackProvider
    from app.providers.n2yo import N2YOProvider
    monkeypatch.setattr(CelesTrakProvider, "fetch_tles", fake_fail)
    monkeypatch.setattr(SpaceTrackProvider, "fetch_tles", fake_fail)
    monkeypatch.setattr(N2YOProvider, "fetch_tles", fake_fail)

    run = run_live_ingestion(db_session, [25544], now=NOW)
    assert run.status == IngestionRunStatus.FAILED
    assert db_session.query(TLERecord).count() == 0

"""
Ingestion pipeline orchestrator (spec sections 29-30).

FETCH -> NORMALIZE -> VALIDATE -> DEDUPLICATE -> STORE -> PROPAGATE ->
COMPARE -> DETECT -> SCORE -> ALERT, all under one IngestionRun record so
the dashboard can explain what happened during any given run.

Demo Mode and Live Mode share every stage from STORE onward; they only
differ in where the raw records come from (a deterministic generator vs
real provider HTTP calls), which is exactly the point of the provider
abstraction (spec 7-9).
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy.orm import Session

from app.models.models import (
    IngestionRun, IngestionRunStatus, TLERecord, PropagationResultRow,
    SourceComparisonRow, AnomalyEventRow, RiskAssessmentRow, SourceHealthRow,
)
from app.providers.base import TLEProvider, RawTLERecord
from app.providers.celestrak import CelesTrakProvider
from app.providers.spacetrack import SpaceTrackProvider
from app.providers.n2yo import N2YOProvider
from app.services.tle_storage_service import store_raw_tle, get_or_create_satellite
from app.services.demo_data import generate_scenario, DemoScenario
from app.orbital.tle_validation import validate_tle
from app.orbital.propagation import propagate
from app.orbital.comparison import compare_all_available_pairs
from app.anomaly.freshness import classify_freshness
from app.anomaly.engine import detect_anomalies
from app.risk.engine import calculate_risk
from app.core.thresholds import DEFAULT_THRESHOLDS
from app.services.config_service import get_thresholds


def _update_source_health(db: Session, provider: str, *, success: bool, error: Optional[str], records_received: int):
    row = db.query(SourceHealthRow).filter(SourceHealthRow.provider == provider).one_or_none()
    now = datetime.now(timezone.utc)
    if row is None:
        row = SourceHealthRow(provider=provider, enabled=True, configured=True, records_received=0)
        db.add(row)
    row.records_received += records_received
    if success:
        row.last_success_at = now
    else:
        row.last_failure_at = now
        row.last_error = error
    db.flush()


def _process_and_score(
    db: Session,
    run: IngestionRun,
    norad_id: int,
    raw_by_provider: dict[str, RawTLERecord],
    unavailable_sources: dict[str, str],
    *,
    is_demo: bool,
    now: Optional[datetime] = None,
) -> None:
    """Shared STORE->PROPAGATE->COMPARE->DETECT->SCORE->ALERT stages."""
    now = now or datetime.now(timezone.utc)
    thresholds = get_thresholds(db)

    validations = {}
    freshness = {}
    propagations = {}
    stored_records: dict[str, TLERecord] = {}

    for provider, raw in raw_by_provider.items():
        record, created = store_raw_tle(db, raw, is_demo=is_demo)
        stored_records[provider] = record
        run.records_received += 1
        if record.valid:
            run.records_valid += 1
        else:
            run.records_invalid += 1

        v = validate_tle(raw.line1, raw.line2, now=now)
        validations[provider] = v
        if v.epoch:
            freshness[provider] = classify_freshness(v.epoch, now)

        if v.valid:
            prop = propagate(raw.line1, raw.line2, now)
            propagations[provider] = prop
            stored_records[provider]
            pr_row = PropagationResultRow(
                tle_record_id=record.id, observation_time=now, success=prop.success,
                position_x_km=prop.position_km[0] if prop.position_km else None,
                position_y_km=prop.position_km[1] if prop.position_km else None,
                position_z_km=prop.position_km[2] if prop.position_km else None,
                velocity_x_km_s=prop.velocity_km_s[0] if prop.velocity_km_s else None,
                velocity_y_km_s=prop.velocity_km_s[1] if prop.velocity_km_s else None,
                velocity_z_km_s=prop.velocity_km_s[2] if prop.velocity_km_s else None,
                latitude_deg=prop.latitude_deg, longitude_deg=prop.longitude_deg,
                altitude_km=prop.altitude_km, error=prop.error,
            )
            db.add(pr_row)

    comparisons = compare_all_available_pairs(propagations, now) if len(propagations) >= 2 else []
    satellite = get_or_create_satellite(db, norad_id, next(iter(raw_by_provider.values())).satellite_name if raw_by_provider else f"NORAD {norad_id}")
    for c in comparisons:
        db.add(SourceComparisonRow(
            satellite_id=satellite.id, source_a=c.source_a, source_b=c.source_b,
            observation_time=c.observation_time,
            position_difference_km=c.position_difference_km,
            velocity_difference_km_s=c.velocity_difference_km_s,
            comparable=c.comparable, reason=c.reason,
        ))

    events = detect_anomalies(
        norad_id=norad_id, now=now, validations=validations, freshness=freshness,
        comparisons=comparisons, unavailable_sources=unavailable_sources,
        thresholds=thresholds,
    )
    for e in events:
        db.add(AnomalyEventRow(
            satellite_id=satellite.id, type=e.type.value, severity=e.severity.value,
            sources=e.sources, evidence=e.evidence, message=e.message,
            detected_at=e.detected_at, ingestion_run_id=run.id,
        ))
    run.anomalies_generated += len(events)

    risk = calculate_risk(events, thresholds=thresholds)
    db.add(RiskAssessmentRow(
        satellite_id=satellite.id, score=risk.score, classification=risk.classification.value,
        contributions=[c.to_dict() for c in risk.contributions],
        assessed_at=now, ingestion_run_id=run.id,
    ))

    for provider, raw in raw_by_provider.items():
        _update_source_health(db, provider, success=True, error=None, records_received=1)
    for provider, reason in unavailable_sources.items():
        _update_source_health(db, provider, success=False, error=reason, records_received=0)

    db.flush()


def run_demo_ingestion(db: Session, scenario: DemoScenario, now: Optional[datetime] = None) -> IngestionRun:
    """Run one demo scenario through the full real pipeline. Deterministic,
    requires no network access (spec section 60: demo mode must work offline)."""
    now = now or datetime.now(timezone.utc)
    run = IngestionRun(
        mode="DEMO", status=IngestionRunStatus.RUNNING,
        providers_attempted=["CelesTrak", "SpaceTrack", "N2YO"],
        providers_successful=[], providers_failed=[],
        records_received=0, records_valid=0, records_invalid=0, anomalies_generated=0,
    )
    db.add(run)
    db.flush()

    try:
        scenario_result = generate_scenario(scenario, now=now)
        run.providers_successful = list(scenario_result.records.keys())
        run.providers_failed = list(scenario_result.unavailable_sources.keys())

        _process_and_score(
            db, run, norad_id=25544,
            raw_by_provider=scenario_result.records,
            unavailable_sources=scenario_result.unavailable_sources,
            is_demo=True, now=now,
        )
        run.status = (
            IngestionRunStatus.PARTIAL_SUCCESS if scenario_result.unavailable_sources
            else IngestionRunStatus.SUCCESS
        )
    except Exception as exc:
        run.status = IngestionRunStatus.FAILED
        run.error_summary = str(exc)
    finally:
        run.finished_at = datetime.now(timezone.utc)
        db.commit()

    return run


def _build_live_providers() -> dict[str, TLEProvider]:
    return {
        "CelesTrak": CelesTrakProvider(),
        "SpaceTrack": SpaceTrackProvider(),
        "N2YO": N2YOProvider(),
    }


async def _fetch_all_live(providers: dict[str, TLEProvider], norad_ids: list[int]):
    results = await asyncio.gather(*(p.fetch_tles(norad_ids) for p in providers.values()))
    return dict(zip(providers.keys(), results))


def run_live_ingestion(db: Session, norad_ids: list[int], now: Optional[datetime] = None) -> IngestionRun:
    """
    Run live ingestion against real providers. Each provider fails
    independently (spec section 8) -- a provider timing out or lacking
    credentials never prevents the others' data from being stored and
    scored, and the run is marked PARTIAL_SUCCESS rather than FAILED.
    """
    now = now or datetime.now(timezone.utc)
    providers = _build_live_providers()
    run = IngestionRun(
        mode="LIVE", status=IngestionRunStatus.RUNNING,
        providers_attempted=list(providers.keys()), providers_successful=[], providers_failed=[],
        records_received=0, records_valid=0, records_invalid=0, anomalies_generated=0,
    )
    db.add(run)
    db.flush()

    try:
        fetch_results = asyncio.run(_fetch_all_live(providers, norad_ids))

        # Group by satellite across providers so comparisons happen per-satellite.
        per_satellite: dict[int, dict[str, RawTLERecord]] = {}
        unavailable: dict[str, str] = {}

        for provider_name, result in fetch_results.items():
            if not result.success:
                unavailable[provider_name] = result.error or "unknown error"
                run.providers_failed = run.providers_failed + [provider_name]
                continue
            run.providers_successful = run.providers_successful + [provider_name]
            for rec in result.records:
                per_satellite.setdefault(rec.norad_id, {})[provider_name] = rec

        for norad_id, raw_by_provider in per_satellite.items():
            missing_for_this_sat = {
                p: unavailable[p] for p in providers if p not in raw_by_provider and p in unavailable
            }
            _process_and_score(
                db, run, norad_id=norad_id, raw_by_provider=raw_by_provider,
                unavailable_sources=missing_for_this_sat, is_demo=False, now=now,
            )

        if not run.providers_successful:
            run.status = IngestionRunStatus.FAILED
            run.error_summary = "All configured providers failed or are unconfigured"
        elif run.providers_failed:
            run.status = IngestionRunStatus.PARTIAL_SUCCESS
        else:
            run.status = IngestionRunStatus.SUCCESS
    except Exception as exc:
        run.status = IngestionRunStatus.FAILED
        run.error_summary = str(exc)
    finally:
        run.finished_at = datetime.now(timezone.utc)
        db.commit()

    return run

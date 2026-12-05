from __future__ import annotations

import hashlib
import json
import math
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session
from skyfield.api import load, wgs84
from skyfield.sgp4lib import EarthSatellite

from app.models.models import GroundStation, OrbitalRecord, PassPrediction, RetrievalEvent
from app.orbital.omm import normalize_omm

_C_KM_S = 299_792.458


def store_omm(db: Session, raw: bytes, provider: str = "Archive", *, expected_object_id: str | None = None,
              retrieved_at: datetime | None = None) -> list[OrbitalRecord]:
    if len(raw) > 1_048_576:
        raise ValueError("omm_response_too_large")
    try:
        text = raw.decode("utf-8")
        payload = json.loads(text)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("invalid_omm_json") from exc
    objects = payload if isinstance(payload, list) else [payload]
    if not objects or len(objects) > 100 or any(not isinstance(item, dict) for item in objects):
        raise ValueError("omm_json_must_be_object_or_array")

    now = retrieved_at or datetime.now(timezone.utc)
    response_hash = hashlib.sha256(raw).hexdigest()
    stored = []
    for source in objects:
        fields, epoch, errors = normalize_omm(source, expected_object_id)
        object_id = str(fields.get("NORAD_CAT_ID") or fields.get("OBJECT_ID") or "unknown").strip()
        if len(object_id) > 128:
            object_id = f"unidentified-{response_hash[:16]}"
        fingerprint = hashlib.sha256(json.dumps(fields, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        row = db.scalar(select(OrbitalRecord).where(
            OrbitalRecord.object_id == object_id,
            OrbitalRecord.provider == provider,
            OrbitalRecord.fingerprint == fingerprint,
        ))
        if row is None:
            version = (db.scalar(select(OrbitalRecord.version).where(
                OrbitalRecord.object_id == object_id, OrbitalRecord.provider == provider,
            ).order_by(OrbitalRecord.version.desc()).limit(1)) or 0) + 1
            row = OrbitalRecord(object_id=object_id, name=fields.get("OBJECT_NAME"), provider=provider,
                                format="OMM", epoch=epoch, retrieved_at=now, fingerprint=fingerprint,
                                version=version, normalized=fields, validation_errors=errors,
                                raw_response=text, raw_sha256=response_hash)
            db.add(row)
            db.flush()
        else:
            # Preserve the original response and epoch; duplicate fetches are separate retrieval events.
            row.retrieved_at = now
            if row.raw_response is None:
                row.raw_response = text
                row.raw_sha256 = response_hash
        db.add(RetrievalEvent(record_id=row.id, retrieved_at=now, raw_response_available=True,
                              raw_response=text, raw_sha256=response_hash))
        stored.append(row)
    db.flush()
    return stored


def store_tle(db: Session, raw: bytes, provider: str = "Archive") -> OrbitalRecord:
    from app.orbital.tle_validation import validate_tle
    from app.services.tle_storage_service import fingerprint_tle
    from app.models.models import TLERecord

    if len(raw) > 1024:
        raise ValueError("tle_response_too_large")
    try:
        text = raw.decode("ascii")
    except UnicodeDecodeError as exc:
        raise ValueError("invalid_tle_encoding") from exc
    lines = [line.rstrip("\r") for line in text.splitlines() if line.strip()]
    if len(lines) == 3:
        _, line1, line2 = lines
    elif len(lines) == 2:
        line1, line2 = lines
    else:
        raise ValueError("tle_requires_two_lines_and_optional_name")
    validation = validate_tle(line1, line2)
    normalized = {"line1": line1, "line2": line2}
    fp = fingerprint_tle(line1, line2)
    raw_hash = hashlib.sha256(raw).hexdigest()
    object_id = str(validation.norad_id) if validation.norad_id is not None else f"unidentified-{raw_hash[:16]}"
    now = datetime.now(timezone.utc)
    row = db.scalar(select(OrbitalRecord).where(OrbitalRecord.object_id == object_id,
        OrbitalRecord.provider == provider, OrbitalRecord.fingerprint == fp))
    if row is None:
        version = (db.scalar(select(OrbitalRecord.version).where(OrbitalRecord.object_id == object_id,
            OrbitalRecord.provider == provider).order_by(OrbitalRecord.version.desc()).limit(1)) or 0) + 1
        legacy = db.scalar(select(TLERecord).where(TLERecord.fingerprint == fp, TLERecord.provider == provider))
        row = OrbitalRecord(object_id=object_id, name=lines[0] if len(lines) == 3 else None,
            provider=provider, format="TLE", epoch=validation.epoch, retrieved_at=now, fingerprint=fp,
            version=version, normalized=normalized,
            validation_errors=validation.errors or (["missing_tle_catalog_number"] if validation.norad_id is None else []),
            raw_response=text, raw_sha256=raw_hash,
            legacy_tle_record_id=legacy.id if legacy else None)
        db.add(row)
        db.flush()
    else:
        row.retrieved_at = now
        if row.raw_response is None:
            row.raw_response = text
            row.raw_sha256 = raw_hash
    db.add(RetrievalEvent(record_id=row.id, retrieved_at=now, raw_response_available=True,
                          raw_response=text, raw_sha256=hashlib.sha256(raw).hexdigest()))
    db.flush()
    return row


def _satellite(record: OrbitalRecord):
    if record.validation_errors:
        raise ValueError("record_has_fatal_validation_errors:" + ",".join(record.validation_errors))
    ts = load.timescale()
    if record.format == "OMM":
        fields = dict(record.normalized)
        for key in ("BSTAR", "MEAN_MOTION_DOT", "MEAN_MOTION_DDOT"):
            fields.setdefault(key, "0")
        return EarthSatellite.from_omm(ts, fields), ts
    lines = (record.normalized["line1"], record.normalized["line2"])
    return EarthSatellite(*lines, record.name or record.object_id, ts), ts


def predict_passes(db: Session, record: OrbitalRecord, station: GroundStation, *, start: datetime,
                   end: datetime, nominal_downlink_hz: float, transmitter_reference: str,
                   minimum_elevation_deg: float = 10,
                   sample_seconds: int = 30) -> PassPrediction:
    if start.tzinfo is None or end.tzinfo is None or end <= start or end - start > timedelta(days=3):
        raise ValueError("invalid_prediction_interval")
    if not math.isfinite(nominal_downlink_hz) or nominal_downlink_hz <= 0:
        raise ValueError("invalid_nominal_downlink_hz")
    if not transmitter_reference.strip() or len(transmitter_reference) > 128:
        raise ValueError("invalid_transmitter_reference")
    if not 0 <= minimum_elevation_deg < 90 or not 1 <= sample_seconds <= 300:
        raise ValueError("invalid_prediction_settings")
    satellite, ts = _satellite(record)
    site = wgs84.latlon(station.latitude_deg, station.longitude_deg, elevation_m=station.altitude_m)
    start = start.astimezone(timezone.utc)
    end = end.astimezone(timezone.utc)
    t0 = ts.from_datetime(start)
    t1 = ts.from_datetime(end)
    event_times, event_codes = satellite.find_events(site, t0, t1, altitude_degrees=minimum_elevation_deg)
    passes = []
    current = None
    for event_time, code in zip(event_times, event_codes):
        when = event_time.utc_datetime().astimezone(timezone.utc)
        if code == 0:
            current = {"rise": when, "culmination": None, "set": None}
        elif code == 1 and current:
            current["culmination"] = when
        elif code == 2 and current:
            current["set"] = when
            passes.append(current)
            current = None

    output = []
    for window in passes:
        rise, setting = window["rise"], window["set"]
        count = min(600, max(1, math.ceil((setting - rise).total_seconds() / sample_seconds)))
        points = []
        for index in range(count + 1):
            when = rise + (setting - rise) * (index / count)
            t = ts.from_datetime(when)
            relative = satellite.at(t) - site.at(t)
            position = relative.position.km
            velocity = relative.velocity.km_per_s
            distance = math.sqrt(sum(c * c for c in position))
            range_rate = sum(p * v for p, v in zip(position, velocity)) / distance
            points.append({"time": when.isoformat(), "elevation_deg": relative.altaz()[0].degrees,
                "azimuth_deg": relative.altaz()[1].degrees, "range_km": distance,
                "range_rate_km_s": range_rate,
                "doppler_hz": nominal_downlink_hz * _C_KM_S / (_C_KM_S + range_rate) - nominal_downlink_hz})
        output.append({"rise": rise.isoformat(), "culmination": window["culmination"].isoformat() if window["culmination"] else None,
                       "set": setting.isoformat(), "samples": points})
    inputs = {"object_id": record.object_id, "record_id": record.id, "format": record.format,
        "record_fingerprint": record.fingerprint, "station_id": station.id,
        "station": {"name": station.name, "latitude_deg": station.latitude_deg,
                    "longitude_deg": station.longitude_deg, "altitude_m": station.altitude_m},
        "start": start.isoformat(), "end": end.isoformat(),
        "transmitter_reference": transmitter_reference.strip(), "nominal_downlink_hz": nominal_downlink_hz,
        "minimum_elevation_deg": minimum_elevation_deg,
        "sample_seconds": sample_seconds,
        "propagation_model": "Skyfield SGP4 (WGS72 gravity constants) / TEME, WGS84 observer",
        "doppler_convention": "positive range rate is receding; exact classical f_rx=f_tx*c/(c+range_rate)"}
    row = PassPrediction(record_id=record.id, station_id=station.id, created_at=datetime.now(timezone.utc),
                         inputs=inputs, results={"passes": output})
    db.add(row)
    db.flush()
    return row

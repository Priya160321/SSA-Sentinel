import json
import math
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.db.base import Base
from app.models.models import GroundStation, OrbitalRecord, RetrievalEvent
from app.orbital.omm import normalize_omm
from app.services.orbital_service import predict_passes, store_omm, store_tle


def fixture_omm():
    return json.loads((Path(__file__).parent / "fixtures" / "iss_omm.json").read_text(encoding="utf-8"))


def session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


def test_omm_normalization_accepts_extended_catalog_id_and_explicit_defaults():
    source = fixture_omm()
    source["NORAD_CAT_ID"] = "100001"
    for field in ("CLASSIFICATION_TYPE", "EPHEMERIS_TYPE", "ELEMENT_SET_NO", "REV_AT_EPOCH", "BSTAR", "MEAN_MOTION_DOT", "MEAN_MOTION_DDOT"):
        source.pop(field)
    fields, epoch, errors = normalize_omm(source)
    assert not errors
    assert fields["NORAD_CAT_ID"] == "100001"
    assert float(fields["BSTAR"]) == 0
    assert float(fields["MEAN_MOTION_DOT"]) == 0
    assert epoch.tzinfo == timezone.utc


def test_omm_rejects_unsupported_theory_and_unknown_epoch():
    source = fixture_omm()
    source["MEAN_ELEMENT_THEORY"] = "SGP4-XP"
    source["EPOCH"] = "not a time"
    _, epoch, errors = normalize_omm(source)
    assert epoch is None
    assert "unsupported_mean_element_theory:SGP4-XP" in errors
    assert "invalid_epoch" in errors


def test_omm_rejects_non_finite_supplied_numeric_fields():
    source = fixture_omm()
    source["BSTAR"] = "NaN"
    _, _, errors = normalize_omm(source)
    assert "invalid_bstar" in errors


def test_omm_expected_object_id_mismatch_is_fatal():
    _, _, errors = normalize_omm(fixture_omm(), expected_object_id="100001")
    assert "unexpected_object_id:25544:expected:100001" in errors


def test_omm_rejects_overlong_catalogue_identifier():
    source = fixture_omm()
    source["OBJECT_ID"] = "X" * 129
    source.pop("NORAD_CAT_ID")
    _, _, errors = normalize_omm(source)
    assert "object_id_too_long" in errors


def test_duplicate_omm_fetch_keeps_exact_raw_and_epoch_but_records_retrieval():
    db = session()
    raw = json.dumps(fixture_omm(), separators=(",", ":")).encode()
    first = store_omm(db, raw, "Fixture")[0]
    original_epoch = first.epoch
    db.commit()
    second_raw = json.dumps(fixture_omm(), indent=2).encode()
    second = store_omm(db, second_raw, "Fixture")[0]
    db.commit()
    events = db.scalars(select(RetrievalEvent).where(RetrievalEvent.record_id == first.id)).all()
    assert first.id == second.id
    assert second.epoch.replace(tzinfo=timezone.utc) == original_epoch
    assert second.raw_response == raw.decode()
    assert second.raw_sha256
    assert len(events) == 2
    assert events[0].raw_response == raw.decode()
    assert events[1].raw_response == second_raw.decode()
    db.close()


def test_tle_archive_preserves_exact_text_and_failed_parse_epoch_is_unknown():
    db = session()
    raw = (Path(__file__).parent / "fixtures" / "iss.tle").read_bytes()
    row = store_tle(db, raw, "Fixture")
    assert row.raw_response == raw.decode()
    assert row.epoch is not None
    bad = dict(fixture_omm(), EPOCH="bad epoch")
    failed = store_omm(db, json.dumps(bad).encode(), "Fixture")[0]
    assert failed.epoch is None
    assert "invalid_epoch" in failed.validation_errors
    db.close()


def test_prediction_freezes_inputs_and_returns_station_geometry_and_doppler():
    db = session()
    row = store_omm(db, json.dumps(fixture_omm()).encode(), "Fixture")[0]
    station = GroundStation(name="near ISS track", latitude_deg=0, longitude_deg=0, altitude_m=0)
    db.add(station)
    db.flush()
    prediction = predict_passes(db, row, station,
        start=datetime(2024, 2, 14, 12, 0, tzinfo=timezone.utc),
        end=datetime(2024, 2, 14, 18, 0, tzinfo=timezone.utc), nominal_downlink_hz=145_800_000,
        transmitter_reference="ISS published VHF downlink",
        minimum_elevation_deg=0, sample_seconds=30)
    assert prediction.inputs["record_fingerprint"] == row.fingerprint
    assert prediction.inputs["station"]["latitude_deg"] == 0
    assert prediction.inputs["transmitter_reference"] == "ISS published VHF downlink"
    assert prediction.inputs["propagation_model"].startswith("Skyfield SGP4")
    assert prediction.results["passes"]
    passed = prediction.results["passes"][0]
    assert abs(datetime.fromisoformat(passed["rise"]).timestamp() - datetime(2024, 2, 14, 12, 34, 12, 49073, timezone.utc).timestamp()) < 1
    sample = passed["samples"][0]
    assert sample["range_km"] > 0
    assert math.isfinite(sample["range_rate_km_s"])
    assert math.isfinite(sample["doppler_hz"])
    assert abs(sample["range_km"] - 2360.0683) < 0.02
    assert abs(sample["range_rate_km_s"] + 2.46625) < 0.002
    assert abs(sample["doppler_hz"] - 1199.44) < 1
    setting = passed["samples"][-1]
    assert setting["range_rate_km_s"] > 0 and setting["doppler_hz"] < 0
    assert abs(setting["range_rate_km_s"] - 2.49703) < 0.002
    assert abs(setting["doppler_hz"] + 1214.39) < 1
    db.close()


def test_invalid_record_and_oversized_prediction_interval_are_rejected():
    db = session()
    bad = dict(fixture_omm(), MEAN_ELEMENT_THEORY="unsupported")
    row = store_omm(db, json.dumps(bad).encode(), "Fixture")[0]
    station = GroundStation(name="Test", latitude_deg=0, longitude_deg=0, altitude_m=0)
    db.add(station)
    db.flush()
    try:
        predict_passes(db, row, station, start=datetime(2024, 1, 1, tzinfo=timezone.utc),
            end=datetime(2024, 1, 2, tzinfo=timezone.utc), nominal_downlink_hz=145_800_000,
            transmitter_reference="test")
    except ValueError as exc:
        assert "record_has_fatal_validation_errors" in str(exc)
    else:
        raise AssertionError("unsupported theory must block prediction")
    try:
        predict_passes(db, row, station, start=datetime(2024, 1, 1, tzinfo=timezone.utc),
            end=datetime(2024, 1, 5, tzinfo=timezone.utc), nominal_downlink_hz=145_800_000,
            transmitter_reference="test")
    except ValueError as exc:
        assert "invalid_prediction_interval" in str(exc)
    else:
        raise AssertionError("oversized prediction interval should fail")
    db.close()

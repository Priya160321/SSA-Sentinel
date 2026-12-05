import pytest
from datetime import datetime, timezone
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db.base import Base
from app.models.models import TLERecord, Satellite
from app.services.tle_storage_service import store_raw_tle, fingerprint_tle
from app.providers.base import RawTLERecord
from tests.test_tle_validation import ISS_L1, ISS_L2


@pytest.fixture()
def db_session():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    yield session
    session.close()


def _raw(line1=ISS_L1, line2=ISS_L2, source="CelesTrak", norad_id=25544):
    return RawTLERecord(
        satellite_name="ISS (ZARYA)", norad_id=norad_id, line1=line1, line2=line2,
        source=source, source_record_id=str(norad_id), retrieved_at=datetime.now(timezone.utc),
    )


def test_first_ingestion_creates_satellite_and_record(db_session):
    record, created = store_raw_tle(db_session, _raw())
    db_session.commit()
    assert created is True
    assert record.version == 1
    assert record.retrieval_count == 1
    sats = db_session.query(Satellite).all()
    assert len(sats) == 1
    assert sats[0].norad_id == 25544


def test_reingesting_identical_tle_is_idempotent(db_session):
    r1, created1 = store_raw_tle(db_session, _raw())
    db_session.commit()
    r2, created2 = store_raw_tle(db_session, _raw())
    db_session.commit()

    assert created1 is True
    assert created2 is False
    assert r1.id == r2.id
    assert r2.retrieval_count == 2
    total_records = db_session.query(TLERecord).count()
    assert total_records == 1  # no duplicate row created


def test_genuinely_different_tle_creates_new_version(db_session):
    store_raw_tle(db_session, _raw())
    db_session.commit()

    # A different line2 (different fingerprint) for the same satellite+provider
    modified_l2 = ISS_L2[:60] + ("9" if ISS_L2[60] != "9" else "8") + ISS_L2[61:]
    from app.services.tle_storage_service import fingerprint_tle as fp
    assert fp(ISS_L2, modified_l2) is not None  # sanity: helper works standalone

    r2, created2 = store_raw_tle(db_session, _raw(line2=modified_l2))
    db_session.commit()

    assert created2 is True
    assert r2.version == 2
    total_records = db_session.query(TLERecord).count()
    assert total_records == 2  # both versions preserved, nothing overwritten


def test_same_tle_from_different_providers_are_separate_records(db_session):
    store_raw_tle(db_session, _raw(source="CelesTrak"))
    store_raw_tle(db_session, _raw(source="N2YO"))
    db_session.commit()
    total_records = db_session.query(TLERecord).count()
    assert total_records == 2


def test_invalid_tle_is_still_preserved_as_evidence(db_session):
    bad_l2 = ISS_L2[:-1] + ("1" if ISS_L2[-1] != "1" else "2")
    record, created = store_raw_tle(db_session, _raw(line2=bad_l2))
    db_session.commit()
    assert created is True
    assert record.valid is False
    assert record.validation_errors  # errors preserved, not discarded

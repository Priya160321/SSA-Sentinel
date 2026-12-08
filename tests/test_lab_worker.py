from datetime import datetime, timezone

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.jobs.worker import fail_interrupted_jobs, process_one
from app.models.models import GroundStation, LabJob, LabProfile, OrbitalRecord, PassPrediction


def session_factory_with_job(mode="software_synthetic", status="QUEUED"):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine)
    with factory() as db:
        record = OrbitalRecord(object_id="x", provider="test", format="OMM", retrieved_at=datetime.now(timezone.utc),
            fingerprint="f", version=1, normalized={}, validation_errors=[])
        station = GroundStation(name="test", latitude_deg=0, longitude_deg=0, altitude_m=0)
        db.add_all([record, station]); db.flush()
        prediction = PassPrediction(record_id=record.id, station_id=station.id, created_at=datetime.now(timezone.utc),
            inputs={}, results={})
        db.add(prediction); db.flush()
        profile = LabProfile(prediction_id=prediction.id, created_at=datetime.now(timezone.utc), label="baseline",
            scenario="baseline", lab_base_hz=1000, settings={}, points=[{"sequence": 0, "offset_seconds": 0, "setpoint_hz": 1000}])
        db.add(profile); db.flush()
        job = LabJob(profile_id=profile.id, mode=mode, status=status,
            requested={"gate_ms": 1000, "dds_port": "COM3", "counter_port": "COM4"}, created_at=datetime.now(timezone.utc))
        db.add(job); db.commit()
        job_id = job.id
    return engine, factory, job_id


def test_worker_persists_synthetic_run_in_new_session():
    engine, factory, job_id = session_factory_with_job()
    try:
        def hardware_runner(*_args, **_kwargs):
            raise AssertionError("software synthetic jobs must not open hardware")

        assert process_one(factory, hardware_runner=hardware_runner)
        with factory() as db:
            job = db.get(LabJob, job_id)
            assert job.status == "SUCCESS"
            assert job.result["mode"] == "software_synthetic"
            assert job.finished_at is not None
    finally:
        engine.dispose()


def test_interrupted_jobs_fail_and_are_not_replayed():
    engine, factory, job_id = session_factory_with_job(status="RUNNING")
    try:
        assert fail_interrupted_jobs(factory) == 1
        assert process_one(factory) is False
        with factory() as db:
            job = db.get(LabJob, job_id)
            assert job.status == "FAILED"
            assert "not replayed" in job.error
    finally:
        engine.dispose()


def test_hardware_failure_preserves_partial_evidence():
    engine, factory, job_id = session_factory_with_job(mode="lab_hardware_simulation")
    try:
        def fail_hardware(*_args, **_kwargs):
            with factory() as separate_session:
                assert separate_session.get(LabJob, job_id).status == "RUNNING"
            from app.lab.serial_runner import HardwareRunError
            raise HardwareRunError("device disconnected", {"raw_counts": [{"count": 7}], "mode": "lab_hardware_simulation"})

        assert process_one(factory, hardware_runner=fail_hardware)
        with factory() as db:
            job = db.get(LabJob, job_id)
            assert job.status == "FAILED"
            assert job.result["raw_counts"] == [{"count": 7}]
            assert job.error == "device disconnected"
    finally:
        engine.dispose()

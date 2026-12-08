from __future__ import annotations

import logging
import time
from datetime import datetime, timezone

from sqlalchemy import select, text

from app.db.base import DATABASE_URL, SessionLocal, engine
from app.lab.runner import run_software_synthetic
from app.lab.serial_runner import HardwareRunError, run_hardware_profile
from app.models.models import LabJob, LabProfile

logger = logging.getLogger("ssa_lab_worker")
_WORKER_LOCK_ID = 724103821


def process_one(session_factory=SessionLocal, *, hardware_runner=run_hardware_profile) -> bool:
    with session_factory() as db:
        job = db.scalar(select(LabJob).where(LabJob.status == "QUEUED")
            .order_by(LabJob.created_at, LabJob.id).with_for_update(skip_locked=True).limit(1))
        if job is None:
            return False
        job.status = "RUNNING"
        job.started_at = datetime.now(timezone.utc)
        job_id = job.id
        mode = job.mode
        requested = dict(job.requested)
        profile_row = db.get(LabProfile, job.profile_id)
        profile = {"label": profile_row.label, "scenario": profile_row.scenario,
                   "lab_base_hz": profile_row.lab_base_hz, "settings": profile_row.settings,
                   "points": profile_row.points}
        db.commit()

    try:
        if mode == "software_synthetic":
            result = run_software_synthetic(profile, gate_ms=requested["gate_ms"])
        elif mode == "lab_hardware_simulation":
            result = hardware_runner(profile, dds_port=requested["dds_port"],
                counter_port=requested["counter_port"], gate_ms=requested["gate_ms"])
        else:
            raise ValueError("unsupported_lab_job_mode")
        status = "SUCCESS"
        error = None
    except HardwareRunError as exc:
        result = exc.partial
        status = "FAILED"
        error = str(exc)
    except Exception as exc:
        result = {"mode": mode, "raw_counts": [], "commands": [], "quality_flags": ["job_failed"]}
        status = "FAILED"
        error = str(exc)[:1000]
        logger.exception("Lab job %s failed", job_id)
    with session_factory() as db:
        job = db.get(LabJob, job_id)
        job.status = status
        job.result = result
        job.error = error
        job.finished_at = datetime.now(timezone.utc)
        db.commit()
    return True


def fail_interrupted_jobs(session_factory=SessionLocal) -> int:
    with session_factory() as db:
        jobs = db.scalars(select(LabJob).where(LabJob.status == "RUNNING")).all()
        for job in jobs:
            job.status = "FAILED"
            job.error = "Worker restarted during this run; hardware jobs are not replayed."
            job.finished_at = datetime.now(timezone.utc)
        db.commit()
        return len(jobs)


def main() -> None:
    if not DATABASE_URL.startswith("postgresql+psycopg://"):
        raise RuntimeError("The lab worker requires PostgreSQL to guarantee single-worker job ownership.")
    with engine.connect() as lock_connection:
        acquired = lock_connection.scalar(text("SELECT pg_try_advisory_lock(:id)"), {"id": _WORKER_LOCK_ID})
        if not acquired:
            raise RuntimeError("Another SSA lab worker already owns the worker lock.")
        fail_interrupted_jobs()
        logger.info("SSA lab worker started; prior interrupted jobs were failed, not replayed.")
        try:
            while True:
                if not process_one():
                    time.sleep(1)
        except KeyboardInterrupt:
            logger.info("SSA lab worker stopping")
        finally:
            lock_connection.execute(text("SELECT pg_advisory_unlock(:id)"), {"id": _WORKER_LOCK_ID})


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    main()

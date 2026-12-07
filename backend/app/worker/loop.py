from __future__ import annotations

import asyncio
import logging
import os
import socket

from sqlalchemy import text

from app.db.session import SessionLocal
from app.logging import configure_logging
from app.models import Experiment, Job, utcnow
from app.seed import seed_database
from app.worker.runner import run_experiment

logger = logging.getLogger(__name__)
WORKER_ID = f"{socket.gethostname()}:{os.getpid()}"


def claim_job(db) -> Job | None:
    dialect = db.bind.dialect.name if db.bind is not None else ""
    if dialect == "postgresql":
        row = db.execute(
            text(
                """
                SELECT id FROM jobs
                WHERE status = 'queued'
                ORDER BY created_at
                FOR UPDATE SKIP LOCKED
                LIMIT 1
                """
            )
        ).first()
        if row is None:
            db.rollback()
            return None
        job = db.get(Job, row[0])
    else:
        job = db.query(Job).filter(Job.status == "queued").order_by(Job.created_at).first()
        if job is None:
            return None
    job.status = "running"
    job.attempts += 1
    job.locked_at = utcnow()
    job.locked_by = WORKER_ID
    db.commit()
    db.refresh(job)
    return job


async def process_once() -> bool:
    db = SessionLocal()
    try:
        seed_database(db)
        job = claim_job(db)
        if job is None:
            return False
        try:
            await run_experiment(db, job.experiment_id)
            job.status = "completed"
            job.last_error = None
            db.commit()
        except Exception as exc:
            logger.exception("Job failed")
            job.status = "failed"
            job.last_error = str(exc)
            experiment = db.get(Experiment, job.experiment_id)
            if experiment is not None and experiment.status == "running":
                experiment.status = "failed"
                experiment.error_message = str(exc)
            db.commit()
        return True
    finally:
        db.close()


def requeue_stale_jobs(db) -> int:
    stale = db.query(Job).filter(Job.status == "running").all()
    for job in stale:
        job.status = "queued"
        job.locked_at = None
        job.locked_by = None
        experiment = db.get(Experiment, job.experiment_id)
        if experiment is not None and experiment.status == "running":
            experiment.status = "queued"
    db.commit()
    return len(stale)


async def run_forever(poll_seconds: float = 2.0) -> None:
    configure_logging()
    db = SessionLocal()
    try:
        recovered = requeue_stale_jobs(db)
    finally:
        db.close()
    logger.info("Worker started", extra={"worker_id": WORKER_ID, "requeued_jobs": recovered})
    while True:
        worked = await process_once()
        if not worked:
            await asyncio.sleep(poll_seconds)


def main() -> None:
    asyncio.run(run_forever())


if __name__ == "__main__":
    main()

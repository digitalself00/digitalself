import datetime
import json
import logging
import os
import uuid
from typing import Any, Dict, Optional
from sqlalchemy import select, text
from sqlalchemy.orm import Session

# Allow running from root or as package
from src.BE.db.connect import SessionLocal, engine
from src.BE.db.models import BackgroundJob

logger = logging.getLogger("broker")


class PostgresBroker:
    """
    PostgreSQL-backed message broker for asynchronous job processing.
    Uses 'background_jobs' table with atomic 'SELECT ... FOR UPDATE SKIP LOCKED'
    to guarantee safe, multi-worker concurrency without Redis or RabbitMQ.
    """

    @staticmethod
    def enqueue(
        task_name: str,
        payload: Dict[str, Any],
        scheduled_at: Optional[datetime.datetime] = None,
        db: Optional[Session] = None,
    ) -> str:
        """
        Enqueues a background job into the PostgreSQL queue table.
        """
        now = datetime.datetime.now(datetime.timezone.utc)
        sched_time = scheduled_at or now

        job_id = str(uuid.uuid4())
        payload_str = json.dumps(payload, default=str)

        close_session = False
        if db is None:
            db = SessionLocal()
            close_session = True

        try:
            job = BackgroundJob(
                id=job_id,
                task_name=task_name,
                payload=payload_str,
                status="pending",
                retry_count=0,
                max_retries=3,
                scheduled_at=sched_time,
                created_at=now,
                updated_at=now,
            )
            db.add(job)
            db.commit()
            logger.info(f"[Broker] Enqueued job {job_id} ({task_name})")
            return job_id
        except Exception as exc:
            db.rollback()
            logger.error(f"[Broker] Error enqueuing job: {exc}")
            raise
        finally:
            if close_session:
                db.close()

    @staticmethod
    def fetch_next_job(worker_id: str, db: Optional[Session] = None) -> Optional[Dict[str, Any]]:
        """
        Atomically claims the next pending background job.
        Uses FOR UPDATE SKIP LOCKED if supported (PostgreSQL).
        """
        close_session = False
        if db is None:
            db = SessionLocal()
            close_session = True

        now = datetime.datetime.now(datetime.timezone.utc)
        claimed_job_data = None

        try:
            # Check database dialect
            is_postgres = db.bind.dialect.name == "postgresql"

            if is_postgres:
                # PostgreSQL atomic claim with SKIP LOCKED
                stmt = (
                    select(BackgroundJob)
                    .where(
                        BackgroundJob.status == "pending",
                        BackgroundJob.scheduled_at <= now,
                    )
                    .order_by(BackgroundJob.scheduled_at.asc(), BackgroundJob.created_at.asc())
                    .with_for_update(skip_locked=True)
                    .limit(1)
                )
                job = db.execute(stmt).scalars().first()
            else:
                # Fallback dialect query
                job = (
                    db.query(BackgroundJob)
                    .filter(
                        BackgroundJob.status == "pending",
                        BackgroundJob.scheduled_at <= now,
                    )
                    .order_by(BackgroundJob.scheduled_at.asc(), BackgroundJob.created_at.asc())
                    .first()
                )

            if job:
                job.status = "processing"
                job.locked_at = now
                job.locked_by = worker_id
                job.updated_at = now
                db.commit()

                # Parse payload safely
                try:
                    payload = json.loads(job.payload)
                except Exception:
                    payload = {}

                claimed_job_data = {
                    "id": job.id,
                    "task_name": job.task_name,
                    "payload": payload,
                    "retry_count": job.retry_count,
                    "max_retries": job.max_retries,
                }
                logger.info(f"[Broker] Worker '{worker_id}' claimed job {job.id} ({job.task_name})")

        except Exception as exc:
            db.rollback()
            logger.error(f"[Broker] Error fetching next job: {exc}")
        finally:
            if close_session:
                db.close()

        return claimed_job_data

    @staticmethod
    def mark_completed(job_id: str, db: Optional[Session] = None):
        """Marks a job as successfully completed."""
        close_session = False
        if db is None:
            db = SessionLocal()
            close_session = True

        now = datetime.datetime.now(datetime.timezone.utc)
        try:
            job = db.query(BackgroundJob).filter(BackgroundJob.id == job_id).first()
            if job:
                job.status = "completed"
                job.error_message = None
                job.updated_at = now
                db.commit()
                logger.info(f"[Broker] Job {job_id} marked COMPLETED")
        except Exception as exc:
            db.rollback()
            logger.error(f"[Broker] Error marking job {job_id} completed: {exc}")
        finally:
            if close_session:
                db.close()

    @staticmethod
    def mark_failed(job_id: str, error_message: str, db: Optional[Session] = None):
        """
        Marks a job as failed, scheduling a retry with exponential backoff if retries remain.
        """
        close_session = False
        if db is None:
            db = SessionLocal()
            close_session = True

        now = datetime.datetime.now(datetime.timezone.utc)
        try:
            job = db.query(BackgroundJob).filter(BackgroundJob.id == job_id).first()
            if job:
                job.retry_count += 1
                job.error_message = str(error_message)[:2000]
                job.updated_at = now

                if job.retry_count < job.max_retries:
                    # Exponential backoff: 5s, 15s, 45s...
                    delay_seconds = 5 * (3 ** (job.retry_count - 1))
                    job.status = "pending"
                    job.scheduled_at = now + datetime.timedelta(seconds=delay_seconds)
                    job.locked_at = None
                    job.locked_by = None
                    logger.warning(
                        f"[Broker] Job {job_id} failed (attempt {job.retry_count}/{job.max_retries}). "
                        f"Re-scheduled in {delay_seconds}s. Error: {error_message}"
                    )
                else:
                    job.status = "failed"
                    logger.error(f"[Broker] Job {job_id} permanently FAILED after {job.max_retries} attempts. Error: {error_message}")

                db.commit()
        except Exception as exc:
            db.rollback()
            logger.error(f"[Broker] Error marking job {job_id} failed: {exc}")
        finally:
            if close_session:
                db.close()

    @staticmethod
    def requeue_stale_jobs(timeout_minutes: int = 10, db: Optional[Session] = None) -> int:
        """
        Finds jobs that got stuck in 'processing' state (e.g. if a worker crashed)
        and resets them back to 'pending'.
        """
        close_session = False
        if db is None:
            db = SessionLocal()
            close_session = True

        now = datetime.datetime.now(datetime.timezone.utc)
        cutoff = now - datetime.timedelta(minutes=timeout_minutes)
        requeued_count = 0

        try:
            stale_jobs = (
                db.query(BackgroundJob)
                .filter(
                    BackgroundJob.status == "processing",
                    BackgroundJob.locked_at < cutoff,
                )
                .all()
            )
            for job in stale_jobs:
                job.status = "pending"
                job.locked_at = None
                job.locked_by = None
                job.updated_at = now
                requeued_count += 1

            if requeued_count > 0:
                db.commit()
                logger.info(f"[Broker] Requeued {requeued_count} stale jobs.")
        except Exception as exc:
            db.rollback()
            logger.error(f"[Broker] Error requeueing stale jobs: {exc}")
        finally:
            if close_session:
                db.close()

        return requeued_count

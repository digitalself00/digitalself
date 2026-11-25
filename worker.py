import logging
import os
import signal
import sys
import time
import uuid

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] [Worker] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("worker")

# Ensure project modules are importable
from src.BE.db.connect import Base, SessionLocal, engine
from src.BE.db.vector_type import AdaptiveVector
from broker import PostgresBroker
from tasks import TASK_REGISTRY


class BackgroundWorker:
    def __init__(self, poll_interval: float = 2.0):
        self.worker_id = f"worker-{os.getpid()}-{uuid.uuid4().hex[:6]}"
        self.poll_interval = poll_interval
        self.is_running = True
        self.last_stale_check = time.time()

    def handle_signal(self, signum, frame):
        logger.info(f"Received termination signal ({signum}). Initiating graceful shutdown...")
        self.is_running = False

    def setup_database(self):
        """Ensures database connection, vector extension, and tables exist."""
        logger.info("Initializing database and verifying vector extension...")
        has_vector = AdaptiveVector.check_extension(engine)
        if has_vector:
            logger.info("PGVector native extension detected and active.")
        else:
            logger.info("PGVector running in compatible mode.")
        Base.metadata.create_all(bind=engine)
        logger.info("Database schemas verified.")

    def run(self):
        # Register signal handlers
        signal.signal(signal.SIGINT, self.handle_signal)
        signal.signal(signal.SIGTERM, self.handle_signal)

        self.setup_database()

        registered_tasks = list(TASK_REGISTRY.keys())
        logger.info(f"Worker '{self.worker_id}' started. Listening for tasks: {registered_tasks}")
        logger.info(f"Polling interval: {self.poll_interval}s. Press Ctrl+C to stop.")

        while self.is_running:
            try:
                # Periodic stale job recovery (every 60s)
                if time.time() - self.last_stale_check > 60:
                    PostgresBroker.requeue_stale_jobs(timeout_minutes=10)
                    self.last_stale_check = time.time()

                # Fetch next pending job from Postgres table
                job = PostgresBroker.fetch_next_job(self.worker_id)

                if job:
                    job_id = job["id"]
                    task_name = job["task_name"]
                    payload = job["payload"]

                    logger.info(f"--> Processing job {job_id} [{task_name}]")
                    handler = TASK_REGISTRY.get(task_name)

                    if not handler:
                        err = f"Unknown task name: '{task_name}'"
                        logger.error(err)
                        PostgresBroker.mark_failed(job_id, err)
                        continue

                    # Execute task handler
                    db = SessionLocal()
                    try:
                        start_t = time.time()
                        result = handler(payload, db)
                        duration = time.time() - start_t
                        PostgresBroker.mark_completed(job_id)
                        logger.info(f"<-- Job {job_id} finished in {duration:.2f}s: {result}")
                    except Exception as exc:
                        logger.exception(f"Job {job_id} failed with error: {exc}")
                        PostgresBroker.mark_failed(job_id, str(exc))
                    finally:
                        db.close()
                else:
                    # No pending job; idle sleep
                    time.sleep(self.poll_interval)

            except Exception as loop_exc:
                logger.error(f"Unexpected error in worker loop: {loop_exc}")
                time.sleep(self.poll_interval)

        logger.info(f"Worker '{self.worker_id}' has shut down gracefully.")


if __name__ == "__main__":
    poll_sec = float(os.getenv("WORKER_POLL_INTERVAL", "2.0"))
    worker = BackgroundWorker(poll_interval=poll_sec)
    worker.run()

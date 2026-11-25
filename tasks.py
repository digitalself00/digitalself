import datetime
import logging
from typing import Any, Callable, Dict
from sqlalchemy.orm import Session
from src.BE.db.connect import SessionLocal
from src.BE.db.models import Task, TaskEmbedding
from src.BE.utils.embedding_utils import combine_task_content, generate_embedding
from broker import PostgresBroker

logger = logging.getLogger("tasks")

# Registry of available background tasks
TASK_REGISTRY: Dict[str, Callable[[Dict[str, Any], Session], Any]] = {}


def register_task(name: str):
    """Decorator to register a background task handler."""
    def decorator(fn: Callable[[Dict[str, Any], Session], Any]):
        TASK_REGISTRY[name] = fn
        return fn
    return decorator


@register_task("generate_task_embedding")
def handle_generate_task_embedding(payload: Dict[str, Any], db: Session) -> Dict[str, Any]:
    """
    Background task to generate and store PGVector embedding for a task.
    Combines task fields into rich text, calls OpenAI text-embedding-3-small,
    and upserts into the task_embeddings table.
    """
    task_id = payload.get("task_id")
    if not task_id:
        raise ValueError("Missing 'task_id' in payload")

    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        logger.warning(f"[Tasks] Task {task_id} not found in DB (might have been deleted). Skipping embedding.")
        return {"status": "skipped", "reason": "Task not found"}

    # 1. Combine all task fields into rich content
    content = combine_task_content(task)
    logger.info(f"[Tasks] Generating embedding for task {task_id}: '{task.title}'")

    # 2. Call OpenAI model for embedding (1536 dims)
    embedding = generate_embedding(content, model="text-embedding-3-small")

    # 3. Upsert into task_embeddings table
    now = datetime.datetime.now(datetime.timezone.utc)
    existing_record = db.query(TaskEmbedding).filter(TaskEmbedding.taskid == task.id).first()

    if existing_record:
        existing_record.content = content
        existing_record.embedding = embedding
        existing_record.updated_at = now
        logger.info(f"[Tasks] Updated existing embedding for task {task_id}")
    else:
        new_record = TaskEmbedding(
            taskid=task.id,
            content=content,
            embedding=embedding,
            created_at=now,
            updated_at=now,
        )
        db.add(new_record)
        logger.info(f"[Tasks] Created new embedding record for task {task_id}")

    db.commit()
    return {"status": "success", "task_id": task_id, "content_length": len(content)}


def enqueue_task_embedding(task_id: str, db: Session = None) -> str:
    """Helper to enqueue an embedding generation job."""
    return PostgresBroker.enqueue(
        task_name="generate_task_embedding",
        payload={"task_id": task_id},
        db=db,
    )

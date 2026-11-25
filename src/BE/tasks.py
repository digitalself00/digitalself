# Re-export background tasks for internal package use
from tasks import (
    TASK_REGISTRY,
    enqueue_task_embedding,
    handle_generate_task_embedding,
    register_task,
)

__all__ = [
    "TASK_REGISTRY",
    "register_task",
    "handle_generate_task_embedding",
    "enqueue_task_embedding",
]

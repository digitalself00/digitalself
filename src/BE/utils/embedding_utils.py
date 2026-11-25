import logging
import math
from typing import Any, Dict, List, Optional
from openai import OpenAI
from src.BE.constant.config import settings

logger = logging.getLogger(__name__)

# Initialize OpenAI client lazily
_client: Optional[OpenAI] = None


def get_openai_client() -> OpenAI:
    global _client
    if _client is None:
        api_key = settings.OPENAI_API_KEY.strip()
        if not api_key:
            logger.warning("[EmbeddingUtils] OPENAI_API_KEY is empty. Real embedding calls may fail.")
        _client = OpenAI(api_key=api_key or "sk-dummy")
    return _client


def combine_task_content(task: Any) -> str:
    """
    Combines all fields of a task (title, description, task_date, start_time,
    end_time, priority, status, location_or_tag) into a single textual representation
    ideal for vector embedding.
    """
    parts = []

    # Title
    title = getattr(task, "title", None) or (task.get("title") if isinstance(task, dict) else "")
    if title:
        parts.append(f"Title: {title}")

    # Description
    desc = getattr(task, "description", None) or (task.get("description") if isinstance(task, dict) else "")
    if desc:
        parts.append(f"Description: {desc}")

    # Date
    task_date = getattr(task, "task_date", None) or (task.get("task_date") if isinstance(task, dict) else None)
    if task_date:
        date_str = task_date.isoformat() if hasattr(task_date, "isoformat") else str(task_date)
        parts.append(f"Date: {date_str}")

    # Start and End Time
    start_time = getattr(task, "start_time", None) or (task.get("start_time") if isinstance(task, dict) else "")
    if start_time:
        parts.append(f"Start Time: {start_time}")

    end_time = getattr(task, "end_time", None) or (task.get("end_time") if isinstance(task, dict) else "")
    if end_time:
        parts.append(f"End Time: {end_time}")

    # Priority
    priority = getattr(task, "priority", None) or (task.get("priority") if isinstance(task, dict) else "")
    if priority:
        parts.append(f"Priority: {priority}")

    # Status
    task_status = getattr(task, "status", None) or (task.get("status") if isinstance(task, dict) else "")
    if task_status:
        parts.append(f"Status: {task_status}")

    # Location or Tag
    tag = getattr(task, "location_or_tag", None) or (task.get("location_or_tag") if isinstance(task, dict) else "")
    if tag:
        parts.append(f"Tag/Location: {tag}")

    return " | ".join(parts)


def generate_embedding(text: str, model: str = "text-embedding-3-small") -> List[float]:
    """
    Generates a 1536-dimensional embedding for the given text using OpenAI.
    """
    cleaned = text.strip().replace("\n", " ")
    if not cleaned:
        cleaned = "Empty task"

    client = get_openai_client()
    try:
        response = client.embeddings.create(
            input=cleaned,
            model=model,
        )
        return response.data[0].embedding
    except Exception as exc:
        logger.error(f"[EmbeddingUtils] Failed to generate embedding with OpenAI: {exc}")
        raise


def cosine_distance_py(vec1: List[float], vec2: List[float]) -> float:
    """
    Calculates cosine distance = 1 - cosine_similarity.
    Used for in-memory or fallback ranking when PGVector native <=> is unavailable.
    """
    if not vec1 or not vec2 or len(vec1) != len(vec2):
        return 1.0

    dot = sum(a * b for a, b in zip(vec1, vec2))
    norm_a = math.sqrt(sum(a * a for a in vec1))
    norm_b = math.sqrt(sum(b * b for b in vec2))

    if norm_a == 0.0 or norm_b == 0.0:
        return 1.0

    similarity = dot / (norm_a * norm_b)
    # Cosine distance ranges between 0.0 (identical) and 2.0 (opposite)
    return max(0.0, min(2.0, 1.0 - similarity))

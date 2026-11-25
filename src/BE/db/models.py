import datetime
import uuid
from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import relationship, synonym
from src.BE.db.connect import Base
from src.BE.db.vector_type import AdaptiveVector


def generate_uuid() -> str:
    return str(uuid.uuid4())


def get_utc_now() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


class User(Base):
    __tablename__ = "users"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    full_name = Column(String(120), nullable=False)
    email = Column(String(255), unique=True, index=True, nullable=False)
    hashed_password = Column(String(255), nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=get_utc_now, nullable=False)
    updated_at = Column(
        DateTime(timezone=True),
        default=get_utc_now,
        onupdate=get_utc_now,
        nullable=False,
    )

    # Relationships
    tasks = relationship("Task", back_populates="user", cascade="all, delete-orphan")


class Task(Base):
    __tablename__ = "tasks"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(255), nullable=False, index=True)
    description = Column(Text, nullable=True)
    task_date = Column(Date, default=datetime.date.today, nullable=False, index=True)
    start_time = Column(String(30), nullable=True)   # e.g., "09:00 AM"
    end_time = Column(String(30), nullable=True)     # e.g., "10:30 AM"
    priority = Column(String(20), default="Medium", nullable=False)  # "Low", "Medium", "High"
    status = Column(String(20), default="pending", nullable=False)   # "pending", "completed"
    reminder_minutes = Column(Integer, default=10, nullable=True)
    location_or_tag = Column(String(100), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=get_utc_now, nullable=False)
    updated_at = Column(
        DateTime(timezone=True),
        default=get_utc_now,
        onupdate=get_utc_now,
        nullable=False,
    )

    # Relationships
    user = relationship("User", back_populates="tasks")
    embedding_record = relationship("TaskEmbedding", back_populates="task", uselist=False, cascade="all, delete-orphan")


class TaskEmbedding(Base):
    """
    Table storing task embeddings.
    Columns: taskid, content, embedding.
    Uses PGVector (AdaptiveVector) for high-performance vector search.
    """
    __tablename__ = "task_embeddings"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    taskid = Column(String(36), ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    content = Column(Text, nullable=False)
    embedding = Column(AdaptiveVector(1536), nullable=False)
    created_at = Column(DateTime(timezone=True), default=get_utc_now, nullable=False)
    updated_at = Column(
        DateTime(timezone=True),
        default=get_utc_now,
        onupdate=get_utc_now,
        nullable=False,
    )

    # Alias task_id to taskid for convenience
    task_id = synonym("taskid")

    # Relationships
    task = relationship("Task", back_populates="embedding_record")


class BackgroundJob(Base):
    """
    Table used by the PostgreSQL Broker for reliable background task management.
    Supports atomic job claiming via SELECT ... FOR UPDATE SKIP LOCKED.
    """
    __tablename__ = "background_jobs"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    task_name = Column(String(100), nullable=False, index=True)
    payload = Column(Text, nullable=False)  # JSON-encoded payload
    status = Column(String(20), default="pending", nullable=False, index=True)  # pending, processing, completed, failed
    retry_count = Column(Integer, default=0, nullable=False)
    max_retries = Column(Integer, default=3, nullable=False)
    error_message = Column(Text, nullable=True)
    scheduled_at = Column(DateTime(timezone=True), default=get_utc_now, nullable=False, index=True)
    locked_at = Column(DateTime(timezone=True), nullable=True)
    locked_by = Column(String(100), nullable=True)
    created_at = Column(DateTime(timezone=True), default=get_utc_now, nullable=False)
    updated_at = Column(
        DateTime(timezone=True),
        default=get_utc_now,
        onupdate=get_utc_now,
        nullable=False,
    )

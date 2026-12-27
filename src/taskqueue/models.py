from datetime import UTC, datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class TaskStatus(StrEnum):
    """состояния задачи"""

    PENDING = "pending"
    RUNNING = "running"
    DONE = "done"
    DEAD = "dead"


class TaskCreate(BaseModel):
    """Данные от сервиса, который отправил текст."""

    model_config = ConfigDict(str_strip_whitespace=True)
    payload: str = Field(min_length=1)
    priority: int = Field(default=3, ge=1, le=5)


class Task(BaseModel):
    """задача в очереди"""

    id: int
    payload: str
    priority: int
    status: TaskStatus = TaskStatus.PENDING
    attempts: int = 0
    last_error: str | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

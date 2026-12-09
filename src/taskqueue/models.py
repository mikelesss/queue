from datetime import UTC, datetime
from enum import StrEnum

from pydantic import BaseModel, Field


class TaskStatus(StrEnum):
    """состояния задачи"""

    PENDING = "pending"
    RUNNING = "running"
    DONE = "done"
    DEAD = "dead"


class TaskCreate(BaseModel):
    """данные, которые приходят от пользователя"""

    payload: str
    priority: int = Field(default=3, ge=1, le=5)


class Task(BaseModel):
    """задача в очереди"""

    id: int
    payload: str
    priority: int
    status: TaskStatus = TaskStatus.PENDING
    attempts: int = 0
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

from typing import Protocol

from src.taskqueue.models import Task


class TaskRepository(Protocol):
    """Контракт хранилища задач."""

    def create(self, payload: str, priority: int, kind: str = "text") -> Task: ...

    def get(self, task_id: int) -> Task | None: ...

    def list_all(self) -> list[Task]: ...

    def save(self, task: Task) -> None: ...

    def delete(self, task_id: int) -> bool: ...

    def clear(self) -> int: ...


class InMemoryTaskRepository:
    """Хранилище задач в памяти (пригодится для тестов)."""

    def __init__(self) -> None:
        self._tasks: dict[int, Task] = {}
        self._next_id = 1

    def create(self, payload: str, priority: int, kind: str = "text") -> Task:
        task = Task(id=self._next_id, payload=payload, priority=priority, kind=kind)
        self._next_id += 1
        self._tasks[task.id] = task
        return task

    def get(self, task_id: int) -> Task | None:
        return self._tasks.get(task_id)

    def list_all(self) -> list[Task]:
        return list(self._tasks.values())

    def save(self, task: Task) -> None:
        self._tasks[task.id] = task

    def delete(self, task_id: int) -> bool:
        return self._tasks.pop(task_id, None) is not None

    def clear(self) -> int:
        count = len(self._tasks)
        self._tasks.clear()
        return count

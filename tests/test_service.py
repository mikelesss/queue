import logging
from unittest.mock import Mock

import pytest

from src.taskqueue.models import Task, TaskCreate, TaskStatus
from src.taskqueue.repository import InMemoryTaskRepository, TaskRepository
from src.taskqueue.service import QueueEmptyError, TaskNotFoundError, TaskService


@pytest.fixture
def service() -> TaskService:
    return TaskService(InMemoryTaskRepository(), max_attempts=3)


def add(service: TaskService, payload: str, priority: int) -> Task:
    return service.create(TaskCreate(payload=payload, priority=priority))


def test_take_next_returns_highest_priority(service: TaskService) -> None:
    add(service, "a", 3)
    add(service, "b", 1)
    add(service, "c", 5)

    task = service.take_next()

    assert task.priority == 1
    assert task.status == TaskStatus.RUNNING


def test_take_next_skips_running_tasks(service: TaskService) -> None:
    add(service, "a", 1)
    add(service, "b", 2)

    first = service.take_next()
    second = service.take_next()

    assert (first.priority, second.priority) == (1, 2)


def test_take_next_on_empty_queue_raises(service: TaskService) -> None:
    with pytest.raises(QueueEmptyError):
        service.take_next()


def test_complete_marks_task_done(service: TaskService) -> None:
    task = add(service, "a", 1)

    service.take_next()
    result = service.complete(task.id, "готово")

    assert result.status == TaskStatus.DONE
    assert result.result == "готово"


def test_fail_returns_task_to_queue_before_limit(service: TaskService) -> None:
    task = add(service, "a", 1)

    service.take_next()
    result = service.fail(task.id)

    assert result.status == TaskStatus.PENDING
    assert result.attempts == 1


def test_fail_moves_task_to_dlq_after_limit(service: TaskService) -> None:
    task = add(service, "a", 1)

    for _ in range(3):
        service.take_next()
        service.fail(task.id)

    assert service.dead_letters()[0].id == task.id
    assert service.dead_letters()[0].status == TaskStatus.DEAD


@pytest.mark.parametrize("action", ["complete", "fail"])
def test_unknown_task_raises(service: TaskService, action: str) -> None:
    with pytest.raises(TaskNotFoundError, match="999"):
        getattr(service, action)(999)


def test_stats_counts_tasks_by_status(service: TaskService) -> None:
    add(service, "a", 1)
    add(service, "b", 2)
    service.take_next()

    assert service.stats() == {"pending": 1, "running": 1, "done": 0, "dead": 0}


def test_dead_letter_writes_warning_to_log(
    service: TaskService, caplog: pytest.LogCaptureFixture
) -> None:
    task = add(service, "a", 1)

    with caplog.at_level(logging.WARNING):
        for _ in range(3):
            service.take_next()
            service.fail(task.id)

    assert "DLQ" in caplog.text


def test_fail_saves_task_in_repository() -> None:
    task = Task(id=1, payload="a", priority=1, status=TaskStatus.RUNNING)
    repo = Mock(spec=TaskRepository)
    repo.get.return_value = task

    TaskService(repo).fail(1)

    repo.save.assert_called_once_with(task)


def test_delete_removes_running_task() -> None:
    service = TaskService(InMemoryTaskRepository())
    service.create(TaskCreate(payload="a", priority=1))
    service.take_next()

    service.delete(1)

    assert service.list_tasks() == []


def test_delete_missing_task_raises() -> None:
    service = TaskService(InMemoryTaskRepository())
    with pytest.raises(TaskNotFoundError):
        service.delete(42)


def test_ids_are_not_reused_after_delete() -> None:
    service = TaskService(InMemoryTaskRepository())
    first = service.create(TaskCreate(payload="a", priority=1))
    service.delete(first.id)
    second = service.create(TaskCreate(payload="b", priority=1))
    assert second.id != first.id


def test_fifo(service: TaskService) -> None:
    first = add(service, "раньше", 2)
    add(service, "позже", 2)
    assert service.take_next().id == first.id

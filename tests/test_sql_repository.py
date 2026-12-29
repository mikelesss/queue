from pathlib import Path

import pytest

from src.taskqueue.models import TaskStatus
from src.taskqueue.sql_repository import SqlTaskRepository


@pytest.fixture
def db_url(tmp_path: Path) -> str:
    return f"sqlite:///{(tmp_path / 'test.db').as_posix()}"


def test_create_assigns_id_and_defaults(db_url: str) -> None:
    repo = SqlTaskRepository(db_url)

    task = repo.create("a", 2)

    assert task.id == 1
    assert task.status == TaskStatus.PENDING
    assert task.attempts == 0
    assert task.kind == "text"
    assert task.result is None


def test_get_missing_task_returns_none(db_url: str) -> None:
    assert SqlTaskRepository(db_url).get(42) is None


def test_list_all_returns_tasks_in_creation_order(db_url: str) -> None:
    repo = SqlTaskRepository(db_url)
    repo.create("a", 3)
    repo.create("b", 1)

    assert [t.payload for t in repo.list_all()] == ["a", "b"]


def test_save_persists_changes(db_url: str) -> None:
    repo = SqlTaskRepository(db_url)
    task = repo.create("a", 1, "image")
    task.status = TaskStatus.DEAD
    task.attempts = 3
    task.result = "готово"

    repo.save(task)

    saved = repo.get(task.id)
    assert saved is not None
    assert (saved.status, saved.attempts) == (TaskStatus.DEAD, 3)
    assert (saved.kind, saved.result) == ("image", "готово")


def test_data_survives_new_repository_instance(db_url: str) -> None:
    SqlTaskRepository(db_url).create("a", 1)

    tasks = SqlTaskRepository(db_url).list_all()

    assert len(tasks) == 1


def test_save_unknown_task_raises(db_url: str) -> None:
    repo = SqlTaskRepository(db_url)
    task = repo.create("a", 1)
    task.id = 999

    with pytest.raises(LookupError):
        repo.save(task)


def test_delete_and_clear(db_url: str) -> None:
    repo = SqlTaskRepository(db_url)
    task = repo.create("первая", 3)
    repo.create("вторая", 1)
    assert repo.delete(task.id)
    assert not repo.delete(task.id)
    assert repo.clear() == 1
    assert repo.list_all() == []


def test_old_database_keeps_tasks(db_url: str) -> None:
    from sqlalchemy import create_engine

    engine = create_engine(db_url)
    with engine.begin() as connection:
        connection.exec_driver_sql(
            "CREATE TABLE tasks (id INTEGER PRIMARY KEY, payload TEXT,priority INTEGER,"
            "status TEXT, attempts INTEGER, created_at DATETIME)"
        )
        connection.exec_driver_sql(
            "INSERT INTO tasks VALUES (1, 'a', 2, 'pending', 0, '2026-01-01 10:00:00')"
        )
    engine.dispose()
    repo = SqlTaskRepository(db_url)
    task = repo.list_all()[0]
    assert task.payload == "a"
    assert task.kind == "text"
    assert task.last_error is None
    assert task.result is None
    task.last_error = "сбой"
    task.result = "старый"
    repo.save(task)
    saved = SqlTaskRepository(db_url).list_all()[0]
    assert (saved.last_error, saved.result) == ("сбой", "старый")

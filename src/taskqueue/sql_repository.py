from datetime import UTC, datetime

from sqlalchemy import DateTime, String, create_engine, inspect, select
from sqlalchemy import delete as sql_delete
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker
from sqlalchemy.pool import NullPool

from src.taskqueue.models import Task, TaskStatus


class Base(DeclarativeBase):
    """Базовый класс для таблиц."""


class TaskRow(Base):
    """Строка таблицы tasks."""

    __tablename__ = "tasks"

    id: Mapped[int] = mapped_column(primary_key=True)
    payload: Mapped[str] = mapped_column(String)
    priority: Mapped[int]
    kind: Mapped[str] = mapped_column(String, default="text")
    status: Mapped[str] = mapped_column(String)
    last_error: Mapped[str | None]
    result: Mapped[str | None]
    attempts: Mapped[int] = mapped_column(default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


def _to_task(row: TaskRow) -> Task:
    """Превратить строку из базы в модель задачи."""
    return Task(
        id=row.id,
        payload=row.payload,
        priority=row.priority,
        kind=row.kind,
        status=TaskStatus(row.status),
        attempts=row.attempts,
        last_error=row.last_error,
        result=row.result,
        created_at=row.created_at.replace(tzinfo=UTC),
    )


class SqlTaskRepository:
    """Хранилище задач в базе данных через SQLAlchemy."""

    def __init__(self, url: str = "sqlite:///tasks.db") -> None:
        engine = create_engine(url, poolclass=NullPool)
        Base.metadata.create_all(engine)
        # Старые базы не знают новых полей. Сохраняем существующие задачи.
        columns = {column["name"] for column in inspect(engine).get_columns("tasks")}
        with engine.begin() as connection:
            if "last_error" not in columns:
                connection.exec_driver_sql(
                    "ALTER TABLE tasks ADD COLUMN last_error TEXT"
                )
            if "kind" not in columns:
                connection.exec_driver_sql(
                    "ALTER TABLE tasks ADD COLUMN kind TEXT NOT NULL DEFAULT 'text'"
                )
            if "result" not in columns:
                connection.exec_driver_sql("ALTER TABLE tasks ADD COLUMN result TEXT")
        self._sessions = sessionmaker(engine, expire_on_commit=False)

    def create(self, payload: str, priority: int, kind: str = "text") -> Task:
        with self._sessions.begin() as session:
            row = TaskRow(
                payload=payload,
                priority=priority,
                kind=kind,
                status=TaskStatus.PENDING.value,
                attempts=0,
                created_at=datetime.now(UTC),
            )
            session.add(row)
            session.flush()
            return _to_task(row)

    def get(self, task_id: int) -> Task | None:
        with self._sessions() as session:
            row = session.get(TaskRow, task_id)
            return _to_task(row) if row is not None else None

    def list_all(self) -> list[Task]:
        with self._sessions() as session:
            rows = session.scalars(select(TaskRow).order_by(TaskRow.id)).all()
            return [_to_task(row) for row in rows]

    def save(self, task: Task) -> None:
        with self._sessions.begin() as session:
            row = session.get(TaskRow, task.id)
            if row is None:
                raise LookupError(f"Задача {task.id} не найдена")
            row.status = task.status.value
            row.attempts = task.attempts
            row.last_error = task.last_error
            row.kind = task.kind
            row.result = task.result

    def delete(self, task_id: int) -> bool:
        with self._sessions.begin() as session:
            row = session.get(TaskRow, task_id)
            if row is None:
                return False
            session.delete(row)
            return True

    def clear(self) -> int:
        with self._sessions.begin() as session:
            count = len(session.scalars(select(TaskRow.id)).all())
            session.execute(sql_delete(TaskRow))
            return count

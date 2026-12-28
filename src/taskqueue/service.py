import logging

from src.taskqueue.models import Task, TaskCreate, TaskStatus
from src.taskqueue.repository import TaskRepository

logger = logging.getLogger(__name__)


class TaskNotFoundError(Exception):
    """Задача с таким id не найдена."""

    def __init__(self, task_id: int) -> None:
        super().__init__(f"Задача {task_id} не найдена")
        self.task_id = task_id


class QueueEmptyError(Exception):
    """В очереди нет ожидающих задач."""

    def __init__(self) -> None:
        super().__init__("Очередь пуста")


class InvalidStatusError(Exception):
    """Результат можно записать только для задачи в работе."""


class TaskService:
    """Правила работы очереди: приоритеты, повторы, DLQ."""

    def __init__(self, repo: TaskRepository, max_attempts: int = 3) -> None:
        self._repo = repo
        self._max_attempts = max_attempts

    def create(self, data: TaskCreate) -> Task:
        """Создать задачу и сохранить её."""
        task = self._repo.create(data.payload, data.priority)
        logger.info("Создана задача %s с приоритетом %s", task.id, task.priority)
        return task

    def start_upload(self, key: str) -> Task:
        """Начать обработку с проверки исходного файла."""
        return self.create(TaskCreate(payload=f"photo:{key}:check", priority=1))

    def _after_photo_step(self, task: Task) -> None:
        """Создать только те подзадачи, для которых готовы входные данные."""
        _, key, step = task.payload.split(":")
        prefix = f"photo:{key}:"
        if step == "check":
            # Сначала добавляем менее срочную задачу, чтобы показать приоритет.
            self.create(TaskCreate(payload=prefix + "info", priority=3))
            self.create(TaskCreate(payload=prefix + "store", priority=2))
        elif step in {"store", "info"}:
            done = {t.payload for t in self.list_tasks() if t.status == TaskStatus.DONE}
            if {prefix + "store", prefix + "info"} <= done:
                self.create(TaskCreate(payload=prefix + "publish", priority=1))

    def list_tasks(self) -> list[Task]:
        """Вернуть все задачи."""
        return self._repo.list_all()

    def take_next(self) -> Task:
        """Взять самую важную ожидающую задачу."""
        pending = [t for t in self._repo.list_all() if t.status == TaskStatus.PENDING]
        if not pending:
            raise QueueEmptyError
        task = min(pending, key=lambda t: (t.priority, t.created_at, t.id))
        task.status = TaskStatus.RUNNING
        self._repo.save(task)
        logger.info("Задача %s взята в работу", task.id)
        return task

    def complete(self, task_id: int) -> Task:
        """Отметить задачу выполненной."""
        task = self._running(task_id)
        task.status = TaskStatus.DONE
        self._repo.save(task)
        if task.payload.startswith("photo:"):
            self._after_photo_step(task)
        logger.info("Задача %s выполнена", task.id)
        return task

    def fail(self, task_id: int, reason: str = "Ошибка обработки") -> Task:
        """Задача упала: повторить или отправить в DLQ."""
        task = self._running(task_id)
        task.attempts += 1
        task.last_error = reason
        if task.attempts >= self._max_attempts:
            task.status = TaskStatus.DEAD
            logger.warning(
                "Задача %s отправлена в DLQ после %s попыток",
                task.id,
                task.attempts,
            )
        else:
            task.status = TaskStatus.PENDING
            logger.info(
                "Задача %s вернулась в очередь, попытка %s из %s",
                task.id,
                task.attempts,
                self._max_attempts,
            )
        self._repo.save(task)
        return task

    def dead_letters(self) -> list[Task]:
        """Вернуть задачи из dead-letter-очереди."""
        return [t for t in self._repo.list_all() if t.status == TaskStatus.DEAD]

    def delete(self, task_id: int) -> None:
        """Удалить задачу в любом статусе."""
        if not self._repo.delete(task_id):
            raise TaskNotFoundError(task_id)
        logger.info("Задача %s удалена", task_id)

    def clear(self) -> int:
        """Удалить все задачи и вернуть их число."""
        count = self._repo.clear()
        logger.warning("Очередь очищена, удалено задач: %s", count)
        return count

    def stats(self) -> dict[str, int]:
        """Посчитать задачи по статусам."""
        tasks = self._repo.list_all()
        return {
            status.value: sum(1 for t in tasks if t.status == status)
            for status in TaskStatus
        }

    def _running(self, task_id: int) -> Task:
        task = self._repo.get(task_id)
        if task is None:
            raise TaskNotFoundError(task_id)
        if task.status != TaskStatus.RUNNING:
            raise InvalidStatusError("Сначала возьмите задачу в работу")
        return task

import os
from functools import lru_cache
from typing import Annotated

from fastapi import Body, Depends, FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse

from src.taskqueue.dashboard import render_dashboard
from src.taskqueue.logging_config import setup_logging
from src.taskqueue.models import Task, TaskCreate
from src.taskqueue.photos import PHOTOS, receive_photo
from src.taskqueue.service import (
    InvalidStatusError,
    QueueEmptyError,
    TaskNotFoundError,
    TaskService,
)
from src.taskqueue.sql_repository import SqlTaskRepository

setup_logging()

app = FastAPI(title="Task Queue")


@app.exception_handler(InvalidStatusError)
async def handle_conflict(request: Request, exc: InvalidStatusError) -> JSONResponse:
    """Вернуть 409 при повторной отправке результата."""
    return JSONResponse(status_code=409, content={"detail": str(exc)})


@app.exception_handler(TaskNotFoundError)
async def handle_not_found(request: Request, exc: TaskNotFoundError) -> JSONResponse:
    """Задача не найдена: ответ 404."""
    return JSONResponse(status_code=404, content={"detail": str(exc)})


@app.exception_handler(QueueEmptyError)
async def handle_queue_empty(request: Request, exc: QueueEmptyError) -> JSONResponse:
    """Очередь пуста: ответ 404."""
    return JSONResponse(status_code=404, content={"detail": str(exc)})


@lru_cache
def get_service() -> TaskService:
    """Создаёт один общий сервис на всё приложение."""
    url = os.getenv("QUEUE_DB", "sqlite:///tasks.db")
    return TaskService(SqlTaskRepository(url))


Service = Annotated[TaskService, Depends(get_service)]


@app.get("/health")
def health() -> dict[str, str]:
    """Проверка, что сервис работает."""
    return {"status": "ok"}


@app.post("/tasks")
def create_task(data: TaskCreate, service: Service) -> Task:
    """Добавить задачу в очередь."""
    if data.payload.startswith("photo:"):
        raise HTTPException(422, "Для фото используйте /uploads")
    return service.create(data)


@app.get("/tasks")
def list_tasks(service: Service) -> list[Task]:
    """Показать все задачи."""
    return service.list_tasks()


@app.post("/tasks/next")
def take_next(service: Service) -> Task:
    """Взять самую важную ожидающую задачу."""
    return service.take_next()


@app.post("/tasks/{task_id}/complete")
def complete_task(task_id: int, service: Service) -> Task:
    """Отметить задачу выполненной."""
    return service.complete(task_id)


@app.post("/tasks/{task_id}/fail")
def fail_task(
    task_id: int,
    service: Service,
    reason: Annotated[
        str, Body(embed=True, min_length=1, max_length=200)
    ] = "Ошибка обработки",
) -> Task:
    """Задача упала: повторить или отправить в DLQ."""
    return service.fail(task_id, reason)


@app.delete("/tasks/{task_id}", status_code=204)
def delete_task(task_id: int, service: Service) -> None:
    """Удалить задачу в любом статусе."""
    service.delete(task_id)


@app.delete("/tasks")
def clear_tasks(service: Service) -> dict[str, int]:
    """Удалить все задачи."""
    return {"deleted": service.clear()}


@app.get("/dlq")
def list_dead(service: Service) -> list[Task]:
    """Показать задачи в dead-letter-очереди."""
    return service.dead_letters()


@app.get("/stats")
def get_stats(service: Service) -> dict[str, int]:
    """Число задач по статусам."""
    return service.stats()


@app.get("/dashboard", response_class=HTMLResponse)
def dashboard(service: Service) -> str:
    """Страница с состоянием очереди."""
    return render_dashboard(service.list_tasks())


@app.post("/uploads", status_code=202)
def upload_photo(
    content: Annotated[bytes, Body(media_type="application/octet-stream")],
    service: Service,
) -> Task:
    """Принять одну фотографию и поставить проверку в очередь."""
    if len(content) > 10 * 1024 * 1024:
        raise HTTPException(413, "Максимальный размер файла 10 МБ")
    return service.start_upload(receive_photo(content))


@app.get("/feed")
def feed(service: Service) -> list[dict[str, object]]:
    """Показать записи локальной ленты после подтверждения публикации."""
    import json

    posts = []
    for task in service.list_tasks():
        if (
            task.status == "done"
            and task.payload.endswith(":publish")
            and task.payload.startswith("photo:")
        ):
            key = task.payload.split(":")[1]
            path = PHOTOS / key / "post.json"
            if path.is_file():
                posts.append(json.loads(path.read_text(encoding="utf8")))
    return posts

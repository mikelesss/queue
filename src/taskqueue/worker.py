"""Обработчик текстов и фотографий. Запускается отдельно от API."""

import logging
import os
import time

import httpx
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import ConsoleSpanExporter, SimpleSpanProcessor
from PIL import Image, UnidentifiedImageError

from src.taskqueue.models import Task
from src.taskqueue.photos import process_photo

logger = logging.getLogger(__name__)
provider = TracerProvider()
tracer = provider.get_tracer(__name__)


def process_one(client: httpx.Client) -> bool:
    """Обработать одну задачу.

    Args:
        client: Клиент с адресом сервера очереди.

    Returns:
        False, если в очереди нет ожидающих задач.

    Raises:
        httpx.HTTPError: Сервер недоступен или отклонил запрос.
    """
    response = client.post("/tasks/next")
    if response.status_code == 404:
        return False

    task = Task.model_validate(response.raise_for_status().json())
    with tracer.start_as_current_span("process_task") as span:
        span.set_attribute("task.id", task.id)
        span.set_attribute("task.attempt", task.attempts + 1)
        time.sleep(2)  # Чтобы на доске был виден этап «В работе».
        try:
            if task.payload.startswith("photo:"):
                process_photo(task.payload)
                logger.info("Выполнен шаг %s", task.payload)
            elif task.payload == "!error":
                raise ValueError("Тестовый сбой при обработке !error")
            else:
                logger.info("Задача %s: слов %s", task.id, len(task.payload.split()))
        except UnidentifiedImageError:
            reason = "Не удалось прочитать JPEG или PNG"
        except (OSError, SyntaxError, Image.DecompressionBombError):
            reason = "Ошибка чтения или записи фотографии"
        except ValueError as error:
            reason = str(error)
        else:
            reason = ""

        if reason:
            logger.warning("Задача %s: %s", task.id, reason)
            result = client.post(f"/tasks/{task.id}/fail", json={"reason": reason})
        else:
            result = client.post(f"/tasks/{task.id}/complete")
        result.raise_for_status()
        span.set_attribute("task.status", result.json()["status"])
    return True


def main() -> None:
    """Проверять очередь до остановки через Ctrl+C."""
    logging.basicConfig(level=logging.INFO)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    if os.getenv("SHOW_TRACES") == "1":
        provider.add_span_processor(SimpleSpanProcessor(ConsoleSpanExporter()))
    with httpx.Client(base_url="http://127.0.0.1:8000") as client:
        while True:
            try:
                if not process_one(client):
                    time.sleep(1)
            except httpx.HTTPError as error:
                logger.warning("Ошибка запроса: %s", error)
                time.sleep(2)


if __name__ == "__main__":
    main()

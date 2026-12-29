"""Демонстрационный обработчик: берёт задачи через HTTP и сообщает результат."""

import logging
import os
import time

import httpx
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import ConsoleSpanExporter, SimpleSpanProcessor
from pydantic import BaseModel

logger = logging.getLogger(__name__)
provider = TracerProvider()
tracer = provider.get_tracer(__name__)
API_URL = os.getenv("QUEUE_API", "http://127.0.0.1:8000")
DELAY_SECONDS = 2


class DemoTask(BaseModel):
    """Поля задачи, нужные демо-обработчику."""

    id: int
    payload: str
    kind: str = "text"
    attempts: int = 0


class DemoHandlerError(Exception):
    """Симулированный сбой демо-обработчика."""


def _process_text(task: DemoTask) -> str:
    """Посчитать слова; текст !error имитирует постоянную ошибку."""
    if task.payload == "!error":
        raise DemoHandlerError("Тестовый сбой при обработке !error")
    return f"слов: {len(task.payload.split())}"


def _process_image() -> str:
    """Вернуть фиктивный результат обработки изображения."""
    return "image: 1920x1080 (симуляция)"


def _process_payment() -> str:
    """Вернуть фиктивный результат оплаты."""
    return "payment: 1499 ₽ (симуляция)"


HANDLERS = {
    "image": _process_image,
    "payment": _process_payment,
}


def _process_task(task: DemoTask) -> str:
    """Выбрать обработчик по типу и режиму задачи."""
    if task.kind == "text":
        return _process_text(task)

    handler = HANDLERS.get(task.kind)
    if handler is None:
        raise DemoHandlerError(f"Неизвестный тип задачи: {task.kind}")
    if task.payload == "error":
        raise DemoHandlerError(
            f"Симулированный постоянный сбой обработчика {task.kind}"
        )
    if task.payload == "flaky" and task.attempts == 0:
        raise DemoHandlerError(f"Симулированный первый сбой обработчика {task.kind}")
    if task.payload not in {"normal", "flaky"}:
        raise DemoHandlerError(
            f"Неизвестный режим {task.payload!r} для типа {task.kind}"
        )
    return handler()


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

    task = DemoTask.model_validate(response.raise_for_status().json())
    with tracer.start_as_current_span("process_task") as span:
        span.set_attribute("task.id", task.id)
        span.set_attribute("task.kind", task.kind)
        span.set_attribute("task.attempt", task.attempts + 1)
        time.sleep(DELAY_SECONDS)  # Симулируем работу и показываем статус running.
        try:
            task_result = _process_task(task)
        except DemoHandlerError as error:
            reason = str(error)
        else:
            reason = ""

        if reason:
            logger.warning("Задача %s: %s", task.id, reason)
            result = client.post(f"/tasks/{task.id}/fail", json={"reason": reason})
        else:
            logger.info("Задача %s (%s): %s", task.id, task.kind, task_result)
            result = client.post(
                f"/tasks/{task.id}/complete", json={"result": task_result}
            )
        result.raise_for_status()
        span.set_attribute("task.status", result.json()["status"])
        if not reason:
            span.set_attribute("task.result", task_result)
    return True


def main() -> None:
    """Проверять очередь до остановки через Ctrl+C."""
    logging.basicConfig(level=logging.INFO)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    if os.getenv("SHOW_TRACES") == "1":
        provider.add_span_processor(SimpleSpanProcessor(ConsoleSpanExporter()))
    with httpx.Client(base_url=API_URL) as client:
        while True:
            try:
                if not process_one(client):
                    time.sleep(1)
            except httpx.HTTPError as error:
                logger.warning("Ошибка запроса: %s", error)
                time.sleep(2)


if __name__ == "__main__":
    main()

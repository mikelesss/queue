"""Демонстрационный внешний сервис: ставит задачи в очередь."""

import logging
import os

import httpx

logger = logging.getLogger(__name__)
API_URL = os.getenv("QUEUE_API", "http://127.0.0.1:8000")


def send_task(client: httpx.Client, payload: str, priority: int) -> None:
    """Отправить одну задачу в API очереди."""
    response = client.post("/tasks", json={"payload": payload, "priority": priority})
    response.raise_for_status()
    logger.info("Создана задача №%s, приоритет %s", response.json()["id"], priority)


def send_batch(client: httpx.Client) -> None:
    """Отправить три текста одним потоком, по одному запросу на текст."""
    for text, priority in [("Проверить отчёт", 5), ("Срочно", 1), ("!error", 3)]:
        send_task(client, text, priority)


def main() -> None:
    """Запустить одну отправку и закрыть соединение."""
    logging.basicConfig(level=logging.INFO)
    try:
        with httpx.Client(base_url=API_URL) as client:
            send_batch(client)
    except httpx.HTTPError as error:
        logger.error("Отправка остановлена: %s", error)
        raise SystemExit(1) from error


if __name__ == "__main__":
    main()

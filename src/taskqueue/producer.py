"""Имитирует сервис, которому нужно обработать несколько текстов."""

import logging

import httpx

logger = logging.getLogger(__name__)


def send_batch(client: httpx.Client) -> None:
    """Отправить три текста одним потоком, по одному запросу на текст."""
    texts = [("Проверить отчёт", 5), ("Срочно", 1), ("!error", 3)]
    for text, priority in texts:
        data = {"payload": text, "priority": priority}
        response = client.post("/tasks", json=data)
        response.raise_for_status()
        logger.info("Создана задача №%s, приоритет %s", response.json()["id"], priority)


def main() -> None:
    """Запустить одну отправку и закрыть соединение."""
    logging.basicConfig(level=logging.INFO)
    try:
        with httpx.Client(base_url="http://127.0.0.1:8000") as client:
            send_batch(client)
    except httpx.HTTPError as error:
        logger.error("Отправка остановлена: %s", error)
        raise SystemExit(1) from error


if __name__ == "__main__":
    main()

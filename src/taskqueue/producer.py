"""Имитирует сервис, которому нужно обработать тексты или фотографии."""

import argparse
import logging
from pathlib import Path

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
    parser = argparse.ArgumentParser()
    parser.add_argument("--photo", type=Path, help="Снимок JPEG или PNG")
    args = parser.parse_args()
    try:
        with httpx.Client(base_url="http://127.0.0.1:8000") as client:
            if args.photo:
                response = client.post(
                    "/uploads",
                    content=args.photo.read_bytes(),
                    headers={"Content-Type": "application/octet-stream"},
                )
                response.raise_for_status()
                logger.info("Загрузка принята: %s", response.json()["payload"])
            else:
                send_batch(client)
    except (httpx.HTTPError, OSError) as error:
        logger.error("Отправка остановлена: %s", error)
        raise SystemExit(1) from error


if __name__ == "__main__":
    main()

"""демо: наполняет очередь и имитирует воркера со случайными сбоями"""

import logging
import random
import time

import httpx

BASE_URL = "http://127.0.0.1:8000"

logger = logging.getLogger(__name__)


def main() -> None:
    """создать задачи и обработать их, периодически роняя"""
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    with httpx.Client(base_url=BASE_URL) as client:
        for number in range(1, 9):
            priority = random.randint(1, 5)
            client.post(
                "/tasks",
                json={"payload": f"задача {number}", "priority": priority},
            )
            logger.info("Создана задача %s, приоритет %s", number, priority)

        while True:
            response = client.post("/tasks/next")
            if response.status_code == 404:
                logger.info("Очередь пуста")
                break
            task = response.json()
            time.sleep(3)
            if random.random() < 0.6:
                client.post(f"/tasks/{task['id']}/fail")
                logger.info("Задача %s упала", task["id"])
            else:
                client.post(f"/tasks/{task['id']}/complete")
                logger.info("Задача %s выполнена", task["id"])


if __name__ == "__main__":
    main()

"""Проверки всей цепочки от отправки текста до DLQ."""

from unittest.mock import patch

from fastapi.testclient import TestClient

from src.taskqueue.main import app, get_service
from src.taskqueue.producer import send_batch
from src.taskqueue.repository import InMemoryTaskRepository
from src.taskqueue.service import TaskService
from src.taskqueue.worker import process_one


def test_producer_and_worker() -> None:
    service = TaskService(InMemoryTaskRepository())
    app.dependency_overrides[get_service] = lambda: service
    try:
        with TestClient(app) as client, patch("src.taskqueue.worker.time.sleep"):
            send_batch(client)
            assert client.get("/stats").json()["pending"] == 3
            for _ in range(5):
                assert process_one(client)
            assert not process_one(client)
            assert client.get("/stats").json() == {
                "pending": 0,
                "running": 0,
                "done": 2,
                "dead": 1,
            }
            dead = client.get("/dlq").json()
            assert len(dead) == 1
            assert dead[0]["attempts"] == 3
            assert dead[0]["payload"] == "!error"
            assert "Тестовый сбой" in client.get("/dashboard").text
    finally:
        app.dependency_overrides.clear()

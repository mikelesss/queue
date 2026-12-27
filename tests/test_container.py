"""Сквозная проверка API в Docker."""

import time

import httpx
import pytest
from testcontainers.core.container import DockerContainer


@pytest.mark.docker
def test_queue_in_docker() -> None:
    """Проверить приоритет, три сбоя и продолжение работы на чистой базе."""
    with DockerContainer("task-queue:local").with_exposed_ports(8000) as app:
        host = app.get_container_host_ip()
        port = app.get_exposed_port(8000)
        with httpx.Client(base_url=f"http://{host}:{port}") as client:
            for _ in range(60):
                try:
                    if client.get("/health").is_success:
                        break
                except httpx.TransportError:
                    pass
                time.sleep(0.5)
            else:
                pytest.fail("API не запустился за 30 секунд")

            for text, priority in [("отчёт", 5), ("!error", 1)]:
                client.post(
                    "/tasks", json={"payload": text, "priority": priority}
                ).raise_for_status()
            for attempt in range(1, 4):
                task = client.post("/tasks/next").json()
                assert task["payload"] == "!error"
                result = client.post(f"/tasks/{task['id']}/fail").json()
                assert result["attempts"] == attempt
            assert client.get("/dlq").json() == [result]
            assert client.post("/tasks/next").json()["payload"] == "отчёт"

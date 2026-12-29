"""Проверки отдельного веб-стенда и его HTTP-клиента к очереди."""

from collections.abc import Iterator

import httpx
import pytest
from fastapi.testclient import TestClient

from demo.stand import QueueError, QueueGateway, app, get_gateway


class FakeGateway:
    """Подменяет HTTP-клиент стенда в тестах."""

    def __init__(self) -> None:
        self.tasks: list[dict[str, object]] = []
        self.created: list[tuple[str, int, str]] = []

    def list_tasks(self) -> list[dict[str, object]]:
        return self.tasks

    def create_task(self, payload: str, priority: int, kind: str) -> dict[str, object]:
        self.created.append((payload, priority, kind))
        task: dict[str, object] = {
            "id": 1,
            "payload": payload,
            "priority": priority,
            "kind": kind,
            "status": "pending",
            "attempts": 0,
            "last_error": None,
            "result": None,
        }
        self.tasks.append(task)
        return task

    def stats(self) -> dict[str, object]:
        return {"pending": len(self.tasks), "running": 0, "done": 0, "dead": 0}


@pytest.fixture
def gateway() -> FakeGateway:
    return FakeGateway()


@pytest.fixture
def client(gateway: FakeGateway) -> Iterator[TestClient]:
    app.dependency_overrides[get_gateway] = lambda: gateway
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_page_has_six_handler_buttons(client: TestClient) -> None:
    response = client.get("/")

    assert response.status_code == 200
    assert "Тестовый стенд" in response.text
    assert response.text.count('data-kind="') == 6
    for label in ["Image — обычный", "Оплатить", "Image — flaky", "Оплатить — flaky"]:
        assert label in response.text


def test_page_uses_browser_api_url(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("QUEUE_PUBLIC_API", "http://localhost:9000")

    response = client.get("/")

    assert "http://localhost:9000/dashboard" in response.text


def test_create_task_from_stand(client: TestClient, gateway: FakeGateway) -> None:
    response = client.post(
        "/api/tasks", json={"payload": "normal", "priority": 2, "kind": "image"}
    )

    assert response.status_code == 200
    assert gateway.created == [("normal", 2, "image")]


def test_queue_error_is_returned_with_same_status(gateway: FakeGateway) -> None:
    class BrokenGateway(FakeGateway):
        def stats(self) -> dict[str, object]:
            raise QueueError(502, "Сервис недоступен")

    app.dependency_overrides[get_gateway] = BrokenGateway
    with TestClient(app) as client:
        response = client.get("/api/stats")
    app.dependency_overrides.clear()

    assert response.status_code == 502
    assert response.json() == {"detail": "Сервис недоступен"}


def test_gateway_raises_queue_error() -> None:
    def respond(request: httpx.Request) -> httpx.Response:
        return httpx.Response(409, json={"detail": "Неверный статус"})

    transport = httpx.MockTransport(respond)
    with (
        httpx.Client(base_url="http://test", transport=transport) as client,
        pytest.raises(QueueError) as error,
    ):
        QueueGateway(client).stats()

    assert error.value.status_code == 409

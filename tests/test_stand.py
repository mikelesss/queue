"""Проверки отдельного веб-стенда и его HTTP-клиента к очереди."""

import json
from collections.abc import Iterator
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from demo.stand import QueueError, QueueGateway, app, get_gateway


class FakeGateway:
    """Подменяет HTTP-клиент стенда в тестах."""

    def __init__(self) -> None:
        self.tasks: list[dict[str, object]] = []
        self.created: list[tuple[str, int]] = []
        self.failed: list[tuple[int, str]] = []

    def list_tasks(self) -> list[dict[str, object]]:
        return self.tasks

    def create_task(self, payload: str, priority: int) -> dict[str, object]:
        self.created.append((payload, priority))
        task: dict[str, object] = {
            "id": 1,
            "payload": payload,
            "priority": priority,
            "status": "pending",
            "attempts": 0,
            "last_error": None,
        }
        self.tasks.append(task)
        return task

    def take_next(self) -> dict[str, object]:
        return {"id": 1, "payload": "a", "status": "running"}

    def complete(self, task_id: int) -> dict[str, object]:
        return {"id": task_id, "status": "done"}

    def fail(self, task_id: int, reason: str) -> dict[str, object]:
        self.failed.append((task_id, reason))
        return {"id": task_id, "status": "pending"}

    def stats(self) -> dict[str, object]:
        return {"pending": len(self.tasks), "running": 0, "done": 0, "dead": 0}

    def dead_letters(self) -> list[dict[str, object]]:
        return []


@pytest.fixture
def gateway() -> FakeGateway:
    return FakeGateway()


@pytest.fixture
def client(gateway: FakeGateway) -> Iterator[TestClient]:
    app.dependency_overrides[get_gateway] = lambda: gateway
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_page_has_controls(client: TestClient) -> None:
    response = client.get("/")

    assert response.status_code == 200
    assert "Тестовый стенд" in response.text
    assert "Новая задача" in response.text


def test_page_uses_browser_api_url(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("QUEUE_PUBLIC_API", "http://localhost:9000")

    response = client.get("/")

    assert "http://localhost:9000/dashboard" in response.text


def test_create_task_from_stand(client: TestClient, gateway: FakeGateway) -> None:
    response = client.post("/api/tasks", json={"payload": "a", "priority": 2})

    assert response.status_code == 200
    assert gateway.created == [("a", 2)]


def test_fail_forwards_reason(client: TestClient, gateway: FakeGateway) -> None:
    response = client.post("/api/tasks/5/fail", json={"reason": "Тестовый сбой"})

    assert response.status_code == 200
    assert gateway.failed == [(5, "Тестовый сбой")]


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


def test_upload_photo_creates_check_task(
    gateway: FakeGateway, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    app.dependency_overrides[get_gateway] = lambda: gateway
    with TestClient(app) as client:
        response = client.post(
            "/api/uploads",
            content=b"photo",
            headers={"Content-Type": "application/octet-stream"},
        )
    app.dependency_overrides.clear()

    assert response.status_code == 202
    payload, priority = gateway.created[0]
    assert payload.startswith("photo:")
    assert payload.endswith(":check")
    assert priority == 1
    key = payload.split(":")[1]
    assert (tmp_path / "photos" / key / "upload").read_bytes() == b"photo"


def test_feed_reads_posts_for_done_publish(
    client: TestClient,
    gateway: FakeGateway,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.chdir(tmp_path)
    key = "a" * 32
    folder = tmp_path / "photos" / key
    folder.mkdir(parents=True)
    post = {"id": key, "image": "original", "details": {"width": 1}}
    (folder / "post.json").write_text(json.dumps(post), encoding="utf8")
    gateway.tasks = [{"id": 1, "payload": f"photo:{key}:publish", "status": "done"}]

    response = client.get("/api/feed")

    assert response.status_code == 200
    assert response.json() == [post]


def test_gateway_raises_queue_error() -> None:
    def respond(request: httpx.Request) -> httpx.Response:
        return httpx.Response(409, json={"detail": "Неверный статус"})

    transport = httpx.MockTransport(respond)
    with (
        httpx.Client(base_url="http://test", transport=transport) as client,
        pytest.raises(QueueError) as error,
    ):
        QueueGateway(client).complete(1)

    assert error.value.status_code == 409

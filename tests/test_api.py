from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from src.taskqueue.main import app, get_service
from src.taskqueue.repository import InMemoryTaskRepository
from src.taskqueue.service import TaskService


@pytest.fixture
def client() -> Iterator[TestClient]:
    service = TaskService(InMemoryTaskRepository())
    app.dependency_overrides[get_service] = lambda: service
    yield TestClient(app)
    app.dependency_overrides.clear()


def create(client: TestClient, payload: str, priority: int) -> int:
    response = client.post("/tasks", json={"payload": payload, "priority": priority})
    task_id: int = response.json()["id"]
    return task_id


def test_health(client: TestClient) -> None:
    assert client.get("/health").json() == {"status": "ok"}


def test_create_and_list_tasks(client: TestClient) -> None:
    create(client, "a", 2)

    tasks = client.get("/tasks").json()

    assert [t["payload"] for t in tasks] == ["a"]


def test_kind_and_result_round_trip(client: TestClient) -> None:
    response = client.post(
        "/tasks", json={"payload": "normal", "priority": 1, "kind": "image"}
    )
    task_id = response.json()["id"]
    assert response.json()["kind"] == "image"
    assert response.json()["result"] is None

    client.post("/tasks/next")
    response = client.post(f"/tasks/{task_id}/complete", json={"result": "image: ok"})

    assert response.json()["result"] == "image: ok"
    assert client.get("/tasks").json()[0]["result"] == "image: ok"


@pytest.mark.parametrize("kind", ["", "   ", "x" * 51])
def test_invalid_kind_is_rejected(client: TestClient, kind: str) -> None:
    response = client.post("/tasks", json={"payload": "a", "kind": kind})

    assert response.status_code == 422


def test_invalid_priority_is_rejected(client: TestClient) -> None:
    response = client.post("/tasks", json={"payload": "a", "priority": 9})

    assert response.status_code == 422


def test_next_returns_most_important_task(client: TestClient) -> None:
    create(client, "low", 5)
    create(client, "high", 1)

    response = client.post("/tasks/next")

    assert response.json()["payload"] == "high"


def test_next_on_empty_queue_returns_404(client: TestClient) -> None:
    response = client.post("/tasks/next")

    assert response.status_code == 404


def test_complete_unknown_task_returns_404(client: TestClient) -> None:
    response = client.post("/tasks/999/complete")

    assert response.status_code == 404
    assert "999" in response.json()["detail"]


def test_task_goes_to_dlq_after_three_failures(client: TestClient) -> None:
    task_id = create(client, "a", 1)

    for _ in range(3):
        client.post("/tasks/next")
        client.post(f"/tasks/{task_id}/fail")

    assert [t["id"] for t in client.get("/dlq").json()] == [task_id]


def test_stats(client: TestClient) -> None:
    create(client, "a", 1)

    assert client.get("/stats").json()["pending"] == 1


def test_dashboard_does_not_inject_raw_html(client: TestClient) -> None:
    create(client, "<b>hi</b>", 1)

    response = client.get("/dashboard")

    assert response.status_code == 200
    assert "<b>hi</b>" not in response.text
    assert "&lt;b&gt;hi&lt;/b&gt;" in response.text
    assert "<button" not in response.text
    assert "<form" not in response.text


def test_dashboard_shows_kind_and_escaped_result(client: TestClient) -> None:
    task = client.post(
        "/tasks", json={"payload": "normal", "priority": 1, "kind": "image"}
    ).json()
    client.post("/tasks/next")
    client.post(f"/tasks/{task['id']}/complete", json={"result": "<b>ok</b>"})

    response = client.get("/dashboard")

    assert "тип image" in response.text
    assert "Результат: &lt;b&gt;ok&lt;/b&gt;" in response.text
    assert "<b>ok</b>" not in response.text


def test_delete_task_in_any_status(client: TestClient) -> None:
    task = client.post("/tasks", json={"payload": "a", "priority": 1}).json()
    client.post("/tasks/next")

    response = client.delete(f"/tasks/{task['id']}")

    assert response.status_code == 204
    assert all(t["id"] != task["id"] for t in client.get("/tasks").json())


def test_delete_missing_task_returns_404(client: TestClient) -> None:
    assert client.delete("/tasks/999999").status_code == 404


def test_clear_removes_all_tasks(client: TestClient) -> None:
    create(client, "a", 1)
    create(client, "b", 2)
    before = len(client.get("/tasks").json())

    response = client.delete("/tasks")

    assert response.json() == {"deleted": before}
    assert client.get("/tasks").json() == []


def test_demo_endpoints_are_not_part_of_service(client: TestClient) -> None:
    assert client.get("/feed").status_code == 404
    assert client.post("/uploads", content=b"x").status_code == 404


@pytest.mark.parametrize("action", ["complete", "fail"])
def test_cannot_change_pending_or_finished(client: TestClient, action: str) -> None:
    task_id = create(client, "a", 3)
    url = f"/tasks/{task_id}/{action}"
    assert client.post(url).status_code == 409
    client.post("/tasks/next")
    client.post(f"/tasks/{task_id}/complete")
    assert client.post(url).status_code == 409
    assert client.get("/tasks").json()[0]["status"] == "done"


@pytest.mark.parametrize("payload", ["", "   "])
def test_empty_text(client: TestClient, payload: str) -> None:
    assert client.post("/tasks", json={"payload": payload}).status_code == 422

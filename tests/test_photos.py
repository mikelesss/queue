"""Сценарии демо-загрузки в локальную учебную соцсеть."""

from collections.abc import Iterator
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from demo.photos import published_posts, receive_photo
from demo.worker import process_one
from src.taskqueue.main import app, get_service
from src.taskqueue.service import TaskService
from src.taskqueue.sql_repository import SqlTaskRepository


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    monkeypatch.chdir(tmp_path)
    service = TaskService(SqlTaskRepository())
    monkeypatch.setattr(app, "dependency_overrides", {get_service: lambda: service})
    with TestClient(app) as api, patch("demo.worker.time.sleep"):
        yield api


def upload(client: TestClient, content: bytes) -> str:
    """Поставить проверку фото так, как это делает демо-стенд."""
    key = receive_photo(content)
    response = client.post(
        "/tasks", json={"payload": f"photo:{key}:check", "priority": 1}
    )
    assert response.status_code == 200
    return key


@pytest.mark.parametrize("fmt", ["JPEG", "PNG"])
def test_publish(client: TestClient, fmt: str) -> None:
    data = BytesIO()
    Image.new("RGB", (800, 400), "blue").save(data, fmt)
    key = upload(client, data.getvalue())
    assert len(client.get("/tasks").json()) == 1
    assert process_one(client)
    tasks = client.get("/tasks").json()
    assert [t["priority"] for t in tasks] == [1, 3, 2]
    assert process_one(client)
    tasks = client.get("/tasks").json()
    assert tasks[2]["status"] == "done" and tasks[1]["status"] == "pending"
    assert len(tasks) == 3
    assert process_one(client)
    assert published_posts(client.get("/tasks").json()) == []
    assert process_one(client)
    assert not process_one(client)
    assert client.get("/stats").json()["done"] == 4
    post = published_posts(client.get("/tasks").json())[0]
    assert post["id"] == key
    assert post["details"] == {"width": 800, "height": 400, "format": fmt}
    assert (Path("photos") / key / "original").read_bytes() == data.getvalue()
    assert key in client.get("/dashboard").text


def test_bad_file_stops_chain(client: TestClient) -> None:
    upload(client, b"broken")
    for _ in range(3):
        assert process_one(client)
    assert not process_one(client)
    assert published_posts(client.get("/tasks").json()) == []
    assert len(client.get("/tasks").json()) == 1
    assert client.get("/dlq").json()[0]["attempts"] == 3


def test_payload_is_opaque_for_service(client: TestClient) -> None:
    response = client.post("/tasks", json={"payload": "photo:fake:publish"})
    assert response.status_code == 200

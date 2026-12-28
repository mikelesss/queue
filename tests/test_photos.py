"""Сценарии публикации в локальной ленте."""

from collections.abc import Iterator
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from src.taskqueue.main import app, get_service
from src.taskqueue.service import TaskService
from src.taskqueue.sql_repository import SqlTaskRepository
from src.taskqueue.worker import process_one

HEADERS = {"Content-Type": "application/octet-stream"}


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    monkeypatch.chdir(tmp_path)
    service = TaskService(SqlTaskRepository())
    monkeypatch.setattr(app, "dependency_overrides", {get_service: lambda: service})
    with TestClient(app) as api, patch("src.taskqueue.worker.time.sleep"):
        yield api


@pytest.mark.parametrize("fmt", ["JPEG", "PNG"])
def test_publish(client: TestClient, fmt: str) -> None:
    data = BytesIO()
    Image.new("RGB", (800, 400), "blue").save(data, fmt)
    response = client.post("/uploads", content=data.getvalue(), headers=HEADERS)
    assert response.status_code == 202
    key = response.json()["payload"].split(":")[1]
    assert len(client.get("/tasks").json()) == 1
    assert process_one(client)
    tasks = client.get("/tasks").json()
    assert [t["priority"] for t in tasks] == [1, 3, 2]
    assert process_one(client)
    tasks = client.get("/tasks").json()
    assert tasks[2]["status"] == "done" and tasks[1]["status"] == "pending"
    assert len(tasks) == 3
    assert process_one(client)
    assert client.get("/feed").json() == []
    assert process_one(client)
    assert not process_one(client)
    assert client.get("/stats").json()["done"] == 4
    post = client.get("/feed").json()[0]
    assert post["id"] == key
    assert post["details"] == {"width": 800, "height": 400, "format": fmt}
    assert (Path("photos") / key / "original").read_bytes() == data.getvalue()
    assert "Опубликовать пост" in client.get("/dashboard").text


def test_bad_file_stops_chain(client: TestClient) -> None:
    client.post("/uploads", content=b"broken", headers=HEADERS)
    for _ in range(3):
        assert process_one(client)
    assert not process_one(client)
    assert client.get("/feed").json() == []
    assert len(client.get("/tasks").json()) == 1
    assert client.get("/dlq").json()[0]["attempts"] == 3


def test_reserved_payload(client: TestClient) -> None:
    response = client.post("/tasks", json={"payload": "photo:fake:publish"})
    assert response.status_code == 422

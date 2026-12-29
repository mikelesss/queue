"""Проверка обработчика без запущенного сервера."""

import json
from unittest.mock import patch

import httpx
import pytest

from demo.worker import process_one

RESULTS = {
    "image": "image: 1920x1080 (симуляция)",
    "payment": "payment: 1499 ₽ (симуляция)",
}


def run(
    task: dict[str, object] | None,
) -> tuple[bool, list[tuple[str, dict[str, object]]]]:
    """Выполнить одну задачу и вернуть запросы к API после /tasks/next."""
    requests: list[tuple[str, dict[str, object]]] = []

    def respond(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/tasks/next":
            if task is None:
                return httpx.Response(404)
            return httpx.Response(200, json=task)
        body: dict[str, object] = json.loads(request.content)
        requests.append((request.url.path, body))
        status = "done" if request.url.path.endswith("/complete") else "pending"
        return httpx.Response(200, json={"status": status})

    transport = httpx.MockTransport(respond)
    with (
        httpx.Client(base_url="http://test", transport=transport) as client,
        patch("demo.worker.time.sleep"),
    ):
        processed = process_one(client)
    return processed, requests


def test_text_task_returns_word_count() -> None:
    processed, requests = run({"id": 7, "payload": "два слова"})

    assert processed
    assert requests == [("/tasks/7/complete", {"result": "слов: 2"})]


def test_text_error_fails() -> None:
    processed, requests = run({"id": 7, "payload": "!error"})

    assert processed
    path, body = requests[0]
    assert path == "/tasks/7/fail"
    assert "Тестовый сбой" in str(body["reason"])


@pytest.mark.parametrize("kind", ["image", "payment"])
@pytest.mark.parametrize(
    ("mode", "attempts", "action"),
    [
        ("normal", 0, "complete"),
        ("flaky", 0, "fail"),
        ("flaky", 1, "complete"),
        ("error", 0, "fail"),
        ("error", 2, "fail"),
    ],
)
def test_handler_result_is_sent_to_api(
    kind: str, mode: str, attempts: int, action: str
) -> None:
    processed, requests = run(
        {
            "id": 7,
            "kind": kind,
            "payload": mode,
            "attempts": attempts,
        }
    )

    assert processed
    path, body = requests[0]
    assert path == f"/tasks/7/{action}"
    if action == "complete":
        assert body == {"result": RESULTS[kind]}
    else:
        assert "Симулированный" in str(body["reason"])


@pytest.mark.parametrize(
    ("kind", "payload"),
    [("unknown", "normal"), ("image", "unknown")],
)
def test_unknown_handler_or_mode_fails(kind: str, payload: str) -> None:
    processed, requests = run({"id": 7, "kind": kind, "payload": payload})

    assert processed
    path, body = requests[0]
    assert path == "/tasks/7/fail"
    assert body["reason"]


def test_empty_queue() -> None:
    processed, requests = run(None)

    assert not processed
    assert requests == []

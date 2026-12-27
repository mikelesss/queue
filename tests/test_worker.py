"""Проверка обработчика без запущенного сервера."""

from unittest.mock import patch

import httpx
import pytest

from src.taskqueue.worker import process_one


@pytest.mark.parametrize(
    ("text", "action"), [("два слова", "complete"), ("!error", "fail")]
)
def test_result_sent_to_api(text: str, action: str) -> None:
    paths: list[str] = []

    def respond(request: httpx.Request) -> httpx.Response:
        paths.append(request.url.path)
        if request.url.path == "/tasks/next":
            return httpx.Response(200, json={"id": 7, "payload": text, "priority": 2})
        return httpx.Response(
            200, json={"status": "done" if action == "complete" else "pending"}
        )

    with (
        httpx.Client(
            base_url="http://test", transport=httpx.MockTransport(respond)
        ) as client,
        patch("src.taskqueue.worker.time.sleep"),
    ):
        assert process_one(client)
    assert paths == ["/tasks/next", f"/tasks/7/{action}"]


def test_empty_queue() -> None:
    transport = httpx.MockTransport(lambda request: httpx.Response(404))
    with httpx.Client(base_url="http://test", transport=transport) as client:
        assert not process_one(client)

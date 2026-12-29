"""Запуск сервиса и окна с доской одной командой (удобство для демонстрации)."""

import logging
import os
import shutil
import socket
import subprocess
import tempfile
import threading
import time

import uvicorn

HOST = "127.0.0.1"
PORT = 8000
URL = f"http://{HOST}:{PORT}/dashboard"
EDGE_PATHS = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
]

logger = logging.getLogger(__name__)


def find_browser() -> str | None:
    """Найти Edge или Chrome."""
    for path in EDGE_PATHS:
        if os.path.exists(path):
            return path
    return shutil.which("chrome") or shutil.which("msedge")


def wait_for_server() -> None:
    """Подождать до 10 секунд, пока сервер начнёт принимать соединения."""
    for _ in range(50):
        with socket.socket() as sock:
            if sock.connect_ex((HOST, PORT)) == 0:
                return
        time.sleep(0.2)


def main() -> None:
    """Запустить сервер в фоне и открыть окно приложения."""
    logging.basicConfig(level=logging.INFO)
    config = uvicorn.Config(
        "src.taskqueue.main:app", host=HOST, port=PORT, log_level="warning"
    )
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    wait_for_server()

    browser = find_browser()
    if browser is None:
        logger.error("Edge или Chrome не найден, откройте %s вручную", URL)
        thread.join()
        return

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
        subprocess.run(
            [
                browser,
                f"--app={URL}",
                f"--user-data-dir={profile}",
                "--no-first-run",
                "--window-size=1200,800",
            ],
            check=False,
        )
    server.should_exit = True
    thread.join()


if __name__ == "__main__":
    main()

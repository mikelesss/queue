"""Отдельный веб-стенд: ручной запуск демо-задач через HTTP API."""

import os
from collections.abc import Iterator
from typing import Annotated, cast

import httpx
from fastapi import Depends, FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, Field

API_URL = os.getenv("QUEUE_API", "http://127.0.0.1:8000")


def public_api_url() -> str:
    """Вернуть адрес API, доступный из браузера пользователя."""
    return os.getenv("QUEUE_PUBLIC_API", API_URL)


class QueueError(Exception):
    """Сервис очереди ответил ошибкой или недоступен."""

    def __init__(self, status_code: int, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


class TaskInput(BaseModel):
    """Данные для создания демо-задачи."""

    payload: str = Field(min_length=1)
    priority: int = Field(default=3, ge=1, le=5)
    kind: str = Field(default="image", min_length=1, max_length=50)


class QueueGateway:
    """Тонкий HTTP-клиент к сервису очереди."""

    def __init__(self, client: httpx.Client) -> None:
        self._client = client

    def _request(
        self, method: str, path: str, json: dict[str, object] | None = None
    ) -> object:
        try:
            response = self._client.request(method, path, json=json)
        except httpx.HTTPError as error:
            raise QueueError(502, f"Сервис недоступен: {error}") from error
        if response.is_error:
            raise QueueError(response.status_code, response.text)
        data: object = response.json()
        return data

    def list_tasks(self) -> list[dict[str, object]]:
        """Вернуть все задачи."""
        return cast(list[dict[str, object]], self._request("GET", "/tasks"))

    def create_task(self, payload: str, priority: int, kind: str) -> dict[str, object]:
        """Создать задачу указанного типа."""
        return cast(
            dict[str, object],
            self._request(
                "POST",
                "/tasks",
                json={"payload": payload, "priority": priority, "kind": kind},
            ),
        )

    def stats(self) -> dict[str, object]:
        """Вернуть счётчики по статусам."""
        return cast(dict[str, object], self._request("GET", "/stats"))


def get_gateway() -> Iterator[QueueGateway]:
    """Открыть HTTP-клиент к сервису очереди."""
    with httpx.Client(base_url=API_URL, timeout=5.0) as client:
        yield QueueGateway(client)


Gateway = Annotated[QueueGateway, Depends(get_gateway)]

app = FastAPI(title="Task Queue Demo Stand")


@app.exception_handler(QueueError)
async def handle_queue_error(request: Request, exc: QueueError) -> JSONResponse:
    """Передать ошибку сервиса очереди в браузер."""
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    """Показать страницу с шестью демо-обработчиками."""
    browser_api = public_api_url()
    return PAGE.replace("__API_URL__", browser_api).replace(
        "__DASHBOARD_URL__", f"{browser_api}/dashboard"
    )


@app.get("/api/tasks")
def list_tasks(gateway: Gateway) -> list[dict[str, object]]:
    """Показать задачи через сервис очереди."""
    return gateway.list_tasks()


@app.post("/api/tasks")
def create_task(data: TaskInput, gateway: Gateway) -> dict[str, object]:
    """Создать задачу через сервис очереди."""
    return gateway.create_task(data.payload, data.priority, data.kind)


@app.get("/api/stats")
def stats(gateway: Gateway) -> dict[str, object]:
    """Показать счётчики по статусам."""
    return gateway.stats()


PAGE = """<!doctype html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Тестовый стенд очереди</title>
<style>
*{box-sizing:border-box}
body{margin:3vw;background:#101929;color:#f2f6ff;font:16px system-ui}
header a{color:#72caff}
.panel{background:#1a273d;padding:18px;border-radius:14px;margin:14px 0}
button{font:inherit;padding:8px 10px;border-radius:8px;border:0;
background:#72caff;color:#101929;cursor:pointer;font-weight:600;margin:0 8px 8px 0}
button[data-mode="flaky"]{background:#ffc368}
button[data-mode="error"]{background:#ff9292}
table{width:100%;border-collapse:collapse}
th,td{padding:9px;border-top:1px solid #263751;text-align:left;vertical-align:top}
th{color:#c1cde0;font-weight:500}
code,small,th{color:#c1cde0}
pre{white-space:pre-wrap;word-break:break-word}
</style>
</head>
<body>
<header>
<h1>Тестовый стенд</h1>
<p>Тонкий клиент к <code>__API_URL__</code>. Сервис очереди остаётся отдельным
приложением. <a href="__DASHBOARD_URL__" target="_blank">Открыть доску сервиса</a></p>
</header>

<div class="panel">
<h2>Демо-обработчики</h2>
<p><small>Flaky падает на первой попытке и успешно завершается на второй.
Ошибка падает на всех трёх попытках и попадает в DLQ. Результат успешного
обработчика виден в колонке «Результат».</small></p>
<div class="row">
<button type="button" data-kind="image" data-mode="normal">Image — обычный</button>
<button type="button" data-kind="payment" data-mode="normal">Оплатить</button>
<button type="button" data-kind="image" data-mode="flaky">Image — flaky</button>
<button type="button" data-kind="payment" data-mode="flaky">Оплатить — flaky</button>
<button type="button" data-kind="image" data-mode="error">Image — ошибка</button>
<button type="button" data-kind="payment" data-mode="error">Оплатить — ошибка</button>
</div>
<small id="message"></small>
</div>

<div class="panel">
<h2>Очередь <small id="stats"></small></h2>
<table>
<thead><tr>
<th>№</th><th>Тип</th><th>Режим</th><th>Приоритет</th><th>Статус</th>
<th>Попыток</th><th>Ошибка</th><th>Результат</th>
</tr></thead>
<tbody id="tasks"></tbody>
</table>
</div>

<script>
const $ = (id) => document.getElementById(id);
const state = { tasks: [] };

async function api(path, options = {}) {
  const response = await fetch(path, options);
  const text = await response.text();
  let data = text;
  try {
    data = JSON.parse(text);
  } catch (error) {
    // Если ответ не JSON, показываем текст ошибки как есть.
  }
  if (!response.ok) {
    throw new Error(typeof data === "string" ? data : JSON.stringify(data));
  }
  return data;
}

function say(text, bad = false) {
  const node = $("message");
  node.textContent = text;
  node.style.color = bad ? "#ff9292" : "#c1cde0";
}

function makeCell(text) {
  const cell = document.createElement("td");
  cell.textContent = text === null || text === undefined ? "" : String(text);
  return cell;
}

function renderTasks() {
  const tbody = $("tasks");
  tbody.replaceChildren();
  for (const task of state.tasks) {
    const row = document.createElement("tr");
    row.append(
      makeCell(task.id),
      makeCell(task.kind),
      makeCell(task.payload),
      makeCell(task.priority),
      makeCell(task.status),
      makeCell(task.attempts),
      makeCell(task.last_error),
      makeCell(task.result)
    );
    tbody.append(row);
  }
}

async function refresh() {
  try {
    state.tasks = await api("/api/tasks");
    const stats = await api("/api/stats");
    $("stats").textContent = Object.entries(stats)
      .map(([name, value]) => `${name}: ${value}`)
      .join(" · ");
    renderTasks();
  } catch (error) {
    say(error.message, true);
  }
}

for (const button of document.querySelectorAll("button[data-kind]")) {
  button.addEventListener("click", async () => {
    try {
      const task = await api("/api/tasks", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          kind: button.dataset.kind,
          payload: button.dataset.mode,
          priority: 3,
        }),
      });
      say(`Задача №${task.id}: ${task.kind} / ${task.payload}`);
      await refresh();
    } catch (error) {
      say(error.message, true);
    }
  });
}

refresh();
setInterval(refresh, 1000);
</script>
</body>
</html>"""

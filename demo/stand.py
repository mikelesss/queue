"""Отдельный веб-стенд: ручное управление очередью через её HTTP API."""

import os
from collections.abc import Iterator
from typing import Annotated, cast

import httpx
from fastapi import Body, Depends, FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, Field

from demo.photos import published_posts, receive_photo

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
    """Данные формы создания задачи."""

    payload: str = Field(min_length=1)
    priority: int = Field(default=3, ge=1, le=5)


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

    def create_task(self, payload: str, priority: int) -> dict[str, object]:
        """Создать задачу."""
        return cast(
            dict[str, object],
            self._request(
                "POST", "/tasks", json={"payload": payload, "priority": priority}
            ),
        )

    def take_next(self) -> dict[str, object]:
        """Взять следующую задачу."""
        return cast(dict[str, object], self._request("POST", "/tasks/next"))

    def complete(self, task_id: int) -> dict[str, object]:
        """Завершить задачу."""
        return cast(
            dict[str, object], self._request("POST", f"/tasks/{task_id}/complete")
        )

    def fail(self, task_id: int, reason: str) -> dict[str, object]:
        """Отметить задачу ошибочной."""
        return cast(
            dict[str, object],
            self._request("POST", f"/tasks/{task_id}/fail", json={"reason": reason}),
        )

    def stats(self) -> dict[str, object]:
        """Вернуть счётчики по статусам."""
        return cast(dict[str, object], self._request("GET", "/stats"))

    def dead_letters(self) -> list[dict[str, object]]:
        """Вернуть DLQ."""
        return cast(list[dict[str, object]], self._request("GET", "/dlq"))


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
    """Показать страницу ручного стенда."""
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
    return gateway.create_task(data.payload, data.priority)


@app.post("/api/tasks/next")
def take_next(gateway: Gateway) -> dict[str, object]:
    """Взять следующую задачу через сервис очереди."""
    return gateway.take_next()


@app.post("/api/tasks/{task_id}/complete")
def complete_task(task_id: int, gateway: Gateway) -> dict[str, object]:
    """Завершить задачу через сервис очереди."""
    return gateway.complete(task_id)


@app.post("/api/tasks/{task_id}/fail")
def fail_task(
    task_id: int,
    gateway: Gateway,
    reason: Annotated[
        str, Body(embed=True, min_length=1, max_length=200)
    ] = "Ошибка обработки",
) -> dict[str, object]:
    """Отметить задачу ошибочной через сервис очереди."""
    return gateway.fail(task_id, reason)


@app.get("/api/stats")
def stats(gateway: Gateway) -> dict[str, object]:
    """Показать счётчики по статусам."""
    return gateway.stats()


@app.get("/api/dlq")
def dead_letters(gateway: Gateway) -> list[dict[str, object]]:
    """Показать dead-letter-очередь."""
    return gateway.dead_letters()


@app.post("/api/uploads", status_code=202)
def upload_photo(
    content: Annotated[bytes, Body(media_type="application/octet-stream")],
    gateway: Gateway,
) -> dict[str, object]:
    """Принять фотографию демо-сценария и поставить проверку в очередь."""
    try:
        key = receive_photo(content)
    except ValueError as error:
        raise HTTPException(413, str(error)) from error
    return gateway.create_task(f"photo:{key}:check", 1)


@app.get("/api/feed")
def feed(gateway: Gateway) -> list[dict[str, object]]:
    """Показать демо-посты, публикация которых подтверждена очередью."""
    return published_posts(gateway.list_tasks())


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
form,.panel{background:#1a273d;padding:18px;border-radius:14px;margin:14px 0}
input,select,button{font:inherit;padding:8px 10px;border-radius:8px;border:0}
input,select{background:#263751;color:#f2f6ff}
button{background:#72caff;color:#101929;cursor:pointer;font-weight:600}
button.danger{background:#ff9292}
.row{display:flex;flex-wrap:wrap;gap:10px;align-items:center}
table{width:100%;border-collapse:collapse}
th,td{padding:9px;border-top:1px solid #263751;text-align:left;vertical-align:top}
th{color:#c1cde0;font-weight:500}
td button{margin-right:6px}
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

<form id="create">
<h2>Новая задача</h2>
<div class="row">
<input id="payload" placeholder="Текст задачи" required>
<select id="priority">
<option value="1">1 — срочно</option>
<option value="2">2</option>
<option value="3" selected>3 — обычно</option>
<option value="4">4</option>
<option value="5">5 — низкий</option>
</select>
<button>Отправить</button>
</div>
</form>

<div class="panel">
<h2>Управление</h2>
<div class="row">
<button id="next">Взять следующую</button>
<label>Фото: <input id="photo" type="file" accept="image/jpeg,image/png"></label>
<button id="upload">Загрузить фото</button>
<small id="message"></small>
</div>
</div>

<div class="panel">
<h2>Очередь <small id="stats"></small></h2>
<table>
<thead><tr>
<th>№</th><th>Payload</th><th>Приоритет</th><th>Статус</th>
<th>Ошибок</th><th>Ошибка</th><th></th>
</tr></thead>
<tbody id="tasks"></tbody>
</table>
</div>

<div class="panel">
<h2>Лента демо-постов</h2>
<pre id="feed">[]</pre>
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
      makeCell(task.payload),
      makeCell(task.priority),
      makeCell(task.status),
      makeCell(task.attempts),
      makeCell(task.last_error)
    );
    const actions = document.createElement("td");
    if (task.status === "running") {
      const done = document.createElement("button");
      done.textContent = "Завершить";
      done.addEventListener("click", () =>
        act(`/api/tasks/${task.id}/complete`)
      );
      const failed = document.createElement("button");
      failed.textContent = "Ошибка";
      failed.className = "danger";
      failed.addEventListener("click", () => failTask(task));
      actions.append(done, failed);
    }
    row.append(actions);
    tbody.append(row);
  }
}

async function refresh() {
  try {
    state.tasks = await api("/api/tasks");
    const stats = await api("/api/stats");
    const feed = await api("/api/feed");
    $("stats").textContent = Object.entries(stats)
      .map(([name, value]) => `${name}: ${value}`)
      .join(" · ");
    renderTasks();
    $("feed").textContent = JSON.stringify(feed, null, 2);
  } catch (error) {
    say(error.message, true);
  }
}

async function act(path, options = { method: "POST" }) {
  try {
    await api(path, options);
    await refresh();
  } catch (error) {
    say(error.message, true);
  }
}

function failTask(task) {
  const reason = prompt("Причина ошибки", "Тестовая ошибка");
  if (!reason) {
    return;
  }
  act(`/api/tasks/${task.id}/fail`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ reason }),
  });
}

$("create").addEventListener("submit", async (event) => {
  event.preventDefault();
  try {
    await api("/api/tasks", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        payload: $("payload").value,
        priority: Number($("priority").value),
      }),
    });
    $("payload").value = "";
    say("Задача создана");
    await refresh();
  } catch (error) {
    say(error.message, true);
  }
});

$("next").addEventListener("click", () => act("/api/tasks/next"));

$("upload").addEventListener("click", async () => {
  const file = $("photo").files[0];
  if (!file) {
    say("Выберите файл", true);
    return;
  }
  try {
    const task = await api("/api/uploads", {
      method: "POST",
      headers: { "Content-Type": "application/octet-stream" },
      body: file,
    });
    say(`Фото поставлено в очередь: ${task.payload}`);
    await refresh();
  } catch (error) {
    say(error.message, true);
  }
});

refresh();
setInterval(refresh, 1000);
</script>
</body>
</html>"""

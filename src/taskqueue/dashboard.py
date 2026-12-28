"""Страница мониторинга. Данные берём из одного снимка очереди."""

from html import escape

from src.taskqueue.models import Task, TaskStatus
from src.taskqueue.photos import TITLES

COLUMNS = {
    TaskStatus.PENDING: ("Ожидают", "#ffc368"),
    TaskStatus.RUNNING: ("В работе", "#72caff"),
    TaskStatus.DONE: ("Готово", "#63e2b4"),
    TaskStatus.DEAD: ("DLQ", "#ff9292"),
}


def card(task: Task) -> str:
    """Показать текст и последнюю ошибку как обычный текст."""
    title = task.payload
    if title.startswith("photo:"):
        parts = title.split(":")
        if len(parts) == 3:
            title = f"{TITLES.get(parts[2], parts[2])} · загрузка {parts[1][:8]}"
    reason = f"<p>{escape(task.last_error)}</p>" if task.last_error else ""
    return f"""
    <article>
      <small>№{task.id} · приоритет {task.priority}</small>
      <h3>{escape(title)}</h3>
      <small>{task.created_at:%d.%m %H:%M:%S} UTC · ошибок {task.attempts}</small>
      {reason}
    </article>"""


def render_dashboard(tasks: list[Task]) -> str:
    """Собрать четыре колонки с количеством задач в каждой."""
    ordered = sorted(tasks, key=lambda t: (t.priority, t.created_at, t.id))
    columns = ""
    for status, (title, color) in COLUMNS.items():
        cards = [card(t) for t in ordered if t.status == status]
        columns += f"""
        <section style="--accent:{color}">
          <h2>{title} <b>{len(cards)}</b></h2>
          {"".join(cards) or "<small>Нет задач</small>"}
        </section>"""
    return PAGE.replace("<!--columns-->", columns)


PAGE = """<!doctype html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="refresh" content="1">
<title>Очередь задач</title>
<style>
*{box-sizing:border-box}
body{margin:3vw;background:#101929;color:#f2f6ff;font:16px system-ui}
main{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:16px}
section{padding:18px;border-radius:14px;background:#1a273d}
h1{margin-bottom:6px}
h2{display:flex;justify-content:space-between;color:var(--accent);font-size:19px}
article{background:#263751;padding:14px;margin:12px 0;border-radius:8px}
article{border-left:4px solid var(--accent);overflow-wrap:anywhere}
h3{margin:10px 0;font-size:17px}
small,header p{color:#c1cde0}
article p{color:#ffb6b6;margin-bottom:0}
</style>
</head>
<body>
<header><h1>Очередь задач</h1>
<p>Обновление каждую секунду. Приоритет 1 — самый высокий.</p></header>
<main><!--columns--></main>
</body>
</html>"""

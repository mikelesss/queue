from html import escape

from src.taskqueue.models import Task

COLORS: dict[str, str] = {
    "pending": "#f0ad4e",
    "running": "#5bc0de",
    "done": "#5cb85c",
    "dead": "#d9534f",
}


def render_dashboard(stats: dict[str, int], tasks: list[Task]) -> str:
    """Собрать HTML-страницу с состоянием очереди."""
    total = sum(stats.values()) or 1

    bars = "".join(
        f'<div style="margin:6px 0">'
        f"<b>{status}</b>: {count}"
        f'<div style="background:{COLORS[status]};height:14px;'
        f'width:{count / total * 100:.0f}%"></div></div>'
        for status, count in stats.items()
    )

    rows = "".join(
        f"<tr><td>{t.id}</td><td>{escape(t.payload)}</td>"
        f"<td>{t.priority}</td>"
        f'<td style="color:{COLORS[t.status.value]}">{t.status.value}</td>'
        f"<td>{t.attempts}</td></tr>"
        for t in sorted(tasks, key=lambda t: (t.priority, t.created_at))
    )

    return (
        "<html><head><meta charset='utf-8'>"
        "<meta http-equiv='refresh' content='5'>"
        "<title>Очередь задач</title></head>"
        "<body style='font-family:sans-serif;max-width:700px;margin:30px auto'>"
        "<h1>Очередь задач</h1>"
        f"<h2>Состояние</h2>{bars}"
        "<h2>Задачи</h2>"
        "<table border='1' cellpadding='6' style='border-collapse:collapse'>"
        "<tr><th>ID</th><th>Задача</th><th>Приоритет</th>"
        "<th>Статус</th><th>Попытки</th></tr>"
        f"{rows}</table></body></html>"
    )

"""Окно приложения «Очередь задач» на tkinter."""

import tkinter as tk
from collections.abc import Callable
from functools import partial
from pathlib import Path
from tkinter import messagebox, ttk

from src.taskqueue.models import Task, TaskCreate, TaskStatus
from src.taskqueue.service import QueueEmptyError, TaskNotFoundError, TaskService
from src.taskqueue.sql_repository import SqlTaskRepository

APP_BG = "#f8fafc"
MUTED = "#475569"
PRIORITY_COLORS = {
    1: "#fecaca",
    2: "#fed7aa",
    3: "#fef08a",
    4: "#bfdbfe",
    5: "#e5e7eb",
}
PRIORITY_NAMES = {
    1: "срочно",
    2: "высокий",
    3: "обычный",
    4: "низкий",
    5: "не срочно",
}
DEAD_BG = "#7f1d1d"
DONE_BG = "#dcfce7"
FONT = "Segoe UI"


class AddTaskDialog(tk.Toplevel):
    """Окно добавления задачи."""

    def __init__(self, parent: tk.Tk, on_add: Callable[[str, int], None]) -> None:
        super().__init__(parent)
        self._on_add = on_add
        self.title("Новая задача")
        self.resizable(False, False)
        self.transient(parent)
        self.configure(padx=16, pady=16)

        tk.Label(self, text="Что нужно сделать?", font=(FONT, 10)).pack(anchor="w")
        self._text = tk.StringVar()
        entry = ttk.Entry(self, textvariable=self._text, width=44)
        entry.pack(fill="x", pady=(4, 12))
        entry.focus_set()

        tk.Label(self, text="Приоритет", font=(FONT, 10)).pack(anchor="w")
        self._priority = tk.IntVar(value=3)
        choices = tk.Frame(self)
        choices.pack(fill="x", pady=(4, 12))
        for number, color in PRIORITY_COLORS.items():
            tk.Radiobutton(
                choices,
                text=f"{number}\n{PRIORITY_NAMES[number]}",
                value=number,
                variable=self._priority,
                indicatoron=False,
                bg=color,
                selectcolor=color,
                activebackground=color,
                width=9,
                pady=4,
                font=(FONT, 9),
            ).pack(side="left", padx=2)

        buttons = tk.Frame(self)
        buttons.pack(fill="x")
        ttk.Button(buttons, text="Отмена", command=self.destroy).pack(side="right")
        ttk.Button(buttons, text="Добавить", command=self._submit).pack(
            side="right", padx=6
        )
        self.bind("<Return>", lambda _event: self._submit())
        self.bind("<Escape>", lambda _event: self.destroy())
        self.grab_set()

    def _submit(self) -> None:
        text = self._text.get().strip()
        if not text:
            messagebox.showwarning("Новая задача", "Введите текст задачи.", parent=self)
            return
        self._on_add(text, self._priority.get())
        self.destroy()


class TaskApp(tk.Tk):
    """Главное окно: список задач по приоритету и мёртвая очередь ниже."""

    def __init__(self, service: TaskService) -> None:
        super().__init__()
        self._service = service
        self.title("Очередь задач")
        self.geometry("640x740")
        self.minsize(520, 420)
        self.configure(bg=APP_BG)
        self._build_toolbar()
        self._build_list()
        self.refresh()

    def _build_toolbar(self) -> None:
        bar = tk.Frame(self, bg=APP_BG, padx=14, pady=12)
        bar.pack(fill="x")
        tk.Button(
            bar,
            text="+",
            font=(FONT, 16, "bold"),
            width=3,
            bg="#6366f1",
            fg="white",
            activebackground="#4f46e5",
            activeforeground="white",
            relief="flat",
            command=self._open_add_dialog,
        ).pack(side="left")
        ttk.Button(bar, text="Взять следующую", command=self._take_next).pack(
            side="left", padx=10
        )
        ttk.Button(bar, text="Очистить всё", command=self._clear_all).pack(side="right")
        self._stats = tk.Label(self, bg=APP_BG, fg=MUTED, font=(FONT, 9), anchor="w")
        self._stats.pack(fill="x", padx=16)

    def _build_list(self) -> None:
        container = tk.Frame(self, bg=APP_BG)
        container.pack(fill="both", expand=True, pady=(6, 0))
        self._canvas = tk.Canvas(container, bg=APP_BG, highlightthickness=0)
        scrollbar = ttk.Scrollbar(
            container, orient="vertical", command=self._canvas.yview
        )
        self._canvas.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        self._canvas.pack(side="left", fill="both", expand=True)
        self._list = tk.Frame(self._canvas, bg=APP_BG)
        window = self._canvas.create_window((0, 0), window=self._list, anchor="nw")
        self._list.bind("<Configure>", lambda _event: self._update_scroll())
        self._canvas.bind(
            "<Configure>",
            lambda event: self._canvas.itemconfigure(window, width=event.width),
        )
        self._canvas.bind_all(
            "<MouseWheel>",
            lambda event: self._canvas.yview_scroll(int(-event.delta / 120), "units"),
        )

    def _update_scroll(self) -> None:
        self._canvas.configure(scrollregion=self._canvas.bbox("all"))

    def refresh(self) -> None:
        """Перерисовать список задач."""
        for child in self._list.winfo_children():
            child.destroy()
        tasks = self._service.list_tasks()
        active = sorted(
            (t for t in tasks if t.status in (TaskStatus.PENDING, TaskStatus.RUNNING)),
            key=lambda t: (t.priority, t.created_at),
        )
        dead = [t for t in tasks if t.status == TaskStatus.DEAD]
        done = [t for t in tasks if t.status == TaskStatus.DONE]
        self._section("Очередь по приоритету", active, "Задач нет. Нажмите +.")
        self._section("Мёртвая очередь (DLQ)", dead, "Пока пусто")
        if done:
            self._section("Выполнено", done, "")
        stats = self._service.stats()
        self._stats.configure(
            text=(
                f"Ожидают: {stats['pending']}   В работе: {stats['running']}   "
                f"Выполнено: {stats['done']}   В DLQ: {stats['dead']}"
            )
        )

    def _section(self, title: str, tasks: list[Task], empty: str) -> None:
        tk.Label(
            self._list,
            text=f"{title} ({len(tasks)})",
            bg=APP_BG,
            fg="#334155",
            font=(FONT, 12, "bold"),
            anchor="w",
        ).pack(fill="x", padx=16, pady=(14, 4))
        if not tasks and empty:
            tk.Label(
                self._list, text=empty, bg=APP_BG, fg=MUTED, font=(FONT, 10), anchor="w"
            ).pack(fill="x", padx=16)
        for task in tasks:
            self._add_row(task)

    def _add_row(self, task: Task) -> None:
        dead = task.status == TaskStatus.DEAD
        done = task.status == TaskStatus.DONE
        running = task.status == TaskStatus.RUNNING
        if dead:
            bg, fg, sub = DEAD_BG, "white", "#fecaca"
        elif done:
            bg, fg, sub = DONE_BG, "#14532d", "#166534"
        else:
            bg, fg, sub = PRIORITY_COLORS[task.priority], "#1e293b", MUTED

        row = tk.Frame(self._list, bg=bg, padx=12, pady=8)
        row.pack(fill="x", padx=14, pady=3)
        info = tk.Frame(row, bg=bg)
        info.pack(side="left", fill="x", expand=True)
        tk.Label(
            info,
            text=f"#{task.id}  {task.payload}",
            bg=bg,
            fg=fg,
            anchor="w",
            justify="left",
            wraplength=360,
            font=(FONT, 11, "bold" if running else "normal"),
        ).pack(fill="x")
        status = "▶ в работе" if running else f"приоритет {task.priority}"
        tk.Label(
            info,
            text=f"{status} · попыток: {task.attempts}",
            bg=bg,
            fg=sub,
            anchor="w",
            font=(FONT, 9),
        ).pack(fill="x")

        if running:
            self._task_button(row, "Готово", self._service.complete, task.id)
            self._task_button(row, "Упала", self._service.fail, task.id)
        self._task_button(row, "Удалить", self._service.delete, task.id)

    def _task_button(
        self,
        row: tk.Frame,
        text: str,
        action: Callable[[int], object],
        task_id: int,
    ) -> None:
        command = partial(self._run, action, task_id)
        ttk.Button(row, text=text, width=8, command=command).pack(side="right", padx=2)

    def _run(self, action: Callable[..., object], *args: int) -> None:
        try:
            action(*args)
        except (QueueEmptyError, TaskNotFoundError) as error:
            messagebox.showinfo("Очередь", str(error), parent=self)
        self.refresh()

    def _take_next(self) -> None:
        self._run(self._service.take_next)

    def _open_add_dialog(self) -> None:
        AddTaskDialog(self, self._add_task)

    def _add_task(self, text: str, priority: int) -> None:
        self._service.create(TaskCreate(payload=text, priority=priority))
        self.refresh()

    def _clear_all(self) -> None:
        if messagebox.askyesno("Очистить всё", "Удалить все задачи?", parent=self):
            self._service.clear()
            self.refresh()


def main() -> None:
    """Открыть окно приложения."""
    db_path = Path(__file__).resolve().parents[2] / "tasks.db"
    service = TaskService(SqlTaskRepository(f"sqlite:///{db_path.as_posix()}"))
    TaskApp(service).mainloop()

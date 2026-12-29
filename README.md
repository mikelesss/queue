# Очередь фоновых задач на FastAPI

Сервис принимает задачи, выдаёт их по приоритету, считает ошибки и после
третьего сбоя отправляет в DLQ. Доска `/dashboard` показывает, что ждёт,
что выполняется и чем закончилась обработка.

- `src/taskqueue/` — сервис: FastAPI, правила очереди, SQLite и доска.
- `demo/` — стенд и демо-обработчики `image` и `payment`. Они общаются
  с сервисом только по HTTP; сервис не знает об их логике.

## Быстрый старт

С Docker Compose поднимаются API, стенд и обработчик:

```powershell
docker compose up --build
```

- [доска состояния](http://127.0.0.1:8000/dashboard);
- [демонстрационный стенд](http://127.0.0.1:8001);
- [Swagger](http://127.0.0.1:8000/docs).

Нажмите кнопку на стенде: задача пройдёт `pending → running → done` или
попадёт в `dead` после трёх ошибок. Остановка — `docker compose down`,
удаление базы — `docker compose down -v`.

Без Docker нужны Python 3.12+ и [uv](https://docs.astral.sh/uv/):

```powershell
uv sync --locked
uv run uvicorn src.taskqueue.main:app
```

## API

- `POST /tasks` — задача: `payload`, `priority` 1–5 (по умолчанию 3),
  необязательный `kind` (по умолчанию `text`).
- `POST /tasks/next` — следующая задача; при равном приоритете раньше
  выдаётся созданная раньше.
- `POST /tasks/{id}/complete` и `/fail` — завершение или ошибка. После
  третьей ошибки задача уходит в DLQ, неверный переход возвращает 409.
- `GET /tasks`, `/stats`, `/dlq`; `DELETE /tasks/{id}`, `DELETE /tasks`.
- `GET /dashboard` — только просмотр состояния.

```json
{"payload":"Проверить отчёт","priority":2,"kind":"text"}
```

Приоритет 6 возвращает 422, данные хранятся в SQLite и переживают
перезапуск. Стенд создаёт задачи `image` и `payment` в режимах `normal`,
`flaky` и `error`; обработка симулируется через `time.sleep`. Подробнее —
в [demo/README.md](demo/README.md).

## Проверки

```powershell
uv run pre-commit run --all-files
uv run black --check .
uv run pylint --errors-only src demo
uv run mypy --strict src demo tests
uv run pytest
```

Порог покрытия — 80%. Docker-тест запускается отдельно в CI.

## Документация

- [TASK.md](docs/TASK.md) · [PR №5](https://github.com/mikelesss/queue/pull/5) — требования и приёмка.
- [DESIGN.md](docs/DESIGN.md) · [PR №6](https://github.com/mikelesss/queue/pull/6) — архитектура и альтернативы.
- [REPORT.md](docs/REPORT.md) · [DEFENSE.md](docs/misc/DEFENSE.md) ·

# Очередь фоновых задач на FastAPI

Сервис выдаёт задачи по приоритету, считает ошибки и после третьего сбоя
убирает задачу из выдачи в DLQ. На доске видно, что ждёт, что выполняется
и чем закончилась обработка. Основной пример — [загрузка фото в соцсеть](docs/SPEECH.md). Ниже также оставлен простой тест с текстом.

## Запуск в Windows

Нужны Git, Python 3.12+ и [uv](https://docs.astral.sh/uv/).
Если uv ещё нет, в PowerShell выполните `winget install astral-sh.uv`
и откройте терминал заново.

Пока этапы не слиты в main, полная версия находится в ветке
`feature/photo-tasks`. Для новой копии выполните один раз:

```powershell
git clone -b feature/photo-tasks https://github.com/mikelesss/queue.git
cd queue
uv sync --locked
uv run pre-commit install
```

Если проект уже открыт в нужной ветке, начните с `uv sync --locked`.
Все дальнейшие команды выполняются в папке с pyproject.toml.

**Первый терминал** запускает сервер.

```powershell
uv run uvicorn src.taskqueue.main:app
```

Откройте [доску](http://127.0.0.1:8000/dashboard). Доска обновляется сама.
В отдельном терминале в папке проекта запустите имитацию внешнего сервиса.

```powershell
uv run python -m src.taskqueue.producer
```

Скрипт отправит три текста и завершится. Повторный запуск добавит ещё три.
Для показа приоритетов дождитесь отправки всех трёх задач.

**Тот же терминал** в той же папке запускает обработчик.

```powershell
uv run python -m src.taskqueue.worker
```

Примерно через 10 секунд на пустой до старта доске будет две готовых
задачи и одна в DLQ. Число слов появится во втором терминале.
Обработчик ждёт новые задания. Для остановки нажмите Ctrl+C сначала
во втором терминале между задачами, затем в первом.

Для трассировки перед запуском обработчика задайте в PowerShell
`$env:SHOW_TRACES="1"`. OpenTelemetry выведет номер задачи, попытку и статус.

## Проверка API

Браузер нужен только для наблюдения. Данные хранятся в tasks.db.
Для отдельной демонстрационной базы перед запуском API задайте
`$env:QUEUE_DB="sqlite:///demo.db"` в первом терминале.

В [Swagger](http://127.0.0.1:8000/docs) откройте POST /tasks,
нажмите Try it out, вставьте пример и нажмите Execute.

```json
{"payload":"Проверить отчёт","priority":2}
```

Приоритет 1 самый высокий, 5 самый низкий. Значение 6 даст ошибку 422.
[Статистика](http://127.0.0.1:8000/stats) и [DLQ](http://127.0.0.1:8000/dlq)
доступны в браузере.

## Проверки

```powershell
uv run pre-commit run --all-files
uv run black --check .
uv run pylint --errors-only src
uv run mypy --strict src tests
uv run pytest
```

При наличии запущенного Docker отдельно проверьте образ и контейнерный тест.

```powershell
docker build -t task-queue:local .
uv run pytest -o "addopts=" -m docker
docker run --rm -p 127.0.0.1:8000:8000 task-queue:local
```

Последняя команда запускает API вместо первого терминала. Обработчик
запускается на компьютере как обычно. У контейнера отдельная база,
которая удалится вместе с ним. В CI образ доступен в Artifacts три дня.

## Контрольные точки

1. [Техническое задание](docs/TASK.md) и [PR №5](https://github.com/mikelesss/queue/pull/5).
2. [Проектирование и схемы](docs/DESIGN.md) и [PR №6](https://github.com/mikelesss/queue/pull/6).
3. [Обработчик](src/taskqueue/worker.py) и [PR №7](https://github.com/mikelesss/queue/pull/7).
4. [Тесты](tests) и [PR №8](https://github.com/mikelesss/queue/pull/8).
5. [Отчёт](docs/REPORT.md) и [сценарий защиты](docs/DEFENSE.md).

## Загрузка фото в учебную соцсеть

[Полная речь и пошаговое демо](docs/SPEECH.md) · [Требования и код](docs/CHECKLIST.md)

При запущенном локальном API вместо текстового примера выполните в папке проекта

```powershell
$photo = Read-Host "Полный путь к JPEG или PNG без кавычек"
uv run python -m src.taskqueue.producer --photo "$photo"
uv run python -m src.taskqueue.worker
```

Один запрос создаёт проверку. После неё сервис ставит сохранение и чтение
размеров. После обоих результатов создаётся публикация. Обновите
[локальную ленту](http://127.0.0.1:8000/feed), чтобы увидеть JSON поста.
Снимки остаются в photos. API и worker должны видеть одну папку.
Для Docker добавьте к docker run параметр `-v "${PWD}/photos:/app/photos"`
перед именем образа. Папка должна существовать.

# Где реализованы требования

Пути отсчитываются от корня проекта. Вместо номеров строк указаны файлы и
имена методов: после разделения сервиса и демо номера строк быстро устаревают.

Сервис очереди находится в `src/taskqueue/`. Демо-стенд, producer, обработчик
и сценарий с фотографиями вынесены в `demo/` и общаются с сервисом только через
HTTP.

| Требование | Где смотреть | Что показать |
|---|---|---|
| 1. Тема, проблема и аудитория | [TASK.md](TASK.md) · [demo/README.md](../demo/README.md) | Внешнее приложение передаёт работу, оператор наблюдает. Если проблемный payload повторять бесконечно, остальные задания будут ждать. |
| Функциональные требования | [TASK.md](TASK.md) · [main.py](../src/taskqueue/main.py) · [service.py](../src/taskqueue/service.py) | Какие действия выполняет сервис. Можно создать, выдать, завершить задание или сообщить о сбое. |
| Нефункциональные требования | [TASK.md](TASK.md) · [pyproject.toml](../pyproject.toml) | Python 3.12+, сохранение после перезапуска, тесты, воспроизводимые зависимости и проверки. |
| 2. Обоснование инструментов и альтернативы | [DESIGN.md](DESIGN.md) | FastAPI объединяет маршруты, валидацию и документацию. SQLite удобна для одного компьютера. Сервис с брокером понадобился бы при масштабировании. |
| Слоистая архитектура и диаграммы | [DESIGN.md](DESIGN.md) · [service.py](../src/taskqueue/service.py) · [repository.py](../src/taskqueue/repository.py) | Маршрут принимает HTTP, сервис решает, хранилище записывает. Правила проверяются без веб-сервера. |
| Интерфейс HTTP и граница демо | [DESIGN.md](DESIGN.md) · [main.py](../src/taskqueue/main.py) · [demo/stand.py](../demo/stand.py) | Контракт `/tasks`. Сервис не знает про фото. Маршруты `/api/uploads` и `/api/feed` принадлежат отдельному стенду. |
| Внедрение зависимостей | [main.py](../src/taskqueue/main.py) · [service.py](../src/taskqueue/service.py) · [test_api.py](../tests/test_api.py) | `Depends` получает сервис для маршрута. Конструктор принимает репозиторий. В тесте зависимость заменяют, не меняя правила. |
| Модели и валидация | [models.py](../src/taskqueue/models.py) · [sql_repository.py](../src/taskqueue/sql_repository.py) | `TaskCreate` описывает входной JSON, `Task` — полную запись, `TaskRow` — строку БД. Неверный приоритет отклоняется до записи. |
| Стратегия и метрики | [DESIGN.md](DESIGN.md) · [pyproject.toml](../pyproject.toml) · [tests](../tests) | Проверяем методы, API, БД и собранный сервер. Порог покрытия `src` — 80%. |
| 3. Одна загрузка (демо) | [producer.py](../demo/producer.py) · [worker.py](../demo/worker.py) · [photos.py](../demo/photos.py) · [stand.py](../demo/stand.py) | Producer или стенд сохраняет файл и ставит только `check`. Демо-обработчик продолжает цепочку через API. |
| Декомпозиция и зависимости (демо) | [worker.py](../demo/worker.py) · [test_photos.py](../tests/test_photos.py) | После `check` создаются `info` (P3) и `store` (P2). `publish` (P1) появляется только после обоих результатов. |
| Приоритет и равная срочность | [service.py](../src/taskqueue/service.py) · [test_service.py](../tests/test_service.py) | `min` сравнивает `(priority, created_at, id)`. Меньший приоритет важнее, затем более раннее создание, затем меньший id. |
| Исполнение и локальная лента | [worker.py](../demo/worker.py) · [photos.py](../demo/photos.py) · [stand.py](../demo/stand.py) | Демо-обработчик исполняет один шаг за обращение. Лента постов отдаётся стендом, а не сервисом. Формат ответа — JSON. |
| Ошибки, повторы и DLQ | [service.py](../src/taskqueue/service.py) · [main.py](../src/taskqueue/main.py) · [test_service.py](../tests/test_service.py) | Счётчик увеличивается только при ошибке. Проверка `running` защищает от двойного отчёта. После третьей ошибки задача получает статус `dead`. |
| Сохранение и восстановление | [sql_repository.py](../src/taskqueue/sql_repository.py) · [test_sql_repository.py](../tests/test_sql_repository.py) | Записи сохраняются в SQLite. После перезапуска открывается тот же файл базы; payload для сервиса — обычная строка. |
| Наблюдение в браузере | [dashboard.py](../src/taskqueue/dashboard.py) · [main.py](../src/taskqueue/main.py) · [test_api.py](../tests/test_api.py) | Четыре статуса, счётчики, число ошибок и причина сбоя. Доска только читает состояние, кнопок и форм на ней нет. |
| Аннотации и современный Python | [models.py](../src/taskqueue/models.py) · [repository.py](../src/taskqueue/repository.py) · [main.py](../src/taskqueue/main.py) | `StrEnum`, `Protocol`, обобщённые типы и строгий `mypy`. |
| Google Style и конкретные исключения | [worker.py](../demo/worker.py) | В docstring есть Args, Returns и Raises. Отдельно обрабатываются ошибка изображения, файловая система и сетевой сбой. |
| Логи и OpenTelemetry | [logging_config.py](../src/taskqueue/logging_config.py) · [worker.py](../demo/worker.py) | `logging` фиксирует события без `print`. Span измеряет попытку, получает id, номер и статус. Вывод трассировки включается через `SHOW_TRACES=1`. |
| Форматирование и линтинг | [pyproject.toml](../pyproject.toml) · [.pre-commit-config.yaml](../.pre-commit-config.yaml) | Ruff и Black проверяют стиль. Pylint запускается в режиме errors-only для `src` и `demo`. |
| Строгая типизация и зависимости | [pyproject.toml](../pyproject.toml) · [uv.lock](../uv.lock) | uv устанавливает библиотеки из lock-файла. Для mypy включены strict и плагин Pydantic. Pillow нужна только демо-группе и не попадает в образ API. |
| 4. Модульные тесты, фикстуры и фабрика данных | [test_service.py](../tests/test_service.py) · [repository.py](../src/taskqueue/repository.py) | Фикстура `service` создаёт чистый сервис. Функция `add` — фабрика тестовых данных. |
| Негативные сценарии | [test_api.py](../tests/test_api.py) · [test_photos.py](../tests/test_photos.py) · [test_stand.py](../tests/test_stand.py) | Нельзя завершить ожидающую задачу, передать пустой текст, создать задачу с приоритетом 6. Неверный файл не создаёт пост. Ошибка API передаётся стендом с тем же кодом. |
| Параметризация и моки | [test_worker.py](../tests/test_worker.py) · [test_photos.py](../tests/test_photos.py) · [test_stand.py](../tests/test_stand.py) | Один тест выполняется с разными параметрами. `MockTransport` подставляет ответы сервера, `patch` убирает паузу, подменённый gateway проверяет стенд. |
| Интеграция и контейнеры | [test_flow.py](../tests/test_flow.py) · [test_container.py](../tests/test_container.py) · [Dockerfile](../Dockerfile) · [compose.yaml](../compose.yaml) | `TestClient` проверяет цепочку с demo-скриптами. Testcontainers запускает готовый образ и проверяет очередь через HTTP. Compose поднимает API и отдельный стенд. |
| CI и артефакт | [ci.yml](../.github/workflows/ci.yml) | pre-commit, Black, Pylint, mypy и pytest. Собираются оба образа, а образ API сохраняется артефактом на три дня. |
| 5. Отчёт и защита | [REPORT.md](REPORT.md) · [DEFENSE.md](DEFENSE.md) · [SPEECH.md](SPEECH.md) | Результат, ограничения, открытый PR, история проверок и демонстрация стенда. |

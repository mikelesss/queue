# Где реализованы требования

Пути отсчитываются от корня проекта. Вместо номеров строк указаны файлы и
имена методов: после разделения сервиса и демо номера строк быстро устаревают.

Сервис очереди находится в `src/taskqueue/`. Демо-стенд, producer и
обработчик с задачами `image` и `payment` вынесены в `demo/` и общаются с
сервисом только через HTTP.

| Требование | Где смотреть | Что показать |
|---|---|---|
| 1. Тема, проблема и аудитория | [TASK.md](TASK.md) · [demo/README.md](../demo/README.md) | Внешнее приложение передаёт работу, оператор наблюдает. Если проблемный payload повторять бесконечно, остальные задания будут ждать. |
| Функциональные требования | [TASK.md](TASK.md) · [main.py](../src/taskqueue/main.py) · [service.py](../src/taskqueue/service.py) | Какие действия выполняет сервис. Можно создать, выдать, завершить задание или сообщить о сбое. |
| Нефункциональные требования | [TASK.md](TASK.md) · [pyproject.toml](../pyproject.toml) | Python 3.12+, сохранение после перезапуска, тесты, воспроизводимые зависимости и проверки. |
| 2. Обоснование инструментов и альтернативы | [DESIGN.md](DESIGN.md) | FastAPI объединяет маршруты, валидацию и документацию. SQLite удобна для одного компьютера. Сервис с брокером понадобился бы при масштабировании. |
| Слоистая архитектура и диаграммы | [DESIGN.md](DESIGN.md) · [service.py](../src/taskqueue/service.py) · [repository.py](../src/taskqueue/repository.py) | Маршрут принимает HTTP, сервис решает, хранилище записывает. Правила проверяются без веб-сервера. |
| Интерфейс HTTP и граница демо | [DESIGN.md](DESIGN.md) · [main.py](../src/taskqueue/main.py) · [demo/stand.py](../demo/stand.py) | Контракт `/tasks` с необязательным `kind`. Сервис не знает, что означают image и payment. Маршруты `/api/tasks` и `/api/stats` принадлежат отдельному стенду. |
| Внедрение зависимостей | [main.py](../src/taskqueue/main.py) · [service.py](../src/taskqueue/service.py) · [test_api.py](../tests/test_api.py) | `Depends` получает сервис для маршрута. Конструктор принимает репозиторий. В тесте зависимость заменяют, не меняя правила. |
| Модели и валидация | [models.py](../src/taskqueue/models.py) · [sql_repository.py](../src/taskqueue/sql_repository.py) | `TaskCreate` описывает входной JSON, `TaskComplete` — возвращаемый результат, `Task` — полную запись, `TaskRow` — строку БД. Неверный приоритет или пустой `kind` отклоняются до записи. |
| Стратегия и метрики | [DESIGN.md](DESIGN.md) · [pyproject.toml](../pyproject.toml) · [tests](../tests) | Проверяем методы, API, БД и собранный сервер. Порог покрытия `src` — 80%. |
| 3. Два типа демо (демо) | [producer.py](../demo/producer.py) · [worker.py](../demo/worker.py) · [stand.py](../demo/stand.py) | Стенд создаёт задачи `image` и `payment`, а producer отправляет текстовые. Обработчик выбирает функцию по `kind`. |
| Режимы, возвращаемые значения и DLQ (демо) | [worker.py](../demo/worker.py) · [test_worker.py](../tests/test_worker.py) · [demo/README.md](../demo/README.md) | Обычная задача возвращает результат, flaky падает на первой попытке, error падает трижды. Результат сохраняется через `complete`. |
| Приоритет и равная срочность | [service.py](../src/taskqueue/service.py) · [test_service.py](../tests/test_service.py) | `min` сравнивает `(priority, created_at, id)`. Меньший приоритет важнее, затем более раннее создание, затем меньший id. |
| Исполнение и показ результатов | [worker.py](../demo/worker.py) · [stand.py](../demo/stand.py) · [dashboard.py](../src/taskqueue/dashboard.py) | Демо-обработчик исполняет одну задачу за обращение и возвращает результат. Стенд показывает его в таблице, доска — на карточке. Формат ответа — JSON. |
| Ошибки, повторы и DLQ | [service.py](../src/taskqueue/service.py) · [main.py](../src/taskqueue/main.py) · [test_service.py](../tests/test_service.py) | Счётчик увеличивается только при ошибке. Проверка `running` защищает от двойного отчёта. После третьей ошибки задача получает статус `dead`. |
| Сохранение и восстановление | [sql_repository.py](../src/taskqueue/sql_repository.py) · [test_sql_repository.py](../tests/test_sql_repository.py) | Записи сохраняются в SQLite вместе с `kind` и `result`. Старая база дополняется недостающими столбцами. После перезапуска открывается тот же файл. |
| Наблюдение в браузере | [dashboard.py](../src/taskqueue/dashboard.py) · [main.py](../src/taskqueue/main.py) · [test_api.py](../tests/test_api.py) | Четыре статуса, счётчики, тип, число ошибок, причина сбоя и результат. Доска только читает состояние, кнопок и форм на ней нет. |
| Аннотации и современный Python | [models.py](../src/taskqueue/models.py) · [repository.py](../src/taskqueue/repository.py) · [main.py](../src/taskqueue/main.py) | `StrEnum`, `Protocol`, обобщённые типы и строгий `mypy`. |
| Google Style и конкретные исключения | [worker.py](../demo/worker.py) | В docstring есть Args, Returns и Raises. Симулированные сбои обработчиков отделены исключением `DemoHandlerError`, сетевой сбой обрабатывается в цикле. |
| Логи и OpenTelemetry | [logging_config.py](../src/taskqueue/logging_config.py) · [worker.py](../demo/worker.py) | `logging` фиксирует события без `print`. Span измеряет попытку, получает id, тип, номер, статус и результат. Вывод трассировки включается через `SHOW_TRACES=1`. |
| Форматирование и линтинг | [pyproject.toml](../pyproject.toml) · [.pre-commit-config.yaml](../.pre-commit-config.yaml) | Ruff и Black проверяют стиль. Pylint запускается в режиме errors-only для `src` и `demo`. |
| Строгая типизация и зависимости | [pyproject.toml](../pyproject.toml) · [uv.lock](../uv.lock) | uv устанавливает библиотеки из lock-файла. Для mypy включены strict и плагин Pydantic. Pillow не используется: демо-обработка симулируется через `time.sleep`. |
| 4. Модульные тесты, фикстуры и фабрика данных | [test_service.py](../tests/test_service.py) · [repository.py](../src/taskqueue/repository.py) | Фикстура `service` создаёт чистый сервис. Функция `add` — фабрика тестовых данных. |
| Негативные сценарии | [test_api.py](../tests/test_api.py) · [test_worker.py](../tests/test_worker.py) · [test_stand.py](../tests/test_stand.py) | Нельзя завершить ожидающую задачу, передать пустой текст, создать задачу с приоритетом 6 или пустым `kind`. Неизвестный обработчик и режим дают ошибку. Ошибка API передаётся стендом с тем же кодом. |
| Параметризация и моки | [test_worker.py](../tests/test_worker.py) · [test_stand.py](../tests/test_stand.py) · [test_api.py](../tests/test_api.py) | Один тест выполняется с разными типами и режимами. `MockTransport` подставляет ответы сервера, `patch` убирает паузу, подменённый gateway проверяет стенд. |
| Интеграция и контейнеры | [test_flow.py](../tests/test_flow.py) · [test_container.py](../tests/test_container.py) · [Dockerfile](../Dockerfile) · [compose.yaml](../compose.yaml) | `TestClient` проверяет цепочку с demo-скриптами. Testcontainers запускает готовый образ и проверяет очередь через HTTP. Compose поднимает API, стенд и worker. |
| CI и артефакт | [ci.yml](../.github/workflows/ci.yml) | pre-commit, Black, Pylint, mypy и pytest. Собираются оба образа, а образ API сохраняется артефактом на три дня. |
| 5. Отчёт и защита | [REPORT.md](REPORT.md) · [DEFENSE.md](DEFENSE.md) · [SPEECH.md](SPEECH.md) | Результат, ограничения, открытый PR, история проверок и демонстрация стенда. |

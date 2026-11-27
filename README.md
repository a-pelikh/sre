# Task Tracker

Небольшое клиент-серверное приложение для управления проектами и задачами.
Бэкенд написан на Go с использованием `net/http` и `pgx`, данные хранятся в
PostgreSQL, а миграции встроены в бинарный файл через `embed.FS`.
По умолчанию интерфейс показывает задачи из всех проектов с названием проекта;
выбор проекта в боковой панели включает фильтр по нему.

## Быстрый запуск

Требуются Docker и Docker Compose.

```bash
cp .env.example .env
make compose-up
```

После запуска интерфейс доступен по адресу <http://localhost:8080>.

Остановить приложение:

```bash
make compose-down
```

## Локальная разработка

Запустите только PostgreSQL:

```bash
docker compose up -d db
```

Запустите сервер. Команда `make run` включает применение миграций при старте:

```bash
make run
```

Для сценария, близкого к production, миграции можно выполнить отдельным
процессом, а сервер запустить с выключенным `MIGRATE_ON_START`.

Основные команды можно посмотреть через `make help`.

## API

```text
GET    /api/projects
POST   /api/projects
GET    /api/projects/{id}
PUT    /api/projects/{id}
DELETE /api/projects/{id}

GET    /api/tasks?project_id={id}&status={status}
POST   /api/tasks
GET    /api/tasks/{id}
PUT    /api/tasks/{id}
DELETE /api/tasks/{id}

GET    /health/live
GET    /health/ready
GET    /metrics (отдельный внутренний порт 9090)
```

Синтетический пробер запускается отдельным процессом `/app/prober`, выполняет
сквозной пользовательский сценарий каждые 15 секунд и публикует метрики на
порту `9115`. Формулы SLI для vmui находятся в
`monitoring/sli-queries.md`.

Допустимые статусы задачи: `todo`, `in_progress`, `done`.

## Конфигурация

| Переменная | Назначение | Значение по умолчанию |
|---|---|---|
| `DATABASE_URL` | Строка подключения к PostgreSQL | обязательна |
| `PORT` | HTTP-порт приложения | `8080` |
| `METRICS_PORT` | Внутренний порт OpenMetrics endpoint | `9090` |
| `DB_MAX_CONNS` | Максимальный размер пула соединений | `10` |
| `SHUTDOWN_TIMEOUT` | Таймаут корректного завершения | `10s` |
| `MIGRATE_ON_START` | Применять миграции при старте HTTP-сервиса | `false` |

## Миграции

```bash
make migrate-up
make migrate-down
make migrate-version
```

В Docker Compose миграции выполняются отдельным одноразовым контейнером до
запуска приложения, поэтому `MIGRATE_ON_START` по умолчанию выключен. Режим
автоматических миграций оставлен для удобного локального запуска одного
экземпляра приложения.

## Grafana: дашборды приложения и PostgreSQL

Конфигурация Grafana находится в `monitoring/grafana-values.yaml`, JSON
дашбордов — в `monitoring/dashboards/`. Это отдельная конфигурация для метрик;
настройки VictoriaLogs находятся в `observability/`.

Установка в существующий minikube с VictoriaMetrics:

```bash
helm repo add grafana https://grafana.github.io/helm-charts
helm repo update grafana
helm upgrade --install grafana grafana/grafana \
  --version 10.5.15 --namespace monitoring --create-namespace \
  -f monitoring/grafana-values.yaml \
  --set-file dashboards.homework.task-tracker.json=monitoring/dashboards/task-tracker.json \
  --set-file dashboards.homework.postgresql-exporter.json=monitoring/dashboards/postgresql-exporter.json \
  --wait --timeout 5m
kubectl --context minikube -n monitoring port-forward svc/grafana 3000:80
```

Открыть <http://localhost:3000>. Логин — `admin`; пароль можно получить
в отдельной вкладке терминала:

```bash
kubectl --context minikube -n monitoring get secret grafana \
  -o jsonpath='{.data.admin-password}' | base64 --decode
```

В папке **SRE** доступны:

- [Task Tracker — приложение и SLA](http://localhost:3000/d/task-tracker-overview).
  Панели показывают статусы, API RPS, HTTP-коды, ошибки `5xx`, задержки
  p50/p95/p99, доступность и длительность проверок пробера, CPU, RSS/heap,
  goroutine и паузы GC. Источник — VictoriaMetrics через Prometheus API.
- [PostgreSQL Exporter](http://localhost:3000/d/postgresql-exporter).
  Импортирован публичный [дашборд №9628, ревизия 8](https://grafana.com/grafana/dashboards/9628-postgresql-database/).
  Метки `release` / `kubernetes_namespace` адаптированы под `app` / `namespace`,
  старые панели `singlestat` / `graph` заменены на `stat` / `timeseries`.
  Удалены запросы отсутствующих в этом экспортере PostgreSQL 18 метрик
  checkpoint/backend buffers. CPU, память и файловые дескрипторы относятся
  к процессу экспортера, а не к серверу PostgreSQL. Количество прочитанных
  строк измеряется в строках, а память процесса показывается как gauge.

Для этой работы выбран учебный SLA пробера **99%**. Внутренний SLO
**99,5%** взят из предыдущей работы. Панель считает
`100 * avg(avg_over_time(task_tracker_probe_success{app="task-tracker-prober"}[$sla_window]))`.
Окно выбирается в переменной **Окно SLA**; график показывает скользящий
показатель, а не итог календарного месяца. Отсутствующие измерения в среднее
не входят. Хранение VictoriaMetrics сейчас настроено на 7 дней, поэтому выбор
`30d` не подтверждает доступность за полный месяц: для этого нужны хранение
не менее 30 дней и накопленная история.

### Что снять для отчёта

Выбрать **Last 15 minutes**, обновление **15s**, **Окно SLA = 5m**.
Если minikube только запущен, дать метрикам накопиться 2–3 минуты. Пробер
создаёт регулярный API-трафик сам. Сделать шесть скриншотов с читаемыми
названиями панелей и выбранным периодом:

1. **Connections → Data sources → VictoriaMetrics**: тип `Prometheus`,
   внутренний URL и результат **Save & test**.
2. Дашборд Task Tracker: **Общее состояние** и **RED / Golden Signals** —
   статусы, RPS, HTTP-коды, задержки, процент и скорость ошибок.
3. Раздел **Доступность по проберу и SLA**: числовая доступность, график
   с линиями SLA/SLO, успешность и длительность проверок.
4. Раздел **Go runtime**: CPU, RSS/heap, goroutine, паузы GC.
5. PostgreSQL Exporter: верхние панели версии, счётчиков и экспортера.
   Выбрать `Namespace=default`, `App=postgres`, текущий `Instance`,
   `Database=task_tracker`.
6. Тот же PostgreSQL-дашборд, раздел **Database Stats**: сессии, транзакции,
   операции со строками, cache hit rate и блокировки.

Дополнительно записать скринкаст на 40–60 секунд: показать источник данных,
прокрутить дашборд приложения с остановкой на SLA, затем открыть
импортированный PostgreSQL-дашборд и показать графики Database Stats.
Пароль в запись не включать. [Отчёт с фактическими скриншотами и экспортами
дашбордов](grafana-submission/Отчёт.md) находится в `grafana-submission/`.

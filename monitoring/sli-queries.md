# Запросы SLI для vmui

Открыть vmui VictoriaMetrics и выбрать диапазон времени. Для итоговой проверки
используется окно `30d`; для короткого скринкаста заменить его на `5m`.

## 1. Доступность API, %

```promql
100 * sum(increase(task_tracker_http_requests_total{app="task-tracker",route=~".* /api/.*",status!~"5.."}[30d]))
/
clamp_min(sum(increase(task_tracker_http_requests_total{app="task-tracker",route=~".* /api/.*"}[30d])), 1)
```

Порог SLO: `99.5`; порог SLA: `99.0`.

## 2. Успешное создание задач, %

```promql
100 * sum(increase(task_tracker_http_requests_total{app="task-tracker",route="POST /api/tasks",status="201"}[30d]))
/
clamp_min(sum(increase(task_tracker_http_requests_total{app="task-tracker",route="POST /api/tasks"}[30d])), 1)
```

Порог SLO: `99.0`; порог SLA: `98.0`.

## 3. Запросы быстрее 500 мс, %

```promql
100 * sum(increase(task_tracker_http_request_duration_seconds_bucket{app="task-tracker",route=~".* /api/.*",le="0.5"}[30d]))
/
clamp_min(sum(increase(task_tracker_http_request_duration_seconds_count{app="task-tracker",route=~".* /api/.*"}[30d])), 1)
```

Порог SLO: `95.0`; порог SLA: `90.0`.

## 4. Доступность по синтетическому проберу, %

```promql
100 * avg_over_time(task_tracker_probe_success{app="task-tracker-prober"}[30d])
```

Внутренний порог SLO: `99.5`. В SLA пробер отдельно не включён.

Для отображения SLO и SLA поверх графика добавить в vmui ещё два запроса с
постоянными значениями соответствующих порогов. Например, для первого графика:

```promql
99.5
```

```promql
99.0
```

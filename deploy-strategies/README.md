# Запуск демонстрации стратегий

Для работы я использовал своё приложение Task Tracker, PostgreSQL, minikube и Envoy Gateway v1.10.0. Здесь описаны команды для повторного запуска, а отчёт с результатами находится в корневом README архива

## Подготовка

Нужны Docker Desktop, docker, minikube, kubectl, Python 3 и доступ в интернет. Все команды ниже выполняются из корня распакованного проекта

```bash
bash deploy-strategies/setup.sh
```

Скрипт собирает два образа, загружает их в minikube, запускает PostgreSQL с PVC, выполняет миграции и создаёт Gateway и по две реплики каждой версии. Для Rolling используются три реплики в отдельном Deployment

По умолчанию скрипт выделяет контейнеру minikube 8 CPU и 6 GiB RAM. На машине с меньшим количеством ядер можно указать другой лимит

```bash
MINIKUBE_CPUS=4 bash deploy-strategies/setup.sh
```

## Проверка всех стратегий

В первом терминале запускается проброс порта на Service прокси Envoy

```bash
bash deploy-strategies/forward.sh
```

После строки `Forwarding from 127.0.0.1:18888` во втором терминале можно проверить приложение и запустить демонстрацию

```bash
kubectl --context minikube -n task-strategies get pods -L version
curl -i http://127.0.0.1:18888/api/version
bash deploy-strategies/demo.sh all
```

Сценарий по очереди показывает Rolling, Blue/Green с откатом, Canary с весами 90/10, 50/50 и 0/100, A/B по заголовку и Shadow. Перед измерениями он ждёт применения маршрута в Envoy. Успешный прогон заканчивается строкой `ГОТОВО: all, все проверки PASS`

Можно запустить одну стратегию отдельно

```bash
bash deploy-strategies/demo.sh rolling
bash deploy-strategies/demo.sh blue-green
bash deploy-strategies/demo.sh canary
bash deploy-strategies/demo.sh ab
bash deploy-strategies/demo.sh shadow
```

Для ручной проверки A/B после применения этой стратегии используются два запроса

```bash
curl -s http://127.0.0.1:18888/api/version
curl -s -H 'x-user-group: beta' http://127.0.0.1:18888/api/version
```

## Логи и результаты

Новые логи автоматически сохраняются в `deploy-strategies/evidence/ДАТА-ВРЕМЯ-all`. В папке `deploy-strategies/evidence/recorded` внутри архива лежат логи прогона, который показан на видео

В `demo.log` записаны этапы и проверки, в `traffic.jsonl` есть каждый запрос с версией, подом и ID. Замена подов сохранена в `rolling-pods.log`, а зеркальные запросы можно сравнить в `shadow-v1.log` и `shadow-v2.log`. Итоговая таблица находится в `report.md`

Для завершения проброса порта достаточно нажать Ctrl+C в первом терминале. Скрипты не удаляют namespace и постоянный том с данными PostgreSQL

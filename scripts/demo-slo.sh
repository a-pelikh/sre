#!/bin/sh
set -eu

namespace="${NAMESPACE:-default}"
app_url="${APP_URL:-http://localhost:8080}"

restore_database() {
  kubectl --namespace "$namespace" scale deployment/postgres --replicas=1 >/dev/null
}
trap restore_database EXIT INT TERM

echo "1/4: создаём нормальный трафик"
i=0
while [ "$i" -lt 30 ]; do
  curl --silent --show-error --output /dev/null "$app_url/api/projects"
  i=$((i + 1))
done

echo "2/4: создаём ошибки пользовательских запросов"
i=0
while [ "$i" -lt 20 ]; do
  curl --silent --output /dev/null \
    --header 'Content-Type: application/json' \
    --data '{"project_id":0,"title":"","status":"bad"}' \
    "$app_url/api/tasks" || true
  i=$((i + 1))
done

echo "3/4: на 45 секунд отключаем PostgreSQL"
kubectl --namespace "$namespace" scale deployment/postgres --replicas=0
kubectl --namespace "$namespace" wait --for=delete pod -l app=postgres --timeout=60s || true

i=0
while [ "$i" -lt 20 ]; do
  curl --silent --max-time 3 --output /dev/null "$app_url/api/projects" || true
  i=$((i + 1))
done
sleep 45

echo "4/4: восстанавливаем PostgreSQL"
restore_database
kubectl --namespace "$namespace" rollout status deployment/postgres --timeout=120s
trap - EXIT INT TERM

echo "Готово. Подождите один интервал scrape и обновите графики vmui."

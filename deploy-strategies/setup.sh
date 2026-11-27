#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "$0")/common.sh"
for bin in docker minikube kubectl python3; do command -v "$bin" >/dev/null; done
mkdir -p "$HERE/evidence"
exec > >(tee "$HERE/evidence/setup.log") 2>&1
step "Minikube"
if ! minikube -p "$PROFILE" status >/dev/null 2>&1; then
  minikube -p "$PROFILE" start --driver=docker --cpus="${MINIKUBE_CPUS:-8}" --memory=6144
fi
# The existing cluster also runs earlier monitoring homework. Keep CPU headroom
# for its control plane, Envoy and the app's probes; update needs no restart.
docker update --cpus="${MINIKUBE_CPUS:-8}" "$PROFILE"
k get nodes
step "Envoy Gateway v1.10.0 (как в приложенном demo)"
if ! kubectl --context "$PROFILE" -n envoy-gateway-system get deployment envoy-gateway >/dev/null 2>&1; then
  kubectl --context "$PROFILE" apply --server-side -f \
    https://github.com/envoyproxy/gateway/releases/download/v1.10.0/install.yaml
fi
kubectl --context "$PROFILE" -n envoy-gateway-system rollout status deployment/envoy-gateway --timeout=300s
step "Сборка двух версий собственного приложения"
for version in v1 v2; do
  docker build -t "task-tracker:strat-$version" \
    --build-arg "APP_VERSION=${version}.0.0" -f "$HERE/Dockerfile" "$ROOT"
  minikube -p "$PROFILE" image load "task-tracker:strat-$version"
done
step "Отдельный namespace, PostgreSQL с PVC и Gateway API"
k apply -f "$HERE/k8s/00-namespace.yaml"
k apply -f "$HERE/k8s/01-postgres.yaml"
k rollout status deployment/postgres --timeout=240s
k apply -f "$HERE/k8s/02-migrate.yaml"
k wait --for=condition=complete job/task-tracker-migrate --timeout=180s
k apply -f "$HERE/k8s/03-gateway.yaml"
k wait --for=condition=Accepted gateway/task-tracker --timeout=180s
k apply -f "$HERE/k8s/apps/v1.yaml" -f "$HERE/k8s/apps/v2.yaml"
k rollout status deployment/task-tracker-v1 --timeout=180s
k rollout status deployment/task-tracker-v2 --timeout=180s
route blue
k get pods,svc,gateway,httproute
step "Готово. В другом терминале: bash deploy-strategies/forward.sh"

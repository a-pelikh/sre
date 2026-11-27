#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "$0")/common.sh"
for attempt in $(seq 1 90); do
  service="$(kubectl --context "$PROFILE" -n envoy-gateway-system get svc \
    -l gateway.envoyproxy.io/owning-gateway-name=task-tracker,gateway.envoyproxy.io/owning-gateway-namespace="$NS" \
    -o jsonpath='{.items[0].metadata.name}' 2>/dev/null || true)"
  [ -z "$service" ] || break
  sleep 2
done
[ -n "$service" ] || { echo 'Envoy Service не найден. Сначала setup.sh.' >&2; exit 1; }
kubectl --context "$PROFILE" -n envoy-gateway-system rollout status "deployment/$service" --timeout=300s
echo "Трафик: localhost:18888 -> Envoy ($service) -> HTTPRoute -> Task Tracker"
mkdir -p "$HERE/evidence"
exec python3 "$HERE/port_forward.py" "$PROFILE" "$service" "$HERE/evidence/port-forward.log"

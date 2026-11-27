#!/usr/bin/env bash
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"
NS=task-strategies
PROFILE="${PROFILE:-minikube}"
GW_URL="${GW_URL:-http://127.0.0.1:18888}"
k() { kubectl --context "$PROFILE" -n "$NS" "$@"; }
step() { printf '\n=== %s | %s ===\n' "$(date '+%Y-%m-%dT%H:%M:%S%z')" "$*"; }
route() {
  k apply -f "$HERE/k8s/routes/$1.yaml"
  # Wait for status belonging to the new generation, not stale Accepted=True.
  local attempt
  for attempt in $(seq 1 60); do
    if k get httproute task-tracker -o json | python3 -c '
import json,sys
r=json.load(sys.stdin); g=r["metadata"]["generation"]
parents=r.get("status",{}).get("parents",[])
ok=any(all(any(c["type"]==t and c["status"]=="True" and c.get("observedGeneration")==g for c in p.get("conditions",[])) for t in ("Accepted","ResolvedRefs")) for p in parents)
sys.exit(0 if ok else 1)
'; then
      # HTTPRoute status acknowledges controller reconciliation; allow xDS propagation.
      sleep 3
      if [ -n "${RUN:-}" ]; then
        python3 "$HERE/wait_route.py" "$GW_URL" "$1"
      fi
      k get httproute task-tracker -o wide
      k get httproute task-tracker -o jsonpath='{.spec.rules}{"\n"}'
      if [ -n "${RUN:-}" ]; then
        k get httproute task-tracker -o yaml > "$RUN/route-$1.yaml"
      fi
      return
    fi
    sleep 1
  done
  k get httproute task-tracker -o yaml
  return 1
}
sample() {
  python3 "$HERE/sample.py" --url "$GW_URL" --output "$RUN/traffic.jsonl" "$@"
  sleep "${DEMO_PAUSE:-3}"
}

#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "$0")/common.sh"
CASE="${1:-all}"
case "$CASE" in all|rolling|blue-green|canary|ab|shadow) ;; *) echo 'Использование: demo.sh [all|rolling|blue-green|canary|ab|shadow]' >&2; exit 2;; esac
RUN="$HERE/evidence/$(date '+%Y%m%d-%H%M%S')-$CASE"
mkdir -p "$RUN"
exec > >(tee "$RUN/demo.log") 2>&1
WATCH_PID=
TRAFFIC_PID=
cleanup() {
  if [ -n "$WATCH_PID" ]; then kill "$WATCH_PID" 2>/dev/null || true; fi
  if [ -n "$TRAFFIC_PID" ]; then kill "$TRAFFIC_PID" 2>/dev/null || true; fi
}
trap cleanup EXIT
trap 'exit 130' INT TERM
step "Task Tracker / $CASE / логи: $RUN"
curl --fail --silent --show-error --max-time 5 --retry 6 --retry-delay 2 --retry-connrefused "$GW_URL/health/ready"
k rollout status deployment/task-tracker-v1 --timeout=180s
k rollout status deployment/task-tracker-v2 --timeout=180s
route blue
python3 "$HERE/state.py" --url "$GW_URL" --file "$RUN/state.json" --create --expected v1.0.0

rolling() {
  step '1. Rolling: три реплики v1, maxSurge=1, maxUnavailable=0'
  k apply -f "$HERE/k8s/apps/rolling-v1.yaml"
  k rollout status deployment/task-tracker-rolling --timeout=180s
  route rolling
  sample --phase rolling-before --count 20 --expected v1.0.0
  kubectl --context "$PROFILE" -n "$NS" get pods -l app=task-tracker-rolling -L version -w > "$RUN/rolling-pods.log" &
  WATCH_PID=$!
  python3 "$HERE/sample.py" --url "$GW_URL" --output "$RUN/traffic.jsonl" --phase rolling-during --count 180 --interval 0.25 --require-mix &
  TRAFFIC_PID=$!
  sleep 2
  step 'Rolling: обновляем образ на v2; трафик продолжает идти'
  k apply -f "$HERE/k8s/apps/rolling-v2.yaml"
  k rollout status deployment/task-tracker-rolling --timeout=180s
  wait "$TRAFFIC_PID"
  TRAFFIC_PID=
  kill "$WATCH_PID" 2>/dev/null || true
  wait "$WATCH_PID" 2>/dev/null || true
  WATCH_PID=
  sample --phase rolling-after --count 30 --expected v2.0.0
  cat "$RUN/rolling-pods.log"
  python3 "$HERE/state.py" --url "$GW_URL" --file "$RUN/state.json" --expected v2.0.0
}
blue_green() {
  step '2. Blue/Green: blue=v1 -> green=v2 -> откат blue=v1'
  route blue
  sample --phase blue-before --count 40 --expected v1.0.0
  route green
  sample --phase green-switch --count 60 --expected v2.0.0
  python3 "$HERE/state.py" --url "$GW_URL" --file "$RUN/state.json" --expected v2.0.0
  route blue
  sample --phase blue-rollback --count 40 --expected v1.0.0
  python3 "$HERE/state.py" --url "$GW_URL" --file "$RUN/state.json" --expected v1.0.0
}
canary() {
  step '3. Canary: веса v1/v2 90/10 -> 50/50 -> 0/100'
  route canary-90-10
  sample --phase canary-90-10 --count 300 --v2-share 0.1
  route canary-50-50
  sample --phase canary-50-50 --count 300 --v2-share 0.5
  route canary-0-100
  sample --phase canary-0-100 --count 100 --expected v2.0.0
}
ab() {
  step '4. A/B: заголовок x-user-group: beta -> v2; без него -> v1'
  route ab
  sample --phase ab-default --count 40 --expected v1.0.0
  sample --phase ab-beta --count 40 --beta --expected v2.0.0
}
shadow() {
  step '5. Shadow: пользователю v1; копия GET-запроса в v2'
  route shadow
  sample --phase shadow --count 40 --expected v1.0.0
  sleep 2
  for v in v1 v2; do
    k logs -l "app=task-tracker-$v" --prefix --tail=-1 --max-log-requests=10 > "$RUN/shadow-$v.log"
  done
  python3 - "$RUN" <<'PY'
import json, pathlib, sys
p = pathlib.Path(sys.argv[1])
ids = {r['demo_id'] for r in map(json.loads, (p/'traffic.jsonl').read_text().splitlines()) if r['phase']=='shadow'}
for v in ['v1', 'v2']:
    found = {}
    for line in (p/f'shadow-{v}.log').read_text().splitlines():
        start = line.find('{')
        if start < 0: continue
        r = json.loads(line[start:])
        if r.get('demo_id') in ids:
            assert r['version'] == v + '.0.0', r
            found[r['demo_id']] = r
    print(f'SHADOW {v}: {len(found)}/{len(ids)} matching request IDs')
    for r in list(found.values())[:3]: print(json.dumps(r, ensure_ascii=False))
    assert ids <= found.keys(), f'Missing mirrored requests on {v}'
print('CHECK: PASS — клиент получил только v1, все 40 ID есть в логах v1 и v2')
PY
}
if [ "$CASE" = all ]; then
  rolling
  blue_green
  canary
  ab
  shadow
else
  "${CASE//-/_}"
fi
k get pods -L version -o wide > "$RUN/pods.txt"
k get deployments,services,gateway,httproute -o yaml > "$RUN/resources.yaml"
k get events --sort-by=.metadata.creationTimestamp > "$RUN/events.txt"
k logs -l lab=task-strategies --prefix --tail=-1 --max-log-requests=15 > "$RUN/application.log"
python3 "$HERE/summarize.py" "$RUN"
step "ГОТОВО: $CASE, все проверки PASS. Логи: $RUN"

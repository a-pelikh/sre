#!/usr/bin/env python3
import collections
import json
from pathlib import Path
import sys

run = Path(sys.argv[1])
phases = collections.defaultdict(list)
for line in (run / 'traffic.jsonl').read_text().splitlines():
    record = json.loads(line)
    phases[record['phase']].append(record)
text = ['# Результаты прогона', '', f'Каталог: `{run.name}`', '',
        '| Этап | Запросы | v1 | v2 | Ошибки | Поды |',
        '|---|---:|---:|---:|---:|---:|']
for phase, records in phases.items():
    versions = collections.Counter(r.get('version') for r in records)
    errors = sum(bool(r.get('error')) or r.get('status') != 200 for r in records)
    pods = {r.get('pod') for r in records if r.get('pod')}
    text.append(f'| {phase} | {len(records)} | {versions["v1.0.0"]} | {versions["v2.0.0"]} | {errors} | {len(pods)} |')
text += ['', 'Доли Canary получены на конечной выборке, веса находятся в `route-canary-*.yaml`', '',
         'Дополнительные доказательства:', '',
         '- `demo.log`: результаты проверок, Blue/Green с откатом и чтение общей задачи из разных подов',
         '- `traffic.jsonl`: каждый клиентский запрос, время, версия, под и корреляционный ID',
         '- `rolling-pods.log`: постепенная замена реплик',
         '- `shadow-v1.log`, `shadow-v2.log`: те же ID в обеих версиях при ответах клиенту только от v1',
         '- `resources.yaml`, `route-*.yaml`, `pods.txt`, `events.txt`: состояние Kubernetes', '']
(run / 'report.md').write_text('\n'.join(text))
print(f'Отчёт: {run / "report.md"}')

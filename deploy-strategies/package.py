#!/usr/bin/env python3
"""Package only this homework's source, successful evidence and the supplied video."""
import argparse
import hashlib
import json
from pathlib import Path
import zipfile

here = Path(__file__).resolve().parent
root = here.parent
parser = argparse.ArgumentParser()
parser.add_argument('video', type=Path)
parser.add_argument('--run', type=Path, help='Каталог успешного demo.sh all; по умолчанию последний')
args = parser.parse_args()
video = args.video.expanduser().resolve()
if not video.is_file() or video.suffix.lower() not in {'.mov', '.mp4', '.mkv', '.webm'}:
    parser.error('Укажите существующий видеофайл .mov/.mp4/.mkv/.webm')
runs = sorted((here / 'evidence').glob('*-all'))
run = args.run.resolve() if args.run else (runs[-1] if runs else None)
if run is None or not (run / 'demo.log').is_file():
    parser.error('Сначала выполните demo.sh all')
if 'ГОТОВО: all, все проверки PASS.' not in (run / 'demo.log').read_text():
    parser.error('Выбранный прогон не завершился успешно')
required = {'rolling-before', 'rolling-during', 'rolling-after', 'blue-before', 'green-switch',
            'blue-rollback', 'canary-90-10', 'canary-50-50', 'canary-0-100', 'ab-default', 'ab-beta', 'shadow'}
records = [json.loads(line) for line in (run / 'traffic.jsonl').read_text().splitlines()]
if required - {r['phase'] for r in records} or any(r.get('error') or r.get('status') != 200 for r in records):
    parser.error('Неполные результаты или ошибки запросов; повторите demo.sh all')
archive = root / 'task-tracker-deployment-strategies-submission.zip'
if archive.exists():
    parser.error(f'Архив уже существует: {archive}; переименуйте его перед новой сборкой')
prefix = 'task-tracker-deployment-strategies/'
entries = {}
entries['README.md'] = root / 'Отчёт-стратегии.md'
entries['Отчёт-стратегии.md'] = root / 'Отчёт-стратегии.md'
for folder in ['cmd', 'internal', 'web']:
    for path in (root / folder).rglob('*'):
        if path.is_file() and path.suffix in {'.go', '.sql', '.html', '.css', '.js'}:
            entries[str(path.relative_to(root))] = path
for name in ['go.mod', 'go.sum', '.dockerignore']:
    entries[name] = root / name
for path in here.rglob('*'):
    if path.is_file() and 'evidence' not in path.relative_to(here).parts and '__pycache__' not in path.parts and path.name != '.DS_Store':
        entries[str(path.relative_to(root))] = path
for path in run.iterdir():
    if path.is_file():
        entries['deploy-strategies/evidence/recorded/' + path.name] = path
for name in ['setup.log', 'port-forward.log']:
    path = here / 'evidence' / name
    if path.exists():
        entries['deploy-strategies/evidence/' + name] = path
entries['video/demo' + video.suffix.lower()] = video
checksums = []
with zipfile.ZipFile(archive, 'w', compression=zipfile.ZIP_DEFLATED) as output:
    for name, path in sorted(entries.items()):
        output.write(path, prefix + name)
        digest = hashlib.sha256()
        with path.open('rb') as source:
            for chunk in iter(lambda: source.read(1024 * 1024), b''):
                digest.update(chunk)
        checksums.append(digest.hexdigest() + '  ' + name)
    output.writestr(prefix + 'SHA256SUMS', '\n'.join(checksums) + '\n')
print(archive)
print(f'{len(entries)} файлов + SHA256SUMS; {archive.stat().st_size / 1024**2:.1f} MiB')

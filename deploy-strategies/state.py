#!/usr/bin/env python3
"""Create via v1, read the same persistent task through multiple pods/versions."""
import argparse
import datetime
import json
from pathlib import Path
import urllib.request

parser = argparse.ArgumentParser()
parser.add_argument('--url', required=True)
parser.add_argument('--file', required=True)
parser.add_argument('--create', action='store_true')
parser.add_argument('--expected', required=True)
args = parser.parse_args()


def call(path, body=None):
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(args.url + path, data=data, headers={
        'Host': 'task-tracker.local', 'Content-Type': 'application/json', 'X-Demo-ID': 'shared-state'})
    with urllib.request.urlopen(request, timeout=5) as response:
        return json.load(response), response.headers['X-App-Version'], response.headers['X-Pod-Name']


if args.create:
    project, version, _ = call('/api/projects', {'name': 'Deployment strategies ' + datetime.datetime.now().isoformat()})
    assert version == 'v1.0.0', version
    task, version, _ = call('/api/tasks', {'project_id': project['id'], 'title': 'State survives deployment', 'status': 'todo'})
    Path(args.file).write_text(json.dumps(task, indent=2) + '\n')
else:
    task = json.loads(Path(args.file).read_text())
pods = set()
for _ in range(16):
    actual, version, pod = call(f'/api/tasks/{task["id"]}')
    assert actual == task, (actual, task)
    assert version == args.expected, version
    pods.add(pod)
print(f'SHARED STATE: task={task["id"]} version={args.expected} pods={sorted(pods)}')
assert len(pods) >= 2, 'Expected reads from at least two replicas'
print('CHECK: PASS — одна задача прочитана из PostgreSQL через несколько подов')

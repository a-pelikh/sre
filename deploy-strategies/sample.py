#!/usr/bin/env python3
"""Traffic through Envoy. All requests and failures are saved as JSON Lines."""
import argparse
import collections
import concurrent.futures
import datetime
import json
from pathlib import Path
import time
import urllib.request
import uuid


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--url', default='http://127.0.0.1:18888')
    parser.add_argument('--output', required=True)
    parser.add_argument('--phase', required=True)
    parser.add_argument('--count', type=int, default=200)
    parser.add_argument('--interval', type=float, default=0)
    parser.add_argument('--beta', action='store_true')
    parser.add_argument('--expected', choices=['v1.0.0', 'v2.0.0'])
    parser.add_argument('--v2-share', type=float)
    parser.add_argument('--require-mix', action='store_true')
    args = parser.parse_args()
    batch = f'{args.phase}-{uuid.uuid4().hex[:8]}'

    def request(index):
        record = {'timestamp': datetime.datetime.now().astimezone().isoformat(),
                  'phase': args.phase, 'demo_id': f'{batch}-{index:04d}'}
        headers = {'Host': 'task-tracker.local', 'X-Demo-ID': record['demo_id']}
        if args.beta:
            headers['x-user-group'] = 'beta'
        try:
            req = urllib.request.Request(args.url + '/api/version', headers=headers)
            with urllib.request.urlopen(req, timeout=5) as response:
                record.update(status=response.status, **json.load(response))
                if response.headers.get('X-App-Version') != record['version']:
                    raise ValueError('Version header and response disagree')
        except Exception as error:
            record['error'] = str(error)
        return record

    versions, pods, errors = collections.Counter(), collections.Counter(), 0
    seen = set()
    Path(args.output).parent.mkdir(parents=True, exist_ok=True)
    with open(args.output, 'a') as output, concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        if args.interval:
            def paced():
                for i in range(args.count):
                    yield request(i)
                    time.sleep(args.interval)
            records = paced()
        else:
            records = pool.map(request, range(args.count))
        for i, record in enumerate(records):
            output.write(json.dumps(record, ensure_ascii=False) + '\n')
            output.flush()
            if record.get('error') or record.get('status') != 200:
                errors += 1
                print('ERROR', json.dumps(record), flush=True)
                continue
            versions[record['version']] += 1
            pods[record['pod']] += 1
            identity = (record['version'], record['pod'])
            if identity not in seen or i < 5 or (args.interval and i % 20 == 0):
                print(f"{record['timestamp']} {record['version']:8} {record['pod']} id={record['demo_id']}", flush=True)
            seen.add(identity)

    print(f'PHASE={args.phase} N={args.count} ERRORS={errors}', flush=True)
    for version, count in sorted(versions.items()):
        print(f'  {version}: {count}/{args.count} = {100 * count / args.count:.1f}%')
    print('  pods: ' + ', '.join(f'{pod}={count}' for pod, count in sorted(pods.items())))
    ok = errors == 0 and sum(versions.values()) == args.count
    if args.expected:
        ok = ok and versions[args.expected] == args.count
    if args.require_mix:
        ok = ok and versions['v1.0.0'] > 0 and versions['v2.0.0'] > 0
    if args.v2_share is not None:
        observed = versions['v2.0.0'] / args.count
        ok = ok and abs(observed - args.v2_share) <= 0.12
        if 0 < args.v2_share < 1:
            ok = ok and versions['v1.0.0'] > 0 and versions['v2.0.0'] > 0
    print('CHECK: ' + ('PASS' if ok else 'FAIL'), flush=True)
    return 0 if ok else 1


if __name__ == '__main__':
    raise SystemExit(main())

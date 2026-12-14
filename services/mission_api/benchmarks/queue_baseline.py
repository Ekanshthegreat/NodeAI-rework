"""Serial database lifecycle baseline; use an empty, disposable migrated database."""
import argparse
import importlib.metadata
import json
import math
import os
import platform
import resource
import sys
import time
from pathlib import Path

from sqlalchemy import func, select, text

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from nodeai_missions.models import Mission
from nodeai_missions.store import Store


def percentile(values, fraction):
    ordered = sorted(values)
    return round(ordered[max(0, math.ceil(len(ordered) * fraction) - 1)], 3)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--samples', type=int, default=200)
    parser.add_argument('--warmup', type=int, default=20)
    args = parser.parse_args()
    if not 1 <= args.samples <= 10000 or not 0 <= args.warmup <= 1000:
        parser.error('Use 1–10000 samples and 0–1000 warmup cycles')
    store = Store(os.environ['NODEAI_BENCHMARK_DATABASE_URL'])
    try:
        with store.engine.connect() as connection:
            if connection.scalar(select(func.count()).select_from(Mission)):
                parser.error('Database must be empty; this tool never deletes existing missions')
            database_version = connection.scalar(text('SHOW server_version'))
        timings = {name: [] for name in ('submit', 'claim', 'running', 'complete')}
        cpu_started = time.process_time()
        started = None
        for index in range(args.warmup + args.samples):
            if index == args.warmup:
                started = time.perf_counter()
                cpu_started = time.process_time()
            def measured(name, operation):
                before = time.perf_counter()
                value = operation()
                if index >= args.warmup:
                    timings[name].append((time.perf_counter() - before) * 1000)
                return value
            mission, created = measured('submit', lambda: store.submit(f'baseline-{index}', {
                'robot_id': 'baseline-robot', 'targets': [{'x': 1, 'y': 2, 'yaw': 0}],
            }))
            owned = measured('claim', lambda: store.claim('baseline-worker', ['baseline-robot']))
            if not created or owned is None or owned['id'] != mission['id']:
                raise RuntimeError('Lifecycle baseline lost its submitted mission')
            measured('running', lambda: store.report(owned['id'], owned['worker_id'],
                owned['dispatch_token'], 'running', 'Benchmark fixture, no robot command'))
            result = measured('complete', lambda: store.report(owned['id'], owned['worker_id'],
                owned['dispatch_token'], 'succeeded', 'Benchmark fixture, no robot command'))
            if result['state'] != 'succeeded':
                raise RuntimeError('Lifecycle baseline did not reach success')
        elapsed = time.perf_counter() - started
        print(json.dumps({
            'workload': 'Serial submit/claim/running/succeeded through Store; one robot; no HTTP or ROS',
            'samples': args.samples, 'warmup': args.warmup,
            'elapsed_seconds': round(elapsed, 3),
            'lifecycle_cycles_per_second': round(args.samples / elapsed, 2),
            'latency_ms': {name: {'p50': percentile(values, .5), 'p95': percentile(values, .95),
                                  'p99': percentile(values, .99)} for name, values in timings.items()},
            'client_cpu_seconds': round(time.process_time() - cpu_started, 3),
            'client_peak_rss_bytes': resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * (1024 if sys.platform == 'linux' else 1),
            'runtime': {'python': platform.python_version(), 'system': platform.system(),
                        'machine': platform.machine(), 'visible_cpus': os.cpu_count(),
                        'postgresql': database_version,
                        'sqlalchemy': importlib.metadata.version('sqlalchemy'),
                        'psycopg': importlib.metadata.version('psycopg')},
            'limits': 'Single local Docker database; no contention, network fault or physical robot; RSS includes warmup/imports; server CPU and memory not measured',
        }, indent=2))
    finally:
        store.engine.dispose()


if __name__ == '__main__':
    main()

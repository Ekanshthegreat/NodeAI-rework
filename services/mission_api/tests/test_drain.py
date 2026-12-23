"""Exercise worker shutdown over HTTP and WebSocket, with real process signals."""
from contextlib import contextmanager
import json
import os
import socket
import subprocess
import sys
from threading import Event, Thread
import time

import uvicorn
from websockets.exceptions import ConnectionClosed
from websockets.sync.server import serve

from test_api import submit


def until(check, timeout=30):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        value = check()
        if value:
            return value
        time.sleep(0.1)
    raise AssertionError(f'timed out waiting for {check.__name__}')


@contextmanager
def api_server(app, host):
    with socket.socket() as listener:
        listener.bind((host, 0))
        server = uvicorn.Server(uvicorn.Config(app, log_level='warning'))
        thread = Thread(target=server.run, kwargs={'sockets': [listener]}, daemon=True)
        thread.start()
        try:
            until(lambda: server.started)
            yield f'http://{host}:{listener.getsockname()[1]}'
        finally:
            server.should_exit = True
            thread.join(timeout=5)


@contextmanager
def local_worker(api, bridge, name):
    env = dict(os.environ, NODEAI_API_URL=api, NODEAI_BRIDGE_URL=bridge,
               NODEAI_WORKER_TOKEN='worker-test-token', NODEAI_WORKER_ID=name)
    env.pop('NODEAI_AMQP_URL', None)
    with subprocess.Popen([sys.executable, '-m', 'nodeai_missions.worker'],
                          cwd=os.path.dirname(os.path.dirname(__file__)), env=env) as process:
        try:
            yield process.terminate
            assert process.wait(timeout=15) == 0
        finally:
            if process.poll() is None:
                process.kill()


def kubectl(*args):
    return subprocess.check_output(
        ['kubectl', '--context=kind-nodeai-drain', '-n', 'nodeai-test', *args],
        text=True, timeout=45).strip()


@contextmanager
def cluster_worker(api, bridge, name):
    deployment = 'deployment/nodeai-worker'
    kubectl('set', 'env', deployment, f'NODEAI_API_URL={api}', f'NODEAI_BRIDGE_URL={bridge}')
    kubectl('scale', deployment, '--replicas=1')
    pod = None

    def drain():
        nonlocal pod
        pod = kubectl('get', 'pods', '-l', 'app=nodeai-worker', '-o', 'name')
        assert pod.startswith('pod/') and '\n' not in pod
        kubectl('scale', deployment, '--replicas=0')
        # A deletion timestamp can precede kubelet delivery of SIGTERM.
        if name == 'first':
            until(lambda: 'worker draining: claims disabled' in kubectl('logs', pod), timeout=20)

    try:
        kubectl('rollout', 'status', deployment, '--timeout=35s')
        yield drain
        assert pod
        kubectl('wait', '--for=delete', pod, '--timeout=30s')
    finally:
        kubectl('scale', deployment, '--replicas=0')


def test_drain_and_replace(app, client, operator):
    first = submit(client, operator, 'first').json()['id']
    second = submit(client, operator, 'second').json()['id']
    release = Event()
    commands = []

    def bridge(ws):
        robot = dict(id='agv1', ready=True, state='idle', request_id=None)
        try:
            ws.send(json.dumps(dict(version=1, type='hello', robots=['agv1'])))
            ws.send(json.dumps(dict(version=1, type='robots', robots=[robot])))
            command = json.loads(ws.recv(timeout=5))
            commands.append(command['request_id'])
            reply = dict(version=1, type='navigation', robot_id='agv1',
                         request_id=command['request_id'])
            ws.send(json.dumps(dict(**reply, state='accepted')))
            if release.wait(timeout=60):
                ws.send(json.dumps(dict(**reply, state='succeeded')))
        except ConnectionClosed:
            return  # An idle poll disconnects without sending a command.

    def read(mission):
        return client.get(f'/missions/{mission}', headers=operator).raise_for_status().json()

    gateway = os.getenv('NODEAI_KIND_GATEWAY')
    host = gateway or '127.0.0.1'
    worker = cluster_worker if gateway else local_worker
    with api_server(app, host) as api, serve(bridge, host, 0) as server:
        url = f'ws://{host}:{server.socket.getsockname()[1]}'
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with worker(api, url, 'first') as stop:
                until(lambda: read(first)['state'] == 'running')
                stop()
                release.set()
            assert read(first)['state'] == 'succeeded'
            assert read(second)['state'] == 'queued'
            assert len(commands) == 1
            with worker(api, url, 'replacement') as stop:
                until(lambda: read(second)['state'] == 'succeeded')
                stop()
            assert read(first)['worker_id'] != read(second)['worker_id']
            assert len(commands) == len(set(commands)) == 2
        finally:
            release.set()
    thread.join(timeout=5)

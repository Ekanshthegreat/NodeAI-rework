"""Kill a real worker after bridge receipt, before a navigation reply."""
import json
import multiprocessing
import os
from queue import Queue
from threading import Event, Thread
import uuid

from fastapi.testclient import TestClient
from sqlalchemy import func, update
from websockets.exceptions import ConnectionClosed
from websockets.sync.server import serve

from nodeai_missions.api import create_app
from nodeai_missions.models import Mission
from nodeai_missions.worker import run_once
from test_api import submit


def dispatch(url):
    # A separate API instance shares PostgreSQL, never the parent's connections.
    app = create_app(os.environ['NODEAI_TEST_DATABASE_URL'], 'operator-test-token', 'worker-test-token')
    with TestClient(app) as client:
        run_once(client, 'worker-test-token', 'original', url)


def test_worker_dies_before_bridge_reply(app, client, operator):
    first = submit(client, operator).json()
    second = submit(client, operator, 'second').json()
    received = Queue()

    def bridge(ws):
        # Even a replacement sees an idle robot. Only the database knows that
        # the previous command may still be executing.
        ws.send(json.dumps(dict(version=1, type='hello', robots=['agv1'])))
        robot = dict(id='agv1', ready=True, state='idle', request_id=None)
        ws.send(json.dumps(dict(version=1, type='robots', robots=[robot])))
        try:
            raw = ws.recv(timeout=10)
        except ConnectionClosed:
            return
        command = json.loads(raw)
        received.put(command)
        if allow_reply.is_set():
            ws.send(json.dumps(dict(version=1, type='navigation', robot_id='agv1',
                                    request_id=command['request_id'], state='succeeded')))
        else:
            try:
                ws.recv(timeout=10)
            except ConnectionClosed:
                return

    allow_reply = Event()
    with serve(bridge, '127.0.0.1', 0) as server:
        url = f'ws://127.0.0.1:{server.socket.getsockname()[1]}'
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        child = multiprocessing.get_context('spawn').Process(target=dispatch, args=(url,))
        child.start()
        try:
            command = received.get(timeout=15)
        finally:
            child.kill()
            child.join(timeout=5)
        assert not child.is_alive()
        path = f"/missions/{first['id']}"
        assert client.get(path, headers=operator).json()['state'] == 'dispatching'

        def replace():
            return run_once(client, 'worker-test-token', 'replacement', url, deadline_seconds=3)

        assert replace() is None
        with app.state.store.engine.begin() as db:
            db.execute(update(Mission).where(Mission.id == uuid.UUID(first['id']))
                       .values(lease_until=func.now()))
        assert app.state.store.expire_leases() == 1
        assert replace() is None
        assert received.empty()
        history = client.get(path + '/events', headers=operator).json()
        assert [event['state'] for event in history] == ['queued', 'dispatching', 'unknown']

        # The fixture operator supplies independent evidence of completion.
        client.post(path + '/reconcile', headers=operator, json={
            'state': 'succeeded', 'expected_version': history[-1]['version'],
            'reason': 'Fixture operator verified arrival at the target',
        }).raise_for_status()
        allow_reply.set()
        result = replace()
        assert result['id'] == second['id']
        assert result['state'] == 'succeeded'
        assert received.get(timeout=2)['request_id'] != command['request_id']
        assert received.empty()
    thread.join(timeout=5)

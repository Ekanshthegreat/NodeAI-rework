import json
import pytest
from nodeai_missions.worker import run_once
from test_api import submit, claim


class Bridge:
    def __init__(self, fail_send=False):
        self.sent = []
        self.fail_send = fail_send
        self.messages = [dict(version=1, type='hello', robots=['agv1'], capabilities=['navigate','waypoints','cancel']),
            dict(version=1, type='robots', robots=[dict(id='agv1', ready=True, request_id=None, state='idle')])]
    def __enter__(self): return self
    def __exit__(self, *_): pass
    def send(self, text):
        self.sent.append(json.loads(text))
        if self.fail_send: raise OSError('connection lost after write')
        request = self.sent[-1]
        self.messages.extend(dict(version=1, type='navigation', robot_id=request['robot_id'],
            request_id=request['request_id'], state=state, error=None) for state in ['accepted', 'running', 'succeeded'])
    def recv(self, timeout): return json.dumps(self.messages.pop(0))


def test_claimed_mission_is_sent_once_and_reaches_terminal_state(client, operator, worker):
    mission = submit(client, operator).json()
    bridge = Bridge()
    result = run_once(client, 'worker-test-token', 'worker1', 'ws://fixture', socket_factory=lambda *a, **kw: bridge)
    assert result['id'] == mission['id']
    assert result['state'] == 'succeeded'
    assert len(bridge.sent) == 1
    assert bridge.sent[0]['request_id'] == result['dispatch_token']
    assert claim(client, worker).status_code == 204


def test_uncertain_send_is_never_retried_and_holds_the_robot(client, operator, worker):
    submit(client, operator)
    submit(client, operator, 'second')
    bridge = Bridge(fail_send=True)
    result = run_once(client, 'worker-test-token', 'worker1', 'ws://fixture', socket_factory=lambda *a, **kw: bridge)
    assert result['state'] == 'unknown'
    assert len(bridge.sent) == 1
    assert claim(client, worker).status_code == 204


def test_incomplete_snapshot_cannot_claim_a_persisted_mission(client, operator, worker):
    submit(client, operator)
    bridge = Bridge()
    bridge.messages[1]['robots'] = []
    with pytest.raises(ValueError, match='full bridge'):
        run_once(client, 'worker-test-token', 'worker1', 'ws://fixture', socket_factory=lambda *a, **kw: bridge)
    assert bridge.sent == []
    assert claim(client, worker).status_code == 200


def test_regular_robot_telemetry_does_not_starve_worker_lease_renewal(client, operator, monkeypatch):
    submit(client, operator)
    now = [0.0]
    bridge = Bridge()
    original_send, original_recv = bridge.send, bridge.recv
    def send(text):
        original_send(text)
        bridge.messages[0:0] = [dict(version=1, type='robots', robots=[]) for _ in range(12)]
    def recv(timeout):
        now[0] += 1
        return original_recv(timeout)
    bridge.send, bridge.recv = send, recv
    original_post = client.post
    renewed = []
    def post(url, **kwargs):
        if url.endswith('/heartbeat'): renewed.append(url)
        return original_post(url, **kwargs)
    monkeypatch.setattr(client, 'post', post)
    result = run_once(client, 'worker-test-token', 'worker1', 'ws://fixture',
                      socket_factory=lambda *a, **kw: bridge, clock=lambda: now[0])
    assert result['state'] == 'succeeded'
    assert len(renewed) >= 2
    assert len(bridge.sent) == 1


def test_expired_readiness_after_claim_sends_nothing(client, operator, worker, monkeypatch):
    submit(client, operator)
    now = [0.0]
    bridge = Bridge()
    original_post = client.post
    def post(url, **kwargs):
        response = original_post(url, **kwargs)
        if url == '/worker/claim': now[0] += 3
        return response
    monkeypatch.setattr(client, 'post', post)

    result = run_once(client, 'worker-test-token', 'worker1', 'ws://fixture',
                      socket_factory=lambda *a, **kw: bridge, clock=lambda: now[0])
    assert result['state'] == 'unknown'
    assert bridge.sent == []
    assert claim(client, worker, 'replacement').status_code == 204


def test_lost_claim_reply_does_not_allow_restart_to_redispatch(client, app, operator, worker, monkeypatch):
    import uuid
    from datetime import datetime, timedelta, timezone
    import httpx
    from sqlalchemy import update
    from nodeai_missions.models import Mission

    mission = submit(client, operator).json()
    original_post = client.post
    def lose_reply(url, **kwargs):
        response = original_post(url, **kwargs)
        if url == '/worker/claim' and response.status_code == 200:
            raise httpx.ReadTimeout('Claim committed, but reply was lost')
        return response
    bridge = Bridge()
    with monkeypatch.context() as patch:
        patch.setattr(client, 'post', lose_reply)
        with pytest.raises(httpx.ReadTimeout):
            run_once(client, 'worker-test-token', 'worker1', 'ws://fixture',
                     socket_factory=lambda *a, **kw: bridge)
    assert bridge.sent == []
    current = client.get(f"/missions/{mission['id']}", headers=operator).json()
    assert current['state'] == 'dispatching'

    with app.state.store.engine.begin() as connection:
        connection.execute(update(Mission).where(Mission.id == uuid.UUID(mission['id']))
            .values(lease_until=datetime.now(timezone.utc) - timedelta(seconds=1)))
    restarted_bridge = Bridge()  # A fresh idle snapshot is not proof of a safe retry.
    result = run_once(client, 'worker-test-token', 'replacement', 'ws://fixture',
                      socket_factory=lambda *a, **kw: restarted_bridge)
    assert result is None
    assert restarted_bridge.sent == []
    assert claim(client, worker, 'third-worker').status_code == 204
    events = client.get(f"/missions/{mission['id']}/events", headers=operator).json()
    assert [event['state'] for event in events] == ['queued', 'dispatching', 'unknown']


def test_shutdown_before_claim_leaves_the_queue_alone(client, operator, worker):
    from threading import Event
    stop = Event()
    stop.set()
    mission = submit(client, operator).json()
    bridge = Bridge()
    assert run_once(client, 'worker-test-token', 'closing', 'ws://fixture',
                    socket_factory=lambda *a, **kw: bridge, stop=stop) is None
    assert not bridge.sent
    assert claim(client, worker).json()['id'] == mission['id']


def test_sigterm_drains_one_dispatch_and_exits(client, operator, monkeypatch):
    import signal
    from nodeai_missions import worker

    first = submit(client, operator).json()
    second = submit(client, operator, 'next').json()
    bridge = Bridge()
    send = bridge.send

    def terminate_after_send(text):
        send(text)
        signal.raise_signal(signal.SIGTERM)

    bridge.send = terminate_after_send
    def dispatch(*args, **kwargs):
        assert not bridge.sent, 'worker attempted another claim during shutdown'
        return run_once(client, *args[1:], socket_factory=lambda *a, **kw: bridge, **kwargs)

    monkeypatch.setattr(worker, 'run_once', dispatch)
    monkeypatch.setenv('NODEAI_WORKER_TOKEN', 'worker-test-token')
    monkeypatch.setattr('sys.argv', ['worker'])
    previous = {sig: signal.getsignal(sig) for sig in (signal.SIGTERM, signal.SIGINT)}
    try:
        worker.main()
    finally:
        for sig, handler in previous.items():
            signal.signal(sig, handler)
    for mission, expected in [(first, 'succeeded'), (second, 'queued')]:
        assert client.get(f"/missions/{mission['id']}", headers=operator).json()['state'] == expected


def test_idle_robot_needs_an_explicitly_empty_request(client, operator, worker):
    submit(client, operator)
    bridge = Bridge()
    del bridge.messages[1]['robots'][0]['request_id']
    result = run_once(client, 'worker-test-token', 'worker1', 'ws://fixture',
                      socket_factory=lambda *a, **kw: bridge)
    assert result is None
    assert bridge.sent == []
    assert claim(client, worker).status_code == 200


def test_malformed_robot_id_fails_before_claim():
    bridge = Bridge()
    bridge.messages[1]['robots'][0]['id'] = ['agv1']
    with pytest.raises(ValueError, match='full bridge'):
        run_once(None, 'worker-test-token', 'worker1', 'ws://fixture',
                 socket_factory=lambda *a, **kw: bridge)


@pytest.mark.parametrize('state', [[], {}, None, True])
def test_malformed_navigation_state_holds_robot_after_dispatch(client, operator, worker, state):
    class BadReply(Bridge):
        def send(self, text):
            super().send(text)
            self.messages[0]['state'] = state

    submit(client, operator)
    submit(client, operator, 'second')
    bridge = BadReply()
    result = run_once(client, 'worker-test-token', 'worker1', 'ws://fixture',
                      socket_factory=lambda *a, **kw: bridge)
    assert result['state'] == 'unknown'
    assert len(bridge.sent) == 1
    assert claim(client, worker).status_code == 204


@pytest.mark.parametrize(('reason', 'expected'), [
    ('Target outside map', 'rejected'),
    (None, 'unknown'),
    ('   ', 'unknown'),
    ({'code': 400}, 'unknown'),
])
def test_only_well_formed_bridge_errors_release_a_robot(client, operator, worker, reason, expected):
    class ErrorReply(Bridge):
        def send(self, text):
            super().send(text)
            self.messages = [dict(version=1, type='error', request_id=self.sent[0]['request_id'],
                                  message=reason)]

    submit(client, operator)
    submit(client, operator, 'second')
    bridge = ErrorReply()
    result = run_once(client, 'worker-test-token', 'worker1', 'ws://fixture',
                      socket_factory=lambda *a, **kw: bridge)
    assert result['state'] == expected
    assert len(bridge.sent) == 1
    assert claim(client, worker).status_code == (200 if expected == 'rejected' else 204)


@pytest.mark.parametrize('state', ['accepted', 'running'])
def test_protocol_error_after_acknowledgement_keeps_robot_reserved(client, operator, worker, state):
    class InterruptedBridge(Bridge):
        def send(self, text):
            super().send(text)
            token = self.sent[0]['request_id']
            self.messages = [
                dict(version=1, type='navigation', robot_id='agv1', request_id=token, state=state),
                dict(version=1, type='error', request_id=token, message='Bridge unavailable'),
            ]

    submit(client, operator)
    submit(client, operator, 'second')
    bridge = InterruptedBridge()
    result = run_once(client, 'worker-test-token', 'worker1', 'ws://fixture',
                      socket_factory=lambda *a, **kw: bridge)
    assert result['state'] == 'unknown'
    assert len(bridge.sent) == 1
    assert claim(client, worker).status_code == 204

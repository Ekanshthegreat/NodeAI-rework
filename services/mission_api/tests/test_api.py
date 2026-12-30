from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import uuid
from sqlalchemy import func, update
from nodeai_missions.models import Mission

PAYLOAD = {'robot_id': 'agv1', 'targets': [{'x': 1, 'y': 2, 'yaw': 0}]}


def test_full_queue_preserves_idempotency_and_frees_capacity_on_claim(client, app, operator, worker, monkeypatch):
    from nodeai_missions import store
    monkeypatch.setattr(store, 'MAX_QUEUED_MISSIONS', 2)
    first = submit(client, operator, 'one')
    assert first.status_code == 201
    assert submit(client, operator, 'two').status_code == 201
    rejected = submit(client, operator, 'three')
    assert rejected.status_code == 503
    assert rejected.headers['retry-after'] == '5'
    assert submit(client, operator, 'one').json()['id'] == first.json()['id']
    assert submit(client, operator, 'one', {**PAYLOAD, 'robot_id': 'agv2'}).status_code == 409
    assert app.state.store.mission_metrics().counts['queued'] == 2
    assert claim(client, worker).status_code == 200
    assert submit(client, operator, 'three').status_code == 201
    assert app.state.store.mission_metrics().counts['queued'] == 2


def test_queue_limit_is_shared_across_api_instances(client, app, operator, monkeypatch):
    from fastapi.testclient import TestClient
    from nodeai_missions import store
    from nodeai_missions.api import create_app
    from nodeai_missions.models import MissionEvent
    from sqlalchemy import func, select
    monkeypatch.setattr(store, 'MAX_QUEUED_MISSIONS', 2)
    other = create_app(app.state.store.engine.url.render_as_string(hide_password=False),
                       'operator-test-token', 'worker-test-token')
    with TestClient(other) as second:
        with ThreadPoolExecutor(max_workers=8) as pool:
            replies = list(pool.map(lambda i: submit(client if i % 2 else second, operator, f'load-{i}'), range(8)))
    assert sorted(r.status_code for r in replies) == [201, 201, 503, 503, 503, 503, 503, 503]
    assert app.state.store.mission_metrics().counts['queued'] == 2
    with app.state.store.sessions() as session:
        assert session.scalar(select(func.count()).select_from(MissionEvent)) == 2


def submit(client, operator, key='first', payload=None):
    return client.post('/missions', headers={**operator, 'Idempotency-Key': key}, json=payload or PAYLOAD)


def claim(client, worker, name='worker1', robots=None):
    return client.post('/worker/claim', headers=worker, json={'worker_id': name, 'robot_ids': robots or ['agv1']})


def report(client, worker, mission, state, token=None):
    return client.post(f"/worker/{mission['id']}/report", headers=worker,
        json={'worker_id': mission['worker_id'], 'dispatch_token': token or mission['dispatch_token'],
              'state': state, 'detail': 'Observed by the bridge fixture'})


def test_versioned_response_contract_covers_lifecycle_and_empty_claim(client, operator, worker):
    from nodeai_missions.api import MissionView, EventView
    created = submit(client, operator).json()
    assert created['schema_version'] == 1
    assert MissionView.model_validate(created).worker_id is None
    assert created['dispatch_token'] is None
    leased = claim(client, worker).json()
    assert MissionView.model_validate(leased).dispatch_token is not None
    assert leased['schema_version'] == 1
    for state in ['running', 'succeeded']:
        result = report(client, worker, leased, state).json()
        assert result['schema_version'] == 1
        assert MissionView.model_validate(result).state == state
    events = client.get(f"/missions/{created['id']}/events", headers=operator).json()
    assert [EventView.model_validate(row).state for row in events] == [
        'queued', 'dispatching', 'running', 'succeeded']
    assert all(row['schema_version'] == 1 for row in events)
    empty = claim(client, worker)
    assert empty.status_code == 204 and empty.content == b''
    schema = client.get('/openapi.json').json()
    assert schema['info']['version'] == '1.0.0'
    assert '201' in schema['paths']['/missions']['post']['responses']
    assert 'content' not in schema['paths']['/worker/claim']['post']['responses']['204']
    assert schema['paths']['/missions/{mission_id}']['get']['responses']['200']['content'][
        'application/json']['schema']['$ref'].endswith('/MissionView')


def test_submission_is_idempotent_and_conflicts_are_explicit(client, operator):
    first = submit(client, operator)
    assert first.status_code == 201
    replay = submit(client, operator)
    assert replay.status_code == 200
    assert replay.json()['id'] == first.json()['id']
    changed = {**PAYLOAD, 'robot_id': 'agv2'}
    assert submit(client, operator, payload=changed).status_code == 409
    events = client.get(f"/missions/{first.json()['id']}/events", headers=operator).json()
    assert [event['state'] for event in events] == ['queued']


def test_concurrent_duplicate_submissions_create_one_mission(client, operator):
    with ThreadPoolExecutor(max_workers=6) as pool:
        replies = list(pool.map(lambda _: submit(client, operator), range(6)))
    assert sum(reply.status_code == 201 for reply in replies) == 1
    assert all(reply.status_code in (200, 201) for reply in replies)
    assert len({reply.json()['id'] for reply in replies}) == 1


def test_claims_are_exclusive_per_robot_and_worker_token_is_fenced(client, operator, worker):
    submit(client, operator)
    submit(client, operator, 'second')
    with ThreadPoolExecutor(max_workers=2) as pool:
        replies = list(pool.map(lambda name: claim(client, worker, name), ['w1', 'w2']))
    assert sorted(reply.status_code for reply in replies) == [200, 204]
    mission = next(reply.json() for reply in replies if reply.status_code == 200)
    assert report(client, worker, mission, 'running', str(uuid.uuid4())).status_code == 409
    assert report(client, worker, mission, 'running').json()['state'] == 'running'
    assert report(client, worker, mission, 'succeeded').json()['state'] == 'succeeded'
    assert report(client, worker, mission, 'succeeded').status_code == 200
    assert report(client, worker, mission, 'failed').status_code == 409
    assert claim(client, worker).status_code == 200


def test_leases_use_database_time_even_if_api_clock_is_ahead(client, app, operator, worker, monkeypatch):
    from sqlalchemy import func, select
    from nodeai_missions import store

    class FastClock(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime.now(tz) + timedelta(hours=1)

    monkeypatch.setattr(store, 'datetime', FastClock)
    submit(client, operator)
    mission = claim(client, worker).json()
    assert mission['state'] == 'dispatching'
    assert report(client, worker, mission, 'running').status_code == 200
    with app.state.store.engine.begin() as connection:
        remaining = connection.scalar(select(Mission.lease_until - func.clock_timestamp()))
    assert timedelta(seconds=20) < remaining <= timedelta(seconds=30)
    assert claim(client, worker).status_code == 204
    assert client.get(f"/missions/{mission['id']}", headers=operator).json()['state'] == 'running'


def test_expired_worker_holds_robot_until_versioned_reconciliation(client, app, operator, worker):
    submit(client, operator)
    submit(client, operator, 'second')
    mission = claim(client, worker).json()
    with app.state.store.engine.begin() as connection:
        connection.execute(update(Mission).where(Mission.id == uuid.UUID(mission['id']))
            .values(lease_until=datetime.now(timezone.utc)-timedelta(seconds=1)))
    assert claim(client, worker).status_code == 204
    current = client.get(f"/missions/{mission['id']}", headers=operator).json()
    assert current['state'] == 'unknown'
    assert report(client, worker, mission, 'running').status_code == 409
    body = dict(expected_version=current['version']-1, state='cancelled', reason='Verified terminal status on Nav2')
    endpoint = f"/missions/{mission['id']}/reconcile"
    assert client.post(endpoint, headers=operator, json=body).status_code == 409
    body['expected_version'] = current['version']
    assert client.post(endpoint, headers=operator, json=body).status_code == 200
    assert report(client, worker, mission, 'running').status_code == 409
    assert claim(client, worker).status_code == 200


def test_state_survives_new_api_instance(client, app, operator, worker):
    from fastapi.testclient import TestClient
    from nodeai_missions.api import create_app
    mission = submit(client, operator).json()
    claimed = claim(client, worker).json()
    other = create_app(str(app.state.store.engine.url.render_as_string(hide_password=False)),
                       'operator-test-token', 'worker-test-token')
    with TestClient(other) as restarted:
        restored = restarted.get(f"/missions/{mission['id']}", headers=operator).json()
        assert restored['state'] == 'dispatching'
        assert restored['dispatch_token'] == claimed['dispatch_token']
        assert claim(restarted, worker).status_code == 204


def test_worker_and_operator_roles_and_invalid_payloads(client, operator, worker):
    assert submit(client, worker).status_code == 401
    assert claim(client, operator).status_code == 401
    assert client.get('/healthz').status_code == 200
    for targets in [[], [{'x': True, 'y': 0, 'yaw': 0}], [{'x': 0, 'y': 0, 'yaw': 4}]]:
        assert submit(client, operator, payload={**PAYLOAD, 'targets': targets}).status_code == 422
    assert client.post('/missions', headers=operator, json=PAYLOAD).status_code == 422
    assert client.get('/missions/'+str(uuid.uuid4()), headers=operator).status_code == 404


def test_lifecycle_events_are_transactional_and_cursor_paginated(client, operator, worker):
    mission = submit(client, operator).json()
    leased = claim(client, worker).json()
    other = submit(client, operator, 'other', {**PAYLOAD, 'robot_id': 'agv2'}).json()
    report(client, worker, leased, 'running')
    other_lease = claim(client, worker, robots=['agv2']).json()
    assert other_lease['id'] == other['id']
    report(client, worker, leased, 'succeeded')
    endpoint = f"/missions/{mission['id']}/events"
    first = client.get(endpoint+'?limit=2', headers=operator).json()
    rest = client.get(endpoint+f"?after={first[-1]['sequence']}", headers=operator).json()
    assert [row['state'] for row in first+rest] == ['queued', 'dispatching', 'running', 'succeeded']
    assert [row['version'] for row in first+rest] == [1, 2, 3, 4]
    assert rest[0]['sequence'] > first[-1]['sequence'] + 1
    assert client.get(endpoint+'?limit=1000', headers=operator).status_code == 422


def test_oversized_duplicate_and_nonfinite_json_never_reach_storage(client, operator):
    headers = {**operator, 'Idempotency-Key': 'bad-json', 'Content-Type': 'application/json'}
    for body in ['{"robot_id":"agv1","robot_id":"agv2"}', '{"x":NaN}', '[' * 2000 + ']' * 2000]:
        assert client.post('/missions', headers=headers, content=body).status_code == 400
    assert client.post('/missions', headers=headers, content='x'*16385).status_code == 413
    def chunks():
        for _ in range(17): yield b'x'*1024
    assert client.post('/missions', headers=headers, content=chunks()).status_code == 413
    assert submit(client, operator).status_code == 201


def test_migration_schema_matches_models(client, app):
    from alembic.autogenerate import compare_metadata
    from alembic.migration import MigrationContext
    from nodeai_missions.models import Base
    with app.state.store.engine.connect() as connection:
        changes = compare_metadata(MigrationContext.configure(connection), Base.metadata)
    assert changes == []


def test_metrics_report_expired_leases_without_changing_mission_state(client, app, operator, worker):
    assert client.get('/metrics').status_code == 401
    assert client.get('/metrics', headers=worker).status_code == 401
    first = submit(client, operator).json()
    assert claim(client, worker).json()['id'] == first['id']
    submit(client, operator, 'second')
    with app.state.store.engine.begin() as connection:
        connection.execute(update(Mission).where(Mission.id == uuid.UUID(first['id']))
            .values(lease_until=datetime.now(timezone.utc) - timedelta(seconds=1)))

    response = client.get('/metrics', headers=operator)
    assert response.status_code == 200
    assert response.headers['content-type'].startswith('text/plain; version=0.0.4')
    assert 'nodeai_missions{state="queued"} 1' in response.text
    assert 'nodeai_missions{state="dispatching"} 1' in response.text
    assert 'nodeai_missions{state="unknown"} 0' in response.text
    assert 'nodeai_expired_leases 1' in response.text
    assert 'nodeai_eligible_missions 0' in response.text
    assert claim(client, worker).status_code == 204
    response = client.get('/metrics', headers=operator)
    assert 'nodeai_missions{state="unknown"} 1' in response.text
    assert 'nodeai_expired_leases 0' in response.text
    assert 'nodeai_eligible_missions 0' in response.text


def test_late_running_report_commits_expiry_before_returning_conflict(client, app, operator, worker):
    mission = submit(client, operator).json()
    leased = claim(client, worker).json()
    submit(client, operator, 'waiting')
    with app.state.store.engine.begin() as connection:
        connection.execute(update(Mission).where(Mission.id == uuid.UUID(mission['id']))
            .values(lease_until=datetime.now(timezone.utc) - timedelta(seconds=1)))

    assert report(client, worker, leased, 'running').status_code == 409
    current = client.get(f"/missions/{mission['id']}", headers=operator).json()
    assert current['state'] == 'unknown'
    assert current['version'] == leased['version'] + 1
    events_url = f"/missions/{mission['id']}/events"
    events = client.get(events_url, headers=operator).json()
    assert [event['state'] for event in events] == ['queued', 'dispatching', 'unknown']

    # Repeated late reports neither revive the lease nor append another expiry.
    assert report(client, worker, leased, 'running').status_code == 409
    ownership = {'worker_id': leased['worker_id'], 'dispatch_token': leased['dispatch_token']}
    heartbeat = client.post(f"/worker/{mission['id']}/heartbeat", headers=worker, json=ownership)
    assert heartbeat.json()['state'] == 'unknown'
    assert heartbeat.json()['lease_until'] == current['lease_until']
    assert client.get(events_url, headers=operator).json() == events
    assert claim(client, worker).status_code == 204
    # Correlated terminal evidence still resolves the held dispatch.
    assert report(client, worker, leased, 'succeeded').json()['state'] == 'succeeded'
    assert claim(client, worker).status_code == 200



def test_claim_bounds_expiry_work_and_eventually_reconciles_backlog(client, app, operator, worker, monkeypatch):
    from nodeai_missions import store
    monkeypatch.setattr(store, 'EXPIRY_BATCH_SIZE', 2)
    missions = []
    for index in range(5):
        robot = f'agv{index}'
        mission = submit(client, operator, f'queued-{index}', {**PAYLOAD, 'robot_id': robot}).json()
        assert claim(client, worker, robots=[robot]).json()['id'] == mission['id']
        missions.append(mission)
    with app.state.store.engine.begin() as connection:
        connection.execute(update(Mission).values(
            lease_until=datetime.now(timezone.utc) - timedelta(seconds=1)))

    # Each claim does bounded recovery work, even when it finds no queued mission.
    for expected_unknown in (2, 4, 5):
        assert claim(client, worker).status_code == 204
        snapshot = app.state.store.mission_metrics()
        counts, expired = snapshot.counts, snapshot.expired
        assert counts['unknown'] == expected_unknown
        assert counts['dispatching'] == 5 - expected_unknown
        assert expired == 5 - expected_unknown
    assert claim(client, worker).status_code == 204
    for mission in missions:
        events = client.get(f"/missions/{mission['id']}/events", headers=operator).json()
        assert [event['state'] for event in events] == ['queued', 'dispatching', 'unknown']


def test_recovery_without_worker_requests_retains_reservation(client, app, operator, worker):
    from threading import Event
    from nodeai_missions.recovery import run

    expired = submit(client, operator).json()
    claimed = claim(client, worker).json()
    waiting = submit(client, operator, 'waiting').json()
    healthy = submit(client, operator, 'healthy', {**PAYLOAD, 'robot_id': 'agv2'}).json()
    assert claim(client, worker, robots=['agv2']).json()['id'] == healthy['id']
    with app.state.store.engine.begin() as connection:
        connection.execute(update(Mission).where(Mission.id == uuid.UUID(expired['id']))
            .values(lease_until=datetime.now(timezone.utc) - timedelta(seconds=1)))

    assert run(app.state.store, Event(), once=True) == 0
    assert run(app.state.store, Event(), once=True) == 0
    current = app.state.store.get(uuid.UUID(expired['id']))
    assert current['state'] == 'unknown'
    assert str(current['dispatch_token']) == claimed['dispatch_token']
    assert current['version'] == claimed['version'] + 1
    assert app.state.store.get(uuid.UUID(waiting['id']))['state'] == 'queued'
    assert app.state.store.get(uuid.UUID(healthy['id']))['state'] == 'dispatching'
    assert [row['state'] for row in app.state.store.events(uuid.UUID(expired['id']), 0, 100)] == [
        'queued', 'dispatching', 'unknown']
    assert claim(client, worker).status_code == 204


def test_recovery_skips_locked_dispatch_and_revisits_it(client, app, operator, worker):
    from sqlalchemy import select
    mission = submit(client, operator).json()
    claim(client, worker)
    mission_id = uuid.UUID(mission['id'])
    with app.state.store.engine.begin() as connection:
        connection.execute(update(Mission).values(
            lease_until=datetime.now(timezone.utc) - timedelta(seconds=1)))
    with app.state.store.sessions.begin() as session:
        session.scalar(select(Mission).where(Mission.id == mission_id).with_for_update())
        assert app.state.store.expire_leases() == 0
    assert app.state.store.expire_leases() == 1
    assert app.state.store.expire_leases() == 0


def test_only_one_terminal_outcome_survives_reconciliation_race(client, operator, worker):
    from threading import Barrier

    submit(client, operator)
    mission = claim(client, worker).json()
    unknown = report(client, worker, mission, 'unknown').json()
    path = f"/missions/{mission['id']}"
    body = dict(expected_version=unknown['version'], state='cancelled', reason='          ')
    assert client.post(path + '/reconcile', headers=operator, json=body).status_code == 422

    ready = Barrier(2, timeout=5)

    def reconcile():
        body['reason'] = 'Operator observed Nav2 cancellation'
        ready.wait()
        return client.post(path + '/reconcile', headers=operator, json=body)

    def late_result():
        ready.wait()
        return report(client, worker, mission, 'succeeded')

    with ThreadPoolExecutor(max_workers=2) as pool:
        replies = [pool.submit(f) for f in (reconcile, late_result)]
        results = [reply.result() for reply in replies]

    assert sorted(r.status_code for r in results) == [200, 409]
    winner = next(r.json() for r in results if r.status_code == 200)
    history = client.get(path + '/events', headers=operator).json()
    assert [row['state'] for row in history] == ['queued', 'dispatching', 'unknown', winner['state']]
    assert history[-1]['version'] == unknown['version'] + 1
    assert client.get(path, headers=operator).json()['state'] == winner['state']


def test_queue_age_excludes_occupied_robots(client, app, operator, worker):
    def gauges():
        response = client.get('/metrics', headers=operator)
        assert response.status_code == 200
        return {line.split()[0]: float(line.split()[1]) for line in response.text.splitlines()
                if line.startswith('nodeai_')}

    assert gauges()['nodeai_oldest_eligible_seconds'] == 0
    submit(client, operator)
    assert claim(client, worker).status_code == 200
    submit(client, operator, 'blocked')
    submit(client, operator, 'free', {**PAYLOAD, 'robot_id': 'agv2'})
    with app.state.store.engine.begin() as connection:
        for robot, seconds in [('agv1', 3600), ('agv2', 120)]:
            connection.execute(update(Mission).where(Mission.robot_id == robot,
                Mission.state == 'queued').values(created_at=func.now() - timedelta(seconds=seconds)))

    before = gauges()
    assert before['nodeai_missions{state="queued"}'] == 2
    assert before['nodeai_eligible_missions'] == 1
    assert 120 <= before['nodeai_oldest_eligible_seconds'] < 3600
    assert claim(client, worker, robots=['agv1', 'agv2']).json()['robot_id'] == 'agv2'
    after = gauges()
    assert after['nodeai_missions{state="queued"}'] == 1
    assert after['nodeai_eligible_missions'] == after['nodeai_oldest_eligible_seconds'] == 0

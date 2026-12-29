from contextlib import asynccontextmanager
from datetime import datetime
import math
import os
import secrets
from typing import Annotated, Literal
import uuid
from fastapi import BackgroundTasks, Depends, FastAPI, Header, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, Field, StrictFloat, StrictInt
from sqlalchemy.exc import SQLAlchemyError
from .store import Conflict, Missing, QueueFull, Store
from .boundary import BoundedJSONBody
from .broker import notify_worker
from .tracing import TraceWorkerCalls, configure

ID = Annotated[str, Field(pattern=r'^[A-Za-z0-9_-]{1,64}$')]
Number = StrictFloat | StrictInt


class Target(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)
    x: Annotated[Number, Field(ge=-10000, le=10000)]
    y: Annotated[Number, Field(ge=-10000, le=10000)]
    yaw: Annotated[Number, Field(ge=-math.pi, le=math.pi)]


class NewMission(BaseModel):
    model_config = ConfigDict(extra='forbid')
    robot_id: ID
    targets: Annotated[list[Target], Field(min_length=1, max_length=20)]


MissionState = Literal['queued', 'dispatching', 'running', 'unknown',
                       'succeeded', 'cancelled', 'rejected', 'failed']


class MissionView(BaseModel):
    schema_version: Literal[1] = 1
    id: uuid.UUID
    robot_id: ID
    request: NewMission
    state: MissionState
    version: Annotated[int, Field(ge=1)]
    worker_id: ID | None
    dispatch_token: uuid.UUID | None
    lease_until: datetime | None
    created_at: datetime
    updated_at: datetime


class EventView(BaseModel):
    schema_version: Literal[1] = 1
    sequence: Annotated[int, Field(ge=1)]
    state: MissionState
    version: Annotated[int, Field(ge=1)]
    detail: str
    recorded_at: datetime


class Claim(BaseModel):
    model_config = ConfigDict(extra='forbid')
    worker_id: ID
    robot_ids: Annotated[list[ID], Field(min_length=1, max_length=32)]


class Ownership(BaseModel):
    model_config = ConfigDict(extra='forbid')
    worker_id: ID
    dispatch_token: uuid.UUID


class Report(Ownership):
    state: Literal['running', 'unknown', 'succeeded', 'cancelled', 'rejected', 'failed']
    detail: Annotated[str, Field(min_length=1, max_length=500)]


class Reconcile(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    expected_version: Annotated[int, Field(strict=True, ge=1)]
    state: Literal['succeeded', 'cancelled', 'failed']
    reason: Annotated[str, Field(min_length=10, max_length=500)]


def create_app(database_url, api_token, worker_token, amqp_url=None):
    if not api_token or not worker_token or api_token == worker_token:
        raise ValueError('Configure different, nonempty API and worker tokens')
    store = Store(database_url)
    @asynccontextmanager
    async def lifespan(_app):
        yield
        store.engine.dispose()
    app = FastAPI(title='NodeAI mission service', version='1.0.0', lifespan=lifespan)
    app.state.store = store
    app.add_middleware(BoundedJSONBody)
    app.add_middleware(TraceWorkerCalls)
    def auth(expected):
        def check(authorization: Annotated[str | None, Header()] = None):
            if authorization is None or not secrets.compare_digest(authorization.encode('utf-8'), ('Bearer ' + expected).encode('utf-8')):
                raise HTTPException(401, 'Invalid credentials')
        return check
    operator = Depends(auth(api_token))
    worker = Depends(auth(worker_token))
    @app.exception_handler(Conflict)
    async def conflict(_request, error):
        from fastapi.responses import JSONResponse
        return JSONResponse(status_code=409, content={'detail': str(error)})
    @app.exception_handler(Missing)
    async def missing(_request, _error):
        from fastapi.responses import JSONResponse
        return JSONResponse(status_code=404, content={'detail': 'Mission not found'})
    @app.exception_handler(SQLAlchemyError)
    async def unavailable(_request, _error):
        from fastapi.responses import JSONResponse
        return JSONResponse(status_code=503, content={'detail': 'Mission storage unavailable'})
    @app.exception_handler(QueueFull)
    async def queue_full(_request, error):
        from fastapi.responses import JSONResponse
        return JSONResponse(status_code=503, content={'detail': str(error)}, headers={'Retry-After': '5'})
    @app.get('/healthz')
    def health():
        store.ready()
        return {'status': 'ok'}

    @app.get('/metrics', dependencies=[operator], response_class=Response)
    def metrics():
        snapshot = store.mission_metrics()
        lines = ['# TYPE nodeai_missions gauge']
        lines.extend(f'nodeai_missions{{state="{state}"}} {count}' for state, count in snapshot.counts.items())
        lines.extend([
            '# TYPE nodeai_expired_leases gauge',
            f'nodeai_expired_leases {snapshot.expired}',
            '# TYPE nodeai_eligible_missions gauge',
            f'nodeai_eligible_missions {snapshot.eligible}',
            '# TYPE nodeai_oldest_eligible_seconds gauge',
            f'nodeai_oldest_eligible_seconds {snapshot.oldest_eligible_seconds}',
        ])
        return Response('\n'.join(lines) + '\n', media_type='text/plain; version=0.0.4')

    @app.post('/missions', dependencies=[operator], response_model=MissionView,
              responses={201: {'model': MissionView, 'description': 'Mission created'}})
    def submit(body: NewMission, response: Response, background: BackgroundTasks, idempotency_key: Annotated[ID, Header()]):
        mission, created = store.submit(idempotency_key, body.model_dump(mode='json'))
        response.status_code = 201 if created else 200
        if created and amqp_url:
            background.add_task(notify_worker, amqp_url)
        return mission
    @app.get('/missions/{mission_id}', dependencies=[operator], response_model=MissionView)
    def get(mission_id: uuid.UUID): return store.get(mission_id)
    @app.get('/missions/{mission_id}/events', dependencies=[operator], response_model=list[EventView])
    def events(mission_id: uuid.UUID, after: Annotated[int, Query(ge=0)] = 0,
               limit: Annotated[int, Query(ge=1, le=100)] = 100):
        return store.events(mission_id, after, limit)
    @app.post('/worker/claim', dependencies=[worker], response_model=MissionView,
              responses={204: {'description': 'No eligible mission'}})
    def claim(body: Claim, response: Response):
        mission = store.claim(body.worker_id, body.robot_ids)
        if mission is None: return Response(status_code=204)
        return mission
    @app.post('/worker/{mission_id}/heartbeat', dependencies=[worker], response_model=MissionView)
    def heartbeat(mission_id: uuid.UUID, body: Ownership):
        return store.report(mission_id, body.worker_id, body.dispatch_token)
    @app.post('/worker/{mission_id}/report', dependencies=[worker], response_model=MissionView)
    def report(mission_id: uuid.UUID, body: Report):
        return store.report(mission_id, body.worker_id, body.dispatch_token, body.state, body.detail)
    @app.post('/missions/{mission_id}/reconcile', dependencies=[operator], response_model=MissionView)
    def reconcile(mission_id: uuid.UUID, body: Reconcile):
        return store.reconcile(mission_id, body.expected_version, body.state, body.reason)
    return app


def application():
    configure("nodeai-api")
    return create_app(os.environ['NODEAI_DATABASE_URL'], os.environ['NODEAI_API_TOKEN'], os.environ['NODEAI_WORKER_TOKEN'],
                      os.environ.get('NODEAI_AMQP_URL'))

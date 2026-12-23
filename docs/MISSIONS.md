# Persistent mission service

FastAPI + PostgreSQL + SQLAlchemy + Alembic, with a separate ROS dispatch worker.
The existing React simulator and direct ROS page still work independently.

## Run the full fixture

```sh
docker compose --profile demo up --build --wait -d
python3 -m venv .venv-missions
. .venv-missions/bin/activate
pip install -r services/mission_api/requirements.lock ./sdk/python
python services/mission_api/smoke.py
```

Open `http://127.0.0.1:8000/docs` for the API. The smoke command submits a
persisted two-waypoint mission, checks duplicate submission and waits for its
real ROS action-fixture result. [Saved local run](../services/mission_api/examples/fixture-run.json).
The fixture generates poses and battery readings; it uses no robot hardware.

Compose starts PostgreSQL, RabbitMQ, the API, lease recovery, a worker and the ROS fixture.
Without `--profile demo`, the database, broker, API and lease recovery run.
`docker compose down` keeps the named database and broker volumes.

Local defaults are `operator-local-development` and `worker-local-development`
for the two bearer tokens. Change `NODEAI_API_TOKEN`, `NODEAI_WORKER_TOKEN` and
`NODEAI_DB_PASSWORD` through your environment or Compose env file. They must be
nonempty and the two tokens must differ. The API port binds to loopback only;
these defaults are for local development. This is not an Internet-facing auth
system or a deployed cloud backend.

## Submit a mission

```sh
curl -X POST http://127.0.0.1:8000/missions \
  -H 'Authorization: Bearer operator-local-development' \
  -H 'Idempotency-Key: delivery-001' \
  -H 'Content-Type: application/json' \
  -d '{"robot_id":"agv1","targets":[{"x":1,"y":2,"yaw":0}]}'
```

Admission is capped at 1,000 queued missions per database. API instances use a
transaction-scoped advisory lock for the insert/count/event check. At capacity,
a new request returns 503 with `Retry-After: 5` and persists nothing. This delay
is advisory, not a promise that capacity will be available. Existing idempotency
keys still resolve; claims release queue capacity. Active missions and retained
history are outside this backlog limit. All admission writers must use the same
protocol; lock contention is a measurement gate before scaling.

The first request returns 201. Repeating the same key and payload returns the
same mission with 200; different content with that key returns 409. Read the
mission at `/missions/{id}` and its ordered history at `/missions/{id}/events`.
Event queries support `after` and `limit` (maximum 100).

Mission and event responses include `schema_version: 1`. Mission `version` is
the lifecycle revision, a separate value. OpenAPI documents typed response models,
including mission creation (201), idempotent replay (200) and an empty claim
(204). Clients should check schema_version before interpreting new contract
versions. The API checks response shapes; business ownership rules remain in
the store. This is the contract foundation for the future React service console.

POST bodies are capped at 16 KiB, 16 nesting levels and five seconds to receive.
Duplicate JSON fields and nonfinite constants are rejected before validation.
Targets use the same coordinate/yaw bounds as the ROS bridge.

## Dispatch and restart behavior

```mermaid
sequenceDiagram
  participant Client
  participant API
  participant DB as PostgreSQL
  participant Worker
  participant ROS as ROS bridge
  Client->>API: Submit with idempotency key
  API->>DB: Commit mission + queued event
  Worker->>API: Claim ready robot
  API->>DB: Lock row, commit dispatch token + lease
  Worker->>ROS: Send once using dispatch token as request ID
  ROS->>Worker: Accepted / feedback / terminal result
  Worker->>API: Report result with ownership token
  API->>DB: Commit state + lifecycle event
```

Claims use row locks with `SKIP LOCKED`; a partial unique index permits only one
active mission per robot. A claim is committed before anything is sent to ROS.
Workers renew a 30-second lease every five seconds independently of robot traffic.
Expired leases become `unknown` when observed by a claim/heartbeat/report call
or the separate recovery process.
They are never automatically queued again and continue to reserve the robot.
Each claim processes at most 100 expired leases, oldest first, skipping locked
rows. The recovery process also handles one batch per tick (five seconds by
default), even when workers stop and no requests arrive. A partial lease-expiry
index supports this scan. Each successful tick drains at most 100 rows; lock
contention, a backlog or database outages can delay detection. This is not a
recovery SLA. Unknown missions still require evidence before reconciliation.
A late running report returns 409 after committing the observed expiry and its
event; rejecting the update does not roll that observation back.

A bridge send failure is uncertain: the command may have arrived. Worker restart
can claim other queued work, but cannot redispatch that mission. A new API process
reads the same database state. The worker accepts a terminal result for its own
dispatch token; stale or conflicting updates return 409.

After checking Nav2/operator evidence, an operator can POST to
`/missions/{id}/reconcile` with `expected_version`, a terminal `state`
(`succeeded`, `cancelled` or `failed`) and a `reason`. Version checks prevent
reconciling stale state. This updates the ledger; it does not send a robot command.
There is no automatic physical action recovery or exactly-once execution claim.

## RabbitMQ wakeups

After a new mission commits, the API sends a wakeup using publisher confirms.
The queue retains one pending wakeup, since one signal can cover several
missions. The worker acknowledges it and claims work through the API.
Every dispatch still uses the PostgreSQL ownership token and lease.

The worker checks PostgreSQL again after five seconds without a wakeup.
This also covers missed notifications and broker outages. The queue contains
only wakeups, so a repeated delivery leads to another claim check.

To exercise fallback, run `docker compose stop broker`, run the smoke command
again, then run `docker compose start broker`. Set `NODEAI_BROKER_PASSWORD` to
change the local broker password. A standalone API or worker accepts
`NODEAI_AMQP_URL` to enable wakeups.

## Inspect mission state

`GET /metrics` accepts the operator bearer token and serves Prometheus text
format. One PostgreSQL query counts missions by state and counts expired
dispatch leases. A scrape reads the current state without changing it. The
claim and background recovery paths move expired missions to `unknown`, which continues to
reserve the robot until reconciliation.

```sh
curl -H 'Authorization: Bearer operator-local-development' \
  http://127.0.0.1:8000/metrics
```

If the queue grows, compare these gauges from the same database snapshot.

- `nodeai_eligible_missions` counts queued missions whose robot has no active
  mission. Several waiting missions can target the same free robot.
- `nodeai_oldest_eligible_seconds` measures time since submission for the
  oldest such mission, including any earlier blocked time. Zero when none qualify.

With a backlog and zero eligible missions, inspect active and unknown missions.
If eligible work ages, check worker health and robot coverage. These gauges
do not check worker subscriptions or temporary row locks.

## Work on the service

Set `NODEAI_DATABASE_URL` to a dedicated PostgreSQL database using the
`postgresql+psycopg://` driver, and configure both tokens. From
`services/mission_api`, run `alembic upgrade head`, then
`uvicorn nodeai_missions.api:application --factory`.

Tests require `NODEAI_TEST_DATABASE_URL` pointing to a disposable database;
they migrate it and truncate its mission tables between tests:

```sh
pytest services/mission_api/tests -q
```

CI runs the PostgreSQL concurrency/restart checks and the full Compose/ROS smoke
path. The service currently has a database-backed queue, shared role tokens and
one local worker. OIDC, a React API integration and cloud deployment
remain later stages.

Run recovery separately with `python -m nodeai_missions.recovery` from
`services/mission_api`, using `NODEAI_DATABASE_URL`. `--once` performs one batch
and exits nonzero on storage failure; `--interval 5` sets seconds between batches
(1–300). The daemon logs storage failures without connection details and retries
next tick. SIGINT/SIGTERM stop it after any current database operation.
Multiple instances skip each other's locked rows; neither sends robot commands.

See the [worker restart drill](../deploy/worker/README.md) for graceful shutdown and forced termination.

## Trace one worker poll

Set `NODEAI_TRACE_CONSOLE=1` on both the API and worker processes before
starting them. The console exporter writes JSON spans to stderr. Match
the trace ID on `worker.dispatch` with the API's claim, heartbeat and report
spans. An idle poll has a claim with HTTP 204 when the bridge is ready
but the queue is empty. A busy bridge can skip the claim entirely.

The trace covers one poll, not the original submission or the ROS action.
The exporter runs synchronously, so leave it disabled for benchmarks.

Each outbound claim, heartbeat or report has a client span around the HTTP
call and a nested API span. Compare durations to separate server processing
from connection, transport and client overhead. Their difference includes
all three costs and cannot isolate network latency alone.

# Engineering progress

## December 7, 2026 — baseline and lease expiry

Branch: `mission-recovery`; starting point `32009bf`. Today's scope is two
reviewable commits: baseline/audit, then one transaction fix. No public deployment
or main-branch merge is part of this increment.

- Architecture: browser simulator, direct ROS bridge, persisted PostgreSQL mission
  service/worker and separate RMF client. [Audit and ordered gaps](AUDIT.md).
- Baseline: 125 browser, 34 bridge-only, 3 RMF protocol and 15 service tests passed.
  Initial setup errors were corrected; see the audit for environment limitations.
- Measurement: serial database lifecycle baseline saved with workload/runtime
  details in `services/mission_api/benchmarks/results/initial-queue.json`.
- Reproduced: late running report returns 409 but rolls back observed lease
  expiry. Regression failed against the original store.
- Files: audit, this log, [learning guide](LEARNING.md), standalone queue benchmark
  and initial result; service fix/test tracked in the next commit.
- Decisions: retain PostgreSQL as execution authority and RabbitMQ as advisory
  wakeups; no Kafka, Kubernetes, gRPC or durable workflow engine added.
- Debt: physical-side-effect fencing, restart recovery, UI/API contract, bounded
  queue admission, contention measurements, legacy adapter cleanup.
- Next: crash/delayed-send tests at the worker/bridge boundary, then one shared
  versioned mission representation. Add infrastructure only for an observed need.
- Needs attention later: deployment trust boundary and supported physical fleet
  integration. Neither blocks this local increment.

### Verified fix

- `Store.report` now commits observed expiry before raising a conflict for an
  invalid late running update. Ownership checks still run before state changes.
- Regression checks persisted `unknown`, one version/event increment, duplicate
  reports, no heartbeat revival, retained robot reservation and correlated
  terminal resolution. It failed before the fix and passes afterward.
- Full PostgreSQL API/worker suite: **16 passed in 1.30 s**. Existing Starlette
  deprecation warning remains. No ROS command formats or execution paths changed.
- Changed: `services/mission_api/nodeai_missions/store.py`,
  `services/mission_api/tests/test_api.py`, `docs/MISSIONS.md`, this log.
- This improves recorded state consistency, not physical fencing or automatic
  recovery. Those remain explicit follow-up work.

### Follow-up — claim response loss and stale readiness

- Added failure tests for a claim that commits before its HTTP reply is lost,
  and a robot-readiness snapshot that expires during the claim request.
- The first worker sends nothing; a replacement worker also sends nothing after
  lease expiry, even with a fresh idle bridge snapshot. The ledger retains one
  dispatch followed by `unknown`; the queued mission is not automatically retried.
- Full PostgreSQL API/worker suite: 18 passed, existing TestClient warning only.
- Changed: `services/mission_api/tests/test_worker.py`, this log and learning guide.
- Scope: verifies the conservative database/worker boundary with a controlled
  bridge fixture. It does not prove durable fencing or physical robot restart safety.


## December 13, 2026 — bounded lease-expiry work

- A claim previously locked every expired dispatch before looking for queued work.
  It now processes at most 100, ordered by lease expiry and mission ID, with
  `SKIP LOCKED`. Uncertain missions keep their robot reservations.
- Added a real PostgreSQL regression using a batch of two across five expired
  dispatches. Successive claims recover 2/4/5 rows; each mission gets one expiry
  event, and no automatic redispatch occurs.
- Tests: full API/worker suite, 19 passed in 0.79 s. The first attempt preceded
  database readiness; rerunning after `pg_isready` passed. Existing TestClient
  deprecation warning remains.
- Changed: `store.py`, `test_api.py`, mission guide, this log and learning guide.
- This bounds mutation/locking work, not all query execution time. An expiry
  index, contention measurement and a background recovery policy remain open.
- Previous PR CI passed before this change; this increment remains on the same
  draft PR, without a main merge or deployment.

## December 14, 2026 — recovery without worker traffic

- The previous PR was merged before this increment. Work continues on
  `lease-recovery`, based on remote main `091f9b8`.
- Added a separate recovery process to Compose. It checks one batch of up to
  100 expired dispatches per tick, preserving the robot reservation and emitting
  one `unknown` event. No robot command or automatic redispatch occurs.
- Claim and recovery use the same transaction helper. A partial index covers
  lease expiry ordering. Migration 0003 and model metadata agree.
- Database failures log no connection details and retry next tick. One-shot mode
  fails visibly; shutdown interrupts the wait between batches.
- Tests: 23 API/worker/recovery tests passed against disposable PostgreSQL 16
  in 1.91 s; Compose configuration validates. Tests cover idle-worker expiry,
  healthy dispatches, repeat scans, retained reservations, skipped locks and
  storage outages. Existing TestClient deprecation warning remains.
- Detection is not a five-second SLA: backlog, locks, database operation time and
  outages add delay. Browser integration and durable robot fencing remain open.

### Queue admission follow-up

- Previous recovery PR merged; this increment starts from main 9257d28 on
  `queue-admission`. Detailed next gates: [ROADMAP.md](ROADMAP.md).
- Queued backlog is capped at 1,000 with a transaction-scoped PostgreSQL advisory
  lock across API instances. Capacity failures roll back the insertion and emit
  no event; idempotent retries and payload conflicts preserve existing semantics.
- 25 API/worker/recovery tests passed against disposable PostgreSQL 16 in 10.67 s.
  Two new cases cover capacity release and eight concurrent requests across two
  API instances. Existing TestClient warning remains.
- Counts queued missions only. It does not bound history, establish service
  throughput or replace worker/robot ownership. Coarse admission locking needs
  workload measurement. Next: shared versioned UI/API contract.

### Versioned mission response contract

- Added typed mission/event response models and schema_version 1. Mission
  lifecycle version remains independent. OpenAPI now describes 201 creation and
  empty 204 claims explicitly, alongside the existing 200 responses.
- All 26 PostgreSQL service tests pass in 1.97 s, including lifecycle response
  validation, event shapes and OpenAPI/empty-claim checks. Existing warning only.
- Existing request formats and ledger logic are unchanged. React type generation
  and end-to-end console integration remain next steps.

# Reading the execution path

Start with one persisted mission, not the whole UI. This guide grows with the
implementation; proposed components are in [the audit](AUDIT.md).

## 1. Validate at the boundary

`api.py` turns JSON into a Pydantic `NewMission`: one robot ID and 1–20 bounded
`{x, y, yaw}` targets. JSON arrives as bytes; the body middleware checks size,
ambiguity and nesting before the model accepts values. Types inside Python are
not sufficient validation for untrusted network input.

The browser uses Zod for the same reason. These currently describe different
contracts. A typed browser plan does not mean the service can execute it.

## 2. Why SQLAlchemy and PostgreSQL?

SQLAlchemy maps Python operations to SQL and owns connection/transaction scopes.
PostgreSQL enforces the facts that must survive two processes disagreeing:
unique submission keys, one active mission per robot, and atomic event/state
updates. A Python dictionary or lock only coordinates one process and disappears
on a crash. An ORM is not the source of distributed consistency; the database
constraints and transaction boundaries are.

Submission takes `(idempotency_key, request dict)` and returns a mission plus
`created`. Same key and content gives the original mission; changed content is a
409 conflict. That deduplicates acceptance, not the physical navigation action.

## 3. What does claiming work do?

`Store.claim` selects an eligible queued row and locks it with `SKIP LOCKED`.
Another worker can continue looking rather than wait on that row. The partial
unique index is the final guard against simultaneous active missions for the
same robot. A successful claim returns a UUID dispatch token and a database-clock
lease. The worker commits ownership before sending anything to the bridge.

FIFO here means order among currently eligible, unlocked requests. It does not
promise strict global order when workers race, robots are occupied or rows are
locked. Robot selection has already happened upstream; this is not a capability
allocator or deadline scheduler.

## 4. Lease versus fencing

A lease says how long ownership is believed current. A token proves which dispatch
a report concerns. Neither stops a delayed network write after the sender pauses.
The bridge would need durable ownership checks at its command boundary to enforce
that stronger guarantee. We therefore hold uncertain missions instead of blindly
sending them again. `unknown` is an operational state, not failure or success.

`worker.py` sends the dispatch token as the bridge request ID. The bridge guards
active robot assignments and deduplicates IDs in memory, with bounded history.
That guard does not survive a bridge restart; read the restart instructions
before treating this as safe autonomous recovery.

## 5. Why the transaction fix matters

A transaction rolls back when an exception escapes its context. A late report
can contain two facts: the lease expired, and the supplied update is invalid.
The first must be saved even though the API rejects the second. The corrected
path commits `unknown` plus its event, exits the transaction, then raises the
conflict. An invalid ownership token is rejected before either write.

The regression test expires a real PostgreSQL row, reports running, then checks
state, event count and version. It repeats the report and heartbeat, verifies no
lease revival, checks that a second mission stays blocked, and finally resolves
with matching terminal evidence. This tests an observable failure, not code shape.

## 6. Wakeups, history and measurements

RabbitMQ means "check the database"; it does not contain the authoritative job.
A missed wakeup is recovered by polling. That is why an outbox is unnecessary
for this advisory signal today. Required external event delivery would need a
different contract.

Mission events are committed with state changes for inspection. They are not yet
a replayable workflow program. Browser replay is also separate: it displays
snapshots and does not resume robot actions.

The baseline times Store calls against PostgreSQL. Claim p99 is a percentile of
200 serial samples after warmup, not a fleet-scale guarantee. Before choosing a
new queue or scheduler, measure contention, queue length and full-path latency
under a defined workload; distinguish client CPU from database CPU.

## Failure window: a reply is not the transaction

A claim can commit in PostgreSQL and lose its HTTP response on the way back.
The worker then lacks its dispatch token. Retrying navigation would guess at
ownership; instead it exits without sending. A replacement claim observes the
expired assignment as `unknown` and leaves the robot reserved for reconciliation.
The new test drops the reply **after** the real claim endpoint commits, then
restarts the worker against the same database and a fresh idle bridge fixture.

The other test advances the worker clock by three seconds during claim. It
checks that stale readiness prevents sending a command. Together these exercise
failure windows across an HTTP transaction, not merely mocked return values.
They intentionally sacrifice automatic progress when evidence is uncertain.


## Batching recovery work

A queue claim should not also mutate an unlimited expired-lease backlog. The
claim now uses an expiry-time/ID order and a 100-row limit. `SKIP LOCKED` lets
another claimant pass rows already being handled. Later claims process the rest;
rows already marked unknown no longer qualify, so they do not receive repeated
expiry events. No unknown mission is automatically queued again.

The batch trades faster individual recovery passes for more passes through a
large backlog. A SQL row limit bounds returned/locked rows, not necessarily the
number inspected or sorted by the database. Query plans and an appropriate
index still matter. There is still no guaranteed expiry-detection time when no
claims or worker reports arrive; batching is not a background reconciler.

## Independent lease recovery

An API request should not be required to discover that a worker disappeared.
The recovery process polls PostgreSQL independently; its only job is to mark
expired ownership uncertain. Each tick uses a short transaction with row locks
and `SKIP LOCKED`, so concurrent claims or another recovery process can proceed.
A partial index stores leased rows in expiry order. It adds index maintenance
to state changes in exchange for a focused recovery access path; it does not
guarantee a latency bound.

Recovery does not infer whether the robot moved. Keeping `unknown` reserved
prevents a second mission from turning missing evidence into duplicate motion.
The process sleeps after every batch rather than draining without a pause,
bounding per-tick mutations and avoiding a retry spin during outages.

## Admission is a shared-state decision

An in-process counter cannot cap a queue shared by multiple API servers. A
transaction-scoped PostgreSQL advisory lock serializes admission checks across
those processes. An insert that exceeds capacity rolls back before its lifecycle
event commits. Existing idempotency keys remain valid at capacity, so a lost
response does not force the client to create another mission. Claims and recovery
use separate ownership rules; this lock is not a robot execution lock.

## API schema version versus mission version

The API response schema describes a wire contract; the mission version counts
state changes in one persisted mission. Combining them would break optimistic
reconciliation. Typed response models document UUIDs, timestamps, nullable
ownership and lifecycle states, and let FastAPI verify output shapes. Declaring
201 and 204 matters for generated clients: a successful empty claim has no JSON
to parse. Database transactions still enforce execution invariants.

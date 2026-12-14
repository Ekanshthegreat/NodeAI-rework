# Execution platform audit

Baseline: `32009bf`, reviewed December 7, 2026. The remote advertises only
`main`; local and remote main matched before this work. Inventory: 195 tracked
files. This is a source and local-test audit, not a security certification or a
physical-robot validation. The published website is unchanged by this branch.

## What actually runs

| Path | Authority and evidence | Boundary |
| --- | --- | --- |
| Browser simulator | `simulation/engine.ts` owns fleet state; constrained parser, A*, bounded recovery, snapshot validation and replay; 125 tests pass | One browser process; no backend queue or distributed coordination |
| Direct ROS console | `RosPage.tsx` / `ros/client.ts` send validated WebSocket commands to the Python gateway; Nav2 handles motion | Separate UI and state from the simulator; no durable mission API integration |
| Mission service | FastAPI, SQLAlchemy/PostgreSQL, row locks, unique active-robot index, dispatch UUIDs, 30-second leases, transactional lifecycle events | Worker dispatches a fixed robot's sequential target list; no DAG or fleet allocator |
| RabbitMQ | Bounded wakeup queue after database commit; worker also polls PostgreSQL | Notification loss delays work; it does not lose the persisted mission. No transactional outbox |
| Open-RMF recording | Python task client, correlated acceptance/result, ROS bag and Gazebo/RViz footage | Separate client, upstream office world and fleet adapter; not browser-to-RMF integration |
| Legacy adapters / Supabase | `src/adapters`, old telemetry hooks and a mock Supabase planning function remain | Not supported execution paths. VDA orders contain hardcoded coordinates; no compliance claim |

The supported core is worth keeping. Three.js renders state, not execution
truth. PostgreSQL already provides the queue's arbitration and durability.
RabbitMQ is optional for correctness. The bridge already bounds commands,
validates inputs, checks readiness, holds uncertain goals and exports diagnostics.

## Gaps, in order

| Priority | Finding | Next acceptance check |
| --- | --- | --- |
| P0 | A late nonterminal worker report records expiry then raises inside the transaction, rolling the expiry event back | Return 409 while durably retaining `unknown`, one event, unchanged lease and robot reservation |
| P0 | Dispatch UUIDs authorize API updates, but are not durable, monotonic fencing at the robot boundary. Bridge state is in memory | Crash/restart and delayed-send tests must show when dispatch is forbidden; do not automatically redispatch uncertain work |
| P1 | Simulator, mission API and RMF client have different models and authorities | Define one versioned service mission contract and connect one UI path end to end |
| P1 | Queued missions have no total admission bound; expiry scanning in `claim` can lock many rows | Measure queue size/contention, then bound admission and recovery batches with tests |
| P1 | Claimed robot IDs come from a worker-provided roster; shared worker credentials permit broad updates | Decide deployment trust boundary and robot ownership before adding remote workers |
| P1 | No background reconciliation: expiry is observed on claim/report; status reads alone do not advance recovery | Specify bounded expiry detection under no new work and interrupted workers |
| P1 | No public-load authentication, TLS boundary, tenant isolation or abuse controls | Keep service loopback/private; deployment design precedes external exposure |
| P2 | Current scheduler is FIFO for requested, unoccupied robots; no capabilities, deadlines or fairness policy | Reproducible contention workload and allocation invariants before new algorithms |
| P2 | Events audit state changes but do not reconstruct executable workflows | Define event schema, ordering and replay invariants; distinguish replay UI from durable execution |
| P2 | Metrics lack execution histograms, tracing and recovery timing; no scale baseline | Add correlated diagnostics around measured queue/dispatch failures, with bounded metric labels |

No DAG execution, inference service, Kafka deployment, Kubernetes deployment,
1,000-robot capacity, 10,000-events/s rate or production customer fleet is established.
The parser generates random IDs; equivalent input does not yet produce a canonical
mission IR. Priority/time-window fields in the legacy plan are not scheduling guarantees.

## Baseline checks

- Browser: 125 tests across 11 files, 3.03 s wall time on this run.
- Bridge without ROS: gateway 23, transport 4, audit 4, health 3 tests passed.
- Open-RMF request/response protocol: 3 tests passed.
- PostgreSQL mission API and worker: 15 tests passed in 1.09 s before changes.
- Late-report regression: failed on the baseline (`dispatching` remained after 409).
- Existing main CI passed before this branch, including container ROS and Compose
  smoke tests. These integration paths have not yet been rerun on this branch.
- Python 3.14 host tests initially needed the documented `PYTHONPATH`; the health
  test required permission to bind a local socket. Neither was a product failure.
- TestClient emits a Starlette/httpx deprecation warning; dependency migration remains open.

The [database baseline](../../services/mission_api/benchmarks/results/initial-queue.json)
measured 200 serial lifecycle cycles after 20 warmups: 148.52 cycles/s; claim p99
3.089 ms; client CPU 0.923 s; process peak RSS 63,754,240 bytes. This is a local
Store/database microbenchmark with no HTTP, concurrent claim contention, ROS or
robot motion. It is not scheduler capacity or a service SLO. Server resource use
and full-system latency remain unmeasured. Low sample counts limit tail estimates.

## Architectural reference notes

These are design inputs, not technologies we plan to copy wholesale.

- [Borg](https://research.google.com/pubs/archive/43438.pdf): distinguish eligibility
  constraints from placement preferences; measure utilization and scheduling cost.
- [Omega](https://research.google/pubs/omega-flexible-scalable-schedulers-for-large-compute-clusters/):
  shared state needs conflict detection. Retain database arbitration; parallel
  schedulers are unjustified until contention is measured.
- [Kubernetes controllers](https://kubernetes.io/docs/concepts/architecture/controller/):
  reconciliation repeatedly compares desired and observed state. Robot execution
  also needs explicit handling for uncertain physical side effects.
- [Temporal durable execution](https://docs.temporal.io/durable-execution):
  persisted decisions and replay differ from retrying external actions. Current
  lifecycle history is not a durable workflow interpreter.
- [Kafka delivery semantics](https://kafka.apache.org/20/design/design/):
  guarantees depend on the transaction boundary. A database commit cannot prove
  a robot action happened exactly once. No need to add Kafka for wakeups.
- [Open-RMF demos](https://github.com/open-rmf/rmf_demos): fleet adapters and task
  dispatch are an integration boundary; the existing task client is our first
  verified path, not a custom replacement for RMF traffic control.
- [VDA 5050 2.1](https://www.vda.de/dam/jcr%3Af0c9c019-1506-4dee-998a-e92723fbf025/VDA5050-V2.1.0-2025-01.pdf):
  orders and observed state require protocol-specific contracts. Retain the legacy
  adapter as unsupported until versioned conformance fixtures replace placeholders.
- ROS QoS is explicitly configured in `node.py`: best-effort volatile pose data,
  depth 1, battery depth 5. Official Jazzy QoS documentation was access-blocked
  during this review; protocol-level loss/reordering tests are still needed.
- Outbox decision: retain database polling for advisory wakeups. Introduce a
  transactional outbox only when external event delivery becomes a required
  durable contract, with acknowledgement/retry semantics and deduplication tests.

Next: finish the expiry transaction fix, then test bridge restart/worker ownership
before introducing a shared mission compiler. Keep the current UI and real-run
recordings intact. No new infrastructure dependency is needed for this increment.

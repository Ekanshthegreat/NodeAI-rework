# Mission execution milestones

The browser simulator, mission service and recorded ROS run currently have separate
execution paths. The goal is one explainable, fault-tested operator path.

## Next failure drill

Queue work for two robots. Stop one worker after its robot accepts a command
but before it acknowledges dispatch. Leave the other robot without a worker.
Use [queue metrics](../MISSIONS.md#inspect-mission-state) to distinguish the
two cases. Record the event history and count actual robot commands across a
restart. A replacement worker must leave uncertain actions for reconciliation.

If worker pools move to Kubernetes, test a Go controller against repeated
reconciliation and deleted worker pods. Limit its ownership to Deployments.
Mission leases and action outcomes stay in PostgreSQL.

## Ordered increments

1. **Bound admission.** Cap the queued backlog across API instances. Preserve
   idempotent retries at capacity; rejected requests create no event or mission.
   Measure the admission lock before attempting to scale it.
2. **Share the mission contract.** Version the API representation and generate or
   verify TypeScript types against it. Cover validation/error responses and event
   cursors. Keep simulator state separate from observed execution state.
3. **Connect one operator flow.** Submit, watch events and reconcile through a
   local console. Test API/worker restart and a real ROS action fixture. Define
   operator sessions before exposing a remote UI; never embed service tokens in
   the public static website.
4. **Persist gateway ownership.** Allocate monotonic per-robot generations and
   persist accepted dispatch IDs/payload identity at the bridge. Reject stale
   generations after restart; repeated identical acceptance returns known state.
   A crash between acceptance and physical action remains uncertain, not an
   invitation to resend. Document the single-authority assumption and in-flight
   action limits; this does not establish exactly-once physical motion.
5. **Exercise failures end to end.** Kill a worker before/after send, lose claim
   replies and acknowledgments, delay commands, partition the bridge and stop the
   broker. Keep uncertain robot reservations. Correlate API events, worker logs
   and gateway observations with stable IDs and bounded metric labels.
6. **Validate fleet load.** Use 100 simulated robot clients and multiple workers;
   retain the workload, offered load, accepted/rejected counts, queue size,
   resource use and drain/recovery times. Separately preserve a real ROS/Gazebo
   navigation demo. Simulated clients do not become 100 physical robots.
7. **Release evidence.** Fresh-checkout command, architecture diagram, short
   integrated demonstration, CI artifacts and a limitations section. Remove or
   isolate obsolete adapters. Review/merge and deployment remain user decisions.

## Completion checks

Each increment includes one focused implementation, a regression or failure
scenario, and a short note explaining the boundary and tradeoff. Scale and
fencing remain unearned claims until their checks pass. No Kafka, Temporal or
Kubernetes dependency is required merely to match a technology list.

## Current increment

Bounded admission is being implemented on `queue-admission`. A transaction-scoped
PostgreSQL advisory lock serializes insert/count/event admission, including across
API processes. The queue cap counts queued missions only, not history or active
robots. A full queue returns 503 with Retry-After; existing idempotency keys still
resolve. This favors simple correctness; contention measurement is a later gate.

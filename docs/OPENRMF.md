# OpenRMF simulation demo

Status: a cloud recording job is prepared; its simulator run is not yet validated.

## Start with the hosted example

[Artefacts' office example](https://docs.artefacts.com/example-projects/openrmf/)
provides Gazebo recordings, ROS bags and navigation test results. The
[hosted project](https://app.artefacts.com/artefacts-demos/open-rmf-demo/)
requires sign-in. It is an upstream reference, not a recording of NodeAI.

The signed-in example currently grants viewer access. The inspected runs expose
metrics and logs, but no downloadable video or ROS bag. Our own free workspace is
[NodeAI on Artefacts](https://app.artefacts.com/nodeai-ekansh/nodeai-openrmf).

The [recording job](../integrations/openrmf/README.md) pins an official Jazzy demo
image and sends a patrol request through ROS task API topics. It records accepted
task IDs, robot positions, a ROS bag and the virtual display. Its protocol tests
run in CI; rendering and simulator compatibility still need a cloud run.
This tests the new task client, not the browser RMF adapter.

## Connect NodeAI

The intended path is:

```text
NodeAI task form → integration service → RMF Web API
                                            ↓
                                  RMF fleet adapter → Gazebo
                                            ↓
                              robot/task state → NodeAI
```

The existing `src/adapters/rmf.ts` uses NodeAI-specific `dispatch_mission` and
`telemetry` messages. It needs a compatible translating service; it is not a
native RMF Web API client. The separate [ROS bridge](ROS2.md) targets Nav2 actions.

Use the [RMF Web API server](https://github.com/open-rmf/rmf-web/tree/jazzy/packages/api-server)
for task submission and state. Pin compatible ROS, simulator, RMF and API versions
before implementing their payload mapping. Keep fleet allocation and traffic
coordination in RMF; do not run NodeAI's browser planner against those robots.

## Recording checklist

- Begin with the upstream office world and one supported patrol task.
- Submit from NodeAI and retain the accepted RMF task identifier.
- Show Gazebo motion alongside NodeAI's received robot/task state.
- Verify completion against the same task identifier; keep logs and runtime versions.
- Add a two-robot scenario only after the single-task round trip works.

A cloud batch job can exercise NodeAI's integration service without a live
browser connection. A live side-by-side recording additionally needs a reachable,
authenticated API or a separately hosted simulator session.

Credit Open-RMF for its simulator world, robot assets and coordination stack.
Link external recordings as upstream examples. Record our own integrated run
before describing footage as a NodeAI demonstration.

## Sources

- [Open-RMF demos and office scenario](https://github.com/open-rmf/rmf_demos)
- [Artefacts cloud execution](https://docs.artefacts.com/user-guide/cloud-simulation/)
- [Artefacts plans and quotas](https://artefacts.com/pricing/)

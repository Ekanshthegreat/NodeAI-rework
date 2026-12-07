# OpenRMF office run

[Watch the Gazebo and RViz recordings](https://nodeai.vip/#/recording).

NodeAI's patrol client has been exercised against the upstream Open-RMF office
simulation in Artefacts: ROS 2 Jazzy, Gazebo Harmonic, one named robot and a patrol
to `lounge`. The recording uses a tilted Gazebo camera and a separate RViz view.

## What runs

```text
NodeAI patrol client → ROS task API → RMF fleet adapter → Gazebo robot
                             ↑                 ↓
                      task acceptance     robot state
```

The test correlates the accepted task ID with the selected robot's state, checks
motion away from the start, and requires three consecutive position samples
within 0.4 m of the graph waypoint. This is an arrival check; final RMF task-state
completion is a separate event.

[Task evidence](https://nodeai.vip/demos/openrmf/evidence.json) contains the
request, response, result, controller revision and file hashes.
[Run data](https://nodeai.vip/demos/openrmf/run-data.zip) preserves the measured
poses, JUnit result and ROS bag. The videos retain their original timing.

## Reproduce

See the [recording job](../integrations/openrmf/README.md). Its pinned base image
contains the office assets. The Mac submits the job; Linux in Artefacts runs the
simulator and captures the virtual displays. No local ROS installation is needed.

[Validated cloud run](https://app.artefacts.com/nodeai-ekansh/nodeai-openrmf/job/3ef688f0-4dba-4cc0-ba44-3ae5c16874ab)
(requires project access).

## Browser integration

The existing `src/adapters/rmf.ts` expects NodeAI-specific WebSocket messages.
Connecting that browser path still needs a translating service or an RMF Web API
client. This recording exercises `integrations/openrmf/office_client.py` directly.
The separate [ROS bridge](ROS2.md) targets Nav2 actions.

## Upstream

Office world, robot assets and fleet coordination: [Open-RMF demos](https://github.com/open-rmf/rmf_demos).
[Artefacts' example](https://docs.artefacts.com/example-projects/openrmf/)
provided the starting reference. Our footage and task evidence come from the
NodeAI project, rather than the example's archived runs.

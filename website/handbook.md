# A map of the system.

NodeAI connects typed mission plans, a local fleet simulator and a separate ROS 2 navigation bridge. This handbook follows the boundaries between them.

## Start with a moving robot

The [quickstart](website/quickstart.md) runs the browser simulator without credentials. Dispatch a delivery, inject a fault, then inspect the recording. The same run gives you a concrete example for the architecture.

## Choose a path

| You want to… | Start here |
| --- | --- |
| Run the simulator | [Quickstart](website/quickstart.md) |
| Follow state through the code | [Architecture](ARCHITECTURE.md) |
| Understand parsing and recovery | [Missions](MISSIONS.md) |
| Connect a ROS 2 fixture or Nav2 | [ROS 2 bridge](ROS2.md) |
| Run services and persistence | [Operations](OPERATIONS.md) |
| Walk through failure scenarios | [Demo walkthrough](DEMO.md) |

## Two runtimes, one clear boundary

The browser simulator uses a pure TypeScript state machine and local path planning. Its robots and cargo are simulated. ROS mode uses a separate bridge and Nav2 action lifecycle. A successful fixture test demonstrates message transport, not hardware navigation.

The simulator supports constrained commands, clearance checks, bounded reassignment, snapshot persistence and recorded playback. Hardware validation and a trained language planner are outside the current implementation.

## Read the code with a question

Start at `src/simulation/engine.ts`. Ask what a mission owns, what a tick can change, and what happens when a route fails. Then follow `src/store/useFleetStore.ts` to see how the UI applies those transitions.

[Open the source](https://github.com/Ekanshthegreat/NodeAI-rework) or continue to the quickstart.

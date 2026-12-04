# Run the simulator locally

You need Node.js 22.12 or newer. No API keys or robot hardware are required for the local simulator.

## Run locally

```sh
git clone https://github.com/Ekanshthegreat/NodeAI-rework.git
cd NodeAI-rework
npm ci
npm run dev
```

Open the local address printed by Vite, then choose **Explore mission control**.

## Give the fleet a task

Use the default delivery command:

```text
Deliver supplies from Pharmacy to Ward A
```

The planner validates the named locations and task structure. The engine assigns an eligible robot, navigates to the pickup, records the cargo, then completes the delivery.

## See recovery happen

Block the assigned robot while it is moving. With automatic recovery enabled, the engine waits three simulation seconds and tries one reassignment. After pickup, the replacement must collect the cargo from the stopped robot.

The event log explains each transition. Open **Replay** after the mission ends to seek through saved snapshots. Replay reads recordings; it does not move the live fleet.

## Verify your checkout

```sh
npm run test:run
npm run build
```

For real ROS action transport, continue to the [ROS 2 guide](ROS2.md). For the path from input to state transitions, open [Architecture](ARCHITECTURE.md).

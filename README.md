# NodeAI

Assign robot missions, simulate failures in the browser, or dispatch goals to ROS 2.

[Simulator](https://nodeai.vip/#/app) · [Handbook](https://nodeai.vip/docs/) · [Architecture](docs/ARCHITECTURE.md) · [CI](https://github.com/Ekanshthegreat/NodeAI-rework/actions/workflows/ci.yml)

| Gazebo · office patrol | RViz · map and traffic |
| --- | --- |
| [![Angled view of the office](public/demos/openrmf/office.jpg)](https://nodeai.vip/#/recording) | [![Robot route in RViz](public/demos/openrmf/rviz.jpg)](https://nodeai.vip/#/recording) |

**[Watch the 39-second patrol](https://nodeai.vip/#/recording)** · 11.6 m traveled · 0.25 m from the goal

Two views of one [Open-RMF](https://github.com/open-rmf/rmf_demos) simulation on Artefacts.
The [Python client](integrations/openrmf/README.md) submitted the patrol.
[Task log](public/demos/openrmf/evidence.json) · [ROS bag](https://nodeai.vip/demos/openrmf/run-data.zip)

## Try a handoff

With Node.js 24, run the simulator locally.

```sh
npm ci
npm run dev
```

Enter **Deliver supplies from Pharmacy to Ward A**. Block the robot after pickup,
then open Replay to see which robot took over. The browser runs this scenario locally.

## Dispatch paths

```mermaid
flowchart LR
  UI[Browser] --> Sim[Local simulator] --> Replay[Replay]
  UI -->|Direct control| Bridge[ROS 2 bridge]
  Client[HTTP client] --> API[FastAPI] --> DB[(PostgreSQL)]
  Worker[Worker] -->|Claim and report| API
  Worker -->|Dispatch| Bridge
  Bridge --> Nav[Nav2]
```

PostgreSQL owns mission state. RabbitMQ wakes workers, which also poll.
If a lease expires, the robot stays reserved until the outcome is reconciled.
The recorded patrol is a separate simulation. Hardware validation is still open.

[Python SDK and CLI](sdk/python/) · [Mission service](docs/MISSIONS.md) · [ROS setup](docs/ROS2.md) · [Operations](docs/OPERATIONS.md) · [MIT](LICENSE)

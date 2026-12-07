# NodeAI

[![CI](https://github.com/Ekanshthegreat/NodeAI-rework/actions/workflows/ci.yml/badge.svg)](https://github.com/Ekanshthegreat/NodeAI-rework/actions/workflows/ci.yml)

A robot mission console with a browser simulator and a ROS 2 Jazzy / Nav2 bridge.

| Gazebo · angled view | RViz · map & traffic |
| --- | --- |
| [![Office patrol in Gazebo](public/demos/openrmf/office.jpg)](https://nodeai.vip/#/recording) | [![The same patrol in RViz](public/demos/openrmf/rviz.jpg)](https://nodeai.vip/#/recording) |

**[Watch the 39-second run →](https://nodeai.vip/#/recording)**
NodeAI’s Python task client submits a patrol to Open-RMF. The robot travels 11.6 m
to the lounge; the arrival check measures 0.25 m from the goal. Both recordings
come from the same ROS 2 Jazzy / Gazebo run, at original speed.
[Request, response & result](public/demos/openrmf/evidence.json) ·
[ROS bag & run data](https://nodeai.vip/demos/openrmf/run-data.zip) ·
[Controller & reproduction notes](integrations/openrmf/README.md).
Office world and robots: [Open-RMF](https://github.com/open-rmf/rmf_demos); hosted recording: Artefacts.

[Website](https://nodeai.vip/) · [Handbook](https://nodeai.vip/docs/) ·
[Architecture](docs/ARCHITECTURE.md) · [ROS setup](docs/ROS2.md) ·
[Persistent missions](docs/MISSIONS.md) · [Operations](docs/OPERATIONS.md)

## Run the simulator

Node.js 24:

```sh
npm ci
npm run dev
```

The 3D view uses Three.js through React Three Fiber. Select a robot to inspect
its status, follow it, or switch to the top-down camera. Routes and location labels
can be toggled independently. The scene draws the same positions and map geometry
as the 2D view, including the exact restricted-area polygons. Routes use clear
straight sections and checked rounded turns. Robots accelerate, brake and turn
with bounded rates.

Try `Deliver supplies from Pharmacy to Ward A`. Block the assigned robot after
pickup to exercise reassignment, then open Replay to inspect the recorded run.
Commands use a small grammar; unsupported instructions fail before dispatch.

## How it fits together

```mermaid
flowchart LR
  Browser[React console] --> Sim[TypeScript fleet engine]
  Sim --> Replay[Browser snapshots and replay]
  APIClient[HTTP client] --> API[FastAPI mission service]
  API --> DB[PostgreSQL mission state]
  Worker[Dispatch worker] --> API
  Worker --> WS
  Browser --> WS[Validated WebSocket commands]
  WS --> Queue[Bounded command queue]
  Queue --> ROS[ROS gateway and Nav2 actions]
  ROS --> Audit[SQLite event history]
  ROS --> WS
  ROS --> Health[Health and Prometheus metrics]
```

The simulator runs entirely in the browser. ROS control connects to a separate
Python bridge: Nav2 handles planning and motion, while NodeAI handles assignment,
waypoint sequencing and cancellation. The two paths do not share robot state.

| Browser | ROS bridge |
| --- | --- |
| Footprint-aware routes, traffic yielding and cargo handoff | Single pose or up to 20 sequential waypoints |
| Pause, faults and one reassignment attempt | One active goal per robot; hold uncertain outcomes |
| Saved runs, playback and JSON export | SQLite audit, health checks and queue metrics |

## Run the bridge

Follow [ROS setup](docs/ROS2.md) for Jazzy dependencies and robot configuration.
The example config enables local audit storage and diagnostics on port 8766.

```sh
ros2 launch nodeai_bridge bridge.launch.py config_path:=/absolute/path/robots.json
curl http://127.0.0.1:8766/healthz
curl http://127.0.0.1:8766/metrics
```

[Operations](docs/OPERATIONS.md) covers audit export, degraded health and restarts.

For persisted submissions and restart reconciliation, run the
[mission service](docs/MISSIONS.md) with `docker compose --profile demo up --build`.
Its separate worker dispatches through the same ROS bridge.

## Check changes

```sh
npm run format:check
npm run lint
npm run test:run
npm run build
```

CI also runs transport, audit and health checks without ROS, plus the Jazzy
container tests with real action messages. The browser demo needs no hardware;
the ROS tests use a test action server.

## Scope

The simulator checks robot footprints and traffic at fixed steps on a static map.
A narrow passage can stay occupied until the blocking robot moves or the mission times out. The ROS bridge is a local integration prototype, with
no hardware deployment validation. Audit history records observations; it does
not restore action clients or resume goals after a restart. Older vendor adapters
under `src/adapters/` are outside the supported simulator/ROS paths.

[MIT license](LICENSE) · [Changes](CHANGELOG.md)

## Website and handbook

The homepage in `src/pages/LoginPage.tsx` links to the simulator and documentation.
The cover plays the recorded Open-RMF patrol, with links to both camera views
and the task evidence. The simulator remains at `/app`. Documentation is built from the guides
in `docs/` and the introduction in `website/`:

```sh
python3 -m pip install -r website/requirements.txt
npm run build
python3 scripts/build_docs.py --out dist/docs
python3 scripts/check_site.py dist
```

GitHub Actions builds and publishes the site directly to GitHub Pages after CI
passes. Hash routes support simulator refreshes; documentation uses ordinary HTML.
The Pages configuration supplies the asset base path for either the project URL
or a custom domain. To connect `nodeai.vip`, set the domain in Pages and point its
DNS at GitHub Pages. No Bolt build or publishing step is required.

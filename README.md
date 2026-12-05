# NodeAI

[![CI](https://github.com/Ekanshthegreat/NodeAI-rework/actions/workflows/ci.yml/badge.svg)](https://github.com/Ekanshthegreat/NodeAI-rework/actions/workflows/ci.yml)

A robot mission console with a browser simulator and a ROS 2 Jazzy / Nav2 bridge.

[Website](https://ekanshthegreat.github.io/NodeAI-rework/) · [Handbook](https://ekanshthegreat.github.io/NodeAI-rework/docs/) ·
[Architecture](docs/ARCHITECTURE.md) · [ROS setup](docs/ROS2.md) ·
[Persistent missions](docs/MISSIONS.md) · [Operations](docs/OPERATIONS.md) · [Demo guide](docs/DEMO.md)

![Mission control](docs/images/mission-control.png)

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
The cover uses demo-site geometry and a route from the local planner; its motion
is an illustration. The simulator remains at `/app`. Documentation is built from the guides
in `docs/` and the introduction in `website/`:

```sh
python3 -m pip install -r website/requirements.txt
npm run build
python3 scripts/build_docs.py --out dist/docs
python3 scripts/check_site.py dist
```

GitHub Pages builds the site after CI passes. `netlify.toml` provides the root-domain
build with normal browser routes; Pages uses hash routes under its project path.

`nodeai.vip` uses the existing Bolt project as a deployment adapter.
`website/bolt-build.mjs` downloads the successful Pages build, verifies every
file against `site-files.json`, and converts project-relative asset URLs for the
root domain. Source links are preserved. A failed transfer keeps the previous
build intact. Publishing an update in Bolt pulls the latest successful build.

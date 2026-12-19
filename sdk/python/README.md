# NodeAI operator client

Use Python 3.10+ in a virtual environment. From the repository root, start
the local mission service and install the client.

```sh
docker compose up --build --wait -d
python -m pip install ./sdk/python
export NODEAI_API_TOKEN=operator-local-development
nodeai submit agv1 1 2 --key delivery-001
```

Use the returned ID with `nodeai get ID` and `nodeai events ID`. The default
stack queues work. Use the [demo profile](../../docs/MISSIONS.md) to run a
ROS fixture. The example token is for local development only.

Repeat the submit command with the same key. The service returns the same
mission ID. Change the destination while keeping that key and the service
returns HTTP 409.

## Two stops from Python

```python
import os
from nodeai_operator import Missions

with Missions("http://127.0.0.1:8000", os.environ["NODEAI_API_TOKEN"]) as api:
    route = [{"x": 1, "y": 2, "yaw": 0}, {"x": 2, "y": 1, "yaw": 0}]
    mission = api.submit("agv1", route, key="delivery-002")
    for event in api.events(mission["id"]):
        print(event["sequence"], event["state"])
```

After a timeout, repeat the same key and payload. A changed route needs a
new key. HTTP errors raise `httpx.HTTPStatusError`. A 409 means the key
already belongs to another request. On 503 check the Retry-After header.

Events stop at the first short page. Save the last sequence after processing
each event and pass it as `after` on the next call. Sequences can skip when
other robots report events. Versions within a mission must advance by one.
When resuming, the first version is unknown until the first row arrives.

Treat raw mission dictionaries as private. They can contain dispatch tokens.
The CLI prints only the ID, robot, state and version for submit and get.

## Wait for an outcome

Use `api.wait(mission["id"], timeout=40)` inside the client context to poll
until the mission finishes or enters `unknown`. Check the returned state.
An unknown outcome needs reconciliation. A polling timeout stops observation
only. Resume with the same mission ID. Network errors propagate separately.

From a shell, run `nodeai wait ID --timeout 40`. Exit code 0 means success,
3 means a different outcome (including unknown), and 4 means the polling
deadline expired. A network error returns 1. Keep the ID to check again.

# Worker restart drill

Use an isolated test namespace with an existing mission API, lease recovery
and simulated bridge. The worker expects services named `api` and `ros-fixture`
and a Secret `nodeai-worker` with key `token` matching the API worker credential.
This example uses local images and plain HTTP on a trusted test network.

From the repository root, with a local kind cluster selected:

```sh
docker build -t nodeai-worker:local -f services/mission_api/Dockerfile .
kind load docker-image nodeai-worker:local
kubectl kustomize deploy/worker
kubectl -n nodeai-test apply -k deploy/worker
kubectl -n nodeai-test scale deployment/nodeai-worker --replicas=1
```

Applying the base again scales it back to zero. Without RabbitMQ the worker
polls the API. A running pod alone does not demonstrate bridge connectivity.

1. Queue two missions for one simulated robot. Once the first is running,
   scale to zero. The worker should finish the first and leave the second
   queued. Check the mission events before scaling up again.
2. The 210-second termination window allows time for the 150-second worker
   deadline and network calls. Forced termination can still occur. Never infer
   success from a pod disappearing.
3. For a deterministic crash before acknowledgement, use the
   [service test setup](../../docs/MISSIONS.md#work-on-the-service) and run
   `pytest services/mission_api/tests/test_worker_restart.py -q`.
   The test kills a worker process after a WebSocket fixture receives the
   command. It advances lease expiry in PostgreSQL and verifies that even an
   idle bridge cannot unblock the robot before operator reconciliation.

### What CI exercises

The mission job runs `services/mission_api/tests/test_drain.py` twice. Locally
it signals a subprocess. In kind it scales the Deployment to zero while a
WebSocket fixture holds the first reply. The fixture waits for the worker's
drain log before replying. Kubernetes can mark a pod for deletion before
the worker receives SIGTERM, so claims are still possible in that interval. A new pod must finish the second
mission with a different worker ID. The test expects two distinct commands
in total.

Only the workers run inside kind. The API and simulated bridge bind to the
runner's Docker gateway on ephemeral ports. PostgreSQL stays on the runner.
This checks worker handoff, not ROS navigation or physical movement.

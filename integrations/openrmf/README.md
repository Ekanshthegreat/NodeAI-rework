# OpenRMF office recording

Cloud-validated task-client recording. [Watch both views](https://nodeai.vip/#/recording).
Entry point: `office_client.py`; transport: the RMF ROS task API.

The container starts the upstream office world and captures Gazebo and RViz on
separate virtual displays. A tilted camera shows the 3D building; RViz shows traffic. It sends one named-robot patrol request to `lounge`, correlates the RMF
acceptance, checks robot motion and arrival, and saves video, a ROS bag and JSON
evidence. Arrival is distinct from RMF's final task-completion event.

The ROS/Gazebo container runs on Linux amd64 in Artefacts. The Mac only needs the
Artefacts CLI; no local ROS installation or NVIDIA GPU is required for this path.
Software rendering was checked in the validated cloud run.

```sh
cd integrations/openrmf
python3 -m unittest -v test_protocol
artefacts login
artefacts run-remote office_recording
```

The project is `nodeai-ekansh/nodeai-openrmf`. Only this directory is packaged.
Generated output and local environment files are excluded. The job has an
eight-minute timeout; it uses the account's cloud quota. Do not enable a schedule
for a recording-only workflow; each manual run consumes quota.

Inspect `output/office.mp4`, `rviz.mp4`, `result.json`, `request.json`, `response.json`,
`poses.jsonl`, the ROS bag and process logs. A successful protocol unit test does
not establish that the simulator, rendering or cloud packaging works.

Upstream office world, robots and fleet coordination: [Open-RMF demos](https://github.com/open-rmf/rmf_demos), Apache-2.0.
Our patrol payload follows its [Jazzy dispatch interface](https://github.com/open-rmf/rmf_demos/blob/jazzy/rmf_demos_tasks/rmf_demos_tasks/dispatch_patrol.py).
Keep upstream license notices with the image/assets. No upstream recording is
presented as NodeAI footage.

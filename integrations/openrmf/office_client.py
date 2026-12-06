"""Submit one real RMF task; record its acceptance and robot arrival evidence."""
import json
import math
import time
import uuid
from pathlib import Path

import rclpy
import yaml
from ament_index_python.packages import get_package_share_directory
from rclpy.node import Node
from rclpy.qos import QoSProfile, DurabilityPolicy, ReliabilityPolicy
from rmf_fleet_msgs.msg import FleetState
from rmf_task_msgs.msg import ApiRequest, ApiResponse
from rosgraph_msgs.msg import Clock

from protocol import accepted_task_id, goal_location, patrol_request


class OfficeClient(Node):
    def __init__(self, output):
        super().__init__("nodeai_office_recording")
        self.output = output
        self.request_id = "nodeai_" + str(uuid.uuid4())
        self.fleet = self.robot = self.response = self.sim_ms = None
        self.task_ids = set()
        self.samples = []
        reliable = QoSProfile(depth=10, durability=DurabilityPolicy.TRANSIENT_LOCAL)
        self.publisher = self.create_publisher(ApiRequest, "task_api_requests", reliable)
        self.create_subscription(ApiResponse, "task_api_responses", self.response_received, reliable)
        telemetry = QoSProfile(depth=10, reliability=ReliabilityPolicy.BEST_EFFORT)
        self.create_subscription(FleetState, "fleet_states", self.fleet_received, telemetry)
        self.create_subscription(Clock, "clock", self.clock_received, telemetry)

    def clock_received(self, msg):
        self.sim_ms = msg.clock.sec * 1000 + msg.clock.nanosec // 1_000_000

    def response_received(self, msg):
        if msg.request_id == self.request_id and self.response is None:
            self.response = json.loads(msg.json_msg)
            (self.output / "response.json").write_text(json.dumps(self.response, indent=2))

    def fleet_received(self, msg):
        for robot in msg.robots:
            if robot.name != "tinyRobot1":
                continue
            if self.fleet is not None and msg.name != self.fleet:
                continue
            self.fleet, self.robot = msg.name, robot
            self.task_ids.add(robot.task_id)
            self.samples.append({"wall_time": time.monotonic(), "sim_ms": self.sim_ms,
                                 "x": robot.location.x, "y": robot.location.y,
                                 "level": robot.location.level_name, "task_id": robot.task_id})

    def wait_for(self, predicate, seconds, label):
        deadline = time.monotonic() + seconds
        while not predicate():
            if time.monotonic() >= deadline:
                raise TimeoutError(label)
            rclpy.spin_once(self, timeout_sec=0.2)

    def patrol(self, place="lounge"):
        self.wait_for(lambda: self.robot is not None and self.sim_ms is not None
                      and self.publisher.get_subscription_count() > 0,
                      100, "Office robot, simulation clock or task subscriber did not become ready")
        graph_path = Path(get_package_share_directory("rmf_demos_maps")) / "maps/office/nav_graphs/0.yaml"
        graph = yaml.safe_load(graph_path.read_text())
        level, x, y = goal_location(graph, place)
        start = (self.robot.location.x, self.robot.location.y)
        if math.hypot(start[0] - x, start[1] - y) < 1:
            raise ValueError("Demo destination is too close to the starting position")
        payload = patrol_request(place, self.sim_ms, self.fleet, self.robot.name)
        (self.output / "request.json").write_text(json.dumps({"request_id": self.request_id, **payload}, indent=2))
        msg = ApiRequest(request_id=self.request_id, json_msg=json.dumps(payload))
        self.publisher.publish(msg)
        self.wait_for(lambda: self.response is not None, 30, "No correlated RMF task response")
        task_id = accepted_task_id(self.response)

        def arrived():
            recent = self.samples[-3:]
            return (task_id in self.task_ids and len(recent) == 3
                    and all(p["level"] == level and math.hypot(p["x"] - x, p["y"] - y) < 0.4
                            for p in recent)
                    and math.hypot(self.robot.location.x - start[0], self.robot.location.y - start[1]) > 1)

        self.wait_for(arrived, 220, "Accepted robot did not reach the named waypoint")
        return {"request_id": self.request_id, "task_id": task_id, "robot": self.robot.name,
                "fleet": self.fleet, "place": place, "result": "arrival_verified",
                "distance_to_goal_m": math.hypot(self.robot.location.x - x, self.robot.location.y - y)}


def run(output):
    rclpy.init()
    client = OfficeClient(output)
    try:
        result = client.patrol()
        (output / "result.json").write_text(json.dumps(result, indent=2))
        return result
    finally:
        with (output / "poses.jsonl").open("w") as stream:
            for sample in client.samples:
                stream.write(json.dumps(sample) + "\n")
        client.destroy_node()
        rclpy.shutdown()

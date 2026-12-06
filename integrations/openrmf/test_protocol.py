import unittest
from protocol import accepted_task_id, goal_location, patrol_request


class ProtocolTests(unittest.TestCase):
    def test_request_uses_simulation_time_and_named_robot(self):
        request = patrol_request("lounge", 1234, "tinyRobot", "tinyRobot1")
        self.assertEqual(request["type"], "robot_task_request")
        self.assertEqual(request["robot"], "tinyRobot1")
        self.assertEqual(request["request"]["unix_millis_earliest_start_time"], 1234)
        self.assertEqual(request["request"]["description"], {"places": ["lounge"], "rounds": 1})
        for bad in (None, -1, 1.5, True):
            with self.assertRaises(ValueError):
                patrol_request("lounge", bad, "tinyRobot", "tinyRobot1")

    def test_rejection_or_missing_booking_is_not_success(self):
        for response in ({"success": False}, {"success": True},
                         {"success": True, "state": {"booking": {"id": ""}}}):
            with self.assertRaises(ValueError):
                accepted_task_id(response)
        self.assertEqual(accepted_task_id({"success": True, "state": {"booking": {"id": "patrol-7"}}}), "patrol-7")

    def test_unknown_or_ambiguous_waypoint_is_rejected(self):
        level = {"vertices": [[2, 3, {"name": "lounge"}]]}
        self.assertEqual(goal_location({"levels": {"L1": level}}, "lounge"), ("L1", 2, 3))
        with self.assertRaises(ValueError):
            goal_location({"levels": {"L1": level}}, "missing")
        with self.assertRaises(ValueError):
            goal_location({"levels": {"L1": level, "L2": level}}, "lounge")

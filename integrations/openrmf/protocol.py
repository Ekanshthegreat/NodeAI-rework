"""Small, transport-independent boundary for the first OpenRMF patrol demo."""
import math


def patrol_request(place, now_ms, fleet, robot):
    for value in (place, fleet, robot):
        if not isinstance(value, str) or not value.strip() or len(value) > 128:
            raise ValueError("A named place, fleet and robot are required")
    if type(now_ms) is not int or now_ms < 0:
        raise ValueError("Request time must be non-negative simulation milliseconds")
    return {
        "type": "robot_task_request", "fleet": fleet, "robot": robot,
        "request": {
            "category": "patrol", "requester": "nodeai",
            "unix_millis_request_time": now_ms,
            "unix_millis_earliest_start_time": now_ms,
            "description": {"places": [place], "rounds": 1},
        },
    }


def accepted_task_id(response):
    if not isinstance(response, dict) or response.get("success") is not True:
        raise ValueError(f"RMF rejected the request: {response!r}")
    try:
        task_id = response["state"]["booking"]["id"]
    except (KeyError, TypeError) as error:
        raise ValueError("RMF acceptance did not contain a task booking ID") from error
    if not isinstance(task_id, str) or not task_id:
        raise ValueError("RMF returned an invalid task booking ID")
    return task_id


def goal_location(graph, place):
    matches = []
    for level, data in graph["levels"].items():
        for x, y, metadata in data["vertices"]:
            if metadata.get("name") == place:
                if not all(isinstance(v, (int, float)) and math.isfinite(v) for v in (x, y)):
                    raise ValueError("Goal coordinates must be finite")
                matches.append((level, x, y))
    if len(matches) != 1:
        raise ValueError(f"Expected one graph waypoint named {place!r}; found {len(matches)}")
    return matches[0]

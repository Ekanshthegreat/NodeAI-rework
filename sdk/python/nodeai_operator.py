"""Operator access to the NodeAI mission service."""
import argparse
from collections.abc import Iterator
import json
import math
import time
import os
import sys
from uuid import UUID

import httpx


def _check_schema(row: dict) -> None:
    if not isinstance(row, dict) or type(row.get("schema_version")) is not int or row["schema_version"] != 1:
        raise ValueError("expected a version 1 mission service response")


def _read_mission(response: httpx.Response, expected_id: str) -> dict:
    mission = response.raise_for_status().json()
    _check_schema(mission)
    if mission.get("id") != expected_id:
        raise ValueError("response does not match requested mission")
    return mission


class Missions:
    def __init__(self, url: str, token: str, *, transport: httpx.BaseTransport | None = None):
        if not token.strip():
            raise ValueError("missing operator token")
        self._http = httpx.Client(
            base_url=url,
            headers={"Authorization": f"Bearer {token}"},
            timeout=5,
            follow_redirects=False,
            transport=transport,
        )

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self._http.close()

    def submit(self, robot_id: str, targets: list[dict], *, key: str) -> dict:
        """Retry an uncertain submission with the same key and payload."""
        response = self._http.post(
            "/missions",
            headers={"Idempotency-Key": key},
            json={"robot_id": robot_id, "targets": targets},
        )
        mission = response.raise_for_status().json()
        _check_schema(mission)
        return mission

    def get(self, mission_id: str) -> dict:
        requested = str(UUID(mission_id))
        return _read_mission(self._http.get(f"/missions/{requested}"), requested)

    def wait(self, mission_id: str, *, timeout: float = 40, interval: float = 0.5) -> dict:
        """Poll until completion or uncertainty. Never cancel or resubmit a mission."""
        if not all(math.isfinite(v) and v > 0 for v in (timeout, interval)):
            raise ValueError("timeout and interval must be positive and finite")
        requested = str(UUID(mission_id))
        deadline = time.monotonic() + timeout
        while (remaining := deadline - time.monotonic()) > 0:
            response = self._http.get(
                f"/missions/{requested}", timeout=min(remaining, 5)
            )
            mission = _read_mission(response, requested)
            state = mission.get("state")
            if state in ("succeeded", "failed", "cancelled", "rejected", "unknown"):
                return mission
            if state not in ("queued", "dispatching", "running"):
                raise ValueError("unrecognized mission state")
            time.sleep(min(interval, max(0, deadline - time.monotonic())))
        raise TimeoutError("mission still pending at polling deadline")

    def events(self, mission_id: str, *, after: int = 0, limit: int = 100) -> Iterator[dict]:
        """Catch up to the first short page. Sequence is global, version is per mission."""
        if after < 0 or not 1 <= limit <= 100:
            raise ValueError("after must be nonnegative and limit must be 1..100")
        path = f"/missions/{UUID(mission_id)}/events"
        expected = 1 if after == 0 else None
        while True:
            response = self._http.get(path, params={"after": after, "limit": limit})
            page = response.raise_for_status().json()
            if not isinstance(page, list) or len(page) > limit:
                raise ValueError("invalid event page")
            for event in page:
                _check_schema(event)
                sequence = event.get("sequence")
                version = event.get("version")
                if type(sequence) is not int or sequence <= after:
                    raise ValueError("event cursor did not advance")
                if type(version) is not int or version < 1 or (expected is not None and version != expected):
                    raise ValueError("unexpected mission version")
                after = sequence
                expected = version + 1
                yield event
            if len(page) < limit:
                return


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    commands = parser.add_subparsers(dest="command", required=True)
    submit = commands.add_parser("submit")
    submit.add_argument("robot")
    submit.add_argument("x", type=float)
    submit.add_argument("y", type=float)
    submit.add_argument("--yaw", type=float, default=0)
    submit.add_argument("--key", required=True)
    commands.add_parser("get").add_argument("mission_id")
    wait = commands.add_parser("wait", help="poll an existing mission without dispatching it again")
    wait.add_argument("mission_id")
    wait.add_argument("--timeout", type=float, default=40)
    events = commands.add_parser("events")
    events.add_argument("mission_id")
    events.add_argument("--after", type=int, default=0)
    args = parser.parse_args()
    token = os.environ.get("NODEAI_API_TOKEN")
    if not token:
        parser.error("set NODEAI_API_TOKEN")

    try:
        with Missions(args.url, token) as api:
            if args.command == "events":
                for event in api.events(args.mission_id, after=args.after):
                    print(json.dumps(event))
                return 0
            if args.command == "submit":
                target = {"x": args.x, "y": args.y, "yaw": args.yaw}
                mission = api.submit(args.robot, [target], key=args.key)
            elif args.command == "wait":
                mission = api.wait(args.mission_id, timeout=args.timeout)
            else:
                mission = api.get(args.mission_id)
            # Never include the worker's dispatch token in terminal output.
            print(json.dumps({k: mission[k] for k in ("id", "robot_id", "state", "version")}))
            if args.command == "wait" and mission["state"] != "succeeded":
                return 3
        return 0
    except TimeoutError as error:
        print(f"nodeai: {error}", file=sys.stderr)
        return 4
    except (httpx.HTTPError, ValueError, KeyError) as error:
        print(f"nodeai: {error}", file=sys.stderr)
        return 1

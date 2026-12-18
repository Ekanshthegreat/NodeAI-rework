import httpx
import pytest

from nodeai_operator import Missions, main


@pytest.fixture
def operator_api(client, monkeypatch):
    # Exercise the installed client against the real routes and test database.
    def forward(request):
        return client.request(request.method, str(request.url), headers=request.headers,
                              content=request.content)

    transport = httpx.MockTransport(forward)
    with Missions("http://testserver", "operator-test-token", transport=transport) as api:
        monkeypatch.setattr("nodeai_operator.Missions", lambda url, token: api)
        yield api


def test_submit_retry_and_interleaved_events(operator_api, client, worker):
    targets = [{"x": 1, "y": 2, "yaw": 0}]
    mission = operator_api.submit("agv1", targets, key="one")
    assert operator_api.submit("agv1", targets, key="one")["id"] == mission["id"]
    with pytest.raises(httpx.HTTPStatusError) as conflict:
        operator_api.submit("agv2", targets, key="one")
    assert conflict.value.response.status_code == 409

    operator_api.submit("agv2", targets, key="two")
    client.post("/worker/claim", headers=worker,
                json={"worker_id": "worker", "robot_ids": ["agv1"]}).raise_for_status()
    assert operator_api.get(mission["id"])["state"] == "dispatching"
    events = list(operator_api.events(mission["id"], limit=1))
    assert [(e["sequence"], e["version"]) for e in events] == [(1, 1), (3, 2)]
    assert list(operator_api.events(mission["id"], after=1)) == events[1:]


def test_terminal_omits_dispatch_credentials(operator_api, client, worker, monkeypatch, capsys):
    mission = operator_api.submit("agv1", [{"x": 0, "y": 0, "yaw": 0}], key="cli")
    claim = client.post("/worker/claim", headers=worker,
                        json={"worker_id": "worker", "robot_ids": ["agv1"]}).json()
    monkeypatch.setenv("NODEAI_API_TOKEN", "operator-test-token")
    monkeypatch.setattr("sys.argv", ["nodeai", "get", mission["id"]])
    assert main() == 0
    output = capsys.readouterr().out
    assert "dispatching" in output
    assert claim["dispatch_token"] not in output


@pytest.mark.parametrize("change", [{"sequence": 1}, {"version": 3}, {"schema_version": 2}])
def test_reject_broken_second_page(change):
    pages = iter([{"sequence": 1, "version": 1}, {"sequence": 2, "version": 2, **change}])

    def respond(request):
        return httpx.Response(200, json=[{"schema_version": 1, **next(pages)}])

    with Missions("http://testserver", "test", transport=httpx.MockTransport(respond)) as api:
        events = api.events("00000000-0000-0000-0000-000000000001", limit=1)
        assert next(events)["version"] == 1
        with pytest.raises(ValueError):
            next(events)

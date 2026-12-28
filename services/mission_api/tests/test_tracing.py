import pytest
from opentelemetry.trace import SpanKind
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from nodeai_missions import tracing
from nodeai_missions.worker import run_once
from test_api import submit
from test_worker import Bridge


@pytest.fixture
def exporter(monkeypatch):
    provider = TracerProvider()
    exporter = InMemorySpanExporter()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    monkeypatch.setattr(tracing, 'tracer', provider.get_tracer('test'))
    yield exporter
    provider.shutdown()


def test_worker_calls_share_one_trace_without_mission_secrets(client, operator, exporter):
    mission = submit(client, operator).json()
    bridge = Bridge()
    result = run_once(client, 'worker-test-token', 'worker1', 'ws://fixture',
                      socket_factory=lambda *a, **kw: bridge)
    assert result['state'] == 'succeeded'
    *calls, dispatch = exporter.get_finished_spans()
    requests = [span for span in calls if span.kind == SpanKind.SERVER]
    clients = {span.context.span_id: span for span in calls if span.kind == SpanKind.CLIENT}
    assert len(requests) == len(clients)
    assert {span.parent.span_id for span in requests} == set(clients)
    assert dispatch.name == 'worker.dispatch'
    assert dispatch.attributes['dispatch.outcome'] == 'succeeded'
    assert requests[0].name == 'POST /worker/claim'
    assert any(span.name == 'POST /worker/{mission_id}/report' for span in requests)
    for span in requests:
        assert span.parent.is_remote
        outbound = clients[span.parent.span_id]
        assert outbound.parent.span_id == dispatch.context.span_id
        assert outbound.attributes['http.response.status_code'] == span.attributes['http.response.status_code']
        assert span.context.trace_id == dispatch.context.trace_id
    for span in [dispatch, *calls]:
        for secret in [mission['id'], result['dispatch_token'], 'worker-test-token']:
            assert secret not in span.to_json()


def test_transport_exception_is_propagated_but_redacted(exporter):
    def unavailable(*args, **kwargs):
        raise OSError('secret-url')

    with pytest.raises(OSError, match='secret-url'):
        run_once(None, 'worker-test-token', 'worker1', 'ws://fixture', socket_factory=unavailable)
    span, = exporter.get_finished_spans()
    assert span.status.status_code == tracing.trace.StatusCode.ERROR
    assert 'secret-url' not in span.to_json()


def test_failed_claim_marks_the_client_span_without_recording_the_token(client, exporter):
    import httpx

    with pytest.raises(httpx.HTTPStatusError):
        run_once(client, 'bad-secret', 'worker1', 'ws://fixture',
                 socket_factory=lambda *a, **kw: Bridge())
    server, outbound, dispatch = exporter.get_finished_spans()
    assert outbound.name == 'worker.claim'
    assert outbound.attributes['http.response.status_code'] == 401
    assert outbound.status.status_code == tracing.trace.StatusCode.ERROR
    assert outbound.attributes['error.type'] == '401'
    assert 'error.type' not in server.attributes
    for span in (server, outbound, dispatch):
        assert 'bad-secret' not in span.to_json()


@pytest.mark.parametrize('kind', ['ReadTimeout', 'ConnectError'])
def test_transport_failure_has_a_category_but_no_request_details(exporter, kind):
    import httpx

    def fail(request):
        raise getattr(httpx, kind)('private endpoint', request=request)

    with httpx.Client(transport=httpx.MockTransport(fail), base_url='http://private.test') as client:
        with pytest.raises(getattr(httpx, kind)):
            tracing.worker_post(client, 'secret-token', '/worker/claim', {})

    span, = exporter.get_finished_spans()
    assert span.attributes['error.type'] == kind
    assert span.status.status_code == tracing.trace.StatusCode.ERROR
    assert 'http.response.status_code' not in span.attributes
    assert 'private' not in span.to_json()
    assert 'secret-token' not in span.to_json()

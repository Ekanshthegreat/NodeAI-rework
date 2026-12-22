import pytest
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
    *requests, dispatch = exporter.get_finished_spans()
    assert dispatch.name == 'worker.dispatch'
    assert dispatch.attributes['dispatch.outcome'] == 'succeeded'
    assert requests[0].name == 'POST /worker/claim'
    assert any(span.name == 'POST /worker/{mission_id}/report' for span in requests)
    for span in requests:
        assert span.parent.is_remote
        assert span.parent.span_id == dispatch.context.span_id
        assert span.context.trace_id == dispatch.context.trace_id
    for span in [dispatch, *requests]:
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

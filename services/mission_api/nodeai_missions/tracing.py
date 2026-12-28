"""Correlate a dispatch with its API calls without exporting mission contents."""
from contextlib import contextmanager
from functools import wraps
import os
import sys

import httpx
from opentelemetry import trace
from opentelemetry.context import Context
from opentelemetry.trace.propagation.tracecontext import TraceContextTextMapPropagator
from starlette.datastructures import Headers

propagator = TraceContextTextMapPropagator()
tracer = trace.get_tracer('nodeai.missions')


def configure(service):
    if os.getenv('NODEAI_TRACE_CONSOLE') != '1':
        return
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import ConsoleSpanExporter, SimpleSpanProcessor

    provider = TracerProvider(resource=Resource({'service.name': service}))
    provider.add_span_processor(SimpleSpanProcessor(ConsoleSpanExporter(out=sys.stderr)))
    trace.set_tracer_provider(provider)


@contextmanager
def safe_span(name, **kwargs):
    # Default exception events and status descriptions can include credentials.
    with tracer.start_as_current_span(name, record_exception=False,
                                      set_status_on_exception=False, **kwargs) as span:
        try:
            yield span
        except Exception:
            span.set_status(trace.StatusCode.ERROR)
            raise


def worker_post(client, token, path, payload):
    # Inject per call so retries and heartbeats have distinct parent spans.
    operation = path.rsplit('/', 1)[-1]
    with safe_span(f'worker.{operation}', kind=trace.SpanKind.CLIENT) as span:
        headers = {'Authorization': 'Bearer ' + token}
        propagator.inject(headers)
        try:
            response = client.post(path, headers=headers, json=payload)
        except httpx.RequestError as error:
            # Request errors can include a private URL in the message.
            span.set_attribute('error.type', type(error).__name__)
            raise
        span.set_attribute('http.response.status_code', response.status_code)
        if response.status_code >= 400:
            span.set_attribute('error.type', str(response.status_code))
        response.raise_for_status()
        return response


def traced_dispatch(run):
    @wraps(run)
    def wrapped(*args, **kwargs):
        with safe_span('worker.dispatch') as span:
            result = run(*args, **kwargs)
            span.set_attribute('dispatch.outcome', result['state'] if result else 'idle')
            return result
    return wrapped


class TraceWorkerCalls:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http' or not scope['path'].startswith('/worker/'):
            return await self.app(scope, receive, send)
        parent = Headers(scope=scope).get('traceparent')
        if not parent:
            return await self.app(scope, receive, send)
        context = propagator.extract({'traceparent': parent}, context=Context())
        if not trace.get_current_span(context).get_span_context().is_valid:
            return await self.app(scope, receive, send)

        with safe_span('worker.request', context=context, kind=trace.SpanKind.SERVER) as span:
            async def respond(message):
                if message['type'] == 'http.response.start':
                    route = getattr(scope.get('route'), 'path', None)
                    if route:
                        span.update_name(f"{scope['method']} {route}")
                        span.set_attribute('http.route', route)
                    status = message['status']
                    span.set_attribute('http.response.status_code', status)
                    if status >= 500:
                        span.set_attribute('error.type', str(status))
                        span.set_status(trace.StatusCode.ERROR)
                await send(message)

            await self.app(scope, receive, respond)

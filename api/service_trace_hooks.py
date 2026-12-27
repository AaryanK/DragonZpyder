"""Optional instrumentation interface for API modules reused in SDK-only runtimes.

The full API and worker install the OTel SDK. Offline MCP/identity tools do not;
their functional behavior must not depend on an optional telemetry package.
"""
from functools import wraps
from contextlib import nullcontext


def traced_operation(name):
    """Measure an existing async call when the SDK is available."""
    def decorate(fn):
        @wraps(fn)
        async def wrapped(*args, **kwargs):
            try:
                from observability import operation_span
            except ImportError:
                scope = nullcontext()
            else:
                scope = operation_span(name)
            with scope:
                return await fn(*args, **kwargs)
        return wrapped
    return decorate


def outbound_trace_headers():
    """Only propagate when actual trusted trace context exists."""
    try:
        from observability import outbound_trace_headers as inject
    except ImportError:
        return {}
    return inject()

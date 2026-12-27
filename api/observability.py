"""OpenTelemetry spans exported to Langfuse OTLP when configured.

Instrumentation never places prompts, completions, API keys or tool arguments in
span attributes. Full-payload capture is a separately encrypted ledger feature.
"""
from __future__ import annotations

import base64
import os
from threading import Lock
from uuid import uuid4
from contextlib import contextmanager, nullcontext

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider, SpanProcessor
from opentelemetry.sdk.trace.sampling import ALWAYS_ON
from opentelemetry.sdk.trace.export import BatchSpanProcessor, SpanExportResult
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter

_PROVIDER = None
_EXTERNAL_CONFIGURED=False
_EXPORT_LOCK=Lock()
_EXPORT_EPOCH=uuid4().hex
_EXPORT_COUNTS={"sampled_ended":0,"export_attempted":0,"export_accepted":0,"export_failed":0}


class CountingSpanProcessor(SpanProcessor):
    def on_start(self,span,parent_context=None):
        pass

    def on_end(self,span):
        if span.context and span.context.trace_flags.sampled:
            with _EXPORT_LOCK:
                _EXPORT_COUNTS["sampled_ended"]+=1

    def shutdown(self):
        pass

    def force_flush(self,timeout_millis=30000):
        return True


class ServiceJournalProcessor(SpanProcessor):
    """Reuse real OTel span identities; only reviewed scalar attributes persist."""
    def __init__(self,service):
        self.service=service
    def _record(self,span,stage):
        try:
            from service_telemetry import event,enqueue,OPERATIONS
            if span.name not in OPERATIONS:return
            ctx=span.context;parent=span.parent
            if not ctx or not ctx.is_valid:return
            attrs=span.attributes or {}
            duration=None if stage=="started" else max(0,(span.end_time-span.start_time)/1e6)
            outcome=stage
            if stage=="finished" and span.status.status_code==trace.StatusCode.ERROR:outcome="failed"
            links=span.links or []
            enqueue(event(self.service,f"{ctx.trace_id:032x}",f"{ctx.span_id:016x}",
                f"{parent.span_id:016x}" if parent and parent.is_valid else None,span.name,outcome,
                duration_ms=duration,status=attrs.get("http.response.status_code"),
                origin_request_id=attrs.get("dragonzpyder.origin_request_id") if span.name=="personal.request.execute" else None,
                goal_id=attrs.get("dragonzpyder.goal_id"),
                attempt_ref=attrs.get("dragonzpyder.workflow.attempt_ref") if span.name=="api.workflow.dag.node" else None,
                phase_sequence=attrs.get("dragonzpyder.workflow.phase_sequence") if span.name=="api.workflow.dag.node" else None,
                linked_trace_id=f"{links[0].context.trace_id:032x}" if links and links[0].context.is_valid else None))
        except Exception:pass
    def on_start(self,span,parent_context=None):self._record(span,"started")
    def on_end(self,span):self._record(span,"finished")
    def shutdown(self):pass
    def force_flush(self,timeout_millis=30000):return True


class CountingExporter(OTLPSpanExporter):
    def export(self,spans):
        n=len(spans)
        with _EXPORT_LOCK:
            _EXPORT_COUNTS["export_attempted"]+=n
        result=SpanExportResult.FAILURE
        try:
            result=super().export(spans)
            return result
        finally:
            with _EXPORT_LOCK:
                key="export_accepted" if result==SpanExportResult.SUCCESS else "export_failed"
                _EXPORT_COUNTS[key]+=n


def export_health():
    # Per-process counters; another replica, a hard crash or a restart may
    # hide losses. Ended minus attempted includes queued and dropped spans.
    with _EXPORT_LOCK:
        counters=dict(_EXPORT_COUNTS)
    return {"configured":_EXTERNAL_CONFIGURED,"process_epoch":_EXPORT_EPOCH,
            **counters,"ended_not_yet_attempted":max(0,counters["sampled_ended"]-counters["export_attempted"])}


def setup_telemetry(service_name="dragonzpyder-inference"):
    global _PROVIDER,_EXTERNAL_CONFIGURED
    from service_telemetry import enabled as journal_enabled
    host = os.getenv("DRAGONZPYDER_LANGFUSE_HOST", "").rstrip("/")
    public = os.getenv("DRAGONZPYDER_LANGFUSE_PUBLIC_KEY", "")
    secret = os.getenv("DRAGONZPYDER_LANGFUSE_SECRET_KEY", "")
    external=bool(host and public and secret)
    if not external and not journal_enabled():
        return False
    # Fail early instead of sending secret-bearing Basic Auth to plain HTTP.
    if external and not host.startswith("https://"):
        raise ValueError("Langfuse telemetry endpoint must use HTTPS")
    if _PROVIDER is not None:
        return True
    credentials = base64.b64encode(f"{public}:{secret}".encode()).decode()
    provider = TracerProvider(sampler=ALWAYS_ON if journal_enabled() else None,resource=Resource.create({
        "service.name": service_name,
        "deployment.environment.name": os.getenv("RAILWAY_ENVIRONMENT_NAME", "production"),
    }))
    if journal_enabled():
        provider.add_span_processor(ServiceJournalProcessor("worker" if service_name=="dragonzpyder-worker" else "api"))
    if external:
        provider.add_span_processor(CountingSpanProcessor())
        provider.add_span_processor(BatchSpanProcessor(
        CountingExporter(
            endpoint=host + "/api/public/otel/v1/traces",
            headers={"Authorization": "Basic " + credentials,
                     "x-langfuse-ingestion-version": "4"},
            timeout=8,
        ),
        max_queue_size=2048,
        max_export_batch_size=256,
    ))
    trace.set_tracer_provider(provider)
    _PROVIDER = provider
    _EXTERNAL_CONFIGURED=external
    return True


def shutdown_telemetry():
    global _PROVIDER,_EXTERNAL_CONFIGURED
    _EXTERNAL_CONFIGURED=False
    if _PROVIDER is not None:
        _PROVIDER.shutdown()
        _PROVIDER = None


@contextmanager
def inference_span(request, app_id: str, model: str, request_id: str):
    tracer = trace.get_tracer("dragonzpyder.inference", "1.0.0")
    with tracer.start_as_current_span("model.chat.completion",record_exception=False,set_status_on_exception=False) as span:
        span.set_attribute("gen_ai.system", "openrouter")
        span.set_attribute("gen_ai.request.model", model)
        span.set_attribute("dragonzpyder.app_id", app_id)
        span.set_attribute("dragonzpyder.request_id", request_id)
        try:
            yield span
        except BaseException:
            span.set_status(trace.Status(trace.StatusCode.ERROR))
            raise


def span_trace_id(span) -> str:
    context = span.get_span_context()
    if context and context.is_valid:
        return f"{context.trace_id:032x}"
    return ""


@contextmanager
def operation_span(name, *, parent_headers=None, linked_traceparent=None):
    """Fixed internal operation names only. Never attach exception content."""
    from opentelemetry.trace.propagation.tracecontext import TraceContextTextMapPropagator
    parent=None if parent_headers is None else TraceContextTextMapPropagator().extract(
        {"traceparent":parent_headers.get("traceparent","")})
    links=[]
    if linked_traceparent:
        linked=TraceContextTextMapPropagator().extract({"traceparent":linked_traceparent})
        linked_context=trace.get_current_span(linked).get_span_context()
        if linked_context.is_valid:
            links.append(trace.Link(linked_context,attributes={"dragonzpyder.link.kind":"workflow_scheduled_from"}))
    tracer=trace.get_tracer("dragonzpyder.operations","1.0")
    with tracer.start_as_current_span(name,context=parent,links=links,record_exception=False,
                                     set_status_on_exception=False) as span:
        try:
            yield span
        except BaseException:
            span.set_status(trace.Status(trace.StatusCode.ERROR))
            raise


def outbound_trace_headers():
    from opentelemetry.trace.propagation.tracecontext import TraceContextTextMapPropagator
    carrier={}
    TraceContextTextMapPropagator().inject(carrier)
    return {"traceparent":carrier["traceparent"]} if "traceparent" in carrier else {}



def traced_operation(name):
    """Instrument an existing async boundary, without retry or argument capture."""
    from functools import wraps
    def decorate(fn):
        @wraps(fn)
        async def wrapped(*args,**kwargs):
            with operation_span(name):
                return await fn(*args,**kwargs)
        return wrapped
    return decorate


def active_operation(name):
    """Avoid collecting idle maintenance or the telemetry writer as its own trace."""
    return operation_span(name) if trace.get_current_span().get_span_context().is_valid else nullcontext()

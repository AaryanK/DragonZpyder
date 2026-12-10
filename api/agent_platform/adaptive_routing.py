"""Operator-reviewed adaptive model selection within the existing agent gateway.

This policy does not make a separate paid classification call, grant tools,
retry an invocation, or widen the gateway model/price allowlist. Model
selection is a recommendation derived from observed task requirements.
"""
from __future__ import annotations

import os
import re
import json
import math
from dataclasses import dataclass

from .execution_contract import explicit_artifact_requirements

_COMPLEX = re.compile(r"\b(?:implement|debug|investigate|analy[sz]e|compare|research|verify|design|prove|derive|refactor|simulate|optimi[sz]e|benchmark|workflow|multiple|complex|report)\b",re.I)
_SIMPLE = re.compile(r"^(?:hi|hello|hey|thanks|thank you|good (?:morning|evening)|what is your name)[.!? ]*$",re.I)


@dataclass(frozen=True)
class Route:
    tier: str
    model: str
    reason: str


def choose_route(*, objective: str, default_model: str, cheap_model: str | None,
                 reasoning_model: str | None, approved_models: frozenset[str],
                 has_tools: bool = False, has_attachments: bool = False,
                 durable: bool = False, tool_failures: int = 0,
                 builder_model: str | None = None) -> Route:
    if default_model not in approved_models:
        raise ValueError("Default model is not approved")
    # Prefer a reviewed authoring candidate for explicit artifact objectives.
    # Attachment-sensitive and persistent work still follows conservative policy.
    if not has_attachments and not durable and tool_failures < 2 and explicit_artifact_requirements(objective) and builder_model in approved_models:
        return Route("authoring",builder_model,"explicit_artifact_requirements")
    # Never route multimodal inputs directly to a text-only cheap model.
    # Specialist media tools separately enforce reviewed modality declarations.
    if has_attachments or durable or tool_failures >= 2 or len(objective)>1600 or _COMPLEX.search(objective):
        if reasoning_model in approved_models:
            return Route("reasoning",reasoning_model,"complex_or_recovery")
        return Route("default",default_model,"reasoning_unavailable")
    if not has_tools and not has_attachments and not durable and _SIMPLE.fullmatch(objective.strip()):
        if cheap_model in approved_models:
            return Route("fast",cheap_model,"simple_conversation")
    return Route("default",default_model,"conservative_default")


def reviewed_profiles():
    """Load operator-reviewed aggregates, never model-generated routing flags."""
    raw=os.getenv("DRAGONZPYDER_REVIEWED_MODEL_PROFILES","")
    if not raw or len(raw)>32000:
        return []
    try:
        profiles=json.loads(raw)
        if not isinstance(profiles,list) or len(profiles)>80:
            return []
        valid=[]
        for p in profiles:
            if not isinstance(p,dict) or set(p)!={"tier","model","samples","successes","quality_lower_bound","cost_per_success","p95_latency_ms"}:
                return []
            if p["tier"] not in {"fast","default","reasoning","authoring"} or not isinstance(p["model"],str):
                return []
            if type(p["samples"]) is not int or type(p["successes"]) is not int or not 0<=p["successes"]<=p["samples"]:
                return []
            if any(type(p[k]) not in (int,float) or not math.isfinite(p[k]) or p[k]<0 for k in ("quality_lower_bound","cost_per_success","p95_latency_ms")):
                return []
            if p["quality_lower_bound"]>1 or p["quality_lower_bound"]>p["successes"]/max(1,p["samples"]):
                return []
            valid.append(p)
        return valid
    except (ValueError,TypeError,OverflowError):
        return []


def measured_route(route, *, profiles, approved_models, quality_floor=.80):
    """Select only adequately evaluated, approved candidates for this tier."""
    candidates=[p for p in profiles if p["tier"]==route.tier and p["model"] in approved_models
                and p["samples"]>=30 and p["quality_lower_bound"]>=quality_floor]
    if not candidates:
        return route
    # Cost per independently successful task, not price per token.
    # For a fast reply, latency is prioritized after the quality floor.
    key=(lambda p:(p["p95_latency_ms"],p["cost_per_success"],p["model"])) if route.tier=="fast" else (
        lambda p:(p["cost_per_success"],p["p95_latency_ms"],p["model"]))
    winner=min(candidates,key=key)
    return Route(route.tier,winner["model"],"reviewed_benchmark_profile")


def select_model(objective: str, *, has_tools=False, has_attachments=False,
                 durable=False, tool_failures=0):
    from .runtime import configured_model
    default=configured_model()
    if (os.getenv("DRAGONZPYDER_ADAPTIVE_ROUTING_ENABLED")!="1"
            or os.getenv("DRAGONZPYDER_AGENT_USE_GATEWAY")!="1"):
        return Route("default",default,"routing_disabled")
    approved=frozenset(x.strip() for x in os.getenv(
        "DRAGONZPYDER_RUNTIME_ALLOWED_MODELS","openai/gpt-oss-120b").split(",") if x.strip())
    route=choose_route(objective=objective,default_model=default,
        cheap_model=os.getenv("DRAGONZPYDER_AGENT_FAST_MODEL_ID"),
        reasoning_model=os.getenv("DRAGONZPYDER_AGENT_REASONING_MODEL_ID"),
        builder_model=os.getenv("DRAGONZPYDER_AGENT_BUILDER_MODEL_ID"),
        approved_models=approved,has_tools=has_tools,has_attachments=has_attachments,
        durable=durable,tool_failures=tool_failures)
    if has_tools or has_attachments or durable or tool_failures>=2:
        return route
    return measured_route(route,profiles=reviewed_profiles(),approved_models=approved)


def recovery_middleware(*, initial_model, reasoning_model, max_escalations=1, telemetry=None):
    """Switch the next model call on observed repeated failure, never replay a tool.

    This is optional per-graph middleware. It uses the same model client,
    checkpoint, middleware limits and gateway identity as the base harness.
    No model-provided flags or content can authorize an escalation.
    """
    from langchain.agents.middleware import wrap_model_call
    from .progress_guard import current_turn_messages
    from .tool_outcomes import tool_outcome

    escalated=False
    retried=False
    @wrap_model_call
    async def adaptive_recovery(request, handler):
        nonlocal escalated, retried
        messages=current_turn_messages(request.state.get("messages",[]))
        def recoverable_failure(message):
            if tool_outcome(message)!="failed":
                return False
            text=getattr(message,"content",None)
            name=getattr(message,"name","")
            # Stronger inference cannot repair an authoritative admission denial.
            if isinstance(text,str) and (name.startswith("computer_") or name in {
                "generate_image","generate_speech","schedule_workflow","inspect_image","transcribe_audio"}):
                if text.startswith(("Sandbox blocked:", "Computer run blocked:", "Sandbox bootstrap failed;",
                                    "Image admission denied;", "Speech admission denied;",
                                    "Workflow dispatch closed", "Workflow unavailable at ", "Media admission denied before generation:", "Artifact storage quota reached")):
                    return False
            return True
        failures=sum(recoverable_failure(m) for m in messages if getattr(m,"type",None)=="tool")
        # Middleware is created once per graph/request, never shared across
        # users. The escalation is sticky even if upstream compacts messages.
        if failures>=2 and not retried and max_escalations==1 and reasoning_model is not initial_model:
            if not escalated and telemetry is not None:
                telemetry.record_boundary("model_escalation","attempted",result_count=failures)
            escalated=True
        selected = request.override(model=reasoning_model) if escalated else request
        try:
            return await handler(selected)
        except Exception as error:
            from .personal_bridge import inference_failure_code
            if retried or inference_failure_code(error) != "INFERENCE_PROVIDER_UNAVAILABLE":
                raise
            retried = True
            # Only use the already authorized model clients. A provider failure
            # does not authorize new tools, another graph or another tool action.
            alternate = initial_model if escalated else reasoning_model
            escalated = not escalated
            if telemetry is not None:
                telemetry.record_boundary("model_provider_fallback","attempted")
            try:
                result=await handler(request.override(model=alternate))
            except BaseException:
                if telemetry is not None:
                    telemetry.record_boundary("model_provider_fallback","unconfirmed")
                raise
            if telemetry is not None:
                telemetry.record_boundary("model_provider_fallback","returned")
            return result
    return adaptive_recovery


def routed_model(objective,*,model_factory,has_tools=False,has_attachments=False,
                 durable=False,parent_job_id=None,telemetry=None):
    """Use identical selection and fallback policy across every core entrypoint."""
    kwargs={"parent_job_id":parent_job_id} if parent_job_id is not None else {}
    if os.getenv("DRAGONZPYDER_ADAPTIVE_ROUTING_ENABLED")!="1":
        return model_factory(**kwargs),None,None
    route=select_model(objective,has_tools=has_tools,has_attachments=has_attachments,durable=durable)
    model=model_factory(model_override=route.model,**kwargs)
    middleware=None
    reasoning=os.getenv("DRAGONZPYDER_AGENT_REASONING_MODEL_ID","").strip()
    if reasoning == route.model:
        from .runtime import configured_model
        reasoning = configured_model()
    if reasoning and reasoning!=route.model and os.getenv("DRAGONZPYDER_AGENT_USE_GATEWAY")=="1":
        from .runtime import configured_model
        try:configured_model(reasoning)
        except RuntimeError:pass
        else:middleware=recovery_middleware(initial_model=model,
            reasoning_model=model_factory(model_override=reasoning,**kwargs),telemetry=telemetry)
    return model,route,middleware

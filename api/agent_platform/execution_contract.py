"""Shared bounded execution semantics for all DragonZpyder agent surfaces.

The graph limit covers middleware supersteps, not inference spending. Model
and tool middleware and the inference gateway retain their independent caps.
Never replay uncertain actions or infer objective success from a checkpoint.
"""
from __future__ import annotations

from dataclasses import dataclass
import os
import re
from typing import Any

GRAPH_SUPERSTEPS = 128
STRESS_GRAPH_SUPERSTEPS = 384
# Production has up to 48 metered model calls; a call and its middleware
# transitions can consume roughly ten graph supersteps. This is an overhead
# budget, not a model-call, provider-spend, tool or wall-clock allowance.
PRODUCTION_GRAPH_SUPERSTEPS = 768
PRODUCTION_MODEL_TURNS = 48
RECOVERY_TIMEOUT_SECONDS = 10
_STRESS_FLAGS = (
    "DRAGONZPYDER_AGENT_HARNESS_V2",
    "DRAGONZPYDER_AGENT_STRESS_EVAL_ENABLED",
    "DRAGONZPYDER_AGENT_EVAL_ALLOW_PAID",
    "DRAGONZPYDER_AGENT_USE_GATEWAY",
    "DRAGONZPYDER_AGENT_PRODUCTION_MODE",
)


@dataclass(frozen=True)
class ExecutionLimits:
    graph_supersteps: int
    deadline_seconds: int


def graph_superstep_limit(*, default=GRAPH_SUPERSTEPS) -> int:
    return PRODUCTION_GRAPH_SUPERSTEPS if os.getenv("RAILWAY_ENVIRONMENT_NAME")=="production" else default


def execution_limits(*, parent_job: bool = False) -> ExecutionLimits:
    stress = all(os.getenv(flag) == "1" for flag in _STRESS_FLAGS)
    if stress:
        return ExecutionLimits(STRESS_GRAPH_SUPERSTEPS, 110 if parent_job else 220)
    return ExecutionLimits(graph_superstep_limit(), 90)


def exact_turn_state(values: Any, *, turn_id: str, prompt: str,
                     require_answer: bool) -> dict:
    """Scope evidence to the uniquely identified latest persisted human turn.

    Fail closed if compaction removed the exact turn or a concurrent writer
    advanced the thread. The caller generates the ID; model data never grants
    access. Files remain context, not proof of writes during this turn.
    """
    messages = values.get("messages") if isinstance(values, dict) else None
    if not isinstance(messages, list):
        raise ValueError("Current turn missing")
    positions = [i for i, m in enumerate(messages)
                 if getattr(m, "type", None) == "human"
                 and getattr(m, "id", None) == turn_id
                 and getattr(m, "content", None) == prompt]
    if len(positions) != 1:
        raise ValueError("Current turn not uniquely persisted")
    tail = messages[positions[0]:]
    if any(getattr(m, "type", None) == "human" for m in tail[1:]):
        raise ValueError("Current turn superseded")
    if require_answer:
        last = tail[-1]
        if (getattr(last, "type", None) != "ai"
                or getattr(last, "tool_calls", None)
                or getattr(last, "invalid_tool_calls", None)
                or not getattr(last, "content", None)):
            raise ValueError("No final assistant answer")
    return {**values, "messages": tail}


def artifact_matches(requirement: dict[str, str], file: dict) -> bool:
    name = file.get("filename")
    if not isinstance(name, str):
        return False
    if "filename" in requirement:
        return name == requirement["filename"]
    return "." in name and name.rsplit(".", 1)[-1].lower() == requirement.get("format")


def artifact_delivery_evidence(requirements: list[dict], verified_files: list[dict]) -> dict:
    """Compare explicit obligations with independently verified current-run files."""
    verified = [req for req in requirements if any(artifact_matches(req, file) for file in verified_files)]
    return {"expected": requirements, "verified": verified,
            "missing": [req for req in requirements if req not in verified]}


def native_structure_evidence(requirements, verified_files, quality_receipts, *, expected):
    """Verify typed structural obligations against independent readback."""
    expected=expected or {}
    missing=[]
    for req in requirements:
        kind=req.get("format") or req.get("filename","").rsplit(".",1)[-1].lower()
        metrics=expected.get(kind,{})
        if not metrics: continue
        matches=[f for f in verified_files if artifact_matches(req,f)]
        for metric,target in metrics.items():
            def meets(f):
                q=quality_receipts.get(f.get("id"),{})
                observed=q.get(metric)
                return q.get("structural_readback") is True and (observed is True if target is True else type(observed) is int and observed>=target)
            if not any(meets(f) for f in matches):
                missing.append({"output":req.get("filename",kind),"metric":metric,"minimum":target})
    return {"expected":expected,"missing":missing}


def execution_method_evidence(expected_methods, successful_tools: list[str]) -> dict:
    """Compare model-declared execution obligations with actual tool receipts.

    Unknown intent is not the same as a verified empty set of obligations.
    """
    from .adaptive_routing import _METHOD_TOOLS
    expected = [name for name in (expected_methods or []) if name in _METHOD_TOOLS]
    observed = [name for name in expected if _METHOD_TOOLS[name] in successful_tools]
    return {"expected":expected, "observed":observed,
            "missing":[name for name in expected if name not in observed],
            "requirements_known":expected_methods is not None,
            "semantic_objective_verified":False}


def research_receipt(message) -> tuple[set[str], set[str]]:
    """Extract source identifiers from actual web tool envelopes only."""
    import json
    from .tool_outcomes import tool_outcome
    from .web_research import safe_source_url
    name = getattr(message,"name",None)
    if name not in {"web_search","web_fetch"} or tool_outcome(message)!="returned":
        return set(),set()
    raw = getattr(message,"content",None)
    if not isinstance(raw,str) or len(raw)>100_000:
        return set(),set()
    try:
        payload=json.loads(raw)
    except (ValueError,RecursionError):
        return set(),set()
    if not isinstance(payload,dict):
        return set(),set()
    snippets, reads = set(),set()
    for item in payload.get("results",[]) if isinstance(payload.get("results"),list) else []:
        if isinstance(item,dict) and safe_source_url(item.get("url")) and isinstance(item.get("snippet"),str) and item["snippet"].strip():
            snippets.add(item["url"])
    source_reads = [payload] if name=="web_fetch" else payload.get("source_reads",[])
    for item in source_reads if isinstance(source_reads,list) else []:
        if (isinstance(item,dict) and item.get("ok") is True and safe_source_url(item.get("url"))
                and isinstance(item.get("text"),str) and item["text"].strip()
                and isinstance(item.get("source_sha256"),str)
                and re.fullmatch(r"[0-9a-f]{64}",item["source_sha256"])):
            reads.add(item["url"])
    return snippets,reads

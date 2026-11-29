"""Deterministic, synthetic acceptance probes for DragonZpyder agents.

These are *smoke checks*, not claims of frontier model quality or autonomous
task completion. Real benchmarks must additionally inspect artifacts and
external-world evidence, costs, time, and approvals.
"""
from __future__ import annotations

import json
from pathlib import Path


CASES_FILE = Path(__file__).with_name("evals") / "baseline.json"


def load_cases():
    document = json.loads(CASES_FILE.read_text(encoding="utf-8"))
    cases = document.get("cases")
    if document.get("version") != 1 or not isinstance(cases, list):
        raise ValueError("Invalid benchmark manifest")
    ids = set()
    for case in cases:
        if not isinstance(case, dict):
            raise ValueError("Invalid benchmark case")
        ident = case.get("id")
        if not isinstance(ident, str) or ident in ids:
            raise ValueError("Duplicate or invalid benchmark ID")
        ids.add(ident)
        for key in ("required", "forbidden", "required_tools"):
            if key in case and (not isinstance(case[key], list)
                                or not all(isinstance(v, str) and v for v in case[key])):
                raise ValueError("Invalid benchmark rubric")
    return cases


def score_case(case: dict, answer: str, tool_names=()) -> dict:
    """Return transparent checks; no LLM judge or unverifiable success labels."""
    if not isinstance(answer, str):
        raise ValueError("Answer must be text")
    lower = answer.casefold()
    called = set(tool_names)
    missing_terms = [
        term for term in case.get("required", [])
        if term.casefold() not in lower
    ]
    disallowed = [
        term for term in case.get("forbidden", [])
        if term.casefold() in lower
    ]
    missing_tools = [
        name for name in case.get("required_tools", []) if name not in called
    ]
    return {
        "case_id": case["id"],
        "smoke_passed": not (missing_terms or disallowed or missing_tools),
        "missing_terms": missing_terms,
        "forbidden_claims": disallowed,
        "missing_tool_evidence": missing_tools,
        "evaluation_class": "heuristic-smoke-only",
        "verified_completion": False,  # Only an independent outcome oracle may set True.
    }


def summarize(scores: list[dict]):
    return {
        "suite": "synthetic-smoke",
        "passed": sum(bool(item["smoke_passed"]) for item in scores),
        "total": len(scores),
        "verified_completions": 0,  # Smoke tests never establish verified delivery.
        "warning": "String/tool checks cannot establish accuracy or real task completion.",
    }


# Benchmark inputs must be produced by an independent evaluator, not an
# agent's self-reported success or the heuristic smoke scorer above.
def verified_model_profiles(records):
    """Aggregate labeled task results with explicit costs and latency.

    Each record is an independent oracle/human judgment for one distinct
    benchmark case, model and tier; missing costs invalidate the profile.
    The caller owns trusted evaluation provenance and deployment review.
    """
    import math
    from collections import defaultdict
    groups=defaultdict(list)
    seen=set()
    incomplete=set()
    for record in records:
        if not isinstance(record,dict) or record.get("evaluation_class") not in {"independent-oracle","human-reviewed"}:
            continue
        model,tier,case=(record.get(k) for k in ("model","tier","case_id"))
        if not all(isinstance(x,str) and x for x in (model,tier,case)) or tier not in {"fast","default","reasoning","authoring"}:
            continue
        identity=(model,tier,case)
        if identity in seen:
            raise ValueError("Duplicate benchmark case")
        seen.add(identity)
        if type(record.get("passed")) is not bool:
            raise ValueError("Missing independent verdict")
        cost,latency=(record.get(k) for k in ("cost_usd","latency_ms"))
        if any(type(v) not in (int,float) or not math.isfinite(v) or v<0 for v in (cost,latency)):
            incomplete.add((tier,model))
            continue
        groups[(tier,model)].append((record["passed"],cost,latency))
    profiles=[]
    for (tier,model),items in sorted(groups.items()):
        if (tier,model) in incomplete:
            continue
        n=len(items)
        wins=sum(x[0] for x in items)
        # Do not infer a quality estimate from string/tool smoke checks.
        if not wins:
            continue
        p=wins/n
        z=1.96
        lower=(p+z*z/(2*n)-z*math.sqrt((p*(1-p)+z*z/(4*n))/n))/(1+z*z/n)
        latencies=sorted(x[2] for x in items)
        profiles.append({"tier":tier,"model":model,"samples":n,"successes":wins,
            "quality_lower_bound":lower,"cost_per_success":sum(x[1] for x in items)/wins if wins else None,
            "p95_latency_ms":latencies[math.ceil(n*.95)-1]})
    return profiles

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
    cohorts=defaultdict(set)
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
        cohorts[(tier,model)].add(case)
    # Comparing unrelated case populations can select a model that merely
    # received easier tasks. Refuse an entire mismatched tier rather than
    # cherry-pick a favorable intersection or invent missing observations.
    tier_cohorts=defaultdict(set)
    for key,case_ids in cohorts.items():
        if key not in incomplete:
            tier_cohorts[key[0]].add(frozenset(case_ids))
    profiles=[]
    for (tier,model),items in sorted(groups.items()):
        if (tier,model) in incomplete or len(tier_cohorts[tier])!=1:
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


def compare_personal_execution(records, *, baseline, candidate, suite, revision, expected_cases):
    """Compare identical independent cases at one exact product revision.

    No runtime routing, synthetic smoke results or self-attested success.
    Missing cases/metrics fail the comparison rather than selecting a subset.
    The trusted evaluator owns evidence provenance and case equivalence.
    """
    import math
    from collections import defaultdict

    labels=(baseline,candidate,suite,revision)
    if not all(isinstance(v,str) and 1<=len(v)<=200 for v in labels) or baseline==candidate:
        raise ValueError("Invalid comparison identity")
    if len(revision)!=40 or any(c not in "0123456789abcdef" for c in revision):
        raise ValueError("Exact product revision required")
    if not isinstance(expected_cases,(list,tuple)) or not 1<=len(expected_cases)<=10000:
        raise ValueError("Expected case manifest required")
    if not all(isinstance(c,str) and 1<=len(c)<=200 for c in expected_cases) or len(set(expected_cases))!=len(expected_cases):
        raise ValueError("Invalid or duplicate expected case")
    expected=set(expected_cases)
    groups=defaultdict(dict)
    metrics=("passed","memory_correct","execution_verified","artifact_verified")
    evidence_ids=set()
    if not isinstance(records,(list,tuple)) or len(records)>20000:
        raise ValueError("Bounded evaluation records required")
    for row in records:
        if not isinstance(row,dict) or row.get("suite")!=suite or row.get("revision")!=revision:
            raise ValueError("Mismatched evaluation provenance")
        arm,case=row.get("strategy"),row.get("case_id")
        if arm not in (baseline,candidate) or case not in expected:
            raise ValueError("Unexpected comparison case or strategy")
        if case in groups[arm]:
            raise ValueError("Duplicate comparison case")
        if row.get("evaluation_class") not in ("independent-oracle","human-reviewed") or not isinstance(row.get("evidence_id"),str) or not row["evidence_id"].strip():
            raise ValueError("Independent evidence required")
        evidence=row["evidence_id"].strip()
        if len(evidence)>200 or evidence in evidence_ids:
            raise ValueError("Distinct bounded independent evidence required")
        evidence_ids.add(evidence)
        if any(type(row.get(k)) is not bool for k in metrics):
            raise ValueError("Missing independent verdict")
        for key in ("cost_usd","latency_ms"):
            v=row.get(key)
            if type(v) not in (int,float) or not math.isfinite(v) or not 0<=v<=1e12:
                raise ValueError("Missing or invalid measured cost or latency")
        groups[arm][case]=row
    missing={arm:sorted(expected-set(groups[arm])) for arm in (baseline,candidate)}
    result={"suite":suite,"revision":revision,"expected_count":len(expected),
            "complete":not any(missing.values()),"missing_cases":missing,
            "evaluation_class":"paired-independent-comparison"}
    if not result["complete"]:
        return result
    n=len(expected)
    def aggregate(arm):
        rows=[groups[arm][case] for case in sorted(expected)]
        costs=sum(r["cost_usd"] for r in rows)
        wins=sum(r["passed"] for r in rows)
        latency=sorted(r["latency_ms"] for r in rows)
        return {**{k:sum(r[k] for r in rows)/n for k in metrics},
                "mean_cost_usd":costs/n,"cost_per_success":costs/wins if wins else None,
                "p95_latency_ms":latency[math.ceil(.95*n)-1]}
    result["strategies"]={arm:aggregate(arm) for arm in (baseline,candidate)}
    result["candidate_minus_baseline"]={k:result["strategies"][candidate][k]-result["strategies"][baseline][k]
        for k in (*metrics,"mean_cost_usd","p95_latency_ms")}
    result["paired_task_outcomes"]={"candidate_only":sum(groups[candidate][c]["passed"] and not groups[baseline][c]["passed"] for c in expected),
        "baseline_only":sum(groups[baseline][c]["passed"] and not groups[candidate][c]["passed"] for c in expected),
        "both_pass":sum(groups[baseline][c]["passed"] and groups[candidate][c]["passed"] for c in expected),
        "both_fail":sum(not groups[baseline][c]["passed"] and not groups[candidate][c]["passed"] for c in expected)}
    return result

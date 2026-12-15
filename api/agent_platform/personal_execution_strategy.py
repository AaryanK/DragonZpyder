"""Explicit Personal request-level selection over existing reviewed models.

Does not select capabilities, change gateway policy, alter inference middleware,
or permit retry/failover. The default remains unchanged unless the user and
operator have opted in and independent comparison data is sufficient.
"""
from __future__ import annotations

import os
import math
import re

STRATEGIES=("default","economy","speed","quality","personalized","adaptive")
TIERS=("default","fast","reasoning","authoring")


def task_tier(message):
    """Conservative text-only advisory classification; never authorizes tools.

    Ambiguous or mixed objectives stay on the configured default. Match the
    independent benchmark tier only; do not estimate cost or quality from text.
    """
    if not isinstance(message,str) or not 1<=len(message.strip())<=12000:
        return "default"
    # The user may quote arbitrary instructions: do not treat quoted text,
    # code blocks, links, or multipart objectives as an explicit tier signal.
    if re.search(r"[\n\r`\"<>]|https?://",message) or re.search(r"\b(?:then|also|instead|except|without|do not|don.t)\b",message,re.I):
        return "default"
    text=message.strip().lower()
    if re.match(r"^(?:please )?(?:create|draft|write|produce|build)\b",text) and re.search(r"\b(?:document|report|spreadsheet|presentation|slide deck|memo)\b",text):
        return "authoring"
    if re.match(r"^(?:please )?(?:prove|derive|debug|solve|verify|analyze)\b",text):
        return "reasoning"
    if len(text)<=160 and re.match(r"^(?:please )?(?:define|translate|convert|spell)\b",text):
        return "fast"
    if task_scope(message) in ("research","analysis","engineering","learning"):
        return "reasoning"
    return "default"



def enabled():
    return (os.getenv("DRAGONZPYDER_PERSONAL_ADAPTIVE_MODEL_SELECTION_ENABLED")=="1"
        and os.getenv("DRAGONZPYDER_AGENT_USE_GATEWAY")=="1"
        and os.getenv("DRAGONZPYDER_FIRST_PARTY_REQUEST_LEDGER_ENABLED")=="1")


def choose(default,requested,profiles,allowed,*,preference=None,eligible=True,tier="default"):
    if requested not in STRATEGIES or tier not in TIERS:
        raise ValueError("Unknown execution strategy")
    def decision(model,applied,reason):
        return {"requested":requested,"applied":applied,"model":model,"reason":reason,"tier":tier}
    if requested=="default":
        return decision(default,"default","default")
    if not eligible:
        return decision(default,"default","selection_unavailable_for_request")
    selected=requested
    if requested in ("adaptive","personalized") and isinstance(preference,dict) and preference.get("status")=="conflict":
        return decision(default,"default","confirmed_preference_conflict")
    if requested=="adaptive":
        selected={"fast":"speed","reasoning":"quality","authoring":"quality"}.get(tier)
        if selected is None:
            return decision(default,"default","task_tier_ambiguous")
        value=preference.get("value") if isinstance(preference,dict) and preference.get("status")=="explicit" else None
        if value in ("economy","speed","quality"):
            selected=value
    if requested=="personalized":
        value=preference.get("value") if isinstance(preference,dict) and preference.get("status")=="explicit" else None
        if value not in ("economy","speed","quality"):
            return decision(default,"default","confirmed_preference_unavailable")
        selected=value
    reviewed={}
    for row in profiles:
        if not isinstance(row,dict) or row.get("tier")!=tier or row.get("model") not in allowed:
            continue
        model=row["model"]
        if model in reviewed:
            return decision(default,"default","ambiguous_reviewed_evidence")
        n,wins=row.get("samples"),row.get("successes")
        if type(n) is not int or type(wins) is not int or not 30<=n or not 0<=wins<=n:
            continue
        values=[row.get(k) for k in ("quality_lower_bound","cost_per_success","p95_latency_ms")]
        if any(type(v) not in (int,float) or not math.isfinite(v) or v<0 for v in values):
            continue
        if not .80<=values[0]<=wins/n:
            continue
        reviewed[model]=row
    if default not in reviewed or len(reviewed)<2:
        return decision(default,"default","comparable_reviewed_evidence_unavailable")
    baseline=reviewed[default]
    # Compare identical benchmark tier and never choose a model with a weaker
    # independently reviewed lower quality bound than the configured default.
    options=[p for p in reviewed.values() if p["quality_lower_bound"]>=baseline["quality_lower_bound"]]
    key={
        "economy":lambda p:(p["cost_per_success"],-p["quality_lower_bound"],p["p95_latency_ms"]),
        "speed":lambda p:(p["p95_latency_ms"],-p["quality_lower_bound"],p["cost_per_success"]),
        "quality":lambda p:(-p["quality_lower_bound"],p["cost_per_success"],p["p95_latency_ms"]),
    }[selected]
    best=min(options,key=lambda p:(key(p),p["model"]!=default,p["model"]))
    return decision(best["model"],selected,"reviewed_comparison" if best["model"]!=default else "default_best_reviewed")


def decide(default,requested,*,preference=None,eligible=True,tier="default"):
    from .model_capabilities import reviewed_profiles
    allowed={m.strip() for m in os.getenv("DRAGONZPYDER_RUNTIME_ALLOWED_MODELS","openai/gpt-oss-120b").split(",") if m.strip()}
    return choose(default,requested,reviewed_profiles(),allowed,preference=preference,eligible=eligible and enabled(),tier=tier)

def task_scope(message):
    """Conservative, advisory request domain; mixed or quoted requests abstain."""
    if not isinstance(message,str) or not 1<=len(message.strip())<=12000:
        return None
    if re.search(r"[\n\r`\"<>]|https?://",message) or re.search(r"\b(?:then|also|instead|except|without|do not|don.t)\b",message,re.I):
        return None
    text=message.strip().lower()
    rules={
        "research":r"^(?:please )?(?:research|review|find|summarize|compare)\b.*\b(?:papers?|literature|studies|scholarly|research|sources)\b",
        "authoring":r"^(?:please )?(?:create|draft|write|produce|build|edit)\b.*\b(?:document|report|presentation|slide deck|memo|article)\b",
        "analysis":r"^(?:please )?(?:analyze|analyse|calculate|compare|plot|visualize|create|edit)\b.*\b(?:data|dataset|spreadsheet|worksheet|csv|statistics|chart)\b",
        "engineering":r"^(?:please )?(?:debug|fix|implement|review|build|refactor|analyze|test)\b.*\b(?:code|software|repository|bug|program|api|tests?|pull request)\b",
        "business":r"^(?:please )?(?:plan|design|review|analyze|create|build)\b.*\b(?:business|customer|sales|inventory|operations|crm)\b",
        "learning":r"^(?:please )?(?:teach|explain|practice|learn|derive|prove)\b",
        "spatial":r"^(?:please )?(?:design|create|edit|build|inspect|measure)\b.*\b(?:cad|step|mesh|3d model|geometry)\b",
        "apps":r"^(?:please )?(?:search|read|list|send|schedule|find|update)\b.*\b(?:gmail|calendar|drive|connected app|mcp|email)\b",
    }
    matches=[scope for scope,pattern in rules.items() if re.search(pattern,text)]
    return matches[0] if len(matches)==1 else None


def resolve_execution_preference(message,global_preferences,task_preferences):
    """A task-scoped confirmed priority overrides a global one only on match.

    A scoped conflict is retained as a conflict, not hidden behind a global
    preference. Explicit request strategies still bypass memory selection.
    """
    scope=task_scope(message)
    if scope is not None and isinstance(task_preferences,dict):
        scoped=task_preferences.get(scope)
        if isinstance(scoped,dict) and "execution_tradeoff" in scoped:
            return scoped["execution_tradeoff"]
    return global_preferences.get("execution_tradeoff") if isinstance(global_preferences,dict) else None

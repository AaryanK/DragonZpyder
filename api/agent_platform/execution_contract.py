"""Shared bounded execution semantics for all DragonZpyder agent surfaces.

The graph limit covers middleware supersteps, not inference spending. Model
and tool middleware and the inference gateway retain their independent caps.
Never replay uncertain actions or infer objective success from a checkpoint.
"""
from __future__ import annotations

import asyncio
import hashlib
from dataclasses import dataclass
import os
import re
from typing import Any

GRAPH_SUPERSTEPS = 128
STRESS_GRAPH_SUPERSTEPS = 384
# Production has up to 96 metered model calls; a call and its middleware
# transitions can consume roughly ten graph supersteps. This is an overhead
# budget, not a model-call, provider-spend, tool or wall-clock allowance.
PRODUCTION_GRAPH_SUPERSTEPS = 1536
PRODUCTION_MODEL_TURNS = 96
PRODUCTION_SPECIALIST_TURNS = 32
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


def personal_thread(user_id: str, conversation_id: str) -> str:
    """Stable native checkpoint partition; preserve historical stored keys."""
    # This historical namespace literal is a storage format, not an
    # application dependency. Changing it would orphan existing chats.
    return hashlib.sha256(
        ("operly-personal-v1\x00" + user_id + "\x00" + conversation_id).encode()
    ).hexdigest()


def graph_superstep_limit(*, default=GRAPH_SUPERSTEPS) -> int:
    return PRODUCTION_GRAPH_SUPERSTEPS if os.getenv("RAILWAY_ENVIRONMENT_NAME")=="production" else default


def execution_limits(*, parent_job: bool = False) -> ExecutionLimits:
    stress = all(os.getenv(flag) == "1" for flag in _STRESS_FLAGS)
    if stress:
        return ExecutionLimits(STRESS_GRAPH_SUPERSTEPS, 110 if parent_job else 220)
    return ExecutionLimits(graph_superstep_limit(), 90)


async def execute_once(operation, *, timeout_seconds, check_authority=None,
                       poll_seconds=1, timeout_message="Agent execution limit reached"):
    """Run one graph operation, with caller-owned authority and deadline.

    Never retry or replay. Propagate failures, cancel unfinished work on
    deadline, revocation or parent cancellation, and await its termination.
    Surface adapters remain responsible for admission and cleanup of resources.
    """
    if check_authority is None:
        return await asyncio.wait_for(operation, timeout=timeout_seconds)
    work = asyncio.create_task(operation)
    deadline = asyncio.get_running_loop().time() + timeout_seconds
    try:
        while True:
            remaining = deadline - asyncio.get_running_loop().time()
            if remaining <= 0 and not work.done():
                raise TimeoutError(timeout_message)
            done, _ = await asyncio.wait({work}, timeout=max(0, min(poll_seconds, remaining)))
            if done:
                return work.result()
            if asyncio.get_running_loop().time() >= deadline:
                raise TimeoutError(timeout_message)
            await check_authority()
    finally:
        if not work.done():
            work.cancel()
            await asyncio.gather(work, return_exceptions=True)


async def read_current_turn(agent, config, *, turn_id, prompt, require_answer):
    """Bound checkpoint readback to the exact persisted server-owned turn."""
    snapshot = await asyncio.wait_for(agent.aget_state(config), timeout=RECOVERY_TIMEOUT_SECONDS)
    return exact_turn_state(getattr(snapshot, "values", None), turn_id=turn_id,
                            prompt=prompt, require_answer=require_answer)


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
                 if getattr(m, "id", None) == turn_id
                 and getattr(m, "type", None) == "human"
                 and getattr(m, "content", None) == prompt]
    if len(positions) != 1:
        raise ValueError("Current turn not uniquely persisted")
    if any(getattr(messages[i], "type", None) == "human" for i in range(positions[0]+1, len(messages))):
        raise ValueError("Current turn superseded")
    if require_answer:
        last = messages[-1]
        if (getattr(last, "type", None) != "ai"
                or getattr(last, "tool_calls", None)
                or getattr(last, "invalid_tool_calls", None)
                or not getattr(last, "content", None)):
            raise ValueError("No final assistant answer")
    return {**values, "messages": messages[positions[0]:]}


# Conservative explicit output guard, not a universal intent classifier.
_ARTIFACT_FORMATS = r"pdf|docx|xlsx|pptx|csv|json|png|jpe?g|webp|gif|py|txt|md|html|zip|wav|mp3|mp4"
_FORMAT_ALIASES = {"word document":"docx", "excel workbook":"xlsx", "powerpoint presentation":"pptx", "text file":"txt", "plain text file":"txt"}
_CREATE = r"(?:create|generate|make|produce|export|convert|turn|deliver|publish|provide|save)"
_PREFIX = r"^\s*(?:(?:please|can you|could you|would you|i need you to)\s+)?"
_REQUEST_START = re.compile(_PREFIX + _CREATE + r"\b", re.I)
_FILE_LIST_HEADER = re.compile(
    r"\b" + _CREATE + r"\b[^.!?\n]{0,160}\b(?:downloadable|output)\s+files?\b", re.I)
_FILE_LIST_ENTRY = re.compile(
    r"^\s*(?:\d+[.)]\s+|[-*]\s+)(?:\*\*|\x60)?"
    r"([A-Za-z0-9][A-Za-z0-9_. -]{0,168}\.(?:" + _ARTIFACT_FORMATS
    + r"))(?=\*\*|\x60|\s*(?:—|–|:|$))", re.I)
_FORMAT_WORD = r"(?:" + _ARTIFACT_FORMATS + r"|word document|excel workbook|powerpoint presentation|plain text file|text file|video)"
_MODIFIERS = r"(?:(?:a|an|me|the|new|actual|real|professional|professionally|well|well-formatted|formatted|downloadable|editable|interactive|animated|animative|narrated|captioned|educational|instructional|short)\s+){0,6}"
_DIRECT_FORMAT = re.compile(_PREFIX + _CREATE + r"(?:\s+and\s+" + _CREATE + r")?\s+" + _MODIFIERS + r"(" + _FORMAT_WORD + r")\b", re.I)
_CONVERSION_FORMAT = re.compile(r"\b(?:into|as|to|in)\s+" + _MODIFIERS + r"(" + _FORMAT_WORD + r")\b", re.I)


def numbered_deliverable_requirements(prompt):
    """Recognize explicit saved deliverables in a directive list, not incidental mentions."""
    if not re.search(r"\b(?:save|deliver|attach|download|publish)\b[^.!?\n]{0,80}\b(?:deliverables|outputs|files|artifacts)\b",prompt,re.I):
        return []
    kinds=[]
    for line in prompt[:12000].splitlines():
        match=re.match(r"^\s*(?:\d{1,2}[.)]|[-*])\s+(?:build|create|develop|prepare|generate|produce|design|write|make)\s+(.+)",line,re.I)
        if not match: continue
        clause=match.group(1)
        if re.search(r"\b(?:do not|without|instead of)\b",clause,re.I): continue
        if re.search(r"\b(?:financial model|spreadsheet|excel workbook|xlsx)\b",clause,re.I):
            kinds.append("xlsx")
        if re.search(r"\b(?:business plan|written report|word document|docx)\b",clause,re.I):
            kinds.append("document")
        if re.search(r"\b(?:investor (?:presentation|deck)|slide deck|powerpoint presentation|pptx|\d+\s*[- ]\s*slide presentation)\b",clause,re.I):
            kinds.append("pptx")
    return [{"format":kind} for kind in dict.fromkeys(kinds)]


def explicit_artifact_requirements(prompt: str) -> list[dict[str, str]]:
    """Recognize explicit named output lists or direct format requests.

    Mere format mentions are not output obligations. This limited guard
    complements (rather than replaces) semantic objective verification.
    """
    if not isinstance(prompt, str):
        return []
    # External destinations are not chat-download obligations.
    # Explicitly requested downloads still require local artifact readback.
    target = prompt[:2000]
    if (re.search(r"\b(?:in|into|inside|to|within|on)\s+(?:[\w./'\x60-]+\s+){0,8}(?:repositor(?:y|ies)|repo|branch|pull request)\b", target, re.I)
            and not re.search(r"\b(?:downloadable|download|attach|attachment)\b", target, re.I)):
        return []
    if not _REQUEST_START.match(prompt):
        return numbered_deliverable_requirements(prompt)
    header = _FILE_LIST_HEADER.search(prompt)
    if header:
        names = []
        for line in prompt[header.end():].splitlines():
            match = _FILE_LIST_ENTRY.match(line)
            if match:
                name = match.group(1).strip()
                if name not in names:
                    names.append(name)
        if names:
            return [{"filename": name} for name in names[:30]]
    # Inline named output lists need to survive dots inside filenames.
    clause = re.split(r"[.!?](?=\s|$)|\n", prompt, maxsplit=1)[0][:2000]
    if re.search(r"\b(?:not|never|without|instead of)\b", clause, re.I):
        return []
    named = re.findall(r"(?<![\w./])([A-Za-z0-9][A-Za-z0-9_-]{0,100}\.(?:"+_ARTIFACT_FORMATS+r"))(?=$|[\s,.;\x60])", clause, re.I)
    if named and re.search(r"\b(?:named|called|all\s+(?:four|three|two|\d+)\s+files|(?:downloadable|output)\s+files)\b", clause, re.I):
        return [{"filename": name} for name in dict.fromkeys(named[:30])]
    match = _DIRECT_FORMAT.match(clause) or _CONVERSION_FORMAT.search(clause)
    if not match:
        if re.match(_PREFIX+r"(?:create|generate|make|produce|provide|save)\s+(?:a\s+|me\s+|simple\s+|downloadable\s+){0,4}file\s+(?:containing|with the text)\b",clause,re.I):
            return [{"format":"txt"}]
        return numbered_deliverable_requirements(prompt)
    kind = match.group(1).lower()
    # Explicit subsequent format overrides the generic video category.
    if kind=="video":
        converted=_CONVERSION_FORMAT.search(clause)
        if converted and converted.group(1).lower()=="mp4":
            kind="mp4"
    kinds=[_FORMAT_ALIASES.get(kind,kind)]
    # Once a direct creation is established, capture expressly requested
    # companion outputs, not incidental mentions of source formats.
    extra=re.compile(r"(?:[.!?;\n]|,|\band\b|\balso\b)\s*(?:also\s+)?(?:create|generate|make|produce|export|provide|send|attach|include)\s+(?:(?:some|a|an|the|additional|companion|supporting|further|downloadable)\s+){0,5}("+_FORMAT_WORD+r")\b",re.I)
    for item in extra.finditer(prompt[:12000]):
        fmt=_FORMAT_ALIASES.get(item.group(1).lower(),item.group(1).lower())
        if fmt not in kinds:
            kinds.append(fmt)
    return [{"format":fmt} for fmt in kinds[:30]]


def native_text_output_requested(prompt: str) -> bool:
    """Recognize an explicit downloadable text deliverable, not a workspace edit.

    This is relevance only; caller must bind the existing authorized publication
    tool and the artifact service enforces filename, size and storage bounds.
    """
    return "create_text_artifact" in native_output_tool_names(prompt)


def native_output_tool_names(prompt: str) -> frozenset[str]:
    """Expose only bounded native publication families requested by the user."""
    kinds={r.get("format") or r.get("filename", "").rsplit(".",1)[-1].lower()
           for r in explicit_artifact_requirements(prompt)}
    tools=set()
    if kinds & {"txt","md","csv","json","html","py"}:
        tools.add("create_text_artifact")
    if kinds & {"pdf","docx","xlsx","pptx","document"}:
        tools.add("create_document_artifact")
    return frozenset(tools)


def artifact_matches(requirement: dict[str, str], file: dict) -> bool:
    name = file.get("filename")
    if not isinstance(name, str):
        return False
    if "filename" in requirement:
        return name == requirement["filename"]
    if requirement.get("format")=="document":
        return name.rsplit(".",1)[-1].lower() in {"docx","pdf"}
    if requirement.get("format")=="video":
        return (name.rsplit(".",1)[-1].lower() in {"mp4","webm","mov","mkv","avi","m4v"}
                and str(file.get("content_type","")).lower().startswith("video/"))
    return "." in name and name.rsplit(".", 1)[-1].lower() == requirement.get("format")


def artifact_delivery_evidence(requirements: list[dict], verified_files: list[dict]) -> dict:
    """Compare explicit obligations with independently verified current-run files."""
    verified,missing,bindings=[],[],[]
    for req in requirements:
        matches=[file for file in verified_files if artifact_matches(req,file)]
        if not matches:
            missing.append(req)
            continue
        verified.append(req)
        candidates=[]
        for file in matches:
            if (isinstance(file.get("id"),str) and isinstance(file.get("sha256"),str)
                    and re.fullmatch(r"[0-9a-f]{64}",file["sha256"])):
                candidate={"id":file["id"],"sha256":file["sha256"]}
                if candidate not in candidates:
                    candidates.append(candidate)
        if candidates:
            bindings.append({"requirement":req,"artifacts":candidates})
    return {"expected":requirements,"verified":verified,"missing":missing,"bindings":bindings}



def explicit_native_structure(prompt: str, requirements: list[dict]) -> dict:
    """Bounded explicit native structural requirements, not visual validation."""
    if not requirements or not isinstance(prompt, str):
        return {}
    kinds = {_artifact_kind(req) for req in requirements}
    text = prompt[:16000]
    exclude_document_structure=bool(re.search(r"\b(?:no|without|exclude|do not include)\s+(?:a\s+|any\s+)?(?:tables?|charts?|slides?)\b",text,re.I))
    result = {}
    for kind in kinds & {"video","mp4","webm","mov","mkv","avi","m4v"}:
        metrics={"decode_checked":True}
        if (re.search(r"\b(?:narrated|narration|spoken audio|voiceover|voice-over|with audio|with sound)\b",text,re.I)
                and not re.search(r"\b(?:no|without|exclude)\s+(?:audio|sound|narration)\b",text,re.I)):
            metrics.update(audio_stream=True,audio_signal=True)
        span=re.search(r"\b(\d{1,2})\s*(?:-|–|to)\s*(\d{1,2})\s*(minutes?|mins?|seconds?|secs?)\b",text,re.I)
        if span:
            lo,hi=map(int,span.groups()[:2])
            unit=60000 if span.group(3).lower().startswith("min") else 1000
            if 0<lo<=hi and hi*unit<=600000:
                metrics.update(min_duration_ms=lo*unit,max_duration_ms=hi*unit)
        result[kind]=metrics
    if "xlsx" in kinds:
        metrics={}
        months=re.search(r"\b(\d{1,3})\s*[- ]?\s*months?\b",text,re.I)
        formulas=bool(re.search(r"\bformulas?\b",text,re.I) and not re.search(r"\b(?:no|without|exclude)\s+(?:any\s+)?formulas?\b",text,re.I))
        if months is None and re.search(r"\bmonthly\s+(?:projections?|forecasts?|model)\b",text,re.I):
            years=re.search(r"\b(\d{1,2}|one|two|three|four|five)\s*[- ]?\s*years?\b",text,re.I)
            if years:
                number=years.group(1).lower()
                count=int(number) if number.isdecimal() else {"one":1,"two":2,"three":3,"four":4,"five":5}[number]
                months=re.match(r"(\d+)",str(count*12))
        if months and 1<=int(months.group(1))<=500:
            metrics["populated_months"]=int(months.group(1))
            if formulas: metrics["monthly_formula_periods"]=int(months.group(1))
        if formulas: metrics.update(formulas=1,all_formula_results_calculated=True)
        if formulas and re.search(r"\bfinancial\s+model\b",text,re.I):
            if re.search(r"\b(?:adjustable|editable|modifiable|changeable)\s+(?:model\s+)?assumptions?\b",text,re.I):
                metrics["assumption_sensitivity_verified"]=True
            if months and re.search(r"\bcash[\s-]*flow\b",text,re.I):
                metrics["cash_flow_formula_periods"]=int(months.group(1))
            if re.search(r"\bbreak[\s-]*even\b",text,re.I):
                metrics["break_even_formula_present"]=True
        if metrics: result["xlsx"]=metrics
    visual_requested=bool(re.search(r"\b(?:visual(?:ly)?\s+(?:review|verify|verification|check)|render\s+and\s+review)\b",text,re.I)
        or (re.search(r"\bprofessional\b",text,re.I) and re.search(r"\bindependently\s+verify\b",text,re.I)))
    if visual_requested:
        for kind in kinds & {"document","docx","pptx","pdf"}:
            result.setdefault(kind,{})["visual_coverage_complete"]=True
    if exclude_document_structure:
        return result
    for kind in kinds & {"pdf","docx"}:
        if re.search(r"\b(?:include|use|with|containing)\b[^.!?\n]{0,120}\b(?:real |numeric |native |structured )?tables?\b",text,re.I):
            result.setdefault(kind,{})["table_sections_requested" if kind=="pdf" else "tables"]=1
    if "pptx" in kinds:
        metrics=dict(result.get("pptx",{}))
        if re.search(r"\bnative\s+charts?\b",text,re.I):
            metrics["charts"]=1
        count=re.search(r"\b(?:at least\s+)?(\d{1,2}|two|three|four|five|six|seven|eight|nine|ten)(?:\s+|[-–])(?:widescreen\s+)?slides?\b",text,re.I)
        if count:
            words={"two":2,"three":3,"four":4,"five":5,"six":6,"seven":7,"eight":8,"nine":9,"ten":10}
            value=count.group(1).lower()
            metrics["slides"]=int(value) if value.isdigit() else words[value]
        if re.search(r"\bwidescreen\b",text,re.I):
            metrics["widescreen"]=True
        if metrics: result["pptx"]=metrics
    return result


def _artifact_kind(requirement):
    return requirement.get("format") or requirement.get("filename", "").rsplit(".", 1)[-1].lower()


def _meets_structure(file, kind, metrics, quality_receipts):
    """All requirements must be observed on one exact artifact revision."""
    if not metrics:
        return True
    q=quality_receipts.get(file.get("id"),{})
    if q.get("structural_readback") is not True:
        return False
    if (kind in {"video","mp4","webm","mov","mkv","avi","m4v","xlsx"} or file.get("sha256")) and (
            not isinstance(file.get("sha256"),str) or q.get("sha256")!=file["sha256"]):
        return False
    for metric,target in metrics.items():
        observed=q.get("duration_ms" if metric in ("min_duration_ms","max_duration_ms") else metric)
        if target is True:
            if observed is not True:return False
        elif type(observed) is not int or not (observed<=target if metric=="max_duration_ms" else observed>=target):
            return False
    return True


def native_structure_evidence(prompt, requirements, verified_files, quality_receipts, *, expected=None):
    expected=explicit_native_structure(prompt,requirements) if expected is None else expected
    missing=[]
    verified=[]
    for req in requirements:
        kind=_artifact_kind(req)
        metrics=expected.get(kind,{})
        if not metrics: continue
        destination=verified if any(isinstance(f.get("id"),str) and artifact_matches(req,f)
            and _meets_structure(f,kind,metrics,quality_receipts) for f in verified_files) else missing
        destination.extend({"output":req.get("filename",kind),"metric":metric,"minimum":target}
                           for metric,target in metrics.items())
    return {"expected":expected,"missing":missing,"verified":verified}


def authoritative_artifact_selection(prompt, requirements, verified_files, quality_receipts, preferred_ids=(), *, expected=None):
    """Choose one exact revision per obligation only when the evidence is unambiguous."""
    selected=[]
    pending=[]
    preferred=set(preferred_ids)
    expected=explicit_native_structure(prompt,requirements) if expected is None else expected
    for req in requirements:
        kind=_artifact_kind(req)
        candidates={}
        for file in verified_files:
            fid=file.get("id")
            if not isinstance(fid,str) or not isinstance(file.get("sha256"),str) or not artifact_matches(req,file):
                continue
            if not _meets_structure(file,kind,expected.get(kind,{}),quality_receipts):
                continue
            candidates[fid]=file
        # Only digest-bound and fully reviewed repairs can retire a parent.
        edges={}
        for fid,file in candidates.items():
            q=quality_receipts.get(fid,{})
            parent=q.get("repair_parent_id")
            if (parent in candidates and q.get("sha256")==file["sha256"]
                    and q.get("repair_parent_sha256")==candidates[parent]["sha256"]
                    and q.get("visual_reviewed") is True and q.get("visual_coverage_complete") is True
                    and type(q.get("visual_total_pages")) is int and q["visual_total_pages"]>0
                    and q.get("visual_reviewed_pages")==q.get("visual_total_pages")):
                edges[fid]=parent
        cycle=False
        for node in edges:
            seen=set()
            while node in edges:
                if node in seen:
                    cycle=True
                    break
                seen.add(node)
                node=edges[node]
            if cycle:break
        children={}
        for child,parent in edges.items():
            children.setdefault(parent,[]).append(child)
        if cycle or any(len(items)>1 for items in children.values()):
            pending.append({"requirement":req,"reason":"ambiguous_revision"})
            continue
        for parent in set(edges.values()):
            candidates.pop(parent,None)
        favored=[f for fid,f in candidates.items() if fid in preferred]
        if len(favored)==1:
            winner=favored[0]
        elif len(candidates)==1:
            winner=next(iter(candidates.values()))
        else:
            pending.append({"requirement":req,"reason":"ambiguous_revision" if candidates else "unverified_revision"})
            continue
        selected.append({"requirement":req,"id":winner["id"],"sha256":winner["sha256"]})
    return {"selected":selected,"pending":pending,"semantic_verified":False}


def numeric_consistency_requirement(prompt,requirements,revisions,quality_receipts):
    """Require observed numeric consistency checks when explicitly requested."""
    kinds={_artifact_kind(req) for req in requirements}
    requested=("xlsx" in kinds and bool(kinds & {"document","docx","pptx","pdf"}) and isinstance(prompt,str)
        and bool(re.search(r"\b(?:cross[- ]artifact|inconsisten\w*\s+across|consisten\w*\s+across|reconcile\s+all)\b",prompt,re.I)))
    if not requested:return {"required":False,"missing":[],"verified":[]}
    selected=revisions.get("selected",[])
    def kind(item):
        return _artifact_kind(item["requirement"])
    workbooks=[item for item in selected if kind(item)=="xlsx"]
    missing=[]; verified=[]
    for target in (item for item in selected if kind(item) in ("docx","pptx","pdf","document")):
        q=quality_receipts.get(target["id"],{})
        record=q.get("numeric_consistency",{})
        checks=record.get("checks",[])
        if (len(workbooks)==1 and q.get("sha256")==target["sha256"]
                and record.get("target_id")==target["id"] and record.get("target_sha256")==target["sha256"]
                and record.get("workbook_id")==workbooks[0]["id"] and record.get("workbook_sha256")==workbooks[0]["sha256"]
                and isinstance(checks,list) and checks and all(isinstance(c,dict) and c.get("status")=="matched" for c in checks)
                and any(c.get("formula_backed") is True for c in checks)):
            verified.append(target["id"])
        else: missing.append(target["id"])
    return {"required":True,"missing":missing,"verified":verified,"semantic_verified":False}



def interactive_scenario_evidence(prompt, answer):
    """Observe a bounded assumption-linked scenario specification, not UI execution."""
    required=isinstance(prompt,str) and all(re.search(p,prompt,re.I) for p in (
        r"\binteractive\s+(?:financial\s+|business\s+)?(?:workspace|dashboard)\b",
        r"\bassumptions?\b",r"\b(?:projections?|forecasts?)\b",r"\brecommendations?\b"))
    if not required:
        return {"required":False,"observed":False}
    result={"required":True,"observed":False}
    if not isinstance(answer,str) or len(answer)>131072:
        return result
    import json
    from .runtime import _RECOVERY_FENCE
    def refs(expr,depth=0):
        if depth>10: return set()
        if isinstance(expr,str):return {expr}
        if isinstance(expr,list) and 2<=len(expr)<=4:
            return set().union(*(refs(v,depth+1) for v in expr[1:]))
        return set()
    def scenario(widget):
        if not isinstance(widget,dict) or widget.get("version")!=7 or widget.get("type")!="scientific_view":return False
        controls=widget.get("controls")
        panels=widget.get("panels")
        if not isinstance(controls,list) or not 1<=len(controls)<=6 or not isinstance(panels,list) or not 1<=len(panels)<=6:return False
        ids={c.get("id") for c in controls if isinstance(c,dict) and isinstance(c.get("id"),str)
             and re.fullmatch(r"[a-z][a-z0-9_]{0,19}",c["id"]) and c["id"] not in {"x","pi","e","constructor","prototype"}
             and all(type(c.get(k)) in (int,float) and abs(c[k])<=1e12 for k in ("min","max","step","initial"))
             and c["min"]<=c["initial"]<=c["max"] and c["min"]<c["max"] and 0<c["step"]<=c["max"]-c["min"]}
        if len(ids)!=len(controls):return False
        value=plot=decision=False
        for p in panels:
            if not isinstance(p,dict):continue
            if p.get("kind")=="value":value|=bool(refs(p.get("expr"))&ids)
            elif p.get("kind")=="plot" and isinstance(p.get("series"),list):
                plot|=any(bool(refs(s.get("expr"))&ids) and "x" in refs(s.get("expr")) for s in p["series"] if isinstance(s,dict))
            elif p.get("kind")=="decision" and isinstance(p.get("cases"),list):
                decision|=any(bool(refs(c.get("when"))&ids) and isinstance(c.get("text"),str)
                    and c["text"].strip() and isinstance(p.get("otherwise"),str)
                    and p["otherwise"].strip() and c["text"]!=p["otherwise"] for c in p["cases"] if isinstance(c,dict))
        return value and plot and decision
    for match in _RECOVERY_FENCE.finditer(answer):
        fence,language,raw=match.groups()
        if fence!="\x60\x60\x60" or language.strip()!="dz-ui" or len(raw)>8192:continue
        try:widget=json.loads(raw)
        except (ValueError,RecursionError):continue
        if scenario(widget):
            return {**result,"observed":True,"browser_verified":False}
        if isinstance(widget,dict) and widget.get("type") in {"workspace_application","workspace_application_auto"}:
            components=widget.get("components")
            if isinstance(components,list) and len(components)<=16 and any(scenario(c.get("widget")) for c in components if isinstance(c,dict)):
                return {**result,"observed":True,"browser_verified":False}
    return result


# Narrow explicit execution-method requirements. A tool receipt establishes
# protocol execution, not semantic correctness or an arbitrary external effect.
_EXECUTION_METHODS = {
    "python_execution": (r"(?:run|execute)\s+(?:the\s+|this\s+|actual\s+|real\s+)?python\b", "computer_python"),
    "shell_execution": (r"(?:run|execute)\s+(?:a\s+|the\s+|this\s+|actual\s+|real\s+)?(?:shell|terminal)\s+(?:command|script)\b", "computer_shell"),
    "audio_transcription": (r"transcribe\s+(?:the\s+|this\s+|an?\s+)?(?:audio|recording|speech)\b", "transcribe_audio"),
    "speech_generation": (r"generate\s+(?:an?\s+|the\s+)?(?:speech|audio narration|voice recording)\b", "generate_speech"),
    "image_generation": (r"generate\s+(?:an?\s+|the\s+)?image\b", "generate_image"),
    "workflow_schedule": (r"schedule\s+(?:an?\s+|the\s+|this\s+)?(?:workflow|recurring task)\b", "schedule_workflow"),
    "web_retrieval": (r"(?:search|browse)\s+(?:the\s+)?(?:web|internet)\b", "web_search"),
}


def explicit_execution_requirements(prompt: str) -> dict[str, str]:
    if not isinstance(prompt, str):
        return {}
    clause = re.split(r"[.!?\n]", prompt, maxsplit=1)[0]
    # Informal greetings do not negate an otherwise explicit current-user request.
    clause = re.sub(r"^\s*(?:yo|hey|hi|hello)\b[\s,]+", "", clause, flags=re.I)
    if re.search(r"\b(?:not|never|without|instead of)\b", clause, re.I):
        return {}
    return {name:tool for name,(pattern,tool) in _EXECUTION_METHODS.items()
            if re.match(_PREFIX + pattern, clause, re.I)}


def explicit_library_event_intent(prompt: str) -> bool:
    """A direct, one-shot next-PDF Library event request, not a generic predicate."""
    if not isinstance(prompt,str):
        return False
    clause=re.split(r"[.!?](?=\s|$)|\n",prompt,maxsplit=1)[0]
    if re.search(r"\b(?:not|never|without|hypothetically|example|simulate|pretend|explain|describe|how to|every|whenever|recurring|each)\b",clause,re.I):
        return False
    condition=r"(?:if|when|once|the next time)\s+(?:i\s+(?:get|receive|upload|add)|(?:a|the next|the)\s+pdf\s+(?:arrives|appears|is uploaded|is added))\b"
    return bool(re.match(_PREFIX+condition,clause,re.I)
        and re.search(r"\bpdf\b",clause,re.I)
        and re.search(r"\b(?:my|the)\s+library\b",clause,re.I)
        and re.search(r"\b(?:send|make|create|generate|produce|write|notify|tell|deliver|prepare|build|publish|save)\s+(?:me\s+)?(?:a|an|the|my|me|that)\b",clause,re.I))


def explicit_scheduling_intent(prompt: str) -> bool:
    """Conservative foreground authority for explicit finite scheduled work.

    Only the user's current text is inspected, never tool output, attachments,
    history or model-generated instructions. Ambiguous requests are not grants.
    This intentionally is not a general natural-language intent classifier.
    """
    if not isinstance(prompt, str):
        return False
    clause = re.split(r"[.!?\n]", prompt, maxsplit=1)[0]
    # A greeting is not a change to an explicit user instruction.
    clause = re.sub(r"^\s*(?:yo|hey|hi|hello)\b[\s,]+", "", clause, flags=re.I)
    if re.search(r"\b(?:not|never|without|instead of|hypothetically|example|simulate|pretend|explain|describe|how to)\b", clause, re.I):
        return False
    if explicit_library_event_intent(prompt):
        return True
    if "workflow_schedule" in explicit_execution_requirements(prompt):
        return True
    schedule = r"(?:schedule|create|set up|start)\s+(?:a\s+|an\s+|the\s+|this\s+)?(?:(?:scheduled\s+|delayed\s+|persistent\s+|recurring\s+|repeating\s+)?(?:workflow|reminder)|(?:scheduled|delayed|persistent|recurring|repeating)\s+task|cron\s+job)\b"
    remind = r"remind\s+me\b"
    delayed = r"(?:in|after)\s+(?:[1-9]\d{0,3}|one|two|three|four|five|ten|fifteen|twenty|thirty)\s+(?:minutes?|hours?|days?)\s*[,;:]?\s+(?:please\s+)?(?:tell|say|send|remind|check|run|execute|create|generate|research|notify)\b"
    if re.match(_PREFIX + "(?:" + schedule + "|" + remind + "|" + delayed + ")", clause, re.I):
        return True
    # Admit concrete natural-language time requests without requiring "workflow".
    # This is not permission to schedule quoted instructions or arbitrary events.
    action = r"(?:make|create|generate|produce|write|send|deliver|tell|say|remind|check|run|execute|research|notify|prepare|build|fetch|search|summarize|publish|export|save)\b"
    clock = r"(?:\d{1,2}:\d{2}(?:\s*(?:am|pm))?|\d{1,2}\s*(?:am|pm)|noon|midnight)"
    clock_prefix = r"(?:at\s+|when\s+(?:it(?:['’]s|s|\s+is)\s+)?|once\s+it(?:['’]s|s|\s+is)\s+)" + clock
    calendar_prefix = r"(?:tomorrow|tonight|this\s+(?:evening|afternoon|morning)|next\s+(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday|week))\b"
    timing_prefix = r"(?:" + clock_prefix + "|" + calendar_prefix + r")\s*[^.!?\n]{0,80}?\s*[,;:]?\s+(?:please\s+)?" + action
    timing_suffix = action + r"[^.!?\n]{1,200}?\s+(?:at\s+" + clock + r"\b|(?:in|after)\s+\d{1,4}\s+(?:minutes?|hours?|days?)\b|(?:tomorrow|tonight)\s*(?:$|at\b))"
    return bool(re.match(_PREFIX + "(?:" + timing_prefix + "|" + timing_suffix + ")", clause, re.I))


def explicit_cron_intent(prompt: str) -> bool:
    """Conservative recurring request, not authority derived from model output."""
    return explicit_scheduling_intent(prompt) and bool(re.search(
        r"\b(?:cron|recurring|repeating|daily|weekly|monthly|hourly|every\s+(?:(?:\d+|other)\s+)?(?:minutes?|hours?|days?|weeks?|months?|morning|evening|night|monday|tuesday|wednesday|thursday|friday|saturday|sunday))\b",
        re.split(r"[.!?\n]", prompt, maxsplit=1)[0], re.I))


def explicit_cron_grant(prompt: str) -> tuple[int,int] | None:
    """Bind the initial pilot to limits actually written by the user, not model defaults."""
    if not explicit_cron_intent(prompt):
        return None
    runs=re.search(r"\b(?:for|up to|at most|maximum(?: of)?)\s+(\d{1,2})\s+(?:runs|occurrences|executions)\b",prompt,re.I)
    days=re.search(r"\b(?:over|for|within|expires in|up to)\s+(\d{1,2})\s+days?\b",prompt,re.I)
    if runs and days and 1<=int(runs[1])<=10 and 1<=int(days[1])<=30:
        return int(runs[1]),int(days[1])
    return None


def execution_method_evidence(prompt: str, successful_tools: list[str]) -> dict:
    expected = explicit_execution_requirements(prompt)
    observed = [name for name,tool in expected.items() if tool in successful_tools]
    return {"expected":list(expected), "observed":observed,
            "missing":[name for name in expected if name not in observed],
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


def validated_objective_checks(checks):
    if not isinstance(checks,list):
        return []
    return [{"kind":c["kind"],"label":c["label"],"status":c["status"]} for c in checks[:60]
            if isinstance(c,dict) and c.get("kind") in ("artifact","structure","method")
            and isinstance(c.get("label"),str) and 0<len(c["label"])<=180
            and c.get("status") in ("verified","observed","unconfirmed")]


def objective_checks(delivery,methods):
    """Narrow machine-checkable obligations, not a semantic success oracle."""
    result=[]
    for req in delivery.get("expected",[])[:30]:
        label=req.get("filename") or req.get("format")
        if isinstance(label,str):
            revisions=delivery.get("authoritative_revisions")
            qualified=req in delivery.get("verified",[])
            if isinstance(revisions,dict):
                qualified=any(item.get("requirement")==req and item.get("id") not in delivery.get("numeric_consistency",{}).get("missing",[]) and item.get("id") not in delivery.get("content_review",{}).get("missing",[]) and item.get("id") not in delivery.get("research_claim_review",{}).get("missing",[]) for item in revisions.get("selected",[]))
            result.append({"kind":"artifact","label":label,"status":"verified" if qualified else "unconfirmed"})
        kind=req.get("format") or str(req.get("filename","")).rsplit(".",1)[-1].lower()
        structure=delivery.get("structure",{})
        for metric,target in structure.get("expected",{}).get(kind,{}).items():
            confirmed=any(m.get("output")==label and m.get("metric")==metric and m.get("minimum")==target for m in structure.get("verified",[]))
            result.append({"kind":"structure","label":f"{label}: {metric} ({target})","status":"verified" if confirmed and req in delivery.get("verified",[]) else "unconfirmed"})
    review=delivery.get("content_review",{})
    if review.get("required"):
        result.append({"kind":"method","label":"Independent artifact content review","status":"unconfirmed" if review.get("missing") else "observed"})
    claim_review=delivery.get("research_claim_review",{})
    if claim_review.get("required") and (claim_review.get("missing") or claim_review.get("reviewed")):
        result.append({"kind":"method","label":"Independent delivered-file claim inventory","status":"unconfirmed" if claim_review.get("missing") else "observed"})
    scenario=delivery.get("interactive_scenario",{})
    if scenario.get("required"):
        result.append({"kind":"method","label":"assumption-linked interactive scenario specification","status":"observed" if scenario.get("observed") else "unconfirmed"})
    for method in methods.get("expected",[]):
        result.append({"kind":"method","label":method.replace("_"," "),"status":"observed" if method in methods.get("observed",[]) else "unconfirmed"})
    return validated_objective_checks(result)


def objective_acceptance_contract(prompt):
    """Immutable server-derived criteria, separate from grant and model claims."""
    import json
    if not isinstance(prompt,str) or not 1<=len(prompt.strip())<=12000:
        raise ValueError("Invalid objective")
    artifacts=explicit_artifact_requirements(prompt)
    methods=explicit_execution_requirements(prompt)
    structure=explicit_native_structure(prompt,artifacts)
    criteria=[]
    # Keep explicit original directive clauses for later semantic review. These
    # are not automatically satisfied by a filename, todo, or a stored answer.
    for line in prompt.splitlines():
        match=re.match(r"^\s*(?:\d{1,2}[.)]|[-*])\s+(.{3,1000})$",line)
        if match:
            clause=match.group(1).strip()
            if clause and clause not in criteria: criteria.append(clause)
        if len(criteria)>=40:break
    contract={"version":1,"objective_sha256":hashlib.sha256(prompt.encode()).hexdigest(),
              "artifacts":artifacts,"structure":structure,"methods":methods,
              "interactive_scenario_required":interactive_scenario_evidence(prompt,"")["required"],
              "semantic_criteria":criteria}
    contract["contract_sha256"]=hashlib.sha256(json.dumps(contract,sort_keys=True,ensure_ascii=True,
        separators=(",",":")).encode()).hexdigest()
    return contract


def objective_acceptance_progress(contract,delivery,methods,*,execution_status,termination_reason=None,deferred=False):
    """Persist actual observations and outstanding criteria without inventing success."""
    checks=objective_checks(delivery,methods)
    outstanding=[c for c in checks if c["status"]=="unconfirmed"]
    selected=[]
    for row in delivery.get("authoritative_revisions",{}).get("selected",[]):
        if (isinstance(row,dict) and isinstance(row.get("id"),str) and
                isinstance(row.get("sha256"),str) and re.fullmatch(r"[a-f0-9]{64}",row["sha256"])):
            selected.append(row)
    semantic=contract.get("semantic_criteria",[])
    state=("deferred" if deferred else "requirements_unconfirmed" if outstanding or execution_status!="completed"
           else "semantic_review_required" if semantic or not checks else "machine_requirements_observed")
    return {"version":1,"contract_sha256":contract["contract_sha256"],"state":state,
            "checks":checks,"outstanding":outstanding,"authoritative_revisions":selected,
            "semantic_criteria_pending":len(semantic),"termination_reason":termination_reason,
            "semantic_verified":False,"objective_verified":False}


def validated_reconciliation_fields(receipt: dict) -> dict:
    """Allow only closed presentation/operation/obligation status enums."""
    allowed = {
        "presentation_status": {"independent_content_retained", "not_evaluated"},
        "tool_execution_status": {"unconfirmed", "returned", "not_used"},
        "objective_status": {"requirements_unconfirmed", "requirements_observed",
                             "independent_answer_available", "not_independently_verified"},
    }
    return {k: receipt[k] for k, values in allowed.items()
            if isinstance(receipt.get(k), str) and receipt[k] in values}


def execution_receipt_report(report: dict) -> dict:
    """Current-turn tool outcomes only; never disclose calls, arguments or data."""
    names = [
        name for name in report.get("successful_tools", [])
        if isinstance(name, str) and 1 <= len(name) <= 80
        and name.replace("_", "").replace("-", "").isalnum()
    ][:40]
    failures = report.get("failed_tool_count", 0)
    if type(failures) is not int or failures < 0:
        failures = 0
    approvals=report.get("pending_approval_tool_count",0)
    if type(approvals) is not int or approvals<0:
        approvals=0
    readbacks = report.get("artifact_readback_paths", [])
    checks = validated_objective_checks(report.get("objective_checks", []))
    retained = report.get("independent_content_retained") is True
    reason = report.get("termination_reason")
    effect_unconfirmed = reason in {"external_connection_required", "external_approval_required",
                                    "external_outcome_unconfirmed", "external_action_failed", "workflow_not_confirmed",
                                    "workflow_not_scheduled", "media_not_delivered", "artifact_not_delivered"}
    required_missing = approvals > 0 or effect_unconfirmed or reason in {"execution_requirements_unmet",
                        "artifact_requirements_unmet", "research_evidence_missing"} or any(
                            c["status"]=="unconfirmed" for c in checks)
    operation_unconfirmed = failures > 0 or approvals > 0 or effect_unconfirmed or reason == "computer_execution_unconfirmed"
    objective = ("requirements_unconfirmed" if required_missing else
                 "requirements_observed" if checks else
                 "independent_answer_available" if retained else "not_independently_verified")
    return {
        # Independent presentation is not a tool result or semantic oracle.
        "presentation_status": "independent_content_retained" if retained else "not_evaluated",
        "tool_execution_status": "unconfirmed" if operation_unconfirmed else "returned" if names else "not_used",
        "objective_status": objective,
        "tool_names": names,
        "failed_tool_count": min(100, failures),
        **({"pending_approval_tool_count":min(100,approvals),
            "pending_approval_tool_names":[n for n in report.get("pending_approval_tool_names",[]) if isinstance(n,str) and 1<=len(n)<=80 and n.replace("_","").replace("-","").isalnum()][:40]} if approvals else {}),
        **({"failed_tool_names": [n for n in report["failed_tool_names"] if isinstance(n,str) and 1 <= len(n) <= 80 and n.replace("_","").replace("-","").isalnum()][:40]} if report.get("failed_tool_names") else {}),
        "artifact_readback_count": (
            min(30, len(readbacks))
            if isinstance(readbacks, list)
            and "write_file" in names and "read_file" in names else 0
        ),
        "status": "incomplete" if report.get("status") == "incomplete" else "completed",
        "objective_verified": False,
        **({"objective_checks":validated_objective_checks(report["objective_checks"])} if report.get("objective_checks") else {}),
    }


def inference_failure_code(error: Exception) -> str | None:
    """Classify typed local preflight and known SDK failures; never expose text.

    Do not classify MCP/tool errors as inference failures based on their HTTP
    status alone. A nested provider APIStatusError may be wrapped by LangGraph.
    """
    from .gateway_context import LocalAgentRequestRejected
    from .gateway_protocol import stream_failure_code
    # A malformed paid stream is not transport unavailability. Keep it
    # outside automatic repair/retry and checkpoint answer recovery; no
    # partial model output or tool fragments have been admitted.
    if stream_failure_code(error) is not None:return "INFERENCE_STREAM_REJECTED"
    seen: set[int] = set()
    current: BaseException | None = error
    for _ in range(5):
        if current is None or id(current) in seen:
            break
        seen.add(id(current))
        if isinstance(current, LocalAgentRequestRejected):
            return "INFERENCE_REQUEST_REJECTED"
        error_type = type(current)
        # Recognize SDK wrappers without classifying tool errors by prose.
        if error_type.__module__.startswith(("openai", "langchain_openai")):
            if error_type.__name__ in ("APIConnectionError", "APITimeoutError", "OpenAITimeoutError"):
                return "INFERENCE_PROVIDER_UNAVAILABLE"
            status = getattr(current, "status_code", None)
            if status == 402:
                return "INFERENCE_PAYMENT_REQUIRED"
            if status == 429:
                return "INFERENCE_LIMIT_REACHED"
            if status in (400, 403, 413):
                from .gateway_protocol import REQUEST_SHAPE_CODE, TOOL_COUNT_CODE
                body = getattr(current, "body", None)
                detail = body.get("error", body) if isinstance(body, dict) else None
                if (isinstance(detail, dict) and detail.get("type") == "dragonzpyder_inference_error"
                        and detail.get("code") in (REQUEST_SHAPE_CODE, TOOL_COUNT_CODE)):
                    return "INFERENCE_REQUEST_REJECTED"
            if status == 502:
                # Require the typed internal gateway envelope, never prose.
                from .gateway_protocol import OUTPUT_LIMIT_CODE, TOOL_SELECTION_CODE, INVALID_TOOL_ARGUMENTS_CODE, PROVIDER_ACCESS_DENIED_CODE, TOOL_BATCH_CODE
                body = getattr(current, "body", None)
                if isinstance(body, dict):
                    detail = body.get("error", body)
                    if isinstance(detail, dict) and detail.get("type") == "dragonzpyder_inference_error":
                        if detail.get("code") == PROVIDER_ACCESS_DENIED_CODE:
                            return "INFERENCE_PROVIDER_ACCESS_DENIED"
                        if detail.get("code") == OUTPUT_LIMIT_CODE:
                            return "INFERENCE_OUTPUT_LIMIT_REACHED"
                        if detail.get("code") == INVALID_TOOL_ARGUMENTS_CODE:
                            return "INFERENCE_INVALID_TOOL_ARGUMENTS"
                        if detail.get("code") == TOOL_BATCH_CODE:
                            return "INFERENCE_TOOL_BATCH_REJECTED"
                        if detail.get("code") == TOOL_SELECTION_CODE:
                            return "INFERENCE_TOOL_SELECTION_REJECTED"
            if status in (502, 503, 504):
                return "INFERENCE_PROVIDER_UNAVAILABLE"
        current = current.__cause__ or current.__context__
    return None


_INFERENCE_RECOVERY_REASONS = {
    "INFERENCE_OUTPUT_LIMIT_REACHED": "inference_output_limit_reached",
    "INFERENCE_PROVIDER_UNAVAILABLE": "inference_provider_unavailable",
    "INFERENCE_LIMIT_REACHED": "inference_limit_reached",
    "INFERENCE_TOOL_SELECTION_REJECTED": "inference_tool_selection_rejected",
    "INFERENCE_REQUEST_REJECTED": "inference_request_rejected",
    "INFERENCE_INVALID_TOOL_ARGUMENTS": "inference_invalid_tool_arguments",
    "INFERENCE_TOOL_BATCH_REJECTED": "inference_tool_batch_rejected",
    "INFERENCE_PAYMENT_REQUIRED": "inference_payment_required",
    "INFERENCE_PROVIDER_ACCESS_DENIED": "inference_provider_access_denied",
}


def inference_recovery_reason(error: Exception, *, include_request_rejection: bool = True) -> str | None:
    """Map typed provider failures without changing surface-specific recovery policy."""
    code = inference_failure_code(error)
    if code == "INFERENCE_REQUEST_REJECTED" and not include_request_rejection:
        return None
    return _INFERENCE_RECOVERY_REASONS.get(code)

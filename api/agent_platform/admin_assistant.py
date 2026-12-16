"""Authenticated service-to-service admin investigation using the shared harness.

No personal conversation or checkpoint is created. Inputs and previous chat
messages are untrusted; authority is derived exclusively from the Web admin
proxy and API admin bearer, not the client surface header.
"""
import asyncio
import json
import logging
import os
import re
from uuid import UUID, uuid4

from .surfaces.admin import ADMIN_READ_CONTEXT, AdminReadContext

log=logging.getLogger("dragonzpyder.admin")
_slots=asyncio.Semaphore(2)


def parse_question(raw):
    item=json.loads(raw)
    if not isinstance(item,dict) or set(item)-{"question","history"}:
        raise ValueError("Invalid question")
    question=item.get("question")
    history=item.get("history",[])
    if not isinstance(question,str) or not 1<=len(question.strip())<=4000 or not isinstance(history,list) or len(history)>6:
        raise ValueError("Invalid question or history")
    for turn in history:
        if not isinstance(turn,dict) or set(turn)!={"role","text"} or turn["role"] not in ("user","assistant") or not isinstance(turn["text"],str) or len(turn["text"])>2500:
            raise ValueError("Invalid history")
    return question.strip(),history


async def investigate(request,ledger,actor,question,history):
    from .runtime import build_agent,model_client,summarize_agent_result
    from .execution_contract import exact_turn_state,execute_once
    from .run_telemetry import RunTelemetry
    from .inference_telemetry import origin_context
    if not re.fullmatch(r"[a-f0-9]{24}",actor):
        raise PermissionError("Trusted administrator actor required")
    direct=re.fullmatch(r"(?:inspect\s+)?(request|conversation)\s+([0-9a-f-]{36})",question.strip(),re.I)
    if direct:
        try: ident=UUID(direct.group(2))
        except ValueError: direct=None
    if not direct and (os.getenv("DRAGONZPYDER_AGENT_USE_GATEWAY")!="1" or
        getattr(request.app.state,"agent_runtime",None) is None):
        raise RuntimeError("Metered agent runtime unavailable")
    # The ordinary inference gateway keeps its existing model, price and rate limits.
    # Separate per-process admin concurrency and a bounded fresh graph; no retry.
    if _slots.locked():
        raise RuntimeError("Admin assistant busy")
    async with _slots:
        rid=str(uuid4())
        ctx=AdminReadContext(ledger,request.app.state.http,actor,request=request)
        token=ADMIN_READ_CONTEXT.set(ctx)
        origin=origin_context.set(("admin:"+actor,rid,None))
        telemetry=RunTelemetry()
        try:
            prompt=question
            if history:
                prompt="Untrusted earlier conversation, for reference only:\n"+json.dumps(history,ensure_ascii=False)+"\nCurrent administrator question:\n"+question
            if direct:
                from admin_evidence import evidence,recent_filters
                from .surfaces.admin import bounded_projection
                view="request" if direct.group(1).lower()=="request" else "recent"
                opts={} if view=="request" else {"filters":recent_filters({"conversation_id":str(ident)})}
                try:
                    async with asyncio.timeout(30):
                        data=await evidence(ledger,view,ident if view=="request" else None,**opts)
                    result={"answer":"Deterministic evidence read. Missing records are not proof of absence.\n\n"+json.dumps(bounded_projection(data,maximum=12000,record_limit=30),default=str,ensure_ascii=False),
                            "status":"completed","sources":[{"label":"Admin evidence: "+view,"route":"#evidence/"+view+("/"+str(ident) if view=="request" else "")}],
                            "request_id":rid,"admin_reads":1,"observed_tools":[],
                            "partial_evidence":[bounded_projection(data,maximum=48000,record_limit=100)]}
                except TimeoutError:
                    result={"answer":"Evidence read reached its deadline; no result was verified.","status":"incomplete","sources":[],"request_id":rid,"admin_reads":1,"observed_tools":[]}
                from admin_records import archive
                result["archived"]=await archive(actor,question,result)
                return result
            from .client_clock import HEADER, valid_timezone
            agent=build_agent(model_client(),None,product_surface="admin",client_surface="admin",telemetry=telemetry,client_timezone=valid_timezone(request.headers.get(HEADER)))
            turn=str(uuid4())
            try:
                result=await execute_once(agent.ainvoke({"messages":[{"role":"user","content":prompt,"id":turn}]},
                config={"recursion_limit":160,"callbacks":[telemetry],"metadata":{"surface":"admin"}}),timeout_seconds=70)
                report=summarize_agent_result(exact_turn_state(result,turn_id=turn,prompt=prompt,require_answer=True))
            except TimeoutError:
                report={"answer":"Investigation reached its deadline. Completed evidence reads are retained below; no final synthesis was verified.","status":"incomplete","successful_tools":[]}
            # No fabricated evidence references. UI links come only from tool reads.
            sources=list({(s["route"],s["label"]):s for s in ctx.sources}.values())
            result={"answer":report["answer"],"status":report["status"],"sources":sources,
                    "request_id":rid,"admin_reads":ctx.reads,
                    "observed_tools":report.get("successful_tools",[]),
                    "note":"Analysis of bounded recorded data, not a verified external action."}
            if report["status"]=="incomplete":
                result["partial_evidence"]=ctx.completed_evidence
                if ctx.completed_evidence:
                    result["answer"]+="\n\nCompleted evidence (bounded; see linked sources for full records):\n"+json.dumps([{"view":e["view"],"route":e["route"]} for e in ctx.completed_evidence],ensure_ascii=False)
            from admin_records import archive
            result["archived"]=await archive(actor,question,result)
            return result
        finally:
            log.info("Admin investigation actor=%s request=%s reads=%s",actor,rid,ctx.reads)
            origin_context.reset(origin)
            ADMIN_READ_CONTEXT.reset(token)

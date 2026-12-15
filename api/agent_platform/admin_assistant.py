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
from uuid import uuid4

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
    if (os.getenv("DRAGONZPYDER_AGENT_USE_GATEWAY")!="1" or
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
            from .client_clock import HEADER, valid_timezone
            agent=build_agent(model_client(),None,product_surface="admin",client_surface="admin",telemetry=telemetry,client_timezone=valid_timezone(request.headers.get(HEADER)))
            turn=str(uuid4())
            result=await execute_once(agent.ainvoke({"messages":[{"role":"user","content":prompt,"id":turn}]},
                config={"recursion_limit":160,"callbacks":[telemetry],"metadata":{"surface":"admin"}}),timeout_seconds=85)
            report=summarize_agent_result(exact_turn_state(result,turn_id=turn,prompt=prompt,require_answer=True))
            # No fabricated evidence references. UI links come only from tool reads.
            sources=list({(s["route"],s["label"]):s for s in ctx.sources}.values())
            result={"answer":report["answer"],"status":report["status"],"sources":sources,
                    "request_id":rid,"admin_reads":ctx.reads,
                    "observed_tools":report.get("successful_tools",[]),
                    "note":"Analysis of bounded recorded data, not a verified external action."}
            from admin_records import archive
            result["archived"]=await archive(actor,question,result)
            return result
        finally:
            log.info("Admin investigation actor=%s request=%s reads=%s",actor,rid,ctx.reads)
            origin_context.reset(origin)
            ADMIN_READ_CONTEXT.reset(token)

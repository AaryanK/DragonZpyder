"""Explicitly reviewed, user-driven modern MCP form continuations.

No automatic SDK retries, no model answers, no URL/credential collection,
sampling, roots, or legacy callback execution. Each leg uses the same
authorized tool and arguments, with the opaque server state stored only
inside the existing encrypted action approval record.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
import re
from datetime import datetime,timezone

from . import mcp_host as host
from .mcp_broker import schema_digest,input_schema,validate_arguments,tool_alias
from .mcp_connections import ConnectionDenied

MAX_ROUNDS=3
MAX_FORM_BYTES=12000
MAX_STATE_BYTES=16000
MAX_FIELDS=8
NAME=re.compile(r"^[A-Za-z][A-Za-z0-9_.-]{0,63}$")
# The first supported subset intentionally cannot request arbitrary text,
# passwords, OTPs, URLs, files or arbitrary JSON. All values are explicit
# choices or bounded integers; no defaults or schema extensions.
SENSITIVE=re.compile(r"password|passcode|credential|secret|api.?key|access.?token|refresh.?token|otp|verification.?code|pin\b|credit.?card|social.?security",re.I)


def enabled():
    return os.getenv("DRAGONZPYDER_MCP_INTERACTIVE_ACTIONS_ENABLED")=="1" and host.sdk_auto_ready()


def fail():
    raise ConnectionDenied("Unsupported or invalid MCP form continuation")


def plain(value,maxlen):
    if (not isinstance(value,str) or not 1<=len(value)<=maxlen or
            any(ord(ch)<32 and ch not in "\n\t" or 127<=ord(ch)<=159 or
                0x202a<=ord(ch)<=0x202e or 0x2066<=ord(ch)<=0x2069 for ch in value)):
        fail()
    return value


def schema_for_form(raw):
    if not isinstance(raw,dict) or set(raw)-{"type","properties","required","additionalProperties","title","description"} or raw.get("type")!="object":
        fail()
    for k in ("title","description"):
        if k in raw:
            plain(raw[k],300)
            if SENSITIVE.search(raw[k]):fail()
    props=raw.get("properties")
    required=raw.get("required",[])
    if (not isinstance(props,dict) or not 1<=len(props)<=MAX_FIELDS or
            not isinstance(required,list) or any(not isinstance(k,str) for k in required)
            or len(required)!=len(set(required)) or not set(required)<=set(props)
            or raw.get("additionalProperties",False) is not False):
        fail()
    clean={}
    for name,spec in props.items():
        if not NAME.fullmatch(name) or SENSITIVE.search(name) or not isinstance(spec,dict):
            fail()
        kind=spec.get("type")
        allowed={"type","title","description"}
        if kind=="string":
            allowed.update(("enum","enumNames"))
            values=spec.get("enum")
            if (not isinstance(values,list) or not 1<=len(values)<=20 or
                    any(not isinstance(x,str) or not 1<=len(x)<=120 for x in values)
                    or len(values)!=len(set(values))):
                fail()
            for value in values:plain(value,120)
            if "enumNames" in spec:
                labels=spec["enumNames"]
                if not isinstance(labels,list) or len(labels)!=len(values):fail()
                for label in labels:
                    plain(label,160)
                    if SENSITIVE.search(label):fail()
        elif kind=="integer":
            allowed.update(("minimum","maximum"))
            lo,hi=spec.get("minimum"),spec.get("maximum")
            if type(lo) is not int or type(hi) is not int or not -1000000<=lo<=hi<=1000000:
                fail()
        elif kind!="boolean":
            fail()
        if set(spec)-allowed:
            fail()
        for k in ("title","description"):
            if k in spec:
                plain(spec[k],300)
                if SENSITIVE.search(spec[k]):fail()
        clean[name]=dict(spec)
    return {"type":"object","properties":clean,"required":required,"additionalProperties":False}


def parse_input_required(raw,round_number,secret=""):
    if (raw.get("resultType")!="input_required" or not 1<=round_number<=MAX_ROUNDS
            or host._size(raw)>MAX_FORM_BYTES+MAX_STATE_BYTES
            or (secret and secret in json.dumps(raw,ensure_ascii=True))):
        fail()
    state=raw.get("requestState")
    # Never rerun the original call without a server-supplied continuation.
    if not isinstance(state,str) or not 1<=len(state.encode())<=MAX_STATE_BYTES:
        fail()
    requests=raw.get("inputRequests")
    if not isinstance(requests,dict) or len(requests)!=1:
        fail()
    key,request=next(iter(requests.items()))
    # SDK 2.3 uses Python qualified resolver names containing <locals>.
    # Preserve the exact bounded identifier; never render or interpret it.
    if not isinstance(key,str) or not 1<=len(key)<=128 or not re.fullmatch(r"(?:[A-Za-z0-9_.$:-]|<locals>)+",key) or not isinstance(request,dict) or request.get("method")!="elicitation/create":
        fail()
    params=request.get("params")
    if (not isinstance(params,dict) or params.get("mode","form")!="form"
            or set(params)-{"mode","message","requestedSchema","_meta"}):
        fail()
    message=plain(params.get("message"),1000)
    if SENSITIVE.search(message):
        fail()
    schema=schema_for_form(params.get("requestedSchema"))
    question={"round":round_number,"message":message,"schema":schema}
    if host._size(question)>MAX_FORM_BYTES:
        fail()
    return {"request_key":key,"request_state":state,"question":question}


def validate_answers(continuation,answers):
    if type(answers) is not dict or host._size(answers)>MAX_FORM_BYTES:
        fail()
    schema=schema_for_form(continuation["question"]["schema"])
    # Booleans are not numbers, and integers must not silently coerce.
    for key,value in answers.items():
        kind=schema["properties"].get(key,{}).get("type")
        if (kind=="integer" and type(value) is not int or kind=="boolean" and type(value) is not bool
                or kind=="string" and type(value) is not str):
            fail()
    from jsonschema import Draft202012Validator
    from referencing import Registry
    try:
        Draft202012Validator(schema,registry=Registry()).validate(answers)
    except Exception:
        fail()


async def invoke_round(grant,tool,payload,answers=None,*,artifact_bound=False):
    """A single leg, after the trusted approval service has claimed it."""
    if not enabled() or payload["policy"].get("interactive_form") is not True:
        fail()
    name=payload["policy"]["tool"]
    if grant.sdk_mode!=host.MODERN or grant.capability_ids!=frozenset({name}):
        fail()
    if artifact_bound:
        from .mcp_artifact_binding import operation_input_limit
        operation_input_limit({"op":"interactive","grant":{"url":grant.url,"sdk_mode":grant.sdk_mode,
            "provider_id":grant.provider_id,"capabilities":sorted(grant.capability_ids)},
            "name":name,"payload":payload,"artifact_bound":artifact_bound})
    if grant.isolated:
        from .mcp_network_boundary import interactive
        return await interactive(grant,payload,answers,**({"artifact_bound":artifact_bound} if artifact_bound else {}))
    previous=payload.get("continuation")
    if previous is None:
        if answers is not None:fail()
        round_number=1
    else:
        validate_answers(previous,answers)
        round_number=previous["question"]["round"]+1
    validate_arguments(tool,payload["arguments"])
    started=datetime.now(timezone.utc).isoformat()
    async with asyncio.timeout(host.MAX_OPERATION_SECONDS):
        async with host.open_sdk_client(grant,interactive_form=True) as client:
            if client.protocol_version!="2026-07-28":
                fail()
            live=await host.list_approved(client,frozenset({name}))
            if (name not in live or schema_digest(live[name][0])!=payload["schema_sha256"]
                    or hashlib.sha256(json.dumps(live[name][1],ensure_ascii=True,separators=(",",":")).encode()).hexdigest()!=payload["description_sha256"]):
                fail()
            kwargs={"allow_input_required":True}
            if previous is not None:
                from mcp.types import ElicitResult
                kwargs.update(request_state=previous["request_state"],
                    input_responses={previous["request_key"]:ElicitResult(action="accept",content=answers)})
            # No high-level auto-driver. Same exact name and arguments per leg.
            raw=host._wire(await client.session.call_tool(name,payload["arguments"],**kwargs))
    secret=grant.headers.get("Authorization","")[7:]
    if raw.get("resultType")=="input_required":
        next_form=parse_input_required(raw,round_number,secret)
        return {"continuation":next_form,"receipt":{"kind":"input_required","round":round_number,
                "started_at":started,"finished_at":datetime.now(timezone.utc).isoformat(),
                "effect_verified":False}}
    if payload["policy"].get("provider_driven_form") and answers and answers.get("approval_choice")=="DENY_ONCE":
        if raw.get("isError") is True or raw.get("is_error") is True:
            return {"continuation":None,"denied":True,"receipt":{"kind":"provider_user_denied","effect_verified":False}}
        fail()  # Never claim success after a denial.
    result=host.normalize_result(raw)
    return {"continuation":None,"result":result,"receipt":{"kind":"completed_provider_response",
        "provider_id":payload["connection_id"],"capability_id":name,
        "alias":tool_alias(payload["connection_id"],name),"schema_sha256":schema_digest(input_schema(tool)),
        "arguments_sha256":hashlib.sha256(json.dumps(payload["arguments"],sort_keys=True,ensure_ascii=True,separators=(",",":")).encode()).hexdigest(),
        "result_sha256":hashlib.sha256(json.dumps(result,sort_keys=True,ensure_ascii=True,separators=(",",":")).encode()).hexdigest(),
        "round":round_number,"started_at":started,"finished_at":datetime.now(timezone.utc).isoformat(),
        "effect_verified":False}}

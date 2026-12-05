"""Trusted event descriptors, shared by publishers and workflow discovery.

Register descriptors only for implemented, reviewed publishers. No credentials,
message bodies, filenames, raw URLs or user-generated event types are admitted.
"""
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

@dataclass(frozen=True)
class EventSpec:
    source: str
    description: str
    fields: dict[str, str]

EVENTS = {
    "mcp.resource.changed": EventSpec("mcp","An explicitly watched MCP resource changed between successful observations",{"watch_id":"string","revision":"integer"}),
    "external.webhook.received": EventSpec("external","A registered authenticated external source delivered a new signal",{"source_id":"string","event_name":"string"}),
    "library.file.uploaded": EventSpec("library","A new authenticated Library upload is ready",{"content_type":"string","size":"integer","pdf_header":"boolean"}),
    "library.file.generated": EventSpec("library","A generated artifact passed publication integrity checks",{"content_type":"string","size":"integer"}),
    "library.file.deleted": EventSpec("library","A Library file was deleted",{}),
    "user.session.surface.ui.changed": EventSpec("appearance","The authenticated owner committed a changed account appearance revision",{"revision":"integer"}),
    "memory.created": EventSpec("memory","A new consented memory record was saved",{}),
    "memory.deleted": EventSpec("memory","A memory record was deleted",{}),
    "chat.request.completed": EventSpec("chat","A foreground chat request completed with a committed receipt, excluding workflow controls",{}),
    "workflow.completed": EventSpec("workflows","All required workflow phases committed their receipts",{}),
    "workflow.failed": EventSpec("workflows","A workflow reached a blocked or uncertain terminal state",{"state":"string"}),
}

class EventFilter(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True)
    field: str=Field(min_length=1,max_length=40)
    op: Literal["eq","ne","lt","lte","gt","gte"]
    value: str|int|bool

def _valid(value,kind):
    return ((kind=="string" and type(value) is str and 0<len(value)<=200)
            or (kind=="integer" and type(value) is int and 0<=value<=2**53-1)
            or (kind=="boolean" and type(value) is bool))

def describe(event_type):
    spec=EVENTS.get(event_type)
    if spec is None:
        raise ValueError("Unknown or unavailable event source")
    return {"type":event_type,"source":spec.source,"description":spec.description,"fields":dict(spec.fields),
            "operators":{"string":["eq","ne"],"boolean":["eq","ne"],"integer":["eq","ne","lt","lte","gt","gte"]},
            "delivery":"one_shot","scope":"authenticated_owner"}

def discover(query=""):
    terms=query.lower().split()[:8]
    return [describe(k) for k,s in EVENTS.items() if k not in ("external.webhook.received","mcp.resource.changed") and (not terms or any(t in (k+" "+s.description).lower() for t in terms))]

def validate_data(event_type,data):
    spec=EVENTS.get(event_type)
    if spec is None or type(data) is not dict or set(data)!=set(spec.fields):
        raise ValueError("Event schema mismatch")
    if not all(_valid(data[k],kind) for k,kind in spec.fields.items()):
        raise ValueError("Event field type mismatch")
    return data

def validate_filters(event_type,filters):
    spec=EVENTS.get(event_type)
    if spec is None or len(filters)>8:
        raise ValueError("Unsupported event or filter count")
    out=[]
    for raw in filters:
        f=EventFilter.model_validate(raw)
        kind=spec.fields.get(f.field)
        if not _valid(f.value,kind) or (kind!="integer" and f.op not in ("eq","ne")):
            raise ValueError("Unsupported event filter")
        out.append(f.model_dump())
    return out

def matches(event_type,data,filters):
    validate_data(event_type,data)
    for f in validate_filters(event_type,filters):
        a,b=data[f["field"]],f["value"]
        op=f["op"]
        if op=="eq": ok=a==b
        elif op=="ne": ok=a!=b
        elif op=="lt": ok=a<b
        elif op=="lte": ok=a<=b
        elif op=="gt": ok=a>b
        else: ok=a>=b
        if not ok:
            return False
    return True

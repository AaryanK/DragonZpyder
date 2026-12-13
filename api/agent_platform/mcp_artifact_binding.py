"""Reviewed artifact-reference adapters for binary MCP arguments.

Only trusted action preparation and dispatch use these helpers. The model and
approval ledger carry IDs and immutable metadata; file bytes never enter
inference. The wire validators also run on the isolated execution host.
"""
from __future__ import annotations

import base64
from copy import deepcopy
from urllib.parse import urlsplit
import hashlib
import json
from uuid import UUID

MAX_ARTIFACT_BYTES = 10 * 1024 * 1024
MAX_ARTIFACT_WIRE_BYTES = 15 * 1024 * 1024
MAX_ARTIFACT_COUNT = 10
GMAIL_ENDPOINT = "https://gmailmcp.googleapis.com/mcp/v1"

# Reviewed against the official send_message contract. Add further providers
# by registering an explicit reviewed adapter, not inferring binary schemas.
ADAPTERS = {(GMAIL_ENDPOINT, "send_message"): "gmail_attachment_v1"}


def artifact_form_allowed(policy):
    if not policy.get("interactive_form"):
        return True
    # The reviewed Google stateless form path can retain exact binary
    # arguments across explicit user-approved legs. No app/legacy callbacks.
    from .google_workspace_mcp import is_google_workspace
    return (policy.get("provider_driven_form") is True and not policy.get("provider_read")
            and is_google_workspace(policy.get("provider"),policy.get("issuer"),policy.get("endpoint")))


def adapter_for_policy(policy):
    if (policy.get("provider") != "googlegmail" or policy.get("mode") != "sdk_auto"
            or not artifact_form_allowed(policy) or policy.get("app_view")):
        return None
    return ADAPTERS.get((policy.get("endpoint"), policy.get("tool")))


def _base_arguments(arguments):
    if (type(arguments) is not dict or "attachments" in arguments or "draftId" in arguments
            or len(json.dumps(arguments, ensure_ascii=True, allow_nan=False).encode()) > 16000):
        raise ValueError("Use artifact references for a new message, not inline attachments or a draft ID")


def _file_ids(ids):
    if (type(ids) is not list or not 1 <= len(ids) <= MAX_ARTIFACT_COUNT
            or not all(isinstance(v, str) for v in ids)):
        raise ValueError("Invalid artifact references")
    parsed = [UUID(v) for v in ids]
    if any(str(v) != raw for v, raw in zip(parsed, ids)) or len(set(parsed)) != len(parsed):
        raise ValueError("Artifact references must be unique canonical IDs")
    return parsed


async def prepare_binding(policy, arguments, ids, *, owner, run_id, selected_ids, db_factory, conversation_id=None):
    adapter = adapter_for_policy(policy)
    if adapter is None:
        raise PermissionError("No reviewed binary adapter for this action")
    _base_arguments(arguments)
    parsed = _file_ids(ids)
    from . import artifacts
    async with db_factory() as db:
        for fid in parsed:
            await artifacts.require_run_artifact(db, owner=owner, file_id=fid,
                selected_ids=selected_ids, run_id=run_id,
                **({"conversation_id":conversation_id} if conversation_id is not None else {}))
        rows = await artifacts.describe(db, owner=owner, ids=parsed)
    if sum(row["size"] for row in rows) > MAX_ARTIFACT_BYTES:
        raise ValueError("Combined attachments exceed artifact transport bound")
    return {"adapter":adapter,"files":[{key:row[key] for key in
            ("id","filename","content_type","size","sha256")} for row in rows]}


def preview_arguments(arguments, binding):
    if binding.get("adapter")=="schema_paths_v1":
        result=deepcopy(arguments)
        for row in binding["files"]:
            _replace_at(result,row["path"],{k:row[k] for k in ("id","filename","content_type","size","sha256","encoding")},require_null=True)
        return result
    return {**arguments, "attachments":[{"artifact_id":row["id"],"filename":row["filename"],
        "mimeType":row["content_type"],"size":row["size"],"sha256":row["sha256"]}
        for row in binding["files"]]}


def schema_preview(arguments, binding):
    return {**arguments, "attachments":[{"filename":row["filename"],
        "mimeType":row["content_type"],"content":"AA=="} for row in binding["files"]]}


async def materialize_binding(policy, arguments, binding, *, owner, db_factory):
    if binding.get("adapter")=="schema_paths_v1":
        return await materialize_schema_binding(policy,arguments,binding,owner=owner,db_factory=db_factory)
    if binding.get("adapter") != adapter_for_policy(policy) or not binding.get("adapter"):
        raise PermissionError("Artifact adapter changed")
    _base_arguments(arguments)
    files = binding["files"]
    _file_ids([row["id"] for row in files])
    from . import artifacts
    attachments = []
    total = 0
    async with db_factory() as db:
        for row in files:
            info, data = await artifacts.get(db, owner=owner, file_id=UUID(row["id"]))
            if (any(info[key] != row[key] for key in
                    ("id","filename","content_type","size","sha256"))
                    or len(data) != row["size"] or hashlib.sha256(data).hexdigest() != row["sha256"]):
                raise PermissionError("Approved artifact changed or is unavailable")
            total += len(data)
            if total > MAX_ARTIFACT_BYTES:
                raise ValueError("Combined attachments exceed artifact transport bound")
            attachments.append({"filename":row["filename"],"mimeType":row["content_type"],
                                "content":base64.b64encode(data).decode("ascii")})
    result = {**arguments,"attachments":attachments}
    validate_wire_artifacts(policy["endpoint"],policy["tool"],result)
    return result


def validate_wire_artifacts(endpoint, capability, arguments, artifact_bound=True):
    if type(artifact_bound) is list:
        return validate_schema_wire(endpoint,capability,arguments,artifact_bound)
    if artifact_bound is not True:
        raise ValueError("Invalid artifact transport descriptor")
    if (endpoint, capability) not in ADAPTERS or type(arguments) is not dict:
        raise PermissionError("Binary destination not reviewed")
    _base_arguments({key:value for key,value in arguments.items() if key!="attachments"})
    attachments = arguments.get("attachments")
    if type(attachments) is not list or not 1 <= len(attachments) <= MAX_ARTIFACT_COUNT:
        raise ValueError("Invalid binary attachments")
    total = 0
    for item in attachments:
        if (type(item) is not dict or set(item) != {"filename","mimeType","content"}
                or not all(isinstance(item[key],str) for key in item)
                or not 1 <= len(item["filename"]) <= 255 or not 1 <= len(item["mimeType"]) <= 128
                or len(item["content"]) > 4 * ((MAX_ARTIFACT_BYTES + 2) // 3)):
            raise ValueError("Invalid binary attachment")
        data = base64.b64decode(item["content"],validate=True)
        total += len(data)
        if not data or total > MAX_ARTIFACT_BYTES:
            raise ValueError("Combined attachments exceed artifact transport bound")


def operation_input_limit(operation, ordinary_limit=128000):
    if type(operation) is not dict:
        raise ValueError("Invalid MCP operation")
    if "artifact_bound" not in operation:
        return ordinary_limit
    grant = operation.get("grant", {})
    kind=operation.get("op")
    name=operation.get("name")
    arguments=operation.get("arguments")
    if kind=="interactive":
        payload=operation.get("payload")
        policy=payload.get("policy",{}) if isinstance(payload,dict) else {}
        if (policy.get("interactive_form") is not True or not artifact_form_allowed(policy)
                or policy.get("app_view") or policy.get("mode")!="sdk_auto"
                or policy.get("tool")!=name or policy.get("endpoint")!=grant.get("url")
                or payload.get("connection_id")!=grant.get("provider_id")
                or grant.get("capabilities")!=[name] or "artifact_binding" in payload):
            raise PermissionError("Invalid binary MCP interactive operation")
        arguments=payload.get("arguments")
    if (kind not in ("invoke","interactive")
            or operation.get("audience","model") != "model" or grant.get("sdk_mode") != "sdk_auto"
            or name not in grant.get("capabilities", ())):
        raise PermissionError("Invalid binary MCP operation")
    validate_wire_artifacts(grant.get("url"),name,arguments,operation["artifact_bound"])
    return MAX_ARTIFACT_WIRE_BYTES


# Generic adapter: caller describes an exact JSON argument location and
# encoding. A trusted action policy, live schema and pinned artifact scope
# authorize it; no provider names or field-name heuristics are needed.
def schema_binding_allowed(policy):
    return (policy.get("mode")=="sdk_auto" and artifact_form_allowed(policy)
            and not policy.get("provider_read") and not policy.get("app_view"))


def _validate_path(path):
    if (type(path) is not list or not 1<=len(path)<=16
            or not all((type(p) is str and 0<len(p)<=256) or
                       (type(p) is int and 0<=p<=10000) for p in path)):
        raise ValueError("Invalid artifact argument path")


def _replace_at(arguments,path,value,*,require_null=False):
    _validate_path(path)
    node=arguments
    for key in path[:-1]:
        if not ((type(node) is dict and type(key) is str) or
                (type(node) is list and type(key) is int)):
            raise ValueError("Artifact path must address an existing JSON field")
        node=node[key]
    key=path[-1]
    if not ((type(node) is dict and type(key) is str) or
            (type(node) is list and type(key) is int)):
        raise ValueError("Artifact path must address an existing JSON field")
    previous=node[key]
    if require_null and previous is not None:
        raise ValueError("Artifact target must be an explicit null placeholder")
    node[key]=value
    return previous


def _validate_specs(specs, *, with_id=False):
    if type(specs) is not list or not 1<=len(specs)<=MAX_ARTIFACT_COUNT:
        raise ValueError("Invalid artifact binding list")
    expected={"path","encoding"} | ({"file_id"} if with_id else set())
    paths=[]
    for spec in specs:
        if type(spec) is not dict or set(spec)!=expected or spec["encoding"] not in ("base64","utf8"):
            raise ValueError("Invalid artifact binding descriptor")
        _validate_path(spec["path"])
        path=tuple(spec["path"])
        if any(path[:len(p)]==p or p[:len(path)]==path for p in paths):
            raise ValueError("Duplicate or overlapping artifact paths")
        paths.append(path)
        if with_id:
            _file_ids([spec["file_id"]])


async def prepare_schema_binding(policy,arguments,specs,*,owner,run_id,selected_ids,db_factory,conversation_id=None):
    if not schema_binding_allowed(policy) or type(arguments) is not dict:
        raise PermissionError("Artifact binding outside authorized MCP action")
    if len(json.dumps(arguments,ensure_ascii=True,allow_nan=False).encode())>16000:
        raise ValueError("Ordinary MCP arguments exceed bound")
    _validate_specs(specs,with_id=True)
    preview=deepcopy(arguments)
    ids=[UUID(s["file_id"]) for s in specs]
    from . import artifacts
    async with db_factory() as db:
        for fid in dict.fromkeys(ids):
            await artifacts.require_run_artifact(db,owner=owner,file_id=fid,
                selected_ids=selected_ids,run_id=run_id,
                **({"conversation_id":conversation_id} if conversation_id is not None else {}))
        rows=await artifacts.describe(db,owner=owner,ids=list(dict.fromkeys(ids)))
    by_id={row["id"]:row for row in rows}
    files=[]
    for spec in specs:
        _replace_at(preview,spec["path"],"reference",require_null=True)
        row=by_id[spec["file_id"]]
        files.append({**{k:row[k] for k in ("id","filename","content_type","size","sha256")},
                      "path":spec["path"],"encoding":spec["encoding"]})
    if sum(row["size"] for row in files)>MAX_ARTIFACT_BYTES:
        raise ValueError("Combined artifact content exceeds transport bound")
    return {"adapter":"schema_paths_v1","files":files}


def wire_binding(binding):
    if binding.get("adapter")=="schema_paths_v1":
        return [{k:row[k] for k in ("path","encoding")} for row in binding["files"]]
    return True


async def materialize_schema_binding(policy,arguments,binding,*,owner,db_factory):
    if not schema_binding_allowed(policy):
        raise PermissionError("Artifact binding outside authorized MCP action")
    files=binding["files"]
    specs=wire_binding(binding)
    _validate_specs(specs)
    result=deepcopy(arguments)
    from . import artifacts
    total=0
    async with db_factory() as db:
        for row in files:
            fid=_file_ids([row["id"]])[0]
            info,data=await artifacts.get(db,owner=owner,file_id=fid)
            if (any(info[k]!=row[k] for k in ("id","filename","content_type","size","sha256"))
                    or len(data)!=row["size"] or hashlib.sha256(data).hexdigest()!=row["sha256"]):
                raise PermissionError("Approved artifact changed or is unavailable")
            total+=len(data)
            if total>MAX_ARTIFACT_BYTES:
                raise ValueError("Combined artifact content exceeds transport bound")
            value=base64.b64encode(data).decode("ascii") if row["encoding"]=="base64" else data.decode("utf-8")
            _replace_at(result,row["path"],value,require_null=True)
    validate_schema_wire(policy["endpoint"],policy["tool"],result,specs)
    return result


def validate_schema_wire(endpoint,capability,arguments,specs):
    # Actual endpoint authorization is still enforced by the existing signed
    # grant, reviewed host registry, SDK and egress boundary.
    url=urlsplit(endpoint or "")
    if (url.scheme!="https" or not url.hostname or url.username or url.password
            or not isinstance(capability,str) or not capability or type(arguments) is not dict):
        raise PermissionError("Invalid artifact destination")
    _validate_specs(specs)
    remaining=deepcopy(arguments)
    total=0
    for spec in specs:
        value=_replace_at(remaining,spec["path"],None)
        if not isinstance(value,str) or not value:
            raise ValueError("Artifact content must be a nonempty string")
        if spec["encoding"]=="base64":
            if len(value)>4*((MAX_ARTIFACT_BYTES+2)//3):
                raise ValueError("Artifact exceeds transport bound")
            raw=base64.b64decode(value,validate=True)
        else:
            raw=value.encode("utf-8")
        total+=len(raw)
        if not raw or total>MAX_ARTIFACT_BYTES:
            raise ValueError("Combined artifact content exceeds transport bound")
    if len(json.dumps(remaining,ensure_ascii=True,allow_nan=False).encode())>16000:
        raise ValueError("Ordinary MCP arguments exceed bound")
    if len(json.dumps(arguments,ensure_ascii=True,allow_nan=False).encode())>MAX_ARTIFACT_WIRE_BYTES:
        raise ValueError("Artifact wire payload exceeds bound")


def redact_artifact_echo(value,arguments,bound):
    """Remove exact large source payloads echoed by a provider before model output."""
    if bound is True:
        specs=[{"path":["attachments",i,"content"],"encoding":"base64"}
               for i in range(len(arguments["attachments"]))]
    else:
        specs=bound
    payloads=[]
    for spec in specs:
        node=arguments
        for key in spec["path"]:
            node=node[key]
        if isinstance(node,str) and len(node)>=128:
            payloads.append(node)
    def visit(node):
        if isinstance(node,str):
            for raw in payloads:
                node=node.replace(raw,"[artifact content omitted]")
            return node
        if isinstance(node,list):
            return [visit(v) for v in node]
        if isinstance(node,dict):
            return {visit(k):visit(v) for k,v in node.items()}
        return node
    return visit(value)

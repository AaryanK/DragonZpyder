"""Reviewed artifact-reference adapters for binary MCP arguments.

Only trusted action preparation and dispatch use these helpers. The model and
approval ledger carry IDs and immutable metadata; file bytes never enter
inference. The wire validators also run on the isolated execution host.
"""
from __future__ import annotations

import base64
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


def adapter_for_policy(policy):
    if (policy.get("provider") != "googlegmail" or policy.get("mode") != "sdk_auto"
            or policy.get("interactive_form") or policy.get("app_view")):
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


async def prepare_binding(policy, arguments, ids, *, owner, run_id, selected_ids, db_factory):
    adapter = adapter_for_policy(policy)
    if adapter is None:
        raise PermissionError("No reviewed binary adapter for this action")
    _base_arguments(arguments)
    parsed = _file_ids(ids)
    from . import artifacts
    async with db_factory() as db:
        for fid in parsed:
            await artifacts.require_run_artifact(db, owner=owner, file_id=fid,
                selected_ids=selected_ids, run_id=run_id)
        rows = await artifacts.describe(db, owner=owner, ids=parsed)
    if sum(row["size"] for row in rows) > MAX_ARTIFACT_BYTES:
        raise ValueError("Combined attachments exceed artifact transport bound")
    return {"adapter":adapter,"files":[{key:row[key] for key in
            ("id","filename","content_type","size","sha256")} for row in rows]}


def preview_arguments(arguments, binding):
    return {**arguments, "attachments":[{"artifact_id":row["id"],"filename":row["filename"],
        "mimeType":row["content_type"],"size":row["size"],"sha256":row["sha256"]}
        for row in binding["files"]]}


def schema_preview(arguments, binding):
    return {**arguments, "attachments":[{"filename":row["filename"],
        "mimeType":row["content_type"],"content":"AA=="} for row in binding["files"]]}


async def materialize_binding(policy, arguments, binding, *, owner, db_factory):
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


def validate_wire_artifacts(endpoint, capability, arguments):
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
    if (operation.get("artifact_bound") is not True or operation.get("op") != "invoke"
            or operation.get("audience","model") != "model" or grant.get("sdk_mode") != "sdk_auto"
            or operation.get("name") not in grant.get("capabilities", ())):
        raise PermissionError("Invalid binary MCP operation")
    validate_wire_artifacts(grant.get("url"),operation.get("name"),operation.get("arguments"))
    return MAX_ARTIFACT_WIRE_BYTES

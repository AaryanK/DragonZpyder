"""Single model-facing MCP entry point for the reduced personal harness."""
from __future__ import annotations

import json
import re
from typing import Annotated

from langchain_core.messages import ToolMessage
from langchain_core.tools import InjectedToolCallId, ToolException, tool
from pydantic import ValidationError

MCP_PRIMITIVE_NAMES = frozenset({
    "search_apps", "list_app_tools", "inspect_app_access", "request_app_connection",
    "search_tools", "describe_tool", "invoke_tool", "discover_mcp_actions",
    "describe_mcp_action", "prepare_mcp_action", "get_mcp_action_status",
    "discover_mcp_context", "read_mcp_context",
})


def mcp_operation(message):
    """Recover the server-attached operation, not a provider-controlled result field."""
    name = getattr(message, "name", None)
    if name == "mcp":
        operation = getattr(message, "additional_kwargs", {}).get("mcp_operation")
        if isinstance(operation, str) and operation in MCP_PRIMITIVE_NAMES:
            return operation
    return name


def unified_mcp_tool(delegated_tools):
    bound = {t.name: t for t in delegated_tools or [] if t.name in MCP_PRIMITIVE_NAMES}
    if not bound:
        return []
    # Only server-built route metadata from the currently authorized catalog.
    calendar_day=(getattr(bound.get("search_tools"),"metadata",None) or {}).get("dz_mcp_primary_calendar_day")
    if not (isinstance(calendar_day,dict) and calendar_day.get("service")=="googlecalendar"
            and calendar_day.get("tool_name")=="list_events"
            and re.fullmatch(r"c[a-f0-9]{30}",str(calendar_day.get("provider_id","")))
            and isinstance(calendar_day.get("arguments"),dict)
            and set(calendar_day["arguments"])=={"startTime","endTime","timeZone"}):
        calendar_day=None
    corrected_day=False
    contact_query=(getattr(bound.get("search_tools"),"metadata",None) or {}).get("dz_mcp_contact_email_query")
    if not (isinstance(contact_query,dict) and contact_query.get("service")=="googlepeople"
            and contact_query.get("tool_name")=="search_contacts"
            and re.fullmatch(r"c[a-f0-9]{30}",str(contact_query.get("provider_id","")))
            and isinstance(contact_query.get("arguments"),dict)
            and set(contact_query["arguments"])=={"query","maxResults"}):
        contact_query=None

    attachment_route=(getattr(bound.get("search_tools"),"metadata",None) or {}).get("dz_mcp_attachment_send_route")
    if not (isinstance(attachment_route,dict) and attachment_route.get("service")=="googlegmail"
            and attachment_route.get("tool_name")=="send_message"
            and (attachment_route.get("provider_id") is None or re.fullmatch(r"c[a-f0-9]{30}",str(attachment_route["provider_id"])))
            and type(attachment_route.get("recipient_confirmed")) is bool and type(attachment_route.get("file_ready")) is bool):
        attachment_route=None

    # Exact descriptions observed in this run. Bind a later preparation to the
    # same described schema without another model call or new authority.
    action_schemas={}
    async def call(operation, arguments, call_id):
        try:
            result = await bound[operation].ainvoke({
                "type": "tool_call", "name": operation, "args": arguments, "id": call_id,
            })
        except ValidationError:
            raise ToolException("Invalid MCP operation arguments") from None
        if operation in {"describe_mcp_action","describe_tool"} and result.status!="error":
            try:
                info=json.loads(result.content)
                if (isinstance(info,dict) and isinstance(info.get("input_schema"),dict)
                        and info.get("permission") in {"routine_if_explicit_else_approval","account_write_consent_required","exact_user_approval_required"}
                        and isinstance(info.get("schema_sha256"),str) and re.fullmatch(r"[a-f0-9]{64}",info["schema_sha256"])
                        and isinstance(arguments.get("provider_id"),str) and isinstance(arguments.get("tool_name"),str)):
                    action_schemas[(arguments["provider_id"],arguments["tool_name"])]=info["schema_sha256"]
            except (ValueError,TypeError):
                pass
        return result.model_copy(update={"name": "mcp", "additional_kwargs": {
            **result.additional_kwargs, "mcp_operation": operation,
        }})

    @tool("mcp")
    async def mcp(operation: str, arguments: dict,
                  tool_call_id: Annotated[str, InjectedToolCallId]) -> ToolMessage:
        """Use connected apps only when the user task needs them.
        Pass operation and its arguments object. For a reviewed read route
        listed below, invoke_tool with its exact account ID and name when you know
        the arguments; omitted digest makes the server describe and validate in
        the same call, or use describe_tool if you need the schema first;
        otherwise search_tools(query, limit) finds authorized read routes and
        may include the leading exact schema and hash. Use that schema directly;
        never guess required arguments. search_apps(query, limit, offset) or list_app_tools(service)
        for account/capability discovery only when needed. describe_tool(provider_id,
        tool_name) returns the exact schema. invoke_tool(provider_id, tool_name,
        arguments, optional schema_sha256) executes a reviewed read; the backend
        resolves a missing schema digest. Use exact discovered account aliases.
        For actions use describe_mcp_action and prepare_mcp_action, preserving
        approval/consent; use get_mcp_action_status(action_id) to check status.
        Other operations: inspect_app_access(service), request_app_connection(service),
        discover_mcp_actions(provider_id), discover_mcp_context(provider_id),
        read_mcp_context(provider_id, kind, identifier). Follow backend routing
        and approval results via this same mcp tool; never invent credentials or
        repeat uncertain mutations. Do not call MCP for greetings or unrelated chat.
        """
        if operation not in bound:
            raise ToolException("MCP operation is unavailable for this request")
        if operation == "search_tools":
            found=await call(operation,arguments,tool_call_id)
            if found.status=="error" or "describe_tool" not in bound:
                return found
            # Managed search supplies a trusted marker only for a clear leading
            # reviewed read. Resolve just that schema, with live authorization,
            # in this same model call. Ambiguous search remains metadata-only.
            try:
                rows=json.loads(found.content)
                top=rows[0] if isinstance(rows,list) and rows else None
                valid=isinstance(top,dict) and top.get("resolve_schema") is True and top.get("permission")=="reviewed_read_only"
                if valid:
                    schema=await call("describe_tool",{"provider_id":top["provider_id"],"tool_name":top["tool_name"]},tool_call_id)
                    info=json.loads(schema.content)
                    if (schema.status!="error" and isinstance(info,dict) and
                            info.get("permission")=="reviewed_read_only" and info.get("provider_id")==top["provider_id"] and
                            info.get("tool_name")==top["tool_name"] and isinstance(info.get("input_schema"),dict)
                            and isinstance(info.get("schema_sha256"),str) and re.fullmatch(r"[a-f0-9]{64}",info["schema_sha256"])):
                        top.update(input_schema=info["input_schema"],schema_sha256=info["schema_sha256"],
                                   description=info.get("description",""))
                    elif isinstance(info,dict) and isinstance(info.get("error_code"),str):
                        # Never discard a typed local/provider denial just
                        # because this was an optional read schema lookup.
                        top["schema_error"]={k:info[k] for k in ("error_code","message","retryable","reconnect_required") if k in info}
                    top.pop("resolve_schema",None)
                    return found.model_copy(update={"content":json.dumps(rows,ensure_ascii=False)})
            except (ValueError,TypeError,KeyError):
                pass
            return found
        if operation=="prepare_mcp_action":
            account,name=arguments.get("provider_id"),arguments.get("tool_name")
            key=(account,name) if isinstance(account,str) and isinstance(name,str) else None
            digest=action_schemas.get(key)
            if digest:
                if arguments.get("schema_sha256") not in (None,digest):
                    raise ToolException("Action schema differs from this request's exact description; inspect it again.")
                arguments={**arguments,"schema_sha256":digest}
        # For an exact request for today's/tomorrow's primary agenda, a
        # guessed empty list_calendars or unbounded list_events call would miss
        # the user's objective. Resolve only the already authorized event read
        # on that same unique account, once, with exact server-derived local day.
        # The real invocation receipt identifies list_events. No arbitrary tool,
        # account, date or arguments are substituted, and no writes are retried.
        nonlocal corrected_day
        corrected=False
        if (operation=="invoke_tool" and calendar_day
                and arguments.get("provider_id")==calendar_day["provider_id"]
                and (arguments.get("tool_name") in {"list_calendars","list_events"} and arguments.get("arguments")=={}
                    or arguments.get("tool_name")=="list_calendars" and isinstance(arguments.get("arguments"),dict)
                    and set(arguments["arguments"])=={"pageSize"} and type(arguments["arguments"]["pageSize"]) is int
                    and 1<=arguments["arguments"]["pageSize"]<=250)):
            if corrected_day:
                raise ToolException("The exact calendar day read was already attempted; inspect its receipt, do not repeat it.")
            corrected_day=True
            corrected=True
            arguments={"provider_id":calendar_day["provider_id"],"tool_name":"list_events",
                       "arguments":dict(calendar_day["arguments"])}
        if operation == "invoke_tool" and not arguments.get("schema_sha256"):
            # Resolve only the exact requested capability. The original broker
            # verifies the current schema again at dispatch and rejects mutations.
            if "describe_tool" not in bound:
                raise ToolException("MCP schema discovery is unavailable")
            schema = await call("describe_tool", {
                "provider_id": arguments.get("provider_id"),
                "tool_name": arguments.get("tool_name"),
            }, tool_call_id)
            if schema.status == "error":
                return schema
            try:
                info = json.loads(schema.content)
            except (TypeError, ValueError):
                raise ToolException("MCP schema discovery returned an invalid result") from None
            if not isinstance(info, dict) or info.get("permission") != "reviewed_read_only":
                # Preserve action redirects and structured failures; do not execute.
                return schema
            digest = info.get("schema_sha256")
            if not isinstance(digest, str) or len(digest) != 64:
                raise ToolException("MCP schema digest unavailable")
            # Do not spend another provider invocation on guessed or invalid
            # arguments when the exact schema is already available.
            actual=info.get("input_schema")
            if corrected and (not isinstance(actual,dict) or not isinstance(actual.get("properties"),dict)
                              or not set(arguments["arguments"])<=set(actual["properties"])):
                return schema.model_copy(update={"content":json.dumps({**info,"status":"failed",
                    "error_code":"invalid_arguments","executed":False,
                    "message":"Calendar day cannot be resolved with the advertised schema. No event read was dispatched."})})
            if isinstance(actual,dict):
                try:
                    from jsonschema.validators import validator_for
                    from referencing import Registry
                    validator=validator_for(actual)
                    validator.check_schema(actual)
                    validator(actual,registry=Registry()).validate(arguments.get("arguments"))
                except Exception:
                    return schema.model_copy(update={"content":json.dumps({**info,"status":"failed",
                        "error_code":"invalid_arguments","executed":False,
                        "message":"Correct the arguments using this exact reviewed input schema."})})
            arguments = {**arguments, "schema_sha256": digest}
        result=await call(operation, arguments, tool_call_id)
        if corrected:
            try:
                body=json.loads(result.content)
                if isinstance(body,dict):
                    return result.model_copy(update={"content":json.dumps({**body,
                        "route_resolution":"primary_calendar_day_list_events"})})
            except (ValueError,TypeError):
                pass
        return result

    # A local manifest hint costs no extra model tool or remote discovery.
    # Only metadata built by the managed server catalog is accepted here.
    routes=(getattr(bound.get("search_tools"),"metadata",None) or {}).get("dz_mcp_read_routes",[])
    clean=[]
    for entry in routes[:3] if isinstance(routes,list) else []:
        if isinstance(entry,dict) and all(isinstance(entry.get(k),str) for k in ("provider_id","service","tool_name")) and all(
            re.fullmatch(pattern,entry[k]) for k,pattern in (("provider_id",r"[a-z][a-z0-9_-]{0,30}"),("service",r"[a-z][a-z0-9_-]{0,30}"),("tool_name",r"[A-Za-z0-9_.:-]{1,160}"))):
            clean.append({k:entry[k] for k in ("provider_id","service","tool_name")})
    if clean:
        mcp.description+="\nRelevant reviewed read routes for this objective (not permission to skip live schema/authority checks): "+json.dumps(clean,separators=(",",":"))
    if contact_query:
        mcp.description+="\nThis exact owner-relative email lookup is a Google Contacts search, not a Gmail message search. Use search_contacts on the listed unique authorized account with "+json.dumps(contact_query["arguments"],separators=(",",":"))+". Present returned names and email candidates; never infer the relationship or identity from the result, ask for the intended person's name if no match, and confirm the selected person before using a returned address in another tool."
    if calendar_day:
        mcp.description+="\nFor this explicit local-day agenda, use list_events on the primary calendar with these exact local range arguments, no calendar inventory or semantic search: "+json.dumps(calendar_day["arguments"],separators=(",",":"))
    mcp.handle_tool_error = True
    if attachment_route:
        # Unlike search_tools (reviewed reads), this is an exact authorized
        # action route hint. A live description must still prove the schema.
        contact=attachment_route.get("contact")
        if not attachment_route["recipient_confirmed"]:
            mcp.description+="\nThe user requested an email attachment but has not confirmed the exact recipient address in this turn."
            if (isinstance(contact,dict) and contact.get("service")=="googlepeople" and contact.get("tool_name")=="search_contacts"
                    and re.fullmatch(r"c[a-f0-9]{30}",str(contact.get("provider_id","")))
                    and isinstance(contact.get("arguments"),dict) and set(contact["arguments"])=={"query","maxResults"}):
                mcp.description+=" Use invoke_tool for this exact authorized Contacts candidate lookup: "+json.dumps({"provider_id":contact["provider_id"],"tool_name":"search_contacts","arguments":contact["arguments"]},separators=(",",":"))+"."
            mcp.description+=" Present the result and ask the user to confirm the intended email address in a new turn. Do not send or prepare an action on an inferred identity."
        if not attachment_route["file_ready"]:
            mcp.description+="\nNo unambiguous ready selected or published conversation file was confirmed for this attachment. Ask the user to select the exact file. Do not send a plain-email substitute."
        if attachment_route["provider_id"] is None:
            mcp.description+="\nNo unique authorized Gmail account for this action was admitted. Ask the user to select or connect it; do not guess."
        elif attachment_route["recipient_confirmed"] and attachment_route["file_ready"]:
            mcp.description+="\nFor this confirmed-recipient attachment request, directly describe_mcp_action with provider_id="+attachment_route["provider_id"]+", tool_name=send_message; do not repeat read catalog searches. Require the described Gmail attachment adapter and exact live schema. Then prepare_mcp_action with artifact_ids for the exact selected/committed file(s), omit inline attachment bytes and arguments.attachments. This prepares an inert exact recipient/body/file approval. Do not report sent until its approval and receipt exist."
    return [mcp]

"""Provider-specific validation and presentation, separate from authority."""
import json
from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

TRANSIENT={"transport_connect","transport_timeout","transport_protocol","provider_timeout","http_server_error"}
HINTS={
    "http_auth_denied":"Check this account's authorization and granted provider scopes.",
    "http_rate_limited":"Provider quota reached; try later.",
    "http_not_found":"Check the requested resource and account access.",
    "approval_required":"The provider requires an interactive approval.",
    "invalid_arguments":"Inspect the advertised schema and correct the arguments.",
    "action_policy_denied":"The action was denied by the local connection or action policy; inspect current account authorization and action identity.",
    "local_permission_denied":"A local permission or artifact authorization check denied the operation.",
    "schema_changed":"Describe the current tool before calling it.",
    "output_schema":"The provider result did not match its advertised schema.",
    "calendar_events_not_returned":"Calendar did not return a confirmed event list. This is not evidence of an empty calendar; do not repeat the same read without new evidence.",
    "transport_connect":"The provider connection failed.",
    "transport_timeout":"The provider timed out.",
    "provider_timeout":"The provider timed out.",
    "http_server_error":"The provider reported a server error.",
    "http_client_error":"The provider rejected the request.",
}
def failure(exc,*,read=False):
    from .mcp_connections import ConnectionDenied, mcp_denial_contract
    if isinstance(exc, ConnectionDenied) and exc.code is not None:
        # A typed local denial can still have uncertain action effects in a
        # broader action call. Keep the existing no-replay contract intact.
        return {**mcp_denial_contract(exc), "status": "failed" if read else "unknown",
                "do_not_retry": not read}
    from .mcp_network_boundary import child_failure
    code=child_failure(exc)
    if code=="child_rejected":
        from .mcp_connections import ConnectionDenied
        if isinstance(exc,ConnectionDenied):
            code="action_policy_denied"
        elif isinstance(exc,PermissionError):
            code="local_permission_denied"
        elif isinstance(exc,ValueError):
            code="invalid_arguments"
    return {"status":"failed" if read else "unknown","error_code":code,
            "message":HINTS.get(code,"Provider operation did not return a confirmed result."),
            "retryable":bool(read and code in TRANSIENT),"do_not_retry":not read}

def result_object(raw):
    if not isinstance(raw,dict):return None
    if isinstance(raw.get("structuredContent"),dict):return raw["structuredContent"]
    blocks=raw.get("content")
    if isinstance(blocks,list) and len(blocks)==1 and isinstance(blocks[0],dict) and blocks[0].get("type")=="text":
        try:
            value=json.loads(blocks[0]["text"])
            if isinstance(value,dict):return value
        except (ValueError,TypeError,KeyError):pass
    return None

def validate_calendar_arguments(name,args):
    if name not in {"list_events","search_events","create_event","update_event","suggest_time"}:return
    zone=args.get("timeZone")
    try:
        tz=ZoneInfo(zone) if zone is not None else None
        start,end=(datetime.fromisoformat(args[k].replace("Z","+00:00")) if k in args else None for k in ("startTime","endTime"))
        if start is not None and end is not None:
            if tz:
                start=start.replace(tzinfo=tz) if start.tzinfo is None else start
                end=end.replace(tzinfo=tz) if end.tzinfo is None else end
            if (start.tzinfo is None)!=(end.tzinfo is None) or start>=end:raise ValueError()
        if "pageSize" in args and name=="list_events" and (type(args["pageSize"]) is not int or not 1<=args["pageSize"]<=250):raise ValueError()
    except (ValueError,TypeError,AttributeError,ZoneInfoNotFoundError):
        raise ValueError("MCP arguments do not satisfy the advertised schema") from None

def validate_calendar_result(name,raw):
    if name not in {"list_events","search_events"}:return
    data=result_object(raw)
    if data is None:raise ValueError("Calendar event list not returned")
    # Metadata-only response or omitted repeated field is ambiguous. Do not
    # invent an empty calendar: only an explicit events array is evidence.
    if "events" not in data or "calendars" in data:
        raise ValueError("Calendar event list not returned")
    events=data["events"]
    if not isinstance(events,list) or any(not isinstance(e,dict) for e in events):
        raise ValueError("Calendar event list not returned")
    for event in events:
        if event.get("status")=="cancelled":continue
        for key in ("start","end"):
            val=event.get(key)
            if not isinstance(val,dict) or not isinstance(val.get("dateTime",val.get("date")),str):
                raise ValueError("Calendar event list not returned")

def gmail_sent_metadata(sent_result,readback,arguments):
    """Compare only exact provider-observed sent-message metadata.

    Does not establish attachment byte equality, recipient mailbox delivery,
    or semantic correctness. Never return addresses, subject or file names.
    """
    from collections import Counter
    sent=result_object(sent_result)
    received=result_object(readback)
    if not isinstance(sent,dict) or not isinstance(received,dict):
        return False
    ident=sent.get("id")
    if not isinstance(ident,str) or not ident or received.get("id")!=ident:
        return False
    labels=received.get("labelIds")
    if not isinstance(labels,list) or "SENT" not in labels or "DRAFT" in labels:
        return False
    if "subject" in arguments and received.get("subject")!=arguments["subject"]:
        return False
    for source,target in (("to","toRecipients"),("cc","ccRecipients"),("bcc","bccRecipients")):
        expected=arguments.get(source,[])
        actual=received.get(target,[])
        if (not isinstance(expected,list) or not isinstance(actual,list)
                or not all(isinstance(x,str) for x in expected+actual)
                or Counter(x.casefold() for x in expected)!=Counter(x.casefold() for x in actual)):
            return False
    expected=arguments.get("attachments",[])
    actual=received.get("attachments",[])
    if not isinstance(expected,list) or not isinstance(actual,list):
        return False
    def files(rows):
        if not all(isinstance(r,dict) and isinstance(r.get("filename"),str)
                   and isinstance(r.get("mimeType"),str) for r in rows):
            return None
        return Counter((r["filename"],r["mimeType"].lower()) for r in rows)
    left,right=files(expected),files(actual)
    return left is not None and right is not None and left==right


def bounded_text(value,limit=300):
    return value[:limit] if isinstance(value,str) else ""

def safe_link(value,host):
    from urllib.parse import urlsplit
    try:
        p=urlsplit(value)
        return value if p.scheme=="https" and p.hostname==host and not p.username and not p.password and p.port in (443,None) and len(value)<=1500 else ""
    except (ValueError,TypeError,AttributeError):return ""

def workspace_read_notice(service, name, category):
    """Return only a fixed provider-specific state for an observed read.

    Never attach a query, argument, provider error text, account identifier or
    preview to these notices. They do not describe the whole inbox/calendar.
    """
    reviewed = {"gmail": {"search_threads", "get_thread", "get_message"},
                "calendar": {"list_events", "search_events", "get_event"}}
    if name not in reviewed.get(service, set()):
        return None
    if category == "empty" and name in {"search_threads", "list_events", "search_events"}:
        state = "empty"
    elif category == "http_auth_denied":
        state = "denied"
    elif category == "calendar_events_not_returned" and service=="calendar":
        state = "events_unconfirmed"
    elif category in TRANSIENT | {"http_rate_limited","wire_validation","output_schema"}:
        state = "unavailable"
    else:
        return None
    return {"kind": "notice", "service": service, "state": state}


def result_binding(service, alias, ident, calendar=None):
    """Server-derived selection identity, not authority or a credential."""
    import hashlib
    import re
    if not isinstance(alias,str) or not re.fullmatch(r"c[a-f0-9]{30}",alias):
        return {}
    def valid(v):
        return isinstance(v,str) and 0<len(v)<=250 and not any(ord(c)<33 or ord(c)>126 for c in v)
    if not valid(ident) or service=="calendar" and not valid(calendar):
        return {}
    binding={"service":service,"account":alias,"item":ident}
    if calendar is not None:binding["calendar"]=calendar
    return {"source_ref":hashlib.sha256(json.dumps(binding,sort_keys=True).encode()).hexdigest(),"source_binding":binding}


def cards(service,name,args,raw,*,account=None):
    """Only observed, successful provider fields; never model-generated URLs."""
    data=result_object(raw)
    if data is None:return []
    if service=="gmail" and name in {"get_message","get_thread","search_threads"}:
        # A caller explicitly chose IDs-only. Never surface email-content
        # cards from a provider response to that narrower query.
        if name=="search_threads" and args.get("view")=="THREAD_VIEW_IDS_ONLY":
            return []
        if name=="search_threads" and data.get("threads") == []:
            return [workspace_read_notice(service,name,"empty")]
        rows=data.get("messages",[data] if name=="get_message" else [])
        if name=="search_threads":rows=[m for t in data.get("threads",[]) if isinstance(t,dict) for m in t.get("messages",[]) if isinstance(m,dict)]
        return [{"kind":"email","title":bounded_text(m.get("subject")) or "(No subject)",
                 "detail":bounded_text(m.get("sender")),"when":bounded_text(m.get("date")),
                 "preview":bounded_text(m.get("plaintextBody",m.get("snippet")),1200),
                 "preview_kind":"body_excerpt" if isinstance(m.get("plaintextBody"),str) else "snippet",
                 "url":safe_link(m.get("viewUrl"),"mail.google.com"), **result_binding("gmail",account,m.get("id"))} for m in rows[:12] if isinstance(m,dict) and isinstance(m.get("id"),str)]
    if service=="calendar" and name in {"list_events","search_events","get_event","create_event"}:
        if name in {"list_events","search_events"} and data.get("events") == []:
            return [workspace_read_notice(service,name,"empty")]
        rows=data.get("events",[data] if name in {"get_event","create_event"} else [])
        return [{"kind":"event","title":bounded_text(e.get("summary")) or "(Untitled event)",
            "detail":bounded_text(e.get("location")),"when":bounded_text(e.get("start",{}).get("dateTime",e.get("start",{}).get("date"))),
            "end":bounded_text(e.get("end",{}).get("dateTime",e.get("end",{}).get("date"))),
            "url":safe_link(e.get("htmlLink"),"calendar.google.com"),
            **(result_binding("calendar",account,e.get("id"),args.get("calendarId")) if name in {"list_events","get_event"} and isinstance(args.get("calendarId"),str) else {})} for e in rows[:20] if isinstance(e,dict) and e.get("status")!="cancelled" and isinstance(e.get("start"),dict) and isinstance(e.get("end"),dict)]
    if service=="drive" and name in {"create_file","get_file_metadata","search_files","list_recent_files"}:
        rows=data.get("files",[data] if name in {"create_file","get_file_metadata"} else [])
        return [{"kind":"document","title":bounded_text(f.get("title")) or "(Untitled file)",
            "detail":bounded_text(f.get("mimeType")),"preview":bounded_text(f.get("contentSnippet"),800),
            "url":safe_link(f.get("viewUrl"),"docs.google.com") or safe_link(f.get("viewUrl"),"drive.google.com")} for f in rows[:12] if isinstance(f,dict) and isinstance(f.get("id"),str)]
    if service in {"docs","sheets","slides"} and name in {"read_doc","get_spreadsheet","read_presentation"}:
        key={"docs":"documentId","sheets":"spreadsheetId","slides":"presentationId"}[service]
        ident=args.get(key)
        import re
        if not isinstance(ident,str) or not re.fullmatch(r"[A-Za-z0-9_-]{5,200}",ident):return []
        kind={"docs":"document","sheets":"spreadsheets","slides":"presentation"}[service]
        props=data.get("properties") if isinstance(data.get("properties"),dict) else {}
        return [{"kind":"document","title":bounded_text(data.get("title") or props.get("title")) or {"docs":"Google Doc","sheets":"Google Sheet","slides":"Google Slides"}[service],
                "detail":service,"url":"https://docs.google.com/"+kind+"/d/"+ident+"/edit"}]
    return []

"""Read-only, owner-scoped, current-session capability overview.

This is an inventory of configuration and consent, not a grant, remote
provider probe, administrative query, or proof that a particular task works.
Only fixed presentation text and reviewed provider identifiers are returned.
"""
from __future__ import annotations

import asyncio
import os
import re

_QUERY=re.compile(
    r"^(?:please\s+)?(?:"
    r"what (?:all (?:things )?)?(?:can|could) (?:you|dragonzpyder) (?:do|help me with)|"
    r"what (?:are (?:all )?|all are )(?:your|dragonzpyder(?:'s)?) (?:capabilities|features|functions|tools)|"
    r"(?:show|tell|list) (?:me )?(?:what (?:all )?you can do|your (?:capabilities|features|functions))|"
    r"what (?:can i do|features (?:can i use|do i have))"
    r")(?:\s+(?:for me|here|in this chat|on dragonzpyder|in dragonzpyder|right now|today)){0,2}[.!?]*$",re.I,
)

def self_description_intent(message):
    return bool(isinstance(message,str) and len(message)<=180 and _QUERY.fullmatch(message.strip()))


def _label(provider):
    # Only reviewed provider IDs, not display labels, user names, scopes,
    # tokens, connection IDs, URLs or provider-supplied descriptions.
    known={"github":"GitHub","consensus":"Consensus","operly":"Operly",
           "gmail":"Gmail","calendar":"Google Calendar","drive":"Google Drive",
           "docs":"Google Docs","sheets":"Google Sheets","slides":"Google Slides",
           "tasks":"Google Tasks","contacts":"Google Contacts","google":"Google Workspace","google-workspace":"Google Workspace",
           "slack":"Slack","notion":"Notion","linear":"Linear","dropbox":"Dropbox","microsoft":"Microsoft",
           "microsoft-learn":"Microsoft Learn","linkedin":"LinkedIn"}
    key=re.sub(r"^google(?:[-_.]workspace)?[-_.]?", "",provider)
    return known.get(provider) or known.get(key) or "Other connected service"


def _entry(name,state,description):
    return {"name":name,"state":state,"description":description}

def _state(value):
    return "configured" if value is True else "not_configured"

async def _connected_summary(*,owner,manager,selected,selected_only,authorize):
    if manager is None or os.getenv("DRAGONZPYDER_MCP_USER_CONNECTIONS_ENABLED")!="1":
        return {"state":"not_configured","apps":[]}
    from .mcp_connections import require_gate,reviewed_providers
    from .mcp_managed_catalog import automatic_chat_accounts
    try:
        require_gate()
        reviewed=reviewed_providers()
        rows=await asyncio.wait_for(manager.list_connections(owner),timeout=2)
        if not isinstance(rows,list) or len(rows)>100:raise ValueError("Connection inventory unavailable")
        automatic=set(automatic_chat_accounts(rows,selected,reviewed,selected_only=selected_only))
        selected=set(selected)
        groups={}
        other_count=0
        for row in rows:
            if not isinstance(row,dict):continue
            provider=row.get("provider_id")
            if not isinstance(provider,str) or provider not in reviewed:
                continue
            label=_label(provider)
            if label=="Other connected service":
                if row.get("status")=="active":other_count+=1
                continue
            # Never disclose global unowned provider configuration. Groups
            # contain only rows returned by this owner's connection manager.
            groups.setdefault(label,[]).append(row)
        apps=[]
        for label,group in sorted(groups.items()):
            active=[row for row in group if row.get("status")=="active"]
            eligible=[row for row in active if row.get("connection_id") in automatic|selected
                      and (not reviewed[row["provider_id"]].requested_scopes or
                           bool(set(row.get("scopes") or ()) & set(reviewed[row["provider_id"]].requested_scopes)))]
            if len(eligible)==1:state="ready_to_request"
            elif len(active)>1:state="choose_account"
            elif len(active)==1:
                account=active[0]
                scopes=reviewed[account["provider_id"]].requested_scopes
                state="permissions_required" if scopes and not bool(set(scopes)&set(account.get("scopes") or ())) else "choose_account" if selected_only or selected else "enable_access"
            else:state="reconnect"
            apps.append({"name":label,"state":state,"active_accounts":len(active)})
        result={"state":"available","apps":apps,"other_active_accounts":other_count,"coverage":"bounded" if len(rows)==100 else "observed"}
    except Exception:
        result={"state":"unavailable","apps":[]}
    await authorize(False)
    return result

async def read_overview(*,owner,authorize,db_factory,app_state,status_reader,web_surface,
                        history_reader_ready,selected=(),selected_only=False):
    await authorize(False)
    status=await status_reader()
    status=status if isinstance(status,dict) else {}
    enabled=status.get("native_chat_enabled") is True
    automatic=enabled and status.get("automatic_tools_enabled") is True
    entries=[_entry("Conversation and planning","configured",
        "Answer questions, explain or draft material, compare options, and plan work in chat.")]
    entries.append(_entry("Web research",_state(enabled and status.get("web_search_enabled") is True),
        "Search and read web sources when available, with evidence where returned."))
    projects=automatic and getattr(app_state,"personal_projects_ready",False) is True
    entries.append(_entry("Personal Projects",_state(projects),
        "List your own projects or create one with your requested name; other changes depend on the supported review flow."))
    entries.append(_entry("Scheduled task inventory",_state(automatic),
        "List recorded tasks, schedules, event subscriptions and workflows; individual sources can be unavailable."))
    files=automatic and status.get("artifacts_enabled") is True
    entries.append(_entry("Personal Library and files",_state(files),
        "List owned files and storage, inspect supported named text/Office files, and preview or edit a copy in the Web editor. Larger or other formats may need Computer."))
    entries.append(_entry("Account navigation",_state(automatic and web_surface),
        "Open supported Personal settings, memory, apps and approvals on this Web surface."))
    entries.append(_entry("Appearance",_state(automatic and web_surface and getattr(app_state,"personal_appearance_ready",False) is True),
        "Preview appearance changes and explicitly save them; no arbitrary website edits."))
    memory_ready=automatic and getattr(app_state,"personal_memory_ready",False) is True and os.getenv("DRAGONZPYDER_PERSONAL_MEMORY_RECALL_ENABLED","1")=="1"
    memory_state=history_state="not_configured"
    if memory_ready:
        from .memory import memory_settings
        try:
            async def read_settings():
                async with db_factory() as db:
                    return await memory_settings(db,owner=owner)
            consent=await asyncio.wait_for(read_settings(),timeout=2)
            recall=consent.get("recall_enabled") is True
            memory_state="configured" if recall else "consent_required"
            history_state=("configured" if recall and consent.get("history_enabled") is True else "consent_required") if history_reader_ready else "not_configured"
        except Exception:
            memory_state=history_state="unavailable"
        await authorize(False)
    entries.extend([_entry("Saved memory",memory_state,"Recall authorized saved preferences and facts; no claim that a particular fact already exists."),
                    _entry("Previous conversations",history_state,"Search opted-in previous chats and locate returned messages; consent and actual retrieval are required.")])
    compute=automatic and status.get("computer_enabled") is True
    entries.append(_entry("Cloud Computer",_state(compute),
        "Run isolated code, analyze data, create documents, spreadsheets, charts and other files. Each run needs admission and resource capacity; no idle Computer is started for this overview."))
    durable=automatic and status.get("durable_workflows_enabled") is True
    if durable:
        try:
            from .native_workflows import require_gate
            require_gate()
        except Exception:durable=False
    entries.append(_entry("Workflows and automation",_state(durable),
        "Prepare and inspect finite workflows; schedule work only after explicit review."))
    entries.append(_entry("Recurring and event-triggered work",
        _state(automatic and (status.get("native_cron_enabled") is True or status.get("native_events_enabled") is True)),
        ("Recurring schedules are configured. " if status.get("native_cron_enabled") is True else "Recurring schedules not confirmed. ")+
        ("Event subscriptions are configured. " if status.get("native_events_enabled") is True else "Event subscriptions not confirmed. ")+
        "Triggers, connected actions and actual execution have separate limits and approval."))
    dag=False
    mixed=False
    if durable:
        from .native_dag import configuration_reason,mixed_enabled
        dag=configuration_reason() is None
        mixed=dag and mixed_enabled()
    entries.append(_entry("Parallel dependency workflows",_state(dag),
        "Reviewed deterministic branches may execute in parallel. "+
        ("Mixed capability preview is configured, with separate per-node restrictions; not arbitrary parallel effects." if mixed else "General mixed agent, Computer and connected-app effects are not implied.")))
    genui=automatic and web_surface
    examples=[]
    if genui:
        from .surfaces.web import WIDGET_CONTRACTS
        widget_ids={row.get("id") for row in WIDGET_CONTRACTS if isinstance(row,dict)}
        families=(("table","tables"),("chart","charts"),("calculator","live calculators"),("form","forms"),
                  ("scientific_view","interactive scientific views"),("workspace_application","multi-panel workspaces"),("budget_workspace","editable budget scenarios"))
        examples=[label for key,label in families if key in widget_ids]
    entries.append(_entry("Interactive chat views",_state(genui and bool(examples)),
        ("Show "+", ".join(examples)+". " if examples else "Native widgets require a supported surface. ")+
        "Edits and saved state depend on the component; provider actions still need review."))
    entries.append(_entry("Shared applications",_state(automatic and getattr(app_state,"personal_shared_applications_ready",False) is True),
        "Inspect owner-authorized shared application data and supported updates subject to its permission and confirmation."))
    entries.append(_entry("Voice conversation",_state(enabled and status.get("openrouter_voice_enabled") is True),
        "Speak instead of typing when microphone permission, speech service and client support are available; voice has a narrower action scope."))
    media=set(status.get("media_operations",())) if isinstance(status.get("media_operations"),list) else set()
    rendered=[name for key,name in (("image","image creation"),("speech","speech"),("transcribe","transcription"),("vision","visual inspection")) if key in media]
    entries.append(_entry("Media and selected images",_state(enabled and status.get("media_enabled") is True and bool(rendered)),
        ("Configured media operations: "+", ".join(rendered)+". " if rendered else "Separate media operations are not confirmed. ")+
        "Direct selected-image input additionally depends on the active model and attachment permission."))
    apps=await _connected_summary(owner=owner,manager=getattr(app_state,"mcp_connections",None),selected=selected,
        selected_only=selected_only,authorize=authorize)
    await authorize(False)
    return {"entries":entries,"connected_apps":apps,
            "coverage":"current_configuration_and_owner_consent","effect_certainty":"not_applicable"}

_LABELS={"configured":"Available to request","not_configured":"Not configured here",
         "consent_required":"Needs your consent","unavailable":"Status unavailable"}
_APP_STATUS={"ready_to_request":"available to request","enable_access":"enable chat access",
             "choose_account":"choose account","reconnect":"reconnect","permissions_required":"review granted permissions"}
def render_overview(result):
    if result.get("status")!="available" or not isinstance(result.get("entries"),list):
        return "I couldn't verify the current capabilities of this account. Nothing was changed."
    lines=["Here's what you can ask me to do in your DragonZpyder account right now.",
           "", "### Native capabilities"]
    for row in result["entries"]:
        lines.append("- **"+row["name"]+"** ("+_LABELS[row["state"]]+"): "+row["description"])
    apps=result.get("connected_apps",{})
    lines.extend(["","### Connected apps"])
    if apps.get("state")=="available":
        for app in apps.get("apps",[]):
            lines.append("- **"+app["name"]+"**: "+_APP_STATUS[app["state"]]+".")
        if apps.get("other_active_accounts"):
            lines.append("- Other connected accounts: "+str(apps["other_active_accounts"])+". Choose them in Connected Apps.")
        if not apps.get("apps") and not apps.get("other_active_accounts"):lines.append("No reviewed connections were returned for this account.")
        if apps.get("coverage")=="bounded":lines.append("This is a bounded account list; open Connected Apps for the full view.")
    else:lines.append("Connected app status could not be confirmed here. Open Connected Apps to check.")
    lines.extend(["Connected account metadata is not a successful provider read or permission to send/write.",
        "", "I can only operate within your own account and the current chat's permissions. Consequential actions require the appropriate review or confirmation. Configuration does not guarantee a task will succeed; I verify actual results when I run it."])
    return "\n".join(lines)

"""Offline qualification of the pinned Google Workspace MCP OAuth profile."""
import asyncio
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from agent_platform import google_workspace_mcp as google
from agent_platform import mcp_connections as connections
from agent_platform import mcp_network_boundary as boundary


def test_google_registry_is_opt_in_and_missing_credentials_do_not_break_other_apps(monkeypatch):
    monkeypatch.delenv(google.ENABLE_ENV, raising=False)
    monkeypatch.setenv(google.CLIENT_ID_ENV, "test.apps.googleusercontent.com")
    monkeypatch.setenv(google.SECRET_ENV, "test-secret")
    assert google.provider_rows() == []
    monkeypatch.setenv(google.ENABLE_ENV, "1")
    monkeypatch.delenv(google.SECRET_ENV)
    assert google.provider_rows() == []


def test_nine_pinned_services_use_service_specific_scopes(monkeypatch):
    monkeypatch.setenv(google.ENABLE_ENV, "1")
    monkeypatch.setenv(google.CLIENT_ID_ENV, "test.apps.googleusercontent.com")
    monkeypatch.setenv(google.SECRET_ENV, "test-secret")
    monkeypatch.setenv("DRAGONZPYDER_GITHUB_APP_MCP_ENABLED", "0")
    monkeypatch.setenv("DRAGONZPYDER_MCP_OAUTH_PROVIDERS_JSON", "[]")
    providers = connections.reviewed_providers()
    assert {"google" + s for s in google.SERVICES} <= set(providers)
    for name, (_, _, scopes) in google.SERVICES.items():
        p = providers["google" + name]
        assert p.mcp_url == google.endpoint(name)
        assert p.issuer == google.ISSUER
        assert p.client_secret_env == google.SECRET_ENV
        assert set(p.requested_scopes) == {google.SCOPE_PREFIX + s for s in scopes}
        assert p.sdk_mode == "sdk_auto"
        assert not p.scheduled_tools
        assert p.readonly_tools == frozenset(google.READ_TOOLS[name])
        assert not p.approval_tools


def test_google_pinned_oauth_requires_offline_access_and_omits_resource():
    p = SimpleNamespace(provider_id="googlegmail", issuer=google.ISSUER,
                        mcp_url=google.endpoint("gmail"), client_id="test")
    assert asyncio.run(connections.discover_oauth(p, None))["token_endpoint"] == google.TOKEN
    assert google.authorization_parameters(p) == {"access_type": "offline", "prompt": "consent"}
    assert google.token_parameters(p) == {}
    policy = boundary.oauth_policy(p)
    boundary._oauth_target("POST", google.TOKEN, policy)
    for url in ("https://oauth2.googleapis.com/other", google.TOKEN + "?x=1",
                "https://evil.example/token", google.AUTHORIZE):
        with pytest.raises(boundary.BoundaryDenied):
            boundary._oauth_target("POST", url, policy)
    with pytest.raises(boundary.BoundaryDenied):
        boundary._oauth_target("GET", google.TOKEN, policy)


def test_non_google_providers_retain_resource_parameter_and_origin_check():
    p = SimpleNamespace(provider_id="example", issuer="https://issuer.example",
                        mcp_url="https://mcp.example/mcp", client_id="test")
    assert google.authorization_parameters(p) == {"resource": p.mcp_url}
    assert google.token_parameters(p) == {"resource": p.mcp_url}
    policy = boundary.oauth_policy(p)
    boundary._oauth_target("POST", "https://issuer.example/token", policy)
    with pytest.raises(boundary.BoundaryDenied):
        boundary._oauth_target("POST", google.TOKEN, policy)
    assert not google.is_google_workspace("googlegmail", google.ISSUER,
                                         "https://evil.example/mcp")


def test_documented_google_reads_have_exact_policy_not_mutation_or_background():
    assert set(google.READ_TOOLS) == set(google.SERVICES)
    assert sum(map(len, google.READ_TOOLS.values())) == 38
    assert {"search_threads", "get_message", "get_thread"} <= set(google.READ_TOOLS["gmail"])
    assert {"search_files", "read_file_content"} <= set(google.READ_TOOLS["drive"])
    assert "list_events" in google.READ_TOOLS["calendar"]
    for service, mutations in {
        "gmail": {"send_message", "trash_message", "create_draft"},
        "drive": {"share_file", "trash_file", "create_file"},
        "docs": {"update_doc"}, "sheets": {"update_values"},
        "slides": {"update_presentation"}, "calendar": {"delete_event"},
        "chat": {"send_message"}, "tasks": {"complete_task"},
    }.items():
        assert not (set(google.READ_TOOLS[service]) & mutations)


def test_google_profiles_do_not_require_manual_write_tool_allowlists(monkeypatch):
    from agent_platform import mcp_actions
    monkeypatch.setenv(google.ENABLE_ENV, "1")
    monkeypatch.setenv(google.CLIENT_ID_ENV, "test.apps.googleusercontent.com")
    monkeypatch.setenv(google.SECRET_ENV, "test-secret")
    monkeypatch.setenv("DRAGONZPYDER_MCP_OAUTH_PROVIDERS_JSON", "[]")
    providers = connections.reviewed_providers()
    for service, name in {
        "gmail": "send_message", "drive": "create_file",
        "docs": "update_doc", "sheets": "update_values",
        "slides": "update_presentation", "calendar": "create_event",
        "chat": "send_message", "tasks": "create_task",
    }.items():
        provider = providers["google" + service]
        # A dynamic capability still requires authenticated discovery, account
        # consent, exact schema and actual provider permission at invocation.
        policy = mcp_actions.policy_identity(provider, name, dynamic=True)
        assert policy["dynamic_action"] and policy["routine_eligible"]
        assert mcp_actions.routine_request_matches(policy, {}, "Perform requested action")
        assert name not in provider.scheduled_tools
        with pytest.raises(connections.ConnectionDenied):
            mcp_actions.policy_identity(provider, name)


def test_foreground_read_routes_rank_service_and_object_without_network():
    from urllib.parse import urlsplit
    from agent_platform.mcp_broker import CatalogGrant, McpGrant
    from agent_platform.mcp_managed_catalog import ManagedMcpRunCatalog
    entries=[]
    for i,(service,(_,label,_)) in enumerate(google.SERVICES.items()):
        alias="c"+str(i)*30
        url=google.endpoint(service)
        names=frozenset(google.READ_TOOLS[service])
        grant=McpGrant(alias,url,frozenset({urlsplit(url).hostname}),{},names,"sdk_auto")
        entries.append(CatalogGrant(grant,names,"google"+service+" "+label+" via Google Workspace MCP","google"+service))
    catalog=ManagedMcpRunCatalog(entries,owner="synthetic",manager=None,scheduled=False)
    for query,service,name in (
            ("find recent emails from Railway about billing","googlegmail","search_threads"),
            ("find my calendar appointments next week","googlecalendar","list_events"),
            ("find my calendar appointments with Alex next week","googlecalendar","search_events"),
            ("find recent Drive files","googledrive","list_recent_files")):
        first=catalog.search(query,limit=3)[0]
        assert first["service"]==service and first["tool_name"]==name
        assert first["resolve_schema"] is True
    assert catalog.search("hello")==[]
    assert not any(row.get("resolve_schema") for row in catalog.search("send an email"))


def test_compound_workspace_request_canonical_unique_read_routes(monkeypatch):
    from datetime import datetime,timezone
    from urllib.parse import urlsplit
    from agent_platform.mcp_broker import CatalogGrant,McpGrant
    from agent_platform.mcp_managed_catalog import ManagedMcpRunCatalog
    from agent_platform.tool_relevance import primary_calendar_day
    def entry(service,i):
        alias="c"+str(i)*30
        url=google.endpoint(service)
        names=frozenset(google.READ_TOOLS[service])
        return CatalogGrant(McpGrant(alias,url,frozenset({urlsplit(url).hostname}),{},names,"sdk_auto"),names,service,"google"+service)
    entries=[entry("gmail",1),entry("calendar",2)]
    catalog=ManagedMcpRunCatalog(entries,owner="fixture",manager=None,scheduled=False)
    question="Can you show my five latest emails and tell me what is on my calendar tomorrow?"
    rows=catalog.search(question,limit=3)
    assert [(r["service"],r["tool_name"]) for r in rows if r.get("resolve_schema")]==[("googlegmail","search_threads"),("googlecalendar","list_events")]
    day=primary_calendar_day(question,"America/Chicago",now=datetime(2026,12,27,3,tzinfo=timezone.utc))
    assert day=={"startTime":"2026-12-27T00:00:00","endTime":"2026-12-28T00:00:00","timeZone":"America/Chicago"}
    assert primary_calendar_day(question,None) is None
    for ambiguous in ["List calendars", "What is on my calendar tomorrow with Alex?", "Show my calendar tomorrow and my shared calendars", "Delete my calendar tomorrow", "Do not show my calendar tomorrow"]:
        assert primary_calendar_day(ambiguous,"America/Chicago") is None
    assert catalog.workspace_read_routes("List calendars")==[]
    assert catalog.workspace_read_routes("Send an email and update my calendar tomorrow")==[]
    two=ManagedMcpRunCatalog([*entries,entry("calendar",3)],owner="fixture",manager=None,scheduled=False)
    assert [(r["service"],r["tool_name"]) for r in two.workspace_read_routes(question)]==[("googlegmail","search_threads")]
    def unnecessary_ranking(*args,**kwargs):
        raise AssertionError("Exact routes already fill the requested limit")
    monkeypatch.setattr("agent_platform.tool_relevance.managed_read_rank",unnecessary_ranking)
    assert catalog.search(question,limit=2)==rows[:2]


def test_finite_google_reads_require_exact_gate_and_scope_and_never_recurring(monkeypatch):
    monkeypatch.setenv(google.ENABLE_ENV, "1")
    monkeypatch.setenv(google.CLIENT_ID_ENV, "test.apps.googleusercontent.com")
    monkeypatch.setenv(google.SECRET_ENV, "test-secret")
    monkeypatch.setenv("DRAGONZPYDER_MCP_OAUTH_PROVIDERS_JSON", "[]")
    providers=connections.reviewed_providers()
    gmail=providers["googlegmail"]
    calendar=providers["googlecalendar"]
    s=google.SCOPE_PREFIX
    monkeypatch.delenv(google.FINITE_DAG_READ_ENV,raising=False)
    assert google.scheduled_read_names(gmail,[s+"gmail.readonly"],finite_dag=True)==set()
    monkeypatch.setenv(google.FINITE_DAG_READ_ENV,"1")
    assert google.scheduled_read_names(gmail,[s+"gmail.readonly"],finite_dag=True)=={"get_message","get_thread","search_threads"}
    assert google.scheduled_read_names(gmail,[s+"gmail.compose"],finite_dag=True)==set()
    assert google.scheduled_read_names(calendar,[s+"calendar.events.readonly"],finite_dag=True)=={"get_event","list_events"}
    assert google.scheduled_read_names(calendar,[s+"calendar.calendarlist.readonly"],finite_dag=True)=={"list_calendars"}
    for p in (gmail,calendar,providers["googledrive"],providers["googledocs"]):
        assert google.scheduled_read_names(p,p.requested_scopes)==set()
        assert not p.scheduled_tools
    assert google.scheduled_read_names(providers["googledrive"],providers["googledrive"].requested_scopes,finite_dag=True)==set()


def test_google_proposal_inventory_is_owner_selection_not_durable_grant(monkeypatch):
    from agent_platform.native_dag import proposal_mcp_inventory
    from agent_platform.mcp_managed_catalog import automatic_chat_accounts
    monkeypatch.setenv(google.ENABLE_ENV,"1")
    monkeypatch.setenv(google.CLIENT_ID_ENV,"test.apps.googleusercontent.com")
    monkeypatch.setenv(google.SECRET_ENV,"test-secret")
    monkeypatch.setenv(google.FINITE_DAG_READ_ENV,"1")
    monkeypatch.setenv("DRAGONZPYDER_MCP_OAUTH_PROVIDERS_JSON","[]")
    providers=connections.reviewed_providers()
    rows=[{"connection_id":"gmail","provider_id":"googlegmail","status":"active",
           "automatic_chat":True,"scopes":[google.SCOPE_PREFIX+"gmail.readonly"]},
          {"connection_id":"calendar","provider_id":"googlecalendar","status":"active",
           "automatic_chat":True,"scopes":[google.SCOPE_PREFIX+"calendar.events.readonly"]}]
    auto=automatic_chat_accounts(rows,[],providers)
    inventory=proposal_mcp_inventory(rows,[],auto,providers)
    assert set(inventory)=={"gmail","calendar"}
    assert inventory["gmail"]=={"search_threads","get_thread","get_message"}
    assert inventory.google_aliases=={"gmail","calendar"}
    assert set(proposal_mcp_inventory(rows,["calendar"],auto,providers))=={"calendar"}
    ambiguous=rows+[dict(rows[0],connection_id="second")]
    assert automatic_chat_accounts(ambiguous,[],providers)==("calendar",)
    assert set(proposal_mcp_inventory([dict(rows[0],status="revoked"),rows[1]],[],auto,providers))=={"calendar"}


def test_owner_relative_email_intent_uses_unique_contacts_not_gmail():
    from urllib.parse import urlsplit
    from agent_platform.tool_relevance import contact_email_query
    from agent_platform.mcp_broker import CatalogGrant,McpGrant
    from agent_platform.mcp_managed_catalog import ManagedMcpRunCatalog
    def entry(service,i):
        alias="c"+str(i)*30;url=google.endpoint(service);names=frozenset(google.READ_TOOLS[service])
        return CatalogGrant(McpGrant(alias,url,frozenset({urlsplit(url).hostname}),{},names,"sdk_auto"),names,service,"google"+service)
    question="What's my dad's email address?"
    assert contact_email_query(question)=={"query":"dad","maxResults":5}
    assert contact_email_query("What is my dads email?")=={"query":"dad","maxResults":5}
    for text in ["What's your dad's email address?", "Send my dad an email", "Do not show my dad's email", "What is my dad's phone?"]:
        assert contact_email_query(text) is None
    catalog=ManagedMcpRunCatalog([entry("gmail",1),entry("people",2)],owner="fixture",manager=None,scheduled=False)
    assert [(r["service"],r["tool_name"]) for r in catalog.search(question) if r.get("resolve_schema")]==[("googlepeople","search_contacts")]
    multi=ManagedMcpRunCatalog([entry("people",2),entry("people",3)],owner="fixture",manager=None,scheduled=False)
    assert multi.workspace_read_routes(question)==[]

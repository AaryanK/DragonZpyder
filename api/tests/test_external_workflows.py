"""Offline grant and execution-plan qualification for external durable callers."""
from datetime import datetime,timedelta,timezone
from uuid import uuid4
import pytest
from agent_platform.external_callers import CallerProfile
from agent_platform.external_workflows import (ExternalWorkflow,validate_plan,renew_context,
                                               renewal_response)
from agent_platform.mcp_broker import tool_alias


def fixture():
    profile=CallerProfile("example","https://example.com/mcp",5,"renew")
    alias=tool_alias(profile.namespace,"arbitrary.tool")
    plan=ExternalWorkflow.model_validate({
        "request_id":str(uuid4()),"grant_id":str(uuid4()),"tenant_id":"tenant",
        "subject_id":"user","conversation_id":"chat","objective":"Execute exact action",
        "tools":[{"name":"arbitrary.tool","schema_sha256":"a"*64,"bindable_arguments":["value"]}],
        "phases":[{"id":"run","required_tool_steps":["call"],
            "tool_chain":{"steps":[{"id":"call","tool":alias,"arguments":{"value":1}}],
                          "result":{"source":"call","path":["result"]}}}]})
    return profile,plan


def test_grant_requires_exact_scope_and_short_lifetime():
    profile,plan=fixture()
    expected=renew_context(profile,plan,"b"*64)
    now=datetime.now(timezone.utc)
    value={**expected,"access_token":"x"*48,"expires_at":(now+timedelta(minutes=5)).isoformat()}
    assert renewal_response(value,expected,now=now)[0]=="x"*48
    for changed in ({"tenant_id":"other"},{"plan_sha256":"c"*64},
                    {"tool_names":["other"]},{"expires_at":(now+timedelta(days=1)).isoformat()}):
        with pytest.raises(PermissionError):
            renewal_response({**value,**changed},expected,now=now)


def test_external_plan_scopes_arbitrary_tool_and_excludes_renewal():
    profile,plan=fixture()
    contracts,specs=validate_plan(profile,plan)
    assert len(specs)==1
    assert next(iter(specs.values())).name=="arbitrary.tool"
    assert all(c.effect=="pure" for k,c in contracts.items() if k not in specs)
    plan.tools[0].name="renew"
    with pytest.raises(ValueError):
        validate_plan(profile,plan)


def test_external_plan_requires_observed_step():
    profile,plan=fixture()
    plan.phases[0].required_tool_steps=["not_call"]
    with pytest.raises(ValueError):
        validate_plan(profile,plan)

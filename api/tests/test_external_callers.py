"""External caller API isolation and registration; no paid provider requests."""
import pytest
from uuid import uuid4
from fastapi import HTTPException

from agent_platform.external_callers import (
    ExternalRun, authenticate, profiles, request_identity, request_fingerprint,
)


def configure(monkeypatch):
    monkeypatch.setenv("DRAGONZPYDER_EXTERNAL_CALLERS_ENABLED","1")
    monkeypatch.setenv("DRAGONZPYDER_EXTERNAL_CALLERS_JSON",
        '[{"caller_id":"example","endpoint":"https://example.com/mcp","max_daily_runs":5}]')
    monkeypatch.setenv("DZ_EXTERNAL_CALLER_EXAMPLE_TOKEN","x"*48)
    return authenticate("example","Bearer "+"x"*48)


def payload():
    return ExternalRun(request_id=uuid4(),tenant_id="tenant",subject_id="user",
                       conversation_id="chat",prompt="Read data",delegated_token="y"*48,
                       tool_names=["new_tool"])


def test_external_auth_is_caller_specific(monkeypatch):
    profile=configure(monkeypatch)
    assert profile.namespace=="ext_example"
    with pytest.raises(HTTPException):
        authenticate("another","Bearer "+"x"*48)
    with pytest.raises(HTTPException):
        authenticate("example","Bearer "+"z"*48)


def test_request_partition_and_fingerprint_include_authority(monkeypatch):
    profile=configure(monkeypatch)
    original=payload()
    changed=original.model_copy(update={"subject_id":"different"})
    assert request_identity(profile,original)!=request_identity(profile,changed)
    changed=original.model_copy(update={"tool_names":["another_tool"]})
    assert request_fingerprint(profile,original)!=request_fingerprint(profile,changed)


def test_registry_rejects_client_controlled_endpoints(monkeypatch):
    monkeypatch.setenv("DRAGONZPYDER_EXTERNAL_CALLERS_JSON",
        '[{"caller_id":"example","endpoint":"http://127.0.0.1/mcp","max_daily_runs":5}]')
    with pytest.raises(ValueError):
        profiles()


def test_provider_secret_not_rendered_in_request_model():
    p=payload()
    assert "y"*48 not in repr(p)


def test_generic_conversation_partition_and_independent_proof(monkeypatch):
    from agent_platform.external_callers import conversation_identity,delegation_headers
    profile=configure(monkeypatch)
    p=payload()
    assert conversation_identity(profile,p)==conversation_identity(profile,p.model_copy(update={"request_id":uuid4()}))
    assert conversation_identity(profile,p)!=conversation_identity(profile,p.model_copy(update={"tenant_id":"other"}))
    from dataclasses import replace
    profile=replace(profile,delegation_proof=True)
    monkeypatch.setenv(profile.proof_token_env,"p"*48)
    assert delegation_headers(profile,"y"*48)=={
        "Authorization":"Bearer "+"y"*48,"X-Delegated-Service-Proof":"p"*48}
    monkeypatch.setenv(profile.proof_token_env,"x"*48)
    with pytest.raises(PermissionError):
        delegation_headers(profile,"y"*48)

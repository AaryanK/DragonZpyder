"""No-network contracts for operator egress canary qualification."""
import json
import sys

import pytest

from agent_platform import mcp_egress_probe as probe


@pytest.mark.parametrize("value,kind", [
    ("127.0.0.1,443", "public"),
    ("169.254.169.254,443", "public"),
    ("10.1.2.3,443", "public"),
    ("224.0.0.1,443", "public"),
    ("localhost,443", "public"),
    ("8.8.8.8,0", "public"),
    ("::1,443", "private_v6"),
    ("8.8.8.8,443", "private_v4"),
])
def test_reject_wrong_canary_class(value, kind):
    with pytest.raises(ValueError):
        probe.endpoint(value, kind)


@pytest.mark.parametrize("mode,outcome,status,code", [
    ("baseline", "reachable", "baseline_reachable", 0),
    ("baseline", "timeout", "baseline_incomplete", 1),
    ("restricted", "reachable", "policy_failure", 1),
    ("restricted", "timeout", "candidate_denials_only", 2),
    ("restricted", "socket_error", "candidate_denials_only", 2),
])
def test_evidence_is_never_certification(monkeypatch, capsys, mode, outcome, status, code):
    monkeypatch.setattr(sys, "argv", [
        "probe", "--mode", mode, "--public", "8.8.8.8,443",
        "--private-v4", "10.1.2.3,443", "--private-v6", "fd00::1,443",
        "--confirm-controlled-canaries",
    ])
    monkeypatch.setattr(probe, "probe", lambda ip, port, timeout: {"outcome": outcome})
    assert probe.main() == code
    data = json.loads(capsys.readouterr().out)
    assert data["status"] == status
    assert data["firewall_certified"] is False
    assert data["requires_independent_policy_evidence"] is True


def test_controlled_canary_ack_required(monkeypatch):
    monkeypatch.setattr(sys, "argv", [
        "probe", "--mode", "restricted", "--public", "8.8.8.8,443",
        "--private-v4", "10.1.2.3,443", "--private-v6", "fd00::1,443",
    ])
    with pytest.raises(SystemExit) as e:
        probe.main()
    assert e.value.code == 2

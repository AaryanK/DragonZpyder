"""Retired modular transport keeps only scoped provider-room teardown."""
import asyncio
from pathlib import Path
import sys
import pytest
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from agent_platform import modular_voice as voice

def test_modular_router_is_teardown_only():
    assert [r.path for r in voice.router.routes] == ["/v2/personal/voice/modular/{session_id}/end"]

def test_cleanup_config_requires_secure_provider_and_dedicated_credentials(monkeypatch):
    monkeypatch.setenv("LIVEKIT_URL","wss://voice.example.org")
    monkeypatch.setenv("LIVEKIT_API_KEY","test")
    monkeypatch.setenv("LIVEKIT_API_SECRET","s"*32)
    monkeypatch.delenv("DRAGONZPYDER_VOICE_WORKER_TOKEN",raising=False)
    assert voice.config()[0]=="wss://voice.example.org"
    monkeypatch.setenv("LIVEKIT_URL","http://voice.example.org")
    with pytest.raises(ValueError):
        voice.config()

def test_invalid_room_is_not_contacted():
    assert not asyncio.run(voice.delete_room("../other-room"))

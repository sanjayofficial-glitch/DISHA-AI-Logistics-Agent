"""Deployment-prep regression tests.

Covers the pre-deploy hardening done before any API key is connected:
1. Production settings fail closed (no dev-secret fallback, no demo login).
2. The raw JWT never enters LangGraph state (checkpoints persist state).
3. Hindi/Hinglish chat gets Hinglish replies while English stays English.
"""
from __future__ import annotations

import json

import pytest
from pydantic import ValidationError

import app.main as main
from app.config import Settings
from app.providers.demo import DemoProvider
from .conftest import auth_headers, demo_token


# ---------------------------------------------------------------------------
# Production fail-closed config
# ---------------------------------------------------------------------------
def test_production_requires_supabase_jwt_secret():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, environment="production")


def test_production_with_secret_disables_demo_login():
    s = Settings(
        _env_file=None,
        environment="production",
        supabase_jwt_secret="x" * 40,
        clerk_expected_issuer="https://example.clerk.accounts.dev",
        clerk_expected_audience="authenticated",
    )
    assert s.demo_login_enabled is False
    assert s.jwt_secret == "x" * 40


def test_allowed_origins_accepts_dashboard_formats():
    # What a human pastes into a host dashboard (Render crash 2026-12-15):
    assert Settings(_env_file=None, allowed_origins="https://loadsaathi.in").allowed_origins == [
        "https://loadsaathi.in"
    ]
    # Comma-separated list:
    s = Settings(
        _env_file=None,
        allowed_origins="http://localhost:5173, https://loadsaathi.in",
    )
    assert s.allowed_origins == ["http://localhost:5173", "https://loadsaathi.in"]
    # JSON list string (documented format):
    s = Settings(_env_file=None, allowed_origins='["https://loadsaathi.in"]')
    assert s.allowed_origins == ["https://loadsaathi.in"]


def test_development_demo_login_still_enabled():
    s = Settings(_env_file=None, environment="development")
    assert s.demo_login_enabled is True


# ---------------------------------------------------------------------------
# JWT never persisted in graph state
# ---------------------------------------------------------------------------
def _chat_done_payload(client, message, user_id="demo-shipper-01", lang=None):
    body = {"message": message}
    if lang:
        body["lang"] = lang
    r = client.post("/chat", json=body, headers=auth_headers(demo_token(user_id)))
    assert r.status_code == 200, r.text
    done = None
    reply_text = ""
    for line in r.text.strip().splitlines():
        obj = json.loads(line)
        if obj.get("type") == "chunk":
            reply_text += obj.get("text", "")
        elif obj.get("type") == "done":
            done = obj
    assert done is not None
    return done, reply_text


def test_token_not_stored_in_checkpoint_state(client):
    done, _ = _chat_done_payload(
        client, "Find a truck from Rourkela to Ranchi, 8 tonnes")
    thread_id = done["thread_id"]

    from app.service import service

    state = service._ensure_graph().get_state({"configurable": {"thread_id": thread_id}})
    assert state and state.values
    assert "token" not in state.values


# ---------------------------------------------------------------------------
# Hindi replies
# ---------------------------------------------------------------------------
def test_hindi_chat_reply_is_hinglish(client):
    done, reply_text = _chat_done_payload(
        client,
        "Mujhe Rourkela se Ranchi truck chahiye, 8 tonne ispat, kal",
        user_id="demo-shipper-hi",
        lang="hi",
    )
    assert done["status"] == "ok"
    assert "Samajh gayi" in reply_text or "sabse achhe match" in reply_text


def test_english_chat_reply_stays_english(client):
    done, reply_text = _chat_done_payload(
        client,
        "Find a truck from Rourkela to Ranchi, 8 tonnes steel, tomorrow",
        user_id="demo-shipper-en",
        lang="en",
    )
    assert done["status"] == "ok"
    assert "best matches" in reply_text


def test_demo_provider_hindi_help_reply():
    text = DemoProvider().complete("system", "kya kar sakte ho, batao")
    assert "Namaste" in text
    assert "DISHA" in text


def test_tts_endpoint_returns_human_voice_audio(client, monkeypatch):
    def fake_synthesize(text, language="hi", speaker=None):
        return {
            "tts_provider": "sarvam_tts",
            "text": text,
            "audio_b64": "UklGRg==",
            "audio_format": "wav",
        }

    monkeypatch.setattr(main, "synthesize_with_waterfall", fake_synthesize)
    # No auth header at all: signed-out visitors must get the human voice.
    r = client.post("/api/disha/tts", json={"text": "Namaste, shubh sandhya!", "lang": "hi"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["tts_provider"] == "sarvam_tts"
    assert body["audio_b64"] == "UklGRg=="
    assert body["audio_format"] == "wav"


def test_tts_endpoint_browser_fallback_marker(client, monkeypatch):
    monkeypatch.setattr(
        main, "synthesize_with_waterfall",
        lambda text, language="hi", speaker=None: {"tts_provider": "browser_speech", "text": text},
    )
    r = client.post("/api/disha/tts", json={"text": "Namaste", "lang": "hi"})
    assert r.status_code == 200
    assert r.json()["tts_provider"] == "browser_speech"
    assert r.json()["audio_b64"] is None


def test_tts_endpoint_rejects_overlong_text(client):
    r = client.post("/api/disha/tts", json={"text": "x" * 601, "lang": "hi"})
    assert r.status_code == 422


def test_anonymous_chat_hindi_public_reply(client):
    r = client.post(
        "/chat",
        json={"message": "mujhe truck chahiye", "lang": "hi"},
        headers={"Authorization": "Bearer None"},
    )
    assert r.status_code == 200
    assert "Namaste" in r.text
    assert "sign in" in r.text

"""Voice-to-Action pipeline tests (Phase 3) — full lifecycle for shipper and
trucker, missing-field follow-ups, honesty stamps, and multipart/JSON input.

Runs entirely offline in demo mode (zero API keys)."""
from __future__ import annotations

from .conftest import auth_headers, demo_token


def _voice(client, tok, **body):
    return client.post("/api/voice/command", json=body, headers=auth_headers(tok))


# ---------------------------------------------------------------------------
# Shipper: create_load -> interrupt -> approve -> execute
# ---------------------------------------------------------------------------

def test_voice_shipper_create_load_interrupt_then_execute(client):
    tok = demo_token("demo-shipper-01")
    r = _voice(client, tok,
               transcript="mujhe kal 20 ton steel Rourkela se Ranchi bhejna hai",
               role="shipper")
    assert r.status_code == 200
    body = r.json()

    assert body["status"] == "approval_required"
    assert body["approval_required"] is True
    pa = body["pending_action"]
    assert pa["type"] == "create_shipment_request"
    assert pa["payload"]["origin"].lower() == "rourkela"
    assert pa["payload"]["destination"].lower() == "ranchi"
    assert pa["payload"]["weight_tonnes"] == 20
    assert pa["payload"]["goods"].lower() == "steel"

    # Honesty stamps
    assert body["llm_provider"] == "demo"
    assert body["stt_provider"] == "browser_speech"
    # Honest stamp: whichever TTS actually spoke (paid providers when
    # keyed, free Edge neural voices otherwise, browser only as last resort).
    assert body["tts_provider"] in ("browser_speech", "edge_tts", "sarvam_tts", "gnani_timbre")
    assert body["demo_mode"] is True
    assert body["raw_message"] == "mujhe kal 20 ton steel Rourkela se Ranchi bhejna hai"

    # Approval executes the write through the gated `execute` node
    r2 = client.post("/approve", json={"thread_id": body["thread_id"]}, headers=auth_headers(tok))
    assert r2.status_code == 200
    assert r2.json()["status"] == "done"

    reqs = client.get("/portal/shipper/requests", headers=auth_headers(tok)).json()["requests"]
    assert any(
        x["status"] == "pending" and x["origin_city"] == "rourkela"
        and x["destination_city"] == "ranchi" and x["weight_tonnes"] == 20
        for x in reqs
    )


def test_voice_shipper_missing_fields_asks_single_question(client):
    tok = demo_token("demo-shipper-01")
    r = _voice(client, tok,
               transcript="Rourkela se 20 ton steel bhejna hai",
               role="shipper")
    body = r.json()
    assert body["status"] == "needs_input"
    assert "destination" in body["missing_fields"]
    assert body["reply"]
    assert body["llm_provider"] == "demo"
    assert body["stt_provider"] == "browser_speech"


# ---------------------------------------------------------------------------
# Trucker: find_loads (read-only)
# ---------------------------------------------------------------------------

def test_voice_trucker_find_loads(client):
    tok = demo_token("demo-transporter-01")
    r = _voice(client, tok,
               transcript="mujhe Kolkata se Rourkela tak load chahiye",
               role="trucker")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["search_mode"] == "find_load"
    assert len(body["candidates"]) >= 1
    assert any("kolkata" in (c.get("origin_city") or "").lower() for c in body["candidates"])
    assert body["llm_provider"] == "demo"
    assert body["demo_mode"] is True


# ---------------------------------------------------------------------------
# Trucker: place_bid -> interrupt -> approve -> execute
# ---------------------------------------------------------------------------

def test_voice_trucker_place_bid_and_approve(client):
    tok = demo_token("demo-transporter-01")
    r = _voice(client, tok,
               transcript="offer on REQ-HIST3 budget 20000",
               role="trucker")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "approval_required"
    pa = body["pending_action"]
    assert pa["type"] == "create_transporter_offer"
    assert pa["payload"]["request_id"] == "REQ-HIST3"
    assert pa["payload"]["price_inr"] == 20000

    client.post("/approve", json={"thread_id": body["thread_id"]}, headers=auth_headers(tok))
    offers = client.get("/portal/trucker/offers", headers=auth_headers(tok)).json()["offers"]
    assert any(
        o["request_id"] == "REQ-HIST3" and o["status"] == "pending"
        and o["price_inr"] == 20000
        for o in offers
    )


# ---------------------------------------------------------------------------
# check_status + role/action guards
# ---------------------------------------------------------------------------

def test_voice_check_status_shipper(client):
    tok = demo_token("demo-shipper-01")
    r = _voice(client, tok, transcript="meri requests ki status batao", role="shipper")
    body = r.json()
    assert body["status"] == "ok"
    assert "requests" in body["reply"].lower()
    assert body["stt_provider"] == "browser_speech"
    assert body["llm_provider"] == "demo"


def test_voice_unknown_role_asks(client):
    tok = demo_token("demo-shipper-01")
    r = _voice(client, tok, transcript="mujhe truck chahiye")
    body = r.json()
    assert body["status"] == "needs_input"
    assert "shipper" in body["reply"].lower()
    assert "trucker" in body["reply"].lower()


def test_voice_role_action_mismatch_is_honest(client):
    tok = demo_token("demo-shipper-01")
    r = _voice(client, tok,
               transcript="mujhe Kolkata se Rourkela tak load chahiye",
               role="shipper")
    body = r.json()
    assert body["status"] == "needs_input"
    assert "trucker" in body["reply"].lower()


# ---------------------------------------------------------------------------
# Input handling
# ---------------------------------------------------------------------------

def test_voice_json_requires_transcript_or_audio(client):
    tok = demo_token("demo-shipper-01")
    r = _voice(client, tok, role="shipper")
    assert r.status_code == 422
    assert "transcript" in r.json()["detail"].lower()


def test_voice_multipart_audio_without_stt_is_honest(client):
    """No STT provider configured -> honest 422 recommending a transcript."""
    tok = demo_token("demo-shipper-01")
    r = client.post(
        "/api/voice/command",
        files={"audio_file": ("speech.webm", b"\x00\x01\x02", "audio/webm")},
        data={"role": "shipper"},
        headers=auth_headers(tok),
    )
    assert r.status_code == 422
    assert "transcript" in r.json()["detail"].lower()


def test_voice_multipart_transcript_accepted(client):
    tok = demo_token("demo-transporter-01")
    r = client.post(
        "/api/voice/command",
        data={"transcript": "offer on REQ-HIST3 budget 15000", "role": "trucker"},
        headers=auth_headers(tok),
    )
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "approval_required"
    assert body["pending_action"]["payload"]["request_id"] == "REQ-HIST3"
    assert body["stt_provider"] == "browser_speech"

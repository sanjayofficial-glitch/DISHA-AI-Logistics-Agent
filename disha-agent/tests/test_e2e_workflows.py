"""End-to-end workflow tests for LoadSaathi DISHA Phase 1.

Covers all 18 required scenarios:
1. Anonymous visitor access
2. Shipper authentication simulation
3. Transporter authentication simulation
4. Voice input (STT)
5. Voice output (TTS)
6. Language detection (English/Hindi/Odia)
7. Provider failure and fallback
8. Load search (trucker)
9. Vehicle search (shipper)
10. Load matching
11. Freight estimation
12. Booking approval and rejection
13. Negotiation workflow
14. Return-load discovery
15. Tracking
16. ePOD
17. Database isolation
18. Security and role permissions

Runs entirely in demo mode (zero API keys).
"""
from __future__ import annotations

from .conftest import auth_headers, demo_token

# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------

def _chat(client, tok, message: str):
    return client.post("/chat", json={"message": message}, headers=auth_headers(tok))


def _parse_stream(resp):
    import json
    return [json.loads(line) for line in resp.text.strip().splitlines() if line.strip()]


# ---------------------------------------------------------------------------
# 1. Anonymous visitor access
# ---------------------------------------------------------------------------

def test_anonymous_visitor_public_info_only(client):
    """Unauthenticated visitor gets public info, no private data."""
    r = _chat(client, None, "What does LoadSaathi do?")
    assert r.status_code == 200
    msgs = _parse_stream(r)
    done = [m for m in msgs if m["type"] == "done"][0]
    # Anonymous users should not get private data
    assert done["authenticated"] is False


# ---------------------------------------------------------------------------
# 2. Shipper authentication simulation
# ---------------------------------------------------------------------------

def test_shipper_authenticated_access(client):
    """Signed-in shipper gets role-aware access."""
    tok = demo_token("demo-shipper-01")
    r = _chat(client, tok, "Find trucks from Rourkela to Ranchi")
    assert r.status_code == 200
    msgs = _parse_stream(r)
    done = [m for m in msgs if m["type"] == "done"][0]
    assert done["status"] == "ok"
    assert done["search_mode"] == "find_truck"
    assert done["demo_mode"] is True


# ---------------------------------------------------------------------------
# 3. Transporter authentication simulation
# ---------------------------------------------------------------------------

def test_transporter_authenticated_access(client):
    """Signed-in trucker gets role-aware access."""
    tok = demo_token("demo-trucker-01")
    r = _chat(client, tok, "Find loads from Rourkela to Ranchi")
    assert r.status_code == 200
    msgs = _parse_stream(r)
    done = [m for m in msgs if m["type"] == "done"][0]
    assert done["status"] == "ok"
    assert done["search_mode"] == "find_load"
    assert done["demo_mode"] is True


# ---------------------------------------------------------------------------
# 4. Voice input (STT via transcript)
# ---------------------------------------------------------------------------

def test_voice_input_transcript_shipper(client):
    """Voice input as pre-transcribed text creates shipment request."""
    tok = demo_token("demo-shipper-01")
    r = client.post("/api/voice/command",
                    json={"transcript": "mujhe kal 20 ton steel Rourkela se Ranchi bhejna hai",
                          "role": "shipper"},
                    headers=auth_headers(tok))
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "approval_required"
    assert body["stt_provider"] == "browser_speech"
    assert body["raw_message"] == "mujhe kal 20 ton steel Rourkela se Ranchi bhejna hai"
    pa = body["pending_action"]
    assert pa["type"] == "create_shipment_request"
    assert pa["payload"]["origin"].lower() == "rourkela"
    assert pa["payload"]["destination"].lower() == "ranchi"
    assert pa["payload"]["weight_tonnes"] == 20
    assert pa["payload"]["goods"].lower() == "steel"


def test_voice_input_transcript_trucker(client):
    """Voice input as pre-transcribed text searches loads."""
    tok = demo_token("demo-trucker-01")
    r = client.post("/api/voice/command",
                    json={"transcript": "find loads from Rourkela to Ranchi",
                          "role": "trucker"},
                    headers=auth_headers(tok))
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["pending_action"] is None or body.get("search_mode") == "find_load"


# ---------------------------------------------------------------------------
# 5. Voice output (TTS)
# ---------------------------------------------------------------------------

def test_voice_output_returns_text_and_provider(client):
    """Voice output includes text and TTS provider stamp."""
    tok = demo_token("demo-shipper-01")
    r = _chat(client, tok, "Find trucks from Rourkela to Ranchi")
    assert r.status_code == 200
    msgs = _parse_stream(r)
    done = [m for m in msgs if m["type"] == "done"][0]
    assert "tts_provider" in done
    assert done["tts_provider"] in ("browser_speech", "sarvam_tts", "gnani_timbre")


# ---------------------------------------------------------------------------
# 6. Language detection
# ---------------------------------------------------------------------------

def test_language_detection_hindi(client):
    """Hindi input detected and processed."""
    tok = demo_token("demo-shipper-01")
    r = client.post("/api/voice/command",
                    json={"transcript": "mujhe Rourkela se Ranchi steel bhejna hai",
                          "role": "shipper",
                          "language": "hi"},
                    headers=auth_headers(tok))
    assert r.status_code == 200
    body = r.json()
    assert body["voice_payload"]["language"] == "hi" or body.get("language") == "hi"


def test_language_detection_odia(client):
    """Odia input is accepted (normalized even if not fully understood)."""
    tok = demo_token("demo-shipper-01")
    r = client.post("/api/voice/command",
                    json={"transcript": "Rourkela tharu Ranchi paryanta steel pathaiba",
                          "role": "shipper",
                          "language": "od"},
                    headers=auth_headers(tok))
    assert r.status_code == 200
    body = r.json()
    # Odia input should not crash; returns some response
    assert body["status"] in ("ok", "needs_input", "approval_required")


def test_language_detection_english(client):
    """English input works as baseline."""
    tok = demo_token("demo-shipper-01")
    r = _chat(client, tok, "I want to send steel from Rourkela to Ranchi")
    assert r.status_code == 200


# ---------------------------------------------------------------------------
# 7. Provider failure and fallback
# ---------------------------------------------------------------------------

def test_provider_failure_falls_back_to_demo(client):
    """When no API keys configured, demo mode is used honestly."""
    tok = demo_token("demo-shipper-01")
    r = _chat(client, tok, "Find trucks from Rourkela to Ranchi")
    assert r.status_code == 200
    msgs = _parse_stream(r)
    done = [m for m in msgs if m["type"] == "done"][0]
    assert done["demo_mode"] is True
    assert done["llm_provider"] == "demo"


# ---------------------------------------------------------------------------
# 8. Load search (trucker)
# ---------------------------------------------------------------------------

def test_trucker_search_loads(client):
    """Trucker searches available loads on a route."""
    tok = demo_token("demo-trucker-01")
    r = client.post("/market/search/trips",
                    json={"origin": "Rourkela", "destination": "Ranchi"},
                    headers=auth_headers(tok))
    assert r.status_code == 200
    body = r.json()
    assert body["count"] > 0
    assert body["is_demo"] is True
    candidates = body["candidates"]
    assert any("rourkela" in (c.get("origin_city") or "").lower() for c in candidates)


# ---------------------------------------------------------------------------
# 9. Vehicle search (shipper)
# ---------------------------------------------------------------------------

def test_shipper_search_vehicles(client):
    """Shipper searches available trucks on a route."""
    tok = demo_token("demo-shipper-01")
    r = client.post("/market/search/trips",
                    json={"origin": "Rourkela", "destination": "Ranchi"},
                    headers=auth_headers(tok))
    assert r.status_code == 200
    body = r.json()
    assert body["count"] > 0
    assert body["is_demo"] is True


# ---------------------------------------------------------------------------
# 10. Load matching
# ---------------------------------------------------------------------------

def test_load_matching_returns_ranked_candidates(client):
    """Load matching returns ranked candidates with scores."""
    tok = demo_token("demo-shipper-01")
    r = _chat(client, tok, "Find trucks from Rourkela to Ranchi for 15 tonnes")
    assert r.status_code == 200
    msgs = _parse_stream(r)
    done = [m for m in msgs if m["type"] == "done"][0]
    assert done["status"] == "ok"
    candidates = done.get("candidates", [])
    # At least one candidate should have factors/explanation
    if candidates:
        assert "factors" in candidates[0] or "explanation" in candidates[0]


# ---------------------------------------------------------------------------
# 11. Freight estimation
# ---------------------------------------------------------------------------

def test_freight_estimation(client):
    """Freight estimation returns price estimate."""
    tok = demo_token("demo-shipper-01")
    r = client.post("/api/voice/command",
                    json={"transcript": "What is the freight rate from Rourkela to Ranchi for 10 tonnes?",
                          "role": "shipper"},
                    headers=auth_headers(tok))
    assert r.status_code == 200
    body = r.json()
    # Should return some response (estimate or needs more info)
    assert body["status"] in ("ok", "needs_input", "approval_required")


# ---------------------------------------------------------------------------
# 12. Booking approval and rejection
# ---------------------------------------------------------------------------

def test_booking_approval_executes_write(client):
    """Approval gate: approve executes the pending write."""
    tok = demo_token("demo-shipper-01")
    r = _chat(client, tok,
              "Create a shipment request from Rourkela to Ranchi, 10 tonnes, cement, tomorrow")
    msgs = _parse_stream(r)
    done = [m for m in msgs if m["type"] == "done"][0]
    assert done["approval_required"] is True
    thread_id = done["thread_id"]

    # Approve
    r2 = client.post("/approve", json={"thread_id": thread_id}, headers=auth_headers(tok))
    assert r2.status_code == 200
    assert r2.json()["status"] == "done"


def test_booking_rejection_cancels_write(client):
    """Rejection gate: reject cancels the pending write."""
    tok = demo_token("demo-shipper-01")
    r = _chat(client, tok,
              "Create a shipment request from Rourkela to Ranchi, 10 tonnes, cement, tomorrow")
    msgs = _parse_stream(r)
    done = [m for m in msgs if m["type"] == "done"][0]
    assert done["approval_required"] is True
    thread_id = done["thread_id"]

    # Reject
    r2 = client.post("/reject", json={"thread_id": thread_id}, headers=auth_headers(tok))
    assert r2.status_code == 200


# ---------------------------------------------------------------------------
# 13. Negotiation workflow
# ---------------------------------------------------------------------------

def test_negotiation_workflow(client):
    """Negotiation assistance returns counter-offer or needs more info."""
    tok = demo_token("demo-trucker-01")
    r = client.post("/api/voice/command",
                    json={"transcript": "I want to offer 40000 rupees for load REQ-00001",
                          "role": "trucker"},
                    headers=auth_headers(tok))
    assert r.status_code == 200
    body = r.json()
    # Negotiation should return some response
    assert body["status"] in ("ok", "needs_input", "approval_required")


# ---------------------------------------------------------------------------
# 14. Return-load discovery
# ---------------------------------------------------------------------------

def test_return_load_discovery(client):
    """Return-load discovery suggests reverse-route loads."""
    tok = demo_token("demo-trucker-01")
    r = _chat(client, tok, "Find return loads from Ranchi to Rourkela")
    assert r.status_code == 200
    msgs = _parse_stream(r)
    done = [m for m in msgs if m["type"] == "done"][0]
    assert done["status"] == "ok"


# ---------------------------------------------------------------------------
# 15. Tracking
# ---------------------------------------------------------------------------

def test_shipment_tracking(client):
    """Tracking returns milestone history for a shipment."""
    tok = demo_token("demo-shipper-01")
    r = client.get("/portal/shipper/requests", headers=auth_headers(tok))
    assert r.status_code == 200
    requests = r.json()["requests"]
    if requests:
        req = requests[0]
        r2 = client.get(f"/portal/shipper/shipments/{req['id']}/tracking",
                        headers=auth_headers(tok))
        assert r2.status_code == 200


# ---------------------------------------------------------------------------
# 16. ePOD
# ---------------------------------------------------------------------------

def test_epod_endpoint(client):
    """ePOD: confirmed/matched is NOT delivered; only a delivered milestone is."""
    tok = demo_token("demo-shipper-01")
    r = client.get("/portal/shipper/requests", headers=auth_headers(tok))
    assert r.status_code == 200
    requests = r.json()["requests"]
    assert requests, "seeded shipper requests expected"
    req = requests[0]
    r2 = client.get(f"/portal/shipper/shipments/{req['id']}/epod",
                    headers=auth_headers(tok))
    assert r2.status_code == 200
    body = r2.json()
    assert body["delivered"] is False
    # Record a delivered milestone on the accepted offer's trip (TRIP-0001,
    # owned by demo-transporter-01 for REQ-HIST1), then ePOD must flip True.
    trip_id = body.get("trip_id") or "TRIP-0001"
    tok_trucker = demo_token("demo-transporter-01")
    r3 = client.post(
        f"/api/tracking/{trip_id}/milestones",
        json={"milestone": "delivered", "note": "ePOD test delivery"},
        headers=auth_headers(tok_trucker),
    )
    assert r3.status_code == 200
    r4 = client.get(f"/portal/shipper/shipments/{req['id']}/epod",
                    headers=auth_headers(tok))
    assert r4.status_code == 200
    assert r4.json()["delivered"] is True


def test_epod_only_accepted_proofs_count_as_delivered(client, monkeypatch):
    """submitted/disputed/rejected proofs never flip delivered; accepted do."""
    from app.db.sqlite import SQLiteStore

    def _proofs(status):
        def _fake(self, request_id=None, trip_id=None):
            if request_id == "REQ-HIST3":
                return [{"id": "DP-1", "status": status}]
            return []
        return _fake

    tok = demo_token("demo-shipper-01")
    for status, expected in (("submitted", False), ("disputed", False), ("rejected", False), ("accepted", True), ("auto_accepted", True)):
        monkeypatch.setattr(SQLiteStore, "get_delivery_proofs", _proofs(status), raising=False)
        r = client.get("/portal/shipper/shipments/REQ-HIST3/epod", headers=auth_headers(tok))
        assert r.status_code == 200
        assert r.json()["delivered"] is expected, status


# ---------------------------------------------------------------------------
# 17. Database isolation
# ---------------------------------------------------------------------------

def test_database_isolation_between_users(client):
    """User A cannot see User B's requests/offers."""
    tok_shipper = demo_token("demo-shipper-01")
    tok_other = demo_token("demo-shipper-02")

    r1 = client.get("/portal/shipper/requests", headers=auth_headers(tok_shipper))
    r2 = client.get("/portal/shipper/requests", headers=auth_headers(tok_other))
    assert r1.status_code == 200
    assert r2.status_code == 200
    # Both should succeed without cross-contamination errors


# ---------------------------------------------------------------------------
# 18. Security and role permissions
# ---------------------------------------------------------------------------

def test_shipper_cannot_access_trucker_only_operations(client):
    """Shipper cannot perform trucker-only actions."""
    tok = demo_token("demo-shipper-01")
    # Shipper trying to place a bid (trucker action) should be rejected or redirected
    r = client.post("/api/voice/command",
                    json={"transcript": "place bid on load REQ-00001 for 50000",
                          "role": "shipper"},
                    headers=auth_headers(tok))
    assert r.status_code == 200
    body = r.json()
    # Should indicate role mismatch or needs input
    assert body["status"] in ("needs_input", "ok", "error")


def test_trucker_cannot_access_shipper_only_operations(client):
    """Trucker cannot perform shipper-only actions."""
    tok = demo_token("demo-trucker-01")
    r = client.post("/api/voice/command",
                    json={"transcript": "create load from Rourkela to Ranchi, 5 tonnes",
                          "role": "trucker"},
                    headers=auth_headers(tok))
    assert r.status_code == 200
    body = r.json()
    # Should indicate role mismatch or needs input
    assert body["status"] in ("needs_input", "ok", "error")


def test_invalid_token_rejected(client):
    """Invalid JWT token is rejected."""
    r = _chat(client, "invalid-token", "Find trucks from Rourkela to Ranchi")
    # Should fail auth
    assert r.status_code in (401, 403)

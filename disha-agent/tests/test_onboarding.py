"""Onboarding profile + automatic AI memory seeding tests.

Covers POST /api/onboarding/complete, GET /api/onboarding/profile, memory
fact seeding (idempotent), EventStore visibility, and profile auto-fill in
LangGraph chat turns. Runs fully offline in demo mode."""
from __future__ import annotations

import json

import pytest

from app.events import EventStore

from .conftest import auth_headers, demo_token

SHIPPER_PROFILE = {
    "role": "shipper",
    "display_name": "Ramesh Agarwal",
    "company_or_fleet_name": "Agarwal Steel",
    "base_city": "Rourkela",
    "preferred_language": "Hindi",
    "cargo_or_truck_type": "Steel Coils",
    "typical_capacity_tons": 20,
    "preferred_corridors": ["Ranchi", "Kolkata"],
    "facilities": {"crane_loading": True, "gate_24x7": True, "weighbridge": False},
    "service_preference": "fastest_dispatch",
}

TRUCKER_PROFILE = {
    "role": "trucker",
    "display_name": "Suresh Meena",
    "company_or_fleet_name": "Meena Logistics",
    "base_city": "Ranchi",
    "preferred_language": "Hinglish",
    "cargo_or_truck_type": "12_Wheeler",
    "typical_capacity_tons": 20,
    "preferred_corridors": ["Rourkela", "Kolkata"],
    "facilities": {"gps_enabled": True, "tarpaulin_cover": True, "national_permit": True},
    "service_preference": "best_rate",
}


def _complete(client, tok, profile):
    return client.post("/api/onboarding/complete", json=profile, headers=auth_headers(tok))


def test_onboarding_complete_creates_profile_and_facts(client):
    tok = demo_token("demo-shipper-01")
    r = _complete(client, tok, SHIPPER_PROFILE)
    assert r.status_code == 200
    body = r.json()
    assert body["onboarding_completed"] is True
    assert body["role"] == "shipper"
    profile = body["profile"]
    assert profile["base_city"] == "Rourkela"
    assert profile["onboarding_completed"] is True
    assert profile["facilities"]["crane_loading"] is True
    assert profile["preferred_corridors"] == ["Ranchi", "Kolkata"]

    # Memory facts are seeded automatically
    facts = client.get("/memory", headers=auth_headers(tok)).json()["facts"]
    texts = [f["text"] for f in facts]
    assert any("Base location: Rourkela" in t and "crane loading" in t for t in texts)
    assert any("Usual cargo: 20T Steel Coils" in t for t in texts)
    assert any("Service priority: Fastest dispatch" in t for t in texts)
    assert any("Preferred routes: Ranchi, Kolkata" in t for t in texts)
    assert any("Prefers Hindi" in t for t in texts)

    # EventStore sees the onboarding_completed transition
    events = EventStore().list_for_user("demo-shipper-01")
    assert any(e["node"] == "onboarding" and e["status"] == "completed" for e in events)


def test_onboarding_profile_get(client):
    tok = demo_token("fresh-shipper-01")
    r = client.get("/api/onboarding/profile", headers=auth_headers(tok))
    assert r.status_code == 200
    assert r.json()["profile"] is None
    assert r.json()["onboarding_completed"] is False

    _complete(client, tok, SHIPPER_PROFILE)
    r = client.get("/api/onboarding/profile", headers=auth_headers(tok))
    body = r.json()
    assert body["onboarding_completed"] is True
    assert body["profile"]["role"] == "shipper"


def test_onboarding_complete_trucker_profile_and_facts(client):
    tok = demo_token("demo-transporter-01")
    r = _complete(client, tok, TRUCKER_PROFILE)
    assert r.status_code == 200
    profile = r.json()["profile"]
    assert profile["role"] == "trucker"
    assert profile["facilities"]["gps_enabled"] is True

    texts = [f["text"] for f in client.get("/memory", headers=auth_headers(tok)).json()["facts"]]
    assert any("Usual truck: 12_Wheeler (20T max)" in t for t in texts)
    assert any("live GPS" in t for t in texts)
    assert any("Service priority: Best rate" in t for t in texts)


def test_onboarding_recomplete_does_not_duplicate_facts(client):
    tok = demo_token("demo-shipper-01")
    _complete(client, tok, SHIPPER_PROFILE)
    _complete(client, tok, SHIPPER_PROFILE)
    facts = client.get("/memory", headers=auth_headers(tok)).json()["facts"]
    base_facts = [f for f in facts if "Base location: Rourkela" in f["text"]]
    assert len(base_facts) == 1
    cargo_facts = [f for f in facts if "Usual cargo: 20T Steel Coils" in f["text"]]
    assert len(cargo_facts) == 1


def _parse_stream(resp):
    return [json.loads(line) for line in resp.text.strip().splitlines() if line.strip()]


def test_chat_autofills_missing_origin_from_profile(client):
    tok = demo_token("demo-shipper-01")
    _complete(client, tok, SHIPPER_PROFILE)

    # No origin spoken; profile base city Rourkela must fill it and the
    # search must run on the real corridor.
    r = client.post("/chat", json={"message": "find truck to Ranchi 8 ton tomorrow"},
                    headers=auth_headers(tok))
    assert r.status_code == 200
    done = [m for m in _parse_stream(r) if m["type"] == "done"][0]
    assert done["status"] == "ok"
    assert done["auto_filled"] is not None
    assert done["auto_filled"].get("origin") == "Rourkela"
    assert done["candidates"], "expected candidates on Rourkela -> Ranchi"
    assert any("rourkela" in (c["origin_city"] or "").lower() for c in done["candidates"])


def test_chat_autofills_cargo_and_weight_from_profile(client):
    tok = demo_token("demo-shipper-01")
    profile = dict(SHIPPER_PROFILE)
    profile["base_city"] = "Rourkela"
    _complete(client, tok, profile)

    r = client.post("/chat", json={"message": "create a request Rourkela se Ranchi kal"},
                    headers=auth_headers(tok))
    done = [m for m in _parse_stream(r) if m["type"] == "done"][0]
    assert done["status"] == "approval_required"
    pa = done["pending_action"]
    assert pa["type"] == "create_shipment_request"
    # cargo + weight auto-filled from profile
    assert pa["payload"]["goods"].lower() == "steel coils"
    assert pa["payload"]["weight_tonnes"] == 20
    assert done["auto_filled"].get("goods") == "Steel Coils"
    assert done["auto_filled"].get("weight_tonnes") == 20
    assert "(using your saved profile)" in pa["summary"]


def test_chat_without_profile_unchanged(client):
    tok = demo_token("fresh-shipper-02")  # no profile
    r = client.post("/chat", json={"message": "find truck to Ranchi 8 ton tomorrow"},
                    headers=auth_headers(tok))
    done = [m for m in _parse_stream(r) if m["type"] == "done"][0]
    # No profile: nothing is auto-filled; the single mentioned city is
    # treated as both ends (pre-existing demo behavior), so no candidates.
    assert done["auto_filled"] is None
    assert done["candidates"] == []


def test_voice_command_autofills_origin_from_profile(client):
    tok = demo_token("demo-shipper-01")
    _complete(client, tok, SHIPPER_PROFILE)

    # No origin spoken: the saved home base must fill it, and Disha must say
    # so explicitly while still asking for the missing destination.
    r = client.post(
        "/api/voice/command",
        json={"transcript": "create a load 10 ton cement kal", "role": "shipper"},
        headers=auth_headers(tok),
    )
    assert r.status_code == 200
    body = r.json()
    assert body["voice_payload"]["origin"] == "Rourkela"
    # Spoken material is never overwritten by the profile default.
    assert body["voice_payload"]["material"].lower() == "cement"
    assert "saved profile" in body["reply"].lower()
    assert "destination" in body["missing_fields"]
    assert body["auto_filled"]["origin"] == "Rourkela"

"""Role-aware browse flows.

Truckers ask "loads dikhao" from wherever their truck is; shippers ask for
trucks on a route. These tests pin: voice mishear correction, trucker
origin-only search, anywhere browse with a count, number selection ->
price question -> offer approval staging, and role-hint routing.
"""
from __future__ import annotations

import json

from app.providers.demo import DemoProvider
from app.voice import normalize_freight_transcript
from .conftest import auth_headers, demo_token


def test_notes_mishear_becomes_loads():
    t = normalize_freight_transcript("find notes for me")
    assert "loads" in t
    t2 = normalize_freight_transcript("notes dhundh raha hu")
    assert "loads" in t2
    # Demo planner now sees a load search instead of a generic chat.
    plan = DemoProvider().plan(t)
    assert plan["action"] == "find_load"


def test_trucker_no_location_asks_truck_location(client):
    r = client.post(
        "/chat",
        json={"message": "loads dhundho", "lang": "hi", "role": "trucker"},
        headers=auth_headers(demo_token("demo-trucker-role1")),
    )
    assert r.status_code == 200, r.text
    assert "truck abhi kahan hai" in r.text


def test_trucker_origin_only_lists_loads_any_destination(client):
    r = client.post(
        "/chat",
        json={
            "message": "Meri truck Rourkela me hai, loads dikhao",
            "lang": "hi",
            "role": "trucker",
        },
        headers=auth_headers(demo_token("demo-trucker-role2")),
    )
    assert r.status_code == 200, r.text
    lines = [json.loads(x) for x in r.text.strip().splitlines() if x.strip()]
    done = [o for o in lines if o.get("type") == "done"][0]
    assert done["status"] == "ok"
    assert done["search_mode"] == "find_load"
    assert len(done["candidates"]) >= 1
    # Seed loads leaving Rourkela must be in the list (stored lowercase).
    assert any(c["origin_city"].lower() == "rourkela" for c in done["candidates"])


def test_anywhere_browse_with_count(client):
    r = client.post(
        "/chat",
        json={
            "message": "kahin se bhi 5 loads dikhao",
            "lang": "hi",
            "role": "trucker",
            "thread_id": "thr-browse-5",
        },
        headers=auth_headers(demo_token("demo-trucker-role3")),
    )
    assert r.status_code == 200, r.text
    lines = [json.loads(x) for x in r.text.strip().splitlines() if x.strip()]
    done = [o for o in lines if o.get("type") == "done"][0]
    assert done["status"] == "ok"
    assert len(done["candidates"]) == 5


def test_selection_by_number_then_price_then_approval(client):
    tid = "thr-select-1"
    user = "demo-trucker-select"

    def chat(message):
        r = client.post(
            "/chat",
            json={"message": message, "lang": "hi", "role": "trucker", "thread_id": tid},
            headers=auth_headers(demo_token(user)),
        )
        assert r.status_code == 200, r.text
        objs = [json.loads(x) for x in r.text.strip().splitlines() if x.strip()]
        done = [o for o in objs if o.get("type") == "done"][0]
        reply = "".join(o.get("text", "") for o in objs if o.get("type") == "chunk")
        return reply, done

    _reply1, done1 = chat("Meri truck Rourkela me hai, loads dikhao")
    assert done1["status"] == "ok"
    assert len(done1["candidates"]) >= 2

    reply2, done2 = chat("dusra wala")
    assert "bhada offer" in reply2

    reply3, done3 = chat("50000")
    assert done3["approval_required"] is True
    assert done3["pending_action"]["type"] == "create_transporter_offer"


def test_unknown_city_slot_answer_completes_route(client):
    tid = "thr-unknown-city"
    user = "demo-shipper-unknown"

    def chat(message):
        r = client.post(
            "/chat",
            json={"message": message, "lang": "hi", "thread_id": tid},
            headers=auth_headers(demo_token(user)),
        )
        assert r.status_code == 200, r.text
        objs = [json.loads(x) for x in r.text.strip().splitlines() if x.strip()]
        done = [o for o in objs if o.get("type") == "done"][0]
        reply = "".join(o.get("text", "") for o in objs if o.get("type") == "chunk")
        return reply, done

    reply1, _ = chat("Mujhe Ranchi ke liye truck chahiye")
    assert "Loading kahan se hai" in reply1
    # Delhi is not a seed corridor city, but it IS the user's answer:
    # DISHA must accept it as pickup and move on, not loop the question.
    reply2, done2 = chat("delhi")
    assert "Loading kahan se hai" not in reply2
    assert done2["status"] == "ok"


def test_trucker_post_trip_flow(client):
    tid = "thr-post-trip"
    user = "demo-trucker-trip"

    def chat(message):
        r = client.post(
            "/chat",
            json={"message": message, "lang": "hi", "role": "trucker", "thread_id": tid},
            headers=auth_headers(demo_token(user)),
        )
        assert r.status_code == 200, r.text
        objs = [json.loads(x) for x in r.text.strip().splitlines() if x.strip()]
        done = [o for o in objs if o.get("type") == "done"][0]
        reply = "".join(o.get("text", "") for o in objs if o.get("type") == "chunk")
        return reply, done

    reply1, done1 = chat("Meri trip post karo")
    assert "kahan se chalegi" in reply1
    reply2, done2 = chat("Rourkela")
    assert "kahan tak jayegi" in reply2
    reply3, done3 = chat("Delhi")
    # Live trips cannot post without vehicle details, capacity, date, and
    # rate, so DISHA must ask for each instead of staging a trip that would
    # fail at execution.
    assert done3["approval_required"] is False
    assert "gaadi" in reply3.lower() or "vehicle" in reply3.lower()
    reply4, done4 = chat("open body")
    assert done4["approval_required"] is False
    assert "number" in reply4.lower()
    reply5, done5 = chat("OD02XY9999")
    assert done5["approval_required"] is False
    reply6, done6 = chat("10 tonne khali hai")
    assert done6["approval_required"] is False
    reply7, done7 = chat("kal")
    assert done7["approval_required"] is False
    reply8, done8 = chat("3000 rupees per tonne")
    assert done8["approval_required"] is True
    assert done8["pending_action"]["type"] == "create_trip"
    assert done8["pending_action"]["payload"]["vehicle_number"] == "OD02XY9999"


def test_role_mismatch_shipper_saying_loads_gets_load_flow(client):
    r = client.post(
        "/chat",
        json={
            "message": "load dhundho, Rourkela se",
            "lang": "hi",
            "role": "shipper",
        },
        headers=auth_headers(demo_token("demo-mismatch-1")),
    )
    assert r.status_code == 200, r.text
    lines = [json.loads(x) for x in r.text.strip().splitlines() if x.strip()]
    done = [o for o in lines if o.get("type") == "done"][0]
    assert done["search_mode"] == "find_load"

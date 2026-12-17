"""Regression tests for the repeated "Loading kahan se hai?" voice loop.

Causes covered:
- Voice city spellings (Devanagari, one-letter-off) not recognized.
- Short slot answers losing the rest of the route between turns.
"""
from __future__ import annotations

import json

from app.geo import find_cities_in_text, normalize_city_name
from app.providers.demo import DemoProvider
from app.voice import normalize_freight_transcript
from .conftest import auth_headers, demo_token


def test_normalize_city_devanagari_and_misspellings():
    assert normalize_city_name("राउरकेला") == "Rourkela"
    assert normalize_city_name("रांची") == "Ranchi"
    assert normalize_city_name("raurkela") == "Rourkela"
    assert normalize_city_name("kolkatta") == "Kolkata"


def test_find_cities_in_hindi_text():
    found = find_cities_in_text("मुझे राउरकेला से रांची ट्रक चाहिए")
    assert found == ["Rourkela", "Ranchi"]
    assert find_cities_in_text("raurkela to ranchi") == ["Rourkela", "Ranchi"]


def test_demo_planner_hindi_route_no_false_clarification():
    plan = DemoProvider().plan("मुझे राउरकेला से रांची ट्रक चाहिए, 8 tonne, kal")
    assert plan["action"] in ("find_truck", "create_request")
    assert plan.get("origin") == "Rourkela"
    assert plan.get("destination") == "Ranchi"
    assert "Loading kahan se hai" not in (plan.get("clarification") or "")


def test_voice_normalizer_fuzzy_cities():
    t = normalize_freight_transcript("raurkela se ranachi truck chahiye")
    assert "Rourkela" in t
    t2 = normalize_freight_transcript("राउरकेला से रांची")
    assert "Rourkela" in t2 and "Ranchi" in t2


def _chat(client, message, thread_id, user_id, lang="hi"):
    r = client.post(
        "/chat",
        json={"message": message, "thread_id": thread_id, "lang": lang},
        headers=auth_headers(demo_token(user_id)),
    )
    assert r.status_code == 200, r.text
    reply = ""
    done = None
    for line in r.text.strip().splitlines():
        if not line.strip():
            continue
        obj = json.loads(line)
        if obj.get("type") == "chunk":
            reply += obj.get("text", "")
        elif obj.get("type") == "done":
            done = obj
    assert done is not None
    return reply, done


def test_multiturn_destination_first_then_origin_completes_route(client):
    tid = "thr-multiturn-1"
    reply1, done1 = _chat(
        client, "Mujhe Ranchi ke liye truck chahiye, 8 tonne", tid, "demo-shipper-mt1")
    # First turn correctly asks for pickup because origin is unknown.
    assert "Loading kahan se hai" in reply1 or "pickup" in reply1.lower()

    reply2, done2 = _chat(client, "Rourkela", tid, "demo-shipper-mt1")
    # The loop bug: DISHA asked pickup again despite the answer.
    assert "Loading kahan se hai" not in reply2
    assert done2.get("status") in ("ok", "approval_required", "done")


def test_completed_route_not_reused_for_new_request(client):
    tid = "thr-multiturn-3"
    reply1, done1 = _chat(
        client,
        "Mujhe Rourkela se Ranchi truck chahiye, 8 tonne",
        tid,
        "demo-shipper-mt3",
    )
    assert done1.get("status") == "ok"
    # A fresh command with no cities must ask again, not replay the old
    # route/results (sticky-merge bug made DISHA repeat itself).
    reply2, done2 = _chat(client, "Mujhe ek truck chahiye", tid, "demo-shipper-mt3")
    assert "Loading kahan se hai" in reply2


def test_multiturn_full_hindi_sentence_first_turn(client):
    reply, done = _chat(
        client,
        "मुझे राउरकेला से रांची ट्रक चाहिए, 8 tonne ispat, kal",
        "thr-multiturn-2",
        "demo-shipper-mt2",
    )
    assert done.get("status") == "ok"
    assert "Loading kahan se hai" not in reply

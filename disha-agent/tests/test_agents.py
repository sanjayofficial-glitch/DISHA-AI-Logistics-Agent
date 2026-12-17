"""Tests for the new multi-agent DISHA nodes (LS-01, LS-03, LS-05, Cargo Compatibility,
supervisor) and the Ollama provider. All tests use mocked providers — no network,
no API keys, no paid services required."""
from __future__ import annotations

from unittest.mock import patch

import pytest

from app.nodes import (
    cargo_compatibility,
    ls01_shipper_intake,
    ls03_address_normalization,
    ls05_matchmaker,
    supervisor,
)
from app.nodes import _load_cities, _normalize_city_name
from app.providers.ollama import OllamaProvider, is_ollama_available
from app.tools.compatibility import (
    categorize_goods,
    check_compatibility,
    filter_candidates,
)
from app.state import DishaState


# ---------------------------------------------------------------------------
# LS-03 Address Normalization
# ---------------------------------------------------------------------------

def test_load_cities_returns_map():
    cities = _load_cities()
    assert "rourkela" in cities
    assert cities["rourkela"] == "Rourkela"
    assert cities["ranchi"] == "Ranchi"
    assert cities["kolkata"] == "Kolkata"


def test_normalize_city_name_canonicalizes():
    assert _normalize_city_name("rourkela") == "Rourkela"
    assert _normalize_city_name("Rourkela") == "Rourkela"
    assert _normalize_city_name("  ROURKELA  ") == "Rourkela"
    assert _normalize_city_name("calcutta") == "Kolkata"
    assert _normalize_city_name("tatanagar") == "Jamshedpur"
    assert _normalize_city_name("unknown_city_xyz") == "unknown_city_xyz"
    assert _normalize_city_name(None) is None
    assert _normalize_city_name("") is None


def test_ls03_normalization_sets_state():
    state: DishaState = {
        "thread_id": "thr-1",
        "user_id": "u1",
        "message": "Rourkela se Ranchi",
        "intent": {"action": "find_truck", "origin": "rourkela", "destination": "ranchi"},
    }
    result = ls03_address_normalization(state)
    assert result["normalized_origin"] == "Rourkela"
    assert result["normalized_destination"] == "Ranchi"
    assert result["intent"]["origin"] == "Rourkela"
    assert result["intent"]["destination"] == "Ranchi"
    assert "ls03_address_normalization" in result["agent_chain"]


# ---------------------------------------------------------------------------
# LS-01 Shipper Intake
# ---------------------------------------------------------------------------

def _make_state(message: str = "Rourkela se Ranchi, 8 ton, kal") -> DishaState:
    return {
        "thread_id": "thr-1",
        "user_id": "u1",
        "message": message,
    }


class FakeOllamaProvider:
    name = "ollama"

    def __init__(self, return_value: dict | None = None, should_fail: bool = False):
        self._return = return_value or {}
        self._should_fail = should_fail

    def complete(self, system: str, user: str) -> str:
        if self._should_fail:
            raise RuntimeError("ollama boom")
        return str(self._return.get("response", ""))

    def complete_structured(self, system: str, user: str, schema: dict) -> dict:
        if self._should_fail:
            raise RuntimeError("ollama boom")
        return dict(self._return)


def test_ls01_intake_ollama_structured():
    fake = FakeOllamaProvider(return_value={
        "action": "find_truck",
        "origin": "Rourkela",
        "destination": "Ranchi",
        "goods": "Industrial goods",
        "weight_tonnes": 8,
        "pickup_date": "2026-12-04",
        "summary": "Find trucks Rourkela → Ranchi",
    })
    with patch("app.nodes.get_provider", return_value=fake):
        state = _make_state()
        result = ls01_shipper_intake(state)
    assert result["status"] == "ok"
    assert result["intent"]["action"] == "find_truck"
    assert result["intent"]["origin"] == "Rourkela"
    assert result["intent"]["destination"] == "Ranchi"
    assert result["intent"]["weight_tonnes"] == 8
    assert result["provider"] == "ollama"
    assert "ls01_shipper_intake" in result["agent_chain"]


def test_ls01_intake_ollama_failure_falls_back_to_demo():
    fake = FakeOllamaProvider(should_fail=True)
    with patch("app.nodes.get_provider", return_value=fake):
        state = _make_state()
        result = ls01_shipper_intake(state)
    # Falls back to demo planner — honest, labeled, never fake
    assert result["status"] == "ok"
    assert result["provider"] == "demo"
    assert result["intent"]["action"] == "find_truck"


def test_ls01_intake_missing_fields_asks_clarification():
    fake = FakeOllamaProvider(return_value={
        "action": "find_truck",
        "origin": None,
        "destination": "Ranchi",
        "clarification": "Where is pickup?",
        "missing_fields": ["origin"],
    })
    with patch("app.nodes.get_provider", return_value=fake):
        # Message names only the destination; origin is genuinely missing,
        # so the clarification must survive deterministic city backfill.
        state = _make_state("Mujhe Ranchi ke liye truck chahiye")
        result = ls01_shipper_intake(state)
    assert result["status"] == "needs_input"
    # Hindi message -> Hindi clarification (LLM English question replaced).
    assert "Loading kahan se hai" in result["reply"]
    assert result["pending_action"] is None


def test_ls01_intake_unparseable_asks_for_details():
    with patch("app.nodes.get_provider", return_value=FakeOllamaProvider(should_fail=True)):
        with patch("app.nodes.get_fallback_provider", return_value=None):
            state = _make_state("asdfghjkl qwerty")
            result = ls01_shipper_intake(state)
    assert result["status"] == "needs_input"
    assert result["reply"]  # a clarification question is asked
    assert result["pending_action"] is None


# ---------------------------------------------------------------------------
# Supervisor routing
# ---------------------------------------------------------------------------

def test_supervisor_routes_to_shipper_intake():
    state: DishaState = {"thread_id": "t1", "user_id": "u1", "message": "Rourkela to Ranchi 8 tonne truck"}
    result = supervisor(state)
    assert result["supervisor_route"] == "shipper_intake"
    assert "supervisor" in result["agent_chain"]


def test_supervisor_routes_general_chat_to_understand():
    state: DishaState = {"thread_id": "t1", "user_id": "u1", "message": "hello how are you"}
    result = supervisor(state)
    assert result["supervisor_route"] == "general_chat"
    assert result["intent"]["action"] == "chat"


def test_supervisor_routes_remember_to_understand():
    state: DishaState = {"thread_id": "t1", "user_id": "u1", "message": "remember that I prefer trailers"}
    result = supervisor(state)
    assert result["supervisor_route"] == "general_chat"


# ---------------------------------------------------------------------------
# LS-05 Matchmaker + Cargo Compatibility
# ---------------------------------------------------------------------------

def _make_match_state() -> DishaState:
    return {
        "thread_id": "thr-1",
        "user_id": "u1",
        "message": "Rourkela to Ranchi 8 tonnes",
        "intent": {
            "action": "find_truck",
            "origin": "Rourkela",
            "destination": "Ranchi",
            "weight_tonnes": 8,
            "goods": "Industrial goods",
        },
        "normalized_origin": "Rourkela",
        "normalized_destination": "Ranchi",
    }


def test_ls05_matchmaker_returns_ranked_candidates():
    state = _make_match_state()
    result = ls05_matchmaker(state)
    assert result["status"] == "ok"
    assert len(result["candidates"]) > 0
    assert result["candidates"][0]["total_score"] > 0
    assert result["search_mode"] == "find_truck"
    assert result["match_summary"]
    assert "ls05_matchmaker" in result["agent_chain"]


def test_ls05_matchmaker_empty_results():
    state = _make_match_state()
    state["intent"]["origin"] = "Nowhere"
    state["intent"]["destination"] = "Xyz"
    state["normalized_origin"] = "Nowhere"
    state["normalized_destination"] = "Xyz"
    result = ls05_matchmaker(state)
    assert result["status"] == "ok"
    assert result["candidates"] == []
    assert "no matching" in result["reply"].lower()


def test_cargo_compatibility_filters_blocked():
    state = _make_match_state()
    # First run matchmaker to get candidates
    state = ls05_matchmaker(state)
    assert len(state["candidates"]) > 0

    # Now run cargo compatibility
    result = cargo_compatibility(state)
    assert "compatibility_check" in result
    assert result["compatibility_check"]["total_before"] == len(state["candidates"])
    assert result["compatibility_check"]["total_after"] <= result["compatibility_check"]["total_before"]
    assert "ls05_matchmaker" in result["agent_chain"]
    assert "cargo_compatibility" in result["agent_chain"]


# ---------------------------------------------------------------------------
# Compatibility matrix
# ---------------------------------------------------------------------------

def test_categorize_goods():
    assert categorize_goods("steel") == "HEAVY_STEEL_METALLURGICAL"
    assert categorize_goods("TMT rebars") == "HEAVY_STEEL_METALLURGICAL"
    assert categorize_goods("ceramic tiles") == "FRAGILE_CERAMICS_GLASS"
    assert categorize_goods("chemicals") == "HAZARDOUS_CHEMICALS_OILS"
    assert categorize_goods("rice") == "PACKAGED_FMCG_FOOD_GRAINS"
    assert categorize_goods("electronics") == "HIGH_VALUE_ELECTRONICS"
    assert categorize_goods("unknown stuff") is None
    assert categorize_goods(None) is None


def test_compatibility_matrix_blocked_pairs():
    # Heavy steel + fragile ceramics = strictly blocked
    r = check_compatibility("steel beams", "ceramic tiles")
    assert r["status"] == "STRICTLY BLOCKED"
    assert r["blocked"] is True

    # Fragile ceramics + hazardous chemicals = strictly blocked
    r = check_compatibility("ceramic tiles", "industrial chemicals")
    assert r["status"] == "STRICTLY BLOCKED"
    assert r["blocked"] is True

    # Heavy steel + hazardous chemicals = allowed (with containment)
    r = check_compatibility("steel beams", "industrial chemicals")
    assert r["status"] == "ALLOWED"
    assert r["blocked"] is False

    # Unknown categories = neutral
    r = check_compatibility("unknown widget", "unknown gizmo")
    assert r["status"] == "NEUTRAL"
    assert r["blocked"] is False


def test_filter_candidates_removes_blocked():
    candidates = [
        {"id": "T-1", "extra": {"goods": "steel beams"}},
        {"id": "T-2", "extra": {"goods": "ceramic tiles"}},
        {"id": "T-3", "extra": {"goods": "rice"}},
    ]
    result = filter_candidates(candidates, "ceramic tiles")
    # Ceramic + steel = blocked; ceramic + ceramic = allowed; ceramic + rice = conditional
    assert result["total_before"] == 3
    assert result["total_blocked"] == 1  # T-1 steel blocked against ceramic shipment
    assert result["total_after"] == 2
    ids = {c["id"] for c in result["candidates"]}
    assert ids == {"T-2", "T-3"}


# ---------------------------------------------------------------------------
# Ollama provider
# ---------------------------------------------------------------------------

def test_ollama_provider_not_available_without_server():
    # Ollama is not running in this environment
    assert is_ollama_available() is False

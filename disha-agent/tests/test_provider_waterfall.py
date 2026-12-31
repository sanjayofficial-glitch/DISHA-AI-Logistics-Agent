"""Provider waterfall tests — fallback order, 429/transport handling, and
honesty stamps. Everything runs offline with zero API keys."""
from __future__ import annotations

import json

import pytest

from app import providers as providers_mod
from app.config import settings
from app.providers import (
    DemoProvider,
    ProviderError,
    complete_structured_with_waterfall,
    complete_with_waterfall,
    get_provider,
)
from app.providers.base import BaseProvider

from .conftest import auth_headers, demo_token


class Failing429Provider(BaseProvider):
    name = "failing429"

    def complete(self, system: str, user: str) -> str:
        raise ProviderError("HTTP 429")


class FailingTransportProvider(BaseProvider):
    name = "failing_transport"

    def complete(self, system: str, user: str) -> str:
        raise ProviderError("transport error: ConnectError")


class OkProvider(BaseProvider):
    name = "ok"

    def complete(self, system: str, user: str) -> str:
        return "hello from ok"


class PlainProvider(BaseProvider):
    """No native `complete_structured` override; the BaseProvider default
    parses JSON from complete() output."""

    name = "plain"

    def complete(self, system: str, user: str) -> str:
        return "{}"


def test_get_provider_demo_when_no_keys():
    provider = get_provider()
    assert isinstance(provider, DemoProvider)
    assert settings.demo_mode is True


def test_get_provider_chain_order_with_gnani_first(monkeypatch):
    monkeypatch.setattr(settings, "gnani_api_key", "test-key")
    monkeypatch.setattr(settings, "gemini_api_key", "g-key")
    monkeypatch.setattr(settings, "groq_api_key", None)
    monkeypatch.setattr(settings, "openrouter_api_key", None)
    try:
        assert get_provider().name == "gnani"
        fb = providers_mod.get_fallback_provider()
        assert fb is not None and fb.name == "gemini"
    finally:
        monkeypatch.undo()


def test_waterfall_falls_down_on_429(monkeypatch):
    monkeypatch.setattr(
        providers_mod, "_provider_chain",
        lambda: [Failing429Provider(), OkProvider(), DemoProvider()],
    )
    result = complete_with_waterfall("s", "u")
    assert result.llm_provider == "ok"
    assert result.demo_mode is False
    assert result.text == "hello from ok"
    assert result.attempts == ["failing429", "ok"]


def test_waterfall_falls_down_on_transport_error(monkeypatch):
    monkeypatch.setattr(
        providers_mod, "_provider_chain",
        lambda: [FailingTransportProvider(), DemoProvider()],
    )
    result = complete_with_waterfall("s", "u")
    assert result.llm_provider == "demo"
    assert result.demo_mode is True
    assert result.text  # demo always produces honest text


def test_waterfall_all_fail_falls_to_demo(monkeypatch):
    monkeypatch.setattr(
        providers_mod, "_provider_chain",
        lambda: [Failing429Provider()],
    )
    result = complete_with_waterfall("s", "u")
    assert result.llm_provider == "demo"
    assert result.demo_mode is True
    assert result.text


def test_structured_waterfall_uses_base_json_parse_without_native_structured(monkeypatch):
    # Every BaseProvider now supports structured extraction via JSON parsed
    # from complete(); a plain provider returning "{}" is used directly
    # instead of being skipped down to demo.
    monkeypatch.setattr(
        providers_mod, "_provider_chain",
        lambda: [PlainProvider()],
    )
    result = complete_structured_with_waterfall("s", "u", {})
    assert result.llm_provider == "plain"
    assert result.demo_mode is False
    assert result.data == {}


def test_structured_waterfall_uses_first_structured_success(monkeypatch):
    class StructuredOkProvider(PlainProvider):
        name = "structured_ok"

        def complete_structured(self, system: str, user: str, schema: dict) -> dict:
            return {"action": "find_truck"}

    monkeypatch.setattr(
        providers_mod, "_provider_chain",
        lambda: [Failing429Provider(), StructuredOkProvider(), DemoProvider()],
    )
    result = complete_structured_with_waterfall("s", "u", {})
    assert result.llm_provider == "structured_ok"
    assert result.demo_mode is False
    assert result.data == {"action": "find_truck"}


def _cloud_provider(monkeypatch, kind: str, reply: str, seen: list):
    """Build a real Gemini/Groq provider instance with mocked complete()."""
    if kind == "gemini":
        from app.providers.gemini import GeminiProvider
        monkeypatch.setattr(settings, "gemini_api_key", "test-key")
        provider = GeminiProvider()
    else:
        from app.providers.groq import GroqProvider
        monkeypatch.setattr(settings, "groq_api_key", "test-key")
        provider = GroqProvider()

    def _complete(system, user):
        seen.append(user)
        return reply

    provider.complete = _complete  # type: ignore[method-assign]
    return provider


def test_gemini_complete_structured_strips_fences(monkeypatch):
    seen: list = []
    provider = _cloud_provider(monkeypatch, "gemini", '```json\n{"action": "find_truck"}\n```', seen)
    try:
        data = provider.complete_structured("s", "find trucks", {"action": "str"})
        assert data == {"action": "find_truck"}
        assert "ONLY a JSON object" in seen[0]
    finally:
        monkeypatch.undo()


def test_groq_complete_structured_strips_fences(monkeypatch):
    seen: list = []
    provider = _cloud_provider(monkeypatch, "groq", '```\n{"action": "find_load"}\n```', seen)
    try:
        data = provider.complete_structured("s", "find loads", {"action": "str"})
        assert data == {"action": "find_load"}
        assert "ONLY a JSON object" in seen[0]
    finally:
        monkeypatch.undo()


def test_structured_waterfall_invokes_gemini_before_demo(monkeypatch):
    seen: list = []
    gemini = _cloud_provider(monkeypatch, "gemini", '{"action": "find_truck"}', seen)
    try:
        monkeypatch.setattr(
            providers_mod, "_provider_chain",
            lambda: [gemini, DemoProvider()],
        )
        result = complete_structured_with_waterfall("s", "u", {})
        assert result.llm_provider == "gemini"
        assert result.demo_mode is False
        assert result.data == {"action": "find_truck"}
        assert result.attempts == ["gemini"]
    finally:
        monkeypatch.undo()


def test_structured_waterfall_invokes_groq_before_demo(monkeypatch):
    seen: list = []
    groq = _cloud_provider(monkeypatch, "groq", '{"action": "find_load"}', seen)
    try:
        monkeypatch.setattr(
            providers_mod, "_provider_chain",
            lambda: [groq, DemoProvider()],
        )
        result = complete_structured_with_waterfall("s", "u", {})
        assert result.llm_provider == "groq"
        assert result.demo_mode is False
        assert result.data == {"action": "find_load"}
        assert result.attempts == ["groq"]
    finally:
        monkeypatch.undo()


def test_structured_waterfall_falls_back_when_cloud_returns_invalid_json(monkeypatch):
    seen: list = []
    gemini = _cloud_provider(monkeypatch, "gemini", "no json here", seen)
    try:
        monkeypatch.setattr(
            providers_mod, "_provider_chain",
            lambda: [gemini, DemoProvider()],
        )
        result = complete_structured_with_waterfall("s", "Find trucks from Rourkela to Ranchi", {})
        assert result.llm_provider == "demo"
        assert result.attempts == ["gemini", "demo"]
    finally:
        monkeypatch.undo()


def test_chat_done_payload_has_provider_stamps(client):
    tok = demo_token("demo-shipper-01")
    r = client.post("/chat", json={"message": "help"}, headers=auth_headers(tok))
    assert r.status_code == 200
    msgs = [json.loads(x) for x in r.text.strip().splitlines() if x.strip()]
    done = [m for m in msgs if m["type"] == "done"][0]
    # Honesty rule: exact provider stamps must be present and accurate.
    assert done["llm_provider"] == "demo"
    assert "stt_provider" in done
    assert "tts_provider" in done
    assert done["demo_mode"] is True

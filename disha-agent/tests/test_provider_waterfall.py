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

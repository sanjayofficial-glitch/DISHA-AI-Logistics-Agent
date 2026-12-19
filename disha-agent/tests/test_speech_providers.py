"""Speech provider contract tests — Sarvam (Saaras/Bulbul), Gnani
(Prisma/Timbre on api.vachana.ai) and Groq Whisper.

Everything is mocked at the httpx layer: no network, no real keys.
The shapes asserted here match each provider's documented REST API.
"""
from __future__ import annotations

import base64

import httpx
import pytest

from app import providers as providers_mod
from app.config import settings
from app.providers import (
    GnaniSTTProvider,
    GnaniTTSProvider,
    GroqSTTProvider,
    ProviderError,
    synthesize_with_waterfall,
    transcribe_with_waterfall,
)
from app.providers.sarvam import SarvamSTTProvider, SarvamTTSProvider


def _capture(monkeypatch, handler):
    captured: dict = {}

    def fake_post(url, headers=None, files=None, data=None, json=None, timeout=None, **kwargs):
        captured.update(url=url, headers=headers or {}, files=files or {}, data=data or {}, json=json or {})
        return handler(url, captured)

    monkeypatch.setattr(httpx, "post", fake_post)
    return captured


def _no_speech_keys(monkeypatch):
    monkeypatch.setattr(settings, "gnani_api_key", None)
    monkeypatch.setattr(settings, "groq_api_key", None)
    monkeypatch.setattr(settings, "sarvam_api_key", None)
    monkeypatch.setattr(settings, "stt_primary_provider", None)
    monkeypatch.setattr(settings, "tts_primary_provider", None)


# ---------------------------------------------------------------------------
# Sarvam
# ---------------------------------------------------------------------------
def test_sarvam_stt_sends_saaras_mode_and_in_language_code(monkeypatch):
    monkeypatch.setattr(settings, "sarvam_api_key", "sarvam-test-key")
    captured = _capture(
        monkeypatch,
        lambda url, cap: httpx.Response(200, json={"transcript": "नमस्ते", "language_code": "hi-IN"}),
    )
    text = SarvamSTTProvider().transcribe(b"fake-wav", "recording.wav", language="hi")
    assert text == "नमस्ते"
    assert captured["url"] == settings.sarvam_stt_url
    assert captured["headers"] == {"api-subscription-key": "sarvam-test-key"}
    assert captured["data"]["model"] == "saaras:v4"
    assert captured["data"]["mode"] == "transcribe"
    assert captured["data"]["language_code"] == "hi-IN"
    assert captured["files"]["file"][2] == "audio/wav"


def test_sarvam_stt_od_language_code(monkeypatch):
    monkeypatch.setattr(settings, "sarvam_api_key", "sarvam-test-key")
    captured = _capture(
        monkeypatch,
        lambda url, cap: httpx.Response(200, json={"transcript": "ନମସ୍କାର"}),
    )
    SarvamSTTProvider().transcribe(b"fake", "clip.webm", language="od")
    assert captured["data"]["language_code"] == "od-IN"


def test_sarvam_tts_reads_audios_array(monkeypatch):
    monkeypatch.setattr(settings, "sarvam_api_key", "sarvam-test-key")
    wav_b64 = base64.b64encode(b"RIFFfake-wav").decode()
    captured = _capture(
        monkeypatch,
        lambda url, cap: httpx.Response(200, json={"audios": [wav_b64]}),
    )
    result = SarvamTTSProvider().synthesize("Namaste", language="en")
    assert result["tts_provider"] == "sarvam_tts"
    assert result["audio_b64"] == wav_b64
    assert captured["json"]["language_code"] == "en-IN"
    assert captured["json"]["text"] == "Namaste"
    assert captured["headers"]["api-subscription-key"] == "sarvam-test-key"


def test_sarvam_tts_without_audio_raises_for_waterfall(monkeypatch):
    monkeypatch.setattr(settings, "sarvam_api_key", "sarvam-test-key")
    _capture(monkeypatch, lambda url, cap: httpx.Response(200, json={"audios": []}))
    with pytest.raises(ProviderError):
        SarvamTTSProvider().synthesize("Namaste", language="en")


# ---------------------------------------------------------------------------
# Gnani (api.vachana.ai)
# ---------------------------------------------------------------------------
def test_gnani_stt_uses_vachana_contract(monkeypatch):
    monkeypatch.setattr(settings, "gnani_api_key", "gnani-test-key")
    monkeypatch.setattr(settings, "gnani_stt_url", "https://api.vachana.ai/stt/v3")
    captured = _capture(
        monkeypatch,
        lambda url, cap: httpx.Response(200, json={"success": True, "transcript": "hello"}),
    )
    text = GnaniSTTProvider().transcribe(b"fake", "clip.webm", language="hi")
    assert text == "hello"
    assert captured["headers"] == {"X-API-Key-ID": "gnani-test-key"}
    assert captured["data"]["model"] == "prisma-v3.0"
    assert captured["data"]["language_code"] == "hi-IN"
    assert captured["data"]["format"] == "transcribe"
    assert captured["files"]["audio_file"][2] == "audio/webm"


def test_gnani_stt_od_uses_indic_auto(monkeypatch):
    monkeypatch.setattr(settings, "gnani_api_key", "gnani-test-key")
    monkeypatch.setattr(settings, "gnani_stt_url", "https://api.vachana.ai/stt/v3")
    captured = _capture(
        monkeypatch,
        lambda url, cap: httpx.Response(200, json={"success": True, "transcript": "ନମସ୍କାର"}),
    )
    GnaniSTTProvider().transcribe(b"fake", "clip.webm", language="od")
    assert captured["data"]["language_code"] == "indic-auto"


def test_gnani_tts_binary_response_becomes_audio_b64(monkeypatch):
    monkeypatch.setattr(settings, "gnani_api_key", "gnani-test-key")
    monkeypatch.setattr(settings, "gnani_tts_url", "https://api.vachana.ai/api/v1/tts/inference")
    wav = b"RIFFgnani-wav-bytes"
    captured = _capture(
        monkeypatch,
        lambda url, cap: httpx.Response(200, content=wav, headers={"content-type": "audio/wav"}),
    )
    result = GnaniTTSProvider().synthesize("Namaste", language="hi")
    assert result["tts_provider"] == "gnani_timbre"
    assert result["audio_b64"] == base64.b64encode(wav).decode()
    assert captured["headers"]["X-API-Key-ID"] == "gnani-test-key"
    assert captured["json"]["model"] == "timbre-v3.0"
    assert captured["json"]["voice"] == "Shivani"
    assert captured["json"]["language"] == "hi-IN"
    assert captured["json"]["audio_config"] == {"sample_rate": 48000, "container": "wav"}


def test_gnani_tts_od_unsupported_raises_without_network(monkeypatch):
    monkeypatch.setattr(settings, "gnani_api_key", "gnani-test-key")
    monkeypatch.setattr(settings, "gnani_tts_url", "https://api.vachana.ai/api/v1/tts/inference")
    called = []

    def fake_post(*args, **kwargs):  # pragma: no cover - must not be called
        called.append(True)
        return httpx.Response(200, content=b"x")

    monkeypatch.setattr(httpx, "post", fake_post)
    with pytest.raises(ProviderError):
        GnaniTTSProvider().synthesize("Namaskar", language="od")
    assert called == []


# ---------------------------------------------------------------------------
# Groq Whisper
# ---------------------------------------------------------------------------
def test_groq_stt_maps_od_to_whisper_or(monkeypatch):
    monkeypatch.setattr(settings, "groq_api_key", "groq-test-key")
    captured = _capture(
        monkeypatch,
        lambda url, cap: httpx.Response(200, json={"text": "namaskar"}),
    )
    text = GroqSTTProvider().transcribe(b"fake", "clip.webm", language="od")
    assert text == "namaskar"
    assert captured["data"]["language"] == "or"


# ---------------------------------------------------------------------------
# Waterfall behaviour
# ---------------------------------------------------------------------------
def test_stt_chain_order_with_all_keys(monkeypatch):
    monkeypatch.setattr(settings, "groq_api_key", "g")
    monkeypatch.setattr(settings, "gnani_api_key", "n")
    monkeypatch.setattr(settings, "gnani_stt_url", "https://api.vachana.ai/stt/v3")
    monkeypatch.setattr(settings, "sarvam_api_key", "s")
    monkeypatch.setattr(settings, "stt_primary_provider", None)
    names = [p.name for p in providers_mod._stt_provider_chain()]
    # Default: Gnani STT first (Indian-language specialist).
    assert names == ["gnani_prisma", "groq_whisper", "sarvam_stt"]

    # Explicit primary (incl. short aliases) wins.
    monkeypatch.setattr(settings, "stt_primary_provider", "sarvam")
    names = [p.name for p in providers_mod._stt_provider_chain()]
    assert names == ["sarvam_stt", "gnani_prisma", "groq_whisper"]


def test_tts_chain_defaults_to_sarvam_first(monkeypatch):
    monkeypatch.setattr(settings, "gnani_api_key", "n")
    monkeypatch.setattr(settings, "gnani_tts_url", "https://api.vachana.ai/api/v1/tts/inference")
    monkeypatch.setattr(settings, "sarvam_api_key", "s")
    monkeypatch.setattr(settings, "tts_primary_provider", None)
    names = [p.name for p in providers_mod._tts_provider_chain()]
    # Default: Sarvam TTS first (human Indian voices), Gnani next, then
    # free Edge neural voices so speech never falls to the browser robot.
    assert names == ["sarvam_tts", "gnani_timbre", "edge_tts"]

    monkeypatch.setattr(settings, "tts_primary_provider", "gnani_timbre")
    names = [p.name for p in providers_mod._tts_provider_chain()]
    assert names == ["gnani_timbre", "sarvam_tts", "edge_tts"]


def test_tts_waterfall_gnani_failure_falls_to_sarvam(monkeypatch):
    _no_speech_keys(monkeypatch)
    monkeypatch.setattr(settings, "gnani_api_key", "gnani-test-key")
    monkeypatch.setattr(settings, "gnani_tts_url", "https://api.vachana.ai/api/v1/tts/inference")
    monkeypatch.setattr(settings, "sarvam_api_key", "sarvam-test-key")
    wav_b64 = base64.b64encode(b"RIFFsarvam").decode()

    def handler(url, cap):
        if "vachana" in url:
            return httpx.Response(429, json={"error": "rate limited"})
        return httpx.Response(200, json={"audios": [wav_b64]})

    _capture(monkeypatch, handler)
    result = synthesize_with_waterfall("Hello", "en")
    assert result["tts_provider"] == "sarvam_tts"
    assert result["audio_b64"] == wav_b64


def test_tts_waterfall_no_keys_falls_back_to_browser(monkeypatch):
    _no_speech_keys(monkeypatch)

    # Deterministic: force the free Edge neural provider to fail so the
    # terminal browser fallback is what gets exercised (no live network).
    def _edge_fail(self, text, language="en", speaker=None):
        raise providers_mod.ProviderError("edge unavailable in test")

    monkeypatch.setattr(providers_mod.EdgeTTSProvider, "synthesize", _edge_fail)
    result = synthesize_with_waterfall("Hello", "en")
    assert result["tts_provider"] == "browser_speech"
    assert "audio_b64" not in result


def test_stt_waterfall_sarvam_only_path(monkeypatch):
    _no_speech_keys(monkeypatch)
    monkeypatch.setattr(settings, "sarvam_api_key", "sarvam-test-key")
    _capture(
        monkeypatch,
        lambda url, cap: httpx.Response(200, json={"transcript": "from sarvam"}),
    )
    text, provider_name = transcribe_with_waterfall(b"fake", "clip.wav", language="en")
    assert text == "from sarvam"
    assert provider_name == "sarvam_stt"

"""Provider abstraction — one interface, waterfall fallback.

Order (LLM provider waterfall):
  1. Gnani Evon   — if GNANI_API_KEY is set
  2. Gemini       — if GEMINI_API_KEY is set
  3. Groq         — if GROQ_API_KEY is set
  4. OpenRouter   — if OPENROUTER_API_KEY is set
  5. Ollama       — local, if reachable at localhost:11434 (zero cost)
  6. DemoProvider  — deterministic planner (labeled demo, never fake)

`complete_with_waterfall` / `complete_structured_with_waterfall` catch
timeouts, connection errors, and HTTP 429 rate limits, and automatically
fall down the chain. `state["llm_provider"]` and `state["demo_mode"]` are
always stamped with exactly which provider executed.
"""
from __future__ import annotations

import base64
import json
import time
from dataclasses import dataclass, field
from typing import Any, Optional

from ..config import settings
from .base import BaseProvider, ProviderError
from .demo import DemoProvider
from .gemini import GeminiProvider
from .gnani import GnaniProvider
from .groq import GroqProvider
from .ollama import OllamaProvider, is_ollama_available
from .openrouter import OpenRouterProvider
from .edge_tts_provider import EdgeTTSProvider
from .sarvam import SarvamSTTProvider, SarvamTTSProvider, audio_mime_type

__all__ = [
    "BaseProvider",
    "ProviderError",
    "get_provider",
    "get_fallback_provider",
    "is_ollama_available",
    "reset_ollama_cache",
    "WaterfallResult",
    "complete_with_waterfall",
    "complete_structured_with_waterfall",
]

_ollama_cache: Optional[bool] = None
_ollama_cache_at: float = 0.0
_OLLAMA_CACHE_TTL_S = 60.0


def _ollama_available_cached() -> bool:
    """Cache ollama availability briefly (60s) instead of for the process
    lifetime: a dead Ollama must not stall every request forever, and a
    newly started one should be picked up without a restart."""
    global _ollama_cache, _ollama_cache_at
    now = time.monotonic()
    if _ollama_cache is None or (now - _ollama_cache_at) > _OLLAMA_CACHE_TTL_S:
        _ollama_cache = is_ollama_available()
        _ollama_cache_at = now
    return _ollama_cache


def reset_ollama_cache() -> None:
    """For tests: force re-probe of ollama availability."""
    global _ollama_cache, _ollama_cache_at
    _ollama_cache = None
    _ollama_cache_at = 0.0


def _provider_chain() -> list[BaseProvider]:
    """The full ordered provider chain (cloud keys -> ollama -> demo). The
    demo provider is always the terminal fallback."""
    chain: list[BaseProvider] = []
    if settings.gnani_api_key:
        chain.append(GnaniProvider())
    if settings.gemini_api_key:
        chain.append(GeminiProvider())
    if settings.groq_api_key:
        chain.append(GroqProvider())
    if settings.openrouter_api_key:
        chain.append(OpenRouterProvider())
    if _ollama_available_cached():
        chain.append(OllamaProvider())
    chain.append(DemoProvider())
    return chain


def _with_start(chain: list[BaseProvider], start: BaseProvider | None) -> list[BaseProvider]:
    """Honor an explicit primary provider (useful when tests patch the
    primary) by moving it to the front of the chain."""
    if start is None:
        return chain
    return [start] + [p for p in chain if p is not start]


def get_provider() -> BaseProvider:
    """Return the primary provider (or demo provider when nothing else is
    configured/available)."""
    return _provider_chain()[0]


def get_fallback_provider() -> BaseProvider | None:
    """Return the next provider in the waterfall (or None when demo is the
    only possibility)."""
    chain = _provider_chain()
    return chain[1] if len(chain) > 1 else None


@dataclass
class WaterfallResult:
    """Outcome of a waterfall completion with full provider stamps."""

    text: str = ""
    data: Any = None
    llm_provider: str = ""
    demo_mode: bool = True
    attempts: list[str] = field(default_factory=list)


_WATERFALL_BUDGET_S = 30.0


def complete_with_waterfall(system: str, user: str, start: BaseProvider | None = None) -> WaterfallResult:
    """Try every provider in order; fall down on any failure (timeout,
    connection error, HTTP 429, unparseable output). Demo always succeeds.

    Honors settings.provider_retries (one immediate retry per provider for
    transient failures) inside one overall time budget, so a request can
    never stack five 20s timeouts past the platform proxy limit."""
    chain = _with_start(_provider_chain(), start)
    attempts: list[str] = []
    started_at = time.monotonic()
    retries = max(0, int(settings.provider_retries))
    for provider in chain:
        attempts.append(provider.name)
        for _attempt in range(retries + 1):
            if time.monotonic() - started_at > _WATERFALL_BUDGET_S:
                break
            try:
                text = provider.complete(system, user)
                if text and text.strip():
                    return WaterfallResult(
                        text=text.strip(),
                        llm_provider=provider.name,
                        demo_mode=(provider.name == "demo"),
                        attempts=attempts,
                    )
                break
            except Exception:
                continue
    # Safety net: the demo provider never fails.
    text = DemoProvider().complete(system, user)
    return WaterfallResult(
        text=text.strip(), llm_provider="demo", demo_mode=True,
        attempts=attempts + ["demo"],
    )


def complete_structured_with_waterfall(
    system: str, user: str, schema: dict[str, Any], start: BaseProvider | None = None
) -> WaterfallResult:
    """Structured-JSON extraction down the waterfall. Providers without a
    `complete_structured` method are skipped; if every provider fails the
    deterministic demo planner is used (labeled demo)."""
    chain = _with_start(_provider_chain(), start)
    attempts: list[str] = []
    started_at = time.monotonic()
    for provider in chain:
        attempts.append(provider.name)
        if not hasattr(provider, "complete_structured"):
            continue
        if time.monotonic() - started_at > _WATERFALL_BUDGET_S:
            break
        try:
            data = provider.complete_structured(system, user, schema)
            if isinstance(data, dict):
                return WaterfallResult(
                    data=data,
                    text=json.dumps(data),
                    llm_provider=provider.name,
                    demo_mode=(provider.name == "demo"),
                    attempts=attempts,
                )
        except Exception:
            continue
    plan = DemoProvider().plan(user)
    return WaterfallResult(
        data=plan,
        text=json.dumps(plan),
        llm_provider="demo",
        demo_mode=True,
        attempts=attempts + ["demo"],
    )


# ---------------------------------------------------------------------------
# STT provider waterfall
# ---------------------------------------------------------------------------

_STT_PRIMARY_ALIASES = {
    "gnani": {"gnani", "gnani_prisma", "gnani_stt", "prisma"},
    "sarvam": {"sarvam", "sarvam_stt"},
    "groq": {"groq", "groq_whisper", "whisper"},
}


def _stt_provider_chain() -> list:
    """Build the STT provider chain honoring settings.stt_primary_provider.

    Default order (when no primary is set): Gnani Prisma STT first (Indian
    languages specialist, auto-detects Hinglish), then Groq Whisper, then
    Sarvam STT. Providers without configured keys are excluded, so the
    chain degrades gracefully to whichever keys exist. An explicit
    STT_PRIMARY_PROVIDER (gnani_prisma / sarvam_stt / groq_whisper) wins.
    """
    primary = str(settings.stt_primary_provider or "").strip().lower()
    primary_kind = next((k for k, names in _STT_PRIMARY_ALIASES.items() if primary in names), None)

    builders = {}
    # GroqSTTProvider is defined in this module (below); groq.py holds only
    # the LLM provider. (A wrong-module import here previously crashed
    # chain construction whenever a Groq key was set.)
    if settings.gnani_api_key and settings.gnani_stt_url:
        builders["gnani"] = GnaniSTTProvider
    if settings.groq_api_key:
        builders["groq"] = GroqSTTProvider
    if settings.sarvam_api_key:
        builders["sarvam"] = SarvamSTTProvider

    order = (["gnani", "groq", "sarvam"] if primary_kind is None
             else [primary_kind] + [k for k in ("gnani", "groq", "sarvam") if k != primary_kind])
    chain: list = []
    for kind in order:
        builder = builders.get(kind)
        if builder is None:
            continue
        try:
            provider = builder()
        except ProviderError:
            continue
        if all(p.name != provider.name for p in chain):
            chain.append(provider)
    return chain


_TTS_PRIMARY_ALIASES = {
    "sarvam": {"sarvam", "sarvam_tts"},
    "gnani": {"gnani", "gnani_timbre", "gnani_tts"},
    "edge": {"edge", "edge_tts", "edge-tts"},
}


def _tts_provider_chain() -> list:
    """Build the TTS provider chain honoring settings.tts_primary_provider.

    Default order (when no primary is set): Sarvam TTS first (human Indian
    voices, e.g. Shivani for Hindi), then Gnani Timbre, then free Edge
    neural voices (hi-IN-SwaraNeural / en-IN-NeerjaNeural) so speech never
    falls back to the robotic browser voice when any backend TTS works.
    Browser speechSynthesis is the terminal client-side fallback. An
    explicit TTS_PRIMARY_PROVIDER (sarvam_tts / gnani_timbre / edge_tts) wins.
    """
    primary = str(settings.tts_primary_provider or "").strip().lower()
    primary_kind = next((k for k, names in _TTS_PRIMARY_ALIASES.items() if primary in names), None)

    builders = {}
    if settings.sarvam_api_key:
        builders["sarvam"] = SarvamTTSProvider
    if settings.gnani_api_key and settings.gnani_tts_url:
        builders["gnani"] = GnaniTTSProvider
    builders["edge"] = EdgeTTSProvider

    order = (["sarvam", "gnani", "edge"] if primary_kind is None
             else [primary_kind] + [k for k in ("sarvam", "gnani", "edge") if k != primary_kind])
    chain: list = []
    for kind in order:
        builder = builders.get(kind)
        if builder is None:
            continue
        try:
            provider = builder()
        except ProviderError:
            continue
        if all(p.name != provider.name for p in chain):
            chain.append(provider)
    return chain


# STT provider classes (lazy-imported to avoid hard dependencies on optional
# SDKs). These wrap the audio-transcription providers.
class GroqSTTProvider:
    name = "groq_whisper"

    def __init__(self):
        if not settings.groq_api_key:
            raise ProviderError("Groq API key not configured")
        self._key = settings.groq_api_key
        self._timeout = settings.provider_timeout_s * 2

    def transcribe(self, audio_bytes: bytes, filename: str = "audio.webm", language: str | None = None) -> str:
        import httpx

        headers = {"Authorization": f"Bearer {self._key}"}
        # Pin the model: the Groq audio API requires/strongly expects it,
        # and the earlier payload omitted it entirely.
        data: dict = {"model": "whisper-large-v3-turbo"}
        if language:
            # Whisper expects short codes; app code "od" is Oriya = "or".
            base = language.strip().lower().split("-")[0].split("_")[0]
            data["language"] = "or" if base == "od" else base
        try:
            resp = httpx.post(
                "https://api.groq.com/openai/v1/audio/transcriptions",
                headers=headers,
                files={"file": (filename, audio_bytes, audio_mime_type(filename))},
                data=data or None,
                timeout=self._timeout,
            )
        except httpx.HTTPError as exc:
            raise ProviderError(f"groq transport error: {exc.__class__.__name__}") from exc
        if resp.status_code != 200:
            raise ProviderError(f"groq STT HTTP {resp.status_code}")
        text = resp.json().get("text", "")
        if not text or not text.strip():
            raise ProviderError("groq returned empty transcript")
        return text.strip()


# Gnani speech APIs (Prisma STT / Timbre TTS) live on api.vachana.ai with
# X-API-Key-ID auth (the same GNANI_API_KEY), unlike the Evon LLM API.
# Language codes are xx-IN; Odia (od) is not in Gnani's speech catalog, so
# unsupported languages raise ProviderError (TTS) or fall back to
# indic-auto detection (STT) and the waterfall can fall through to Sarvam.
_GNANI_SPEECH_LANGUAGES = {"en", "hi", "bn", "gu", "kn", "ml", "mr", "pa", "ta", "te"}


def _gnani_language_code(language: str | None, *, auto_fallback: bool = False) -> str | None:
    if not language:
        return "indic-auto" if auto_fallback else None
    base = language.strip().lower().split("-")[0].split("_")[0]
    if base in _GNANI_SPEECH_LANGUAGES:
        return f"{base}-IN"
    return "indic-auto" if auto_fallback else None


class GnaniSTTProvider:
    name = "gnani_prisma"

    def __init__(self):
        if not settings.gnani_api_key or not settings.gnani_stt_url:
            raise ProviderError("Gnani STT not configured")
        self._key = settings.gnani_api_key
        self._base = settings.gnani_stt_url.rstrip("/")
        self._timeout = settings.provider_timeout_s * 2

    def transcribe(self, audio_bytes: bytes, filename: str = "audio.webm", language: str | None = None) -> str:
        import httpx

        headers = {"X-API-Key-ID": self._key}
        # Prisma v3.0 REST: file field "audio_file", indic-auto detection
        # when the app language is not in Gnani's catalog (e.g. od).
        data = {
            "model": "prisma-v3.0",
            "language_code": _gnani_language_code(language, auto_fallback=True),
            "format": "transcribe",
        }
        try:
            resp = httpx.post(
                self._base,
                headers=headers,
                files={"audio_file": (filename, audio_bytes, audio_mime_type(filename))},
                data=data,
                timeout=self._timeout,
            )
        except httpx.HTTPError as exc:
            raise ProviderError(f"gnani transport error: {exc.__class__.__name__}") from exc
        if resp.status_code != 200:
            raise ProviderError(f"gnani STT HTTP {resp.status_code}")
        body = resp.json()
        if isinstance(body, dict) and body.get("success") is False:
            raise ProviderError("gnani STT returned success=false")
        text = (body.get("transcript") or body.get("text") or "") if isinstance(body, dict) else ""
        if not text or not text.strip():
            raise ProviderError("gnani returned empty transcript")
        return text.strip()


class GnaniTTSProvider:
    name = "gnani_timbre"

    def __init__(self):
        if not settings.gnani_api_key or not settings.gnani_tts_url:
            raise ProviderError("Gnani TTS not configured")
        self._key = settings.gnani_api_key
        self._base = settings.gnani_tts_url.rstrip("/")
        self._timeout = settings.provider_timeout_s

    def synthesize(self, text: str, language: str = "en", speaker: str | None = None) -> dict:
        import httpx

        language_code = _gnani_language_code(language)
        if not language_code:
            raise ProviderError(f"gnani TTS unsupported language: {language}")
        headers = {
            "X-API-Key-ID": self._key,
            "Content-Type": "application/json",
        }
        # Timbre v3.0 REST returns binary audio (not JSON). Default voice
        # Shivani is a documented v3.0 catalog voice speaking all languages.
        payload = {
            "text": text[:2048],
            "voice": speaker or "Shivani",
            "model": "timbre-v3.0",
            "language": language_code,
            "audio_config": {"sample_rate": 48000, "container": "wav"},
        }
        try:
            resp = httpx.post(
                self._base,
                headers=headers,
                json=payload,
                timeout=self._timeout,
            )
        except httpx.HTTPError as exc:
            raise ProviderError(f"gnani transport error: {exc.__class__.__name__}") from exc
        if resp.status_code != 200:
            raise ProviderError(f"gnani TTS HTTP {resp.status_code}")
        if not resp.content:
            raise ProviderError("gnani TTS returned no audio")
        return {
            "tts_provider": "gnani_timbre",
            "text": text,
            "audio_b64": base64.b64encode(resp.content).decode("ascii"),
            "audio_format": "wav",
        }


def transcribe_with_waterfall(
    audio_bytes: bytes, filename: str = "audio.webm", language: str | None = None
) -> tuple[str, str]:
    """Transcribe audio down the STT waterfall. Returns (text, provider_name).
    Raises SttUnavailable when no provider can transcribe."""
    from ..voice import SttUnavailable

    chain = _stt_provider_chain()
    attempts: list[str] = []
    for provider in chain:
        attempts.append(provider.name)
        try:
            text = provider.transcribe(audio_bytes, filename, language)
            if text and text.strip():
                return text.strip(), provider.name
        except Exception:
            continue
    raise SttUnavailable(
        "No STT provider available. Attempts: " + ", ".join(attempts)
        + ". Send a pre-transcribed transcript with stt_provider=\"browser_speech\" instead."
    )


def synthesize_with_waterfall(
    text: str, language: str = "en", speaker: str | None = None
) -> dict:
    """Synthesize text down the TTS waterfall. Falls back to browser
    speechSynthesis if all providers fail."""
    chain = _tts_provider_chain()
    attempts: list[str] = []
    for provider in chain:
        attempts.append(provider.name)
        try:
            return provider.synthesize(text, language, speaker)
        except Exception:
            continue
    return {"tts_provider": "browser_speech", "text": text, "attempts": attempts}


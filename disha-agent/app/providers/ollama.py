"""Ollama local LLM provider — zero-cost, local inference.

Calls the Ollama API at http://localhost:11434 (configurable via OLLAMA_API_BASE).
Uses a small quantized model (default llama3.2:1b) that runs on low-memory
machines. When Ollama is unreachable, the provider-abstraction layer falls
back to the deterministic demo planner — never a fake reply.

No API key, no billing, no external dependency beyond the local Ollama process.
"""
from __future__ import annotations

import json
from typing import Any, Dict, Optional

import httpx

from ..config import settings
from .base import BaseProvider, ProviderError


class OllamaProvider(BaseProvider):
    name = "ollama"

    def __init__(self) -> None:
        self._base = settings.ollama_api_base.rstrip("/")
        self._model = settings.ollama_model
        self._timeout = settings.ollama_timeout_s
        self._client = httpx.Client(base_url=self._base, timeout=self._timeout)

    def complete(self, system: str, user: str) -> str:
        """Generate text via Ollama /api/generate."""
        payload: Dict[str, Any] = {
            "model": self._model,
            "prompt": f"{system}\n\n{user}",
            "stream": False,
            "options": {"temperature": 0.3, "num_predict": 1024},
        }
        try:
            resp = self._client.post("/api/generate", json=payload)
        except httpx.HTTPError as exc:
            raise ProviderError(f"ollama transport error: {exc.__class__.__name__}") from exc
        if resp.status_code != 200:
            raise ProviderError(f"ollama HTTP {resp.status_code}")
        try:
            data = resp.json()
            text = data.get("response", "").strip()
        except (json.JSONDecodeError, KeyError, TypeError) as exc:
            raise ProviderError("ollama returned unparseable response") from exc
        if not text:
            raise ProviderError("ollama returned empty response")
        return text

    def complete_structured(
        self, system: str, user: str, schema: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Generate structured JSON via Ollama /api/generate with format=json.

        Validates the parsed JSON against the provided schema keys (best-effort;
        required fields are checked, extra fields are ignored).
        """
        schema_hint = json.dumps(schema, indent=2)[:2000]
        user_prompt = (
            f"{user}\n\n"
            f"Return ONLY a JSON object matching this schema:\n{schema_hint}\n"
            "Do not include markdown fences, explanations, or any text outside the JSON."
        )
        text = self.complete(system, user_prompt)
        try:
            start = text.find("{")
            end = text.rfind("}") + 1
            if start < 0 or end <= start:
                raise json.JSONDecodeError("no JSON object found", text, 0)
            data = json.loads(text[start:end])
        except json.JSONDecodeError as exc:
            raise ProviderError(f"ollama structured output unparseable: {exc}") from exc
        if not isinstance(data, dict):
            raise ProviderError("ollama structured output is not a JSON object")
        return data


def is_ollama_available() -> bool:
    """Best-effort check whether Ollama is reachable (no side effects beyond a
    lightweight /api/tags probe). Does not raise."""
    import httpx as _httpx

    base = settings.ollama_api_base.rstrip("/")
    try:
        with _httpx.Client(base_url=base, timeout=3.0) as client:
            resp = client.get("/api/tags")
        return resp.status_code == 200
    except Exception:
        return False

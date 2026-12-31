"""OpenRouter provider via its OpenAI-compatible endpoint.

OpenRouter offers a generous free tier with access to many models
(e.g. meta-llama/llama-3.1-8b-instruct:free, google/gemma-2-9b-it:free,
microsoft/phi-3-mini-128k-instruct:free). No billing required for free models.

API: https://openrouter.ai
"""
from __future__ import annotations

import json

import httpx

from ..config import settings
from .base import BaseProvider, ProviderError


class OpenRouterProvider(BaseProvider):
    name = "openrouter"

    def __init__(self) -> None:
        if not settings.openrouter_api_key:
            raise ProviderError("OpenRouter API key not configured")
        self._key = settings.openrouter_api_key
        self._model = settings.openrouter_model
        self._base = settings.openrouter_base_url.rstrip("/")

    def complete(self, system: str, user: str) -> str:
        url = f"{self._base}/chat/completions"
        payload = {
            "model": self._model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "max_tokens": 1024,
            "temperature": 0.3,
        }
        headers = {
            "Authorization": f"Bearer {self._key}",
            "HTTP-Referer": "https://disha.local",
            "X-Title": "DISHA Logistics Agent",
        }
        try:
            resp = httpx.post(url, headers=headers, json=payload,
                               timeout=settings.provider_timeout_s)
        except httpx.HTTPError as exc:
            raise ProviderError(f"openrouter transport error: {exc.__class__.__name__}") from exc
        if resp.status_code != 200:
            raise ProviderError(f"openrouter HTTP {resp.status_code}")
        data = resp.json()
        try:
            text = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError):
            raise ProviderError("openrouter returned empty response") from None
        return text.strip()

    def complete_structured(self, system: str, user: str, schema: dict) -> dict:
        """Structured JSON via complete() + JSON-only instruction (Ollama parity)."""
        schema_hint = json.dumps(schema or {}, indent=2)[:2000]
        user_prompt = (
            f"{user}\n\n"
            f"Return ONLY a JSON object matching this schema:\n{schema_hint}\n"
            "Do not include markdown fences, explanations, or any text outside the JSON."
        )
        text = self.complete(system, user_prompt)
        cleaned = text.strip()
        for fence in ("```json", "```JSON", "```"):
            if cleaned.startswith(fence):
                cleaned = cleaned[len(fence):].strip()
                break
        if cleaned.endswith("```"):
            cleaned = cleaned[:-3].strip()
        try:
            start = cleaned.find("{")
            end = cleaned.rfind("}") + 1
            if start < 0 or end <= start:
                raise json.JSONDecodeError("no JSON object found", cleaned, 0)
            data = json.loads(cleaned[start:end])
        except json.JSONDecodeError as exc:
            raise ProviderError(f"openrouter structured output unparseable: {exc}") from exc
        if not isinstance(data, dict):
            raise ProviderError("openrouter structured output is not a JSON object")
        return data

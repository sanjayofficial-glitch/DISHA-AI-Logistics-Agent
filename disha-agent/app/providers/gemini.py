"""Google Gemini provider via REST (no heavy SDK dependency)."""
from __future__ import annotations

import json

import httpx

from ..config import settings
from .base import BaseProvider, ProviderError


class GeminiProvider(BaseProvider):
    name = "gemini"

    def __init__(self) -> None:
        if not settings.gemini_api_key:
            raise ProviderError("Gemini API key not configured")
        self._key = settings.gemini_api_key
        self._model = settings.gemini_model

    def complete(self, system: str, user: str) -> str:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self._model}:generateContent"
        payload = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {"maxOutputTokens": 1024, "temperature": 0.3},
        }
        try:
            resp = httpx.post(
                url,
                params={"key": self._key},
                json=payload,
                timeout=settings.provider_timeout_s,
            )
        except httpx.HTTPError as exc:
            raise ProviderError(f"gemini transport error: {exc.__class__.__name__}") from exc
        if resp.status_code != 200:
            raise ProviderError(f"gemini HTTP {resp.status_code}")
        data = resp.json()
        try:
            text = data["candidates"][0]["content"]["parts"][0]["text"]
        except (KeyError, IndexError, TypeError):
            raise ProviderError("gemini returned empty response") from None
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
            raise ProviderError(f"gemini structured output unparseable: {exc}") from exc
        if not isinstance(data, dict):
            raise ProviderError("gemini structured output is not a JSON object")
        return data

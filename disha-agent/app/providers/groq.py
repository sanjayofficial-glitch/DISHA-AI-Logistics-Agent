"""Groq provider via its OpenAI-compatible endpoint."""
from __future__ import annotations

import json

import httpx

from ..config import settings
from .base import BaseProvider, ProviderError


class GroqProvider(BaseProvider):
    name = "groq"

    def __init__(self) -> None:
        if not settings.groq_api_key:
            raise ProviderError("Groq API key not configured")
        self._key = settings.groq_api_key
        self._model = settings.groq_model

    def complete(self, system: str, user: str) -> str:
        url = "https://api.groq.com/openai/v1/chat/completions"
        payload = {
            "model": self._model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "max_tokens": 1024,
            "temperature": 0.3,
        }
        headers = {"Authorization": f"Bearer {self._key}"}
        try:
            resp = httpx.post(url, headers=headers, json=payload,
                               timeout=settings.provider_timeout_s)
        except httpx.HTTPError as exc:
            raise ProviderError(f"groq transport error: {exc.__class__.__name__}") from exc
        if resp.status_code != 200:
            raise ProviderError(f"groq HTTP {resp.status_code}")
        data = resp.json()
        try:
            text = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError):
            raise ProviderError("groq returned empty response") from None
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
            raise ProviderError(f"groq structured output unparseable: {exc}") from exc
        if not isinstance(data, dict):
            raise ProviderError("groq structured output is not a JSON object")
        return data

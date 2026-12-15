"""Gnani.ai Evon provider via its OpenAI-compatible endpoint.

Optional cloud enhancement only — never required. When GNANI_API_KEY is
empty this provider is simply absent from the waterfall chain.
"""
from __future__ import annotations

import httpx

from ..config import settings
from .base import BaseProvider, ProviderError


class GnaniProvider(BaseProvider):
    name = "gnani"

    def __init__(self) -> None:
        if not settings.gnani_api_key:
            raise ProviderError("Gnani API key not configured")
        self._key = settings.gnani_api_key
        self._base = settings.gnani_base_url.rstrip("/")
        self._model = settings.gnani_model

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
        headers = {"Authorization": f"Bearer {self._key}"}
        try:
            resp = httpx.post(url, headers=headers, json=payload,
                               timeout=settings.provider_timeout_s)
        except httpx.HTTPError as exc:
            raise ProviderError(f"gnani transport error: {exc.__class__.__name__}") from exc
        if resp.status_code != 200:
            raise ProviderError(f"gnani HTTP {resp.status_code}")
        data = resp.json()
        try:
            text = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError):
            raise ProviderError("gnani returned empty response") from None
        return text.strip()

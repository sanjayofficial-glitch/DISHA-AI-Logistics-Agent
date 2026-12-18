"""Base provider interface."""
from __future__ import annotations

import json
from abc import ABC, abstractmethod


class ProviderError(RuntimeError):
    pass


class BaseProvider(ABC):
    name: str = "base"

    @abstractmethod
    def complete(self, system: str, user: str) -> str:
        """Return assistant reply text."""

    def complete_structured(self, system: str, user: str, schema: dict | None = None) -> dict:
        """Default structured extraction: complete() then parse the first
        JSON object in the reply. Previously only Ollama implemented
        structured output, so every cloud provider was skipped by the
        structured waterfall and intake silently used the demo planner.
        Providers with native JSON modes may override this."""
        text = self.complete(system, user)
        if not text:
            raise ProviderError(f"{self.name} returned empty reply")
        start = text.find("{")
        if start < 0:
            raise ProviderError(f"{self.name} returned no JSON object")
        try:
            data, _end = json.JSONDecoder().raw_decode(text[start:])
        except Exception as exc:
            raise ProviderError(f"{self.name} returned unparseable JSON") from exc
        if not isinstance(data, dict):
            raise ProviderError(f"{self.name} structured reply was not an object")
        return data

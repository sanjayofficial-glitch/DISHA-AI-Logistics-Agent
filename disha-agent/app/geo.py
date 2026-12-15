"""Local geography fixtures — city alias -> canonical name map.

Backed by `app/data/cities.json` (offline, zero-cost). Used by graph nodes
(LS-03 normalization), the voice pipeline's domain normalizer, and any other
component that needs canonical East-India city names.
"""
from __future__ import annotations

import json
from pathlib import Path

_CITIES_PATH = Path(__file__).resolve().parent / "data" / "cities.json"
_CITIES_CACHE: dict[str, str] | None = None


def load_cities() -> dict[str, str]:
    """Load the city alias -> canonical name map from the local fixture.

    The map is keyed by lowercase alias (including the canonical spelling
    itself) and maps to the canonical display form.
    """
    global _CITIES_CACHE
    if _CITIES_CACHE is None:
        _CITIES_CACHE = {}
        if _CITIES_PATH.exists():
            data = json.loads(_CITIES_PATH.read_text(encoding="utf-8"))
            for entry in data.get("cities", []):
                canonical = str(entry.get("canonical", "")).strip()
                if not canonical:
                    continue
                _CITIES_CACHE[canonical.lower()] = canonical
                for alias in entry.get("aliases", []):
                    a = str(alias).strip().lower()
                    if a:
                        _CITIES_CACHE[a] = canonical
    return _CITIES_CACHE


def normalize_city_name(city: str | None) -> str | None:
    """Canonicalize a city name; unknown cities pass through unchanged."""
    if not city or not isinstance(city, str):
        return None
    c = " ".join(city.strip().lower().split())
    if not c:
        return None
    return load_cities().get(c, city.strip())

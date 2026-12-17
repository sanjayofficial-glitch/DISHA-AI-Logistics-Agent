"""Local geography fixtures — city alias -> canonical name map.

Backed by `app/data/cities.json` (offline, zero-cost). Used by graph nodes
(LS-03 normalization), the voice pipeline's domain normalizer, and any other
component that needs canonical East-India city names.
"""
from __future__ import annotations

import difflib
import json
import re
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
    """Canonicalize a city name; unknown cities pass through unchanged.

    Handles the spellings Indian voice input actually produces: Devanagari
    city names (राउरकेला), split words (rourke la), and one-letter-off
    Roman misspellings (raurkela) via a conservative fuzzy match.
    """
    if not city or not isinstance(city, str):
        return None
    c = " ".join(city.strip().lower().split()).strip(".,!?;:")
    if not c:
        return None
    cities = load_cities()
    if c in cities:
        return cities[c]
    # Fuzzy fallback for near-miss spellings (voice recognition errors).
    if len(c) >= 5 and " " not in c:
        keys = [k for k in cities if len(k) >= 5 and " " not in k]
        hit = difflib.get_close_matches(c, keys, n=1, cutoff=0.82)
        if hit:
            return cities[hit[0]]
    return city.strip()


def find_cities_in_text(text: str | None) -> list[str]:
    """Find canonical city names mentioned in free text, in order.

    Exact alias match first (including Devanagari aliases and two-word
    aliases), then a fuzzy match per token for voice misspellings.
    Duplicates are removed preserving first-mention order.
    """
    if not text or not isinstance(text, str):
        return []
    cities = load_cities()
    raw = " ".join(text.strip().lower().split())
    if not raw:
        return []
    tokens = [(m.group(0), m.start()) for m in re.finditer(r"[^\s,.;:!?]+", raw)]
    found: list[tuple[int, str]] = []
    i = 0
    while i < len(tokens):
        word, pos = tokens[i]
        matched = False
        # Two-word aliases first (e.g. "rourke la", "sambal pur").
        if i + 1 < len(tokens):
            two = f"{word} {tokens[i + 1][0]}"
            if two in cities:
                found.append((pos, cities[two]))
                i += 2
                matched = True
        if matched:
            continue
        if word in cities:
            found.append((pos, cities[word]))
        elif len(word) >= 5 and word.isalpha():
            keys = [k for k in cities if len(k) >= 5 and " " not in k]
            hit = difflib.get_close_matches(word, keys, n=1, cutoff=0.82)
            if hit:
                found.append((pos, cities[hit[0]]))
        i += 1
    result: list[str] = []
    for _, canon in sorted(found):
        if canon not in result:
            result.append(canon)
    return result

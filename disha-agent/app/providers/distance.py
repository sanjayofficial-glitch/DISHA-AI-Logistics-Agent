"""Distance provider abstraction for freight pricing.

Supports multiple distance sources with a local fallback for offline/demo
operation. Never fabricates distances — when no provider can resolve a route,
the result is `None` and the caller handles it honestly.
"""

from __future__ import annotations

import json
import math
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, runtime_checkable


@dataclass(frozen=True)
class DistanceResult:
    origin_city: str
    destination_city: str
    distance_km: float | None
    source: str  # "osrm", "local_fixture", "unavailable"
    confidence: str  # "high", "medium", "low", "none"


class DistanceProvider(Protocol):
    """Protocol for distance providers."""

    def distance_km(self, origin_city: str, destination_city: str) -> DistanceResult:
        """Return distance in km between two cities, or None if unknown."""
        ...


class LocalFixtureDistanceProvider:
    """Local fixture-based distance provider.

    Loads city-pair distances from a JSON fixture file. Used for offline
    demo/testing when no external routing service is available.
    """

    def __init__(self, fixture_path: Path | str | None = None):
        self.fixture_path = Path(fixture_path) if fixture_path else _default_fixture_path()
        self._fixture: dict[tuple[str, str], float] = {}
        self._loaded = False

    def _load(self) -> None:
        if self._loaded:
            return
        self._loaded = True
        try:
            if self.fixture_path.exists():
                data = json.loads(self.fixture_path.read_text(encoding="utf-8"))
                # Accept both a bare list and {"routes": [...]} wrappers.
                entries = data.get("routes", []) if isinstance(data, dict) else data
                for entry in entries:
                    key = (entry["origin_city"].strip().lower(), entry["destination_city"].strip().lower())
                    self._fixture[key] = float(entry["distance_km"])
        except (OSError, json.JSONDecodeError, KeyError, ValueError, TypeError, AttributeError):
            self._fixture = {}

    def distance_km(self, origin_city: str, destination_city: str) -> DistanceResult:
        self._load()
        key = (origin_city.strip().lower(), destination_city.strip().lower())
        if key in self._fixture:
            return DistanceResult(
                origin_city=origin_city,
                destination_city=destination_city,
                distance_km=self._fixture[key],
                source="local_fixture",
                confidence="medium",
            )
        return DistanceResult(
            origin_city=origin_city,
            destination_city=destination_city,
            distance_km=None,
            source="unavailable",
            confidence="none",
        )


class OsrmDistanceProvider:
    """OSRM (Open Source Routing Machine) distance provider.

    Queries an OSRM instance for driving distance between two cities.
    Requires network access and a running OSRM server. Falls back to
    LocalFixtureDistanceProvider if the request fails.
    """

    def __init__(
        self,
        base_url: str | None = None,
        fallback: DistanceProvider | None = None,
        timeout_seconds: float = 5.0,
    ):
        self.base_url = (base_url or os.environ.get("OSRM_BASE_URL", "")).rstrip("/")
        self.fallback = fallback or LocalFixtureDistanceProvider()
        self.timeout_seconds = timeout_seconds

    def distance_km(self, origin_city: str, destination_city: str) -> DistanceResult:
        # Try OSRM first if configured
        if self.base_url:
            try:
                import urllib.request
                import urllib.parse

                # OSRM expects lon,lat; we don't have coordinates, so we
                # can't directly query OSRM with city names. A real deployment
                # would geocode cities first. For now, fall through to fixture.
                # This is intentionally a stub — geocoding integration is a
                # future enhancement.
                pass
            except Exception:
                pass
        return self.fallback.distance_km(origin_city, destination_city)


def get_distance_provider() -> DistanceProvider:
    """Get the configured distance provider.

    Reads OSRM_BASE_URL from environment. If set, uses OSRM provider with
    local fixture fallback. Otherwise uses local fixture only.
    """
    base_url = os.environ.get("OSRM_BASE_URL", "").strip()
    fixture = LocalFixtureDistanceProvider()
    if base_url:
        return OsrmDistanceProvider(base_url=base_url, fallback=fixture)
    return fixture


# ---------------------------------------------------------------------------
# Default route distance fixture (embedded, honest fallback)
# ---------------------------------------------------------------------------

DEFAULT_ROUTE_DISTANCES: dict[tuple[str, str], float] = {
    ("rourkela", "ranchi"): 230.0,
    ("ranchi", "rourkela"): 230.0,
    ("rourkela", "kolkata"): 360.0,
    ("kolkata", "rourkela"): 360.0,
    ("ranchi", "kolkata"): 290.0,
    ("kolkata", "ranchi"): 290.0,
    ("jamshedpur", "kolkata"): 260.0,
    ("kolkata", "jamshedpur"): 260.0,
    ("bhubaneswar", "cuttack"): 25.0,
    ("cuttack", "bhubaneswar"): 25.0,
    ("patna", "gaya"): 100.0,
    ("gaya", "patna"): 100.0,
}

def _default_fixture_path() -> Path:
    """Fixture lives at disha-agent/data/route_distances.json (repo layout)
    and at /srv/data/route_distances.json in the Docker image (parents[2]
    is the service root in both layouts)."""
    return Path(__file__).resolve().parents[2] / "data" / "route_distances.json"


DEFAULT_FIXTURE_PATH = _default_fixture_path()


def ensure_default_fixture() -> None:
    """Write the default route distance fixture if it doesn't exist."""
    if not DEFAULT_FIXTURE_PATH.exists():
        DEFAULT_FIXTURE_PATH.parent.mkdir(parents=True, exist_ok=True)
        entries = [
            {"origin_city": o, "destination_city": d, "distance_km": dist}
            for (o, d), dist in sorted(DEFAULT_ROUTE_DISTANCES.items())
        ]
        DEFAULT_FIXTURE_PATH.write_text(
            json.dumps({"routes": entries}, indent=2), encoding="utf-8"
        )

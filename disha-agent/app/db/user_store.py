"""Personal user profiles — onboarding data for the personal coordinator.

Stores identity, needs, facilities, and service preferences per user. The
rows are written by `POST /api/onboarding/complete`; the LangGraph service
loads the profile on every turn and injects it into `DishaState` so Disha
acts as a dedicated personal coordinator (auto-filling known defaults).
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from ..config import settings
from .interface import utcnow

SCHEMA = """
CREATE TABLE IF NOT EXISTS user_profiles (
    user_id TEXT PRIMARY KEY,
    role TEXT NOT NULL,
    display_name TEXT DEFAULT '',
    company_or_fleet_name TEXT DEFAULT '',
    base_city TEXT DEFAULT '',
    preferred_language TEXT DEFAULT '',
    cargo_or_truck_type TEXT DEFAULT '',
    typical_capacity_tons REAL,
    preferred_corridors TEXT DEFAULT '[]',
    facilities TEXT DEFAULT '{}',
    service_preference TEXT DEFAULT '',
    onboarding_completed INTEGER DEFAULT 0,
    created_at TEXT,
    updated_at TEXT
);
"""

_JSON_COLUMNS = ("preferred_corridors", "facilities")


class DishaUserStore:
    """Local SQLite persistence for personal user onboarding profiles."""

    def __init__(self, db_path: Path | str | None = None):
        self.db_path = Path(db_path or settings.db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.executescript(SCHEMA)
        self._conn.commit()

    # -- helpers ----------------------------------------------------------
    def _q1(self, sql: str, params: tuple = ()) -> dict | None:
        cur = self._conn.execute(sql, params)
        row = cur.fetchone()
        return self._row_to_profile(row) if row else None

    @staticmethod
    def _row_to_profile(row) -> dict:
        profile = dict(row)
        for col in _JSON_COLUMNS:
            raw = profile.get(col)
            try:
                profile[col] = json.loads(raw) if raw else ([] if col == "preferred_corridors" else {})
            except (TypeError, ValueError):
                profile[col] = [] if col == "preferred_corridors" else {}
        profile["onboarding_completed"] = bool(profile.get("onboarding_completed"))
        return profile

    # -- reads ------------------------------------------------------------
    def get_profile(self, user_id: str) -> dict | None:
        return self._q1("SELECT * FROM user_profiles WHERE user_id=?", (user_id,))

    def list_profiles(self) -> list[dict]:
        cur = self._conn.execute("SELECT * FROM user_profiles ORDER BY updated_at DESC")
        return [self._row_to_profile(r) for r in cur.fetchall()]

    # -- writes -----------------------------------------------------------
    def upsert_profile(self, user_id: str, profile: dict) -> dict:
        """Create or update a profile. JSON columns are stored as text;
        returns the normalized profile dict."""
        now = utcnow()
        row = {
            "user_id": user_id,
            "role": str(profile.get("role") or ""),
            "display_name": str(profile.get("display_name") or ""),
            "company_or_fleet_name": str(profile.get("company_or_fleet_name") or ""),
            "base_city": str(profile.get("base_city") or ""),
            "preferred_language": str(profile.get("preferred_language") or ""),
            "cargo_or_truck_type": str(profile.get("cargo_or_truck_type") or ""),
            "typical_capacity_tons": profile.get("typical_capacity_tons"),
            "preferred_corridors": json.dumps(profile.get("preferred_corridors") or [], ensure_ascii=False),
            "facilities": json.dumps(profile.get("facilities") or {}, ensure_ascii=False),
            "service_preference": str(profile.get("service_preference") or ""),
            "onboarding_completed": 1 if profile.get("onboarding_completed", True) else 0,
            "updated_at": now,
        }
        existing = self._conn.execute(
            "SELECT created_at FROM user_profiles WHERE user_id=?", (user_id,)
        ).fetchone()
        created_at = existing["created_at"] if existing else now
        row["created_at"] = created_at
        self._conn.execute(
            """INSERT INTO user_profiles (
                user_id, role, display_name, company_or_fleet_name, base_city,
                preferred_language, cargo_or_truck_type, typical_capacity_tons,
                preferred_corridors, facilities, service_preference,
                onboarding_completed, created_at, updated_at)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(user_id) DO UPDATE SET
                role=excluded.role,
                display_name=excluded.display_name,
                company_or_fleet_name=excluded.company_or_fleet_name,
                base_city=excluded.base_city,
                preferred_language=excluded.preferred_language,
                cargo_or_truck_type=excluded.cargo_or_truck_type,
                typical_capacity_tons=excluded.typical_capacity_tons,
                preferred_corridors=excluded.preferred_corridors,
                facilities=excluded.facilities,
                service_preference=excluded.service_preference,
                onboarding_completed=excluded.onboarding_completed,
                updated_at=excluded.updated_at
            """,
            (
                row["user_id"], row["role"], row["display_name"],
                row["company_or_fleet_name"], row["base_city"],
                row["preferred_language"], row["cargo_or_truck_type"],
                row["typical_capacity_tons"], row["preferred_corridors"],
                row["facilities"], row["service_preference"],
                row["onboarding_completed"], created_at, now,
            ),
        )
        self._conn.commit()
        return self.get_profile(user_id) or row

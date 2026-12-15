"""Storage layer for DISHA (package).

Re-exports everything from the `app.db` submodules. See:
  - app/db/interface.py  — MarketplaceStore ABC + DTOs
  - app/db/sqlite.py     — SQLiteStore (default, local demo store)
  - app/db/supabase.py   — SupabaseStore (optional)
  - app/db/factory.py    — get_store() factory
"""
from __future__ import annotations

from .db.factory import get_store
from .db.interface import MarketplaceStore, _norm_city, utcnow
from .db.sqlite import SCHEMA, SQLiteStore
from .db.supabase import SupabaseStore

__all__ = [
    "MarketplaceStore",
    "SQLiteStore",
    "SupabaseStore",
    "get_store",
    "utcnow",
    "_norm_city",
    "SCHEMA",
]

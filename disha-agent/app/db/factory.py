"""Store factory — picks the active `MarketplaceStore` implementation.

With a configured Supabase project, every call passes the caller's JWT;
otherwise the local SQLite demo store is used (zero-cost default).
"""
from __future__ import annotations

from ..config import settings
from .interface import MarketplaceStore
from .sqlite import SQLiteStore
from .supabase import SupabaseStore


def get_store(user_token: str | None = None) -> MarketplaceStore:
    """Return the active store for the current request.

    `user_token` (the caller's raw JWT) is required when Supabase is
    configured; it is forwarded with each request so RLS stays the
    authorization boundary.
    """
    if settings.supabase_url and settings.supabase_anon_key:
        if not user_token:
            raise ValueError("user token required for Supabase store")
        return SupabaseStore(settings.supabase_url, settings.supabase_anon_key, user_token)
    return SQLiteStore()

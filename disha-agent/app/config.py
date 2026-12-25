"""DISHA configuration — pydantic-settings, env-driven.

All secrets live in environment variables (or a local .env file). Nothing
here is a real credential; values are dev placeholders.
"""
from __future__ import annotations

from pathlib import Path
import secrets
from typing import Literal

from typing import Annotated

from pydantic import field_validator, model_validator, PrivateAttr
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- Service identity -------------------------------------------------
    app_name: str = "DISHA"
    version: str = "0.1.0"
    environment: Literal["development", "test", "production"] = "development"
    log_level: str = "INFO"

    # --- LLM providers (keys optional; demo mode when all absent) --------
    # Gnani.ai Evon (optional; OpenAI-compatible chat completions). Only
    # used when GNANI_API_KEY is set; GNANI_BASE_URL is configurable.
    gnani_api_key: str | None = None
    gnani_base_url: str = "https://api.gnani.ai/v1"
    gnani_model: str = "evon"
    # Gnani speech endpoints (Prisma STT / Timbre TTS on api.vachana.ai,
    # X-API-Key-ID auth with the same GNANI_API_KEY). Defaults are the
    # documented REST endpoints; override only for a private deployment.
    # With no key set these providers stay out of the waterfall entirely.
    gnani_stt_url: str = "https://api.vachana.ai/stt/v3"
    gnani_tts_url: str = "https://api.vachana.ai/api/v1/tts/inference"

    # --- Sarvam AI (optional; STT + TTS) ----------------------------------
    sarvam_api_key: str | None = None
    sarvam_stt_url: str = "https://api.sarvam.ai/speech-to-text"
    sarvam_tts_url: str = "https://api.sarvam.ai/text-to-speech"

    # --- Configurable provider selection ----------------------------------
    stt_primary_provider: str | None = None
    tts_primary_provider: str | None = None

    gemini_api_key: str | None = None
    gemini_model: str = "gemini-2.0-flash"
    groq_api_key: str | None = None
    groq_model: str = "llama-3.3-70b-versatile"
    openrouter_api_key: str | None = None
    openrouter_model: str = "meta-llama/llama-3.1-8b-instruct:free"
    openrouter_base_url: str = "https://openrouter.ai/api/v1"

    # --- Ollama — local LLM inference (zero cost, no API key) -------------
    ollama_api_base: str = "http://localhost:11434"
    ollama_model: str = "llama3.2:1b"
    ollama_timeout_s: float = 30.0

    # --- Supabase (optional; SQLite demo store when absent) ---------------
    supabase_url: str | None = None
    supabase_anon_key: str | None = None

    # --- Auth — Clerk->Supabase JWT contract ------------------------------
    # SUPABASE_JWT_SECRET signs the HS256 JWTs. In demo mode (development +
    # no secret configured) a fixed local dev secret is used so the flow can
    # be exercised end-to-end without external services. NEVER ship a real
    # secret here.
    supabase_jwt_secret: str | None = None
    clerk_expected_issuer: str | None = None
    clerk_expected_audience: str | None = None

    # Dev-only ephemeral JWT secret, random per process — never hardcoded and
    # never shipped to production. Keeps demo/dev token mint + verify in sync
    # when no real SUPABASE_JWT_SECRET is configured. Production always
    # requires the real secret (see _production_requires_real_secret).
    _dev_jwt_secret: str = PrivateAttr(default_factory=lambda: secrets.token_urlsafe(32))

    # --- CORS -------------------------------------------------------------
    # NoDecode: stop pydantic-settings from JSON-decoding the env var before
    # our validator runs, so plain/comma origins from host dashboards parse.
    allowed_origins: Annotated[list[str], NoDecode] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:8080",
        "http://127.0.0.1:8080",
        "http://localhost:4173",
    ]

    # --- Notifications ------------------------------------------------------
    # In-app notification rows are always written. When set, each notification
    # is also POSTed as JSON to this webhook (email/push/WhatsApp providers
    # subscribe there); empty means in-app rows only, never a fake send claim.
    notification_webhook_url: str | None = None

    # --- Storage ----------------------------------------------------------
    data_dir: Path = Path("data")
    db_path: Path = Path("data/disha.db")

    # --- Limits -----------------------------------------------------------
    chat_rate_limit_per_min: int = 30
    write_rate_limit_per_min: int = 10
    max_message_chars: int = 4000
    max_payload_chars: int = 4000
    memory_retrieval_cap: int = 20
    history_retrieval_cap: int = 20
    search_limit: int = 20

    # Provider timeout / retry
    provider_timeout_s: float = 20.0
    provider_retries: int = 1

    @field_validator("allowed_origins", mode="before")
    @classmethod
    def _parse_allowed_origins(cls, value):
        """Accept ALLOWED_ORIGINS in the shapes humans actually paste into
        host dashboards: a JSON list string, a comma-separated list, or a
        single origin. Without this, one plain URL crashes startup."""
        if value is None:
            return value
        if isinstance(value, (list, tuple)):
            return list(value)
        if isinstance(value, str):
            text = value.strip()
            if not text:
                return []
            if text.startswith("["):
                import json

                try:
                    parsed = json.loads(text)
                    if isinstance(parsed, list):
                        return [str(v).strip() for v in parsed if str(v).strip()]
                except json.JSONDecodeError:
                    text = text.strip("[]")
            parts = [p.strip().strip("'\"") for p in text.split(",")]
            return [p for p in parts if p]
        return value

    @model_validator(mode="after")
    def _production_requires_real_secret(self) -> "Settings":
        """Fail closed in production: a public deployment must never fall
        back to the hardcoded dev JWT secret or mint demo tokens. Local
        development (development/test) keeps the labeled demo behavior."""
        if self.environment == "production":
            if not (self.supabase_jwt_secret or "").strip():
                raise ValueError(
                    "ENVIRONMENT=production requires SUPABASE_JWT_SECRET. "
                    "Copy the Clerk->Supabase signing secret from the "
                    "LoadSaathi Supabase project into the host secret store; "
                    "never commit it."
                )
            # Issuer and audience are mandatory in production: without them
            # signature+expiry alone would be the only barrier, so a token
            # minted for a different Clerk instance/project with the same
            # secret shape could be accepted. Fail closed at startup.
            issuer = (self.clerk_expected_issuer or "").strip()
            if not issuer:
                raise ValueError(
                    "ENVIRONMENT=production requires CLERK_EXPECTED_ISSUER "
                    "(the Clerk instance issuer URL, e.g. https://<instance>.clerk.accounts.dev)."
                )
            if not issuer.startswith("https://"):
                raise ValueError(
                    "CLERK_EXPECTED_ISSUER must be an https URL issued by Clerk."
                )
            audience = (self.clerk_expected_audience or "").strip()
            if not audience:
                raise ValueError(
                    "ENVIRONMENT=production requires CLERK_EXPECTED_AUDIENCE "
                    "(the JWT audience of the Clerk->Supabase template, typically 'authenticated')."
                )
            if any(ch.isspace() for ch in audience):
                raise ValueError("CLERK_EXPECTED_AUDIENCE must be a single token without whitespace.")
        if "*" in (self.allowed_origins or []):
            # Credentialed wildcard CORS would let any website call the API
            # with a stolen token; refuse to start with that footgun set.
            raise ValueError(
                "ALLOWED_ORIGINS must not contain '*': CORS is credentialed, "
                "so a wildcard origin would expose authenticated endpoints "
                "to every website. List the exact frontend origins."
            )
        return self

    @property
    def demo_mode(self) -> bool:
        """True when no real LLM provider is configured.

        Demo mode uses the deterministic planner (clearly labeled). When a
        real key IS configured, provider failures surface as honest 503s —
        never a fake reply.
        """
        return not (
            self.gnani_api_key
            or self.gemini_api_key
            or self.groq_api_key
            or self.openrouter_api_key
        )

    @property
    def jwt_secret(self) -> str:
        if self.supabase_jwt_secret:
            return self.supabase_jwt_secret
        if self.environment == "production":
            # Unreachable when settings are built through the validator, kept
            # as defense in depth so no code path can use a dev secret.
            raise RuntimeError("production requires SUPABASE_JWT_SECRET")
        # Dev-only ephemeral secret, random per process — never hardcoded and
        # never shipped to production. Keeps demo/dev token mint + verify in sync.
        return self._dev_jwt_secret

    @property
    def demo_login_enabled(self) -> bool:
        """POST /auth/demo-login is only reachable in local demo mode: no
        real Supabase JWT secret configured AND not production. The
        environment check is load bearing: a production deploy that forgot
        the secret must fail closed, not mint public demo tokens."""
        return self.supabase_jwt_secret is None and self.environment != "production"


settings = Settings()

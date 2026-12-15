# DISHA Zero-Budget Policy

**Target:** ₹0 mandatory recurring expenditure. No paid APIs, no paid infrastructure, no mandatory subscriptions, no credit-card-required free tiers.

## 1. Technology Inventory

| Technology | Type | Cost | Internet Required | Account Required | Usage Restrictions | Local Alternative |
|------------|------|------|-------------------|------------------|-------------------|-------------------|
| Python 3.11+ | Open source | Free | No (after install) | No | None | N/A |
| FastAPI | Open source (MIT) | Free | No | No | None | N/A |
| LangGraph | Open source (MIT) | Free | No | No | None | N/A |
| SQLite | Public domain | Free | No | No | None | N/A |
| React 19 + Vite | Open source (MIT) | Free | No (after install) | No | None | N/A |
| Tailwind CSS | Open source (MIT) | Free | No (after install) | No | None | N/A |
| PyJWT | Open source (BSD) | Free | No | No | None | N/A |
| httpx | Open source (BSD) | Free | For provider calls only | No | None | N/A |
| pytest | Open source (MIT) | Free | No | No | None | N/A |
| Ollama | Open source | Free | For model download only | No | Model-specific license terms | Local CPU inference |
| OpenStreetMap / Nominatim | Open data | Free tier | Yes | No | Rate limit: 1 req/sec, attribution required, no bulk scraping | Local city→pincode fixture |
| OSRM | Open source | Free | For self-hosted routing | No | Self-hosted instance | Local distance fixture |
| Docker Desktop | Free for personal use | Free | No | No | Personal/small business use | N/A |
| Git + GitHub | Free tier | Free | For push/pull | Yes | Public repos free | Local git only |

## 2. AI / LLM Policy

**Primary:** Ollama with a small quantized model (e.g., `llama3.2:1b` or `qwen2.5:1.5b`) running locally via `http://localhost:11434`.

**Fallback:** Deterministic demo planner (existing `app/providers/demo.py`) — no LLM, no network, explicitly labeled.

**Prohibited:** Paid Gemini/Groq/OpenAI/Anthropic API keys as a requirement. If keys are provided optionally in `.env`, they may be used, but the system must function without them.

**Honesty rule:** The system must never claim an LLM executed an operation when it did not. Demo mode is always explicitly labeled (`provider: demo`, `demo_mode: true`).

## 3. Data Policy

**Primary:** SQLite local database with synthetic seed data.

**Mapping:** OpenStreetMap / Nominatim for address lookup, subject to their usage policy (1 request/second, attribution, no bulk scraping). If internet is unavailable or rate-limited, fall back to a local city→pincode fixture file.

**Synthetic data:** All demo records carry `is_demo: true` and `source: synthetic_seed_data`. Never claim synthetic data is real marketplace activity.

## 4. Infrastructure Policy

**Hosting:** Local development only (localhost:8000 backend, localhost:5173 frontend). No cloud deployment without explicit user action.

**Container:** Docker optional for local builds. Not required for development or demo.

**Database:** SQLite file at `disha-agent/data/disha.db`. Ephemeral container storage is not used for persistence.

## 5. Cost Monitoring

- No `VITE_` API keys in frontend code.
- No `SUPABASE_JWT_SECRET` committed to repo.
- `.env` is gitignored; `.env.example` contains placeholders only.
- If a free tier requires a credit card (e.g., Cloud Run), document it and provide a local-only alternative.
- Recurring cost target: ₹0.

## 6. Exceptions

Real Clerk JWT verification requires `SUPABASE_JWT_SECRET` (provided via `.env`, never committed). Demo mode uses a local dev secret and `/auth/demo-login` when no real secret is configured.

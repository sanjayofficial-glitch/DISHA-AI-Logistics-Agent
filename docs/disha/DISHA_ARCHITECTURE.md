# DISHA Architecture

**Date:** 2026-12-03 · **Branch:** `feature/disha-langgraph` · **Status:** implemented

## 1. System at a glance

| Component | Technology | Role |
|---|---|---|
| Backend agent | Python 3.11 + FastAPI + LangGraph (1.2.x) | Orchestration, approval gate, tools, memory |
| LLM providers | Ollama (local, `http://localhost:11434`), OpenRouter (free tier), Groq, Gemini REST, deterministic demo planner | Language understanding, zero-cost options available |
| Matching engine | Pure Python, deterministic | Route 35% · capacity 25% · price 20% · date 10% · reliability 10% |
| Storage | SQLite demo store (local) ↔ Supabase PostgREST store (when configured) | Marketplace rows, memory, events, checkpoints |
| Auth | JWT HS256, Clerk→Supabase contract | `sub` from verified token; per-user isolation |
| Frontend | React 19 + Vite + Tailwind (in `frontend/`) | Chat view, Command Center, Shipper/Trucker portals, voice |
| Voice | Browser Web Speech API | Utterance-based transcription + speech synthesis (mutable) |

## 2. Request flow (LangGraph)

```
START → supervisor → route_by_intent
supervisor → LS-01 (shipper intake) → LS-03 (address normalization)
  → LS-05 (matchmaker) → Cargo Compatibility → LS-04 (quote) → END   [find_truck/find_load]
supervisor → LS-01 → LS-03 → LS-06 (booking confirmation) → coordinate → (interrupt before) execute → END   [confirm_request]
supervisor → LS-01 → LS-03 → coordinate → (interrupt before) execute → END   [create_request/send_offer/accept_offer]
supervisor → understand → END   [general chat/help/track/remember]
```

- **supervisor** — classifies user intent (freight vs general chat) and routes to the appropriate agent chain.
- **LS-01 Shipper Intake** — extracts structured shipment intent from natural language using Ollama (`complete_structured`) with demo planner fallback. Handles Hinglish phrases ("kal", "aaj", "parso"). Sets `state["intent"]`.
- **LS-03 Address Normalization** — canonicalizes origin/destination city names using local `cities.json` fixture. Sets `normalized_origin`/`normalized_destination`.
- **LS-05 Matchmaker** — searches trips/shipments, runs deterministic scorer (`rank_candidates`), generates LLM-enhanced match summary. Sets `candidates`, `match_summary`.
- **Cargo Compatibility** — filters candidates by commodity compatibility matrix (STRICTLY BLOCKED removed, CONDITIONAL annotated). Sets `compatibility_check`.
- **LS-04 Quote Agent** — estimates price for matched shipments using route distance, weight, and vehicle type. Sets `quote` (`estimated_price_inr`, `price_breakdown`, `confidence`).
- **LS-06 Booking Confirmation** — validates booking rules (request_id present) for confirm_request intents, stages `pending_action` for approval gate. Sets `booking_validation`.
- **coordinate** — for write intents, stages `pending_action` and sets `approval_required`. Compiled with `interrupt_before=["execute"]`.
- **execute** — runs **only** after `POST /approve` resumes the thread; the JWT is revalidated and the caller must own the thread (403 otherwise).
- **understand** — fallback for general chat/help/track/remember; provider extracts intent or demo planner responds.

## 3. Security boundaries

- The raw JWT is request-scoped (`contextvars`) and is **never** stored in graph
  state or checkpoints; it is refreshed and revalidated on resume.
- All user queries are parameterized. City inputs are sanitized to letters/digits/
  spaces before use, so injection attempts resolve to safe empty results.
- Demo login (`POST /auth/demo-login`) is only enabled when no real
  `SUPABASE_JWT_SECRET` is configured. RLS remains the authorization boundary when
  the Supabase store is active.
- No service-role key anywhere; the Supabase client sends `apikey` (anon) +
  `Authorization: Bearer <caller JWT>`.
- Real provider failures surface as a clean 503/error state — never a fake reply.
  Demo mode is a separate, labeled operation mode (`provider: demo`, demo badge).
- Provider failover chain (configured by `get_provider()` / `get_fallback_provider()`):
  Gemini → Groq → OpenRouter → Ollama → Demo (last resort, never substitutes for a
  failed real provider).
- All agent nodes are read-only except `coordinate` and `execute`, which are gated
  by the approval interrupt.

## 4. Honesty rules implemented

- Every tool/result envelope carries `is_demo: true` + `source: synthetic_seed_data`
  in demo mode; the UI shows a persistent **demo data (synthetic)** badge.
- Metrics are computed from the recorded events store; unavailable values render as
  "unavailable", never estimates.
- No write happens without explicit approval; a rejected action writes nothing.
- Cross-user access (threads, events, memory, approval) is rejected with 403/404.
- Ollama provider never claims LLM execution when demo mode is active.

## 5. State extensions (multi-agent)

| Field | Agent | Purpose |
|---|---|---|
| `supervisor_route` | supervisor | Which route the supervisor chose (audit trail) |
| `agent_chain` | all agents | List of agents that processed the request |
| `normalized_origin` | LS-03 | Canonical origin city name |
| `normalized_destination` | LS-03 | Canonical destination city name |
| `match_summary` | LS-05 | LLM-generated match explanation |
| `compatibility_check` | Cargo Compatibility | Commodity compatibility result |
| `quote` | LS-04 | Price estimate (`estimated_price_inr`, `price_breakdown`, `confidence`) |
| `booking_validation` | LS-06 | Booking rule validation result |

## 6. Storage migration path

SQLite (local demo) ↔ Supabase PostgreSQL: both implement the same
`MarketplaceStore` interface; switching is a `.env` change (`SUPABASE_URL`,
`SUPABASE_ANON_KEY`). The LangGraph checkpointer can be swapped for the Postgres
checkpointer at deployment time (see deployment guide) — call sites do not change.

# DISHA agent — Python + FastAPI + LangGraph backend

AI logistics agent for the LoadSaathi platform (Dubai AI Competition demo).

## Run locally (demo mode — no keys required)

```bash
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m uvicorn app.main:app --port 8000
```

Demo mode auto-seeds a synthetic marketplace (trips, shipments, requests, offers,
notifications). `GET http://127.0.0.1:8000/health` reports `demo_mode: true`.

## Switch on live providers

Copy `.env.example` → `.env` and fill:

| Env | Purpose |
|---|---|
| `GEMINI_API_KEY` / `GEMINI_MODEL` | Primary LLM (REST) |
| `GROQ_API_KEY` / `GROQ_MODEL` | Fallback LLM (OpenAI-compatible); the same key also enables Groq Whisper STT |
| `SARVAM_API_KEY` | Sarvam Saaras STT + Bulbul TTS (Indian languages incl. Odia; free signup credits, then pay-as-you-go) |
| `GNANI_API_KEY` (+ `GNANI_STT_URL` / `GNANI_TTS_URL`, defaults on `api.vachana.ai`) | Gnani Prisma STT + Timbre TTS via `X-API-Key-ID` |
| `SUPABASE_URL` / `SUPABASE_ANON_KEY` | Real marketplace tables (anon key + caller JWT) |
| `SUPABASE_JWT_SECRET` | JWT signing/verification — **highly sensitive**; setting it disables demo login |
| `CLERK_EXPECTED_ISSUER` / `CLERK_EXPECTED_AUDIENCE` | Clerk→Supabase JWT contract |

With a real key configured, provider failures surface as honest errors — never
fake replies. With no keys, the deterministic (explicitly labeled) demo planner is
used.

## LoadSaathi frontend compatibility (`/api/disha/*`)

Thin JSON wrappers over the same `service.chat` / `service.approve` /
`service.reject` calls behind `/chat`, `/approve` and `/reject` (those routes
are unchanged), shaped for the separate LoadSaathi app widget
(`LOAD-SAATHI-APP-` `supabase/src/lib/dishaAgent.ts`). All require the
Clerk→Supabase Bearer JWT except verify, which always answers 200.

| Endpoint | Body / auth | Returns |
|---|---|---|
| `POST /api/disha/chat` | `{message, sessionId?, history?, lang?, pathname?}` (`history`/`pathname` ignored; `sessionId` maps to `thread_id`; `lang` selects reply language: `hi` Hinglish or `en`, otherwise detected from the message) | `{ok, message, loads[], shipments[], pending_action?, approval_required?, requestId?}` — trip candidates become `loads` (`available_capacity_tonnes`, `trucker{}`), shipment/request candidates become `shipments` (`budget_per_tonne`, `goods_description`, `shipper{}`); `pending_action` is `{type: "post_load"\|"post_trip", actionId=thread_id, summary, details}`. 401 invalid/missing token, 429 rate-limited (shared with `/chat`), 500 `{error}` on service failure |
| `POST /api/disha/approve` | `{actionId?\|thread_id?, approve: boolean, requestId?}` | `{approved, result?, error?}` — `approve=true` calls `service.approve`, `false` calls `service.reject`. 403 forbidden, 404 action/thread not found |
| `GET /api/disha/auth/verify` | Bearer token (optional) | Always 200: `{authenticated, user_id, role: "shipper"\|"trucker"\|null}` — role is resolved server-side from the user profile, never from the client |

CORS allows the LoadSaathi dev origins `http://localhost:5173` and
`http://localhost:8080` (plus their `127.0.0.1` forms) with
`Authorization`/`Content-Type` headers via `ALLOWED_ORIGINS`.

## Tests

```bash
.venv\Scripts\python -m pytest tests -q
```

## Voice intake API (hands-free spoken requests)

Two endpoints drive the Voice Mode UI. Sessions are per-user, expire after
30 minutes, and are rate-limited (60 turns/min). Sessions run in English
or Hindi/Hinglish (`language: "en" | "hi"`): prompts, confirmations and
summaries are bilingual, and the recognizers understand Hinglish ("se",
"tak"/"ko", Hindi goods names like ispat/siment/koila, rupaye budgets,
and Hindi numbers for load selection).

| Endpoint | Body | Returns |
|---|---|---|
| `POST /voice/intake/start` | `{"role": "shipper"\|"trucker", "mode": "guided"\|"freeform", "language": "en"\|"hi"}` | `session_id`, first `ask`, `status`, `filled`, `missing` |
| `POST /voice/intake/turn` | `{"session_id", "transcript", "confirm": bool}` | next `ask`, `summary` (confirmation), or `result` (created request / load candidates / created offer) |

Flow: start → speak answers one by one (guided) or in one utterance
(freeform) → Disha reads the summary back → say "yes"/"haan" (or send
`confirm: true`) to post. Say "no" to restart collection. Shipper turns
post a `requests` row; trucker turns search pending requests (the offer
targets) with the same scoring as `POST /market/search/trips`, then can
make an offer entirely by voice: say the load number ("load two", "do")
or request id, then the price, then confirm — this inserts a
`shipment_requests` row. Extraction uses the demo recognizers as a
deterministic baseline, augmented by the configured LLM provider
(Gemini/Groq) when one is present.

## Notable design points

- **Structured logging:** every log line is one JSON object
  (`app/logging_config.py`); sensitive keys (tokens, API keys, authorization
  headers, secrets) are redacted before output.
- **Approval gate:** the LangGraph workflow compiles with `interrupt_before=["execute"]`;
  every marketplace write requires `POST /approve`. The JWT is request-scoped and
  never persisted to checkpoints.
- **Matching engine:** deterministic, per-factor explanations (route 35% /
  capacity 25% / price 20% / date 10% / reliability 10%).
- **Memory:** per-user facts (SQLite) with strict isolation; only explicit
  "remember that …" writes.
- **Events store:** every node transition is recorded and powers the Command Center
  and measured metrics.
- **Migration path:** `MarketplaceStore` (SQLite ↔ Supabase) swap is a `.env` change;
  the checkpointer can move to Postgres for deployment (see
  `../docs/disha/DISHA_DEPLOYMENT_GUIDE.md`).

# DISHA Phase 0 — Baseline Report

**Date:** 2026-12-12  
**Repository:** C:\Users\sanja\DISHA-AI-Logistics-Agent  
**Status:** Baseline inspection in progress (test results pending confirmation)

---

## 1. Repository Structure

```
DISHA-AI-Logistics-Agent/
├── README.md                                      # Project overview
├── disha-agent/                                   # Backend (Python + FastAPI + LangGraph)
│   ├── app/
│   │   ├── main.py                                # FastAPI app, all HTTP routes
│   │   ├── config.py                              # Pydantic settings (env-driven)
│   │   ├── auth.py                                # JWT HS256 (Clerk→Supabase contract)
│   │   ├── service.py                             # AgentService — drives LangGraph per request
│   │   ├── graph.py                               # LangGraph StateGraph with approval gate
│   │   ├── state.py                               # DishaState + Intent/Candidate/PendingAction schemas
│   │   ├── context.py                             # Request-scoped JWT via contextvars
│   │   ├── database.py                            # Store factory (SQLite default, Supabase optional)
│   │   ├── voice.py                               # Voice intake state machine (1396 lines)
│   │   ├── logging_config.py                      # Structured JSON logging with redaction
│   │   ├── events.py                              # Event store + metrics
│   │   ├── geo.py                                 # City alias → canonical name fixture
│   │   ├── memory/store.py                        # Per-user facts with strict isolation
│   │   ├── providers/__init__.py                  # Provider waterfall + STT/TTS chains
│   │   ├── providers/base.py                      # BaseProvider + ProviderError
│   │   ├── providers/demo.py                      # Deterministic demo planner
│   │   ├── providers/gemini.py                    # Gemini provider
│   │   ├── providers/groq.py                      # Groq provider
│   │   ├── providers/openrouter.py                # OpenRouter provider
│   │   ├── providers/ollama.py                    # Local Ollama provider
│   │   ├── providers/gnani.py                     # Gnani provider
│   │   ├── providers/sarvam.py                    # Sarvam STT/TTS providers
│   │   ├── db/factory.py                          # get_store() factory
│   │   ├── db/interface.py                        # MarketplaceStore ABC + DTOs
│   │   ├── db/sqlite.py                           - SQLiteStore (default, synthetic data)
│   │   ├── db/supabase.py                         # SupabaseStore (optional, LoadSaathi tables)
│   │   ├── db/user_store.py                       # DishaUserStore (onboarding profiles)
│   │   ├── nodes/__init__.py                      # Re-exports all node functions
│   │   ├── nodes/orchestration.py                 # supervisor, understand, discover, rank, coordinate, execute
│   │   ├── nodes/lifecycle.py                     # LS-01 through LS-06 + Cargo Compatibility Engine
│   │   ├── nodes/shipper.py                       # shipper_create_load, shipper_review_bids, shipper_accept_quote
│   │   ├── nodes/trucker.py                       # trucker_search_loads, trucker_place_bid, trucker_update_milestone
│   │   ├── tools/registry.py                      # Tool registry with read_only flag
│   │   ├── tools/marketplace.py                   # 9 tools (3 read-only, 6 write)
│   │   ├── tools/matching.py                      # Deterministic scoring engine
│   │   ├── tools/compatibility.py                 # Cargo compatibility matrix
│   │   └── seed/bootstrap.py                      # Demo data seeder on startup
│   ├── data/cities.json                           # City alias fixture
│   ├── requirements.txt                           # Python dependencies (11 packages)
│   └── tests/                                     # Test suite
│       ├── test_health.py
│       ├── test_auth.py
│       ├── test_chat.py
│       ├── test_memory.py
│       ├── test_tools.py
│       ├── test_matching.py
│       ├── test_events.py
│       ├── test_portals.py
│       ├── test_failover.py
│       ├── test_voice.py
│       ├── test_voice_command.py
│       ├── test_provider_waterfall.py
│       ├── test_e2e_workflows.py
│       └── conftest.py
├── frontend/                                      # Frontend (React 19 + Vite)
│   ├── package.json                               # npm dependencies
│   ├── vite.config.ts
│   ├── .env                                       # VITE_DISHA_API_URL, VITE_CLERK_PUBLISHABLE_KEY
│   └── src/
│       ├── App.tsx                                # ClerkProvider + Router + Shell
│       ├── lib/api.ts                             # API client (Clerk JWT getter)
│       ├── components/
│       │   ├── ChatView.tsx
│       │   ├── VoiceIntake.tsx
│       │   ├── ShipperPortal.tsx
│       │   ├── TruckerPortal.tsx
│       │   └── CommandCenter.tsx
│       ├── components/ui/                         # UI primitives (ApprovalCard, StatusPill, etc.)
│       ├── hooks/                                 # useVoice, useAudioRecorder, useAudioLevel
│       └── pages/onboarding/                      # OnboardingWizard
├── docs/disha/                                    # Documentation
│   ├── DISHA_ARCHITECTURE.md
│   ├── DISHA_IMPLEMENTATION_PLAN.md
│   ├── DISHA_QA_REPORT.md
│   ├── DISHA_REPOSITORY_AUDIT.md
│   ├── DISHA_TEST_REPORT.md
│   ├── DISHA_VOICE_ARCHITECTURE.md
│   ├── DISHA_SECURITY_REPORT.md
│   ├── DISHA_RISK_REGISTER.md
│   ├── DAY_ZERO_CHECKLIST.md
│   └── DISHA_DEPLOYMENT_GUIDE.md
└── DISHA_BASELINE_REPORT.md                       # This file
```

---

## 2. Safety Checks (Verified)

| Check | Status | Evidence |
|-------|--------|----------|
| Production LoadSaathi database untouched | ✅ | No Supabase credentials configured; `SUPABASE_URL`/`SUPABASE_ANON_KEY` empty in `.env.example` |
| No production credentials in source | ✅ | `.env.example` contains placeholder values only |
| Demo mode active | ✅ | `config.py:97-110` — `demo_mode` property returns `True` when no LLM keys configured |
| Demo login enabled | ✅ | `config.py:119-123` — `demo_login_enabled` returns `True` when `supabase_jwt_secret` is `None` |
| JWT uses dev fallback secret | ✅ | `config.py:113-117` — `jwt_secret` falls back to "disha-dev-only-secret..." |
| CORS restricted to localhost | ✅ | `config.py:74-78` — `allowed_origins` lists localhost:5173/4173 |
| Rate limiting in place | ✅ | `main.py:74-82` — chat 30/min, write 10/min, voice 60/min |
| Approval gate active | ✅ | `graph.py:164` — `interrupt_before=["execute"]` |

---

## 3. Git Status (Pending Confirmation)

- **Branch:** Pending confirmation (task agent running `git branch --show-current`)
- **Working tree:** Pending confirmation (task agent running `git status`)
- **Recent commits:** Pending confirmation (task agent running `git log --oneline -5`)

---

## 4. Python Environment

| Check | Status |
|-------|--------|
| Python version | Pending confirmation (task agent running `python --version`) |
| pytest available | Pending confirmation |
| `.venv` exists | Pending confirmation (task agent checking) |
| `requirements.txt` | ✅ Present (fastapi, uvicorn, pydantic, langgraph, pytest, etc.) |

---

## 5. Frontend Environment

| Check | Status |
|-------|--------|
| Node.js version | Pending confirmation (task agent running `node --version`) |
| npm version | Pending confirmation |
| `node_modules` exists | Pending confirmation (task agent checking) |
| `package.json` | ✅ Present (React 19, Clerk, Tailwind, Vite) |

---

## 6. Test Baseline (Pending Confirmation)

The task agent is running `python -m pytest tests -q` in `disha-agent/`.

**Claimed vs Actual discrepancy:**
- Documentation (`disha-agent/README.md:36`) claims **72 tests**
- Previous audit reported **39 verified passing tests**
- Previous implementation plan claimed **135 tests**

**Actual:** Pending pytest run confirmation.

**Test files present:** 11 files (`test_health.py`, `test_auth.py`, `test_chat.py`, `test_memory.py`, `test_tools.py`, `test_matching.py`, `test_events.py`, `test_portals.py`, `test_failover.py`, `test_voice.py`, `test_voice_command.py`, `test_provider_waterfall.py`, `test_e2e_workflows.py`, `conftest.py`)

---

## 7. Verified Architecture Findings

### Agent Count
- **Independent AI agents: 0** — No component meets all agent criteria (independent responsibility, model-driven decision-making, autonomous execution)
- **Workflow nodes: 14** — supervisor, ls01_shipper_intake, ls03_address_normalization, ls05_matchmaker, cargo_compatibility, ls04_quote_agent, ls06_booking_confirmation, understand, discover, rank, coordinate, execute, shipper_*, trucker_*
- **Orchestrator: 1** — LangGraph `StateGraph` compiled in `graph.py` with `interrupt_before=["execute"]`
- **Tools: 9** — 3 read-only (`search_trips`, `search_shipments`, `get_market_stats`), 6 write (`create_shipment_request`, `create_transporter_offer`, `accept_offer`, `confirm_request`, `send_notification`, `rank_rows` helper)

### Data Mode
- **Active store:** SQLite demo (`db/sqlite.py`)
- **All data:** Synthetic seed data (`source: synthetic_seed_data`, `is_demo: true`)
- **Supabase adapter:** Implemented but untested against live project (`db/supabase.py`)
- **Demo mode:** Active (no LLM keys configured)

---

## 8. Known Deficiencies (from previous audit)

1. Test count discrepancy: 135 claimed vs ~39 actual
2. No tracking endpoint (GPS integration missing)
3. No ePOD (electronic proof of delivery)
4. No payment processing
5. No duplicate booking prevention
6. No idempotency keys
7. No automated negotiation/counteroffer logic
8. Server-side STT requires API keys (browser speech only)
9. No production deployment
10. Pricing uses hardcoded route distances for only 10 routes

---

## 9. Next Steps

1. **Phase 1 — Core Reliability:** Fix bugs, strengthen orchestration, add missing tests, resolve test-count discrepancies
2. **Phase 2 — Pricing and Logistics:** Distance provider abstraction, PTL/LTL pricing, negotiation, duplicate prevention
3. **Phase 3 — Tracking and Support:** Tracking APIs, milestones, support tickets
4. **Phase 4 — Voice Completion:** STT/TTS providers, Odia improvements, error handling
5. **Phase 5 — Staging Integration:** Supabase adapter tests with mocks
6. **Phase 6 — UI Completion:** Assistant interface, voice UX
7. **Phase 7 — Final Verification:** Run all tests, generate final report

---

**Safety confirmation:** No production LoadSaathi data, credentials, or configuration was accessed or modified during Phase 0.
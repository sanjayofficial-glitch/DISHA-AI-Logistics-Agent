# LOADSAATHI × DISHA: Two-Repository Architecture, Capability & Integration Audit

**Audit Date:** 2026-12-09
**Auditor:** Kilo (Principal AI Systems Architect)
**Status:** READ-ONLY — No source files, configurations, database records, or deployments were modified.

---

## A. System Summary

### LoadSaathi Repository
**Location:** `D:\Users\sanja\dyad-apps\LOAD-SAATHI-DISHA`  
**Purpose:** Live freight marketplace connecting shippers and truckers for PTL/LTL loads across East India.

**Frontend:** React 19.2.3 + TypeScript 5.5.3 + Vite 6.4.4, hosted on Vercel  
**UI Library:** shadcn/ui + Radix UI, Tailwind CSS 3.4  
**State/Data:** TanStack React Query 5, Recharts  
**Auth:** Clerk 5.61.10  
**Database:** Supabase (PostgreSQL + RLS + Realtime)  
**Maps:** Leaflet + React-Leaflet + OSRM routing + Nominatim geocoding  
**Mobile:** Capacitor 8 (Android)  
**Analytics:** PostHog, Vercel Analytics, GA

**Database Tables (6 core + extensions):**
- `users` — id (text, Clerk sub), email, user_type (trucker/shipper/admin), full_name, phone, rating, is_verified
- `trips` — trucker_id, origin/destination city/state, departure_date, capacity_tonnes, price_per_tonne, vehicle_type, vehicle_number, status
- `shipments` — shipper_id, origin/destination, departure_date, goods_description, weight_tonnes, pickup/delivery_address, budget_per_tonne, status
- `requests` — trip_id, shipper_id, receiver_id (trucker), goods, weight, status (pending/accepted/declined)
- `shipment_requests` — shipment_id, trucker_id, shipper_id, proposed_price_per_tonne, message, status
- `notifications` — user_id, message, is_read, type, related_trip_id, related_shipment_request_id
- Plus: reviews, messages, driver_locations, favorites, credit_scores, price_history, ml_match_log, load_locations, leads, templates, team_members, user_documents, gallery_images, admin_audit_log

**Auth Flow:** Clerk issues JWT → `session?.getToken({ template: 'supabase' })` mints HS256 JWT with `{sub, email, role: "authenticated"}` → Supabase client created with bearer token → RLS policies enforce authorization.

**Freddy (existing chatbot):** Supabase Edge Function at `supabase/functions/agent-router/handler.ts` (763 lines). Read-only, single `search_market` tool, kill switch `FREDDY_ENABLED`, rate limit 10/min per IP, opt-in Disha workflow via `disha: true` flag.

---

### DISHA AI Repository
**Location:** `C:\Users\sanja\DISHA-AI-Logistics-Agent\disha-agent/`  
**Purpose:** AI logistics coordinator and orchestration agent built with LangGraph.

**Backend:** Python 3.11+, FastAPI 0.115+, LangGraph 1.0+  
**Frontend:** React 19 + Vite + Tailwind (separate `frontend/` folder)  
**LLM Providers:** Gnani Evon, Gemini 2.0 Flash, Groq Llama-3.3-70b, OpenRouter (Nemotron free), Ollama (llama3.2:1b), DemoProvider (deterministic, labeled)  
**Database:** SQLite (`data/disha.db`) default; Supabase optional via `SUPABASE_URL` + `SUPABASE_ANON_KEY`  
**Auth:** Clerk→Supabase JWT HS256 verification (same contract as LoadSaathi)  
**Streaming:** ndjson via `StreamingResponse`  
**Sessions:** LangGraph `SqliteSaver` checkpointer with `thread_id`  
**Deployment:** `uvicorn app.main:app`, Dockerfile present

**LangGraph Workflow Nodes:**
- `supervisor` — intent classification and routing
- `ls01_shipper_intake` — structured intent extraction (LS-01)
- `ls03_address_normalization` — canonical city names (LS-03)
- `ls05_matchmaker` — deterministic ranking + LLM explanation (LS-05)
- `cargo_compatibility` — commodity compatibility filtering
- `ls04_quote_agent` — price estimation (LS-04)
- `ls06_booking_confirmation` — booking rule validation (LS-06)
- `coordinate` — approval staging
- `execute` — write execution (behind approval gate)
- `understand`, `discover`, `rank` — general chat fallback nodes

**Interrupt:** `interrupt_before=["execute"]` — every write waits for `POST /approve`

**DISHA Tools (9 registered):**

| Tool | Purpose | Read/Write | Approval |
|---|---|---|---|
| search_trips | Search active trips | Read | No |
| search_shipments | Search pending shipments | Read | No |
| get_market_stats | Market counts | Read | No |
| create_shipment_request | Create PENDING shipment request | Write | Yes |
| create_transporter_offer | Create PENDING transporter offer | Write | Yes |
| accept_offer | Accept pending offer | Write | Yes |
| confirm_request | Confirm pending request (booking) | Write | Yes |
| send_notification | Insert notification | Write | Yes |

**Matching Weights:** route 35% · capacity 25% · price 20% · date 10% · reliability 10%

---

## B. Capability Matrix: Freddy vs DISHA

| Capability | Freddy Status | DISHA Status |
|---|---|---|
| General conversation | PARTIAL (no LLM in legacy path) | IMPLEMENTED |
| Load requirement collection | NOT IMPLEMENTED | IMPLEMENTED |
| Vehicle requirement collection | NOT IMPLEMENTED | PARTIAL (vehicle_type field only) |
| Search available loads | PARTIAL (search_market tool) | IMPLEMENTED |
| Search available vehicles | PARTIAL (same search_market tool) | IMPLEMENTED |
| Load matching | PARTIAL (no scoring) | IMPLEMENTED (deterministic engine) |
| Supabase read | VERIFIED (caller JWT + anon key) | IMPLEMENTED (optional SupabaseStore) |
| Supabase write | NOT IMPLEMENTED | IMPLEMENTED (gated behind approval) |
| Authentication awareness | VERIFIED (verifyClerkJwt HS256) | IMPLEMENTED (verify_token HS256) |
| Voice input | NOT IMPLEMENTED | IMPLEMENTED (STT waterfall) |
| Voice output | NOT IMPLEMENTED | PARTIAL (TTS via Gnani/browser) |
| Conversation memory | NOT IMPLEMENTED | IMPLEMENTED (SQLite facts table) |

**Freddy can be safely disabled independently** — kill switch `FREDDY_ENABLED` (fail-closed, only exact string "true" enables).

---

## C. Integration Blockers

1. **Two separate frontends** — LoadSaathi (`supabase/src/`) vs DISHA (`frontend/`), different route structures and state management.
2. **LoadSaathi already has a "Disha coach UI"** behind `VITE_DISHA_UI=false` (`Disha.tsx`, `DishaAskPanel.tsx`, `useDishaCoordinator.ts`, `dishaRequest.ts`, `dishaRunStore.ts`).
3. **Auth token format** — LoadSaathi gets Supabase JWT from Clerk; DISHA stores demo token in localStorage. DISHA must accept Clerk-issued JWTs.
4. **User ID alignment** — LoadSaathi uses Clerk `sub` (`user_*`); DISHA demo accepts arbitrary strings. Must preserve `sub` byte-exact.
5. **Separate databases** — DISHA uses SQLite by default; LoadSaathi uses Supabase production. Column name mismatches: `transporter_user_id` vs `trucker_id`, `shipper_user_id` vs `shipper_id`, `budget_inr` vs `budget_per_tonne`.
6. **No shared session persistence** — DISHA uses LangGraph checkpointer; Freddy is stateless.
7. **Different runtimes** — Freddy is Deno Edge Function; DISHA is FastAPI (Python).

---

## D. Recommended Architecture

```
LOADSAATHI WEBSITE (Vercel, React 19)
  |
  | Existing Clerk auth
  |
  +-- Existing marketplace (unchanged)
  |
  +-- DISHA floating widget (optional, VITE_DISHA_UI gate)
          |
          | HTTPS API calls (CORS-configured)
          | Header: Authorization: Bearer <Clerk Supabase JWT>
          v
      DISHA BACKEND (FastAPI, independent deployment)
          |
          | verify_token() — HS256 Clerk→Supabase contract
          v
      LANGGRAPH ORCHESTRATION (SQLite checkpointer locally, Postgres in prod)
          |
          +-- understand → supervisor → ls01_shipper_intake → ls03_address_normalization
          +-- ls05_matchmaker → cargo_compatibility → ls04_quote_agent → ls06_booking_confirmation
          +-- coordinate (approval staging) → interrupt_before=["execute"] → execute
          |
          v
      CONTROLLED DATA ACCESS (Supabase RLS stays authoritative)
          |
          v
      EXISTING LOADSAATHI MARKETPLACE DATA
```

**Feasibility: Technically feasible** with conditions:
1. DISHA connects to LoadSaathi's Supabase project (same JWT secret for Clerk token verification)
2. Column mapping reconciliation between DISHA's SupabaseStore and LoadSaathi schema
3. CORS configured for LoadSaathi domain
4. Widget gracefully degrades if DISHA backend unavailable

---

## E. File Change Map

### LoadSaathi Repository (`D:\Users\sanja\dyad-apps\LOAD-SAATHI-DISHA`)

| File | Change | Reason |
|---|---|---|
| `supabase/src/components/Disha.tsx` | Modify | Existing mascot behind `VITE_DISHA_UI`; extend or replace with floating widget |
| `supabase/src/components/DishaAskPanel.tsx` | Modify | Existing Ask Disha panel; may proxy to DISHA FastAPI instead of agent-router |
| `supabase/src/lib/dishaRequest.ts` | Modify | `askDisha()` POSTs to agent-router Edge Function; needs to call DISHA FastAPI backend |
| `supabase/src/lib/dishaRunStore.ts` | Modify | In-memory run store; may need cross-route persistence |
| `supabase/src/hooks/useDishaCoordinator.ts` | Modify | Coordinator hook; needs new API contract for DISHA backend |
| `supabase/src/contexts/AuthContext.tsx` | No change | `getSupabaseToken()` already returns Clerk Supabase JWT — reusable |
| `supabase/src/lib/supabase.ts` | No change | `createClerkSupabaseClient` already creates client with Clerk token |
| `supabase/src/App.tsx` or layout | Modify | Add floating DISHA widget component |
| `.env.example` | Modify | Add `VITE_DISHA_BACKEND_URL` |
| `vercel.json` | Modify | CORS headers for DISHA backend domain |

### New Files (Proposed)

| File | Purpose |
|---|---|
| `supabase/src/components/DishaFloatingWidget.tsx` | New floating widget for LoadSaathi |
| `supabase/src/lib/dishaClient.ts` | New API client for DISHA FastAPI backend |

### DISHA Repository (`C:\Users\sanja\DISHA-AI-Logistics-Agent\disha-agent/`)

| File | Change | Reason |
|---|---|---|
| `app/main.py` | Modify | Add CORS origins for LoadSaathi domain |
| `app/config.py` | Modify | Add CORS origins, Supabase URL/anon key as fallback |
| `.env.example` | Modify | Document `SUPABASE_URL`, `SUPABASE_ANON_KEY` for live mode |

### Files NOT requiring changes
- `app/auth.py` — already implements Clerk→Supabase JWT contract
- `app/graph.py` — approval gate already in place
- `app/nodes/orchestration.py` — already handles coordinate → execute flow
- `app/nodes/lifecycle.py` — LS-01 through LS-06 already implemented
- `app/tools/marketplace.py` — read/write tools already defined
- `app/db/supabase.py` — already reads/writes LoadSaathi tables via caller JWT
- `app/db/factory.py` — already supports Supabase + SQLite
- `app/voice.py` — voice intake already implemented
- `app/service.py` — AgentService already drives the graph

---

## F. Proposed API Contracts (Not Existing)

### Authentication Handshake
```http
GET /api/disha/auth/verify
Authorization: Bearer <Clerk Supabase JWT>

Response: { user_id: string, role: "shipper"|"trucker"|"admin", demo_mode: boolean }
```

### Chat Request
```http
POST /api/disha/chat
Authorization: Bearer <JWT>
Body: { message: string, thread_id?: string }

Response (ndjson):
  { type: "chunk", text: string }
  { type: "done", status: string, thread_id: string, approval_required: boolean, pending_action: {...}, candidates: [...], demo_mode: boolean }
```

### Approval Request
```http
POST /api/disha/approve
Authorization: Bearer <JWT>
Body: { thread_id: string }

Response: { status: string, reply: string }
```

### Error Response
```json
{ "error": "string", "status": number, "request_id": "string" }
```

---

## G. Security and Reliability Risks

1. **JWT secret sharing** — DISHA needs `SUPABASE_JWT_SECRET` to verify Clerk-issued Supabase tokens. This is highly sensitive (can sign JWTs).
2. **Same Supabase project required** — For RLS to work correctly, DISHA must connect to LoadSaathi's Supabase project using the same JWT secret.
3. **No service-role key in frontend** — DISHA's `SupabaseStore` forwards caller JWT; service-role key must never reach the client.
4. **Column mapping mismatches** — DISHA's `SupabaseStore` uses different column names than LoadSaathi schema; must be reconciled before writes.
5. **RLS write restrictions** — System writes (`notifications`, `credit_scores`, etc.) are `TO service_role` only; DISHA's write tools may hit RLS boundaries.
6. **Backend availability** — Marketplace must remain functional if DISHA backend is down (graceful degradation required).
7. **Rate limiting** — DISHA has in-memory rate limits (30 chat/min, 10 write/min, 60 voice/min); per-instance, not distributed.

---

## H. Missing Components and Technical Gaps

1. **Column mapping layer** — DISHA's `SupabaseStore` columns (`transporter_user_id`, `shipper_user_id`, `budget_inr`) vs LoadSaathi (`trucker_id`, `shipper_id`, `budget_per_tonne`).
2. **Floating widget component** — Not yet created in LoadSaathi repo (existing `Disha.tsx` is a mascot, not a full chat widget).
3. **DISHA backend deployment** — No Cloud Run/EC2/Vercel function configuration exists yet.
4. **Postgres checkpointer** — DISHA uses SQLite; production may need Postgres for LangGraph checkpoints.
5. **Shared user profiles** — DISHA's `user_profiles` table is separate from LoadSaathi's `users` table.
6. **Voice in widget** — DISHA has STT/TTS; LoadSaathi widget needs voice UI integration.
7. **Approval UI** — DISHA's `ApprovalCard` exists in DISHA frontend; LoadSaathi needs its own.

---

## I. Prioritized Implementation Roadmap

| Phase | Focus | Repository | Key Files | Risks | Rollback |
|---|---|---|---|---|---|
| 0 | Preparation | Both | None (audit only) | N/A | N/A |
| 1 | UI integration | LoadSaathi | `DishaFloatingWidget.tsx`, `.env.example`, `vercel.json` | CSS conflicts with Freddy | Set `VITE_DISHA_UI=false` |
| 2 | Authentication | Both | `dishaClient.ts`, `app/config.py`, `.env` | JWT secret sharing, user ID format | Revert CORS/env |
| 3 | Conversational intelligence | Both | `dishaClient.ts`, `app/main.py` (CORS) | Streaming reliability, CORS preflight | Disable widget |
| 4 | Read-only marketplace access | Both | `app/db/supabase.py` (column mapping) | RLS restrictions, column mismatches | Revert to demo data |
| 5 | Intelligent coordination | DISHA | `app/nodes/lifecycle.py`, `app/nodes/orchestration.py` | Missing-field extraction | Revert node changes |
| 6 | Approved operations | Both | `app/tools/marketplace.py` (column mapping), widget approval UI | RLS write restrictions | Revert tool mappings |
| 7 | Voice experience | Both | `app/voice.py`, widget voice UI | STT costs, browser compatibility | Disable voice |

---

## J. Outstanding Questions

1. Will DISHA connect to LoadSaathi's production Supabase project or a separate one?
2. Should the floating widget replace LoadSaathi's existing `Disha.tsx` mascot component?
3. Who owns DISHA backend deployment and infrastructure costs?
4. What is the SLA requirement for DISHA backend availability?
5. Which LLM provider will be used in production?
6. Will DISHA's SQLite checkpointer be replaced with Postgres for production?
7. How will user onboarding profiles be shared between LoadSaathi and DISHA?

---

## K. Read-Only Confirmation

**Confirmed: No source files, production configurations, database records, or deployments were modified during this audit.**

All inspection was read-only using file reads, directory listings, grep searches, and read-only git commands. No `write`, `edit`, `bash` with mutations, or any other modifying operations were performed.

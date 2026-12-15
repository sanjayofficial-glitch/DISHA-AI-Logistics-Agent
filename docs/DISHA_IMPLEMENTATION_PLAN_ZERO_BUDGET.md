# DISHA Zero-Budget Multi-Agent Implementation Plan

**Repository:** `C:\Users\sanja\DISHA-AI-Logistics-Agent`  
**Branch:** `feature/disha-langgraph`  
**Budget:** ₹0 (no paid APIs, no paid infrastructure, no mandatory subscriptions)  
**Status:** Planning — implementation not yet started  
**Based on:** Repository forensic audit (see `DISHA_AUDIT_REPORT.md`)

---

## 1. Executive Summary

DISHA currently has **one LangGraph agent** with five nodes (`understand → discover → rank → coordinate → execute`) and an approval gate. The audit confirmed **zero of the 14 specialized agents** from the LoadSaathi blueprint are implemented.

This plan builds the first **four interconnected agents** into a single genuinely working end-to-end workflow:

1. **LS-01 Shipper Intake Agent** — parses natural-language shipment requests into structured intent
2. **LS-03 Address Normalization Agent** — canonicalizes Indian city names using local data
3. **LS-05 Matchmaker Agent** — ranks vehicles using the existing deterministic scorer + LLM reasoning
4. **Cargo Compatibility Engine** — filters co-loading by commodity compatibility matrix

These four form a complete pipeline: intake → normalize → match → compatibility-check → present to user with approval gate.

**Architecture principle:** Preserve the existing 5-node LangGraph pipeline intact. Add new agent nodes alongside it, refactor `understand` into a supervisor/router, and wire agents via conditional edges. No working component is replaced without a demonstrated technical reason.

**AI policy:** Ollama local inference (small quantized model) with deterministic demo planner fallback. No paid APIs required.

---

## 2. Zero-Budget Policy Reference

See `DISHA_ZERO_BUDGET_POLICY.md`. Key constraints applied throughout this plan:

- Ollama local inference at `http://localhost:11434` (no API billing)
- Deterministic demo planner fallback when Ollama is unavailable
- SQLite local persistence (no Supabase required for demo)
- Local city→pincode fixture (no Nominatim API calls required for demo)
- All demo data explicitly labeled synthetic

---

## 3. Architecture Decisions

### 3.1 Preserve existing pipeline

The existing graph (`disha-agent/app/graph.py`) is **not deleted or rewritten**. It compiles with `interrupt_before=["execute"]` and is fully tested (43 tests pass).

### 3.2 Multi-agent graph refactoring

New graph structure (additive, not replacement):

```
START → supervisor → route_by_intent
supervisor → LS-01 (shipper intake) → LS-03 (address normalization) → LS-05 (matchmaker) → Cargo Compatibility → coordinate → (interrupt before) execute → END
supervisor → understand (general chat / fallback) → END
```

- **`supervisor`** (new node): Classifies user intent and routes to the appropriate agent chain or to general chat.
- **`LS-01 Shipper Intake`** (new node): Extracts structured shipment intent from raw message.
- **`LS-03 Address Normalization`** (new node): Canonicalizes origin/destination city names.
- **`LS-05 Matchmaker`** (new node): Runs the existing deterministic scorer, enhanced with LLM reasoning for explanations.
- **`Cargo Compatibility`** (new node): Filters candidates by commodity compatibility matrix.
- **`coordinate`** (existing): Stages pending action, requires human approval.
- **`execute`** (existing): Runs only after `/approve`.

The existing `understand` node remains as a fallback for non-shipment queries (help, track, chat, remember).

### 3.3 State extensions

`DishaState` (in `disha-agent/app/state.py`) gains optional fields:
- `normalized_origin`, `normalized_destination` (from LS-03)
- `compatibility_check` (from Cargo Compatibility)
- `agent_chain` (list of agents that processed the request, for audit)
- `supervisor_route` (which route the supervisor chose)

No existing fields are removed or renamed.

### 3.4 Ollama provider

New file: `disha-agent/app/providers/ollama.py`

- Calls `http://localhost:11434/api/generate` (or `/api/chat`)
- Model: configurable via `OLLAMA_MODEL` env var (default: `llama3.2:1b`)
- Timeout: 30s (configurable via `OLLAMA_TIMEOUT_S`)
- Structured output: requests JSON mode, validates against Pydantic schema
- Fallback: if Ollama is unreachable, `get_provider()` returns `DemoProvider`
- Honesty: never claims LLM execution when demo mode is active

### 3.4 Tool permissions

Each agent declares which tools it may call:
- LS-01: read-only (no writes)
- LS-03: read-only (no writes)
- LS-05: read-only (no writes)
- Cargo Compatibility: read-only (no writes)
- `coordinate` / `execute`: write tools, gated by approval

---

## 4. Phase-by-Phase Implementation Plan

### Phase 0 — Foundation & Critical Fixes (P0)

| Task | File(s) | Acceptance Criteria |
|------|---------|---------------------|
| Create `DISHA_ZERO_BUDGET_POLICY.md` | Root | Policy document exists, reviewed |
| Fix ShipperPortal auto-approve bypass | `frontend/src/components/ShipperPortal.tsx` | Submit stops at `approval_required`, requires manual Approve click (matches ChatView) |
| Add GitHub Actions CI workflow | `.github/workflows/ci.yml` | `pytest` + `npm run build` run on push/PR |
| Fix `eligible_trucks_found` metric | `disha-agent/app/events.py` | Metric returns a real count, not always `None` |
| Document Ollama model options | `DISHA_ZERO_BUDGET_POLICY.md` | List of compatible small quantized models with RAM requirements |

### Phase 1 — Ollama Local LLM Provider

| Task | File(s) | Dependencies | Acceptance Criteria |
|------|---------|--------------|---------------------|
| Create Ollama provider class | `disha-agent/app/providers/ollama.py` | `httpx` (already installed) | Provider connects to `localhost:11434`, returns text, handles connection refused gracefully |
| Add Ollama to provider abstraction | `disha-agent/app/providers/__init__.py` | `ollama.py` | `get_provider()` returns Ollama when `OLLAMA_API_BASE` or `OLLAMA_MODEL` is set; falls back to demo otherwise |
| Add Ollama env vars | `disha-agent/.env.example` | None | `OLLAMA_API_BASE`, `OLLAMA_MODEL`, `OLLAMA_TIMEOUT_S` documented with placeholder values |
| Test Ollama provider (mocked) | `disha-agent/tests/test_ollama.py` | `ollama.py` | Mocked successful call returns text; mocked connection error falls back to demo |

### Phase 2 — LS-01 Shipper Intake Agent

| Task | File(s) | Dependencies | Acceptance Criteria |
|------|---------|--------------|---------------------|
| Define intake input/output schemas | `disha-agent/app/nodes/__init__.py` or new file | Pydantic v2 (already installed) | `ShipperIntakeInput` (raw message) and `ShipperIntakeOutput` (structured intent: action, origin, destination, goods, weight, vehicle_type, pickup_date, budget, missing_fields, clarification) |
| Implement LS-01 node | `disha-agent/app/nodes/__init__.py` | Ollama provider or demo | Node extracts intent from message; returns structured output; sets `state["intent"]`; handles missing fields with clarification |
| Integrate LS-01 into graph | `disha-agent/app/graph.py` | LS-01 node | Graph routes `START → supervisor → LS-01 → ...` for shipment intents |
| Write intake tests | `disha-agent/tests/test_ls01_intake.py` | LS-01 node | Unit tests for intent extraction with mocked Ollama; missing-field clarification; Hinglish phrases ("kal", "aaj", "rourkela se ranchi") |
| Update state schema | `disha-agent/app/state.py` | None | `agent_chain` and `supervisor_route` fields added |

### Phase 3 — LS-03 Address Normalization Agent

| Task | File(s) | Dependencies | Acceptance Criteria |
|------|---------|--------------|---------------------|
| Create city→pincode fixture | `disha-agent/app/data/cities.json` | None | Local fixture with East India cities (Rourkela, Ranchi, Kolkata, Jamshedpur, Bhubaneswar, Cuttack, Patna, Siliguri, Durgapur, Asansol, Paradip, Nagpur, Raipur, Bilaspur, Gaya, Dhanbad, Bokaro, Balasore, Berhampur) |
| Implement LS-03 node | `disha-agent/app/nodes/__init__.py` | `cities.json` | Node normalizes origin/destination to canonical names; sets `state["normalized_origin"]`, `state["normalized_destination"]`; unknown cities pass through unchanged |
| Integrate LS-03 into graph | `disha-agent/app/graph.py` | LS-03 node | Graph routes `LS-01 → LS-03 → LS-05` for shipment intents |
| Write normalization tests | `disha-agent/tests/test_ls03_address.py` | LS-03 node | Tests for canonicalization, case insensitivity, unknown city passthrough, Hinglish variants |

### Phase 4 — LS-05 Matchmaker Agent (LLM-Enhanced)

| Task | File(s) | Dependencies | Acceptance Criteria |
|------|---------|--------------|---------------------|
| Refactor `rank` node into LS-05 Matchmaker | `disha-agent/app/nodes/__init__.py` | Existing `matching.py` scorer | Matchmaker node calls existing `rank_candidates()`, then uses Ollama/demo to generate human-readable explanation of top 3 candidates |
| Structured match output | `disha-agent/app/nodes/__init__.py` | None | Output includes `candidates` with per-factor scores, `match_summary`, `compatibility_required` flag |
| Integrate LS-05 into graph | `disha-agent/app/graph.py` | LS-05 node | Graph routes `LS-03 → LS-05 → coordinate` for shipment intents |
| Write matchmaker tests | `disha-agent/tests/test_ls05_matchmaker.py` | LS-05 node | Tests for deterministic scoring integration, LLM explanation generation (mocked), empty results handling |

### Phase 5 — Cargo Compatibility Engine

| Task | File(s) | Dependencies | Acceptance Criteria |
|------|---------|--------------|---------------------|
| Define compatibility matrix | `disha-agent/app/tools/compatibility.py` | None | Matrix from LoadSaathi blueprint: ALLOWED / CONDITIONAL / STRICTLY BLOCKED for commodity pairs |
| Implement compatibility check node | `disha-agent/app/nodes/__init__.py` | `compatibility.py` | Node filters candidates: removes STRICTLY BLOCKED, marks CONDITIONAL with notes, preserves ALLOWED |
| Integrate into graph | `disha-agent/app/graph.py` | Compatibility node | Graph routes `LS-05 → Cargo Compatibility → coordinate` |
| Write compatibility tests | `disha-agent/tests/test_compatibility.py` | Compatibility engine | Tests for all matrix combinations from blueprint |

### Phase 6 — LS-04 Quote Agent & LS-06 Booking Confirmation

| Task | File(s) | Dependencies | Acceptance Criteria |
|------|---------|--------------|---------------------|
| Implement LS-04 Quote Agent | `disha-agent/app/nodes/__init__.py` | Matchmaker output | Node estimates price based on distance, weight, vehicle type; outputs structured quote |
| Implement LS-06 Booking Confirmation | `disha-agent/app/nodes/__init__.py` | Quote output | Node validates booking rules before staging `pending_action`; requires human approval via existing gate |
| Write quote & confirmation tests | `disha-agent/tests/test_ls04_quote.py`, `test_ls06_confirm.py` | Nodes | Unit tests with mocked providers |

### Phase 7 — Testing, Build, Documentation

| Task | File(s) | Acceptance Criteria |
|------|---------|---------------------|
| Run full backend test suite | `disha-agent/tests/` | All tests pass (existing + new) |
| Run frontend typecheck + build | `frontend/` | `tsc --noEmit` clean, `vite build` emits dist |
| Update `DISHA_ARCHITECTURE.md` | `docs/disha/DISHA_ARCHITECTURE.md` | Documents new agent nodes, graph flow, Ollama provider |
| Update `DISHA_IMPLEMENTATION_PLAN.md` | `docs/disha/DISHA_IMPLEMENTATION_PLAN.md` | Marks phases complete with evidence |
| Update zero-budget policy | `DISHA_ZERO_BUDGET_POLICY.md` | Documents Ollama usage, model requirements, fallback behavior |

---

## 5. Per-Agent Specifications

### 5.1 LS-01 Shipper Intake Agent

**Responsibility:** Parse natural-language freight requests into structured shipment intent.

**Input:** `ShipperIntakeInput { message: str, user_id: str }`

**Output:** `ShipperIntakeOutput { action: "find_truck"\|"find_load"\|"create_request"\|"chat"\|"help", origin: str\|None, destination: str\|None, goods: str\|None, weight_tonnes: float\|None, vehicle_type: str\|None, pickup_date: str\|None, budget_inr: float\|None, missing_fields: list[str], clarification: str\|None, summary: str }`

**Tool permissions:** Read-only (no database writes). May call `search_trips`/`search_shipments` only after normalization + matching (not in intake itself).

**Error handling:** If Ollama fails and demo planner cannot parse, returns `clarification` asking user to rephrase. Never crashes.

**Tests:** `test_ls01_intake.py` — intent extraction, missing fields, Hinglish phrases, mocked Ollama success/failure.

**Integration:** Called by `supervisor` node when intent is shipment-related. Output feeds into LS-03.

---

### 5.2 LS-03 Address Normalization Agent

**Responsibility:** Canonicalize Indian city names for reliable matching.

**Input:** `{ origin: str\|None, destination: str\|None }`

**Output:** `{ normalized_origin: str\|None, normalized_destination: str\|None, unmapped: list[str] }`

**Data source:** Local fixture `disha-agent/app/data/cities.json` (no external API calls for demo).

**Error handling:** Unknown cities pass through unchanged and are listed in `unmatched`.

**Tests:** `test_ls03_address.py` — canonicalization, case insensitivity, unknown cities, Hinglish variants.

**Integration:** Called after LS-01, before LS-05. Normalized names used by `search_trips`/`search_shipments`.

---

### 5.3 LS-05 Matchmaker Agent

**Responsibility:** Rank vehicles/loads using deterministic scoring + LLM reasoning for explanations.

**Input:** `{ normalized_origin, normalized_destination, weight_tonnes, budget_inr, pickup_date, goods, vehicle_type }`

**Output:** `{ candidates: list[Candidate], match_summary: str, total_found: int, search_mode: str }`

**Tool permissions:** Read-only. Calls existing `search_trips`/`search_shipments` via store, then `rank_candidates()` from `matching.py`.

**LLM role:** Ollama (or demo fallback) generates `match_summary` explaining why top candidates were selected. Never fabricates data — only summarizes actual ranked results.

**Tests:** `test_ls05_matchmaker.py` — deterministic scoring integration, LLM explanation (mocked), empty results.

**Integration:** Called after LS-03, before Cargo Compatibility. Output feeds into compatibility check.

---

### 5.4 Cargo Compatibility Engine

**Responsibility:** Filter candidates by commodity compatibility matrix (from LoadSaathi blueprint).

**Input:** `{ candidates: list, goods: str }`

**Output:** `{ candidates: list, blocked: list[dict], compatibility_notes: list[str] }`

**Matrix:** From LoadSaathi blueprint section 5.2:
- Heavy Steel + Fragile Ceramics → STRICTLY BLOCKED
- Heavy Steel + Hazardous Chemicals → ALLOWED (with containment)
- Fragile Ceramics + Hazardous Chemicals → STRICTLY BLOCKED
- etc.

**Error handling:** Unknown commodity → neutral (no filtering, note added).

**Tests:** `test_compatibility.py` — all matrix combinations from blueprint.

**Integration:** Called after LS-05, before `coordinate`. STRICTLY BLOCKED candidates removed; CONDITIONAL marked with notes.

---

### 5.5 LS-04 Quote Agent (Phase 6)

**Responsibility:** Estimate price for matched shipment.

**Input:** Matched candidates + shipment details.

**Output:** `{ estimated_price_inr: float, price_breakdown: dict, confidence: str }`

**Pricing factors:** Distance (route), weight, vehicle type, base rate per tonne.

**Tests:** `test_ls04_quote.py`.

---

### 5.6 LS-06 Booking Confirmation Agent (Phase 6)

**Responsibility:** Validate booking rules and stage confirmation action.

**Input:** Selected candidate + shipper confirmation.

**Output:** `pending_action` of type `confirm_request`, staged for approval gate.

**Constraint:** Never auto-confirms. Always routes through `interrupt_before=["execute"]`.

**Tests:** `test_ls06_confirm.py`.

---

## 6. Supervisor / Router Node

**Responsibility:** Classify user intent and route to the appropriate agent chain.

**Logic:**
- If message matches shipment patterns (origin/destination/weight/goods) → route to `LS-01`
- If message is general chat/help/track → route to existing `understand` node
- If message is "remember that..." → route to existing memory path
- If message is "accept offer"/"confirm request" → route to `coordinate` directly

**Output:** `supervisor_route: str` (audit trail).

**Tests:** `test_supervisor.py` — routing classification for each intent type.

---

## 7. Testing Strategy

| Layer | Scope | Command |
|-------|-------|---------|
| Unit | Each agent node in isolation with mocked Ollama | `pytest tests/test_ls0*.py tests/test_compatibility.py tests/test_supervisor.py` |
| Integration | Full graph: intake → normalize → match → compatibility → coordinate | `pytest tests/test_chat.py` (existing) + new end-to-end tests |
| Ollama fallback | Demo mode when Ollama unavailable | `pytest tests/test_ollama.py` |
| Frontend | Typecheck + build | `npx tsc --noEmit && npx vite build` |
| Full suite | All tests | `pytest tests -q` |

**Test data:** Synthetic fixture data only. No real LoadSaathi data. No production Supabase connection.

**Coverage target:** All new agent nodes have ≥1 test file each. Existing 43 tests continue to pass.

---

## 8. Documentation Updates

| File | Update |
|------|--------|
| `docs/disha/DISHA_ARCHITECTURE.md` | Add agent node descriptions, graph flow diagram, Ollama provider section |
| `docs/disha/DISHA_IMPLEMENTATION_PLAN.md` | Mark phases 0-6 status with evidence |
| `DISHA_ZERO_BUDGET_POLICY.md` | Document Ollama model requirements, RAM estimates, fallback behavior |
| `disha-agent/README.md` | Add Ollama setup instructions, new environment variables |

---

## 9. Acceptance Criteria Summary (First 4 Agents)

1. User types: "Rourkela se Ranchi, 8 ton industrial goods, kal"
2. Supervisor routes to LS-01 Shipper Intake → structured intent extracted
3. LS-03 Address Normalization → "rourkela" → "Rourkela", "ranchi" → "Ranchi"
4. LS-05 Matchmaker → searches trips, ranks with deterministic scores (route 35% / capacity 25% / price 20% / date 10% / reliability 10%)
5. Cargo Compatibility → checks "Industrial Goods" against commodity matrix, filters STRICTLY BLOCKED
6. `coordinate` stages `pending_action` → `approval_required = true`
7. Frontend shows Approve/Reject cards; user must click Approve
8. `execute` runs only after approval → writes PENDING request to SQLite
9. All steps logged in EventStore; Command Center shows pipeline progress
10. Demo mode works without Ollama (deterministic planner fallback)
11. 43 existing tests + all new tests pass
12. Frontend builds cleanly

---

## 10. What Is NOT in Scope for This Plan

- LS-02 through LS-14 beyond LS-04 and LS-06 (to be planned in subsequent iterations)
- Real Supabase integration (untested, no credentials)
- Real Gemini/Groq API keys (optional only, not required)
- Cloud deployment (Cloud Run/Vercel — optional, not required for demo)
- Escrow settlement, proxy telephony, WebRTC tracking (LoadSaathi subsystems, not DISHA agent)
- Persistent rate limiting (in-memory is acceptable for demo)

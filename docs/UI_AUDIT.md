# DISHA — UI Audit

**Phase 1 of the DISHA Complete UI/UX Blueprint. Documentation only — no application code was changed in this phase.**

- Audit date: 2026-12-04
- Branch: `arena/9b3d7c1d-disha-ai-logistics-agent` (base `6072ca6`, branched from `feature/agent-intelligence`)
- Method: every claim below was verified by reading the file, running the app, or calling the live API. Nothing is assumed from the playbook or from the brief.
- Backend baseline: `pytest -q` → **101 passed**
- Frontend baseline: `npm run build` → **success** (300 KB JS / 87.5 KB gzip)
- Live API: booted on `:8000` in demo mode and exercised endpoint by endpoint.

---

## 1. Executive summary

DISHA is **not** a greenfield project and it is **not** a 51-screen product. It is a working
competition build with a genuinely good backend (FastAPI + LangGraph + approval gate + deterministic
scoring) and a **single inconsistent frontend skin**.

The gap is almost entirely **presentation and honesty-through-UI**, not backend capability:

| Finding | Impact |
|---|---|
| The repo has **10 sections** in one SPA shell, **51 target screens** in the brief | ~41 screens are NOT BUILT; 6 are partial |
| The shell is a **dark navy "Command Center"**; the brand is **warm white + orange + navy** | Visual identity contradicts the LoadSaathi guidelines |
| `index.css` sets `bg-slate-950 text-slate-100` globally, but every page renders on `bg-slate-50` | **The whole app is visually broken today** — see §2.1 |
| Three large components (`CommandCenter`, `ShipperPortal`, `TruckerPortal`, ~700 LOC) are **dead code** | Confusing, but reusable |
| Two **real backend bugs** block the Command Center from ever showing data | See §5 |
| The chat reply is **empty whenever candidates are returned** | The core AI experience looks broken — see §5.1 |
| The brief assumes cargo-compatibility checks exist | They **do not exist** in the backend — see §4.3 |

Everything above is fixable **without redesigning the backend**.

---

## 2. Frontend architecture (verified)

- **Framework:** React 19 + Vite 6 + TypeScript 5.6, Tailwind 3.4, `lucide-react` icons.
- **Routing:** *none.* There is no router dependency. `AppShell.tsx` holds a `section` string in
  `useState` and switches views with a `switch` statement (`SectionView`). There are **no URLs**,
  no deep links, no back button, no bookmarkable screens.
- **State:** `useState` in pages + `localStorage` for the demo token, user, language and mute flag.
- **API client:** `src/lib/api.ts` — one shared `fetch` wrapper, JWT in `Authorization: Bearer`,
  `ApiError` with status, typed functions per endpoint. Well-built; **keep it**.
- **Auth:** `DemoLogin.tsx` only. Four hardcoded demo accounts. No registration, no OTP, no role
  selection, no onboarding. `App.tsx` gates on a token in `localStorage`.
- **No test runner** in `frontend/package.json` (script list is `dev`, `build`, `typecheck`, `preview`).
- **No responsive nav** — a desktop sidebar and a mobile drawer; there is **no bottom navigation**,
  although this is an Android-first brief.

### 2.1 The global style bug (verified, blocking)

`frontend/src/index.css`:

```css
body { @apply bg-slate-950 text-slate-100 antialiased; }
```

`bg-slate-950` is near-black and `text-slate-100` is near-white. But `AppShell.tsx` renders
`<div className="min-h-screen bg-slate-50 text-slate-800 ...">`, and every page uses white cards on
light-grey surfaces. The result in practice:

- The `<body>` is painted near-black, and light text is inherited by anything outside a
  `text-slate-800` container.
- `Settings`, `Matching`, `Pricing`, `Vehicles`, `Shipments`, `Approvals`, `Activity`, `Overview`
  all use `text-slate-500`/`text-slate-400` on white cards — those are fine — but form controls,
  placeholders and any element not explicitly re-coloured inherit near-white text on light grey.
- `ChatView.tsx` is the exception: it was written for a **dark** theme (`bg-slate-900/60`,
  `border-slate-800`, `bg-slate-950`). So the chat is dark-on-dark-grey while the rest of the app is
  light. **The product has two conflicting themes at the same time.**

This single line is the highest-value one-line fix in the repo, and it is the anchor of the design
system work in Phase 2.

### 2.2 Component inventory (verified)

| File | LOC | Status |
|---|---|---|
| `appShell/AppShell.tsx` | 173 | **LIVE.** Navy sidebar, mobile drawer, 10 sections |
| `pages/Overview.tsx` | 101 | **LIVE** |
| `pages/AiAssistant.tsx` | 9 | **LIVE** — thin wrapper around `ChatView` |
| `pages/Shipments.tsx` | 178 | **LIVE** — role-branched (shipper vs transporter) |
| `pages/Vehicles.tsx` | 153 | **LIVE** — transporter publish form + trip table |
| `pages/Matching.tsx` | 153 | **LIVE** — search + PTL panel |
| `pages/Pricing.tsx` | 74 | **LIVE** — freight estimate |
| `pages/Negotiations.tsx` | 153 | **LIVE** — counter-offers |
| `pages/Approvals.tsx` | 87 | **LIVE** — approve/reject |
| `pages/Activity.tsx` | 95 | **LIVE** — events + notifications |
| `pages/Settings.tsx` | 148 | **LIVE** — account, language, memory |
| `components/ChatView.tsx` | 305 | **LIVE** — exports `CandidateCard` and `ApprovalCard` used by 4 other pages |
| `components/DemoLogin.tsx` | 86 | **LIVE** |
| `components/CommandCenter.tsx` | 196 | **DEAD CODE** — never imported |
| `components/ShipperPortal.tsx` | ~230 | **DEAD CODE** — never imported |
| `components/TruckerPortal.tsx` | ~180 | **DEAD CODE** — never imported |
| `ui/primitives.tsx` | 145 | **LIVE** — `Card`, `StatCard`, `Badge`, `PageHeader`, `EmptyState`, `ScoreBar`, `EstimatePanel` |
| `components/DemoBadge.tsx` | 13 | **LIVE** — but styled `amber-300` for a dark theme; unreadable on light cards |

The three dead components prove the intended UX (Command Center, portals) was designed and then
orphaned when the SPA shell was introduced. Their logic is worth salvaging; their styling is not.

### 2.3 Existing design tokens (verified)

`tailwind.config.ts` defines a **partial, non-brand** palette:

```ts
disha: { 50:#fff8ed, 100:#ffefd4, 500:#f97316, 600:#ea580c, 700:#c2410c }  // Tailwind orange, NOT #F15A24
navy:  { 950:#0a1628, 900:#0f1f38, ... , 100:#dce6f5 }                       // NOT #0D2340
```

There is **no** `blue` token (`#2E6FB5` missing), no slate/light-grey/soft-grey/warm-white tokens,
no font-family definition (Inter/Manrope are not loaded at all — `index.html` has no font link), no
spacing/radius/shadow/motion scale, and no typography scale.

`disha-500` (`#f97316`) is used for primary actions. The official primary is `#F15A24`. They are
close but **not the same colour**, and a brand audit would fail on it.

---

## 3. Navigation and information architecture (verified)

Current sidebar order (identical for shipper and transporter):

```
Overview · AI Assistant · Shipments · Vehicles · Matching · Pricing · Negotiations · Approvals · Activity · Settings
```

Problems:

1. **Role-blind.** A shipper sees "Vehicles / publish availability"; a transporter sees
   "Post a shipment". Pages branch internally, but navigation does not.
2. **"Overview" is not role-aware either** — it shows global marketplace counts to everyone.
3. **No hierarchy.** Ten flat items, no grouping, no active-task context.
4. **No notification surface** despite `/portal/notifications` existing.
5. **No Founder/Command Center entry** even though that is the headline demo screen.
6. **No mobile bottom navigation.** The Android-first requirement is unmet.
7. **No task context.** Once a user starts a task in chat, nothing in the UI shows which thread is
   live, how far it got, or that an approval is waiting — you must remember to click Approvals.

The intended IA (implemented in Phase 3) groups by *job*, not by feature:

- **Ask DISHA** (home + conversation) — the default landing surface
- **My work** (shipments/vehicles/loads/matching/tracking)
- **Approvals** (the human-in-the-loop queue)
- **Operations** (Command Center: agents, execution, escalations, system, audit)
- **Account** (profile, language, notifications, security, help)

---

## 4. Backend capability inventory (verified — this is the source of truth for what UI may claim)

### 4.1 Endpoints (25 routes, all live)

| Endpoint | Auth | What it really does |
|---|---|---|
| `GET /health` | no | service + db + demo_mode |
| `POST /auth/demo-login` | no | **dev only**; mints HS256 dev JWT (60 min TTL); refused in production or when Supabase is configured |
| `POST /chat` | JWT | runs the LangGraph, returns **NDJSON** (`chunk`* + `done`) |
| `POST /approve` / `POST /reject` | JWT | resumes/aborts the interrupted graph — owner-checked |
| `GET /threads` | JWT | thread ids for the caller |
| `GET /threads/{id}/events` | JWT | structured events (owner-checked) |
| `GET/POST/PATCH/DELETE /memory` | JWT | per-user facts |
| `GET /metrics` | JWT | computed from the events store — **currently 500s, see §5** |
| `POST /market/search/trips` | JWT | scored trip search |
| `POST /market/quote` | JWT | deterministic **estimate** (corridor table) |
| `GET /market/stats` | JWT | counts + caller-scoped pending requests |
| `POST /market/ptl` | JWT | partial-truckload feasibility (demo corridor) |
| `GET /market/trips` | JWT | active vehicle availability |
| `GET /approvals` | JWT | owner-scoped pending approvals |
| `GET /portal/shipper/requests` | JWT | caller's requests + `status_explained` |
| `GET /portal/trucker/shipments` | JWT | pending shipments, neutral-scored |
| `GET /portal/trucker/offers` | JWT | caller's offers |
| `GET /portal/negotiations/{req}` | JWT | participants only |
| `GET /portal/notifications` | JWT | last 50 for the caller |

### 4.2 The agent workflow (verified `app/graph.py`)

```
START → understand → discover → rank → coordinate → [INTERRUPT] → execute → END
```

- `understand`: demo planner or LLM; emits `understand/done`
- `discover`: `search_trips` or `search_shipments`; emits `discover/ok|error`
- `rank`: deterministic scoring in `matching.py`; emits `rank/done`
- `coordinate`: builds a `pending_action`; emits `coordinate/approval_required`
- `execute`: **only after approval**; emits `execute/done|error`

So **DISHA has exactly 5 pipeline nodes and 5 agents in the execution sense**: understand, discover,
rank, coordinate, execute. It emits **5 event types** (`understand`, `discover`, `rank`,
`coordinate`, `execute`) with statuses `done | ok | error | skipped | approval_required | rejected |
expired`.

**There is no LS-01…LS-14 agent fleet in this repository.** Those identifiers appear only in the
brief. The brief instructs: *"Do not assume every agent is fully implemented. Display only
capabilities verified in the repository."* The Command Center therefore **must** present the real
5-node pipeline as the agent surface, and must present LS-01…LS-14 as a **roadmap / not-implemented**
catalogue if shown at all. Minting 14 fake agent cards would be a direct violation of the brief and
of the repo's honesty rules (`payload_summary`, `source`, `is_demo` everywhere).

### 4.3 What the brief assumes but the backend does NOT have

| Brief asks for | Reality | UI must therefore say |
|---|---|---|
| Cargo compatibility analysis | **No such module.** Matching scores route/capacity/price/date/reliability only. PTL explicitly returns `cargo_restrictions: "not assessed (demo schema has no cargo restrictions)"` | "Not assessed" — never a green tick |
| Truck fleet management | No truck entity. Only `trips` (availability rows) | "Vehicle availability", not "Fleet" |
| Live GPS tracking | **No GPS, no telemetry, no location provider.** `track` intent returns an honest "unavailable" reply (verified `test_track_returns_honest_unavailable`) | An explicit **"not connected"** state |
| Route & ETA | `CORRIDOR_KM` — a **10-entry synthetic table**; `routing_source()` returns `demo_corridor_table` | Distances labelled **assumption** |
| OTP / ePOD / pickup verification / WhatsApp | **None exist** | Mark as NOT BUILT |
| Chat between users | No messaging table | Mark as NOT BUILT |
| Support / disputes | No ticket model | Mark as NOT BUILT |
| Audit logs | **No audit table.** Only `events` (per-thread) | Events ≠ audit; say so |
| Analytics & performance | `/metrics` computes 6 values from events; several are legitimately `null` | `null` → "unavailable", never a guess |
| System health/integrations | `GET /health` only (db + demo flag) | Show exactly that |
| Notifications | Rows exist, **read-only**; no mark-as-read endpoint | Read-only list |
| Registration / OTP verification | `demo-login` only | Demo sign-in only, clearly labelled |
| Founder role | Roles are `shipper | transporter` **only**; no `founder`/`admin` role exists in the JWT or store | Command Center cannot be role-gated server-side today |

This table is the single most important input to the design. **A beautiful screen that implies a
capability the backend lacks is a defect, not a feature.**

---

## 5. Defects found during the audit (verified, reproduced)

### 5.1 `done.reply` is empty when candidates exist — the core chat looks broken

`app/service.py::_respond` copies `result.get("reply")`. But `rank()` sets `state["reply"]`,
and `coordinate()` **overwrites** it for search actions with `"no write action"` handling… in
practice the `done` event for a `find_truck` returns `"reply": ""` while the text is only delivered
as `chunk` events. Verified with a live call:

```
status: ok | thread: thr-21aa6b0b450e
reply: (empty)
candidates: 3
```

`ChatView.tsx` renders `{revealed || fullReply}` where both derive from `msg.done.reply ?? msg.text`,
and `msg.text` is `""` for streamed messages. **The user sees an empty assistant bubble plus three
candidate cards, and the "Here are the best matching trucks" text is silently discarded.**

Fix (frontend-only, no contract change): accumulate `chunks` from the NDJSON stream into the message
text. This is also what makes the streaming feel real.

### 5.2 `GET /metrics` returns HTTP 500

Reproduced against the live server:

```
GET /metrics → HTTP/1.1 500 Internal Server Error
IndexError: No item with that key   (app/events.py:127)
```

Cause: the metrics query selects only `thread_id, node, created_at`, but the loop then reads
`r["payload_summary"]`. Every `Overview` and `CommandCenter` metric tile therefore shows the error
state. **Two-line backend fix** (select the column) — not a redesign.

### 5.3 Approval payloads are not exposed outside chat

`GET /approvals` returns only `thread_id, type, summary, created_at`. The **payload**
(origin, destination, weight, price, `request_id`) lives only in the LangGraph checkpoint. So the
Approvals screen can show a one-line summary but **cannot show what is being approved** — which is
exactly what a human gate must show. A small read-only backend addition is needed (owner-checked,
additive, does not change any existing contract).

### 5.4 `confirmed_at: "-4"` from the seed

`GET /portal/shipper/requests` returns `"confirmed_at": "-4"`, and `status_explained` renders
"Confirmed — booking finalized. **Recorded -4.**" This is seeded demo data feeding a user-visible
string. Cosmetic but embarrassing on a demo screen; fix in the seed/explanation formatter.

### 5.5 Non-functional / gaps

- **No routes/URLs** — cannot deep-link to an approval or a thread. Blocks "open this task" UI.
- **No error boundary.** A thrown render error blanks the app.
- **`DemoBadge`** uses `text-amber-300` — invisible on the white cards it sits on.
- **`window.prompt()`** is used in `ChatView` for "Remember" — a native dialog in a premium UI.
- **Placeholders are not translated** despite `PLACEHOLDERS[getLanguage()]` (Hindi/Hinglish exist,
  English default) — but the assistant itself replies in Hinglish by default. Mixed-language UX.
- **`/market/ptl`** requires `load_ids` of `SHP-*` ids, but the Matching page populates the load
  dropdown from `/portal/trucker/shipments` — correct — while the trip dropdown is populated from
  the *search results* only, so a fresh visitor cannot run PTL without searching first. Minor.

---

## 6. What must NOT change (constraints honoured by this work)

- FastAPI app, LangGraph graph shape, SQLite/Supabase store selector, JWT contract.
- Existing endpoint paths and response shapes (additive fields only).
- The human approval gate and its owner checks (`service.approve/reject`).
- `demo_mode` labelling and every `is_demo` / `source: "synthetic_seed_data"` marker.
- No connection to production Supabase. No secrets in the browser. No credentials in the repo.
- The 101 passing backend tests.

---

## 7. Verdict

| Dimension | Verdict |
|---|---|
| Backend capability | **Strong.** Honest, tested, approval-gated, demo-labelled |
| Backend UI-support surface | **Incomplete** — no approval payloads, no audit, no tracking, no notifications write |
| Frontend architecture | **Salvageable.** Good API client; no router; no tokens; two themes |
| Frontend visual execution | **Broken today** (global `bg-slate-950`) and off-brand |
| Navigation / IA | **Role-blind, flat, URL-less, no mobile bottom nav** |
| Screen coverage vs brief | **10 of 51** pages exist; 6 more partially; ~35 not built |
| Test coverage (frontend) | **None** |
| Honour of "never fake it" rule | Backend: excellent. Frontend: weak (empty chat bubble, hidden capabilities, no "not built" states) |

**The work is therefore: build a brand-compliant design system, a real responsive shell with URL
routing, honest capability states, and the 6 milestone screens — on top of the existing backend,
with two small backend fixes and one additive read-only endpoint.**

Proceed to `docs/SCREEN_INVENTORY.md`.

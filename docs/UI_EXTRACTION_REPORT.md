# Disha Load Sathi — Frontend UI Extraction & Competition-Grade UX Audit

**Audit date:** 2026-12-05 · **Repo:** `DISHA-AI-Logistics-Agent` · **Scope:** `frontend/` (React 19 + Vite + Tailwind CSS 3)
**Auditor role:** Principal Frontend Architect / UI-UX Auditor · **Status:** Read-only extraction — no code changed.

---

## 1. Tech Stack & Styling Inventory

### 1.1 Installed dependencies (`frontend/package.json`)

| Package | Version | Type | Role |
|---|---|---|---|
| `react` | ^19.0.0 | dependency | UI runtime |
| `react-dom` | ^19.0.0 | dependency | DOM renderer |
| `lucide-react` | ^0.454.0 | dependency | **Only icon library** |
| `vite` | ^6.0.3 | dev | bundler/dev server |
| `tailwindcss` | ^3.4.15 | dev | styling |
| `autoprefixer` / `postcss` | ^10.4.20 / ^8.4.49 | dev | PostCSS pipeline |
| `typescript` | ~5.6.3 | dev | type checking |
| `@vitejs/plugin-react` | ^4.3.4 | dev | React transform |
| `@types/react`, `@types/react-dom` | ^19 | dev | TS types |

**Notable absences:** no router (react-router / tanstack-router), no state library (redux/zustand/jotai), no data-fetching layer (react-query/SWR), no chart library (recharts/chart.js), no animation library (framer-motion), no component library (shadcn/radix/mantine/headlessui), no form library, no testing framework (no vitest/jest/playwright), no linting configured (no eslint/prettier deps).

### 1.2 Tailwind configuration (`tailwind.config.ts`)

- **Content paths:** `./index.html`, `./src/**/*.{ts,tsx}`.
- **Custom colors — `disha` palette** (the only brand token):
  - `disha-50 #fff8ed`, `disha-100 #ffefd4`, `disha-500 #f97316` (orange-500), `disha-600 #ea580c`, `disha-700 #c2410c`.
  - The rest of the UI is built directly on Tailwind's `slate` palette (`slate-950` base background, `slate-800/900` surfaces, `slate-100/200/300/400` text) plus `amber` (demo/labels), `emerald` (success/approve), `red` (errors/reject).
- **Custom shadows:** `glow-amber` (0 0 24px rgba(249,115,22,.14)), `glow-emerald` (emerald tint). Used for "active/AI/approval" emphasis.
- **Animations/keyframes:** `pulse-slow`, `wave` (voice equalizer bars).
- **Dark/light mode:** dark-only. No `darkMode` variant configured, no light theme, no toggle. `bg-slate-950` on `body`.
- **Plugins:** none.

### 1.3 Global CSS (`src/index.css`)

- `@layer base`: `body` → `bg-slate-950 text-slate-100 antialiased`, amber selection color.
- `@layer components` (shared primitives, the closest thing to a design system):
  - `.glass` — translucent surface: `bg-white/5 border border-white/10 backdrop-blur-md` (+hover border).
  - `.lift` — hover translate/scale micro-interaction.
  - `.press` — active scale-95 press feedback.
  - `.chip` — tiny uppercase label pill.
- `@layer utilities`: `.text-balance`, `.scrollbar-hide`.

### 1.4 Environment & secrets handling

- **API base URL:** `VITE_DISHA_API_URL` (read in `src/lib/api.ts` via `import.meta.env`), default `http://127.0.0.1:8000`. Set in `frontend/.env` (localhost); production must override. Backend CORS must whitelist the origin.
- **Auth token storage:** `localStorage` only:
  - `disha_demo_token` — raw JWT (Bearer).
  - `disha_demo_user` — `{user_id, display_name, role}` JSON.
  - `disha_muted` — voice mute flag.
  - No cookies, no memory-only session, no expiration handling beyond a hard `clearSession()` on HTTP 401.
- **Hardcoded URLs:** backend base default `http://127.0.0.1:8000`; no other external URLs. **No API keys ever stored client-side** (explicit comment in api.ts).

---

## 2. Complete Route & Page Map

There is **no router**. Navigation is a stateful tab switcher in `App.tsx` (`type Tab = "chat" | "voice" | "command" | "shipper" | "trucker"`). URL never changes.

### Global shell (`App.tsx`)

- Sticky top header: logo mark (gradient orange square + Sparkles), DISHA wordmark, `DemoBadge`, tab nav (5 tabs), user display name (hidden on small screens), logout button.
- Fixed footer: pulsing amber dot + "DEMO MODE — synthetic data" + honesty line.
- Guest gate: if no token → `DemoLogin`; else shell.

| # | View | Entry component / file | Role | Layout | Interactive elements |
|---|---|---|---|---|---|
| 0 | **Login / Landing** | `DemoLogin.tsx` | Guest | Centered card (max-w-md), logo, amber demo callout, 4 account buttons | 4 demo-account buttons, error text |
| 1 | **Disha Chat** | `ChatView.tsx` | Both (all logged-in) | 2-col grid: chat panel (`glass`, full-height) + right sticky "My memory" aside (desktop only) | message composer (textarea + mic + send), Remember button, Memory refresh, mute toggle, voice listening/speaking indicators, approval card, candidate cards, fact delete |
| 2 | **Voice Mode** | `VoiceIntake.tsx` | Both | Single centered column (max-w-2xl); setup card → session card | role/mode/language selector buttons, Start button, big circular mic button, confirm/cancel buttons, typed fallback input, mute/reset, result card |
| 3 | **Command Center** | `CommandCenter.tsx` | Both (ops view) | 3-col grid: pipeline timeline · active shipment + route SVG + matched trucks (CandidateCard) · activity feed; full-width metrics row below | auto-refresh (8s polling), no manual controls besides nothing (view-only) |
| 4 | **Shipper Portal** | `ShipperPortal.tsx` | Shipper | 2-col grid: create-request form card (left, fixed 420px) + "My requests" list | 7-field form (origin, destination, goods, weight, vehicle select, date, budget), submit, inline approve/reject card, Confirm-booking per request |
| 5 | **Trucker Portal** | `TruckerPortal.tsx` | Trucker | 2-col grid: compatible pending loads (left, scrollable) + "My offers & jobs" | price input + Send-offer per load, Accept-offer per pending offer |

**Notes:**
- All 5 main views are reachable by *any* logged-in user regardless of role (no gating — a shipper can open Trucker Portal and vice versa).
- No landing/marketing page, no public "about product" surface (login is the first screen).
- No dedicated trip/milestone tracker view (route visualization exists only inside Command Center's active-shipment card).
- No admin/events page beyond Command Center's feed. No settings page. No notifications view (API exists, `myNotifications()` is defined but never rendered).

---

## 3. Component Tree & Reusability Audit

### 3.1 Hierarchy

```
main.tsx
└── App.tsx (shell: header tabs / footer / auth gate)
    ├── DemoLogin (guest)
    ├── ChatView          ──┬─ MessageRow (inline; typewriter reveal, system/user/assistant)
    │                       ├─ CandidateCard (EXPORTED → reused by CommandCenter)
    │                       └─ ApprovalCard (EXPORTED; also duplicated inline in ShipperPortal)
    ├── VoiceIntake       ──┴─ VoiceResultCard (inline)
    ├── CommandCenter     ──┬─ RouteMap (inline SVG), EmptyMap, Sparkline (inline SVG), Metric
    │                       └─ CandidateCard (imported from ChatView)
    ├── ShipperPortal     ──┴─ inline approval card (copy of ApprovalCard)
    └── TruckerPortal     ──┴─ inline offer/load cards
Hooks: useVoice.ts (shared by ChatView + VoiceIntake)
API: lib/api.ts (single client)
```

### 3.2 God components (>250 lines)

| File | Lines | Verdict |
|---|---|---|
| `ChatView.tsx` | 504 | **God component** — hosts 3 subcomponents + voice + chat + memory + approval flows |
| `VoiceIntake.tsx` | 420 | **God component** — setup + session + voice + result cards in one file |
| `CommandCenter.tsx` | 296 | Large — 4 inline subcomponents + polling orchestration |
| `ShipperPortal.tsx` | 278 | Large — form + list + approval card inline |
| `TruckerPortal.tsx` | 188 | Medium |
| `api.ts` | 323 | Single-file API client (acceptable but could split per domain) |
| `useVoice.ts` | 177 | Focused hook (good) |
| `App.tsx` | 112 | Clean shell (good) |

### 3.3 Duplication / missing primitives

**Duplicated code:**
1. **Approval card** — implemented 2× (exported `ApprovalCard` in ChatView; nearly identical inline block in ShipperPortal).
2. **Status pill** — status badge styling re-pasted in ShipperPortal (confirmed/pending) and TruckerPortal (accepted/declined/pending) with slightly different color maps.
3. **Empty-state SVG illustrations** — 3+ hand-drawn inline SVGs (ChatView memory, CommandCenter EmptyMap, ShipperPortal, TruckerPortal ×2) with no shared component.
4. **Card/list row markup** — `glass rounded-xl p-4` load/request/offer rows are structurally identical yet hand-copied.
5. **Form input class string** — `inputCls` duplicated (ShipperPortal) vs inline equivalents elsewhere; no `Input`/`Select` primitive.
6. **Demo badge** — properly extracted (`DemoBadge.tsx`, 9 lines) ✅ — the one clean shared primitive.

**Missing shared primitives** (none exist today):
- `Button` (variants: primary/secondary/ghost/danger, loading state, min-h-44px touch target)
- `Card` / `Panel` (glass surface + header + optional hover)
- `StatusPill` / `Badge`
- `EmptyState` (icon + title + sub)
- `Skeleton` loading placeholders (all loading states are either nothing or a spinner text)
- `Field` / `Input` / `Select` / `Label`
- `Spinner` variant + `ErrorBanner`
- `RouteMap` / `Sparkline` (currently private to CommandCenter)
- `Modal`/`Drawer` (none exist anywhere)

---

## 4. Backend API & State Contract (Do Not Break)

All client calls flow through `src/lib/api.ts` (single `request()` wrapper: injects `Authorization: Bearer` from localStorage, parses `detail` errors, hard-clears session on 401).

| Method | Path | Payload → Response | Used by | Notes |
|---|---|---|---|---|
| POST | `/auth/demo-login` | `{user_id, display_name}` → `{token, user_id, display_name, demo_mode}` | DemoLogin | dev-only; 403 when real JWT secret configured |
| POST | `/chat` | `{message, thread_id}` → **ndjson stream**: `{type:"chunk", text}`*… then `{type:"done", status, thread_id, provider, reply, approval_required, pending_action, candidates, search_mode, demo_mode}` | ChatView, ShipperPortal, TruckerPortal | **streaming contract — chunk + done events** |
| POST | `/approve` | `{thread_id}` → `{status, reply}` | ChatView, ShipperPortal, TruckerPortal | resumes LangGraph thread past interrupt; 403 if not owner; 404 if nothing pending |
| POST | `/reject` | `{thread_id}` → `{status, reply}` | ChatView, ShipperPortal | writes nothing; state cleared |
| GET | `/threads` | → `{threads: string[]}` | CommandCenter | |
| GET | `/threads/{id}/events` | → `{events: [{id, thread_id, user_id, node, status, payload_summary, created_at}]}` | CommandCenter | powers pipeline + activity feed |
| GET | `/metrics` | → `{request_to_match_seconds, eligible_trucks_found, offers_sent, acceptance_rate, time_to_booking_confirmation_seconds, match_success_rate, is_demo, source}` | CommandCenter | `null` = unavailable (renders "unavailable", never estimate) |
| POST | `/market/search/trips` | `{origin, destination, weight_tonnes, pickup_date, budget_inr}` → `{candidates:[Candidate], count, is_demo, source}` | CommandCenter (direct `apiJson`) | read-only scored search |
| GET | `/portal/shipper/requests` | → `{requests: MarketplaceRequest[]}` | ShipperPortal, CommandCenter | |
| GET | `/portal/trucker/shipments` | → `{shipments: Shipment[]}` (scored, enriched) | TruckerPortal | |
| GET | `/portal/trucker/offers` | → `{offers: Offer[]}` | TruckerPortal | |
| GET | `/portal/notifications` | → `{notifications: []}` | — | **defined in client, unused in UI** |
| POST | `/voice/intake/start` | `{role, mode, language}` → `VoiceTurnResponse` | VoiceIntake | session-based |
| POST | `/voice/intake/turn` | `{session_id, transcript, confirm}` → `VoiceTurnResponse` | VoiceIntake | `confirm:true` confirms summary |
| GET | `/memory` | → `{facts:[Fact]}` | ChatView | |
| POST | `/memory` | `{text}` → `{fact}` | ChatView | explicit "remember" only |
| DELETE | `/memory/{id}` | → `{deleted}` | ChatView | |
| PATCH | `/memory/{id}` | `{text}` → `{fact}` | — | defined in backend; unused in UI |

**Key contract types (client-side):**
- `ChatDone` — `status` ∈ `ok | needs_input | approval_required | error`; `provider` string; `demo_mode` bool; `pending_action` (type/payload/summary/created_at); `candidates`.
- `Candidate` — `id, source_table, origin_city, destination_city, total_score, factors{key:{score,note}}, explanation, extra, is_demo, source`.
- `PendingAction` — `type, payload, summary, created_at`.
- `VoiceTurnResponse` — `session_id, role, mode, language, status(collecting|confirming|done), phase, field, filled, missing, summary, ask, offer_prompt, result, provider, demo_mode`.

### 4.1 Demo/provider badge handling
- `demo_mode` + `provider` arrive on every chat `done` event; ChatView renders `provider: <name>` + `DemoBadge` when `demo_mode`.
- Header and footer always show the amber demo badge / DEMO MODE line (persistent trust signal).
- Metrics and searches carry `is_demo: true` / `source: synthetic_seed_data` — shown in Command Center copy ("every number comes from the events store").

### 4.2 Approval (human-in-the-loop) handling
- `approval_required: true` ⇒ `pending_action` present ⇒ UI renders approval card (ChatView / ShipperPortal) or auto-approves (TruckerPortal `sendOffer`/`acceptOffer` **auto-approve after send** — a UX shortcut that skips the confirmation UI, still calls `/approve`).
- Reject clears pending state, nothing written. Owner enforcement at backend (403) surfaces as error text.
- Voice reads the approval summary aloud ("I'm ready to … Please approve or reject.").

### 4.3 Real-time / polling / voice
- **Polling:** CommandCenter polls every **8 s**: `/threads` → `/threads/{id}/events` → `/market/search/trips` → `/metrics`. No SSE/WebSocket anywhere (backend has no SSE endpoint for UI; a gap noted in docs).
- **Voice (ChatView):** browser Web Speech API (`useVoice`): listening indicator (wave bars), utterance-based transcription into input box, TTS replies, mute toggle, error fallback.
- **Voice (VoiceIntake):** guided/freeform sessions, Hinglish (`hi-IN`), hands-free auto-restart loop, typed fallback identical path, 404 session-expired and 429 rate-limit handling.
- **Typewriter effect:** MessageRow fakes streaming by revealing `done.reply` over time (the actual ndjson `chunk` events are parsed but **discarded** by `chat()`).

### 4.4 Auth flow
- DemoLogin → `/auth/demo-login` → token saved to localStorage → `App` shows shell. Logout clears keys. 401 anywhere clears session (forces re-login).

---

## 5. UX/UI Pain Points & Competition Gaps

### 5.1 Global
1. **No router / no deep links / no back button** — refresh anywhere lands on chat tab; demo demos can't link a screen.
2. **No role separation** — both portals + Command Center visible to everyone; a shipper sees trucker tools. Confusing for judges and for role-based UX.
3. **Dark-only, no theme system, no brand typography** — default system font stack; `slate` + orange reads as "generic dark dashboard", not a crafted brand.
4. **No loading skeletons anywhere** — portals show nothing while fetching; Command Center shows text spinner; first paint feels empty.
5. **8s polling** — wasteful and can look laggy; no optimistic updates, no live transport.
6. **No empty-state consistency** — 5 bespoke inline SVGs.
7. **No responsive nav** — tab bar overflows on mobile (`overflow-x-auto` inside header); portals' fixed 420px column and 3-col Command Center grid degrade poorly on phones — poor trucker/driver ergonomics (a core persona!).
8. **No notifications UI** despite backend support; truckers have no "you got a new load" nudge.
9. **Accessibility gaps:** no focus-visible styling, icon-only buttons mostly have `title` but not `aria-label`, no aria-live for stream/approval changes, small `text-[10px]` bodies everywhere, color-only status (amber/emerald/red) without supporting icons/text.

### 5.2 Per-view

**DemoLogin**
- Functional but plain: no product story, no phone mockup, no "what is Disha" hero, no differentiation between shipper/trucker value props; hardcodes localhost URL in UI copy.

**ChatView**
- Most polished view, but: no message timestamps; no assistant avatar/logo in bubbles (only text); "thinking…" is a pulsing dot — nothing shows *which agent stage* is running (the backend has a rich events pipeline, unused here); typewriter ignores real stream chunks; candidates render as dense factor-bar cards that are hard to scan; no ability to edit/retract a message; voice input has no visual transcript while speaking (only after).
- Approval card is good (before/after intent), but payload details are hidden (only summary + action type).

**VoiceIntake**
- Strong voice-first concept; but setup screen is a wall of 3 selector groups; no visual state machine (phase/field progress); "Captured so far" is a tag cloud, not a form-like checklist; result cards are text-only; no collapse of session when done; screen-reader unfriendly status text.

**CommandCenter**
- The **least finished** view despite being the "wow" candidate: pipeline timeline is a simple 5-dot list with hardcoded legacy node names (`understand/discover/rank/coordinate/execute` — **does not match the real LS-01→LS-06 chain** in the backend graph!); route map is a static hand-drawn SVG (no real map, no actual trip progress, no milestone dots); "Active shipment" picks `first pending request` implicitly — no selector; activity feed is dense monospace text; metrics row is good but sparkline is fake/decorative (hardcoded points).
- The **real** agent chain (supervisor → LS-01 → LS-03 → LS-05 → Cargo Compatibility → LS-04/LS-06 → coordinate → execute) never surfaces in the UI — a huge missed competition story.

**ShipperPortal**
- Form posts through natural-language chat (a clever trick) but the user can't see the constructed message before sending; validation is minimal (only required fields); no city autocomplete (cities.json exists backend-side); no error inline per-field; "My requests" list is decent but lacks match status, offer counts, timeline, or a way to view matched trucks per request (only Command Center shows matches for the first pending request).

**TruckerPortal**
- Core driver flow is good (price input → send offer) but: auto-approve bypasses the visible approval moment (trust/control gap); no "new load" notification; no trip/milestone/earnings view; score is one number + explanation text — no factor bars like ChatView's candidate cards; no quick-actions for common driver workflows.

**Overall competition gaps**
- No "AI agent at work" visualization (agent step timeline with live states) — the LangGraph story is invisible to judges.
- No data storytelling: no map of India corridors, no demand heatmap, no live market pulse.
- No polish details: no custom fonts, no gradients beyond logo, no noise/grain/texture, no distance/stat microcopy, no empty-state illustration system, no animated transitions between tabs.
- No demo script affordance (the repo has a 5-scene demo script in docs but the UI has no guided tour / sample prompts on home).

---

## 6. Redesign Blueprint Recommendation

**Constraint:** preserve 100% of Section 4 contracts (endpoints, payloads, fields, `demo_mode`/`provider` labels, approval flow). All changes are additive UI/UX.

### 6.1 Design system (tokens first)
- **Typography:** adopt a display face for headlines (e.g. `Space Grotesk` or `Sora`) + a workhorse body (e.g. `Inter`), loaded via `@fontsource` packages (no external CDN). Set `font-display` and `font-sans` utilities. Numerals `tabular-nums` for metrics.
- **Color:** keep the orange (`disha`) as the single accent; introduce a *true* brand palette: `ink-950` deep navy-black base, precise surface tiers (raise contrast from `slate-900` to a blue-black), semantic system tokens (`success/emerald`, `warning/amber`, `danger/red`, `info/sky`), and an optional light theme for the login/landing.
- **Extend Tailwind:** shadows, radii scale (rounded-2xl cards), focus-visible rings, `safe-area` utilities, motion tokens (durations/easings).
- **Primitives to build** (all new): `Button` (primary/ghost/danger + loading), `Card/GlassCard`, `StatusPill`, `EmptyState`, `Skeleton`, `Field/Input/Select`, `Modal`, `Drawer`, `Toast` (for approve/reject/errors), `AgentStep` timeline item, `RouteMap` (upgraded), `MetricCard` (real sparkline from events).

### 6.2 Layout shell
- **App shell:** persistent left rail (desktop) / bottom nav (mobile) — Chat, Voice, Command, Shipper, Trucker, each visually grouped by role. Role-aware access: show Shipper/Trucker/Command per logged-in role (keep both visible if demo flag on, but label them).
- **Overview/Dashboard tab (new, optional but recommended):** one screen that tells the demo story — market pulse (today's corridors, loads, active agents), live agent activity, and quick actions.

### 6.3 Hero wins for the judges
1. **Live Agent Pipeline visualization** — replace CommandCenter's offline node list with a real-time step timeline driven by `/threads/:id/events`, showing the actual chain: `supervisor → LS-01 intake → LS-03 normalize → LS-05 match → cargo check → quote/booking → approval card → execute`. Animate transitions (spinner → check → glow). This is the single biggest storytelling upgrade.
2. **Real map + route animation** — embed a lightweight SVG India map (static asset, no API) with an animated dashed route between cities (origin → destination) and a truck marker; add milestone chips (pickup → en route → delivered) from request state.
3. **Reasoning transparency** — In chat, show the candidate match as a *score breakdown card* (already exists) and add a collapsible "why did Disha pick this?" panel fed by `explanation` + factor notes. For approvals, show the before/after diff (payload summary vs current state).
4. **Voice-first trucker mode** — redesign VoiceIntake as a full-screen focused hands-free flow with a big waveform, progress checklist of captured fields (✓ chips), and a "confirm and go" one-tap approval; add a driver quick-actions strip (Find load → Offer → Accept).
5. **Data storytelling on Command Center** — real sparklines from events store, "requests → matches → offers → bookings" mini-funnel, and an activity stream grouped by thread with timestamps.
6. **Polished login/landing** — hero copy ("Your freight agent for India"), the two role personas as visual cards, sample prompts, and a "built for the Dubai AI Competition" subtle badge removed (keep demo label honest).

### 6.4 Honesty & competition rules to preserve
- Demo badge stays persistent; never imply real data.
- `unavailable` metrics stay "unavailable" — never fill with estimates.
- Approval gate must remain visible (no silent auto-approve in the final demo; keep the TCP moment — move TruckerPortal's implicit auto-approve to an explicit confirmation too).

### 6.5 Migration order (do not break API)
1. Introduce design tokens + primitives (pure additive).
2. Replace hardcoded strings/classes view-by-view.
3. Extract `ApprovalCard`, `StatusPill`, `EmptyState`, `Skeleton`, `RouteMap` into shared components.
4. Add router (React Router) with the 5 views as routes — app-level only, API untouched.
5. Rebuild CommandCenter with real agent pipeline + route map + metrics.
6. Rebuild VoiceIntake as full-screen voice flow.
7. Mobile pass (bottom nav, single-column grids, touch targets ≥44px).
8. A11y pass (focus-visible, aria-live for stream/approval, semantic headings).

---

*Report generated from static code inspection — no files modified. See `docs/disha/` for backend architecture cross-reference.*

# DISHA — Page Implementation Plan

**Status: all 12 phases executed.** See `UI_IMPLEMENTATION_REPORT.md` for results, remaining limitations, and the verified test/build output.

Sequenced to **never break a working product**. Every phase ends green: `pytest` ≥ 101 passing,
`npm run build` clean, and a live smoke check of the screens touched.

**Guiding rules (from the brief and the repo's own rules)**
1. Frontend adapts to FastAPI/LangGraph. **No backend redesign.**
2. Never imply a capability the backend does not have.
3. No hardcoded data in production surfaces; demo data is always labelled.
4. Isolated dev/demo data only. Never touch production Supabase.
5. Every visible button works or is disabled with a stated reason.

---

## Phase 0 — Audit *(COMPLETE)*
- [x] Framework, backend, routes, components, auth, roles, workflow, endpoints, streaming, models,
      integrations, responsiveness, CSS tokens, tests, placeholders — all inspected.
- [x] Live API exercised; real payloads captured.
- [x] 2 blocking defects + 1 contract gap identified (see `UI_AUDIT.md` §5).
- Output: `UI_AUDIT.md`, `SCREEN_INVENTORY.md`, `DESIGN_SYSTEM.md`, `COMPONENT_INVENTORY.md`, this file.

---

## Phase 1 — Correctness before cosmetics *(COMPLETE)*

| # | Change | File | Risk |
|---|---|---|---|
| 1.1 | Fix `GET /metrics` 500 (`payload_summary` not selected) | `disha-agent/app/events.py` | none — pure bugfix |
| 1.2 | Expose approval **payload** (additive `payload` key) | `disha-agent/app/service.py` | additive only |
| 1.3 | Sanitise `confirmed_at` display (`"-4"` → readable) | `disha-agent/app/main.py::_status_explained` | cosmetic |
| 1.4 | Add backend tests for 1.1–1.3 | `disha-agent/tests/test_ui_contract.py` | none |

**Acceptance:** `/metrics` returns 200 with 6 keys; `/approvals` includes a payload dict for each
row; tests 101 → 104+ green; no existing response key changed.

---

## Phase 2 — Design tokens & primitives *(COMPLETE)*

- [x] `tailwind.config.ts` → official palette, fonts, radius, shadow, motion, keyframes
- [x] `index.css` → CSS custom properties, **fix `body`** (`bg-slate-950` → warm canvas), reduced motion
- [x] `index.html` → Inter + Manrope from Google Fonts, theme-color, meta description
- [x] `ui/primitives.tsx` → Button, IconButton, Input/Select/Textarea/Field, Card, Badge, Chip,
      CapabilityBadge, Avatar, Skeleton, Tooltip, ProgressBar, ScoreBar, MetricCard
- [x] `ui/feedback.tsx` → Empty/Loading/Error/Success, Modal, Sheet, ConfirmationDialog, Toast
- [x] `lib/capabilities.ts` → single source of truth for live/estimate/not-built
- [x] `lib/format.ts` → ₹, dates, relative time

**Acceptance:** a token audit shows **zero** raw hex or off-palette Tailwind hues outside
`tailwind.config.ts`/`tokens.ts`; every primitive renders in light theme; build green.

---

## Phase 3 — Shell, routing, responsive foundation *(COMPLETE)*

- [x] `lib/router.tsx` — hash routes (`#/assistant`, `#/activity`, `#/matching`, `#/approvals`,
      `#/operations`, `#/account`, …), `navigate`, back/forward, deep links
- [x] `ui/shell/AppShell.tsx` — canvas, responsive nav, role-aware items, active-approval badge
- [x] `DesktopSidebar` (grouped), `NavRail` (tablet), `MobileNav` (bottom, 5 items + sheet)
- [x] `TopBar` with breadcrumb, demo badge, approval indicator
- [x] `ErrorBoundary`
- [x] Migrate the 10 existing sections onto routes **without changing their behaviour**

**Acceptance:** every nav item changes the URL; refresh preserves the screen; mobile has a bottom
nav; no horizontal overflow at 360px on any existing screen; build green.

---

## Phase 4 — Authentication & onboarding (brief 1–7) *(COMPLETE)*

- [x] `Splash` (poster + mascot, ≤ 600ms, honours reduced motion)
- [x] `Welcome` (3-slide value prop, skippable, real capability list)
- [x] `RoleSelect` (Shipper / Transporter cards → filters demo accounts)
- [x] `Login` (demo account list, loading, error, `DEMO MODE` notice, link to "what's not built")
- [x] `Registration` / `OTP` / `BusinessOnboarding` → **one honest `NotAvailable` screen** stating
      exactly which backend contract is missing
- [x] Auth state machine in `App.tsx`; session expiry handling (401 → login with reason)

**Acceptance:** keyboard-only sign-in works; wrong backend → readable error; no dead buttons;
reload keeps session; 5 screens reachable by URL.

---

## Phase 5 — DISHA Home & conversation (brief 8–11)  ★ milestone *(COMPLETE)*

- [x] `DishaMascot` SVG with 9 expressions
- [x] `AssistantHome` — greeting, mascot, 4 real suggestions, capability strip, live task card
- [x] `ChatConversation` — **fix streamed chunks** (render `chunks.join("")` when `reply` is empty)
- [x] `ChatComposer` — Enter/send, Shift+Enter, mic (feature-detected), char counter
- [x] `TaskUnderstanding` panel — parsed intent → editable chips → "this is what I understood"
- [x] Per-thread URL `#/assistant/:threadId`
- [x] Error/429/401 states; retry

**Acceptance:** the "Find a vehicle…" prompt shows reply text **and** 3 candidate cards (today it
shows an empty bubble); streamed text appears progressively; no fake typing; `provider`/`demo_mode`
visible; a11y pass on composer.

---

## Phase 6 — Live agent activity (brief 12–13, 17)  ★ milestone *(COMPLETE)*

- [x] `TaskTimeline` page (`#/activity/:threadId`) built from `/threads/{id}/events`
- [x] Node → mascot expression mapping, statuses, relative time, tool summary
- [x] Auto-refresh while a run is in flight; stop when terminal
- [x] `ActivityFeed` (cross-thread) keeps the global view
- [x] Execution detail drawer (node, status, duration where measurable, raw summary)
- [x] Completion receipt on `execute/done`

**Acceptance:** a real chat run produces 4–6 timeline rows matching the API exactly; no invented
steps; polling stops on terminal state; timeline is `aria-live=polite`.

---

## Phase 7 — Matching, decisions, approval (brief 14–16, 18–22)  ★ milestone *(COMPLETE)*

- [x] `MatchingResults` — filters, sort, score explanation, empty-with-guidance
- [x] `DecisionCard` with 5 factors + weighted formula + expandable notes
- [x] `Comparison` view for 2–3 candidates
- [x] `ApprovalQueue` — **payload shown**, type icon, age, expiry note, approve/reject with
      confirmation, receipt after decision
- [x] `PostShipment` form (revive `ShipperPortal` logic) with full validation
- [x] Shipper vs transporter dashboards (real role split)
- [x] `VehicleAvailability` (ex-`Vehicles`)

**Acceptance:** approve/reject from the queue works against the real gate; a rejected action writes
nothing; the approval card names origin/destination/weight/price; form validation blocks bad input.

---

## Phase 8 — Logistics depth & honest tracking (brief 23–35) *(COMPLETE)*

- [x] `CargoCompatibility` — renders the PTL result **and** the `not assessed` truth
- [x] `FreightQuote` — restyled `EstimatePanel` (keep every assumption)
- [x] `LoadDiscovery` (revive `TruckerPortal`), `BookingDetails`
- [x] `Visibility` screen with three states: Estimated / Verified (none) / Not connected
- [x] `Notifications` (read-only, labelled)
- [x] Tracking/chat/support/disputes → `CapabilityMatrix` of not-built items

**Acceptance:** no screen claims GPS/OTP/ePOD/WhatsApp; compatibility never shows a pass it did not
compute; every estimate shows assumptions.

---

## Phase 9 — Founder Command Center (brief 36–45)  ★ milestone *(COMPLETE)*

- [x] `OperationsOverview` — live pipeline, work queue, activity (revive dead `CommandCenter`)
- [x] `AgentRoster` — the **5 real nodes** + LS-01…LS-14 roadmap table with true status
- [x] `AgentDetail` — events for that node across threads, error rate where computable
- [x] `ExecutionMonitor`, `TaskBoard`
- [x] `ApprovalQueue` (shared with Phase 7)
- [x] `SystemHealth` — from `GET /health` only
- [x] `EventLog` — explicitly *not* an audit log
- [x] `Analytics` — 6 real metrics, `null` → "unavailable"

**Acceptance:** no fabricated agent, no fabricated metric; every number traceable to an endpoint;
Command Center renders correctly with **zero** data (empty state) and with real data.

---

## Phase 10 — Account & support (brief 46–51) *(COMPLETE)*

- [x] `Profile` (read-only truth), `Language`, `Security & privacy` (JWT TTL, session), `Help &
      about` (build info, capability matrix), `Memory` management
- [x] Edit-profile / notification-prefs → honest `NotSupported` rows

**Acceptance:** no editable field that cannot save; language persists; memory CRUD works.

---

## Phase 11 — Integration & functional testing *(COMPLETE)*

- [x] Playwright-free smoke script via `fetch` against the running API for all 25 endpoints
- [x] Frontend typecheck + build in CI
- [x] Manual matrix: shipper / transporter × mobile / tablet / desktop
- [x] Regression: all 101+ backend tests, `git diff --check`, secret scan

---

## Phase 12 — Performance, accessibility, final build *(COMPLETE)*

- [x] Bundle budget check (≤ 120 KB gzip) — report actual
- [x] Lighthouse-style manual a11y checklist per screen
- [x] 360px / 768px / 1280px / 1440px screenshots
- [x] Final `docs/UI_IMPLEMENTATION_REPORT.md` with screenshots and remaining limitations

---

## Deliberately out of scope

Registration, OTP, profile onboarding write, GPS tracking, ETA, OTP pickup verification, ePOD,
user chat, disputes, notification preferences, audit log, escalation centre, LS-agent fleet — all
**BLOCKED BY BACKEND** and shipped as honest capability states instead of fake screens.

## Definition of done (per screen)

1. Reachable by URL, back/forward works.
2. Loading, empty, error and success states designed.
3. Works at 360px with no horizontal scroll; 768px two-pane where useful; 1440px full layout.
4. Keyboard reachable; visible focus; labelled controls.
5. Every number traceable to a real endpoint or explicitly labelled demo.
6. No capability claimed that the backend lacks.
7. Build green.

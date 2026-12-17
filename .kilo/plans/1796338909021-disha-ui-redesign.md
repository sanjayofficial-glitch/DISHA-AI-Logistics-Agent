# DISHA UI Redesign — Logistics Control Tower

**Goal:** Rebuild the `frontend/` as a dark logistics control tower per the DISHA UI/UX design specification (inspiration board + engineering handoff): 64px left rail, 280px case/inbox rail, split workbench (identity bar + thread + pipeline + composer), 360px context rail (Facts/Timeline/Evidence/Audit), visible 7-stage agent pipeline, evidence chips + source drawer, approval cards with before/after diffs, SSE-driven orchestration, keyboard-first, WCAG 2.2 AA.

**Repo/branch:** `C:\Users\sanja\DISHA-AI-Logistics-Agent`, branch `feature/disha-langgraph` (never develop on `main`).

**Stack (keep, no new UI libs):** React 19, Vite, Tailwind CSS, lucide-react icons. Existing auth/session helpers in `frontend/src/lib/api.ts` stay in place.

---

## Key decisions

1. **State model:** lightweight React context/reducer store keyed by `caseId`, `runId`, `stageId`, `evidenceId`, `proposalId`, `approvalId` (spec §5). Server truth separate from ephemeral UI state. Types in `frontend/src/lib/types.ts` (Case, Scope, Freshness, Evidence, Proposal, Approval, Run, Stage, UIState).
2. **Real-time:** native `EventSource` SSE client (`src/lib/sse.ts`) with `Last-Event-ID` reconnect, dedupe by `event_id`, snapshot+replay cursor on reconnect, 10s stall → "Connection delayed" retaining last-known state. Maps spec §6 events to store reducers.
3. **Backend gap:** spec contract `GET /api/cases/:caseId/runs/:runId/events` does not exist yet (backend is thread-based: `/threads/:id/events`). Interim: SSE client written against the spec contract plus an adapter shim for `/threads/:id/events` mapped to run/stage events. Marked as integration risk below.
4. **Routing/filter state:** `URLSearchParams` (no router library); filters URL-addressable.
5. **Streaming:** replace ChatView's fake token-by-token typing with stable milestone streaming (spec §7 Motion: no token-by-token prose, no fake spinners).
6. **Fonts:** system font stack per spec tokens (`Inter, ui-sans-serif, system-ui`) — avoid external font dependency; revisit if brand requires.

---

## Ordered tasks

1. **Design tokens** — `frontend/src/styles/tokens.css` (extend `index.css`): `--bg-0`..`--bg-3`, `--border`, `--border-strong`, `--text-1..3`, semantic colors cyan/violet/amber/red/green, `--focus`, radii (`--radius-sm/md/lg`), spacing, font-sans/mono, text sizes, motion values (`--motion-fast` 150ms, `--motion-normal` 220ms). Map to Tailwind in `tailwind.config.ts` (`disha.cyan/violet/amber/red/green`, slate surfaces).
2. **App shell** — rewrite `App.tsx` layout: left rail (logo + nav items Command/Exceptions/Approvals/Runs/Saved views/Settings, tooltips + unread/severity badges), case rail, workbench, context rail. Responsive breakpoints ≥1280 / 1024–1279 / 768–1023 / <768 per spec §5. Case ID + severity preserved at every breakpoint; approval state never hidden behind overflow.
3. **CaseQueueRail** — `src/components/CaseQueueRail.tsx`: search, filter chips (severity, carrier, lane, facility, SLA, owner, freshness, approval status), queue tabs (All / Exceptions / Approval pending / Stale data), case rows (severity marker, case/shipment ID, primary exception, SLA/ETA delta, owner, updated time). Keyboard `j/k` traverse rows, `Enter` open case.
4. **Case identity bar** — `src/components/CaseIdentityBar.tsx`: case_id, shipment_id/order_id, origin → destination, mode, carrier, milestone, ETA + delta, severity, owner, scope, freshness; stale badge + Conflict badge when systems disagree.
5. **Conversation thread** — `src/components/ConversationThread.tsx`: durable work events; scope pill per user message (`Shipment SHP-2048 · Lane LAX→ORD`); assistant recommendation (concise recommendation, confidence label, evidence chips, affected objects, next action); tool/agent event rows (timestamped, expandable inputs/output/latency/source/retry); stable milestone wording; no typing animation.
6. **Agent pipeline** — `src/components/AgentPipeline.tsx`: stages Intake → Retrieve → Reconcile → Recommend → Approval → Execute → Verify; statuses Queued/Running/Waiting for data/Needs approval/Completed/Blocked/Failed/Skipped; stage row (label, named agent, status icon+text, started/finished, elapsed, output count, blocker; click opens stage drawer); parallel agents grouped under Retrieve/Recommend by responsibility (Tracking, Docs, Rate/Capacity, Exception Resolver, Compliance).
7. **Evidence system** — `EvidenceChip.tsx` (`TMS · Shipment SHP-2048 · 2m ago · Fresh`, states Fresh/Aging/Stale/Conflicting/Unverified) + `EvidenceDrawer.tsx` (source system, record ID, retrieved at, source timestamp, freshness budget, reconciliation result, owner, excerpt/value, linked case).
8. **Operational result cards** — `src/components/result-cards/`: ETA card, Route alternative card, Quote/capacity card, Exception card, Message draft card, Execution receipt card.
9. **Approval card** — `src/components/ApprovalCard.tsx`: Review required badge + action verb; before/after diff (carrier, route/legs, ETA, cost, SLA, customer promise, affected shipments, message text); evidence list with freshness/reconciliation; risk + reversibility (Reversible until … / Irreversible; policy reason if blocked); acting agent, requester, scope, generated-at, expires-at, audit link; controls Approve / Edit proposal / Request changes / Reject (reject & request-changes require reason; destructive controls need reason; keyboard focus order matches visual order).
10. **Composer** — `src/components/Composer.tsx`: ModeSelect (Quick check / Investigate / Plan), ScopePicker, LogisticsToolButton, PromptInput, Submit.
11. **Keyboard & accessibility** — 2px focus ring + 2px offset; status = text + icon + color; `aria-live="polite"` region (assertive for approval/destructive errors); keyboard map (⌘/Ctrl+K command palette, `/` case search, `g then e` Exceptions, `g then a` Approvals, `j/k` queue rows, `Enter` open case, `[`/`]` pipeline stage, `a` Approve only when pending approval open, `Esc` close drawers/modals); focus return to invoking control; `prefers-reduced-motion` → instant state changes; landmarks/labels; screen-reader identification of scope, severity, ETA, approval state, pipeline status, evidence freshness.
12. **Wire integration** — connect store + SSE + components into workbench; keep existing `/chat`, `/approve`, `/reject` working during transition; preserve demo-mode honesty labels; keep existing portals under new shell tabs unless superseded.
13. **Validation** — `npm run typecheck` and `npm run build` in `frontend/`; acceptance-criteria checklist from spec §8 (four regions at 1440px, sheets at ≤768px, URL-addressable filters, full pipeline render, parallel-agent grouping, no hidden chain-of-thought, source drawer for every material claim, stale/conflict blocks approval, approval card contents, distinct controls with reasons, server-side rejection on scopeHash mismatch/expiry/evidence change, no optimistic execution, audit history retention, SSE ordering/dedup/reconnect, stall state, retry creates new attempt id, reduced motion, WCAG AA contrast/keyboard/focus/labels, visual regression coverage of stale/conflict/pending-approval/blocked/failed/receipt states).

---

## Open questions (resolve before/while implementing)

1. **Backend SSE/case API:** confirm whether `/api/cases/:caseId/runs/:runId/events`, `/api/cases/:caseId/snapshot`, and proposal/approval/execution endpoints exist or are planned. If not, frontend ships the SSE client + `/threads/:id/events` adapter shim and flags the integration gap.
2. **Case model mapping:** spec types (Case/Scope/Freshness/…) have no current backend equivalents. Decide whether frontend derives case identity from existing thread/done payloads or uses seeded mock data until backend case API lands.
3. **Inter-tabs:** whether Shipper/Trucker portals move into the new shell as tabs or remain separate; keep them functional under the new shell either way.

---

## Risks

- **Integration risk:** SSE contract and case/approval APIs are spec targets, not yet implemented in `disha-agent/`. Mitigation: build frontend against spec contract with a thread-based adapter shim; integration test against real backend once available.
- **Scope risk:** spec is comprehensive; phase 1 should deliver shell + queue + identity bar + thread + pipeline + evidence + approval card. Result-card variants and full SSE replay can follow.
- **Compatibility risk:** replacing ChatView's streaming behavior changes existing UX; keep demo-mode honesty labels and `/chat` endpoint functional during the transition.

---

## Validation commands

```powershell
cd frontend
npm run typecheck   # tsc --noEmit
npm run build       # vite build
```

**Acceptance gate:** all spec §8 checklist items pass manually (layout at 1440px, sheets ≤768px, URL-addressable filters, keyboard behaviors, pipeline stages, evidence drawer, stale/conflict blocking approval, approval controls/reasons, no optimistic execution, SSE stall/reconnect, reduced motion, WCAG AA contrast/focus/labels).
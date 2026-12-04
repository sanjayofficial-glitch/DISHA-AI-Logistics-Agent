# DISHA — Component Inventory

## 1. Existing components (verified)

| Component | File | LOC | Used by | Verdict | Action |
|---|---|---|---|---|---|
| `AppShell` | `appShell/AppShell.tsx` | 173 | App | **Works**, off-brand navy-on-navy, no URLs, no bottom nav | **Replace** (Phase 3) |
| `NavContext` / `useNav` | same | — | 4 pages | `setSection(string)` — no routing | Replace with hash router |
| `Card` | `ui/primitives.tsx` | 145 | most | Fine; light-on-light border only | Keep, restyle to tokens |
| `StatCard` | same | — | Overview | Odd accent prop, no honesty state | Replace → `MetricCard` |
| `Badge` | same | — | 6 pages | Tones leak raw Tailwind (`emerald-*`, `red-*`) | Replace → token `Badge` |
| `PageHeader` | same | — | 10 pages | Duplicates demo badge | Replace → `PageHeader` + `CapabilityRow` |
| `EmptyState` | same | — | 8 pages | Static, no action | Extend with action + mascot |
| `ScoreBar` | same | — | Vehicles, CandidateCard | Good | Keep, retoken |
| `EstimatePanel` | same | — | Pricing, Chat | **Excellent honesty design** | Keep, retoken |
| `DemoBadge` | `components/DemoBadge.tsx` | 13 | shell, pages | `text-amber-300` — invisible on white | **Replace** → `CapabilityBadge` |
| `ChatView` | `components/ChatView.tsx` | 305 | AiAssistant | **Logic works**, dark theme, empty-reply bug | **Rebuild** (Phase 5) |
| `CandidateCard` *(exported)* | same | — | Chat, Matching, CommandCenter | Good data model | Promote → `DecisionCard` |
| `ApprovalCard` *(exported)* | same | — | Chat, Shipments, Vehicles, Negotiations | Good gate copy, no payload | Promote → `ApprovalCard` |
| `DemoLogin` | `components/DemoLogin.tsx` | 86 | App | Works, dark theme | **Replace** (Phase 4) |
| `CommandCenter` | `components/CommandCenter.tsx` | 196 | **nothing** | Dead code; useful pipeline/metric logic | **Revive** (Phase 9) |
| `ShipperPortal` | `components/ShipperPortal.tsx` | ~230 | **nothing** | Dead; has the only create-request form | **Revive** (Phase 7) |
| `TruckerPortal` | `components/TruckerPortal.tsx` | ~180 | **nothing** | Dead; has offer+accept flow | **Revive** (Phase 8) |
| `useVoice` | `hooks/useVoice.ts` | 100 | ChatView | Honest, feature-detected | Keep |

**Total existing UI LOC: ~3,258.** Roughly 600 LOC is dead. Roughly 800 LOC is reusable logic.

---

## 2. Target component library

Legend — **Status**: `KEEP` · `RESTYLE` · `NEW` · `MERGE` · `DELETE`
**Phase**: implementation phase (see `PAGE_IMPLEMENTATION_PLAN.md`)

### 2.1 Shell & layout (Phase 3)

| Component | Status | Phase | Replaces |
|---|---|---|---|
| `AppShell` | NEW | 3 | `appShell/AppShell.tsx` |
| `Sidebar` (desktop) | NEW | 3 | inline aside |
| `NavRail` (tablet) | NEW | 3 | — |
| `MobileNav` (bottom, 5 items + sheet) | NEW | 3 | drawer |
| `TopBar` | NEW | 3 | inline header |
| `PageHeader` | RESTYLE | 3 | `ui/primitives` |
| `PageContainer` | NEW | 3 | ad-hoc `max-w-[1440px]` |
| `SectionTabs` | NEW | 3 | — |
| `hashRouter` (`useRoute`, `navigate`) | NEW | 3 | `useNav` |
| `ErrorBoundary` | NEW | 3 | — |

### 2.2 Primitives (Phase 2)

| Component | Status | Phase | Note |
|---|---|---|---|
| `Button` | NEW | 2 | variants: primary/secondary/ghost/danger; sizes sm/md; loading state |
| `IconButton` | NEW | 2 | 44px target, `aria-label` required |
| `Input`, `Textarea`, `Select` | NEW | 2 | label + error + hint wired |
| `Field` (label/error wrapper) | NEW | 2 | — |
| `Card` | RESTYLE | 2 | token radius/elevation |
| `Badge` | RESTYLE | 2 | tokens only, no raw Tailwind hues |
| `Chip` | NEW | 2 | filter toggles |
| `CapabilityBadge` | NEW | 2 | **honesty primitive** — live/estimate/not_assessed/not_built/read_only |
| `Avatar` | NEW | 2 | initials, deterministic tint from navy/blue/slate only |
| `Skeleton` | NEW | 2 | shimmer respect reduced-motion |
| `Tooltip` | NEW | 2 | CSS-only, keyboard accessible |
| `Divider` | NEW | 2 | — |
| `ProgressBar` | NEW | 2 | determinant; used for capacity/utilization |
| `ScoreBar` | RESTYLE | 2 | from `ui/primitives` |
| `Stat` / `MetricCard` | NEW | 2 | `null` → "unavailable" |

### 2.3 Feedback & states (Phase 2)

| Component | Status | Phase |
|---|---|---|
| `EmptyState` | RESTYLE | 2 |
| `LoadingState` | NEW | 2 |
| `ErrorState` | NEW | 2 |
| `SuccessState` | NEW | 2 |
| `ConfirmationDialog` | NEW | 2 |
| `Sheet` (mobile) | NEW | 2 |
| `Modal` (desktop) | NEW | 2 |
| `Toast` + `ToastProvider` | NEW | 2 |
| `CapabilityNotice` | NEW | 2 |

### 2.4 Assistant (Phase 5–6)

| Component | Status | Phase | Source |
|---|---|---|---|
| `DishaMascot` | NEW | 5 | original SVG, 9 expressions |
| `AssistantGreeting` | NEW | 5 | — |
| `ChatComposer` | NEW | 5 | from `ChatView` input |
| `ChatMessage` | NEW | 5 | fixes streamed-chunk rendering |
| `QuickAction` | NEW | 5 | from Overview quick actions |
| `TaskCard` | NEW | 5 | renders parsed intent |
| `TaskProgress` | NEW | 5 | 5 real nodes |
| `LiveActivityTimeline` | NEW | 6 | from `Activity` + `CommandCenter` |
| `ActivityEvent` | NEW | 6 | — |
| `ToolExecutionCard` | NEW | 6 | from `payload_summary` |
| `AgentCard` | NEW | 6 | real nodes + roadmap rows |
| `AgentStatus` | NEW | 6 | — |
| `AgentHandoff` | NEW | 6 | — |

### 2.5 Approvals & decisions (Phase 7)

| Component | Status | Phase | Source |
|---|---|---|---|
| `ApprovalCard` | MERGE | 7 | `ChatView.ApprovalCard` + payload |
| `ApprovalReceipt` | NEW | 7 | — |
| `DecisionCard` | MERGE | 7 | `ChatView.CandidateCard` |
| `ComparisonTable` | NEW | 7 | — |
| `NegotiationCard` | NEW | 7 | from `Negotiations.tsx` rows |
| `RiskNote` | NEW | 7 | assumptions surface |

### 2.6 Logistics (Phase 7–8)

| Component | Status | Phase | Source |
|---|---|---|---|
| `ShipmentCard` | NEW | 7 | from `Shipments.tsx` rows |
| `VehicleCard` | NEW | 8 | from `Vehicles.tsx` rows |
| `CargoCompatibilityCard` | NEW | 8 | `ptl.py` result (incl. "not assessed") |
| `FreightQuoteCard` | RESTYLE | 8 | `EstimatePanel` |
| `TrackingPanel` | NEW | 8 | honest capability states |
| `NotificationCard` | NEW | 8 | `NotificationRow` |
| `TimelineStrip` | NEW | 8 | shipment status stages |
| `DataTable` → `ResponsiveTable` | NEW | 8 | tables → cards under 768 |

### 2.7 Operations (Phase 9)

| Component | Status | Phase |
|---|---|---|
| `PipelineBoard` | NEW | 9 (from dead `CommandCenter`) |
| `MetricRow` | NEW | 9 |
| `AgentRoster` | NEW | 9 |
| `CapabilityMatrix` | NEW | 9 |
| `HealthPanel` | NEW | 9 |
| `EventLogTable` | NEW | 9 |

### 2.8 Account (Phase 10)

| Component | Status | Phase |
|---|---|---|
| `ProfileCard` | NEW | 10 |
| `SettingRow` (`label, value, control`) | NEW | 10 |
| `LanguagePicker` | NEW | 10 |
| `MemoryList` | RESTYLE | 10 (from Settings) |
| `DangerZone` | NEW | 10 |
| `HelpSection` | NEW | 10 |

---

## 3. File plan

```
frontend/src/
  lib/
    api.ts            (+ threadEvents→typed, approvals payload, chunks fix)
    router.tsx        (NEW — hash routing: useRoute, navigate, Link, Route)
    format.ts         (NEW — ₹, dates, relative time, ids)
    capabilities.ts   (NEW — the single source of truth for what is/isn't live)
  ui/
    tokens.ts         (NEW — semantic token maps used in JS)
    primitives.tsx    (RESTYLE — Button, Input, Card, Badge, Chip…)
    feedback.tsx      (NEW — Empty/Loading/Error/Success/Toast/Modal)
    mascot.tsx        (NEW — DishaMascot + 9 expressions)
    assistant.tsx     (NEW)
    logistics.tsx     (NEW)
    operations.tsx    (NEW)
    shell/AppShell.tsx(NEW)
  pages/
    Auth/*.tsx        (Phase 4)
    Assistant/*.tsx   (Phase 5)
    Activity/*.tsx    (Phase 6)
    Operations/*.tsx  (Phase 9)
    Account/*.tsx     (Phase 10)
  components/         (legacy — migrated then deleted)
```

Deletion is deliberate and staged: a legacy component is removed only after its replacement is
wired and the build is green.

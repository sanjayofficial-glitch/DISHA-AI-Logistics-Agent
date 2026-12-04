# DISHA — Design System

**LoadSaathi Master Brand Guidelines V1.0, implemented as code.**
This document is the authority for every screen. If a screen disagrees with it, the screen is wrong.

Brand positioning: **AI-Powered Shared Freight Marketplace**
Personality distribution: **40% Technology · 30% Trust · 20% Speed · 10% Human**

---

## 1. Token architecture

Three layers, and only three:

```
1. PRIMITIVE   raw brand values          (orange-500 = #F15A24)
2. SEMANTIC    role-based aliases        (--action-primary, --surface-warm)
3. COMPONENT   Tailwind classes          (bg-action, text-ink)
```

Screens may only use **layers 2 and 3**. A screen that writes `#F15A24` directly is a defect.
No other colour may be introduced.

---

## 2. Colour

### 2.1 Primitives — the official palette (exact, nothing added)

| Token | Hex | Official role |
|---|---|---|
| `orange` | `#F15A24` | Primary. Actions, active state, DISHA's identity |
| `blue` | `#2E6FB5` | Intelligence. Information, AI, links, selected data |
| `navy` | `#0D2340` | Ink. Headlines, sidebar, high-contrast text |
| `slate` | `#64748B` | Secondary text, icons, metadata |
| `light` | `#E2E8F0` | Borders, dividers |
| `soft` | `#F1F5F9` | Secondary surfaces, table headers |
| `warm` | `#FFF7E6` | Warm white canvas, assistant surfaces |

### 2.2 Derived tints (tints of official colours only — never a new hue)

| Token | Value | Use |
|---|---|---|
| `orange-50` | `#FEF2ED` | Orange chip fill |
| `orange-100` | `#FDE0D3` | Orange hover surface |
| `orange-600` | `#D94A18` | Orange pressed |
| `blue-50` | `#EEF4FB` | Info surface |
| `blue-100` | `#D6E5F5` | Info border |
| `navy-80` | `#0D2340E6` | Overlay |
| `navy-900` | `#0A1B33` | Sidebar (navy darkened 6%) |
| `slate-400` | `#94A3B8` | Placeholder, disabled |
| `white` | `#FFFFFF` | Card |
| `paper` | `#FFFDF8` | Warm white for long-reading surfaces |

Semantic status colours are **not** new brand colours — they are functional states, and they are
restricted to the four below. They are used only as small chips, dots and left borders, never as
large fills, so the brand palette stays dominant.

| State | Value | Meaning | Constraint |
|---|---|---|---|
| `success` | `#1F8A5F` | Done, confirmed, feasible | Chip / dot / border only |
| `warning` | `#B7791F` | Needs attention, pending, estimate | Chip / dot / border only |
| `danger` | `#C0392B` | Failed, rejected, incompatible | Chip / dot / border only |
| `neutral` | `#64748B` (= slate) | Idle, unknown, not connected | — |

### 2.3 Semantic tokens

| Token | Maps to | Where |
|---|---|---|
| `--canvas` | `#FFF7E6` warm | App background (mobile & desktop) |
| `--canvas-alt` | `#F1F5F9` soft | Dense data screens (Operations, tables) |
| `--surface` | `#FFFFFF` | Cards, sheets, sidebar content |
| `--surface-warm` | `#FFFDF8` | Assistant conversation area |
| `--surface-inset` | `#F8FAFC` | Table stripes, code, breakdown boxes |
| `--border` | `#E2E8F0` | Default 1px border |
| `--border-strong` | `#CBD5E1` | Inputs, focus-adjacent |
| `--ink` | `#0D2340` | Headings, primary text |
| `--ink-2` | `#334155` | Body text |
| `--ink-3` | `#64748B` | Secondary, metadata |
| `--ink-4` | `#94A3B8` | Placeholder, disabled |
| `--action` | `#F15A24` | Primary button bg |
| `--action-fg` | `#FFFFFF` | Text on orange |
| `--intel` | `#2E6FB5` | Links, active nav, AI accents |
| `--focus` | `#2E6FB5` | Focus ring (2px, 2px offset) |

### 2.4 Contrast (verified pairs)

| Pair | Ratio | Verdict |
|---|---|---|
| navy on warm white | 15.6:1 | AAA |
| slate on white | 4.8:1 | AA (body ok ≥ 4.5) |
| white on orange | 3.5:1 | **AA large only** → orange buttons use **16px/600 minimum**, never 12px |
| white on blue | 4.9:1 | AA |
| navy on soft | 14.2:1 | AAA |
| **orange on warm white** | 3.3:1 | **NEVER for body text** — only ≥ 24px or icons |

**Rule:** orange never carries small text. If a label must be orange, put it on `orange-50` with
`orange-600` (5.2:1) and a 600 weight.

---

## 3. Typography

**Family:** `Inter` (primary), `Manrope` (display/headings), with a system fallback.

```
--font-display: 'Manrope', 'Inter', system-ui, sans-serif   → hero, screen titles, metrics
--font-sans:    'Inter', system-ui, -apple-system, sans-serif → everything else
--font-mono:    'JetBrains Mono', ui-monospace, monospace     → ids, ₹ breakdown, timestamps
```

Loaded from Google Fonts (free) with `display=swap` and preconnect. **No paid font.**

### 3.1 Scale

| Token | Size / line-height | Family | Weight | Use |
|---|---|---|---|---|
| `display` | 36 / 40 | Manrope | 800 | Splash, welcome |
| `h1` | 28 / 34 | Manrope | 800 | Screen title (desktop) |
| `h2` | 22 / 28 | Manrope | 700 | Section title |
| `h3` | 17 / 24 | Inter | 700 | Card title |
| `body` | 15 / 23 | Inter | 400 | Default |
| `body-sm` | 14 / 21 | Inter | 400 | Dense data |
| `label` | 13 / 18 | Inter | 600 | Form labels, buttons small |
| `caption` | 12 / 16 | Inter | 500 | Metadata |
| `overline` | 11 / 14 | Inter | 700 | Uppercase, `letter-spacing: .08em` |
| `metric` | 30 / 32 | Manrope | 800 | KPI numbers, `font-variant-numeric: tabular` |
| `mono` | 12 / 18 | Mono | 500 | ids, ₹ formula |

**Mobile downshift:** `h1 → 22/28`, `display → 30/34`, `metric → 26/30`. Never below 12px anywhere.
Body text is **never** smaller than 14px on mobile (Android-first requirement).

---

## 4. Space, radius, elevation, motion

### 4.1 Space (4px base)

`0, 1(4), 2(8), 3(12), 4(16), 5(20), 6(24), 8(32), 10(40), 12(48), 16(64)`

Screen gutters: **mobile 16px**, **tablet 24px**, **desktop 32px**.
Card padding: **mobile 16px**, **desktop 20–24px**.
Vertical rhythm between card groups: **16px mobile / 24px desktop**.

### 4.2 Radius

| Token | Value | Use |
|---|---|---|
| `sm` | 8px | Chips, inputs-small |
| `md` | 12px | Buttons, inputs |
| `lg` | 16px | Cards |
| `xl` | 20px | Assistant surfaces, modals |
| `2xl` | 24px | Hero, mascot frame |
| `full` | 999px | Avatars, dots, pills |

### 4.3 Elevation (restrained — brand says "subtle")

| Token | Value | Use |
|---|---|---|
| `e0` | none + 1px border | Default card |
| `e1` | `0 1px 2px rgba(13,35,64,.06)` | Hover card, sticky header |
| `e2` | `0 4px 16px rgba(13,35,64,.08)` | Popover, dropdown, drawer |
| `e3` | `0 12px 32px rgba(13,35,64,.14)` | Modal, command palette |

Shadows are **navy-tinted**, never pure black. No neon, no glow, no long soft shadows.

### 4.4 Motion

| Token | Value | Use |
|---|---|---|
| `fast` | 120ms `cubic-bezier(.4,0,.2,1)` | Hover, press |
| `base` | 200ms same | Panel, drawer |
| `slow` | 320ms same | Page transitions |
| `stream` | 90ms linear | Text reveal chunks |
| `pulse` | 1.8s ease-in-out infinite | Live activity dot |

Rules: animate `transform` and `opacity` only. Respect
`@media (prefers-reduced-motion: reduce)` → all durations 1ms. No parallax, no spinners longer than
400ms without a label.

---

## 5. Layout grid

| Breakpoint | Width | Columns | Gutter | Nav |
|---|---|---|---|---|
| `xs` | < 480 | 4 | 16 | Bottom nav (5 items) + sheet |
| `sm` | 480–767 | 4 | 16 | Bottom nav |
| `md` *(tablet)* | 768–1023 | 8 | 24 | **Rail** (icon+label, 76px) + optional two-column content |
| `lg` | 1024–1439 | 12 | 24 | Sidebar 240px |
| `xl` | ≥ 1440 | 12 | 32 | Sidebar 264px + optional right inspector 320px |

Max content width **1440px**, centred. Reading columns capped at **68ch**.

**Purpose-built, not stretched:**

- **Mobile**: single column, bottom nav, sheets replace modals, cards stack, timeline is vertical,
  tables become definition lists. No horizontal scroll **anywhere** (verified per screen).
- **Tablet**: 8 columns; two panes only where the job is genuinely two-pane (list → detail,
  conversation → task context). Drawer nav becomes a **rail**.
- **Desktop**: sidebar + content + optional **inspector**. Data tables allowed. Command Center uses
  a 3-zone grid (pipeline | work area | activity) that collapses to 1 zone on mobile with tabs.

---

## 6. Brand expression rules

**40/30/20/10 applied per screen, not per pixel:**

| Weight | Trait | How it shows up |
|---|---|---|
| 40% Technology | Precision, data, mono ids, score bars, deterministic formulas, tabular numbers, dark navy Command Center accents |
| 30% Trust | Explanations everywhere, `ESTIMATE`/`NOT ASSESSED` honesty chips, audit-style event rows, timestamps, "nothing written yet" language, approval receipts |
| 20% Speed | Short transitions, streaming text, skeleton-to-content in < 400ms, "matches in 0.8s" metric tiles |
| 10% Human | Mascot, warm white, rounded corners, friendly empty states, plain-language microcopy (En/Hinglish/Hindi) |

**The line:** the **assistant** is warm (mascot, warm white, conversational). **Operations** are
professional and dense (soft grey canvas, tables, navy). Never cartoonish dashboards.
Never cold robots.

### 6.1 Logo usage
Orange block = unused capacity. Blue block = shipment demand. Puzzle = intelligent matching.
Never distort, recolour, rotate, add effects, or place on a busy photo. Minimum size 24px.
Clear space = 0.5 × block height. In this codebase the logo is an **original SVG mark**
(`DishaMark`), not the LoadSaathi wordmark (which is not in the repository).

---

## 7. The mascot — "Disha"

An original character, built entirely from the **brand's own geometry** (the two blocks + the truck
wheel), so it never looks like a stock robot.

**Construction (SVG, no raster assets):**
- Head: rounded square, radius 40% → the **orange block** (`#F15A24`)
- Visor: rounded rect, **navy** (`#0D2340`), 62% width
- Eyes: two **warm white** rounded squares with 3px navy pupils — expressive, not glossy
- Antenna: short navy stalk with a **blue** (`#2E6FB5`) dot = "intelligence online"
- Body: small navy **trapezoid** with two **blue** wheels = the truck
- A 3-line **speed dash** to the right of the head = efficiency

**Sizes:** `sm` 24, `md` 40, `lg` 72, `hero` 160 (px). Never smaller than 24 or the face is lost.

**Nine expressions** (one component, `expression` prop):

| Expression | Visual change | When |
|---|---|---|
| `welcoming` | Eyes = soft circles, subtle smile arc, antenna dot bright | Home, first message |
| `thinking` | Eyes = 2px lines, one raised brow block, 3 loading dots | While the graph runs |
| `searching` | Eyes = magnifier-arcs, head tilted -6° | `discover` node |
| `discovering` | Eyes wide, sparkle block top-right | `rank` node, results found |
| `evaluating` | Eyes = half-lids, score-bar motif on body | `coordinate` node, comparing |
| `waiting` | Eyes = calm dots, "zzz"-free — a slow bob | `approval_required` |
| `success` | Eyes = upward arcs, smile arc, wheels hop | `execute` done |
| `warning` | Eyes = one flat, one round, amber dot | Estimate/assumption present |
| `error` | Eyes = x marks, antenna dot off (grey) | `error` status, failed write |

**Rules**
- Mascot appears **only** in assistant-related surfaces: Home hero, chat header/empty state, task
  understanding, activity (node avatars), approval (waiting), success receipt.
- **Never** on Operations tables, login forms, or as a decorative background.
- Max **one hero-size** mascot per screen. In dense lists use `sm`.
- The mascot never speaks in the first person about capabilities it lacks; the copy stays honest.

---

## 8. Component library — contract

26 components as specified in the brief, plus the helpers the real screens need.
All are **thin, composable, typed** and contain **no hardcoded demo data**.

### 8.1 Shell
| Component | Props | Notes |
|---|---|---|
| `AppShell` | `user, children, nav` | Canvas + responsive nav orchestration |
| `MobileNavigation` | `items, active` | 5-item bottom bar, 56px + safe-area, `aria-current` |
| `DesktopSidebar` | `items, active, user` | 240/264px, grouped, collapsible groups |
| `TopNavigation` | `title, breadcrumb, actions, status` | 64px sticky, backdrop blur, demo badge |
| `PageContainer` | `width?: 'default'|'narrow'|'wide'` | Enforces gutters + max width |
| `SplitPane` | `list, detail, activeId` | Desktop 2-pane; mobile becomes stack+route |

### 8.2 Assistant
| Component | Props | Notes |
|---|---|---|
| `DISHAAvatar` | `expression, size, live?` | The mascot (§7) |
| `AssistantGreeting` | `name, suggestions, onPick` | Home hero; suggestions come from real intents |
| `ChatComposer` | `value, onSend, busy, voice, language` | Textarea + mic + send; Enter to send |
| `ChatMessage` | `role, text, streaming, meta` | Handles streamed chunks; per-message retry |
| `QuickAction` | `icon, label, onClick, disabled?` | 44px min target |
| `TaskCard` | `intent, candidates, status` | Renders the *understood* task |
| `TaskProgress` | `nodes: NodeState[]` | 5 real nodes; driven by events |
| `LiveActivityTimeline` | `events, live, follow` | Vertical rail, auto-follow toggle |
| `ActivityEvent` | `event` | node icon + label + status + relative time + summary |
| `AgentCard` | `agent` | Real nodes only; `status: implemented|roadmap` |
| `AgentStatus` | `status` | dot + text, `aria-live` |
| `AgentHandoff` | `from, to, note` | Shown when `discover→rank` etc. |
| `ToolExecutionCard` | `tool, ok, duration, error?` | From `payload_summary` |
| `DecisionCard` | `candidate` | Score + 5 factors + explanation, expandable |
| `NegotiationCard` | `negotiation` | Amount, party, status |
| `ApprovalCard` | `approval, payload?, onApprove, onReject` | Shows **what** will be written; expiry note |
| `ApprovalReceipt` | `decision, at, reply` | Post-decision, immutable |

### 8.3 Logistics
| Component | Props | Notes |
|---|---|---|
| `ShipmentCard` | `request` | corridor, goods, weight, date, budget, status |
| `VehicleCard` | `trip` | type, capacity, rate/tonne, reliability bar |
| `CargoCompatibilityCard` | `result` | three states: `assessed` / `not_assessed` / `blocked` |
| `FreightQuoteCard` | `quote` | total, per-tonne, breakdown, assumptions, `ESTIMATE` |
| `TrackingMap` | `state: 'unavailable'|'estimated'` | **No fake map.** Renders capability panel + corridor line |
| `NotificationCard` | `note, onRead?` | Read-only shows `readOnly` |

### 8.4 Data & feedback
| Component | Props | Notes |
|---|---|---|
| `MetricCard` | `label, value, hint, tone` | `null` → "unavailable" (never 0) |
| `DataTable` | `columns, rows, empty` | Desktop only; auto-converts to cards < 768 |
| `EmptyState` | `title, hint, action?, mascot?` | Friendly, actionable |
| `LoadingState` | `label, rows?` | Skeleton, aria-busy |
| `ErrorState` | `title, detail, retry?` | Plain language + Retry |
| `SuccessState` | `title, detail, next?` | Receipt-shaped |
| `ConfirmationDialog` | `title, body, confirm, destructive` | Focus-trapped, Esc closes |
| `CapabilityBadge` | `state: 'live'|'estimate'|'not_assessed'|'not_built'|'read_only'` | **The honesty primitive** |
| `Sheet` | `open, onClose, title` | Mobile bottom sheet |
| `Toast` | `tone, message` | Non-blocking, `role=status` |

### 8.5 Component rules (non-negotiable)

1. Every interactive element has a **visible focus ring** (2px blue, 2px offset).
2. Every button is **≥ 44×44px** on touch, and has a real `onClick` or is `disabled` with a reason.
3. Every form field has a `<label>`, inline validation, and an `aria-describedby` error.
4. Every async region has **loading → success | empty | error**, all three designed.
5. Every list has an empty state that teaches the next action.
6. No component may render invented numbers. `null` renders "unavailable".
7. Every destructive action needs `ConfirmationDialog`.

---

## 9. Accessibility (WCAG 2.1 AA target)

- Keyboard: full tab order, `Esc` closes overlays, arrows move within tabs/menus, focus returns to
  the trigger.
- Focus is never trapped except in dialogs and is always visible.
- Landmarks: `header/nav/main/aside` + one `h1` per screen.
- `aria-live="polite"` on the activity timeline and on streamed assistant text (throttled).
- Status is never colour-only: every chip has text (`Feasible`, `Not assessed`).
- Touch targets 44px; mobile body 15px; zoom to 200% without loss.
- `prefers-reduced-motion` honoured globally.
- Form errors announced via `role="alert"`.

---

## 10. Performance budget (8 GB RAM / entry Android)

| Metric | Budget |
|---|---|
| First-load JS (gzip) | **≤ 120 KB** (Vite + React ≈ 88 KB → ~32 KB headroom, no chart libs) |
| CSS (gzip) | ≤ 20 KB |
| Fonts | 2 families, `display=swap`, ≤ 4 weights total |
| Icons | `lucide-react` tree-shaken, no icon fonts |
| Images | SVG only (mascot is SVG) — **zero raster assets** |
| Animation | transform/opacity only, no layout thrash |
| Route change | < 100ms (no router library; hash-based state) |

No charting library, no animation library, no UI kit, no paid service. Everything above is
achieved with React, Tailwind, SVG and CSS keyframes — i.e. **already-installed dependencies only**.

---

## 11. Implementation notes for this repo

- Tokens are declared **once** in `tailwind.config.ts` (theme extension) and mirrored as CSS
  custom properties in `index.css` so both Tailwind utilities and raw CSS agree.
- The global `body` style is corrected to `--canvas` warm white + `--ink` navy (fixes §2.1 of the
  audit).
- `ui/` becomes the component home: `ui/tokens.ts`, `ui/primitives.tsx` (extended), plus
  `ui/assistant/`, `ui/logistics/`, `ui/feedback/`, `ui/shell/`.
- The three dead components are **migrated** into real pages, then deleted.
- `DemoBadge` is restyled for light surfaces (currently unreadable) and becomes `CapabilityBadge`.

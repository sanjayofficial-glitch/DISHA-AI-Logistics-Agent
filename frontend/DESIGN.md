# DESIGN.md — Disha frontend design language

Version 2.1 · 2026-12-05 · Owner: Frontend architecture (Phase 0 of the redesign).

This document records the design language that governs the Disha UI. It supersedes the ad-hoc
`slate + orange` conventions with a deliberate, documented system. Phase 1+ implements the
components listed here; every later change must trace to a token below.

> Convergence note: an in-progress redesign (router, onboarding wizard, `components/ui/`
> primitives) was found mid-audit. This file and the token implementation were reconciled with
> it: `ink-*` is canonical for surfaces (alias `asphalt-*`), typeface pair is Space Grotesk +
> Inter + JetBrains Mono, and `focus-ring` is the shared focus utility. The old `disha-*` name
> is kept as a compatibility alias for `signal-*` until components migrate (Phase 2).

## 1. Subject, audience, job

- **Subject:** AI freight coordination for Indian road logistics. The agent's world is asphalt,
  night driving, route lines, loads and trucks. "Disha" means direction/way in Hindi. Corridors
  are East India (Rourkela, Ranchi, Kolkata).
- **Audience:** two working personas. The trucker (often on a phone, hands busy, Hinglish voice,
  needs speed and trust) and the shipper (wants clarity of status and price).
- **Primary job:** make the AI visibly working, honest, and fast to act on. Judges must see the
  agent's chain of thought as a designed thing, not a black box.

## 2. Principles

1. **One system.** One accent, one radius scale, one button pair, one card family. Nothing a
   user sees is hand-copied per screen.
2. **Real product at true size.** The UI shows the actual product (live chat, live pipeline,
   real route map). No stock dashboard art, no decorative mockups.
3. **Motion answers action.** Hover/press micro-reactions on every control; one orchestrated
   entrance per screen load; progress is visible when the agent works. No random entrances, no
   section-by-section scroll reveals.
4. **Honesty is visible.** Demo stays labeled; unavailable metrics say "unavailable"; approvals
   are explicit, visible moments; errors say what happened and what to do.
5. **Restraint.** Boldness is spent in exactly one place per screen. The agent pipeline and the
   route map are the memorable things; everything around them is quiet.
6. **Mobile is a first-class driver surface.** Trucker flows must work one-handed at 390px with
   44px targets.

## 3. Palette

Core tokens (Tailwind `theme.extend.colors`). Text is on `asphalt`; hierarchy is carried by
opacity of `porcelain`, never by a second hue.

| Token | Value | Use |
|---|---|---|
| `ink-950` (alias `asphalt-950`) | `#0A0F18` | app base background |
| `ink-900` (alias `asphalt-900`) | `#0F1622` | raised surfaces (header, panels) |
| `ink-850` (alias `asphalt-850`) | `#141C2B` | cards |
| `ink-800` (alias `asphalt-800`) | `#1B2437` | borders / inset wells |
| `ink-700` (alias `asphalt-700`) | `#26314A` | strong borders, hover wells |
| `porcelain-100` | `#EEF2F8` | primary text |
| `porcelain-200` | `#D7DEE9` | secondary text |
| `porcelain-300` | `#B8C2D4` | body text |
| `porcelain-400` | `#8B97AD` | muted text |
| `porcelain-500` | `#66728A` | disabled / placeholder |
| `signal-500` | `#F97316` | **the single accent** (road amber) |
| `signal-400` / `600` / `700` | `#FB923C` / `#EA580C` / `#C2410C` | accent hover / active / deep |
| `ok` | emerald `#10B981` family | success, approved |
| `warn` | amber `#F59E0B` family | demo, pending, attention |
| `danger` | red `#EF4444` family | errors, reject |
| `info` | sky `#0EA5E9` family | neutral AI/agent states |

Rules: never violet/lavender; never a second accent; hierarchy via opacity (porcelain-100..500),
not color.

## 4. Typography

- **Display:** Space Grotesk (600/700) — road-sign character, geometric grotesque. Headings,
  hero numerals, the wordmark.
- **Body:** Inter (400/500/600) — neutral, highly legible workhorse. Everything else.
- **Mono:** JetBrains Mono for IDs/route codes only.
- **Scale (Tailwind):** `text-5xl/4xl/3xl` display for hero; `text-xl` section titles;
  `text-sm` base UI; `text-xs` secondary; `text-[11px]` micro-labels (must be sentence case,
  no tracking-wide ALL-CAPS — phase out existing uppercase eyebrows).
- **Measure:** prose/chat lines ≤ 70ch; metric numerals `tabular-nums`.

## 5. Layout & spacing

- **Grid:** 12-column mental grid, 8px base unit. Shell max `max-w-7xl`, content edge-aligned
  left, equal left/right edges.
- **Spacing:** 4/8/12/16/24/32/40 steps (Tailwind defaults satisfy this).
- **App shell:** desktop left rail (or top tabs) with role grouping; mobile bottom nav with
  safe-area padding. Two-column patterns stack text-first below `lg`.

## 6. Radius, elevation, dividers

| Token | Value | Use |
|---|---|---|
| `radius-control` | `10px` (`rounded-lg`) | inputs, buttons, chips |
| `radius-card` | `16px` (`rounded-xl`) | cards |
| `radius-panel` | `20px` (`rounded-2xl`) | big panels, modals |
| `radius-pill` | full | status pills, avatars |
| `shadow-card` | `0 1px 2px rgba(0,0,0,.4), 0 8px 24px rgba(0,0,0,.25)` | resting cards |
| `shadow-pop` | additive +12px | menus, modals, toasts |
| `glow-amber` / `glow-emerald` | existing | agent-active and approved moments only |

Borders: `asphalt-800` by default, `asphalt-700` on hover. Surfaces: `glass` (white/5 +
backdrop-blur) retained for overlay panels; cards use solid `asphalt-850`.

## 7. Motion

- **Durations:** 150ms hover/press, 250ms state changes, 400ms entrances.
- **Easing:** `out-expo` for the one entrance per screen; standard ease for interactive.
- **Micro:** `.press` (active scale .95) and `.lift` (hover translateY -2px) are the only hover
  moves. No tilt, no random stagger, no scroll-linked reveals.
- **Agent working states:** progress is shown by pulse on the active step (existing `animate-pulse`
  + glow), with a check on completion. One animation per step, no loop longer than 5s without a
  pause.
- **Reduced motion:** `@media (prefers-reduced-motion)` disables entrances, pulses, and loops.

## 8. Copy voice

- Plain verbs, sentence case. Action names stay identical across the flow:
  "Approve" → toast "Approved"; "Send offer" → "Offer sent".
- Errors state what happened and how to fix it; never apologize, never vague.
- Empty states are invitations: "No requests yet — create one with the form or in Disha Chat."
- Demo is never hidden: "DEMO - synthetic data" persists.

## 9. Component inventory (target, Phase 1+)

Shared primitives (all new, in `src/components/ui/`):

| Component | Notes |
|---|---|
| `Button` | primary / ghost / danger; loading spinner; icon slot; min-h 44px |
| `Card` / `GhostCard` | solid / glass with header slot |
| `StatusPill` | semantic (ok/warn/danger/info), sentence-case label |
| `EmptyState` | icon + title + sub + optional action |
| `Skeleton` | shimmer placeholder (keyframes added in Phase 0) |
| `Field` / `Input` / `Select` / `Textarea` | label + control + error under field |
| `ApprovalPanel` | single implementation (kill the duplicate) |
| `AgentStep` | timeline item: idle/working/done/error, used by pipeline |
| `RouteMap` | upgraded SVG route with animated dash + milestone chips |
| `MetricCard` | label + value + real sparkline from events |
| `Toast` | for approve/reject/error confirmations |
| `DemoBadge` | existing, unchanged |
| `TabNav` | shared tab logic (desktop rail / mobile bottom nav) |

## 10. Anti-tells (what we deliberately avoid)

- Accenting one word in a headline; ALL-CAPS eyebrows (phase out existing `uppercase tracking-wide`
  section headers); middle-dot meta strings; spaced em-dash labels; appended arrows on every
  button; monospace for generic small labels; gradient washes as decoration; identical shadow on
  every card; violet; motion that triggers on scroll.
- Any screen that hides the agent's real state or fakes data.

## 11. Adoption order

1. **Phase 0 (done):** `DESIGN.md` + tokens in `tailwind.config.ts`, base CSS, fonts, motion keyframes, deps repaired (router, motion, recharts, sonner, radix, cva/clsx/tailwind-merge, @fontsource).
2. **Phase 1 (done):** shared primitives (`components/ui/`: Button, GlassCard, StatusPill, Skeleton, EmptyState, ApprovalCard, IndiaCorridorMap); duplicated approval/status/empty-state code removed.
3. **Phase 2 (done):** shell + role-aware nav (role-filtered tabs, route guards) + mobile bottom nav with safe-area.
4. **Phase 3 (done):** Command Center pipeline now shows the real LangGraph chain (supervisor → LS-01 → LS-03 → LS-05 → cargo → quote/booking → coordinate → execute); active-shipment card uses the shared IndiaCorridorMap with live route highlight; recharts activity trend.
5. Phase 4: motion unification (mostly done via shared motion tokens + reduced-motion guard).
6. Phase 5: mobile (done: bottom nav, stacked grids, safe areas).
7. Phase 6: QA gates (design review, a11y, web-perf, ui-test) — pending.

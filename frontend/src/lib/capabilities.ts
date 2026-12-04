/**
 * DISHA capability registry — the single source of truth.
 *
 * Every claim a screen makes about what DISHA can DO must be traceable to this
 * file, and every entry here was verified against the FastAPI + LangGraph
 * backend in `disha-agent/` during the UI audit (docs/UI_AUDIT.md §4).
 *
 * Rule: if it is not `live` here, no screen may present it as working.
 */

export type CapabilityState = "live" | "estimate" | "not_assessed" | "read_only" | "not_built";

export interface Capability {
  id: string;
  label: string;
  state: CapabilityState;
  /** One honest sentence a user (or judge) can read. */
  note: string;
  /** Backend evidence: the endpoint or module that proves the state. */
  source: string;
}

export const CAPABILITY_STATE_LABEL: Record<CapabilityState, string> = {
  live: "Live",
  estimate: "Estimate only",
  not_assessed: "Not assessed",
  read_only: "Read-only",
  not_built: "Not built",
};

/** The five nodes that actually run inside the LangGraph. Verified app/graph.py. */
export const PIPELINE_NODES = [
  {
    id: "understand",
    label: "Understand",
    mascot: "thinking",
    description: "Parse the request into a structured freight intent.",
  },
  {
    id: "discover",
    label: "Discover",
    mascot: "searching",
    description: "Search marketplace trips or shipments for the corridor.",
  },
  {
    id: "rank",
    label: "Rank",
    mascot: "discovering",
    description: "Score candidates deterministically — route, capacity, price, date, reliability.",
  },
  {
    id: "coordinate",
    label: "Coordinate",
    mascot: "evaluating",
    description: "Prepare the write action and hand it to the human approval gate.",
  },
  {
    id: "execute",
    label: "Execute",
    mascot: "success",
    description: "Runs only after you approve. Nothing is written before that.",
  },
] as const;

export type PipelineNodeId = (typeof PIPELINE_NODES)[number]["id"];

export const CAPABILITIES: Capability[] = [
  {
    id: "chat",
    label: "Natural-language freight tasks",
    state: "live",
    note: "Describe a task in English, Hindi or Hinglish. DISHA extracts a structured intent.",
    source: "POST /chat (NDJSON stream)",
  },
  {
    id: "matching",
    label: "Deterministic vehicle & load matching",
    state: "live",
    note: "Ranked scoring: route 35% · capacity 25% · price 20% · date 10% · reliability 10%.",
    source: "app/tools/matching.py · POST /market/search/trips",
  },
  {
    id: "approval",
    label: "Human approval before every write",
    state: "live",
    note: "Requests, offers, availability, counter-offers and confirmations all pause for you.",
    source: "LangGraph interrupt_before=['execute'] · POST /approve, /reject",
  },
  {
    id: "activity",
    label: "Real agent activity timeline",
    state: "live",
    note: "Every node transition is recorded and replayable — no fabricated steps.",
    source: "GET /threads/{id}/events",
  },
  {
    id: "quote",
    label: "Freight price estimate",
    state: "estimate",
    note: "A corridor-based estimate, not a market quotation. Assumptions are always shown.",
    source: "app/tools/pricing.py · POST /market/quote",
  },
  {
    id: "ptl",
    label: "Partial-truckload feasibility",
    state: "estimate",
    note: "Weight, corridor and 95% utilization check on a demo corridor table.",
    source: "app/tools/ptl.py · POST /market/ptl",
  },
  {
    id: "compatibility",
    label: "Cargo compatibility analysis",
    state: "not_assessed",
    note: "The demo schema has no cargo restriction data, so compatibility is never scored.",
    source: "app/tools/ptl.py returns cargo_restrictions: 'not assessed'",
  },
  {
    id: "notifications",
    label: "Notifications",
    state: "read_only",
    note: "You can read your notifications. Marking as read is not implemented yet.",
    source: "GET /portal/notifications",
  },
  {
    id: "tracking",
    label: "Live GPS tracking & ETA",
    state: "not_built",
    note: "There is no GPS, telemetry or routing provider connected to DISHA.",
    source: "no module; 'track' intent returns an honest unavailable reply",
  },
  {
    id: "pod",
    label: "Pickup OTP verification & ePOD",
    state: "not_built",
    note: "No OTP service, document storage or signature capture exists.",
    source: "not present in the repository",
  },
  {
    id: "messaging",
    label: "Shipper ↔ transporter chat",
    state: "not_built",
    note: "There is no user-to-user messaging model; negotiation happens through offers.",
    source: "not present in the repository",
  },
  {
    id: "disputes",
    label: "Support & dispute resolution",
    state: "not_built",
    note: "No ticket or dispute model exists yet.",
    source: "not present in the repository",
  },
  {
    id: "registration",
    label: "Self-service registration & OTP signup",
    state: "not_built",
    note: "Only demo sign-in is enabled in this build (POST /auth/demo-login).",
    source: "settings.demo_login_enabled only",
  },
  {
    id: "audit",
    label: "Audit log",
    state: "not_built",
    note: "Agent events are recorded, but there is no immutable audit trail (actor, IP, diff).",
    source: "events table only",
  },
  {
    id: "agent_fleet",
    label: "Named LS-01…LS-14 agent fleet",
    state: "not_built",
    note: "Five pipeline nodes run today. The numbered LS agents are a roadmap, not running code.",
    source: "app/graph.py has 5 nodes",
  },
];

export function capability(id: string): Capability {
  const found = CAPABILITIES.find((c) => c.id === id);
  if (!found) {
    throw new Error(`Unknown capability: ${id}`);
  }
  return found;
}

/** Group used by the Settings/Help capability matrix. */
export const CAPABILITY_GROUPS: { title: string; ids: string[] }[] = [
  {
    title: "What DISHA really does today",
    ids: ["chat", "matching", "approval", "activity"],
  },
  {
    title: "Numbers you should treat with care",
    ids: ["quote", "ptl", "compatibility"],
  },
  {
    title: "Connected, but limited",
    ids: ["notifications"],
  },
  {
    title: "Not built yet — no screen will pretend otherwise",
    ids: ["tracking", "pod", "messaging", "disputes", "registration", "audit", "agent_fleet"],
  },
];

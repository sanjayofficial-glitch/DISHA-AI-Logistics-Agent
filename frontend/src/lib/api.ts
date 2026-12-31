/** API client — talks to the DISHA backend. The Clerk-style JWT is sent as
 *  Authorization: Bearer. Never store API keys in the browser. */

const API_URL = (import.meta.env.VITE_DISHA_API_URL as string | undefined) ?? "http://127.0.0.1:8000";

export interface DemoUser {
  user_id: string;
  display_name: string;
  role: "shipper" | "transporter";
}

// Clerk-sourced token getter, wired up by the Clerk-enabled App shell via
// session.getToken({ template: "supabase" }).
let clerkGetToken: (() => Promise<string | null>) | null = null;

// Demo-mode session (used when no Clerk publishable key is configured):
// token + user kept in memory closures, never in web storage.
let demoToken: string | null = null;
let demoUser: DemoUser | null = null;

export function setDemoSession(token: string | null, user: DemoUser | null) {
  demoToken = token;
  demoUser = user;
}

// Registered by the app shell: invoked on any 401 so the shell can sign
// out and return to the login screen instead of failing silently forever.
let authExpiredHandler: (() => void) | null = null;

export function setAuthExpiredHandler(fn: (() => void) | null) {
  authExpiredHandler = fn;
}

export function setClerkTokenGetter(fn: () => Promise<string | null>) {
  clerkGetToken = fn;
}

export async function getToken(): Promise<string | null> {
  if (clerkGetToken) return clerkGetToken();
  return demoToken;
}

export function clearSession() {
  clerkGetToken = null;
  demoToken = null;
  demoUser = null;
}

export function getUser(): DemoUser | null {
  return demoUser;
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function request(path: string, init: RequestInit = {}): Promise<Response> {
  const token = await getToken();
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(init.headers as Record<string, string> | undefined),
  };
  if (token) headers.Authorization = `Bearer ${token}`;
  // Bounded waits: a hung backend must not spin the UI forever.
  const timeoutMs = 30000;
  let signal = init.signal;
  let timer: ReturnType<typeof setTimeout> | undefined;
  if (!signal) {
    const controller = new AbortController();
    signal = controller.signal;
    timer = setTimeout(() => controller.abort(), timeoutMs);
  }
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, { ...init, headers, signal });
  } catch (e) {
    if (timer) clearTimeout(timer);
    if (e instanceof DOMException && e.name === "AbortError") {
      throw new ApiError(0, "Request timed out — the backend took too long to respond. Please retry.");
    }
    throw e;
  }
  if (timer) clearTimeout(timer);
  if (res.status === 401) {
    clearSession();
    authExpiredHandler?.();
  }
  return res;
}

export async function apiJson<T>(path: string, init: RequestInit = {}): Promise<T> {
  const res = await request(path, init);
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      if (body?.detail) detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
    } catch {
      /* ignore */
    }
    throw new ApiError(res.status, detail);
  }
  return (await res.json()) as T;
}

export interface ChatDone {
  type: "done";
  status: string;
  thread_id: string;
  provider: string;
  reply: string;
  spoken_reply?: string | null;
  clarification?: string | null;
  auto_filled?: Record<string, unknown> | null;
  approval_required: boolean;
  pending_action: PendingAction | null;
  candidates: Candidate[];
  search_mode?: string | null;
  demo_mode: boolean;
  agents_run?: string[];
  agent_trace?: Array<{ agent: string; status?: string | null; contract_violations?: string[] }>;
  tracking?: {
    found: boolean;
    request_id?: string;
    status?: string;
    source?: string;
    last_milestone?: string | null;
    last_update_at?: string | null;
    gps?: { lat: number | null; lng: number | null; updated_at?: string | null } | null;
  } | null;
  negotiation_advice?: {
    kind?: string;
    position?: string;
    reference_total_inr?: number | null;
    your_price_inr?: number | null;
    current_offer_inr?: number | null;
    your_counter_inr?: number | null;
    requires_approval?: boolean;
    suggestion?: { suggested_price_inr?: number };
  } | null;
  quote?: {
    estimated_price_inr: number;
    confidence?: string;
    price_classification?: string;
    label?: string;
    currency?: string;
    pricing_type?: string;
    price_breakdown?: Record<string, unknown>;
  } | null;
}

export interface PendingAction {
  type: string;
  payload: Record<string, unknown>;
  summary: string;
  created_at: string;
}

export interface Candidate {
  id: string;
  source_table: string;
  origin_city: string;
  destination_city: string;
  total_score: number;
  factors: Record<string, { score: number; note: string }>;
  explanation: string;
  extra: Record<string, unknown>;
  is_demo: boolean;
  source: string;
}

/** POST /chat and collect the ndjson stream. */
export async function chat(message: string, threadId?: string, idempotencyKey?: string): Promise<{ chunks: string[]; done: ChatDone }> {
  const res = await request("/chat", {
    method: "POST",
    body: JSON.stringify({
      message,
      thread_id: threadId ?? null,
      ...(idempotencyKey ? { idempotency_key: idempotencyKey } : {}),
    }),
  });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      const d = body?.detail ?? body?.error;
      if (d) detail = typeof d === "string" ? d : JSON.stringify(d);
    } catch {
      /* non-JSON error body: keep statusText */
    }
    throw new ApiError(res.status, detail);
  }
  const text = await res.text();
  const chunks: string[] = [];
  let done: ChatDone | null = null;
  for (const line of text.split("\n")) {
    if (!line.trim()) continue;
    let obj: { type?: string; text?: string };
    try {
      obj = JSON.parse(line);
    } catch {
      // A proxy error page or stray line must not kill the whole chat.
      continue;
    }
    if (obj.type === "chunk") chunks.push(obj.text as string);
    else if (obj.type === "done") done = obj as ChatDone;
  }
  if (!done) throw new ApiError(500, "stream ended without done event");
  return { chunks, done };
}

export async function approve(threadId: string) {
  return apiJson<{ status: string; reply: string }>("/approve", {
    method: "POST",
    body: JSON.stringify({ thread_id: threadId }),
  });
}

export async function reject(threadId: string) {
  return apiJson<{ status: string; reply: string }>("/reject", {
    method: "POST",
    body: JSON.stringify({ thread_id: threadId }),
  });
}

export interface ThreadEvent {
  id: number;
  thread_id: string;
  user_id: string;
  node: string;
  status: string;
  payload_summary: string;
  created_at: string;
}

export async function threadEvents(threadId: string): Promise<ThreadEvent[]> {
  const data = await apiJson<{ events: ThreadEvent[] }>(`/threads/${threadId}/events`);
  return data.events;
}

export async function threads(): Promise<string[]> {
  const data = await apiJson<{ threads: string[] }>("/threads");
  return data.threads;
}

export interface Metrics {
  request_to_match_seconds: number | null;
  eligible_trucks_found: number | null;
  offers_sent: number | null;
  acceptance_rate: number | null;
  time_to_booking_confirmation_seconds: number | null;
  match_success_rate: number | null;
  is_demo: boolean;
  source: string;
}

export async function metrics(): Promise<Metrics> {
  return apiJson<Metrics>("/metrics");
}

export interface MarketplaceRequest {
  id: string;
  shipper_user_id: string;
  origin_city: string;
  destination_city: string;
  goods: string;
  weight_tonnes: number;
  vehicle_type: string;
  pickup_date: string;
  budget_inr: number | null;
  status: string;
  created_at: string;
  confirmed_at: string | null;
}

export async function myRequests(): Promise<MarketplaceRequest[]> {
  return (await apiJson<{ requests: MarketplaceRequest[] }>("/portal/shipper/requests")).requests;
}

export interface Shipment {
  id: string;
  origin_city: string;
  destination_city: string;
  goods: string;
  weight_tonnes: number;
  pickup_date: string;
  budget_inr: number | null;
  status: string;
  score: number;
  factors: Record<string, { score: number; note: string }>;
  explanation: string;
  is_demo: boolean;
}

export async function truckerShipments(): Promise<Shipment[]> {
  return (await apiJson<{ shipments: Shipment[] }>("/portal/trucker/shipments")).shipments;
}

export interface Offer {
  id: string;
  request_id: string;
  transporter_user_id: string;
  trip_id: string | null;
  price_inr: number | null;
  status: string;
  origin_city?: string;
  destination_city?: string;
  goods?: string;
  weight_tonnes?: number;
  pickup_date?: string;
  request_status?: string;
}


export async function myOffers(): Promise<Offer[]> {
  return (await apiJson<{ offers: Offer[] }>("/portal/trucker/offers")).offers;
}

/** Offers on the signed-in shipper's own requests (portal actions). */
export async function myShipperOffers(): Promise<Offer[]> {
  return (await apiJson<{ offers: Offer[] }>("/portal/shipper/offers")).offers;
}

export async function acceptShipperOffer(offerId: string) {
  return apiJson(`/portal/offers/${encodeURIComponent(offerId)}/accept`, { method: "POST" });
}

export async function rejectShipperOffer(offerId: string) {
  return apiJson(`/portal/offers/${encodeURIComponent(offerId)}/reject`, { method: "POST" });
}

export async function counterShipperOffer(offerId: string, priceInr: number) {
  return apiJson(`/portal/offers/${encodeURIComponent(offerId)}/counter`, {
    method: "POST",
    body: JSON.stringify({ price_inr: priceInr }),
  });
}

export interface VehicleOption {
  type: string;
  label: string;
  capacity_tonnes: number;
  description: string;
}

export async function getVehicleOptions(): Promise<VehicleOption[]> {
  return (await apiJson<{ vehicle_options: VehicleOption[] }>("/portal/trucker/vehicle-options")).vehicle_options;
}

export interface FinishShipmentResult {
  finish_id?: string;
  trip_id: string;
  status: string;
  summary: string;
  finished_at: string;
}

export async function finishShipment(tripId: string, summary: string, note?: string): Promise<FinishShipmentResult> {
  return apiJson(`/portal/trucker/shipments/${encodeURIComponent(tripId)}/finish`, {
    method: "POST",
    body: JSON.stringify({ summary, note: note ?? "" }),
  });
}

export async function withdrawOffer(offerId: string) {
  return apiJson(`/portal/offers/${encodeURIComponent(offerId)}/withdraw`, { method: "POST" });
}

export interface NotificationRow {
  id: string;
  user_id: string;
  type: string;
  title: string;
  body: string;
  read: number;
  created_at: string;
}

export async function myNotifications(): Promise<NotificationRow[]> {
  return (await apiJson<{ notifications: NotificationRow[] }>("/portal/notifications")).notifications;
}

// ---------------------------------------------------------------------------
// Voice intake (hands-free spoken request building)
// ---------------------------------------------------------------------------

export type VoiceRole = "shipper" | "trucker";
export type VoiceMode = "guided" | "freeform";
export type VoiceLanguage = "en" | "hi" | "od";
export type VoiceStatus = "collecting" | "confirming" | "done";
export type VoicePhase = "search" | "offer";

export interface VoiceResult {
  type: "request_created" | "load_search" | "offer_created";
  request?: MarketplaceRequest;
  candidates?: Candidate[];
  count?: number;
  offer?: Record<string, unknown>;
}

export interface VoiceTurnResponse {
  session_id: string;
  role: VoiceRole;
  mode: VoiceMode;
  language: VoiceLanguage;
  status: VoiceStatus;
  phase: VoicePhase;
  field: string | null;
  filled: Record<string, unknown>;
  missing: string[];
  summary?: string | null;
  ask?: string | null;
  offer_prompt?: string | null;
  result?: VoiceResult | null;
  provider: string;
  demo_mode: boolean;
}

export async function voiceStart(role: VoiceRole, mode: VoiceMode, language: VoiceLanguage = "en"): Promise<VoiceTurnResponse> {
  return apiJson<VoiceTurnResponse>("/voice/intake/start", {
    method: "POST",
    body: JSON.stringify({ role, mode, language }),
  });
}

export async function voiceTurn(
  sessionId: string,
  transcript = "",
  confirm = false,
): Promise<VoiceTurnResponse> {
  return apiJson<VoiceTurnResponse>("/voice/intake/turn", {
    method: "POST",
    body: JSON.stringify({ session_id: sessionId, transcript, confirm }),
  });
}

// ---------------------------------------------------------------------------
// Full voice-to-action pipeline (POST /api/voice/command)
// Server-side STT is primary (Groq Whisper -> Gnani -> faster-whisper);
// browser speech remains the fallback when no audio is sent.
// ---------------------------------------------------------------------------

export interface VoiceCommandResponse {
  status: string;
  reply: string;
  spoken: string;
  llm_provider: string;
  stt_provider: string;
  tts_provider: string;
  demo_mode: boolean;
  raw_message: string;
  normalized_transcript: string;
  voice_payload: Record<string, unknown>;
  thread_id?: string;
  approval_required?: boolean;
  pending_action?: PendingAction | null;
  candidates?: Candidate[];
  search_mode?: string | null;
  missing_fields?: string[];
  auto_filled?: Record<string, unknown> | null;
  audio_b64?: string | null;
  audio_format?: string | null;
}

/** Send recorded audio (or a transcript) through the backend voice pipeline. */
export async function voiceCommand(
  input: { audioBlob?: Blob; transcript?: string; role?: VoiceRole; language?: VoiceLanguage; threadId?: string },
): Promise<VoiceCommandResponse> {
    const token = await getToken();

    if (input.audioBlob) {
    const form = new FormData();
    form.append("audio_file", input.audioBlob, "recording.webm");
    if (input.role) form.append("role", input.role);
    form.append("language", input.language ?? "en");
    if (input.threadId) form.append("thread_id", input.threadId);
    const res = await fetch(`${API_URL}/api/voice/command`, {
      method: "POST",
      headers: token ? { Authorization: `Bearer ${token}` } : {},
      body: form,
    });
    if (res.status === 401) clearSession();
    if (!res.ok) {
      let detail = res.statusText;
      try {
        const body = await res.json();
        if (body?.detail) detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
      } catch {
        /* ignore */
      }
      throw new ApiError(res.status, detail);
    }
    return (await res.json()) as VoiceCommandResponse;
  }

  return apiJson<VoiceCommandResponse>("/api/voice/command", {
    method: "POST",
    body: JSON.stringify({
      transcript: input.transcript ?? "",
      role: input.role,
      language: input.language ?? "en",
      thread_id: input.threadId,
    }),
  });
}

/** Backend human-voice TTS (Sarvam/Gnani/Edge waterfall). Returns null
 *  when the backend has no audio, so callers fall back to browser speech. */
export async function dishaSpeak(
  text: string,
  lang: "en" | "hi" | "od" = "en",
): Promise<{ audio_b64: string | null; audio_format?: string | null; tts_provider: string } | null> {
  try {
    return await apiJson("/api/disha/tts", {
      method: "POST",
      body: JSON.stringify({ text: text.slice(0, 600), lang }),
    });
  } catch {
    return null;
  }
}

export interface Fact {
  id: string;
  user_id: string;
  text: string;
  created_at: string;
  updated_at: string;
}

export async function listFacts(): Promise<Fact[]> {
  return (await apiJson<{ facts: Fact[] }>("/memory")).facts;
}

export async function addFact(text: string): Promise<Fact> {
  return (await apiJson<{ fact: Fact }>("/memory", {
    method: "POST",
    body: JSON.stringify({ text }),
  })).fact;
}

export async function deleteFact(id: string) {
  await apiJson(`/memory/${id}`, { method: "DELETE" });
}

// ---------------------------------------------------------------------------
// Onboarding (personal coordinator profile)
// ---------------------------------------------------------------------------

export type OnboardingRole = "shipper" | "trucker";
export type ServicePreference = "fastest_dispatch" | "best_rate" | "verified_gps";

export interface UserProfile {
  user_id?: string;
  role: OnboardingRole;
  display_name: string;
  company_or_fleet_name: string;
  base_city: string;
  preferred_language: string;
  cargo_or_truck_type: string;
  typical_capacity_tons: number | null;
  preferred_corridors: string[];
  facilities: Record<string, boolean>;
  service_preference: ServicePreference | null;
  onboarding_completed: boolean;
  created_at?: string;
  updated_at?: string;
}

/** Compatibility alias (older code paths refer to the profile this way). */
export type OnboardingProfile = UserProfile;

export interface OnboardingPayload {
  role: OnboardingRole;
  display_name?: string;
  company_or_fleet_name?: string;
  base_city?: string;
  preferred_language?: string;
  cargo_or_truck_type?: string;
  typical_capacity_tons?: number | null;
  preferred_corridors?: string[];
  facilities?: Record<string, boolean>;
  service_preference?: ServicePreference | null;
}

export interface OnboardingProfileResponse {
  profile: UserProfile | null;
  onboarding_completed: boolean;
}

export async function getOnboardingProfile(): Promise<OnboardingProfileResponse> {
  return apiJson<OnboardingProfileResponse>("/api/onboarding/profile");
}

export interface OnboardingCompleteResponse {
  profile: UserProfile;
  facts: Fact[];
  onboarding_completed: boolean;
  role: OnboardingRole;
}

/** Persist the profile and let the backend seed the AI memory facts. */
export async function completeOnboarding(payload: OnboardingPayload): Promise<OnboardingCompleteResponse> {
  return apiJson<OnboardingCompleteResponse>("/api/onboarding/complete", {
    method: "POST",
    body: JSON.stringify({ ...payload, onboarding_completed: true }),
  });
}

// ---------------------------------------------------------------------------
// Tracking (shipment status & milestones)
// ---------------------------------------------------------------------------

export interface TrackingStatus {
  request: {
    id: string;
    status: string;
    origin_city: string;
    destination_city: string;
    goods: string | null;
    weight_tonnes: number;
    pickup_date: string | null;
    budget_inr: number | null;
    created_at: string;
    confirmed_at: string | null;
    shipper_user_id: string;
  };
  is_demo: boolean;
  source: string;
}

export interface TrackingMilestone {
  id: string;
  trip_id: string;
  user_id: string;
  milestone: string;
  note: string;
  created_at: string;
}

export interface TrackingMilestonesResponse {
  request_id: string;
  trip_id: string | null;
  milestones: TrackingMilestone[];
}

export async function trackingStatus(requestId: string): Promise<TrackingStatus> {
  return apiJson<TrackingStatus>(`/api/tracking/${encodeURIComponent(requestId)}`);
}

export async function trackingMilestones(requestId: string): Promise<TrackingMilestonesResponse> {
  return apiJson<TrackingMilestonesResponse>(`/api/tracking/${encodeURIComponent(requestId)}/milestones`);
}

export interface TrackingMilestoneBody {
  milestone: string;
  note: string;
}

export async function trackingRecordMilestone(
  tripId: string,
  body: TrackingMilestoneBody,
): Promise<{ milestone: string; note: string; created_at: string }> {
  return apiJson(`/api/tracking/${encodeURIComponent(tripId)}/milestones`, {
    method: "POST",
    body: JSON.stringify(body),
  });
}

// ---------------------------------------------------------------------------
// ePOD (proof of delivery) — shipper-owned endpoint
// ---------------------------------------------------------------------------

export interface EpodResponse {
  request_id: string;
  trip_id: string | null;
  status: string | null;
  delivered: boolean;
  confirmed_at: string | null;
  origin_city: string | null;
  destination_city: string | null;
  goods: string | null;
  weight_tonnes: number | null;
  milestones: TrackingMilestone[];
  delivery_proofs?: Array<Record<string, unknown>>;
  delivery_milestone: string | null;
  delivery_at: string | null;
  is_demo: boolean;
  source: string;
}

export async function getEpod(requestId: string): Promise<EpodResponse> {
  return apiJson<EpodResponse>(`/portal/shipper/shipments/${encodeURIComponent(requestId)}/epod`);
}

// ---------------------------------------------------------------------------
// Support tickets
// ---------------------------------------------------------------------------

export interface Ticket {
  id: string;
  user_id: string;
  subject: string;
  description: string;
  status: string;
  priority: string;
  created_at: string;
  updated_at: string;
}

export interface TicketBody {
  subject: string;
  description: string;
  priority: string;
}

export async function supportCreateTicket(body: TicketBody): Promise<{ ticket: Ticket; is_demo: boolean; source: string }> {
  return apiJson("/api/support/tickets", {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export async function supportListTickets(): Promise<{ tickets: Ticket[]; is_demo: boolean; source: string }> {
  return apiJson("/api/support/tickets");
}


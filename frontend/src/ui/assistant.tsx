/**
 * Assistant surfaces: greeting, composer, messages, task progress, live
 * activity timeline, approval and decision cards.
 *
 * Honesty rules enforced here:
 *  - the reply text is what the backend streamed (chunks + done.reply), never
 *    re-generated on the client;
 *  - the timeline shows only real events from /threads/{id}/events;
 *  - nothing is written until the user approves.
 */
import { ReactNode, useEffect, useRef, useState } from "react";
import {
  ArrowDown,
  Check,
  ChevronDown,
  CircleDot,
  Clock,
  Loader2,
  Mic,
  MicOff,
  Send,
  ShieldCheck,
  Sparkles,
  Square,
  Volume2,
  X,
} from "lucide-react";
import { Badge, Button, Card, CapabilityBadge, IconButton, Textarea } from "./primitives";
import { DishaMascot, MascotExpression } from "./mascot";
import { NodeTimelineEvent } from "../lib/chatStream";
import { NODE_LABEL, STATUS_LABEL, statusTone, time } from "../lib/format";
import type { ApprovalRow, ChatDone, PendingAction } from "../lib/api";

/* -------------------------------------------------------------------------- */
/* Greeting / home hero                                                       */
/* -------------------------------------------------------------------------- */

const SUGGESTIONS = [
  {
    label: "Find a truck",
    text: "Find a suitable vehicle for 8 tonnes from Rourkela to Ranchi tomorrow",
    hint: "Search + rank vehicles on a corridor",
  },
  {
    label: "Publish availability",
    text: "I have a 12 tonne open body truck available from Rourkela to Ranchi tomorrow",
    hint: "Transporter — needs your approval",
  },
  {
    label: "Estimate freight",
    text: "What would freight from Rourkela to Ranchi cost for 8 tonnes?",
    hint: "Corridor estimate, assumptions shown",
  },
  {
    label: "Find loads",
    text: "Find loads from Ranchi to Kolkata this week",
    hint: "Transporter load discovery",
  },
];

export function AssistantGreeting({
  name,
  onPick,
  pendingApprovals,
}: {
  name: string;
  onPick: (text: string) => void;
  pendingApprovals: number;
}) {
  return (
    <div className="mx-auto w-full max-w-3xl">
      <div className="flex flex-col items-center pt-4 text-center md:pt-8">
        <DishaMascot expression="welcoming" size="hero" live className="mb-4" />
        <h1 className="font-display text-h1 font-extrabold text-ink md:text-display">
          Namaste, {name.split(" ")[0]}.
        </h1>
        <p className="mt-2 max-w-md text-body text-ink-3">
          Describe a freight task in plain language — English, हिंदी or Hinglish. I'll plan it, show
          you exactly what I find, and never write anything without your approval.
        </p>
      </div>

      {pendingApprovals > 0 && (
        <Card className="mx-auto mt-5 flex items-center gap-3 border-state-warning/40 bg-state-warning-soft/60 p-3 sm:max-w-md">
          <ShieldCheck size={18} className="shrink-0 text-state-warning" aria-hidden />
          <p className="flex-1 text-body-sm text-ink-2">
            <strong className="font-semibold">{pendingApprovals}</strong>{" "}
            {pendingApprovals === 1 ? "action is" : "actions are"} waiting for your approval.
          </p>
          <a
            href="#/approvals"
            className="shrink-0 rounded-md bg-state-warning px-3 py-1.5 text-label font-semibold text-white"
          >
            Review
          </a>
        </Card>
      )}

      <div className="mt-6 grid gap-2.5 sm:grid-cols-2">
        {SUGGESTIONS.map((s) => (
          <button
            key={s.label}
            onClick={() => onPick(s.text)}
            className="group flex items-start gap-3 rounded-lg border border-line bg-surface p-3.5 text-left shadow-e0 transition-colors hover:border-or-200 hover:bg-or-50/40 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-bl-500"
          >
            <span className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-md bg-or-50 text-or-600">
              <Sparkles size={15} aria-hidden />
            </span>
            <span className="min-w-0">
              <span className="block text-body-sm font-semibold text-ink">{s.label}</span>
              <span className="mt-0.5 block text-caption text-ink-3">{s.hint}</span>
            </span>
          </button>
        ))}
      </div>

      <p className="mt-6 text-center text-caption text-ink-4">
        Demo mode — synthetic marketplace data. Deterministic planner, no external LLM configured.
      </p>
    </div>
  );
}

/* -------------------------------------------------------------------------- */
/* Chat message                                                               */
/* -------------------------------------------------------------------------- */

export interface ChatMsg {
  id: string;
  role: "user" | "assistant" | "system";
  /** Full visible text. For assistant messages this is the streamed text. */
  text: string;
  /** True while chunks are still arriving. */
  streaming?: boolean;
  done?: ChatDone;
  error?: boolean;
  createdAt: string;
}

export function ChatMessageBubble({
  msg,
  onApprove,
  onReject,
  busy,
  onSpeak,
}: {
  msg: ChatMsg;
  onApprove: (threadId: string) => void;
  onReject: (threadId: string) => void;
  busy: boolean;
  onSpeak?: (text: string) => void;
}) {
  if (msg.role === "user") {
    return (
      <div className="flex justify-end">
        <div className="max-w-[85%] rounded-lg rounded-br-sm bg-ink px-3.5 py-2.5 text-body-sm text-white shadow-e1">
          {msg.text}
        </div>
      </div>
    );
  }

  if (msg.role === "system") {
    return (
      <div
        className={`rounded-md border px-3 py-2 text-caption ${
          msg.error
            ? "border-state-danger/30 bg-state-danger-soft text-state-danger"
            : "border-state-success/25 bg-state-success-soft text-state-success"
        }`}
        role="status"
      >
        {msg.text}
      </div>
    );
  }

  return (
    <div className="flex gap-2.5">
      <DishaMascot
        expression={msg.streaming ? "thinking" : msg.error ? "error" : "welcoming"}
        size="sm"
        live={msg.streaming}
        className="mt-1"
      />
      <div className="min-w-0 max-w-[92%] space-y-2">
        <div className="rounded-lg rounded-bl-sm border border-line bg-surface px-3.5 py-2.5 shadow-e0">
          <p className="whitespace-pre-wrap text-body-sm text-ink">
            {msg.text}
            {msg.streaming && (
              <span className="ml-0.5 inline-block h-4 w-1.5 animate-pulse bg-or-500 align-text-bottom" aria-hidden />
            )}
          </p>
        </div>

        {msg.done && (
          <div className="flex flex-wrap items-center gap-2 text-caption text-ink-4">
            <span>provider: {msg.done.provider || "—"}</span>
            {msg.done.demo_mode && <CapabilityBadge state="estimate" label="Demo planner" />}
            {onSpeak && (
              <button
                onClick={() => onSpeak(msg.text)}
                className="inline-flex items-center gap-1 rounded px-1.5 py-0.5 hover:bg-nv-50"
                aria-label="Read this reply aloud"
              >
                <Volume2 size={12} /> speak
              </button>
            )}
          </div>
        )}

        {msg.done?.pending_action && (
          <ApprovalCard
            action={msg.done.pending_action}
            threadId={msg.done.thread_id}
            busy={busy}
            onApprove={onApprove}
            onReject={onReject}
          />
        )}
      </div>
    </div>
  );
}

/* -------------------------------------------------------------------------- */
/* Composer                                                                   */
/* -------------------------------------------------------------------------- */

export function ChatComposer({
  value,
  onChange,
  onSend,
  busy,
  onStop,
  voice,
  placeholder,
}: {
  value: string;
  onChange: (v: string) => void;
  onSend: () => void;
  busy: boolean;
  onStop?: () => void;
  voice?: {
    supported: boolean;
    listening: boolean;
    start: () => void;
    stop: () => void;
    error?: string | null;
  };
  placeholder: string;
}) {
  const ref = useRef<HTMLTextAreaElement>(null);

  // Auto-grow up to 6 lines.
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 140)}px`;
  }, [value]);

  return (
    <div className="border-t border-line bg-surface-warm/80 px-3 py-2.5 backdrop-blur md:px-4">
      {voice?.error && <p className="mb-1.5 text-caption text-state-danger">{voice.error}</p>}
      <div className="flex items-end gap-2">
        {voice && (
          <IconButton
            label={
              voice.supported
                ? voice.listening
                  ? "Stop listening"
                  : "Speak to DISHA"
                : "Voice input is not supported in this browser"
            }
            onClick={voice.listening ? voice.stop : voice.start}
            disabled={!voice.supported || busy}
            className={voice.listening ? "bg-or-50 text-or-600" : ""}
          >
            {voice.listening ? <MicOff size={18} /> : <Mic size={18} />}
          </IconButton>
        )}
        <Textarea
          ref={ref}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              onSend();
            }
          }}
          rows={1}
          placeholder={placeholder}
          aria-label="Describe your freight task"
          className="max-h-[140px] min-h-11 flex-1 rounded-md border-line-strong bg-surface"
          disabled={busy}
        />
        {busy && onStop ? (
          <Button variant="secondary" size="md" onClick={onStop} icon={<Square size={15} />} aria-label="Stop">
            Stop
          </Button>
        ) : (
          <Button
            onClick={onSend}
            disabled={!value.trim() || busy}
            disabledReason={!value.trim() ? "Type a task first" : undefined}
            loading={busy}
            aria-label="Send task to DISHA"
            size="md"
          >
            {!busy && <Send size={16} />}
            <span className="hidden sm:inline">{busy ? "Working" : "Send"}</span>
          </Button>
        )}
      </div>
      <p className="mt-1.5 hidden text-caption text-ink-4 sm:block">
        Enter to send · Shift + Enter for a new line
        {voice?.supported ? " · voice uses your browser, audio never leaves the device" : ""}
      </p>
    </div>
  );
}

/* -------------------------------------------------------------------------- */
/* Task progress — the 5 real nodes                                           */
/* -------------------------------------------------------------------------- */

export function TaskProgress({ events, busy }: { events: NodeTimelineEvent[]; busy: boolean }) {
  const order = ["understand", "discover", "rank", "coordinate", "execute"];
  const statusOf = (node: string) => {
    const match = [...events].reverse().find((e) => e.node === node);
    return match?.status;
  };
  // While a run is in flight, the first node without a status is the active one.
  const activeNode = busy ? order.find((n) => !statusOf(n)) : undefined;

  return (
    <ol className="flex items-center gap-1" aria-label="Task pipeline">
      {order.map((node, i) => {
        const status = statusOf(node);
        const done = status === "done" || status === "ok";
        const error = status === "error";
        const waiting = status === "approval_required";
        const active = node === activeNode;
        return (
          <li key={node} className="flex flex-1 items-center gap-1">
            <span
              className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-[0.625rem] font-bold ${
                error
                  ? "bg-state-danger text-white"
                  : done
                    ? "bg-state-success text-white"
                    : waiting
                      ? "bg-state-warning text-white"
                      : active
                        ? "animate-live-pulse bg-bl-500 text-white"
                        : "bg-nv-100 text-ink-4"
              }`}
              title={`${NODE_LABEL[node] ?? node}: ${status ?? "not run"}`}
            >
              {error ? <X size={11} /> : done ? <Check size={11} /> : waiting ? <Clock size={11} /> : i + 1}
            </span>
            {i < order.length - 1 && (
              <span
                className={`h-0.5 flex-1 rounded-full ${done ? "bg-state-success/60" : "bg-nv-100"}`}
                aria-hidden
              />
            )}
          </li>
        );
      })}
    </ol>
  );
}

/* -------------------------------------------------------------------------- */
/* Live activity timeline                                                     */
/* -------------------------------------------------------------------------- */

const STATUS_ICON: Record<string, ReactNode> = {
  done: <Check size={12} />,
  ok: <Check size={12} />,
  error: <X size={12} />,
  approval_required: <Clock size={12} />,
  skipped: <CircleDot size={12} />,
  rejected: <X size={12} />,
  expired: <Clock size={12} />,
};

export function LiveActivityTimeline({
  events,
  busy = false,
  live = true,
}: {
  events: NodeTimelineEvent[];
  busy?: boolean;
  live?: boolean;
}) {
  const bottomRef = useRef<HTMLDivElement>(null);
  const [follow, setFollow] = useState(true);

  useEffect(() => {
    if (follow && events.length) {
      bottomRef.current?.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }
  }, [events.length, follow]);

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between">
        <h2 className="text-h3 font-semibold text-ink">Live activity</h2>
        <div className="flex items-center gap-2">
          {busy && live && (
            <span className="inline-flex items-center gap-1.5 text-caption font-medium text-bl-700">
              <span className="h-1.5 w-1.5 animate-live-pulse rounded-full bg-bl-500" aria-hidden />
              running
            </span>
          )}
          <button
            onClick={() => setFollow((f) => !f)}
            className={`inline-flex items-center gap-1 rounded-sm px-2 py-1 text-caption font-medium ${
              follow ? "bg-bl-50 text-bl-700" : "text-ink-3 hover:bg-nv-50"
            }`}
            aria-pressed={follow}
          >
            <ArrowDown size={12} /> follow
          </button>
        </div>
      </div>

      {events.length === 0 ? (
        <div className="rounded-lg border border-dashed border-line-strong bg-surface-warm p-5 text-center">
          <DishaMascot expression="waiting" size="lg" className="mb-2" />
          <p className="text-body-sm font-medium text-ink">No activity yet</p>
          <p className="mt-1 text-caption text-ink-3">
            Send a task and every real step will appear here as it happens.
          </p>
        </div>
      ) : (
        <ol className="relative space-y-0" aria-live="polite" aria-relevant="additions">
          {events.map((e, i) => {
            const tone = statusTone(e.status);
            const isLast = i === events.length - 1;
            const done = e.status === "done" || e.status === "ok";
            const failed = e.status === "error" || e.status === "rejected";
            return (
              <li key={e.id ?? i} className="relative flex gap-3 pb-4 last:pb-0">
                {!isLast && (
                  <span
                    className={`absolute left-[15px] top-8 h-[calc(100%-1rem)] w-0.5 ${done ? "bg-state-success/40" : "bg-line"}`}
                    aria-hidden
                  />
                )}
                <span
                  className={`relative z-10 flex h-8 w-8 shrink-0 items-center justify-center rounded-full border-2 bg-surface ${
                    failed
                      ? "border-state-danger text-state-danger"
                      : done
                        ? "border-state-success text-state-success"
                        : tone === "warning"
                          ? "border-state-warning text-state-warning"
                          : "border-line text-ink-4"
                  }`}
                >
                  {STATUS_ICON[e.status] ?? <CircleDot size={12} />}
                </span>
                <div className="min-w-0 flex-1 pt-0.5">
                  <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5">
                    <span className="text-body-sm font-semibold text-ink">
                      {NODE_LABEL[e.node] ?? e.node}
                    </span>
                    <Badge tone={tone}>{STATUS_LABEL[e.status] ?? e.status}</Badge>
                    <span className="ml-auto font-mono text-caption text-ink-4">{time(e.created_at)}</span>
                  </div>
                  {e.payload_summary && (
                    <p className="mt-0.5 break-words font-mono text-caption text-ink-3">
                      {e.payload_summary}
                    </p>
                  )}
                </div>
              </li>
            );
          })}
          {busy && (
            <li className="flex items-center gap-3 pl-0.5">
              <span className="flex h-8 w-8 items-center justify-center rounded-full border-2 border-dashed border-bl-200">
                <Loader2 size={13} className="animate-spin text-bl-500" />
              </span>
              <span className="text-caption font-medium text-bl-700">Disha is working…</span>
            </li>
          )}
        </ol>
      )}
      <div ref={bottomRef} />
    </div>
  );
}

/* -------------------------------------------------------------------------- */
/* Approval card                                                              */
/* -------------------------------------------------------------------------- */

const ACTION_LABEL: Record<string, string> = {
  create_shipment_request: "Create shipment request",
  create_transporter_offer: "Send transporter offer",
  accept_offer: "Accept offer",
  confirm_request: "Confirm booking",
  register_vehicle_availability: "Publish vehicle availability",
  make_counter_offer: "Record counter-offer",
  cancel_request: "Cancel request",
};

const PAYLOAD_LABELS: Record<string, string> = {
  origin: "Origin",
  destination: "Destination",
  goods: "Goods",
  weight_tonnes: "Weight",
  capacity_tonnes: "Capacity",
  vehicle_type: "Vehicle",
  pickup_date: "Pickup date",
  budget_inr: "Budget",
  price_inr: "Offer price",
  amount_inr: "Counter amount",
  request_id: "Request",
  trip_id: "Trip",
};

function humanValue(key: string, value: unknown): string {
  if (value == null || value === "") return "—";
  if (key.endsWith("_inr")) return `₹${Number(value).toLocaleString("en-IN")}`;
  if (key === "weight_tonnes" || key === "capacity_tonnes") return `${value}t`;
  if (key === "vehicle_type") return String(value).replace(/_/g, " ");
  return String(value);
}

export function ApprovalCard({
  action,
  threadId,
  busy,
  onApprove,
  onReject,
  compact = false,
}: {
  /** Either the chat pending_action or a row from /approvals. */
  action: PendingAction | ApprovalRow;
  threadId: string;
  busy: boolean;
  onApprove: (threadId: string) => void;
  onReject: (threadId: string) => void;
  compact?: boolean;
}) {
  const type = action.type;
  const summary = action.summary;
  const payload = (action as ApprovalRow).payload ?? (action as PendingAction).payload ?? {};
  const [expanded, setExpanded] = useState(!compact);
  const entries = Object.entries(payload).filter(([, v]) => v !== null && v !== "" && v !== undefined);

  return (
    <div className="overflow-hidden rounded-lg border border-state-warning/40 bg-surface shadow-e1">
      <div className="flex items-start gap-2.5 border-b border-state-warning/25 bg-state-warning-soft/70 px-3.5 py-2.5">
        <span className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-state-warning text-white">
          <ShieldCheck size={13} aria-hidden />
        </span>
        <div className="min-w-0 flex-1">
          <p className="text-label font-bold uppercase tracking-wide text-state-warning">
            Approval required — nothing written yet
          </p>
          <p className="mt-0.5 text-body-sm font-medium text-ink">{summary}</p>
        </div>
      </div>

      <div className="px-3.5 py-3">
        <div className="flex items-center justify-between gap-2">
          <span className="text-caption text-ink-3">
            Action: <span className="font-mono text-ink-2">{ACTION_LABEL[type] ?? type}</span>
          </span>
          {entries.length > 0 && (
            <button
              onClick={() => setExpanded((e) => !e)}
              className="inline-flex items-center gap-1 text-caption font-semibold text-bl-700 hover:underline"
              aria-expanded={expanded}
            >
              {expanded ? "Hide details" : "Show details"}
              <ChevronDown size={12} className={expanded ? "rotate-180 transition-transform" : "transition-transform"} />
            </button>
          )}
        </div>

        {expanded && entries.length > 0 && (
          <dl className="mt-2 grid gap-x-4 gap-y-1 rounded-md bg-surface-inset p-2.5 sm:grid-cols-2">
            {entries.map(([k, v]) => (
              <div key={k} className="flex items-baseline justify-between gap-2 text-caption">
                <dt className="text-ink-3">{PAYLOAD_LABELS[k] ?? k.replace(/_/g, " ")}</dt>
                <dd className="text-right font-medium text-ink">{humanValue(k, v)}</dd>
              </div>
            ))}
          </dl>
        )}

        {entries.length === 0 && (
          <p className="mt-2 text-caption text-ink-3">
            Full action details are not exposed for this thread. Review the summary above before approving.
          </p>
        )}

        <div className="mt-3 flex flex-wrap items-center gap-2">
          <Button
            size="sm"
            onClick={() => onApprove(threadId)}
            disabled={busy}
            icon={<Check size={14} />}
            className="!bg-state-success hover:!brightness-95"
          >
            Approve & execute
          </Button>
          <Button
            size="sm"
            variant="secondary"
            onClick={() => onReject(threadId)}
            disabled={busy}
            icon={<X size={14} />}
          >
            Reject
          </Button>
          <span className="text-caption text-ink-4">Thread {threadId.slice(0, 14)}</span>
        </div>
      </div>
    </div>
  );
}

export { DishaMascot };
export type { MascotExpression };

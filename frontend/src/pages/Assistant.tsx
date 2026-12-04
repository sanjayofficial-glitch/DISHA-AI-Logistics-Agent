/**
 * DISHA home + conversation (brief screens 8, 9, 10, 11).
 *
 * Route: #/assistant            → greeting + suggestions + recent tasks
 *        #/assistant/:threadId  → that thread's conversation + live activity
 */
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  ApiError,
  approve,
  approvals,
  reject,
  threadEvents,
  ThreadEvent,
} from "../lib/api";
import { chatStream, NodeTimelineEvent } from "../lib/chatStream";
import { navigate, useRoute } from "../lib/router";
import { useAuthUser } from "../components/authContext";
import {
  AssistantGreeting,
  ChatComposer,
  ChatMessageBubble,
  ChatMsg,
  LiveActivityTimeline,
  TaskProgress,
} from "../ui/assistant";
import { Card, CapabilityBadge, Badge, Button, IconButton } from "../ui/primitives";
import { ErrorState, Sheet } from "../ui/feedback";
import { DishaMascot } from "../ui/mascot";
import { ChatDone, PendingAction } from "../lib/api";
import { getLanguage } from "./Account";
import { relative, shortId } from "../lib/format";
import { Activity, ArrowLeft, Plus, ShieldCheck, VolumeX } from "lucide-react";
import { Link } from "../lib/router";

const PLACEHOLDERS: Record<string, string> = {
  en: "Describe your freight task… e.g. find a truck for 8t Rourkela → Ranchi tomorrow",
  hi: "अपना माल भेजने की जानकारी लिखें…",
  hinglish: "Freight task type karo… e.g. Rourkela se Ranchi 8 ton kal",
};

/** Speech synthesis with a mute preference shared across the app. */
function useSpeech() {
  const [muted, setMuted] = useState(() => localStorage.getItem("disha_muted") === "1");
  const supported = typeof window !== "undefined" && "speechSynthesis" in window;

  const speak = useCallback(
    (text: string) => {
      if (muted || !supported || !text) return;
      window.speechSynthesis.cancel();
      const u = new SpeechSynthesisUtterance(text.slice(0, 400));
      u.lang = "en-IN";
      window.speechSynthesis.speak(u);
    },
    [muted, supported],
  );

  const toggle = useCallback(() => {
    setMuted((m) => {
      const next = !m;
      localStorage.setItem("disha_muted", next ? "1" : "0");
      if (next) window.speechSynthesis?.cancel();
      return next;
    });
  }, []);

  return { speak, muted, toggle, supported };
}

/** Browser speech recognition, honest about support. */
function useDictation(onText: (t: string) => void) {
  const [listening, setListening] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const recRef = useRef<any>(null);
  const cbRef = useRef(onText);
  cbRef.current = onText;

  const Ctor =
    typeof window !== "undefined"
      ? (window as any).SpeechRecognition ?? (window as any).webkitSpeechRecognition
      : undefined;
  const supported = typeof Ctor !== "undefined";

  useEffect(() => {
    if (!supported) return;
    const rec = new Ctor();
    rec.lang = "en-IN";
    rec.interimResults = false;
    rec.maxAlternatives = 1;
    rec.onstart = () => setListening(true);
    rec.onend = () => setListening(false);
    rec.onresult = (e: any) => {
      const text = Array.from(e.results)
        .map((r: any) => r[0]?.transcript ?? "")
        .join(" ")
        .trim();
      if (text) cbRef.current(text);
    };
    rec.onerror = (e: any) => {
      setError(`Voice unavailable (${e?.error ?? "unknown"}). Typing works normally.`);
      setListening(false);
    };
    recRef.current = rec;
    return () => {
      try {
        rec.abort();
      } catch {
        /* noop */
      }
    };
  }, [supported, Ctor]);

  return {
    supported,
    listening,
    error,
    start: () => {
      setError(null);
      try {
        recRef.current?.start();
      } catch {
        /* already started */
      }
    },
    stop: () => {
      try {
        recRef.current?.stop();
      } catch {
        /* noop */
      }
    },
  };
}

interface ThreadSummary {
  thread_id: string;
  summary: string;
  type: string;
  created_at: string;
}

export function AssistantPage() {
  const user = useAuthUser();
  const route = useRoute();
  const threadFromUrl = route.params[0] ?? null;

  const [messages, setMessages] = useState<ChatMsg[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [threadId, setThreadId] = useState<string | null>(threadFromUrl);
  const [events, setEvents] = useState<NodeTimelineEvent[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [pendingActions, setPendingActions] = useState<ThreadSummary[]>([]);
  const [showActivity, setShowActivity] = useState(false);
  const abortRef = useRef<AbortController | null>(null);
  const scrollRef = useRef<HTMLDivElement>(null);

  const speech = useSpeech();
  const dictation = useDictation((text) => setInput((prev) => (prev ? `${prev} ${text}` : text)));

  /* ---- load recent approvals for the home surface --------------------- */
  const loadPending = useCallback(async () => {
    try {
      const rows = await approvals();
      setPendingActions(
        rows.slice(0, 4).map((r) => ({
          thread_id: r.thread_id,
          summary: r.summary,
          type: r.type,
          created_at: r.created_at,
        })),
      );
    } catch {
      /* the shell already surfaces connection problems */
    }
  }, []);

  useEffect(() => {
    loadPending();
  }, [loadPending]);

  /* ---- follow the URL: #/assistant/:threadId -------------------------- */
  useEffect(() => {
    if (!threadFromUrl) {
      setThreadId(null);
      setMessages([]);
      setEvents([]);
      return;
    }
    if (threadFromUrl === threadId && events.length > 0) return;
    setThreadId(threadFromUrl);
    // Rebuild the conversation from recorded events (the API has no transcript
    // endpoint, so we show the real event timeline rather than inventing text).
    (async () => {
      try {
        const rows = await threadEvents(threadFromUrl);
        setEvents(rows as unknown as NodeTimelineEvent[]);
      } catch (e) {
        setError(e instanceof Error ? e.message : "Could not load that thread.");
      }
    })();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [threadFromUrl]);

  /* ---- poll events while a run is in flight --------------------------- */
  useEffect(() => {
    if (!threadId) return;
    let alive = true;
    const load = async () => {
      try {
        const rows: ThreadEvent[] = await threadEvents(threadId);
        if (alive) setEvents(rows as unknown as NodeTimelineEvent[]);
      } catch {
        /* keep the last known timeline */
      }
    };
    load();
    const timer = setInterval(load, busy ? 1500 : 6000);
    return () => {
      alive = false;
      clearInterval(timer);
    };
  }, [threadId, busy]);

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: "smooth" });
  }, [messages.length]);

  const push = (m: Omit<ChatMsg, "id" | "createdAt">) =>
    setMessages((prev) => [
      ...prev,
      { ...m, id: `m-${Date.now()}-${prev.length}`, createdAt: new Date().toISOString() },
    ]);

  /* ---- send ----------------------------------------------------------- */
  async function send(text?: string) {
    const content = (text ?? input).trim();
    if (!content || busy) return;
    setInput("");
    setError(null);
    setBusy(true);
    push({ role: "user", text: content });

    const assistantId = `m-${Date.now()}-a`;
    setMessages((prev) => [
      ...prev,
      { id: assistantId, role: "assistant", text: "", streaming: true, createdAt: new Date().toISOString() },
    ]);

    const controller = new AbortController();
    abortRef.current = controller;

    try {
      const result = await chatStream(
        content,
        threadId ?? undefined,
        {
          onChunk: (chunk) => {
            setMessages((prev) =>
              prev.map((m) => (m.id === assistantId ? { ...m, text: (m.text + chunk) } : m)),
            );
          },
        },
        controller.signal,
      );

      const done: ChatDone = result.done;
      setMessages((prev) =>
        prev.map((m) =>
          m.id === assistantId
            ? {
                ...m,
                // The streamed text is the real answer; fall back to done.reply.
                text: result.text || done.reply || "I could not produce a reply for that.",
                streaming: false,
                done,
              }
            : m,
        ),
      );
      setThreadId(done.thread_id);
      navigate(`assistant/${done.thread_id}`, { replace: true });
      if (done.pending_action) loadPending();
    } catch (e) {
      const aborted = e instanceof DOMException && e.name === "AbortError";
      setMessages((prev) =>
        prev.map((m) =>
          m.id === assistantId
            ? {
                ...m,
                streaming: false,
                error: !aborted,
                text: aborted
                  ? "Stopped. Nothing was written."
                  : e instanceof ApiError && e.status === 429
                    ? "Rate limit reached — the demo backend allows 30 messages a minute. Please wait a moment."
                    : e instanceof ApiError && e.status === 401
                      ? "Your session expired. Please sign in again."
                      : `I could not reach the DISHA service. ${
                          e instanceof Error ? e.message : "Unknown error"
                        }. Nothing was written.`,
              }
            : m,
        ),
      );
    } finally {
      abortRef.current = null;
      setBusy(false);
    }
  }

  function stop() {
    abortRef.current?.abort();
  }

  /* ---- approve / reject ---------------------------------------------- */
  async function resolve(threadIdToResolve: string, doApprove: boolean) {
    setBusy(true);
    try {
      const res = doApprove ? await approve(threadIdToResolve) : await reject(threadIdToResolve);
      push({ role: "system", text: res.reply || (doApprove ? "Approved and executed." : "Rejected. Nothing was written.") });
      // Clear the approval affordance on the originating message.
      setMessages((prev) =>
        prev.map((m) =>
          m.done?.thread_id === threadIdToResolve
            ? { ...m, done: { ...m.done, pending_action: null as PendingAction | null } }
            : m,
        ),
      );
      await loadPending();
      const rows = await threadEvents(threadIdToResolve);
      setEvents(rows as unknown as NodeTimelineEvent[]);
    } catch (e) {
      push({
        role: "system",
        error: true,
        text: `Could not complete that action: ${e instanceof Error ? e.message : "unknown error"}`,
      });
    } finally {
      setBusy(false);
    }
  }

  const hasConversation = messages.length > 0 || (threadId !== null && events.length > 0);
  const lastAssistant = useMemo(() => [...messages].reverse().find((m) => m.role === "assistant"), [messages]);
  const lang = getLanguage();

  /* ---- home ----------------------------------------------------------- */
  if (!threadFromUrl && !hasConversation) {
    return (
      <div>
        <AssistantGreeting
          name={user.display_name}
          pendingApprovals={pendingActions.length}
          onPick={(text) => send(text)}
        />

        {pendingActions.length > 0 && (
          <div className="mx-auto mt-8 w-full max-w-3xl">
            <h2 className="mb-2 flex items-center gap-2 text-h3 font-semibold text-ink">
              <ShieldCheck size={16} className="text-state-warning" aria-hidden />
              Waiting for your approval
            </h2>
            <div className="space-y-2">
              {pendingActions.map((p) => (
                <Link
                  key={p.thread_id}
                  to={`approvals`}
                  className="flex items-center gap-3 rounded-lg border border-line bg-surface p-3 shadow-e0 transition-colors hover:border-state-warning/50 hover:bg-state-warning-soft/40"
                >
                  <span className="h-2 w-2 shrink-0 rounded-full bg-state-warning" aria-hidden />
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-body-sm font-medium text-ink">{p.summary}</span>
                    <span className="text-caption text-ink-3">
                      {p.type.replace(/_/g, " ")} · {relative(p.created_at)}
                    </span>
                  </span>
                  <Badge tone="warning">review</Badge>
                </Link>
              ))}
            </div>
          </div>
        )}

        <div className="mx-auto mt-8 w-full max-w-3xl">
          <CapabilityStrip />
        </div>
      </div>
    );
  }

  /* ---- conversation --------------------------------------------------- */
  return (
    <div className="mx-auto flex h-[calc(100dvh-3.5rem-4.5rem)] w-full max-w-6xl flex-col md:h-[calc(100dvh-4rem)]">
      <div className="flex items-center justify-between gap-2 border-b border-line px-1 py-2">
        <div className="flex min-w-0 items-center gap-2">
          <Link
            to="assistant"
            className="flex h-9 w-9 items-center justify-center rounded-md text-ink-3 hover:bg-nv-50"
            aria-label="Back to DISHA home"
          >
            <ArrowLeft size={18} />
          </Link>
          <DishaMascot expression={busy ? "thinking" : "welcoming"} size="md" live={busy} />
          <div className="min-w-0">
            <div className="truncate text-body-sm font-semibold text-ink">
              Disha <span className="font-normal text-ink-3">· freight coordinator</span>
            </div>
            <div className="truncate font-mono text-caption text-ink-4">
              {threadId ? `thread ${shortId(threadId)}` : "new conversation"}
            </div>
          </div>
        </div>
        <div className="flex items-center gap-1">
          {speech.supported && (
            <IconButton
              label={speech.muted ? "Enable spoken replies" : "Mute spoken replies"}
              onClick={speech.toggle}
            >
              {speech.muted ? <VolumeX size={17} /> : <Volume2Icon />}
            </IconButton>
          )}
          <button
            onClick={() => setShowActivity(true)}
            className="relative flex h-10 items-center gap-1.5 rounded-md px-2.5 text-ink-3 hover:bg-nv-50 xl:hidden"
            aria-label="Show live activity"
          >
            <Activity size={18} />
            {events.length > 0 && (
              <span className="flex h-4 min-w-4 items-center justify-center rounded-full bg-bl-500 px-1 text-[0.5625rem] font-bold text-white">
                {events.length}
              </span>
            )}
          </button>
          <Button
            variant="secondary"
            size="sm"
            icon={<Plus size={14} />}
            onClick={() => {
              setMessages([]);
              setEvents([]);
              setThreadId(null);
              navigate("assistant");
            }}
          >
            <span className="hidden sm:inline">New task</span>
          </Button>
        </div>
      </div>

      <div className="grid min-h-0 flex-1 grid-cols-1 gap-4 xl:grid-cols-[minmax(0,1fr)_340px]">
        <div className="flex min-h-0 flex-col">
          <div ref={scrollRef} className="flex-1 space-y-4 overflow-y-auto px-1 py-4 thin-scroll">
            {!hasConversation ? (
              <div className="flex h-full flex-col items-center justify-center text-center">
                <DishaMascot expression="welcoming" size="lg" className="mb-3" />
                <p className="text-body-sm text-ink-3">
                  Pick up this task, or start a new one below.
                </p>
              </div>
            ) : messages.length === 0 ? (
              <Card className="p-4">
                <div className="flex items-center gap-2">
                  <Activity size={15} className="text-bl-500" />
                  <h3 className="text-h3 font-semibold text-ink">This conversation's recorded events</h3>
                </div>
                <p className="mt-1 text-caption text-ink-3">
                  The API exposes the event timeline for a thread, not a message transcript. These are
                  the real recorded steps — no assistant text is re-invented here.
                </p>
              </Card>
            ) : null}

            {messages.map((m) => (
              <ChatMessageBubble
                key={m.id}
                msg={m}
                busy={busy}
                onApprove={(tid) => resolve(tid, true)}
                onReject={(tid) => resolve(tid, false)}
                onSpeak={speech.speak}
              />
            ))}

            {lastAssistant?.done?.candidates && lastAssistant.done.candidates.length > 0 && (
              <div className="ml-10">
                <CandidateList candidates={lastAssistant.done.candidates} />
              </div>
            )}

            {error && <ErrorState detail={error} title="Could not load this task" onRetry={() => navigate("assistant")} />}
          </div>

          <ChatComposer
            value={input}
            onChange={setInput}
            onSend={() => send()}
            busy={busy}
            onStop={stop}
            voice={{
              supported: dictation.supported,
              listening: dictation.listening,
              start: dictation.start,
              stop: dictation.stop,
              error: dictation.error,
            }}
            placeholder={PLACEHOLDERS[lang] ?? PLACEHOLDERS.en}
          />
        </div>

        <aside className="hidden min-h-0 overflow-y-auto border-l border-line pl-4 pt-4 xl:block thin-scroll">
          <Card className="mb-3 p-3">
            <div className="mb-2 flex items-center justify-between">
              <span className="text-overline font-bold uppercase text-ink-3">Pipeline</span>
              <CapabilityBadge state="live" label="Real events" />
            </div>
            <TaskProgress events={events} busy={busy} />
            <p className="mt-2 text-caption text-ink-4">
              understand → discover → rank → coordinate → execute
            </p>
          </Card>
          <LiveActivityTimeline events={events} busy={busy} />
        </aside>
      </div>

      <Sheet open={showActivity} onClose={() => setShowActivity(false)} title="Live activity">
        <TaskProgress events={events} busy={busy} />
        <div className="mt-4">
          <LiveActivityTimeline events={events} busy={busy} />
        </div>
      </Sheet>
    </div>
  );
}

function Volume2Icon() {
  return (
    <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
      <path d="M11 5 6 9H2v6h4l5 4V5Z" />
      <path d="M15.5 8.5a5 5 0 0 1 0 7" />
    </svg>
  );
}

function CandidateList({ candidates }: { candidates: NonNullable<ChatDone["candidates"]> }) {
  const [expanded, setExpanded] = useState<string | null>(null);
  return (
    <div className="space-y-2">
      <div className="flex items-center gap-2">
        <span className="text-overline font-bold uppercase text-ink-3">
          {candidates.length} ranked {candidates.length === 1 ? "candidate" : "candidates"}
        </span>
        <CapabilityBadge state="live" label="Deterministic score" />
      </div>
      {candidates.map((c, i) => {
        const extra = c.extra as Record<string, unknown>;
        const open = expanded === c.id;
        return (
          <Card key={c.id} className="overflow-hidden">
            <div className="flex items-start justify-between gap-3 p-3">
              <div className="min-w-0">
                <div className="flex items-center gap-2">
                  <span
                    className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-caption font-bold ${
                      i === 0 ? "bg-or-500 text-white" : "bg-nv-100 text-ink-2"
                    }`}
                  >
                    {i + 1}
                  </span>
                  <span className="truncate text-body-sm font-semibold text-ink">
                    {c.origin_city} → {c.destination_city}
                  </span>
                </div>
                <div className="mt-1 flex flex-wrap gap-x-3 gap-y-0.5 text-caption text-ink-3">
                  <span className="font-mono">{c.id}</span>
                  {extra.capacity_tonnes != null && <span>{String(extra.capacity_tonnes)}t</span>}
                  {extra.price_per_tonne != null && (
                    <span>₹{Number(extra.price_per_tonne).toLocaleString("en-IN")}/t</span>
                  )}
                  {extra.vehicle_type != null && (
                    <span>{String(extra.vehicle_type).replace(/_/g, " ")}</span>
                  )}
                </div>
              </div>
              <div className="shrink-0 text-right">
                <div className="font-display text-h3 font-extrabold text-ink tnum">{c.total_score.toFixed(2)}</div>
                <button
                  onClick={() => setExpanded(open ? null : c.id)}
                  className="text-caption font-semibold text-bl-700 hover:underline"
                  aria-expanded={open}
                >
                  {open ? "hide" : "why?"}
                </button>
              </div>
            </div>
            {open && (
              <div className="space-y-1 border-t border-line bg-surface-inset px-3 py-2">
                {Object.entries(c.factors).map(([k, f]) => (
                  <div key={k} className="flex items-start justify-between gap-3 text-caption">
                    <span className="font-medium capitalize text-ink-2">{k}</span>
                    <span className="text-right text-ink-3">
                      <span className="font-mono text-ink-2 tnum">{f.score.toFixed(2)}</span> — {f.note}
                    </span>
                  </div>
                ))}
                <p className="border-t border-line pt-1 font-mono text-caption text-ink-3">{c.explanation}</p>
              </div>
            )}
          </Card>
        );
      })}
    </div>
  );
}

function CapabilityStrip() {
  const items = [
    { state: "live" as const, label: "Natural-language tasks" },
    { state: "live" as const, label: "Deterministic matching" },
    { state: "live" as const, label: "Approval before writes" },
    { state: "estimate" as const, label: "Freight estimates" },
  ];
  return (
    <div className="rounded-lg border border-line bg-surface/60 p-3">
      <div className="mb-2 flex items-center gap-2">
        <span className="text-overline font-bold uppercase text-ink-3">What DISHA can do right now</span>
      </div>
      <div className="flex flex-wrap gap-1.5">
        {items.map((i) => (
          <span key={i.label} className="inline-flex items-center gap-1.5">
            <CapabilityBadge state={i.state} />
            <span className="mr-2 text-caption text-ink-2">{i.label}</span>
          </span>
        ))}
      </div>
      <Link
        to="account/help"
        className="mt-2 inline-block text-caption font-semibold text-bl-700 hover:underline"
      >
        See the full capability list — including what is not built yet →
      </Link>
    </div>
  );
}

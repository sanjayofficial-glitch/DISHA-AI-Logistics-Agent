import { useCallback, useEffect, useRef, useState } from "react";
import {
  chat,
  approve,
  reject,
  ChatDone,
  Candidate,
  PendingAction,
  ApiError,
  listFacts,
  addFact,
  deleteFact,
  dishaSpeak,
  Fact,
} from "../lib/api";
import { useVoice } from "../hooks/useVoice";
import { DemoBadge } from "./DemoBadge";
import { ApprovalCard } from "./ui/ApprovalCard";
import { Mic, MicOff, Send, Volume2, VolumeX, Trash2 } from "lucide-react";

interface Msg {
  role: "user" | "assistant" | "system";
  text: string;
  done?: ChatDone;
  pendingAction?: PendingAction | null;
  pendingResolved?: "approved" | "rejected" | null;
  error?: boolean;
}

function deriveQuickChips(done?: ChatDone): Array<{ label: string; value: string }> {
  if (!done || done.status !== "needs_input") return [];
  const text = `${done.clarification ?? ""} ${done.reply ?? ""}`.toLowerCase();
  if (/price|rupaye|bhada|budget|kitna/.test(text)) {
    return [
      { label: "₹15,000", value: "15000" },
      { label: "₹25,000", value: "25000" },
      { label: "₹35,000", value: "35000" },
      { label: "₹45,000", value: "45000" },
    ];
  }
  if (/date|kab|pickup|when|tarikh/.test(text)) {
    return [
      { label: "Kal · tomorrow", value: "kal" },
      { label: "Parso · day after", value: "parso" },
      { label: "Aaj · today", value: "aaj" },
    ];
  }
  if (/confirm|shall i|kya mai|kar dun|ready/.test(text)) {
    return [
      { label: "Yes", value: "yes" },
      { label: "No", value: "no" },
    ];
  }
  return [];
}

export function ChatView() {
  const [messages, setMessages] = useState<Msg[]>([]);
  const [input, setInput] = useState("");
  const [threadId, setThreadId] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [facts, setFacts] = useState<Fact[]>([]);
  const [showRemember, setShowRemember] = useState(false);
  const [rememberDraft, setRememberDraft] = useState("");
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);
  const [langHi, setLangHi] = useState(false);
  const scrollRef = useRef<HTMLDivElement>(null);
  const nearBottomRef = useRef(true);

  const voiceCommittedRef = useRef("");
  const onTranscript = useCallback((text: string, isFinal?: boolean) => {
    if (isFinal) {
      voiceCommittedRef.current = text;
      setInput(text);
    } else {
      setInput(voiceCommittedRef.current ? `${voiceCommittedRef.current} ${text}` : text);
    }
  }, []);

  const voice = useVoice(onTranscript);

  // Speak with the backend human voice (Sarvam/Gnani/Edge) when available;
  // browser speechSynthesis (robotic) is only the last-resort fallback.
  async function speakHuman(text: string) {
    if (!text) return;
    const r = await dishaSpeak(text, langHi ? "hi" : "en");
    if (r?.audio_b64) {
      voice.speakAudio(r.audio_b64, text, r.audio_format);
      return;
    }
    voice.speak(text);
  }

  const loadFacts = useCallback(async () => {
    try {
      setFacts(await listFacts());
    } catch {
      /* ignore */
    }
  }, []);

  useEffect(() => {
    loadFacts();
  }, [loadFacts]);

  useEffect(() => {
    if (!langHi) return;
    voice.setLang("hi-IN");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [langHi]);

  useEffect(() => {
    // Only follow the conversation if the user is already near the bottom:
    // never yank someone reading history back down on every new message.
    if (!nearBottomRef.current) return;
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: "smooth" });
  }, [messages]);

  function push(m: Msg) {
    setMessages((prev) => [...prev, m]);
  }

  async function send(text?: string) {
    const content = (text ?? input).trim();
    if (!content || busy) return;
    voiceCommittedRef.current = "";
    setInput("");
    setBusy(true);
    push({ role: "user", text: content });
    try {
      const { done } = await chat(content, threadId ?? undefined);
      setThreadId(done.thread_id);
      push({ role: "assistant", text: "", done, pendingAction: done.pending_action });
      if (done.demo_mode && done.provider === "demo") {
        // gentle, honest note — the demo planner is not an LLM
      }
      if (done.pending_action) {
        void speakHuman(`I'm ready to ${done.pending_action.summary}. Please approve or reject.`);
      } else if (done.spoken_reply) {
        // Short human spoken confirmation (full text is on screen).
        void speakHuman(done.spoken_reply);
      }
    } catch (e) {
      // Restore the draft so a failed send never loses the user's words.
      setInput(content);
      push({
        role: "system",
        text:
          e instanceof ApiError && e.status === 429
            ? "Rate limit exceeded — please wait a moment and try again."
            : e instanceof ApiError && e.status === 401
              ? "Session expired — please log in again."
              : e instanceof TypeError
                ? "Could not reach the Disha backend. Check the connection and retry — your message is restored above."
                : "The AI provider is unavailable right now. Nothing was faked — please retry.",
        error: true,
      });
    } finally {
      setBusy(false);
    }
  }

  function resolvePending(threadId: string, outcome: "approved" | "rejected") {
    // Lock the card permanently once decided: the same action must never
    // be approvable/rejectable twice from the same bubble. The card stays
    // visible in its locked state instead of disappearing.
    setMessages((prev) =>
      prev.map((m) => (m.done?.thread_id === threadId ? { ...m, pendingResolved: outcome } : m)),
    );
  }

  async function onApprove(threadIdToApprove: string) {
    if (busy) return;
    setBusy(true);
    try {
      const res = await approve(threadIdToApprove);
      resolvePending(threadIdToApprove, "approved");
      push({ role: "system", text: res.reply });
      loadFacts();
    } catch (e) {
      push({ role: "system", text: `Approval failed: ${e instanceof Error ? e.message : "unknown"}`, error: true });
    } finally {
      setBusy(false);
    }
  }

  async function onReject(threadIdToReject: string) {
    if (busy) return;
    setBusy(true);
    try {
      const res = await reject(threadIdToReject);
      resolvePending(threadIdToReject, "rejected");
      push({ role: "system", text: res.reply });
    } catch (e) {
      push({ role: "system", text: `Reject failed: ${e instanceof Error ? e.message : "unknown"}`, error: true });
    } finally {
      setBusy(false);
    }
  }

  async function onRemember() {
    const selection = rememberDraft.trim();
    if (!selection) return;
    try {
      await addFact(selection);
      push({ role: "system", text: `Remembered: “${selection}”` });
      setRememberDraft("");
      setShowRemember(false);
      loadFacts();
    } catch (e) {
      push({ role: "system", text: `Could not remember: ${e instanceof Error ? e.message : "unknown"}`, error: true });
    }
  }

  function handleMic() {
    // Barge-in: tapping the mic while Disha speaks stops playback and
    // starts listening. While listening, tapping stops (endpoint) and the
    // transcript in the input is ready to send. The user is never spoken
    // over: Disha only responds after this endpoint.
    if (voice.state === "speaking") {
      voice.stopSpeaking();
      voice.startListening();
    } else if (voice.state === "listening") {
      voice.stopListening();
    } else {
      voice.startListening();
    }
  }

  function onCandidateAction(index: number) {
    // Selection by list position is the backend's existing protocol
    // (supervisor + intake merge pick by number from the last list).
    void send(`option ${index + 1}`);
  }

  function onEditPending(summary: string) {
    setInput(`Correction: ${summary} — I want to change `);
    nearBottomRef.current = true;
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: "smooth" });
  }

  function renderFact(f: Fact) {
    const confirming = confirmDeleteId === f.id;
    return (
      <li key={f.id} className="flex items-start justify-between gap-2 text-xs text-slate-300 bg-slate-950 rounded-lg px-2.5 py-2 lift">
        <span>{f.text}</span>
        <button
          onClick={async () => {
            if (!confirming) {
              setConfirmDeleteId(f.id);
              return;
            }
            try {
              await deleteFact(f.id);
              setConfirmDeleteId(null);
              loadFacts();
            } catch (e) {
              push({ role: "system", text: `Could not delete: ${e instanceof Error ? e.message : "unknown"}`, error: true });
            }
          }}
          aria-label={confirming ? "Confirm delete this fact" : "Delete this fact"}
          className={`press shrink-0 flex items-center gap-1 p-1 rounded ${confirming ? "text-red-300 bg-red-500/20" : "text-slate-500 hover:text-red-400"}`}
        >
          <Trash2 size={12} />
          {confirming && <span className="text-[10px] font-semibold">Delete?</span>}
        </button>
      </li>
    );
  }

  return (
    <div className="grid lg:grid-cols-[1fr_360px] gap-6">
      <div className="flex flex-col h-[calc(100vh-176px)] min-h-[520px] glass rounded-2xl">
        <div className="flex items-center justify-between px-4 py-3 border-b border-slate-800/50 shrink-0">
          <div className="text-sm font-semibold flex items-center gap-2">
            Disha — chat
            <DemoBadge />
          </div>
          <div className="flex items-center gap-1">
            <button
              onClick={() => setShowRemember((v) => !v)}
              aria-expanded={showRemember}
              className="press flex items-center gap-2 text-xs px-3 py-2 min-h-[44px] rounded-lg border border-slate-700 text-slate-300 hover:border-disha-600/50 hover:text-slate-100"
              title="Save a fact to memory (explicit only)"
            >
              + Remember
            </button>
            <button
              onClick={() => setLangHi((v) => !v)}
              aria-label={langHi ? "Switch voice language to English" : "Switch voice language to Hindi"}
              title={langHi ? "Voice: Hindi" : "Voice: English"}
              className="press flex items-center gap-1 text-xs px-2.5 py-2 min-h-[44px] rounded-lg border border-slate-700 text-slate-300 hover:border-disha-600/50 hover:text-slate-100"
            >
              {langHi ? "हिंदी" : "EN"}
            </button>
            <button
              onClick={loadFacts}
              className="press flex items-center gap-2 text-xs px-3 py-2 min-h-[44px] rounded-lg border border-slate-700 text-slate-300 hover:border-disha-600/50 hover:text-slate-100"
              title="Refresh memory"
            >
              Memory ({facts.length})
            </button>
            <button
              onClick={voice.toggleMuted}
              className="press p-2.5 min-h-[44px] rounded-lg text-slate-400 hover:text-slate-200 hover:bg-white/5"
              title={voice.muted ? "Unmute voice replies" : "Mute voice replies"}
            >
              {voice.muted ? <VolumeX size={15} /> : <Volume2 size={15} />}
            </button>
          </div>
        </div>

        {showRemember && (
          <form
            className="flex items-center gap-2 px-3 py-2 border-b border-slate-800/50 shrink-0"
            onSubmit={(e) => { e.preventDefault(); void onRemember(); }}
          >
            <label className="sr-only" htmlFor="remember-fact">Fact to remember</label>
            <input
              id="remember-fact"
              value={rememberDraft}
              onChange={(e) => setRememberDraft(e.target.value)}
              placeholder="e.g. I prefer open body trucks"
              className="flex-1 min-h-[44px] bg-slate-950 border border-slate-700 rounded-xl px-3 py-2 text-sm focus:outline-none focus:border-disha-600/60"
              autoFocus
            />
            <button type="submit" disabled={!rememberDraft.trim()} className="press min-h-[44px] px-3 rounded-lg bg-disha-600 hover:bg-disha-500 text-white text-xs font-semibold disabled:opacity-40">
              Save
            </button>
            <button type="button" onClick={() => { setShowRemember(false); setRememberDraft(""); }} className="press min-h-[44px] px-3 rounded-lg border border-slate-700 text-slate-300 text-xs">
              Cancel
            </button>
          </form>
        )}

        <div
          ref={scrollRef}
          onScroll={() => {
            const el = scrollRef.current;
            if (!el) return;
            nearBottomRef.current = el.scrollHeight - el.scrollTop - el.clientHeight < 120;
          }}
          className="flex-1 overflow-y-auto px-4 py-4 space-y-4 scrollbar-hide"
          role="log"
          aria-live="polite"
          aria-label="Chat history"
        >
          {messages.length === 0 && (
            <div className="text-sm text-slate-400 space-y-3 pt-4 text-balance">
              <p>Hi — I'm Disha, your freight coordinator. Tap the mic and speak, or tap an example:</p>
              <div className="flex flex-wrap gap-2">
                {[
                  "Rourkela se Ranchi, 8 ton industrial goods, kal",
                  "Meri gaadi kal Ranchi se Kolkata jaa rahi hai, load milega?",
                  "Create a request: from Rourkela to Ranchi, 8 tonnes, tomorrow",
                  "Remember that I prefer open body trucks",
                ].map((ex) => (
                  <button
                    key={ex}
                    type="button"
                    onClick={() => void send(ex)}
                    disabled={busy}
                    className="press min-h-[44px] text-left text-xs text-slate-200 border border-slate-700 hover:border-disha-600/60 hover:bg-slate-900 rounded-full px-3.5 py-2 disabled:opacity-40"
                  >
                    {ex}
                  </button>
                ))}
              </div>
            </div>
          )}
          {messages.map((m, i) => (
            <MessageRow
              key={i}
              msg={m}
              onApprove={onApprove}
              onReject={onReject}
              onSpeak={(t) => void speakHuman(t)}
              busy={busy}
              isLatest={i === messages.length - 1}
              onCandidateAction={onCandidateAction}
              onQuickReply={(v) => void send(v)}
              onEditPending={onEditPending}
            />
          ))}
          {busy && (
            <div className="text-xs text-slate-500 flex items-center gap-2">
              <span className="w-2 h-2 rounded-full bg-disha-500 animate-pulse shadow-glow-amber" /> Disha is working…
            </div>
          )}
        </div>

        <div className="border-t border-slate-800/50 p-3 space-y-2 shrink-0">
          {voice.error && <div className="text-xs text-red-400">{voice.error}</div>}
          {voice.state === "listening" && (
            <div className="text-xs text-disha-500 flex items-center gap-2" role="status" aria-live="polite">
              <div className="flex items-center gap-1 h-5">
                {[0, 1, 2, 3, 4].map((i) => (
                  <div
                    key={i}
                    className="w-1.5 rounded-full bg-disha-500 animate-wave"
                    style={{ animationDelay: `${i * 0.08}s`, animationDuration: `${1 + i * 0.4}s` }}
                  />
                ))}
              </div>
              Listening… tap the mic when done. Disha will not interrupt you.
            </div>
          )}
          {voice.state === "speaking" && (
            <div className="text-xs text-emerald-400 flex items-center gap-2" role="status" aria-live="polite">
              <div className="flex items-center gap-1 h-5">
                {[0, 1, 2, 3, 4].map((i) => (
                  <div key={i} className="w-1.5 rounded-full bg-emerald-400 animate-wave" style={{ animationDelay: `${i * 0.08}s` }} />
                ))}
              </div>
              Speaking… tap the mic to interrupt and talk.
            </div>
          )}
          <div className="flex items-end gap-2">
            <button
              onClick={handleMic}
              disabled={!voice.supported}
              aria-label={
                voice.state === "speaking"
                  ? "Interrupt Disha and speak"
                  : voice.state === "listening"
                    ? "Stop listening"
                    : "Speak to Disha"
              }
              className={`press shrink-0 h-14 w-14 rounded-full flex items-center justify-center transition-all ${
                voice.state === "listening"
                  ? "bg-red-500/25 border-2 border-red-500/60 text-red-400 animate-pulse"
                  : voice.state === "speaking"
                    ? "bg-emerald-500/25 border-2 border-emerald-500/60 text-emerald-300"
                    : "bg-disha-600 hover:bg-disha-500 text-white shadow-glow-amber disabled:opacity-40"
              }`}
              title={voice.supported ? "Speak to Disha (browser speech)" : "Voice not supported in this browser — typing works"}
            >
              {voice.state === "listening" ? <MicOff size={22} /> : <Mic size={22} />}
            </button>
            <textarea
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  send();
                }
              }}
              rows={2}
              aria-label="Message Disha"
              placeholder={langHi ? "Boliye ya type kijiye… (Enter = bhejein)" : "Speak or type your freight request… (Enter to send)"}
              className="flex-1 bg-slate-950 border border-slate-700 rounded-xl px-3 py-2 text-sm resize-none focus:outline-none focus:border-disha-600/60"
            />
            {input.trim() && (
              <button
                onClick={() => send()}
                disabled={busy}
                aria-label="Send message"
                className="press shrink-0 h-12 w-12 rounded-full bg-disha-600 hover:bg-disha-500 text-white disabled:opacity-40 transition-colors shadow-glow-amber flex items-center justify-center"
              >
                <Send size={18} />
              </button>
            )}
          </div>
          <div className="text-[10px] text-slate-500">
            {voice.supported ? "Voice: utterance-based browser transcription (Chrome/Edge)." : "Voice not supported here — typing is the normal path."}
          </div>
        </div>
      </div>

      <aside className="hidden lg:block">
        <div className="glass rounded-2xl p-4 sticky top-20">
          <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-400 mb-3">My memory</h3>
          {facts.length === 0 ? (
            <div className="flex flex-col items-center gap-2 text-xs text-slate-500 pt-6">
              <svg className="h-10 text-slate-700" viewBox="0 0 32 32" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round">
                <path d="M16 2c-6 0-10 4-10 10s4 12 10 12 10-12 10-12-4-10-10-10Z" />
                <path d="M12 14q0 2 4 2t4-2" />
                <circle cx="13.5" cy="27" r="1.5" fill="currentColor" opacity="0.5" />
                <circle cx="16" cy="28" r="1.5" fill="currentColor" opacity="0.7" />
                <circle cx="18.5" cy="27" r="1.5" fill="currentColor" opacity="0.5" />
              </svg>
              <p>No facts saved. Say “remember that …” to add one.</p>
            </div>
          ) : (
            <ul className="space-y-2">
              {facts.map((f) => renderFact(f))}
            </ul>
          )}
        </div>
      </aside>

      <details className="lg:hidden glass rounded-2xl p-4">
        <summary className="text-xs font-semibold uppercase tracking-wide text-slate-400 cursor-pointer min-h-[44px] flex items-center">
          My memory ({facts.length})
        </summary>
        {facts.length === 0 ? (
          <p className="text-xs text-slate-500 pt-2">No facts saved. Say "remember that …" to add one.</p>
        ) : (
          <ul className="space-y-2 pt-2">{facts.map((f) => renderFact(f))}</ul>
        )}
      </details>
    </div>
  );
}

function MessageRow({
  msg,
  onApprove,
  onReject,
  onSpeak,
  busy,
  isLatest,
  onCandidateAction,
  onQuickReply,
  onEditPending,
}: {
  msg: Msg;
  onApprove: (tid: string) => void;
  onReject: (tid: string) => void;
  onSpeak: (text: string) => void;
  busy: boolean;
  isLatest?: boolean;
  onCandidateAction?: (index: number) => void;
  onQuickReply?: (value: string) => void;
  onEditPending?: (summary: string) => void;
}) {
  // No fake typewriter: the reply renders complete as soon as the stream
  // finishes (the backend chunks are transport only, honestly noted). The
  // old effect flashed full text, reset to empty, then retyped slowly.

  if (msg.role === "system") {
    return (
      <div className={`text-xs px-3 py-2 rounded-lg border ${
        msg.error
          ? "bg-red-500/10 border-red-500/30 text-red-300"
          : "bg-emerald-500/10 border-emerald-500/30 text-emerald-300"
      }`}>
        {msg.text}
      </div>
    );
  }

  if (msg.role === "user") {
    return (
      <div className="flex justify-end">
        <div className="max-w-[80%] glass border-disha-500/30 bg-disha-500/10 rounded-2xl rounded-br-md px-3.5 py-2.5 text-sm lift">
          {msg.text}
        </div>
      </div>
    );
  }

  const done = msg.done;
  const fullReply = done?.reply ?? msg.text;

  return (
    <div className="flex justify-start">
      <div className="max-w-[85%] space-y-2">
        <div className="glass rounded-2xl rounded-bl-md px-3.5 py-2.5 text-sm whitespace-pre-wrap break-words lift">
          {fullReply}
        </div>

        {done?.provider && (
          <div className="flex items-center gap-2 text-[10px] text-slate-500">
            <span>provider: {done.provider}</span>
            {done.demo_mode && <DemoBadge />}
            {done.spoken_reply && onSpeak && (
              <button
                type="button"
                onClick={() => onSpeak(done.spoken_reply as string)}
                aria-label="Play Disha's spoken reply"
                className="press flex items-center gap-1 min-h-[32px] px-2 rounded-md border border-slate-700 text-slate-400 hover:text-slate-200 hover:border-disha-600/50"
              >
                <Volume2 size={11} /> Play spoken reply
              </button>
            )}
          </div>
        )}

        {done?.agents_run && done.agents_run.length > 0 && (
          <div className="flex flex-wrap items-center gap-1 text-[10px] text-slate-500" aria-label="Agents that handled this">
            <span className="uppercase tracking-wide">Agents:</span>
            {done.agents_run.map((name, i) => (
              <span key={`${name}-${i}`} className="rounded-full border border-slate-700 bg-slate-900 px-2 py-0.5 font-mono">
                {name}
              </span>
            ))}
          </div>
        )}

        {done?.negotiation_advice && done.negotiation_advice.kind !== "unavailable" && (
          <div className="rounded-xl border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-xs text-amber-200">
            <span className="font-semibold">Price check: </span>
            {done.negotiation_advice.position === "above_shipper_budget" &&
              "Your price is above the shipper budget reference. "}
            {done.negotiation_advice.position === "above_your_budget" &&
              "This offer is above your budget reference. "}
            {done.negotiation_advice.suggestion?.suggested_price_inr != null && (
              <>Suggested counter: ₹{Number(done.negotiation_advice.suggestion.suggested_price_inr).toLocaleString("en-IN")}. </>
            )}
            Nothing is sent until you approve.
          </div>
        )}

        {done?.quote && done.quote.estimated_price_inr != null && (
          <div className="rounded-xl border border-sky-500/30 bg-sky-500/10 px-3 py-2 text-xs text-sky-200">
            <span className="font-semibold">
              DISHA estimate: ₹{Number(done.quote.estimated_price_inr).toLocaleString("en-IN")}
            </span>{" "}
            ({done.quote.label || "fixture-based indicative estimate"}
            {done.quote.price_classification ? `, ${done.quote.price_classification}` : ""}). This is
            DISHA's calculated estimate for the route and weight. Prices on transporter cards below are
            sellers' listed rates, not this estimate.
          </div>
        )}

        {done?.tracking?.found && (
          <div className="rounded-xl border border-slate-700 bg-slate-900/70 px-3 py-2 text-xs text-slate-300">
            <span className="font-semibold text-slate-100">{done.tracking.request_id}: {done.tracking.status}</span>
            {done.tracking.gps
              ? ` · Live GPS at ${done.tracking.gps.updated_at ?? "unknown time"}`
              : " · No live GPS shared right now (manual updates only)"}
            {done.tracking.last_milestone
              ? ` · Last update: ${done.tracking.last_milestone}${done.tracking.last_update_at ? ` at ${done.tracking.last_update_at}` : ""}`
              : " · No manual update recorded yet"}
          </div>
        )}

        {done?.candidates && done.candidates.length > 0 && (
          <div className="space-y-1.5">
            {done.candidates.map((c, idx) => (
              <CandidateCard
                key={c.id}
                c={c}
                actionLabel={done.search_mode === "find_load" ? "Offer on this load" : "Book this truck"}
                onAction={isLatest && onCandidateAction ? () => onCandidateAction(idx) : undefined}
              />
            ))}
          </div>
        )}

        {deriveQuickChips(done).length > 0 && onQuickReply && isLatest && (
          <div className="flex flex-wrap gap-1.5" role="group" aria-label="Quick replies">
            {deriveQuickChips(done).map((chip) => (
              <button
                key={chip.value}
                type="button"
                disabled={busy}
                onClick={() => onQuickReply(chip.value)}
                className="press min-h-[44px] px-3.5 rounded-full border border-disha-600/50 bg-disha-600/15 text-xs font-semibold text-disha-400 hover:bg-disha-600/25 disabled:opacity-40"
              >
                {chip.label}
              </button>
            ))}
          </div>
        )}

        {msg.pendingAction && (
          <ApprovalCard
            action={msg.pendingAction}
            busy={busy}
            disabled={!done?.thread_id}
            resolved={msg.pendingResolved ?? null}
            onApprove={() => done?.thread_id && onApprove(done.thread_id)}
            onReject={() => done?.thread_id && onReject(done.thread_id)}
            onEdit={onEditPending ? () => onEditPending(msg.pendingAction!.summary) : undefined}
            onSpeak={onSpeak}
          />
        )}

        {done?.status === "error" && !msg.pendingAction && (
          <div className="text-xs text-red-400">The operation could not be completed — nothing was written.</div>
        )}
      </div>
    </div>
  );
}

export function CandidateCard({
  c,
  actionLabel,
  onAction,
}: {
  c: Candidate;
  actionLabel?: string;
  onAction?: () => void;
}) {
  const extra = (c.extra ?? {}) as Record<string, any>;
  const matchPct = Math.round((c.total_score ?? 0) * 100);
  const top = matchPct >= 80;
  const weight = extra.weight_tonnes ?? extra.capacity_tonnes;
  const rate = extra.price_per_tonne;
  const total =
    extra.price_inr != null
      ? Number(extra.price_inr)
      : rate != null && weight != null
        ? Number(rate) * Number(weight)
        : null;
  const goods = extra.goods ?? extra.goods_description;
  const factorEntries = Object.entries(c.factors ?? {});
  const topFactor = factorEntries.length
    ? factorEntries.reduce((a, b) => ((b[1]?.score ?? 0) > (a[1]?.score ?? 0) ? b : a))
    : null;

  return (
    <div className={`group relative glass rounded-xl p-3 lift ${top ? "ring-2 ring-amber-500/50 shadow-glow-amber" : ""}`}>
      <div className="flex items-center justify-between gap-2">
        <div className="text-sm font-semibold text-slate-100">
          {c.origin_city} → {c.destination_city}
        </div>
        <div className="flex items-center gap-1.5 shrink-0">
          <span className="text-sm font-bold text-disha-500" aria-label={`Match ${matchPct} percent`}>
            {matchPct}%
          </span>
          {top && (
            <span className="chip border-amber-500/40 bg-amber-500/10 text-amber-400">
              Top match
            </span>
          )}
        </div>
      </div>

      <div className="flex flex-wrap gap-x-2 gap-y-0.5 text-xs text-slate-300 mt-1">
        {goods != null && goods !== "" && <span>{String(goods)}</span>}
        {weight != null && <span className="text-slate-400">· {weight}t</span>}
        {extra.vehicle_type != null && extra.vehicle_type !== "" && <span className="text-slate-400">· {String(extra.vehicle_type)}</span>}
        {extra.pickup_date != null && extra.pickup_date !== "" && <span className="text-slate-400">· pickup {String(extra.pickup_date)}</span>}
      </div>

      <div className="flex flex-wrap gap-x-3 gap-y-0.5 text-xs mt-1.5">
        {rate != null && (
          <span className="text-slate-400">
            Rate <span className="text-slate-200 font-medium">₹{Number(rate).toLocaleString("en-IN")}/t</span>
          </span>
        )}
        {total != null && (
          <span className="text-slate-400">
            Total{" "}
            <span className="text-disha-400 font-bold">
              ₹{Math.round(total).toLocaleString("en-IN")}
            </span>
          </span>
        )}
        {extra.budget_inr != null && rate == null && (
          <span className="text-slate-400">
            Budget <span className="text-slate-200 font-medium">₹{Number(extra.budget_inr).toLocaleString("en-IN")}</span>
          </span>
        )}
        {topFactor && (
          <span className="text-slate-500">
            Strongest: {topFactor[0]} {Math.round((topFactor[1]?.score ?? 0) * 100)}%
          </span>
        )}
      </div>

      {extra?.compatibility != null && (
        <div className="mt-2 flex items-center gap-1 text-[10px] text-emerald-400 font-mono">
          <span className="w-1.5 h-1.5 rounded-full bg-emerald-500" /> Compatibility {String(extra.compatibility)}
        </div>
      )}

      {factorEntries.length > 0 && (
        <div className="grid grid-cols-5 gap-1 mt-3">
          {factorEntries.map(([k, v]) => (
            <div key={k} className="text-center">
              <div className="w-full h-1 bg-slate-800 rounded-full overflow-hidden">
                <div
                  className="h-full bg-disha-500 origin-left transition-all duration-500 ease-out"
                  style={{ width: `${Math.round(((v?.score ?? 0) as number) * 100)}%` }}
                />
              </div>
              <div className="text-[9px] text-slate-500 mt-1">{k}</div>
            </div>
          ))}
        </div>
      )}

      {c.explanation && <div className="text-[10px] text-slate-500 mt-3 leading-snug">{c.explanation}</div>}
      <div className="font-mono text-[10px] text-slate-600 mt-1">{c.id}</div>

      {onAction && (
        <button
          type="button"
          onClick={onAction}
          className="press w-full min-h-[44px] mt-3 rounded-lg bg-disha-600 hover:bg-disha-500 text-white text-sm font-semibold shadow-glow-amber transition-colors"
        >
          {actionLabel ?? "Select this option"}
        </button>
      )}
    </div>
  );
}



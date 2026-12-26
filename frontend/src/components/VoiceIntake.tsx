import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, voiceStart, voiceTurn, voiceCommand, approve, reject, dishaSpeak, VoiceCommandResponse, VoiceLanguage, VoiceMode, VoiceResult, VoiceRole, VoiceStatus, VoiceTurnResponse } from "../lib/api";
import { useVoice } from "../hooks/useVoice";
import { useAudioRecorder } from "../hooks/useAudioRecorder";
import { useAudioLevel } from "../hooks/useAudioLevel";
import { DemoBadge } from "./DemoBadge";
import { ApprovalCard } from "./ui/ApprovalCard";
import { Mic, MicOff, Send, Volume2, VolumeX, Check, X, RotateCcw, Loader2, Truck, PackageSearch, HandCoins, CircleDot, HelpCircle, Bot } from "lucide-react";

const FIELD_LABELS: Record<string, string> = {
  goods: "What you're shipping",
  origin: "Pickup city",
  destination: "Delivery city",
  weight_tonnes: "Weight (tonnes)",
  pickup_date: "Pickup date",
  vehicle_type: "Vehicle type",
  budget_inr: "Budget (₹)",
};

const STATUS_TEXT: Record<VoiceStatus, string> = {
  collecting: "Collecting details",
  confirming: "Waiting for confirmation",
  done: "Done",
};

export function VoiceIntake() {
  const [role, setRole] = useState<VoiceRole>("shipper");
  const [mode, setMode] = useState<VoiceMode>("guided");
  const [language, setLanguage] = useState<VoiceLanguage>("en");
  const [session, setSession] = useState<VoiceTurnResponse | null>(null);
  const [typed, setTyped] = useState("");
  const [lastTranscript, setLastTranscript] = useState("");
  const [error, setError] = useState<string | null>(null);
  const busyRef = useRef(false);
  // Rendered mirror of busyRef: ref flips alone never re-render, so buttons
  // stayed visually enabled and no "thinking" state showed during calls.
  const [busy, setBusy] = useState(false);
  const setBusyBoth = (v: boolean) => {
    busyRef.current = v;
    setBusy(v);
  };
  // Session ref for the transcript callback: useVoice keeps calling the
  // first-render handleTranscript, whose closure saw session=null forever,
  // so browser-speech answers never advanced the guided session.
  const sessionRef = useRef<VoiceTurnResponse | null>(null);
  sessionRef.current = session;

  // Primary voice path: record audio → backend STT (Groq Whisper) → action.
  const recorder = useAudioRecorder();
  const [cmdResult, setCmdResult] = useState<VoiceCommandResponse | null>(null);
  const [cmdBusy, setCmdBusy] = useState(false);

  const handleTranscript = useCallback((text: string, isFinal?: boolean) => {
    if (isFinal) {
      setLastTranscript(text);
      void sendTurn(text);
    } else {
      // live interim: show what Disha hears right now
      setLastTranscript(text);
    }
  }, []);

  const voice = useVoice(handleTranscript);

  // Backend human voice (Sarvam/Gnani/Edge) with browser speech only as
  // the last-resort fallback, so guided replies do not sound robotic.
  async function speakHuman(text: string) {
    if (!text) return;
    const r = await dishaSpeak(text, language);
    if (r?.audio_b64) {
      voice.speakAudio(r.audio_b64, text, r.audio_format);
      return;
    }
    voice.speak(text);
  }
  const audioLevel = useAudioLevel(voice.state === "listening");

  async function sendAudioCommand(blob: Blob) {
    setCmdBusy(true);
    setError(null);
    try {
      const resp = await voiceCommand({ audioBlob: blob, role, language });
      setCmdResult(resp);
      if (resp.audio_b64) voice.speakAudio(resp.audio_b64, resp.spoken, resp.audio_format);
      else if (resp.spoken) voice.speak(resp.spoken);
    } catch (e) {
      setError(
        e instanceof ApiError && e.status === 429
          ? "Too many voice requests — wait a moment and retry."
          : "Voice command failed — please retry or type instead.",
      );
    } finally {
      setCmdBusy(false);
    }
  }

  async function toggleRecord() {
    setError(null);
    if (recorder.state === "recording") {
      const blob = await recorder.stop();
      if (!blob) return;
      if (sessionRef.current) {
        // Feed the server transcript INTO the guided session so the flow
        // actually advances (previously Record was a separate silo).
        try {
          const resp = await voiceCommand({ audioBlob: blob, role, language });
          const transcript = (resp.normalized_transcript || "").trim();
          if (transcript) {
            setLastTranscript(transcript);
            await sendTurn(transcript);
          } else {
            setCmdResult(resp);
            if (resp.spoken) voice.speak(resp.spoken);
          }
        } catch {
          setError("Voice command failed — please retry or type instead.");
        }
        return;
      }
      await sendAudioCommand(blob);
      return;
    }
    // Never run browser SR and the recorder at the same time.
    voice.stopListening();
    await recorder.start();
  }

  async function approveCmd(threadId: string) {
    setCmdBusy(true);
    try {
      const res = await approve(threadId);
      setCmdResult((prev) => (prev ? { ...prev, reply: res.reply, status: "ok", pending_action: null, approval_required: false } : prev));
      if (res.reply) void speakHuman(res.reply);
    } catch (e) {
      setError(e instanceof Error ? e.message : "approval failed");
    } finally {
      setCmdBusy(false);
    }
  }

  async function rejectCmd(threadId: string) {
    setCmdBusy(true);
    try {
      const res = await reject(threadId);
      setCmdResult((prev) => (prev ? { ...prev, reply: res.reply, status: "ok", pending_action: null, approval_required: false } : prev));
      if (res.reply) void speakHuman(res.reply);
    } catch (e) {
      setError(e instanceof Error ? e.message : "rejection failed");
    } finally {
      setCmdBusy(false);
    }
  }

  async function sendTurn(transcript = "", confirm = false) {
    const current = sessionRef.current;
    if (!current || busyRef.current) return;
    setBusyBoth(true);
    setError(null);
    try {
      const resp = await voiceTurn(current.session_id, transcript, confirm);
      applyResponse(resp);
    } catch (e) {
      setError(
        e instanceof ApiError && e.status === 404
          ? "Voice session expired — tap Start again."
          : e instanceof ApiError && e.status === 429
            ? "Too many voice requests — wait a moment and retry."
            : "Voice service unavailable — please retry.",
      );
    } finally {
      setBusyBoth(false);
    }
  }

  function applyResponse(resp: VoiceTurnResponse) {
    setSession(resp);
    if (resp.status === "done") {
      voice.setAutoRestart(false);
      voice.stopListening();
      if (resp.summary) void speakHuman(resp.summary);
    } else if (resp.status === "confirming") {
      if (resp.summary) void speakHuman(resp.summary);
    } else {
      if (resp.ask) void speakHuman(resp.ask);
    }
  }

  async function startNew() {
    setError(null);
    setLastTranscript("");
    if (busyRef.current) return;
    setBusyBoth(true);
    try {
      voice.setLang(language === "hi" ? "hi-IN" : language === "od" ? "or-IN" : "en-IN");
      const resp = await voiceStart(role, mode, language);
      // hands-free loop: after Disha speaks, listening resumes by itself
      voice.setAutoRestart(true);
      setSession(resp);
      if (resp.ask) void speakHuman(resp.ask);
    } catch (e) {
      setError(e instanceof ApiError && e.status === 429 ? "Too many voice requests — wait a moment." : "Could not start voice session — please retry.");
    } finally {
      setBusyBoth(false);
    }
  }

  function stopAll() {
    voice.setAutoRestart(false);
    voice.stopListening();
    voice.stopSpeaking();
  }

  function reset() {
    stopAll();
    setSession(null);
    setLastTranscript("");
    setError(null);
  }

  useEffect(() => () => stopAll(), []);

  const filledEntries = Object.entries(session?.filled ?? {});

  return (
    <div className="max-w-2xl mx-auto space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-lg font-bold text-slate-100 flex items-center gap-2">
            <span className="w-7 h-7 rounded-lg bg-disha-600/25 border border-disha-600/50 flex items-center justify-center">
              <Mic size={14} className="text-disha-400" />
            </span>
            Voice Mode
          </h2>
          <p className="text-xs text-slate-400 mt-0.5">Speak your shipment or load — Disha writes the request for you.</p>
        </div>
        <DemoBadge />
      </div>

      {!session && (
        <div className="bg-slate-900/60 border border-slate-800 rounded-2xl p-5 space-y-5">
          <div>
            <div className="text-xs font-semibold uppercase tracking-wide text-slate-500 mb-2">I am a</div>
            <div className="grid grid-cols-2 gap-2">
              {(["shipper", "trucker"] as VoiceRole[]).map((r) => (
                <button
                  key={r}
                  onClick={() => setRole(r)}
                  className={`flex items-center justify-center gap-2 px-4 py-2.5 rounded-xl text-sm font-medium border transition-all ${
                    role === r
                      ? "bg-disha-600/25 text-disha-400 border-disha-600/50 shadow-glow-amber"
                      : "text-slate-400 border-slate-800 hover:text-slate-200 hover:bg-slate-800/60"
                  }`}
                >
                  {r === "shipper" ? <PackageSearch size={15} /> : <Truck size={15} />}
                  {r === "shipper" ? "Shipper" : "Trucker"}
                </button>
              ))}
            </div>
          </div>

          <div>
            <div className="text-xs font-semibold uppercase tracking-wide text-slate-500 mb-2">How should I take the details?</div>
            <div className="grid grid-cols-2 gap-2">
              {(["guided", "freeform"] as VoiceMode[]).map((m) => (
                <button
                  key={m}
                  onClick={() => setMode(m)}
                  className={`px-4 py-2.5 rounded-xl text-sm font-medium border transition-all text-left ${
                    mode === m
                      ? "bg-disha-600/25 text-disha-400 border-disha-600/50 shadow-glow-amber"
                      : "text-slate-400 border-slate-800 hover:text-slate-200 hover:bg-slate-800/60"
                  }`}
                >
                  <div className="font-semibold">{m === "guided" ? "Guided" : "Say-it-all"}</div>
                  <div className="text-[11px] text-slate-500 mt-0.5">
                    {m === "guided" ? "I ask one question at a time" : "Speak everything in one go"}
                  </div>
                </button>
              ))}
            </div>
          </div>

          <div>
            <div className="text-xs font-semibold uppercase tracking-wide text-slate-500 mb-2">Language</div>
            <div className="grid grid-cols-2 gap-2">
              {(["en", "hi", "od"] as VoiceLanguage[]).map((l) => (
                <button
                  key={l}
                  onClick={() => setLanguage(l)}
                  className={`px-4 py-2.5 rounded-xl text-sm font-medium border transition-all text-left ${
                    language === l
                      ? "bg-disha-600/25 text-disha-400 border-disha-600/50 shadow-glow-amber"
                      : "text-slate-400 border-slate-800 hover:text-slate-200 hover:bg-slate-800/60"
                  }`}
                >
                  {l === "en" ? "English" : l === "hi" ? "हिंदी / Hinglish" : "ଓଡ଼ିଆ / Odia"}
                </button>
              ))}
            </div>
          </div>

          <div className="bg-slate-950/40 border border-slate-800 rounded-2xl p-4 space-y-2">
            <div className="flex items-center gap-2 text-[10px] font-semibold uppercase tracking-wide text-slate-500 mb-1">
              <Bot size={12} className="text-disha-400" />
              <span>Say anything like</span>
            </div>
            <div className="grid grid-cols-2 gap-2 text-[11px] text-slate-400">
              <span>"Check my status"</span>
              <span>"Switch to trucker"</span>
              <span>"New shipment"</span>
              <span>"Find loads"</span>
              <span>"Place a bid"</span>
              <span>"Confirm booking"</span>
              <span>"Cancel / start over"</span>
            </div>
          </div>

          <button
            onClick={startNew}
            disabled={busy}
            className="press w-full flex items-center justify-center gap-2 bg-disha-600 hover:bg-disha-500 text-white font-semibold rounded-xl py-3 transition-colors disabled:opacity-50"
          >
            <Mic size={16} /> Start voice session
          </button>
          {error && <div className="text-xs text-red-400">{error}</div>}
        </div>
      )}

      {session && (
        <div className="bg-slate-900/60 border border-slate-800 rounded-2xl p-5 space-y-4">
          <div className="flex items-center justify-between">
            <span className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
              {role === "shipper" ? "Shipper" : "Trucker"} · {mode === "guided" ? "Guided" : "Say-it-all"} · {language === "hi" ? "हिंदी" : language === "od" ? "ଓଡ଼ିଆ" : "English"}
              {session.phase === "offer" && <span className="ml-2 text-disha-400">· offering</span>}
            </span>
            <div className="flex items-center gap-1.5">
              <button onClick={voice.toggleMuted} className="press p-2 rounded-lg text-slate-400 hover:text-slate-200 hover:bg-slate-800" title={voice.muted ? "Unmute Disha" : "Mute Disha"}>
                {voice.muted ? <VolumeX size={15} /> : <Volume2 size={15} />}
              </button>
              <button onClick={reset} className="press p-2 rounded-lg text-slate-400 hover:text-red-400 hover:bg-slate-800" title="End session">
                <RotateCcw size={15} />
              </button>
            </div>
          </div>

          {/* status + mic */}
          <div className="flex flex-col items-center py-3">
            <div className="flex items-center gap-2 text-xs text-slate-400">
              {voice.state === "speaking" && <Loader2 size={13} className="animate-spin text-disha-400" />}
              <span className="font-medium text-slate-300">{STATUS_TEXT[session.status]}</span>
              {busy && <span className="text-slate-500">· thinking…</span>}
            </div>

            <button
              onClick={() => {
                if (session.status === "done") return;
                if (voice.state === "listening") {
                  voice.setAutoRestart(false);
                  voice.stopListening();
                } else {
                  voice.setAutoRestart(true);
                  voice.startListening();
                }
              }}
              disabled={session.status === "done" || !voice.supported}
              className={`mt-4 w-16 h-16 rounded-full flex items-center justify-center border transition-all ${
                voice.state === "listening"
                  ? "bg-red-500/20 border-red-500/60 text-red-400 animate-pulse shadow-glow-amber"
                  : "bg-disha-600/25 border-disha-600/50 text-disha-400 hover:bg-disha-600/40"
              } ${session.status === "done" ? "opacity-40" : ""}`}
              title={voice.supported ? "Tap to talk" : "Voice not supported in this browser — type below"}
            >
              {voice.state === "listening" ? <MicOff size={22} /> : <Mic size={22} />}
            </button>

            {voice.state === "listening" && (
              <div className="mt-3 flex items-center gap-2">
                <div className="flex items-center gap-1 h-6" aria-hidden>
                  {[0, 1, 2, 3, 4, 5, 6, 7].map((i) => (
                    <div
                      key={i}
                      className="w-1.5 rounded-full bg-red-400"
                      style={{
                        height: `${Math.max(8, audioLevel * 24 * (0.6 + (i % 3) * 0.2) + 4)}px`,
                        transition: "height 90ms linear",
                      }}
                    />
                  ))}
                </div>
                <span className="text-[11px] text-red-400">
                  {voice.interim ? `“${voice.interim}”` : "Listening… speak now"}
                </span>
              </div>
            )}
            {lastTranscript && <div className="mt-3 text-xs italic text-slate-500">“{lastTranscript}”</div>}
            {error && <div className="mt-2 text-xs text-red-400">{error}</div>}
            {voice.state !== "speaking" && (
              <div className="mt-3 flex items-center gap-2 px-2 py-1.5 rounded-lg bg-slate-800/50 border border-slate-700/50 text-[10px] text-slate-400">
                <HelpCircle size={12} className="shrink-0" />
                <span>Hands-free on — Disha listens after she speaks</span>
              </div>
            )}
          </div>

          {/* Disha's current question / summary */}
          <div className="rounded-xl bg-slate-950/60 border border-slate-800 px-4 py-3">
            <div className="text-[10px] font-semibold uppercase tracking-wide text-disha-500 mb-1">Disha says</div>
            <p className="text-sm text-slate-200">
              {session.status === "confirming"
                ? session.summary
                : session.status === "done"
                  ? session.summary
                  : (session.ask ?? "Listening…")}
            </p>
            {session.status === "done" && session.offer_prompt && (
              <div className="mt-2 flex items-start gap-1.5 text-[11px] text-disha-400/90">
                <HandCoins size={13} className="mt-0.5 shrink-0" />
                <span>{session.offer_prompt}</span>
              </div>
            )}
            {session.status === "collecting" && session.field && (
              <div className="mt-1.5 text-[11px] text-slate-500">
                Next field: <span className="text-slate-300">{FIELD_LABELS[session.field] ?? session.field}</span>
              </div>
            )}
            {session.phase === "offer" && session.status === "collecting" && (
              <div className="mt-1.5 text-[11px] text-slate-500">
                <span className="text-disha-400">Offer</span> on {String(session.filled?.["id"] ?? session.filled?.["request_id"] ?? "selected load")}
              </div>
            )}
            {session.status === "confirming" && (
              <div className="mt-3 flex gap-2">
                <button
                  onClick={() => void sendTurn("", true)}
                  disabled={busy}
                  className="press flex items-center gap-1.5 bg-disha-600 hover:bg-disha-500 text-white text-xs font-semibold rounded-lg px-3 py-2"
                >
                  <Check size={13} /> {session.phase === "offer" ? "Yes, send offer" : "Yes, post it"}
                </button>
                <button
                  onClick={() => void sendTurn("no")}
                  disabled={busy}
                  className="press flex items-center gap-1.5 border border-slate-700 text-slate-300 hover:bg-slate-800 text-xs font-semibold rounded-lg px-3 py-2"
                >
                  <X size={13} /> No, {session.phase === "offer" ? "cancel" : "start over"}
                </button>
              </div>
            )}
          </div>

          {/* filled fields */}
          {filledEntries.length > 0 && (
            <div>
              <div className="text-[10px] font-semibold uppercase tracking-wide text-slate-500 mb-1.5">
                Captured so far
              </div>
              <div className="flex flex-wrap gap-1.5">
                {filledEntries.map(([k, v]) => (
                  <span key={k} className="px-2.5 py-1 rounded-lg bg-slate-800/80 border border-slate-700 text-[11px] text-slate-300">
                    <span className="text-slate-500">{FIELD_LABELS[k] ?? k}: </span>
                    {typeof v === "object" && v !== null ? JSON.stringify(v) : String(v)}
                  </span>
                ))}
              </div>
            </div>
          )}

          {/* result */}
          {session.status === "done" && session.result && <VoiceResultCard result={session.result} />}

          {/* Server AI voice (primary STT) — record & send */}
          <div className="rounded-xl border border-slate-800 bg-slate-950/60 px-4 py-3 space-y-2">
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-wide text-slate-500">
                <CircleDot size={12} className="text-disha-500" />
                AI voice (server STT)
              </div>
              <button
                onClick={toggleRecord}
                disabled={cmdBusy}
                className={`press flex items-center gap-1.5 text-xs font-semibold rounded-lg px-3 py-2 min-h-[36px] transition-colors ${
                  recorder.state === "recording"
                    ? "bg-red-500/20 border border-red-500/50 text-red-400 animate-pulse"
                    : "bg-disha-600/25 border border-disha-600/40 text-disha-400 hover:bg-disha-600/40"
                } disabled:opacity-40`}
              >
                {cmdBusy ? (
                  <Loader2 size={13} className="animate-spin" />
                ) : recorder.state === "recording" ? (
                  <MicOff size={13} />
                ) : (
                  <Mic size={13} />
                )}
                {cmdBusy ? "Processing…" : recorder.state === "recording" ? "Stop & send" : "Record"}
              </button>
            </div>
            {recorder.state === "recording" && (
              <div className="text-[11px] text-red-400 animate-pulse">Recording… tap “Stop & send” when done.</div>
            )}
            {recorder.error && <div className="text-[11px] text-red-400">{recorder.error}</div>}
            {cmdResult && <VoiceCommandResultCard result={cmdResult} busy={cmdBusy} onApprove={approveCmd} onReject={rejectCmd} />}
          </div>

          {/* typed fallback (works even without mic) */}
          <form
            className="flex gap-2"
            onSubmit={(e) => {
              e.preventDefault();
              const t = typed.trim();
              if (!t) return;
              setTyped("");
              void sendTurn(t);
            }}
          >
            <input
              value={typed}
              onChange={(e) => setTyped(e.target.value)}
              placeholder={session.status === "confirming" ? "Say yes or no…" : "Type your answer instead…"}
              className="flex-1 bg-slate-950 border border-slate-800 rounded-xl px-3 py-2 text-sm text-slate-200 placeholder:text-slate-600 focus:outline-none focus:border-disha-600/60"
            />
            <button
              type="submit"
              disabled={busy || !typed.trim()}
              className="press p-2.5 rounded-xl bg-disha-600/25 border border-disha-600/50 text-disha-400 hover:bg-disha-600/40 disabled:opacity-40"
            >
              <Send size={15} />
            </button>
            {session.status === "done" && (
              <button
                type="button"
                onClick={reset}
                className="press px-3 py-2 rounded-xl border border-slate-800 text-xs text-slate-400 hover:text-slate-200"
              >
                New {role === "shipper" ? "shipment" : "search"}
              </button>
            )}
          </form>

          {!voice.supported && (
            <div className="text-[11px] text-amber-400/80">
              Your browser does not support speech recognition — typing answers works exactly the same.
            </div>
          )}
          {voice.error && <div className="text-[11px] text-red-400">{voice.error}</div>}
        </div>
      )}
    </div>
  );
}

function VoiceCommandResultCard({
  result,
  busy,
  onApprove,
  onReject,
}: {
  result: VoiceCommandResponse;
  busy: boolean;
  onApprove: (threadId: string) => void;
  onReject: (threadId: string) => void;
}) {
  return (
    <div className="space-y-2">
      <div className="rounded-xl border border-emerald-600/40 bg-emerald-950/30 px-4 py-3">
        <div className="text-xs font-semibold text-emerald-400 flex items-center gap-1.5">
          <Check size={13} /> Disha heard you
        </div>
        <div className="mt-1.5 text-sm text-slate-200">{result.reply}</div>
        <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-[10px] font-mono text-slate-500">
          <span>stt: {result.stt_provider}</span>
          <span>llm: {result.llm_provider}</span>
          <span>tts: {result.tts_provider}</span>
          {result.demo_mode && <DemoBadge />}
        </div>
        {result.audio_b64 && (
          <audio controls className="mt-2 w-full h-8" src={`data:${result.audio_format === "mp3" ? "audio/mpeg" : "audio/wav"};base64,${result.audio_b64}`} />
        )}
      </div>
      {result.approval_required && result.pending_action && result.thread_id && (
        <ApprovalCard
          action={result.pending_action}
          busy={busy}
          onApprove={() => onApprove(result.thread_id!)}
          onReject={() => onReject(result.thread_id!)}
        />
      )}
    </div>
  );
}

function VoiceResultCard({ result }: { result: VoiceResult }) {  if (result.type === "request_created" && result.request) {
    const r = result.request;
    return (
      <div className="rounded-xl border border-emerald-600/40 bg-emerald-950/30 px-4 py-3">
        <div className="text-xs font-semibold text-emerald-400 flex items-center gap-1.5">
          <Check size={13} /> Request posted
        </div>
        <div className="mt-1.5 text-sm text-slate-200">
          {r.origin_city} → {r.destination_city} · {r.goods || "goods"} · {r.weight_tonnes != null ? `${r.weight_tonnes} t` : "weight TBD"} · {r.pickup_date || "date TBD"}
        </div>
        <div className="text-[11px] text-slate-500 mt-1">ID {r.id} — visible in the Shipper Portal.</div>
      </div>
    );
  }

  if (result.type === "offer_created" && result.offer) {
    const o = result.offer;
    return (
      <div className="rounded-xl border border-emerald-600/40 bg-emerald-950/30 px-4 py-3">
        <div className="text-xs font-semibold text-emerald-400 flex items-center gap-1.5">
          <Check size={13} /> Offer sent
        </div>
        <div className="mt-1.5 text-sm text-slate-200">
          {String(o.request_id)}{o.price_inr != null ? ` · ₹${Number(o.price_inr).toLocaleString("en-IN")}` : ""}
        </div>
        <div className="text-[11px] text-slate-500 mt-1">ID {String(o.id)} — visible in the Trucker Portal.</div>
      </div>
    );
  }

  const candidates = result.candidates ?? [];
  return (
    <div className="space-y-1.5">
      <div className="text-xs font-semibold text-disha-400">
        {result.count ?? candidates.length} load{candidates.length === 1 ? "" : "s"} found on your route
      </div>
      {candidates.map((c) => (
        <div key={c.id} className="rounded-xl border border-slate-800 bg-slate-950/60 px-4 py-2.5">
          <div className="flex items-center justify-between gap-3">
            <span className="text-sm font-medium text-slate-200">
              {c.origin_city} → {c.destination_city}
            </span>
            <span className="text-[11px] font-semibold text-disha-400">{Math.round((c.total_score ?? 0) * 100)}% match</span>
          </div>
          <div className="text-[11px] text-slate-500 mt-0.5">
            {String(c.extra?.goods ?? "")} · {(c.extra?.weight_tonnes as number | undefined) != null ? `${String(c.extra?.weight_tonnes)} t` : ""} · {String(c.extra?.pickup_date ?? "")}
          </div>
        </div>
      ))}
      {candidates.length === 0 && (
        <div className="text-xs text-slate-500">No loads right now on this route — try another pair of cities.</div>
      )}
    </div>
  );
}

/** Main voice command UI panel with behavior analytics and command processing.
 *  Features voice button with Ctrl+Shift+V shortcut, recognized text display,
 *  success/error toast notifications, and last command display.
 */

import { useCallback, useEffect, useRef, useState } from "react";
import { useVoice } from "./useVoice";
import { useVoiceAI } from "./useVoiceAI";
import { VoiceCommandType } from "../types/voice-types";
import { cn } from "../lib/utils";
import {
  Mic,
  MicOff,
  Send,
  Volume2,
  VolumeX,
  Check,
  X,
  Loader2,
  AlertCircle,
  Clock,
  AlertTriangle,
} from "lucide-react";

const SHORTCUT_KEYS = ["Control", "Shift", "V"];

export function VoiceAICommandPanel() {
  const voice = useVoice();
  const voiceAI = useVoiceAI();

  const [lastTranscript, setLastTranscript] = useState("");
  const [cmdResult, setCmdResult] = useState<VoiceCommandResponse | null>(null);
  const [cmdBusy, setCmdBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [showPanel, setShowPanel] = useState(false);

  // Keyboard shortcut handler (Ctrl+Shift+V)
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      const keysMatch =
        SHORTCUT_KEYS.every((key) => e[key.toLowerCase() + "Key"]);

      if (keysMatch && e.key.toLowerCase() === "v" && !e.target?.isContentEditable) {
        e.preventDefault();
        toggleRecord();
      }
    };

    document.addEventListener("keydown", handleKeyDown);
    return () => document.removeEventListener("keydown", handleKeyDown);
  }, []);

  // Process voice command result
  useEffect(() => {
    if (cmdResult) {
      setError(null);
      // Auto-hide after 5 seconds
      const timer = setTimeout(() => setCmdResult(null), 5000);
      return () => clearTimeout(timer);
    }
  }, [cmdResult]);

  const toggleRecord = () => {
    if (voice.state === "listening") {
      voice.stopListening();
    } else {
      voice.startListening();
    }
  };

  const handleTranscript = useCallback(
    (text: string, isFinal: boolean) => {
      setLastTranscript(text);

      if (isFinal) {
        voiceAI.processCommand(text, "shipper", "en").catch((err) => {
          console.error("Voice command processing error:", err);
          setError(err.message || "Voice command failed");
        });
      }
    },
    [voiceAI]
  );

  // Sync voice state
  useEffect(() => {
    setLastTranscript(voice.interim ?? "");
  }, [voice.interim]);

  // Handle voice command result from useVoiceAI
  useEffect(() => {
    // The processCommand sets the lastCommand internally
    // We can read from voiceAI state if needed
  }, [voiceAI]);

  return (
    <div className="max-w-2xl mx-auto space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-lg font-bold text-slate-100 flex items-center gap-2">
            <Mic size={14} className="text-disha-400" />
            Voice AI
          </h2>
          <p className="text-xs text-slate-400 mt-0.5">
            Speak commands or type instead
          </p>
        </div>
        <DemoBadge />
      </div>

      {/* Voice button with shortcut info */}
      <div className="bg-slate-950/60 border border-slate-800 rounded-2xl p-4">
        <button
          onClick={toggleRecord}
          disabled={cmdBusy || !voice.supported}
          className={`press w-full flex items-center justify-center gap-2 bg-disha-600 hover:bg-disha-500 text-white font-semibold rounded-xl py-3 transition-colors disabled:opacity-50 ${voice.state === "listening" ? "animate-pulse" : ""}`}
          title={voice.supported ? "Tap to talk (Ctrl+Shift+V)" : "Voice not supported — type below"}
        >
          {voice.state === "listening"
            ? <MicOff size={13} /> {" Stop & send"}
            : <Mic size={13} /> {" Record"}}
          {cmdBusy ? (
            <Loader2 size={13} className="animate-spin" />
          ) : voice.state === "listening" && (
            <span className="text-xs text-slate-400">· listening</span>
          )}
        </button>
        {error && <div className="text-xs text-red-400 mt-1">{error}</div>}
        {showPanel && (
          <div className="mt-2 text-xs text-slate-500">Ctrl+Shift+V to trigger</div>
        )}
      </div>

      {/* Last command display */}
      {voiceAI.lastCommand && (
        <div className="bg-slate-950/60 border border-slate-800 rounded-2xl p-4 space-y-3">
          <div className="flex items-center gap-2">
            <Check size={13} className="text-emerald-400" />
            <span className="font-medium text-slate-200">Last command:</span>
            <span className="ml-auto text-[10px] text-slate-500">{voiceAI.lastCommand.reply}</span>
          </div>
          {voiceAI.lastCommand.success && (
            <div className="text-sm text-emerald-400">✓ Success</div>
          )}
          {!voiceAI.lastCommand.success && (
            <div className="text-sm text-red-400">✗ {voiceAI.lastCommand.reply}</div>
          )}
        </div>
      )}

      {/* Command types grid */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-2">
        {["epod_delivered", "epod_proof", "trip_complete", "participant_contact"].map(
          (type) => {
            const typeData: Record<VoiceCommandType, {
              label: string;
              icon: React.ReactElement;
            }> = {
              epod_delivered: { label: "EPOD Delivered", icon: <Check size={12} className="text-emerald-400" /> },
              epod_proof: { label: "Delivery Proof", icon: <PackageSearch size={12} className="text-disha-400" /> },
              trip_complete: { label: "Trip Complete", icon: <Loader2 size={12} className="text-disha-400" /> },
              participant_contact: { label: "Participant", icon: <User size={12} className="text-disha-400" /> },
            };

            const data = typeData[type as VoiceCommandType];
            const count = voiceAI.commandsByType[type as VoiceCommandType] || 0;

            return (
              <div
                key={type}
                className="bg-slate-950/60 border border-slate-800 rounded-xl p-2 text-center"
              >
                <div className="text-[10px] font-semibold uppercase tracking-wide text-slate-500 mb-1">
                  {data.label}
                </div>
                <div className="text-2xl font-bold text-slate-200">{count}</div>
                <data.icon />
              </div>
            );
          }
        )}
      </div>

      {/* Typed fallback */}
      <form
        className="flex gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          const t = lastTranscript.trim();
          if (!t) return;
          setLastTranscript("");
          voiceAI.processCommand(t, "shipper", "en").catch((err) => {
            setError(err.message || "Voice command failed");
          });
        }}
      >
        <input
          value={lastTranscript}
          onChange={(e) => setLastTranscript(e.target.value)}
          placeholder="Type your answer instead…"
          className="flex-1 bg-slate-950 border border-slate-800 rounded-xl px-3 py-2 text-sm text-slate-200 placeholder:text-slate-600 focus:outline-none focus:border-disha-600/60"
        />
        <button
          type="submit"
          disabled={!lastTranscript.trim() || cmdBusy}
          className="press p-2.5 rounded-xl bg-disha-600/25 border border-disha-600/50 text-disha-400 hover:bg-disha-600/40 disabled:opacity-40"
        >
          <Send size={15} />
        </button>
      </form>

      {!voice.supported && (
        <div className="text-[11px] text-amber-400/80">
          Your browser does not support speech recognition — typing answers works exactly the same.
        </div>
      )}
      {voice.error && <div className="text-[11px] text-red-400">{voice.error}</div>}
    </div>
  );
}

/** Demo badge shown in voice panels */
function DemoBadge() {
  return (
    <span
      className="absolute right-2 top-2 text-[10px] font-semibold uppercase tracking-wide text-disha-500 bg-disha-900/80 rounded px-2 py-0.5"
    >
      Demo
    </span>
  );
}
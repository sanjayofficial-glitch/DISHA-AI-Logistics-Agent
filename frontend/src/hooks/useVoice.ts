/** Browser-native voice: Web Speech API (Chrome/Edge). Utterance-based
 *  input — transcription appears in the input box before sending.
 *
 *  Hands-free mode: when `autoRestart` is enabled, Disha keeps the loop
 *  going on its own — after she finishes speaking, listening restarts
 *  automatically, and after your utterance is transcribed, it is sent
 *  and the next thing she says is awaited. */
import { useCallback, useEffect, useRef, useState } from "react";

type VoiceState = "idle" | "listening" | "transcribing" | "error" | "speaking";

interface VoiceApi {
  state: VoiceState;
  supported: boolean;
  startListening: () => void;
  stopListening: () => void;
  speak: (text: string) => void;
  speakAudio: (audioB64: string | null | undefined, fallbackText?: string, format?: string | null) => void;
  stopSpeaking: () => void;
  muted: boolean;
  toggleMuted: () => void;
  error: string | null;
  setAutoRestart: (on: boolean) => void;
  setLang: (lang: string) => void;
  interim: string;
}

const SpeechRecognitionImpl =
  (window as unknown as Record<string, any>).SpeechRecognition ??
  (window as unknown as Record<string, any>).webkitSpeechRecognition;

function transcriptTokens(text: string): string[] {
  return text
    .toLowerCase()
    .split(/[^\p{L}\p{N}]+/u)
    .filter(Boolean);
}

/** True when a transcript is mostly DISHA's own last utterance (mic echo). */
function isEchoOfLastSpoken(transcript: string, lastSpoken: string): boolean {
  const t = transcriptTokens(transcript);
  if (!lastSpoken || t.length < 3) return false;
  const spoken = new Set(transcriptTokens(lastSpoken));
  return t.filter((w) => spoken.has(w)).length / t.length >= 0.7;
}

export function useVoice(onTranscript: (text: string, isFinal?: boolean) => void, opts?: { lang?: string }): VoiceApi {
  const [state, setState] = useState<VoiceState>("idle");
  const [muted, setMuted] = useState(() => localStorage.getItem("disha_muted") === "1");
  const [error, setError] = useState<string | null>(null);
  const [interim, setInterim] = useState("");
  const recRef = useRef<any>(null);
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const onTranscriptRef = useRef(onTranscript);
  onTranscriptRef.current = onTranscript;
  const autoRestartRef = useRef(false);
  const langRef = useRef(opts?.lang ?? "en-IN");
  // Every auto-restart timer is tracked so stop/unmount can cancel them:
  // untracked timers restarted the mic after the user pressed stop or left.
  const timersRef = useRef<number[]>([]);
  const lastSpokenRef = useRef("");
  const clearRestartTimers = useCallback(() => {
    for (const t of timersRef.current) window.clearTimeout(t);
    timersRef.current = [];
  }, []);
  const scheduleRestart = useCallback((ms: number) => {
    const id = window.setTimeout(() => {
      timersRef.current = timersRef.current.filter((x) => x !== id);
      try {
        recRef.current?.start();
      } catch {
        /* already started */
      }
    }, ms);
    timersRef.current.push(id);
  }, []);

  const supported = typeof SpeechRecognitionImpl !== "undefined";

  useEffect(() => {
    if (!supported) return;
    const rec = new SpeechRecognitionImpl();
    rec.lang = langRef.current;
    rec.interimResults = true; // live transcription while speaking
    rec.continuous = false;
    rec.maxAlternatives = 1;
    rec.onstart = () => {
      setState("listening");
      setInterim("");
    };
    rec.onresult = (event: any) => {
      setState("transcribing");
      let interimText = "";
      let finalText = "";
      const results = Array.from(event.results) as any[];
      for (const r of results) {
        const t = r[0]?.transcript ?? "";
        if (r.isFinal) finalText += t;
        else interimText += t;
      }
      if (interimText && !isEchoOfLastSpoken(interimText, lastSpokenRef.current)) {
        setInterim(interimText);
        onTranscriptRef.current(interimText, false);
      }
      if (finalText) {
        setInterim("");
        const final = finalText.trim();
        // Echo guard: DISHA's own voice transcribed back must never be
        // delivered as user speech (that loop made her answer herself).
        if (final && isEchoOfLastSpoken(final, lastSpokenRef.current)) {
          setState("idle");
          return;
        }
        if (final) onTranscriptRef.current(final, true);
        if (autoRestartRef.current) {
          // keep the hands-free loop alive: listen again after a short pause
          scheduleRestart(400);
        } else {
          setState("idle");
        }
      }
    };
    rec.onerror = (event: any) => {
      const kind = String(event?.error ?? "unknown");
      // Permission/capture failures must never auto-restart: retrying every
      // 700ms spams the permission prompt forever ("ghost listening").
      const fatal = kind === "not-allowed" || kind === "audio-capture" || kind === "service-not-allowed";
      if (kind !== "no-speech" && kind !== "aborted") {
        setError(
          fatal
            ? "Microphone permission was denied. Allow mic access in the browser, or type instead."
            : `Voice error: ${kind}. Typing works as normal.`,
        );
        setState("error");
        setTimeout(() => setState("idle"), 1500);
      } else {
        setState("idle");
      }
      if (autoRestartRef.current && !fatal) {
        scheduleRestart(700);
      }
    };
    rec.onend = () => setState((s) => (s === "speaking" ? s : "idle"));
    recRef.current = rec;
    return () => {
      clearRestartTimers();
      try {
        rec.abort();
      } catch {
        /* noop */
      }
      recRef.current = null;
      try {
        window.speechSynthesis?.cancel();
      } catch {
        /* noop */
      }
      audioRef.current?.pause();
      audioRef.current = null;
    };
  }, [supported, scheduleRestart, clearRestartTimers]);

  const startListening = useCallback(() => {
    setError(null);
    clearRestartTimers();
    // Barge-in safety: starting recognition while TTS audio is still
    // playing makes Chrome abort the mic session ("aborted"). Stop any
    // current speech first, then start listening cleanly.
    try {
      window.speechSynthesis?.cancel();
    } catch {
      /* noop */
    }
    audioRef.current?.pause();
    audioRef.current = null;
    if (!recRef.current) return;
    try {
      recRef.current.start();
    } catch {
      /* already started */
    }
  }, [clearRestartTimers]);

  const stopListening = useCallback(() => {
    clearRestartTimers();
    try {
      recRef.current?.stop();
    } catch {
      /* noop */
    }
    setInterim("");
  }, [clearRestartTimers]);

  const speak = useCallback(
    (text: string) => {
      if (muted || !text || typeof window === "undefined" || !("speechSynthesis" in window)) return;
      lastSpokenRef.current = text;
      setState("speaking");
      window.speechSynthesis.cancel();
      const u = new SpeechSynthesisUtterance(text);
      u.lang = langRef.current;
      u.onend = () => {
        setState("idle");
        if (autoRestartRef.current) {
          scheduleRestart(350);
        }
      };
      u.onerror = () => {
        setState("idle");
        if (autoRestartRef.current) {
          scheduleRestart(350);
        }
      };
      window.speechSynthesis.speak(u);
    },
    [muted, scheduleRestart],
  );

  // Play server-synthesized audio (Sarvam/Gnani WAV base64 from the voice
  // pipeline) when present; fall back to browser speech with the text.
  const speakAudio = useCallback(
    (audioB64: string | null | undefined, fallbackText?: string, format?: string | null) => {
      if (muted) return;
      if (fallbackText) lastSpokenRef.current = fallbackText;
      const finish = () => {
        setState("idle");
        if (autoRestartRef.current) {
          scheduleRestart(350);
        }
      };
      if (!audioB64 || typeof window === "undefined") {
        if (fallbackText) speak(fallbackText);
        return;
      }
      try {
        window.speechSynthesis?.cancel();
        audioRef.current?.pause();
        const mime = format === "mp3" ? "audio/mpeg" : format === "ogg" || format === "opus" ? "audio/ogg" : "audio/wav";
        const audio = new Audio(`data:${mime};base64,${audioB64}`);
        audioRef.current = audio;
        setState("speaking");
        audio.onended = finish;
        audio.onerror = () => {
          if (fallbackText) speak(fallbackText);
          else finish();
        };
        audio.play().catch(() => {
          if (fallbackText) speak(fallbackText);
          else finish();
        });
      } catch {
        if (fallbackText) speak(fallbackText);
        else finish();
      }
    },
    [muted, speak, scheduleRestart],
  );

  const stopSpeaking = useCallback(() => {
    audioRef.current?.pause();
    audioRef.current = null;
    window.speechSynthesis?.cancel();
    setState("idle");
  }, []);

  const toggleMuted = useCallback(() => {
    setMuted((m) => {
      const next = !m;
      localStorage.setItem("disha_muted", next ? "1" : "0");
      if (next) window.speechSynthesis?.cancel();
      return next;
    });
  }, []);

  const setAutoRestart = useCallback((on: boolean) => {
    autoRestartRef.current = on;
  }, []);

  const setLang = useCallback((lang: string) => {
    langRef.current = lang;
    if (recRef.current) {
      try {
        recRef.current.lang = lang;
      } catch {
        /* noop */
      }
    }
  }, []);

  return { state, supported, startListening, stopListening, speak, speakAudio, stopSpeaking, muted, toggleMuted, error, setAutoRestart, setLang, interim };
}

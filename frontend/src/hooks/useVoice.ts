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
  speakAudio: (audioB64: string | null | undefined, fallbackText?: string) => void;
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
      if (interimText) {
        setInterim(interimText);
        onTranscriptRef.current(interimText, false);
      }
      if (finalText) {
        setInterim("");
        const final = finalText.trim();
        if (final) onTranscriptRef.current(final, true);
        if (autoRestartRef.current) {
          // keep the hands-free loop alive: listen again after a short pause
          window.setTimeout(() => {
            try {
              recRef.current?.start();
            } catch {
              /* noop */
            }
          }, 400);
        } else {
          setState("idle");
        }
      }
    };
    rec.onerror = (event: any) => {
      setError(`Voice error: ${event?.error ?? "unknown"}. Typing works as normal.`);
      setState("error");
      setTimeout(() => setState("idle"), 1500);
      if (autoRestartRef.current) {
        window.setTimeout(() => {
          try {
            recRef.current?.start();
          } catch {
            /* noop */
          }
        }, 700);
      }
    };
    rec.onend = () => setState((s) => (s === "speaking" ? s : "idle"));
    recRef.current = rec;
    return () => {
      try {
        rec.abort();
      } catch {
        /* noop */
      }
    };
  }, [supported]);

  const startListening = useCallback(() => {
    setError(null);
    if (!recRef.current) return;
    try {
      recRef.current.start();
    } catch {
      /* already started */
    }
  }, []);

  const stopListening = useCallback(() => {
    try {
      recRef.current?.stop();
    } catch {
      /* noop */
    }
    setInterim("");
  }, []);

  const speak = useCallback(
    (text: string) => {
      if (muted || !text || typeof window === "undefined" || !("speechSynthesis" in window)) return;
      setState("speaking");
      window.speechSynthesis.cancel();
      const u = new SpeechSynthesisUtterance(text);
      u.lang = langRef.current;
      u.onend = () => {
        setState("idle");
        if (autoRestartRef.current) {
          window.setTimeout(() => {
            try {
              recRef.current?.start();
            } catch {
              /* noop */
            }
          }, 350);
        }
      };
      u.onerror = () => {
        setState("idle");
        if (autoRestartRef.current) {
          window.setTimeout(() => {
            try {
              recRef.current?.start();
            } catch {
              /* noop */
            }
          }, 350);
        }
      };
      window.speechSynthesis.speak(u);
    },
    [muted],
  );

  // Play server-synthesized audio (Sarvam/Gnani WAV base64 from the voice
  // pipeline) when present; fall back to browser speech with the text.
  const speakAudio = useCallback(
    (audioB64: string | null | undefined, fallbackText?: string) => {
      if (muted) return;
      const finish = () => {
        setState("idle");
        if (autoRestartRef.current) {
          window.setTimeout(() => {
            try {
              recRef.current?.start();
            } catch {
              /* noop */
            }
          }, 350);
        }
      };
      if (!audioB64 || typeof window === "undefined") {
        if (fallbackText) speak(fallbackText);
        return;
      }
      try {
        window.speechSynthesis?.cancel();
        audioRef.current?.pause();
        const audio = new Audio(`data:audio/wav;base64,${audioB64}`);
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
    [muted, speak],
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

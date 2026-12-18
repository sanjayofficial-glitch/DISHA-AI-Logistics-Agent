import { useCallback, useEffect, useRef, useState } from "react";

type RecorderState = "idle" | "recording" | "error";

interface AudioRecorderApi {
  state: RecorderState;
  supported: boolean;
  start: () => Promise<void>;
  stop: () => Promise<Blob | null>;
  cancel: () => void;
  error: string | null;
}

/**
 * Browser-native audio recording (MediaRecorder → webm/opus).
 * Used to send real audio through the backend STT pipeline
 * (Groq Whisper primary). Falls back to text when unsupported.
 */
export function useAudioRecorder(): AudioRecorderApi {
  const [state, setState] = useState<RecorderState>("idle");
  const [error, setError] = useState<string | null>(null);
  const recRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const chunksRef = useRef<BlobPart[]>([]);
  const resolveRef = useRef<((blob: Blob | null) => void) | null>(null);
  const maxTimerRef = useRef<number | null>(null);

  // Pick a mime type this browser actually supports (forcing webm breaks
  // Safari, which records mp4). Empty string type = browser default.
  const pickMimeType = (): string | undefined => {
    const candidates = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4", "audio/ogg;codecs=opus", "audio/ogg"];
    for (const c of candidates) {
      try {
        if (typeof MediaRecorder !== "undefined" && MediaRecorder.isTypeSupported(c)) return c;
      } catch {
        /* try next */
      }
    }
    return undefined;
  };

  const supported =
    typeof navigator !== "undefined" &&
    typeof navigator.mediaDevices?.getUserMedia === "function" &&
    typeof MediaRecorder !== "undefined";

  const cleanup = useCallback(() => {
    if (maxTimerRef.current != null) {
      window.clearTimeout(maxTimerRef.current);
      maxTimerRef.current = null;
    }
    streamRef.current?.getTracks().forEach((t) => t.stop());
    streamRef.current = null;
    recRef.current = null;
    chunksRef.current = [];
  }, []);

  const cancel = useCallback(() => {
    // Resolve any pending stop() caller with null instead of hanging it.
    resolveRef.current?.(null);
    resolveRef.current = null;
    try {
      recRef.current?.stop();
    } catch {
      /* noop */
    }
    cleanup();
    setState("idle");
  }, [cleanup]);

  useEffect(() => () => cancel(), [cancel]);

  const start = useCallback(async () => {
    setError(null);
    if (!supported) return;
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      streamRef.current = stream;
      chunksRef.current = [];
      const mimeType = pickMimeType();
      const rec = mimeType ? new MediaRecorder(stream, { mimeType }) : new MediaRecorder(stream);
      rec.ondataavailable = (e) => {
        if (e.data.size > 0) chunksRef.current.push(e.data);
      };
      rec.onstop = () => {
        const blob = new Blob(chunksRef.current, { type: rec.mimeType || mimeType || "audio/webm" });
        cleanup();
        setState("idle");
        resolveRef.current?.(blob.size > 0 ? blob : null);
        resolveRef.current = null;
      };
      rec.onerror = () => {
        setError("Recording failed — try again or type your answer.");
        setState("error");
        resolveRef.current?.(null);
        resolveRef.current = null;
        cleanup();
      };
      recRef.current = rec;
      rec.start();
      setState("recording");
      // Hard duration cap (2 min): a forgotten mic must not upload forever.
      maxTimerRef.current = window.setTimeout(() => {
        if (recRef.current?.state === "recording") {
          recRef.current.stop();
        }
      }, 120000);
    } catch {
      setError("Microphone unavailable — type your answer instead.");
      setState("error");
    }
  }, [supported, cleanup]);

  const stop = useCallback(() => {
    if (recRef.current?.state === "recording") {
      return new Promise<Blob | null>((resolve) => {
        resolveRef.current = resolve;
        try {
          recRef.current?.stop();
        } catch {
          resolve(null);
        }
      });
    }
    return Promise.resolve(null);
  }, []);

  return { state, supported, start, stop, cancel, error };
}

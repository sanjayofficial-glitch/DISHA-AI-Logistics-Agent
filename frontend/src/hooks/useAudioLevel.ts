import { useEffect, useRef, useState } from "react";

/**
 * Live microphone level (0..1) for real waveform feedback while listening.
 * Uses Web Audio AnalyserNode; returns 0 when inactive/unsupported.
 */
export function useAudioLevel(active: boolean): number {
  const [level, setLevel] = useState(0);
  const rafRef = useRef<number | null>(null);
  const ctxRef = useRef<AudioContext | null>(null);
  const analyserRef = useRef<AnalyserNode | null>(null);
  const streamRef = useRef<MediaStream | null>(null);

  // Stop the mic tracks we opened: closing only the AudioContext left the
  // stream (and the browser mic indicator) running after listening ended.
  const releaseMic = () => {
    streamRef.current?.getTracks().forEach((t) => t.stop());
    streamRef.current = null;
    ctxRef.current?.close().catch(() => {});
    ctxRef.current = null;
    analyserRef.current = null;
  };

  useEffect(() => {
    if (!active) {
      if (rafRef.current != null) cancelAnimationFrame(rafRef.current);
      rafRef.current = null;
      releaseMic();
      setLevel(0);
      return;
    }

    let cancelled = false;
    (async () => {
      try {
        if (!ctxRef.current) {
          const ctx = new AudioContext();
          ctxRef.current = ctx;
          const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
          streamRef.current = stream;
          if (cancelled) {
            stream.getTracks().forEach((t) => t.stop());
            streamRef.current = null;
            return;
          }
          const src = ctx.createMediaStreamSource(stream);
          const analyser = ctx.createAnalyser();
          analyser.fftSize = 512;
          analyser.smoothingTimeConstant = 0.4;
          src.connect(analyser);
          analyserRef.current = analyser;
        }
        const analyser = analyserRef.current;
        if (!analyser || cancelled) return;
        const data = new Uint8Array(analyser.frequencyBinCount);
        const tick = () => {
          if (cancelled) return;
          analyser.getByteFrequencyData(data);
          let sum = 0;
          for (let i = 0; i < data.length; i++) sum += data[i];
          const avg = sum / data.length / 255; // 0..1
          setLevel(Math.min(1, avg * 2.2));
          rafRef.current = requestAnimationFrame(tick);
        };
        tick();
      } catch {
        setLevel(0);
      }
    })();

    return () => {
      cancelled = true;
      if (rafRef.current != null) cancelAnimationFrame(rafRef.current);
      rafRef.current = null;
      releaseMic();
    };
  }, [active]);

  return level;
}

# DISHA Voice Architecture — Provider Decision

**Date:** 2026-12-06 · **Decision:** Groq Whisper = primary STT; Gnani = premium optional; browser speech = universal fallback.

## Pipeline (end-to-end)

```
User speaks
  → [Frontend] MediaRecorder (webm/opus) — NEW, primary capture
      → POST /api/voice/command (multipart audio)
          → [Backend] transcribe_audio() STT waterfall:
              1. Groq Whisper (whisper-large-v3-turbo) — PRIMARY
              2. Gnani Prisma (if gnani_api_key + gnani_stt_url set)
              3. faster-whisper local (optional install)
          → normalize_freight_transcript() → extract_voice_intent()
              (LLM waterfall: Gemini → Groq → OpenRouter → Ollama → demo)
          → LangGraph: coordinate → (interrupt) → execute
          → synthesize_speech() TTS: Gnani Timbre (if configured) → browser speechSynthesis
  → [Frontend] reply rendered + spoken; approval card shown when needed
```

## Why Groq Whisper is primary

| Criterion | Groq Whisper | Gnani Prisma | faster-whisper local |
|---|---|---|---|
| Hinglish/Indian-English accuracy | Excellent (large-v3) | Good (Indian-focused) | OK (small model) |
| Cost | Free tier | Paid | Free |
| Setup | Existing key (already used for LLM) | Empty URL stubs + key | Extra pip install |
| Reliability | High, hosted | Depends on paid service | Slow on CPU |
| Latency | Fast | Medium | Slow |

Groq is already integrated (same key as the LLM fallback), has the best accuracy-per-cost, and requires zero new dependencies. Gnani remains the premium upgrade path for a fully Indian voice experience; browser speech remains the no-key fallback so the demo never breaks.

## What changed

- `disha-agent/app/voice.py` — `transcribe_audio()` reordered: Groq first (Tier 1), Gnani second, local third.
- `frontend/src/lib/api.ts` — new `voiceCommand()` client: multipart audio upload to `/api/voice/command` (or JSON transcript fallback).
- `frontend/src/hooks/useAudioRecorder.ts` — NEW: MediaRecorder hook (webm/opus), feature-detected.
- `frontend/src/components/VoiceIntake.tsx` — "AI voice (server STT)" record button in Voice Mode: record → stop → upload → render result with provider chain (`stt/llm/tts`) + shared ApprovalCard for human-in-the-loop writes.

## Provider labels (honesty)

Every response is stamped with the exact chain that ran: `stt_provider` (`groq_whisper` / `gnani_prisma` / `faster_whisper_local` / `browser_speech`), `llm_provider`, `tts_provider`, and `demo_mode`. The UI renders them; nothing is faked.

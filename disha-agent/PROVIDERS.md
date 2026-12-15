# LoadSaathi DISHA — Provider Configuration

## Supported Providers

### LLM Providers (chat / intent extraction)

| Provider | Env Var | Base URL | Model | Notes |
|----------|---------|----------|-------|-------|
| Gnani Evon | `GNANI_API_KEY` | `GNANI_BASE_URL` | `GNANI_MODEL` | OpenAI-compatible chat completions |
| Gemini | `GEMINI_API_KEY` | — | `GEMINI_MODEL` | — |
| Groq | `GROQ_API_KEY` | — | `GROQ_MODEL` | llama-3.3-70b-versatile |
| OpenRouter | `OPENROUTER_API_KEY` | `OPENROUTER_BASE_URL` | `OPENROUTER_MODEL` | meta-llama/llama-3.1-8b-instruct:free |
| Ollama | — | `OLLAMA_API_BASE` | `OLLAMA_MODEL` | Local, zero cost, localhost:11434 |
| Demo | — | — | — | Deterministic planner, always available |

### STT Providers (speech-to-text)

| Provider | Env Var | Base URL | Notes |
|----------|---------|----------|-------|
| Groq Whisper | `GROQ_API_KEY` | — | Primary STT, best Hinglish accuracy |
| Gnani Prisma | `GNANI_API_KEY` + `GNANI_STT_URL` | Configurable | Optional cloud STT |
| Sarvam STT | `SARVAM_API_KEY` + `SARVAM_STT_URL` | Configurable | Optional cloud STT |
| faster-whisper | — | — | Local, zero cost, optional install |

### TTS Providers (text-to-speech)

| Provider | Env Var | Base URL | Notes |
|----------|---------|----------|-------|
| Gnani Timbre | `GNANI_API_KEY` + `GNANI_TTS_URL` | Configurable | Optional cloud TTS |
| Sarvam TTS | `SARVAM_API_KEY` + `SARVAM_TTS_URL` | Configurable | Optional cloud TTS |
| Browser speechSynthesis | — | — | Terminal client-side fallback |

---

## Configurable Provider Selection

Set in `.env`:

```env
# Make Sarvam the primary STT provider
STT_PRIMARY_PROVIDER=sarvam_stt

# Make Sarvam the primary TTS provider
TTS_PRIMARY_PROVIDER=sarvam_tts
```

When unset, default chains are used:

**STT default:** Groq Whisper → Gnani Prisma → Sarvam STT → local faster-whisper  
**TTS default:** Gnani Timbre → Sarvam TTS → browser speechSynthesis

---

## Waterfall Behavior

- Every provider call is wrapped in try/except with timeouts (`PROVIDER_TIMEOUT_S`, default 20s)
- On any failure (timeout, connection error, HTTP 429), the system falls to the next provider
- Demo provider is the terminal fallback — always succeeds, labeled `"demo"`
- `llm_provider`, `stt_provider`, `tts_provider`, and `demo_mode` are stamped on every response
- `PROVIDER_RETRIES` (default 1) controls retry count per provider

---

## Usage Logging

Every response envelope includes:
- `llm_provider`: which LLM provider handled the request
- `stt_provider`: which STT provider transcribed audio
- `tts_provider`: which TTS provider synthesized audio
- `demo_mode`: true if no real provider was used
- `attempts`: list of providers tried (for debugging)

## .env Example

```env
# Sarvam AI (optional)
SARVAM_API_KEY=your_sarvam_key_here
SARVAM_STT_URL=https://api.sarvam.ai/speech-to-text
SARVAM_TTS_URL=https://api.sarvam.ai/text-to-speech

# Gnani AI (optional)
GNANI_API_KEY=your_gnani_key_here
GNANI_BASE_URL=https://api.gnani.ai/v1
GNANI_MODEL=evon
GNANI_STT_URL=https://api.vachana.ai/stt/v3
GNANI_TTS_URL=https://api.vachana.ai/api/v1/tts/inference

# Other LLM providers (optional)
GEMINI_API_KEY=your_gemini_key
GROQ_API_KEY=your_groq_key
OPENROUTER_API_KEY=your_openrouter_key

# Configurable provider selection
STT_PRIMARY_PROVIDER=sarvam_stt
TTS_PRIMARY_PROVIDER=sarvam_tts

# Supabase (optional — SQLite demo store when absent)
SUPABASE_URL=your_supabase_url
SUPABASE_ANON_KEY=your_anon_key

# Auth — Clerk→Supabase JWT contract
SUPABASE_JWT_SECRET=your_jwt_secret
CLERK_EXPECTED_ISSUER=your_clerk_issuer
CLERK_EXPECTED_AUDIENCE=your_clerk_audience

# CORS (comma-separated)
ALLOWED_ORIGINS=http://localhost:5173,http://localhost:4173,https://loadsaathi.in

# Limits
PROVIDER_TIMEOUT_S=20.0
PROVIDER_RETRIES=1
```

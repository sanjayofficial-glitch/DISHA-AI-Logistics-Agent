# DISHA — Deployment Prep (setup done, deployment NOT done)

Status: the codebase is prepared so that **you** only have to (1) paste API
keys locally, (2) tell me "deploy". Nothing has been deployed and no real
key has been connected by this setup. Demo mode works with zero keys.

## What is already set up

- LoadSaathi widget (visitor flow): Hindi/Hinglish first with EN toggle,
  time greeting, self introduction, public FAQ answers, sign-in guidance
  for truck/load requests, and resume-after-login of the visitor's request.
  Lives in the LoadSaathi repo: `supabase/src/components/assistant/`.
- DISHA backend security: raw JWT never enters graph state/checkpoints;
  production mode refuses to start without `SUPABASE_JWT_SECRET` and demo
  login stays disabled in production.
- Backend reply language: `hi` (Hinglish templates) or `en`, chosen by the
  client `lang` field or detected from the customer's message.
- Local CORS in `disha-agent/.env` already allows the LoadSaathi frontend
  dev origins (5173/8080). `.env.example` documents the production form.
- Docker image includes the route-distance fixture; `.dockerignore` keeps
  local DB files and secrets out of the image.
- Tests: backend suite covers the security guards, Hindi replies, chat
  approval gate, voice intake (en/hi), and the `/api/disha/*` widget API.
  LoadSaathi widget tests cover the public FAQ and greeting.

## Step 1 (you): connect API keys locally — all optional, all free tier

Edit **only** `disha-agent/.env` on this computer (never commit it; it is
gitignored). Copy the Clerk/Supabase values from your existing LoadSaathi
project settings — DISHA reuses the same login contract, no new account
needed for auth.

| Env var | Where to get it (free) | Needed for |
|---|---|---|
| `GEMINI_API_KEY` | Google AI Studio (free tier) | Real LLM replies instead of demo planner |
| `GROQ_API_KEY` | Groq console (free tier) | LLM fallback + Whisper speech-to-text |
| `OPENROUTER_API_KEY` | OpenRouter (free models) | Extra LLM fallback |
| `SARVAM_API_KEY` | Sarvam dashboard (signup credits) | Indian-language STT/TTS |
| `SUPABASE_URL`, `SUPABASE_ANON_KEY` | Your LoadSaathi Supabase project | Real marketplace data instead of SQLite demo |
| `SUPABASE_JWT_SECRET` | Same project, API settings (sensitive) | Verify Clerk->Supabase JWTs; required before production deploy |
| `CLERK_EXPECTED_ISSUER`, `CLERK_EXPECTED_AUDIENCE` | Your Clerk instance + Supabase JWT template | Strict token checks |

Leave a key empty to skip that provider. With every LLM key empty the
backend runs in labeled demo mode (deterministic planner, synthetic data)
and the widget's public Hindi FAQ still works with no backend at all.

Test locally after pasting (Windows, from `disha-agent/`):

```bash
.venv\Scripts\python -m uvicorn app.main:app --port 8000
# in another terminal:
curl http://127.0.0.1:8000/health
```

`/health` must show `"demo_mode": false` once a real LLM key verifies,
and `true` when all are empty. Tell me if any provider errors — I will
fix the wiring before deployment.

## Step 2 (later, on your word): deploy

Backend options (pick one when you say deploy):

1. **Render free web service** from `render.yaml` at the repo root
   (Docker, `disha-agent/Dockerfile`). Paste env vars in the dashboard.
   Free tier sleeps when idle; fine for a judge link.
2. **Cloud Run** `asia-south1`, min instances 0, memory 512Mi. Create a
   budget alert (e.g. Rs 100) before billing is enabled. SQLite data is
   ephemeral there (demo seed reloads on startup; conversations reset).

Then set on the host:

- `ENVIRONMENT=production`
- `SUPABASE_JWT_SECRET` (required, startup fails closed without it)
- `ALLOWED_ORIGINS=["https://loadsaathi.in"]` (exact frontend origin)
- Provider keys from Step 1, if you want real LLM/STT

LoadSaathi frontend (Vercel env):

- `VITE_DISHA_BACKEND_URL=https://<your-backend-url>`
- Add that backend origin to `connect-src` in the LoadSaathi
  `vercel.json` (check the existing CSP there first).
- Redeploy the frontend after changing the URL (Vite bakes env at build).

## Step 3: smoke checklist after deploy

1. `GET /health` returns 200, `demo_mode` as expected.
2. Open loadsaathi.in logged out, tap DISHA: Hindi greeting shows/speaks.
3. Ask "mujhe truck chahiye": sign-in guidance + buttons appear.
4. Create account / sign in with a test user.
5. DISHA resumes the truck request; search returns ranked trucks.
6. Approve creates exactly one pending row; reject creates none.
7. Voice intake in Chrome: speak Hindi, summary readback, "haan" confirm.
8. Mobile viewport: widget usable, Hindi toggle visible.

## Rollback

- Render/Cloud Run: redeploy the previous image revision.
- Vercel: promote the previous frontend deployment.
- Visitor public FAQ is client-side, so it keeps working even if the
  backend is down — only signed-in chat degrades.

## Honest limitations to know before judging

- SQLite demo store and in-memory rate limits/voice sessions reset on
  restart. Fine for a labeled synthetic demo; real launch needs the
  Supabase store + Postgres checkpointer (code paths exist, need live
  integration testing with your keys).
- Browser speech recognition (hi-IN) works in Chrome/Android; Safari
  needs the typed fallback, which is always visible.
- Demo planner answers are deterministic templates, not an LLM, until a
  free-tier key above is connected and verified live.

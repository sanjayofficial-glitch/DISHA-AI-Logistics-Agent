# DISHA Clerk Sign-In Recognition Fix — Implementation Plan

**Plan file:** `.kilo/plans/1797102872157-disha-clerk-signin-fix.md`
**Goal:** Make the DISHA backend recognize a real Clerk sign-in (verify Clerk-issued Supabase JWT) instead of only demo-mode tokens.
**Scope:** Backend `.env` + restart + frontend env + frontend auth header change. No source reorganization.
**Status:** Ready for implementation (source edits are required; this agent does not implement).

---

## Verified current state (from code inspection)

| Item | Actual | Source |
|---|---|---|
| Backend entry | `disha-agent/app/main:app` | `disha-agent/app/main.py:54` |
| Health endpoint | `GET /health` → `{"status":"ok", ...}` | `disha-agent/app/main.py:161` |
| Active backend `.env` | `disha-agent/.env` (NOT root `.env`) | `app/config.py:16` `env_file=".env"` relative to CWD |
| Root `.env` | Has `SUPABASE_JWT_SECRET` + `ALLOWED_ORIGINS` but **NOT read** by backend | root `.env:6,6` |
| `SUPABASE_JWT_SECRET` | **Commented out** in active `disha-agent/.env` | `disha-agent/.env:30` |
| `ALLOWED_ORIGINS` | `["http://localhost:5173","http://127.0.0.1:5173"]` (JSON list, no 5174, no loadsaathi.in) | `disha-agent/.env:39` |
| `CLERK_EXPECTED_ISSUER/AUDIENCE` | Empty | `disha-agent/.env:35-36` |
| `demo_login_enabled` | `True` when `supabase_jwt_secret is None` → demo login works, real Clerk JWTs fail (dev fallback secret) | `app/config.py:117-123` |
| Auth contract | HS256 Clerk→Supabase JWT, `role=authenticated`, `sub` = user id | `app/auth.py:59-87` |
| Frontend dir | `frontend/` (NOT `LOAD-SAATHI-APP-`) | repo root |
| Frontend dev port | `5173` (NOT `5174`) | `frontend/vite.config.ts:7` |
| Frontend API env var | `VITE_DISHA_API_URL` (default `http://127.0.0.1:8000`), NOT `VITE_DISHA_BACKEND_URL` | `frontend/src/lib/api.ts:4` |
| Frontend `.env` | `VITE_DISHA_API_URL=http://127.0.0.1:8000` (already set) | `frontend/.env:5` |
| Frontend token sent | `disha_demo_token` from localStorage via `/auth/demo-login`, NOT a Clerk JWT | `frontend/src/lib/api.ts:6,48-53` |
| `VITE_DISHA_UI` | Not referenced anywhere in frontend | grep found none |

**Key contradiction with the fix prompt:** The prompt says to edit `disha-agent/.env` as if it's missing, but it exists and is the active config; root `.env` already holds the secret/ALLOWED_ORIGINS but is ignored by the backend. The prompt says frontend port `5174` and var `VITE_DISHA_BACKEND_URL`, but code shows `5173` and `VITE_DISHA_API_URL`. Most importantly, the frontend currently sends a **demo token**, not a Clerk JWT — so even with the backend configured, Clerk sign-in won't be recognized until the frontend sends `session?.getToken({template:'supabase'})` as `Authorization: Bearer`.

---

## Decisions (resolved)

1. **Active config file is `disha-agent/.env`** — edit this, not root `.env`, because `app/config.py` reads `env_file=".env"` relative to the `disha-agent/` working directory.
2. **Backend must set `SUPABASE_JWT_SECRET`** to the Clerk Supabase JWT Template signing secret so `verify_token()` (auth.py:59) validates real Clerk JWTs against the same secret LoadSaathi uses.
3. **Set `CLERK_EXPECTED_ISSUER` and `CLERK_EXPECTED_AUDIENCE`** from the Clerk JWT Template to avoid accepting tokens from the wrong Clerk project (defense against Reason 5 in the prompt).
4. **`ALLOWED_ORIGINS` must include the frontend origin** `http://localhost:5173` (actual Vite port) — already in the JSON list; add `http://localhost:5174` and `https://loadsaathi.in` only if those origins are actually used. Keep JSON-list format (`["..."]`) to match `.env.example` and pydantic-settings list parsing.
5. **Frontend env var is `VITE_DISHA_API_URL`** — already correct in `frontend/.env`; no change needed unless deploying elsewhere.
6. **Frontend must switch from demo token to Clerk Supabase JWT** — the crux fix. Replace `disha_demo_token`/demo-login flow with Clerk's `session?.getToken({template:'supabase'})`, sent as `Authorization: Bearer` on every API call (api.ts:48-53).
7. **Once `SUPABASE_JWT_SECRET` is set, `demo_login_enabled` becomes False** — `/auth/demo-login` is disabled; the frontend must use real Clerk tokens or sign-in breaks. This is intentional and documented in config.py:120-123.

---

## Open questions (must be answered before/with implementation)

1. **Does the LoadSaathi frontend (separate repo, per audit report) already integrate Clerk `getToken({template:'supabase'})` and forward it to DISHA?** The DISHA `frontend/` here uses demo tokens. If the user wants Clerk sign-in on LoadSaathi's site, the LoadSaathi repo (`D:\Users\sanja\dyad-apps\LOAD-SAATHI-DISHA`) needs `dishaClient.ts` + `VITE_DISHA_BACKEND_URL` per the audit report — that's a separate repo out of scope for this plan unless confirmed. **Recommended:** scope this plan to DISHA's own `frontend/` and verify LoadSaathi separately.
2. **Which Clerk JWT Template issuer/audience values should be set?** User must copy from Clerk Dashboard → JWT Templates → Supabase (Issuer and Audience fields). Plan does not hardcode them.
3. **Is `https://loadsaathi.in` reachable from the local backend for CORS preflight?** Only add if the frontend actually serves from that domain in dev.

---

## Implementation tasks (ordered)

### Task 1 — Verify backend health before changes
- Open `http://localhost:8000/health`. Expect `{"status":"ok", ...}`.
- If unreachable, start backend: from `disha-agent/`, `.venv\Scripts\Activate.ps1` then `python -m uvicorn app.main:app --port 8000 --reload` (README: `.venv\Scripts\python -m uvicorn app.main:app --port 8000`).
- Record current `/health` response as baseline.

### Task 2 — Configure `disha-agent/.env`
Edit `C:\Users\sanja\DISHA-AI-Logistics-Agent\disha-agent\.env`:
- Uncomment/set `SUPABASE_JWT_SECRET=<Clerk Supabase signing secret>` (copy exactly, no spaces; starts with `n1_...`).
- Set `CLERK_EXPECTED_ISSUER=<issuer from Clerk JWT Template>`.
- Set `CLERK_EXPECTED_AUDIENCE=<audience from Clerk JWT Template>`.
- Keep `ALLOWED_ORIGINS` as a JSON list; ensure `http://localhost:5173` present (it is); add `http://localhost:5174` and `https://loadsaathi.in` only if used.
- Do NOT touch `SUPABASE_URL`/`SUPABASE_ANON_KEY` unless switching to live Supabase reads (out of scope).

### Task 3 — Restart DISHA backend
- Ctrl+C the running uvicorn, restart with `python -m uvicorn app.main:app --port 8000 --reload` from `disha-agent/`.
- Re-verify `http://localhost:8000/health` → `{"status":"ok"}`.
- Confirm `demo_login_enabled` is now False (demo login disabled) — expected once secret is set.

### Task 4 — Configure frontend `.env` (verify, likely no edit)
- Confirm `frontend/.env` has `VITE_DISHA_API_URL=http://127.0.0.1:8000` (already set).
- Confirm Vite dev port `5173` matches `ALLOWED_ORIGINS` (it does).
- No `VITE_DISHA_BACKEND_URL` or `VITE_DISHA_UI` needed — not used by code.

### Task 5 — Frontend: send Clerk Supabase JWT instead of demo token
Edit `frontend/src/lib/api.ts`:
- Replace `getToken()` (returns `disha_demo_token` from localStorage) with a function that obtains the Clerk Supabase JWT via Clerk's `session?.getToken({template:'supabase'})` (or the app's existing Clerk auth context).
- Keep the `Authorization: Bearer <token>` header and 401 → `clearSession()` behavior (api.ts:48-53, 343-346).
- Remove/replace the demo-login (`/auth/demo-login`) flow since it is now disabled.
- This requires Clerk SDK initialized in the frontend with the same Clerk project whose signing secret is in `disha-agent/.env`.

### Task 6 — End-to-end validation
- Hard refresh (Ctrl+F5) frontend at `http://localhost:5173`.
- Sign in with Clerk.
- Open DISHA chat, send `"test"` (and the sample: `"I want to post a load from Rourkela to Ranchi, 5 tonnes of steel, tomorrow morning"`).
- Expect: `200 OK` on `/chat`, not `401`; `/health` still `{"status":"ok"}`.
- If `401`, open F12 → Console, paste red error messages; most likely cause is `SUPABASE_JWT_SECRET` mismatch or issuer/audience mismatch.

### Task 7 — Rollback / fallback
- If Clerk integration is not ready, revert `disha-agent/.env` `SUPABASE_JWT_SECRET` to commented-out to restore demo mode (`demo_login_enabled=True`), restart backend, and frontend resumes using `disha_demo_token`.
- Document which env values were changed for audit.

---

## Validation checklist

- [ ] `GET /health` returns `{"status":"ok"}` before and after restart.
- [ ] `SUPABASE_JWT_SECRET` is uncommented and non-empty in `disha-agent/.env`.
- [ ] `CLERK_EXPECTED_ISSUER`/`CLERK_EXPECTED_AUDIENCE` match Clerk JWT Template.
- [ ] `ALLOWED_ORIGINS` includes `http://localhost:5173`.
- [ ] Frontend `VITE_DISHA_API_URL=http://127.0.0.1:8000`.
- [ ] Frontend sends Clerk Supabase JWT (not `disha_demo_token`) as `Authorization: Bearer`.
- [ ] `POST /chat` returns `200` with ndjson stream after Clerk sign-in (not `401`).
- [ ] `/auth/demo-login` returns `403` (confirming secret is active).

---

## Notes

- Root `.env` already contains `SUPABASE_JWT_SECRET` and `ALLOWED_ORIGINS` but is **not** the file `app/config.py` reads; do not rely on it. Edit `disha-agent/.env`.
- `.env` is gitignored; never commit real Clerk signing secrets.
- `demo_login_enabled=False` after setting the secret — demo login is intentionally disabled; do not re-enable in production.
- LoadSaathi repo integration (`dishaClient.ts`, `vercel.json` CORS, separate Clerk project alignment) is tracked in `LOADSAATHI_DISHA_AUDIT_REPORT.md` section E/I and is out of scope for this plan unless the user confirms LoadSaathi is the target frontend.

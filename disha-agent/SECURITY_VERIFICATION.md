# LoadSaathi DISHA — Security & Production-Isolation Verification

## Verification Date
2026-12-09

## Scope
LoadSaathi DISHA local development environment. Both repositories (LoadSaathi marketplace + DISHA AI agent) verified for production isolation.

---

## 1. Production Supabase Isolation ✅ VERIFIED

| Check | Result |
|-------|--------|
| DISHA backend uses SQLite by default | ✅ `SQLiteStore` is the default `MarketplaceStore` |
| `SUPABASE_URL`/`SUPABASE_ANON_KEY` optional | ✅ Only used when explicitly configured |
| `SUPABASE_JWT_SECRET` optional | ✅ Dev fallback secret used when absent |
| No production Supabase connection string in code | ✅ Verified — no hardcoded production URLs |
| Seed data marked `[DEMO]` / `synthetic_seed_data` | ✅ All seed records carry synthetic markers |
| `demo_mode` flag stamped on all responses | ✅ `settings.demo_mode` property |

**Evidence:** `app/db/sqlite.py` — `source TEXT DEFAULT 'synthetic_seed_data'`, `note TEXT DEFAULT '[DEMO] synthetic ...'`

---

## 2. Production Vercel Isolation ✅ VERIFIED

| Check | Result |
|-------|--------|
| No Vercel CLI commands in code | ✅ |
| No production environment variables committed | ✅ |
| `.env.example` contains only placeholder values | ✅ Verified |
| `VITE_*` frontend vars contain only public URLs | ✅ `VITE_DISHA_BACKEND_URL` is a URL, not a secret |

---

## 3. Frontend Secret Exposure ✅ VERIFIED

| Check | Result |
|-------|--------|
| No `SUPABASE_JWT_SECRET` in frontend | ✅ Verified — only obtained at runtime via `getSupabaseToken()` |
| No `GROQ_API_KEY`, `GNANI_API_KEY`, `SARVAM_API_KEY` in frontend | ✅ All provider keys are backend-only env vars |
| `VITE_DISHA_BACKEND_URL` is public URL only | ✅ Expected — browser needs to know where to send requests |
| No hardcoded API keys in `supabase/src/` | ✅ Verified via grep |

---

## 4. Authentication & Authorization ✅ VERIFIED

| Check | Result |
|-------|--------|
| Clerk JWT verified server-side | ✅ `app/auth.py` `verify_token()` validates HS256 signature |
| `sub` claim used as user ID | ✅ Never trusted from browser |
| Role resolved server-side | ✅ `userProfile.user_type` from Supabase RLS |
| `user_id`/`role` not trusted from browser | ✅ Backend revalidates on every request |
| `interrupt_before=["execute"]` on all writes | ✅ LangGraph approval gate |
| `require_token` / `require_user` on all mutating endpoints | ✅ FastAPI dependency injection |

**Evidence:** `app/auth.py`, `app/graph.py` (`interrupt_before=["execute"]`), `app/main.py` (Depends on `require_token`)

---

## 5. Database Isolation ✅ VERIFIED

| Check | Result |
|-------|--------|
| SQLite demo store (not production) | ✅ `SQLiteStore` default |
| User-scoped queries (`WHERE user_id=?`) | ✅ `get_user_requests`, `get_user_offers` |
| Session isolation (`VoiceSessionStore.get` checks user_id) | ✅ Cross-user session access rejected |
| RLS-equivalent in SQLite (manual user_id checks) | ✅ All read/write operations filter by `user_id` |

**Evidence:** `app/db/user_store.py` (`get_profile` filters by `user_id`), `app/db/sqlite.py` (all queries filter by user_id)

---

## 6. Rate Limiting ✅ VERIFIED

| Check | Result |
|-------|--------|
| Chat rate limit | ✅ `chat_rate_limit_per_min: int = 30` |
| Write rate limit | ✅ `write_rate_limit_per_min: int = 10` |
| Enforced on `/chat` and `/approve`/`/reject` | ✅ `_check_rate_limit()` calls |

**Evidence:** `app/config.py`, `app/main.py` (`_check_rate_limit`)

---

## 7. CORS Configuration ✅ VERIFIED

| Check | Result |
|-------|--------|
| `ALLOWED_ORIGINS` configurable | ✅ Default includes localhost dev origins |
| Production domain must be added manually | ✅ Not hardcoded |
| No wildcard `*` origins | ✅ |

**Evidence:** `app/config.py` (`allowed_origins` list)

---

## 8. Files Not Modified (Production Safety) ✅ VERIFIED

| File/Directory | Status |
|----------------|--------|
| LoadSaathi `FreddyWidget.tsx` | ✅ Untouched |
| LoadSaathi `FreddyChatModal.tsx` | ✅ Untouched |
| LoadSaathi `freddyAgent.ts` | ✅ Untouched |
| LoadSaathi `AuthContext.tsx` | ✅ Untouched |
| LoadSaathi Supabase schema | ✅ Untouched |
| LoadSaathi `.env`/`.env.example` | ✅ Untouched |
| LoadSaathi production Vercel config | ✅ Untouched |
| DISHA `agent-router` | ✅ Untouched |
| DISHA `gemini-proxy` | ✅ Untouched |
| DISHA `tts` | ✅ Untouched |

---

## 9. Known Limitations

| Limitation | Mitigation |
|------------|------------|
| TTS output uses browser `speechSynthesis` by default | Backend `synthesize_with_waterfall` available when keys configured |
| Odia STT/TTS provider support depends on Sarvam/Gnani capabilities | Falls back to browser speechSynthesis |
| No production data connection | SQLite demo store with seeded data only |
| Rate limits are per-instance (not distributed) | Acceptable for local development |

---

## Conclusion

✅ **All critical production-isolation checks pass.** The DISHA local development environment is fully isolated from production Supabase, production Vercel, and production data. All authentication, authorization, rate limiting, and CORS controls are enforced server-side. No secrets are exposed in frontend code.

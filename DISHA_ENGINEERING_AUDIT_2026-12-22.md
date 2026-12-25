# DISHA Engineering Audit — 2026-12-22

Branch: `feature/disha-langgraph` at `0d01e03`, 4 commits ahead of its base.
Audit scope: `disha-agent/` (FastAPI + LangGraph backend) and `frontend/` (Vite + React standalone app).
All conclusions below come from reading this repository, running its tests, and running its typecheck/build.
Nothing was deployed, migrated, committed or pushed.

---

## 1. Executive verdict

DISHA is a working single-coordinator logistics assistant with a real, tested backend.
It is **not** what the README implies in three places:

1. **Not multi-agent.** `app/graph.py` wires one LangGraph state machine whose nodes run in sequence under a single coordinator. There are lifecycle nodes (`nodes/lifecycle.py`, `nodes/shipper.py`, `nodes/trucker.py`, `nodes/orchestration.py`) but no independent specialists, no routing between competing agents, and no agent-to-agent messages. Calling it "multi-agent" overstates the design.
2. **Not connected to LoadSaathi.** The LoadSaathi repository and its API/widget code are not on this machine. Every Supabase URL, table shape and RLS rule used by `app/db/supabase.py` is inferred, not verified against the live schema.
3. **Live mode was unproven before this audit, and partly mislabeled.** A keyless run serves synthetic SQLite rows yet the tracking endpoint reported `"source": "live"`. That is fixed (see §4), but the live path itself is still unexercised.

What does work, and is covered by tests: conversation orchestration, onboarding with role capture, shipper load posting and trucker offer flows behind explicit human approval, role enforcement at the write boundary, shipment tracking reads, and voice intake with deterministic parsing fallbacks.

Status summary: **demo-ready on the SQLite path; not staging-ready until the config checklist in §5 is satisfied and the live Supabase path is exercised.**

---

## 2. Scope and method

| Area | How it was checked |
| --- | --- |
| Backend logic | Read `app/**`; ran `cd disha-agent && python -m pytest -q -p no:cacheprovider` (baseline and after every change) |
| Frontend | Read `src/lib/api.ts`, `src/hooks/useVoice.ts`, `src/components/VoiceIntake.tsx`; ran `npm run typecheck` and `npm run build` |
| Config/secrets | Read `.env` **key names only** — no values are reproduced in this report |
| Deployment | Read `render.yaml`; no deployment was performed or verified |
| External services | Supabase, Clerk, LLM/STT/TTS vendors, LoadSaathi — **not reachable or not credentialed here**, so their live behaviour is unverified |

Baseline before any edit: `206 passed, 1 skipped`.
After this audit's edits: `218 passed, 1 skipped` (2 warnings, both from third-party libs).

---

## 3. Feature matrix

**Implemented and tested (pytest)**

- Coordinator graph: intent → gather → compose → approval → commit (`app/graph.py`, `app/nodes/*`)
- Onboarding: role capture, profile completion, per-user isolation
- Shipper load posting, trucker trip posting, offer creation — all staged as `pending_action` and committed only after approval
- Role enforcement at the tool boundary: shipper-only actions reject truckers and vice versa, using the stored onboarding profile (or trusted `profiles.user_type` in Supabase mode)
- Offer accept (shipper, ownership-checked) and offer reject (shipper, new in this audit)
- Shipment tracking reads with role-based visibility; owner ids stripped from responses
- Rate limiting, message size caps, JWT verification (signature, issuer, audience, expiry)
- Provider waterfall with retries/timeouts and an explicitly stamped demo fallback

**Implemented, not live-tested**

- Supabase store (`app/db/supabase.py`) — every method, including the new required-field validation
- Clerk-authenticated requests against a real backend
- Voice STT/TTS against Sarvam/Gnani/Groq in the live configuration (the parsing, gating and fallbacks are tested; the audio round-trip is not)
- Render deployment (`render.yaml` is marked "PREP ONLY, not deployed" and is unverified)

**Demo/mock by design**

- `app/providers/demo.py` — deterministic intent parsing when no LLM key is present; every response is stamped `demo_mode: true`
- `app/seed/` — synthetic trips, shipments, offers, onboarding profiles; every row carries `source='synthetic_seed_data'`
- `app/providers/distance.py` — local fixture distances, labelled `source="local_fixture"`

**Incomplete**

- `trucker_update_milestone` (node) writes without an approval step and is not wired into the graph; it is only reachable through the node or the REST endpoint
- KYC / driving-licence verification: absent. Nothing in this codebase checks a transporter's documents
- LoadSaathi widget integration: no widget code exists here

**Blocked (cannot be verified from this machine)**

- Live Supabase schema, RLS policies, and whether the inferred column names match
- Clerk issuer/audience values for the deployed instance
- Provider API keys for LLM, STT, TTS
- The LoadSaathi frontend that would embed DISHA

---

## 4. Defects found and fixed

All changes are uncommitted working-tree edits in `disha-agent/`.

1. **Invented cargo weight.** `nodes/orchestration.py` and `nodes/shipper.py` defaulted a missing weight to `1.0` tonnes and staged a write on it. A shipper saying "Rourkela to Ranchi" would have posted a fabricated 1-tonne load. Now a missing weight returns `needs_input` with no pending action.
2. **Invented Supabase values.** `db/supabase.py` filled `pickup_date` with tomorrow, goods with `"Goods"`, vehicle type with `"open_body"`, and vehicle number with `"UNKNOWN"`. All four defaults are gone; each now raises a clear `ValueError` naming the missing field.
3. **No role enforcement at the write layer.** Tool handlers trusted whatever the conversation claimed. Added `_require_role(store, allowed, action)` in `tools/marketplace.py`, so a trucker cannot create a shipment request and a shipper cannot post a trip, regardless of what the LLM decides.
4. **Transporter could accept its own offer.** `_accept_offer` had no ownership or role check. Now shipper-only, and the offer must belong to a request the caller owns.
5. **No way to reject an offer.** Added `reject_offer` end to end: store interface, SQLite and Supabase implementations, tool registration, graph allowlists, orchestration payload and summary, demo-provider intent recognition, and the Disha action map.
6. **Voice path bypassed the role checks.** `voice.py` committed guided shipper loads and trucker offers without re-checking the server-side profile. Both now check before committing.
7. **Demo data mislabeled as live.** Two places claimed live data when serving synthetic rows:
   - `/api/tracking/{request_id}` returned `"source": "live"` whenever the LLM key was present, even against the SQLite seed store. It now derives the label from `store.is_demo_store`.
   - `rank_candidates` hardcoded `is_demo: True` for candidates, which was safe but wrong in the other direction once Supabase is used. It now takes the store's flag, and all five call sites pass it. The default stays `True`, so an unlabelled caller can never over-claim live data.
8. **Demo onboarding profiles missing.** Seeded synthetic shipper and trucker profiles (including `demo-trucker-01`) in `seed/demo_data.py` and `seed/cli.py`, so role checks are demonstrable without hand-creating accounts.
9. **Milestone endpoint was writable by anyone on an ownerless trip.** `POST /api/tracking/{trip_id}/milestones` rejected a *different* owner but accepted a trip whose `transporter_user_id` was null or missing. It now fails closed: no recorded owner means nobody may post. The SQLite schema declares the column `NOT NULL`, so this only matters on the Supabase path — which is exactly where the schema is unverified. This one is verified by reading the code, not by a test: no local store can produce an ownerless trip.

Regression coverage for 1–8 lives in `tests/test_write_safety.py` (12 tests, including the new store-label test). `tests/test_chat.py` and `tests/test_onboarding.py` were updated where the corrected behaviour changed expectations.

---

## 5. Ranked blockers

| # | Blocker | Impact | Evidence |
| --- | --- | --- | --- |
| 1 | Live Supabase path never exercised | Any column/RLS mismatch fails at the first real write | `db/supabase.py` methods are tested only for their validation guards, not against a real database |
| 2 | Backend `.env` lacks `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_JWT_SECRET`, `CLERK_EXPECTED_AUDIENCE` | Backend cannot serve real users; runs on SQLite demo | Key names present/absent in `disha-agent/.env` |
| 3 | Root `.env` secrets are not loaded | `SUPABASE_JWT_SECRET` and Sarvam keys exist in the repo root, but the app run from `disha-agent/` never reads that file | `config.py` loads `disha-agent/.env` only |
| 4 | `ENVIRONMENT` is not `production` in the backend env | Production guards and cookie/security behaviour stay in dev mode | `disha-agent/.env` |
| 5 | LoadSaathi integration unverified | The "works inside LoadSaathi" claim cannot be supported; no widget code, no schema contract | No LoadSaathi source on this machine |
| 6 | `render.yaml` never deployed | Health path `/health`, Docker context `./disha-agent`, and `sync:false` env vars are all unproven | `render.yaml`, marked prep-only |
| 7 | Milestone writes have no approval step | Still an unguarded-by-approval write, though now ownership-checked and reachable only by the trip's own transporter | `main.py` `tracking_record_milestone` |
| 8 | No KYC/licence verification | A transporter can be onboarded with no document check | Absent throughout `app/` |
| 9 | Frontend points at localhost | `VITE_DISHA_API_URL` targets the local backend; no live URL verified | `frontend/.env` |

---

## 6. Config checklist before staging

Set in the **backend** environment (Render dashboard or `disha-agent/.env`):

- [ ] `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_JWT_SECRET`
- [ ] `CLERK_EXPECTED_ISSUER`, `CLERK_EXPECTED_AUDIENCE`
- [ ] `ENVIRONMENT=production`
- [ ] `ALLOWED_ORIGINS` set to the real LoadSaathi origin (not `*`, not localhost)
- [ ] At least one LLM key (`OPENROUTER_API_KEY` or `GEMINI_API_KEY`) if demo mode is not wanted
- [ ] `STT_PRIMARY_PROVIDER` / `TTS_PRIMARY_PROVIDER` plus the matching key (`SARVAM_API_KEY`, `GNANI_API_KEY`, `GROQ_API_KEY`)

Set in the **frontend** environment:

- [ ] `VITE_DISHA_API_URL` pointing at the deployed backend
- [ ] `VITE_CLERK_PUBLISHABLE_KEY` for the same Clerk instance whose issuer/audience the backend expects

Before the first staging deploy:

- [ ] Confirm every `supabase.py` table and column name against the live schema
- [ ] Confirm RLS lets the caller's JWT read its own rows and nothing else
- [ ] Confirm `/health` responds on the deployed container

---

## 7. Verification results

```
cd disha-agent && python -m pytest -q -p no:cacheprovider
218 passed, 1 skipped, 2 warnings in 38.66s
```

Warnings are third-party only: a Starlette `BlockingPortal` deprecation and a PyJWT short-HMAC-key notice from the auth test fixture. Neither comes from application code.

```
cd frontend && npm run typecheck   # passed
cd frontend && npm run build       # passed earlier in this session
```

No frontend file changed after that build, so the build result still applies.

**Not verified, and not claimed:** live Supabase reads/writes, Clerk-authenticated requests against a deployed backend, real STT/TTS audio, the Render deployment, and any LoadSaathi integration.

---

## 8. Staging plan

1. **Freeze this working tree.** It is the tested state. Commit it before touching config (the user's call).
2. **Provision the backend env** from §6, keeping values out of git.
3. **Schema dry run.** Point the backend at a Supabase *staging* project and call each read once, then each write once with a throwaway account. Fix any column or RLS mismatch here, not in production.
4. **Auth dry run.** Sign in through Clerk, hit `/api/chat` and `/api/tracking/...`, and confirm the JWT's issuer and audience are accepted and that a foreign request id returns 403.
5. **Voice dry run.** One live STT turn and one TTS reply per language (`en`, `hi`, `od`), on the provider set in §6.
6. **Deploy to Render**, confirm `/health`, then switch `VITE_DISHA_API_URL` and redeploy the frontend.
7. **Only then** attempt the LoadSaathi embed, against a contract you have actually seen.

---

## 9. Demo recommendation

**Demo on the SQLite demo path, not on live infrastructure.**

- Run the backend locally with `disha-agent/.env` as it is now, seed it (`app/seed/cli.py`), and drive the frontend standalone app.
- Say plainly that the data is synthetic. Every demo row already carries `[DEMO]` / `source='synthetic_seed_data'`, and the API now labels it consistently — use that rather than hiding it.
- Show these flows, in this order: voice intake in Hindi/Odia → shipper load posted behind an approval step → trucker sees and bids → shipper accepts → tracking view.
- Show one refusal on purpose: ask to post a load with no weight and let the assistant ask for it instead of inventing one. That is the strongest single demonstration of the write-safety work.
- Do not claim multi-agent architecture, live LoadSaathi integration, or KYC checks. None of the three is supported by the code.

---

## 10. Reviewer self-check

- **Did I change behaviour the user did not ask about?** One deliberate business-rule change beyond pure bug fixes: offer acceptance became shipper-only. A transporter accepting its own offer is incoherent, so this is recorded here rather than hidden.
- **Did I preserve existing work?** Yes. Pre-existing `.codebase-memory/artifact.json` and `graph.db.zst` modifications are untouched and unstaged. No branch switch, reset, rebase, commit or push.
- **Did I run tests after the last edit?** Yes — `218 passed, 1 skipped` reflects the final state, including the store-label fix.
- **Is every claim about external systems marked unverified?** Yes. Supabase, Clerk, Render, STT/TTS vendors and LoadSaathi are all listed as unverified in §3, §5 and §7.
- **Did I call this multi-agent?** No, and §1 explains why that label is wrong here.
- **Are secrets in this report?** No. Only environment-variable names appear; no values.
- **Strongest counter-argument to this report:** the SQLite demo path could pass every test while the Supabase path fails immediately on a column name. That is exactly why blocker #1 is ranked first.

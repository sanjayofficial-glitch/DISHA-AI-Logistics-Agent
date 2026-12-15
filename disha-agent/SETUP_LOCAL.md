# LoadSaathi DISHA — Local Development Setup (Windows 11)

Beginner-friendly guide to run the complete DISHA AI Logistics Agent locally.
**Nothing is deployed. Nothing touches production.**

## Prerequisites

| Tool | Version | Download |
|------|---------|----------|
| Python | 3.11+ | https://www.python.org/ |
| Node.js | 22+ | https://nodejs.org/ |
| pnpm | 9+ | `npm install -g pnpm` |

Verify installation:
```powershell
python --version
node --version
pnpm --version
```

---

## Step 1: Clone/Open Both Repositories

You should already have both folders open:

- `C:\Users\sanja\LOAD-SAATHI-APP-` (LoadSaathi marketplace — React + Vite + Clerk + Supabase)
- `C:\Users\sanja\DISHA-AI-Logistics-Agent\disha-agent\` (DISHA backend — FastAPI + LangGraph)

Keep them **separate**. Do not merge.

---

## Step 2: DISHA Backend Setup

Open PowerShell in `C:\Users\sanja\DISHA-AI-Logistics-Agent\disha-agent\`:

```powershell
# Create virtual environment
python -m venv .venv

# Activate it
.venv\Scripts\Activate.ps1

# Install dependencies
pip install -r requirements.txt

# Create .env file (demo mode — no API keys required for local testing)
copy .env.example .env
# Edit .env if you have Sarvam/Gnani keys; otherwise leave keys empty for demo mode
```

**Demo mode**: When no API keys are set, DISHA uses a deterministic planner labeled "demo". This lets you test the full voice + chat flow offline.

**Seed demo data**:
```powershell
python -m app.db.seed_data
```

**Start the backend**:
```powershell
python -m uvicorn app.main:app --port 8000 --reload
```

The backend is now at `http://localhost:8000`.

---

## Step 3: LoadSaathi Frontend Setup

Open PowerShell in `C:\Users\sanja\LOAD-SAATHI-APP-`:

```powershell
# Install dependencies
pnpm install

# Create .env.local (if not exists)
# Ensure VITE_DISHA_UI=true and VITE_DISHA_BACKEND_URL points to local backend
notepad .env.local
```

`.env.local` should contain:
```
VITE_DISHA_UI=true
VITE_DISHA_BACKEND_URL=http://localhost:8000
```

**Start the frontend**:
```powershell
pnpm dev
```

The frontend will start on `http://localhost:5174` (or 5173 if available).

---

## Step 4: Verify Everything Works

1. Open `http://localhost:5174` (or the URL shown by `pnpm dev`)
2. Click the animated DISHA mascot icon (bottom-right)
3. Chat panel opens — type or speak
4. Try: "Find trucks from Rourkela to Ranchi for 5 tonnes"
5. Sign in to test shipper/trucker role-aware features
6. Test confirmation flow: ask to post a load, then click "Confirm"

---

## Step 5: Run Tests

**DISHA backend tests:**
```powershell
.venv\Scripts\Activate.ps1
pytest tests/
```

**LoadSaathi frontend tests:**
```powershell
pnpm exec vitest run
```

**LoadSaathi frontend typecheck + build:**
```powershell
node_modules\.bin\tsc.cmd --noEmit
node_modules\.bin\vite.cmd build
```

---

## Troubleshooting

| Problem | Fix |
|---------|-----|
| Port 5173 in use | The other repo may be using it. Use `pnpm dev --port 5174` |
| `pnpm` not found | Run `npm install -g pnpm` first |
| Python not found | Reinstall Python with "Add to PATH" checked |
| Backend won't start | Check `.env` has valid values; run `pip install -r requirements.txt` again |
| Disha widget not showing | Check `VITE_DISHA_UI=true` in `.env.local` |

---

## Safety Reminders

- ✅ Never deploy either repository
- ✅ Never connect to production Supabase
- ✅ Never modify production database records
- ✅ Never change production Vercel settings
- ✅ Never expose API keys in frontend code (`VITE_*` prefix = public)
- ✅ Preserve all existing working features
- ✅ Keep SQLite demo mode operational
- ✅ Use seeded local test data only
